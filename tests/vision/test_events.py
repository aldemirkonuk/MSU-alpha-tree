import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from msu_alpha.vision import court, events

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "vision" / "closeout_eval.py"
RULE = events.Rule(gap_closed_m=2.0, window_s=2.0)  # synthetic numbers for the tests; the real two are fitted later on G30
T = round(RULE.window_s * events.FPS) + round(events.ANCHOR_SLACK_S * events.FPS) + 1  # 76 frames
REG = np.ones(T, bool)
SHOOTER = np.tile([0.0, 6.0], (T, 1))


def _still(d):
    """A defender standing d metres from the shooter for the whole window."""
    return np.tile([0.0, 6.0 - d], (T, 1))


def _closing(d0, d1, arrive=60):
    """A defender who runs from d0 to d1 metres from the shooter by frame `arrive`, then stays."""
    d = np.r_[np.linspace(d0, d1, arrive), np.full(T - arrive, d1)]
    return np.stack([np.zeros(T), 6.0 - d], 1)


def test_through_and_median_filter_known_answers():
    w = np.ones(100, bool); assert events._through(w) and not events._through(w[:0])
    w[10:25] = False; assert events._through(w)           # a 15-frame hole (0.5 s) is allowed
    w[25] = False; assert not events._through(w)          # 16 frames: too long
    lead = np.ones(100, bool); lead[:16] = False; assert not events._through(lead)   # a hole at the window start counts
    many = np.ones(100, bool); many[::4] = False; assert not events._through(many)   # short holes, but only 75% present
    x = np.array([1.0, 1.0, 9.0, 1.0, 1.0, np.nan, np.nan, np.nan, np.nan, 2.0])
    f = events._median_filter(x)
    assert f[2] == 1.0 and f[4] == 1.0 and np.isnan(f[5]) and np.isnan(f[7]) and np.isnan(f[9])   # 3 of 5 values are enough, 2 are not


def test_closeout_already_there_and_open():
    c = events.closeout_call(SHOOTER, [_closing(5.0, 1.0)], REG, RULE)
    assert c.call == "closeout" and abs(c.min_gap_m - 1.0) < 0.05 and abs(c.gap_closed_m - 4.0) < 0.15
    c = events.closeout_call(SHOOTER, [_still(1.0)], REG, RULE)
    assert c.call == "already_there" and c.min_gap_m == 1.0 and c.gap_closed_m == 0.0
    c = events.closeout_call(SHOOTER, [_still(5.0)], REG, RULE)
    assert c.call == "open" and c.min_gap_m == 5.0
    assert events.closeout_call(SHOOTER, [_closing(9.0, 4.0)], REG, RULE).call == "open"          # runs at the shooter but never gets there
    assert events.closeout_call(SHOOTER, [_closing(2.5, 1.0)], REG, RULE).call == "already_there"  # closes 1.5 m: under the fitted number
    assert events.closeout_call(SHOOTER, [_closing(2.5, 1.0)], REG, events.Rule(1.0, 2.0)).call == "closeout"


def test_minimum_gap_is_used_not_a_release_frame_and_noise_does_not_flip_the_call():
    fly_by = _closing(5.0, 1.0, arrive=40); fly_by[50:] = [0.0, 6.0 + 4.0]   # arrives, then runs past: the end of the window is far again
    c = events.closeout_call(SHOOTER, [fly_by], REG, RULE)
    assert c.call == "closeout" and c.min_gap_m < 1.1
    leaves = np.r_[_still(1.0)[:30], _closing(1.0, 6.0, arrive=T - 30)[:T - 30]]      # there first, then leaves: the gap grew after the minimum
    assert events.closeout_call(SHOOTER, [leaves], REG, RULE).call == "already_there"
    jump = _still(1.0); jump[20] = [0.0, -2.0]                                # one bad frame 8 m away must not fake a closed gap
    c = events.closeout_call(SHOOTER, [jump], REG, RULE)
    assert c.call == "already_there" and c.gap_closed_m == 0.0
    rng = np.random.default_rng(0)
    noisy = events.closeout_call(SHOOTER + rng.normal(0, 0.06, (T, 2)), [_still(1.2) + rng.normal(0, 0.06, (T, 2))], REG, RULE)
    assert noisy.call == "already_there" and noisy.gap_closed_m < 0.4


def test_second_defender_closing_on_a_guarded_shooter_is_not_a_closeout():
    c = events.closeout_call(SHOOTER, [_still(1.0), _closing(6.0, 0.8)], REG, RULE)
    assert c.call == "already_there" and abs(c.min_gap_m - 0.8) < 0.05


def test_abstains_when_registration_or_a_track_breaks():
    reg = REG.copy(); reg[30:50] = False
    assert events.closeout_call(SHOOTER, [_still(1.0)], reg, RULE) == events.Call("abstain", "registration_broken")
    sh = SHOOTER.copy(); sh[:20] = np.nan
    assert events.closeout_call(sh, [_still(1.0)], REG, RULE).reason == "shooter_track_broken"
    assert events.closeout_call(SHOOTER, np.zeros((0, T, 2)), REG, RULE).reason == "no_defender_tracked"
    part = _still(1.0); part[:40] = np.nan                                    # the only defender is seen for half the window
    assert events.closeout_call(SHOOTER, [part], REG, RULE).reason == "no_defender_tracked"
    c = events.closeout_call(SHOOTER, [_still(5.0), part], REG, RULE)         # "open" by the full track, but a broken one is at 1 m
    assert c.call == "abstain" and c.reason == "defender_track_broken"
    assert events.closeout_call(SHOOTER, [_closing(5.0, 1.0), np.where(np.arange(T)[:, None] < 10, _still(1.5), np.nan)], REG, RULE).reason == "defender_track_broken"
    assert events.window_status(SHOOTER, [_still(1.0), part], REG) == ""      # a broken track beside a full one that is as close changes nothing
    far = _still(7.0); far[:40] = np.nan
    assert events.closeout_call(SHOOTER, [_still(5.0), far], REG, RULE).call == "open"   # a broken track far away changes nothing


def _scene(defender, n_frames=200, lo=40, extra=None):
    """Tracker rows for a shooter (id 1, team_a), a defender (id 2, team_b) and a teammate (id 3) 0.5 m away, window at frames lo..lo+T-1."""
    H = np.array([[100.0, 0, 640], [0, 100.0, 100], [0, 0, 1]])  # court m -> px, 1 px = 1 cm
    rows = []
    def add(tid, xy, frames):
        for f, p in zip(frames, court.apply_h(H, xy)):
            if np.isfinite(p).all():
                rows.append([int(f), tid, [p[0] - 20, p[1] - 180, p[0] + 20, p[1]], 0.9])
    fr = np.arange(lo, lo + T)
    add(1, SHOOTER, fr); add(2, np.asarray(defender, float), fr); add(3, SHOOTER + [0.5, 0.0], fr)
    for tid, xy in (extra or {}).items():
        add(tid, xy, fr)
    Hs = np.tile(H, (n_frames, 1, 1))
    return rows, Hs, {1: "team_a", 2: "team_b", 3: "team_a", 4: "other"}, lo + round(RULE.window_s * events.FPS)


def test_positions_from_boxes_and_dropped_frames():
    rows, Hs, teams, anchor = _scene(_closing(5.0, 1.0))
    rows.append([50, 9, [640 - 20, 100 - 5000 - 180, 640 + 20, 100 - 5000], 0.9])   # 50 m behind the end line: not a position
    pos = events.positions(rows, Hs, set(range(200)) - {45, 46})
    assert 9 not in pos and len(pos[1][0]) == T - 2 and 45 not in pos[1][0]
    assert np.allclose(pos[1][1], [0.0, 6.0], atol=1e-6) and np.allclose(pos[2][1][0], [0.0, 1.0], atol=1e-6)


def test_call_at_anchor_known_answers_and_abstentions():
    ok = set(range(200))
    for defender, want in ((_closing(5.0, 1.0), "closeout"), (_still(1.0), "already_there"), (_still(5.0), "open")):
        rows, Hs, teams, anchor = _scene(defender)
        pos = events.positions(rows, Hs, ok)
        assert events.call_at_anchor(anchor, 1, pos, teams, ok, RULE, 200).call == want   # the teammate at 0.5 m is never the defender
        assert events.status_at_anchor(anchor, 1, pos, teams, ok, RULE.window_s, 200) == ""
    assert events.call_at_anchor(anchor, 1, pos, teams, ok, RULE, anchor + 10).reason == "window_outside_clip"
    assert events.call_at_anchor(30, 1, pos, teams, ok, RULE, 200).reason == "window_outside_clip"
    assert events.call_at_anchor(anchor, 1, pos, {**teams, 1: "other"}, ok, RULE, 200).reason == "shooter_team_unknown"
    assert events.call_at_anchor(anchor, 77, pos, {**teams, 77: "team_a"}, ok, RULE, 200).reason == "shooter_track_broken"
    assert events.call_at_anchor(anchor, 1, pos, {**teams, 2: "other"}, ok, RULE, 200).reason == "no_defender_tracked"
    part = set(range(200)) - set(range(60, 90))
    assert events.call_at_anchor(anchor, 1, events.positions(rows, Hs, part), teams, part, RULE, 200).reason == "registration_broken"
    assert events.call_at_anchor(anchor + 60, 1, pos, teams, ok, RULE, 200).reason == "shooter_track_broken"   # the track ends before this window does


def test_shooter_candidates_are_team_tracks_seen_at_the_anchor():
    rows, Hs, teams, anchor = _scene(_still(1.0), extra={4: _still(3.0)})
    pos = events.positions(rows, Hs, set(range(200)))
    assert events.shooter_candidates(anchor, pos, teams) == [1, 2, 3]          # id 4 is in neither team
    assert events.shooter_candidates(anchor + 60, pos, teams) == []
    ok = set(range(200))
    assert events.window_registered(anchor, ok, RULE.window_s, 200) and not events.window_registered(anchor, ok - set(range(60, 90)), RULE.window_s, 200)
    assert not events.window_registered(30, ok, RULE.window_s, 200) and not events.window_registered(190, ok, RULE.window_s, 200)   # window leaves the clip


def _label_file(tmp_path, name="labels.json", **over):
    d = {"game": "G30", "confirmed_by_owner": True, "attempts": [{"attempt": "022-1", "label": "already_there"}, {"attempt": "024-1", "label": "closeout"},
                                                                 {"attempt": "025-1", "label": "open"}, {"attempt": "026-1", "label": "not_seen"}]}
    d.update(over); p = tmp_path / name; p.write_text(json.dumps(d)); return p


def test_label_loader_reads_training_games_and_refuses_everything_else(tmp_path):
    game, labels = events.load_labels(_label_file(tmp_path))
    assert game == "G30" and labels == {"022-1": "already_there", "024-1": "closeout", "025-1": "open", "026-1": "not_seen"}
    assert events.load_labels(_label_file(tmp_path, game="G38"))[0] == "G38"
    for g in ("G25", "G29", "G05", "G18", "G37", "G39", "g30", "Detroit Mercy at Michigan State, 2025-11-21", None, 30):   # holdout, gold, interim, held-out, unknown
        with pytest.raises(events.LabelRefused):
            events.load_labels(_label_file(tmp_path, game=g))
        with pytest.raises(events.LabelRefused):
            events.require_training(g)
    assert sorted(events.TRAINING_GAMES) == ["G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"] and events.require_training("G31") == "G31"
    bad = [dict(confirmed_by_owner=False), dict(confirmed_by_owner="yes"), dict(attempts=[]),
           dict(attempts=[{"attempt": "1", "label": "contest"}]), dict(attempts=[{"attempt": "1", "label": "open"}, {"attempt": "1", "label": "open"}]),
           dict(attempts=[{"attempt": "1", "label": "open"}, {"attempt": "2", "label": "open", "game": "G25"}])]   # one holdout row refuses the whole file
    for over in bad:
        with pytest.raises(events.LabelRefused):
            events.load_labels(_label_file(tmp_path, **over))
    ai = tmp_path / "ai.json"   # the shape of the AI suggestion file: a game name, a status, no owner confirmation
    ai.write_text(json.dumps({"game": "G30", "status": "AI suggestions from still frames; not confirmed", "possessions": []}))
    for p in (ai, tmp_path / "missing.json"):
        with pytest.raises(events.LabelRefused):
            events.load_labels(p)
    (tmp_path / "list.json").write_text("[1, 2]")
    with pytest.raises(events.LabelRefused):
        events.load_labels(tmp_path / "list.json")


def test_wilson_known_values():
    lo, hi = events.wilson(8, 10)
    assert abs(lo - 0.4902) < 1e-3 and abs(hi - 0.9433) < 1e-3
    assert events.wilson(0, 0) is None and events.wilson(0, 5)[0] == 0.0 and events.wilson(5, 5)[1] == 1.0


def _scored(tp=7, fn=1, fp=1, tn=7, ab_pos=2, ab_neg=2):
    """Calls and labels with the given counts; the non-closeout attempts alternate already_there and open."""
    calls, labels = {}, {}
    def add(n, call, label):
        for _ in range(n):
            k = f"a{len(labels):03d}"; labels[k] = label if label == "closeout" else ("already_there", "open")[len(labels) % 2]
            calls[k] = call if call in ("closeout", "abstain") else labels[k] if labels[k] != "closeout" else "open"
    add(tp, "closeout", "closeout"); add(fn, "other", "closeout"); add(fp, "closeout", "other"); add(tn, "other", "other")
    add(ab_pos, "abstain", "closeout"); add(ab_neg, "abstain", "other")
    return calls, labels


def test_score_known_answers_and_every_line():
    calls, labels = _scored()
    s = events.score(calls, labels, n_boot=400)
    v = s["values"]
    assert s["n_attempts_scored"] == 20 and s["n_evaluable"] == 16 and s["n_abstained"] == 4
    assert v["evaluable_share"] == 0.8 and v["precision"] == 0.875 and v["recall"] == 0.875 and v["f1"] == 0.875
    assert v["closeout_rate_evaluable"] == 0.5 and v["always_closeout_f1"] == 0.667 and v["f1_margin"] == 0.208
    assert v["closeout_rate_abstained"] == 0.5 and v["rate_diff"] == 0.0
    assert s["passed"] and all(s["lines_met"].values())
    assert s["intervals_95"]["precision"] == [round(x, 3) for x in events.wilson(7, 8)]
    lo, hi = s["intervals_95"]["f1"]; assert lo < 0.875 <= hi and hi - lo > 0.1          # the interval is wide at 8 positives and says so
    assert s["calls_by_label"]["closeout"]["closeout"] == 7 and sum(s["calls_by_label"]["abstain"].values()) == 4
    assert events.score(calls, labels, n_boot=400) == s                                    # seeded: the same numbers every run
    # each line can fail alone
    assert events.score(*_scored(ab_pos=6, ab_neg=6), n_boot=50)["lines_met"] == {"evaluable_share": False, "precision": True, "recall": True, "f1_margin": True, "abstention_bias": True}
    assert not events.score(*_scored(tp=5, fp=3, tn=7), n_boot=50)["lines_met"]["precision"]     # 5 / 8
    assert not events.score(*_scored(tp=5, fn=3), n_boot=50)["lines_met"]["recall"]               # 5 / 8
    b = events.score(*_scored(ab_pos=4, ab_neg=0), n_boot=50)                                    # the abstained are all closeouts: selected away
    assert b["values"]["rate_diff"] == 0.5 and not b["lines_met"]["abstention_bias"] and not b["passed"]
    always = events.score(*_scored(tp=8, fn=0, fp=8, tn=0), n_boot=50)                           # "always closeout" has no margin over itself
    assert always["values"]["f1_margin"] == 0.0 and not always["passed"]
    r = events._stats(np.array([1] * 38 + [2] * 62), np.array([True] * 38 + [False] * 62))
    assert abs(r["always_closeout_f1"] - 0.55) < 0.005                                           # the record's figure: 0.55 at a 38% rate


def test_score_counts_missing_calls_as_abstained_and_leaves_not_seen_out():
    calls, labels = _scored()
    labels["zz_not_seen"] = "not_seen"; calls["zz_not_seen"] = "closeout"; calls["extra_without_label"] = "open"
    dropped = {k: c for k, c in calls.items() if not (labels.get(k) == "closeout" and c == "open")}   # hide the one miss
    s = events.score(dropped, labels, n_boot=50)
    assert s["n_attempts_scored"] == 20 and s["n_labelled_not_seen"] == 1 and s["n_calls_without_a_label_ignored"] == 1
    assert s["n_labelled_without_a_call_counted_as_abstained"] == 1 and s["n_abstained"] == 5 and s["values"]["evaluable_share"] == 0.75
    none = events.score({}, labels, n_boot=50)
    assert not none["passed"] and none["values"]["precision"] is None and none["values"]["evaluable_share"] == 0.0
    clean = events.score(*_scored(ab_pos=0, ab_neg=0), n_boot=50)
    assert clean["values"]["rate_diff"] is None and clean["lines_met"]["abstention_bias"] and clean["passed"]   # nothing abstained, nothing selected away
    with pytest.raises(ValueError):
        events.score({"a000": "contest"}, labels)


def _tool():
    spec = importlib.util.spec_from_file_location("closeout_eval", TOOL); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def test_tool_evaluable_share_with_and_without_a_shooter_click():
    rows, Hs, teams, anchor = _scene(_closing(5.0, 1.0))
    ok = set(range(200)); pos = events.positions(rows, Hs, ok)
    anchors = [{"attempt": "a", "frame": anchor, "shooter": 1}, {"attempt": "b", "frame": anchor + 60, "shooter": 1}, {"attempt": "c", "frame": anchor}, {"attempt": "d", "frame": 180}]
    r = _tool().evaluable(anchors, pos, teams, ok, 200, RULE.window_s)
    assert r["window_frames"] == T
    assert r["with_shooter_click"] == {"n_anchors": 2, "n_evaluable": 1, "evaluable_share": 0.5, "interval_95": [round(v, 3) for v in events.wilson(1, 2)],
                                       "status_counts": {"evaluable": 1, "shooter_track_broken": 1}}
    w = r["without_shooter_click"]   # anchor c: shooter, defender and teammate are all evaluable candidates; anchor d has nobody in view
    assert w["n_anchors"] == 2 and w["n_anchors_window_registered"] == 2 and w["n_anchors_with_an_evaluable_candidate"] == 1 and w["upper_bound_evaluable_share"] == 0.5
    assert w["mean_share_of_candidates_evaluable"] == 0.5 and w["candidate_status_counts"] == {"evaluable": 3, "no_candidate": 1}
    part = ok - set(range(60, 90)); w = _tool().evaluable(anchors[2:], events.positions(rows, Hs, part), teams, part, 200, RULE.window_s)["without_shooter_click"]
    assert w["n_anchors_window_registered"] == 1 and w["upper_bound_evaluable_share"] == 0.0 and w["candidate_status_counts"] == {"registration_broken": 3, "no_candidate": 1}


def _run(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env={"PYTHONPATH": str(ROOT / "src")})


def test_tool_scores_a_training_game_and_refuses_holdout_gold_and_mismatched_files(tmp_path):
    calls, labels = _scored()
    def files(game, calls_game=None):
        lab = _label_file(tmp_path, f"lab_{game}.json", game=game, attempts=[{"attempt": k, "label": v} for k, v in labels.items()])
        cal = tmp_path / f"calls_{game}.json"; cal.write_text(json.dumps({"game": calls_game or game, "rule": {"gap_closed_m": 2.0, "window_s": 2.0}, "calls": calls}))
        return "--calls", cal, "--labels", lab
    out = tmp_path / "agg.json"
    r = _run("score", *files("G31"), "--out", out, "--boot", 100)
    assert r.returncode == 0, r.stderr
    agg = json.loads(out.read_text())
    assert agg["game"] == "G31" and agg["passed"] and agg["values"]["precision"] == 0.875 and "a000" not in out.read_text()   # aggregates only
    for game in ("G25", "G05"):                                    # a holdout and a gold game
        r = _run("score", *files(game))
        assert r.returncode != 0 and "not a training game" in r.stderr and not r.stdout
    assert _run("score", *files("G30", calls_game="G31")).returncode != 0
    r = _run("evaluable", "--game", "G27", "--tracks", "x", "--teams", "x", "--H", "x", "--H-rows", "x", "--anchors", "x")
    assert r.returncode != 0 and "not a training game" in r.stderr


# --- review additions: cases meant to break the call, the guard and the score ---

def test_a_short_hole_in_the_guarding_defenders_track_is_not_a_closed_gap():
    """Before the fix the nearest gap jumped to the far defender for the length of the hole and back: 137 of 200 seeds read "closeout"."""
    assert np.allclose(events._bridge(np.array([np.nan, 1.0, np.nan, np.nan, 4.0, np.nan])), [1.0, 1.0, 2.0, 3.0, 4.0, 4.0])
    assert np.isnan(events._bridge(np.full(3, np.nan))).all()
    for seed in range(40):
        g = _still(1.2) + np.random.default_rng(seed).normal(0, 0.06, (T, 2)); g[20:32] = np.nan   # 0.4 s hole: still "tracked through"
        c = events.closeout_call(SHOOTER, [g, _still(6.0)], REG, RULE)
        assert c.call == "already_there" and c.gap_closed_m < 0.4, (seed, c)
    for hole in (slice(0, 12), slice(T - 12, T)):                              # the track starts late or ends early beside a far defender
        g = _still(1.0); g[hole] = np.nan
        assert events.closeout_call(SHOOTER, [g, _still(6.0)], REG, RULE) == events.Call("already_there", "", 1.0, 0.0)
    late = _closing(5.0, 1.0); late[:12] = np.nan                              # a real closeout seen from 0.4 s in is still one
    c = events.closeout_call(SHOOTER, [late, _still(6.0)], REG, RULE)
    assert c.call == "closeout" and 2.5 < c.gap_closed_m < 4.0
    sh = SHOOTER.copy(); sh[30:42] = np.nan                                    # a short hole in the shooter's own track changes nothing either
    assert events.closeout_call(sh, [_still(1.0), _still(6.0)], REG, RULE) == events.Call("already_there", "", 1.0, 0.0)


def test_window_arrays_that_disagree_or_are_empty_raise():
    for sh, opp, reg in ((SHOOTER, [_still(1.0)], REG[:10]), (SHOOTER, [_still(1.0)[:38], _still(2.0)[:38]], REG), (SHOOTER[:0], np.zeros((0, 0, 2)), REG[:0]),
                         (SHOOTER[:, :1], [_still(1.0)], REG)):
        with pytest.raises(ValueError):
            events.closeout_call(sh, opp, reg, RULE)
        with pytest.raises(ValueError):
            events.window_status(sh, opp, reg)


def test_anchor_half_a_second_off_gives_the_same_call_and_the_window_may_touch_the_clip_ends():
    ok = set(range(200))
    rows, Hs, teams, anchor = _scene(_closing(5.0, 1.0, arrive=45), lo=20, extra={5: np.tile([3.0, 20.0], (T, 1))})
    teams = {**teams, 5: "team_b"}
    long_rows = [[f, tid, b, s] for f in range(200) for fr, tid, b, s in rows if fr == min(max(f, 20), 20 + T - 1)]   # every track held still outside 20..95
    pos = events.positions(long_rows, Hs, ok)
    calls = {k: events.call_at_anchor(anchor + k, 1, pos, teams, ok, RULE, 200) for k in (-15, 0, 15)}
    assert {c.call for c in calls.values()} == {"closeout"} and all(abs(c.min_gap_m - 1.0) < 0.05 for c in calls.values())
    w = round(RULE.window_s * events.FPS); k = round(events.ANCHOR_SLACK_S * events.FPS)
    assert events.status_at_anchor(w, 1, pos, teams, ok, RULE.window_s, 200) == ""                       # window starts on frame 0
    assert events.status_at_anchor(199 - k, 1, pos, teams, ok, RULE.window_s, 200) == ""                 # and ends on the last frame
    assert events.status_at_anchor(w - 1, 1, pos, teams, ok, RULE.window_s, 200) == "window_outside_clip"
    assert events.status_at_anchor(200 - k, 1, pos, teams, ok, RULE.window_s, 200) == "window_outside_clip"
    assert events.call_at_anchor(anchor, 2, pos, teams, ok, RULE, 200).call == "closeout"                # roles swapped: the gap is the same, the teammate is now a defender too
    assert events.call_at_anchor(anchor, 5, pos, teams, ok, RULE, 200).call == "open"                    # a player alone at the other end


def test_score_with_nothing_to_score_fails_without_crashing():
    for calls, labels in (({}, {}), ({"a": "closeout"}, {}), ({"a": "closeout"}, {"a": "not_seen"})):
        s = events.score(calls, labels, n_boot=20)
        assert not s["passed"] and s["n_attempts_scored"] == 0 and not any(s["lines_met"].values())
        assert all(v is None for v in s["values"].values()) and all(v is None for v in s["intervals_95"].values())
    one = events.score({"a": "closeout"}, {"a": "closeout"}, n_boot=20)         # one attempt: perfect point values, but no margin over "always closeout"
    assert one["values"]["precision"] == 1.0 and one["values"]["f1_margin"] == 0.0 and not one["passed"]
    assert one["intervals_95"]["precision"] == [round(v, 3) for v in events.wilson(1, 1)] and one["intervals_95"]["precision"][0] < 0.25
    no_pos = events.score({"a": "open", "b": "abstain"}, {"a": "open", "b": "already_there"}, n_boot=20)   # no closeout label at all: recall undefined, fail
    assert no_pos["values"]["recall"] is None and no_pos["values"]["precision"] is None and not no_pos["passed"]
    assert events.score(*_scored(), n_boot=0)["intervals_95"]["f1"] is None     # no draws, no bootstrap interval, the point values still stand


def test_guard_holds_against_near_miss_game_codes_and_files(tmp_path):
    for g in ("G30 ", " G30", "G30\n", "G030", "G3", "G30,G25", ["G30"], {"G30": 1}, True, 30.0, "", "G37", "G26", "G27", "G28"):
        with pytest.raises(events.LabelRefused):
            events.require_training(g)
        with pytest.raises(events.LabelRefused):
            events.load_labels(_label_file(tmp_path, game=g))
    d = json.loads(_label_file(tmp_path).read_text()); del d["game"]
    (tmp_path / "nogame.json").write_text(json.dumps(d))
    (tmp_path / "empty.json").write_text("")
    (tmp_path / "rows.json").write_text(json.dumps(d["attempts"]))            # bare rows, no game and no confirmation
    for name in ("nogame.json", "empty.json", "rows.json"):
        with pytest.raises(events.LabelRefused):
            events.load_labels(tmp_path / name)
    bad_rows = [[{"attempt": "1", "label": "open"}, {"attempt": "2", "label": "open", "game": None}],      # a row of no stated game beside a stated one
                [{"attempt": "1", "label": "open"}, {"attempt": "2", "label": "closeout", "game": "G37"}],  # the second recording of a gold game
                [{"attempt": 1, "label": "open"}], [{"attempt": "1"}], ["022-1"], {"022-1": "open"}]
    for rows in bad_rows:
        with pytest.raises(events.LabelRefused):
            events.load_labels(_label_file(tmp_path, attempts=rows))
    assert events.load_labels(_label_file(tmp_path, attempts=[{"attempt": "1", "label": "open", "game": "G30"}])) == ("G30", {"1": "open"})


def test_tool_refuses_before_reading_and_checks_the_anchor_file(tmp_path):
    rows, Hs, teams, anchor = _scene(_closing(5.0, 1.0))
    (tmp_path / "t.json").write_text(json.dumps({"tracks": rows})); np.save(tmp_path / "H.npy", Hs)
    (tmp_path / "reg.json").write_text(json.dumps({"rows": [[f, "coast" if 150 <= f < 170 else "flow"] for f in range(200)]}))
    (tmp_path / "teams.json").write_text(json.dumps({str(k): v for k, v in teams.items()}))
    def run(game, anchors_game, tracks="t.json"):
        (tmp_path / "a.json").write_text(json.dumps({"game": anchors_game, "anchors": [{"attempt": "a", "possession": "p", "frame": anchor, "shooter": 1},
                                                                                             {"attempt": "b", "possession": "p", "frame": anchor}]}))
        return _run("evaluable", "--game", game, "--tracks", tmp_path / tracks, "--teams", tmp_path / "teams.json", "--H", tmp_path / "H.npy",
                    "--H-rows", tmp_path / "reg.json", "--anchors", tmp_path / "a.json", "--windows", "2", "--out", tmp_path / "ev.json")
    r = run("G30", "G30")
    assert r.returncode == 0, r.stderr
    agg = json.loads((tmp_path / "ev.json").read_text()); w = agg["by_window"][0]
    assert agg["game"] == "G30" and agg["frames"] == 200 and agg["registered_share_of_clip"] == 0.9 and agg["n_anchors"] == 2 and agg["n_possessions"] == 1
    assert w["with_shooter_click"]["evaluable_share"] == 1.0 and w["without_shooter_click"]["candidate_status_counts"] == {"evaluable": 3}
    assert "suggestion" in agg["note"] and "nothing is fitted or scored" in agg["note"] and "tracks" not in agg and "anchors" not in agg   # says so; aggregates only
    assert run("G30", "G31").returncode != 0 and run("G30", None).returncode != 0          # anchors of another game, or of no stated game
    for game in ("G37", "G05", "G26"):                                                      # refused before any file is opened: the tracks path does not exist
        r = run(game, game, tracks="does_not_exist.json")
        assert r.returncode != 0 and "not a training game" in r.stderr and "does_not_exist" not in r.stderr
    lab = _label_file(tmp_path, "lab.json"); (tmp_path / "c.json").write_text(json.dumps({"calls": {"022-1": "open"}}))   # calls of no stated game
    assert _run("score", "--calls", tmp_path / "c.json", "--labels", lab).returncode != 0


# --- the label "not_closeout" (a plain "no" of the owner): loader setting, score, the bridge's files, the tool's report ---

def test_not_closeout_is_refused_by_default_and_read_only_on_request(tmp_path):
    rows = [{"attempt": "1", "label": "closeout"}, {"attempt": "2", "label": "not_closeout"}, {"attempt": "3", "label": "open"}, {"attempt": "4", "label": "not_seen"}]
    p = _label_file(tmp_path, attempts=rows)
    assert events.NOT_CLOSEOUT == "not_closeout" and events.NOT_CLOSEOUT not in events.LABELS and events.NOT_CLOSEOUT_SETTINGS == ("refuse", "negative")
    for call in (lambda: events.load_labels(p), lambda: events.load_labels(p, "refuse"), lambda: events.read_label_file(p), lambda: events.read_label_file(p, "refuse")):
        with pytest.raises(events.LabelRefused, match="malformed row.*not_closeout='negative'"):     # the default is the behaviour of 25 Dec 2026
            call()
    want = {"1": "closeout", "2": "not_closeout", "3": "open", "4": "not_seen"}
    assert events.load_labels(p, "negative") == ("G30", want) and events.load_labels(p, not_closeout="negative") == ("G30", want)
    f = events.read_label_file(p, "negative")
    assert (f.game, f.labels, f.kind, f.not_closeout) == ("G30", want, "closeout_attempts", "negative")
    assert f.counts == {"n_rows_in_file": 4, "n_attempts": 4, "n_attempts_by_label": {"closeout": 1, "already_there": 0, "open": 1, "not_seen": 1, "not_closeout": 1},
                        "n_rows_left_out_no_shot": 0, "n_rows_left_out_shot_question_not_answered": 0, "n_plain_no_written_as_stand_in": 0, "plain_no_stand_in": None}
    three = _label_file(tmp_path, "three.json")                                  # a file without the label reads the same under both settings
    assert events.load_labels(three) == events.load_labels(three, "negative") and events.read_label_file(three).labels == events.load_labels(three)[1]
    for setting in ("accept", "", None, True, "open", "already_there"):          # the setting is a name, not a stand-in label
        with pytest.raises(ValueError):
            events.load_labels(three, setting)
    # the guard is as strict with the setting on: one bad thing refuses the whole file
    bad = [dict(game="G25"), dict(game="G05"), dict(game="G37"), dict(game="g30"), dict(game=None), dict(confirmed_by_owner=False), dict(confirmed_by_owner="yes"), dict(attempts=[]),
           dict(attempts=rows + [{"attempt": "5", "label": "unsure"}]), dict(attempts=rows + [{"attempt": "5", "label": "no"}]), dict(attempts=rows + [{"attempt": "5", "label": None}]),
           dict(attempts=rows + [{"attempt": "5", "label": ["not_closeout"]}]), dict(attempts=rows + [{"attempt": "2", "label": "not_closeout"}]),
           dict(attempts=rows + [{"attempt": "5", "label": "not_closeout", "game": "G25"}]), dict(attempts=rows + [{"attempt": 5, "label": "not_closeout"}]),
           dict(attempts=rows + ["not_closeout"])]
    for over in bad:
        for read in (events.load_labels, events.read_label_file):
            with pytest.raises(events.LabelRefused):
                read(_label_file(tmp_path, "bad.json", **{"attempts": rows, **over}), "negative")


def test_score_takes_not_closeout_as_a_negative_and_keeps_it_out_of_the_three_way_table():
    calls, labels = _scored()                                                   # 8 + 2 closeout labels, 10 others
    base = events.score(calls, labels, n_boot=300)
    assert base["n_labelled_not_closeout"] == 0 and base["n_attempts_in_three_way_table"] == 20 and base["not_closeout_labels_by_call"] == {"closeout": 0, "already_there": 0, "open": 0, "abstain": 0}
    plain = dict(labels); turned = [k for k, v in labels.items() if v != "closeout"][::2]     # every second non-closeout label becomes a plain no
    for k in turned:
        plain[k] = "not_closeout"
    assert len(turned) == 5
    s = events.score(calls, plain, n_boot=300)
    for k in ("n_attempts_scored", "n_evaluable", "n_abstained", "n_closeout_labels_evaluable", "n_closeout_labels_abstained", "n_closeout_calls", "values", "intervals_95", "lines_met", "passed"):
        assert s[k] == base[k], k                                               # every binary number is the same: which "no" it was does not matter there
    assert s["n_labelled_not_closeout"] == 5 and s["n_attempts_in_three_way_table"] == 15
    by = s["not_closeout_labels_by_call"]; table = s["calls_by_label"]
    assert sum(by.values()) == 5 and sum(sum(r.values()) for r in table.values()) == 15 and all(set(r) == set(events.CALLS) for r in table.values())
    for c in events.CALLS + ("abstain",):                                       # nothing disappears: table + plain no's = the table without the class
        assert sum(table[c].values()) + by[c] == sum(base["calls_by_label"][c].values()), c
        assert table[c]["closeout"] == base["calls_by_label"][c]["closeout"]
    # a hand-counted case: 3 closeouts (2 found, 1 called open), 1 already_there called so, 1 open called already_there, 3 plain no's (called closeout, open, abstained)
    lab = {"a": "closeout", "b": "closeout", "c": "closeout", "d": "already_there", "e": "open", "f": "not_closeout", "g": "not_closeout", "h": "not_closeout", "i": "not_seen"}
    cal = {"a": "closeout", "b": "closeout", "c": "open", "d": "already_there", "e": "already_there", "f": "closeout", "g": "open", "h": "abstain", "i": "closeout"}
    s = events.score(cal, lab, n_boot=50); v = s["values"]
    assert (s["n_attempts_scored"], s["n_evaluable"], s["n_abstained"], s["n_labelled_not_seen"], s["n_labelled_not_closeout"], s["n_attempts_in_three_way_table"]) == (8, 7, 1, 1, 3, 5)
    assert v["precision"] == round(2 / 3, 3) and v["recall"] == round(2 / 3, 3) and v["f1"] == round(2 / 3, 3) and v["evaluable_share"] == 0.875
    assert v["closeout_rate_evaluable"] == round(3 / 7, 3) and v["always_closeout_f1"] == 0.6 and v["closeout_rate_abstained"] == 0.0 and v["rate_diff"] == round(-3 / 7, 3)
    assert s["not_closeout_labels_by_call"] == {"closeout": 1, "already_there": 0, "open": 1, "abstain": 1}
    assert s["calls_by_label"] == {"closeout": {"closeout": 2, "already_there": 0, "open": 0}, "already_there": {"closeout": 0, "already_there": 1, "open": 1},
                                   "open": {"closeout": 1, "already_there": 0, "open": 0}, "abstain": {"closeout": 0, "already_there": 0, "open": 0}}
    assert s["already_there_vs_open"] == {"n_labelled_and_called_one_of_the_two": 2, "n_same": 1, "share_same": 0.5, "interval_95": [round(x, 3) for x in events.wilson(1, 2)]}
    only = events.score({"x": "closeout", "y": "open"}, {"x": "not_closeout", "y": "not_closeout"}, n_boot=20)     # plain no's alone: scored, no positive, fail
    assert only["n_attempts_scored"] == 2 and only["values"]["precision"] == 0.0 and only["values"]["recall"] is None and not only["passed"]
    assert only["already_there_vs_open"] == {"n_labelled_and_called_one_of_the_two": 0, "n_same": 0, "share_same": None, "interval_95": None}
    missing = events.score({}, {"x": "not_closeout"}, n_boot=20)                 # a plain no without a call is an abstention like any other
    assert missing["n_abstained"] == 1 and missing["not_closeout_labels_by_call"]["abstain"] == 1 and missing["n_labelled_without_a_call_counted_as_abstained"] == 1
    for unknown in ("unsure", "no", "contest", "", None, 1):                    # no label is dropped without a word
        with pytest.raises(ValueError, match="unknown labels"):
            events.score(cal, {**lab, "z": unknown})
    with pytest.raises(ValueError):
        events.score({"a": "not_closeout"}, lab)                                # a label, never a call
    assert events.NOT_CLOSEOUT not in events.CALLS


# The bridge (labels.py) is imported and run; nothing of it is copied. The register, recording name and export below are invented.
_REC = "rec_invented_a"


def _bridge(tmp_path, monkeypatch, rows, **kw):
    """(Converted, folder) after the bridge converted an invented review export of G30 and wrote its files with its own writer."""
    from msu_alpha.vision import labels as bridge
    monkeypatch.setattr(bridge, "PRIVATE_ROOT", tmp_path)                       # the bridge writes under the private folder only; here the test's own
    (tmp_path / "games.json").write_text(json.dumps({"codes": {_REC: "G30", "rec_invented_h": "G25"}, "roles": {"development": [_REC, "rec_invented_h"]},
                                                     "development_training": [_REC], "development_holdout": ["rec_invented_h"]}))
    reg = bridge.load_register(tmp_path / "games.json")
    poss = lambda key: {f"{key}#{n:03d}": {"segs": [[50.0 * n, 30.0]], "clock": []} for n in (1, 2)}
    c = bridge.from_closeout_review({"schema": bridge.REVIEW, "exported": "2099-03-01T00:00:00.000Z", "rows": rows}, reg, poss, **kw)
    out = tmp_path / ("out_" + "_".join(map(str, kw.values())) if kw else "out"); bridge.write_private(c.files, out)
    return c, out


def _review_row(n, suffix, a, kind=None, shot=True, t=4.0, rec=_REC):
    """One answered row as the review page of 25 Dec 2026 exports it (the owner's "kind" laid over the suggestion's)."""
    r = {"id": f"{rec}#{n:03d}|{suffix}", "n": n, "kind": kind, "clip_t": t, "suggested_shot": True, "suggested_defender": "33", "suggested_player": "4", "a": a, "upd": 2}
    return r if shot is None else {**r, "shot": shot}


def _review_rows():
    return [_review_row(1, "c0", "yes", t=4.0), _review_row(1, "c1", "no", "already_there", t=6.0), _review_row(1, "c2", "no", "open", t=8.0),
            _review_row(2, "s14:50", "no", t=12.0),                              # a plain no on a shot: not_closeout
            _review_row(2, "c0", "yes", shot=False, t=3.0),                      # a closeout without a shot: not an attempt
            _review_row(2, "c1", "no", shot=False, t=5.0),                       # a plain no without a shot: not an attempt either
            _review_row(1, "s19:55", "unsure", t=9.0),                           # never a label
            _review_row(1, "c0", "no", "open", rec="rec_invented_h")]            # a holdout game: refused by the bridge


def test_files_the_bridge_writes_are_read_field_by_field(tmp_path, monkeypatch):
    from msu_alpha.vision import labels as bridge
    assert bridge.NOT_CLOSEOUT == events.NOT_CLOSEOUT and set(bridge.NO_KINDS) | {"closeout"} == set(events.CALLS)   # the two modules name the same classes
    want = {"001-c0": "closeout", "001-c1": "already_there", "001-c2": "open", "002-s14:50": "not_closeout"}
    # 1. without a stand-in: the plain no stays not_closeout in the review file
    c, out = _bridge(tmp_path, monkeypatch, _review_rows())
    rev = out / "closeout_review_G30.json"; d = json.loads(rev.read_text())
    assert (d["kind"], d["game"], d["confirmed_by_owner"]) == (events.REVIEW_KIND, "G30", True) and len(d["rows"]) == 6
    for x in d["rows"]:                                                         # exactly the fields the loader reads, with the types it checks
        assert isinstance(x["attempt"], str) and x["answer"]["label"] in events.CALLS + (events.NOT_CLOSEOUT,) and (x["is_field_goal_attempt"] is None or isinstance(x["is_field_goal_attempt"], bool))
        assert "game" not in x
    f = events.read_label_file(rev, "negative")
    assert (f.game, f.kind, f.labels) == ("G30", "closeout_review", want)
    assert f.counts == {"n_rows_in_file": 6, "n_attempts": 4, "n_attempts_by_label": {"closeout": 1, "already_there": 1, "open": 1, "not_seen": 0, "not_closeout": 1},
                        "n_rows_left_out_no_shot": 2, "n_rows_left_out_shot_question_not_answered": 0, "n_plain_no_written_as_stand_in": 0, "plain_no_stand_in": None}
    assert f.labels == {x["attempt"]: x["answer"]["label"] for x in d["rows"] if x["is_field_goal_attempt"]}
    with pytest.raises(events.LabelRefused, match="not_closeout='negative'"):
        events.read_label_file(rev)                                             # default setting: the plain no refuses the whole file
    for setting in ("refuse", "negative"):
        with pytest.raises(events.LabelRefused, match="no attempts"):
            events.load_labels(rev, setting)                                    # load_labels reads the attempts format only, as before
    att = out / "closeout_attempts_G30.json"
    if att.exists():                                                            # a bridge that writes the plain no into the attempts file must agree with its review file
        assert events.load_labels(att, "negative") == ("G30", want)
    else:
        assert c.report["n_rows_left_out_in_training_games"]["attempts_file_not_written_plain_no_without_stand_in"] == 1
    # 2. with a stand-in: the attempts file, as load_labels has always read it
    for stand in ("already_there", "open"):
        c2, out2 = _bridge(tmp_path, monkeypatch, _review_rows(), not_closeout_as=stand)
        att = out2 / "closeout_attempts_G30.json"; a = json.loads(att.read_text())
        assert (a["kind"], a["game"], a["confirmed_by_owner"]) == (events.ATTEMPTS_KIND, "G30", True)
        assert all(set(x) == {"attempt", "label"} and isinstance(x["attempt"], str) and x["label"] in events.LABELS for x in a["attempts"])
        assert (a["n_plain_no_written_as_stand_in"], a["plain_no_stand_in"]) == (1, stand)
        game, lab = events.load_labels(att)
        assert game == "G30" and lab == {**want, "002-s14:50": stand} and events.load_labels(att, "negative") == (game, lab)
        g = events.read_label_file(att)
        assert (g.kind, g.labels) == ("closeout_attempts", lab) and g.counts["n_plain_no_written_as_stand_in"] == 1 and g.counts["plain_no_stand_in"] == stand
        assert g.counts["n_attempts_by_label"]["not_closeout"] == 0 and g.counts["n_attempts_by_label"][stand] == 2
        assert sorted(lab) == sorted(f.labels)                                  # the same attempts by both routes; only the plain no differs
        assert events.read_label_file(out2 / "closeout_review_G30.json", "negative").labels == want   # the review file never takes the stand-in
    # 3. three-way answers only: both files, both settings, one reading
    c3, out3 = _bridge(tmp_path, monkeypatch, [r for r in _review_rows() if r["a"] != "no" or r["kind"]], not_closeout_as="open")   # no plain no left, with or without a shot
    three = {k: v for k, v in want.items() if v != "not_closeout"}
    for name in ("closeout_attempts_G30.json", "closeout_review_G30.json"):
        for setting in ("refuse", "negative"):
            g = events.read_label_file(out3 / name, setting)
            assert g.labels == three and g.counts["n_plain_no_written_as_stand_in"] == 0 and g.counts["n_attempts_by_label"]["not_closeout"] == 0
    assert events.load_labels(out3 / "closeout_attempts_G30.json") == ("G30", three)
    assert not list(tmp_path.glob("out*/*G25*"))                                # the holdout row reached no file


def test_review_file_guard_is_as_strict_as_the_attempts_guard(tmp_path, monkeypatch):
    c, out = _bridge(tmp_path, monkeypatch, _review_rows())
    good = json.loads((out / "closeout_review_G30.json").read_text())
    def refused(change, setting="negative"):
        d = json.loads(json.dumps(good)); change(d); p = tmp_path / "changed.json"; p.write_text(json.dumps(d))
        with pytest.raises(events.LabelRefused):
            events.read_label_file(p, setting)
    def row(i, **kw):
        return lambda d: d["rows"][i].update(kw)
    for g in ("G25", "G05", "G37", "g30", None):
        refused(lambda d, g=g: d.update(game=g))
    refused(lambda d: d.update(confirmed_by_owner=False)); refused(lambda d: d.pop("confirmed_by_owner")); refused(lambda d: d.update(rows=[])); refused(lambda d: d.pop("rows"))
    refused(row(0, game="G25")); refused(row(0, attempt=7)); refused(row(0, answer=None)); refused(row(0, answer={"label": "unsure"})); refused(row(0, answer={"label": "not_seen"}))
    refused(row(0, answer={"closeout": True})); refused(row(0, is_field_goal_attempt=1)); refused(row(0, is_field_goal_attempt="yes")); refused(row(1, attempt=good["rows"][0]["attempt"]))
    refused(lambda d: d["rows"].append("001-c9"))
    refused(lambda d: [x.update(is_field_goal_attempt=False) for x in d["rows"]])                    # no field-goal attempt at all
    refused(lambda d: [x.update(is_field_goal_attempt=None) for x in d["rows"]])
    not_a_shot = next(i for i, x in enumerate(good["rows"]) if x["answer"]["label"] == "not_closeout" and not x["is_field_goal_attempt"])
    three = json.loads(json.dumps(good)); three["rows"] = [x for i, x in enumerate(good["rows"]) if x["answer"]["label"] != "not_closeout" or i == not_a_shot]
    (tmp_path / "t.json").write_text(json.dumps(three))
    with pytest.raises(events.LabelRefused):                                    # "refuse" refuses the label wherever it stands, also on a row that is not an attempt
        events.read_label_file(tmp_path / "t.json")
    assert events.read_label_file(tmp_path / "t.json", "negative").counts["n_attempts_by_label"]["not_closeout"] == 0
    unknown_shot = json.loads(json.dumps(good)); unknown_shot["rows"][0]["is_field_goal_attempt"] = None
    (tmp_path / "u.json").write_text(json.dumps(unknown_shot))
    u = events.read_label_file(tmp_path / "u.json", "negative")
    assert u.counts["n_rows_left_out_shot_question_not_answered"] == 1 and u.counts["n_attempts"] == 3 and unknown_shot["rows"][0]["attempt"] not in u.labels
    # the stand-in header of an attempts file must agree with its rows; load_labels never read it and still does not
    base = dict(attempts=[{"attempt": "1", "label": "closeout"}, {"attempt": "2", "label": "open"}])
    for n, stand in ((1, None), (0, "open"), (2, "open"), (1, "already_there"), (-1, "open"), (True, "open"), ("1", "open"), (1, "closeout"), (1, "not_closeout")):
        p = _label_file(tmp_path, "stand.json", **base, n_plain_no_written_as_stand_in=n, plain_no_stand_in=stand)
        with pytest.raises(events.LabelRefused, match="stand-in"):
            events.read_label_file(p)
        assert events.load_labels(p)[1] == {"1": "closeout", "2": "open"}
    ok = events.read_label_file(_label_file(tmp_path, "stand.json", **base, n_plain_no_written_as_stand_in=1, plain_no_stand_in="open"))
    assert ok.counts["n_plain_no_written_as_stand_in"] == 1 and ok.counts["plain_no_stand_in"] == "open"


def test_tool_reports_the_not_closeout_case(tmp_path, monkeypatch):
    lab = {"a": "closeout", "b": "closeout", "c": "closeout", "d": "already_there", "e": "open", "f": "not_closeout", "g": "not_closeout", "h": "not_closeout", "i": "not_seen"}
    cal = {"a": "closeout", "b": "closeout", "c": "open", "d": "already_there", "e": "already_there", "f": "closeout", "g": "open", "h": "abstain", "i": "closeout"}
    p = _label_file(tmp_path, "plain.json", game="G31", attempts=[{"attempt": k, "label": v} for k, v in lab.items()])
    (tmp_path / "calls.json").write_text(json.dumps({"game": "G31", "rule": {"gap_closed_m": 2.0, "window_s": 2.0}, "calls": cal}))
    out = tmp_path / "agg.json"
    r = _run("score", "--calls", tmp_path / "calls.json", "--labels", p, "--out", out, "--boot", 50)
    assert r.returncode == 0, r.stderr
    agg = json.loads(out.read_text()); nc = agg["not_closeout"]
    assert agg["label_file"] == {"kind": "closeout_attempts", "not_closeout_setting": "negative", "n_rows_in_file": 9, "n_attempts": 9,
                                 "n_attempts_by_label": {"closeout": 3, "already_there": 1, "open": 1, "not_seen": 1, "not_closeout": 3},
                                 "n_rows_left_out_no_shot": 0, "n_rows_left_out_shot_question_not_answered": 0, "n_plain_no_written_as_stand_in": 0, "plain_no_stand_in": None}
    assert (nc["n_labelled"], nc["by_call"], nc["n_in_three_way_table"], nc["n_attempts_scored"]) == (3, {"closeout": 1, "already_there": 0, "open": 1, "abstain": 1}, 5, 8)
    assert "3 attempts are labelled not_closeout" in nc["note"] and "stand" not in nc["note"]
    assert agg["values"]["precision"] == round(2 / 3, 3) and agg["n_attempts_scored"] == 8 and sum(sum(v.values()) for v in agg["calls_by_label"].values()) == 5
    assert not re.search(r'"[a-i]"', out.read_text())                           # aggregates only: no attempt id
    r = _run("score", "--calls", tmp_path / "calls.json", "--labels", p, "--not-closeout", "refuse")
    assert r.returncode != 0 and "not_closeout='negative'" in r.stderr and not r.stdout          # the old behaviour, by name
    assert _run("score", "--calls", tmp_path / "calls.json", "--labels", p, "--not-closeout", "open").returncode != 0
    # the bridge's own files through the tool: the review file, then the attempts file with a stand-in
    c, bdir = _bridge(tmp_path, monkeypatch, _review_rows(), not_closeout_as="already_there")
    calls = {"001-c0": "closeout", "001-c1": "already_there", "001-c2": "open", "002-s14:50": "open"}
    (tmp_path / "c30.json").write_text(json.dumps({"game": "G30", "calls": calls}))
    r = _run("score", "--calls", tmp_path / "c30.json", "--labels", bdir / "closeout_review_G30.json", "--boot", 50)
    assert r.returncode == 0, r.stderr
    agg = json.loads(r.stdout)
    assert agg["label_file"]["kind"] == "closeout_review" and agg["label_file"]["n_rows_left_out_no_shot"] == 2 and agg["label_file"]["n_attempts"] == 4
    assert agg["not_closeout"]["by_call"] == {"closeout": 0, "already_there": 0, "open": 1, "abstain": 0} and agg["not_closeout"]["n_in_three_way_table"] == 3
    assert agg["already_there_vs_open"]["n_labelled_and_called_one_of_the_two"] == 2 and agg["already_there_vs_open"]["n_same"] == 2
    assert _run("score", "--calls", tmp_path / "c30.json", "--labels", bdir / "closeout_review_G30.json", "--not-closeout", "refuse").returncode != 0
    for setting in ("negative", "refuse"):                                      # the stand-in file reads under both settings, and the report says what it holds
        r = _run("score", "--calls", tmp_path / "c30.json", "--labels", bdir / "closeout_attempts_G30.json", "--boot", 50, "--not-closeout", setting)
        assert r.returncode == 0, r.stderr
        agg = json.loads(r.stdout)
        assert agg["label_file"]["n_plain_no_written_as_stand_in"] == 1 and agg["label_file"]["plain_no_stand_in"] == "already_there" and agg["label_file"]["not_closeout_setting"] == setting
        assert agg["not_closeout"]["n_labelled"] == 0 and agg["not_closeout"]["n_in_three_way_table"] == 4 and "written by the bridge as 'already_there'" in agg["not_closeout"]["note"]
        assert agg["already_there_vs_open"] == {"n_labelled_and_called_one_of_the_two": 3, "n_same": 2, "share_same": 0.667, "interval_95": [round(x, 3) for x in events.wilson(2, 3)]}
    assert "001-c0" not in r.stdout and "rec_invented" not in r.stdout


def test_label_report_known_answers():
    t = _tool()
    def rep(labels, calls, **counts):
        f = events.LabelFile("G30", labels, "closeout_attempts", "negative", {"n_plain_no_written_as_stand_in": 0, "plain_no_stand_in": None, **counts})
        return t.label_report(f, events.score(calls, labels, n_boot=10))
    r = rep({"a": "closeout", "b": "open"}, {"a": "closeout", "b": "open"})
    assert r["not_closeout"]["n_labelled"] == 0 and r["not_closeout"]["n_in_three_way_table"] == 2 and r["not_closeout"]["note"].startswith("No plain 'no'")
    assert r["label_file"] == {"kind": "closeout_attempts", "not_closeout_setting": "negative", "n_plain_no_written_as_stand_in": 0, "plain_no_stand_in": None}
    r = rep({"a": "closeout", "b": "not_closeout", "c": "open"}, {"a": "closeout", "b": "closeout"}, n_plain_no_written_as_stand_in=1, plain_no_stand_in="open")
    assert r["not_closeout"]["by_call"] == {"closeout": 1, "already_there": 0, "open": 0, "abstain": 0} and r["not_closeout"]["n_attempts_scored"] == 3
    assert "1 attempts are labelled not_closeout" in r["not_closeout"]["note"] and "written by the bridge as 'open'" in r["not_closeout"]["note"]


# --- review of 26 Dec 2026: attempts to break the not_closeout class ---

def test_which_no_it_was_never_moves_a_binary_number_and_old_numbers_are_recomputed_by_hand():
    import random
    rnd = random.Random(20261226); binary = ("n_attempts_scored", "n_labelled_not_seen", "n_labelled_without_a_call_counted_as_abstained", "n_calls_without_a_label_ignored", "n_evaluable",
                                            "n_abstained", "n_closeout_labels_evaluable", "n_closeout_labels_abstained", "n_closeout_calls", "values", "intervals_95", "interval_method", "lines", "lines_met", "passed")
    n_with_plain = 0
    for trial in range(60):
        n = rnd.randint(1, 40)
        labels = {f"a{i:02d}": rnd.choice(events.LABELS + (events.NOT_CLOSEOUT,) * 2) for i in range(n)}
        calls = {f"a{i:02d}": rnd.choice(events.CALLS + (events.ABSTAIN,)) for i in range(n + 2) if rnd.random() < 0.9}
        s = events.score(calls, labels, n_boot=40, seed=trial)
        for stand in ("open", "already_there"):                                  # a plain no scores exactly as either "no" would: also every interval, draw for draw
            t = events.score(calls, {k: stand if v == events.NOT_CLOSEOUT else v for k, v in labels.items()}, n_boot=40, seed=trial)
            for k in binary:
                assert s[k] == t[k], (trial, stand, k)
            assert t["n_labelled_not_closeout"] == 0 and t["n_attempts_in_three_way_table"] == t["n_attempts_scored"]
            for c in events.CALLS + (events.ABSTAIN,):                           # the stand-in's column holds exactly the plain no's more
                assert t["calls_by_label"][c][stand] == s["calls_by_label"][c][stand] + s["not_closeout_labels_by_call"][c]
                assert t["calls_by_label"][c]["closeout"] == s["calls_by_label"][c]["closeout"]
        # the same numbers counted without the module
        scored = [k for k, v in labels.items() if v != "not_seen"]; call = {k: calls.get(k, "abstain") for k in scored}
        ev = [k for k in scored if call[k] != "abstain"]; ab = [k for k in scored if call[k] == "abstain"]
        tp = sum(call[k] == "closeout" and labels[k] == "closeout" for k in ev); n_call = sum(call[k] == "closeout" for k in ev); n_true = sum(labels[k] == "closeout" for k in ev)
        v = s["values"]; r3 = lambda a, b: round(a / b, 3) if b else None
        assert (s["n_attempts_scored"], s["n_evaluable"], s["n_abstained"], s["n_closeout_calls"], s["n_closeout_labels_evaluable"]) == (len(scored), len(ev), len(ab), n_call, n_true)
        assert v["precision"] == r3(tp, n_call) and v["recall"] == r3(tp, n_true) and v["evaluable_share"] == r3(len(ev), len(scored))
        assert v["closeout_rate_evaluable"] == r3(n_true, len(ev)) and v["closeout_rate_abstained"] == r3(sum(labels[k] == "closeout" for k in ab), len(ab))
        n_plain = sum(labels[k] == events.NOT_CLOSEOUT for k in scored); n_with_plain += n_plain > 0
        assert s["n_labelled_not_closeout"] == n_plain == sum(s["not_closeout_labels_by_call"].values())
        assert sum(sum(r.values()) for r in s["calls_by_label"].values()) == len(scored) - n_plain == s["n_attempts_in_three_way_table"]
        two = [k for k in scored if labels[k] in ("already_there", "open") and call[k] in ("already_there", "open")]
        assert s["already_there_vs_open"]["n_labelled_and_called_one_of_the_two"] == len(two) and s["already_there_vs_open"]["n_same"] == sum(labels[k] == call[k] for k in two)
        assert not any(call[k] in ("already_there", "open") and labels[k] == events.NOT_CLOSEOUT for k in two)   # a plain no is never counted as agreeing or disagreeing
    assert n_with_plain >= 50


def test_loader_settings_differ_on_the_one_label_and_on_nothing_else(tmp_path):
    import random
    rnd = random.Random(5); p = tmp_path / "f.json"; n_ok = n_refused = n_plain_files = 0
    def read(setting):
        try:
            return "ok", events.load_labels(p, setting)
        except events.LabelRefused as e:
            return "refused", str(e)
    for _ in range(400):
        rows = [{"attempt": rnd.choice([str(i), str(i), str(i), "0", i]), "label": rnd.choices(list(events.LABELS) + ["unsure", None, "no"], [5, 5, 5, 2, .2, .2, .2])[0],
                 **({"game": rnd.choice(["G30", "G25"])} if rnd.random() < 0.1 else {})} for i in range(rnd.randint(0, 5))]
        d = {"game": rnd.choice(["G30"] * 9 + ["G25", "G37", None]), "confirmed_by_owner": rnd.choice([True] * 9 + [False, "yes"]), "attempts": rows}
        p.write_text(json.dumps(d)); a, b = read("refuse"), read("negative")
        assert a == b and read("refuse") == ("ok", events.load_labels(p)) if a[0] == "ok" else a == b      # no not_closeout in the file: one reading, one refusal text
        n_ok += a[0] == "ok"; n_refused += a[0] != "ok"
        if a[0] == "ok" and rows:                                               # turn one row into a plain no: "refuse" refuses, "negative" reads that row and changes no other
            i = rnd.randrange(len(rows)); d["attempts"][i]["label"] = "not_closeout"; p.write_text(json.dumps(d)); n_plain_files += 1
            assert read("refuse")[0] == "refused" and "malformed row" in read("refuse")[1]
            assert read("negative") == ("ok", ("G30", {**a[1][1], rows[i]["attempt"]: "not_closeout"}))
            assert events.read_label_file(p, "negative").labels == read("negative")[1][1]
    assert n_ok >= 20 and n_refused >= 100 and n_plain_files >= 20


def test_review_file_contradictions_and_mixed_files_are_caught(tmp_path, monkeypatch):
    c, out = _bridge(tmp_path, monkeypatch, _review_rows())
    good = json.loads((out / "closeout_review_G30.json").read_text()); p = tmp_path / "r.json"
    assert all(x["answer"]["closeout"] is (x["answer"]["label"] == "closeout") for x in good["rows"])     # the bridge writes the two fields in agreement
    for i, x in enumerate(good["rows"]):                                        # flipped on any row, attempt or not: the whole file is refused under both settings
        d = json.loads(json.dumps(good)); d["rows"][i]["answer"]["closeout"] = not x["answer"]["closeout"]; p.write_text(json.dumps(d))
        for setting in ("refuse", "negative"):
            with pytest.raises(events.LabelRefused, match="malformed row"):
                events.read_label_file(p, setting)
    for wrong in (1, 0, "true", None):                                          # not a yes/no at all
        d = json.loads(json.dumps(good)); d["rows"][0]["answer"]["closeout"] = wrong; p.write_text(json.dumps(d))
        with pytest.raises(events.LabelRefused):
            events.read_label_file(p, "negative")
    d = json.loads(json.dumps(good)); d["rows"][0]["label"] = "open"; d["rows"][0]["answer"]["label"] = "closeout"; p.write_text(json.dumps(d))
    assert events.read_label_file(p, "negative").labels[d["rows"][0]["attempt"]] == "closeout"            # only answer.label is the label of a review row
    d = json.loads(json.dumps(good)); d["kind"] = "closeout_attempts"; p.write_text(json.dumps(d))        # a review file that says it is an attempts file has no attempts
    with pytest.raises(events.LabelRefused, match="no attempts"):
        events.read_label_file(p, "negative")
    d = json.loads(json.dumps(good)); d["attempts"] = [{"attempt": "x", "label": "closeout"}]; p.write_text(json.dumps(d))
    assert "x" not in events.read_label_file(p, "negative").labels                                        # the kind decides which list is read; the other is not mixed in
    # an attempts file that holds plain no's AND stand-ins: both are counted, neither hides the other
    q = _label_file(tmp_path, "mixed.json", game="G31", n_plain_no_written_as_stand_in=1, plain_no_stand_in="open",
                    attempts=[{"attempt": "1", "label": "closeout"}, {"attempt": "2", "label": "open"}, {"attempt": "3", "label": "not_closeout"}, {"attempt": "4", "label": "already_there"}])
    with pytest.raises(events.LabelRefused):
        events.read_label_file(q)
    f = events.read_label_file(q, "negative")
    assert f.counts["n_attempts_by_label"] == {"closeout": 1, "already_there": 1, "open": 1, "not_seen": 0, "not_closeout": 1} and f.counts["n_plain_no_written_as_stand_in"] == 1
    (tmp_path / "cm.json").write_text(json.dumps({"game": "G31", "calls": {"1": "closeout", "2": "open", "3": "closeout", "4": "open"}}))
    r = _run("score", "--calls", tmp_path / "cm.json", "--labels", q, "--boot", 20)
    assert r.returncode == 0, r.stderr
    agg = json.loads(r.stdout)
    assert agg["values"]["precision"] == 0.5 and agg["values"]["recall"] == 1.0 and agg["not_closeout"]["by_call"]["closeout"] == 1 and agg["not_closeout"]["n_in_three_way_table"] == 3
    assert "1 attempts are labelled not_closeout" in agg["not_closeout"]["note"] and "written by the bridge as 'open'" in agg["not_closeout"]["note"]
    assert agg["label_coverage"]["in_label_file"] is False                       # a hand-written file says nothing about which attempts were answered
    (tmp_path / "bad_call.json").write_text(json.dumps({"game": "G31", "calls": {"1": "not_closeout"}}))  # a label, never a call
    r = _run("score", "--calls", tmp_path / "bad_call.json", "--labels", q)
    assert r.returncode != 0 and "unknown calls" in r.stderr and not r.stdout


def test_tool_carries_the_label_files_coverage_counts(tmp_path, monkeypatch):
    t = _tool()
    assert t.coverage_report({}) == {"in_label_file": False, "caution": t.COVERAGE_CAUTION} == t.coverage_report({"coverage": "all"}) == t.coverage_report([])
    r = t.coverage_report({"coverage": {"n_answers_by_suggestion_kind": {"suggested": 3, "contest": 1}, "n_unsure_left_out": 2, "note": "words", "n_attempts_by_suggestion_kind": {"suggested": "3"},
                                        "rows": ["001-c0"]}})
    assert r == {"in_label_file": True, "n_answers_by_suggestion_kind": {"suggested": 3, "contest": 1}, "n_unsure_left_out": 2, "caution": t.COVERAGE_CAUTION}   # counts only; the rest is dropped
    assert t.coverage_report({"coverage": {"n_unsure_left_out": True, "n_answers_by_suggestion_kind": {"suggested": -1}}})["in_label_file"] is False
    c, bdir = _bridge(tmp_path, monkeypatch, _review_rows(), not_closeout_as="open")
    (tmp_path / "c30.json").write_text(json.dumps({"game": "G30", "calls": {"001-c0": "closeout"}}))
    for name in ("closeout_review_G30.json", "closeout_attempts_G30.json"):
        own = json.loads((bdir / name).read_text())["coverage"]
        r = _run("score", "--calls", tmp_path / "c30.json", "--labels", bdir / name, "--boot", 20)
        assert r.returncode == 0, r.stderr
        cov = json.loads(r.stdout)["label_coverage"]
        assert cov["in_label_file"] is True and cov["n_answers_by_suggestion_kind"] == own["n_answers_by_suggestion_kind"] and sum(cov["n_answers_by_suggestion_kind"].values()) == 6
        assert cov["n_unsure_left_out"] == own["n_unsure_left_out"] == 1 and cov.get("n_attempts_by_suggestion_kind") == own.get("n_attempts_by_suggestion_kind")
        assert "selected" in cov["caution"] and "note" not in cov
