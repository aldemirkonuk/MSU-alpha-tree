"""Reference fuser of the live-state pack (baseline 4). A harness that proves the spec, not production code.

It is causal: it sees a time-ordered stream of sensor messages and keeps, for every field it handles, the live
value, its grade, its age and the time it became known. Every limit comes from config/live_state/*.yaml through
lslib (P["name"]); the period lengths and the shot-clock reset value come from config/invariants.yaml.

Three parts:
  Spec        the pack as the code reads it (params, resolved records, dropout rules, max-dwell bounds).
  GradeTrack  one value under one dropout rule of any field: the grade it holds at every age, its max dwell and
  HeldValue   what happens when the sensor returns. With derive() this covers the status, roster, observation,
              derived and meta profiles (core.yaml conventions.grade_path_timing).
  Fuser       the clock and counter profiles in full: period, game clock, running flag, shot clock, score, team
              fouls, timeouts. Dead-reckoning, cues, carry, max dwell, freeze on replay and break, re-acquire,
              snap-and-log, confirm windows, authority, late corrections with versions, quarantine. A clock
              reading taken against the held track (it fell faster than time, or it is another clock that stood
              for clock_relock_after_s) is unconfirmed: it is not graded observed on its own persistence alone.

Messages (dicts, `t` = video seconds, never decreasing):
  {"t", "kind": "bug", "period", "clock_s", "shot_s", <counter name>: value, ...}   any part may be missing
  {"t", "kind": "cue", "what": "stop" | "start" | "shot_reset", "value"}             audio or CV
  {"t", "kind": "cv_make", "field": "score_home", "points": 2}                       a made basket seen by CV
  {"t", "kind": "pbp", "field", "value", "period", "clock_s", "final": False}        a play-by-play row AS IT ARRIVES
  {"t", "kind": "meta", "what": "replay" | "break" | "main_camera" | "feed" | "audio", "on": bool}
  {"t", "kind": "human", "field", "value"}                                           a review answer
advance(t) moves time on with no message. frame=True (the default) says frames kept arriving up to t; frame=False
says no frame arrived since the last call (the stream heartbeat).

The state never depends on when it is read. snapshot() changes nothing. A grade floor (the worst grade since the
last observation) is lowered by _settle(), which runs at every instant the state can change, before the change.
Between two such instants the conditions are constant and a grade only falls with time, so the worst grade of the
stretch is the grade at its end.
"""
from __future__ import annotations

import bisect
from collections import deque

import lslib

UNKNOWN = "unknown"
QUARANTINED = "quarantined"
SCORE_STEPS = (1, 2, 3)   # Rule 5-1: a goal counts 1, 2 or 3 points (R-IV-04)
STEPS = {"score": SCORE_STEPS, "team_fouls": (1,), "timeouts_left": (-1,), "period": (1,)}
DEFAULT_COUNTERS = ("score_home", "score_away", "team_fouls_home", "team_fouls_away",
                    "timeouts_left_home", "timeouts_left_away")
SCOREBOOK = ("pbp_feed", "pbp_final")
NO_BOUND_VALUES = ("none", "off", UNKNOWN)   # a field that holds nothing has nothing that can outlast a rule bound


def kind_of(name):
    return next((k for k in STEPS if name.startswith(k)), "score")


class Spec:
    """The pack as the reference code reads it."""

    def __init__(self, core=None, fields=None):
        self.core = core or lslib.load_core()
        self.fields = lslib.load_fields() if fields is None else fields
        self.full = lslib.resolve(self.core, self.fields)
        self.params = lslib.params(self.core, self.fields)
        self.P = {k: v["value"] for k, v in self.params.items()}
        ladder = list(self.core["grades"]["ladder"])
        self.rank = {g: i for i, g in enumerate(ladder)}
        self.rank[QUARANTINED] = len(ladder)   # aside: no consumer reads it
        const = lslib._yaml(lslib.INVARIANTS)["constants"]
        self.half_s, self.extra_s = float(const["half_length_s"]), float(const["extra_period_length_s"])
        self.shot_reset_s = float(const["shot_clock_offensive_reset_s"])   # Rule 2-11.6.d

    def worst(self, *grades):
        rank, out, r = self.rank, None, -1
        for g in grades:
            if g and rank[g] > r:
                out, r = g, rank[g]
        if out is None:
            raise ValueError("worst() of no grade")
        return out

    def rule(self, field, when):
        """The dropout rule of a field whose `when` text equals (or starts with) the given text."""
        rules = self.full[field]["dropout"]
        hit = [d for d in rules if d["when"] == when] or [d for d in rules if d["when"].startswith(when)]
        if len(hit) != 1:
            raise KeyError(f"{field}: {len(hit)} dropout rules match {when!r}")
        return hit[0]

    def _dwell_entry(self, field, value):
        """The max-dwell entry that binds this value. max_dwell_by_value binds the values it names and no other. A
        bound written on the whole field (max_dwell) binds every value but the ones that mean 'nothing is there'
        (the none_value of the field, none, off, unknown); value None asks for that field-wide bound."""
        rec = self.full[field]
        by_value = rec.get("max_dwell_by_value") or {}
        if value is not None and value in by_value:
            entry = by_value[value]
        elif rec.get("max_dwell") is not None and (value is None or value not in NO_BOUND_VALUES + (rec.get("none_value"),)):
            entry = rec["max_dwell"]
        else:
            return None
        return entry if isinstance(entry, dict) else self.core["max_dwell"][entry]

    def dwell(self, field, value=None):
        """Longest time (s) the rules allow this value of the field to last; None when no bound applies."""
        entry = self._dwell_entry(field, value)
        return None if entry is None else float(entry["value"])

    def dwell_counts_in(self, field, value=None):
        """real or game_clock: the time the max-dwell bound of this value runs in (None when there is no bound)."""
        entry = self._dwell_entry(field, value)
        return None if entry is None else entry.get("counts_in", "real")

    def dwell_next(self, field):
        """What follows a value of this field that passed its max dwell: the next_value of the field's MAX_DWELL rule
        (at: last_step), or None when the rules name nothing (the value is then unknown)."""
        hits = [d["next_value"] for d in self.full[field]["dropout"]
                if d["rule"] == "MAX_DWELL" and isinstance(d.get("next_value"), dict) and d["next_value"].get("at") == "last_step"]
        return hits[0] if len(hits) == 1 else None

    def period_len(self, period):
        return self.half_s if period <= 2 else self.extra_s

    def game_time(self, period, clock_s):
        """Seconds of game time played when the clock of `period` shows clock_s."""
        base = (period - 1) * self.half_s if period <= 2 else 2 * self.half_s + (period - 3) * self.extra_s
        return base + self.period_len(period) - clock_s


# ------------------------------------------------------------------------------------------------ generic machine
class GradeTrack:
    """One held value under one dropout rule (core.yaml conventions.grade_path_timing).

    start_grade  the grade the value had when the condition began; the track never returns a better one for it.
    value_age_s  how long the value had already lasted when the condition began, in the time its max-dwell bound
                 counts in (real seconds, or game-clock seconds for a bound with counts_in game_clock).
    """

    def __init__(self, spec, field, when, value=None, start_grade="observed", value_age_s=0.0):
        self.spec, self.field, self.value = spec, field, value
        self.rule = spec.rule(field, when)
        self.range = self.rule.get("path_kind") == "range"
        self.starts, self.later = lslib.path_steps(self.rule)
        self.ages = lslib.step_ages(self.rule, spec.params)
        self.next = self.rule.get("next_value") if isinstance(self.rule.get("next_value"), dict) else None
        if self.next and self._next_of(self.next, value) is None:
            self.next = None                                    # a value the map does not list keeps its own path
        self.at_start = bool(self.next) and self.next.get("at") == "start"
        if self.at_start:                                       # the old value ends when the condition starts
            self.value = self._next_of(self.next, value)
            self.start_grade = self.next.get("grade", "inferred")   # a value a rule gives is a claim of that rule
        elif self.range:
            self.start_grade = start_grade
        else:
            self.start_grade = spec.worst(start_grade, self.starts[0])
        self.value_age_s = 0.0 if self.at_start else value_age_s
        self.dwell_s = spec.dwell(field, self.value)
        if self.rule["rule"] == "FREEZE_ON_BREAK":
            self.dwell_s = None       # a break is a timeout or an intermission: the clocks and every count of the rules are stopped

    @staticmethod
    def _next_of(nxt, old):
        """The value the rule names. A map {old: new} touches only the values it lists: None = the rule says nothing."""
        v = nxt["value"]
        if isinstance(v, dict):
            return v.get(old)
        return "off" if v is False else v                       # an unquoted off loads as the boolean false

    def at(self, age_s, returned=False, condition=False, bound_age_s=None, input_grade=None):
        """-> {"value", "grade", "age_s", "ended"} at `age_s` seconds into the condition.
        returned     the condition has ended and nothing was observed yet (steps written on_return).
        condition    the named condition of the rule holds (steps written on_condition; next_value at: condition).
        bound_age_s  seconds elapsed since the condition began IN THE TIME OF THE MAX-DWELL BOUND (game-clock seconds
                     for counts_in game_clock). Default: age_s - real time is the most a game clock can have run.
        input_grade  for a rule with path_kind range: the worst grade of the inputs now (rule WORST_INPUT)."""
        spec, rank = self.spec, self.spec.rank
        value, grade = self.value, self.start_grade
        if self.range:                                           # no timing of its own: the inputs give the grade
            grade = spec.worst(grade, input_grade or grade)
            return {"value": UNKNOWN if grade == UNKNOWN else value, "grade": grade, "age_s": age_s, "ended": False}
        over = self.dwell_s is not None and self.value_age_s + (age_s if bound_age_s is None else bound_age_s) > self.dwell_s
        last_taken = False
        for i, (g, a) in enumerate(zip(self.later, self.ages)):
            if a == lslib.ON_RETURN:
                took = returned
            elif a == lslib.ON_CONDITION:
                took = condition
            elif a == lslib.AT_MAX_DWELL:
                took = over
            else:
                took = age_s > a or (a == 0 and age_s >= 0)
            if took:
                grade = spec.worst(grade, g)
                last_taken = last_taken or i == len(self.later) - 1
        nxt, ended = self.next, False
        if nxt and not self.at_start and ((nxt["at"] == "last_step" and last_taken) or (nxt["at"] == "condition" and condition)):
            value, grade, ended = self._next_of(nxt, value), nxt.get("grade", "inferred"), True   # the rule names what follows
        elif over and rank["observed"] < rank[grade] < rank[UNKNOWN]:
            # MAX_DWELL binds every value that is no longer observed, under whatever rule it is held
            ended, nxt = True, spec.dwell_next(self.field)
            if nxt and self._next_of(nxt, value) is not None:
                value, grade = self._next_of(nxt, value), nxt.get("grade", "inferred")
            else:
                value, grade = UNKNOWN, UNKNOWN
        elif over and grade == UNKNOWN:
            ended = True
        if grade == UNKNOWN:
            value = UNKNOWN
        return {"value": value, "grade": grade, "age_s": age_s, "ended": ended}


class HeldValue:
    """A status, roster or observation value: observed, then dropped under a named rule, then seen again."""

    def __init__(self, spec, field):
        self.spec, self.field = spec, field
        self.value, self.grade, self.since, self.track, self.t_drop = UNKNOWN, UNKNOWN, None, None, None
        self.unverified = False
        self.ended_t = None
        self.log = []

    def observe(self, t, value, grade="observed"):
        """A sensor shows the value. After a drop this is the return: SNAP_AND_LOG or REACQUIRE of the rule."""
        if self.track is not None:
            held = self.at(t)
            if held["grade"] != UNKNOWN and held["value"] != value:
                self.log.append({"known_at": t, "log": "latency_report", "field": self.field, "kind": "snap_miss",
                                 "held": held["value"], "seen": value, "age_s": held["age_s"], "rule": self.track.rule["on_return"]})
        if value != self.value or self.since is None:
            self.since = t
        self.value, self.grade, self.track, self.t_drop, self.unverified, self.ended_t = value, grade, None, None, False, None

    def drop(self, t, when, value_age_s=None):
        """The condition `when` of one of the field's dropout rules starts at t. value_age_s: how long the value has
        lasted in the time of its max-dwell bound (default: real time since it was first observed)."""
        now = self.at(t)
        age = value_age_s if value_age_s is not None else t - (self.since if self.since is not None else t)
        self.track = GradeTrack(self.spec, self.field, when, value=now["value"], start_grade=now["grade"], value_age_s=age)
        self.t_drop, self.ended_t = t, None
        self.unverified = self.track.rule["on_return"] == "REACQUIRE"

    def back(self, t):
        """The condition ends without an observation yet (the broadcast returns from a break)."""
        self.ended_t = t

    def at(self, t, condition=False, bound_age_s=None, input_grade=None):
        if self.track is None:
            return {"value": self.value, "grade": self.grade, "age_s": 0.0, "ended": False, "unverified": False}
        out = self.track.at(t - self.t_drop, returned=self.ended_t is not None, condition=condition,
                            bound_age_s=bound_age_s, input_grade=input_grade)
        out["unverified"] = self.unverified
        return out


def derive(spec, inputs, valid=True):
    """Rules WORST_INPUT and VALID_IF: grade = worst input grade, age = oldest input age; withheld when not valid.
    inputs = {field: {"grade", "age_s"}}."""
    grade = spec.worst(*[s["grade"] for s in inputs.values()])
    age = max(float(s.get("age_s") or 0.0) for s in inputs.values())
    if not valid or grade in (UNKNOWN, QUARANTINED):
        return {"value": UNKNOWN, "grade": UNKNOWN, "age_s": age, "published": False}
    return {"value": "computed", "grade": grade, "age_s": age, "published": True}


def win_probability_valid(spec, s):
    """valid_if of win_probability (fields_meta.yaml), on the snapshot `s` of a Fuser."""
    P, rank = spec.P, spec.rank
    for k in [n for n in s if n.startswith("score") or n == "period"]:
        g = s[k]["grade"]
        if rank[g] > rank["carried"] or (g == "carried" and s[k]["age_s"] > P["counter_stale_after_s"]):
            return False
    c = s["game_clock_s"]
    if rank[c["grade"]] <= rank["inferred"]:
        return True
    return c["hi"] is not None and c["hi"] - c["lo"] <= P["wp_clock_interval_max_s"]


# ------------------------------------------------------------------------------- derived rules that need no pixels
def bonus_state(spec, opponent_fouls, grade="observed"):
    """bonus_home / bonus_away from the opponent's team fouls of the half. A count that is carried (or worse) is a
    lower bound: one below a threshold it cannot rule out the foul that brings the bonus -> unknown."""
    P = spec.P
    if not isinstance(opponent_fouls, int):
        return UNKNOWN
    one, double = P["bonus_from_team_foul"], P["double_bonus_from_team_foul"]
    if opponent_fouls >= double:
        return "double_bonus"
    if spec.rank[grade] >= spec.rank["carried"] and opponent_fouls in (one - 1, double - 1):
        return UNKNOWN
    return "one_and_one" if opponent_fouls >= one else "none"


def foul_trouble(spec, fouls, period, clock_s):
    """K10: is a player with `fouls` personal fouls in foul trouble at this period and game clock?"""
    P = spec.P
    if period == 1:
        return fouls >= P["foul_trouble_h1_fouls"] and spec.half_s - clock_s <= P["foul_trouble_h1_elapsed_max_s"]
    if period == 2 and clock_s > P["foul_trouble_h2_split_s"]:
        return fouls >= P["foul_trouble_h2_early_fouls"]
    return fouls >= P["foul_trouble_late_fouls"]              # the last part of the second half and every extra period


def clutch_flags(spec, period, clock_lo, clock_hi, margin):
    """clutch and late_240, each yes / no / unknown, decided on the guaranteed clock interval [lo, hi] (K06).
    Never "no" when unsure: a flag is unknown unless every clock value still possible gives the same answer."""
    P = spec.P

    def flag(limit, margin_ok):
        if period in (None, UNKNOWN) or clock_lo is None or margin_ok is None:
            return UNKNOWN
        if period < 2 or clock_lo > limit or margin_ok is False:
            return "no"
        return "yes" if clock_hi <= limit else UNKNOWN
    inside = None if not isinstance(margin, int) else abs(margin) <= P["clutch_margin_max_pts"]
    return {"clutch": flag(P["clutch_clock_max_s"], inside), "late_240": flag(P["late_window_s"], True)}


def reset_make_window(spec, lag_p99_s):
    """K02 and R-SB-03: after a game the make window is the measured p99 of its lag plus the margin, kept in bounds."""
    P = spec.P
    return min(max(lag_p99_s + P["window_margin_s"], P["make_window_min_s"]), P["make_window_max_s"])


# ---------------------------------------------------------------------------------------------------------- fuser
class _Clock:
    def __init__(self):
        self.read = self.read_t = None          # last accepted reading and its time
        self.anchor = self.anchor_t = None      # where the reckoning starts (a reading, a cue, a freeze)
        self.seen_t = None                      # last reading or cue: the carried limit counts from here
        self.base_t = None                      # last reading or reset cue, never moved by a freeze: the max dwell counts from here
        self.running, self.run_seen_t, self.run_grade = None, None, UNKNOWN
        self.run_floor = UNKNOWN  # worst grade of the flag since it was last read from digits or set by a cue
        self.cue_t = None         # time of the last stop or start cue
        self.reads = 0            # accepted readings in a row since the last gap
        self.floor = UNKNOWN      # worst grade since the last observation (a grade never moves up without one)
        self.pending = None       # a step that waits for its confirming readings (and for the replay guard)
        self.frozen_at = None
        self.watch_cue = False    # a reset cue re-anchored the shot clock since its last reading
        self.recent = deque()     # accepted readings (t, value) of the last seconds: the flag is read from them
        self.prov = None          # a step taken against the held track and not confirmed yet (_hold_unconfirmed)


class _Counter:
    def __init__(self, name):
        self.name, self.kind = name, kind_of(name)
        self.value, self.grade, self.src = None, UNKNOWN, None
        self.obs_t = self.known_at = self.bug_t = self.change_t = None
        self.agree = set()
        self.cand, self.cand_n, self.cand_t, self.cand_gap = None, 0, None, False
        self.bug_raw = None       # the last raw bug reading (never overwritten by a higher authority)
        self.windows = []         # open confirm windows: {"value", "t", "deadline", "by", "before"}
        self.recent = deque(maxlen=12)
        self.floor = UNKNOWN
        self.book_hold = None     # a scorebook value the bug contradicts: the bug may not pull the value back
        self.whistle = False      # a whistle of unknown cause since the last observation (team fouls, timeouts)
        self.whistle_G = None     # game time of that whistle (None when the clock was not known)
        self.frozen = False       # frozen by a replay, a break or a lost stream and not read again yet
        self.brk_seen = False     # a break lay between the last observation and now
        self.hold_flagged = False
        self.book_G = None        # game time of the scorebook row that last set the value
        self.val_G = None         # game time at which the current value was taken (None when the clock was not known)
        self.obs_G = None         # game time of the last observation of the value (a bug reading or a scorebook row)
        self.reads = 0            # bug readings in a row that show the held value (SNAP_AND_LOG asks for two)
        self.good = None          # the last value that was not quarantined: an implausible step is judged against it
        self.last_step = None     # the last step taken from the bug or the feed: {"before", "value", "seen_t", "src"}
        self.locked = False       # period only: the label has been read scorebug_up_after_reads times in a row
        self.label_n = 0          # period only: readings in a row of a label that is not locked yet


class Fuser:
    def __init__(self, spec=None, counters=DEFAULT_COUNTERS, alias=None, main_camera=False, feed=False, audio=False,
                 rim_watch=None, feed_fields=None, record=True):
        """alias = {counter name: field of the pack whose rules it uses} for counters the pack does not name
        (the replay harness holds the score total, because the private reads keep the total only).
        main_camera: CV sees the play. It sets rim_watch (CV would see a made basket: the change detector of the
        score); the harness sets rim_watch apart because it has no CV.
        record: keep the calls, so that as_of_known can give the grade held at any past instant."""
        self._init = dict(spec=spec, counters=counters, alias=alias, main_camera=main_camera, feed=feed, audio=audio,
                          rim_watch=rim_watch, feed_fields=feed_fields)
        self.calls = [] if record else None
        self.spec = spec or Spec()
        self._init["spec"] = self.spec
        self.t = None
        self.c, self.sc = _Clock(), _Clock()
        self.sc_ref = None                    # game-clock estimate at the shot-clock anchor
        self.period = _Counter("period")
        self.k = {n: _Counter(n) for n in counters}
        for n, f in (alias or {}).items():
            self.k[n].kind = kind_of(f)
        self.replay = self.brk = False
        self.main_camera, self.feed, self.audio = main_camera, feed, audio
        self.rim_watch = main_camera if rim_watch is None else rim_watch
        self.feed_fields = set(counters) | {"period"} if feed_fields is None else set(feed_fields)   # what the feed carries
        self.last_feed_t = self.last_frame_t = None
        self.lost = False                     # the stream was lost and nothing was re-read since
        self.pending_makes = []
        self.hist_G, self.hist_t = [], []     # accepted clock readings: game time -> video time
        self.version = 1
        self.log, self.transitions, self.history = [], [], {}
        self.raw_ignored = 0
        self.counts = {"returns": 0, "return_misses": 0, "rejected_reads": 0, "rejected_shot_reads": 0}

    # ---------------------------------------------------------------------------------------------- bookkeeping
    def _log(self, log, field, kind, **kw):
        self.log.append({"known_at": self.t, "log": log, "field": field, "kind": kind, "version": self.version, **kw})

    def _write(self, field, value, grade, event_t=None, supersedes=None, src=None):
        """A transition: the value of a field changed. as_of_known never changes for instants already past."""
        row = {"id": len(self.transitions), "field": field, "value": value, "grade": grade, "event_t": event_t,
               "known_at": self.t, "version": self.version, "supersedes": supersedes, "src": src}
        self.transitions.append(row)
        self.history.setdefault(field, []).append(row)
        return row["id"]

    def _replayed(self, t):
        """A second fuser fed the same calls up to t: what this one held then. The state does not depend on when it
        is read, so the copy holds exactly what this fuser held at t."""
        f = Fuser(record=False, **self._init)
        nxt_frame = True
        for call in self.calls:
            if call[1] > t:
                nxt_frame = call[2] if call[0] == "advance" else True
                break
            if call[0] == "advance":
                f.advance(call[1], frame=call[2])
            else:
                f.feed_msg(dict(call[2]))
        if f.t is None or f.t < t:
            f.advance(t, frame=nxt_frame)
        return f

    def as_of_known(self, field, t):
        """What the fused state held for `field` at time t (live view; immutable): the last transition known by t,
        with the grade the value held AT t (a grade falls after the write; grade_written keeps the grade of the
        write)."""
        rows = [r for r in self.history.get(field, []) if r["known_at"] <= t]
        if not rows:
            return None
        out = dict(rows[-1], grade_written=rows[-1]["grade"])
        if self.calls is not None:
            then = self._replayed(t).snapshot().get(field)
            if then is not None:
                out["grade"] = then["grade"]
        return out

    def as_of_event(self, field, event_t, version=None):
        """What was true at event_t as version `version` (default: the latest) tells it."""
        version = self.version if version is None else version
        rows = [r for r in self.history.get(field, []) if r["version"] <= version]
        dead = {r["supersedes"] for r in rows if r["supersedes"] is not None}
        rows = [r for r in rows if r["id"] not in dead and r["event_t"] is not None and r["event_t"] <= event_t]
        return max(rows, key=lambda r: (r["event_t"], r["id"])) if rows else None

    def _frozen(self):
        return self.replay or self.brk

    def _bug_away(self, last_t):
        """Health signal of the scorebug: away once a full scorebug_down_after_s has passed with no accepted reading."""
        return last_t is None or self.t - last_t >= self.spec.P["scorebug_down_after_s"]

    def _gap(self, last_t):
        """Seen from a new reading: was the bug away before it (more than scorebug_down_after_s since the last one)?"""
        return last_t is None or self.t - last_t > self.spec.P["scorebug_down_after_s"]

    def feed_healthy(self):
        return self.feed and self.last_feed_t is not None and self.t - self.last_feed_t <= self.spec.P["feed_stale_after_s"]

    def stream_lost(self):
        return self.last_frame_t is not None and self.t - self.last_frame_t > self.spec.P["stream_lost_after_s"]

    def level(self):
        """degradation_level: first match wins (fields_meta.yaml); a worse level applies at once. D0 needs the bug
        re-acquired: scorebug_up_after_reads accepted readings in a row (health signal of the scorebug sensor)."""
        if self.stream_lost():
            return "D5_no_video"
        if self.brk:
            return "D4_break"
        if self.replay:
            return "D3_replay"
        if not self.main_camera:
            return "D2_off_main"
        up = not self._bug_away(self.c.read_t) and self.c.reads >= self.spec.P["scorebug_up_after_reads"]
        return "D0_full" if up else "D1_bug_away"

    def _G_now(self):
        """Game time now, as far as the fuser knows it (None when the period or the clock is not known)."""
        est = self.clock_est()
        if est is None or self.period.value is None or self._clock_grade() == UNKNOWN:
            return None
        return self.spec.game_time(self.period.value, est)

    # ------------------------------------------------------------------------------------------- floors (settle)
    def _settle(self):
        """Lower every floor to the grade held now. Runs at every instant the state can change, before the change."""
        rank = self.spec.rank
        c, sc = self.c, self.sc
        if c.read is not None:
            g = self._clock_grade_now()
            if rank[g] > rank[c.floor]:
                c.floor = g
        if c.running is not None:
            g = self._running_now()[1]
            if rank[g] > rank[c.run_floor]:
                c.run_floor = g
        if sc.read is not None:
            g = self._shot_grade_now()
            if rank[g] > rank[sc.floor]:
                sc.floor = g
        for k in list(self.k.values()) + [self.period]:
            if k.value is not None:
                g = self._counter_grade_now(k)
                if rank[g] > rank[k.floor]:
                    k.floor = g
        if self.stream_lost():
            self.lost = True

    def _stream_back(self):
        """Frames arrive again after a lost stream: every field is re-acquired (sensor stream, up_when; REACQUIRE)."""
        self.lost = False
        for k in list(self.k.values()) + [self.period]:
            k.frozen, k.cand, k.cand_n, k.reads = True, None, 0, 0
        for c in (self.c, self.sc):
            if c.anchor is not None:
                c.reads, c.floor, c.pending = 0, self.spec.worst(c.floor, "carried"), None
                c.recent.clear()
        if self.c.running is not None:
            self.c.run_floor = self.spec.worst(self.c.run_floor, "carried")
        self._log("latency_report", "degradation_level", "reacquire", after="stream_lost")

    # ----------------------------------------------------------------------------------------------- game clock
    def clock_est(self, c=None):
        """Dead-reckoned estimate (rule DEAD_RECKON): runs with the running flag, floored at 0; frozen in a freeze."""
        c = c or self.c
        if c.anchor is None:
            return None
        if c is self.sc:                                   # the shot clock runs and stops with the game clock
            now, ref = self.clock_est(self.c), self.sc_ref
            return c.anchor if now is None or ref is None else max(0.0, c.anchor - max(0.0, ref - now))
        if c.frozen_at is not None or c.running is not True:
            return c.anchor
        return max(0.0, c.anchor - (self.t - c.anchor_t))

    def _clock_grade_now(self):
        """The grade the rules give the clock value at this instant, before the floor."""
        P, c, t = self.spec.P, self.c, self.t
        if c.read is None:
            return UNKNOWN
        if not self._bug_away(c.read_t) and not self._frozen():
            return "observed" if c.reads >= P["scorebug_up_after_reads"] else "inferred"   # SNAP_AND_LOG: one reading
        if self._frozen():
            return "carried"                                     # FREEZE_ON_REPLAY / FREEZE_ON_BREAK
        flag_seen = c.run_seen_t is not None and c.run_seen_t >= c.read_t - P["scorebug_down_after_s"]
        # DEAD_RECKON: a claim only this long after a READING - and for a shorter time once the clock shows tenths
        horizon = P["clock_inferred_max_s"] if c.read >= P["clock_tenths_below_s"] else P["clock_inferred_max_last_minute_s"]
        if c.running is not None and flag_seen and t - c.read_t <= horizon:
            g = "inferred"
        else:                                                    # the carried limit counts from the last reading or cue
            g = "carried" if t - c.seen_t <= P["clock_carried_max_s"] else UNKNOWN
        if c.running and self.clock_est() <= 0.0:
            g = UNKNOWN                                          # period end reached while hidden (MAX_DWELL)
        return g

    def _clock_grade(self):
        if self.c.read is None:
            return UNKNOWN
        return self.spec.worst(self._clock_grade_now(), self.c.floor)   # a grade never moves up without an observation

    def _classify(self, period, rem):
        """A reading against the track the fuser holds: None (it fits), up or fast (a step an official correction
        can make), period (the next period, and the held one can have ended), or jump (nothing the game can do)."""
        P, c, t, k = self.spec.P, self.c, self.t, self.period
        tol, big = P["clock_tolerance_s"], P["clock_correction_max_s"]
        if period == k.value:
            if c.read is None:
                return None
            tenths = max(rem, c.read) < P["clock_tenths_below_s"]
            up_tol = (P["clock_tenths_step_s"] if tenths else tol) / 2   # half a display step: any step up the display can show
            rise, excess = rem - c.read, (c.read - (t - c.read_t) - tol) - rem
            if rise > up_tol:
                return "up" if rise <= big else "jump"
            if excess > 0:
                return "fast" if excess <= big else "jump"
            return None
        if period == k.value + 1:
            if c.read is None:
                return "period"
            gone = t - c.read_t                                  # the held period can have ended, and the new one
            ended = c.read - gone <= tol                         # cannot have run for longer than the time since
            return "period" if ended and rem >= self.spec.period_len(period) - max(0.0, gone - c.read) - tol else "jump"
        return "jump"

    # A reading that the held clock cannot have reached is another clock: a misread digit that persists, a second
    # clock on screen, a replayed bug, a cut in the stream. The fuser cannot tell which. It takes the reading once it
    # has stood (kind fast: two readings; kind jump: clock_relock_after_s) but the value stays UNCONFIRMED:
    #   fast  the clock fell faster than time, by at most clock_correction_max_s: graded inferred (a claim).
    #   jump  another clock altogether: graded carried (no claim).
    # Either way it has no guaranteed interval, and it stays so until it has been READ for
    # clock_relock_confirm_after_s with no reading of the old track in between, or (jump) a scorebook row lies on it
    # that the old track cannot have reached (_row_backs_relock), or a review answer sets the clock.
    # The track held before stays a hypothesis for that long (prov["prior"]). Readings that fit it again withdraw
    # the step (kind back): the old track is shown again, carried until it has in turn been read for
    # clock_relock_after_s - the time any other clock must stand before it is a claim. If the step it withdrew comes
    # back in that time, the return was the misread, and the step is unconfirmed again as it was.
    def _prior_fits(self, period, rem):
        """Does this reading lie where the clock held before the unconfirmed step can be by now?"""
        P, pv = self.spec.P, self.c.prov
        pr = pv and pv["prior"]
        if not pr or period != pr["period"]:
            return False
        tenths = max(rem, pr["read"]) < P["clock_tenths_below_s"]
        up_tol = (P["clock_tenths_step_s"] if tenths else P["clock_tolerance_s"]) / 2
        return pr["read"] - (self.t - pr["read_t"]) - P["clock_tolerance_s"] <= rem <= pr["read"] + up_tol

    def _is_return(self, kind, period, rem):
        """A reading that does not fit the unconfirmed clock: is it the track held before, come back? Only a reading
        the unconfirmed clock itself cannot explain counts: another clock (jump, or the label of the old track), or,
        after a fall, a step back up while the two tracks can still be told apart. A small step of the unconfirmed
        clock stays a step of that clock."""
        c, pv = self.c, self.c.prov
        if pv is None or not self._prior_fits(period, rem):
            return False
        if kind in ("jump", "period"):
            return True
        merged = c.read is not None and self._prior_fits(self.period.value, c.read)   # the old track can be where this one is
        return pv["kind"] == "fast" and kind == "up" and not merged

    def _hold_unconfirmed(self, kind, t0, rem0):
        """The reading being taken now is a step against the held track (kind fast or jump). Call it before the
        period or the last reading change: the track held until now is kept as the prior hypothesis."""
        P, c, old = self.spec.P, self.c, self.c.prov
        cap, stood, label = {"jump": "carried", "fast": "inferred"}[kind], self.t - t0, kind == "jump"
        if old is None or old["kind"] == "back":                 # the track held until now was the last one trusted
            prior = None if c.read is None else {"period": self.period.value, "read": c.read, "read_t": c.read_t}
        else:                                                    # a step of a clock that is itself unconfirmed
            prior, cap, label = old["prior"], self.spec.worst(cap, old["cap"]), label or old["label"]
            if kind == "fast":                                   # a fall of the unconfirmed clock: it goes on standing
                stood = old["stood_s"]
            kind = "jump" if "jump" in (kind, old["kind"]) else kind
        c.prov = {"kind": kind, "cap": cap, "after": P["clock_relock_confirm_after_s"], "t": self.t, "hi": rem0,
                  "stood_s": stood, "stood_max_s": stood, "prior": prior, "label": label, "resume": None}

    def _withdraw(self, period, rem, t0):
        """Readings fit the track held before the unconfirmed step again: the step did not stand. Call it before the
        period or the last reading change."""
        P, c, k, pv = self.spec.P, self.c, self.period, self.c.prov
        self._log("state_corrections", "game_clock_s", "unconfirmed_step_withdrawn", step=pv["kind"],
                  old_period=k.value, old=self.clock_est(), new_period=period, new=rem,
                  held_s=self.t - pv["t"], stood_s=pv["stood_max_s"])
        if pv["kind"] == "back":                                 # the return was the misread: the step is back as it was
            c.prov = dict(pv["resume"], stood_s=0.0, t=self.t)
        else:
            was = None if c.read is None else {"period": k.value, "read": c.read, "read_t": c.read_t}
            c.prov = {"kind": "back", "cap": "carried", "after": P["clock_relock_after_s"], "t": self.t, "hi": rem,
                      "stood_s": self.t - t0, "stood_max_s": self.t - t0, "prior": was, "label": period != k.value,
                      "resume": pv}
        self._write("game_clock_s", rem, c.prov["cap"], event_t=t0, src="scorebug_ocr")
        if period != k.value:
            self._period_step(period, t0, grade=c.prov["cap"], relock=True)

    def _confirm(self, by):
        """The unconfirmed clock is backed: from the next reading it is graded like any reading."""
        pv = self.c.prov
        self._log("latency_report", "game_clock_s", "unconfirmed_step_confirmed", step=pv["kind"], by=by,
                  stood_s=pv["stood_s"], held_s=self.t - pv["t"])
        self.c.prov = None

    def _row_backs_relock(self, period, clock_s, G, src):
        """A scorebook row backs a clock taken by relock when its clock second lies on the track the bug has shown
        since the relock and the track held before cannot have reached that game time: the game clock runs no faster
        than time. The scorebook is an independent sensor. A row about a time the old track can have reached proves
        nothing, and neither does any row when the relocked clock shows an earlier game time (a replayed bug)."""
        c, pv, tol = self.c, self.c.prov, self.spec.P["clock_tolerance_s"]
        if pv is None or pv["kind"] != "jump" or pv["prior"] is None or c.read is None or period != self.period.value \
                or self.period.grade == QUARANTINED:
            return
        pr = pv["prior"]
        on_track = self.clock_est() - tol <= clock_s <= pv["hi"] + tol
        out_of_reach = G > self.spec.game_time(pr["period"], pr["read"]) + (self.t - pr["read_t"]) + tol
        if on_track and out_of_reach:
            self._confirm(src)

    def _clock_read(self, period, rem):
        P, c, t, k = self.spec.P, self.c, self.t, self.period
        need, tol = P["scorebug_up_after_reads"], P["clock_tolerance_s"]
        if not k.locked:                                         # the first label of the game: SNAP_AND_LOG
            if k.value != period:                                # a single label is provisional; another one replaces it
                self._period_step(period, t, grade="inferred", first=True)
                k.label_n, c.read, c.pending = 1, None, None
                c.recent.clear()
            else:
                k.label_n += 1
                k.locked = k.label_n >= need
        kind = self._classify(period, rem)
        if kind and self._is_return(kind, period, rem):          # not the unconfirmed clock: the track held before it
            kind = "back"
            c.prov["stood_s"] = 0.0                              # the unconfirmed clock is contested: it stands anew
        taken = bool(kind)
        if kind:
            p = c.pending
            ok = p is not None and p["kind"] == kind and p["period"] == period and t - p["t"] <= need * P["scorebug_down_after_s"] \
                and p["rem"] - (t - p["t"]) - tol <= rem <= p["rem"] + tol
            n, t0, rem0 = (p["n"] + 1, p["t0"], p["rem0"]) if ok else (1, t, rem)
            c.pending = {"kind": kind, "period": period, "rem": rem, "t": t, "n": n, "t0": t0, "rem0": rem0}
            reads = P["clock_upward_confirm_reads"] if kind == "up" else need
            wait = P["clock_relock_after_s"] if kind == "jump" else P["replay_guard_s"]   # FREEZE_ON_REPLAY: held back
            if n < reads or t - t0 < wait:
                self.counts["rejected_reads"] += 1            # an odd read is a misread until it persists
                return
            if kind == "up":                                  # R-IV-05: an official correction, logged, not an error
                self._log("state_corrections", "game_clock_s", "official_clock_correction", old=self.clock_est(), new=rem)
                self._write("game_clock_s", rem, self._capped("observed"), event_t=t0, src="scorebug_ocr")
            elif kind == "fast":                              # taken, but a claim only: nothing but itself backs it
                self._log("latency_report", "game_clock_s", "clock_fell_faster_than_time", old=self.clock_est(), new=rem)
                self._hold_unconfirmed("fast", t0, rem0)
            elif kind == "period":                            # on an unconfirmed clock the new label is no better than it
                self._period_step(period, t0, first_rem=rem,
                                  grade=self._capped("observed") if c.prov is not None and c.prov["label"] else "observed")
                c.read = None
            elif kind == "back":                              # the unconfirmed step did not stand: the old track is back
                self._withdraw(period, rem, t0)
                c.read = None
            else:                                             # the bug has shown another clock for clock_relock_after_s
                self._log("state_corrections", "game_clock_s", "relock_after_persistent_reading",
                          old_period=k.value, old=self.clock_est(), new_period=period, new=rem, persisted_s=t - t0,
                          grade="carried")
                self._write("game_clock_s", rem, "carried", event_t=t0, src="scorebug_ocr")
                self._hold_unconfirmed("jump", t0, rem0)
                if period != k.value:                         # the label comes with the clock: no better than the clock
                    self._log("scoreboard_flags", "period", "period_label_jump", old=k.value, new=period)
                    self._period_step(period, t0, grade=QUARANTINED if abs(period - k.value) > 1 else "carried", relock=True)
                c.read = None
            c.recent.clear()
        c.pending = None
        away = c.read is None or self._gap(c.read_t) or c.reads == 0   # reads is 0 after a replay, a break, a lost stream
        if away and c.read is not None:
            est, grade = self.clock_est(), self._clock_grade()
            self.counts["returns"] += 1
            if abs(rem - est) > P["snap_log_tolerance_s"]:        # logged whatever the grade was
                self.counts["return_misses"] += 1
                self._log("latency_report", "game_clock_s", "snap_miss", held=round(est, 1), seen=rem,
                          miss_s=round(rem - est, 1), age_s=t - c.read_t, grade=grade)
        prev_t = c.read_t
        consecutive = c.read is not None and not away and t - prev_t <= P["scorebug_down_after_s"]
        c.reads = c.reads + 1 if consecutive else 1
        pv = c.prov
        if pv is not None and not taken:                         # one more reading of the unconfirmed clock
            if c.read is not None and t - prev_t <= need * P["scorebug_down_after_s"]:
                pv["stood_s"] += t - prev_t                      # only time in which it was read counts
                pv["stood_max_s"] = max(pv["stood_max_s"], pv["stood_s"])
            if pv["stood_s"] >= pv["after"]:
                self._confirm("standing")
        self._flag_from_readings(rem)
        c.read, c.read_t, c.anchor, c.anchor_t, c.seen_t, c.base_t, c.frozen_at = rem, t, rem, t, t, t, None
        c.recent.append((t, rem))
        c.floor = self._capped("inferred" if c.reads < need else "observed")
        if c.prov is None or c.prov["cap"] != "carried":         # a clock held without a claim places no scorebook row in time
            self.hist_G.append(self.spec.game_time(period, rem))
            self.hist_t.append(t)
        k.obs_t, k.bug_t, k.frozen = t, t, False                 # the label was read with the clock
        if k.grade != QUARANTINED:
            if c.prov is not None and c.prov["label"]:           # a label read with an unconfirmed clock is no better than it
                k.grade = k.floor = self._capped("inferred" if c.reads < need or not k.locked else "observed")
            elif k.locked and c.reads >= need:
                k.grade = k.floor = "observed"
            elif self.spec.rank[self.spec.worst(k.grade, k.floor)] > self.spec.rank["inferred"]:
                k.grade = k.floor = "inferred"                   # the first reading after a gap (SNAP_AND_LOG)

    def _capped(self, grade):
        """The grade a reading gives while the clock is an unconfirmed step: never better than the cap of the step."""
        pv = self.c.prov
        return grade if pv is None else self.spec.worst(grade, pv["cap"])

    def _flag_from_readings(self, rem):
        """The running flag from the digits. The new reading is set against the last reading that shows another
        value or is at least one display step old, so the reading rate does not matter (R-SY-01 asks two readings per
        second and more near a change). A pair that cannot decide refreshes nothing. A pair whose first reading is
        older than the last cue does not overrule the cue: the digits describe the time before it."""
        P, c, t = self.spec.P, self.c, self.t
        window = P["scorebug_up_after_reads"] * P["scorebug_down_after_s"]   # at most one missed second between the two
        while c.recent and t - c.recent[0][0] > window:
            c.recent.popleft()
        if c.frozen_at is not None:
            return
        step = P["clock_tolerance_s"] if rem >= P["clock_tenths_below_s"] else P["clock_tenths_step_s"]   # one display step
        ref = next(((rt, rr) for rt, rr in reversed(c.recent) if rr != rem or t - rt >= step - 1e-9), None)
        if ref is None:
            if not c.recent and c.read is not None:
                c.running, c.run_grade, c.run_floor = None, UNKNOWN, UNKNOWN   # after a longer gap the flag is unknown until re-read
            return
        gone, fell = t - ref[0], ref[1] - rem
        ran = min(gone, 1.0) / 2                                   # half the time between the readings, at most 0.5 s
        running = True if fell >= max(ran, step / 2) else False if gone >= step - 1e-9 else None
        if running is None or (c.cue_t is not None and c.cue_t > ref[0]):
            return
        g = self._capped("observed")                             # digits of an unconfirmed clock give no better flag
        if running != c.running:
            self._write("game_clock_running", "running" if running else "stopped", g, event_t=t, src="scorebug_ocr")
        c.running, c.run_seen_t, c.run_grade, c.run_floor = running, t, g, g

    def _period_step(self, period, t0, grade="observed", src="scorebug_ocr", first=False, first_rem=None, relock=False):
        """The period takes a new number. first: the first label of the game (provisional until read twice).
        first_rem: the clock of the first reading of the new period - below the period length means the start was
        not seen, and its instant is then no earlier than the reading minus the game time already played."""
        k, spec = self.period, self.spec
        k.value, k.grade, k.floor, k.obs_t, k.known_at, k.src = period, grade, grade, self.t, self.t, src
        k.frozen, k.agree = False, ({"pbp"} if src in SCOREBOOK else {"bug"})
        if grade != QUARANTINED:
            k.good = period
        if not first:
            k.locked = True
        self.c.running, self.c.run_grade, self.c.run_floor = None, UNKNOWN, UNKNOWN   # a new period starts with the flag unread
        event_t = t0
        if first_rem is not None and not first and first_rem < spec.period_len(period) - spec.P["clock_tolerance_s"]:
            event_t = self.t - (spec.period_len(period) - first_rem)   # first_rem is the reading of this instant
            self._log("latency_report", "period", "period_start_not_seen", period=period, clock_at_first_reading=first_rem,
                      start_no_earlier_than=event_t)
        self._write("period", period, grade, event_t=event_t, src=src)
        if period == 2 and not first and not relock:             # team fouls return to 0 for the second half (R-IV-09)
            for c in self.k.values():
                if c.kind == "team_fouls" and c.value is not None:
                    c.value, c.grade, c.floor, c.src, c.agree, c.cand, c.cand_n = 0, "inferred", "inferred", "rule", set(), None, 0
                    c.good, c.brk_seen, c.reads, c.whistle = 0, False, 0, False   # the half time is over for this count
                    self._write(c.name, 0, "inferred", event_t=event_t, src="rule")

    def _cue(self, what, value=None):
        """Rule CUE_RECKON. A cue observes the flag (or the reset), not the clock value: the reckoning is
        re-anchored at the cue and the carried limit counts from it. The inferred limit of the value still counts
        from the last READING (the replay harness does not support restarting it at a cue)."""
        c, sc = self.c, self.sc
        if what == "shot_reset":
            if sc.read is not None:
                sc.anchor, sc.anchor_t, sc.seen_t, sc.base_t, sc.watch_cue = float(value), self.t, self.t, self.t, True
                self.sc_ref = self.clock_est(c)
            return
        if c.read is None:
            return
        est, running = self.clock_est(), what == "start"
        if what == "stop":                                       # a whistle of unknown cause: a foul or a timeout may follow
            G = self._G_now()
            for k in self.k.values():
                k.whistle, k.whistle_G = True, G
        if running != c.running:
            self._write("game_clock_running", "running" if running else "stopped", "inferred", event_t=self.t, src="cue")
        c.anchor, c.anchor_t, c.seen_t, c.running, c.run_seen_t, c.cue_t = est, self.t, self.t, running, self.t, self.t
        c.run_grade = c.run_floor = "inferred"                   # the cue observes the flag; the digits confirm it

    def _running_now(self):
        """Value and grade of the running flag at this instant, before the floor. Its limits count from the pair of
        readings or the cue that last set it (CUE_RECKON), never from the return of a freeze."""
        P, c, t = self.spec.P, self.c, self.t
        if c.running is None:
            return UNKNOWN, UNKNOWN
        value = "running" if c.running else "stopped"
        if self._frozen():
            return value, "carried"
        if c.running and self._bug_away(c.read_t) and max(0.0, c.read - (t - c.read_t)) <= 0.0:
            return UNKNOWN, UNKNOWN                              # the clock cannot run past 0 (Rule 5-7.3)
        age = t - c.run_seen_t
        if c.run_grade == "observed" and not self._bug_away(c.read_t) and age <= P["scorebug_down_after_s"]:
            return value, "observed"
        if age <= P["running_flag_inferred_max_s"]:
            return value, self.spec.worst(c.run_grade, "inferred")
        return (value, "carried") if age <= P["clock_carried_max_s"] else (UNKNOWN, UNKNOWN)

    def _running_state(self):
        value, g = self._running_now()
        if value == UNKNOWN:
            return UNKNOWN, UNKNOWN
        g = self.spec.worst(g, self.c.run_floor)
        return (UNKNOWN, UNKNOWN) if g == UNKNOWN else (value, g)

    # ----------------------------------------------------------------------------------------------- shot clock
    def _shot_read(self, value):
        """A shot-clock reading. Outside 0 to a full period it is refused. Next to an accepted reading it must tick
        like a clock or be a reset (Rule 2-11.6: to a full period or to the offensive-rebound value); any other step
        needs scorebug_up_after_reads agreeing readings. The first reading after a gap is inferred (SNAP_AND_LOG)."""
        P, sc, t = self.spec.P, self.sc, self.t
        v, need, tol = float(value), P["scorebug_up_after_reads"], P["clock_tolerance_s"]
        full = P["max_dwell.shot_clock_period"]
        if not 0.0 <= v <= full:
            self.counts["rejected_shot_reads"] += 1
            self._log("latency_report", "shot_clock_s", "reading_out_of_range", seen=v)
            return
        gap = sc.read is None or self._gap(sc.read_t) or sc.reads == 0
        if not gap:
            odd = v < sc.read - (t - sc.read_t) - tol or (v > sc.read + 0.5 and v not in (full, self.spec.shot_reset_s))
            if odd:
                p = sc.pending
                ok = p is not None and t - p["t"] <= need * P["scorebug_down_after_s"] and p["v"] - (t - p["t"]) - tol <= v <= p["v"] + 0.5
                sc.pending = {"v": v, "t": t, "n": p["n"] + 1 if ok else 1}
                if sc.pending["n"] < need:
                    self.counts["rejected_shot_reads"] += 1
                    return
                self._log("latency_report", "shot_clock_s", "odd_step_confirmed", old=sc.read, new=v)
        sc.pending = None
        sc.reads = 1 if gap else sc.reads + 1
        sc.read, sc.read_t, sc.anchor, sc.anchor_t, sc.seen_t, sc.base_t = v, t, v, t, t, t
        sc.floor, sc.watch_cue, sc.frozen_at = ("observed" if sc.reads >= need else "inferred"), False, None
        self.sc_ref = self.clock_est(self.c)

    def _shot_grade_now(self):
        P, sc, t = self.spec.P, self.sc, self.t
        if not self._bug_away(sc.read_t) and not self._frozen():
            return "observed" if sc.reads >= P["scorebug_up_after_reads"] else "inferred"
        carried = "carried" if t - sc.seen_t <= P["shot_clock_carried_max_s"] else UNKNOWN
        if t - sc.base_t > P["max_dwell.shot_clock_period"] and not self.brk:
            return UNKNOWN                                       # MAX_DWELL: no control outlasts the shot clock (it is stopped in a break)
        if self._frozen():
            return "carried"
        # slot unreadable while the game clock is read: FOLLOW_FIELD; whole bug away: DEAD_RECKON. One horizon,
        return "inferred" if t - sc.read_t <= P["shot_clock_inferred_max_s"] else carried   # counted from the last READING

    def _shot_state(self):
        sc = self.sc
        if sc.read is None:
            return UNKNOWN, UNKNOWN
        g = self.spec.worst(self._shot_grade_now(), sc.floor)
        if g == UNKNOWN:
            return UNKNOWN, UNKNOWN
        seen = not self._bug_away(sc.read_t) and not self._frozen()
        return (sc.read if seen else self.clock_est(sc)), g

    # ------------------------------------------------------------------------------------------------- counters
    def _video_time_of(self, period, clock_s):
        """Video time at which the bug clock showed this game-clock second; None if it was not read then."""
        if period is None or clock_s is None or not self.hist_G:
            return None
        G = self.spec.game_time(period, clock_s)
        i = bisect.bisect_left(self.hist_G, G - 1e-6)
        if i >= len(self.hist_G) or abs(self.hist_G[i] - G) > 2 * self.spec.P["clock_tolerance_s"]:
            return None
        return self.hist_t[i]

    def _set(self, k, value, grade, src, event_t=None, supersedes=None, G=None):
        k.recent.append((k.value, k.known_at))
        if src in ("scorebug_ocr",) + SCOREBOOK and k.value is not None:
            k.last_step = {"before": k.good if k.grade == QUARANTINED and k.good is not None else k.value, "value": value,
                           "seen_t": k.cand_t if src == "scorebug_ocr" and k.cand_t is not None else self.t, "src": src}
        k.value, k.grade, k.floor, k.src, k.known_at, k.val_G = value, grade, grade, src, self.t, G
        if grade != QUARANTINED:
            k.good = value
        k.change_t = event_t if event_t is not None else self.t
        return self._write(k.name, value, grade, event_t=event_t, supersedes=supersedes, src=src)

    def _last_id(self, k):
        rows = self.history.get(k.name) or []
        return rows[-1]["id"] if rows else None

    def _counter_read(self, k, v):
        P, t, rank = self.spec.P, self.t, self.spec.rank
        gap = self._gap(k.bug_t) or k.frozen
        k.bug_t, k.bug_raw = t, v
        if k.kind == "team_fouls" and k.value is not None and k.value >= P["team_foul_bug_cap"] and v >= P["team_foul_bug_cap"]:
            k.cand, k.cand_n = None, 0                           # the bug stops counting at its cap: from here it can
            k.windows = [w for w in k.windows if w["by"] != "pbp_feed"]   # neither contradict nor confirm the count,
            k.book_hold, k.hold_flagged = None, False            # so no window waits for it and no flag is raised
            return
        open_w = [w for w in k.windows if t <= w["deadline"]]
        if v == k.value:
            self._agreeing_read(k, v, gap)
            return
        k.reads = 0
        if open_w and any(v == w["before"] for w in open_w):
            return                                               # the bug has not caught up yet: expected inside the window
        if k.book_hold is not None and (v - k.book_hold) * (STEPS[k.kind][0]) < 0:
            if not k.hold_flagged:                               # AUTHORITY: scorebook > bug; the raw reading stays
                self._log("scoreboard_flags", k.name, "bug_differs_from_scorebook", bug=v, scorebook=k.book_hold)
                k.hold_flagged = True
            return
        if k.cand == v:
            k.cand_n += 1
        else:
            k.cand, k.cand_n, k.cand_t, k.cand_gap = v, 1, t, gap or k.value is None
        if self._cand_due(k) is not None and self._cand_due(k) <= t:
            self._apply_candidate(k)

    def _agreeing_read(self, k, v, gap, reads=1, seen_t=None):
        """The bug shows the value the fuser holds. `reads` readings showed it (a candidate that waited for the replay
        guard brings its own count); seen_t is when the bug first showed it."""
        P, t, rank = self.spec.P, self.t, self.spec.rank
        k.cand, k.cand_n, k.obs_t, k.whistle, k.frozen, k.obs_G = None, 0, t, False, False, self._G_now()
        k.reads = reads if gap else k.reads + reads
        closed = False
        for w in [w for w in k.windows if w["value"] == v]:
            self._log("latency_report", k.name, "confirmed_by_bug", lag_s=(t if seen_t is None else seen_t) - w["t"], by=w["by"])
            k.windows.remove(w)
            k.agree.add({"cv_events": "cv", "pbp_feed": "pbp"}[w["by"]])
            closed = True                                        # two independent sensors show the same change
        sign = STEPS[k.kind][0]
        k.windows = [w for w in k.windows if (w["value"] - v) * sign > 0]   # the bug reached or passed them
        if k.book_hold is not None and (v - k.book_hold) * sign >= 0:
            k.book_hold, k.hold_flagged = None, False
        k.agree.add("bug")
        if k.grade == QUARANTINED:
            return                                               # the bug repeating itself does not lift a quarantine
        if closed or k.reads >= P["scorebug_up_after_reads"]:
            k.grade = k.floor = "confirmed" if len(k.agree) >= 2 else "observed"
        elif rank[self.spec.worst(k.grade, k.floor)] > rank["inferred"]:
            k.grade = k.floor = "inferred"                       # SNAP_AND_LOG: the first reading after a gap

    def _cand_due(self, k):
        """When a new bug value may be taken: after scorebug_up_after_reads agreeing readings (one read is an
        animation or a misread) and not before the replay detector has had replay_guard_s to object."""
        P = self.spec.P
        if k.cand is None or k.cand_n < P["scorebug_up_after_reads"]:
            return None
        return k.cand_t + P["replay_guard_s"]

    def _apply_candidate(self, k):
        t, v = self.t, k.cand
        if v == k.value:                                         # CV or the feed wrote this value while the readings
            self._agreeing_read(k, v, gap=True, reads=k.cand_n, seen_t=k.cand_t)   # waited for the replay guard
            return
        old, first = k.value, k.value is None
        base = k.good if k.grade == QUARANTINED and k.good is not None else old   # judged against the last good value
        step = None if first else v - base
        sign, allowed = STEPS[k.kind][0], STEPS[k.kind]
        event_t = k.cand_t - (self.spec.P["make_to_bug_p50_s"] if k.kind == "score" else 0.0)
        grade = "observed"
        cv_open = [w for w in k.windows if w["by"] == "cv_events"]
        if cv_open:                                              # CV and the board disagree: the board wins the value live
            self._log("scoreboard_flags", k.name, "cv_make_differs_from_board", cv=old, board=v)
            self._log("cv_events_unmatched", k.name, "make_not_on_board", cv=old, board=v)
            k.windows = [w for w in k.windows if w["by"] != "cv_events"]
        elif not first and k.cand_gap:
            if k.grade != UNKNOWN:
                self._log("latency_report", k.name, "changed_while_hidden", held=old, seen=v, age_s=t - (k.obs_t or t))
            # a fall, or over a break a change the break itself cannot make (the score never moves in a break;
            # a charged timeout or a foul called before it is the event, not a correction)
            if step * sign < 0 or (k.brk_seen and (k.kind == "score" or step not in allowed)):
                self._log("state_corrections", k.name, "correction_seen_on_return", old=old, new=v)
        elif not first and step == 0:                            # back at the last good value: the odd reading did not stand
            self._log("latency_report", k.name, "quarantine_left", dropped=old, value=v)
        elif not first and step not in allowed:                  # R-IV-04: held out for one read, then a candidate
            self._log("scoreboard_flags", k.name, "implausible_step", old=base, new=v)
            if (v - old) * sign < 0:
                self._log("state_corrections", k.name, "correction_candidate", old=old, new=v)
            if k.kind == "score" and -step not in allowed:       # not a signed correction either: QUARANTINE
                grade = QUARANTINED
        k.agree, k.obs_t, k.cand, k.cand_n, k.whistle, k.frozen, k.brk_seen = {"bug"}, t, None, 0, False, False, False
        k.reads = self.spec.P["scorebug_up_after_reads"]
        k.obs_G = self._G_now()
        self._set(k, v, grade, "scorebug_ocr", event_t=event_t, G=k.obs_G)

    def _counter_grade_now(self, k):
        """The grade the dropout rules of the field give now, before the floor. It rises only in _counter_read / _pbp."""
        P, t, worst = self.spec.P, self.t, self.spec.worst
        g = k.grade
        if g == QUARANTINED:
            return g                                             # aside: only an agreeing authority or a review lifts it
        away = self._bug_away(k.bug_t)
        fed = self.feed_healthy() and k.name in self.feed_fields
        if k.frozen or self._frozen():
            g = worst(g, "carried")                              # FREEZE_ON_REPLAY / FREEZE_ON_BREAK, until re-read
        elif self.stream_lost():
            if not fed:
                g = worst(g, "carried")                          # D5: no picture - nothing watches; carried unless the feed is healthy
        elif away and k is self.period:
            lo = None if self.c.read is None else self.c.read - (t - self.c.read_t)
            g = worst(g, "inferred" if lo is not None and lo > 0 else "carried")   # the period cannot have ended
        elif away and k.kind == "score":
            if not self.rim_watch:                               # nothing watching the rim: carried at once
                g = worst(g, "carried")
        elif away:                                               # team fouls, timeouts: the feed is the change detector
            if k.whistle:
                g = worst(g, "carried")                          # a whistle of unknown cause: the count may be one off until its row or a bug reading
            elif fed:
                pass                                             # HOLD_UNTIL_EVENT: the feed would show a change
            elif self.audio and k.obs_t is not None and t - k.obs_t <= P["no_whistle_inferred_max_s"]:
                g = worst(g, "inferred")                         # no whistle heard: no foul, no timeout (a claim, so it has a limit)
            else:
                g = worst(g, "carried")
        return g

    def _counter_state(self, k):
        """Value, grade and age now."""
        if k.value is None:
            return UNKNOWN, UNKNOWN, None
        g = self.spec.worst(self._counter_grade_now(k), k.floor)
        age = 0.0 if k.obs_t is None else self.t - k.obs_t
        return k.value, g, age

    def stale(self, name):
        """A carried counter older than counter_stale_after_s is marked stale (it stays carried)."""
        k = self.period if name == "period" else self.k[name]
        v, g, age = self._counter_state(k)
        return g == "carried" and age is not None and age > self.spec.P["counter_stale_after_s"]

    def _cv_make(self, m):
        P = self.spec.P
        k = self.k[m["field"]]
        if k.value is None:
            return
        make_t, ls, w = m["t"] - P["cv_make_confirm_s"], k.last_step, P["make_confirm_window_s"]
        if ls is not None and ls["value"] == k.value and k.src == ls["src"] and ls["value"] - ls["before"] == m["points"] \
                and make_t - w <= ls["seen_t"] <= make_t + w:    # the make time is an estimate: the window is used both ways
            # the bug (or the feed) already shows this make: it is the same basket, not a second one (CONFIRM_WINDOW)
            k.agree.add("cv")
            if k.grade != QUARANTINED:
                k.grade = k.floor = "confirmed"
            self._log("latency_report", k.name, "make_already_on_board", by=ls["src"], lag_s=ls["seen_t"] - make_t)
            return
        before = k.value
        k.agree = {"cv"}
        self._set(k, before + m["points"], "inferred", "cv_events", event_t=make_t, G=self._G_now())
        k.windows.append({"value": k.value, "t": m["t"], "deadline": m["t"] + P["make_confirm_window_s"],
                          "by": "cv_events", "before": before})

    def _pbp(self, m):
        P, t = self.spec.P, self.t
        self.last_feed_t = t
        G = None if m.get("period") is None or m.get("clock_s") is None else self.spec.game_time(m["period"], m["clock_s"])
        if G is not None:
            self._row_backs_relock(m["period"], m["clock_s"], G, "pbp_final" if m.get("final") else "pbp_feed")
        if G is not None:                                        # the scorebook has passed this game second: a whistle
            for kk in self.k.values():                           # before it has its row by now, or was no foul
                if kk.whistle and kk.name in self.feed_fields and kk.whistle_G is not None and G > kk.whistle_G + P["clock_tolerance_s"]:
                    kk.whistle = False
        X, src = m["value"], "pbp_final" if m.get("final") else "pbp_feed"
        event_t = self._video_time_of(m.get("period"), m.get("clock_s"))
        if m["field"] == "period":
            return self._pbp_period(X, src, event_t)
        k = self.k.get(m["field"])
        if k is None:
            return
        sign = STEPS[k.kind][0]
        later_row = G is not None and (k.book_G is None or G > k.book_G)
        slack = 2 * P["clock_tolerance_s"] + P["replay_guard_s"] + P["cv_make_confirm_s"]
        not_older = G is not None and (k.val_G is None or G >= k.val_G - slack)   # the row is about now, not about the past
        window = P["foul_to_bug_window_s"] if k.kind == "team_fouls" else P["pbp_to_bug_window_s"]
        newer = G is not None and (k.obs_G is None or G >= k.obs_G)   # the row tells of a time the state has not seen
        if k.value is None:
            k.agree, k.book_G, k.obs_G = {"pbp"}, G, G
            self._set(k, X, "observed", src, event_t=event_t, G=G)
        elif X == k.value:
            k.agree.add("pbp")
            k.book_G = G if later_row else k.book_G
            fresh_bug = "bug" in k.agree and not self._bug_away(k.bug_t)
            if k.grade == QUARANTINED:                           # the authority agrees with the value held aside
                if k.good is not None and (X - k.good) * sign < 0:   # the published value falls: a correction, with its row
                    self._log("state_corrections", k.name, "correction_confirmed_by_scorebook", old=k.good, new=X)
                k.grade = k.floor = "observed"
                k.good, k.obs_t, k.obs_G = k.value, t, G
                self._log("latency_report", k.name, "quarantine_left", by=src, value=X)
            if fresh_bug or "cv" in k.agree:
                k.grade = k.floor = "confirmed"
            elif self.spec.rank[self.spec.worst(self._counter_grade_now(k), k.floor)] > self.spec.rank["observed"] \
                    and not self._frozen() and newer and k.obs_G is not None:
                k.grade = k.floor = "observed"                   # observed from the feed alone: the row is about a
                k.obs_t, k.obs_G = t, G                          # game time after the last observation of the value
            k.windows = [w for w in k.windows if w["by"] != "cv_events"]
            self._log("latency_report", k.name, "confirmed_by_feed", lag_s=None if event_t is None else t - event_t)
        elif k.src in SCOREBOOK and (X - k.value) * sign < 0 and (
                (later_row and k.book_G is not None) or (src == "pbp_final" and k.src == "pbp_feed" and (G is None or k.book_G is None or G >= k.book_G))):
            self.version += 1                                    # LATE_CORRECTION: the scorebook corrected itself
            self._log("state_corrections", k.name, "scorebook_row_corrected", old=k.value, new=X)
            k.agree, k.windows, k.obs_t, k.book_G, k.book_hold, k.hold_flagged, k.obs_G = {"pbp"}, [], t, G, None, False, G
            self._set(k, X, "observed", src, event_t=event_t, supersedes=self._last_id(k), G=G)
        elif any(v == X for v, _ in k.recent):
            pass                                                 # an older row: the state already passed this value
        elif (X - k.value) * sign > 0:                           # news: the scorebook is ahead of the fused value
            bug_shows_other = not self._bug_away(k.bug_t) and k.bug_raw is not None and k.bug_raw != X and not self._frozen()
            closed = event_t is None or t >= event_t + window
            before = k.value
            k.book_G = G if later_row else k.book_G
            k.book_hold, k.hold_flagged = None, False            # the scorebook moved: an older hold is over
            if k.kind in ("team_fouls", "timeouts_left") and k.whistle and \
                    (G is None or k.whistle_G is None or G >= k.whistle_G - P["clock_tolerance_s"]):
                for kk in self.k.values():                       # the whistle has its row: no count waits for it now
                    kk.whistle = False
            if bug_shows_other and closed:                       # AUTHORITY: scorebook > bug; a new version, a flag
                self.version += 1
                self._log("scoreboard_flags", k.name, "bug_differs_from_scorebook", bug=k.bug_raw, scorebook=X)
                k.agree, k.book_hold, k.hold_flagged = {"pbp"}, X, True
                self._set(k, X, "observed", src, event_t=event_t, supersedes=self._last_id(k), G=G)
            else:
                k.agree = {"pbp"}
                self._set(k, X, "observed", src, event_t=event_t, G=G)
                k.windows.append({"value": X, "t": t, "deadline": max(t, (event_t if event_t is not None else t) + window),
                                  "by": "pbp_feed", "before": before})
            k.obs_t, k.obs_G = t, G
        elif k.src == "cv_events" and not_older and k.val_G is not None:
            self.version += 1                                    # LATE_CORRECTION: the scorebook overrules a CV value
            self._log("cv_events_unmatched", k.name, "cv_value_overruled_by_scorebook", cv=k.value, scorebook=X)
            k.agree, k.windows, k.obs_t, k.book_G, k.obs_G = {"pbp"}, [], t, G, G
            self._set(k, X, "observed", src, event_t=k.change_t, supersedes=self._last_id(k), G=G)   # CV keeps the instant
        else:                                                    # a row about an earlier game time, or with no usable time:
            self._log("latency_report", k.name, "late_row_not_applied", row_value=X, held=k.value, src=src)   # it may fill history, never the live value

    def _pbp_period(self, X, src, event_t):
        """A period row of the scorebook. It takes the same road as a label of the bug (_period_step), so the
        team fouls are reset and the clock of the new period is read as a first reading, not as a correction."""
        k = self.period
        if k.value is None or X == k.value + 1:
            self._period_step(X, event_t if event_t is not None else self.t, src=src)
            self.c.read, self.c.pending = None, None
            self.c.recent.clear()
        elif X == k.value:
            k.agree.add("pbp")
            if k.grade == QUARANTINED:
                k.grade = k.floor = "observed"
                k.good = k.value
            elif "bug" in k.agree and not self._bug_away(k.bug_t) and k.locked:
                k.grade = k.floor = "confirmed"
        else:
            self._log("latency_report", "period", "late_row_not_applied", row_value=X, held=k.value, src=src)

    # ------------------------------------------------------------------------------------------------ main loop
    def advance(self, t, frame=True, _rec=True):
        """Move time on to t; apply what only time does (guards, windows, heartbeats), each at its own instant."""
        if self.t is not None and t < self.t:
            raise ValueError("messages must be fed in time order")
        if _rec and self.calls is not None:
            self.calls.append(("advance", t, frame))
        P = self.spec.P
        if frame:
            if self.lost:
                self._stream_back()
            self.last_frame_t = t
        due = [(m["t"] + P["replay_guard_s"], i, "make", m) for i, m in enumerate(self.pending_makes) if t >= m["t"] + P["replay_guard_s"]]
        for i, k in enumerate(self.k.values()):
            d = self._cand_due(k)
            if d is not None and d <= t:
                due.append((d, 1000 + i, "cand", k))
        for d, _i, what, x in sorted(due, key=lambda e: e[:2]):   # known when the guard has passed, not when we look
            self.t = max(d, self.t if self.t is not None else d)
            self._settle()
            if what == "make":
                self.pending_makes.remove(x)
                self._cv_make(x)
            elif not self._frozen():
                self._apply_candidate(x)
        self.t = t
        self._settle()
        for k in list(self.k.values()) + [self.period]:
            for w in [w for w in k.windows if t > w["deadline"]]:   # CONFIRM_WINDOW closed without its confirmation
                visible = not self._bug_away(k.bug_t) and not self._frozen()
                if w["by"] == "cv_events":                       # flag once; the value stays provisional (inferred)
                    self._log("scoreboard_flags", k.name, "make_not_confirmed_in_window", value=w["value"], bug_visible=visible)
                    w["deadline"], w["before"] = float("inf"), None   # from now a bug reading can overrule it
                elif w["value"] != k.value:
                    k.windows.remove(w)                          # the state has moved on from this value
                else:                                            # a scorebook value the bug never showed
                    if visible and k.bug_raw != w["value"] and not k.hold_flagged:
                        self._log("scoreboard_flags", k.name, "bug_differs_from_scorebook", bug=k.bug_raw, scorebook=w["value"])
                        k.hold_flagged = True
                    k.book_hold = w["value"]                     # AUTHORITY: the bug may not pull the value back
                    k.windows.remove(w)

    def feed_msg(self, m):
        """One sensor message. (Named feed_msg because `feed` is the play-by-play feed flag.)"""
        if self.calls is not None:
            self.calls.append(("msg", m["t"], dict(m)))
        self.advance(m["t"], _rec=False)
        kind = m["kind"]
        if kind == "meta":
            self._meta(m)
        elif kind == "human":
            self._human(m)
        elif kind == "pbp":
            self._pbp(m)
        elif self._frozen() and kind in ("bug", "cv_make", "cue"):
            self.raw_ignored += 1                                # FREEZE_ON_REPLAY: stored raw, never used
            self._log("latency_report", m.get("field", kind), "ignored_in_freeze", what=kind, level=self.level())
        elif kind == "bug":
            if m.get("period") is not None and m.get("clock_s") is not None:
                self._clock_read(m["period"], float(m["clock_s"]))
            if m.get("shot_s") is not None:
                self._shot_read(m["shot_s"])
            for name, k in self.k.items():
                if m.get(name) is not None:
                    self._counter_read(k, m[name])
        elif kind == "cue":
            self._cue(m["what"], m.get("value"))
        elif kind == "cv_make":
            self.pending_makes.append(m)                         # held back for replay_guard_s

    def _meta(self, m):
        what, on = m["what"], bool(m["on"])
        if what in ("replay", "break"):
            was = self._frozen()
            if on and not was:                                   # freeze: every game-state field holds its value
                for c in (self.c, self.sc):
                    if c.anchor is not None:
                        c.anchor, c.anchor_t, c.frozen_at = self.clock_est(c), self.t, self.t
                    c.pending = None                             # a step still inside the replay guard is dropped
                    c.recent.clear()
                if self.sc.anchor is not None:
                    self.sc_ref = self.clock_est(self.c)
                dropped = [p for p in self.pending_makes if p["t"] >= self.t - self.spec.P["replay_guard_s"]]
                for p in dropped:                                # the replay detector objected inside the guard
                    self.pending_makes.remove(p)
                    self.raw_ignored += 1
                    self._log("latency_report", p["field"], "ignored_in_freeze", what="cv_make", level="D3_replay")
            if what == "break" and on and not self.brk and self.c.read is not None:
                c = self.c                                       # Rule 5-11: the clock is stopped in a timeout or an intermission and
                if c.running is not False:                       # stays stopped until the next legal start. Carried, not a claim:
                    self._write("game_clock_running", "stopped", "carried", event_t=self.t, src="rule")   # a frozen picture is a break too
                c.running, c.run_seen_t, c.run_grade = False, self.t, "carried"
                c.run_floor = self.spec.worst(c.run_floor, "carried") if c.run_floor != UNKNOWN else "carried"
            setattr(self, "replay" if what == "replay" else "brk", on)
            if on:
                for k in list(self.k.values()) + [self.period]:
                    k.frozen, k.cand, k.cand_n, k.reads = True, None, 0, 0
                    k.brk_seen = k.brk_seen or what == "break"
            if was and not self._frozen():                       # back: nothing is trusted until it is read again
                for c in (self.c, self.sc):
                    if c.anchor is not None:
                        c.anchor_t, c.frozen_at, c.reads, c.floor = self.t, None, 0, self.spec.worst(c.floor, "carried")
                        c.seen_t = self.t                        # the carried limit of the VALUE counts from the return
                    c.recent.clear()
                if self.c.running is not None:                   # the flag is not re-read by coming back: it stays carried
                    self.c.run_floor = self.spec.worst(self.c.run_floor, "carried")
                if self.sc.anchor is not None:
                    self.sc_ref = self.clock_est(self.c)
                self._log("latency_report", "degradation_level", "reacquire" if what == "break" else "replay_end")
        elif what == "main_camera":
            self.main_camera = self.rim_watch = on
        elif what == "feed":
            self.feed = on
        elif what == "audio":
            self.audio = on

    def _human(self, m):
        """A review answer wins every value (conflict rule of the field); the raw reading stays."""
        f, v = m["field"], m["value"]
        self.version += 1
        if f == "game_clock_s":
            self._log("state_corrections", f, "review_answer", old=self.clock_est(), new=v)
            c = self.c
            c.read, c.read_t, c.anchor, c.anchor_t, c.seen_t, c.base_t, c.floor, c.reads = float(v), self.t, float(v), self.t, self.t, self.t, "observed", 9
            c.pending, c.prov = None, None                       # a review answer backs the clock
            c.recent.clear()
            self._write(f, v, "observed", event_t=self.t, src="human")
            return
        k = self.period if f == "period" else self.k[f]
        self._log("state_corrections", f, "review_answer", old=k.value, new=v)
        k.agree, k.obs_t, k.book_hold, k.obs_G = {"human"}, self.t, v, self._G_now()
        if k is self.period:
            k.locked = True
        self._set(k, v, "observed", "human", event_t=m.get("event_t", self.t), supersedes=self._last_id(k), G=self._G_now())

    def snapshot(self):
        """{field: {"value", "grade", "age_s", "known_at"}}; the clocks also carry the guaranteed interval lo, hi.
        No value is ever None: what cannot be known is the string "unknown". Reading the state changes nothing.
        game_clock_s also says whether it is an unconfirmed step (fast, jump, back; else None). An unconfirmed
        clock has no guaranteed interval: lo and hi are None, because the reading they would start from is not backed."""
        c, t, out = self.c, self.t, {}
        g = self._clock_grade()
        step = None if c.prov is None else c.prov["kind"]
        if c.read is None:
            out["game_clock_s"] = {"value": UNKNOWN, "grade": UNKNOWN, "age_s": 0.0, "known_at": t, "lo": None, "hi": None,
                                   "unconfirmed": step}
        else:
            seen = not self._bug_away(c.read_t) and not self._frozen()
            lo = c.read if seen else max(0.0, c.read - (t - c.read_t))
            est = min(max(self.clock_est(), lo), c.read)
            out["game_clock_s"] = {"value": UNKNOWN if g == UNKNOWN else est, "grade": g, "age_s": t - c.read_t,
                                   "known_at": c.read_t, "lo": None if step else lo, "hi": None if step else c.read,
                                   "unconfirmed": step}
        rv, rg = self._running_state()
        out["game_clock_running"] = {"value": rv, "grade": rg, "age_s": 0.0 if c.run_seen_t is None else t - c.run_seen_t,
                                     "known_at": c.run_seen_t if c.run_seen_t is not None else t}
        sv, sg = self._shot_state()
        out["shot_clock_s"] = {"value": sv, "grade": sg, "age_s": 0.0 if self.sc.read_t is None else t - self.sc.read_t,
                               "known_at": self.sc.read_t if self.sc.read_t is not None else t}
        for name, k in [("period", self.period)] + list(self.k.items()):
            v, kg, age = self._counter_state(k)
            out[name] = {"value": v, "grade": kg, "age_s": age or 0.0, "known_at": k.known_at if k.known_at is not None else t}
        return out
