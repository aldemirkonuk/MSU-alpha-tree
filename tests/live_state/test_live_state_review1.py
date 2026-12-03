"""Regression tests of review round 1 (pack 0.1.1). One test or more per finding; each fails on pack 0.1.0.

LA = attack on the reference fuser and the generic machine, LE = evidence, LT = trace. Every limit is read from the
YAML, never typed here."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "specgen" / "live_state"))
import fuse  # noqa: E402
import lslib  # noqa: E402

SPEC = fuse.Spec()
P = SPEC.P
RANK = SPEC.rank
CORE, FIELDS = SPEC.core, SPEC.fields
INF, CAR = P["clock_inferred_max_s"], P["clock_carried_max_s"]
NEED, GUARD, DOWN = P["scorebug_up_after_reads"], P["replay_guard_s"], P["scorebug_down_after_s"]


def bug(f, t, clock_s=None, period=1, **kw):
    m = {"t": t, "kind": "bug", **kw}
    if clock_s is not None:
        m.update(period=period, clock_s=clock_s)
    f.feed_msg(m)


def running(f, t0, t1, start=600, **kw):
    for t in range(t0, t1 + 1):
        bug(f, t, start - (t - t0), **kw)


def stopped(f, t0, t1, clock_s=600, **kw):
    for t in range(t0, t1 + 1):
        bug(f, t, clock_s, **kw)


def at(f, t, field="game_clock_s"):
    f.advance(t)
    return f.snapshot()[field]


def vg(f, field, t=None):
    s = at(f, t, field) if t is not None else f.snapshot()[field]
    return s["value"], s["grade"]


def rows(f, log=None, field=None, kind=None):
    return [r for r in f.log if (log is None or r["log"] == log) and (field is None or r["field"] == field)
            and (kind is None or r["kind"] == kind)]


def meta(f, t, what, on):
    f.feed_msg({"t": t, "kind": "meta", "what": what, "on": on})


# ------------------------------------------------------------------------------------------------------- LA-01
def test_la01_a_stopped_clock_is_read_as_stopped_at_two_readings_per_second():
    f = fuse.Fuser(SPEC, main_camera=True)
    t = 0.0
    for v in [100, 100, 99, 99, 98, 98, 97, 97] + [97] * 40:      # R-SY-01 asks two readings per second or more
        bug(f, t, v)
        t += 0.5
    assert vg(f, "game_clock_running") == ("stopped", "observed")
    flips = [(r["value"], r["grade"]) for r in f.history["game_clock_running"]]
    assert flips == [("running", "observed"), ("stopped", "observed")]
    assert vg(f, "game_clock_s", f.t + INF - 0.1) == (97.0, "inferred")   # held, not reckoned down from a false flag


def test_la01_the_flag_is_right_at_thirty_readings_per_second_and_an_undecided_pair_refreshes_nothing():
    f = fuse.Fuser(SPEC, main_camera=True)
    fps, t = 30, 0.0
    for i in range(3 * fps):                                      # 3 s running: the digits change once a second
        bug(f, i / fps, 300 - int(i / fps))
    assert vg(f, "game_clock_running") == ("running", "observed")
    assert all(r["value"] == "running" for r in f.history["game_clock_running"])   # same-digit frames never said stopped
    for i in range(3 * fps):                                      # 3 s stopped
        bug(f, 3 + i / fps, 297)
    assert vg(f, "game_clock_running") == ("stopped", "observed")
    assert [r["value"] for r in f.history["game_clock_running"]] == ["running", "stopped"]
    g = fuse.Fuser(SPEC)
    bug(g, 0.0, 300)
    bug(g, 0.3, 300)                                              # the same digits 0.3 s apart decide nothing
    assert vg(g, "game_clock_running") == ("unknown", "unknown")


# ------------------------------------------------------------------------------------------------------- LA-02
def _stream():
    """One stream that walks every floor: clock, cue, camera, shot clock, fouls, replay, break."""
    out = [{"t": t, "kind": "bug", "period": 1, "clock_s": 600 - t, "shot_s": 30 - t, "score_home": 10, "team_fouls_home": 4}
           for t in range(0, 6)]
    out += [{"t": 6, "kind": "meta", "what": "main_camera", "on": False},
            {"t": 7, "kind": "meta", "what": "audio", "on": False},
            {"t": 27, "kind": "cue", "what": "shot_reset", "value": 30},
            {"t": 45, "kind": "cue", "what": "stop"},
            {"t": 50, "kind": "meta", "what": "main_camera", "on": True},
            {"t": 60, "kind": "meta", "what": "audio", "on": True},
            {"t": 70, "kind": "meta", "what": "replay", "on": True},
            {"t": 80, "kind": "meta", "what": "replay", "on": False},
            {"t": 90, "kind": "bug", "period": 1, "clock_s": 560, "score_home": 10, "team_fouls_home": 4}]
    return out


def test_la02_the_state_does_not_depend_on_when_it_is_read():
    """A grade moves down with time and up only with an observation - whether or not anyone looked in between. One
    fuser is read every half second; at each checkpoint it is compared with a fresh fuser that was fed the same
    messages and never read before."""
    checkpoints = [5.5, 20, 30, 40, 46, 55, 61, 75, 85, 91, 120]
    msgs, seen = _stream(), {}
    nosy = fuse.Fuser(SPEC, main_camera=True, audio=True)
    todo = list(msgs)
    for cp in checkpoints:
        t = 0.0 if nosy.t is None else nosy.t
        while t < cp:                                                # the nosy one looks twice a second
            t = min(cp, t + 0.5)
            while todo and todo[0]["t"] <= t:
                nosy.feed_msg(dict(todo.pop(0)))
            nosy.advance(t)
            nosy.snapshot()
        quiet = fuse.Fuser(SPEC, main_camera=True, audio=True)       # never read until now
        for m in msgs:
            if m["t"] <= cp:
                quiet.feed_msg(dict(m))
        quiet.advance(cp)
        a, b = quiet.snapshot(), nosy.snapshot()
        assert a == b, (cp, {k: (a[k], b[k]) for k in a if a[k] != b[k]})
        seen[cp] = a
    # the cases the reviewers named, at their grades
    assert seen[46]["game_clock_s"]["grade"] == "unknown"          # 40 s with no reading: a cue does not bring it back
    assert seen[55]["score_home"]["grade"] == "carried"            # nothing watched the rim for 44 s
    assert seen[30]["shot_clock_s"]["grade"] == "unknown"          # a reset cue after 21 s hidden raises nothing
    assert seen[61]["team_fouls_home"]["grade"] == "carried"       # audio was away: back does not make it inferred


def test_la02_snapshot_changes_nothing_and_as_of_known_gives_the_grade_held_then():
    f = fuse.Fuser(SPEC)
    running(f, 0, 3, score_home=10)
    f.advance(60)
    before = copy.deepcopy({k: v for k, v in vars(f.c).items()}), copy.deepcopy(f.k["score_home"].floor)
    for _ in range(3):
        f.snapshot()
    assert (copy.deepcopy({k: v for k, v in vars(f.c).items()}), f.k["score_home"].floor) == before
    assert f.snapshot()["score_home"]["grade"] == "carried"
    then = f.as_of_known("score_home", 60)
    assert then["grade"] == "carried" and then["grade_written"] == "observed" and then["value"] == 10
    assert f.as_of_known("score_home", 3)["grade"] == "observed"   # the past is not rewritten either


# ------------------------------------------------------------------------------------------------------- LA-03
def test_la03_the_running_flag_never_rises_after_a_break_or_a_replay_without_a_reading():
    f = fuse.Fuser(SPEC, main_camera=True)
    running(f, 0, 5)
    meta(f, 6, "break", True)
    assert vg(f, "game_clock_running", 50) == ("stopped", "carried")   # Rule 5-11.3: stopped in a timeout; carried, no claim
    assert [r for r in f.history["game_clock_running"]][-1]["src"] == "rule"
    meta(f, 100, "break", False)
    for t in (100.5, 102, 110, 140):
        v, g = vg(f, "game_clock_running", t)
        assert RANK[g] >= RANK["carried"] and v != "running", (t, v, g)
        assert at(f, t)["value"] in (594.0, "unknown")              # the estimate does not run down from a carried flag
    g = fuse.Fuser(SPEC, main_camera=True)
    running(g, 0, 5)
    meta(g, 6, "replay", True)
    assert vg(g, "game_clock_running", 20) == ("running", "carried")   # a replay is not a stop by rule: the flag is held
    meta(g, 21, "replay", False)
    for t in (21.5, 23, 30):
        assert RANK[vg(g, "game_clock_running", t)[1]] >= RANK["carried"], t
    bug(g, 31, 580)
    bug(g, 32, 579)
    assert vg(g, "game_clock_running") == ("running", "observed")      # two readings bring it back


# ------------------------------------------------------------------------------------------------------- LA-04
def test_la04_a_lost_stream_carries_every_counter_and_the_return_re_acquires():
    f = fuse.Fuser(SPEC, main_camera=True)
    running(f, 0, 3, score_home=10)
    lost = P["stream_lost_after_s"]
    for t in range(4, 40):
        f.advance(float(t), frame=False)
        if t - 3 > lost:
            assert f.level() == "D5_no_video"
            assert vg(f, "score_home") == (10, "carried"), t         # no picture: nothing watches the rim
    f.advance(40.0, frame=True)                                      # frames again
    assert f.level() != "D5_no_video" and vg(f, "score_home") == (10, "carried")
    assert rows(f, "latency_report", "degradation_level", "reacquire")
    bug(f, 41, 560, score_home=10)
    assert vg(f, "score_home") == (10, "inferred")                   # SNAP_AND_LOG: the first reading after a gap
    bug(f, 42, 559, score_home=10)
    assert vg(f, "score_home") == (10, "observed")
    g = fuse.Fuser(SPEC, main_camera=True, feed=True, feed_fields={"score_home"})
    running(g, 0, 3, score_home=10)
    g.feed_msg({"t": 3, "kind": "pbp", "field": "score_home", "value": 10, "period": 1, "clock_s": 597})
    for t in range(4, 20):
        g.advance(float(t), frame=False)
    assert g.level() == "D5_no_video" and vg(g, "score_home")[1] == "confirmed"   # D5: from the feed if healthy


# ------------------------------------------------------------------------------------------------------- LA-05
def test_la05_a_cv_make_the_bug_already_shows_is_one_basket():
    f = fuse.Fuser(SPEC, main_camera=True)
    for i in range(0, 21):
        bug(f, i * 0.5, 600 - i * 0.5, score_home=10)
    f.feed_msg({"t": 11.0, "kind": "cv_make", "field": "score_home", "points": 2})   # the make itself was at 10.5
    bug(f, 11.5, 588.5, score_home=12)                               # the bug wins the race (lag 1.5 s)
    bug(f, 11.9, 588.1, score_home=12)
    for i in range(25, 41):
        bug(f, i * 0.5, 600 - i * 0.5, score_home=12)
        assert f.snapshot()["score_home"]["value"] in (10, 12), i    # never 14
    assert vg(f, "score_home") == (12, "confirmed")
    assert rows(f, "scoreboard_flags") == [] and rows(f, "cv_events_unmatched") == []
    assert [r["value"] for r in f.history["score_home"]] == [10, 12]
    g = fuse.Fuser(SPEC, main_camera=True)                           # the bug step was already WRITTEN when CV reports
    for i in range(0, 22):
        bug(g, i * 0.5, 600 - i * 0.5, score_home=10)
    for i in range(22, 26):
        bug(g, i * 0.5, 600 - i * 0.5, score_home=12)                    # the bug shows 12 from t = 11.0
    assert g.snapshot()["score_home"]["value"] == 12
    g.feed_msg({"t": 12.6, "kind": "cv_make", "field": "score_home", "points": 2})   # a slow CV event, after the bug step
    assert vg(g, "score_home", 14) == (12, "confirmed")
    assert rows(g, "latency_report", "score_home", "make_already_on_board")
    assert [r["value"] for r in g.history["score_home"]] == [10, 12]


# ------------------------------------------------------------------------------------------------------- LA-06
def test_la06_a_scorebook_row_that_corrects_itself_back_is_taken_and_frees_the_bug():
    f = fuse.Fuser(SPEC, feed=True)
    running(f, 0, 30, score_home=10)
    f.feed_msg({"t": 31, "kind": "pbp", "field": "score_home", "value": 12, "period": 1, "clock_s": 572})   # wrong credit
    for t in range(32, 60):
        bug(f, t, 600 - t, score_home=10)
    assert vg(f, "score_home")[0] == 12 and f.version == 1
    f.feed_msg({"t": 60, "kind": "pbp", "field": "score_home", "value": 10, "period": 1, "clock_s": 571})   # the scorer corrects
    assert vg(f, "score_home")[0] == 10 and f.version == 2
    assert rows(f, "state_corrections", "score_home", "scorebook_row_corrected")
    assert f.k["score_home"].book_hold is None
    f.feed_msg({"t": 61, "kind": "pbp", "field": "score_home", "value": 10, "period": 1, "clock_s": 571, "final": True})
    for t in range(62, 70):
        bug(f, t, 600 - t, score_home=10)
    assert vg(f, "score_home") == (10, "confirmed")
    for t in (70, 71, 72):
        bug(f, t, 600 - t, score_home=13)                            # and the bug can move the value again
    assert vg(f, "score_home")[0] == 13


# ------------------------------------------------------------------------------------------------------- LA-07
def test_la07_a_late_row_about_an_unread_second_does_not_replace_the_live_value():
    f = fuse.Fuser(SPEC, main_camera=True, feed=True)
    running(f, 0, 5, score_home=4)
    for t in (40, 41, 42):                                           # bug hidden 34 s, back at 10
        bug(f, t, 560 - (t - 40), score_home=10)
    f.feed_msg({"t": 50, "kind": "cv_make", "field": "score_home", "points": 2})
    assert vg(f, "score_home", 52) == (12, "inferred")
    f.feed_msg({"t": 55, "kind": "pbp", "field": "score_home", "value": 8, "period": 1, "clock_s": 580})   # a make at a second never read
    v, g = vg(f, "score_home")
    assert v == 12 and f.version == 1                                # history, not news: the bug had shown 10 after it
    assert rows(f, "latency_report", "score_home", "late_row_not_applied")
    assert not rows(f, "cv_events_unmatched", "score_home", "cv_value_overruled_by_scorebook")


# ------------------------------------------------------------------------------------------------------- LA-08
def test_la08_bug_readings_of_a_replay_inside_the_guard_never_reach_the_state():
    f = fuse.Fuser(SPEC, main_camera=True)
    for i in range(0, 21):
        bug(f, i * 0.5, 600 - i * 0.5, score_home=12)                # live to t = 10: clock 590, score 12
    bug(f, 10.2, 598, score_home=10)                                 # the replay starts: an older bug
    bug(f, 10.5, 597, score_home=10)
    assert 10.9 - 10.2 < GUARD
    meta(f, 10.9, "replay", True)                                    # the detector objects inside replay_guard_s
    s = f.snapshot()
    assert s["score_home"]["value"] == 12 and s["game_clock_s"]["value"] <= 590
    f.advance(12)
    s = f.snapshot()
    assert (s["score_home"]["value"], s["score_home"]["grade"]) == (12, "carried")
    assert s["game_clock_s"]["value"] <= 590 and s["game_clock_s"]["grade"] == "carried"
    assert rows(f, "state_corrections") == [] and rows(f, "scoreboard_flags") == []
    assert "game_clock_s" not in f.history and [r["value"] for r in f.history["score_home"]] == [12]
    g = fuse.Fuser(SPEC)                                             # with no replay the same step is taken after the guard
    running(g, 0, 9, score_home=12)
    bug(g, 10.0, 590, score_home=14)
    bug(g, 10.5, 589.5, score_home=14)
    assert g.snapshot()["score_home"]["value"] == 12                 # two readings, but the guard has not passed
    assert vg(g, "score_home", 10.0 + GUARD)[0] == 14


# ------------------------------------------------------------------------------------------------------- LA-09
def test_la09_one_reading_is_provisional_first_period_label():
    f = fuse.Fuser(SPEC)
    bug(f, 0, 600, period=2)                                         # a misread label on the very first frame
    assert vg(f, "period") == (2, "inferred")
    for t in range(1, 6):
        bug(f, t, 1200 - t, period=1)
    assert vg(f, "period") == (1, "observed") and f.counts["rejected_reads"] == 0
    assert vg(f, "game_clock_s") == (1195.0, "observed")


def test_la09_one_reading_is_provisional_shot_clock_counters_and_level():
    f = fuse.Fuser(SPEC, main_camera=True)
    stopped(f, 0, 5, clock_s=595, shot_s=15, score_home=10)
    assert f.level() == "D0_full"
    meta(f, 6, "break", True)
    meta(f, 300, "break", False)
    assert f.level() == "D1_bug_away"                                # nothing was read since the break
    bug(f, 301, 595, shot_s=15, score_home=10)
    s = f.snapshot()
    assert f.level() == "D1_bug_away"                                # one reading: the bug is not up yet
    for k in ("game_clock_s", "shot_clock_s", "period", "score_home"):
        assert s[k]["grade"] == "inferred", k                        # SNAP_AND_LOG: the first reading after a gap
    bug(f, 302, 595, shot_s=15, score_home=10)
    s = f.snapshot()
    assert f.level() == "D0_full"
    for k in ("game_clock_s", "shot_clock_s", "period", "score_home"):
        assert s[k]["grade"] == "observed", k


def test_la09_the_shot_clock_refuses_a_value_no_shot_clock_shows_and_a_single_odd_step():
    full = P["max_dwell.shot_clock_period"]
    f = fuse.Fuser(SPEC)
    running(f, 0, 5, shot_s=25)
    bug(f, 6, 594, shot_s=99)                                        # outside 0 .. a full period
    assert f.counts["rejected_shot_reads"] == 1 and rows(f, "latency_report", "shot_clock_s", "reading_out_of_range")
    assert f.snapshot()["shot_clock_s"]["value"] != 99
    g = fuse.Fuser(SPEC)
    for t in range(0, 6):
        bug(g, t, 600 - t, shot_s=21 - t)                            # 16 at t = 5
    bug(g, 5.5, 594.5, shot_s=2)                                     # 16 then 2 inside one second
    assert g.snapshot()["shot_clock_s"]["value"] != 2 and g.counts["rejected_shot_reads"] == 1
    bug(g, 6, 594, shot_s=15)
    assert vg(g, "shot_clock_s") == (15.0, "observed")
    h = fuse.Fuser(SPEC)
    running(h, 0, 5, shot_s=10)
    bug(h, 6, 594, shot_s=full)                                      # a reset to a full period is a legal step (Rule 2-11.6)
    assert vg(h, "shot_clock_s") == (full, "observed")


# ------------------------------------------------------------------------------------------------------- LA-10
def test_la10_time_put_back_in_tenths_is_a_logged_correction():
    up = P["clock_upward_confirm_reads"]
    f = fuse.Fuser(SPEC)
    for i, v in enumerate([1.0, 0.5, 0.0, 0.0, 0.0]):
        bug(f, i * 0.5, v, period=2)
    assert vg(f, "game_clock_s") == (0.0, "observed")
    for i in range(up + 2):
        bug(f, 40 + i * 0.5, 0.7, period=2)                          # the officials put 0.7 s back
    assert f.snapshot()["game_clock_s"]["value"] == 0.7
    cor = rows(f, "state_corrections", "game_clock_s", "official_clock_correction")
    assert len(cor) == 1 and cor[0]["new"] == 0.7                    # R-IV-05: every upward step has its row
    assert [r["value"] for r in f.history["game_clock_s"]] == [0.7]


def test_la10_a_step_up_of_one_second_is_never_taken_silently():
    f = fuse.Fuser(SPEC)
    for t, v in enumerate([246, 246, 247, 247, 247]):                # the one real correction on record: 4:06 then 4:07
        bug(f, t, v)
    assert f.snapshot()["game_clock_s"]["value"] == 247
    assert len(rows(f, "state_corrections", "game_clock_s", "official_clock_correction")) == 1
    g = fuse.Fuser(SPEC)
    stopped(g, 0, 3, clock_s=29.0)
    bug(g, 4, 29.9)                                                  # one higher reading below one minute
    assert g.snapshot()["game_clock_s"]["value"] == 29.0 and g.counts["rejected_reads"] == 1
    bug(g, 5, 29.0)
    assert rows(g, "state_corrections") == []                        # it did not persist: a misread, no correction


# ------------------------------------------------------------------------------------------------------- LA-11
def test_la11_a_whistle_carries_the_foul_count_whatever_the_feed_heartbeat_says():
    f = fuse.Fuser(SPEC, feed=True, audio=True)
    running(f, 0, 3, team_fouls_home=4)
    f.feed_msg({"t": 3, "kind": "pbp", "field": "team_fouls_home", "value": 4, "period": 1, "clock_s": 598})
    for t in (50, 100):
        f.feed_msg({"t": t, "kind": "pbp", "field": "score_home", "value": t // 25, "period": 1, "clock_s": 600 - t})   # the feed is alive
    assert f.feed_healthy() and vg(f, "team_fouls_home")[1] == "confirmed"
    f.feed_msg({"t": 110, "kind": "cue", "what": "stop"})            # a whistle of unknown cause
    for t in (111, 120, 130, 160):
        assert f.feed_healthy() or t > 100 + P["feed_stale_after_s"]
        assert vg(f, "team_fouls_home", t) == (4, "carried"), t      # it may be one low until its row or a bug reading
    g = fuse.Fuser(SPEC, feed=True, audio=True)
    running(g, 0, 20, team_fouls_home=4)
    g.feed_msg({"t": 20, "kind": "pbp", "field": "team_fouls_home", "value": 4, "period": 1, "clock_s": 590})
    g.feed_msg({"t": 30, "kind": "cue", "what": "stop"})
    assert vg(g, "team_fouls_home", 31)[1] == "carried"
    g.feed_msg({"t": 50, "kind": "pbp", "field": "team_fouls_home", "value": 5, "period": 1, "clock_s": 570})   # its row arrives
    assert vg(g, "team_fouls_home") == (5, "observed")


def test_la11_at_its_cap_the_bug_confirms_nothing():
    cap = P["team_foul_bug_cap"]
    f = fuse.Fuser(SPEC, feed=True)
    running(f, 0, 9, team_fouls_home=cap)
    f.feed_msg({"t": 9, "kind": "pbp", "field": "team_fouls_home", "value": cap + 1, "period": 1, "clock_s": 591})
    for t in range(10, 20):
        bug(f, t, 600 - t, team_fouls_home=cap)                      # the bug still shows its cap
    k = f.k["team_fouls_home"]
    assert vg(f, "team_fouls_home") == (cap + 1, "observed") and "bug" not in k.agree
    assert rows(f, "scoreboard_flags") == [] and rows(f, "latency_report", "team_fouls_home", "confirmed_by_bug") == []


# ------------------------------------------------------------------------------------------------------- LA-14
def test_la14_a_charged_timeout_seen_on_return_is_the_event_not_a_correction():
    f = fuse.Fuser(SPEC)
    stopped(f, 0, 9, clock_s=723, timeouts_left_home=4, score_home=20)
    meta(f, 10, "break", True)
    meta(f, 80, "break", False)
    for t in (81, 82, 83):
        bug(f, t, 723, timeouts_left_home=3, score_home=20)
    assert vg(f, "timeouts_left_home") == (3, "observed")
    assert rows(f, "state_corrections") == []                        # Rule 5-14: the break is the event
    assert rows(f, "latency_report", "timeouts_left_home", "changed_while_hidden")
    g = fuse.Fuser(SPEC)
    stopped(g, 0, 9, clock_s=723, score_home=20)
    meta(g, 10, "break", True)
    meta(g, 80, "break", False)
    for t in (81, 82, 83):
        bug(g, t, 723, score_home=22)                                # the score cannot move in a break (Rule 5-11.3)
    assert rows(g, "state_corrections", "score_home", "correction_seen_on_return")


def test_la14_an_unseen_second_half_start_is_inferred_and_logged_and_the_foul_reset_is_no_correction():
    f = fuse.Fuser(SPEC)
    running(f, 0, 3, start=3, team_fouls_home=8)                     # the first half runs out
    meta(f, 5, "break", True)
    meta(f, 1000, "break", False)
    for t, c in ((1001, 1170), (1002, 1169), (1003, 1168)):          # back 30 s into the second half
        bug(f, t, c, period=2, team_fouls_home=1)
    assert vg(f, "period") == (2, "observed")
    start = [r for r in f.history["period"] if r["value"] == 2][0]
    assert start["event_t"] == pytest.approx(1001 - (SPEC.half_s - 1170))   # no earlier than reading minus game time played
    assert rows(f, "latency_report", "period", "period_start_not_seen")
    assert vg(f, "team_fouls_home")[0] == 1
    assert rows(f, "state_corrections") == []                        # R-IV-09 reset, then the first foul: no correction


def test_la14_a_period_label_that_jumps_by_two_is_quarantined_not_observed():
    relock = P["clock_relock_after_s"]
    f = fuse.Fuser(SPEC)
    running(f, 0, 5, start=900)
    for i in range(int(relock) + 3):
        bug(f, 6 + i, 300 - i, period=3)
        if i < relock:
            assert f.snapshot()["period"]["value"] == 1, i           # refused until it has stood for clock_relock_after_s
    assert vg(f, "period") == (3, "quarantined")
    assert rows(f, "scoreboard_flags", "period", "period_label_jump")
    assert rows(f, "state_corrections", "game_clock_s", "relock_after_persistent_reading")


def test_la14_an_implausible_score_step_is_quarantined_and_the_scorebook_lifts_it():
    f = fuse.Fuser(SPEC, feed=True)
    running(f, 0, 5, score_home=10)
    for t in (6, 7, 8):
        bug(f, t, 600 - t, score_home=70)
    assert vg(f, "score_home") == (70, "quarantined")
    assert rows(f, "scoreboard_flags", "score_home", "implausible_step")
    assert not fuse.win_probability_valid(SPEC, f.snapshot())        # no consumer reads a quarantined value
    for t in (9, 10, 11):
        bug(f, t, 600 - t, score_home=10)                            # the odd reading did not stand
    assert vg(f, "score_home") == (10, "observed")


def test_la14_a_period_that_comes_from_the_feed_first_takes_the_road_of_a_bug_label():
    f = fuse.Fuser(SPEC, feed=True)
    running(f, 0, 3, start=3, team_fouls_home=7)
    f.feed_msg({"t": 20, "kind": "pbp", "field": "period", "value": 2, "period": 2, "clock_s": 1200})
    assert f.snapshot()["period"]["value"] == 2 and f.snapshot()["team_fouls_home"]["value"] == 0   # R-IV-09 by rule
    for t in (30, 31, 32):
        bug(f, t, 1200, period=2, team_fouls_home=0)
    assert vg(f, "game_clock_s") == (1200.0, "observed")
    assert rows(f, "state_corrections") == []                        # a first reading of the new period, not a correction


# ------------------------------------------------------------------------------------------------------- LE-01
def test_le01_a_misread_that_persists_for_a_few_frames_is_never_observed():
    """The leading digit of 18:5x dropped for three frames: 1138 .. 1135, 534, 533, 532, 1131, 1130."""
    f = fuse.Fuser(SPEC)
    reads = [1138, 1137, 1136, 1135, 534, 533, 532, 1131, 1130, 1129]
    for t, v in enumerate(reads):
        bug(f, t, v)
        s = f.snapshot()["game_clock_s"]
        assert s["value"] == "unknown" or abs(s["value"] - (1138 - t)) <= P["clock_tolerance_s"], (t, s)
        assert s["lo"] <= 1138 - t <= s["hi"]                        # the guaranteed interval keeps the true clock
    assert vg(f, "game_clock_s") == (1129.0, "observed")
    assert rows(f, "state_corrections") == []                        # no false official correction
    assert f.counts["rejected_reads"] == 3


def test_le01_another_clock_is_taken_only_after_it_has_stood_and_then_it_is_logged():
    relock, big = P["clock_relock_after_s"], P["clock_correction_max_s"]
    f = fuse.Fuser(SPEC)
    running(f, 0, 5, start=1000)
    jump = 995 - 5 * big                                             # further off than any correction
    for i in range(int(relock) + 2):
        bug(f, 6 + i, jump - i)
        s = f.snapshot()["game_clock_s"]
        if i < relock:
            assert s["value"] == "unknown" or s["value"] > jump + big, (i, s)   # the held clock ages; the jump is refused
    assert f.snapshot()["game_clock_s"]["value"] == jump - (int(relock) + 1)
    assert len(rows(f, "state_corrections", "game_clock_s", "relock_after_persistent_reading")) == 1
    g = fuse.Fuser(SPEC)
    running(g, 0, 5, start=1000)
    bug(g, 40, 965)                                                  # the bug comes back after 35 s: the clock ran. Not a jump
    assert g.snapshot()["game_clock_s"]["value"] == 965 and g.counts["rejected_reads"] == 0


def test_le01_a_period_label_misread_in_the_first_half_does_not_lock_the_period():
    f = fuse.Fuser(SPEC)
    running(f, 0, 9, start=900)
    for i in range(6):                                               # six reads of "2nd half, 3 s left" in the first half
        bug(f, 10 + i, 3 - i * 0.5, period=2)
    assert f.snapshot()["period"]["value"] == 1
    for i in range(3):
        bug(f, 16 + i, 884 - i)                                      # the true clock again
    assert vg(f, "period") == (1, "observed") and vg(f, "game_clock_s") == (882.0, "observed")


# ------------------------------------------------------------------------------------------------------- LE-02
def test_le02_a_cue_and_a_reading_of_the_same_second_give_the_same_state_in_either_order():
    out = []
    for cue_first in (True, False):
        f = fuse.Fuser(SPEC, audio=True)
        running(f, 0, 1)
        if cue_first:
            f.feed_msg({"t": 2, "kind": "cue", "what": "stop"})
            bug(f, 2, 598)
        else:
            bug(f, 2, 598)
            f.feed_msg({"t": 2, "kind": "cue", "what": "stop"})
        out.append([(vg(f, "game_clock_s", t), vg(f, "game_clock_running", t)) for t in (3, 4, 5)])
    assert out[0] == out[1]
    assert out[0][0] == ((598.0, "inferred"), ("stopped", "inferred"))   # the whistle is newer than the digit pair
    g = fuse.Fuser(SPEC, audio=True)                                     # digits read after the cue still overrule it
    running(g, 0, 2)
    g.feed_msg({"t": 2.2, "kind": "cue", "what": "stop"})
    bug(g, 3, 597)
    bug(g, 4, 596)
    assert vg(g, "game_clock_running") == ("running", "observed")


# ------------------------------------------------------------------------------------------------------- LT-04
def test_lt04_no_whistle_no_foul_is_a_claim_with_an_end():
    lim = P["no_whistle_inferred_max_s"]
    for name in ("team_fouls_home", "timeouts_left_home"):
        f = fuse.Fuser(SPEC, audio=True)
        running(f, 0, 9, **{name: 3})
        assert vg(f, name, 9 + DOWN) == (3, "inferred")              # audio present, no whistle heard
        assert vg(f, name, 9 + lim) == (3, "inferred")
        assert vg(f, name, 9 + lim + 1) == (3, "carried")            # the claim ends; the value is held, not claimed
        rule = SPEC.rule(name, "feed stale or absent and no whistle heard")
        assert rule["limits"] == {"no_whistle_inferred_max_s": lim} and rule["step_at"] == [0, "no_whistle_inferred_max_s"]
    assert 0 < P["inferred_promise"] <= 1
    assert "promise" in CORE["grades"]["defs"]["inferred"]["meaning"]


# ============================================================================== the generic machine (LA-12, LA-13,
# LT-01, LT-02, LT-03, LT-05): what one rule of one field gives at one age, written out and checked.
def track(field, when, value, start="observed", value_age_s=0.0):
    return fuse.GradeTrack(SPEC, field, when, value=value, start_grade=start, value_age_s=value_age_s)


# (field, start of the `when` text, value, start grade, age of the value, [(age, flags, expected value, expected grade)])
RET, COND = {"returned": True}, {"condition": True}
EXPECT = [
    # LA-13: a limit of the feed is not a step age - the words say carried at once
    ("player_fouls", "feed late", 3, "confirmed", 0, [(0, {}, 3, "carried"), (89, {}, 3, "carried")]),
    ("challenge_available_home", "feed late", "yes", "confirmed", 0, [(0, {}, "yes", "carried"), (60, {}, "yes", "carried")]),
    ("flow_state", "no video (feed only)", "S5", "observed", 0, [(1, {}, "S5", "carried"), (5, {}, "unknown", "unknown")]),
    ("flow_state", "no video (feed only)", "S7", "observed", 0, [(0, {}, "S7", "carried"), (89, {}, "S7", "carried")]),
    ("media_segment", "feed stale and a break of unknown kind", "H1-S1", "inferred", 0,
     [(60, {}, "H1-S1", "inferred"), (60, COND, "H1-S1", "carried")]),
    ("possession_seq", "not main camera and no shot clock", 41, "observed", 0, [(0, {}, 41, "carried")]),
    ("officials_crew", "crew not announced", "crew", "observed", 0, [(0, {}, "unknown", "unknown")]),
    ("player_identity", "identity on HOLD", "p7", "observed", 0, [(0, {}, "unknown", "unknown")]),
    # LA-13 / LT-05: two steps at one age - the written grade is now held
    ("possession_team", "break", "home", "observed", 0, [(0, {}, "home", "carried"), (300, {}, "home", "carried"), (300, COND, "unknown", "unknown")]),
    ("restart_pending", "break", "throw_in", "observed", 2, [(0, {}, "throw_in", "carried"), (150, {}, "throw_in", "carried")]),
    ("period_phase", "scorebug hidden", "period", "observed", 0, [(0.5, {}, "period", "inferred"), (2000, {}, "period", "inferred"), (5, COND, "period", "carried")]),
    ("period", "scorebug hidden", 1, "confirmed", 0, [(0.5, {}, 1, "inferred"), (900, {}, 1, "inferred"), (5, COND, 1, "carried")]),
    ("team_fouls_home", "feed stale or absent and no whistle heard", 4, "observed", 0,
     [(1, {}, 4, "inferred"), (P["no_whistle_inferred_max_s"], {}, 4, "inferred"), (P["no_whistle_inferred_max_s"] + 0.1, {}, 4, "carried")]),
    ("timeouts_left_home", "feed stale or absent and a break whose owner is not known", 3, "observed", 0,
     [(10, {}, 3, "inferred"), (10, COND, 3, "carried")]),
    ("challenge_available_home", "no feed at all", "yes", "observed", 0, [(10, {}, "yes", "inferred"), (10, COND, "unknown", "unknown")]),
    ("defense_scheme", "break", "man", "observed", 0, [(60, {}, "man", "carried"), (60, RET, "unknown", "unknown")]),
    # LA-12 / LT-03: next_value is a value of the field, applied when the rule says
    ("team_control", "whistle heard while the play is out of view", "home", "carried", 3,
     [(0, {}, "none", "inferred"), (P["status_carried_max_s"] + 0.1, {}, "none", "carried"), (40, {}, "none", "carried"), (40, RET, "unknown", "unknown")]),
    ("ball_status", "break", "live", "observed", 0, [(0, {}, "dead", "inferred"), (60, {}, "dead", "inferred"), (180, {}, "dead", "inferred")]),
    ("try_in_flight", "break", "in_flight", "observed", 1, [(0, {}, "none", "inferred"), (180, {}, "none", "inferred")]),
    ("try_in_flight", "not main camera", "in_flight", "observed", 1, [(2.9, {}, "in_flight", "carried"), (3.1, {}, "none", "inferred")]),
    ("try_in_flight", "ball not visible during a try", "in_flight", "observed", 1, [(0.5, {}, "in_flight", "inferred"), (3.1, {}, "none", "inferred")]),
    ("ball_handler", "break", "p7", "observed", 0, [(0, {}, "none", "inferred"), (120, {}, "none", "inferred")]),
    ("basket_attacked_home", "half time", "left", "confirmed", 0, [(0, {}, "right", "inferred")]),
    ("basket_attacked_home", "half time", "right", "confirmed", 0, [(0, {}, "left", "inferred")]),
    ("game_clock_running", "break", "running", "observed", 0, [(0, {}, "stopped", "carried"), (100, {}, "stopped", "carried")]),
    ("flow_state", "off-screen defenders", "S4a", "observed", 0,
     [(5, {}, "S4a", "imputed"), (P["offscreen_imputed_max_s"] + 0.1, {}, "S4", "inferred")]),
    ("flow_state", "off-screen defenders", "S2", "observed", 0, [(4, {}, "S2", "imputed"), (6, {}, "unknown", "unknown")]),
    ("flow_state", "off-screen defenders", "S9", "observed", 0, [(9, {}, "S9", "imputed"), (76, {}, "unknown", "unknown")]),
    ("restart_pending", "not main camera but the game clock is readable", "throw_in", "observed", 0,
     [(1, {}, "throw_in", "inferred"), (1, COND, "none", "inferred")]),
    ("restart_pending", "not main camera but the game clock is readable", "jump_ball", "observed", 0,
     [(20, {}, "jump_ball", "inferred"), (P["clock_carried_max_s"] + 1, {}, "jump_ball", "carried"), (40, COND, "none", "inferred")]),
    ("stoppage", "not main camera", "timeout_team", "observed", 0,
     [(29, {}, "timeout_team", "observed"), (31, {}, "timeout_team", "carried"), (150, {}, "timeout_team", "carried"), (150, COND, "none", "inferred")]),
    ("stoppage", "break starts", "timeout_team", "observed", 0, [(0, {}, "timeout_team", "carried"), (150, {}, "timeout_team", "carried")]),
    ("stoppage", "break starts", "intermission", "observed", 0, [(1032, {}, "intermission", "carried")]),
    ("stoppage", "break starts", "none", "observed", 0, [(60, {}, "none", "carried")]),
    ("backcourt_count_s", "frontcourt entry not seen", 7.0, "carried", 7, [(2.9, {}, 7.0, "carried"), (3.1, {}, "off", "inferred")]),
    ("offense_set", "chance over or carried set", "horns", "carried", 20, [(9, {}, "horns", "carried"), (10.1, {}, "none", "inferred")]),
    # LA-12 / LT-01 / LT-02: a bound binds the value the rule bounds, in the time it counts in - and nothing else
    ("period_phase", "scorebug hidden", "period", "observed", 960, [(0.5, {}, "period", "inferred")]),
    ("period_phase", "replay", "period", "observed", 960, [(0.5, {}, "period", "carried")]),
    ("period_phase", "break", "period", "observed", 960, [(0.5, {}, "period", "carried")]),
    ("period_phase", "break", "final", "observed", 5000, [(600, {}, "final", "carried")]),
    ("period_phase", "break", "intermission", "observed", 1, [(60.5, {}, "intermission", "carried"), (1032, {}, "intermission", "carried")]),
    ("try_in_flight", "not main camera", "none", "observed", 60, [(0, {}, "none", "carried"), (30, {}, "none", "carried")]),
    ("team_control", "replay", "none", "observed", 100, [(0.5, {}, "none", "carried")]),
    ("team_control", "replay", "home", "observed", 10, [(19, {}, "home", "carried"), (21, {}, "unknown", "unknown")]),
    ("possession_team", "replay", "home", "observed", 40, [(0.5, {}, "home", "carried"), (60, {}, "home", "carried")]),
    ("shot_clock_status", "scorebug hidden", "stopped", "observed", 45,
     [(2, {}, "stopped", "inferred"), (3.1, {}, "stopped", "carried"), (9, {}, "stopped", "carried"), (10.1, {}, "unknown", "unknown")]),
    ("shot_clock_status", "replay", "off", "observed", 28, [(9, {}, "off", "carried")]),
    ("shot_clock_status", "scorebug hidden", "running", "observed", 28, [(1.9, {}, "running", "inferred"), (2.1, {}, "unknown", "unknown")]),
    ("offense_set", "not main camera", "none", "observed", 60, [(0.2, {}, "none", "carried")]),
    ("flow_state", "break", "S9", "observed", 2, [(150, {}, "S9", "carried")]),
    ("flow_state", "break", "S2", "observed", 2, [(150, {}, "S2", "carried")]),
    ("stoppage", "charged timeout older than its length", "timeout_team", "carried", 0, [(200, {}, "timeout_team", "carried"), (200, COND, "unknown", "unknown")]),
    ("stoppage", "not main camera", "injury", "observed", 0, [(21, {}, "injury", "observed"), (31, {}, "unknown", "unknown")]),
    ("lineup_home", "a listed player is disqualified", "five", "carried", 0,
     [(19, {}, "five", "carried"), (P["max_dwell.replace_player"] + 0.1, {}, "unknown", "unknown")]),
]


@pytest.mark.parametrize("field,when,value,start,value_age,points", EXPECT, ids=[f"{e[0]}|{e[1][:28]}|{e[2]}" for e in EXPECT])
def test_a_rule_gives_the_grade_and_the_value_its_words_say(field, when, value, start, value_age, points):
    tr = track(field, when, value, start, value_age)
    for age, flags, want_value, want_grade in points:
        out = tr.at(age, **flags)
        assert (out["value"], out["grade"]) == (want_value, want_grade), (age, flags, out)


def test_la12_no_bound_elapses_in_a_break_and_a_game_clock_bound_counts_game_clock():
    assert SPEC.dwell_counts_in("shot_clock_status", "running") == "game_clock"
    tr = track("shot_clock_status", "scorebug hidden", "running", "observed", 28)
    assert tr.at(2.5, bound_age_s=0.0)["value"] == "running"         # hidden 2.5 s but the game clock did not run
    assert tr.at(2.5)["value"] == "unknown"                          # with no clock, real time is the most it can have run
    for field, value, age in (("restart_pending", "throw_in", 4), ("free_throw_state", "attempt", 9), ("team_control", "home", 29)):
        out = track(field, "break", value, "observed", age).at(120)
        assert out["value"] == value and not out["ended"], field      # the counts of the rules are stopped in a break


def test_lt05_a_derived_field_follows_its_inputs_and_is_not_unknown_at_once():
    rule = SPEC.rule("win_probability", "any input below its needed grade")
    assert rule["path_kind"] == "range" and "step_at" not in rule and lslib.step_ages(rule, SPEC.params) == []
    for g in CORE["grades"]["ladder"]:
        out = track("win_probability", "any input below its needed grade", 0.63, "observed").at(5.0, input_grade=g)
        assert out["grade"] == SPEC.worst("observed", g) and (out["value"] == "unknown") == (g == "unknown")
    n_range = sum(1 for rec in SPEC.full.values() for d in rec["dropout"] if d.get("path_kind") == "range")
    assert n_range >= 27


def test_la13_every_rule_with_a_step_says_when_and_no_two_steps_share_an_age():
    n = 0
    for field, rec in SPEC.full.items():
        for d in rec["dropout"]:
            starts, later = lslib.path_steps(d)
            if d.get("path_kind") == "range":
                continue
            ages = lslib.step_ages(d, SPEC.params)
            assert len(ages) == len(later), (field, d["when"])
            if later:
                assert "step_at" in d, (field, d["when"])             # no default convention is left
                n += 1
            nums = [a for a in ages if isinstance(a, (int, float))]
            assert len(set(nums)) == len(nums) and nums == sorted(nums), (field, d["when"], ages)
            words = [a for a in ages if isinstance(a, str)]
            assert len(set(words)) == len(words), (field, d["when"], ages)
    assert n > 250


def test_lt03_every_next_value_is_a_value_of_its_field():
    seen = 0
    for field, rec in SPEC.full.items():
        dom = lslib.domain_values(rec)
        for d in rec["dropout"]:
            nv = d.get("next_value")
            if nv is None:
                continue
            seen += 1
            assert isinstance(nv, dict) and nv["at"] in lslib.NEXT_AT and nv.get("grade", "inferred") in ("inferred", "carried")
            vals = list(nv["value"].values()) + list(nv["value"]) if isinstance(nv["value"], dict) else [nv["value"]]
            for v in vals:
                v = "off" if v is False else v
                assert (str(v) in dom) if dom is not None else (v == rec["none_value"]), (field, d["when"], v)
    assert seen >= 12


def test_lt01_a_field_with_a_closed_list_of_values_bounds_its_dwell_per_value():
    for field, rec in SPEC.full.items():
        dom = lslib.domain_values(rec)
        if dom is None and rec.get("type") != "enum":
            continue
        assert rec.get("max_dwell") is None, field                   # a bare bound would bind every value
        for v in rec.get("max_dwell_by_value") or {}:
            assert v not in lslib.NONE_VALUES and v != rec["none_value"], (field, v)
    assert SPEC.dwell("period_phase", "period") is None and SPEC.dwell("period_phase", "intermission") is None
    assert SPEC.dwell("try_in_flight", "none") is None and SPEC.dwell("try_in_flight", "in_flight") == P["max_dwell.try_in_flight"]
    assert SPEC.dwell("team_control", "none") is None and SPEC.dwell("possession_team", "home") is None
    assert SPEC.dwell("shot_clock_status", "stopped") is None and SPEC.dwell("shot_clock_status", "off") is None
    assert SPEC.dwell("offense_set", "none") is None and SPEC.dwell("offense_set", "horns") == P["max_dwell.shot_clock_period"]
    assert SPEC.dwell("flow_state", "S9") is None and SPEC.dwell("flow_state", "S11") is None   # LT-02: no timer on a timeout
    assert SPEC.dwell("stoppage", "timeout_team") is None and SPEC.dwell("stoppage", "intermission") is None
