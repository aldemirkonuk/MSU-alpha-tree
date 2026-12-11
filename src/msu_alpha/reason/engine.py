"""The game reasoning engine: what is certain or countable at every instant of one game.

    engine = load_game(game)                       # a HeldGame, or GameEngine(record, plays)
    engine.on_court("home", (2, 431))              # the five, or the candidates, at 7:11 of the second half
    engine.same_ten_window((2, 431))               # the stretch between two stops in which nobody enters or leaves
    engine.dead_balls((2, 600), (2, 300))          # the stops in a stretch, with what the rows give as their cause
    engine.state((2, 431))                         # score, fouls, timeouts, possession, arrow, bonus
    engine.anchors((2, 460), (2, 400))             # rows that name a player at a clock reading and a place
    engine.unaccounted({"home": [...], "away": [...]}, (2, 431))
    engine.reachable((x, y), dt)                   # where a player can be dt seconds after he was last seen
    engine.contradictions(observations)            # what the vision layer claims against the rules

Time. Every query takes `t`: a pair (period, seconds left on the game clock) or a number (game-clock seconds played
since the tip), or instead `event=i`, the index of a play row in `engine.rows`. A clock reading names a moment of
live play. During a stop the clock stands still while free throws and substitutions happen, so there a clock
reading cannot tell before from after: ask by event index, or take the answer that says so.

Every answer carries its certainty (certain, candidates, unknown) and the rows it rests on (indexes into
`engine.rows`; `engine.rows[i]["id"]` is the lake's event id). Sides are home and away as the fold has them; a team
id of the game record is accepted too.
"""
from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, field

from msu_alpha.reason import anchors as anchors_mod
from msu_alpha.reason import oncourt, windows
from msu_alpha.reason.oncourt import CANDIDATES, CERTAIN, SIDES, UNKNOWN, Lineup
from msu_alpha.reason.params import Params, reach_m
from msu_alpha.reason.statefold import GateFailed, Packs, StateFold, fold_state  # noqa: F401  (part of the API)

COUNTED_FIELDS = ("period", "score_home", "score_away", "team_fouls_home", "team_fouls_away", "timeouts_left_home",
                  "timeouts_left_away", "challenge_available_home", "challenge_available_away")
FLOW_FIELDS = ("possession_team", "team_control", "arrow", "ball_status", "restart_pending", "stoppage",
               "game_clock_running", "flow_state", "period_phase", "possession_seq", "chance_seq")
POSSESSION_BREAKS = ("IV shot by the team without the ball", "IV offensive rebound by the team without the ball",
                     "IV defensive rebound by the team with the ball", "IV turnover by the team without the ball",
                     "POS-01", "POS-02")


@dataclass
class SameTen:
    """A live window: between its two stops nobody enters and nobody leaves."""
    window: int
    period: int
    start_clock_s: int
    end_clock_s: int
    start_elapsed_s: float
    end_elapsed_s: float
    status: str                          # certain: both fives are known; else candidates or unknown
    home: Lineup
    away: Lineup
    opens_after: dict                    # the stop before: index, causes, logged_whistle
    closes_at: dict                      # the stop after
    core: tuple                          # (elapsed from, elapsed to): the part farther than the clock tolerance from both stops
    stint: tuple                         # (first window, last window, elapsed from, elapsed to): the same ten by the rows
    on_boundary: bool = False            # the clock reading asked for is the reading of a stop
    rows: tuple = field(default=(), repr=False)

    @property
    def length_s(self) -> float:
        return self.end_elapsed_s - self.start_elapsed_s


@dataclass
class State:
    """The countable state at one moment, with the rule that set each value."""
    period: int
    clock_s: float
    values: dict                         # field -> value
    changed_by: dict                     # field -> {"ttype", "rule", "row"}: the transition that set it
    certainty: dict                      # field -> certain | inferred | doubt (team fouls after a technical foul:
                                         # the feed does not say whether it counts; possession after a break)
    at_stop: bool = False                # the reading is the reading of a stop: `changing` lists what changes there
    changing: tuple = ()
    rows: tuple = field(default=(), repr=False)


@dataclass
class Unaccounted:
    """For one team: who must be on the court but is not among the locked tracks."""
    side: str
    status: str                          # of the line-up the answer rests on
    locked: tuple                        # the locked players given for this team
    must_be_on: tuple                    # on by the rows, not locked: each of them is somewhere on the court
    may_be_on: tuple                     # candidates not locked
    free_places: int                     # five less the locked players that can be on
    entering_track_can_be: tuple         # must_be_on + may_be_on: a track that enters the frame is one of these
    closed: bool                         # False: it may also be a player the rows do not name here
    impossible: tuple                    # problems: (kind, player or None, text)
    rows: tuple = field(default=(), repr=False)


@dataclass
class Reach:
    """Where a player can be `dt_s` after he stood at `centre`."""
    centre: tuple
    dt_s: float
    radius_m: float
    bounds: tuple                        # (x min, y min, x max, y max) in the court frame: the floor plus a margin
    sources: tuple = ()
    certainty: str = "bound"             # an upper bound from the limits of the pack, not a measurement

    def contains(self, xy, slack_m: float = 0.0) -> bool:
        x, y = xy
        x0, y0, x1, y1 = self.bounds
        return (math.hypot(x - self.centre[0], y - self.centre[1]) <= self.radius_m + slack_m
                and x0 - slack_m <= x <= x1 + slack_m and y0 - slack_m <= y <= y1 + slack_m)


@dataclass
class Contradiction:
    kind: str                            # not_on_court, six_on_court, two_places, too_fast, wrong_team, unknown_player, disqualified
    observations: tuple                  # indexes into the observations given
    text: str
    rows: tuple = ()


class GameEngine:
    """One game. Building it folds the game once; every query after that is a lookup."""

    def __init__(self, record: dict, plays: list, packs: Packs | None = None, params: Params | None = None,
                 code: str = "", fold: StateFold | None = None):
        self.code = code
        self.packs = packs or Packs.load()
        self.params = params or Params.load()
        self.fold = fold or fold_state(record, plays, self.packs)          # raises GateFailed
        self.gate = self.fold.gate
        m = self.fold.machine
        self.half_s, self.extra_s = m.half_length_s, m.extra_period_length_s
        self.rows = self.fold.rows
        self.team_ids = {"home": self.fold.game.get("home_team_id"), "away": self.fold.game.get("away_team_id")}
        self.stops, self.windows, self.row_class, self.row_place = windows.build(
            self.rows, self.fold.transitions, self.half_s, self.extra_s)
        self.tolerance_s = self.params["sub_clock_tolerance_s"]
        self.facts = oncourt.read_facts(self.rows, self.row_place, self.stops, self.tolerance_s, self.half_s,
                                        self.extra_s)
        floor = {s: [p["id"] for p in self.rows[0]["floor"] if p["side"] == s] for s in SIDES}
        starts = [d.index for d in self.stops if d.index > 0 and "period_start" in d.causes
                  and d.index < len(self.windows)]
        breaks = [(k, (starts[n + 1] if n + 1 < len(starts) else len(self.windows)) - 1) for n, k in enumerate(starts)]
        self.lineup = oncourt.lineups(self.facts, len(self.windows), floor, breaks)
        self.player_side = oncourt.player_sides(self.rows)
        source = {r["sourceId"]: r for r in plays}
        self.all_anchors = anchors_mod.build(self.rows, self.row_place, self.stops, source, self.player_side,
                                             self.params, self.half_s, self.extra_s)
        self.attacked_end = anchors_mod.court_mod.attacked_ends(plays)
        self._starts = [w.start_elapsed_s for w in self.windows]
        self._index_transitions()

    # ------------------------------------------------------------------------------------------------ time
    def elapsed(self, t) -> float:
        """A (period, clock) pair or a number of elapsed seconds -> elapsed game-clock seconds."""
        if isinstance(t, (tuple, list)):
            return windows.elapsed_s(int(t[0]), float(t[1]), self.half_s, self.extra_s)
        return float(t)

    @property
    def end_elapsed_s(self) -> float:
        return self.windows[-1].end_elapsed_s if self.windows else 0.0

    def side_of(self, team) -> str:
        if team in SIDES:
            return team
        for side, tid in self.team_ids.items():
            if tid is not None and str(tid) == str(team):
                return side
        raise KeyError(f"not a side or a team of this game: {team!r}")

    def _windows_near(self, e: float, margin: float) -> list:
        """Indexes of the windows that touch [e - margin, e + margin]."""
        return [w.index for w in self.windows if w.start_elapsed_s <= e + margin and w.end_elapsed_s >= e - margin]

    def _window_at(self, e: float) -> tuple:
        """-> (window index, on_boundary). On a stop's reading: the window that starts there (the last window at
        the final horn)."""
        if not self.windows:
            raise ValueError("the game has no live window")
        e = min(max(e, 0.0), self.end_elapsed_s)
        inside = [w.index for w in self.windows if w.start_elapsed_s < e < w.end_elapsed_s]
        if inside:
            return inside[0], False
        starting = [w.index for w in self.windows if w.start_elapsed_s == e and w.length_s > 0]
        if starting:
            return starting[-1], True
        return max(0, bisect_right(self._starts, e) - 1), True

    def _event_windows(self, side: str, event: int) -> list:
        """The window(s) whose line-up can be the one in force at a row."""
        where, k = self.row_place[event]
        if where == "window":
            return [k]
        last = len(self.windows) - 1
        before, after = max(0, k - 1), min(k, last)
        subs = [i for i in self.stops[k].rows if self.rows[i]["ptype"] == "Substitution" and self.rows[i]["side"] == side]
        if k == 0:
            return [0]
        if not subs or event < subs[0]:
            return [before]
        if event > subs[-1]:
            return [after]
        return [before, after]

    # ---------------------------------------------------------------------------------------- 1. on court
    def _combine(self, side: str, idx: list, reason: str) -> Lineup:
        return oncourt.merge(side, [self.lineup[side][w] for w in idx], reason)

    def on_court(self, team, t=None, *, event: int | None = None, margin_s: float | None = None) -> Lineup:
        """The five of one team at a moment, or the candidates.

        By clock reading: within `margin_s` of a stop at which this team's line-up changes the answer is the union
        of before and after (default: the clock tolerance of substitution rows). By event index: the line-up in
        force at that row; for a row between the team's substitution rows of one stop, both."""
        side = self.side_of(team)
        if event is not None:
            idx = self._event_windows(side, event)
            return self._combine(side, idx, "the row lies between this team's substitution rows of one stop")
        e = self.elapsed(t)
        margin = self.tolerance_s if margin_s is None else float(margin_s)
        idx = self._windows_near(e, margin) or [self._window_at(e)[0]]
        return self._combine(side, idx, "within %.0f s of a stop at which this team's line-up changes" % margin)

    def seconds_on_court(self, team) -> dict:
        """player -> (seconds in certain windows, further seconds he may have played)."""
        return oncourt.seconds_on_court(self.lineup[self.side_of(team)], self.windows)

    # ------------------------------------------------------------------------------------ 1b. the same ten
    def _stop_info(self, k: int) -> dict:
        d = self.stops[k]
        n_in = {s: sum(1 for i in d.rows if self.rows[i]["ptype"] == "Substitution" and self.rows[i]["side"] == s
                       and "subbing in" in self.rows[i]["text"]) for s in SIDES}
        return {"stop": k, "period": d.period, "clock_s": d.clock_s, "elapsed_s": d.elapsed_s,
                "causes": tuple(d.causes), "logged_whistle": d.logged_whistle, "rows": tuple(d.rows),
                "players_entering": n_in}

    def _ten_status(self, w: int) -> str:
        h, a = self.lineup["home"][w], self.lineup["away"][w]
        if h.status == CERTAIN and a.status == CERTAIN:
            return CERTAIN
        return UNKNOWN if UNKNOWN in (h.status, a.status) else CANDIDATES

    def _stint(self, w: int) -> tuple:
        """The run of windows around w with the same certain ten."""
        if self._ten_status(w) != CERTAIN:
            return (w, w, self.windows[w].start_elapsed_s, self.windows[w].end_elapsed_s)
        ten = (set(self.lineup["home"][w].players), set(self.lineup["away"][w].players))

        def same(i):
            return (self._ten_status(i) == CERTAIN and set(self.lineup["home"][i].players) == ten[0]
                    and set(self.lineup["away"][i].players) == ten[1])
        lo = hi = w
        while lo > 0 and same(lo - 1):
            lo -= 1
        while hi < len(self.windows) - 1 and same(hi + 1):
            hi += 1
        return (lo, hi, self.windows[lo].start_elapsed_s, self.windows[hi].end_elapsed_s)

    def window(self, w: int, on_boundary: bool = False) -> SameTen:
        win = self.windows[w]
        tol = self.tolerance_s
        core = (min(win.start_elapsed_s + tol, win.end_elapsed_s), max(win.end_elapsed_s - tol, win.start_elapsed_s))
        if core[0] > core[1]:
            mid = (win.start_elapsed_s + win.end_elapsed_s) / 2
            core = (mid, mid)
        h, a = self.lineup["home"][w], self.lineup["away"][w]
        return SameTen(w, win.period, win.start_clock_s, win.end_clock_s, win.start_elapsed_s, win.end_elapsed_s,
                       self._ten_status(w), h, a, self._stop_info(w), self._stop_info(w + 1), core, self._stint(w),
                       on_boundary, tuple(sorted(set(h.rows) | set(a.rows) | set(win.rows))))

    def dead_balls(self, t0=None, t1=None) -> list:
        """The stops between two moments (either order; None = the tip, the end), each with its clock reading, what
        the rows give as its cause, whether a row other than a substitution logs it, and how many players enter."""
        lo = 0.0 if t0 is None else self.elapsed(t0)
        hi = self.end_elapsed_s if t1 is None else self.elapsed(t1)
        lo, hi = min(lo, hi), max(lo, hi)
        return [self._stop_info(d.index) for d in self.stops if lo <= d.elapsed_s <= hi]

    def same_ten_window(self, t=None, *, event: int | None = None) -> SameTen:
        """The live window that holds a moment. On the reading of a stop: the window that starts there, with
        on_boundary True. For a row inside a stop: the window that the stop ended."""
        if event is not None:
            where, k = self.row_place[event]
            if where == "window":
                return self.window(k)
            return self.window(min(max(0, k - 1), len(self.windows) - 1), on_boundary=True)
        w, edge = self._window_at(self.elapsed(t))
        return self.window(w, edge)

    # -------------------------------------------------------------------------------------------- 2. state
    def _index_transitions(self) -> None:
        row_of = {r["id"]: i for i, r in enumerate(self.rows)}
        tr = self.fold.transitions
        self._t_row, self._t_elapsed, self._t_last = [], [], []
        first_of_period = {}
        for i, r in enumerate(self.rows):
            first_of_period.setdefault(r["period"], i)
        last = {}
        self._t_tech = []                           # technical fouls of each side since team fouls last started at 0
        tech = {"home": 0, "away": 0}
        for j, t in enumerate(tr):
            if t["ttype"] == "T21" and any(d.startswith("team_fouls_") for d in t["changes"]):
                tech = {"home": 0, "away": 0}
            elif t["ttype"] == "T09" and str(t["subtype"]).startswith("technical") and t["team"] in SIDES:
                tech = dict(tech, **{t["team"]: tech[t["team"]] + 1})
            self._t_tech.append(tech)
            self._t_elapsed.append(windows.elapsed_s(t["period"], t["game_clock_ds"] / 10, self.half_s, self.extra_s))
            if t["source_event_id"] is not None:
                self._t_row.append(row_of[t["source_event_id"]])
            elif t["ttype"] == "T21":              # the break: written when the walk meets the first row of the next period
                self._t_row.append(first_of_period.get(t["period"] + 1, len(self.rows) - 1))
            else:                                  # T00 and the start of a period: with the first row of that period
                self._t_row.append(first_of_period.get(t["period"], 0))
            if t["changes"]:
                last = dict(last)
                for dim in t["changes"]:
                    last[dim] = j
            self._t_last.append(last)
        self._t_row_max = []                        # the fold reads rows in order: row index is monotone
        cur = -1
        for i in self._t_row:
            cur = max(cur, i if i is not None else cur)
            self._t_row_max.append(cur)
        self._breaks_at = sorted(i for kind, where in self.fold.where.items() if kind.startswith(POSSESSION_BREAKS)
                                 for i in where if i is not None)

    def _state_at_transition(self, j: int, period: int, clock_s: float, at_stop: bool, changing: tuple) -> State:
        snap = self.fold.snapshots[j]
        last = self._t_last[j]
        tr = self.fold.transitions
        values, changed_by, certainty = {}, {}, {}
        fouls = {}
        for dim, val in snap.items():
            if dim.startswith("player_fouls:"):
                fouls[dim.split(":", 1)[1]] = val
            elif dim in COUNTED_FIELDS or dim in FLOW_FIELDS:
                values[dim] = val
        values["player_fouls"] = fouls
        limit = int(self.params["foul_out_count"])
        values["disqualified"] = tuple(sorted(p for p, n in fouls.items() if p != "team" and n >= limit))
        b1, b2 = int(self.params["bonus_team_foul"]), int(self.params["double_bonus_team_foul"])
        for side in SIDES:                          # a team shoots the bonus on the fouls of the other team
            n = snap.get(f"team_fouls_{oncourt.other(side)}", 0)
            values[f"bonus_{side}"] = "double_bonus" if n >= b2 else "one_and_one" if n >= b1 else "none"
        rows = set()
        for dim in values:
            src = {"bonus_home": "team_fouls_away", "bonus_away": "team_fouls_home"}.get(dim, dim)
            k = last.get(src)
            if dim in ("player_fouls", "disqualified"):
                ks = [v for d, v in last.items() if d.startswith("player_fouls:")]
                k = max(ks) if ks else None
            if k is None:
                changed_by[dim] = None
                certainty[dim] = CERTAIN
                continue
            t = tr[k]
            changed_by[dim] = {"ttype": t["ttype"], "rule": self.packs.rule_names.get(t["ttype"], t["ttype"]),
                               "subtype": t["subtype"], "row": self._t_row[k], "inferred": t["dq"] == "inferred"}
            if self._t_row[k] is not None:
                rows.add(self._t_row[k])
            certainty[dim] = CERTAIN
            if dim in FLOW_FIELDS:
                certainty[dim] = "inferred" if t["dq"] == "inferred" else CERTAIN
        # team fouls: the feed does not give the class of a technical foul, and only some count for the team
        for side in SIDES:
            if self._t_tech[j][side]:
                certainty[f"team_fouls_{side}"] = "doubt"
                certainty[f"bonus_{oncourt.other(side)}"] = "doubt"
        # possession: in doubt when the walk met a possession break since the row that last set it
        k = last.get("possession_team")
        if k is not None and self._breaks_at:
            lo, hi = self._t_row[k] or 0, self._t_row_max[j]
            if any(lo <= i <= hi for i in self._breaks_at):
                for dim in ("possession_team", "team_control", "possession_seq", "chance_seq"):
                    certainty[dim] = "doubt"
        return State(period, clock_s, values, changed_by, certainty, at_stop, changing, tuple(sorted(rows)))

    def state(self, t=None, *, event: int | None = None) -> State:
        """The countable state: after every transition at or before the moment. With event=i: after row i.

        On the reading of a stop the answer is the state after everything logged at that reading, and `changing`
        names the fields that change there (between the first and the last row of the stop they hold values in
        between: ask by event index)."""
        if event is not None:
            j = max(0, bisect_right(self._t_row_max, event) - 1)
            r = self.rows[event]
            return self._state_at_transition(j, r["period"], r["clock_s"], self.row_place[event][0] == "stop", ())
        e = self.elapsed(t)
        e = min(max(e, 0.0), self.end_elapsed_s)
        j = max(0, bisect_right(self._t_elapsed, e) - 1)
        period, clock = windows.clock_of(e, self.half_s, self.extra_s)
        first = j
        while first > 0 and self._t_elapsed[first - 1] == e:
            first -= 1
        at = self._t_elapsed[j] == e
        changing = tuple(sorted({d.split(":")[0] for x in range(first, j + 1) for d in self.fold.transitions[x]["changes"]
                                 if d.split(":")[0] not in ("lineup_home", "lineup_away")})) if at else ()
        return self._state_at_transition(j, period, clock, at, changing)

    # ------------------------------------------------------------------------------------------ 3. anchors
    def anchors(self, t0=None, t1=None, *, kinds=None, team=None, player=None, strength=None) -> list:
        """Anchors whose time span touches [t0, t1] (either order; None = from the tip, to the end)."""
        lo = 0.0 if t0 is None else self.elapsed(t0)
        hi = self.end_elapsed_s if t1 is None else self.elapsed(t1)
        lo, hi = min(lo, hi), max(lo, hi)
        side = self.side_of(team) if team is not None else None
        out = []
        for a in self.all_anchors:
            if a.t_hi < lo or a.t_lo > hi:
                continue
            if kinds is not None and a.kind not in kinds:
                continue
            if side is not None and a.side != side:
                continue
            if player is not None and a.player != str(player):
                continue
            if strength is not None and a.strength != strength:
                continue
            out.append(a)
        return out

    def tally(self) -> dict:
        """Counts per player and per team from the anchors (anchors.tally)."""
        return anchors_mod.tally(self.all_anchors, self.rows)

    # -------------------------------------------------------------------------------------- 4. unaccounted
    def _locked_by_side(self, seen_locked) -> tuple:
        by = {s: [] for s in SIDES}
        problems = []
        if isinstance(seen_locked, dict):
            pairs = [(self.side_of(k), str(p)) for k, v in seen_locked.items() for p in v]
        else:
            pairs = []
            for item in seen_locked:
                if isinstance(item, (tuple, list)):
                    pairs.append((self.side_of(item[0]), str(item[1])))
                else:
                    pairs.append((self.player_side.get(str(item)), str(item)))
        for side, p in pairs:
            known = self.player_side.get(p)
            if known is None:
                problems.append(("unknown_player", p, "no row of this game names the player"))
                if side in SIDES:
                    by[side].append(p)
            elif side is not None and side != known:
                problems.append(("wrong_team", p, f"the rows have the player on the {known} side"))
                by[side].append(p)
            else:
                by[known].append(p)
        return by, problems

    def unaccounted(self, seen_locked, t=None, *, event: int | None = None, margin_s: float | None = None) -> dict:
        """Given the players seen and locked now, who must still be on the court.

        seen_locked: {side or team id: [player ids]}, or a list of (side, player) pairs, or of player ids.
        -> {"home": Unaccounted, "away": Unaccounted}."""
        by, problems = self._locked_by_side(seen_locked)
        out_of_game = self._fouled_out(t, event)
        out = {}
        for side in SIDES:
            lu = self.on_court(side, t, event=event, margin_s=margin_s)
            locked = tuple(dict.fromkeys(by[side]))
            bad = [p for p in problems if p[1] in locked]
            if len(locked) > oncourt.FIVE:
                bad.append(("six_locked", None, "%d players are locked for one team" % len(locked)))
            for p in locked:
                if lu.closed and p not in lu.possible and self.player_side.get(p) == side:
                    bad.append(("locked_on_bench", p, "the rows have the player off the court at this moment"))
                if p in out_of_game:
                    bad.append(("locked_disqualified", p, "the player has fouled out"))
            valid = [p for p in locked if p in lu.possible or not lu.closed]
            must = tuple(p for p in lu.players if p not in locked)
            may = tuple(p for p in lu.candidates if p not in locked)
            out[side] = Unaccounted(side, lu.status, locked, must, may, max(0, oncourt.FIVE - len(valid)),
                                    must + may, lu.closed, tuple(bad), lu.rows)
        return out

    def _fouled_out(self, t, event: int | None = None) -> tuple:
        """Players who had fouled out before the moment: by more than the clock tolerance for a clock reading,
        before the stop for a row (a player is still on the floor at the whistle of his last foul)."""
        if event is not None:
            where, k = self.row_place[event]
            e = self.stops[k].elapsed_s if where == "stop" else self.windows[k].start_elapsed_s
        else:
            e = self.elapsed(t)
        return self.state(max(0.0, e - self.tolerance_s - 1.0)).values["disqualified"]

    # ----------------------------------------------------------------------------------- 5. physical limits
    def reachable(self, player_last_xy, dt: float, speed_mps: float | None = None) -> Reach:
        """The region a player can have reached `dt` seconds after he was last seen at a court-frame point."""
        p = self.params
        r = reach_m(dt, p["max_player_speed_mps"], p["max_player_accel_mps2"], speed_mps)
        m = p["off_court_margin_m"]
        bounds = (-m, -m, p["court_length_m"] + m, p["court_width_m"] + m)
        used = ("max_player_speed_mps", "max_player_accel_mps2", "off_court_margin_m", "court_length_m",
                "court_width_m")
        return Reach(tuple(player_last_xy), float(dt), r, bounds, tuple(p.items[n].source for n in used))

    # ---------------------------------------------------------------------------------- 6. contradictions
    def contradictions(self, observations: list, position_error_m: float = 1.0) -> list:
        """What a list of vision claims breaks. An observation is a dict: player, and t or event; optional side
        and xy (court frame, metres). Checks: the player is off the court at that moment (only where the line-up
        is closed), more than five of one team at one moment, one player at two places at one moment, a move
        faster than the limits allow, the wrong team, a player no row names, a player who has fouled out."""
        out = []
        norm = []
        for n, ob in enumerate(observations):
            player = str(ob["player"])
            event = ob.get("event")
            e = (windows.elapsed_s(self.rows[event]["period"], self.rows[event]["clock_s"], self.half_s, self.extra_s)
                 if event is not None else self.elapsed(ob["t"]))
            known = self.player_side.get(player)
            side = self.side_of(ob["side"]) if ob.get("side") is not None else known
            norm.append((n, player, side, e, event, ob.get("xy")))
            if known is None:
                out.append(Contradiction("unknown_player", (n,), "no row of this game names the player"))
                continue
            if side != known:
                out.append(Contradiction("wrong_team", (n,), f"the rows have the player on the {known} side"))
                continue
            lu = self.on_court(side, e, event=event)
            if lu.closed and player not in lu.possible:
                out.append(Contradiction("not_on_court", (n,), "the rows have the player off the court at this moment",
                                         lu.rows))
            if player in self._fouled_out(e, event):
                out.append(Contradiction("disqualified", (n,), "the player has fouled out"))
        moments = {}
        for n, player, side, e, event, xy in norm:
            if side in SIDES:
                moments.setdefault((side, e, event), {}).setdefault(player, []).append((n, xy))
        for (side, e, event), players in moments.items():
            if len(players) > oncourt.FIVE:
                out.append(Contradiction("six_on_court", tuple(sorted(n for v in players.values() for n, _ in v)),
                                         "%d players of one team at one moment" % len(players)))
            for player, seen in players.items():
                pts = [(n, xy) for n, xy in seen if xy is not None]
                for (n1, a), (n2, b) in zip(pts, pts[1:]):
                    if math.hypot(a[0] - b[0], a[1] - b[1]) > 2 * position_error_m:
                        out.append(Contradiction("two_places", (n1, n2), "one player at two places at one moment"))
        tracks = {}
        for n, player, side, e, event, xy in norm:
            if xy is not None:
                tracks.setdefault(player, []).append((e, n, xy))
        v, acc = self.params["max_player_speed_mps"], self.params["max_player_accel_mps2"]
        for player, seen in tracks.items():
            seen.sort()
            for (e1, n1, a), (e2, n2, b) in zip(seen, seen[1:]):
                if e2 <= e1:
                    continue
                dist = math.hypot(a[0] - b[0], a[1] - b[1])
                if dist > reach_m(e2 - e1, v, acc) + 2 * position_error_m:
                    out.append(Contradiction("too_fast", (n1, n2),
                                             "%.1f m in %.1f s of game clock" % (dist, e2 - e1)))
        return out

    # ------------------------------------------------------------------------------------------ summary
    def summary(self) -> dict:
        """Aggregates of this game (no id, no name): the numbers the acceptance report is made of."""
        total = sum(w.length_s for w in self.windows) or 1.0
        per_side = {}
        for side in SIDES:
            by = {CERTAIN: 0.0, CANDIDATES: 0.0, UNKNOWN: 0.0}
            for lu, w in zip(self.lineup[side], self.windows):
                by[lu.status] += w.length_s
            per_side[side] = {k: v / total for k, v in by.items()}
        ten = sum(w.length_s for w in self.windows if self._ten_status(w.index) == CERTAIN)
        kinds = {}
        for a in self.all_anchors:
            kinds[a.kind] = kinds.get(a.kind, 0) + 1
        return {"game_clock_s": total, "windows": len(self.windows), "stops": len(self.stops),
                "stops_without_logged_whistle": sum(1 for d in self.stops if not d.logged_whistle),
                "on_court_share": per_side, "same_ten_known_share": ten / total,
                "window_lengths_s": [w.length_s for w in self.windows],
                "known_window_lengths_s": [w.length_s for w in self.windows if self._ten_status(w.index) == CERTAIN],
                "anchors": len(self.all_anchors), "anchors_by_kind": kinds,
                "anchors_with_place": sum(1 for a in self.all_anchors if a.place is not None),
                "anchors_with_feed_location": sum(1 for a in self.all_anchors
                                                  if a.place is not None and a.place.kind == "feed_location"),
                "jitter_acts_dropped": len(self.facts.jitter),
                "lineup_break_windows": {s: sum(1 for lu in self.lineup[s] if lu.status != CERTAIN) for s in SIDES}}


def load_game(game, packs: Packs | None = None, params: Params | None = None) -> GameEngine:
    """A HeldGame of loader.discover() -> its engine. Raises GateFailed for a game that fails the game gate."""
    return GameEngine(game.record, game.load_plays(), packs, params, code=game.code)
