import importlib.util
import json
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
