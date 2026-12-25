"""Synthetic tests for the fixed-centre camera fitted to point matches (decision record 02, first step): a known camera is
recovered from its own projections, clicked names are resolved, and a new frame is located from a keyframe. No footage."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
pytest.importorskip("scipy")

from msu_alpha.vision import court, ptz

_spec = importlib.util.spec_from_file_location("ptz_from_clicks", Path(__file__).resolve().parents[2] / "tools" / "vision" / "ptz_from_clicks.py")
tool = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(tool)

C_TRUE = np.array([28.0, 12.7, -9.0])            # a sideline main camera: 28 m from the basket axis, 9 m above the floor (z down)
COURT = court.court_block()
DIV = COURT["division_line_centre_y_m"]


def aim(target_xy, C=C_TRUE):
    """Pan and tilt that put a floor point on the principal point."""
    d = np.array([target_xy[0], target_xy[1], 0.0]) - C
    return float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d)))


def view(end="near", dx=0.0, f=2500.0, C=C_TRUE):
    """(pan, tilt, f) of a tight view of one key, shifted dx metres along the floor."""
    y = 4.0 if end == "near" else 2 * DIV - 4.0
    return (*aim((dx, y), C), f)


def clicks_of(cam, end, s_ft, s_base, names=ptz.landmarks(COURT).keys(), noise=0.0, seed=0, C=C_TRUE):
    L = ptz.landmarks(COURT, end, s_ft, s_base)
    px = ptz.project(C, *cam, np.array([L[k] for k in names])) + np.random.default_rng(seed).normal(0, noise, (len(names), 2))
    return {k: (float(u), float(v)) for k, (u, v) in zip(names, px)}


def frames_of(views, noise=0.0):
    """Clicked frames [(court, pixels)] of the near or far key seen with the given (end, dx, f) views."""
    out = []
    for n, (end, dx, f) in enumerate(views):
        L = ptz.landmarks(COURT, end); X = np.array(list(L.values()))
        out.append((X, ptz.project(C_TRUE, *view(end, dx, f), X) + np.random.default_rng(n).normal(0, noise, X.shape)))
    return out


VIEWS = [("near", 0.0, 2500.0), ("near", 2.0, 1800.0), ("far", 0.0, 2600.0), ("far", -3.0, 3200.0), ("near", -2.0, 3000.0)]


def test_project_agrees_with_the_homography_and_rays_invert_it():
    cam = view("near"); X = np.array([[0.0, 4.0], [1.8, 4.2], [-1.8, -1.6], [3.0, 8.0]])
    px = ptz.project(C_TRUE, *cam, X)
    assert np.allclose(px, court.apply_h(ptz.homography(C_TRUE, *cam), X), atol=1e-6)
    assert np.allclose(ptz.project(C_TRUE, *cam, np.array([[0.0, 4.0]])), [ptz.PP], atol=1e-6)      # the aimed point is the centre pixel
    d = ptz.rays(*cam, px); t = -C_TRUE[2] / d[:, 2]                                                   # follow each ray to the floor
    assert np.allclose(C_TRUE[:2] + d[:, :2] * t[:, None], X, atol=1e-6)
    assert np.isnan(ptz.project(C_TRUE, *cam, np.array([[60.0, 12.7]]))).all()                        # a point behind the camera


def test_fit_points_recovers_pan_tilt_and_focal_length():
    X = np.array(list(ptz.landmarks(COURT).values()))
    for cam in (view("near"), view("near", 3.0, 1500.0), view("near", -2.5, 4000.0)):
        pan, tilt, f, rms = ptz.fit_points(C_TRUE, X, ptz.project(C_TRUE, *cam, X))
        assert (pan - cam[0] + np.pi) % (2 * np.pi) - np.pi == pytest.approx(0, abs=1e-6) and tilt == pytest.approx(cam[1], abs=1e-6)
        assert f == pytest.approx(cam[2], rel=1e-5) and rms < 1e-4
    cam = view("near"); noisy = ptz.project(C_TRUE, *cam, X) + np.random.default_rng(1).normal(0, 1.5, X.shape)
    pan, tilt, f, rms = ptz.fit_points(C_TRUE, X, noisy)                                               # 1.5 px clicks: a small, bounded error
    back = court.apply_h(np.linalg.inv(ptz.homography(C_TRUE, pan, tilt, f)), ptz.project(C_TRUE, *cam, X))
    assert np.linalg.norm(back - X, axis=1).max() < 0.15 and 0.3 < rms < 3.0
    two = ptz.fit_points(C_TRUE, X[:2], ptz.project(C_TRUE, *cam, X[:2]))                              # two matches already fix three numbers
    assert two[2] == pytest.approx(cam[2], rel=1e-4)


def test_fit_camera_recovers_the_centre_and_refuses_a_mirrored_floor():
    gx, gy = np.meshgrid(np.linspace(-6, 6, 4), np.linspace(-1, 9, 4)); X = np.stack([gx.ravel(), gy.ravel()], 1)
    cam = view("near", 0.0, 1400.0); img = ptz.project(C_TRUE, *cam, X)
    C, pan, tilt, f, rms = ptz.fit_camera(X, img)
    assert np.allclose(C, C_TRUE, atol=0.05) and f == pytest.approx(1400.0, rel=0.01) and rms < 0.05 and C[2] < 0
    mirrored = ptz.fit_camera(X * [-1, 1], img)                                                        # same clicks, lane sides swapped
    assert mirrored[4] > 20 * max(rms, 0.5)                                                            # no camera above the floor sees that
    assert ptz.fit_camera(X[:3], img[:3]) is None


def test_solve_centre_recovers_the_centre_and_every_frame():
    fr = frames_of(VIEWS)
    C, par, rms = ptz.solve_centre(fr, C0=C_TRUE + [6.0, -2.0, 1.5])                                   # start 6 m off along the weak (depth) direction
    assert np.allclose(C, C_TRUE, atol=0.05) and rms < 0.05
    for (end, dx, f), p in zip(VIEWS, par):
        cam = view(end, dx, f)
        assert (p[0] - cam[0] + np.pi) % (2 * np.pi) - np.pi == pytest.approx(0, abs=2e-4) and p[1] == pytest.approx(cam[1], abs=2e-4) and p[2] == pytest.approx(f, rel=2e-3)
    C2, _, _ = ptz.solve_centre(fr)                                                                    # no start: from the single-frame cameras
    assert np.allclose(C2, C_TRUE, atol=0.05)
    Cn, _, rms_n = ptz.solve_centre(frames_of(VIEWS, noise=1.0))                                       # 1 px clicks: the centre moves, the floor barely
    assert np.linalg.norm(Cn - C_TRUE) < 6.0 and rms_n < 2.0
    with pytest.raises(ValueError):
        ptz.solve_centre([(f[0][:3], f[1][:3]) for f in fr])


def test_landmarks_pairs_are_independent_and_the_far_end_is_a_half_turn():
    a, b = ptz.landmarks(COURT, "near", 1, 1), ptz.landmarks(COURT, "near", -1, 1)
    assert a["FT_end_A"][0] == -b["FT_end_A"][0] and a["Base_corner_A"] == b["Base_corner_A"] and a["Arc_axis"] == b["Arc_axis"]
    assert a["FT_end_A"] == (-COURT["lane_half_width_m"], COURT["free_throw_line_far_edge_y_m"]) and a["Base_corner_B"][1] == COURT["end_line_y_m"]
    far = ptz.landmarks(COURT, "far", 1, 1)
    for k in a:                                                                                        # (x, y) -> (-x, 2 div - y): a rotation, so left stays left
        assert far[k] == pytest.approx((-a[k][0], 2 * DIV - a[k][1]))


@pytest.mark.parametrize("end,s_ft,s_base", [("near", 1, 1), ("near", -1, 1), ("far", 1, -1), ("far", -1, -1)])
def test_resolve_names_finds_the_reading_the_camera_saw(end, s_ft, s_base):
    cl = clicks_of(view(end), end, s_ft, s_base, noise=1.0)
    r = ptz.resolve_names(cl, COURT)                                                                   # no centre: camera above the floor, on the +x side
    assert (r["end"], r["s_ft"], r["s_base"]) == (end, s_ft, s_base) and r["rms_px"] < 3.0 and r["runner_up_px"] > 4 * r["rms_px"]
    assert r["C"][0] > 0 and r["C"][2] < 0
    assert np.allclose(ptz.project(r["C"], r["pan"], r["tilt"], r["f"], r["court"]), r["img"], atol=6.0)
    rc = ptz.resolve_names(cl, COURT, C=C_TRUE)                                                        # with the game's centre the end is decided by the fit
    assert (rc["end"], rc["s_ft"], rc["s_base"]) == (end, s_ft, s_base) and rc["rms_px"] < 3.0


def test_resolve_names_old_bug_case_and_too_few_points():
    """The bug this replaces swapped both pairs together: a frame whose pairs differ had no good reading (30 to 43 px)."""
    cl = clicks_of(view("near"), "near", 1, -1)
    r = ptz.resolve_names(cl, COURT)
    assert (r["s_ft"], r["s_base"]) == (1, -1) and r["rms_px"] < 0.1
    together = min(ptz.fit_camera(np.array([ptz.landmarks(COURT, "near", s, s)[k] for k in cl]), np.array(list(cl.values())))[4] for s in (1, -1))
    assert together > 10.0
    three = {k: cl[k] for k in ("FT_end_A", "FT_circle_top", "Arc_axis")}
    assert ptz.resolve_names(three, COURT) is None and ptz.resolve_names(three, COURT, C=C_TRUE)["s_ft"] == 1
    assert ptz.resolve_names({"FT_end_A": (1, 2), "not_a_name": (3, 4)}, COURT, C=C_TRUE) is None


# ------------------------------------------------------------------ keyframe matching on a rendered floor
def floor_texture(seed=0, px_per_m=40, x=(-12.0, 12.0), y=(-6.0, 16.0)):
    """A random painted floor (blobs and lettering-like boxes) and the matrix from court metres to its pixels."""
    rng = np.random.default_rng(seed); w, h = int((x[1] - x[0]) * px_per_m), int((y[1] - y[0]) * px_per_m)
    im = cv2.GaussianBlur(rng.integers(90, 170, (h, w), dtype=np.uint8), (0, 0), 3)
    for _ in range(400):
        p = (int(rng.integers(0, w)), int(rng.integers(0, h))); s = int(rng.integers(6, 28)); col = int(rng.integers(0, 255))
        if rng.random() < 0.5:
            cv2.circle(im, p, s, col, -1)
        else:
            cv2.rectangle(im, p, (p[0] + s, p[1] + int(s * rng.uniform(0.4, 2.0))), col, -1)
    return im, np.array([[px_per_m, 0, -x[0] * px_per_m], [0, px_per_m, -y[0] * px_per_m], [0, 0, 1.0]])


def render(tex, T, cam, C=C_TRUE):
    return cv2.warpPerspective(tex, ptz.homography(C, *cam) @ np.linalg.inv(T), (1280, 720), flags=cv2.INTER_LINEAR, borderValue=0)


def test_keyframe_match_locates_a_new_frame():
    tex, T = floor_texture()
    key, new = view("near", 0.0, 2000.0), view("near", 1.2, 2300.0)                                   # panned 1.2 m along the floor and zoomed in 15 %
    a, b = render(tex, T, new), render(tex, T, key)
    pa, pb = ptz.match_sift(a, b)
    assert len(pa) == len(pb) >= 50
    pan, tilt, f, inliers, rms = ptz.fit_from_keyframe(pa, pb, key)
    assert inliers >= 40 and rms < 1.5 and f == pytest.approx(new[2], rel=0.01)
    X = np.array(list(ptz.landmarks(COURT).values()))
    back = court.apply_h(np.linalg.inv(ptz.homography(C_TRUE, pan, tilt, f)), ptz.project(C_TRUE, *new, X))
    assert np.linalg.norm(back - X, axis=1).max() < 0.05                                               # metres on the floor
    assert ptz.fit_from_keyframe(pa[:5], pb[:5], key) is None
    other = render(floor_texture(seed=7)[0], T, key)                                                   # a different floor: nothing to carry over
    qa, qb = ptz.match_sift(a, other)
    fit = ptz.fit_from_keyframe(qa, qb, key)
    assert fit is None or fit[3] < tool.MIN_INLIERS
    empty = ptz.match_sift(np.zeros((90, 160), np.uint8), b)
    assert empty[0].shape == (0, 2)


# ------------------------------------------------------------------ the tool
def test_tool_refuses_games_that_are_not_training_games():
    assert tool.training_game("G32") == "G32"
    for g in ("G25", "G29", "G37", "G05", "gold_01"):
        with pytest.raises(SystemExit):
            tool.training_game(g)


def test_tool_metres_and_stats():
    cam = view("near"); X = np.array([[0.0, 4.0], [1.8, 4.2]])
    px = ptz.project(C_TRUE, *cam, X)
    assert np.allclose(tool.metres(C_TRUE, *cam, px, X), 0, atol=1e-6)
    assert np.allclose(tool.metres(C_TRUE, *cam, px, X + [0.3, 0.4]), 0.5, atol=1e-6)
    assert tool.stats([]) == {"n": 0} and tool.stats([1.0, 2.0, 3.0]) == {"n": 3, "median": 2.0, "p90": 2.8, "max": 3.0}


def synthetic_game(prefix="Arena", noise=0.0):
    """Five main-camera frames with all six clicks, one with three, and one still from a camera on the floor."""
    readings = [("near", 1, 1), ("near", -1, 1), ("far", 1, -1), ("far", -1, -1), ("near", 1, -1)]
    cl = {f"{prefix}_{n}": clicks_of(view(end, dx, f), r[0], r[1], r[2], noise=noise, seed=n) for n, ((end, dx, f), r) in enumerate(zip(VIEWS, readings))}
    cl[f"{prefix}_few"] = clicks_of(view("near", 1.0, 2200.0), "near", 1, 1, names=("FT_end_A", "FT_circle_top", "Arc_axis"))
    low = np.array([9.0, 3.0, -1.5])
    cl[f"{prefix}_low"] = clicks_of((*aim((0.0, 2.0), low), 900.0), "near", 1, 1, C=low)
    return cl, readings


def test_tool_solve_game_drops_the_other_camera_and_held_out_is_exact_without_noise():
    cl, readings = synthetic_game()
    s = tool.solve_game(cl, COURT)
    assert np.allclose(s["C"], C_TRUE, atol=0.05)
    assert [d[0] for d in s["dropped"]] == ["Arena_low"] and s["dropped"][0][2] == pytest.approx(1.5, abs=0.2)   # its own camera height
    assert set(s["few"]) == {"Arena_few"} and len(s["frames"]) == 5
    for n, r in enumerate(readings):
        f = s["frames"][f"Arena_{n}"]
        assert (f["end"], f["s_ft"], f["s_base"]) == r and f["rms_px"] < 0.2
    ho = tool.held_out(s["frames"], s["C"], 6)
    assert len(ho["joint"]) == 30 and max(ho["joint"]) < 0.02 and max(ho["other_frames"]) < 0.02 and max(ho["free_h"]) < 0.02
    assert max(ho["centre_shift_m"]) < 0.2 and tool.held_out(s["frames"], s["C"], 7)["joint"] == []
    noisy = tool.solve_game(synthetic_game(noise=1.5)[0], COURT)                                       # 1.5 px clicks
    hn = tool.held_out(noisy["frames"], noisy["C"], 6)
    assert np.median(hn["joint"]) < 0.15 and np.median(hn["joint"]) <= np.median(hn["free_h"])         # the three-number fit is the steadier one


def test_tool_end_to_end_on_rendered_stills(tmp_path):
    """Whole tool on a rendered game: clicks from the true cameras, stills of one painted floor, a second game on another
    floor as the negative. Held-out and keyframe errors must be centimetres; no keyframe may match the other floor."""
    views = {"A": [("near", 0.0, 2000.0), ("near", 1.0, 2300.0), ("near", -1.0, 1800.0), ("near", 0.5, 2600.0)],
             "B": [("near", 0.0, 2100.0), ("near", -0.8, 2400.0), ("near", 0.8, 1900.0)]}
    clicks = {}
    for g, (prefix, seed) in {"A": ("Alpha", 0), "B": ("Beta", 7)}.items():
        tex, T = floor_texture(seed)
        for n, (end, dx, f) in enumerate(views[g]):
            cam = view(end, dx, f)
            cv2.imwrite(str(tmp_path / f"{prefix}_{n}.png"), render(tex, T, cam))
            clicks[f"{prefix}_{n}"] = clicks_of(cam, end, 1, -1)
    (tmp_path / "points.json").write_text(json.dumps(clicks))
    out = tmp_path / "out.json"
    import sys
    argv = sys.argv
    sys.argv = ["ptz_from_clicks.py", "--points", str(tmp_path / "points.json"), "--frames", str(tmp_path), "--game", "Alpha=G32", "--game", "Beta=G35",
                "--out", str(out), "--private-out", str(tmp_path / "private")]
    try:
        tool.main()
    finally:
        sys.argv = argv
    res = json.loads(out.read_text())
    a = res["G32"]
    assert a["frames_in_centre_solve"] == 4 and a["held_out_point_m"]["frames"] == 4 and a["held_out_point_m"]["ptz_joint"]["n"] == 24
    assert a["held_out_point_m"]["ptz_joint"]["max"] < 0.02 and a["frames_dropped_not_main_camera"] == []
    k = res["pooled"]["sift_keyframe_test"]
    assert k["frames"] == 7 and k["matched_share"] == 1.0 and k["error_m_matched_frames"]["max"] < 0.05
    assert k["negative_pairs"] == 24 and k["negative_pairs_matched"] == 0
    assert "C" not in json.dumps(res) and (tmp_path / "private" / "ptz_from_clicks_rows.json").exists()   # the centre stays private
    sys.argv = ["ptz_from_clicks.py", "--points", str(tmp_path / "points.json"), "--frames", str(tmp_path), "--game", "Alpha=G32", "--game", "Beta=G26", "--out", str(out)]
    try:
        with pytest.raises(SystemExit):
            tool.main()
    finally:
        sys.argv = argv


# ------------------------------------------------------------------ reviewer's tests: guards, empty input, known answers
def test_fit_points_refuses_input_that_cannot_fix_three_numbers():
    """One match leaves the focal length free (the fit used to return its start value with zero residual), and empty,
    non-finite or mismatched input must fail loudly instead of deep inside the solver."""
    X = np.array(list(ptz.landmarks(COURT).values())); cam = view("near"); img = ptz.project(C_TRUE, *cam, X)
    for bad_X, bad_img in ((X[:1], img[:1]), (np.zeros((0, 2)), np.zeros((0, 2))), (X, img[:4]), (X, img * np.nan)):
        with pytest.raises(ValueError, match="fit_points needs"):
            ptz.fit_points(C_TRUE, bad_X, bad_img)
    with pytest.raises(ValueError):                                                                    # a one-point frame cannot enter the joint solve either
        ptz.solve_centre([(X, img), (X[:1], img[:1])], C0=C_TRUE)


def test_fit_points_takes_points_above_the_floor():
    """Known answer with N x 3 world points: the rim centres' height (3.048 m, z points down) mixed with floor points."""
    X = np.array([[0.0, 0.0, -COURT["rim_height_m"]], [-1.8, 4.2, 0.0], [1.8, 4.2, 0.0], [0.0, 6.75, 0.0], [0.9, -0.38, -3.5]])
    cam = view("near", 1.0, 2800.0); img = ptz.project(C_TRUE, *cam, X)
    assert img[0, 1] < ptz.project(C_TRUE, *cam, X[:1, :2])[0, 1] - 100                                # the rim is drawn well above the floor point under it
    pan, tilt, f, rms = ptz.fit_points(C_TRUE, X, img)
    assert (pan - cam[0] + np.pi) % (2 * np.pi) - np.pi == pytest.approx(0, abs=1e-6) and tilt == pytest.approx(cam[1], abs=1e-6)
    assert f == pytest.approx(2800.0, rel=1e-5) and rms < 1e-4


def test_one_pixel_of_click_error_is_a_few_centimetres_here():
    """Known answer for the metres measure: at 30 m slant range and 2500 px, one pixel across the view is range / f on the
    floor and one pixel down the picture is that divided by sin(tilt). This is the click-noise floor the results quote."""
    cam = view("near"); X = np.array([[0.0, 4.0]]); px = ptz.project(C_TRUE, *cam, X)
    rng = float(np.linalg.norm(np.array([0.0, 4.0, 0.0]) - C_TRUE))
    assert tool.metres(C_TRUE, *cam, px + [1.0, 0.0], X)[0] == pytest.approx(rng / cam[2], rel=0.01)
    assert tool.metres(C_TRUE, *cam, px + [0.0, 1.0], X)[0] == pytest.approx(rng / cam[2] / np.sin(cam[1]), rel=0.01)


def test_resolve_names_ignores_unusable_clicks_and_empty_input():
    cl = clicks_of(view("near"), "near", -1, 1)
    full = ptz.resolve_names(cl, COURT)
    broken = {**cl, "Arc_axis": (float("nan"), 300.0)}                                                 # a click the page saved without a number
    r = ptz.resolve_names(broken, COURT)
    assert "Arc_axis" not in r["names"] and len(r["names"]) == 5 and (r["s_ft"], r["s_base"]) == (full["s_ft"], full["s_base"]) == (-1, 1)
    assert ptz.resolve_names({}, COURT) is None and ptz.resolve_names({}, COURT, C=C_TRUE) is None
    assert ptz.resolve_names({k: (float("nan"), 1.0) for k in cl}, COURT) is None


def test_tool_held_out_with_nothing_or_little_to_hold_out():
    assert tool.held_out({}, C_TRUE, 6) == {"joint": [], "other_frames": [], "free_h": [], "centre_shift_m": [], "rows": []}
    with pytest.raises(SystemExit):                                                                    # no frames, or one frame: no common centre to speak of
        tool.solve_game({}, COURT)
    cl, _ = synthetic_game()
    with pytest.raises(SystemExit):
        tool.solve_game({"Arena_0": cl["Arena_0"]}, COURT)
    two = tool.solve_game({k: cl[k] for k in ("Arena_0", "Arena_2")}, COURT)                           # two frames: the joint answer exists,
    ho = tool.held_out(two["frames"], two["C"], 6)                                                     # 'centre from the other frames' does not (one other frame)
    assert len(ho["joint"]) == 12 and ho["other_frames"] == [] and len(ho["free_h"]) == 12 and max(ho["joint"]) < 0.05
    four = {k: {**r, "court": r["court"][:4], "img": r["img"][:4], "names": r["names"][:4]} for k, r in two["frames"].items()}
    h4 = tool.held_out(four, two["C"], 4)                                                              # 3 points remain: no free homography to compare with
    assert len(h4["joint"]) == 8 and h4["free_h"] == [] and tool.stats(h4["free_h"]) == {"n": 0}
    assert tool.held_out(four, two["C"], 6)["rows"] == []                                              # the 6-point rule excludes 4-point frames


def test_tool_rank_corr_known_answers():
    rows = [{"disagreement_m": d, "error_m": e} for d, e in ((0.1, 0.05), (0.2, 0.10), (0.3, 0.20), (0.4, 0.15))]
    assert tool.rank_corr(rows) == {"n": 4, "spearman": 0.8}
    assert tool.rank_corr(rows[:2]) == {"n": 2, "spearman": None} and tool.rank_corr([]) == {"n": 0, "spearman": None}
    assert tool.rank_corr([{"disagreement_m": 0.1, "error_m": e} for e in (0.1, 0.2, 0.3)])["spearman"] is None   # a constant score ranks nothing


def test_tool_negative_counter_counts_and_missing_inputs_stop_the_run(tmp_path):
    """The 'no negative matched' figure must be able to fail: a still of the SAME camera and floor passed as a negative
    has to be counted as matched. Also: a missing still and a frame prefix without a declared game stop the run."""
    tex, T = floor_texture(3); views = [("near", 0.0, 2000.0), ("near", 1.0, 2300.0), ("near", -1.0, 1800.0), ("near", 0.5, 2600.0)]
    clicks = {}
    for n, (end, dx, f) in enumerate(views):
        cv2.imwrite(str(tmp_path / f"Gamma_{n}.png"), render(tex, T, view(end, dx, f)))
        clicks[f"Gamma_{n}"] = clicks_of(view(end, dx, f), end, 1, 1)
    cv2.imwrite(str(tmp_path / "same_camera.png"), render(tex, T, view("near", 0.3, 2100.0)))
    cv2.imwrite(str(tmp_path / "other_floor.png"), render(floor_texture(11)[0], T, view("near", 0.3, 2100.0)))
    s = tool.solve_game(clicks, COURT)
    k = tool.keyframe_test(s, str(tmp_path), ("same_camera", "other_floor"))
    assert k["negative_pairs"] == 8 and k["negative_pairs_matched"] == 4                               # all four keyframes find the same-camera still, none the other floor
    assert k["frames_matched"] == 4 and k["pairs"] == 12 and k["error_m_matched_frames"]["max"] < 0.05
    assert k["frames_with_two_keyframes"] == 4 and k["disagreement_vs_error"]["n"] == 4
    with pytest.raises(SystemExit, match="not found"):
        tool.keyframe_test(s, str(tmp_path), ("no_such_still",))
    (tmp_path / "points.json").write_text(json.dumps({**clicks, "Delta_0": clicks["Gamma_0"]}))
    import sys
    argv = sys.argv
    sys.argv = ["ptz_from_clicks.py", "--points", str(tmp_path / "points.json"), "--frames", str(tmp_path), "--game", "Gamma=G32", "--out", str(tmp_path / "o.json")]
    try:
        with pytest.raises(SystemExit, match="Delta"):                                                 # clicks of an undeclared game are not read into a fit
            tool.main()
    finally:
        sys.argv = argv
    assert not (tmp_path / "o.json").exists()
