"""Regression tests of the independent check of the 0.1.1 change set (finding C1-01).

A clock taken against the held track is unconfirmed: it is never graded observed on its own persistence. The replay
check ACC-LS-H5 scores the seconds that show only a read the hindsight filter dropped, because that is where a misread
that persists is taken. Every limit is read from the YAML, never typed here."""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "specgen" / "live_state"))
import fuse  # noqa: E402
import harness  # noqa: E402

SPEC = fuse.Spec()
P = SPEC.P
TOL, BIG = P["clock_tolerance_s"], P["clock_correction_max_s"]
RELOCK, CONFIRM = int(P["clock_relock_after_s"]), int(P["clock_relock_confirm_after_s"])
NEED, GUARD = P["scorebug_up_after_reads"], P["replay_guard_s"]
RESULT = REPO / "results" / "live_state_test" / "harness.json"
EARLIER = REPO / "results" / "live_state_test" / "full_read_earlier.json"


def bug(f, t, clock_s, period=1):
    f.feed_msg({"t": t, "kind": "bug", "period": period, "clock_s": clock_s})
    return f.snapshot()


def rows(f, kind):
    return [r for r in f.log if r["kind"] == kind]


def started(start=1000, n=6, **kw):
    """A fuser that has read a running clock for n seconds: start, start - 1, ..."""
    f = fuse.Fuser(SPEC, **kw)
    for t in range(n):
        bug(f, t, start - t)
    assert f.snapshot()["game_clock_s"]["grade"] == "observed"
    return f


# ------------------------------------------------------------------------------------------- the fuser: another clock
def test_a_misread_that_stands_for_30_s_is_never_graded_observed():
    """The finding itself: the bug shows another clock, ticking, for 30 s. The true clock stands at 995."""
    f = started()
    for i in range(30):
        s = bug(f, 6 + i, 400 - i)
        c, per, run = s["game_clock_s"], s["period"], s["game_clock_running"]
        assert c["grade"] != "observed", (i, c)
        if c["value"] != "unknown" and abs(c["value"] - 995) > 6 + i + TOL:    # it shows the other clock
            assert c["grade"] == "carried" and c["unconfirmed"] == "jump", (i, c)   # no claim
            assert c["lo"] is None and c["hi"] is None                         # and no guaranteed interval
            assert per["grade"] == "carried" and run["grade"] not in ("observed", "confirmed"), (i, per, run)
    assert f.snapshot()["game_clock_s"]["value"] == 400 - 29                  # the value is taken, with its row
    relock = rows(f, "relock_after_persistent_reading")
    assert len(relock) == 1 and relock[0]["log"] == "state_corrections" and relock[0]["grade"] == "carried"
    assert not fuse.win_probability_valid(SPEC, f.snapshot())                 # a consumer of the clock gets no claim
    # the true clock is back: the step is withdrawn after two readings, with a row, and never was a claim
    for i in range(RELOCK + 2):
        s = bug(f, 36 + i, 995)
        if i >= 1:
            assert s["game_clock_s"]["value"] == 995, (i, s["game_clock_s"])
        if 1 <= i < RELOCK:
            assert s["game_clock_s"]["grade"] == "carried" and s["game_clock_s"]["unconfirmed"] == "back"
    back = rows(f, "unconfirmed_step_withdrawn")
    assert len(back) == 1 and back[0]["log"] == "state_corrections" and back[0]["step"] == "jump"
    s = f.snapshot()
    assert (s["game_clock_s"]["value"], s["game_clock_s"]["grade"], s["game_clock_s"]["unconfirmed"]) == (995, "observed", None)
    assert s["game_clock_s"]["lo"] == 995 and s["period"]["grade"] == "observed"


def test_a_clock_taken_by_relock_is_observed_only_after_it_has_been_read_for_the_confirm_time():
    """A real jump (time is missing from the stream): the value is shown at once, the claim waits."""
    f = started()
    t, seen = 6, []
    while t < 6 + RELOCK + CONFIRM + 5:
        s = bug(f, t, 700)["game_clock_s"]
        seen.append((t, s["value"], s["grade"]))
        t += 1
    taken = next(x[0] for x in seen if x[1] == 700)
    assert taken == 6 + RELOCK
    first_observed = next(x[0] for x in seen if x[2] == "observed")
    assert first_observed == 6 + CONFIRM                                      # read since t = 6: the readings before the relock count
    assert all(g == "carried" for tt, v, g in seen if taken <= tt < first_observed)
    done = rows(f, "unconfirmed_step_confirmed")
    assert len(done) == 1 and done[0]["by"] == "standing" and done[0]["step"] == "jump"
    assert f.snapshot()["game_clock_s"]["lo"] == 700 and f.snapshot()["period"]["grade"] == "observed"


def test_only_time_in_which_the_clock_is_read_counts_towards_the_confirm_time():
    f = started()
    for i in range(RELOCK + 5):
        bug(f, 6 + i, 700)
    t = 6 + RELOCK + 5 + 10 * CONFIRM                                          # the bug is away for a long time
    for i in range(20):
        s = bug(f, t + i, 700)
        assert s["game_clock_s"]["grade"] == "carried" and s["game_clock_s"]["unconfirmed"] == "jump", i
    assert rows(f, "unconfirmed_step_confirmed") == []


def test_a_reading_of_the_old_track_makes_the_unconfirmed_clock_stand_anew():
    f = started()
    for i in range(CONFIRM - 20):                                             # the other clock, nearly confirmed
        bug(f, 6 + i, 700)
    t = 6 + CONFIRM - 20
    assert f.snapshot()["game_clock_s"]["unconfirmed"] == "jump"
    bug(f, t, 990)                                                            # one reading where the old clock can be
    for i in range(1, CONFIRM - 1):
        s = bug(f, t + i, 700)
        assert s["game_clock_s"]["grade"] == "carried", i                     # the count began again
    assert bug(f, t + CONFIRM + 2, 700)["game_clock_s"]["grade"] == "carried"


def test_a_label_that_comes_with_another_clock_is_not_observed_and_the_old_label_returns():
    """The period label flips for 15 s while the clock goes on (a label misread that persists)."""
    f = fuse.Fuser(SPEC)
    for t in range(6):
        bug(f, t, 900 - t, period=2)
    for i in range(15):
        s = bug(f, 6 + i, 894 - i, period=1)
        assert s["period"]["grade"] not in ("observed", "confirmed"), (i, s["period"])
        if s["period"]["value"] == 1:
            assert s["period"]["grade"] == "carried" and s["game_clock_s"]["grade"] == "carried"
    assert f.snapshot()["period"]["value"] == 1
    for i in range(RELOCK + 2):
        s = bug(f, 21 + i, 879 - i, period=2)
    assert (s["period"]["value"], s["period"]["grade"]) == (2, "observed")
    assert (s["game_clock_s"]["value"], s["game_clock_s"]["grade"]) == (879 - RELOCK - 1, "observed")
    assert [r["step"] for r in rows(f, "unconfirmed_step_withdrawn")] == ["jump"]
    assert all(c.value is None or c.value != 0 or c.src != "rule" for c in f.k.values())   # no foul reset by a withdrawn label


def test_a_scorebook_row_backs_a_relock_only_when_the_old_track_cannot_have_reached_it():
    def relocked():
        f = started(feed=True)
        for i in range(RELOCK + 3):
            bug(f, 6 + i, 700 - i)                                            # 700 .. : about 290 s of game time ahead
        assert f.snapshot()["game_clock_s"]["unconfirmed"] == "jump"
        return f, 6 + RELOCK + 3
    f, t = relocked()                                                         # a row on the track, far ahead of the old clock
    f.feed_msg({"t": t, "kind": "pbp", "field": "score_home", "value": 2, "period": 1, "clock_s": 695})
    assert f.snapshot()["game_clock_s"]["unconfirmed"] is None
    assert [r["by"] for r in rows(f, "unconfirmed_step_confirmed")] == ["pbp_feed"]
    bug(f, t, 700 - (RELOCK + 3))
    assert bug(f, t + 1, 700 - (RELOCK + 4))["game_clock_s"]["grade"] == "observed"
    g, t = relocked()                                                         # a row about a time before the relocked track
    g.feed_msg({"t": t, "kind": "pbp", "field": "score_home", "value": 2, "period": 1, "clock_s": 990})
    assert g.snapshot()["game_clock_s"]["unconfirmed"] == "jump"
    h = started(feed=True)                                                    # the other clock shows an EARLIER game time
    for i in range(RELOCK + 3):
        bug(h, 6 + i, 1100)
    h.feed_msg({"t": 6 + RELOCK + 3, "kind": "pbp", "field": "score_home", "value": 2, "period": 1, "clock_s": 1100})
    assert h.snapshot()["game_clock_s"]["unconfirmed"] == "jump"              # a row about the past proves nothing (a replayed bug)
    k = started(feed=True)                                                    # a jump the old clock can reach while the row is on its way
    for i in range(RELOCK + 3):
        bug(k, 6 + i, 950)
    k.advance(60)
    k.feed_msg({"t": 60, "kind": "pbp", "field": "score_home", "value": 2, "period": 1, "clock_s": 950})
    assert k.snapshot()["game_clock_s"]["unconfirmed"] == "jump"


def test_a_review_answer_backs_the_clock():
    f = started()
    for i in range(RELOCK + 3):
        bug(f, 6 + i, 700)
    f.feed_msg({"t": 6 + RELOCK + 3, "kind": "human", "field": "game_clock_s", "value": 700})
    s = f.snapshot()["game_clock_s"]
    assert (s["grade"], s["unconfirmed"], s["lo"]) == ("observed", None, 700)


# -------------------------------------------------------------------------------------- the fuser: a fall faster than time
def test_a_lost_leading_digit_in_the_last_seconds_is_a_claim_but_never_observed():
    """13.5 is read as 2.3 for six seconds (the leading digit is lost), then the clock is back."""
    f = fuse.Fuser(SPEC)
    for t in range(4):
        bug(f, t, 13.5)
    for i in range(6):
        s = bug(f, 4 + i, 2.3)["game_clock_s"]
        assert s["grade"] != "observed", (i, s)
        if s["value"] == 2.3:
            assert s["grade"] == "inferred" and s["unconfirmed"] == "fast" and s["lo"] is None
    assert rows(f, "clock_fell_faster_than_time") and rows(f, "relock_after_persistent_reading") == []
    bug(f, 10, 13.5)
    s = bug(f, 11, 13.5)["game_clock_s"]                                      # two readings of the old track: the fall is withdrawn
    assert (s["value"], s["grade"], s["unconfirmed"]) == (13.5, "carried", "back")
    back = rows(f, "unconfirmed_step_withdrawn")
    assert [(r["step"], r["log"]) for r in back] == [("fast", "state_corrections")]
    assert rows(f, "official_clock_correction") == []                         # not an official correction
    for i in range(RELOCK + 1):
        s = bug(f, 12 + i, 13.5)["game_clock_s"]
    assert (s["value"], s["grade"], s["unconfirmed"]) == (13.5, "observed", None)


def test_a_fall_that_stands_is_inferred_until_the_confirm_time_and_a_step_up_of_it_is_a_correction():
    """A few seconds are missing from the stream: the clock is right, and it is a claim until it has stood."""
    f = started()
    grades = []
    for i in range(CONFIRM + 5):
        grades.append(bug(f, 6 + i, 990 - i)["game_clock_s"])                 # 5 s lower than time allows
    took = next(i for i, s in enumerate(grades) if s["value"] == 990 - i)
    assert took == 1                                                          # two readings and the replay guard
    assert all(s["grade"] == "inferred" and s["unconfirmed"] == "fast" for s in grades[took:CONFIRM])
    assert grades[-1]["grade"] == "observed" and grades[-1]["unconfirmed"] is None
    assert rows(f, "unconfirmed_step_withdrawn") == []
    g = started()                                                             # the same fall, the clock then stops for 20 s
    for i in range(3):
        bug(g, 6 + i, 990 - i)
    for i in range(20):
        bug(g, 9 + i, 988)
    bug(g, 29, 989)
    bug(g, 30, 989)                                                           # one second is put back: the old track can be there too
    assert [r["new"] for r in rows(g, "official_clock_correction")] == [989]
    assert rows(g, "unconfirmed_step_withdrawn") == []                        # so it is a correction of this clock, not a return


def test_a_return_that_does_not_stand_gives_the_step_back_as_it_was():
    """While a jump is unconfirmed, two reads fall where the old clock could be. They are not a claim, and when the
    relocked clock is read again the step is unconfirmed as before."""
    f = started()
    for i in range(RELOCK + 30):
        bug(f, 6 + i, 700)
    t = 6 + RELOCK + 30
    bug(f, t, 980)
    s = bug(f, t + 1, 980)["game_clock_s"]                                    # taken as a return, but carried
    assert (s["value"], s["grade"], s["unconfirmed"]) == (980, "carried", "back")
    bug(f, t + 2, 700)
    s = bug(f, t + 3, 700)["game_clock_s"]
    assert (s["value"], s["grade"], s["unconfirmed"]) == (700, "carried", "jump")
    assert [r["step"] for r in rows(f, "unconfirmed_step_withdrawn")] == ["jump", "back"]
    assert rows(f, "relock_after_persistent_reading").__len__() == 1          # no second relock was needed
    seen = [bug(f, t + 4 + i, 700)["game_clock_s"]["grade"] for i in range(CONFIRM + 2)]
    assert seen[CONFIRM - 10] == "carried" and seen[-1] == "observed"         # the confirm time began again at the return


def test_the_state_does_not_depend_on_when_it_is_read_while_a_step_is_unconfirmed():
    def run(snap_every):
        f = started()
        for i in range(40):
            bug(f, 6 + i, 400 - i)
            if i % snap_every == 0:
                f.snapshot()
        for i in range(5):
            bug(f, 46 + i, 995)
        return f.snapshot(), [(r["known_at"], r["kind"]) for r in f.log]
    assert run(1) == run(7)
    f = started()
    for i in range(20):
        bug(f, 6 + i, 400 - i)
    assert f.as_of_known("game_clock_s", 20)["grade"] == "carried"            # as_of_known gives the grade held then


def random_stream(seed, n=900):
    """A made-up broadcast: a clock that runs, stops, is cut and put back; a second clock that takes over the bug for up
    to 150 s, sometimes flickering with the true one; single misreads; replays, breaks, lost frames, feed rows, cues and
    review answers. Returns the messages (a tuple marks a stretch with no frames)."""
    rng = random.Random(seed)
    period, clock, running, alt, replay, brk, msgs = 1, SPEC.half_s, True, None, False, False, []
    for t in range(n):
        if running and not brk:
            clock = max(0.0, clock - 1)
        if rng.random() < 0.03:
            running = not running
        if clock <= 0 and period < 3 and rng.random() < 0.2:
            period, clock = period + 1, SPEC.period_len(period + 1)
        if rng.random() < 0.01:
            clock = max(0.0, clock - rng.choice([3, 8, 40, 200]))            # time is missing from the stream
        if rng.random() < 0.01:
            clock = min(SPEC.half_s, clock + rng.choice([1, 2, 5]))           # the officials put time back
        if alt is None and rng.random() < 0.02:
            alt = [rng.choice([1, 2, 3]) if rng.random() < 0.2 else period, rng.uniform(0, SPEC.half_s), rng.randint(1, 150), rng.random() < 0.5, rng.random() < 0.3]
        r = rng.random()
        if r < 0.01:
            replay = not replay
            msgs.append({"t": t, "kind": "meta", "what": "replay", "on": replay})
        elif r < 0.015:
            brk = not brk
            msgs.append({"t": t, "kind": "meta", "what": "break", "on": brk})
        elif r < 0.02:
            msgs.append(("no frames", t, rng.randint(2, 40)))
        elif r < 0.03:
            msgs.append({"t": t, "kind": "pbp", "field": "score_home", "value": rng.randint(0, 3), "period": period, "clock_s": float(int(clock + rng.randint(0, 30)))})
        elif r < 0.032:
            msgs.append({"t": t, "kind": "human", "field": "game_clock_s", "value": clock})
        elif r < 0.04:
            msgs.append({"t": t, "kind": "cue", "what": rng.choice(["stop", "start"])})
        if rng.random() < 0.8:
            p, c = period, clock
            if alt is not None:
                if alt[3]:
                    alt[1] = max(0.0, alt[1] - 1)
                if not (alt[4] and rng.random() < 0.5):                       # else the true clock flickers through
                    p, c = alt[0], alt[1]
                alt[2] -= 1
                alt = alt if alt[2] > 0 else None
            if rng.random() < 0.02:
                c = float(rng.randint(0, int(SPEC.half_s)))                   # a single misread
            msgs.append({"t": t, "kind": "bug", "period": p, "clock_s": round(c, 1) if c < P["clock_tenths_below_s"] else float(int(c))})
    return msgs


def fused(seed, snap_every):
    f, rank, no_frames_until = fuse.Fuser(SPEC, feed=True, record=False), SPEC.rank, -1
    for m in random_stream(seed):
        if isinstance(m, tuple):
            no_frames_until = m[1] + m[2]
            f.advance(m[1])
            continue
        if m["kind"] == "bug" and m["t"] <= no_frames_until:
            f.advance(m["t"], frame=False)
            continue
        f.feed_msg(dict(m))
        if m["t"] % snap_every:
            continue
        s = f.snapshot()
        c = s["game_clock_s"]
        assert all(v["value"] is not None and v["grade"] in rank for v in s.values()), (seed, m)
        if c["unconfirmed"]:                                                  # never better than its step, and no interval
            assert c["grade"] not in ("observed", "confirmed") and c["lo"] is None and c["hi"] is None, (seed, m, c)
            assert c["unconfirmed"] == "fast" or rank[c["grade"]] >= rank["carried"], (seed, m, c)
            assert not f.c.prov["label"] or s["period"]["grade"] not in ("observed", "confirmed"), (seed, m, s["period"])
            assert s["game_clock_running"]["grade"] not in ("observed", "confirmed"), (seed, m, s["game_clock_running"])
        elif c["value"] != "unknown":
            assert c["lo"] <= c["value"] <= c["hi"], (seed, m, c)
    return f.snapshot(), [(r["known_at"], r["kind"]) for r in f.log]


def test_random_streams_keep_every_rule_of_an_unconfirmed_clock():
    kinds = Counter()
    for seed in range(60):
        a = fused(seed, 1)
        assert a == fused(seed, 13), seed                                     # the state does not depend on when it is read
        kinds.update(k for _, k in a[1])
    for k in ("relock_after_persistent_reading", "clock_fell_faster_than_time", "unconfirmed_step_withdrawn", "unconfirmed_step_confirmed"):
        assert kinds[k] > 10, (k, kinds[k])                                   # every road was taken


# ------------------------------------------------------------------------------------- the replay: seconds with a dropped read
def test_raw_only_verdict_right_wrong_and_ran_on():
    a, b = {"period": 2, "rem": 600.0}, {"period": 2, "rem": 590.0}
    v = lambda value, period=2, shown=None, t=110, bb=b: harness.raw_only_verdict(value, period, value if shown is None else shown, a, 100, bb, t, TOL, BIG)   # noqa: E731
    assert v(595.0) == "right" and v(600.0 + TOL) == "right" and v(590.0 - TOL) == "right"
    assert v(595.0, period=1) == "wrong"                                      # another period
    assert v(602.0) == "wrong"                                                # above both kept readings
    assert v(300.0) == "wrong"                                                # another clock
    same = {"period": 2, "rem": 600.0}                                        # the kept clock stands at 600 before and after
    assert v(597.0, t=104, bb=same) == "ran_on"                               # the read ticked on, then was put back by 3 s
    assert v(597.0, t=101, bb=same) == "wrong"                                # no clock runs 3 s in 1 s
    assert v(597.0, shown=600.0, t=104, bb=same) == "wrong"                   # a reckoned value the screen did not show
    assert v(600.0 - BIG - 2, t=130, bb=same) == "wrong"                      # further below than a correction


def synthetic_game():
    """One made-up game for the full-read runs: the kept clock runs 1000 .. 941, then stands at 941 while the bug shows
    only dropped reads (another clock, 400 .., for 45 s), then the kept clock is read again for half an hour."""
    S = [[t, 1, 1000.0 - t, float(t), 10] for t in range(60)] + [[t, 1, 941.0, 59.0, 10] for t in range(110, 2000)]
    blank = {"score_total": None, "shot": None, "team_fouls_home": None, "team_fouls_away": None, "timeouts_left_home": None, "timeouts_left_away": None}
    truth = {t: {**blank, "period": p, "rem": rem, "score_total": tot} for t, p, rem, _g, tot in S}
    raw = {t: {**blank, "period": 1, "rem": 400.0 - (t - 62)} for t in range(62, 107)}
    return {"code": "S01", "S": S, "truth": truth, "stops": [], "starts": [], "resets": [], "rows": [], "raw": raw}


def full_read_of(d, name="real_raw"):
    cfg = next(c for c in harness.configs(P) if c["name"] == name)
    A = Counter()
    harness.run_one(SPEC, d, set(), cfg, random.Random(0), A, Counter())
    summary = harness.summarise(harness.nest(A), [], P)
    v = harness.verdicts({"summary": summary, "late_game": {"inferred": {}, "estimate": {}}, "real_returns": {}}, P)
    return summary[name]["full_read"], v["ACC-LS-H5"]


def test_the_replay_scores_the_seconds_that_show_only_a_dropped_read():
    fr, h5 = full_read_of(synthetic_game())
    assert fr["raw_only_s"] == 45 and fr["kept_s"] == 1950 and fr["scored_s"] == 1995
    assert fr["raw_only_claim_wrong_observed"] == 0 and fr["claim_wrong_observed"] == 0
    assert fr["raw_only_no_claim"] >= 45 - 2 * (P["clock_inferred_max_s"] + 1)     # the other clock is held with no claim
    assert h5["pass"], h5["runs"]


def test_acc_ls_h5_fails_on_a_fuser_that_trusts_a_relock(monkeypatch):
    """What the first check of 0.1.1 could not see: with only kept seconds scored this fuser shows 0 observed and wrong."""
    monkeypatch.setattr(fuse.Fuser, "_hold_unconfirmed", lambda self, kind, t0, rem0: None)   # the relock of the first 0.1.1 fix
    fr, h5 = full_read_of(synthetic_game())
    assert fr["claim_wrong_observed"] == 0                                    # blind where a kept reading is on screen
    assert fr["raw_only_claim_wrong_observed"] >= 30                          # the misread, graded observed
    assert fr["longest_stretch_without_a_right_claim_s"] >= 30                # and it counts as a stretch with no right claim
    assert not h5["pass"]


@pytest.mark.parametrize("key, worse", [("raw_only_claim_wrong_observed", 1), ("claim_wrong_observed", 1), ("raw_only_steps_up_without_log_row", 1),
                                        ("longest_stretch_without_the_right_value_s", P["full_read_no_right_value_max_s"] + 1),
                                        ("longest_stretch_without_a_right_claim_s", P["full_read_no_right_claim_max_s"] + 1)])
def test_each_clause_of_acc_ls_h5_can_fail(key, worse):
    out = json.loads(RESULT.read_text())
    assert harness.verdicts(out, P)["ACC-LS-H5"]["pass"]
    out["summary"]["real_raw"]["full_read"][key] = worse
    assert not harness.verdicts(out, P)["ACC-LS-H5"]["pass"]


def test_acc_ls_h5_holds_a_fall_held_as_a_claim_to_the_promise_and_wrong_claims_to_their_share():
    out = json.loads(RESULT.read_text())
    out["summary"]["raw_hidden"]["unconfirmed_steps"]["fast"]["share_right"] = P["clock_inferred_promise"] - 0.01
    assert not harness.verdicts(out, P)["ACC-LS-H5"]["pass"]
    out = json.loads(RESULT.read_text())
    out["summary"]["real_raw"]["full_read"]["claim_wrong_share"] = P["full_read_wrong_claim_max_share"] * 1.01
    assert not harness.verdicts(out, P)["ACC-LS-H5"]["pass"]


def test_published_full_read_counts_both_kinds_of_second_and_nothing_observed_is_wrong():
    out = json.loads(RESULT.read_text())
    h5 = out["verdicts"]["ACC-LS-H5"]["runs"]
    for n in ("real_raw", "raw_hidden"):
        r = h5[n]
        assert r["raw_only_s"] > 1000 and r["scored_s"] == r["kept_s"] + r["raw_only_s"]
        assert r["raw_only_claim_wrong_observed"] == 0 and r["claim_wrong_observed"] == 0
        assert r["claims_wrong"] == r["claim_wrong_inferred"] + r["raw_only_claim_wrong_inferred"]
        assert r["raw_only_steps_up"] > 0 and r["raw_only_steps_up_without_log_row"] == 0
        assert r["unconfirmed_fall_seconds"] > 1000 and r["unconfirmed_fall_share_right"] >= P["clock_inferred_promise"]
    assert h5["real_kept"]["raw_only_s"] == 0
    steps = out["summary"]["real_raw"]["unconfirmed_steps"]
    assert steps["jump"]["withdrawn"] > 0 and steps["jump"]["share_right"] < P["clock_inferred_promise"]   # why another clock is carried
    longest = max(out["summary"][n]["unconfirmed_steps"][k]["longest_read_time_of_a_withdrawn_step_s"] for n in ("real_raw", "raw_hidden") for k in ("fast", "jump"))
    assert 0 < longest < P["clock_relock_confirm_after_s"]                    # no step that was withdrawn had been read that long
    assert any(out["summary"][n]["unconfirmed_steps"]["jump"]["confirmed_by_scorebook"] for n in out["summary"] if n.startswith("feed"))   # the row rule ran on real rows


def test_earlier_versions_are_counted_on_the_same_seconds():
    """The line that compares versions: same run, same seconds, same scoring. Scored at kept seconds only, every version
    shows 0 observed and wrong - the count that could not see the defect."""
    ev = json.loads(EARLIER.read_text())["real_raw"]
    now = json.loads(RESULT.read_text())["summary"]["real_raw"]["full_read"]
    assert set(ev) == {"0.1.0", "0.1.1 before the independent check"}
    for r in ev.values():
        assert (r["kept_s"], r["raw_only_s"]) == (now["kept_s"], now["raw_only_s"])
        assert r["claim_wrong_observed"] == 0 and r["raw_only_claim_wrong_observed"] > 0
    assert ev["0.1.0"]["raw_only_claim_wrong_observed"] > ev["0.1.1 before the independent check"]["raw_only_claim_wrong_observed"] > now["raw_only_claim_wrong_observed"] == 0
    text = (REPO / "results" / "live_state_test" / "README.md").read_text() + (REPO / "docs" / "data" / "live_game_state.md").read_text()
    assert "557 seconds graded observed and wrong" not in text and "was never wrong" not in text
    for name, r in ev.items():
        assert f"| {name} | 0 |" in text and str(r["raw_only_claim_wrong_observed"]) in text
