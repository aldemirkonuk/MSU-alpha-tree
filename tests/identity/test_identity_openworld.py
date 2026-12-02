"""Review round 2, evidence-model and open-world batch (RV-27 to RV-34) of config/identity_pack.yaml.

The lineup feed can be wrong, a colour read can be wrong for a second, a person in team kit can stand at the edge of the
court, a jersey misread can repeat, and a cut can be missed. Every scene here gave a wrong locked label with the rules
before this batch (checked against the code of the purity batch); the zero-swap rule is checked in every test.
All scenes run with the YAML values (prm = idlib.P) unless a test says otherwise.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "identity"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import idlib  # noqa: E402
from obsmodel import observe  # noqa: E402
from synth import DT, QUIET, make_truth, quiet_profile  # noqa: E402
from test_identity_rules import ALL, CROSS, INDEP, JERSEY, SIGMA, TOLD, Y0, assert_no_swaps, hand_scene, reads, wrong  # noqa: E402

P = idlib.P
FULL = {"tracklets": "pure", "cues": ALL}


# --------------------------------------------------------------------------------------
# Lineup: a play-by-play row that is missing, late or wrong (TR-01, ATK-01; RV-27)
# --------------------------------------------------------------------------------------
def sub_scene(seed, row, twins=None, read_incoming=True):
    """Player 4 goes to the bench at a dead ball at 6 s and bench player 5 takes his place (the scene of
    test_substitution_window). row: what the play-by-play says - 'exact', 'missing' (the feed keeps player 4 for good),
    'late' (logged 12 s late, outside sub_window_s) or 'wrong' (the row names bench player 6)."""
    tr = make_truth(20, {5: [(0, 19.7, 11.8), (20, 19.7, 11.8)]}, off={4: [(6.0, 21.0)], 5: [(0.0, 6.0)]}, gaps=[6.0])
    sched = {p: reads(1.0, 1.3, JERSEY[p]) for p in JERSEY}
    if read_incoming:
        sched[5] = reads(8.0, 8.3, "35")
    d, g, info = observe(tr, quiet_profile(), SIGMA, np.random.default_rng(seed), dict(QUIET, jersey_schedule=sched, twins=twins))
    k, w = int(6.0 / DT), idlib.frames(P["sub_window_s"], DT)
    g.cand[:, [4, 5, 6]] = False
    if row == "exact":
        g.cand[:k + w, 4], g.cand[max(0, k - w):, 5] = True, True
    elif row == "missing":
        g.cand[:, 4] = True
    elif row == "late":
        k2 = int(18.0 / DT)
        g.cand[:k2 + w, 4], g.cand[k2 - w:, 5] = True, True
    elif row == "wrong":
        g.cand[:k + w, 4], g.cand[max(0, k - w):, 6] = True, True
    return d, g


@pytest.mark.parametrize("row", ["missing", "late", "wrong"])
def test_wrong_lineup_row_never_labels_the_incoming_player_as_a_candidate(row):
    """The incoming player is on the floor but not in the candidate set. Before this batch the lineup was a closed world:
    he got the label of one of the five listed players (6 to 8 of 20 seeds, live and offline, trace lens). Now his own
    cues are compared with every roster teammate (OWN-CUE SUPPORT over the roster), so he is HOLD while the feed is
    wrong, and a lineup_conflict row names him. Seeds 9, 13, 16 and 23 gave 97 to 310 wrong boxes with the rules of the
    purity batch (rows missing and wrong)."""
    conflicts = 0
    for seed in (9, 13, 16, 23, 0, 1):
        d, g = sub_scene(seed, row)
        res = idlib.run(d, g, FULL, SIGMA, P)
        assert_no_swaps(d, g, res)
        # a late row opens its substitution window sub_window_s before the logged time (10 s here)
        late_ok = d.frame >= int(18.0 / DT) - idlib.frames(P["sub_window_s"], DT) if row == "late" else np.zeros(d.n, dtype=bool)
        for mode in ("live", "offline"):
            lab = res[mode].label[(d.src == 5) & ~late_ok]
            assert np.all(lab == idlib.HOLD), (row, seed, mode)
        conflicts += any(x["kind"] == "lineup_conflict" and x["better"] == 5 for x in res["offline"].log + res["live"].log)
    assert conflicts >= 5, "the wrong row must be reported (switch log kind lineup_conflict)"


def test_exact_lineup_row_still_labels_the_incoming_player_and_reports_no_conflict():
    lab = []
    for seed in range(4):
        d, g = sub_scene(seed, "exact")
        res = idlib.run(d, g, FULL, SIGMA, P)
        assert_no_swaps(d, g, res)
        assert not any(x["kind"] == "lineup_conflict" for x in res["offline"].log + res["live"].log)
        lab.append(np.mean(res["offline"].label[(d.src == 5) & (d.frame >= int(8.0 / DT))] == 5))
    assert np.mean(lab) > 0.5


def test_lookalike_substitute_without_a_row_is_not_labelled_as_the_player_he_replaced():
    """The incoming player is the look-alike of the player he replaces (a like-for-like substitution) and the row is
    missing. The twin rule used to look at the candidates only, and the incoming player is not one: he was labelled as
    the outgoing player on appearance. The rule now covers every confusable teammate on the roster."""
    for seed in range(8):
        d, g = sub_scene(seed, "missing", twins=[(4, 5)], read_incoming=False)
        res = idlib.run(d, g, FULL, SIGMA, P)
        assert_no_swaps(d, g, res)
        assert np.all(res["offline"].label[d.src == 5] == idlib.HOLD) and np.all(res["live"].label[d.src == 5] == idlib.HOLD)


def test_not_in_the_lineup_label_is_always_in_the_joint_problem():
    """Five chains and five candidates: the chain of a bench player (jersey read twice) used to be forced onto a
    candidate in the joint posterior. With the always-present dummy its mass goes to 'not in the lineup'."""
    d, g = sub_scene(1, "missing")
    res = idlib.run(d, g, {"tracklets": "pure", "cues": ["team", "jersey"]}, SIGMA, INDEP)
    assert_no_swaps(d, g, res)
    off = res["offline"]
    m = (d.src == 5) & (d.frame >= int(12.0 / DT))
    assert np.all(off.label[m] == idlib.HOLD) and np.max(off.post[m]) < 0.5  # no candidate is even likely


# --------------------------------------------------------------------------------------
# Team colour in runs, people who are not on the roster (SOTA-02, ATK-08; RV-29, RV-30)
# --------------------------------------------------------------------------------------
def test_team_colour_run_never_labels_an_opponent():
    """Player 0 (number 0) is in view for 4 s and his box reads as the other team's colour all that time (a chain inside
    a colour error); his number is read twice, and an opponent who is out of the picture wears 0 too. The class decision
    is colour only, so the chain entered the opponents' problem and was labelled as that opponent (R-ID-08: cross-team
    swaps). KIT FIT: his own cues fit his own team's players better than any opponent, so the chain is HOLD. Reads are
    independent here (INDEP) so that the jersey alone would lock."""
    js = ["0", "9", "7", "11", "23", "35", "6", "0", "5", "12", "13", "21", "33", "44"]
    off = {p: [(0.0, 9.0)] for p in (7, 8, 9, 10, 11)}
    off[0] = [(4.0, 9.0)]
    tr = make_truth(8, {0: [(0, 8, Y0), (8, 8, Y0)]}, off=off, jerseys=js)
    held = 0
    for seed in range(6):
        d, g, info = observe(tr, quiet_profile(), SIGMA, np.random.default_rng(seed),
                             dict(QUIET, class_schedule={0: [(0.0, 4.0, 1)]}, jersey_schedule={0: reads(0.5, 0.8, "0")}))
        g.cand[:, 7:12] = True  # the opponents are in the lineup, out of the picture
        res = idlib.run(d, g, FULL, SIGMA, INDEP)
        assert_no_swaps(d, g, res)
        for mode in ("live", "offline"):
            assert np.all(res[mode].label[d.src == 0] == idlib.HOLD), (seed, mode)
        held += res["offline"].stats.get("kit_fit_hold", 0)
    assert held > 0


def test_official_read_as_a_team_is_never_labelled():
    """An official whose colour is read as team 0 on every box (persistent colour confusion; attack lens b4_sixth).
    Nothing on the roster fits him: KIT FIT (absolute, app_fit_min). The BOUNDARY rule is switched off here because the
    simulated officials walk along the sidelines and would be held by it alone."""
    tr = make_truth(12, off={p: [(0.0, 13.0)] for p in (3, 4)})
    prm = dict(P, boundary_band_m=0.0)
    for seed in range(6):
        d, g, info = observe(tr, quiet_profile(), SIGMA, np.random.default_rng(seed),
                             dict(QUIET, refs=True, class_schedule={14: [(0.0, 12.0, 0)], 15: [(0.0, 12.0, 0)], 16: [(0.0, 12.0, 0)]}))
        g.cand[:, [3, 4]] = True
        res = idlib.run(d, g, FULL, SIGMA, prm)
        for mode in ("live", "offline"):
            assert not np.any(res[mode].label[d.src < 0] >= 0), (seed, mode)


def bystander_scene(seed):
    """A same-kit non-player per team stands just inside the far sideline; two players of each team are out of the
    picture, so labels are free."""
    prof = quiet_profile(bystanders_per_team=1, bystander_per_min=40.0, bystander_len_s=[30.0, 30.0])
    tr = make_truth(16, off={p: [(0.0, 17.0)] for p in (3, 4, 10, 11)})
    d, g, info = observe(tr, prof, SIGMA, np.random.default_rng(seed), dict(QUIET))
    g.cand[:, [3, 4, 10, 11]] = True
    return d, g, info


def test_same_kit_person_at_the_sideline_is_never_labelled():
    """ATK-08: a person in team kit who is not on the roster (substitute at the table, bench player) fits the kit and,
    by chance, one template better than the others; appearance cannot rule him out. BOUNDARY: a chain that stays within
    boundary_band_m of a boundary line is labelled only on own jersey evidence, and he shows no number."""
    seen = 0
    for seed in range(8):
        d, g, info = bystander_scene(seed)
        assert info["n_bystanders"] == 2
        seen += int(np.sum(d.src < 0))
        res = idlib.run(d, g, FULL, SIGMA, P)
        for mode in ("live", "offline"):
            assert not np.any(res[mode].label[d.src < 0] >= 0), (seed, mode)
        assert not np.any(res["offline"].probable[d.src < 0] >= 0)
    assert seen > 1000


def test_boundary_rule_lets_a_player_at_the_sideline_through_on_a_jersey_read():
    """A roster player who stands 0.5 m inside the sideline: HOLD on appearance alone, labelled once his number is read."""
    tr = make_truth(8, {0: [(0, 8, 14.7), (8, 8, 14.7)]})
    d, g, info = observe(tr, quiet_profile(), SIGMA, np.random.default_rng(3), dict(QUIET))
    res = idlib.run(d, g, FULL, SIGMA, P)
    assert np.all(res["offline"].label[d.src == 0] == idlib.HOLD) and np.all(res["live"].label[d.src == 0] == idlib.HOLD)
    assert np.mean(res["offline"].label[d.src == 1] == 1) > 0.5  # a player in the middle of the floor is not affected
    d, g, info = observe(tr, quiet_profile(), SIGMA, np.random.default_rng(3), dict(QUIET, jersey_schedule={0: [(2.0, 2.3, "0")]}))
    res = idlib.run(d, g, FULL, SIGMA, P)
    assert_no_swaps(d, g, res)
    assert np.mean(res["offline"].label[d.src == 0] == 0) > 0.5
    assert np.all(res["live"].label[(d.src == 0) & (d.frame < int(2.0 / DT))] == idlib.HOLD)
    assert np.mean(res["live"].label[(d.src == 0) & (d.frame > int(3.0 / DT))] == 0) > 0.8


# --------------------------------------------------------------------------------------
# Jersey reads: views, repeated reads, truncation (ATK-05, SOTA-01, SOTA-03; RV-28)
# --------------------------------------------------------------------------------------
def jersey_contrast(read_frames, num, js=None, other=None, prm=None):
    """Own jersey evidence of player 0 for his label minus `other` (default: the best other teammate) on a hand scene."""
    F = max(b for a, b in read_frames) + 20
    d, g = hand_scene(F, [(0, {f: (8.0, 7.0) for f in range(F)})], {0: [(a, b, num) for a, b in read_frames]})
    if js is not None:
        g.jersey = list(js)
    trks, det_trk, groups = idlib.build_tracklets(d, TOLD, "pure", prm, ("team",))
    chains = idlib.link_chains(trks, det_trk, d, TOLD, "pure", prm, groups)
    J = idlib.jersey_evidence(d, g, chains, {"jersey"}, prm).sum(0)
    return float(J[0] - (J[other] if other is not None else np.max(J[1:7])))


def test_reads_closer_than_the_view_gap_are_one_view():
    one = jersey_contrast([(10, 18)], "0")
    assert one == pytest.approx(P["sighting_cap_nats"])
    assert jersey_contrast([(10, 18), (30, 38)], "0") == pytest.approx(one)  # 0.48 s apart: the same view (0.2.0: two sightings, 8 nats)
    assert jersey_contrast([(10, 18), (30, 38)], "0", prm=dict(P, sighting_gap_s=0.2)) > one


def test_repeated_read_adds_at_most_repeat_nats():
    """A read that an earlier view of the chain already carried is not independent: each repeat adds
    ln(1 / p_repeat_misread) = 0.69 nats, so five agreeing views give 6.8 nats where 0.2.0 counted 20."""
    rep = -np.log(P["p_repeat_misread"])
    views = [(10 + 40 * i, 18 + 40 * i) for i in range(5)]
    assert jersey_contrast(views[:2], "0") == pytest.approx(P["sighting_cap_nats"] + rep)
    assert jersey_contrast(views, "0") == pytest.approx(P["sighting_cap_nats"] + 4 * rep)
    assert P["sighting_cap_nats"] + rep < np.log(P["p_lock"] / (1 - P["p_lock"]))  # two agreeing views alone never lock


def test_truncation_term_and_read_groups():
    js = ["3", "23", "35", "11", "1", "8", "0"]
    full, part = idlib.jersey_ll_table(js, 0.1, 0.5, 0.05, 0.1)
    i3, i23 = idlib.NUM_INDEX["3"], idlib.NUM_INDEX["23"]
    assert full[i23, 1] == pytest.approx(np.log(0.8))            # P(n | n) = 1 - e_ocr - e_trunc for a two-digit number
    assert full[i3, 1] == pytest.approx(np.log(0.05))            # 23 read as a full '3': e_trunc / 2 digits
    assert full[i3, 0] == pytest.approx(np.log(0.9))             # a one-digit number has no truncation
    assert full[idlib.NUM_INDEX["1"], 3] == pytest.approx(np.log(0.1))  # 11 has one distinct digit
    assert np.allclose(np.exp(full).sum(0), 1.0)
    assert full[i3, 0] - full[i3, 1] < 3.0                       # was 7.5 nats against the truth (capped at 4)
    assert idlib.read_group(i3, js) == [0, 1, 2, 5]              # the wearer, 23 and 35 (truncation), 8 (shape pair)
    assert idlib.read_group(idlib.PARTIAL0 + 1, js) == [3, 4]


def test_repeated_read_adds_nothing_inside_its_read_group():
    """Number 3 and number 23 on one team: full reads '3' cannot be told from a truncated 23 however often they repeat.
    Evidence between two such numbers needs two different reads."""
    js = ["3", "23", "9", "11", "45", "35", "6"] + ["8", "5", "10", "12", "21", "33", "44"]
    views = [(10 + 40 * i, 18 + 40 * i) for i in range(5)]
    first = jersey_contrast(views[:1], "3", js=js, other=1)
    assert 0 < first < 3.0
    assert jersey_contrast(views, "3", js=js, other=1) == pytest.approx(first)
    assert jersey_contrast(views, "3", js=js, other=4) == pytest.approx(P["sighting_cap_nats"] + 4 * -np.log(P["p_repeat_misread"]))


def test_persistent_misread_of_a_twin_number_never_locks():
    """ATK-05: a look-alike pair; the only cue that separates them is the jersey, and the number of one is misread as
    the other's in three views 1.5 s apart (23 read as 11). 0.2.0 counted 12 nats and locked the wrong twin (8 of 10
    seeds live). A repeat now adds 0.69 nats, below twin_jersey_nats."""
    tr = make_truth(12, {4: [(0, 5.0, 13.2), (12, 5.0, 13.2)]}, off={3: [(0.0, 13.0)]})
    for seed in range(6):
        d, g, info = observe(tr, quiet_profile(), SIGMA, np.random.default_rng(seed),
                             dict(QUIET, jersey_schedule={4: reads(2.0, 2.3, "11", n=3)}, twins=[(3, 4)]))
        g.cand[:, 3] = True  # the real 11 is in the lineup, out of the picture
        res = idlib.run(d, g, FULL, SIGMA, P)
        assert_no_swaps(d, g, res)


# --------------------------------------------------------------------------------------
# Window alarm, window check, HELD (ATK-07, statistics lens 3.6; RV-31, RV-33)
# --------------------------------------------------------------------------------------
def replay_scene(seed):
    """Two teammates cross at 4.5 s and are re-confirmed by jersey. From 9.0 s the feed shows 2.4 s of the frames from
    0.5 s on (a replay from the same angle) and the cut is NOT flagged: the tracks continue onto whoever stands there."""
    paths = {p: v[:-1] + [(20, v[-1][1], v[-1][2])] for p, v in CROSS.items()}
    tr = make_truth(16, paths)
    a, b, s0 = int(9.0 / DT), int(11.4 / DT), int(0.5 / DT)
    tr.pos[a:b] = tr.pos[s0:s0 + (b - a)].copy()
    sched = {p: reads(1.0, 1.3, JERSEY[p]) for p in (2, 3, 4, 7, 8, 9, 10, 11)}
    sched.update({0: reads(6.6, 6.9, "0") + reads(13.5, 13.8, "0"), 1: reads(6.6, 6.9, "9") + reads(13.5, 13.8, "9")})
    return observe(tr, quiet_profile(), SIGMA, np.random.default_rng(seed), dict(QUIET, jersey_schedule=sched))


def test_unflagged_replay_raises_the_window_alarm_and_is_unlabelled_offline():
    """ATK-07: a missed cut to a same-angle replay. Live, the whole-chain posterior of a lock that was right for seconds
    needed seconds of contrary evidence and raised no alarm; the WINDOW ALARM compares the last alarm_window_s only.
    Offline the WINDOW CHECK leaves every window that contradicts the label unlabelled (0.2.0: wrong boxes in 5 of 10
    seeds). Live, the boxes before the alarm cannot be known."""
    alarms = 0
    for seed in range(6):
        d, g, info = replay_scene(seed)
        res = idlib.run(d, g, FULL, SIGMA, INDEP)
        assert wrong(d, res["offline"]) == 0, seed
        alarms += any(x["kind"] == "window_alarm" for x in res["live"].log)
        assert wrong(d, res["live"]) <= 2 * idlib.frames(P["alarm_window_s"], DT)
    assert alarms >= 5


def test_held_label_is_not_taken_while_its_holder_is_missing_for_a_moment():
    """Statistics lens 3.6: exclusivity binds only among the boxes of a frame. Player 2 (number 7) is locked; teammate 4
    then carries two wrong reads of 7 (5.0 and 6.5 s). While both are in the frame he stays HOLD. When the box of the real 7 is missing for
    one frame, or flagged no-cue for 1 s, the label was free and he took it (97 frames live). HELD: a label is reserved
    for the children of its last holder for link_window_s."""
    tr = make_truth(10, {4: [(0, 8, 13.2), (10, 8, 13.2)]})
    sched = {2: reads(1.0, 1.3, "7", n=3) + reads(8.0, 8.3, "7", n=1), 4: reads(5.0, 5.3, "7")}
    d, g, info = observe(tr, quiet_profile(), SIGMA, np.random.default_rng(3), dict(QUIET, jersey_schedule=sched))
    cfg = {"tracklets": "pure", "cues": ["team", "jersey"]}
    assert np.all(idlib.run(d, g, cfg, SIGMA, INDEP)["live"].label[(d.src == 2) & (d.frame >= 150) & (d.frame < 175)] == 2)
    keep = ~((d.src == 2) & (d.frame == 175))
    d2 = idlib.Dets(d.dt, d.n_frames, d.frame[keep], d.xy[keep], d.src[keep], d.nocue[keep], d.cls_obs[keep], d.jersey[keep],
                    d.emb[keep], d.height[keep], d.gait[keep], d.cut, d.fov)
    nc = d.nocue.copy()
    nc[(d.src == 2) & (d.frame >= 175) & (d.frame < 200)] = True
    d3 = idlib.Dets(d.dt, d.n_frames, d.frame, d.xy, d.src, nc, d.cls_obs, d.jersey, d.emb, d.height, d.gait, d.cut, d.fov)
    for dd in (d, d2, d3):
        res = idlib.run(dd, g, cfg, SIGMA, INDEP)
        assert wrong(dd, res["live"]) == 0 and wrong(dd, res["offline"]) == 0
    assert idlib.run(d2, g, cfg, SIGMA, INDEP)["live"].stats["held_block"] >= 1


# --------------------------------------------------------------------------------------
# sigma_p is estimated, not set (TR-08; RV-34)
# --------------------------------------------------------------------------------------
def spread_scene(duration=40.0):
    """Ten players standing more than isolation_m apart (isolated boxes are what the estimate uses)."""
    spots = [(3.0 + 5.5 * k, y) for y in (4.0, 11.0) for k in range(5)]
    on = [0, 1, 2, 3, 4, 7, 8, 9, 10, 11]
    return make_truth(duration, {p: [(0, *spots[i]), (duration, *spots[i])] for i, p in enumerate(on)})


@pytest.mark.parametrize("sigma", [0.15, 0.30])
def test_sigma_estimate_within_20_percent(sigma):
    """SIGMA ESTIMATE: the position noise is read off the second differences of isolated boxes. The assigner used to be
    handed the simulator's own value; coverage follows the value it is told (true 0.30 m told 0.15 m: 0.482 -> 0.148)."""
    tr = spread_scene()
    for seed in (0, 1, 2):
        d, g, info = observe(tr, quiet_profile(), sigma, np.random.default_rng(seed), dict(QUIET))
        est = idlib.estimate_sigma_p(d)
        assert abs(est / sigma - 1) < 0.2, (seed, est)


def test_run_estimates_sigma_when_none_is_given():
    tr = make_truth(12, CROSS)
    sched = {0: reads(1.0, 1.3, "0") + reads(8.0, 8.3, "0"), 1: reads(1.0, 1.3, "9") + reads(8.0, 8.3, "9")}
    d, g, info = observe(tr, quiet_profile(), 0.15, np.random.default_rng(3), dict(QUIET, jersey_schedule=sched))
    res = idlib.run(d, g, FULL, None, P)
    assert_no_swaps(d, g, res)
    assert np.mean(res["offline"].label[d.src == 0] == 0) > 0.3


def test_wrong_sigma_never_swaps():
    """Told half or twice the true noise the assigner loses coverage, never a label (trace lens: 0 swaps in every cell)."""
    tr = make_truth(12, CROSS)
    sched = {0: reads(1.0, 1.3, "0") + reads(8.0, 8.3, "0"), 1: reads(1.0, 1.3, "9") + reads(8.0, 8.3, "9")}
    for seed in (0, 1, 2):
        d, g, info = observe(tr, quiet_profile(), 0.2, np.random.default_rng(seed), dict(QUIET, jersey_schedule=sched))
        for told in (0.1, 0.2, 0.4):
            assert_no_swaps(d, g, idlib.run(d, g, FULL, told, P))
