"""Known-answer tests for the joint keyframe adjustment (ptz_joint, amendment of 2026-12-26 to decision record 02): made-up
games of points with a known camera centre and known cameras, fixed seeds. No footage, no pictures."""
import copy
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("scipy")

from scipy.optimize import least_squares

from msu_alpha.vision import court, ptz, ptz_joint as pj

_spec = importlib.util.spec_from_file_location("tool_ptz_joint", Path(__file__).resolve().parents[2] / "tools" / "vision" / "ptz_joint.py")
tool = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(tool)

COURT = court.court_block()
TRUE_C = tool.SYN_C


@pytest.fixture(scope="module", autouse=True)
def _remember_single_frame_cameras():
    """ptz.fit_camera is a pure function and four fifths of the time of these tests, asked again and again for the same still: remembered here."""
    real, seen = ptz.fit_camera, {}

    def fit(X, img, min_height=1.0, pp=ptz.PP):
        k = (np.asarray(X, float).tobytes(), np.asarray(img, float).tobytes(), min_height, pp)
        if k not in seen:
            seen[k] = real(X, img, min_height, pp)
        return copy.deepcopy(seen[k])
    ptz.fit_camera = fit
    yield
    ptz.fit_camera = real


def game(**kw):
    return tool.synthetic_game(**{"seed": 1, "per_end": 3, "n_bridges": 6, "c": COURT, **kw})


def joint(g, arm="J", points=None):
    cur = pj.current_solve(points or g["points"], COURT); kept, rep = pj.loop_guard(g["edges"], g["ends"])
    return cur, pj.joint_solve(cur, kept, COURT, arm), rep


@pytest.fixture(scope="module")
def exact():
    return game()


@pytest.fixture(scope="module")
def noisy():
    return game(click_px=4.0, match_px=0.7, outliers=0.2, board_px=40.0)


def test_exact_clicks_and_matches_recover_the_centre_and_the_optimizer_finds_scipys_minimum(exact, noisy):
    _, s, rep = joint(exact)
    assert rep["ends_linked"] and rep["dropped_by_loops"] == 0 and s["fallback"] is None and not s["flagged"]
    assert np.linalg.norm(s["C"] - TRUE_C) < 0.01 and tool.true_floor_error(s, exact, COURT) < 0.005
    cur = pj.current_solve(noisy["points"], COURT); E = [{**e, "pa": e["pa"][:12], "pb": e["pb"][:12]} for e in noisy["edges"] if e["a"] in noisy["points"]]
    names = sorted(cur["cams"]); P = pj._Problem(names, cur["clicks"], E, "JL", pj.SETTINGS)
    x0 = np.concatenate([cur["C"], np.zeros(3), np.concatenate([[*cur["cams"][n][:2], np.log(cur["cams"][n][2])] for n in names])]); k = np.flatnonzero(P.free)

    def res(y):
        x = x0.copy(); x[k] = y
        return P.residual(x)
    x, cost, ok = P.solve(x0); ref = least_squares(res, x0[k], x_scale="jac", xtol=1e-12, ftol=1e-12, gtol=1e-12)
    assert ok and cost == pytest.approx(2 * ref.cost, rel=1e-6)


def test_matches_reduce_the_centre_error_when_one_ends_clicks_are_noisy():
    before, after = [], []
    for seed in range(3):
        g = game(seed=20 + seed, click_px=1.0, far_click_px=4.0, match_px=0.5); cur, s, _ = joint(g)
        before.append(np.linalg.norm(cur["C"] - TRUE_C)); after.append(np.linalg.norm(s["C"] - TRUE_C))
    assert np.mean(after) < 0.8 * np.mean(before)


def test_people_and_a_changing_board_leave_the_result_near_the_clean_solve():
    clean = game(click_px=1.0, match_px=0.5); dirty = game(click_px=1.0, match_px=0.5, outliers=0.3, board_px=40.0)
    assert clean["points"] == dirty["points"]
    a, b = joint(clean)[1], joint(dirty)[1]
    assert a["fallback"] is b["fallback"] is None
    for n in a["clicks"]:
        assert pj.floor_shift(a, a["cams"][n], b, b["cams"][n], pj.visible_floor(a, a["cams"][n], COURT)) < 0.05


def test_directions_whose_matches_disagree_in_several_pairs_are_dropped_once():
    g = game(match_px=0.3, board_px=9.0, raw=True)                    # the board's matches go straight into the solve
    _, s, _ = joint(g)
    assert s["matches_dropped_as_changing_boards"] > 20 and np.linalg.norm(s["C"] - TRUE_C) < 0.05


def test_error_falls_with_four_pixel_clicks_and_a_mild_lens_term_is_reported_as_it_is():
    r = tool.selftest(seeds=1)
    e = r["pinhole"]["true_floor_error_m_mean_over_games"]
    assert e["J"] < e["current"]
    lens = r["lens_term"]["true_floor_error_m_mean_over_games"]        # the lens the arms lack: no claim that they win, only that nothing explodes
    assert lens["J"] < 0.25 and lens["JL"] < 0.25


def _wrong_end_pair(g, near="near_0", far="far_0"):
    """The far key taken for the near one: the far still's own picture points matched to the near key turned by 180 degrees."""
    t = g["true"]; rng = np.random.default_rng(5); X = np.c_[rng.uniform(-5, 5, 400), rng.uniform(0, 9, 400)]; Y = np.c_[-X[:, 0], 2 * COURT["division_line_centre_y_m"] - X[:, 1]]
    a, b = tool._seen(t, t["cams"][near], X), tool._seen(t, t["cams"][far], Y); ok = ((a > 5) & (b > 5)).all(1) & (a[:, 0] < 1275) & (b[:, 0] < 1275) & (a[:, 1] < 590) & (b[:, 1] < 590)
    return {"a": near, "b": far, "pa": a[ok], "pb": b[ok], "inliers": int(ok.sum()), "spread": 0.3, **pj.pair_model(a[ok], b[ok])}


def test_a_wrong_end_pair_is_dropped_by_the_loop_guard():
    g = game(match_px=0.5); bad = _wrong_end_pair(g)
    kept, rep = pj.loop_guard(g["edges"] + [bad], g["ends"])
    assert bad["inliers"] >= 30 and ("near_0", "far_0") in rep["dropped_pairs"] and rep["dropped_by_loops"] == 1
    assert not any({e["a"], e["b"]} == {"near_0", "far_0"} for e in kept) and rep["ends_linked"]
    # without bridge frames nothing can check that pair: it is in no loop, and it is refused because it would join the ends
    only = [e for e in g["edges"] if not e["a"].startswith("bridge")]
    kept, rep = pj.loop_guard(only + [bad], g["ends"])
    assert rep["refused_pairs"] == [("near_0", "far_0")] and not rep["ends_linked"]


def test_without_bridge_frames_the_ends_stay_unlinked_and_the_fold_says_so():
    g = game(n_bridges=0); _, _, rep = joint(g)
    assert rep["ends_linked"] is False
    f = tool.one_end_out(g["points"], tool.truth_of(g["points"], COURT), g["edges"], g["ends"], [], "far", COURT)
    assert f["arms"]["J"]["bridged"] == 0 and f["arms"]["J"]["ratio"] is None and not f["guard"]["ends_linked"]
    assert pj.adoption([None, 0.5, 0.5, 0.5], [0, 4, 4, 4], 0.0)["void"] == ["a_fold_with_too_few_stills", "a_fold_without_an_error"]


def test_an_error_all_clicks_share_is_invisible_to_agreement_and_jack_m():
    g = game(click_shift_m=(0.6, 0.0)); cur, s, _ = joint(g); kept, _ = pj.loop_guard(g["edges"], g["ends"])
    jacks = pj.jackknife(g["points"], kept, COURT); src = {p: pj.sources(s, p, g["edges"], s["clicks"], COURT) for p in g["clip_of"]}
    d = [v for v in (pj.disagreement(s, x, COURT) for x in src.values()) if v is not None]
    assert len(d) >= 6 and max(d) < 0.02 and max(pj.jack_m(s, jacks, k, COURT) for k in sorted(g["points"])) < 0.02
    assert tool.true_floor_error(s, g, COURT) > 0.5                    # wrong by the planted 0.6 m, and nothing above moved


def test_a_leaning_pan_axis_is_recovered_by_the_leaning_arm_only():
    g = game(lean_deg=(0.4, 0.0), n_bridges=8, per_end=4); cur, plain, _ = joint(g); _, lean, _ = joint(g, "JL")
    assert np.degrees(lean["lean"]) == pytest.approx([0.4, 0.0], abs=0.05) and (plain["lean"] == 0).all()
    assert tool.true_floor_error(lean, g, COURT) < 0.01 < 0.03 < tool.true_floor_error(plain, g, COURT)
    n = "near_0"; X = np.array([[1.0, 4.0], [-2.0, 6.0]]); H = pj.homography(lean, lean["cams"][n])      # still a homography
    p = court.apply_h(H, X); assert np.allclose(pj.floor(lean, lean["cams"][n], p), X, atol=1e-6)


def test_the_lens_arm_is_a_diagnostic_that_finds_the_planted_term():
    g = game(k1=-0.004); _, s, _ = joint(g, "K1")
    assert s["k1"] == pytest.approx(-0.004, abs=2e-4)
    with pytest.raises(ValueError):
        pj.homography(s, s["cams"]["near_0"])


def test_pan_across_the_wrap_changes_nothing(exact):
    _, s, _ = joint(exact); pans = {n: v[0] for n, v in s["cams"].items()}
    assert min(pans.values()) < -2.5 and max(pans.values()) > 2.5       # the made-up camera looks across +-pi, as G35's does
    assert max(abs(float(pj.wrap(pans[n] - exact["true"]["cams"][n][0]))) for n in pans) < 1e-4
    cur = pj.current_solve(exact["points"], COURT); turned = {**cur, "cams": {n: (v[0] + (2 * np.pi if i % 2 else 0), *v[1:]) for i, (n, v) in enumerate(cur["cams"].items())}}
    t = pj.joint_solve(turned, pj.loop_guard(exact["edges"], exact["ends"])[0], COURT)
    assert np.allclose(t["C"], s["C"], atol=1e-6) and all(abs(float(pj.wrap(t["cams"][n][0] - pans[n]))) < 1e-7 for n in pans)


def test_held_out_clicks_replaced_by_garbage_leave_every_camera_bit_identical(noisy):
    held = [k for k in noisy["points"] if noisy["ends"][k] == "far"]; bad = copy.deepcopy(noisy["points"])
    for k in held:
        bad[k] = {n: (float(i * 97 % 1280), float(i * 31 % 700)) for i, n in enumerate(bad[k])}
    a, b = (tool.solve_arms(pj.fold_points(p, held), noisy["edges"], noisy["ends"], COURT)[0] for p in (noisy["points"], bad))
    for arm in a:
        assert (a[arm]["C"] == b[arm]["C"]).all() and a[arm]["cams"] == b[arm]["cams"] and not set(held) & set(a[arm]["clicks_from"])
        pj.assert_clean(a[arm]["clicks_from"], held)
    full = pj.current_solve(noisy["points"], COURT)
    with pytest.raises(pj.HeldOutLeak):                                  # a camera that knows them can not be scored on them
        pj.chain_errors({"current": full}, held, [], noisy["edges"], {}, COURT)


def test_every_gate_refuses_and_never_clamps(exact):
    cur = pj.current_solve(exact["points"], COURT); kept, _ = pj.loop_guard(exact["edges"], exact["ends"]); cam = cur["cams"]["near_0"]
    assert pj.camera_gate(cur, cam, COURT) is None
    assert pj.camera_gate(cur, (cam[0], cam[1], 150.0), COURT) == "focal" and pj.camera_gate(cur, (cam[0], cam[1], 9000.0), COURT) == "focal"
    assert pj.camera_gate(cur, (cam[0] + 1.2, cam[1], cam[2]), COURT) == "central_ray" and pj.camera_gate(cur, (cam[0], -0.2, cam[2]), COURT) == "central_ray"
    e = next(e for e in exact["edges"] if "near_0" in (e["a"], e["b"])); _, pk, pn = pj._side(e, e["b"] if e["a"] == "near_0" else e["a"])
    assert pj.carry(cur, (cam[0] + 1.2, *cam[1:]), pk, pn, COURT) == (None, "central_ray")
    # the centre moved too far: the whole game keeps the current method, camera by camera
    moved = {**cur, "C": cur["C"] + [3.0, 0, 0], "cov_C": np.zeros((3, 3))}; s = pj.joint_solve(moved, kept, COURT)
    assert s["fallback"] == "centre_moved" and s["cams"] == cur["cams"] and (s["C"] == moved["C"]).all() and s["centre_move_m"] > s["centre_move_limit_m"]
    # a still whose joint camera serves its clicks worse than its own fit did: refitted to its clicks and flagged
    pts = copy.deepcopy(exact["points"]); pts["near_1"] = {k: (u + 9.0, v) for k, (u, v) in pts["near_1"].items()}
    c2 = pj.current_solve(pts, COURT); s = pj.joint_solve(c2, kept, COURT)
    assert s["fallback"] is None and s["flagged"].get("near_1") == "click_rms"
    assert s["cams"]["near_1"] == pj.click_fit(s, c2["clicks"]["near_1"]["court"], c2["clicks"]["near_1"]["img"])[:3]


def test_bridge_choice_counts_and_spacing():
    ends = {"n": "near", "f": "far", "g": "far"}; C = TRUE_C; d = np.array([0.0, 14.0, 0.0]) - C
    pan, tilt = float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d)))
    kf = lambda k, n, dp=0.0: {"keyframe": k, "inliers": n, "pan": pan + dp, "tilt": tilt, "f": 1600.0}
    rows = [{"frame": i, "keyframes": [kf("n", 100 - i), kf("f", 200)]} for i in range(100)] + [{"frame": 200, "keyframes": [kf("n", 900), kf("f", 900, 0.4)]}, {"frame": 201, "keyframes": [kf("f", 900), kf("g", 900)]}]
    got = tool.pick_bridges([{"C": C.tolist(), "clip": "a.mp4", "frames_per_second": 30.0, "rows": rows}], ends)
    assert [g["frame"] for g in got] == [0, 15, 30, 45]                 # best first, 15 apart, 4 per pair; the wrong-end frame 200 and the one-end frame 201 are not taken
    assert len(tool.pick_bridges([{"C": C.tolist(), "clip": "a.mp4", "frames_per_second": 30.0, "rows": rows}], ends, {**tool.BRIDGE, "per_game": 3})) == 3


def test_adoption_rule_line_by_line():
    ok = pj.adoption([0.7, 0.8, 0.75, 0.9], [2, 4, 2, 4], 0.02); assert ok["adopt"] and ok["D"] == pytest.approx((0.7 * 0.8 * 0.75 * 0.9) ** 0.25)
    assert not pj.adoption([0.5, 0.5, 0.5, 1.11], [3, 3, 3, 3], 0.0)["adopt"] and not pj.adoption([0.81] * 4, [3] * 4, 0.0)["adopt"]
    assert not pj.adoption([0.5] * 4, [3] * 4, 0.021)["adopt"] and not pj.adoption([0.5] * 4, [3] * 4, None)["adopt"]
    assert pj.adoption([0.5] * 4, [2, 2, 2, 3], 0.0)["void"] == ["too_few_stills_bridged"]


def test_the_whole_measurement_runs_and_the_public_file_names_no_still(noisy):
    rec = tool.measure({"G32": noisy}, COURT); pub = tool.public(rec, "x", "made up"); text = json.dumps(pub, allow_nan=False)
    f = pub["games"]["G32"]["folds_clicks_out_picture_in"]
    assert [x["arms"]["J"]["bridged"] for x in f] == [3, 3] and all(0 < x["arms"]["J"]["current_m"] < 2 for x in f)
    assert rec["verdict"]["J"]["leave_one_out"]["stills"] == 6 and rec["verdict"]["J"]["void"] == ["too_few_stills_bridged"] and pub["adopted_arm"] is None
    assert not any(n in text for n in noisy["clip_of"]) and "clip_near" not in text
    assert all(k in pub["games"]["G32"]["internal_consistency_not_accuracy"]["arms"] for k in ("current", "J", "JL"))


def test_frozen_settings_can_not_be_changed_and_the_decision_runs_once(tmp_path):
    fr = {"settings": json.loads(json.dumps(pj.SETTINGS)), "bridge_rule": tool.BRIDGE, "games": {}}; fr["sha256"] = tool.digest(fr); p = tmp_path / tool.FROZEN
    p.write_text(json.dumps(fr)); assert tool.load_frozen(str(tmp_path))["sha256"] == fr["sha256"]
    p.write_text(json.dumps({**fr, "settings": {**fr["settings"], "match_px": 2.0}}))
    with pytest.raises(SystemExit):
        tool.load_frozen(str(tmp_path))
    other = {**fr, "settings": {**fr["settings"], "match_px": 2.0}}; other["sha256"] = tool.digest(other); p.write_text(json.dumps(other))
    with pytest.raises(SystemExit):
        tool.load_frozen(str(tmp_path))
    (tmp_path / tool.RECORD).write_text("{}")
    with pytest.raises(SystemExit):
        tool.cmd_decide(type("A", (), {"out_dir": str(tmp_path), "keyframes": "none", "summary": None}))


# ------------------------------------------------------------------ added by the reviewer
def test_a_wrong_end_pair_no_loop_of_three_checks_is_still_caught_when_the_ends_are_linked_already():
    g = game(match_px=0.5); bad = _wrong_end_pair(g); nb = {n: {e["b"] if e["a"] == n else e["a"] for e in g["edges"] if n in (e["a"], e["b"])} for n in ("near_0", "far_0")}
    shared = nb["near_0"] & nb["far_0"]; half = sorted(shared)[::2]
    E = [e for e in g["edges"] if not ({e["a"], e["b"]} & shared and "far_0" in (e["a"], e["b"]) and {e["a"], e["b"]} & set(half))
         and not ("near_0" in (e["a"], e["b"]) and {e["a"], e["b"]} & (shared - set(half)))]
    kept, rep = pj.loop_guard(E + [bad], g["ends"])
    assert rep["ends_linked"] and rep["in_no_loop"] >= 1                  # no picture sees both stills, so no loop of three holds the pair
    assert ("near_0", "far_0") in rep["dropped_pairs"] and not any({e["a"], e["b"]} == {"near_0", "far_0"} for e in kept) and len(kept) == len(E)


def test_an_unchecked_pair_inside_a_group_that_holds_both_ends_is_refused():
    """Four triangles in a row from a near still (p0) to a far one (p8), all sound, and one wrong pair p0-p8: its shortest loop has five pictures."""
    rng = np.random.default_rng(3); cams = [(0.1 * i, 0.3 + 0.02 * (i % 2), 2000.0) for i in range(9)]; tri = [(0, 1), (1, 2), (0, 2), (2, 3), (3, 4), (2, 4), (4, 5), (5, 6), (4, 6), (6, 7), (7, 8), (6, 8)]

    def edge(i, j, cam_i, cam_j):
        pa = np.c_[rng.uniform(300, 980, 60), rng.uniform(60, 560, 60)]; pb = ptz.project(np.zeros(3), *cam_j, ptz.rays(*cam_i, pa))
        return {"a": f"p{i}", "b": f"p{j}", "pa": pa, "pb": pb, "inliers": 60, "spread": 0.3, **pj.pair_model(pa, pb)}
    E = [edge(i, j, cams[i], cams[j]) for i, j in tri]; wrong = edge(0, 8, cams[0], (0.15, 0.3, 2000.0)); ends = {"p0": "near", "p8": "far"}
    kept, rep = pj.loop_guard(E + [wrong], ends)
    assert rep["ends_linked"] and rep["of_these_unchecked"] == 1 and rep["refused_pairs"] == [("p0", "p8")] and len(kept) == len(E)


def test_pictures_cut_off_when_boards_are_dropped_have_no_camera(monkeypatch):
    g = game(click_px=1.0, match_px=0.5); cur = pj.current_solve(g["points"], COURT); kept, _ = pj.loop_guard(g["edges"], g["ends"])
    monkeypatch.setattr(pj, "_changing_boards", lambda P, x, used, S: np.isin(P.e, [i for i, e in enumerate(used) if e["a"] == "bridge_00"]) & (np.arange(len(P.e)) != np.flatnonzero(np.isin(P.e, [i for i, e in enumerate(used) if e["a"] == "bridge_00"]))[0]))
    s = pj.joint_solve(cur, kept, COURT)
    assert s["fallback"] is None and s["unplaced"] == ["bridge_00"] and "bridge_00" not in s["cams"] and "bridge_01" in s["cams"]
    assert all(np.isfinite(v).all() for v in s["cams"].values())


def test_leave_one_out_takes_every_picture_of_the_clip_and_the_clicks_out(noisy, monkeypatch):
    own = "far_0"; clip_of = {**noisy["clip_of"], "bridge_00": noisy["clip_of"][own]}; seen = {}; real = tool.solve_arms

    def spy(points, edges, ends, c, arms=pj.ARMS):
        seen.update(points=set(points), pictures={e[k] for e in edges for k in ("a", "b")}, ends=set(ends)); return real(points, edges, ends, c, arms)
    monkeypatch.setattr(tool, "solve_arms", spy)
    r = tool.leave_one_out(noisy["points"], tool.truth_of(noisy["points"], COURT), noisy["edges"], noisy["ends"], clip_of, own, COURT)
    assert not {own, "bridge_00"} & (seen["points"] | seen["pictures"] | seen["ends"]) and "bridge_01" in seen["pictures"] and r["error_m"]["current"] < 1.0


def test_a_still_the_joint_arm_loses_is_counted_and_blocks_adoption():
    rows = [{"error_m": {"current": 0.1, "J": 0.05}}, {"error_m": {"current": 0.1, "J": None}}]
    p = tool.paired(rows, "J"); assert p["stills"] == 1 and p["stills_lost"] == 1 and tool.paired(rows[1:], "J") == {"stills": 0, "stills_lost": 1}
    fold = {"arms": {a: {"ratio": 0.5, "bridged": 4} for a in pj.ARMS}}; row = lambda j: {"error_m": {"current": 0.1, "J": j, "JL": 0.05, "K1": 0.05}}
    real = tool.measure_game
    try:
        tool.measure_game = lambda d, c: {"folds": [fold] * 4, "loo": [row(0.05), row(None)]}
        v = tool.measure({"G32": {}}, COURT)["verdict"]
    finally:
        tool.measure_game = real
    assert not v["J"]["adopt"] and v["J"]["lines"]["loo_at_most_0.02_m_worse"] is None and v["JL"]["adopt"]
