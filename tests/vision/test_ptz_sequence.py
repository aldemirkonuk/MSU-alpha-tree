"""Synthetic tests for registering every frame of a clip with the fixed-centre camera (decision record 02, the step after
the clicked stills): the library pieces with known answers, the registrar with an exact stand-in matcher (which is also the
proof that the matcher can be swapped), and the tool on a rendered clip with SIFT. No footage, no video decoding."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
pytest.importorskip("scipy")

from msu_alpha.vision import court, ptz

_TOOLS = Path(__file__).resolve().parents[2] / "tools" / "vision"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, _TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


seq = _load("ptz_sequence")
clicks_tool = _load("ptz_from_clicks")

C = seq.SYN_C
COURT = court.court_block()
SHAPE = (720, 1280)


def cam_at(y, f=2200.0, x=0.0):
    return (*seq.aim((x, y)), f)


def ang(a, b):
    return (a - b + np.pi) % (2 * np.pi) - np.pi


def assert_cam(row, cam, tol_ang=1e-5, tol_f=1e-3):
    assert abs(ang(row["pan"], cam[0])) < tol_ang and abs(row["tilt"] - cam[1]) < tol_ang and row["f"] == pytest.approx(cam[2], rel=tol_f)


# ------------------------------------------------------------------ (1) the per-game solve moved into the library
def game_clicks(noise=0.0):
    views = [("near", 0.0, 2500.0), ("near", 2.0, 1800.0), ("far", 0.0, 2600.0), ("far", -3.0, 3200.0), ("near", -2.0, 3000.0)]
    out = {}
    for n, (end, dx, f) in enumerate(views):
        L = ptz.landmarks(COURT, end); cam = cam_at(4.0 if end == "near" else 2 * COURT["division_line_centre_y_m"] - 4.0, f, dx)
        px = ptz.project(C, *cam, np.array(list(L.values()))) + np.random.default_rng(n).normal(0, noise, (len(L), 2))
        out[f"Arena_{n}"] = {k: (float(u), float(v)) for k, (u, v) in zip(L, px)}
    low = np.array([9.0, 3.0, -1.5]); L = ptz.landmarks(COURT, "near")                                 # a floor-level replay camera
    d = np.array([0.0, 2.0, 0.0]) - low
    px = ptz.project(low, float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d))), 900.0, np.array(list(L.values())))
    out["Arena_low"] = {k: (float(u), float(v)) for k, (u, v) in zip(L, px)}
    return out


def test_solve_game_is_in_the_library_and_the_tool_keeps_its_names():
    cl = game_clicks()
    s = ptz.solve_game(cl, COURT)
    assert np.allclose(s["C"], C, atol=0.05) and [d[0] for d in s["dropped"]] == ["Arena_low"] and len(s["frames"]) == 5
    assert max(r["rms_px"] for r in s["frames"].values()) < 0.2 and set(s) == {"C", "frames", "few", "dropped", "single"}
    t = clicks_tool.solve_game(cl, COURT, gate_px=1e6)                                                # the tool's name is the same solve; the gate is its argument:
    assert t["dropped"] == [] and len(t["frames"]) == 6 and set(t) == set(s)                          # without a gate the replay camera stays in and spoils the centre
    assert max(r["rms_px"] for r in t["frames"].values()) > ptz.GATE_PX
    assert clicks_tool.GATE_PX == ptz.GATE_PX == 6.0 and clicks_tool.MIN_INLIERS == ptz.MIN_INLIERS == 15 and clicks_tool.MAX_MATCH_RMS_PX == ptz.MAX_MATCH_RMS_PX == 3.0
    assert clicks_tool.BOTTOM_CUT == ptz.BOTTOM_CUT == 0.82 and clicks_tool.STATIC_PX == ptz.STATIC_PX == 1.5
    with pytest.raises(ptz.NoCommonCentre):                                                            # the library raises an error a caller can catch ...
        ptz.solve_game({"Arena_0": cl["Arena_0"]}, COURT)
    assert issubclass(ptz.NoCommonCentre, ValueError)
    with pytest.raises(SystemExit, match="fewer than 2 frames"):                                       # ... the tool still stops the run
        clicks_tool.solve_game({"Arena_0": cl["Arena_0"]}, COURT)


def test_score_run_still_reads_the_gate_and_the_solve_from_the_tool():
    """tools/vision/score_run.py (not this task's file) imports GATE_PX and solve_game from ptz_from_clicks.py by file."""
    src = (_TOOLS / "score_run.py").read_text()
    assert "_sibling.GATE_PX, _sibling.solve_game" in src and callable(clicks_tool.solve_game) and isinstance(clicks_tool.GATE_PX, float)


def test_matched_fit_is_the_frozen_rule():
    key, new = cam_at(4.0, 2000.0), cam_at(5.0, 2300.0)
    X = np.random.default_rng(0).uniform([-6, -1], [6, 10], (40, 2))
    pa, pb = ptz.project(C, *new, X), ptz.project(C, *key, X)
    fit = ptz.matched_fit(pa, pb, key)
    assert fit[3] == 40 and fit[4] < 1e-3 and fit[2] == pytest.approx(2300.0, rel=1e-5) and fit == ptz.fit_from_keyframe(pa, pb, key)
    assert ptz.matched_fit(pa[:14], pb[:14], key) is None and ptz.fit_from_keyframe(pa[:14], pb[:14], key) is not None   # 14 inliers: a fit, not a match
    assert clicks_tool.pair_fit(pa, pb, key) == fit and clicks_tool.pair_fit(pa[:14], pb[:14], key) is None


# ------------------------------------------------------------------ (2) library pieces, known answers
def test_to_floor_inverts_project_and_misses_above_the_horizon():
    cam = cam_at(8.0); X = np.array([[0.0, 8.0], [3.0, 2.0], [-7.0, 20.0]])
    assert np.allclose(ptz.to_floor(C, *cam, ptz.project(C, *cam, X)), X, atol=1e-9)
    up = (cam[0], -0.2, cam[2])                                                                        # tilted above the horizon (z points down)
    assert np.isnan(ptz.to_floor(C, *up, np.array([[640.0, 360.0]]))).all()


def test_floor_pixels_are_the_lattice_points_that_show_the_court():
    cam = cam_at(12.7, 2600.0)                                                                         # tight on mid court
    px = ptz.floor_pixels(C, cam, COURT, margin=30.0)                                                  # with a huge margin every lattice pixel counts
    assert px.shape == (144, 2) and np.allclose(px[0], [40.0, 40.0]) and np.allclose(px[-1], [1240.0, 680.0])   # cell centres of a 16 x 9 lattice
    on = ptz.floor_pixels(C, cam, COURT)                                                               # the court plus 1 m: the far rows of the picture are past the sideline
    Xon = ptz.to_floor(C, *cam, on)
    assert 72 <= len(on) < 144 and np.abs(Xon[:, 0]).max() <= COURT["sideline_x_m"] + 1.0 and on[:, 1].min() > 40.0
    wide = ptz.floor_pixels(C, cam_at(0.0, 1500.0), COURT)                                             # aimed at the near basket: part of the picture is behind the end line
    X = ptz.to_floor(C, *cam_at(0.0, 1500.0), wide)
    assert 0 < len(wide) < 144 and (np.abs(X[:, 0]) <= COURT["sideline_x_m"] + 1.0).all() and (X[:, 1] >= COURT["end_line_y_m"] - 1.0).all()
    assert len(ptz.floor_pixels(C, cam_at(0.0, 1500.0), COURT, margin=0.0)) < len(wide)
    assert ptz.floor_pixels(C, (cam[0], -0.3, cam[2]), COURT).shape == (0, 2)                          # looking at the roof: no floor
    assert len(ptz.floor_pixels(C, cam, COURT, n=(4, 2))) == 8


def test_disagreement_is_the_floor_distance_between_two_fits():
    cam = cam_at(12.7, 2600.0); px = ptz.floor_pixels(C, cam, COURT)
    assert ptz.disagreement_m(C, cam, cam, px) == 0.0
    delta = np.radians(0.5); other = (cam[0] + delta, cam[1], cam[2])
    # a pan error turns the floor about the vertical through the camera: every point moves by its horizontal range times the chord
    want = float((np.linalg.norm(ptz.to_floor(C, *cam, px) - C[:2], axis=1) * 2 * np.sin(delta / 2)).mean())
    assert ptz.disagreement_m(C, cam, other, px) == pytest.approx(want, rel=1e-9) and 0.2 < want < 0.3
    assert ptz.disagreement_m(C, other, cam, px) == pytest.approx(want, rel=1e-9)                      # symmetric
    assert np.isnan(ptz.disagreement_m(C, cam, other, np.zeros((0, 2))))                               # no visible floor: no score
    assert ptz.disagreement_m(C, cam, (cam[0], -0.3, cam[2]), px) == float("inf")                      # one fit sees no floor there


def test_spread_share_known_answers():
    full = np.random.default_rng(0).uniform(0, [1280, 720], (200000, 2))
    assert ptz.spread_share(full, SHAPE) == pytest.approx(0.64, rel=0.01)                              # the 10-90 % box of an evenly filled picture
    logo = full * [200 / 1280, 60 / 720] + [1000, 40]                                                  # a 200 x 60 px score bug
    assert ptz.spread_share(logo, SHAPE) == pytest.approx(0.64 * 200 * 60 / (1280 * 720), rel=0.01) and ptz.spread_share(logo, SHAPE) < ptz.MIN_SPREAD_SHARE / 2
    assert ptz.spread_share(np.vstack([logo[:80], [[10.0, 700.0]]]), SHAPE) < ptz.MIN_SPREAD_SHARE / 2   # one stray point far away does not widen it
    box = full * [256 / 1280, 144 / 720] + [300, 200]                                                  # the line itself: an evenly filled 4 % of the picture
    assert ptz.spread_share(box, SHAPE) == pytest.approx(ptz.MIN_SPREAD_SHARE, rel=0.04)
    assert ptz.spread_share(np.array([[0.0, 0.0], [100.0, 0.0], [100.0, 50.0], [0.0, 50.0], [50.0, 25.0]]), SHAPE) == pytest.approx(100 * 50 / (720 * 1280))
    assert ptz.spread_share(full[:2], SHAPE) == 0.0 and ptz.spread_share(np.zeros((0, 2)), SHAPE) == 0.0


def test_sift_matcher_is_match_sift_and_unknown_matchers_are_refused():
    world = seq.synthetic_world(3)
    a, b = seq.render(world, cam_at(5.0, 2300.0), None), seq.render(world, cam_at(4.0, 2000.0), None)
    m = ptz.make_matcher("sift", n_features=800)
    assert isinstance(m, ptz.SiftMatcher) and ptz.MATCHERS["sift"] is ptz.SiftMatcher
    fa, fb = m.features(a), m.features(b)
    pa, pb = m.match(fa, fb); qa, qb = ptz.match_sift(a, b, n_features=800)
    assert len(pa) >= 50 and np.array_equal(pa, qa) and np.array_equal(pb, qb)
    mask = np.zeros(a.shape, np.uint8); mask[:, :640] = 255
    assert m.features(a, mask)[0][:, 0].max() <= 640                                                   # the mask is honoured
    empty = m.match(m.features(np.zeros((90, 160), np.uint8)), fb)
    assert empty[0].shape == (0, 2) and empty[1].shape == (0, 2)
    with pytest.raises(ValueError, match="unknown matcher"):
        ptz.make_matcher("superglue")


# ------------------------------------------------------------------ (3) one keyframe as a source
def pairs(new, key, n=60, seed=0, lo=(-7, -1), hi=(7, 26)):
    """Exact matches of floor points seen by both cameras."""
    X = np.random.default_rng(seed).uniform(lo, hi, (4000, 2))
    pa, pb = ptz.project(C, *new, X), ptz.project(C, *key, X)
    ok = ((pa > 0) & (pa < [1280, 720 * ptz.BOTTOM_CUT]) & (pb > 0) & (pb < [1280, 720 * ptz.BOTTOM_CUT])).all(1)
    return pa[ok][:n], pb[ok][:n]


def test_keyframe_source_fits_and_carries_its_inlier_rays():
    key, new = cam_at(4.0, 2000.0), cam_at(6.0, 2400.0)
    pa, pb = pairs(new, key)
    s = ptz.keyframe_source(pa, pb, key)
    assert s["inliers"] == 60 and s["rms_px"] < 1e-3 and abs(ang(s["pan"], new[0])) < 1e-6 and s["f"] == pytest.approx(2400.0, rel=1e-5)
    assert s["px"].shape == (60, 2) and s["rays"].shape == (60, 3) and s["spread"] == ptz.spread_share(pa, SHAPE) > ptz.MIN_SPREAD_SHARE
    assert np.allclose(ptz.project(np.zeros(3), *new, s["rays"]), s["px"], atol=1e-6)                  # the rays are world directions: the new camera puts them on its pixels
    rng = np.random.default_rng(1)                                                                     # 30 % wrong matches (players, crowd): RANSAC removes them
    bad = np.vstack([pa, rng.uniform(0, [1280, 590], (25, 2))]), np.vstack([pb, rng.uniform(0, [1280, 590], (25, 2))])
    r = ptz.keyframe_source(*bad, key)
    assert 60 <= r["inliers"] <= 62 and abs(ang(r["pan"], new[0])) < 1e-4
    assert ptz.keyframe_source(pa[:14], pb[:14], key) is None and ptz.keyframe_source(pa[:14], pb[:14], key, min_inliers=10) is not None
    assert ptz.keyframe_source(np.zeros((0, 2)), np.zeros((0, 2)), key) is None
    noisy = pa + rng.normal(0, 4.0, pa.shape)                                                          # matches the model cannot fit within the residual line
    assert ptz.keyframe_source(noisy, pb, key, max_rms_px=0.5) is None


def test_keyframe_source_guards_against_graphics_and_small_patches():
    key, new = cam_at(4.0, 2000.0), cam_at(6.0, 2400.0)
    pa, pb = pairs(new, key, n=40)
    rng = np.random.default_rng(2); logo = rng.uniform([1000, 40], [1200, 100], (80, 2))               # a score bug: the same pixels in both pictures
    s = ptz.keyframe_source(np.vstack([pa, logo]), np.vstack([pb, logo]), key)
    assert s["inliers"] == 40 and abs(ang(s["pan"], new[0])) < 1e-6                                    # the floor wins although the logo has twice the matches
    blind = ptz.keyframe_source(np.vstack([pa, logo]), np.vstack([pb, logo]), key, drop_static=False)  # what the guard prevents: the camera 'did not move'
    assert blind is None or (blind["inliers"] >= 80 and abs(ang(blind["pan"], new[0])) > 0.01)
    assert ptz.keyframe_source(logo, logo, key) is None                                                # only the logo matched: too small a patch to fix a camera
    assert ptz.keyframe_source(logo, logo, key, min_spread=0.0) is not None
    same_a, same_b = pairs(key, key)                                                                   # the frame IS the keyframe's view: nothing moved, and that is a match
    same = ptz.keyframe_source(same_a, same_b, key)
    assert same["inliers"] == 60 and abs(ang(same["pan"], key[0])) < 1e-9 and same["f"] == pytest.approx(key[2])
    small_a, small_b = pairs(new, key, n=40, lo=(-0.5, 5.5), hi=(0.5, 6.5))                            # real floor, but one square metre of it
    assert ptz.spread_share(small_a, SHAPE) < ptz.MIN_SPREAD_SHARE and ptz.keyframe_source(small_a, small_b, key) is None


# ------------------------------------------------------------------ (4) the registrar, with an exact stand-in matcher
class Oracle:
    """A matcher that knows the cameras: 'features' are the true camera of a picture, matches are the floor points both see.
    It has the two methods of ptz.SiftMatcher and nothing else, which is all the registrar may rely on."""
    name = "oracle"
    GRID = np.stack(np.meshgrid(np.arange(-7.25, 7.5, 0.5), np.arange(-1.25, 27.0, 0.5)), -1).reshape(-1, 2)

    def __init__(self):
        self.calls = []

    def features(self, cam, mask=None):
        return {"cam": cam}

    def match(self, a, b):
        self.calls.append((a, b))
        if a["cam"] is None or b["cam"] is None:
            return np.zeros((0, 2)), np.zeros((0, 2))
        pa, pb = ptz.project(C, *a["cam"], self.GRID), ptz.project(C, *b["cam"], self.GRID)
        ok = ((pa > 0) & (pa < [1280, 720]) & (pb > 0) & (pb < [1280, 720])).all(1)
        return pa[ok], pb[ok]


def keys_at(m, specs, wrong=None, deg=0.5):
    """Keyframes [(name, y, f)]; the one named `wrong` is matched at its true view but carries a pan off by deg."""
    out = []
    for name, y, f in specs:
        true = cam_at(y, f)
        out.append({"name": name, "cam": (true[0] + np.radians(deg), true[1], true[2]) if name == wrong else true, "feat": m.features(true)})
    return out


SPECS = (("A", 3.0, 2000.0), ("B", 8.0, 2200.0), ("C", 13.0, 1900.0))


def test_registrar_recovers_a_panning_zooming_camera_and_scores_it():
    m = Oracle(); reg = ptz.SequenceRegistrar(C, keys_at(m, SPECS), m, COURT)
    path = [cam_at(4.0 + 0.5 * i, 2000.0 + 40.0 * i, 0.3 * np.sin(i)) for i in range(14)]
    rows = [reg.step(m.features(cam)) for cam in path]
    for i, (r, cam) in enumerate(zip(rows, path)):
        assert_cam(r, cam); assert r["frame"] == i and r["status"] == "keyframes" and r["n_sources"] >= 2 and r["chain"] == 0
        assert r["score_m"] < 1e-6 and r["score_max_m"] < 1e-6 and r["accepted"] is True and r["rms_px"] < 1e-3
        assert r["inliers"] == sum(k["inliers"] for k in r["keyframes"]) and r["keyframes_tried"] == 3
        assert [k["inliers"] for k in r["keyframes"]] == sorted((k["inliers"] for k in r["keyframes"]), reverse=True)
        assert {k["keyframe"] for k in r["keyframes"]} <= {"A", "B", "C"} and len({k["keyframe"] for k in r["keyframes"]}) == r["n_sources"]
    json.dumps(rows)                                                                                   # rows are plain numbers and names
    assert reg.step(m.features(path[0]), index=250)["frame"] == 250


def test_one_source_only_is_never_accepted():
    m = Oracle(); reg = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:1]), m, COURT)
    for i in range(5):
        cam = cam_at(3.0 + 0.5 * i, 2100.0)
        r = reg.step(m.features(cam))
        assert_cam(r, cam)                                                                             # the camera is right ...
        assert r["status"] == "keyframes" and r["n_sources"] == 1 and r["score_m"] is None and r["score_max_m"] is None and r["accepted"] is False   # ... and still unaccepted
    with pytest.raises(ValueError, match="unique"):                                                    # the same keyframe twice is not two sources
        ptz.SequenceRegistrar(C, keys_at(m, SPECS[:1]) * 2, m, COURT)


def test_score_rises_by_the_known_amount_when_a_keyframe_is_wrong():
    m = Oracle(); cam = cam_at(5.5, 2100.0); feat = m.features(cam); deg = 0.5
    clean = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:2]), m, COURT).step(feat)
    bad = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:2], wrong="B", deg=deg), m, COURT).step(feat)
    assert clean["score_m"] < 1e-6 and clean["accepted"]
    ranges = np.linalg.norm(ptz.to_floor(C, *cam, ptz.floor_pixels(C, (bad["pan"], bad["tilt"], bad["f"]), COURT)) - C[:2], axis=1)
    assert bad["score_m"] == pytest.approx(float(ranges.mean()) * 2 * np.sin(np.radians(deg) / 2), rel=0.02) and 0.2 < bad["score_m"] < 0.3
    assert bad["accepted"] is True                                                                     # 0.25 m is under the provisional 0.30 m line ...
    assert ptz.SequenceRegistrar(C, keys_at(m, SPECS[:2], wrong="B", deg=deg), m, COURT, accept_m=0.1).step(feat)["accepted"] is False
    worse = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:2], wrong="B", deg=2.0), m, COURT).step(feat)   # ... a 2 degree keyframe is about a metre
    assert 0.8 < worse["score_m"] < 1.2 and worse["accepted"] is False and worse["status"] == "keyframes" and worse["pan"] is not None
    # three sources, the wrong one with the fewest inliers: the two scored sources agree, only the all-pairs score sees it
    third = ptz.SequenceRegistrar(C, keys_at(m, SPECS, wrong="C", deg=2.0), m, COURT).step(m.features(cam_at(5.0, 2100.0)))
    assert [k["keyframe"] for k in third["keyframes"]][2] == "C" and third["score_m"] < 1e-6 and third["score_max_m"] > 0.8 and third["accepted"] is True


def test_frames_no_keyframe_matches_are_chained_then_lost_and_never_accepted():
    m = Oracle(); reg = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:2]), m, COURT, max_chain=3)
    path = [cam_at(10.0 + 3.0 * i, 3400.0) for i in range(9)]                                           # walks off the keyframes towards the far end, tight
    rows = [reg.step(m.features(cam)) for cam in path]
    status = [r["status"] for r in rows]
    first = status.index("chained")
    assert first == 4 and rows[3]["n_sources"] == 1 and status[:first] == ["keyframes"] * first and status[first:first + 3] == ["chained"] * 3 and status[first + 3:] == ["lost"] * (6 - first)
    assert [r["chain"] for r in rows[first:first + 3]] == [1, 2, 3]
    for r, cam in zip(rows[first:first + 3], path[first:]):
        assert_cam(r, cam); assert r["accepted"] is False and r["n_sources"] == 0 and r["score_m"] is None and r["inliers"] >= ptz.MIN_INLIERS
    for r in rows[first + 3:]:
        assert r["pan"] is None and r["f"] is None and r["accepted"] is False and r["inliers"] == 0
    back = reg.step(m.features(cam_at(5.0, 2100.0)))                                                   # the keyframes take over again, no memory of the loss
    assert back["status"] == "keyframes" and back["accepted"] and back["chain"] == 0
    blank = reg.step(m.features(None))                                                                 # a cut to something else: no keyframe, no previous frame
    assert blank["status"] == "lost" and reg.prev_cam is None
    cut = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:2]), m, COURT, max_chain=3)                       # the frame that was chained above, now right after a cut:
    assert [cut.step(m.features(cam))["status"] for cam in (path[3], None, path[4])] == ["keyframes", "lost", "lost"]   # nothing to chain from
    never = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:2]), m, COURT, max_chain=0)
    assert [never.step(m.features(cam))["status"] for cam in path[first - 1:first + 1]] == ["keyframes", "lost"]


def test_max_keyframes_tries_the_nearest_views_first():
    specs = SPECS + (("D", 18.0, 2000.0), ("E", 23.0, 2000.0))
    m = Oracle(); reg = ptz.SequenceRegistrar(C, keys_at(m, specs), m, COURT, max_keyframes=2)
    first = reg.step(m.features(cam_at(20.0, 2400.0)))
    assert first["keyframes_tried"] == 5                                                               # no previous fit: every keyframe is tried
    m.calls.clear()
    second = reg.step(m.features(cam_at(20.5, 2400.0)))
    assert second["keyframes_tried"] == 2 and {k["keyframe"] for k in second["keyframes"]} == {"D", "E"} and second["accepted"]
    assert len(m.calls) == 2 and second["score_m"] < 1e-6
    assert_cam(second, cam_at(20.5, 2400.0))
    far = reg.step(m.features(cam_at(4.0, 2400.0)))                                                    # a jump: the two nearest do not match, so the search goes on
    assert far["keyframes_tried"] == 3 and far["status"] == "keyframes" and {k["keyframe"] for k in far["keyframes"]} == {"C", "D"}   # E, D, C tried
    assert_cam(far, cam_at(4.0, 2400.0))


def test_a_matcher_is_swapped_in_through_the_registry():
    ptz.MATCHERS["oracle"] = Oracle
    try:
        m = ptz.make_matcher("oracle")
        r = ptz.SequenceRegistrar(C, keys_at(m, SPECS), m, COURT).step(m.features(cam_at(6.0, 2000.0)))
        assert isinstance(m, Oracle) and r["accepted"]
    finally:
        del ptz.MATCHERS["oracle"]
    with pytest.raises(ValueError):
        ptz.make_matcher("oracle")


def test_the_chained_start_cannot_hold_a_fit_on_a_stale_view():
    """The previous frame's fit is only the start of the least squares: after a jump of the camera the answer is the new view."""
    m = Oracle(); reg = ptz.SequenceRegistrar(C, keys_at(m, SPECS), m, COURT)
    reg.step(m.features(cam_at(3.0, 1800.0)))
    jump = cam_at(13.0, 3000.0)
    assert_cam(reg.step(m.features(jump)), jump)


# ------------------------------------------------------------------ (5) the tool: helpers with known answers
def test_tool_refuses_games_that_are_not_training_games():
    assert seq.training_game("G30") == "G30"
    for g in ("G25", "G29", "G37", "G05", "gold_01"):
        with pytest.raises(SystemExit, match="not a development training game"):
            seq.training_game(g)


def test_tool_stats_interval_mask_and_boxes(tmp_path):
    assert seq.stats([]) == {"n": 0} and seq.stats([None, None]) == {"n": 0}
    assert seq.stats([1.0, None, 2.0, 3.0]) == {"n": 3, "median": 2.0, "p90": 2.8, "max": 3.0}
    assert seq.median_interval([1.0, 2.0, 3.0]) is None and seq.median_interval([5.0] * 9) == [5.0, 5.0]
    lo, hi = seq.median_interval(list(range(101)))
    assert lo < 50 < hi and 35 <= lo and hi <= 65
    m = seq.frame_mask(SHAPE)
    assert m.shape == SHAPE and m[int(720 * 0.82) - 1].all() and not m[int(720 * 0.82):].any()
    base = np.full(SHAPE, 255, np.uint8); base[:50, :200] = 0
    m = seq.frame_mask(SHAPE, np.array([[100.0, 200.0, 140.0, 300.0]]), base)
    assert not m[:50, :200].any() and not m[196:304, 96:144].any() and m[195, 120] == 255 and m[250, 150] == 255
    np.savez(tmp_path / "dets.npz", frame=np.array([2, 0, 2], np.int32), box=np.array([[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12]], np.float32))
    b = seq.boxes_by_frame(str(tmp_path / "dets.npz"))
    assert set(b) == {0, 2} and b[0].tolist() == [[5, 6, 7, 8]] and b[2].tolist() == [[1, 2, 3, 4], [9, 10, 11, 12]]
    np.savez(tmp_path / "none.npz", frame=np.zeros(0, np.int32), box=np.zeros((0, 4), np.float32))
    assert seq.boxes_by_frame(str(tmp_path / "none.npz")) == {}


def test_tool_summary_and_homographies_known_answers():
    base = {"pan": 0.1, "tilt": 0.3, "f": 2000.0, "inliers": 100, "seconds": 0.5}
    rows = [{**base, "status": "keyframes", "n_sources": 2, "score_m": 0.1, "score_max_m": 0.1, "accepted": True},
            {**base, "status": "keyframes", "n_sources": 3, "score_m": 0.5, "score_max_m": 0.7, "accepted": False},
            {**base, "status": "keyframes", "n_sources": 1, "score_m": None, "score_max_m": None, "accepted": False},
            {**base, "status": "chained", "n_sources": 0, "score_m": None, "score_max_m": None, "accepted": False},
            {"pan": None, "tilt": None, "f": None, "inliers": 0, "seconds": 0.1, "status": "lost", "n_sources": 0, "score_m": None, "score_max_m": None, "accepted": False}]
    s = seq.summarise(rows)
    assert (s["frames"], s["registered_from_keyframes"], s["chained_from_previous_frame"], s["lost"]) == (5, 3, 1, 1)
    assert (s["one_source_only_unaccepted"], s["two_or_more_sources"], s["accepted"], s["accepted_share"]) == (1, 2, 1, 0.2)
    assert s["runtime_score_m"] == {"n": 2, "median": 0.3, "p90": 0.46, "max": 0.5} and s["runtime_score_max_pair_m"]["max"] == 0.7
    assert s["inliers_registered_frames"]["n"] == 4 and s["keyframes_matched_per_frame"]["max"] == 3.0
    assert seq.summarise([])["frames"] == 0 and seq.summarise([])["accepted_share"] == 0.0
    H = seq.homographies(rows, C, ptz.PP)
    assert H.shape == (5, 3, 3) and np.isnan(H[4]).all() and np.allclose(H[0], ptz.homography(C, 0.1, 0.3, 2000.0))


def test_synthetic_render_is_the_known_camera():
    world = seq.synthetic_world(1); cam = cam_at(10.0, 1500.0)
    img = seq.render(world, cam, None, noise=0.0)
    assert img.shape == SHAPE and img.dtype == np.uint8 and (img > 0).mean() > 0.7               # the rest is past the painted floor's near edge
    rng = np.random.default_rng(0)
    X = rng.uniform([-7, 2], [7, 18], (600, 2))                                                        # floor points: the picture shows the floor paint there
    px = ptz.project(C, *cam, X); ok = ((px > 2) & (px < [1277, 717])).all(1)
    tex = court.apply_h(world["Tf"], X[ok]); a = img[np.round(px[ok, 1]).astype(int), np.round(px[ok, 0]).astype(int)].astype(float)
    b = world["floor"][np.round(tex[:, 1]).astype(int), np.round(tex[:, 0]).astype(int)].astype(float)
    assert ok.sum() > 300 and np.median(np.abs(a - b)) < 6
    W = np.stack([np.full(600, world["wall_x"]), rng.uniform(2, 18, 600), rng.uniform(-5.0, -0.5, 600)], 1)   # wall points, 0.5 to 5 m above the floor
    px = ptz.project(C, *cam, W); ok = ((px > 2) & (px < [1277, 717])).all(1)
    tex = court.apply_h(world["Tw"], W[ok][:, 1:]); a = img[np.round(px[ok, 1]).astype(int), np.round(px[ok, 0]).astype(int)].astype(float)
    b = world["wall"][np.round(tex[:, 1]).astype(int), np.round(tex[:, 0]).astype(int)].astype(float)
    assert ok.sum() > 100 and np.median(np.abs(a - b)) < 6                                             # the off-floor plane is drawn by the same camera
    moving = seq.render(world, cam, 0.0, noise=0.0); later = seq.render(world, cam, 1.0, noise=0.0)
    assert (moving != img).mean() > 0.001 and (moving != later).mean() > 0.001                         # occluders are there and they move
    line = ptz.project(C, *cam, np.array([[0.0, COURT["division_line_centre_y_m"]]]))[0].round().astype(int)
    assert img[line[1] - 2:line[1] + 3, line[0] - 2:line[0] + 3].max() > 240                           # the division line is painted
    noisy = seq.render(world, cam, None, noise=2.0, seed=4)
    assert 1.0 < np.std(noisy.astype(float) - img) < 3.0


def test_synthetic_path_and_keyframes_known_answers():
    path = seq.synthetic_path(31, fps=30.0, y=(3.0, 20.0), f=(1900.0, 2500.0))
    assert len(path) == 31 and path[0][0] == 0.0 and path[-1][0] == pytest.approx(1.0)
    assert np.allclose(ptz.to_floor(C, *path[0][1], np.array([ptz.PP])), [[0.0, 3.0]], atol=1e-6) and path[0][1][2] == pytest.approx(1900.0)
    assert np.allclose(ptz.to_floor(C, *path[-1][1], np.array([ptz.PP])), [[0.0, 20.0]], atol=1e-6) and path[-1][1][2] == pytest.approx(2500.0)
    assert seq.aim((0.0, 12.7))[0] == pytest.approx(np.pi) and seq.aim((0.0, 12.7))[1] == pytest.approx(np.arctan2(9.0, 28.0))
    world = seq.synthetic_world(1); m = ptz.make_matcher("sift", n_features=50)
    exact = seq.synthetic_keyframes(world, m); clicked = seq.synthetic_keyframes(world, m, click_noise=1.5)
    assert [k["name"] for k in exact] == ["K0", "K1", "K2", "K3"] and all(k["cam"] == k["true"] for k in exact)
    err = [seq.floor_error_m(k["cam"], k["true"], COURT) for k in clicked]
    assert all(k["cam"] != k["true"] for k in clicked) and 0.0 < max(err) < 0.3 and seq.floor_error_m(exact[0]["cam"], exact[0]["true"], COURT) == 0.0
    cam = exact[1]["true"]; delta = np.radians(1.0)                                                    # the error measure is the score's measure against the truth
    px = ptz.floor_pixels(C, cam, COURT)
    assert seq.floor_error_m((cam[0] + delta, cam[1], cam[2]), cam, COURT) == pytest.approx(
        float((np.linalg.norm(ptz.to_floor(C, *cam, px) - C[:2], axis=1) * 2 * np.sin(delta / 2)).mean()), rel=1e-9)
    assert seq._spearman([1, 2, 3, 4], [1, 2, 4, 3]) == 0.8 and seq._spearman([1, 2], [1, 2]) is None and seq._spearman([1, 1, 1], [1, 2, 3]) is None


# ------------------------------------------------------------------ (6) the tool with SIFT on a rendered clip
def test_selftest_recovers_the_camera_flags_one_source_frames_and_sees_a_wrong_keyframe():
    """The claim of the task on a short rendered clip (24 frames, 4 keyframes, 1500 SIFT features): stated error bounds, the
    one-source flag, and a score that rises when one keyframe's pan is deliberately off. Synthetic only."""
    r = seq.selftest(n_frames=24, seed=0, n_features=1500)
    assert "no real clip has been registered" in r["what"] and r["frames"] == 24 and r["keyframes"] == 4
    e = r["exact_keyframes"]
    assert e["registered_from_keyframes"] == 24 and e["lost"] == 0 and e["chained_from_previous_frame"] == 0
    assert e["error_m_frames_from_keyframes"]["n"] == 24 and e["error_m_frames_from_keyframes"]["max"] < 0.02            # stated bound, exact keyframes: 2 cm
    assert e["one_source_only_unaccepted"] >= 3 and e["one_source_frames_all_unaccepted"] is True                         # the tail of the clip has one keyframe only
    assert e["accepted"] == e["two_or_more_sources"] == 24 - e["one_source_only_unaccepted"] and e["runtime_score_m"]["max"] < 0.03
    c = r["clicked_keyframes"]                                                                                           # keyframe cameras from 1.5 px clicks
    assert c["error_m_frames_from_keyframes"]["max"] < 0.10 and c["one_source_only_unaccepted"] == e["one_source_only_unaccepted"]
    assert c["runtime_score_m"]["median"] > e["runtime_score_m"]["median"]                                               # imperfect keyframes disagree more
    half, two = r["wrong_keyframe"]
    assert (half["pan_error_deg"], two["pan_error_deg"]) == (0.5, 2.0) and half["keyframe"] == two["keyframe"] == "K3"
    for w, lo, hi in ((half, 0.15, 0.35), (two, 0.7, 1.3)):
        a = w["among_the_two_scored_sources"]
        assert a["frames"] >= 3 and a["score_rose_frames"] == a["frames"] and a["score_m_clean"]["max"] < 0.03
        assert lo < a["score_m_wrong"]["median"] < hi                                                                    # about range times the pan error
        only = w["the_only_source"]
        assert only["frames"] >= 3 and only["accepted_wrong"] == 0 and only["error_m_wrong"]["median"] > lo             # wrong and unseen by any score: unaccepted
    assert two["among_the_two_scored_sources"]["accepted_wrong"] == 0 and two["among_the_two_scored_sources"]["accepted_clean"] == two["among_the_two_scored_sources"]["frames"]


def write_game(tmp_path, n=8, small=False, game="G32"):
    """A rendered clip as numbered stills, its keyframe stills and the private fits file the tool reads."""
    world = seq.synthetic_world(5); m = ptz.make_matcher("sift", n_features=8)
    stills = tmp_path / "stills"; frames = tmp_path / "frames"; stills.mkdir(); frames.mkdir()
    fits = {game: {"C": C.tolist(), "frames": {}}}
    for k in seq.synthetic_keyframes(world, m):
        cv2.imwrite(str(stills / f"Arena_{k['name']}.png"), seq.render(world, k["true"], -30.0, seed=9))
        fits[game]["frames"][f"Arena_{k['name']}"] = {"pan": k["true"][0], "tilt": k["true"][1], "f": k["true"][2], "rms_px": 0.5}
    (tmp_path / "fits.json").write_text(json.dumps(fits))
    path = seq.synthetic_path(n, y=(4.0, 14.0), f=(1900.0, 2400.0)); boxes = {"frame": [], "box": []}
    for i, (t, cam) in enumerate(path):
        im = seq.render(world, cam, t, seed=i)
        cv2.imwrite(str(frames / f"{100 + i}.png"), cv2.resize(im, (640, 360), interpolation=cv2.INTER_AREA) if small else im)
        for o in world["occluders"]:                                                                  # 'detections': the occluders' boxes, in the clip's own pixels
            p = o["p0"] + o["v"] * t
            foot, head = ptz.project(C, *cam, np.array([[p[0], p[1], 0.0], [p[0], p[1], -1.9]]))
            hh = foot[1] - head[1]; s = 0.5 if small else 1.0
            boxes["frame"].append(100 + i); boxes["box"].append([s * (head[0] - 0.2 * hh), s * head[1], s * (head[0] + 0.2 * hh), s * foot[1]])
    np.savez(tmp_path / "dets.npz", frame=np.array(boxes["frame"], np.int32), box=np.array(boxes["box"], np.float32))
    return [cam for _, cam in path]


def run_main(args):
    argv = sys.argv; sys.argv = ["ptz_sequence.py", *map(str, args)]
    try:
        seq.main()
    finally:
        sys.argv = argv


@pytest.mark.parametrize("small", [False, True])
def test_tool_end_to_end_on_numbered_stills(tmp_path, small):
    """The command line on a rendered clip (also at half size, as a clip smaller than the keyframe stills): per-frame rows
    and homographies in the private folder, aggregates in the summary, the centre in neither public file."""
    cams = write_game(tmp_path, small=small)
    out, summary = tmp_path / "private", tmp_path / "summary.json"
    run_main(["--frames-dir", tmp_path / "frames", "--game", "G32", "--fits", tmp_path / "fits.json", "--stills", tmp_path / "stills",
              "--out-dir", out, "--summary", summary, "--dets", tmp_path / "dets.npz"])
    rows = json.loads((out / "ptz_sequence_rows.json").read_text())["rows"]; H = np.load(out / "H_court_to_px.npy")
    assert [r["frame"] for r in rows] == list(range(100, 108)) and H.shape == (8, 3, 3)
    grid = np.stack(np.meshgrid(np.linspace(-6, 6, 5), np.linspace(0, 16, 7)), -1).reshape(-1, 2)
    for r, h, cam in zip(rows, H, cams):
        assert r["status"] == "keyframes" and r["n_sources"] >= 2 and r["accepted"] and r["inliers"] >= 100 and r["seconds"] > 0
        assert seq.floor_error_m((r["pan"], r["tilt"], r["f"]), cam, COURT) < (0.05 if small else 0.02)                 # metres on the floor against the known camera
        px = court.apply_h(h, grid); true = ptz.project(C, *cam, grid)                                                   # the saved homography is court metres -> pixels
        assert np.abs(px - true).max() < (6.0 if small else 2.0)
        assert {k["keyframe"] for k in r["keyframes"]} <= {"Arena_K0", "Arena_K1", "Arena_K2", "Arena_K3"}
    s = json.loads(summary.read_text())
    assert s["game"] == "G32" and s["frames"] == 8 and s["accepted"] == 8 and s["keyframes"] == 4 and s["picture"] == [720, 1280] and s["people_masked"] is True
    assert s["tier"] == "computable" and "truth-free" in s["note"] and s["runtime_score_m"]["n"] == 8 and s["settings"]["min_inliers"] == 15 and s["settings"]["min_spread_share"] == ptz.MIN_SPREAD_SHARE
    text = summary.read_text()
    assert '"C"' not in text and "rows" not in text and str(tmp_path) not in text and "error" not in {k for k in s}     # aggregates only
    out2 = tmp_path / "private2"                                                                                         # --start/--stop/--step pick frames by number
    run_main(["--frames-dir", tmp_path / "frames", "--game", "G32", "--fits", tmp_path / "fits.json", "--stills", tmp_path / "stills",
              "--out-dir", out2, "--start", 101, "--stop", 106, "--step", 2, "--max-keyframes", 2])
    assert [r["frame"] for r in json.loads((out2 / "ptz_sequence_rows.json").read_text())["rows"]] == [101, 103, 105]
    assert not (tmp_path / "summary2.json").exists()


def test_tool_stops_on_wrong_games_and_missing_inputs(tmp_path):
    write_game(tmp_path, n=2)
    common = ["--frames-dir", tmp_path / "frames", "--fits", tmp_path / "fits.json", "--stills", tmp_path / "stills", "--out-dir", tmp_path / "o"]
    for game in ("G26", "G05"):                                                                        # holdout and gold games: refused before anything is read
        with pytest.raises(SystemExit, match="not a development training game"):
            run_main([*common, "--game", game])
    with pytest.raises(SystemExit, match="no clicked keyframes of G30"):                               # keyframes of another game do not register this clip
        run_main([*common, "--game", "G30"])
    with pytest.raises(SystemExit, match="exactly one of"):
        run_main(["--game", "G32", "--fits", tmp_path / "fits.json", "--stills", tmp_path / "stills", "--out-dir", tmp_path / "o"])
    with pytest.raises(SystemExit, match="exactly one of"):
        run_main([*common, "--game", "G32", "--clip", "x.mp4"])
    with pytest.raises(ValueError, match="unknown matcher"):
        run_main([*common, "--game", "G32", "--matcher", "loftr"])
    with pytest.raises(SystemExit, match="mask .* not found"):
        run_main([*common, "--game", "G32", "--mask", tmp_path / "no_mask.png"])
    (tmp_path / "empty").mkdir()
    with pytest.raises(SystemExit, match="no frames read"):
        run_main(["--frames-dir", tmp_path / "empty", "--game", "G32", "--fits", tmp_path / "fits.json", "--stills", tmp_path / "stills", "--out-dir", tmp_path / "o"])
    assert not (tmp_path / "o").exists()
    m = ptz.make_matcher("sift", n_features=8)
    with pytest.raises(SystemExit, match="G26"):
        seq.load_keyframes(str(tmp_path / "fits.json"), "G26", str(tmp_path / "stills"), m)
    fits = json.loads((tmp_path / "fits.json").read_text())
    one = {"G32": {"C": fits["G32"]["C"], "frames": dict(list(fits["G32"]["frames"].items())[:1])}}
    (tmp_path / "one.json").write_text(json.dumps(one))
    with pytest.raises(SystemExit, match="two different keyframes"):                                   # one keyframe could never accept a frame
        seq.load_keyframes(str(tmp_path / "one.json"), "G32", str(tmp_path / "stills"), m)
    fits["G32"]["frames"]["Arena_missing"] = fits["G32"]["frames"]["Arena_K0"]
    (tmp_path / "more.json").write_text(json.dumps(fits))
    with pytest.raises(SystemExit, match="Arena_missing.png not found"):
        seq.load_keyframes(str(tmp_path / "more.json"), "G32", str(tmp_path / "stills"), m)
    cv2.imwrite(str(tmp_path / "stills" / "Arena_missing.png"), np.zeros((360, 640), np.uint8))
    with pytest.raises(SystemExit, match="the others are"):
        seq.load_keyframes(str(tmp_path / "more.json"), "G32", str(tmp_path / "stills"), m)
    Ck, keys, shape = seq.load_keyframes(str(tmp_path / "fits.json"), "G32", str(tmp_path / "stills"), m)
    assert np.allclose(Ck, C) and len(keys) == 4 and shape == SHAPE and keys[0]["name"] == "Arena_K0" and len(keys[0]["cam"]) == 3


def test_tool_does_not_decode_video_unless_asked():
    """Video is read only behind --clip (Colab): importing the tool and running the synthetic check never opens a decoder."""
    src = (_TOOLS / "ptz_sequence.py").read_text()
    assert src.count("VideoCapture") == 0 and src.count("from msu_alpha.vision import video") == 1 and "if a.clip:" in src


# ------------------------------------------------------------------ (7) review: attempts to get a wrong frame accepted
def floor_gap_m(C_fit, cam, cam_true):
    """Mean metres, over the lattice pixels that show the court for the TRUE camera at C, between where (C_fit, cam) and
    the truth put the same pixels; through the 3 x 3 homographies, not through ptz.to_floor."""
    px = ptz.floor_pixels(C, cam_true, COURT)
    back = lambda Cc, k: court.apply_h(np.linalg.inv(ptz.homography(Cc, *k)), px)
    return float(np.linalg.norm(back(C_fit, cam) - back(C, cam_true), axis=1).mean())


def test_the_same_fit_under_two_names_and_broken_keyframe_cameras_are_refused():
    """Two names for one fit would agree with themselves perfectly and accept every frame they match."""
    m = Oracle(); a, b = keys_at(m, SPECS[:2])
    with pytest.raises(ValueError, match="identical camera"):
        ptz.SequenceRegistrar(C, [a, {**a, "name": "A_again"}], m, COURT)
    for cam in ((np.nan, a["cam"][1], a["cam"][2]), (a["cam"][0], a["cam"][1], 0.0), (a["cam"][0], a["cam"][1], -2000.0), a["cam"][:2]):
        with pytest.raises(ValueError, match="finite pan, tilt and a positive focal length"):
            ptz.SequenceRegistrar(C, [{**a, "cam": cam}, b], m, COURT)
    assert ptz.SequenceRegistrar(C, [a, b], m, COURT).step(m.features(cam_at(5.0, 2100.0)))["accepted"]   # the honest pair still works


def test_an_error_every_keyframe_shares_moves_no_score():
    """The LIMIT of the runtime score, pinned: it compares keyframes with each other, so what they all share is invisible.
    (a) the same pan error on every keyframe: score 0, accepted, about a metre wrong. (b) a camera centre 3 m too far
    from the floor for the whole game, every keyframe refitted to its own exact clicks under it: accepted at half a metre."""
    m = Oracle(); view = cam_at(5.5, 2100.0); deg = 2.0
    keys = [{**k, "cam": (k["cam"][0] + np.radians(deg), k["cam"][1], k["cam"][2])} for k in keys_at(m, SPECS[:2])]
    r = ptz.SequenceRegistrar(C, keys, m, COURT).step(m.features(view))
    assert r["n_sources"] == 2 and r["score_m"] < 1e-6 and r["score_max_m"] < 1e-6 and r["accepted"] is True
    assert abs(ang(r["pan"], view[0] + np.radians(deg))) < 1e-6 and 0.8 < floor_gap_m(C, (r["pan"], r["tilt"], r["f"]), view) < 1.2
    Cw = C + np.array([3.0, 0.0, 0.0]); rng = np.random.default_rng(0); keys = []
    for k in keys_at(m, SPECS):
        px = ptz.floor_pixels(C, k["cam"], COURT, n=(8, 5)); px = px[rng.choice(len(px), 6, replace=False)]
        keys.append({**k, "cam": ptz.fit_points(Cw, ptz.to_floor(C, *k["cam"], px), px)[:3]})
    reg = ptz.SequenceRegistrar(Cw, keys, m, COURT); gaps = []
    for y in np.arange(4.0, 12.5, 1.0):
        true = cam_at(y, 2200.0); r = reg.step(m.features(true))
        assert r["n_sources"] >= 2 and r["score_m"] < ptz.ACCEPT_M and r["accepted"] is True
        gaps.append((floor_gap_m(Cw, (r["pan"], r["tilt"], r["f"]), true), r["score_m"]))
    gap, score = np.array(gaps).T
    assert gap.min() > 0.3 and np.median(gap) > 0.4 and (score < gap).all()                            # every accepted frame is outside the 0.30 m line


def test_summary_counts_accepted_frames_a_third_keyframe_objects_to():
    m = Oracle()
    third = ptz.SequenceRegistrar(C, keys_at(m, SPECS, wrong="C", deg=2.0), m, COURT).step(m.features(cam_at(5.0, 2100.0)))
    clean = ptz.SequenceRegistrar(C, keys_at(m, SPECS), m, COURT).step(m.features(cam_at(5.0, 2100.0)))
    s = seq.summarise([{**third, "seconds": 0.1}, {**clean, "seconds": 0.1}])
    assert s["accepted"] == 2 and s["accepted_although_a_pair_disagrees"] == 1
    assert seq.summarise([{**third, "seconds": 0.1}], accept_m=1.5)["accepted_although_a_pair_disagrees"] == 0
    assert seq.summarise([])["accepted_although_a_pair_disagrees"] == 0


def test_tool_refuses_stills_of_another_size_bad_frames_and_a_public_out_dir(tmp_path):
    """Three ways past the tool's guards: keyframe stills that are not 1280 x 720 (the clicked fits assume the principal
    point of that size), a frame that cannot be read or has another aspect ratio, and per-frame rows written into the repository."""
    write_game(tmp_path, n=2)
    small = tmp_path / "small"; small.mkdir()
    for p in (tmp_path / "stills").glob("*.png"):
        cv2.imwrite(str(small / p.name), cv2.resize(cv2.imread(str(p), cv2.IMREAD_GRAYSCALE), (640, 360)))
    m = ptz.make_matcher("sift", n_features=8)
    with pytest.raises(SystemExit, match="1280x720"):
        seq.load_keyframes(str(tmp_path / "fits.json"), "G32", str(small), m)
    Ck, keys, shape = seq.load_keyframes(str(tmp_path / "fits.json"), "G32", str(tmp_path / "stills"), m)
    with pytest.raises(SystemExit, match="frame 7 could not be read"):
        seq.register(iter([(7, None)]), Ck, keys, shape, m, COURT)
    with pytest.raises(SystemExit, match="another aspect ratio"):
        seq.register(iter([(8, np.zeros((720, 960), np.uint8))]), Ck, keys, shape, m, COURT)
    assert seq.register(iter([(9, np.zeros((1080, 1920), np.uint8))]), Ck, keys, shape, m, COURT)[0]["status"] == "lost"   # same shape, larger: resized, nothing matched
    inside = _TOOLS.parent.parent / "results" / "vision" / "ptz_sequence_rows_should_never_exist"
    with pytest.raises(SystemExit, match="inside the repository"):
        run_main(["--frames-dir", tmp_path / "frames", "--game", "G32", "--fits", tmp_path / "fits.json", "--stills", tmp_path / "stills", "--out-dir", inside])
    assert not inside.exists()
