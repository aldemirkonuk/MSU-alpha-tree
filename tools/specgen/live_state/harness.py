"""Real-data replay of the reference fuser (live-state baseline 4).

Truth = the kept 1 fps scorebug readings of the private MSU broadcasts (game clock, period, score total; shot clock,
team fouls and timeouts where read). For each game and seed, extra stretches of the bug are hidden on purpose
(lengths drawn from the real hidden-stretch distribution, about extra_hidden_share of the visible seconds). The
fuser (fuse.py) sees only what stays visible, plus, per configuration:
  cues   stand-ins for whistle audio and CV: the true stop / start instants of the clock and the true shot-clock
         resets, each delivered with a set probability. AN ASSUMPTION SWEEP - no such sensor is measured yet.
  feed   the play-by-play score rows, arriving L seconds after the video time at which the bug clock showed the
         clock second of the row. The absolute feed latency is NOT measured (OQ-LS-1): L is swept.
  slot   only the shot-clock slot is hidden (the game clock stays read): rule FOLLOW_FIELD.
Every hidden second is scored against the reading the fuser was not shown.

Three more runs show the fuser the reads as a live reader gets them (harness param full_read_runs):
  real_kept   the kept readings, nothing hidden on purpose: the REAL hidden stretches score the returns.
  real_raw    every parsed clock read, kept or not, nothing hidden. The kept readings are made with hindsight (a
              filter over the whole game drops reads that do not fit their neighbours); a live reader has no such
              filter. The fuser is scored at every second that shows a read. With a kept reading on screen a clock
              it grades observed or inferred must be that reading. With only a dropped read on screen the clock
              lies between the kept readings around it (raw_only_verdict): these are the seconds a persistent
              misread is taken in, so they are scored too.
  raw_hidden  every parsed read, plus the stretches hidden on purpose.
The parse of a raw frame is the one of the private builder (the same parse the kept readings came from).

Reads private data, writes aggregates only (game codes B01.., no team names, no ids):
  results/live_state_test/harness.json and results/live_state_test/README.md
Reads results/live_state_test/full_read_earlier.json when it is there: the run real_raw of earlier fusers, each with
its own code and YAML, scored with run_one of this file. The README sets them beside the run of today.

Usage: python tools/specgen/live_state/harness.py [--games N] [--seeds N] [--workers 2] [--no-write]
"""
from __future__ import annotations

import argparse
import bisect
import json
import random
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fuse  # noqa: E402
import lslib  # noqa: E402
import measure_real as mr  # noqa: E402

OUT = lslib.REPO / "results" / "live_state_test" / "harness.json"
README = lslib.REPO / "results" / "live_state_test" / "README.md"
EARLIER = lslib.REPO / "results" / "live_state_test" / "full_read_earlier.json"   # earlier fusers, scored the same way
FULL_READ_KEYS = ("kept_s", "claims", "claim_wrong_observed", "claim_wrong_inferred", "claim_wrong_by_100_s_or_more",
                  "no_claim_while_readable", "interval_excludes_reading", "period_wrong",
                  "longest_stretch_without_a_right_claim_s", "longest_stretch_without_the_right_value_s",
                  "raw_only_s", "raw_only_not_scored_s", "raw_only_claims", "raw_only_no_claim",
                  "raw_only_claim_wrong_observed", "raw_only_claim_wrong_inferred", "raw_only_claim_wrong_by_100_s_or_more",
                  "raw_only_ran_on_observed", "raw_only_ran_on_inferred", "raw_only_steps_up", "raw_only_steps_up_without_log_row")
STEP_KEYS = ("taken", "withdrawn", "confirmed_by_standing", "confirmed_by_scorebook", "longest_read_time_of_a_withdrawn_step_s",
             "seconds_held", "seconds_right")
AGES = [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 10), (11, 20), (21, 30), (31, 10 ** 6)]
AGE_ORDER = ["0", "1", "2", "3", "4", "5", "6-10", "11-20", "21-30", "31+"]
MIN_N_PER_AGE = 200   # an age bucket is held to the promise only with at least this many inferred seconds
SEGMENTS = ("h2_last_60", "h2_last_60_running", "h2_last_120", "h1_last_60", "overtime", "rest")   # late-game split of the clock claim
GATED_SEGMENTS = ("h2_last_60", "h2_last_120", "h1_last_60", "overtime")   # held to the promise; the others are reported
BOOT_N = 1000         # game-level bootstrap resamples behind every interval of the late-game split
COUNTERS = ("score_total", "team_fouls_home", "team_fouls_away", "timeouts_left_home", "timeouts_left_away")
HONESTY_FIELDS = ("period", "game_clock_running", "team_fouls_home", "team_fouls_away", "timeouts_left_home", "timeouts_left_away")
ALIAS = {"score_total": "score_home"}   # the private reads keep the score total only; it follows the score rules
CATCH_UP_CAP_S = 30


def age_bucket(a):
    for lo, hi in AGES:
        if lo <= a <= hi:
            return str(lo) if lo == hi else f"{lo}-{hi}" if hi < 10 ** 6 else f"{lo}+"
    return "0"


def configs(P):
    """The runs of one game and seed, from the harness params of core.yaml."""
    if not any(P["whistle_recall"] in c for c in P["cue_configs"]):
        raise SystemExit("cue_configs must hold a run at whistle_recall of the audio sensor")
    out = [{"name": f"cues_{s}_{a}_{r}", "mode": "bug", "stop": s, "start": a, "reset": r, "feed": None}
           for s, a, r in P["cue_configs"]]
    out += [{"name": f"feed_{L}s", "mode": "bug", "stop": 0, "start": 0, "reset": 0, "feed": L}
            for L in P["feed_delay_sweep_s"] if L != "none"]
    out += [{"name": f"slot_{r}", "mode": "slot", "stop": 0, "start": 0, "reset": r, "feed": None}
            for r in P["shot_slot_configs"]]
    full = {"real_kept": ("nohide", False), "real_raw": ("nohide", True), "raw_hidden": ("bug", True)}
    out += [{"name": n, "mode": full[n][0], "stop": 0, "start": 0, "reset": 0, "feed": None, "raw": full[n][1]}
            for n in P["full_read_runs"]]
    for c in out:
        c.setdefault("raw", False)
    return out


def raw_reads(g, S):
    """Every parsed clock read the hindsight filter did not keep, inside the span of the kept readings:
    {t: reading}. The period label is filled forward only (causal); a clock above the period length is no clock."""
    here = str(mr.STATE.parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        import build_msu as bm                               # private: the builder that made the kept readings
    except ImportError:
        return None
    kept, cal, out, last = {x[0] for x in S}, g["state"]["calib"], {}, None
    with open(g["ocr"]) as fh:
        for line in fh:
            x = json.loads(line)
            pf = bm.parse_frame(x["o"], cal)
            if not pf:
                continue
            last = pf["per"] or last
            if last is None or pf["remf"] > mr.period_len(last) or x["t"] in kept or not S[0][0] < x["t"] < S[-1][0]:
                continue
            out[x["t"]] = {"period": last, "rem": pf["remf"], "score_total": pf["total"], "shot": None,
                           "team_fouls_home": None, "team_fouls_away": None, "timeouts_left_home": None, "timeouts_left_away": None}
    return out


def raw_run_stats(S, raw):
    """How long do reads the hindsight filter dropped agree with each other, and how far are they from the kept track?
    A run = dropped reads at most 2 s apart that tick like a clock. Far = more than far_s from where the kept
    readings before it allow the clock to be."""
    kept = {x[0]: x for x in S}
    kt = sorted(kept)
    runs, cur = [], []
    for t in sorted(raw):
        r = raw[t]
        if cur and t - cur[-1][0] <= 2 and r["period"] == cur[-1][1]["period"] \
                and -1.01 <= cur[-1][1]["rem"] - r["rem"] <= (t - cur[-1][0]) + 1.01:
            cur.append((t, r))
        else:
            if cur:
                runs.append(cur)
            cur = [(t, r)]
    if cur:
        runs.append(cur)
    out = []
    for run in runs:
        t0, r0 = run[0]
        a = kept[kt[bisect.bisect_left(kt, t0) - 1]]
        if r0["period"] != a[1]:
            dev = None
        else:
            lo, hi = a[2] - (t0 - a[0]), a[2]
            dev = 0.0 if lo - 1 <= r0["rem"] <= hi + 1 else min(abs(r0["rem"] - hi), abs(r0["rem"] - lo))
        out.append((run[-1][0] - t0, len(run), dev))
    return out


def raw_only_verdict(value, period, shown, a, t_a, b, t, tol, big):
    """A clock value held at a second that shows only a read the hindsight filter dropped (shown), against the kept
    readings before it (a, at t_a) and after it (b), both of one period. No kept reading says what the clock showed
    at t.
      right   inside [the lower of the two - tol, the higher of the two + tol], in their period.
      ran_on  below that, and it is the read on screen, and a clock running since the reading before can be there,
              and the reading after is at most clock_correction_max_s (big) above it: a clock that ran on and was
              put back (R-IV-05). The kept readings cannot say that the bug did not show it, so it is counted apart,
              and the step up that ends it must leave its state_corrections row.
      wrong   anything else: another period, above both readings, further below than a correction, a value no
              running clock can have reached, or a reckoned value the screen did not show."""
    if period != a["period"]:
        return "wrong"
    lo, hi = min(a["rem"], b["rem"]) - tol, max(a["rem"], b["rem"]) + tol
    if lo <= value <= hi:
        return "right"
    if value < lo and abs(value - shown) <= tol and b["rem"] - value <= big and value >= a["rem"] - (t - t_a) - tol:
        return "ran_on"
    return "wrong"


# ------------------------------------------------------------------------------------------------- one game's data
def prepare(g):
    """Private game record -> what a run needs: truth per second, true cue instants, score rows."""
    S = g["align"]["samples"]
    cal = g["state"]["calib"]
    kept = {s[0] for s in S}
    tok = {}
    with open(g["ocr"]) as fh:
        for line in fh:
            r = json.loads(line)
            if r["t"] in kept:
                tok[r["t"]] = mr.parse_tokens(r["o"], cal)
    truth = {}
    for t, period, rem, _G, total in S:
        o = tok.get(t, {})
        truth[t] = {"period": period, "rem": rem, "score_total": total, "shot": o.get("shot"),
                    "team_fouls_home": o.get("fouls_l"), "team_fouls_away": o.get("fouls_r"),
                    "timeouts_left_home": o.get("to_l"), "timeouts_left_away": o.get("to_r")}
    stops, starts, resets = [], [], []
    for a, b, c in zip(S, S[1:], S[2:]):
        if not (b[0] - a[0] == 1 and c[0] - b[0] == 1 and a[1] == b[1] == c[1]):
            continue
        ran_ab, ran_bc = b[3] - a[3] >= 0.5, c[3] - b[3] >= 0.5
        if ran_ab and not ran_bc:
            stops.append(b[0])
        if not ran_ab and ran_bc:
            starts.append(b[0])
    for a, b in zip(S, S[1:]):
        sa, sb = truth[a[0]]["shot"], truth[b[0]]["shot"]
        if b[0] - a[0] == 1 and a[1] == b[1] and sa is not None and sb is not None and sb > sa:
            resets.append((b[0], sb))
    Gs = [s[3] for s in S]
    rows, last = [], None
    for p in mr.sorted_plays(g["plays"]):
        total = (p.get("homeScore") or 0) + (p.get("awayScore") or 0)
        if not p.get("scoringPlay") or p.get("playType") not in mr.FG_TYPES or total == last:
            continue   # made field goals only: a free throw has no clock second of its own, so its row cannot be placed in video time
        last = total
        i = bisect.bisect_left(Gs, p["_G"] - 1e-6)
        if i < len(S):
            rows.append((S[i][0], p["period"], p["secondsRemaining"], total))
    raw = raw_reads(g, S)
    return {"code": g["code"], "S": S, "truth": truth, "stops": stops, "starts": starts, "resets": resets, "rows": rows,
            "raw": raw, "raw_runs": raw_run_stats(S, raw) if raw is not None else None,
            "n_parsed": g["align"]["n_parsed"], "n_kept": g["align"]["n_kept"]}


def hide(S, lengths, share, rng):
    """Seconds hidden on purpose: stretches whose lengths are drawn from the measured real hidden stretches."""
    ts = [s[0] for s in S][10:-10]
    want, hidden = int(share * len(ts)), set()
    have = set(ts)
    while len(hidden) < want:
        t0, n = rng.choice(ts), rng.choice(lengths)
        hidden.update(t for t in range(t0, t0 + n) if t in have)
    return hidden


# --------------------------------------------------------------------------------------------------------- one run
def segments_of(period, rem, running_at_last):
    """The late-game segments a hidden second belongs to (ACC-LS-H1 split)."""
    if period == 2 and rem < 60:
        return ["h2_last_60", "h2_last_120"] + (["h2_last_60_running"] if running_at_last else [])
    if period == 2 and rem < 120:
        return ["h2_last_120"]
    if period >= 3:
        return ["overtime"]
    if period == 1 and rem < 60:
        return ["h1_last_60"]
    return ["rest"]


def run_one(spec, d, hidden, cfg, rng, A, per_game, only_segments=False):
    """One game, one seed, one configuration. only_segments: an extra seed of the late-game split - nothing but the
    counts of inferred_by_segment is kept."""
    P = spec.P
    tol, name, slot, nohide, use_raw = P["clock_tolerance_s"], cfg["name"], cfg["mode"] == "slot", cfg["mode"] == "nohide", cfg["raw"]
    truth, S = d["truth"], d["S"]
    raw = (d["raw"] or {}) if use_raw else {}
    if nohide:
        hidden = set()
    kt = sorted(truth)
    big = P["clock_correction_max_s"]
    if raw and hidden:                                         # a dropped read inside a hidden stretch is hidden too
        hidden = set(hidden)
        for t in raw:
            i = bisect.bisect_left(kt, t)
            if 0 < i < len(kt) and kt[i - 1] in hidden and kt[i] in hidden:
                hidden.add(t)
    if only_segments:
        A_all, A = A, Counter()
        pg_all, per_game = per_game, Counter()
    f = fuse.Fuser(spec, counters=COUNTERS, alias=ALIAS, feed=cfg["feed"] is not None, audio=cfg["stop"] > 0,
                   rim_watch=False, feed_fields={"score_total"}, record=False)
    cue_delay = int(round(P["audio_delay_p50_s"]))            # 0 at the 1 s resolution of the replay
    msgs = {}
    for ts, what, p in ((d["stops"], "stop", cfg["stop"]), (d["starts"], "start", cfg["start"])):
        for t in ts:
            if rng.random() < p:                              # a whistle and a frame of one second arrive in either order
                msgs.setdefault(t + cue_delay, []).append({"kind": "cue", "what": what, "after_reading": rng.random() < 0.5})
    for t, v in d["resets"]:
        if rng.random() < cfg["reset"]:
            msgs.setdefault(t, []).append({"kind": "cue", "what": "shot_reset", "value": v, "after_reading": False})
    if cfg["feed"] is not None:
        for t, period, rem, total in d["rows"]:
            msgs.setdefault(t + cfg["feed"], []).append({"kind": "pbp", "field": "score_total", "value": total,
                                                         "period": period, "clock_s": rem})
    vis_rem = vis_t = vis_status = vis_period = None   # the plain rules on every reading shown, kept by the harness
    acc = None                                         # last status on the readings the fuser accepted: (rem, t, status, period)
    prev_vis, prev_hidden = None, False
    prev_snap, prev_period, catch = None, None, None
    wrong_run, value_run, ran_on_from, good_score = 0, 0, None, None
    for t in range(S[0][0], S[-1][0] + 1):
        tr = truth.get(t)                                      # the kept reading of this second: the truth
        is_hidden = t in hidden
        rd = tr if tr is not None else raw.get(t)              # what the bug reader gives this second
        n_log = len(f.log)
        f.advance(t)
        late_cues = []
        for m in msgs.get(t, ()):
            if m["kind"] == "cue":
                m = dict(m)
                if m.pop("after_reading"):
                    late_cues.append(m)
                else:
                    f.feed_msg({"t": t, **m})
        pbp_now = False
        for m in msgs.get(t, ()):
            if m["kind"] == "pbp":
                f.feed_msg({"t": t, **m})
                pbp_now = True
        shown_clock = rd is not None and (slot or not is_hidden)
        before = None
        if shown_clock and f.c.read is not None:
            before = (f.clock_est(), f.snapshot()["game_clock_s"]["grade"], fuse.Fuser._gap(f, f.c.read_t) or f.c.reads == 0, t - f.c.read_t)
        if shown_clock:
            m = {"t": t, "kind": "bug", "period": rd["period"], "clock_s": rd["rem"]}
            for k in COUNTERS:
                if rd[k] is not None:
                    m[k] = rd[k]
            if rd["shot"] is not None and not (slot and is_hidden):
                m["shot_s"] = rd["shot"]
            f.feed_msg(m)
        for m in late_cues:
            f.feed_msg({"t": t, **m})
        s = f.snapshot()
        new_logs = f.log[n_log:]
        # ---- H2: impossible values
        for k, v in s.items():
            if v["value"] is None or v["grade"] is None:
                A[name, "violations", "null"] += 1
            if v["grade"] in ("observed", "confirmed"):
                seen = (shown_clock and k in ("game_clock_s", "game_clock_running", "period")) \
                    or (shown_clock and k == "shot_clock_s" and rd["shot"] is not None and not (slot and is_hidden)) \
                    or (shown_clock and rd.get(k) is not None) or (pbp_now and k == "score_total")
                if not seen:
                    A[name, "violations", "observed_without_observation"] += 1
        cv, pv = s["game_clock_s"]["value"], None if prev_snap is None else prev_snap["game_clock_s"]["value"]
        # reading to reading (both observed) any step up of half a display step needs its row (R-IV-05); against a
        # reckoned value the step is the error of the reckoning, logged as a miss beyond clock_tolerance_s
        both_read = prev_snap is not None and s["game_clock_s"]["grade"] == prev_snap["game_clock_s"]["grade"] == "observed"
        up_tol = (P["clock_tenths_step_s"] if isinstance(cv, float) and cv < P["clock_tenths_below_s"] else tol) / 2 if both_read else tol
        if isinstance(cv, float) and isinstance(pv, float) and s["period"]["value"] == prev_period and cv > pv + up_tol \
                and not any(r["field"] in ("game_clock_s", "period") for r in new_logs):
            A[name, "violations", "clock_rise_without_log"] += 1
        sc = s["score_total"]
        if sc["grade"] != "quarantined" and isinstance(sc["value"], int):   # a quarantined value is shown to no one
            if good_score is not None and sc["value"] < good_score \
                    and not any(r["field"] == "score_total" and r["log"] == "state_corrections" for r in new_logs):
                A[name, "violations", "score_fall_without_correction"] += 1
            good_score = sc["value"]
        # ---- H3: return behaviour
        if before is not None and before[2] and not slot and s["period"]["value"] == prev_period and tr is not None:
            est, grade, _, age = before
            A[name, "returns", "n"] += 1
            accepted = f.c.read_t == t
            miss = accepted and abs(tr["rem"] - est) > P["snap_log_tolerance_s"]
            logged = any(r["field"] == "game_clock_s" for r in new_logs)   # snap_miss, or a correction
            A[name, "returns", "miss_beyond_tolerance"] += bool(miss)
            A[name, "returns", "miss_without_log_row"] += bool(miss) and not logged
            A[name, "returns", "log_row_without_miss"] += logged and not miss   # a correction of one display step: reported
            if nohide and not use_raw and accepted:               # a REAL hidden stretch ends: the held value against the reading
                b = age_bucket(int(age))
                A[name, "real_returns", grade, b, "n"] += 1
                A[name, "real_returns", grade, b, "within"] += abs(tr["rem"] - est) <= tol
                per_game[name, "real", grade, b, "n"] += 1
                per_game[name, "real", grade, b, "within"] += abs(tr["rem"] - est) <= tol
        if shown_clock and tr is not None and prev_vis is not None and prev_vis[0] == t - 1 and prev_vis[1] and not slot and f.c.read_t == t \
                and prev_vis[2] == tr["period"]:
            A[name, "returns", "second_reading"] += 1          # the reading that follows a return
            equal = isinstance(s["game_clock_s"]["value"], float) and abs(s["game_clock_s"]["value"] - tr["rem"]) < 1e-9
            A[name, "returns", "second_reading_observed_and_equal"] += s["game_clock_s"]["grade"] == "observed" and equal
            # a clock taken against the held track is not observed on its own word (fuse.py _hold_unconfirmed)
            A[name, "returns", "second_reading_unconfirmed_and_equal"] += \
                s["game_clock_s"]["unconfirmed"] is not None and s["game_clock_s"]["grade"] != "observed" and equal
        prev_vis = (t, before is not None and before[2] and f.c.read_t == t, rd["period"]) if shown_clock else prev_vis
        # ---- the full read stream: what the fuser claims at a second whose kept reading it was shown
        if tr is not None and shown_clock and not slot and (nohide or use_raw):
            c = s["game_clock_s"]
            claim = c["grade"] in ("observed", "inferred") and isinstance(c["value"], float)
            bad = claim and (abs(c["value"] - tr["rem"]) > tol or s["period"]["value"] != tr["period"])
            A[name, "full_read", "kept_s"] += 1
            A[name, "full_read", "claims"] += claim
            A[name, "full_read", "claim_wrong_" + c["grade"]] += bool(bad)
            A[name, "full_read", "claim_wrong_by_100_s_or_more"] += bool(bad) and abs(c["value"] - tr["rem"]) >= 100
            A[name, "full_read", "no_claim_while_readable"] += not claim
            A[name, "full_read", "interval_excludes_reading"] += c["lo"] is not None and not (c["lo"] - tol <= tr["rem"] <= c["hi"] + tol)
            A[name, "full_read", "period_wrong"] += s["period"]["value"] != tr["period"]
            wrong_run = wrong_run + 1 if (bad or not claim) else 0
            if wrong_run:
                A[name, "full_read", "longest_stretch_without_a_right_claim_s"] = max(A[name, "full_read", "longest_stretch_without_a_right_claim_s"], wrong_run)
            # the value itself, whatever its grade: a lock-up on a misread shows here even when no claim is made
            value_ok = isinstance(c["value"], float) and abs(c["value"] - tr["rem"]) <= tol and s["period"]["value"] == tr["period"]
            if c["unconfirmed"] and isinstance(c["value"], float):   # what an unconfirmed step is worth: the evidence of its grade
                A[name, "unconfirmed_steps", c["unconfirmed"], "seconds_held"] += 1
                A[name, "unconfirmed_steps", c["unconfirmed"], "seconds_right"] += value_ok
            value_run = 0 if value_ok else value_run + 1
            if value_run:
                A[name, "full_read", "longest_stretch_without_the_right_value_s"] = max(A[name, "full_read", "longest_stretch_without_the_right_value_s"], value_run)
            if value_ok and ran_on_from is not None:           # back on the kept track: a step up needs its row (R-IV-05)
                if c["value"] > ran_on_from[1] + tol:
                    A[name, "full_read", "raw_only_steps_up"] += 1
                    A[name, "full_read", "raw_only_steps_up_without_log_row"] += not any(
                        r["field"] == "game_clock_s" and r["log"] == "state_corrections" for r in f.log[ran_on_from[0]:])
                ran_on_from = None
        # ---- the full read stream: a second that shows only a read the hindsight filter dropped
        if tr is None and shown_clock and use_raw and not slot:
            c = s["game_clock_s"]
            i = bisect.bisect_left(kt, t)                      # a dropped read lies strictly inside the kept span
            ta, a, b = kt[i - 1], truth[kt[i - 1]], truth[kt[i]]
            claim = c["grade"] in ("observed", "inferred") and isinstance(c["value"], float)
            if a["period"] != b["period"]:
                A[name, "full_read", "raw_only_not_scored_s"] += 1   # a period boundary lies between the kept readings
            else:
                A[name, "full_read", "raw_only_s"] += 1
                A[name, "full_read", "raw_only_claims"] += claim
                A[name, "full_read", "raw_only_no_claim"] += not claim
                verdict = raw_only_verdict(c["value"], s["period"]["value"], rd["rem"], a, ta, b, t, tol, big) if isinstance(c["value"], float) else None
                if c["unconfirmed"] and verdict in ("right", "wrong"):
                    A[name, "unconfirmed_steps", c["unconfirmed"], "seconds_held"] += 1
                    A[name, "unconfirmed_steps", c["unconfirmed"], "seconds_right"] += verdict == "right"
                if claim:
                    if verdict == "wrong":
                        A[name, "full_read", "raw_only_claim_wrong_" + c["grade"]] += 1
                        lo, hi = min(a["rem"], b["rem"]), max(a["rem"], b["rem"])
                        A[name, "full_read", "raw_only_claim_wrong_by_100_s_or_more"] += max(lo - c["value"], c["value"] - hi) >= 100
                        wrong_run += 1
                        A[name, "full_read", "longest_stretch_without_a_right_claim_s"] = max(A[name, "full_read", "longest_stretch_without_a_right_claim_s"], wrong_run)
                    elif verdict == "ran_on":
                        A[name, "full_read", "raw_only_ran_on_" + c["grade"]] += 1
                        ran_on_from = (n_log, c["value"]) if ran_on_from is None else (ran_on_from[0], min(ran_on_from[1], c["value"]))
                    else:
                        wrong_run = 0
        # ---- score: time to catch up after a hidden stretch in which it changed
        if catch is not None and tr is not None and not is_hidden and tr["score_total"] is not None:
            if s["score_total"]["value"] == tr["score_total"] or t - catch >= CATCH_UP_CAP_S:
                A[name, "score_catch_up_s", str(min(t - catch, CATCH_UP_CAP_S))] += 1
                catch = None
        # ---- hidden seconds: the value the fuser holds against the reading it was not shown
        if is_hidden and tr is not None:
            if slot:
                _score(A, name, "shot_clock_s", s["shot_clock_s"], tr["shot"], tol, age=True)
            else:
                c = s["game_clock_s"]
                if vis_t is not None and tr["period"] == vis_period:
                    age = t - vis_t
                    b = age_bucket(age)
                    hold, run = vis_rem, max(0.0, vis_rem - age)
                    last = run if vis_status == "running" else hold
                    spec_est = f.clock_est()                       # an unconfirmed clock has no guaranteed interval to clip to
                    if spec_est is not None and c["lo"] is not None:
                        spec_est = min(max(spec_est, c["lo"]), c["hi"])
                    A[name, "clock_by_age", b, "n"] += 1
                    last_acc = None
                    if acc is not None and acc[3] == tr["period"]:
                        last_acc = max(0.0, acc[0] - (t - acc[1])) if acc[2] == "running" else acc[0]
                    for rule, est in (("hold", hold), ("run", run), ("last_status", last), ("last_status_accepted", last_acc), ("spec", spec_est)):
                        A[name, "clock_by_age", b, rule] += est is not None and abs(est - tr["rem"]) <= tol
                    A[name, "clock_by_age", b, "grade_" + c["grade"]] += 1
                    ok = isinstance(c["value"], float) and abs(c["value"] - tr["rem"]) <= tol
                    A[name, "clock_by_grade", c["grade"], "n"] += 1
                    A[name, "clock_by_grade", c["grade"], "within"] += ok
                    if c["lo"] is None:                            # no interval is given: nothing is guaranteed
                        A[name, "clock_interval", "not_given"] += 1
                    else:
                        A[name, "clock_interval", "n"] += 1
                        A[name, "clock_interval", "truth_inside"] += c["lo"] - tol <= tr["rem"] <= c["hi"] + tol
                    if age <= 5:                                   # the estimate itself, whatever its grade, by segment
                        for seg in segments_of(tr["period"], tr["rem"], vis_status == "running"):
                            A[name, "inferred_by_segment", "est:" + seg, b, "n"] += 1
                            A[name, "inferred_by_segment", "est:" + seg, b, "equal"] += spec_est is not None and abs(spec_est - tr["rem"]) <= tol
                            per_game[name, "seg", "est:" + seg, b, "n"] += 1
                            per_game[name, "seg", "est:" + seg, b, "within"] += spec_est is not None and abs(spec_est - tr["rem"]) <= tol
                    if c["grade"] == "inferred":
                        per_game[name, "n"] += 1
                        per_game[name, "within"] += ok
                        A[name, "inferred_by_age", "game_clock_s", b, "n"] += 1
                        A[name, "inferred_by_age", "game_clock_s", b, "equal"] += ok
                        for seg in segments_of(tr["period"], tr["rem"], vis_status == "running"):
                            A[name, "inferred_by_segment", seg, b, "n"] += 1
                            A[name, "inferred_by_segment", seg, b, "equal"] += ok
                            per_game[name, "seg", seg, b, "n"] += 1
                            per_game[name, "seg", seg, b, "within"] += ok
                    rs = s["game_clock_running"]
                    if rs["grade"] == "inferred" and t + 1 in truth and truth[t + 1]["period"] == tr["period"]:
                        ran = tr["rem"] - truth[t + 1]["rem"] >= 0.5
                        right = (rs["value"] == "running") == ran
                        A[name, "running_flag_inferred", "n"] += 1
                        A[name, "running_flag_inferred", "right"] += right
                        fb = age_bucket(int(rs["age_s"]))
                        A[name, "inferred_by_age", "game_clock_running", fb, "n"] += 1
                        A[name, "inferred_by_age", "game_clock_running", fb, "equal"] += right
                _score(A, name, "period", s["period"], tr["period"], 0)
                _score(A, name, "shot_clock_s", s["shot_clock_s"], tr["shot"], tol, age=True)
                for k in COUNTERS:
                    _score(A, name, k, s[k], tr[k], 0, age=True)
                if tr["score_total"] is not None and isinstance(s["score_total"]["value"], int):
                    # the feed can be ahead of the bug: equal to what the bug shows now or inside the confirm window
                    ahead = {truth[u]["score_total"] for u in range(t, t + int(P["pbp_to_bug_window_s"]) + 1) if u in truth}
                    A[name, "score_now_or_ahead", "n"] += 1
                    A[name, "score_now_or_ahead", "equal"] += s["score_total"]["value"] in ahead
        if tr is not None and not is_hidden and not slot:
            if prev_hidden and tr["score_total"] is not None and isinstance(prev_snap["score_total"]["value"], int) \
                    and prev_snap["score_total"]["value"] != tr["score_total"] and catch is None:
                catch = t
        if shown_clock:
            if vis_t is None or t - vis_t > 2 or vis_period != rd["period"]:
                vis_status = "unknown"                         # as measure_real.status_before
            else:
                vis_status = "running" if vis_rem - rd["rem"] >= 0.5 else "stopped"
            vis_rem, vis_t, vis_period = rd["rem"], t, rd["period"]
            if f.c.read_t == t:                                # the fuser accepted this reading
                st = "unknown" if acc is None or t - acc[1] > 2 or acc[3] != rd["period"] else \
                    "running" if acc[0] - rd["rem"] >= 0.5 else "stopped"
                acc = (rd["rem"], t, st, rd["period"])
        prev_hidden = is_hidden and tr is not None
        prev_snap, prev_period = s, s["period"]["value"]
    if only_segments:
        for key, v in A.items():
            if key[1] == "inferred_by_segment":
                A_all[key] += v
        for key, v in per_game.items():
            if key[1] == "seg":
                pg_all[key] += v
        return
    void = None                                                  # the last withdrawn step, until its return has stood
    for r in f.log:
        A[name, "log", r["log"], r["field"], r["kind"]] += 1
        if r["kind"] == "unconfirmed_step_withdrawn":
            if r["step"] == "back":                              # the return did not stand: the step it withdrew is back
                A[name, "unconfirmed_steps", "back", "withdrawn"] += 1
                void = None
            else:
                _withdrawn(A, name, void)
                void = r
        elif r["kind"] == "unconfirmed_step_confirmed":
            A[name, "unconfirmed_steps", r["step"], "confirmed_by_" + ("standing" if r["by"] == "standing" else "scorebook")] += 1
            if r["step"] == "back":                              # the return stood: the step it withdrew was a misread
                _withdrawn(A, name, void)
                void = None
        elif r["kind"] in ("relock_after_persistent_reading", "clock_fell_faster_than_time"):
            A[name, "unconfirmed_steps", "jump" if r["kind"].startswith("relock") else "fast", "taken"] += 1
    _withdrawn(A, name, void)
    for k in ("rejected_reads", "rejected_shot_reads"):
        A[name, "counts", k] += f.counts[k]
    A[name, "counts", "versions_opened"] += f.version - 1
    A[name, "counts", "runs"] += 1
    A[name, "counts", "hidden_s"] += len(hidden)


def _withdrawn(A, name, row):
    """Count a fast or jump step that was withdrawn, and how long it had been read by then. This is the evidence
    behind clock_relock_confirm_after_s."""
    if row is None:
        return
    A[name, "unconfirmed_steps", row["step"], "withdrawn"] += 1
    key = (name, "unconfirmed_steps", row["step"], "longest_read_time_of_a_withdrawn_step_s")
    A[key] = max(A[key], int(row["stood_s"]))


def _score(A, name, field, state, truth_value, tol, age=False):
    if truth_value is None:
        return
    g, v = state["grade"], state["value"]
    ok = isinstance(v, (int, float)) and abs(v - truth_value) <= tol
    A[name, "by_grade", field, g, "n"] += 1
    A[name, "by_grade", field, g, "equal"] += ok
    if g == "inferred":
        b = age_bucket(int(state["age_s"]))
        A[name, "inferred_by_age", field, b, "n"] += 1
        A[name, "inferred_by_age", field, b, "equal"] += ok
    if age:
        b = age_bucket(int(state["age_s"]))
        A[name, "by_age", field, b, "n"] += 1
        A[name, "by_age", field, b, "equal"] += ok


def no_cue_name(P):
    return next(c["name"] for c in configs(P) if c["mode"] == "bug" and not c["raw"] and c["feed"] is None
                and c["stop"] == c["start"] == c["reset"] == 0)


def run_game(args):
    d, seeds, lengths, late_seeds = args
    spec = fuse.Spec()
    A, rows = Counter(), []
    per_game = Counter()
    cfgs, none = configs(spec.P), no_cue_name(spec.P)
    for seed in range(max(seeds, late_seeds)):
        rng = random.Random(f"{d['code']}-{seed}")
        hidden = hide(d["S"], lengths, spec.P["extra_hidden_share"], rng)
        for cfg in cfgs:
            if cfg["raw"] and d["raw"] is None:
                continue                                         # the private parser is not on this machine
            if seed >= seeds and cfg["name"] != none:
                continue                                         # the extra seeds feed the late-game split only
            if cfg["mode"] == "nohide" and seed > 0:
                continue                                         # nothing is drawn at random in these runs
            run_one(spec, d, hidden, cfg, random.Random(f"{d['code']}-{seed}-{cfg['name']}"), A, per_game, only_segments=seed >= seeds)
    for cfg in cfgs:
        n = per_game[cfg["name"], "n"]
        rows.append({"game": d["code"], "config": cfg["name"], "inferred_clock_s": n,
                     "inferred_within_tolerance": round(per_game[cfg["name"], "within"] / n, 4) if n else None})
    boot = {"game": d["code"],
            "seg": {(k[2], k[3]): [per_game[k], per_game[k[:4] + ("within",)]] for k in per_game if k[0] == none and k[1] == "seg" and k[4] == "n"},
            "real": {(k[2], k[3]): [per_game[k], per_game[k[:4] + ("within",)]] for k in per_game if k[1] == "real" and k[4] == "n"}}
    raw = None
    if d["raw"] is not None:
        raw = {"parsed": d["n_parsed"], "kept": d["n_kept"], "raw_only_in_span": len(d["raw"]), "runs": d["raw_runs"]}
    return A, rows, boot, raw


def _prepare_worker(args):
    """Load one private game (same files as measure_real.load_games) and prepare it."""
    key, code = args
    d = mr.STATE / key
    st = json.loads((d / "state.json").read_text())
    g = {"key": key, "code": code, "state": st, "align": json.loads((d / "align.json").read_text()),
         "ocr": d / "ocr.jsonl", "plays": json.loads(Path(st["plays_file"]).read_text())}
    return prepare(g)


# ------------------------------------------------------------------------------------------------------- aggregate
def nest(A):
    out = {}
    for key, v in sorted(A.items(), key=lambda kv: tuple(map(str, kv[0]))):
        d = out
        for k in key[:-1]:
            d = d.setdefault(str(k), {})
        d[str(key[-1])] = int(v)
    return out


def share(n, d):
    return round(n / d, 4) if d else None


def summarise(tree, rows, P):
    """Shares and the acceptance verdicts, from the raw counts."""
    out = {}
    for name, c in tree.items():
        o = {}
        cg = c.get("clock_by_grade", {})
        o["clock_by_grade"] = {g: {"n": x["n"], "within_tolerance": share(x.get("within", 0), x["n"])} for g, x in cg.items()}
        o["clock_by_age"] = {b: {"n": x["n"], **{r: share(x.get(r, 0), x["n"]) for r in ("spec", "last_status_accepted", "last_status", "hold", "run")},
                                 "grades": {k[6:]: v for k, v in x.items() if k.startswith("grade_")}}
                             for b, x in c.get("clock_by_age", {}).items()}
        ci = c.get("clock_interval", {})
        o["clock_interval_holds_truth"] = share(ci.get("truth_inside", 0), ci.get("n", 0))
        o["clock_interval_not_given_s"] = ci.get("not_given", 0)    # hidden seconds on an unconfirmed clock: no interval, no guarantee
        rf = c.get("running_flag_inferred", {})
        o["running_flag_inferred_right"] = {"n": rf.get("n", 0), "share": share(rf.get("right", 0), rf.get("n", 0))}
        o["by_grade"] = {f: {g: {"n": x["n"], "equal": share(x.get("equal", 0), x["n"])} for g, x in fg.items()}
                         for f, fg in c.get("by_grade", {}).items()}
        o["inferred_by_age"] = {f: {b: {"n": x["n"], "within_tolerance": share(x.get("equal", 0), x["n"])} for b, x in fb.items()}
                                for f, fb in c.get("inferred_by_age", {}).items()}
        o["by_age"] = {f: {b: {"n": x["n"], "equal": share(x.get("equal", 0), x["n"])} for b, x in fb.items()}
                       for f, fb in c.get("by_age", {}).items()}
        na = c.get("score_now_or_ahead", {})
        o["score_equal_to_bug_now_or_within_window"] = {"n": na.get("n", 0), "share": share(na.get("equal", 0), na.get("n", 0))}
        cu = {int(k): v for k, v in c.get("score_catch_up_s", {}).items()}
        n = sum(cu.values())
        flat = sorted(k for k, v in cu.items() for _ in range(v))
        o["score_catch_up_s"] = {"n": n, "p50": flat[n // 2] if n else None, "p90": flat[int(0.9 * (n - 1))] if n else None,
                                 "max": flat[-1] if n else None, "cap_s": CATCH_UP_CAP_S}
        o["inferred_by_segment"] = {g: {b: {"n": x["n"], "within_tolerance": share(x.get("equal", 0), x["n"])} for b, x in sb.items()}
                                    for g, sb in c.get("inferred_by_segment", {}).items()}
        o["real_returns"] = {g: {b: {"n": x["n"], "within_tolerance": share(x.get("within", 0), x["n"])} for b, x in gb.items()}
                             for g, gb in c.get("real_returns", {}).items()}
        o["full_read"] = full_read_summary(c.get("full_read"))
        if o["full_read"] is None:
            del o["full_read"]
        o["unconfirmed_steps"] = {k: {**{x: st.get(x, 0) for x in STEP_KEYS}, "share_right": share(st.get("seconds_right", 0), st.get("seconds_held", 0))}
                                  for k, st in c.get("unconfirmed_steps", {}).items()}
        o["returns"] = c.get("returns", {})
        o["violations"] = c.get("violations", {})
        o["log_rows"] = c.get("log", {})
        o["counts"] = c.get("counts", {})
        mine = [r["inferred_within_tolerance"] for r in rows if r["config"] == name and r["inferred_within_tolerance"] is not None]
        o["inferred_clock_per_game"] = {"games": len(mine), "min": min(mine) if mine else None,
                                        "median": sorted(mine)[len(mine) // 2] if mine else None,
                                        "games_below_promise": sum(x < P["clock_inferred_promise"] for x in mine)}
        out[name] = o
    return out


def full_read_summary(fr):
    """The counts of one full-read run. Wrong claims are shared over every second that shows a read and can be
    scored: the seconds with a kept reading and the seconds with only a dropped read."""
    if not fr:
        return None
    out = {k: fr.get(k, 0) for k in FULL_READ_KEYS}
    out["scored_s"] = out["kept_s"] + out["raw_only_s"]
    out["claims_wrong"] = sum(out[k] for k in ("claim_wrong_observed", "claim_wrong_inferred", "raw_only_claim_wrong_observed", "raw_only_claim_wrong_inferred"))
    out["claim_wrong_share"] = round(out["claims_wrong"] / out["scored_s"], 6) if out["scored_s"] else None
    out["no_claim_share"] = share(out["no_claim_while_readable"], out["kept_s"])
    return out


def boot_ci(per_game_counts, seed):
    """95 % interval of a pooled share, resampling whole games (the unit that repeats): [(n, within)] per game."""
    games = [g for g in per_game_counts if g[0]]
    if len(games) < 2:
        return None
    rng, vals = random.Random(seed), []
    for _ in range(BOOT_N):
        pick = [games[rng.randrange(len(games))] for _ in games]
        vals.append(sum(w for _, w in pick) / sum(n for n, _ in pick))
    vals.sort()
    return [round(vals[int(0.025 * (BOOT_N - 1))], 4), round(vals[int(0.975 * (BOOT_N - 1))], 4)]


def late_game(boots, promise):
    """The late-game split of the game-clock claim (no-cue run, late_game_seeds seeds): per segment and age the pooled
    share, a game-level interval, and how many games sit below the promise."""
    out = {"inferred": {}, "estimate": {}}
    parts = ("rest", "h2_last_120", "h1_last_60", "overtime")      # disjoint: together they are the whole game
    for kind, pre, ages in (("inferred", "", ("1", "2", "3")), ("estimate", "est:", ("1", "2", "3", "4", "5"))):
        for seg in SEGMENTS + ("all",):
            for b in ages:
                if seg == "all":
                    per = [(sum(g["seg"].get((pre + p, b), [0, 0])[0] for p in parts), sum(g["seg"].get((pre + p, b), [0, 0])[1] for p in parts)) for g in boots]
                else:
                    per = [tuple(g["seg"].get((pre + seg, b), [0, 0])) for g in boots]
                n, w = sum(x[0] for x in per), sum(x[1] for x in per)
                if not n:
                    continue
                out[kind].setdefault(seg, {})[b] = {"n": n, "within_tolerance": share(w, n), "ci95": boot_ci(per, f"{kind}-{seg}-{b}"),
                                                    "games": sum(1 for x in per if x[0]),
                                                    "games_below_promise": sum(1 for x in per if x[0] and x[1] / x[0] < promise)}
    return out


def real_returns(boots):
    """The held clock against the first reading after a REAL hidden stretch (run real_kept), by grade and age."""
    out = {}
    keys = sorted({k for g in boots for k in g["real"]})
    for grade, b in keys:
        per = [tuple(g["real"].get((grade, b), [0, 0])) for g in boots]
        n, w = sum(x[0] for x in per), sum(x[1] for x in per)
        out.setdefault(grade, {})[b] = {"n": n, "within_tolerance": share(w, n), "ci95": boot_ci(per, f"real-{grade}-{b}")}
    return out


def raw_stream(raws, P):
    """What the hindsight filter removed, and how long its dropped reads agree with each other."""
    raws = [r for r in raws if r is not None]
    if not raws:
        return None
    runs = [x for r in raws for x in r["runs"]]
    far = [x for x in runs if x[2] is None or x[2] > P["clock_correction_max_s"]]
    relock = P["clock_relock_after_s"]
    return {"games": len(raws), "parsed_reads": sum(r["parsed"] for r in raws), "kept_reads": sum(r["kept"] for r in raws),
            "dropped_reads_in_span": sum(r["raw_only_in_span"] for r in raws),
            "runs_of_dropped_reads": len(runs),
            "runs_further_than_clock_correction_max_s": len(far),
            "far_runs_by_duration_s": {k: sum(1 for x in far if lo <= x[0] <= hi) for k, lo, hi in
                                       (("0", 0, 0), ("1-2", 1, 2), ("3-5", 3, 5), ("6-9", 6, 9), ("10-19", 10, 19), ("20+", 20, 10 ** 9))},
            "far_runs_shorter_than_clock_relock_after_s": sum(1 for x in far if x[0] < relock),
            "far_runs_share_shorter_than_clock_relock_after_s": share(sum(1 for x in far if x[0] < relock), len(far))}


def _honesty(summary, field, promise, pick):
    """Grade honesty of one field: pooled over its inferred seconds and at every age with enough of them."""
    out, ok = {}, True
    for n, s in summary.items():
        if not pick(n):
            continue
        ages = s["inferred_by_age"].get(field, {})
        tot = sum(x["n"] for x in ages.values())
        if not tot:
            continue
        pooled = round(sum(x["n"] * x["within_tolerance"] for x in ages.values()) / tot, 4)
        low = {b: x["within_tolerance"] for b, x in ages.items() if x["n"] >= MIN_N_PER_AGE and x["within_tolerance"] < promise}
        out[n] = {"n": tot, "pooled": pooled, "ages_below_promise": low}
        ok = ok and pooled >= promise and not low
    return out, ok


def verdicts(out, P):
    summary = out["summary"]
    v = {}
    promise, other_promise = P["clock_inferred_promise"], P["inferred_promise"]
    # ---- H1: grade honesty. Game clock: pooled and per age in every run, in the late-game split, and at real returns.
    h1, ok = _honesty(summary, "game_clock_s", promise, lambda n: not n.startswith("slot"))
    late = out["late_game"]["inferred"]
    late_low = {g: {b: x["within_tolerance"] for b, x in late.get(g, {}).items()
                    if x["n"] >= MIN_N_PER_AGE and x["within_tolerance"] < promise} for g in GATED_SEGMENTS}
    late_low = {g: x for g, x in late_low.items() if x}
    thin = {g: {b: x["n"] for b, x in late.get(g, {}).items() if x["n"] < MIN_N_PER_AGE} for g in GATED_SEGMENTS}
    thin = {g: x for g, x in thin.items() if x or g not in late}
    real = (out.get("real_returns") or {}).get("inferred", {})
    real_low = {b: x["within_tolerance"] for b, x in real.items() if x["n"] >= MIN_N_PER_AGE and x["within_tolerance"] < promise}
    other, other_ok = {}, True
    for field in HONESTY_FIELDS:
        res, okf = _honesty(summary, field, other_promise, lambda n: True)
        other[field] = res
        other_ok = other_ok and okf
    v["ACC-LS-H1"] = {"promise": promise, "min_n_per_age": MIN_N_PER_AGE, "game_clock_inferred": h1,
                      "late_game_ages_below_promise": late_low, "late_game_segments_with_too_few_seconds": thin,
                      "real_return_ages_below_promise": real_low,
                      "other_fields_promise": other_promise, "other_fields_inferred": other,
                      "pass": ok and not late_low and not real_low and other_ok}
    v["ACC-LS-H2"] = {"violations": {n: s["violations"] for n, s in summary.items()},
                      "pass": all(not s["violations"] for s in summary.values())}
    h3 = {n: s["returns"] for n, s in summary.items() if s["returns"]}
    v["ACC-LS-H3"] = {"returns": h3, "pass": all(r.get("miss_without_log_row", 0) == 0 and
                                                 r.get("second_reading", 0) == r.get("second_reading_observed_and_equal", 0)
                                                 + r.get("second_reading_unconfirmed_and_equal", 0)
                                                 for r in h3.values())}
    # ---- H4: against the plain rule on EVERY reading shown (not on the readings the fuser accepted), with a margin
    margin, worse = P["h4_margin"], {}
    for n, s in summary.items():
        for b, x in s["clock_by_age"].items():
            if x["spec"] is not None and x["last_status"] is not None and x["spec"] < x["last_status"] - margin:
                worse.setdefault(n, {})[b] = [x["spec"], x["last_status"]]
    v["ACC-LS-H4"] = {"compared_with": "plain last-status reckoning on every reading shown", "margin": margin,
                      "ages_where_spec_is_below_last_status_by_more_than_the_margin": worse, "pass": not worse}
    # ---- H5: the full read stream (no hindsight filter), at every second that shows a read
    h5, ok5 = {}, True
    lim, gap_value, gap_claim = P["full_read_wrong_claim_max_share"], P["full_read_no_right_value_max_s"], P["full_read_no_right_claim_max_s"]
    for n, s in summary.items():
        fr = s.get("full_read")
        if not fr:
            continue
        fall = s["unconfirmed_steps"].get("fast", {})                # held as a claim (inferred): it must keep the promise
        h5[n] = {**fr, "max_share_of_wrong_claims": lim, "max_stretch_without_the_right_value_s": gap_value,
                 "max_stretch_without_a_right_claim_s": gap_claim,
                 "unconfirmed_fall_seconds": fall.get("seconds_held", 0), "unconfirmed_fall_share_right": fall.get("share_right")}
        ok5 = ok5 and fr["claim_wrong_observed"] == 0 and fr["raw_only_claim_wrong_observed"] == 0 \
            and fr["claim_wrong_share"] <= lim \
            and fr["longest_stretch_without_the_right_value_s"] <= gap_value \
            and fr["longest_stretch_without_a_right_claim_s"] <= gap_claim \
            and fr["raw_only_steps_up_without_log_row"] == 0 \
            and (fall.get("share_right") is None or fall["share_right"] >= promise)
    v["ACC-LS-H5"] = {"runs": h5, "pass": ok5 if h5 else None}
    shot, ok = _honesty(summary, "shot_clock_s", promise, lambda n: True)
    v["shot_clock_inferred"] = {"promise": promise, "min_n_per_age": MIN_N_PER_AGE, "by_config": shot, "pass": ok}
    return v


# ----------------------------------------------------------------------------------------------- text from numbers
def pc(x):
    return "n/a" if x is None else f"{100 * x:.1f} %"


def quoted_evidence(out):
    """The sentences of config/live_state/*.yaml that quote this file. A spec test rebuilds them from harness.json and
    checks that the YAML still says the same."""
    s = out["summary"]

    def sh(n, b):
        return s[n]["by_age"]["shot_clock_s"][b]["equal"]

    def ca(n, b):
        return s[n]["clock_by_age"][b]["spec"]
    none, stop, some, full = "cues_0.0_0.0_0.0", "cues_0.8_0.0_0.0", "cues_0.8_0.8_0.8", "cues_1.0_1.0_1.0"
    q = {
        "shot_follow": f"following the game clock is within 1 s in {pc(sh('slot_0.0', '1'))} of hidden slot seconds after 1 s with no reset cue at all, and in {pc(sh('slot_0.0', '2'))} after 2 s and {pc(sh('slot_0.0', '3'))} after 3 s; with every reset the bug shows delivered as a cue {pc(sh('slot_1.0', '1'))}, {pc(sh('slot_1.0', '2'))} and {pc(sh('slot_1.0', '3'))}",
        "shot_blind": f"with the whole bug hidden and no cue the reckoned shot clock is within 1 s in {pc(sh(none, '1'))} after 1 s, {pc(sh(none, '2'))} after 2 s and {pc(sh(none, '3'))} after 3 s",
        "shot_horizon": f"within 1 s after 1 s in {pc(sh(none, '1'))} (bug hidden, no cue) and {pc(sh('slot_0.0', '1'))} (slot hidden, no cue); after 2 s in {pc(sh(none, '2'))} and {pc(sh('slot_0.0', '2'))}, and with every visible reset delivered as a cue still only {pc(sh(full, '2'))} and {pc(sh('slot_1.0', '2'))}; after 3 s {pc(sh(full, '3'))} and {pc(sh('slot_1.0', '3'))}",
        "cue_gain": f"with stand-in stop, start and reset cues at recall 0.8 the estimate is within 1 s in {pc(ca(some, '4'))} at 4 s, {pc(ca(some, '6-10'))} at 6-10 s and {pc(ca(some, '11-20'))} at 11-20 s after the last reading, against {pc(ca(none, '4'))}, {pc(ca(none, '6-10'))} and {pc(ca(none, '11-20'))} with no cue",
        "flag": f"{pc(s[none]['running_flag_inferred_right']['share'])} with no cue and {pc(s[some]['running_flag_inferred_right']['share'])} with cues at recall 0.8",
    }
    fa = s[none]["inferred_by_age"]["game_clock_running"]
    q["flag_age"] = f"{pc(fa['1']['within_tolerance'])} at 1 s and {pc(fa['2']['within_tolerance'])} at 2 s with no cue"
    tf = s[stop]["inferred_by_age"]["team_fouls_home"]
    q["nowhistle"] = (f"{pc(tf['11-20']['within_tolerance'])} at 11-20 s and {pc(tf['21-30']['within_tolerance'])} at 21-30 s after its last reading "
                      "(team fouls of the left slot, stop cues at whistle_recall)")
    lg = out["late_game"]["estimate"]

    def e(seg, b):
        return pc(lg[seg][b]["within_tolerance"])
    q["late"] = (f"in the last minute of the second half the reckoned clock is within 1 s in {e('h2_last_60', '1')} at 1 s, {e('h2_last_60', '2')} at 2 s and "
                 f"{e('h2_last_60', '3')} at 3 s after the last reading, and in {e('h2_last_60_running', '2')} and {e('h2_last_60_running', '3')} at 2 s and 3 s "
                 "when the clock was running at that reading")
    gap = max(x["last_status"] - x["spec"] for x in s[none]["clock_by_age"].values())
    q["h4"] = f"the spec rule sits at most {100 * gap:.2f} points below plain last-status at any age with no cue"
    rs = out.get("raw_stream")
    if rs:
        q["relock"] = (f"{rs['runs_further_than_clock_correction_max_s']} runs of reads the hindsight filter dropped sit further than clock_correction_max_s "
                       f"from the kept track, and {rs['far_runs_shorter_than_clock_relock_after_s']} of them ({pc(rs['far_runs_share_shorter_than_clock_relock_after_s'])}) "
                       "last under clock_relock_after_s")
        rr, rk, rh = s["real_raw"]["full_read"], s["real_kept"]["full_read"], s["raw_hidden"]["full_read"]

        def wrong(fr):
            return (f"{fr['claims_wrong']} of {fr['scored_s']:,} seconds that show a read carry a wrong clock claim ({100 * fr['claims_wrong'] / fr['scored_s']:.3f} %), "
                    f"{fr['claim_wrong_observed'] + fr['raw_only_claim_wrong_observed']} of them graded observed")
        q["h5a"] = f"in the run real_raw {wrong(rr)}; in raw_hidden {wrong(rh)}"
        q["h5b"] = (f"the longest stretch with a kept reading on screen and another value held is {rr['longest_stretch_without_the_right_value_s']} s in real_raw, "
                    f"{rh['longest_stretch_without_the_right_value_s']} s in raw_hidden and {rk['longest_stretch_without_the_right_value_s']} s in real_kept")
        q["h5c"] = (f"the longest stretch without a right claim is {rr['longest_stretch_without_a_right_claim_s']} s in real_raw, "
                    f"{rh['longest_stretch_without_a_right_claim_s']} s in raw_hidden and {rk['longest_stretch_without_a_right_claim_s']} s in real_kept")
        st = {n: s[n]["unconfirmed_steps"] for n in ("real_raw", "raw_hidden")}
        n_w = {n: sum(st[n].get(k, {}).get("withdrawn", 0) for k in ("fast", "jump")) for n in st}
        longest = {n: max((st[n].get(k, {}).get("longest_read_time_of_a_withdrawn_step_s", 0) for k in ("fast", "jump")), default=0) for n in st}
        q["confirm"] = (f"{n_w['real_raw']} steps taken against the held track were withdrawn again in the run real_raw and {n_w['raw_hidden']} in raw_hidden; "
                        f"the one read longest had been read for {longest['real_raw']} s and {longest['raw_hidden']} s")
        fa, ju = st["real_raw"].get("fast", {}), st["real_raw"].get("jump", {})
        fh, jh = st["raw_hidden"].get("fast", {}), st["raw_hidden"].get("jump", {})
        q["unconfirmed"] = (f"held unconfirmed, a fall is the right clock in {pc(fa.get('share_right'))} of the seconds that can be scored and another clock in "
                            f"{pc(ju.get('share_right'))} (run real_raw; {pc(fh.get('share_right'))} and {pc(jh.get('share_right'))} in raw_hidden)")
    return q


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * len(head)) + "|"]
    return "\n".join(out + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def ci(x):
    return "n/a" if not x or not x.get("ci95") else f"{100 * x['ci95'][0]:.1f}-{100 * x['ci95'][1]:.1f} %"


def write_readme(out):
    s, v, L = out["summary"], out["verdicts"], out["limits_used"]
    none, stop, some, full = "cues_0.0_0.0_0.0", "cues_0.8_0.0_0.0", "cues_0.8_0.8_0.8", "cues_1.0_1.0_1.0"
    ages = [b for b in ("1", "2", "3", "4", "5", "6-10", "11-20", "21-30", "31+") if b in s[none]["clock_by_age"]]
    a0 = s[none]
    runs = a0["counts"]["runs"]
    lg, rs, rr = out["late_game"], out.get("raw_stream"), out.get("real_returns") or {}
    h1 = v["ACC-LS-H1"]
    inf3 = lg["inferred"]["all"]["3"]
    ok = lambda k: "pass" if v[k]["pass"] else "FAIL"   # noqa: E731
    seg_name = {"h2_last_60": "second half, last 1:00", "h2_last_60_running": "second half, last 1:00, clock running at the last reading",
                "h2_last_120": "second half, last 2:00", "h1_last_60": "first half, last 1:00", "overtime": "overtime", "rest": "rest of the game", "all": "whole game"}
    lines = [
        "# Live game state: replay of the reference fuser on real scorebug readings",
        "",
        f"Generated by `tools/specgen/live_state/harness.py` on {out['date']} (pack {out['pack_version']}). Numbers: `harness.json` in this folder.",
        "Aggregates only. Games are named B01..; no team names, no ids, no frames, no play-by-play rows.",
        "",
        "## What was run",
        "",
        f"- Truth: the kept 1 fps scorebug readings of {out['games']} private MSU broadcasts (the data of `measured_sensors.json`). The kept readings are chosen with hindsight: a filter over the whole game drops reads that do not fit their neighbours.",
        f"- Per game and seed ({out['seeds']} seeds) extra stretches of the bug were hidden on purpose: {pc(out['extra_hidden_share'])} of the visible seconds, "
        f"lengths drawn from the {out['hidden_lengths']['n']:,} real hidden stretches (median {out['hidden_lengths']['p50']} s, p90 {out['hidden_lengths']['p90']} s, p99 {out['hidden_lengths']['p99']} s).",
        f"- The fuser (`fuse.py`) saw only what stayed visible. Every hidden second was scored against the reading it was not shown: {a0['counts']['hidden_s']:,} hidden seconds over {runs} runs per configuration.",
        f"- {len(out['configs'])} configurations: 4 cue runs (no cue; stop cues at 0.8; stop, start and shot-reset cues at 0.8; all three at 1.0), 3 feed runs (score rows of made field goals arriving 0, 15, 45 s late), 3 runs with only the shot-clock slot hidden, and 3 runs on the reads as a live reader gets them (below).",
        "- Cues are a stand-in for whistle audio and CV: the true stop and start instants of the clock, known to 1 s. A cue and the reading of the same second are fed in either order, drawn at random. An assumption sweep, not a measurement (OQ-LS-3).",
        "- The feed delay is not measured (OQ-LS-1): the three delays are a sweep. Free-throw rows are left out because their clock second does not place them in video time.",
        f"- The late-game split uses {lg['seeds']} seeds of the no-cue run; every interval is a 95 % interval from {BOOT_N:,} resamples of whole games.",
        f"- Limits read from the YAML: {', '.join(f'{k} = {val}' for k, val in L.items())}.",
        "",
        "## Verdicts",
        "",
        table(["Check", "What it asks", "Result"], [
            ["ACC-LS-H1", f"seconds graded inferred are right in at least {pc(L['clock_inferred_promise'])}: the game clock (within {L['clock_tolerance_s']} s) pooled, at every age, in the late-game split and at the returns of real hidden stretches; every other field the replay can score, pooled and at every age", ok("ACC-LS-H1")],
            ["ACC-LS-H2", "no null; no clock rise and no score fall without a log row; no observed grade without an observation", ok("ACC-LS-H2")],
            ["ACC-LS-H3", "after a return the value equals the reading at the second reading and is observed, unless the clock is an unconfirmed step; every miss beyond the tolerance has a log row", ok("ACC-LS-H3")],
            ["ACC-LS-H4", f"the spec rule is not more than {100 * v['ACC-LS-H4']['margin']:.1f} points below plain last-status reckoning on every reading shown, at any age", ok("ACC-LS-H4")],
            ["ACC-LS-H5", "on the full read stream no clock graded observed is wrong, with a kept reading on screen or with only a dropped read; wrong claims, the longest stretch with another value held and the longest stretch without a right claim stay under their limits; a fall held as a claim keeps the promise; every step up has its row", ok("ACC-LS-H5") if v["ACC-LS-H5"]["pass"] is not None else "not run"],
            ["shot clock", "shot-clock seconds graded inferred meet the same promise", ok("shot_clock_inferred")],
        ]),
        "",
        "## The number that tests the horizon",
        "",
        f"At 3 s after the last reading - the last second the spec calls inferred - the value is within 1 s in **{pc(inf3['within_tolerance'])}** of inferred seconds "
        f"(n = {inf3['n']:,} over {lg['seeds']} seeds; 95 % interval {ci(inf3)}). The promise is {pc(L['clock_inferred_promise'])}. "
        f"Pooled over ages 1 to 3 it is {pc(a0['clock_by_grade']['inferred']['within_tolerance'])}, but {pc(a0['inferred_by_age']['game_clock_s']['1']['n'] / a0['clock_by_grade']['inferred']['n'])} of those seconds are age 1, "
        "which no rule can miss: a clock cannot move more than 1 s in 1 s.",
        "",
        "## Game clock: share of hidden seconds within 1 s, by seconds since the last reading",
        "",
        table(["Age (s)", "n", "Spec rule, no cue", "Plain last status", "Plain hold", "Plain run", "Spec, stop cues 0.8", "Spec, all cues 0.8", "Spec, all cues 1.0"],
              [[b, f"{a0['clock_by_age'][b]['n']:,}", pc(a0["clock_by_age"][b]["spec"]), pc(a0["clock_by_age"][b]["last_status"]), pc(a0["clock_by_age"][b]["hold"]),
                pc(a0["clock_by_age"][b]["run"]), pc(s[stop]["clock_by_age"][b]["spec"]), pc(s[some]["clock_by_age"][b]["spec"]), pc(s[full]["clock_by_age"][b]["spec"])] for b in ages]),
        "",
        "With no cue the spec rule is last-status reckoning on the readings the fuser accepted. Plain last status takes every reading shown; the two differ where the fuser refused a reading. So ACC-LS-H4 tests one thing in the no-cue runs: what refusing readings costs. The cue columns are a sweep of an assumption.",
        "",
        "## Grade honesty of the game clock",
        "",
        table(["Run", "Inferred seconds", "Within 1 s", "At 1 s", "At 2 s", "At 3 s", "Worst game", "Median game", "Carried: within 1 s (no claim)"],
              [[n, f"{s[n]['clock_by_grade']['inferred']['n']:,}", pc(s[n]["clock_by_grade"]["inferred"]["within_tolerance"]),
                *[pc(s[n]["inferred_by_age"]["game_clock_s"].get(b, {}).get("within_tolerance")) for b in ("1", "2", "3")],
                pc(s[n]["inferred_clock_per_game"]["min"]), pc(s[n]["inferred_clock_per_game"]["median"]),
                pc(s[n]["clock_by_grade"]["carried"]["within_tolerance"])] for n in (none, stop, some, full)]),
        "",
        f"- The guaranteed interval [last reading - elapsed time, last reading] held the true clock in {100 * a0['clock_interval_holds_truth']:.2f} % of hidden seconds on the kept readings"
        + (f" and in {100 * s['raw_hidden']['clock_interval_holds_truth']:.2f} % when the fuser was shown every parsed read." if "raw_hidden" in s else ".")
        + f" An unconfirmed clock gives no interval: {a0['clock_interval_not_given_s']:,} hidden seconds are not in this count.",
        f"- The running flag graded inferred was right in {pc(a0['running_flag_inferred_right']['share'])} of hidden seconds with no cue and {pc(s[some]['running_flag_inferred_right']['share'])} with cues at 0.8. It is held to `inferred_promise` like every other field (table below).",
        f"- Unknown is never a claim: {a0['clock_by_grade'].get('unknown', {}).get('n', 0):,} hidden seconds were graded unknown with no cue.",
        "",
        "## Late in the game (no cue)",
        "",
        "Seconds the spec graded inferred, by where in the game they fall. A cell with fewer than "
        f"{MIN_N_PER_AGE} seconds is reported, not held to the promise.",
        "",
        table(["Segment", "Age (s)", "Inferred seconds", "Within 1 s", "95 % interval", "Games below the promise"],
              [[seg_name[g], b, f"{x['n']:,}", pc(x["within_tolerance"]), ci(x), f"{x['games_below_promise']} of {x['games']}"]
               for g in ("all",) + SEGMENTS for b, x in sorted(lg["inferred"].get(g, {}).items())]),
        "",
        "The estimate itself, whatever its grade: this is why the claim ends after "
        f"{L['clock_inferred_max_last_minute_s']} s once the clock shows tenths.",
        "",
        table(["Segment", "1 s", "2 s", "3 s", "4 s", "5 s"],
              [[seg_name[g]] + [f"{pc(lg['estimate'][g][b]['within_tolerance'])} ({ci(lg['estimate'][g][b])})" if b in lg["estimate"].get(g, {}) else "-" for b in ("1", "2", "3", "4", "5")]
               for g in SEGMENTS if g in lg["estimate"]]),
        "",
        f"Overtime rests on {max((x['games'] for x in lg['inferred'].get('overtime', {}).values()), default=0)} games. Its numbers are shown; no statement about overtime in general can be made from them.",
        "",
        "## Real hidden stretches",
        "",
        "Run `real_kept`: nothing hidden on purpose. The held clock is scored against the first reading after each real hidden stretch.",
        "",
        table(["Grade held", "Age (s)", "Returns", "Within 1 s", "95 % interval"],
              [[g, b, f"{x['n']:,}", pc(x["within_tolerance"]), ci(x)] for g in ("inferred", "carried") for b, x in sorted(rr.get(g, {}).items(), key=lambda kv: AGE_ORDER.index(kv[0]))]),
        "",
        "Inside the 3 s horizon real stretches are harder than the stretches made on purpose, not easier: short real gaps fall on a running clock more often (`measured_sensors.json`: the clock was stopped in 27 % of real stretches of 1-2 s, against 41 % of all seconds). For stretches of 6 s and more real ones are easier, because they sit at dead balls.",
        "",
        "## Other fields graded inferred",
        "",
        f"Every field the replay can score is held to `inferred_promise` ({pc(v['ACC-LS-H1']['other_fields_promise'])}), pooled and at every age with at least {MIN_N_PER_AGE} seconds. Team fouls and timeouts are graded inferred only in runs with a whistle stand-in.",
        "",
        table(["Field", "Run", "Inferred seconds", "Right", "Ages below the promise"],
              [[f, n, f"{x['n']:,}", pc(x["pooled"]), ", ".join(x["ages_below_promise"]) or "none"]
               for f in HONESTY_FIELDS for n, x in h1["other_fields_inferred"].get(f, {}).items() if n in (none, stop, some)]),
        "",
        "Not scored by the replay, so not proven: every field that needs pixels, the feed for anything but made field goals, and the shot-clock status. The pack still grades them inferred in places; ACC-LS-H1 lists that as open until gold-v1.",
        "",
    ]
    if rs:
        fr = {n: s[n]["full_read"] for n in ("real_kept", "real_raw", "raw_hidden") if n in s}
        rows_of = lambda n, kind: s[n]["log_rows"].get("state_corrections", {}).get("game_clock_s", {}).get(kind, 0)   # noqa: E731
        kinds = (("fast", "fall faster than time (held inferred)"), ("jump", "another clock (held carried)"), ("back", "the old track back (held carried)"))
        raw_runs = [n for n in fr if fr[n]["raw_only_s"]]
        lines += [
            "## The full read stream",
            "",
            f"A live reader has no hindsight. Of {rs['parsed_reads']:,} parsed clock reads the filter kept {rs['kept_reads']:,}; {rs['dropped_reads_in_span']:,} dropped reads lie inside the games. "
            f"They come in {rs['runs_of_dropped_reads']} runs of reads that agree with each other; {rs['runs_further_than_clock_correction_max_s']} runs sit further than {L['clock_correction_max_s']} s from the kept track, "
            f"and {rs['far_runs_shorter_than_clock_relock_after_s']} of those ({pc(rs['far_runs_share_shorter_than_clock_relock_after_s'])}) last under {L['clock_relock_after_s']} s. "
            "In `real_raw` and `raw_hidden` the fuser is shown all of them. It is scored at every second that shows a read: against the kept reading where there is one, "
            "and against the kept readings before and after where only a dropped read is on screen. Those are the seconds a misread that persists is taken in.",
            "",
            "Seconds with a kept reading on screen:",
            "",
            table(["Run", "Seconds", "Observed and wrong", "Inferred and wrong", "Wrong by 100 s or more", "No claim while readable", "Longest stretch with another value held (s)", "Longest stretch without a right claim (s)"],
                  [[n, f"{x['kept_s']:,}", x["claim_wrong_observed"], x["claim_wrong_inferred"], x["claim_wrong_by_100_s_or_more"], f"{x['no_claim_while_readable']:,}",
                    x["longest_stretch_without_the_right_value_s"], x["longest_stretch_without_a_right_claim_s"]] for n, x in fr.items()]),
            "",
            "Seconds with only a dropped read on screen:",
            "",
            table(["Run", "Seconds", "Observed and wrong", "Inferred and wrong", "Wrong by 100 s or more", "No claim", "Ran on, then put back: observed", "Ran on, then put back: inferred", "Steps up that ended one", "Steps up without a log row", "Not scored (period boundary)"],
                  [[n, f"{fr[n]['raw_only_s']:,}", fr[n]["raw_only_claim_wrong_observed"], fr[n]["raw_only_claim_wrong_inferred"], fr[n]["raw_only_claim_wrong_by_100_s_or_more"],
                    f"{fr[n]['raw_only_no_claim']:,}", fr[n]["raw_only_ran_on_observed"], fr[n]["raw_only_ran_on_inferred"], fr[n]["raw_only_steps_up"],
                    fr[n]["raw_only_steps_up_without_log_row"], fr[n]["raw_only_not_scored_s"]] for n in raw_runs]),
            "",
            table(["Run", "Wrong claims of all scored seconds", "Readings refused", "Rows: official correction", "Rows: relock", "Rows: step withdrawn"],
                  [[n, f"{x['claims_wrong']} of {x['scored_s']:,} ({100 * x['claim_wrong_share']:.3f} %)", f"{s[n]['counts']['rejected_reads']:,}",
                    rows_of(n, "official_clock_correction"), rows_of(n, "relock_after_persistent_reading"), rows_of(n, "unconfirmed_step_withdrawn")] for n, x in fr.items()]),
            "",
            f"- Wrong, with a kept reading on screen: more than {L['clock_tolerance_s']} s from it, or in another period. With only a dropped read on screen: more than {L['clock_tolerance_s']} s outside the two kept readings around it, or in another period.",
            f"- Ran on, then put back: the read on screen ticked on below the next kept reading, where a running clock can be, and the clock then stepped up by at most {L['clock_correction_max_s']} s. "
            "A clock that ran on after a whistle and was put back by the officials looks like this (R-IV-05). So does a misread close to the track. The kept readings cannot tell the two apart, so these seconds are counted apart, not as right and not as wrong. Each step up that ended one must leave a `state_corrections` row.",
            "- `raw_hidden` is summed over the seeds. The seconds of `real_kept` and `real_raw` are counted once.",
            "",
            "### A clock taken against the held track is unconfirmed",
            "",
            f"A reading the held clock cannot have reached is refused until it has stood: two readings for a fall of at most {L['clock_correction_max_s']} s faster than time, {L['clock_relock_after_s']} s for another clock. "
            f"Then it is taken with a log row, but not trusted. A fall is held inferred and another clock is held carried, with no guaranteed interval, until it has been read for {L['clock_relock_confirm_after_s']} s with no reading of the old track in between, "
            "or a scorebook row lies on it that the old track cannot have reached, or a review answer sets the clock. "
            f"If readings fit the old track again the step is withdrawn with a `state_corrections` row, and the old track is held carried until it has been read for {L['clock_relock_after_s']} s. "
            "The period label and the running flag read with an unconfirmed clock are graded no better than it.",
            "",
            table(["Run", "Step", "Taken", "Withdrawn", "Confirmed by standing", "Confirmed by a scorebook row", "Longest read time of a withdrawn step (s)", "Scored seconds held", "Right value"],
                  [[n, label, st.get("taken", "-") if k != "back" else "-", st.get("withdrawn", 0), st.get("confirmed_by_standing", 0), st.get("confirmed_by_scorebook", 0),
                    st.get("longest_read_time_of_a_withdrawn_step_s", 0) if k != "back" else "-", f"{st.get('seconds_held', 0):,}", pc(st.get("share_right"))]
                   for n in fr for k, label in kinds for st in [s[n]["unconfirmed_steps"].get(k)] if st]),
            "",
            f"- This table is the evidence of the two grades. A fall held unconfirmed is the right clock in at least {pc(L['clock_inferred_promise'])} of its scored seconds in every run, so it may be a claim (ACC-LS-H5 holds it to the promise). Another clock held unconfirmed is not, so it is carried.",
            f"- `clock_relock_confirm_after_s` = {L['clock_relock_confirm_after_s']} s is about twice the longest read time of a step that was withdrawn. It rests on few steps in 33 games. A misread that is read for longer would be graded observed.",
            "- The full-read runs have no feed, so no step is confirmed by a scorebook row there. That rule runs in the synthetic rule tests and in the feed runs: a row confirmed "
            + ", ".join(f"{s[n]['unconfirmed_steps'].get('jump', {}).get('confirmed_by_scorebook', 0)} of {s[n]['unconfirmed_steps'].get('jump', {}).get('taken', 0)} relocks in `{n}`"
                        for n in ("feed_0s", "feed_15s", "feed_45s") if n in s) + " (made field goals only, three seeds).",
            "- The kept readings hold jumps too (cuts in the recordings: time is missing, the clock is right). Each costs "
            f"{L['clock_relock_after_s']} s in which the new clock is refused and then {L['clock_relock_confirm_after_s']} s of readings with the right value held carried. That is the longest stretch without a right claim in `real_kept`.",
            "",
        ]
        if EARLIER.exists():
            ev = json.loads(EARLIER.read_text())
            now = fr["real_raw"]
            lines += [
                "### Earlier versions on the same seconds",
                "",
                f"Run `real_raw`, scored the same way ({now['kept_s']:,} seconds with a kept reading, {now['raw_only_s']:,} with only a dropped read). {ev['how']}",
                "",
                table(["Version", "Kept reading: observed and wrong", "Kept reading: inferred and wrong", "Dropped read only: observed and wrong", "Dropped read only: inferred and wrong",
                       "Ran on, then put back: observed", "Longest stretch with another value held (s)", "Longest stretch without a right claim (s)"],
                      [[name, x["claim_wrong_observed"], x["claim_wrong_inferred"], x["raw_only_claim_wrong_observed"], x["raw_only_claim_wrong_inferred"],
                        x["raw_only_ran_on_observed"], x["longest_stretch_without_the_right_value_s"], x["longest_stretch_without_a_right_claim_s"]]
                       for name, x in list(ev["real_raw"].items()) + [[f"{out['pack_version']} now", now]]]),
                "",
                "- Scored only where a kept reading is on screen, every version shows 0 seconds observed and wrong. That count could not see the defect: a misread that persists is taken at seconds whose read the filter dropped. ACC-LS-H5 counts both kinds of second now.",
                f"- {ev['note']}",
                "",
            ]
    lines += [
        "## Returns of the bug",
        "",
        table(["Returns", "Second reading observed and equal", "Misses beyond the tolerance", "Misses without a log row", "Log rows without a miss", "Readings refused", "Clock fell faster than time (logged)"],
              [[f"{a0['returns']['n']:,}", f"{a0['returns']['second_reading_observed_and_equal']:,} of {a0['returns']['second_reading']:,}",
                f"{a0['returns']['miss_beyond_tolerance']:,}", a0["returns"].get("miss_without_log_row", 0), a0["returns"].get("log_row_without_miss", 0), a0["counts"]["rejected_reads"],
                a0["log_rows"].get("latency_report", {}).get("game_clock_s", {}).get("clock_fell_faster_than_time", 0)]]),
        "",
        f"Upward clock steps that stood for two readings (logged as corrections, R-IV-05): {a0['log_rows'].get('state_corrections', {}).get('game_clock_s', {}).get('official_clock_correction', 0)} in {runs} runs; "
        f"{s['real_kept']['log_rows'].get('state_corrections', {}).get('game_clock_s', {}).get('official_clock_correction', 0) if 'real_kept' in s else 'n/a'} in the 33 games with nothing hidden. "
        "A step of one display step is now a correction with its row (0.1.0 took it silently and counted 0). A log row without a miss is such a step at a return.",
        "",
        "## Score total (always carried when the bug is hidden and no CV watches the rim: no claim)",
        "",
        table(["Run", "Equal to the hidden bug reading", "Equal to the bug now or within the confirm window", "Catch-up after a changed stretch: n", "p50 (s)", "p90 (s)", "Flags: bug differs from scorebook"],
              [[n, pc(s[n]["by_grade"]["score_total"]["carried"]["equal"]), pc(s[n]["score_equal_to_bug_now_or_within_window"]["share"]),
                s[n]["score_catch_up_s"]["n"], s[n]["score_catch_up_s"]["p50"], s[n]["score_catch_up_s"]["p90"],
                s[n]["log_rows"].get("scoreboard_flags", {}).get("score_total", {}).get("bug_differs_from_scorebook", 0)] for n in (none, "feed_0s", "feed_15s", "feed_45s")]),
        "",
        table(["Age of the held score (s)"] + ages, [["Equal to the hidden reading, no feed"] + [pc(a0["by_age"]["score_total"].get(b, {}).get("equal")) for b in ages]]),
        "",
        "## Shot clock: share within 1 s, by seconds since its last reading",
        "",
        table(["Run"] + ages[:6], [[label] + [pc(s[n]["by_age"]["shot_clock_s"].get(b, {}).get("equal")) for b in ages[:6]] for label, n in
                                    (("Bug hidden, no cue", none), ("Bug hidden, all cues 0.8", some), ("Bug hidden, all cues 1.0", full),
                                     ("Slot hidden, no cue", "slot_0.0"), ("Slot hidden, reset cues 0.8", "slot_0.8"), ("Slot hidden, reset cues 1.0", "slot_1.0"))]),
        "",
        f"Shot-clock readings refused (out of range, or a single odd step): {a0['counts'].get('rejected_shot_reads', 0):,} in {runs} runs.",
        "",
        "## Other fields while the bug is hidden (no cue)",
        "",
        table(["Field", "Grade", "n", "Equal to the hidden reading"],
              [[f, g, f"{x['n']:,}", pc(x["equal"])] for f in ("period", "score_total", "team_fouls_home", "team_fouls_away", "timeouts_left_home", "timeouts_left_away")
               for g, x in sorted(a0["by_grade"].get(f, {}).items())]),
        "",
        "Team fouls and timeouts are compared with the bug, which itself trails the foul (median 7 s, `measured_sensors.json`); home and away here are the left and right slot of the bug. A quarantined score is shown to no consumer.",
        "",
        "## What the replay changed in the spec",
        "",
        "- 0.1.0. Shot clock: graded inferred for 1 s after its last reading (was 3 s and 5 s). Cues: a cue re-anchors the estimate and restarts the carried limit, not the inferred limit of the clock value.",
        f"- 0.1.1, after the independent check. A clock taken against the held track is no longer graded observed on its own persistence: a fall faster than time is held inferred and another clock carried until it has been read for {L['clock_relock_confirm_after_s']} s, a scorebook row backs it, or the old track returns and the step is withdrawn. The full read stream is scored at the seconds with only a dropped read too.",
        f"- 0.1.1. Game clock: once the last reading is below one minute the claim ends after {L['clock_inferred_max_last_minute_s']} s (was {L['clock_inferred_max_s']} s everywhere). Running flag: inferred for {L['running_flag_inferred_max_s']} s (was {L['clock_inferred_max_s']} s). Team fouls and timeouts with no whistle heard: inferred for {L['no_whistle_inferred_max_s']} s (was without limit).",
        f"- 0.1.1. A clock reading the held clock cannot have reached is refused until it has stood for {L['clock_relock_after_s']} s. A new counter value, an upward clock step and a period step wait {L['replay_guard_s']} s for the replay detector.",
        f"- The game-clock horizon of {L['clock_inferred_max_s']} s above one minute stands.",
        "",
        "## What this proves and what it cannot prove",
        "",
        "- Proves, on the kept readings: inferred clock values keep the promise pooled, at every age, in every game and in the late-game split; carried and unknown values are marked as such; nothing is null; every correction and every miss leaves a log row.",
        "- Shows, on every parsed read of these 33 games: no clock graded observed was wrong, at the seconds with a kept reading and at the seconds with only a dropped read. The fuser pays with seconds in which it makes no claim. This is a count on these games, not a proof: a misread that is read for longer than `clock_relock_confirm_after_s`, or one that fits where the clock can have run while the bug was away, would be graded observed.",
        "- Does not prove that cues help. The cue runs deliver the true stop and start instants; they show what a perfect cue of that recall would give, not what audio or CV will give.",
        "- Cannot prove: anything at finer than 1 s (R-SR-01 asks 0.1 s under one minute); the bug itself is the truth here, so a late or wrong bug is not seen.",
        "- Cannot prove: replays and breaks. The replay has no stand-in for the replay detector, so the freeze rules run only in the synthetic rule tests. Some dropped reads sit where a real detector would have frozen the state.",
        "- Cannot prove: what the bug showed at a second whose read the filter dropped. Those seconds are scored against the kept readings around them, and a clock that ran on and was put back is counted apart.",
        "- Cannot prove: the real feed delay (swept), made-basket detection by CV (not in the replay), lineups, possession or any field that needs pixels. Overtime rests on two games.",
        "",
        "## Per game: inferred game-clock seconds within 1 s (no cue)",
        "",
        table(["Game", "Inferred seconds", "Within 1 s"], [[r["game"], r["inferred_clock_s"], pc(r["inferred_within_tolerance"])] for r in out["per_game"] if r["config"] == none]),
        "",
    ]
    README.write_text("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=0, help="first N games only (0 = all)")
    ap.add_argument("--seeds", type=int, default=0, help="0 = the seeds param of core.yaml")
    ap.add_argument("--late-seeds", type=int, default=None, help="seeds of the late-game split (default: late_game_seeds of core.yaml)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    spec = fuse.Spec()
    P = spec.P
    games = mr.load_games()
    if not games:
        raise SystemExit("no private scorebug reads found under " + str(mr.STATE))
    codes = json.loads((mr.PRIV_OUT / "game_codes.json").read_text())
    if P["hidden_length_source"] != "measured":
        raise SystemExit("hidden_length_source must be 'measured'")
    lengths = [b[0] - a[0] - 1 for g in games for a, b in zip(g["align"]["samples"], g["align"]["samples"][1:])
               if a[1] == b[1] and b[0] - a[0] >= 2]
    todo = [(g["key"], codes[g["key"]]) for g in games][: a.games or None]
    del games
    seeds = a.seeds or P["seeds"]
    late_seeds = a.late_seeds if a.late_seeds is not None else P["late_game_seeds"]
    A, rows, boots, raws = Counter(), [], [], []
    with Pool(min(2, max(1, a.workers))) as pool:              # at most 2 worker processes (shared machine)
        data = pool.map(_prepare_worker, todo, chunksize=1)
        for part, r, boot, raw in pool.imap_unordered(run_game, [(d, seeds, lengths, late_seeds) for d in data], chunksize=1):
            for key, v in part.items():
                A[key] = max(A[key], v) if str(key[-1]).startswith("longest_") else A[key] + v
            rows.extend(r)
            boots.append(boot)
            raws.append(raw)
    boots.sort(key=lambda b: b["game"])                        # the same resamples whatever order the workers finish in
    tree = nest(A)
    summary = summarise(tree, rows, P)
    out = {
        "what": "Real-data replay of the reference fuser (tools/specgen/live_state/harness.py).",
        "date": time.strftime("%Y-%m-%d"),
        "pack_version": spec.core["version"],
        "games": len(todo), "seeds": seeds, "late_game_seeds": max(seeds, late_seeds), "resolution_s": 1,
        "extra_hidden_share": P["extra_hidden_share"], "hidden_lengths": mr.dist(lengths),
        "configs": configs(P),
        "limits_used": {k: P[k] for k in ("clock_inferred_max_s", "clock_inferred_max_last_minute_s", "clock_carried_max_s", "clock_tolerance_s",
                                         "clock_inferred_promise", "inferred_promise", "running_flag_inferred_max_s", "no_whistle_inferred_max_s",
                                         "scorebug_down_after_s", "scorebug_up_after_reads", "replay_guard_s", "clock_correction_max_s",
                                         "clock_relock_after_s", "clock_relock_confirm_after_s", "shot_clock_carried_max_s", "shot_clock_inferred_max_s",
                                         "counter_stale_after_s", "pbp_to_bug_window_s", "full_read_wrong_claim_max_share",
                                         "full_read_no_right_value_max_s", "full_read_no_right_claim_max_s")},
        "late_game": {"config": no_cue_name(P), "seeds": max(seeds, late_seeds), **late_game(boots, P["clock_inferred_promise"])},
        "real_returns": real_returns(boots),
        "raw_stream": raw_stream(raws, P),
        "summary": summary,
        "per_game": sorted(rows, key=lambda r: (r["config"], r["game"])),
        "run_seconds": round(time.time() - t0, 1),
    }
    out["verdicts"] = verdicts(out, P)
    if not a.no_write:
        OUT.write_text(json.dumps(out, indent=1) + "\n")
        write_readme(out)
    v = out["verdicts"]
    print(json.dumps({k: x["pass"] for k, x in v.items()}))
    print(f"{len(todo)} games, {seeds} seeds, {len(configs(P))} configs, {out['run_seconds']} s")
    return out


if __name__ == "__main__":
    main()
