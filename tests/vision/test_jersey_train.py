"""Known-answer tests of the opt-in jersey reader trained on drawn numbers: its number model, the fusion of looks, the
truth-free rules and verdicts, the training loop, the command lines and the Colab notebook (decision record 03, amendment of
2026-12-26). No footage, no font file, no real roster: numbers are drawn or scripted."""
import ast, importlib.util, json, pathlib, re, shutil, subprocess, sys, types
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2"); torch = pytest.importorskip("torch")
from msu_alpha.vision import jersey, jersey_synth as synth

ROOT = pathlib.Path(__file__).resolve().parents[2]


def tool(name):
    spec = importlib.util.spec_from_file_location(name + "_drawn", ROOT / "tools" / "vision" / (name + ".py")); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


jr, jt = tool("jersey_read"), tool("jersey_train")
N = {n: i for i, n in enumerate(jersey.LEGAL_NUMBERS)}


def look(number, top=0.97):
    """One look's 101 probabilities: `top` on the number, the rest spread flat."""
    p = np.full(101, (1 - top) / 100); p[N[number]] = top; return p


def fuse(numbers, r=0.97, top=0.97, side=False, margin=5.0, step=12):
    n = len(numbers); return jersey.fuse_looks([step * i for i in range(n)], np.full(n, r), np.stack([look(x, top) for x in numbers]), [side] * n, margin)


# ---------------------------------------------------------------- the number model and the fusion

def test_the_number_model_shares_out_the_mass_of_01_to_09():
    t, u = np.zeros(11), np.zeros(10); t[1] = 1.0; u[0], u[7] = 0.5, 0.5; p = jersey.number_probs(t, u)[0]           # tens digit 0 for sure, units 0 or 7: "07" does not exist
    assert p[N["00"]] == pytest.approx(1.0) and p[N["0"]] == p[N["7"]] == 0
    t[:] = 0; t[0] = 1.0; p = jersey.number_probs(t, u)[0]; assert p[N["0"]] == p[N["7"]] == pytest.approx(0.5) and p[N["00"]] == 0
    assert jersey.number_classes("0") == (0, 0) and jersey.number_classes("00") == (1, 0) and jersey.number_classes("23") == (3, 3) and jersey.number_classes("7") == (0, 7)
    with pytest.raises(ValueError):
        jersey.number_classes("07")
    assert np.allclose(jersey.number_probs(np.random.default_rng(0).dirichlet(np.ones(11), 5), np.random.default_rng(1).dirichlet(np.ones(10), 5)).sum(1), 1)


def test_an_unreadable_or_flat_look_moves_no_number():
    base = jersey.look_scores([0.9, 0.8], np.stack([look("23"), look("23")])); lead = np.sort(base)[::-1]
    for r, p in ((0.0, look("41")), (0.97, np.full(101, 1 / 101))):
        s = jersey.look_scores([0.9, 0.8, r], np.stack([look("23"), look("23"), p])); assert np.allclose(np.diff(np.sort(s)[::-1]), np.diff(lead)) and s.argmax() == N["23"]


def test_one_look_moves_the_score_by_at_most_about_eight_and_a_half():
    p = np.zeros(101); p[N["30"]] = 1.0; s = np.sort(jersey.look_scores([1.0], p[None]))[::-1]; assert s[0] - s[1] == pytest.approx(np.log((0.98 + 0.02 / 101) / (0.02 / 101))) and 8.4 < s[0] - s[1] < 8.6


def test_naming_rules_one_by_one():
    assert fuse(["23", "23"])["name"] == "23"
    one = fuse(["30"], r=1.0, top=1.0); assert one["name"] is None and one["why"] == "support" and one["margin"] > 5        # a single confident look, right or wrong, names nobody
    assert fuse(["23"] * 6 + ["30"], r=0.98, top=0.98)["why"] == "contradicted"                                             # six against one: still no name
    assert fuse(["23"] * 6 + ["30"], r=0.80, top=0.95)["name"] == "23"                                                      # a weak dissenter does not block
    assert fuse(["23", "23"], r=0.3)["why"] == "support" and jersey.fuse_looks([], [], np.zeros((0, 101)), [], 5.0)["why"] == "no_looks"
    assert fuse(["23", "41"])["name"] is None and fuse(["23", "23"], margin=30)["why"] == "margin"
    for side, name in ((False, "7"), (True, None), (None, None)):                                                           # one digit needs square-on looks
        assert fuse(["7"] * 4, side=side)["name"] == name
    assert fuse(["17"] * 4, side=True)["name"] == "17"
    near = jersey.fuse_looks([0, 3, 6, 9], np.full(4, 0.97), np.stack([look("23")] * 4), [False] * 4, 3.0); assert near["looks"] == 1 and near["name"] is None   # neighbouring frames are one look
    assert jersey.thin_looks([30, 0, 9, 10, 19, 20]) == [1, 3, 5, 0]


def test_halves_are_fused_apart():
    f = [12 * i for i in range(6)]; P = np.stack([look(x) for x in ("23", "41", "23", "41", "23", "41")]); assert jersey.fuse_halves(f, np.full(6, 0.97), P, [False] * 6, 5.0) == ("23", "41")
    assert jersey.fuse_halves(f[:3], np.full(3, 0.97), P[:3], [False] * 3, 5.0) is None


# ---------------------------------------------------------------- bounds, clashes, rules, verdicts

def test_clopper_pearson_against_known_values_and_scipy():
    assert jersey.clopper_pearson(0, 30, "upper") == pytest.approx(1 - 0.05 ** (1 / 30)) and jersey.clopper_pearson(30, 30, "lower") == pytest.approx(0.05 ** (1 / 30))
    assert (jersey.clopper_pearson(5, 5, "upper"), jersey.clopper_pearson(0, 5, "lower"), jersey.clopper_pearson(0, 0, "upper"), jersey.clopper_pearson(0, 0, "lower")) == (1.0, 0.0, 1.0, 0.0)
    beta = pytest.importorskip("scipy.stats").beta
    for k, n in ((1, 30), (3, 12), (9, 12), (17, 40)):
        assert jersey.clopper_pearson(k, n, "upper") == pytest.approx(beta.ppf(0.95, k + 1, n - k)) and jersey.clopper_pearson(k, n, "lower") == pytest.approx(beta.ppf(0.05, k, n - k + 1))


def test_clashes_by_hand():
    pl = {1: {0: (100, 50, 40), 1: (100, 50, 40)}, 2: {1: (139, 50, 40)}, 3: {1: (141, 50, 40)}, 4: {5: (500, 50, 40)}, 5: {1: (400, 50, 90)}}
    pairs = lambda names, both=frozenset(): jersey.same_name_pairs(names, pl, both)
    assert pairs({1: "23", 2: "23"}) == {"clash": 0, "duplicate_boxes": 1, "both_teams_wear_it": 0} and pairs({1: "23", 3: "23"})["clash"] == 1
    assert pairs({1: "23", 4: "23"}) == {"clash": 0, "duplicate_boxes": 0, "both_teams_wear_it": 0} and pairs({1: "23", 3: "24"})["clash"] == 0             # never in one frame; two names
    assert pairs({1: "23", 5: "23"}, frozenset({"23"})) == {"clash": 0, "duplicate_boxes": 0, "both_teams_wear_it": 1}


ROSTER = {"home": frozenset(str(k) for k in range(1, 13)), "away": frozenset(str(k) for k in range(10, 22))}      # 1-12 and 10-21: union 21, both 10, 11, 12


def test_the_counts_by_hand():
    R = lambda name, second="99": {"name": name, "second": second}; fused = {1: R("3", "15"), 2: R("15"), 3: R("77"), 4: R("11"), 5: R(None), 6: R("3")}
    pl = {t: {0: (200.0 * t, 0, 50)} for t in range(1, 8)}; pl[6] = {0: (210.0, 0, 50)}
    c = jersey.drawn_counts(fused, {1: R("3"), 2: R("16"), 5: R("4"), 6: R(None)}, {1: ("3", "3"), 2: ("15", "16"), 4: ("11", None), 5: None}, {t: 10 * t for t in range(1, 8)}, pl, ROSTER, {1: "home", 2: "home", 3: "away", 4: "home", 6: "away"})
    assert (c["tracklets"], c["named"], c["distinct_numbers"], c["most_names_on_one_number"], c["off_both_rosters"]) == (7, 5, 4, 2, 1)
    assert c["q_union"] == 21 / 101 and c["q_second"] == 0.2 and c["q"] == 21 / 101 and c["same_name_at_once"] == {"clash": 0, "duplicate_boxes": 1, "both_teams_wear_it": 0}
    assert (c["kit_judged"], c["kit_match"]) == (3, 1)                    # track 1 right, 2 and 6 wrong; 77 is on no roster, 11 on both
    assert c["shorts_names_differing"] == 2 and (c["half_pairs"], c["half_disagree"]) == (2, 1) and (c["track_frames"], c["track_frames_named"]) == (280, 160)


GOOD = {"tracklets": 354, "named": 40, "distinct_numbers": 9, "most_names_on_one_number": 8, "off_both_rosters": 0, "q": 0.24, "same_name_at_once": {"clash": 0, "duplicate_boxes": 3, "both_teams_wear_it": 1}, "kit_judged": 20, "kit_match": 18,
        "shorts_names_differing": 3, "half_pairs": 20, "half_disagree": 1, "track_frames": 1000, "track_frames_named": 150}


@pytest.mark.parametrize("change, verdict, rule", [
    ({}, "pass", None), ({"track_frames_named": 149}, "clean, not useful", "7_track_frames"), ({"named": 29}, "not shown", "1_names"), ({"distinct_numbers": 5}, "not shown", "1_names"),
    ({"most_names_on_one_number": 11}, "fail", "1_names"), ({"off_both_rosters": 5}, "fail", "2_off_both_rosters"), ({"same_name_at_once": {"clash": 1}}, "fail", "3_no_clash"), ({"kit_judged": 11, "kit_match": 11}, "not shown", "4_kit_match"),
    ({"kit_match": 14}, "fail", "4_kit_match"), ({"kit_judged": 12, "kit_match": 9}, "fail", "4_kit_match"), ({"shorts_names_differing": 4}, "fail", "5_shorts_control"), ({"half_disagree": 2}, "fail", "6_halves"),
    ({"half_pairs": 0, "half_disagree": 0}, "not shown", "6_halves"), ({"q": 0.61}, "not confirmable", None), ({"named": 5, "same_name_at_once": {"clash": 1}}, "fail", "3_no_clash"), ({"named": 0, "distinct_numbers": 0, "most_names_on_one_number": 0}, "not shown", "1_names")])
def test_every_verdict(change, verdict, rule):
    v = jersey.drawn_verdict({**GOOD, **change}); assert v["verdict"] == verdict, v
    assert rule is None or v["rules"][rule] in ("missed", "too_few")


def test_a_bad_off_roster_share_is_a_miss_at_any_number_of_names():
    v = lambda **k: jersey.drawn_verdict({**GOOD, "most_names_on_one_number": 2, "kit_judged": 3, "kit_match": 3, **k}); r = "2_off_both_rosters"
    bad = v(named=13, off_both_rosters=10); assert bad["rules"][r] == "missed" and bad["verdict"] == "fail"                          # 10 of 13 off both rosters is no lack of names
    few = v(named=10, off_both_rosters=0); assert few["rules"][r] == "too_few" and few["verdict"] == "not shown"
    assert v(named=10, off_both_rosters=1)["rules"][r] == "too_few" and v(named=10, off_both_rosters=2)["rules"][r] == "missed"       # 10 percent over 0.76 is within the limit, 20 percent is not
    assert v(named=30, off_both_rosters=0, q=0.55)["rules"][r] == "missed" and v(named=0, off_both_rosters=0, distinct_numbers=0)["rules"][r] == "too_few"   # from 30 names on the record's rule holds as written


def test_the_scale_the_record_names_thirty_names_allow_one_off_the_rosters():
    v = lambda k: jersey.drawn_verdict({**GOOD, "named": 30, "most_names_on_one_number": 7, "off_both_rosters": k})["rules"]["2_off_both_rosters"]; assert (v(0), v(1), v(2)) == ("holds", "holds", "missed")


def test_the_conditions_on_the_fitting_clip():
    c = {**GOOD, "tracklets": 268, "named": 20, "shorts_names_differing": 2}; assert all(jersey.fitting_margin_ok(c).values())
    for change in ({"named": 19}, {"off_both_rosters": 1}, {"same_name_at_once": {"clash": 1}}, {"shorts_names_differing": 3}):        # 1 of 20 is 5 percent, over 0.76: 6.6 percent
        assert sum(not v for v in jersey.fitting_margin_ok({**c, **change}).values()) == 1, change


# ---------------------------------------------------------------- a whole clip of scripted looks

def script_looks(names, n_looks=6, shorts=None):
    """Flat look arrays: tracklet t reads names[t] on n_looks frames 12 apart (None: unreadable); every shorts look unreadable, but for `shorts` = {id: number}."""
    rows = []
    for t, x in names.items():
        for k in range(n_looks):
            for kind, y in ((0, x), (1, (shorts or {}).get(t))):
                tens, units = np.full(11, 0.002), np.full(10, 0.002)
                if y:
                    a, b = jersey.number_classes(y); tens[a], units[b] = 0.98, 0.982
                rows.append((t, 12 * k, kind, 0.97 if y else 0.02, tens / tens.sum(), units / units.sum()))
    m = len(rows); return {"track": np.array([r[0] for r in rows], np.int32), "frame": np.array([r[1] for r in rows], np.int32), "kind": np.array([r[2] for r in rows], np.int32), "r": np.array([r[3] for r in rows], np.float32),
                           "tens": np.array([r[4] for r in rows], np.float32), "units": np.array([r[5] for r in rows], np.float32), "side_on": np.zeros(m, np.int32), "edge": np.zeros(m, np.int32), "occluded": np.zeros(m, np.float32),
                           "crop_h": np.full(m, 34, np.int32), "crop_w": np.full(m, 30, np.int32)}


HOME, AWAY = [str(k) for k in range(20, 32)], [str(k) for k in range(40, 52)]
INFO = {"weights_sha256": "w", "code_sha256": "c", "settings_sha256": "s"}


def scripted_clip(n=60, named=42):
    names = {t: ((HOME if t % 2 else AWAY)[t // 2 % 12] if t < named else None) for t in range(n)}; by_f = {f: [(t, [70.0 * t, 100, 70.0 * t + 40, 260]) for t in range(n) if t // 24 == f // 72] for f in range(0, 216)}   # 24 tracklets at a time: no number twice at once
    looks = script_looks(names); looks["frame"] = looks["frame"] + looks["track"] // 24 * 72
    return names, by_f, looks, jr.tracklet_table(by_f), {t: "home" if t % 2 else "away" for t in range(n)}


def test_names_first_then_the_roster_and_no_roster_changes_a_name():
    names, by_f, looks, tab, team = scripted_clip(); order = []; got = {}; fuse_all = jr.fuse_all
    jr.fuse_all = lambda *a, **k: (order.append("names"), fuse_all(*a, **k))[1]
    try:
        for key, roster in (("right", {"home": frozenset(HOME), "away": frozenset(AWAY)}), ("wrong", {"home": frozenset({"1"}), "away": frozenset({"2"})})):
            got[key] = jr.drawn_judge("G30", looks, tab, by_f, lambda: (order.append("roster"), (roster, team, {}, set()))[1], None, INFO)
    finally:
        jr.fuse_all = fuse_all
    assert order == (["names"] * 5 + ["roster"]) * 2                    # every margin is fused before the roster is opened
    right, wrong = got["right"], got["wrong"]; assert {t: v["name"] for t, v in right[1].items()} == {str(t): x for t, x in names.items()} == {t: v["name"] for t, v in wrong[1].items()}
    rec = right[0]["fit_record"]; assert rec["passed"] and rec["margin"] == 3.0 and rec["version_sha256"] == jr.version_sha("w", "c", 3.0)
    assert not wrong[0]["fit_record"]["passed"] and wrong[0]["verdict"].startswith("negative") and wrong[0]["by_margin"]["3.0"]["counts"]["named"] == 42   # a name off both rosters stays counted
    fit = rec; v, _ = jr.drawn_judge("G31", looks, tab, by_f, lambda: ({"home": frozenset(HOME), "away": frozenset(AWAY)}, team, {}, set()), fit, INFO); assert v["verdict"] == "pass" and set(v["rules"].values()) == {"holds"} and v["margin"] == 3.0
    swapped, _ = jr.drawn_judge("G31", looks, tab, by_f, lambda: ({"home": frozenset(AWAY), "away": frozenset(HOME)}, team, {}, set()), fit, INFO); assert swapped["verdict"] == "fail" and swapped["rules"]["4_kit_match"] == "missed"
    looks = script_looks(names, shorts={0: "8", 1: "9"}); s = jr.fuse_all(looks, tab, 3.0)[1]; assert s[0]["name"] == "8" and s[5]["name"] is None
    assert right[0]["beside_the_result"]["the_same_classifier_under_the_old_two_look_vote"]["status_counts"]["accepted"] == 42


def test_the_present_reader_is_what_it_was():
    assert jr.sha_obj(jr.settings(3)) == "9c7ec25c929fe64627af6a14a2995fc4ff21f067a4aed18b40bcb44186aa0f1a" and jr.sha_obj(jr.settings(3, crops="bands")) == "64d0e02f41258ff37f3cce7d0ac88058b11a01a520b9e2f4818bb0ea691c86e1"
    assert jr.parse_args(["s.mp4", "t.json", "--game", "G30", "--out", "o", "--parseq-dir", "p"]).reader == "parseq"
    assert jr.sha_obj(jr.drawn_settings()) not in (jr.sha_obj(jr.settings(3)), jr.sha_obj(jr.settings(3, crops="bands")))


# ---------------------------------------------------------------- crops

def test_which_crops_are_read_and_which_patches_are_cut():
    box = [100.0, 100.0, 180.0, 300.0]; torso = jersey.torso_crop(box, (1280, 720))["rect"]; assert jersey.shorts_rect(torso, box, (1280, 720)) == (112, 200, 168, 240)
    assert jersey.shorts_rect(torso, box, (1280, 205)) is None
    alone = {0: [(1, box)]}; plan, c = jr.plan_looks(alone, {}, (1280, 720)); assert [x[1] for x in plan[0]] == ["torso", "shorts"] and c["looks_torso"] == c["looks_shorts"] == 1
    head = {0: [(1, box), (2, [160.0, 180, 240, 380])]}; plan, c = jr.plan_looks(head, {}, (1280, 720)); assert c["not_read_another_head_in_crop"] == 1 and all(x[0] == 2 for x in plan[0])    # track 2's head rows lie in track 1's torso crop
    side = {0: [(1, box), (2, [130.0, 100, 210, 300])]}; plan, c = jr.plan_looks(side, {}, (1280, 720)); assert c["crops"] == c["not_read_covered"] == 2 and not plan                      # each covers over a quarter of the other's torso
    assert jt.negative_rects(alone[0], (1280, 720)) == [("shorts", (112, 200, 168, 240))] and [k for k, _ in jt.negative_rects(head[0], (1280, 720))] == []
    front = [(1, box), (2, [105.0, 90, 185, 330])]; kinds = [k for k, _ in jt.negative_rects(front, (1280, 720))]; assert kinds == ["covered"]      # track 2 stands in front of track 1's torso; track 2's own torso crop reaches into track 1's head rows and is left out
    rng = np.random.default_rng(3)
    for _ in range(300):                                               # whatever the boxes: no patch reaches a head zone, no shorts patch touches another box
        rows = [(t, [x, y, x + w, y + w * 2.4]) for t, (x, y, w) in enumerate(zip(rng.uniform(100, 400, 5), rng.uniform(50, 250, 5), rng.uniform(40, 90, 5)))]
        for kind, r in jt.negative_rects(rows, (1280, 720)):
            assert kind == "covered" or sum(jersey.occluded_share(r, [b]) > 0 for _, b in rows) == 1
            for _, b in rows:
                assert min(r[3], b[1] + 0.18 * (b[3] - b[1])) <= max(r[1], b[1]) or min(r[2], b[2]) <= max(r[0], b[0])


# ---------------------------------------------------------------- the net, the loop, the gate

def test_the_net_is_small_and_keeps_left_and_right_apart():
    net = jersey.drawn_net().eval(); assert sum(p.numel() for p in net.parameters()) < 3_000_000
    x = torch.randn(2, 3, 64, 64); assert net(x).shape == (2, 22) and not torch.allclose(net(x), net(x.flip(3)))
    r, t, u = jersey.split_logits(np.zeros((1, 22))); assert r[0] == 0.5 and np.allclose(t, 1 / 11) and np.allclose(u, 0.1)


def test_the_loop_learns_a_tiny_drawn_set_by_heart():
    r = jt.overfit(); assert r["readable_right"] == 1.0 and r["number_right"] == 1.0 and r["loss_last"] < 0.1 < r["loss_first_reported"], r


def test_the_digit_loss_ignores_unreadable_samples_and_the_weight_counts():
    z = torch.zeros(2, 22); z[1, 5] = 50.0; t = lambda *v: torch.tensor(v); one = lambda r, w: float(jt.loss_of(z, t(*r), t(0, 0), t(0, 0), t(*w)))
    assert one((0.0, 0.0), (1.0, 1.0)) == pytest.approx(np.log(2)) and one((0.0, 1.0), (1.0, 0.0)) == pytest.approx(np.log(2)) and one((0.0, 1.0), (1.0, 1.0)) > 20


def test_the_plan_is_cut_to_the_time_there_is():
    b = (torch.zeros(4, 3, 64, 64, dtype=torch.uint8), torch.ones(4), torch.zeros(4, dtype=torch.long), torch.zeros(4, dtype=torch.long), torch.ones(4)); said = []
    log = jt.fit(lambda i: b, jersey.drawn_net((4, 4, 4, 4), 1), "cpu", 100000, max_seconds=2.0, warmup=5, timed=20, log=said.append); assert 20 <= log["steps_done"] < 5000 and log["steps_planned"] < 100000 and log["seconds"] < 3 and any("ms a step" in s for s in said)
    assert jt.lr_at(0, 1000) < jt.LR / 100 and jt.lr_at(200, 1000) == pytest.approx(jt.LR) and jt.lr_at(1000, 1000) == pytest.approx(0)


def test_the_gate_shows_no_lettering_of_the_training(monkeypatch):
    a, b = jt.atlases("", "train"), jt.atlases("", "held_out"); assert len(a["strips"]) == len(b["strips"]) == jt.LETTER_STRIPS and not (a["noise"] == b["noise"]).all()
    assert min(abs(s - a["strips"]).mean((1, 2)).min() for s in b["strips"]) > 0.02                          # no strip of the gate is a strip of the training
    got = []; monkeypatch.setattr(jt, "check_fonts", lambda f: {}); monkeypatch.setattr(synth, "font_digits", lambda p, axes: None); monkeypatch.setattr(synth, "build_atlas", lambda s, seed, fonts, n: got.append((seed, {f.split("/")[1] for f in fonts})))
    jt.atlases("D", "train"); jt.atlases("D", "held_out"); assert got[0][0] != got[1][0] and got[0][1] == {"graduate", "squadaone", "anton"} and got[1][1] == {"quantico", "teko"}


def test_gate_d_is_the_records_line():
    ok = jt.gate_verdict(800, 1000, 10, 1000); assert ok["passed"] and not jt.gate_verdict(799, 1000, 10, 1000)["passed"] and not jt.gate_verdict(800, 1000, 11, 1000)["passed"] and not jt.gate_verdict(0, 0, 0, 0)["passed"]
    assert (jt.GATE_ACCURACY, jt.GATE_FALSE, jt.FALSE_RP) == (0.80, 0.01, 0.9) and synth.GATE_D == {"digit_px": (9.0, 11.0), "blur": (0.4, 1.0), "yaw": 30.0, "cover_share": 0.0}
    assert not {f for f, _, _ in jt.TRAIN_SETS} & {f for f, _, _ in jt.HELD_OUT_SETS} and {f for f, _, _ in jt.HELD_OUT_SETS} == {"quantico", "teko"}


def test_calibration_helpers():
    rng = np.random.default_rng(0); y = rng.random(20000) < 0.5; z = np.zeros((20000, 22)); z[:, 0] = np.where(y, 1, -1) * np.where(rng.random(20000) < 0.8, 1, -1) * np.log(4) * 2     # right 80 percent of the time, twice too sure
    z[:, 1], z[:, 12] = 4.0, 4.0; lab = {"readable": y.astype(np.float32), "tens": np.zeros(20000, int), "units": np.zeros(20000, int)}
    assert jt.fit_temperatures(z, lab)[0] == pytest.approx(2.0, rel=0.05)
    assert jt.calibration_error([0.8] * 10, [1] * 8 + [0] * 2) == 0 and jt.calibration_error([0.9] * 10, [1] * 5 + [0] * 5) == pytest.approx(0.4) and jt.calibration_error([], []) is None


def test_a_font_that_is_not_the_pinned_one_stops_the_run(tmp_path, monkeypatch):
    assert jt.blob_id(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"                 # what git says for this content
    with pytest.raises(RuntimeError, match="not the pinned content"):
        jt.check_fonts(str(tmp_path))
    text = b"SIL OPEN FONT LICENSE Version 1.1 ... to use, study, copy, merge"; (tmp_path / "x").mkdir(); (tmp_path / "x" / "OFL.txt").write_bytes(text)
    monkeypatch.setattr(jt, "FONT_FILES", {"x/OFL.txt": (jt.blob_id(text), len(text))}); assert list(jt.check_fonts(str(tmp_path))) == ["x/OFL.txt"]
    (tmp_path / "x" / "OFL.txt").write_bytes(text[:-1] + b"X")
    with pytest.raises(RuntimeError, match="not the pinned content"):
        jt.check_fonts(str(tmp_path))
    used = {f for sets in (jt.TRAIN_SETS, jt.HELD_OUT_SETS) for _, f, _ in sets}; monkeypatch.undo(); assert used <= set(jt.FONT_FILES) and all(f.split("/")[0] + "/OFL.txt" in jt.FONT_FILES for f in used)


# ---------------------------------------------------------------- the command lines

@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    """Weights from the real train command on block digits, too short to be any good."""
    d = tmp_path_factory.mktemp("tiny"); box = [[100.0 + 150 * k, 100.0, 180.0 + 150 * k, 300.0] for k in range(4)]; clip = d / "G32_c.mp4"; w = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (1280, 720)); assert w.isOpened()
    frame = np.random.default_rng(0).integers(60, 160, (720, 1280, 3), np.uint8); frame[..., 0] += 60; [w.write(frame) for _ in range(20)]; w.release(); (d / "tracks_G32.json").write_text(json.dumps({"tracks": [[f, k, b, 0.9] for f in range(20) for k, b in enumerate(box)]}))
    jt.main(["negatives", "--game", "G32", "--pair", str(clip), str(d / "tracks_G32.json"), "--out", str(d / "patches.npz")])
    with np.load(d / "patches.npz") as z:
        assert z["input"].shape == (8, 64, 64, 3) and z["cloth"].shape == (8, 3, 58, 78) and not z["covered"].any()
        assert z["input"][..., 2].mean() > z["input"][..., 0].mean() + 30 and z["cloth"][:, 2].mean() > z["cloth"][:, 0].mean() + 30        # a bluish clip: blue is the last channel, as in the drawn pictures
    jt.main(["train", "--fonts", "", "--negatives", str(d / "patches.npz"), "--out", str(d / "w.npz"), "--agg", str(d / "train.json"), "--samples", "96", "--batch", "32", "--calib-n", "64", "--device", "cpu", "--channels", "4", "4", "8", "8", "--blocks", "1"])
    return d


def test_the_train_command_writes_weights_and_an_aggregate(tiny):
    a = json.loads((tiny / "train.json").read_text()); net, meta = jt.load_weights(str(tiny / "w.npz")); assert a["samples_done"] == 96 and a["settings"]["real_share"] == 0.10 and a["weights_sha256"] == meta["weights_sha256"] and meta["gate_d"] is None
    with pytest.raises(RuntimeError, match="held-out fonts"):
        jt.main(["gate", "--fonts", "", "--weights", str(tiny / "w.npz"), "--agg", str(tiny / "g.json"), "--device", "cpu"])
    with pytest.raises(RuntimeError, match="no passed gate D"):
        jr.DrawnReader(str(tiny / "w.npz"))
    for gate, ok in (({"passed": True, "n": 64}, False), ({"passed": False, "n": 20000}, False), ({"passed": True, "n": 20000}, True)):      # a gate on a handful of samples opens nothing
        jt.save_weights(str(tiny / "gated.npz"), net, {**meta, "gate_d": gate})
        if ok:
            bgr = np.random.default_rng(1).integers(0, 256, (3, 64, 64, 3), np.uint8); r, t, u = jr.DrawnReader(str(tiny / "gated.npz"))(list(bgr))
            want = jersey.split_logits(jt.logits(net, torch.as_tensor(bgr[..., [2, 1, 0]].transpose(0, 3, 1, 2).copy()), "cpu"), meta["temperature_readable"], meta["temperature_digits"])
            assert np.allclose(r, want[0]) and np.allclose(t, want[1]) and np.allclose(u, want[2]) and not np.allclose(want[1], jersey.split_logits(jt.logits(net, torch.as_tensor(bgr.transpose(0, 3, 1, 2).copy()), "cpu"))[1])      # OpenCV's order in, the net's order out
        else:
            with pytest.raises(RuntimeError, match="no passed gate D"):
                jr.DrawnReader(str(tiny / "gated.npz"))
    g = jt.gate_d(net, meta, jt.atlases("", "train"), "cpu", 64); assert not g["passed"] and g["exact_number_accuracy"]["n"] == 64 and g["false_reads_on_blanks"]["n"] == 64
    with np.load(tiny / "w.npz") as z:
        d = {k: z[k] for k in z.files}
    k = next(x for x in d if x.endswith("weight")); d[k] = d[k] + 1; np.savez(tiny / "changed.npz", **d)
    with pytest.raises(RuntimeError, match="does not have the content"):
        jt.load_weights(str(tiny / "changed.npz"))
    for bad in (["--game", "G30", "--pair", "a.mp4", "t.json"], ["--game", "G32", "--pair", "seg_G31.mp4", "t.json"], ["--game", "G27", "--pair", "a.mp4", "t.json"]):
        with pytest.raises(jersey.GameRefused):
            jt.parse_args(["negatives", *bad, "--out", "o.npz"])


def drawn_scene(folder, clip):
    """A drawn 80-frame clip of six boxes with coloured blocks for numbers (see StandIn), its tracks, kit groups and roster."""
    folder.mkdir(parents=True, exist_ok=True); marks = {1: (0, 0, 255), 2: (255, 0, 0), 3: None, 4: (0, 255, 0), 5: (0, 0, 255), 6: None}; box = {t: [40.0 + 180 * (t - 1), 100.0, 120.0 + 180 * (t - 1), 300.0] for t in marks}
    im = np.full((720, 1280, 3), 110, np.uint8)
    for t, m in marks.items():
        if m:
            x = int(box[t][0]); im[145:195, x + 25:x + 55] = m
    p = {"seg": folder / f"seg_{clip}.mp4", "tracks": folder / f"tracks_{clip}.json", "teams": folder / "teams.json", "feats": folder / "feats.json", "roster": folder / f"roster_{clip}.json"}
    w = cv2.VideoWriter(str(p["seg"]), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (1280, 720)); assert w.isOpened(); [w.write(im) for _ in range(80)]; w.release()
    p["tracks"].write_text(json.dumps({"tracks": [[f, t, b, 0.9] for f in range(80) for t, b in box.items()]})); p["teams"].write_text(json.dumps({str(t): {"team": "team_a" if t % 2 else "team_b", "margin": 0.9} for t in marks}))
    p["feats"].write_text(json.dumps({"ids": list(marks), "features": [[200.0 if t % 2 else 60.0, 0, 0, 0] for t in marks], "samples": [80] * 6})); p["roster"].write_text(json.dumps({"light": [15, 3], "dark": [13, 4]}))
    return {k: str(v) for k, v in p.items()}


class StandIn:
    """In place of the trained classifier: red blocks read 15, blue 13, green 77, no block unreadable."""
    def __init__(self, path, device="cpu"):
        self.meta, self.code = {"weights_sha256": path, "gate_d": {"passed": True}}, "code"

    def __call__(self, images):
        r, t, u = np.zeros(len(images)), np.full((len(images), 11), 0.001), np.full((len(images), 10), 0.001)
        for i, im in enumerate(images):
            assert im.shape == (64, 64, 3); c = im[32, 32].astype(int); k = {2: "15", 0: "13", 1: "77"}[int(c.argmax())] if np.ptp(c) > 100 else None
            if k:
                a, b = jersey.number_classes(k); r[i], t[i, a], u[i, b] = 0.99, 0.99, 0.99
        return r, t / t.sum(1, keepdims=True), u / u.sum(1, keepdims=True)


def test_the_drawn_reader_from_its_command_line_once_and_never_twice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(jr, "DrawnReader", StandIn); a, b = drawn_scene(tmp_path / "a", "G30"), drawn_scene(tmp_path / "b", "G31"); out = tmp_path / "private"
    args = lambda p, g, *more: ["--reader", "drawn", "--game", g, "--weights", "W", "--out", str(out), "--teams", p["teams"], "--team-features", p["feats"], "--roster", p["roster"], "--tag", g + "_x", *more]
    fit = jr.drawn_main(args(a, "G30", "--agg", str(tmp_path / "fit.json")) + [a["seg"], a["tracks"]]); capsys.readouterr()
    assert fit["crops_and_frames"]["frames_read"] == 27 and fit["crops_and_frames"]["looks_torso"] == 27 * 6 and not fit["fit_record"]["passed"] and fit["by_margin"]["5.0"]["counts"]["named"] == 4      # six boxes can not give 20 names
    names = json.loads((out / "G30_x_names.json").read_text()); assert {t: v["name"] for t, v in names.items()} == {"1": "15", "2": "13", "3": None, "4": "77", "5": "15", "6": None}
    c = fit["by_margin"]["5.0"]["counts"]; assert c["off_both_rosters"] == 1 and c["same_name_at_once"]["clash"] == 1 and c["shorts_names_differing"] == 0 and (c["kit_judged"], c["kit_match"]) == (3, 3)
    assert not re.search(r'"tracklet_id"|"15"|"13"|"77"', (tmp_path / "fit.json").read_text())                                   # no number and no tracklet row in the public file
    again = jr.drawn_main(args(a, "G30", "--looks", str(out / "G30_x_looks.npz"))); capsys.readouterr(); assert again["by_margin"] == fit["by_margin"] and again["beside_the_result"] == fit["beside_the_result"]
    video = args(b, "G31", "--fit-record", str(tmp_path / "fit.json"), "--once", str(out / "G31_once.json")) + [b["seg"], b["tracks"]]
    with pytest.raises(RuntimeError, match="no passed margin"):
        jr.drawn_main(video)
    rec = {**fit["fit_record"], "passed": True, "margin": 5.0, "version_sha256": jr.version_sha("W", "code", 5.0)}
    for change, word in (({"margin": 7.0}, "other weights"), ({"margin": 4.0}, "no passed margin"), ({"version_sha256": "0"}, "other weights"), ({"game": "G31"}, "no passed margin")):
        (tmp_path / "fit.json").write_text(json.dumps({"fit_record": {**rec, **change}}))
        with pytest.raises(RuntimeError, match=word):
            jr.drawn_main(video)
    assert not (out / "G31_once.json").exists(); (tmp_path / "fit.json").write_text(json.dumps({"fit_record": rec}))
    got = jr.drawn_main(video); capsys.readouterr(); assert got["verdict"] == "fail" and got["margin"] == 5.0 and got["rules"]["3_no_clash"] == "missed" and got["rules"]["1_names"] == "too_few" and (out / "G31_once.json").exists()
    with pytest.raises(RuntimeError, match="no second run"):
        jr.drawn_main(video)
    re_vote = jr.drawn_main(args(b, "G31", "--fit-record", str(tmp_path / "fit.json"), "--looks", str(out / "G31_x_looks.npz"))); capsys.readouterr(); assert re_vote["counts"] == got["counts"] and re_vote["verdict"] == "fail"
    (tmp_path / "fit7.json").write_text(json.dumps({"fit_record": {**rec, "margin": 7.0, "version_sha256": jr.version_sha("W", "code", 7.0)}}))      # a valid record of the same reader with another margin, made after the read
    with pytest.raises(RuntimeError, match="another margin"):
        jr.drawn_main(args(b, "G31", "--fit-record", str(tmp_path / "fit7.json"), "--looks", str(out / "G31_x_looks.npz")))
    (out / "G31_once.json").unlink()                                                                                                 # the looks without the marker: still read once
    with pytest.raises(RuntimeError, match="no second run"):
        jr.drawn_main(video)


def test_the_drawn_command_line_refuses(capsys):
    base = ["--reader", "drawn", "--weights", "w", "--out", "o", "--teams", "t", "--team-features", "f", "--roster", "r"]
    for bad in (["--game", "G31", "s.mp4", "t.json"], ["--game", "G31", "s.mp4", "t.json", "--fit-record", "x"], ["--game", "G30", "s.mp4", "t.json", "--fit-record", "x"], ["--game", "G30"], ["--game", "G30", "s.mp4", "t.json", "--looks", "l"], ["--game", "G30", "seg_G31.mp4", "t.json"]):
        with pytest.raises(SystemExit):
            jr.drawn_args(base + bad)
    for bad in (["--game", "G32", "s.mp4", "t.json", "--fit-record", "x", "--once", "m"], ["--game", "G26", "s.mp4", "t.json"], ["--game", "G30", "seg_G28.mp4", "t.json"]):   # G32 gave the training its cloth
        with pytest.raises(jersey.GameRefused):
            jr.drawn_args(base + bad)
    capsys.readouterr(); r = subprocess.run([sys.executable, str(ROOT / "tools/vision/jersey_read.py"), "--reader", "drawn", "--help"], capture_output=True, text=True, env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin"}); assert r.returncode == 0 and "--fit-record" in r.stdout


# ---------------------------------------------------------------- the notebook

NB = ROOT / "tools" / "vision" / "colab" / "vision_jersey_train_colab.ipynb"
CODE = ["".join(c["source"]) for c in json.loads(NB.read_text())["cells"] if c["cell_type"] == "code"]


def test_the_notebook_keeps_the_safety_design():
    nb = json.loads(NB.read_text()); text = "\n".join(CODE); ns = {}; exec(CODE[0], ns); [ast.parse(c) for c in CODE]
    assert nb["metadata"]["accelerator"] == "GPU" and nb["metadata"]["colab"]["gpuType"] == "T4" and all(not c.get("outputs") for c in nb["cells"]) and ns["GPU_REQUIRED"] == "T4"
    assert ns["REPO_REF"] == ns["REPO_REF_PLACEHOLDER"] or ns["pin_problem"](ns["REPO_REF"]) == ""; assert CODE[1].splitlines()[1].startswith("if pin_problem(REPO_REF):") and "drive.mount" in CODE[2]
    assert ns["SEGMENTS"] == {"G30": "seg_G30_580_120.mp4", "G31": "seg_G31_300_120.mp4"} and ns["CLOTH_GAME"] == "G32" and len(ns["CLOTH_CLIPS"]) == 8 and set(ns["TRAINING_GAMES"]) == set(jersey.TRAINING_GAMES)
    assert int(ns["CHECK_N"]) >= jt.GATE_MIN_N and ns["OUT_DIR"].endswith("/work/vision_colab_out_jersey3") and ns["PRIV_DIR"].endswith("/work/vision_colab_private") and ns["TMP_DIR"].startswith("/content/") and float(ns["MAX_MINUTES"]) <= 60
    everything = NB.read_text(); assert not re.search(r"G2[5-9]|G0\d|G1\d|G37", everything) and "/Users/" not in everything and "@" not in everything and not re.search(r"michigan|detroit|penn|minnesota|nebraska", everything, re.I)
    for word in ("imwrite", "VideoWriter", "files.download"):
        assert word not in text


class World:
    """Colab for the notebook: git, pip and the GPU query are answered here, the training and the reads by stand-ins that check their arguments with the real parsers."""
    PIPE, STDOUT = subprocess.PIPE, subprocess.STDOUT

    def __init__(self, gate=True, fit=True):
        self.gate, self.fit, self.calls, self.fail = gate, fit, [], None

    def Popen(self, cmd, **kw):
        r = self.run([c for c in cmd if c != "-u"]); return types.SimpleNamespace(stdout=iter((r.stdout + r.stderr).splitlines(True)), wait=lambda: r.returncode)

    def run(self, cmd, **kw):
        R = lambda out="", code=0, err="": types.SimpleNamespace(returncode=code, stdout=out, stderr=err); opt = lambda k: pathlib.Path(cmd[cmd.index(k) + 1])
        if cmd[0] == "nvidia-smi":
            return R("Tesla T4, 15360 MiB\n")
        if cmd[0] == "git":
            if "clone" in cmd:
                shutil.copytree(ROOT / "tools" / "vision", pathlib.Path(cmd[-1]) / "tools" / "vision", ignore=shutil.ignore_patterns("colab", "__pycache__")); shutil.copytree(ROOT / "src" / "msu_alpha" / "vision", pathlib.Path(cmd[-1]) / "src" / "msu_alpha" / "vision", ignore=shutil.ignore_patterns("__pycache__"))
            return R("c" * 40 + "\n" if "rev-parse" in cmd else "")
        if cmd[1:4] == ["-m", "pip", "install"] or "--selfcheck" in cmd:
            return R("selfcheck ok\n")
        if cmd[1] == "-c":
            return R(json.dumps({"torch": "x", "cuda": True}) + "\n")
        if "--help" in cmd:
            return R("--weights --fit-record --once --looks --kp --teams --team-features --roster --kit-light --agg --tag")
        name = cmd[1].rsplit("/", 1)[-1]; do = cmd[2] if name == "jersey_train.py" else ("looks" if "--looks" in cmd else "video") + "_" + cmd[cmd.index("--game") + 1] if name == "jersey_read.py" else name; self.calls.append(do)
        if name == "team_assign.py":
            opt("--out").mkdir(parents=True); [(opt("--out") / f).write_text("{}") for f in ("teams_v2.json", "team_features.json")]; return R()
        if name == "jersey_train.py":
            a = jt.parse_args(cmd[2:])
            if do == "fonts":
                assert a.fetch; pathlib.Path(a.out).mkdir(parents=True)
            elif do == "negatives":
                assert len(a.pair) == 8 and all(pathlib.Path(p).is_file() for pair in a.pair for p in pair); pathlib.Path(a.out).write_bytes(b"patches")
            elif do == "train":
                assert pathlib.Path(a.negatives).is_file(); pathlib.Path(a.out).write_bytes(b"trained"); pathlib.Path(a.agg).write_text(json.dumps({"parameters": 5, "log": {}}))
            else:
                pathlib.Path(a.weights).write_bytes(b"weights"); pathlib.Path(a.agg).write_text(json.dumps({"passed": self.gate, "exact_number_accuracy": {}, "false_reads_on_blanks": {}}))
            return R("210 ms a step; 9 of 9 steps planned\n")
        a = jr.drawn_args(cmd[2:]); g = a.game; assert pathlib.Path(a.weights).read_bytes() == b"weights"
        if self.fail == "before":
            return R("", 1, "the tool broke")
        if not a.looks:
            pathlib.Path(a.out).mkdir(parents=True, exist_ok=True); (pathlib.Path(a.out) / f"{a.tag}_looks.npz").write_bytes(b"looks")
            if a.once:
                assert not pathlib.Path(a.once).exists(); pathlib.Path(a.once).write_text("{}")
        if self.fail == "after":
            return R("", 1, "the tool broke")
        (pathlib.Path(a.out) / f"{a.tag}_names.json").write_text("{}"); res = {"verdict": "margin chosen", "fit_record": {"passed": self.fit, "margin": 5.0 if self.fit else None}} if g == "G30" else {"verdict": "pass", "rules": {}, "margin": 5.0}
        pathlib.Path(a.agg).write_text(json.dumps({"game": g, **res})); return R()


def notebook(tmp_path, monkeypatch, world):
    root = tmp_path / "drive"; ns = {}; exec(CODE[0], ns); ns.update(subprocess=world, DRIVE_ROOT=str(root), SEG_DIR=str(root / "segs"), CLIP_DIR=str(root / "clips"), PRIV_DIR=str(root / "priv"), ROSTER_DIR=str(root / "rosters"), OUT_DIR=str(root / "vision_colab_out_jersey3"),
                                                                 TMP_DIR=str(tmp_path / "tmp"), REPO_DIR=str(tmp_path / "repo"), CLOTH_CLIPS={k: 4 for k in ns["CLOTH_CLIPS"]}, REPO_REF="c" * 40)
    if not root.exists():
        for d in ("segs", "clips/G32", "priv", "rosters"):
            (root / d).mkdir(parents=True)
        [(root / "segs" / f).write_bytes(b"video") for f in ns["SEGMENTS"].values()]; [(root / "clips" / "G32" / f).write_bytes(b"clip") for f in ns["CLOTH_CLIPS"]]
        [(root / "priv" / f"vclips_tracks_G32_Still_{int(f[:3])}.json").write_text("{}") for f in ns["CLOTH_CLIPS"]]
        for g in ("G30", "G31"):
            [(root / "priv" / f).write_text(g) for f in (f"tracks_{g}_rtdetr_r18_640_pass1_norevive.json", f"kp_{g}_rtdetr_r18_640_v2_frozen_vitpose_base.npz", f"dets_{g}_rtdetr_r18_640.npz")]; (root / "rosters" / f"roster_{g}.json").write_text(json.dumps({"home": [1, 2], "away": [3]}))
        (root / "rosters" / "kit_light.json").write_text(json.dumps({g: {"light": "home", "seen_on_video": True} for g in ("G30", "G31")}))
    colab = types.ModuleType("google.colab"); colab.drive = types.SimpleNamespace(mount=lambda p: None, flush_and_unmount=lambda: None); monkeypatch.setitem(sys.modules, "google.colab", colab)
    if "google" not in sys.modules:
        monkeypatch.setitem(sys.modules, "google", types.ModuleType("google"))
    return ns, root


def run_cells(ns, first=1, last=12):
    for c in CODE[first:last + 1]:
        exec(c, ns)


READS = ["team_assign.py", "video_G30", "team_assign.py", "video_G31"]
TRAINS = ["fonts", "negatives", "train", "gate"]


def test_the_notebook_runs_in_order_resumes_and_reads_g31_once(tmp_path, monkeypatch):
    w = World(); ns, root = notebook(tmp_path, monkeypatch, w); out = root / "vision_colab_out_jersey3"; other = root / "priv" / "jersey2_reads_G30_x.json"; other.write_text("{}")
    ns["REPO_REF"] = ns["REPO_REF_PLACEHOLDER"]
    with pytest.raises(RuntimeError, match="STOP: REPO_REF is still the placeholder"):
        exec(CODE[1], ns)
    ns["REPO_REF"] = "c" * 40; run_cells(ns); assert w.calls == TRAINS + READS
    s = json.loads((out / "summary.json").read_text()); assert s["confirmation"]["verdict"] == "pass" and s["fitting"]["fit_record"]["margin"] == 5.0 and s["gate_d"]["passed"] and s["errors"] == [] and s["confirmation_not_run_because"] == ""
    assert {f.name for f in (root / "priv").iterdir() if f.name.startswith("jersey3_")} == {"jersey3_trained.npz", "jersey3_weights.npz", *(f"jersey3_{g}_rtdetr_r18_640_pass1_norevive_{k}" for g in ("G30", "G31") for k in ("looks.npz", "names.json")), "jersey3_G31_rtdetr_r18_640_pass1_norevive_read_once.json"}
    assert other.exists() and not (tmp_path / "tmp").exists() and not list(root.rglob("*patches*")) and not list(root.rglob("*.ttf"))
    w.calls.clear(); ns, _ = notebook(tmp_path, monkeypatch, w); run_cells(ns); assert w.calls == [] and json.loads((out / "summary.json").read_text())["confirmation"]["verdict"] == "pass"          # all done: nothing runs again
    (root / "rosters" / "kit_light.json").write_text(json.dumps({"G30": {"light": "home", "seen_on_video": True}, "G31": {"light": "away", "seen_on_video": True}})); ns, _ = notebook(tmp_path, monkeypatch, w); run_cells(ns)
    assert w.calls == [] and "no second run" in ns["CONFIRM_REFUSED"]                                                          # another kit entry after the read changes nothing


@pytest.mark.parametrize("gate, fit, calls, words", [(False, True, TRAINS, "no passed G30 record"), (True, False, TRAINS + READS[:2], "no passed G30 record")])
def test_the_notebook_stops_reading_when_a_gate_fails(tmp_path, monkeypatch, gate, fit, calls, words):
    w = World(gate, fit); ns, root = notebook(tmp_path, monkeypatch, w); run_cells(ns); s = json.loads((root / "vision_colab_out_jersey3" / "summary.json").read_text())
    assert w.calls == calls and words in s["confirmation_not_run_because"] and s["confirmation"] is None and not list((root / "priv").glob("jersey3_G31*"))


def test_the_confirmation_clip_waits_for_the_kit_and_survives_a_broken_session(tmp_path, monkeypatch):
    w = World(); ns, root = notebook(tmp_path, monkeypatch, w); kit = root / "rosters" / "kit_light.json"; kit.write_text(json.dumps({g: {"light": "home", "seen_on_video": False} for g in ("G30", "G31")})); run_cells(ns)
    assert w.calls == TRAINS + READS[:2] and "waiting" in ns["CONFIRM_REFUSED"]
    kit.write_text(json.dumps({g: {"light": "home", "seen_on_video": True} for g in ("G30", "G31")})); w.calls.clear(); w.fail = "before"; ns, _ = notebook(tmp_path, monkeypatch, w)
    with pytest.raises(RuntimeError, match="STOP"):
        run_cells(ns)
    assert w.calls == ["team_assign.py", "video_G31"] and not list((root / "priv").glob("jersey3_G31*"))                          # it broke before the read: nothing was seen, it may be read
    w.calls.clear(); w.fail = "after"; ns, _ = notebook(tmp_path, monkeypatch, w)
    with pytest.raises(RuntimeError, match="STOP"):
        run_cells(ns)
    w.calls.clear(); w.fail = None; ns, _ = notebook(tmp_path, monkeypatch, w); run_cells(ns); assert w.calls == ["team_assign.py", "looks_G31"]                                       # the saved looks are judged, the clip is not opened again
    assert json.loads((root / "vision_colab_out_jersey3" / "summary.json").read_text())["confirmation"]["verdict"] == "pass"


def test_the_notebook_refuses_other_videos_and_missing_inputs(tmp_path, monkeypatch):
    w = World(); ns, root = notebook(tmp_path, monkeypatch, w); extra = root / "clips" / "G32" / "099_x.mp4"; extra.write_bytes(b"v")
    for word, fix in (("whitelisted", extra.unlink), ("vclips_tracks_G32", None)):
        if fix is None:
            (root / "priv" / "vclips_tracks_G32_Still_3.json").unlink()
        with pytest.raises(RuntimeError, match=word):
            exec(CODE[3], ns)
        if fix:
            fix()
    ns["CLOTH_GAME"] = "G31"
    with pytest.raises(RuntimeError, match="refuses"):
        exec(CODE[3], ns)
    assert w.calls == []


def test_a_busy_font_server_is_asked_again_and_a_missing_file_stops_at_once(monkeypatch):
    """Known answers: two 503s and one broken connection, then the bytes; a 404 is asked once; a server that stays busy ends in its own error."""
    import io, urllib.error, urllib.request
    tool = _load_tool_for_fetch(); asked, slept = [], []
    monkeypatch.setattr(tool.time, "sleep", slept.append)
    busy = lambda code: urllib.error.HTTPError("https://example.test/f", code, "x", {}, None)

    def server(*answers):
        left = list(answers)

        def urlopen(url, timeout=None):
            asked.append(url); a = left.pop(0)
            if isinstance(a, Exception):
                raise a
            return io.BytesIO(a)
        return urlopen
    monkeypatch.setattr(urllib.request, "urlopen", server(busy(503), busy(503), ConnectionResetError("reset"), b"font"))
    assert tool.fetch("https://example.test/f", waits=(1, 2, 3)) == b"font" and slept == [1, 2, 3] and len(asked) == 4
    asked.clear(); slept.clear(); monkeypatch.setattr(urllib.request, "urlopen", server(busy(404), b"never"))
    with pytest.raises(urllib.error.HTTPError):
        tool.fetch("https://example.test/f", waits=(1, 2, 3))
    assert len(asked) == 1 and not slept
    asked.clear(); monkeypatch.setattr(urllib.request, "urlopen", server(*[busy(503)] * 3))
    with pytest.raises(urllib.error.HTTPError):
        tool.fetch("https://example.test/f", waits=(1, 2))
    assert len(asked) == 3 and slept == [1, 2]


def _load_tool_for_fetch():
    spec = importlib.util.spec_from_file_location("jersey_train_fetch", ROOT / "tools" / "vision" / "jersey_train.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_the_shape_report_names_the_odd_digit_and_no_other(monkeypatch):
    """Block digits with the 8 filled in: the report names digit 8 of every font set and nothing else; whole digits give one all-clear line."""
    good = synth.block_digits(0.16, 0.62, 0.0); bad = [m.copy() for m in good]; ys, xs = np.nonzero(bad[8]); bad[8][ys.min():ys.max() + 1, xs.min():xs.max() + 1] = True
    monkeypatch.setattr(jt.synth, "font_digits", lambda path, axes=None: bad)
    heads = [l for l in jt.digit_shapes("x") if not l.startswith("    ")]
    assert len(heads) == len(jt.TRAIN_SETS) + len(jt.HELD_OUT_SETS) and all(" digit 8: " in l and "font (1, 0), atlas (1, 0), usual (1, 2)" in l for l in heads)
    monkeypatch.setattr(jt.synth, "font_digits", lambda path, axes=None: good); assert jt.digit_shapes("x") == ["every digit of every font is one piece with its usual holes"]
