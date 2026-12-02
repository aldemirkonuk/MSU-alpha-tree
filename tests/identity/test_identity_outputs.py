"""Review round 2, batch B (RV-37 onward): metrics that count what failed, outputs the owner decided on (OD-10
candidate lists, lock states, review rows) and the solver paths that had no test.

Every test of a changed behaviour fails on the code before the batch (the old value is named in its docstring).
Units: metres, seconds, nats.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "identity"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import idlib  # noqa: E402
import metrics  # noqa: E402
from obsmodel import observe  # noqa: E402
from synth import DT, QUIET, make_truth, quiet_profile  # noqa: E402
from test_identity_rules import (CROSS, INDEP, JCFG, JERSEY, SIGMA, TOLD, assert_no_swaps, hand_scene, labels_of,  # noqa: E402
                                 official_takeover, reads, run_scene, wrong)

P = idlib.P
ST = idlib.ST
JC = ["team", "jersey"]


def fake_dets(rows, n_frames):
    """rows = [(frame, src)] -> the two fields the time metrics read, plus cut."""
    a = np.array(sorted(rows), dtype=np.int64).reshape(-1, 2)
    cut = np.zeros(n_frames, dtype=bool)
    cut[0] = True
    return SimpleNamespace(frame=a[:, 0], src=a[:, 1], n_frames=n_frames, cut=cut, n=len(a))


def states_of(d, r, p):
    """Lock states along the boxes of true player p, runs collapsed."""
    s = r.state[d.src == p]
    s = s[np.r_[True, s[1:] != s[:-1]]]
    return [idlib.STATES[i] for i in s]


def is_subsequence(want, got):
    it = iter(got)
    return all(any(x == w for x in it) for w in want)


# --------------------------------------------------------------------------------------
# Metrics (TR-05, TR-07, TR-02, TR-04)
# --------------------------------------------------------------------------------------
def test_reconfirm_time_counts_the_crossings_that_never_reconfirm():
    """TR-07 (RV-41): one of four player-crossings is re-confirmed after 1.0 s, three never. The old metric took the
    median over the survivors (1.0 s) and so improved as more crossings failed. Now every censored crossing counts as
    longer than the horizon: the median is beyond it (None) and the censored share is 0.75."""
    F = 2000
    rows = [(f, 0) for f in range(F)] + [(f, 1) for f in range(F)]
    d = fake_dets(rows, F)
    label = np.full(d.n, -1)
    label[(d.src == 0) & (d.frame >= 125) & (d.frame < 140)] = 0   # player 0: correct again 1.0 s after the crossing at frame 100
    m = metrics.reconfirm_times(d, label, [(100, 0, 1), (900, 0, 1)], DT, team=np.array([0, 0]))
    assert m["reconfirm_n"] == 4 and m["reconfirm_censored"] == 3 and abs(m["reconfirm_censored_share"] - 0.75) < 1e-9
    assert m["reconfirm_survivor_median_s"] == 1.0          # what the old metric printed
    assert m["reconfirm_median_s"] is None and m["reconfirm_p90_s"] is None   # beyond reconfirm_horizon_s
    assert abs(m["reconfirm_within_2s"] - 0.25) < 1e-9
    h = m["reconfirm_hist_teammate"]
    assert sum(h["bins"]) == 1 and h["censored"] == 3 and m["reconfirm_hist_opponent"]["censored"] == 0
    both = metrics.add_hists([m["reconfirm_hist"], {"bins": [4] + [0] * (len(h["bins"]) - 1), "censored": 0}])
    assert metrics.hist_quantile(both, 0.5) == P["time_hist_bin_s"]   # 5 of 8 cases inside the horizon: the median exists
    assert metrics.hist_quantile(both, 0.9) is None


def test_restore_after_cut_counts_players_never_restored():
    """TR-02 (R-ID-07): two players are in view after a cut at frame 50; one is labelled 2.0 s later, the other never
    before the next cut. Median over both = beyond the horizon; one case inside it."""
    F = 600
    d = fake_dets([(f, p) for f in range(F) for p in (0, 1)], F)
    d.cut[50] = True
    d.cut[400] = True
    label = np.full(d.n, -1)
    label[(d.src == 0) & (d.frame >= 100) & (d.frame < 400)] = 0
    m = metrics.restore_after_cut(d, label, DT)
    assert m["restore_n"] == 6                      # 2 players x 3 segments (start, two cuts)
    assert sum(m["restore_hist"]["bins"]) == 1 and m["restore_censored"] == 5 and m["restore_median_s"] is None


def test_calibration_bins_cover_every_emitted_label():
    """TR-05 / ATK-09 (RV-40): a LOCKED chain keeps its label down to p_unlock, so live labels are emitted below
    p_lock. The table started at 0.995 and those labels fell in no bin (2-7 % of live labels on the 0.1.1 rules)."""
    d = SimpleNamespace(src=np.array([0, 0, 0, 1]))
    label = np.array([0, 0, 1, -1])
    post = np.array([0.6, 0.93, 0.9999, 0.3])
    cal = metrics.calibration(d, label, post)
    assert sum(b["labels"] for b in cal) == 3 and sum(b["wrong"] for b in cal) == 1
    assert cal[1]["bin"][0] == P["p_unlock"] and cal[1]["labels"] == 1 and cal[2]["labels"] == 1
    assert P["calibration_edges"][0] == P["p_unlock"] and P["p_lock"] in P["calibration_edges"]


def test_reliability_verdict_is_acc8():
    """TR-05 (RV-40): ACC-8 was a sentence; calibration_slack was production-only and nothing computed a verdict."""
    big = {"boxes": 5000, "chains": 300, "predicted": 10.0}
    assert metrics.reliability_verdict([dict(big, bin=[0.9, 0.95], wrong=20)])["acc8_pass"] is True      # 2.0 x predicted
    v = metrics.reliability_verdict([dict(big, bin=[0.9, 0.95], wrong=21), dict(big, bin=[0.5, 0.8], wrong=0)])
    assert v["acc8_pass"] is False and v["acc8_failed_bins"] == [0.9] and v["acc8_bins_judged"] == 2
    small = {"boxes": 999, "chains": 300, "predicted": 0.0, "wrong": 50, "bin": [0.0, 0.5]}
    assert metrics.reliability_verdict([small])["acc8_pass"] is None                                      # too few boxes to judge


def test_duplicate_guard_hits_are_inv1_breaks():
    """TR-05 (RV-40): the duplicate guard sets both boxes to HOLD before the checker runs, so ID-INV-1 could not fail
    (359,697 guard hits next to inv1_duplicates 0 in the 0.1.1 results). A hit is a break now and is logged."""
    d, g, info, res = run_scene(make_truth(4), cues=JC)
    r = res["live"]
    assert metrics.invariant_breaks(d, r.label, g.cand, g.team, r, "live")["inv1_duplicates"] == 0
    r.stats["dup_guard"] = 3
    assert metrics.invariant_breaks(d, r.label, g.cand, g.team, r, "live")["inv1_duplicates"] == 3


def test_fallback_keeps_exclusivity_and_logs_the_guard():
    """TR-10 / TR-11 (4): with max_enum 1 every team problem runs in the enumeration fallback (each chain its own
    softmax). No label may appear twice in a frame, and a guard hit writes a row of kind invariant_break."""
    sched = {p: reads(0.5, 0.8, JERSEY[p]) for p in (0, 1, 2, 3, 4)}
    d, g, info, res = run_scene(make_truth(6), cues=JC, opts={"jersey_schedule": sched}, prm=dict(INDEP, max_enum=1))
    for mode in ("live", "offline"):
        r = res[mode]
        assert r.stats["enum_fallback_frames"] > 0
        for f in range(d.n_frames):
            lab = r.label[d.fstart[f]:d.fstart[f + 1]]
            lab = lab[lab >= 0]
            assert len(lab) == len(np.unique(lab))
        assert sum(1 for x in r.log if x.get("kind") == "invariant_break") == r.stats["dup_guard"]
    assert_no_swaps(d, g, res)


def test_inv4_and_inv5_checkers_see_a_break():
    """TR-05 (RV-40): ACC-7 names ID-INV-1..5 and only 1..3 had a checker. ID-INV-4: a chain with two labels offline, a
    live label change without an alarm row. ID-INV-5: a label on a chain that is not confidently a team."""
    tr = make_truth(8)
    sched = {0: reads(1.0, 1.3, "0")}
    d, g, info, res = run_scene(tr, cues=JC, opts={"jersey_schedule": sched, "refs": True})
    CL = idlib.class_evidence(d, set(JC), INDEP)
    for mode in ("live", "offline"):
        r = res[mode]
        inv = metrics.invariant_breaks(d, r.label, g.cand, g.team, r, mode, CL, INDEP)
        assert inv["inv4_chain_label_changes"] == 0 and inv["inv5_label_without_team"] == 0, (mode, inv)
        lab = r.label.copy()
        js = np.where((d.src == 0) & (lab == 0))[0]
        assert len(js) > 10
        lab[js[-3:]] = 1                                   # the chain changes its label with no alarm row
        ref = np.where(d.src < 0)[0][:2]
        lab[ref] = 2                                       # a label on an official's chain
        inv = metrics.invariant_breaks(d, lab, g.cand, g.team, r, mode, CL, INDEP)
        assert inv["inv4_chain_label_changes"] == 1 and inv["inv5_label_without_team"] == 2, (mode, inv)


def test_coverage_by_context_shows_where_labels_are_missing():
    """TR-04 (RV-39): headline coverage hid that players in contact carry almost no label. Three players: 0 and 7
    (opponents) 0.5 m apart 2 m from a rim and unlabelled; 1 alone at mid-court and labelled."""
    F = 10
    pos = np.full((F, 14, 2), np.nan)
    rim = P["rim_from_baseline_m"]
    pos[:, 0], pos[:, 7], pos[:, 1] = (rim + 2.0, 7.62), (rim + 2.0, 8.12), (14.0, 7.62)
    rows = [(f, p) for f in range(F) for p in (0, 1, 7)]
    a = np.array(rows)
    d = SimpleNamespace(src=a[:, 1], frame=a[:, 0])
    label = np.where(d.src == 1, 1, -1)
    team = np.array([0] * 7 + [1] * 7)
    c = metrics.coverage_by_context(d, label, pos, team)
    assert c["all"] == {"boxes": 30, "locked": 10, "probable": 0}
    assert c["near_0_1"] == {"boxes": 20, "locked": 0, "probable": 0} and c["near_3_up"]["locked"] == 10
    assert c["risk_zone"]["boxes"] == 20 and c["contact_any"]["boxes"] == 20 and c["contact_teammate"]["boxes"] == 0
    assert c["rim_0_2.5"]["boxes"] == 20 and c["rim_7_up"]["boxes"] == 10
    assert sum(v["boxes"] for k, v in c.items() if k.startswith("near_")) == 30


def test_context_risk_zone_is_the_one_of_the_movement_grammar():
    """TR-04: the zone parameters are copies of config/movement_grammar/bigs.yaml (id_swap_risk); they must stay equal."""
    import yaml
    bigs = yaml.safe_load((ROOT / "config" / "movement_grammar" / "bigs.yaml").read_text())
    items = bigs["items"] if isinstance(bigs, dict) and "items" in bigs else bigs
    if isinstance(items, dict):
        items = next(v for v in items.values() if isinstance(v, list) and any(isinstance(x, dict) and x.get("id") == "id_swap_risk" for x in v))
    risk = next(x for x in items if x.get("id") == "id_swap_risk")["params"]
    assert P["context_risk_dist_m"] == risk["stay_dist_m"]["value"] and P["context_risk_r_max_m"] == risk["r_max"]["value"]


def test_hold_structure_counts_the_boxes_no_cue_can_label():
    """TR-02 (RV-37): boxes inside amb segments are never labelled by rule; their share is the ceiling of coverage."""
    d, g, info, res = run_scene(make_truth(12, CROSS), cues=JC)
    h = metrics.hold_structure(d, res["offline"])
    amb = sum(len(c.dets) for c in res["offline"].chains if c.kind == "amb")
    assert h["amb_boxes"] > 0 and h["amb_boxes"] <= amb
    assert abs(h["amb_share"] + h["labelable_share"] + h["nocue_clean_boxes"] / np.sum(d.src >= 0) - 1.0) < 1e-9
    assert not np.any(res["offline"].label[np.concatenate([c.dets for c in res["offline"].chains if c.kind == "amb"])] >= 0)


# --------------------------------------------------------------------------------------
# OD-10 candidate lists (TR-09)
# --------------------------------------------------------------------------------------
def test_od10_candidates_after_crossing():
    """TR-09 (RV-42): OD-10 shows HOLD with a candidate list, and Result carried none (candidate_min_p was declared
    production-only). Two teammates cross with reads before the crossing only: inside the encounter and after it both
    are HOLD, and every list holds the true player; the closed lists are exactly the two who went in."""
    tr = make_truth(12, CROSS)
    sched = {0: reads(1.0, 1.3, "0"), 1: reads(1.0, 1.3, "9")}
    d, g, info, res = run_scene(tr, cues=JC, opts={"jersey_schedule": sched})
    assert_no_swaps(d, g, res)
    for mode in ("live", "offline"):
        r = res[mode]
        assert r.cand.shape == (d.n, g.n) and r.cand_open.shape == (d.n,)
        em = r.label >= 0
        assert np.all(r.cand[em].sum(1) == 1) and np.all(r.cand[np.where(em)[0], r.label[em]]) and not r.cand_open[em].any()
        for p in (0, 1):
            m = (d.src == p) & (d.frame >= int(7.0 / DT)) & (r.label < 0)
            assert m.sum() > 50, mode
            assert np.all(r.cand[m, p]), (mode, p)                      # the true player is on his list
        grp = np.isin(d.src, (0, 1)) & (r.cand_kind == idlib.CAND_KINDS.index("group")) & ~r.cand_open
        assert grp.sum() > 0 and np.all(r.cand[grp][:, [0, 1]]) and np.all(r.cand[grp].sum(1) == 2), mode
        cm = metrics.candidate_metrics(d, r)
        assert cm["candidate_recall"] == 1.0 and cm["cand_closed"] > 0
    post = (d.src == 0) & (d.frame >= int(7.0 / DT))
    assert np.all(res["live"].cand[post][:, [0, 1]]) and np.all(res["live"].cand[post].sum(1) == 2)


def test_od10_hidden_teammate_marks_the_list_open():
    """TR-09: when a lineup candidate of the team is not visible anywhere in the frame, he may be the one in a box of an
    encounter group, so its list is flagged open (the adaptive-leak condition). Same crossing, player 2 off screen."""
    tr = make_truth(12, CROSS, off={2: [(0.0, 13.0)]})   # in the lineup feed, never in view
    tr2 = make_truth(12, CROSS)
    sched = {0: reads(1.0, 1.3, "0"), 1: reads(1.0, 1.3, "9")}
    d, g, info = observe(tr, quiet_profile(), SIGMA, np.random.default_rng(3), dict(QUIET, jersey_schedule=sched))
    g.cand[:] = observe(tr2, quiet_profile(), SIGMA, np.random.default_rng(3), dict(QUIET))[1].cand   # the feed lists him
    res = idlib.run(d, g, {"tracklets": "pure", "cues": JC}, SIGMA, INDEP)
    for mode in ("live", "offline"):
        r = res[mode]
        grp = np.isin(d.src, (0, 1)) & (r.cand_kind == idlib.CAND_KINDS.index("group"))
        assert grp.sum() > 0 and np.all(r.cand_open[grp]), mode


def test_class_unknown_box_has_no_list():
    """TR-09: an official never enters a team problem; his boxes carry no list (class_unknown) and count as open."""
    d, g, info, res = run_scene(make_truth(4), cues=JC, opts={"refs": True})
    r = res["live"]
    off = d.src < 0
    assert off.sum() > 0 and not r.cand[off].any() and np.all(r.cand_open[off])
    assert np.all(r.cand_kind[off] == idlib.CAND_KINDS.index("class_unknown"))


# --------------------------------------------------------------------------------------
# Lock states (TR-10) and the solver paths that had no test
# --------------------------------------------------------------------------------------
def test_state_sequence_crossing():
    """TR-10 (RV-44): the code had no lock state, so 'every state and transition is reachable' could not be asserted.
    A crossing walks SM-1 (ENTER -> CONFIRMING), SM-2 (-> LOCKED), SM-4 (-> HELD inside the encounter), SM-5 (-> RECONFIRM
    as a group child) and SM-6 (-> LOCKED on the child's own reads)."""
    tr = make_truth(14, CROSS)
    sched = {0: reads(1.0, 1.3, "0") + reads(8.0, 8.3, "0"), 1: reads(1.0, 1.3, "9") + reads(9.0, 9.3, "9")}
    d, g, info, res = run_scene(tr, cues=JC, opts={"jersey_schedule": sched})
    live = res["live"]
    assert res["offline"].state is None and live.state.shape == (d.n,)
    for p in (0, 1):
        seq = states_of(d, live, p)
        assert is_subsequence(["ENTER", "CONFIRMING", "LOCKED", "HELD", "RECONFIRM", "LOCKED"], seq), seq
    lab = live.label >= 0
    assert np.all(live.state[lab] == ST["LOCKED"])                       # a label is only ever emitted in LOCKED
    assert np.all(live.state[d.src >= 0] >= 0)


def test_label_released_when_it_leaves_the_lineup():
    """TR-10: SM-9, release on substitution, was never executed by a rule test (counter releases 0). The feed drops a
    locked player at 5 s while he is still in view: the label is released (row release_substitution, state RELEASED) and
    is not emitted again; SM-10 does not apply (no new chain)."""
    sched = {4: reads(1.0, 1.3, "23")}
    d, g, info = observe(make_truth(9), quiet_profile(), SIGMA, np.random.default_rng(3), dict(QUIET, jersey_schedule=sched))
    k = int(5.0 / DT)
    g.cand[k:, 4] = False
    res = idlib.run(d, g, {"tracklets": "pure", "cues": JC}, SIGMA, INDEP)
    live = res["live"]
    assert np.all(labels_of(d, live, 4, 3.5, 4.9) == 4)
    assert not np.any(live.label[d.frame >= k] == 4) and not np.any(res["offline"].label[d.frame >= k] == 4)
    rel = [x for x in live.log if x["kind"] == "release_substitution"]
    assert len(rel) == 1 and rel[0]["from"] == 4 and rel[0]["frame"] == k and live.stats["releases"] == 1
    assert "RELEASED" in states_of(d, live, 4)
    for mode in ("live", "offline"):
        assert metrics.invariant_breaks(d, res[mode].label, g.cand)["inv3_outside_lineup"] == 0


def test_class_alarm_state_and_colour_hold():
    """TR-10: the class alarm (SM-7) and the per-box colour HOLD had no counter in a rule test. A locked track moves
    onto an official for 60 frames: the official's boxes are colour HOLDs until the alarm, the alarm fires once, the box of the alarm is
    in state ALARM and the chain goes back to CONFIRMING with a uniform prior (SM-8), never to RECONFIRM."""
    d, g = official_takeover(60, 155)
    res = idlib.run(d, g, JCFG, TOLD, INDEP)
    live = res["live"]
    assert live.stats["class_alarms"] == 1 and live.stats["colour_hold"] >= 10
    al = next(x for x in live.log if x["kind"] == "class_alarm")
    j = np.where(d.frame == al["frame"])[0]
    assert ST["ALARM"] in live.state[j]
    after = live.state[(d.frame > al["frame"]) & (d.frame < 150 + 60)]
    assert len(after) and np.all(after == ST["CONFIRMING"])
    assert_no_swaps(d, g, res)


def test_colour_misread_box_is_hold():
    """TR-10: one box of a locked player is read as the other team. That box is HOLD (colour_hold 1), the next box is
    held by the COLOUR LATCH, and the label is back after it; the lock state is not touched."""
    F = 200
    pts = {f: (8.0, 13.5) for f in range(F)}
    d, g = hand_scene(F, [(0, pts)], {0: [(20, 28, "0"), (60, 68, "0")]}, cls_override={(0, 150): 1})
    res = idlib.run(d, g, JCFG, TOLD, INDEP)
    live = res["live"]
    assert live.stats["colour_hold"] == 1 and live.stats["class_alarms"] == 0
    assert live.label[d.frame == 150][0] == idlib.HOLD and live.label[d.frame == 149][0] == 0
    assert live.label[d.frame == 151 + int(P["colour_latch_n"])][0] == 0
    assert live.state[d.frame == 150][0] == ST["LOCKED"]


def test_joint_posterior_adds_a_lock():
    """TR-10: with the joint posterior switched off (max_enum 1) every rule test still passed, although it is worth
    3-5 points of coverage. Four teammates are locked by two views each; the fifth has ONE view (4 nats, capped). Alone
    his softmax over five candidates is 0.93: HOLD. Jointly the four other labels are taken and he reaches p_lock.
    own_margin_nats and twin_jersey_nats are lowered to 3 nats here so that one view is own-cue support (the YAML
    values ask for more than one view; with team colour and jersey only every teammate pair counts as confusable)."""
    sched = {p: reads(0.5, 0.8, JERSEY[p]) for p in (0, 1, 2, 3)}
    sched[4] = [(1.0, 1.3, "23")]
    tr = make_truth(8)
    out = {}
    for max_enum in (P["max_enum"], 1):
        prm = dict(INDEP, own_margin_nats=3.0, twin_jersey_nats=3.0, max_enum=max_enum)
        d, g, info, res = run_scene(tr, cues=JC, opts={"jersey_schedule": sched}, prm=prm)
        assert_no_swaps(d, g, res)
        out[max_enum] = res
    assert np.all(labels_of(d, out[P["max_enum"]]["live"], 4, 4.0, 8.0) == 4)
    assert out[P["max_enum"]]["live"].stats["enum_fallback_frames"] == 0
    assert np.all(labels_of(d, out[1]["live"], 4, 0.0, 8.0) == idlib.HOLD)
    assert out[1]["live"].stats["enum_fallback_frames"] > 0


# --------------------------------------------------------------------------------------
# Review rows (ATK-09, TR-11, SOTA-08)
# --------------------------------------------------------------------------------------
def swapped_streams_scene():
    """Two teammates side by side; at 6 s the cue streams of the two boxes are exchanged (upstream tracker swap)."""
    paths = {0: [(0, 1.0, 2.0), (12, 1.0, 14.0)], 1: [(0, 2.2, 2.0), (12, 2.2, 14.0)]}
    sched = {p: reads(1.0, 1.3, n) + reads(8.0, 8.3, n) + [(10.0, 10.3, n)] for p, n in ((0, "0"), (1, "9"))}
    d, g, info = observe(make_truth(12, paths), quiet_profile(), SIGMA, np.random.default_rng(3), dict(QUIET, jersey_schedule=sched))
    k = int(6.0 / DT)
    a, b = np.where((d.src == 0) & (d.frame >= k))[0], np.where((d.src == 1) & (d.frame >= k))[0]
    common = np.intersect1d(d.frame[a], d.frame[b])
    ia, ib = a[np.isin(d.frame[a], common)], b[np.isin(d.frame[b], common)]
    d.src[ia], d.src[ib] = 1, 0
    for arr in (d.jersey, d.emb, d.height, d.gait, d.cls_obs):
        arr[ia], arr[ib] = arr[ib].copy(), arr[ia].copy()
    return d, g


def test_live_offline_difference_is_logged():
    """ATK-09 (RV-43): swap_catch rule 4 and outputs.switch_log promised a row for every chain whose offline label
    differs from its live label; the code wrote none (log kinds were alarm, class_alarm, release_substitution,
    offline_split). After a tracker swap the live label stays wrong until the alarm; offline says the other player.
    Every wrong live box must lie inside a live alarm row [split_frame, frame] or a live_vs_offline row."""
    d, g = swapped_streams_scene()
    res = idlib.run(d, g, {"tracklets": "pure", "cues": JC}, SIGMA, dict(INDEP, encounter_m=1.5))
    live, off = res["live"], res["offline"]
    assert wrong(d, live) > 0 and wrong(d, off) == 0
    rows = [x for x in off.log if x["kind"] == "live_vs_offline"]
    assert rows and all(x["live_label"] != x["offline_label"] and x["frame"] <= x["frame_last"] for x in rows)
    assert {(x["live_label"], x["offline_label"]) for x in rows if x["offline_label"] >= 0} <= {(0, 1), (1, 0)}
    assert len(rows) <= 8                                    # runs, not boxes
    lc = metrics.live_catch(d, live, off)
    assert lc["live_wrong_boxes"] == wrong(d, live) and lc["live_uncaught_wrong_boxes"] == 0
    off.log = [x for x in off.log if x["kind"] != "live_vs_offline"]
    live.log = []
    assert metrics.live_catch(d, live, off)["live_uncaught_wrong_boxes"] == wrong(d, live)   # the metric can fail


def test_window_alarm_row_says_where_the_evidence_restarts():
    """ATK-09: the window alarm restarts the chain's evidence at the window start, but its log row carried only the
    split frame of the last encounter (here the alarm frame itself: the two run side by side). The row now also
    carries restart_frame, the first box whose evidence still counts."""
    d, g = swapped_streams_scene()
    res = idlib.run(d, g, {"tracklets": "pure", "cues": JC}, SIGMA, dict(INDEP, encounter_m=1.5))
    al = [x for x in res["live"].log if x["kind"] == "window_alarm"]
    assert al
    aw = idlib.frames(P["alarm_window_s"], DT)
    for x in al:
        assert x["frame"] - aw < x["restart_frame"] <= x["frame"] and x["split_frame"] <= x["frame"]


def test_review_hold_rows_for_chains_and_labels():
    """SOTA-08 / TR-11 (11) (RV-46): the review trigger 'an on-court player on HOLD for review_hold_s' could not be
    evaluated (the system does not know where an unlabelled player is) and never fired. Two teammates cross and are
    never read again: each child chain holds for more than review_chain_s (a row per chain), and both lineup labels
    stay off every box for more than review_hold_s while unlabelled chains of their team are in view (a row per label)."""
    tr = make_truth(20, {p: v + [(20, v[-1][1], v[-1][2])] for p, v in CROSS.items()})
    sched = {0: reads(1.0, 1.3, "0"), 1: reads(1.0, 1.3, "9")}
    d, g, info, res = run_scene(tr, cues=JC, opts={"jersey_schedule": sched})
    rows = [x for x in res["offline"].log if x["kind"] == "review_hold"]
    by_label = {x["label"]: x for x in rows if "label" in x}
    assert {0, 1} <= set(by_label)
    assert all(x["hold_s"] >= P["review_hold_s"] for x in by_label.values())
    chain_rows = [x for x in rows if "chain" in x]
    assert chain_rows and all(x["hold_s"] >= P["review_chain_s"] for x in chain_rows)
    held = {int(c) for c in np.unique(res["offline"].det_chain[np.isin(d.src, (0, 1)) & (d.frame >= int(8.0 / DT))])}
    assert held <= {x["chain"] for x in chain_rows}
    assert not [x for x in res["live"].log if x["kind"] == "review_hold"]          # the rows need the whole game
    kinds = metrics.log_kinds(res["offline"].log)
    assert kinds["review_hold:chain"] == len(chain_rows) and kinds["review_hold:label"] == len(by_label)


def test_no_review_row_for_a_player_who_is_labelled():
    """The label trigger must not fire for a player who carries his label: player 0 is read and stays alone."""
    sched = {0: reads(1.0, 1.3, "0")}
    d, g, info, res = run_scene(make_truth(16), cues=JC, opts={"jersey_schedule": sched})
    assert np.all(labels_of(d, res["offline"], 0, 0.5, 16) == 0)
    assert not [x for x in res["offline"].log if x["kind"] == "review_hold" and x.get("label") == 0]
    assert [x for x in res["offline"].log if x["kind"] == "review_hold" and x.get("label") == 1]


def test_literals_of_the_rules_are_parameters():
    """TR-11 (3), (10): the offline messages used leak_eps without saying so and the gate grew by a literal 0.5 per gap
    frame. Both are parameters of the pack now and the code reads them."""
    import inspect
    assert 'prm["message_leak"]' in inspect.getsource(idlib.directional_mixtures)
    assert 'prm["leak_eps"]' not in inspect.getsource(idlib.directional_mixtures)
    src = inspect.getsource(idlib.build_tracklets)
    assert src.count('prm["sigma_gap_growth"]') == 2 and "0.5 * (gap" not in src
    assert P["message_leak"] == P["leak_eps"] == 0.1 and P["sigma_gap_growth"] == 0.5     # values unchanged: no label moved


# --------------------------------------------------------------------------------------
# The remaining transitions, walked by state (TR-10: every SM id is named in a test that walks it)
# --------------------------------------------------------------------------------------
def test_states_across_a_gap_sm3():
    """SM-3: a locked, isolated player loses his box for 4 frames. The continuation is a new chain with the old one as
    its only parent: state RECONFIRM (never LOCKED on geometry alone) until its own reads lock it again (SM-6)."""
    F = 260
    pts = {f: (8.0, 13.5) for f in range(F) if not 100 <= f < 104}
    d, g = hand_scene(F, [(0, pts)], {0: [(20, 28, "0"), (60, 68, "0"), (140, 148, "0"), (180, 188, "0")]})
    res = idlib.run(d, g, JCFG, TOLD, INDEP)
    live = res["live"]
    assert_no_swaps(d, g, res)
    assert live.state[d.frame == 99][0] == ST["LOCKED"]
    assert np.all(live.state[(d.frame >= 104) & (d.frame < 140)] == ST["RECONFIRM"])
    assert np.all(live.label[(d.frame >= 104) & (d.frame < 140)] == idlib.HOLD)
    assert live.state[d.frame == 250][0] == ST["LOCKED"] and live.label[d.frame == 250][0] == 0


def test_states_across_a_camera_cut_sm9_sm10():
    """SM-9 and SM-10: a camera cut ends every chain (RELEASED: the identity is free, no box carries the state) and the
    player seen again starts a new chain without parents: ENTER, CONFIRMING, and LOCKED only on new reads."""
    F = 300
    pts = {f: (8.0, 13.5) for f in range(F)}
    d, g = hand_scene(F, [(0, pts)], {0: [(20, 28, "0"), (60, 68, "0"), (190, 198, "0"), (230, 238, "0")]})
    d.cut[150] = True
    res = idlib.run(d, g, JCFG, TOLD, INDEP)
    live = res["live"]
    assert_no_swaps(d, g, res)
    assert states_of(d, live, 0) == ["ENTER", "CONFIRMING", "LOCKED", "ENTER", "CONFIRMING", "LOCKED"]
    assert live.state[d.frame == 149][0] == ST["LOCKED"] and live.state[d.frame == 150][0] == ST["ENTER"]
    second = live.chains[live.det_chain[d.frame == 150][0]]
    assert second.parents == [] and np.all(live.label[(d.frame >= 150) & (d.frame < 190)] == idlib.HOLD)


def test_locked_chain_is_demoted_by_a_lineup_conflict_sm11():
    """SM-11: bench player 5 (number 35, not in the lineup feed) is on the floor and his first two views are misread as
    0, so the chain is locked as player 0. Three clean views of 35 follow. As soon as the roster teammate outside the
    lineup beats the locked label by lineup_conflict_nats on the chain's own cues, the lock is demoted (state ALARM,
    row lineup_conflict naming player 5) and the label is not emitted again. The WINDOW ALARM is switched off here so
    that the lineup conflict is the rule that fires."""
    F = 320
    pts = {f: (8.0, 13.5) for f in range(F)}
    rd = {5: [(20, 28, "0"), (60, 68, "0"), (120, 128, "35"), (160, 168, "35"), (200, 208, "35")]}
    d, g = hand_scene(F, [(5, pts)], rd)
    res = idlib.run(d, g, JCFG, TOLD, dict(INDEP, alarm_window_nats=50.0))
    live = res["live"]
    rows = [x for x in live.log if x["kind"] == "lineup_conflict"]
    assert rows and rows[0]["better"] == 5 and rows[0].get("from") == 0
    f0 = rows[0]["frame"]
    assert live.state[d.frame == f0][0] == ST["ALARM"] and live.state[d.frame == f0 - 1][0] == ST["LOCKED"]
    assert not np.any(live.label[d.frame >= f0] >= 0)
    assert not np.any(res["offline"].label >= 0)            # offline the whole chain is in conflict: no label at all
