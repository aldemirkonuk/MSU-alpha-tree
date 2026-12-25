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
    # three sources, the wrong one with the fewest inliers: the two scored sources agree, only the all-pairs score sees it,
    # and the all-pairs score is what accepts (the default); the top-two decision is kept beside it
    third = ptz.SequenceRegistrar(C, keys_at(m, SPECS, wrong="C", deg=2.0), m, COURT).step(m.features(cam_at(5.0, 2100.0)))
    assert [k["keyframe"] for k in third["keyframes"]][2] == "C" and third["score_m"] < 1e-6 and third["score_max_m"] > 0.8
    assert third["accepted"] is False and third["accepted_top_two"] is True


def test_a_frame_is_accepted_only_when_every_pair_of_sources_agrees():
    """The stream owner's call of 2026-12-25, with known answers: three sources, one keyframe's pan off by a known angle.
    The pair that holds the wrong keyframe is apart by range times the angle; the frame is accepted exactly when that
    largest pair is within the limit, whatever the two sources with the most inliers say."""
    m = Oracle(); view = m.features(cam_at(5.0, 2100.0))
    reg = lambda deg, **kw: ptz.SequenceRegistrar(C, keys_at(m, SPECS, wrong="C", deg=deg), m, COURT, **kw).step(view)
    assert ptz.SequenceRegistrar(C, keys_at(m, SPECS), m, COURT).accept_pairs == "all"                 # the default
    for deg, lo, hi in ((0.1, 0.03, 0.07), (0.5, 0.2, 0.3), (0.7, 0.3, 0.42), (2.0, 0.8, 1.2)):
        r = reg(deg)
        assert r["n_sources"] == 3 and [k["keyframe"] for k in r["keyframes"]][2] == "C"
        assert r["score_m"] < 1e-6 and lo < r["score_max_m"] < hi                                      # the top two agree; one pair does not
        assert r["accepted"] is (r["score_max_m"] <= ptz.ACCEPT_M) and r["accepted_top_two"] is True
        old = reg(deg, accept_pairs="top2")                                                            # the earlier rule, on request
        assert old["accepted"] is True and old["accepted_top_two"] is True and old["score_max_m"] == r["score_max_m"]
    assert reg(0.5)["accepted"] is True and reg(0.7)["accepted"] is False                              # either side of the 0.30 m line
    assert reg(0.5, accept_m=0.1)["accepted"] is False and reg(2.0, accept_m=1.5)["accepted"] is True  # the limit is the caller's
    two = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:2], wrong="B", deg=2.0), m, COURT).step(m.features(cam_at(5.5, 2100.0)))
    assert two["n_sources"] == 2 and two["score_m"] == two["score_max_m"] and two["accepted"] is two["accepted_top_two"] is False   # two sources: one pair, one answer
    one = ptz.SequenceRegistrar(C, keys_at(m, SPECS[:1]), m, COURT).step(view)
    assert one["accepted"] is False and one["accepted_top_two"] is False
    with pytest.raises(ValueError, match="accept_pairs"):
        ptz.SequenceRegistrar(C, keys_at(m, SPECS), m, COURT, accept_pairs="most")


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
    m = Oracle(); reg = ptz.SequenceRegistrar(C, keys_at(m, specs), m, COURT, max_keyframes=2, accept_pairs="top2")   # the cap goes with the top-two rule only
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
    assert (s["accepted_by_top_two_score"], s["accepted_by_top_two_score_share"], s["top_two_would_accept_but_a_pair_disagrees"]) == (1, 0.2, 0)
    wide = seq.summarise(rows, accept_m=0.6)                                                           # at 0.6 m the top two of row 2 agree, one pair (0.7 m) does not
    assert (wide["accepted_by_top_two_score"], wide["top_two_would_accept_but_a_pair_disagrees"]) == (2, 1)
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


def write_game(tmp_path, n=8, small=False, game="G32", y=(4.0, 14.0)):
    """A rendered clip as numbered stills, its keyframe stills and the private fits file the tool reads."""
    world = seq.synthetic_world(5); m = ptz.make_matcher("sift", n_features=8)
    stills = tmp_path / "stills"; frames = tmp_path / "frames"; stills.mkdir(); frames.mkdir()
    fits = {game: {"C": C.tolist(), "frames": {}}}
    for k in seq.synthetic_keyframes(world, m):
        cv2.imwrite(str(stills / f"Arena_{k['name']}.png"), seq.render(world, k["true"], -30.0, seed=9))
        fits[game]["frames"][f"Arena_{k['name']}"] = {"pan": k["true"][0], "tilt": k["true"][1], "f": k["true"][2], "rms_px": 0.5}
    (tmp_path / "fits.json").write_text(json.dumps(fits))
    path = seq.synthetic_path(n, y=y, f=(1900.0, 2400.0)); boxes = {"frame": [], "box": []}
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
              "--out-dir", out2, "--start", 101, "--stop", 106, "--step", 2, "--max-keyframes", 2, "--accept-pairs", "top2"])   # the cap goes with the top-two rule only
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
    assert src.count("VideoCapture") == 0 and src.count("from msu_alpha.vision import video") == 2 and "if a.clip:" in src
    assert src.index("def loo_main(") < src.index("from msu_alpha.vision import video") < src.index("def synthetic_game(")   # the second reader: --loo-clip only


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
    assert s["accepted"] == 1 and s["accepted_although_a_pair_disagrees"] == 0                           # all pairs (default): the objection unaccepts the frame
    assert s["accepted_by_top_two_score"] == 2 and s["top_two_would_accept_but_a_pair_disagrees"] == 1   # ... and the top-two count is kept as an extra
    old = ptz.SequenceRegistrar(C, keys_at(m, SPECS, wrong="C", deg=2.0), m, COURT, accept_pairs="top2").step(m.features(cam_at(5.0, 2100.0)))
    s = seq.summarise([{**old, "seconds": 0.1}, {**clean, "seconds": 0.1}])
    assert s["accepted"] == 2 and s["accepted_although_a_pair_disagrees"] == 1                           # the earlier rule lets it through, and the summary says so
    assert seq.summarise([{**old, "seconds": 0.1}], accept_m=1.5)["accepted_although_a_pair_disagrees"] == 0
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


# ------------------------------------------------------------------ (8) first real run: the clip's own click is the truth
class PictureOracle(Oracle):
    """The exact matcher for 'pictures': a picture made by pic() carries its true camera in its first three numbers."""
    def features(self, im, mask=None):
        if not isinstance(im, np.ndarray):                                                             # a camera itself, as keys_at passes it
            return {"cam": im}
        return {"cam": None if not np.isfinite(im[0, :3]).all() else tuple(float(v) for v in im[0, :3])}


def pic(cam, level):
    """A stand-in picture: flat grey `level` (so two frames differ by their levels), the true camera in the corner."""
    im = np.full(SHAPE, float(level)); im[0, :3] = cam if cam is not None else np.nan
    return im


def oracle_game(n_frames=9, click_frame=4, noise=0.0):
    """synthetic_game's cameras and clicks, with stand-in pictures: frame i of clip n has grey level 10 n + i."""
    g = seq.synthetic_game(0, n_frames, click_frame, click_noise=noise)
    index = {r["clip"]: n for n, r in enumerate(g["stills"].values())}
    frame = lambda clip, i: pic(g["cams"][clip][i], 10 * index[clip] + i)
    return g, (lambda clip: ((i, frame(clip, i)) for i in range(n_frames))), (lambda clip, t: frame(clip, int(round(t * g["fps"])))), (lambda clip: g["fps"])


def test_keyframes_file_is_read_per_training_game_and_holds_nothing_else(tmp_path):
    good = {"G32": {"A_3": {"clip": "003_x.mp4", "time_s": 2.0, "points": {"FT_end_A": [500, 450], "Arc_axis": [800, 400]}},
                    "A_6": {"clip": "006_y.mp4", "time_s": 4, "points": {"FT_end_B": [1, 2]}}}, "G26": {}}
    f = tmp_path / "k.json"; f.write_text(json.dumps(good))
    st = seq.load_clicked_stills(str(f), "G32")
    assert list(st) == ["A_3", "A_6"] and st["A_3"] == {"clip": "003_x.mp4", "time_s": 2.0, "points": {"FT_end_A": (500.0, 450.0), "Arc_axis": (800.0, 400.0)}}
    with pytest.raises(SystemExit, match="not a development training game"):
        seq.load_clicked_stills(str(f), "G26")                                                         # a holdout game is refused although the file names it
    with pytest.raises(SystemExit, match="no clicked stills of G35"):
        seq.load_clicked_stills(str(f), "G35")
    for change, msg in (({"clip": "../003_x.mp4"}, "bare file name"), ({"clip": "/abs/003_x.mp4"}, "bare file name"), ({"time_s": -1.0}, "bare file name"),
                        ({"clip": "006_y.mp4"}, "same clip"), ({"player": "someone"}, "nothing else")):
        bad = json.loads(json.dumps(good)); bad["G32"]["A_3"].update(change); f.write_text(json.dumps(bad))
        with pytest.raises(SystemExit, match=msg):
            seq.load_clicked_stills(str(f), "G32")


def test_loo_cameras_leave_the_clip_s_own_clicks_out():
    g = seq.synthetic_game(0, 7, 4); clicks = {k: r["points"] for k, r in g["stills"].items()}
    true = {k: g["cams"][r["clip"]][4] for k, r in g["stills"].items()}
    solved = ptz.solve_game(clicks, COURT)
    Ci, cams, truth = seq.loo_cameras(solved, "Syn_1")
    assert set(cams) == {"Syn_0", "Syn_2", "Syn_3"} and np.linalg.norm(Ci - C) < 0.05                  # the centre from the other three stills
    for k, cam in cams.items():
        assert abs(ang(cam[0], true[k][0])) < 1e-4 and abs(cam[1] - true[k][1]) < 1e-4 and cam[2] == pytest.approx(true[k][2], rel=2e-3)
    assert truth["names"] == list(clicks["Syn_1"]) and np.allclose(truth["img"], list(clicks["Syn_1"].values()))
    assert np.allclose(truth["court"], [ptz.landmarks(COURT)[n] for n in truth["names"]])              # the names resolve to the true court points
    # the own clicks move nothing: 3 px of noise on them (inside the gate) leaves the centre and the keyframe cameras where they were
    rng = np.random.default_rng(1)
    noisy = {**clicks, "Syn_1": {k: (u + rng.normal(0, 3), v + rng.normal(0, 3)) for k, (u, v) in clicks["Syn_1"].items()}}
    solved2 = ptz.solve_game(noisy, COURT)
    C2, cams2, truth2 = seq.loo_cameras(solved2, "Syn_1")
    assert np.linalg.norm(C2 - Ci) < 1e-3 and all(np.allclose(cams2[k], cams[k], rtol=1e-5, atol=1e-6) for k in cams)
    assert not np.allclose(truth2["img"], truth["img"])                                                # ... and only the truth carries them
    full = np.linalg.norm(solved["C"] - C)
    assert full < 0.05 and np.linalg.norm(solved2["C"] - solved["C"]) > 1e-3      # whereas the all-stills centre does move with them
    # a still the game's centre cannot fit is no keyframe and no truth; its clip is registered against all the others
    low = game_clicks(); s5 = ptz.solve_game(low, COURT)
    assert [d[0] for d in s5["dropped"]] == ["Arena_low"]
    C5, cams5, truth5 = seq.loo_cameras(s5, "Arena_low")
    assert truth5 is None and set(cams5) == set(low) - {"Arena_low"}
    C4, cams4, truth4 = seq.loo_cameras(s5, "Arena_0")
    assert truth4 is not None and set(cams4) == set(low) - {"Arena_low", "Arena_0"}
    with pytest.raises(SystemExit, match="fewer than 2"):
        seq.loo_cameras({**s5, "frames": {k: s5["frames"][k] for k in ("Arena_0", "Arena_1")}, "few": {}}, "Arena_0")


def test_click_error_is_the_floor_distance_to_the_clicked_court_points():
    cam = cam_at(5.0, 2100.0); L = np.array(list(ptz.landmarks(COURT).values())); px = ptz.project(C, *cam, L)
    assert seq.click_error_m(C, cam, px, L).max() < 1e-9                                               # the true camera puts every click on its point
    deg = 0.5; off = (cam[0] + np.radians(deg), cam[1], cam[2])
    e = seq.click_error_m(C, off, px, L)
    ranges = np.linalg.norm(L - C[:2], axis=1)
    assert np.allclose(e, ranges * 2 * np.sin(np.radians(deg) / 2), rtol=0.02)                         # a pan error moves each point by its range times the angle
    back = court.apply_h(np.linalg.inv(ptz.homography(C, *off)), px)                                   # the same through the 3 x 3 homography
    assert np.allclose(e, np.linalg.norm(back - L, axis=1), atol=1e-9)
    sky = seq.click_error_m(C, cam, np.array([[640.0, -4000.0]]), L[:1])
    assert np.isinf(sky[0])                                                                            # a pixel above the horizon is on no floor


def test_the_clicked_frame_is_found_by_its_picture_and_the_step_keeps_it():
    assert seq.picture_diff(np.full((4, 6), 7.0), np.full((4, 6), 9.5)) == 2.5 and seq.picture_diff(np.zeros((4, 6)), np.zeros((4, 5))) == float("inf")
    m = PictureOracle(); cams = [cam_at(4.0 + 0.3 * i, 2100.0) for i in range(20)]
    keys = keys_at(m, SPECS)
    frames = lambda: ((i, pic(cams[i], 10.0 * i)) for i in range(20))                                  # neighbouring frames differ by 10 grey levels
    run = lambda still, k0, step=1: seq.loo_register(frames(), still, k0, C, keys, SHAPE, m, COURT, step=step)
    rows, found = run(pic(cams[8], 80.0), 8)
    assert found == {"frame": 8, "diff": 0.0, "offset_frames": 0} and [r["frame"] for r in rows] == list(range(20)) and all(r["in_step"] for r in rows)
    for r in rows:
        assert_cam(r, cams[r["frame"]]); assert r["accepted"] and r["seconds"] >= 0
    rows, found = run(pic(cams[10], 100.0), 8)                                                         # the still is two frames later than time_s * fps says
    assert found == {"frame": 10, "diff": 0.0, "offset_frames": 2}
    rows, found = run(pic(cams[10], 102.0), 8)                                                         # not identical (another decoder), but within the limit
    assert found["frame"] == 10 and 1.9 < found["diff"] < 2.1
    rows, found = run(pic(cams[14], 140.0), 8)                                                         # outside the window: not found, and said so
    assert found["frame"] is None and found["offset_frames"] is None and found["diff"] > seq.TRUTH_MAX_DIFF
    rows, found = run(None, 8)                                                                         # no still (not the main camera): nothing to find
    assert found == {"frame": None, "diff": None, "offset_frames": None}
    rows, found = run(pic(cams[8], 80.0), 8, step=6)                                                   # every 6th frame, and the window round the clicked frame whatever the step
    assert [r["frame"] for r in rows] == [0, 5, 6, 7, 8, 9, 10, 11, 12, 18] and [r["frame"] for r in rows if r["in_step"]] == [0, 6, 12, 18]
    assert found["frame"] == 8 and seq.TRUTH_WINDOW == 3
    with pytest.raises(SystemExit, match="frame 3 could not be read"):
        seq.loo_register(iter([(3, None)]), None, 8, C, keys, SHAPE, m, COURT)


def test_truth_row_says_what_is_missing():
    cam = cam_at(5.0, 2100.0); L = np.array(list(ptz.landmarks(COURT).values())); truth = {"court": L, "img": ptz.project(C, *cam, L), "names": list(ptz.landmarks(COURT))}
    row = {"frame": 8, "pan": cam[0] + np.radians(0.5), "tilt": cam[1], "f": cam[2], "status": "keyframes", "n_sources": 3, "score_m": 0.1, "score_max_m": 0.4,
           "accepted": False, "accepted_top_two": True}
    t = seq.truth_row([row], {"frame": 8, "diff": 0.0, "offset_frames": 0}, C, truth)
    e = np.linalg.norm(L - C[:2], axis=1) * 2 * np.sin(np.radians(0.5) / 2)
    assert t["why"] is None and t["n_clicks"] == 6 and t["error_m_median"] == pytest.approx(np.median(e), rel=0.02) and t["error_m_max"] == pytest.approx(e.max(), rel=0.02)
    assert t["error_m_median"] <= t["error_m_mean"] * 1.5 and (t["score_m"], t["score_max_m"], t["accepted"], t["accepted_top_two"], t["n_sources"]) == (0.1, 0.4, False, True, 3)
    assert seq.truth_row([row], {"frame": 8, "diff": 0.0, "offset_frames": 0}, C, None)["why"] == "not_main_camera"
    lost = seq.truth_row([row], {"frame": None, "diff": 30.0, "offset_frames": None}, C, truth)
    assert lost["why"] == "still_not_found" and lost["error_m_median"] is None and lost["n_clicks"] == 6
    none = seq.truth_row([{**row, "pan": None, "tilt": None, "f": None, "status": "lost"}], {"frame": 8, "diff": 0.0, "offset_frames": 0}, C, truth)
    assert none["why"] == "not_registered" and none["error_m_median"] is None and none["status"] == "lost"


def test_loo_clip_registers_against_the_other_clips_and_scores_its_own_click():
    g, frames_of, grab, fps_of = oracle_game(); m = PictureOracle(); grabbed = []
    spy = lambda clip, t: (grabbed.append(clip), grab(clip, t))[1]
    solved = seq.solve_stills("G32", g["stills"], COURT)
    recs = [seq.loo_clip("G32", own, g["stills"], COURT, m, frames_of, spy, fps_of, solved=solved) for own in g["stills"]]
    again = seq.loo_clip("G32", "Syn_2", g["stills"], COURT, m, frames_of, grab, fps_of)              # without a prepared solve: the same record
    assert again["truth"] == recs[2]["truth"] and again["keyframes"] == recs[2]["keyframes"] and again["C"] == recs[2]["C"]
    with pytest.raises(SystemExit, match="not a development training game"):
        seq.solve_stills("G05", g["stills"], COURT)
    for r in recs:
        others = sorted(k for k in g["stills"] if k != r["still"])
        assert sorted(r["keyframes"]) == others and r["clip"] == g["stills"][r["still"]]["clip"] and r["frames_per_second"] == 30.0
        assert {k["keyframe"] for x in r["rows"] for k in x["keyframes"]} <= set(others)               # no frame of the clip was matched to its own still
        t = r["truth"]
        assert (t["frame"], t["picture_diff"], t["offset_frames"], t["why"]) == (4, 0.0, 0, None) and t["n_clicks"] == len(g["stills"][r["still"]]["points"])
        assert t["error_m_max"] < 0.02 and t["accepted"] is True and t["n_sources"] >= 2               # exact clicks, exact matches: only the centre of three stills is between
        for x in r["rows"]:
            assert seq.floor_error_m((x["pan"], x["tilt"], x["f"]), g["cams"][r["clip"]][x["frame"]], COURT) < 0.05
        json.dumps(r)                                                                                  # the private record is plain numbers and names
    assert grabbed.count(recs[0]["clip"]) == len(recs)                                                 # a clip's still: once as its own truth, once per other clip as a keyframe
    s = seq.loo_clip_summary(recs[0])
    assert s["own_still_is_a_keyframe"] is False and s["keyframes"] == 3 and s["frames"] == 9 and s["accepted"] == 9 and s["truth_frame"]["frame"] == 4
    assert "rows" not in s and "C" not in s and "clip" not in s
    # known answer for the error: the same registration, the clip's own clicks all moved 4 px to the right
    moved = json.loads(json.dumps(g["stills"])); own = "Syn_0"
    moved[own]["points"] = {k: (u + 4.0, v) for k, (u, v) in moved[own]["points"].items()}
    r = seq.loo_clip("G32", own, moved, COURT, m, frames_of, grab, fps_of)
    cam = g["cams"][r["clip"]][4]; L = ptz.landmarks(COURT); names = list(moved[own]["points"])
    px = np.array([moved[own]["points"][k] for k in names]); want = np.linalg.norm(ptz.to_floor(C, *cam, px) - np.array([L[k] for k in names]), axis=1)
    assert 0.02 < np.median(want) < 0.2 and r["truth"]["error_m_median"] == pytest.approx(float(np.median(want)), abs=0.02)
    with pytest.raises(SystemExit, match="not a development training game"):
        seq.loo_clip("G27", own, g["stills"], COURT, m, frames_of, grab, fps_of)
    with pytest.raises(SystemExit, match="not a clicked still"):
        seq.loo_clip("G32", "Syn_9", g["stills"], COURT, m, frames_of, grab, fps_of)
    with pytest.raises(SystemExit, match="no frame rate"):
        seq.loo_clip("G32", own, g["stills"], COURT, m, frames_of, grab, lambda clip: 0.0, solved=solved)


def _rec(game, still, scores, truth, seconds=0.5, step=1):
    """A hand-made --loo-clip record: one row per (top-two score, all-pairs score); None, None is a one-source frame."""
    rows = [{"frame": i, "status": "keyframes", "pan": 0.1, "tilt": 0.3, "f": 2000.0, "inliers": 100, "n_sources": 1 if a is None else 3, "score_m": a,
             "score_max_m": b, "accepted": b is not None and b <= 0.3, "accepted_top_two": a is not None and a <= 0.3, "seconds": seconds, "in_step": True}
            for i, (a, b) in enumerate(scores)]
    base = {"frame": 4, "picture_diff": 0.0, "offset_frames": 0, "n_clicks": 5, "error_m_mean": None, "error_m_max": None, "status": "keyframes", "why": None,
            "accepted_top_two": None}
    return {"game": game, "still": still, "clip": still + ".mp4", "C": [0, 0, -9], "keyframes": {"other_a": [0, 0, 1], "other_b": [0, 0, 2]}, "picture": [720, 1280],
            "frame_step": step, "frames_per_second": 30.0, "rows": rows, "truth": {**base, **truth}, "seconds": 12.0}


def test_loo_report_known_answers(tmp_path):
    t = lambda err, score, top=None, n=3: {"error_m_median": err, "error_m_max": None if err is None else 2 * err, "score_max_m": score, "score_m": score if top is None else top,
                                           "n_sources": n, "accepted": score is not None and score <= 0.3}
    g32 = [_rec("G32", f"s{i}", [(0.04, 0.08), (0.2, 0.4), (None, None), (0.6, 0.6)], t(0.05 * (i + 1), 0.09 * (i + 1), top=0.6 - 0.1 * i)) for i in range(6)]
    g35 = [_rec("G35", "u0", [(0.1, 0.1)] * 4, t(0.3, 0.02)), _rec("G35", "u1", [(0.1, 0.1)] * 2 + [(None, None)] * 2, t(0.1, None, n=1)),
           _rec("G35", "u2", [(0.1, 0.1)] * 4, {**t(None, None, n=None), "why": "not_main_camera", "n_clicks": 0}),
           _rec("G35", "u3", [(0.1, 0.1)] * 4, t(0.2, 0.05))]
    r = seq.loo_report(g32 + g35)
    a = r["games"]["G32"]
    assert (a["clips"], a["frames"], a["accepted"], a["accepted_share"], a["accepted_by_top_two_score"], a["accepted_by_top_two_score_share"]) == (6, 24, 6, 0.25, 12, 0.5)
    assert a["top_two_would_accept_but_a_pair_disagrees"] == 6 and (a["one_source_only_unaccepted"], a["one_source_share"], a["two_or_more_sources"]) == (6, 0.25, 18)
    assert a["accepted_share_per_clip"] == {"n": 6, "median": 0.25, "p90": 0.25, "max": 0.25} and a["any_own_still_among_keyframes"] is False and a["frame_step"] == [1]
    d = a["runtime_score_all_pairs_m"]
    assert (d["n"], d["median"], d["max"], d["not_finite"]) == (18, 0.4, 0.6, 0) and d["median_interval_95"] is not None
    assert d["share_by_bin_m"] == {"n": 18, "le_0.05": 0.0, "le_0.1": 0.333, "le_0.2": 0.0, "le_0.3": 0.0, "le_0.5": 0.333, "le_1": 0.333, "gt_1": 0.0}
    assert a["runtime_score_top_two_m"]["median"] == 0.2 and a["seconds_per_frame"]["median"] == 0.5 and "decoding is not in it" in a["seconds_per_frame"]["what"]
    tr = a["truth"]
    assert (tr["clips"], tr["truth_frames_with_an_error"], tr["clicked_points"], tr["truth_frames_accepted"], tr["truth_frames_one_source"]) == (6, 6, 30, 3, 0)
    assert tr["error_m_at_clicked_frame"]["median"] == 0.175 and tr["error_m_at_clicked_frame"]["median_interval_95"] is not None
    assert tr["error_m_accepted"]["max"] == 0.15 and tr["error_m_not_accepted"]["n"] == 3 and tr["error_m_worst_click_per_frame"]["max"] == 0.6
    assert tr["rank_correlation_all_pairs_score_vs_error"] == {"n": 6, "spearman": 1.0, "interval_95": [1.0, 1.0]}   # the score rises with the error, exactly
    assert tr["rank_correlation_top_two_score_vs_error"]["spearman"] == -1.0                                          # ... and the other one falls with it
    assert [f["error_m"] for f in tr["frames"]] == [0.05, 0.1, 0.15, 0.2, 0.25, 0.3] and len(tr["frames"][0]) == 6
    b = r["games"]["G35"]["truth"]
    assert (b["clips"], b["truth_frames_with_an_error"], b["truth_frames_one_source"]) == (4, 3, 1) and b["no_truth"] == {"not_main_camera": 1, "still_not_found": 0, "not_registered": 0}
    assert b["rank_correlation_all_pairs_score_vs_error"] == {"n": 2, "spearman": None, "interval_95": None}        # two frames with a score rank nothing
    assert r["games"]["G35"]["one_source_only_unaccepted"] == 2 and r["games"]["G35"]["accepted_share"] == round(14 / 16, 3)
    p = r["pooled_over_games"]
    assert p["games"] == ["G32", "G35"] and p["truth_frames_with_an_error"] == 9 and p["rank_correlation_all_pairs_score_vs_error"]["n"] == 8 and "frames" not in p
    assert "Not the acceptance test" in r["what"] and "measured-dev" in r["tier"]
    text = json.dumps(seq.json_safe(r), allow_nan=False)
    assert '"C"' not in text and "rows" not in text and ".mp4" not in text and '"s0"' not in text                    # aggregates: no centre, no rows, no clip or still names
    with pytest.raises(SystemExit, match="not a development training game"):
        seq.loo_report([_rec("G28", "h0", [(0.1, 0.1)], t(0.1, 0.1))])
    # the helpers
    assert seq.score_histogram([]) == {"n": 0} and seq.score_histogram([0.05, 0.3, float("inf"), None])["gt_1"] == 0.333
    assert seq.spearman_interval([1, 2, 3, 4], [1, 2, 3, 4]) is None and seq.spearman_interval(range(6), [5, 4, 3, 2, 1, 0]) == [-1.0, -1.0]
    lo, hi = seq.spearman_interval([1, 2, 3, 4, 5, 6, 7, 8], [2, 1, 4, 3, 6, 5, 8, 7])
    assert -1.0 <= lo < 0.9 < hi <= 1.0
    assert seq.json_safe({"a": [float("inf"), -float("inf"), float("nan"), 1.5, None, "x"], "b": np.float64("inf")}) == {"a": ["inf", "-inf", "nan", 1.5, None, "x"], "b": "inf"}
    # the command line over a folder of private records
    for rec in g32 + g35:
        (tmp_path / f"{seq.LOO_PREFIX}{rec['game']}_{rec['still']}_rows.json").write_text(json.dumps(rec))
    (tmp_path / "other_rows.json").write_text("not read")
    run_main(["--loo-report", "--rows-dir", tmp_path, "--summary", tmp_path / "report.json"])
    assert json.loads((tmp_path / "report.json").read_text()) == json.loads(text)
    (tmp_path / "none").mkdir()
    with pytest.raises(SystemExit, match="no ptzloo_"):
        run_main(["--loo-report", "--rows-dir", tmp_path / "none", "--summary", tmp_path / "r2.json"])
    with pytest.raises(SystemExit, match="--rows-dir"):
        run_main(["--loo-report"])


def test_loo_command_line_guards(tmp_path):
    g = seq.synthetic_game(0, 5, 2); f = tmp_path / "k.json"; f.write_text(json.dumps({"G32": g["stills"], "G27": g["stills"]}))
    clips = tmp_path / "clips"; clips.mkdir()
    base = ["--loo-clip", "Syn_0", "--keyframes", f, "--clips-dir", clips]
    with pytest.raises(SystemExit, match="needs --game"):
        run_main(base + ["--game", "G32"])
    with pytest.raises(SystemExit, match="not a development training game"):
        run_main(base + ["--game", "G27", "--out-dir", tmp_path / "o"])
    inside = _TOOLS.parent.parent / "results" / "vision" / "ptzloo_should_never_exist"
    with pytest.raises(SystemExit, match="inside the repository"):
        run_main(base + ["--game", "G32", "--out-dir", inside])
    with pytest.raises(SystemExit, match="is not in"):                                                 # a clip the keyframes file names is missing: nothing is run
        run_main(base + ["--game", "G32", "--out-dir", tmp_path / "o"])
    assert not inside.exists() and not (tmp_path / "o").exists()
    with pytest.raises(SystemExit, match="gave no picture|not installed"):                             # a file that is no video: stop, no guess
        (clips / "x.mp4").write_bytes(b"not a video"); seq.grab_still(str(clips / "x.mp4"), 2.0)


def test_loo_selfcheck_on_rendered_clips_with_sift():
    """The whole leave-own-click-out route with real SIFT on rendered pictures (what the notebook runs before any clip)."""
    r = seq.loo_selfcheck(seed=0, n_features=1500)
    assert r["loo_selfcheck"] == "passed" and r["clips"] == 4 and r["frames"] == 28 and r["accepted_share"] == 1.0
    assert r["error_m_at_clicked_frame"]["n"] == 4 and r["error_m_at_clicked_frame"]["max"] < 0.05


# ---- review of the first real run's preparation: attempts to break the all-pairs rule and the leave-own-click-out route
def test_the_keyframe_cap_cannot_weaken_the_all_pairs_rule(tmp_path):
    """max_keyframes stops the search once two sources are found, so a keyframe that would object is never asked. Under
    the top-two rule that is the known trade; under 'every pair agrees' it would be a hole, so the combination is refused."""
    m = Oracle(); views = [m.features(cam_at(5.0, 2100.0)), m.features(cam_at(5.1, 2100.0))]
    keys = lambda: keys_at(m, SPECS, wrong="C", deg=2.0)                                               # C, the farthest view, is a metre off
    with pytest.raises(ValueError, match="max_keyframes"):
        ptz.SequenceRegistrar(C, keys(), m, COURT, max_keyframes=2)
    capped = ptz.SequenceRegistrar(C, keys(), m, COURT, max_keyframes=2, accept_pairs="top2"); rows = [capped.step(v) for v in views]
    assert rows[1]["keyframes_tried"] == 2 and rows[1]["n_sources"] == 2 and rows[1]["accepted"] is True and rows[1]["score_max_m"] < 1e-6   # the hole: C was never asked
    full = ptz.SequenceRegistrar(C, keys(), m, COURT); rows = [full.step(v) for v in views]            # the default asks every keyframe, every frame
    assert all(r["keyframes_tried"] == 3 and r["n_sources"] == 3 and r["accepted"] is False and r["score_max_m"] > 0.8 for r in rows)
    with pytest.raises(SystemExit, match="--max-keyframes"):                                           # ... and the tool says so before it reads anything
        run_main(["--loo-clip", "Syn_0", "--game", "G32", "--keyframes", tmp_path / "none.json", "--clips-dir", tmp_path, "--out-dir", tmp_path / "o", "--max-keyframes", "2"])
    assert not (tmp_path / "o").exists()


def test_acceptance_does_not_depend_on_keyframe_order_and_the_limit_is_inclusive():
    import itertools
    m = Oracle(); view = m.features(cam_at(5.0, 2100.0)); seen = []
    for perm in itertools.permutations(range(3)):
        for wrong in "ABC":                                                                            # whichever keyframe is the wrong one, wherever it stands in the list
            r = ptz.SequenceRegistrar(C, keys_at(m, [SPECS[i] for i in perm], wrong=wrong, deg=0.7), m, COURT).step(view)
            assert r["n_sources"] == 3 and r["accepted"] is False and r["score_max_m"] > ptz.ACCEPT_M
            seen.append((wrong, round(r["score_max_m"], 9), r["accepted_top_two"]))
    assert len(set(seen)) == 3                                                                         # one answer per wrong keyframe, six orders each
    assert {w: t for w, _, t in seen} == {"A": False, "B": False, "C": True}                           # only the wrong keyframe with the fewest inliers gets past the top two
    worst = dict((w, s) for w, s, _ in seen)["C"]
    at = lambda limit: ptz.SequenceRegistrar(C, keys_at(m, SPECS, wrong="C", deg=0.7), m, COURT, accept_m=limit).step(view)["accepted"]
    assert at(worst + 1e-9) is True and at(worst - 1e-6) is False                                       # "within the limit" includes the limit


def test_a_still_name_that_is_a_path_is_refused(tmp_path):
    """The still's name becomes part of the private file names (ptzloo_<game>_<still>_rows.json): it may not leave the folder."""
    f = tmp_path / "k.json"
    for name in ("../evil", "a/b", "..", "", ".hidden", "x y", "a\\b"):
        f.write_text(json.dumps({"G32": {name: {"clip": "003_x.mp4", "time_s": 2.0, "points": {"FT_end_A": [500, 450]}}}}))
        with pytest.raises(SystemExit, match="letters, digits"):
            seq.load_clicked_stills(str(f), "G32")
    f.write_text(json.dumps({"G32": {"Arena-A_12": {"clip": "003_x.mp4", "time_s": 2.0, "points": {"FT_end_A": [500, 450]}}}}))
    assert list(seq.load_clicked_stills(str(f), "G32")) == ["Arena-A_12"]


def test_the_clicked_frame_in_a_still_shot_or_at_another_size():
    m = PictureOracle(); cam = cam_at(5.0, 2100.0); keys = keys_at(m, SPECS)
    still_shot = lambda: ((i, pic(cam, 50.0)) for i in range(20))                                      # the camera does not move: every frame of the window is equally near
    rows, found = seq.loo_register(still_shot(), pic(cam, 50.5), 8, C, keys, SHAPE, m, COURT)
    assert found == {"frame": 8, "diff": 0.5, "offset_frames": 0}                                      # a tie goes to the frame time_s names, not to the first of the window
    rows, found = seq.loo_register(still_shot(), np.full((360, 640), 50.0), 8, C, keys, SHAPE, m, COURT)
    assert found == {"frame": None, "diff": float("inf"), "offset_frames": None}                       # a still of another size is no frame of this clip
    L = np.array(list(ptz.landmarks(COURT).values())); truth = {"court": L, "img": ptz.project(C, *cam, L), "names": list(ptz.landmarks(COURT))}
    t = seq.truth_row(rows, found, C, truth)
    assert t["why"] == "still_not_found" and t["error_m_median"] is None
    rec = {"game": "G32", "still": "s", "keyframes": {"A": [0, 0, 1]}, "frame_step": 1, "frames_per_second": 30.0, "seconds": 1.0, "rows": rows, "truth": t}
    text = json.dumps(seq.json_safe(seq.loo_clip_summary(rec)), allow_nan=False)                       # the aggregate stays strict JSON with the infinite difference in it
    assert json.loads(text)["truth_frame"]["picture_diff"] == "inf"
    block = seq.loo_report([{**rec, "clip": "s.mp4", "C": [0, 0, -9], "picture": [720, 1280]}])["games"]["G32"]["truth"]
    assert block["truth_frames_with_an_error"] == 0 and block["no_truth"]["still_not_found"] == 1 and block["rank_correlation_all_pairs_score_vs_error"]["spearman"] is None


def test_the_clip_s_own_clicks_change_nothing_but_its_truth():
    """Leak check on the whole route: move the clip's own clicks (inside the gate) and every registered camera of the clip
    stays where it was; only the error measured against those clicks changes."""
    g, frames_of, grab, fps_of = oracle_game(); m = PictureOracle(); own = "Syn_2"
    a = seq.loo_clip("G32", own, g["stills"], COURT, m, frames_of, grab, fps_of)
    moved = json.loads(json.dumps(g["stills"])); rng = np.random.default_rng(5)
    moved[own]["points"] = {k: (u + 3.0 + rng.normal(0, 1), v - 2.0 + rng.normal(0, 1)) for k, (u, v) in moved[own]["points"].items()}
    b = seq.loo_clip("G32", own, moved, COURT, m, frames_of, grab, fps_of)
    assert np.linalg.norm(np.array(a["C"]) - np.array(b["C"])) < 1e-3 and sorted(a["keyframes"]) == sorted(b["keyframes"]) and own not in b["keyframes"]
    for x, y in zip(a["rows"], b["rows"]):
        assert abs(ang(x["pan"], y["pan"])) < 1e-5 and abs(x["tilt"] - y["tilt"]) < 1e-5 and x["f"] == pytest.approx(y["f"], rel=1e-4)
        assert x["accepted"] is y["accepted"] and x["n_sources"] == y["n_sources"]
    assert b["truth"]["error_m_median"] > a["truth"]["error_m_median"] + 0.02                          # the moved clicks are the truth, and it shows there only


# ------------------------------------------------------------------ (9) the Colab notebook of the first real run, without Colab
NOTEBOOK = _TOOLS / "colab" / "vision_ptz_colab.ipynb"
_REPO = _TOOLS.parent.parent


def notebook_cells():
    nb = json.loads(NOTEBOOK.read_text())
    return nb, ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


def test_notebook_structure_and_built_in_rules():
    import ast, re
    nb, cells = notebook_cells()
    assert nb["nbformat"] == 4 and [c["cell_type"] for c in nb["cells"]] == ["markdown"] + ["code"] * 11
    assert all(c["cell_type"] != "code" or (c["outputs"] == [] and c["execution_count"] is None) for c in nb["cells"])   # no stored output: nothing private can ride in it
    assert len({c["id"] for c in nb["cells"]}) == len(nb["cells"])
    for n, src in enumerate(cells, 1):
        ast.parse(src)                                                                                 # every code cell is Python
        assert src.startswith(f"# {n}. ")
    assert "accelerator" not in nb["metadata"] and "gpuType" not in json.dumps(nb["metadata"])         # a GPU is not asked for ...
    assert "raise" not in cells[1] and all("nvidia-smi" not in c for c in cells[2:])                   # ... and its absence stops nothing
    text = NOTEBOOK.read_text()
    for banned in ("@", "/Users/", "getpass", "userdata", "HF_TOKEN", "api_key", "password", "requirements.txt", "torch", "imwrite", "VideoWriter", "G25", "G26", "G27", "G28", "G29", "gold"):
        assert banned not in text.replace("No holdout or gold game", "").replace("no torch", "").replace("No torch", ""), banned
    ns = {}; exec(cells[0], ns)                                                                        # the settings cell is plain assignments
    assert tuple(ns["TRAINING_GAMES"]) == tuple(sorted(seq.TRAINING_GAMES)) and set(ns["CLIPS"]) == {"G32", "G35"} and all(len(v) == 8 for v in ns["CLIPS"].values())
    # REPO_REF: empty until the reviewed commit that holds the tool exists (the notebook then stops), afterwards that commit's hash
    assert re.fullmatch(r"|[0-9a-f]{7,40}", ns["REPO_REF"]) and ns["ACCEPT_PAIRS"] == "all" and ns["FRAME_STEP"] == 1 and ns["PRIVATE_PREFIX"] == seq.LOO_PREFIX and ns["TOOL"] == "tools/vision/ptz_sequence.py"
    assert ns["PRIV_DIR"].endswith("/work/vision_colab_private") and ns["OUT_DIR"].endswith("/work/vision_colab_out3") and ns["CLIP_DIR"].endswith("/work/vision_ptz_clips")
    assert re.fullmatch(r"[0-9a-f]{64}", ns["KEYFRAMES_SHA256"])
    for msg in re.findall(r'raise RuntimeError\(\s*"([^"]*)', text.replace('\\"', '"')):
        assert msg.startswith(("STOP: ", "CHECK: ")), msg                                              # every stop says so and what to do
    assert text.count("raise RuntimeError(") >= 20
    tool_src = (_TOOLS / "ptz_sequence.py").read_text()
    flags = set(re.findall(r'"(--[a-z-]+)"', "\n".join(cells))) - {"--quiet", "--help"}                  # git's, and argparse's own
    assert {"--loo-clip", "--loo-report", "--loo-selfcheck", "--accept-pairs", "--out-dir", "--summary", "--step"} <= flags
    for flag in flags:                                   # every flag the notebook passes or asks for exists in the tool
        assert f'"{flag}"' in tool_src, flag
    writes = [c for c in cells if "open(" in c and '"w"' in c]
    assert len(writes) == 1 and "def write_agg" in writes[0]                                           # one place writes files: the aggregate writer (private files are copied)
    assert all(d in cells[8] or d in cells[7] for d in ("put_private", "write_agg", "is_done", "begin(", "finish(", "sweep()"))


class FakeColab:
    """Everything the notebook touches outside Python, stubbed: Drive, git, and the tool's two expensive calls. The tool's
    --help and --loo-report run for real from a copy of the repository's files."""

    def __init__(self, tmp_path, monkeypatch):
        import hashlib, shutil, subprocess, types
        self.root = tmp_path / "content"; self.calls = []; self.fail_still = None; self.leak = False; self.selfcheck_ok = True; self.mounted = self.flushed = 0
        self.real_run = subprocess.run
        _, self.cells = notebook_cells()
        ns = {}; exec(self.cells[0], ns); self.clips = ns["CLIPS"]
        self.work = self.root / "drive" / "MyDrive" / "MSU-Alpha-3" / "work"; self.clip_dir = self.work / "vision_ptz_clips"
        keyframes = {}
        for g, files in self.clips.items():
            (self.clip_dir / g).mkdir(parents=True)
            keyframes[g] = {}
            for n, (f, size) in enumerate(sorted(files.items())):
                with open(self.clip_dir / g / f, "wb") as fh:                                          # a sparse stand-in of the whitelisted size; never decoded
                    fh.truncate(size)
                keyframes[g][f"Still{g}_{n}"] = {"clip": f, "time_s": 2.0, "points": {"FT_end_A": [600.0 + n, 400.0], "FT_end_B": [700.0, 380.0 + n], "Arc_axis": [800.0, 420.0]}}
        (self.clip_dir / "ptz_keyframes.json").write_text(json.dumps(keyframes))
        self.sha = hashlib.sha256((self.clip_dir / "ptz_keyframes.json").read_bytes()).hexdigest()
        self.priv = self.work / "vision_colab_private"; self.out = self.work / "vision_colab_out3"
        self.priv.mkdir(); (self.priv / "dets_G30_other_notebook.npz").write_bytes(b"other notebook's cache")
        drive = types.SimpleNamespace(mount=lambda path: setattr(self, "mounted", self.mounted + 1), flush_and_unmount=lambda: setattr(self, "flushed", self.flushed + 1))
        google = types.ModuleType("google"); colab = types.ModuleType("google.colab"); colab.drive = drive; google.colab = colab
        monkeypatch.setitem(sys.modules, "google", google); monkeypatch.setitem(sys.modules, "google.colab", colab)
        monkeypatch.setattr(subprocess, "run", self.run); monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/" + name)
        self.shutil, self.types = shutil, types

    def clone(self, dst):
        for rel in ("tools/vision/ptz_sequence.py", "src/msu_alpha/__init__.py", "src/msu_alpha/vision/__init__.py", "src/msu_alpha/vision/ptz.py",
                    "src/msu_alpha/vision/court.py", "src/msu_alpha/vision/video.py", "config/vocab/rules_edition.yaml"):
            Path(dst, rel).parent.mkdir(parents=True, exist_ok=True); self.shutil.copyfile(_REPO / rel, Path(dst, rel))

    def run(self, cmd, **kw):
        cmd = [str(c) for c in cmd]; self.calls.append(cmd); done = lambda rc=0, out="", err="": self.types.SimpleNamespace(returncode=rc, stdout=out, stderr=err)
        if cmd[0] == "nvidia-smi":
            raise FileNotFoundError
        if cmd[0] == "git":
            if "clone" in cmd:
                self.clone(cmd[-1])
            return done(out=self.ref + "f" * (40 - len(self.ref)) + "\n" if "rev-parse" in cmd else "")
        if "--loo-selfcheck" in cmd:
            return done(out=json.dumps({"loo_selfcheck": "passed", "clips": 4})) if self.selfcheck_ok else done(1, err="loo selfcheck FAILED: stub")
        if "--loo-clip" in cmd:
            arg = lambda k: cmd[cmd.index(k) + 1]
            game, still, out_dir = arg("--game"), arg("--loo-clip"), Path(arg("--out-dir"))
            assert Path(arg("--clips-dir")) == self.clip_dir / game and arg("--keyframes") == str(self.clip_dir / "ptz_keyframes.json") and arg("--accept-pairs") == "all"
            assert self.root / "vision_tmp3" in out_dir.parents and self.out not in out_dir.parents and self.priv not in out_dir.parents
            if still == self.fail_still:
                return done(1, err="stub: the tool failed on " + still)
            rec = _rec(game, still, [(0.04, 0.08), (0.2, 0.4), (None, None), (0.1, 0.1)],
                       {"error_m_median": 0.1 + 0.01 * int(still[-1]), "error_m_max": 0.3, "score_max_m": 0.05 * (1 + int(still[-1])), "score_m": 0.05, "n_sources": 3, "accepted": True})
            if self.leak:
                rec["keyframes"][still] = [0, 0, 3]
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / f"{seq.LOO_PREFIX}{game}_{still}_rows.json").write_text(json.dumps(rec)); np.save(out_dir / f"{seq.LOO_PREFIX}{game}_{still}_H.npy", np.zeros((4, 3, 3)))
            Path(arg("--summary")).write_text(json.dumps(seq.json_safe(seq.loo_clip_summary(rec))))
            return done(out="{}")
        return self.real_run(cmd, **kw)                                                                # python -c (the package check), the tool's --help and --loo-report

    def execute(self, ref="0123abcd", edit=None, cells=11):
        """Run the code cells in order, as Runtime > Run all does; the settings cell's /content is this test's folder."""
        self.ref = ref; ns = {"__name__": "__main__"}
        for n, src in enumerate(self.cells[:cells]):
            if n == 0:
                exec(compile(src.replace('"/content', '"' + str(self.root)), "cell 1", "exec"), ns)
                ns.update(KEYFRAMES_SHA256=self.sha, REPO_REF=ref)                                    # the test's own keyframes file and commit
                if edit:
                    edit(ns)
            else:
                exec(compile(src, f"cell {n + 1}", "exec"), ns)
        return ns

    def tool_calls(self, flag):
        return [c for c in self.calls if flag in c]


def test_notebook_dry_run_with_stub_tools(tmp_path, monkeypatch):
    fake = FakeColab(tmp_path, monkeypatch)
    ns = fake.execute()
    out, priv = sorted(p.name for p in fake.out.iterdir()), sorted(p.name for p in fake.priv.iterdir())
    steps = [f"{seq.LOO_PREFIX}{g}_Still{g}_{n}" for g in ("G32", "G35") for n in range(8)]
    assert out == sorted([f"clip_{s[len(seq.LOO_PREFIX):]}.json" for s in steps] + [f"done_{s}.json" for s in steps] + ["report_ptz_loo.json", "summary.json"])
    assert priv == sorted(["dets_G30_other_notebook.npz"] + [s + e for s in steps for e in ("_rows.json", "_H.npy")])   # the other notebook's cache is untouched
    assert len(fake.tool_calls("--loo-clip")) == 16 and len(fake.tool_calls("--loo-report")) == 1 and len(fake.tool_calls("--loo-selfcheck")) == 1
    assert fake.mounted == 1 and fake.flushed == 1 and not (fake.root / "vision_tmp3").exists() and sorted(ns["RAN"]) == sorted(steps) and ns["SKIPPED"] == []
    assert not any("pip" in c for c in fake.calls) and [c for c in fake.calls if c[0] == "git"][0][:3] == ["git", "clone", "--quiet"]
    assert sorted(p.name for p in fake.clip_dir.rglob("*") if p.is_file()) == sorted([f for v in fake.clips.values() for f in v] + ["ptz_keyframes.json"])   # nothing written beside the clips
    for name in out:                                                                                   # the aggregate folder holds aggregates
        d = json.loads((fake.out / name).read_text())
        assert "rows" not in d and "C" not in d and "dropped_as_not_aggregate" not in d
    report = json.loads((fake.out / "report_ptz_loo.json").read_text())                                # written by the REAL --loo-report from the private rows
    assert sorted(report["games"]) == ["G32", "G35"] and report["games"]["G32"]["clips"] == 8 and report["games"]["G32"]["frames"] == 32
    assert report["games"]["G35"]["truth"]["rank_correlation_all_pairs_score_vs_error"]["spearman"] == 1.0 and report["accept_pairs"] == "all"
    assert report["repo_commit"] == "0123abcd" + "f" * 32 and report["pooled_over_games"]["truth_frames_with_an_error"] == 16
    summary = json.loads((fake.out / "summary.json").read_text())
    assert summary["per_game"]["G32"]["frames"] == 32 and len(summary["steps"]) == 16 and summary["errors"] == [] and summary["gpu_attached_but_unused"] is None
    assert "the acceptance test of decision record 02" in " ".join(summary["not_measured"])
    clip = json.loads((fake.out / "clip_G32_StillG32_3.json").read_text())
    assert clip["own_still_is_a_keyframe"] is False and clip["truth_frame"]["error_m_median"] == 0.13 and clip["args"]["clip"]["file"] in fake.clips["G32"]
    # a second Run all: everything is provably done, the tool is not asked for a single clip
    fake.calls.clear(); ns = fake.execute()
    assert fake.tool_calls("--loo-clip") == [] and len(ns["SKIPPED"]) == 16 and ns["RAN"] == [] and len(fake.tool_calls("--loo-report")) == 1
    assert sorted(p.name for p in fake.priv.iterdir()) == priv
    # another commit: nothing recorded at the old one counts
    fake.calls.clear(); ns = fake.execute(ref="89abcdef")
    assert len(fake.tool_calls("--loo-clip")) == 16 and ns["SKIPPED"] == [] and json.loads((fake.out / "report_ptz_loo.json").read_text())["repo_commit"].startswith("89abcdef")


def test_notebook_stops_before_anything_is_read(tmp_path, monkeypatch):
    fake = FakeColab(tmp_path, monkeypatch)

    def stops(match, **kw):
        fake.calls.clear()
        with pytest.raises(RuntimeError, match=match):
            fake.execute(**kw)
        assert fake.tool_calls("--loo-clip") == [] and not any(p.name.startswith(seq.LOO_PREFIX) for p in fake.priv.iterdir())
        return fake.calls

    assert not [c for c in stops("STOP: the settings cell", ref="") if c[0] == "git"]                  # no pinned commit: not even a clone
    assert not [c for c in stops("STOP: the settings cell", edit=lambda ns: ns["CLIPS"].update(G26={"001_x.mp4": 1})) if c[0] == "git"]   # a holdout game typed into the whitelist
    assert not [c for c in stops("STOP: the settings cell", edit=lambda ns: ns.update(ACCEPT_PAIRS="top2")) if c[0] == "git"]   # the owner's rule is not a setting
    stray = fake.clip_dir / "G32" / "extra_game.mp4"; stray.write_bytes(b"x")
    assert not [c for c in stops("STOP: 1 video file") if c[0] == "git"]                               # a video that is not whitelisted: stop, do not open
    stray.unlink()
    one = fake.clip_dir / "G35" / sorted(fake.clips["G35"])[0]; size = one.stat().st_size
    with open(one, "wb") as fh:
        fh.truncate(size - 1)
    stops("STOP: clip\\(s\\) missing, or not the size")                                                # half-synced clip
    with open(one, "wb") as fh:
        fh.truncate(size)
    stops("STOP: ptz_keyframes.json is missing .* or is not the file", edit=lambda ns: ns.update(KEYFRAMES_SHA256="0" * 64))
    kf = fake.clip_dir / "ptz_keyframes.json"; good = kf.read_text(); sha = fake.sha
    import hashlib
    for change, msg in ((lambda d: d["G32"]["StillG32_0"].update(player="x"), "nothing else"), (lambda d: d.update(G27={}), "games other than"),
                        (lambda d: d["G35"]["StillG35_1"].update(clip="elsewhere.mp4"), "do not name exactly")):
        d = json.loads(good); change(d); kf.write_text(json.dumps(d)); fake.sha = hashlib.sha256(kf.read_bytes()).hexdigest()
        stops("STOP: .*" + msg)
    kf.write_text(good); fake.sha = sha
    stops("STOP: REPO_REF must be a commit hash", ref="main")                                          # a branch name is not a pin
    fake.selfcheck_ok = False
    stops("STOP: .*--loo-selfcheck did not pass")
    fake.selfcheck_ok = True
    assert not fake.out.exists() or not any(p.name.startswith(("clip_", "done_", "report")) for p in fake.out.iterdir())


def test_notebook_leaves_nothing_half_done(tmp_path, monkeypatch):
    fake = FakeColab(tmp_path, monkeypatch)
    fake.fail_still = "StillG32_5"
    with pytest.raises(RuntimeError, match="STOP: tools/vision/ptz_sequence.py failed for ptzloo_G32_StillG32_5"):
        fake.execute()
    out = sorted(p.name for p in fake.out.iterdir())
    assert "error_ptzloo_G32_StillG32_5.json" in out and "done_ptzloo_G32_StillG32_5.json" not in out and "report_ptz_loo.json" not in out and "summary.json" not in out
    assert len([n for n in out if n.startswith("done_")]) == 5 and len([p for p in fake.priv.iterdir() if p.name.startswith(seq.LOO_PREFIX)]) == 10
    assert not (fake.root / "vision_tmp3" / "G32_StillG32_5").exists()
    # what a killed session leaves: a half-copied file and private files no completion record lists
    (fake.priv / "ptzloo_G32_StillG32_6_rows.json").write_text("{}"); (fake.priv / "ptzloo_G32_StillG32_7_H.npy.part").write_bytes(b"half")
    (fake.out / "clip_G32_StillG32_6.json").write_text("{}")
    fake.fail_still = None; fake.calls.clear()
    ns = fake.execute()
    assert len(fake.tool_calls("--loo-clip")) == 11 and len(ns["SKIPPED"]) == 5                        # the five finished clips are kept, the rest run
    out = sorted(p.name for p in fake.out.iterdir())
    assert "error_ptzloo_G32_StillG32_5.json" not in out and "report_ptz_loo.json" in out and len([n for n in out if n.startswith("done_")]) == 16
    assert not any(p.name.endswith(".part") for p in fake.priv.iterdir()) and (fake.priv / "dets_G30_other_notebook.npz").read_bytes() == b"other notebook's cache"
    assert json.loads((fake.priv / "ptzloo_G32_StillG32_6_rows.json").read_text())["still"] == "StillG32_6"   # the orphan was replaced by a real record
    # a clip whose own still is among its keyframes is no truth: stop, keep nothing of it
    fake.leak = True; fake.calls.clear()
    with pytest.raises(RuntimeError, match="STOP: the clip's own clicked still was among its keyframes"):
        fake.execute(ref="feedbeef")
    assert not (fake.priv / "ptzloo_G32_StillG32_0_rows.json").exists() and not (fake.out / "done_ptzloo_G32_StillG32_0.json").exists()
    # the report is never written from a partial run
    fake.leak = False
    with pytest.raises(RuntimeError, match="STOP: no completion record at this commit"):
        ns = fake.execute(ref="feedbeef", cells=8); exec(fake.cells[9], ns)


# ------------------------------------------------------------------ (9) cost that changes nothing, and the "anchored" mode
def test_the_backward_test_on_chosen_features_only_gives_the_same_matches():
    """SiftMatcher.match asks the backward ratio test only for the features of b that a feature of a chose. Against the
    matcher as it was (both directions over everything): the same pairs, in the same order, to the last digit."""
    world = seq.synthetic_world(3); m = ptz.make_matcher("sift", n_features=900)

    def as_it_was(a, b):
        (pa, da), (pb, db) = a, b
        fwd = {x.queryIdx: x.trainIdx for x, y in m._bf.knnMatch(da, db, k=2) if x.distance < m.ratio * y.distance}
        back = {x.queryIdx: x.trainIdx for x, y in m._bf.knnMatch(db, da, k=2) if x.distance < m.ratio * y.distance}
        keep = [(i, j) for i, j in fwd.items() if back.get(j) == i]
        return pa[[i for i, _ in keep]].reshape(-1, 2), pb[[j for _, j in keep]].reshape(-1, 2)
    views = [seq.render(world, cam_at(y, f), t, seed=n) for n, (y, f, t) in enumerate(((4.0, 2000.0, 0.0), (5.0, 2300.0, 1.0), (9.0, 1900.0, 2.0), (20.0, 2600.0, 3.0)))]
    feats = [m.features(v, seq.frame_mask(SHAPE)) for v in views]
    total = 0
    for i in range(4):
        for j in range(4):
            new, old = m.match(feats[i], feats[j]), as_it_was(feats[i], feats[j])
            assert np.array_equal(new[0], old[0]) and np.array_equal(new[1], old[1])
            total += len(new[0])
    assert total > 2000                                                                                # the comparison is over real matches, not empty lists
    lone = (feats[0][0][:5], feats[0][1][:5])                                                          # nothing passes the forward test: no backward search, no match
    none = m.match(lone, (feats[3][0][:5], feats[3][1][:5]))
    assert none[0].shape == (0, 2) and np.array_equal(none[0], as_it_was(lone, (feats[3][0][:5], feats[3][1][:5]))[0])


def test_scaled_matcher_is_a_named_setting_that_reports_full_size_pixels():
    world = seq.synthetic_world(3); key, new = cam_at(4.0, 2000.0), cam_at(5.0, 2200.0)
    a, b = seq.render(world, new, None), seq.render(world, key, None)
    half = ptz.ScaledMatcher(ptz.make_matcher("sift", n_features=1500), 0.5)
    assert half.name == "sift@0.5" and half.scale == 0.5
    fa, fb = half.features(a, seq.frame_mask(SHAPE)), half.features(b, seq.frame_mask(SHAPE))
    assert fa[0][:, 0].max() > 1000 and fa[0][:, 1].max() <= 720 * ptz.BOTTOM_CUT + 2                  # full-size pixels, the mask honoured
    s = ptz.keyframe_source(*half.match(fa, fb), key)
    assert s is not None and s["inliers"] >= 50 and seq.floor_error_m((s["pan"], s["tilt"], s["f"]), new, COURT) < 0.05   # the camera is the full-size picture's
    full = ptz.make_matcher("sift", n_features=1500)
    assert len(full.features(a, seq.frame_mask(SHAPE))[0]) > len(fa[0])                                 # it is another computation, which is why it is never a default
    for bad in (1.0, 0.0, 1.5):
        with pytest.raises(ValueError, match="between 0 and 1"):
            ptz.ScaledMatcher(full, bad)


def test_background_points_are_corners_outside_the_mask():
    im = np.zeros((200, 300), np.uint8)
    for x, y in ((40, 40), (140, 60), (240, 120)):
        im[y:y + 30, x:x + 30] = 255                                                                   # three squares: twelve corners
    p = ptz.background_points(im, None, max_points=50, min_distance=5.0)
    corners = np.array([(x + dx, y + dy) for x, y in ((40, 40), (140, 60), (240, 120)) for dx in (0, 29) for dy in (0, 29)], float)
    assert len(p) == 12 and all(np.linalg.norm(corners - q, axis=1).min() < 2.0 for q in p)
    mask = np.full(im.shape, 255, np.uint8); mask[:, 120:] = 0
    left = ptz.background_points(im, mask, max_points=50, min_distance=5.0)
    assert len(left) == 4 and left[:, 0].max() < 120                                                   # nothing where the mask is 0
    assert len(ptz.background_points(im, None, max_points=5, min_distance=5.0)) == 5                    # the budget
    assert len(ptz.background_points(im, None, max_points=50, min_distance=45.0)) == 3                  # one per square at that distance
    assert ptz.background_points(np.zeros((50, 50), np.uint8)).shape == (0, 2)


def test_flow_follows_points_by_the_known_shift_and_the_there_and_back_test_drops_covered_ones():
    rng = np.random.default_rng(0)
    a = seq._paint(rng, 640, 360, 300)
    shift = (7.0, -3.0)
    b = cv2.warpAffine(a, np.array([[1.0, 0, shift[0]], [0, 1.0, shift[1]]]), (640, 360), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    p = ptz.background_points(a, None, max_points=120)
    p = p[(p > 40).all(1) & (p[:, 0] < 600) & (p[:, 1] < 320)]
    q, ok = ptz.lk_track(a, b, p)
    assert len(p) > 60 and ok.mean() > 0.95 and np.abs(q[ok] - p[ok] - shift).max() < 0.2
    far = np.array([[1.0, 0, 60.0], [0, 1.0, 25.0]]); c = cv2.warpAffine(a, far, (640, 360), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    inside = (p[:, 0] < 540) & (p[:, 1] < 290)
    g, okg = ptz.lk_track(a, c, p[inside], guess_b=p[inside] + (58.0, 27.0))                            # a start two pixels off a large move
    assert okg.mean() > 0.95 and np.abs(g[okg] - p[inside][okg] - (60.0, 25.0)).max() < 0.2
    covered = b.copy(); covered[:, 320:] = seq._paint(np.random.default_rng(5), 320, 360, 200)         # the right half is something else now
    q2, ok2 = ptz.lk_track_checked(a, covered, p)
    right = p[:, 0] + shift[0] > 330; left = p[:, 0] + shift[0] < 300
    assert ok2[left].mean() > 0.95 and ok2[right].mean() < 0.3                                          # most covered points fail the test, a stable wrong patch can pass
    assert np.abs(q2[ok2 & left] - p[ok2 & left] - shift).max() < 0.3 and np.median(np.linalg.norm(q2[ok2] - p[ok2] - shift, axis=1)) < 0.3
    e, oke = ptz.lk_track(a, b, np.zeros((0, 2)))
    assert e.shape == (0, 2) and oke.shape == (0,) and ptz.lk_track_checked(a, b, np.zeros((0, 2)))[0].shape == (0, 2)


def test_project_many_is_project_for_each_camera():
    rng = np.random.default_rng(1); cams = [cam_at(4.0, 2000.0), cam_at(11.0, 2900.0, 1.0), cam_at(22.0, 1500.0, -2.0)]
    R = ptz.rays(*cams[0], rng.uniform(0, [1280, 720], (50, 2)))
    P = ptz.project_many(np.array([[c[0], c[1], np.log(c[2])] for c in cams]), R)
    assert P.shape == (3, 50, 2)
    for k, c in enumerate(cams):
        want = ptz.project(np.zeros(3), *c, R)
        assert np.array_equal(np.isnan(P[k]), np.isnan(want)) and np.allclose(P[k], want, atol=1e-8, equal_nan=True)
    back = ptz.project_many(np.array([[cams[0][0] + np.pi, -cams[0][1], np.log(2000.0)]]), R)           # looking the other way: every ray is behind the camera
    assert np.isnan(back).all()


def test_flow_camera_fits_the_rotation_and_zoom_and_leaves_movers_out():
    rng = np.random.default_rng(2)
    prev, new = cam_at(6.0, 2200.0), (cam_at(6.4, 2200.0, 0.2)[0], cam_at(6.4, 2200.0, 0.2)[1], 2230.0)   # a pan, a tilt and a zoom in one frame
    a = rng.uniform([20, 20], [1260, 580], (300, 2)); b = ptz.project(np.zeros(3), *new, ptz.rays(*prev, a))
    assert 5.0 < np.linalg.norm(b - a, axis=1).mean() < 60.0
    pan, tilt, f, inl, rms = ptz.flow_camera(prev, a, b)
    assert abs(ang(pan, new[0])) < 1e-9 and abs(tilt - new[1]) < 1e-9 and f == pytest.approx(new[2], rel=1e-9) and inl.all() and rms < 1e-6
    still = ptz.flow_camera(prev, a, a)                                                                # nothing moved: the same camera
    assert abs(ang(still[0], prev[0])) < 1e-12 and still[2] == pytest.approx(prev[2], rel=1e-12) and still[3].all()
    movers = rng.random(300) < 0.3; bm = b.copy(); bm[movers] += rng.uniform(5, 40, (int(movers.sum()), 2)) * rng.choice([-1, 1], (int(movers.sum()), 2))
    r = ptz.flow_camera(prev, a, bm, rng=np.random.default_rng(0))                                     # 30 % of the points ride on players
    assert np.array_equal(r[3], ~movers) and abs(ang(r[0], new[0])) < 1e-9 and r[2] == pytest.approx(new[2], rel=1e-9)
    slow = np.zeros(300, bool); slow[:45] = True                                                       # 15 % move one pixel: inside the two-pixel gate
    bs = b + rng.normal(0, 0.1, b.shape); bs[slow] += (1.0, 0.0)
    wide, tight = ptz.flow_camera(prev, a, bs, tight=0.0), ptz.flow_camera(prev, a, bs)
    err = lambda r: seq.floor_error_m(r[:3], new, COURT)
    assert wide[3][slow].all() and not tight[3][slow].any() and tight[3][~slow].mean() > 0.95           # the tightened gate drops exactly the slow movers ...
    assert err(wide) > 5 * err(tight) and err(tight) < 0.002                                           # ... which is the difference between a pull every frame and none
    assert ptz.flow_camera(prev, a[:2], b[:2]) is None and ptz.flow_camera(prev, a, b[:10]) is None
    bad = b.copy(); bad[0, 0] = np.nan
    assert ptz.flow_camera(prev, a, bad) is None
    noise = ptz.flow_camera(prev, a, rng.uniform([0, 0], [1280, 590], a.shape), rng=np.random.default_rng(0))   # a cut: the 'flow' is anything
    assert noise is None or noise[3].sum() < ptz.FLOW_MIN_INLIERS
    twice = [ptz.flow_camera(prev, a, bm, rng=np.random.default_rng(4))[:3] for _ in range(2)]
    assert twice[0] == twice[1]                                                                        # the same sample gives the same camera


def test_carried_cameras_move_with_the_frame_and_keep_their_disagreement():
    anchor = (3.0, 0.30, 2000.0); sources = [(3.001, 0.3005, 2010.0), (2.999, 0.2990, 1990.0)]
    cam = (3.05, 0.28, 2200.0)
    out = ptz.carried_cameras(sources, anchor, cam)
    assert out[0] == pytest.approx((3.051, 0.2805, 2211.0)) and out[1] == pytest.approx((3.049, 0.279, 2189.0))
    assert ptz.carried_cameras([anchor], anchor, cam)[0] == pytest.approx(cam) and ptz.carried_cameras(sources, anchor, anchor) == [pytest.approx(s) for s in sources]


def stub_carry(reg, cams):
    """Replace the flow of an AnchoredRegistrar by a script: frame i is 'carried' to cams[i] with the check result and
    drift given in script[i] (default: check passed, no drift). The decisions of step() are then known answers."""
    script = {}

    def carry(img, mask):
        k = reg.n - 1; why, drift = script.get(k, (None, 0.0))
        cam = cams[k]
        return {"cam": None if why == "flow_points" else cam, "why": why, "points": 300, "inliers": 0 if why == "flow_points" else 280,
                "share": 0.93, "rms_px": 0.2, "spread": 0.5, "pts": np.zeros((250, 2)), "found": 150, "reproj_px": 0.4, "drift_m": drift}
    reg._carry = carry; reg._refill = lambda img, m: None
    return script


def anchored_oracle(specs=SPECS, cams=None, wrong=None, deg=0.5, **kw):
    m = PictureOracle(); reg = ptz.AnchoredRegistrar(C, keys_at(m, specs, wrong, deg), m, COURT, **kw)
    return reg, stub_carry(reg, cams), m


def test_anchored_steps_anchor_on_schedule_and_say_how_each_camera_was_obtained():
    cams = [cam_at(4.0 + 0.3 * i, 2000.0 + 10.0 * i) for i in range(12)]
    reg, script, m = anchored_oracle(cams=cams + cams[:1], anchor_every=5)
    rows = [reg.step(pic(cam, i)) for i, cam in enumerate(cams)]
    assert [r["camera_from"] for r in rows] == ["keyframes"] + ["flow"] * 4 + ["keyframes"] + ["flow"] * 4 + ["keyframes", "flow"]
    assert [r["status"] for r in rows] == [{"keyframes": "keyframes", "flow": "flow"}[r["camera_from"]] for r in rows]
    assert [r["frames_since_anchor"] for r in rows] == [0, 1, 2, 3, 4, 0, 1, 2, 3, 4, 0, 1] and [r["anchor_frame"] for r in rows] == [0] * 5 + [5] * 5 + [10] * 2
    assert [r["anchor_reason"] for r in rows] == ["start"] + [None] * 4 + ["schedule"] + [None] * 4 + ["schedule", None]
    for r, cam in zip(rows, cams):
        assert_cam(r, cam); assert r["accepted"] is True and r["anchor_accepted"] is True and r["chain"] == 0
        if r["camera_from"] == "flow":
            assert r["keyframes"] == [] and r["keyframes_tried"] == 0 and r["n_sources"] >= 2 and r["inliers"] == 280 and r["rms_px"] == 0.2
            assert r["check"] == "ok" and r["flow"] == {"points": 300, "inliers": 280, "share": 0.93, "rms_px": 0.2, "spread": 0.5}
            assert r["anchor_points_found"] == 150 and r["anchor_reproj_px"] == 0.4 and r["drift_m"] == 0.0
            assert r["score_max_m"] == r["anchor_score_max_m"] and r["score_m"] == r["anchor_score_m"] and r["score_max_m"] < 1e-6
        else:
            assert r["keyframes_tried"] == 3 and len(r["keyframes"]) == r["n_sources"] >= 2 and r["anchor_score_max_m"] is None
    assert rows[0]["check"] is None and rows[0]["flow"] is None and rows[5]["check"] == "ok" and rows[5]["flow"]["inliers"] == 280   # what the anchor replaced
    features_taken = len({id(a) for a, _ in m.calls})
    assert features_taken == 3 and len(m.calls) == 9                                                   # keyframes were matched at the three anchors only
    json.dumps(rows)
    assert reg.step(pic(cams[0], 0), index=250)["frame"] == 250                                        # a frame number of the caller's


def test_anchored_with_an_anchor_at_every_frame_is_the_every_frame_mode():
    cams = [cam_at(4.0 + 0.5 * i, 2000.0 + 40.0 * i, 0.3 * np.sin(i)) for i in range(8)]
    reg, _, m = anchored_oracle(cams=cams, wrong="C", deg=0.2, anchor_every=1)
    reg._carry = None                                                                                  # never called: no flow is computed at all
    ref = ptz.SequenceRegistrar(C, keys_at(m, SPECS, "C", 0.2), m, COURT)
    for i, cam in enumerate(cams):
        a, e = reg.step(pic(cam, i)), ref.step(m.features(cam))
        assert {k: a[k] for k in e} == e                                                               # every field of the every-frame row, to the last digit
        assert a["camera_from"] == "keyframes" and a["anchor_reason"] == ("start" if i == 0 else "schedule") and a["frames_since_anchor"] == 0


def test_a_failed_check_makes_an_anchor_and_a_camera_is_never_carried_past_it():
    cams = [cam_at(4.0 + 0.3 * i, 2000.0) for i in range(10)]
    reg, script, m = anchored_oracle(cams=cams, anchor_every=6)
    wrong = (cams[3][0] + np.radians(1.0), cams[3][1], cams[3][2])                                     # the flow at frame 3 is a degree off and its check says so
    script[3] = ("anchor_reprojection", 0.4); flowed = list(cams); flowed[3] = wrong
    reg._carry = (lambda old: lambda img, mask: {**old(img, mask), "cam": flowed[reg.n - 1]})(reg._carry)
    rows = [reg.step(pic(cam, i)) for i, cam in enumerate(cams)]
    assert [r["camera_from"] for r in rows] == ["keyframes", "flow", "flow", "keyframes"] + ["flow"] * 5 + ["keyframes"]
    assert rows[3]["anchor_reason"] == "check:anchor_reprojection" and rows[3]["check"] == "anchor_reprojection" and rows[3]["drift_m"] == 0.4
    assert_cam(rows[3], cams[3])                                                                       # the keyframes' camera, not the flow's
    assert rows[3]["frames_since_anchor"] == 0 and [r["frames_since_anchor"] for r in rows[4:9]] == [1, 2, 3, 4, 5] and rows[9]["anchor_reason"] == "schedule"
    free, script2, _ = anchored_oracle(cams=cams, anchor_every=6, reanchor_on_check=False)             # the check switched off: this is what silent drift is
    script2[3] = ("anchor_reprojection", 0.4)
    free._carry = (lambda old: lambda img, mask: {**old(img, mask), "cam": flowed[free.n - 1]})(free._carry)
    drifted = [free.step(pic(cam, i)) for i, cam in enumerate(cams)][3]
    assert drifted["camera_from"] == "flow" and drifted["check"] == "anchor_reprojection" and drifted["accepted"] is False
    assert abs(ang(drifted["pan"], cams[3][0])) == pytest.approx(np.radians(1.0))
    for line in ("flow_inliers", "flow_share", "flow_spread", "anchor_points", "flow_points"):
        reg, script, _ = anchored_oracle(cams=cams, anchor_every=6)
        script[2] = (line, 0.0)
        r = [reg.step(pic(cam, i)) for i, cam in enumerate(cams[:3])][2]
        assert r["anchor_reason"] == "check:" + line and r["camera_from"] == "keyframes" and r["frames_since_anchor"] == 0


def test_no_keyframe_after_a_failed_check_is_a_lost_frame_and_the_next_frame_starts_again():
    off = cam_at(25.0, 3400.0)                                                                         # a view no keyframe of SPECS[:2] shares
    cams = [cam_at(4.0, 2000.0), cam_at(4.3, 2000.0), off, off, cam_at(5.0, 2000.0), cam_at(5.3, 2000.0)]
    reg, script, m = anchored_oracle(specs=SPECS[:2], cams=cams, anchor_every=6)
    script[2] = ("flow_share", None); script[3] = ("flow_points", None)
    rows = [reg.step(pic(cam, i)) for i, cam in enumerate(cams)]
    assert [r["camera_from"] for r in rows] == ["keyframes", "flow", None, None, "keyframes", "flow"]
    assert [r["status"] for r in rows[2:4]] == ["lost", "lost"] and [r["anchor_reason"] for r in rows[2:5]] == ["check:flow_share", "start", "start"]
    for r in rows[2:4]:
        assert r["pan"] is None and r["accepted"] is False and r["anchor_frame"] is None and r["frames_since_anchor"] is None and r["n_sources"] == 0
    assert rows[2]["check"] == "flow_share" and rows[3]["check"] is None                               # frame 3 had no camera to carry
    assert rows[4]["frames_since_anchor"] == 0 and rows[5]["anchor_frame"] == 4 and rows[5]["accepted"] is True


def test_a_due_anchor_without_a_keyframe_stays_carried_unaccepted_and_is_tried_again():
    off = cam_at(25.0, 3400.0)
    cams = [cam_at(4.0, 2000.0), cam_at(4.3, 2000.0), cam_at(4.6, 2000.0), off, off, off, off, cam_at(5.0, 2000.0), cam_at(5.2, 2000.0)]
    reg, script, m = anchored_oracle(specs=SPECS[:2], cams=cams, anchor_every=3, max_chain=3)
    rows = [reg.step(pic(cam, i)) for i, cam in enumerate(cams)]
    assert [r["camera_from"] for r in rows] == ["keyframes", "flow", "flow", "flow", "flow", "flow", None, "keyframes", "flow"]
    assert [r["anchor_reason"] for r in rows] == ["start", None, None, "schedule", "retry", "retry", "retry", "start", None]
    for r in rows[3:6]:                                                                                # the check passed, so the camera is carried, but nothing vouches for it
        assert r["accepted"] is False and r["accepted_top_two"] is False and r["anchor_frame"] == 0 and r["keyframes_tried"] == 2 and r["check"] == "ok"
    assert [r["frames_since_anchor"] for r in rows[1:6]] == [1, 2, 3, 4, 5] and rows[1]["accepted"] and rows[2]["accepted"]
    assert rows[6]["status"] == "lost" and rows[6]["pan"] is None                                      # max_chain carried frames past the due anchor, then lost
    assert rows[7]["frames_since_anchor"] == 0 and rows[8]["accepted"] is True


def test_acceptance_is_carried_from_the_anchor_with_the_measured_drift_added():
    cams = [cam_at(8.0 + 0.2 * i, 2200.0) for i in range(6)]
    reg, script, m = anchored_oracle(cams=cams, wrong="C", deg=0.2, anchor_every=10, accept_m=0.30)    # keyframe C is 0.2 degrees off: a real score at the anchor
    script.update({2: (None, 0.05), 3: (None, 0.5), 4: (None, None), 5: (None, float("inf"))})
    rows = [reg.step(pic(cam, i)) for i, cam in enumerate(cams)]
    s0 = rows[0]["score_max_m"]
    assert rows[0]["accepted"] is True and 0.05 < s0 < 0.20
    for r in rows[1:]:
        assert r["anchor_score_max_m"] == pytest.approx(s0, rel=0.05) and r["anchor_accepted"] is True  # the anchor's disagreement, re-read on this frame's floor
    ref = ptz.SequenceRegistrar(C, keys_at(m, SPECS, "C", 0.2), m, COURT)
    assert rows[2]["anchor_score_max_m"] == pytest.approx(ref.step(m.features(cams[2]))["score_max_m"], rel=1e-3)   # what the keyframes say AT that frame
    assert rows[1]["score_max_m"] == rows[1]["anchor_score_max_m"] and rows[1]["accepted"] is True
    assert rows[2]["score_max_m"] == pytest.approx(rows[2]["anchor_score_max_m"] + 0.05) and rows[2]["score_m"] == pytest.approx(rows[2]["anchor_score_m"] + 0.05) and rows[2]["accepted"] is True
    assert rows[3]["score_max_m"] == pytest.approx(rows[3]["anchor_score_max_m"] + 0.5) and rows[3]["accepted"] is False and rows[3]["accepted_top_two"] is False   # the drift alone is over the limit
    assert rows[4]["drift_m"] is None and rows[4]["score_max_m"] is None and rows[4]["accepted"] is False      # no measured drift, no acceptance
    assert rows[5]["score_max_m"] == float("inf") and rows[5]["accepted"] is False
    edge, script, _ = anchored_oracle(cams=cams, wrong="C", deg=0.2, anchor_every=10, accept_m=0.30)   # the limit is inclusive of score plus drift, as at an anchor
    first = edge.step(pic(cams[0], 0)); probe = ptz.AnchoredRegistrar(C, keys_at(m, SPECS, "C", 0.2), m, COURT, anchor_every=10); stub_carry(probe, cams)
    probe.step(pic(cams[0], 0)); room = 0.30 - probe.step(pic(cams[1], 1))["anchor_score_max_m"]
    script[1] = (None, room + 1e-6)
    assert edge.step(pic(cams[1], 1))["accepted"] is False
    tight, _, _ = anchored_oracle(cams=cams, wrong="C", deg=0.2, anchor_every=10, accept_m=0.01)       # an UNACCEPTED anchor: its whole chain is unaccepted
    rows = [tight.step(pic(cam, i)) for i, cam in enumerate(cams[:4])]
    assert [r["accepted"] for r in rows] == [False] * 4 and [r["anchor_accepted"] for r in rows] == [False] * 4 and rows[1]["drift_m"] == 0.0
    one, _, _ = anchored_oracle(specs=SPECS[1:2], cams=cams, anchor_every=10)                          # one source at the anchor: no score, nothing to carry
    rows = [one.step(pic(cam, i)) for i, cam in enumerate(cams[:3])]
    assert [r["n_sources"] for r in rows] == [1, 1, 1] and all(r["accepted"] is False and r["score_max_m"] is None for r in rows)
    top, script, _ = anchored_oracle(specs=SPECS + (("D", 9.0, 2100.0),), cams=cams, wrong="C", deg=2.0, anchor_every=10, accept_pairs="top2")
    rows = [top.step(pic(cam, i)) for i, cam in enumerate(cams[:2])]                                   # under the top-two rule the carried frame follows the top two
    assert rows[1]["accepted"] == rows[0]["accepted"] and rows[1]["accepted_top_two"] == rows[0]["accepted_top_two"]


def test_anchored_refuses_settings_it_cannot_honour():
    m = PictureOracle()
    for kw, text in (({"anchor_every": 0}, "anchor_every"), ({"anchor_every": 2.5}, "anchor_every"), ({"flow_scale": 0.0}, "flow_scale"), ({"flow_scale": 1.5}, "flow_scale"),
                     ({"accept_pairs": "most"}, "accept_pairs"), ({"max_keyframes": 2}, "max_keyframes")):
        with pytest.raises(ValueError, match=text):
            ptz.AnchoredRegistrar(C, keys_at(m, SPECS), m, COURT, **kw)
    reg = ptz.AnchoredRegistrar(C, keys_at(m, SPECS), m, COURT)
    with pytest.raises(ValueError, match="picture is"):
        reg.step(np.zeros((360, 640), np.uint8))
    assert ptz.MODES == ("every_frame", "anchored") and reg.anchor_every == ptz.ANCHOR_EVERY and reg.flow_scale == 1.0


@pytest.fixture(scope="module")
def rendered():
    """One rendered clip for the anchored mode with real flow and SIFT: 34 frames of a pan and zoom, four keyframe stills."""
    world = seq.synthetic_world(0); m = ptz.make_matcher("sift", n_features=1500)
    path = seq.synthetic_path(34, y=(4.0, 12.0), f=(1900.0, 2300.0))
    return {"world": world, "m": m, "keys": seq.synthetic_keyframes(world, m), "cams": [cam for _, cam in path],
            "pics": [seq.render(world, cam, t, seed=i) for i, (t, cam) in enumerate(path)]}


def run_rendered(g, **kw):
    return seq._with_error(seq.register(enumerate(g["pics"]), C, g["keys"], SHAPE, g["m"], COURT, **kw), g["cams"], COURT)


def test_anchored_on_a_rendered_clip_carries_the_camera_by_real_flow(rendered):
    every = run_rendered(rendered); rows = run_rendered(rendered, mode="anchored", anchor_every=8)
    assert [r["frame"] for r in rows if r["camera_from"] == "keyframes"] == [0, 8, 16, 24, 32] and sum(r["camera_from"] == "flow" for r in rows) == 29
    assert all(r["anchor_reason"] in ("start", "schedule") for r in rows if r["camera_from"] == "keyframes")   # no check failed on a clean clip
    for r, e in zip(rows, every):
        assert r["error_m"] < 0.02 and e["error_m"] < 0.02 and r["seconds"] > 0                         # both modes on the known camera, metres on the floor
        if r["camera_from"] == "keyframes":                                                             # an anchor is the every-frame result of that frame
            assert r["n_sources"] == e["n_sources"] and [k["keyframe"] for k in r["keyframes"]] == [k["keyframe"] for k in e["keyframes"]]
            assert seq.floor_error_m((r["pan"], r["tilt"], r["f"]), (e["pan"], e["tilt"], e["f"]), COURT) < 1e-4 and r["accepted"] == e["accepted"]
            assert r["score_max_m"] == pytest.approx(e["score_max_m"], abs=1e-4)
        else:
            assert r["check"] == "ok" and r["flow"]["inliers"] >= ptz.FLOW_MIN_INLIERS and r["flow"]["share"] >= ptz.FLOW_MIN_SHARE
            assert r["anchor_points_found"] >= ptz.MIN_INLIERS and r["anchor_reproj_px"] <= ptz.ANCHOR_REPROJ_MAX_PX and r["accepted"] is True
            at = rows[r["anchor_frame"]]["error_m"]
            assert r["error_m"] <= at + r["drift_m"] + 0.002                                            # the measured drift bounds what the carried camera lost
            assert r["score_max_m"] == pytest.approx(r["anchor_score_max_m"] + r["drift_m"]) and r["score_max_m"] < 0.05
    half = run_rendered(rendered, mode="anchored", anchor_every=8, flow_scale=0.5)                      # the flow on the half-size picture: a named setting
    assert [r["camera_from"] for r in half] == [r["camera_from"] for r in rows] and max(r["error_m"] for r in half) < 0.02
    assert any(h["pan"] != r["pan"] for h, r in zip(half, rows) if r["camera_from"] == "flow")          # ... and another computation
    s = seq.summarise(rows)
    assert s["registered_from_keyframes"] == 5 and s["lost"] == 0 and s["anchored"]["anchors"] == 5 and s["anchored"]["carried_by_flow"] == 29
    assert s["anchored"]["anchor_tried_because"] == {"start": 1, "schedule": 4, "check": 0, "retry": 0, "gap": 0} and s["anchored"]["frames_since_anchor_carried"]["max"] == 7.0
    assert "anchored" not in seq.summarise(every)                                                       # the every-frame summary has no new key
    with pytest.raises(SystemExit, match="unknown mode"):
        seq.register(enumerate(rendered["pics"][:1]), C, rendered["keys"], SHAPE, rendered["m"], COURT, mode="fast")


def test_a_covered_stretch_and_a_cut_force_anchors_instead_of_silent_drift(rendered):
    """An occluder over most of the picture whose own texture moves coherently (so the flow ON it looks healthy), and a cut:
    with the check, no frame's camera comes from the flow in the broken stretch; without it the camera drifts by metres."""
    b = seq.broken_flow_check(rendered["world"], rendered["keys"], rendered["m"], anchor_every=15, n=30, first=17, last=22)
    part, whole = (b["occluder_over_most_of_the_picture"][k] for k in ("covers_88_percent", "covers_everything"))
    for case in (part, whole):
        a = case["anchored"]
        assert case["covered_frames"] == [17, 22] and a["frames"] == 6 and a["anchor_reason_at_the_first_frame"].startswith("check:")   # frame 17 is off the schedule
        assert a["camera_from_flow"] == 0 and a["carried_past_a_failed_check"] == 0 and a["camera_from_keyframes"] + a["lost"] == 6
        assert a["first_frame_after"]["camera_from"] == "keyframes" and a["first_frame_after"]["error_m"] < 0.02
    assert whole["anchored"]["lost"] == 6 and whole["anchored"]["accepted"] == 0                        # nothing to see: lost, not guessed
    assert part["anchored"]["error_m"]["n"] == part["anchored"]["camera_from_keyframes"] and (part["anchored"]["error_m"]["n"] == 0 or part["anchored"]["error_m"]["max"] < 0.05)
    off = part["check_switched_off"]                                                                    # the same clip with the check ignored
    assert off["carried_past_a_failed_check"] >= 4 and off["error_m"]["max"] > 1.0 and off["accepted"] <= 1
    cut = b["cut"]["anchored"]
    assert cut["anchor_reason_at_the_first_frame"].startswith("check:") and cut["camera_from_keyframes"] == 1 and cut["error_m"]["max"] < 0.02
    assert cut["first_frame_after"]["camera_from"] == "flow" and cut["first_frame_after"]["error_m"] < 0.02


def test_cover_and_cut_path_are_what_they_say():
    world = seq.synthetic_world(0); im = seq.render(world, cam_at(6.0), None)
    c0, c1 = seq.cover(im, 0), seq.cover(im, 1)
    n = int(round(0.88 * 1280))
    assert np.array_equal(c0[:, n:], im[:, n:]) and (c0[:, :n] != im[:, :n]).mean() > 0.9 and c0.shape == im.shape
    assert np.array_equal(c1[:-2, :n - 6], c0[2:, 6:n])                                                 # the occluder's texture moves 6 px left, 2 px up per frame
    assert (seq.cover(im, 0, share=1.0) != im).mean() > 0.9
    path = seq.cut_path(20, 8)
    jump = lambda i: np.linalg.norm(ptz.to_floor(C, *path[i][1], np.array([ptz.PP])) - ptz.to_floor(C, *path[i - 1][1], np.array([ptz.PP])))
    assert len(path) == 20 and jump(8) > 5.0 and max(jump(i) for i in range(1, 20) if i != 8) < 0.5     # one jump of metres, at the cut


def test_drift_bins_and_the_anchored_summary_known_answers():
    row = lambda frame, src, since, anchor, err, drift, **kw: {"frame": frame, "camera_from": src, "frames_since_anchor": since, "anchor_frame": anchor, "error_m": err,
                                                             "drift_m": drift, "status": {"keyframes": "keyframes", "flow": "flow", None: "lost"}[src],
                                                             "pan": None if src is None else 0.1, "tilt": 0.3, "f": 2000.0, "inliers": 100, "n_sources": 2, "score_m": 0.1,
                                                             "score_max_m": 0.1, "accepted": src is not None, "anchor_accepted": True, "anchor_reason": None,
                                                             "anchor_reproj_px": 0.5 if src == "flow" else None, "flow": {"share": 0.9} if src == "flow" else None,
                                                             "seconds": 0.1 if src == "keyframes" else 0.01, **kw}
    rows = [row(0, "keyframes", 0, 0, 0.010, None, anchor_reason="start"), row(1, "flow", 1, 0, 0.012, 0.004), row(2, "flow", 2, 0, 0.016, 0.008),
            row(3, "flow", 6, 0, 0.030, None), row(4, "keyframes", 0, 4, 0.020, 0.02, anchor_reason="check:anchor_points"), row(5, "flow", 1, 4, 0.021, float("inf")),
            row(6, None, None, None, None, None, anchor_reason="check:flow_share", accepted=False), row(7, "flow", 7, 4, 0.05, 0.03, anchor_reason="retry", accepted=False, anchor_accepted=False)]
    bins = seq.drift_by_frames_since_anchor(rows, bins=((1, 5), (6, 10)))
    assert bins[0]["frames_since_anchor"] == [1, 5] and bins[0]["error_m"] == {"n": 3, "median": 0.016, "p90": 0.02, "max": 0.021}
    assert bins[0]["error_growth_over_its_anchor_m"]["max"] == 0.006 and bins[0]["drift_m_measured_at_runtime"] == {"n": 2, "median": 0.006, "p90": 0.008, "max": 0.008}
    assert bins[0]["frames_without_a_measured_drift"] == 1 and bins[1]["error_m"]["n"] == 2 and bins[1]["error_growth_over_its_anchor_m"]["max"] == 0.03
    a = seq.summarise(rows)["anchored"]
    assert (a["anchors"], a["carried_by_flow"], a["lost"]) == (2, 5, 1) and a["anchor_tried_because"] == {"start": 1, "schedule": 0, "check": 2, "retry": 1, "gap": 0}
    assert a["check_failed_line"]["anchor_points"] == 1 and a["check_failed_line"]["flow_share"] == 1 and a["anchor_tried_but_no_keyframe_matched"] == 2
    assert a["anchors_accepted"] == 2 and a["carried_frames_accepted"] == 4 and a["carried_frames_of_an_unaccepted_anchor"] == 1
    assert a["carried_frames_accepted_although_their_anchor_was_not"] == 0 and a["frames_since_anchor_carried"]["max"] == 7.0
    assert a["drift_m_carried"]["n"] == 3 and a["drift_m_carried"]["max"] == 0.03                       # the missing and the unbounded drift are not averaged away as numbers
    assert a["seconds_per_frame_anchor"]["mean"] == 0.1 and a["seconds_per_frame_carried"]["mean"] == 0.01 and a["seconds_per_frame_mean"] == pytest.approx(0.0325)
    st = seq.broken_stretch(rows, 5, 7)
    assert (st["frames"], st["camera_from_flow"], st["lost"], st["camera_from_keyframes"], st["accepted"]) == (3, 2, 1, 0, 1) and st["first_frame_after"] is None
    assert seq.broken_stretch([{**r, "check": "flow_share"} for r in rows], 1, 2)["carried_past_a_failed_check"] == 2


def test_matcher_and_mode_settings_of_the_command_line():
    assert isinstance(seq.build_matcher("sift"), ptz.SiftMatcher) and seq.SIFT_FEATURES == 4000
    scaled = seq.build_matcher("sift", 1200, 0.5)
    assert isinstance(scaled, ptz.ScaledMatcher) and scaled.name == "sift@0.5" and isinstance(scaled.inner, ptz.SiftMatcher)
    world = seq.synthetic_world(3); im = seq.render(world, cam_at(5.0), None)
    assert len(seq.build_matcher("sift", 300).features(im)[0]) <= 310 < len(seq.build_matcher("sift").features(im)[0])   # the budget is the matcher's
    for kw, text in (({"sift_features": 4}, "under 8"), ({"feature_scale": 0.0}, "feature-scale"), ({"feature_scale": 2.0}, "feature-scale")):
        with pytest.raises(SystemExit, match=text):
            seq.build_matcher("sift", **kw)
    ptz.MATCHERS["oracle"] = Oracle
    try:
        assert isinstance(seq.build_matcher("oracle"), Oracle)                                          # another matcher is made as before ...
        with pytest.raises(SystemExit, match="budget of the sift matcher"):
            seq.build_matcher("oracle", 2000)                                                           # ... and has no SIFT budget
    finally:
        del ptz.MATCHERS["oracle"]
    A = lambda **kw: type("A", (), {"mode": "every_frame", "anchor_every": ptz.ANCHOR_EVERY, "flow_scale": 1.0, "step": 1, "sift_features": 4000, "feature_scale": 1.0, **kw})()
    assert seq.check_mode(A()) == {} and seq.mode_settings(A()) == {"mode": "every_frame", "sift_features": 4000, "feature_scale": 1.0}
    assert seq.check_mode(A(mode="anchored", anchor_every=30, flow_scale=0.5)) == {"mode": "anchored", "anchor_every": 30, "flow_scale": 0.5}
    st = seq.mode_settings(A(mode="anchored", anchor_every=30, flow_scale=0.5))
    assert st["mode"] == "anchored" and st["anchor_every"] == 30 and st["flow_scale"] == 0.5 and st["anchor_reproj_max_px"] == ptz.ANCHOR_REPROJ_MAX_PX and "rendered clips only" in st["note_anchored"]
    for bad, text in ((A(anchor_every=30), "settings of --mode anchored"), (A(flow_scale=0.5), "settings of --mode anchored"), (A(mode="anchored", anchor_every=0), "at least 1"),
                      (A(mode="anchored", flow_scale=1.5), "at most 1"), (A(mode="anchored", step=2), "CONSECUTIVE")):
        with pytest.raises(SystemExit, match=text):
            seq.check_mode(bad)


def test_tool_end_to_end_in_the_anchored_mode_and_the_default_is_still_every_frame(tmp_path):
    cams = write_game(tmp_path, y=(4.0, 6.0))                                                          # 2 m of pan in 8 frames; write_game's own 10 m is beyond any flow
    common = ["--frames-dir", tmp_path / "frames", "--game", "G32", "--fits", tmp_path / "fits.json", "--stills", tmp_path / "stills", "--dets", tmp_path / "dets.npz"]
    run_main([*common, "--out-dir", tmp_path / "a", "--summary", tmp_path / "a.json", "--mode", "anchored", "--anchor-every", 4])
    rows = json.loads((tmp_path / "a" / "ptz_sequence_rows.json").read_text())["rows"]; H = np.load(tmp_path / "a" / "H_court_to_px.npy")
    assert [r["camera_from"] for r in rows] == ["keyframes", "flow", "flow", "flow", "keyframes", "flow", "flow", "flow"] and [r["frame"] for r in rows] == list(range(100, 108))
    assert [r["anchor_frame"] for r in rows] == [100] * 4 + [104] * 4 and not np.isnan(H).any()
    for r, h, cam in zip(rows, H, cams):
        assert seq.floor_error_m((r["pan"], r["tilt"], r["f"]), cam, COURT) < 0.02 and r["accepted"]
        assert np.abs(court.apply_h(h, np.array([[0.0, 5.0], [3.0, 9.0]])) - ptz.project(C, *cam, np.array([[0.0, 5.0], [3.0, 9.0]]))).max() < 2.0
    s = json.loads((tmp_path / "a.json").read_text())
    assert s["settings"]["mode"] == "anchored" and s["settings"]["anchor_every"] == 4 and s["settings"]["flow_scale"] == 1.0 and s["settings"]["sift_features"] == 4000
    assert s["anchored"]["anchors"] == 2 and s["anchored"]["carried_by_flow"] == 6 and s["accepted"] == 8 and s["people_masked"] is True
    text = (tmp_path / "a.json").read_text()
    assert '"C"' not in text and "rows" not in text and str(tmp_path) not in text                       # aggregates only, as in the every-frame mode
    run_main([*common, "--out-dir", tmp_path / "e", "--summary", tmp_path / "e.json"])                  # no --mode: the every-frame mode, with the every-frame rows
    e = json.loads((tmp_path / "e.json").read_text()); erows = json.loads((tmp_path / "e" / "ptz_sequence_rows.json").read_text())["rows"]
    assert e["settings"]["mode"] == "every_frame" and "anchored" not in e and "anchor_every" not in e["settings"] and all("camera_from" not in r for r in erows)
    assert all(r["status"] == "keyframes" and r["keyframes_tried"] == 4 for r in erows)
    for args, text in ((["--anchor-every", 4], "settings of --mode anchored"), (["--mode", "anchored", "--step", 2], "CONSECUTIVE"),
                       (["--mode", "anchored", "--anchor-every", 0], "at least 1"), (["--sift-features", 2000, "--matcher", "nope"], "budget of the sift matcher")):
        with pytest.raises(SystemExit, match=text):
            run_main([*common, "--out-dir", tmp_path / "x", *args])
    assert not (tmp_path / "x").exists()
    run_main([*common, "--out-dir", tmp_path / "f", "--summary", tmp_path / "f.json", "--sift-features", 1500, "--feature-scale", 0.5])   # the named cost settings, every-frame mode
    f = json.loads((tmp_path / "f.json").read_text())
    assert f["settings"]["sift_features"] == 1500 and f["settings"]["feature_scale"] == 0.5 and f["frames"] == 8 and f["registered_from_keyframes"] == 8


def test_anchored_selftest_compares_the_two_modes_on_the_same_rendered_clip():
    r = seq.anchored_selftest(n_frames=48, seed=0, n_features=1500, anchor_every=8, broken=False)
    assert "no real clip has been registered in the anchored mode" in r["what"] and r["frames"] == 48 and r["anchor_every"] == 8 and "broken_flow" not in r
    assert 40.0 < r["pan_px_per_frame"]["median"] < 70.0                                               # a fast pan: the picture moves some 55 px per frame
    e, a = r["every_frame"], r["anchored"]
    assert e["frames_with_a_camera"] == a["frames_with_a_camera"] == 48 and e["error_m"]["max"] < 0.02 and a["error_m"]["max"] < 0.02
    assert a["anchors"] == 6 and a["carried_by_flow"] == 42 and a["anchor_tried_because"]["check"] == 0 and a["lost"] == 0
    assert a["anchor_frames_camera_differs_from_every_frame_m"]["max"] < 1e-3 and a["carried_error_above_anchor_error_plus_measured_drift_m"]["max"] < 0.002
    assert a["seconds_per_frame_carried"]["mean"] < e["seconds_per_frame"]["mean"] and r["speed_up"]["every_frame_seconds_over_anchored_seconds"] > 1.0   # the size is a measurement, not a test
    assert e["seconds_per_frame"]["total"] == pytest.approx(e["seconds_per_frame"]["mean"] * 48, rel=0.01)
    d = r["acceptance_differs"]
    assert d["accepted_by_anchored_not_by_every_frame"] == d["of_which_every_frame_had_one_source"] and a["accepted"] - e["accepted"] == d["accepted_by_anchored_not_by_every_frame"] - d["accepted_by_every_frame_not_by_anchored"]
    bins = r["drift_by_frames_since_anchor"]["bins"]
    assert [b["frames_since_anchor"] for b in bins] == [list(b) for b in seq.DRIFT_BINS] and sum(b["error_m"]["n"] for b in bins) == 46 and r["drift_by_frames_since_anchor"]["anchors"] == 2
    assert max(b["error_m"]["max"] for b in bins if b["error_m"]["n"]) < 0.02
    json.dumps(seq.json_safe(r), allow_nan=False)


def test_the_leave_own_click_out_route_runs_in_the_anchored_mode_too():
    """The first-real-run route with --mode anchored, on a rendered game: the clip's clicked frame is a CARRIED frame
    (anchors at 0 and 3 of 7 frames, the click at 4), and its error against the clip's own clicks is still centimetres."""
    g = seq.synthetic_game(0); c = g["world"]["court"]; m = ptz.make_matcher("sift", n_features=1500)
    frames_of, grab, fps_of = seq.synthetic_sources(g)
    own = sorted(g["stills"])[0]
    rec = seq.loo_clip("G32", own, g["stills"], c, m, frames_of, grab, fps_of, mode="anchored", anchor_every=3)
    assert [r["camera_from"] for r in rec["rows"]] == ["keyframes", "flow", "flow", "keyframes", "flow", "flow", "keyframes"] and own not in rec["keyframes"]
    t = rec["truth"]
    assert t["frame"] == 4 and t["status"] == "flow" and t["error_m_max"] < 0.05 and t["accepted"] is True
    s = seq.loo_clip_summary(rec)
    assert s["anchored"]["anchors"] == 3 and s["anchored"]["carried_by_flow"] == 4 and s["frames"] == 7
    rep = seq.loo_report([rec])["games"]["G32"]
    assert rep["anchored"]["anchors"] == 3 and rep["truth"]["truth_frames_with_an_error"] == 1 and "anchored" not in seq.loo_report([_rec("G32", "S0", [(0.1, 0.1)], {"error_m_median": None, "n_sources": 3, "score_m": 0.1, "score_max_m": 0.1, "accepted": True})])["games"]["G32"]


# ------------------------------------------------------------------ review of the anchored mode: tests that try to break it
def test_missing_frames_are_never_carried_over(rendered):
    """Two frames are missing from the clip (12 and 13). The flow could bridge them (the pictures still overlap), but
    frames_since_anchor counts steps: the frame after the hole is an anchor (reason "gap"), never a carried frame, and
    every carried frame is as many frames from its anchor as its row says."""
    idx = [i for i in range(22) if i not in (12, 13)]
    rows = seq.register(((i, rendered["pics"][i]) for i in idx), C, rendered["keys"], SHAPE, rendered["m"], COURT, mode="anchored", anchor_every=8)
    by = {r["frame"]: r for r in rows}
    assert by[14]["camera_from"] == "keyframes" and by[14]["anchor_reason"] == "gap" and by[14]["frames_since_anchor"] == 0 and by[14]["check"] is None
    assert [r["frame"] for r in rows if r["camera_from"] == "keyframes"] == [0, 8, 14] and by[11]["camera_from"] == "flow"
    for r in rows:
        assert r["frames_since_anchor"] == r["frame"] - r["anchor_frame"] and seq.floor_error_m((r["pan"], r["tilt"], r["f"]), rendered["cams"][r["frame"]], COURT) < 0.02
    assert seq.summarise(rows)["anchored"]["anchor_tried_because"] == {"start": 1, "schedule": 1, "check": 0, "retry": 0, "gap": 1}
    # nothing to anchor on after the hole (the picture is covered): the frame is lost, not carried over the hole
    pics = {i: (seq.cover(rendered["pics"][i], 0, 1.0) if i == 14 else rendered["pics"][i]) for i in idx}
    lost = {r["frame"]: r for r in seq.register(((i, pics[i]) for i in idx[:14]), C, rendered["keys"], SHAPE, rendered["m"], COURT, mode="anchored", anchor_every=8)}
    assert lost[14]["camera_from"] is None and lost[14]["status"] == "lost" and lost[14]["anchor_reason"] == "gap" and lost[14]["pan"] is None and lost[14]["accepted"] is False
    assert lost[15]["camera_from"] == "keyframes" and lost[15]["anchor_reason"] == "start"
    # the registrar itself, without the tool: a repeated or earlier frame number is a gap too, and anchor_every 1 is untouched by it
    reg = ptz.AnchoredRegistrar(C, rendered["keys"], rendered["m"], COURT, SHAPE, anchor_every=8)
    a, b, again = reg.step(rendered["pics"][0], None, 5), reg.step(rendered["pics"][1], None, 6), reg.step(rendered["pics"][1], None, 6)
    assert (a["anchor_reason"], b["anchor_reason"], again["anchor_reason"]) == ("start", None, "gap") and again["camera_from"] == "keyframes"


def _slide_in(img, k, tex, speed=20, share=0.88):
    """An occluder that slides in from the left by `speed` pixels per frame, its texture rigidly attached to its edge, until
    it covers `share` of the width: every frame-to-frame flow ON it is a clean translation, and it grows slowly enough
    for the followed points to be replaced by points on it."""
    h, w = img.shape; edge = min(int(share * w), k * speed)
    if edge <= 0:
        return img
    out = img.copy(); out[:, :edge] = tex[20:20 + h, 1500 - edge:1500]
    return out


def test_an_occluder_sliding_in_and_a_graphic_that_stands_still_never_pass_as_camera_motion(rendered):
    """Pictures built to fool the flow, not to break it. (1) An occluder slides in over 88% of the picture and stays: the
    flow on it is a clean translation. (2) A graphic that does not move covers 55% and 70% of every frame of a panning
    clip (the keyframe stills do not have it): its points say 'the camera stands still'; at 70% the flow believes them
    and only the look back at the anchor's own picture objects. In all three no carried camera is off by more than its
    anchor's error plus the drift its own row measured, nothing is carried past a failed check, what is accepted is
    right, and the attacks bite: the check forces anchors the schedule (frames 0 and 30) would not have made."""
    tex = seq._paint(np.random.default_rng(11), 1280 + 2000, 720 + 400, 900); n = len(rendered["pics"])
    clips = {"slides_in": [_slide_in(p, i - 3, tex, speed=45) for i, p in enumerate(rendered["pics"])],
             "stands_still_55": [np.hstack([tex[50:770, 100:100 + 704], p[:, 704:]]) for p in rendered["pics"]],
             "stands_still_70": [np.hstack([tex[50:770, 100:100 + 896], p[:, 896:]]) for p in rendered["pics"]]}
    for name, pics in clips.items():
        rows = seq._with_error(seq.register(enumerate(pics), C, rendered["keys"], SHAPE, rendered["m"], COURT, mode="anchored", anchor_every=30), rendered["cams"], COURT)
        at = {r["frame"]: r["error_m"] for r in rows if r["camera_from"] == "keyframes"}
        flow = [r for r in rows if r["camera_from"] == "flow"]; why = [r["anchor_reason"] for r in rows if (r["anchor_reason"] or "").startswith("check:")]
        assert len(why) >= 5, name
        assert all(r["check"] == "ok" for r in flow) and (len(flow) >= 3 or name == "stands_still_70"), name
        for r in flow:
            assert r["error_m"] <= at[r["anchor_frame"]] + (r["drift_m"] or 0.0) + 0.005, (name, r["frame"])
            assert r["drift_m"] is not None or not r["accepted"]
        assert all(r["pan"] is not None for r in rows) and max(r["error_m"] for r in rows) < 0.05, name   # every camera right, accepted or not (accept_m is 0.30)
        if name == "stands_still_70":
            assert "check:anchor_reprojection" in why                                                   # the flow looked healthy; the anchor's picture said no


def test_runs_with_other_named_settings_are_not_pooled_or_overwritten(tmp_path):
    """The private record of a --loo-clip run has one file name per clip whatever the mode. A record of the every-frame
    run at the first run's settings carries no named_settings key (the record is as it was); any other run says what it
    was made with; the report refuses to pool different ones; and a run does not overwrite another computation's record."""
    import argparse
    ns = lambda **kw: argparse.Namespace(**{"mode": "every_frame", "anchor_every": ptz.ANCHOR_EVERY, "flow_scale": 1.0, "sift_features": 4000, "feature_scale": 1.0, **kw})
    assert seq.named_settings(ns()) == {}
    assert seq.named_settings(ns(mode="anchored")) == {"mode": "anchored", "anchor_every": ptz.ANCHOR_EVERY, "flow_scale": 1.0}
    assert seq.named_settings(ns(sift_features=2000, feature_scale=0.5)) == {"sift_features": 2000, "feature_scale": 0.5}
    truth = {"error_m_median": None, "n_sources": 3, "score_m": 0.1, "score_max_m": 0.1, "accepted": True}
    old, other = _rec("G32", "S0", [(0.1, 0.1)], truth), {**_rec("G32", "S1", [(0.1, 0.1)], truth), "named_settings": {"sift_features": 2000}}
    assert "named_settings" not in seq.loo_report([old]) and seq.loo_report([other])["named_settings"] == {"sift_features": 2000}
    with pytest.raises(SystemExit, match="different named settings"):
        seq.loo_report([old, other])
    with pytest.raises(SystemExit, match="different named settings"):
        seq.loo_report([other, {**other, "still": "S2", "named_settings": {"sift_features": 1000}}])
    g = seq.synthetic_game(0, 5, 2); f = tmp_path / "k.json"; f.write_text(json.dumps({"G32": g["stills"]}))
    clips = tmp_path / "clips"; clips.mkdir(); out = tmp_path / "o"; out.mkdir()
    for r in g["stills"].values():
        (clips / r["clip"]).write_bytes(b"not a video")
    mine = out / "ptzloo_G32_Syn_0_rows.json"; mine.write_text(json.dumps({"rows": [], "marker": 1}))     # an every-frame record of the first run: no key
    base = ["--loo-clip", "Syn_0", "--game", "G32", "--keyframes", f, "--clips-dir", clips, "--out-dir", out]
    for more in (["--mode", "anchored"], ["--sift-features", 2000], ["--feature-scale", 0.5]):
        with pytest.raises(SystemExit, match="not overwritten"):
            run_main(base + more)
    assert json.loads(mine.read_text()) == {"rows": [], "marker": 1}
    with pytest.raises(SystemExit, match="gave no picture|not installed"):                              # the same settings go on to the clips (which are no videos here)
        run_main(base)
