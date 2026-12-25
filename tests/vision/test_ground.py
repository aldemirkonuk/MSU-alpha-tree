"""Ground points (msu_alpha.vision.ground) and the comparison tool (tools/vision/ground_point_test.py).
Synthetic data with known answers only; no private cache, track row or frame is read here."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from msu_alpha.vision import ground, kinematics as kin, params

_spec = importlib.util.spec_from_file_location("ground_point_test", Path(__file__).resolve().parents[2] / "tools" / "vision" / "ground_point_test.py")
gpt = importlib.util.module_from_spec(_spec); sys.modules["ground_point_test"] = gpt; _spec.loader.exec_module(gpt)

H0 = np.array([[40.0, 0, 640], [0, 40.0, 360], [0, 0, 1]])  # 40 px per metre, court origin at the image centre


def _pose(T, ankle_xy, hip_xy=None, conf=0.9):
    """Poses (T, 17, 2) with both ankles 10 px either side of ankle_xy and both hips 5 px either side of hip_xy."""
    kp = np.zeros((T, 17, 2)); c = np.full((T, 17), conf)
    a = np.broadcast_to(np.asarray(ankle_xy, float), (T, 2)); h = a - [0, 60] if hip_xy is None else np.broadcast_to(np.asarray(hip_xy, float), (T, 2))
    kp[:, params.L_AN], kp[:, params.R_AN] = a - [10, 0], a + [10, 0]
    kp[:, params.L_HIP], kp[:, params.R_HIP] = h - [5, 0], h + [5, 0]
    return kp, c


def _camera(f=1500.0, pos=(3.0, -20.0, 9.0), look=(0.0, 5.0, 0.0), size=(1280, 720)):
    """Court->image homography of a pinhole camera at pos looking at look (court z up), square pixels, centred."""
    pos, look = np.array(pos, float), np.array(look, float)
    z = look - pos; z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1.0]); x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z]); t = -R @ pos
    K = np.array([[f, 0, size[0] / 2], [0, f, size[1] / 2], [0, 0, 1.0]])
    return K @ np.column_stack([R[:, 0], R[:, 1], t])


# ---------- the three points

def test_box_bottom_is_the_bottom_centre():
    assert np.allclose(ground.box_bottom([[10, 20, 30, 100], [0, 0, 4, 8]]), [[20, 100], [2, 8]])


def test_joint_midpoint_needs_both_joints_confident_and_finite():
    kp, c = _pose(4, [100, 200]); c[1, params.L_AN] = 0.4; kp[2, params.R_AN] = np.nan; c[3, params.R_AN] = np.nan
    m = ground.joint_midpoint(kp, c, (params.L_AN, params.R_AN), 0.5)
    assert np.allclose(m[0], [100, 200]) and np.isnan(m[1:]).all()
    assert np.allclose(ground.joint_midpoint(kp, None, (params.L_AN, params.R_AN), 0.5)[[0, 1, 3]], [100, 200])  # without confidences: finite is enough
    assert np.allclose(ground.joint_midpoint(kp, c, (params.L_HIP, params.R_HIP), 0.5), [100, 140])


def test_ground_points_three_variants_and_flags():
    T = 6; boxes = np.tile([80.0, 0, 120, 220], (T, 1))  # box bottom (100, 220), height 220
    kp, c = _pose(T, [104, 198]); c[2:4, params.L_AN] = 0.1  # ankles 22 px above and 4 px right of the box bottom; lost on frames 2, 3
    g = ground.ground_points(boxes, kp, c, np.arange(T))
    assert np.allclose(g["box"][0], [100, 220]) and (g["box"][1] == params.GP_BOX).all()
    assert np.allclose(g["ankle"][0][[0, 1, 4, 5]], [104, 198]) and np.isnan(g["ankle"][0][2:4]).all()
    assert list(g["ankle"][1]) == [params.GP_ANKLE] * 2 + [ground.SRC_NONE] * 2 + [params.GP_ANKLE] * 2
    assert np.allclose(g["ankle_fallback"][0], [104, 198])  # the fallback frames land on the ankles: box bottom minus the track's offset
    assert list(g["ankle_fallback"][1]) == [params.GP_ANKLE] * 2 + [params.GP_BOX_OFFSET] * 2 + [params.GP_ANKLE] * 2
    fb, src = params.ground_point(boxes, kp, c, np.arange(T))
    assert np.array_equal(g["ankle_fallback"][0], fb) and np.array_equal(g["ankle_fallback"][1], src)  # one definition, the production one


def test_ground_points_offset_follows_the_zoom_and_no_pose_means_box():
    boxes = np.array([[80.0, 0, 120, 200], [60.0, 0, 140, 400]])  # the second box is twice as tall
    kp, c = _pose(2, [100, 180]); c[1, params.R_AN] = 0.0
    g = ground.ground_points(boxes, kp, c, np.arange(2))
    assert np.allclose(g["ankle_fallback"][0][1], [100, 400 - 40])  # 20 px of 200 is 40 px of 400
    g = ground.ground_points(boxes)
    assert np.array_equal(g["ankle_fallback"][0], g["box"][0]) and (g["ankle"][1] == ground.SRC_NONE).all() and (g["ankle_fallback"][1] == params.GP_BOX).all()


# ---------- image -> court

def test_to_court_inverts_the_homography_and_marks_what_it_cannot():
    px = np.array([[640.0, 360], [680, 400], [np.nan, 1], [600, 360]])
    Hs = np.stack([H0, H0, H0, np.full((3, 3), np.nan)])
    xy = ground.to_court(Hs, px)
    assert np.allclose(xy[:2], [[0, 0], [1, 1]]) and np.isnan(xy[2:]).all()
    assert np.allclose(ground.to_court(H0, px[:2]), [[0, 0], [1, 1]])  # one homography for all points
    assert np.isnan(ground.to_court(np.zeros((3, 3)), px[:1])).all()  # singular
    Hc = _camera(); court = np.array([[2.0, 3.0], [-4.0, 10.0]])
    p = np.column_stack([court, np.ones(2)]) @ Hc.T
    assert np.allclose(ground.to_court(Hc, p[:, :2] / p[:, 2:]), court)


def test_court_jacobian_matches_a_finite_difference():
    Hc = _camera(); px = np.array([[500.0, 420.0], [900.0, 300.0]])
    J = ground.court_jacobian(Hc, px); e = 1e-4
    for k in (0, 1):
        d = np.zeros(2); d[k] = e
        assert np.allclose((ground.to_court(Hc, px + d) - ground.to_court(Hc, px - d)) / (2 * e), J[:, :, k], rtol=1e-5, atol=1e-8)
    assert np.allclose(ground.court_jacobian(H0, px), np.eye(2) / 40)  # 40 px per metre
    assert np.allclose(J @ np.swapaxes(J, 1, 2), kin.ground_cov(np.linalg.inv(Hc), px))  # the smoother's noise is this Jacobian squared
    assert np.isnan(ground.court_jacobian(H0, np.array([[np.nan, 0.0]]))).all()


def test_court_ground_registration_bounds_and_sources():
    T = 5; frames = np.array([0, 1, 2, 3, 7]); boxes = np.tile([620.0, 300, 660, 440], (T, 1))  # box bottom (640, 440) -> court (0, 2)
    kp, c = _pose(T, [640, 420]); c[1, params.L_AN] = 0.0  # ankles 20 px up -> court (0, 1.5)
    Hs = np.tile(H0, (8, 1, 1)); reg = np.ones(8, bool); reg[2] = False
    g = ground.court_ground(frames, boxes, Hs, reg, kp, c)
    assert np.allclose(g["box"]["xy"][[0, 1, 3, 4]], [0, 2]) and np.isnan(g["box"]["xy"][2]).all()
    assert np.allclose(g["ankle"]["xy"][[0, 3, 4]], [0, 1.5]) and np.isnan(g["ankle"]["xy"][[1, 2]]).all()
    assert np.allclose(g["ankle_fallback"]["xy"][[0, 1, 3, 4]], [0, 1.5])
    assert list(g["ankle_fallback"]["src"]) == [params.GP_ANKLE, params.GP_BOX_OFFSET, ground.SRC_NONE, params.GP_ANKLE, params.GP_ANKLE]
    assert list(g["ankle"]["src"]) == [params.GP_ANKLE, ground.SRC_NONE, ground.SRC_NONE, params.GP_ANKLE, params.GP_ANKLE]
    g = ground.court_ground(frames, boxes, Hs, reg, kp, c, bounds=(-1, 1, 1.8, 3))  # the ankle point (y = 1.5) is out, the box point (y = 2) in
    assert np.isnan(g["ankle"]["xy"]).all() and (g["ankle"]["src"] == ground.SRC_NONE).all() and np.isfinite(g["box"]["xy"][[0, 1, 3, 4]]).all()
    g = ground.court_ground(np.array([0, 99]), boxes[:2], Hs, reg)  # a frame beyond the registration is not registered; no pose -> box
    assert np.allclose(g["ankle_fallback"]["xy"][0], [0, 2]) and np.isnan(g["box"]["xy"][1]).all()


def test_camera_centre_recovers_a_known_camera_either_sign():
    Hc = _camera(f=1500.0, pos=(3.0, -20.0, 9.0))
    for H in (Hc, -Hc, 7.0 * Hc):
        f, c = ground.camera_centre(H, (1280, 720))
        assert np.isclose(f, 1500.0, rtol=1e-6) and np.allclose(c, [3.0, -20.0, 9.0], atol=1e-6)
    f, c = ground.camera_centre(H0, (1280, 720))  # a pure scaling has no perspective to read a focal length from
    assert np.isnan(f) and np.isnan(c).all()


# ---------- standing stretches

def test_camera_residual_removes_a_pan_and_keeps_own_motion():
    T = 6; frames = np.array([0, 1, 2, 3, 5, 6])
    cams = np.tile([1.0, 0, 7.0, 0, 1.0, -2.0], (7, 1)); cams[0] = np.nan; cams[6] = np.nan  # every frame the picture shifts by (7, -2)
    pan = np.cumsum(np.tile([7.0, -2.0], (7, 1)), 0)[frames]
    still = ground.camera_residual(frames, np.array([300.0, 200.0]) + pan, cams)
    assert np.isnan(still[0]).all() and np.allclose(still[1:4], 0) and np.isnan(still[4]).all() and np.isnan(still[5]).all()  # gap, then a cut
    walk = ground.camera_residual(frames, np.array([300.0, 200.0]) + pan + np.outer(frames, [1.5, 0.5]), cams)
    assert np.allclose(walk[1:4], [1.5, 0.5])
    zoom = np.tile([1.1, 0, 0, 0, 1.1, 0.0], (3, 1))
    assert np.allclose(ground.camera_residual(np.arange(3), np.array([[100.0, 50], [110, 55], [121, 60.5]]), zoom)[1:], 0)
    assert np.isnan(ground.camera_residual(np.array([4]), np.zeros((1, 2)), cams)).all()


def test_court_steps_and_net_speed():
    frames = np.arange(40); xy = np.column_stack([frames * 0.1, np.zeros(40)])  # 0.1 m a frame = 3 m/s
    st = ground.court_steps(frames, xy)
    assert np.isnan(st[0]).all() and np.allclose(st[1:], [0.1, 0])
    sp = ground.net_speed(st, k=10, fps=30.0)
    assert np.isnan(sp[:5]).all() and np.isnan(sp[-5:]).all() and np.allclose(sp[5:-5], 3.0)  # the window of sample t is steps t-4 .. t+5
    jitter = xy.copy(); jitter[:, 0] = np.where(frames % 2, 0.3, 0.0)  # 9 m/s frame to frame, going nowhere
    assert np.allclose(ground.net_speed(ground.court_steps(frames, jitter), k=10)[6:-5], 0.0)
    gap = ground.court_steps(np.r_[np.arange(20), np.arange(25, 45)], xy)
    assert np.isnan(gap[20]).all() and np.isnan(ground.net_speed(gap, k=10)[15:25]).all() and np.isfinite(ground.net_speed(gap, k=10)[[14, 25]]).all()
    assert np.isnan(ground.net_speed(st[:8], k=10)).all()  # shorter than the window


def test_slow_runs_length_limit_and_nan():
    sp = np.r_[np.full(5, 0.1), 0.9, np.full(3, 0.1), np.nan, np.full(6, 0.2)]
    assert ground.slow_runs(sp, 0.25, 5) == [slice(0, 5), slice(10, 16)]
    assert ground.slow_runs(sp, 0.25, 3) == [slice(0, 5), slice(6, 9), slice(10, 16)]
    assert ground.slow_runs(sp, 0.15, 3) == [slice(0, 5), slice(6, 9)] and ground.slow_runs(np.full(4, np.nan), 1.0, 1) == []


def test_hip_steps_are_metres_with_the_camera_removed():
    T = 5; frames = np.arange(T); cams = np.tile([1.0, 0, 4.0, 0, 1.0, 0.0], (T, 1))  # pan of 4 px a frame
    hip = np.array([300.0, 200.0]) + np.outer(frames, [4.0 + 2.0, 0.0])  # the player adds 2 px a frame
    kp, c = _pose(T, [300, 260], hip)
    J = np.tile(np.eye(2) / 40, (T, 1, 1))
    st = ground.hip_steps_m(frames, kp, c, cams, J)
    assert np.isnan(st[0]).all() and np.allclose(st[1:], [0.05, 0.0])
    c[2, params.L_HIP] = 0.1  # an unsure hip breaks the two steps that touch it
    st = ground.hip_steps_m(frames, kp, c, cams, J)
    assert np.isnan(st[2:4]).all() and np.allclose(st[[1, 4]], [0.05, 0.0])


# ---------- noise and smoothing

def test_detrended_keeps_the_jitter_and_drops_the_drift():
    T = 60; t = np.arange(T); zig = np.where(t % 2, 0.05, -0.05)
    xy = np.column_stack([0.02 * t + zig, np.full(T, 3.0)])  # a slow drift plus 5 cm of zigzag
    r = ground.detrended(xy, k=11)
    assert np.isnan(r[:5]).all() and np.isnan(r[-5:]).all()
    assert np.allclose(np.abs(r[5:-5, 0]), 0.05 * (1 + 1 / 11), atol=1e-9) and np.allclose(r[5:-5, 1], 0)  # an odd window keeps 1/11 of the zigzag in its mean
    xy[20] = np.nan; r = ground.detrended(xy, k=11)
    assert np.isnan(r[20]).all() and np.isfinite(r[19]).all()  # a missing sample is skipped, its neighbours are kept
    xy[4:9] = np.nan; xy[10:30] = np.nan  # sample 9 is alone in its window
    assert np.isnan(ground.detrended(xy, k=11)[9]).all() and np.isnan(ground.detrended(xy[:8], k=11)).all()  # under half a window; too short


def test_shared_pieces_cut_where_any_series_breaks():
    frames = np.r_[np.arange(10), np.arange(12, 30)]; T = len(frames)
    a = np.column_stack([np.arange(T) * 0.1, np.zeros(T)]); b = a + [0, 0.5]
    assert ground.shared_pieces(frames, [a, b]) == [slice(0, 10), slice(10, 28)]  # the frame gap
    b2 = b.copy(); b2[20:] += [3.0, 0]  # a jump in the second series only
    assert ground.shared_pieces(frames, [a, b2]) == [slice(0, 10), slice(10, 20), slice(20, 28)]
    a2 = a.copy(); a2[4] = np.nan
    assert ground.shared_pieces(frames, [a2, b], min_len=5) == [slice(5, 10), slice(10, 28)]  # 4 samples before the hole are too few
    assert ground.shared_pieces(frames, [a]) == kin.split_segments(frames, a) and ground.shared_pieces(np.zeros(0, int), [np.zeros((0, 2))]) == []


def test_smooth_on_pieces_known_speed_missing_samples_and_outside():
    T = 90; t = np.arange(T) / 30.0
    xy = np.column_stack([2.0 * t, np.full(T, 1.0)])  # 2 m/s along x, no noise
    R = np.tile(1e-4 * np.eye(2), (T, 1, 1)); pieces = [slice(0, 60)]
    for model, q in (("cv", 0.1), ("ca", 1.0)):
        s = ground.smooth_on_pieces(xy, R, pieces, model, q)
        assert np.allclose(s["speed_mps"][5:55], 2.0, atol=0.02) and np.isnan(s["speed_mps"][60:]).all()
        assert np.nanmax(s["accel_vec_mps2"][5:55]) < 0.2 and (s["accel_mps2"][5:55] <= s["accel_vec_mps2"][5:55] + 1e-9).all()
        holes = xy.copy(); holes[20:30] = np.nan  # the ankle point between its confident frames: carried by the model
        h = ground.smooth_on_pieces(holes, R, pieces, model, q)
        assert np.allclose(h["speed_mps"][5:55], 2.0, atol=0.05)
    empty = ground.smooth_on_pieces(np.full((T, 2), np.nan), R, pieces, "cv", 0.1)
    assert np.isnan(empty["speed_mps"]).all()
    still = np.tile([4.0, 4.0], (T, 1)) + np.random.default_rng(0).normal(0, 0.05, (T, 2))
    lo, hi = (ground.smooth_on_pieces(still, np.tile(0.05**2 * np.eye(2), (T, 1, 1)), [slice(0, T)], "cv", q)["speed_mps"] for q in (0.01, 10.0))
    assert np.nanpercentile(lo, 95) < np.nanpercentile(hi, 95)  # a stiffer model reads less speed in pure noise


# ---------- intervals

def test_pooled_percentile_and_bootstrap_over_segments():
    g = [np.array([1.0, 2.0, np.nan]), np.array([3.0, 4.0, 5.0]), np.array([np.nan])]
    assert ground.pooled_percentile(g, 50) == 3.0 and np.isnan(ground.pooled_percentile([], 95)) and np.isnan(ground.pooled_percentile(g[2:], 95))
    b = ground.bootstrap_segments(g, 50, 200, 0)
    assert b["n_segments"] == 2 and b["n_frames"] == 5 and b["value"] == 3.0 and b["ci95"][0] <= 3.0 <= b["ci95"][1]
    same = [np.full(20, 0.4)] * 12
    b = ground.bootstrap_segments(same, 95, 200, 0)
    assert b["value"] == pytest.approx(0.4) and b["ci95"] == pytest.approx([0.4, 0.4])  # no spread between segments, no width
    rng = np.random.default_rng(1); box = [np.abs(rng.normal(0, 1.0, 50)) for _ in range(30)]; ank = [x * 0.5 for x in box]  # half the noise, paired
    b = ground.bootstrap_segments(ank, 95, 300, 0, other=box)
    assert b["difference"] == pytest.approx(-0.5 * b["other_value"]) and b["difference_ci95"][1] < 0 and b["share_of_resamples_below_zero"] == 1.0
    b = ground.bootstrap_segments(box, 95, 300, 0, other=box)
    assert b["difference"] == 0 and b["difference_ci95"] == [0.0, 0.0]
    b = ground.bootstrap_segments([np.array([1.0]), np.array([np.nan])], 95, 50, 0, other=[np.array([2.0]), np.array([2.0])])
    assert b["n_segments"] == 1 and np.isnan(b["ci95"]).all() and b["difference"] == -1.0  # one segment: a value, no interval


# ---------- the tool, on a synthetic clip

def _clip(n_tracks=8, T=150, seed=0, box_sd=3.0, ankle_sd=1.0, pan_px=0.0):
    """Players standing on the floor; box-bottom noise 3 px, ankle noise 1 px, ankles 12 px above the box bottom
    and lost on every tenth frame; one track walks at 2 m/s. Frame 40 is not registered. The camera is fixed, or
    with pan_px the whole image slides that many pixels to the right every frame (homographies and affines agree)."""
    rng = np.random.default_rng(seed); Hc = _camera(); fr, tr, kps, cfs, bxs = [], [], [], [], []
    slide = np.column_stack([pan_px * np.arange(T), np.zeros(T)])
    for i in range(n_tracks):
        court = np.tile([-5.0 + 1.4 * i, 4.0 + 0.8 * i], (T, 1))
        if i == 0:
            court = court + np.outer(np.arange(T) / 30.0, [2.0, 0.0])
        p = np.column_stack([court, np.ones(T)]) @ Hc.T; foot = p[:, :2] / p[:, 2:] + slide
        box_foot = foot + rng.normal(0, box_sd, (T, 2)); ankle = foot - [0, 12.0] + rng.normal(0, ankle_sd, (T, 2))
        kp, c = _pose(T, ankle, foot - [0, 70.0] + rng.normal(0, 0.5, (T, 2))); c[::10, params.L_AN] = 0.2
        fr.append(np.arange(T)); tr.append(np.full(T, i + 1)); kps.append(kp); cfs.append(c)
        bxs.append(np.column_stack([box_foot[:, 0] - 20, box_foot[:, 1] - 140, box_foot[:, 0] + 20, box_foot[:, 1]]))
    reg = np.ones(T, bool); reg[40] = False
    cams = np.tile([1.0, 0, pan_px, 0, 1.0, 0], (T, 1)); cams[0] = np.nan
    Hs = np.tile(Hc, (T, 1, 1)); Hs[:, 0] += slide[:, 0, None] * Hs[:, 2]  # the homography of a frame slid by its pan
    return {"frame": np.concatenate(fr), "track": np.concatenate(tr), "kp": np.concatenate(kps), "conf": np.concatenate(cfs), "box": np.concatenate(bxs),
            "Hs": Hs, "registered": reg, "cams": cams, "frames_in_clip": T}


SETTINGS = [{"name": "cv_rts_q0.1_sigma2", "model": "cv", "q": 0.1, "sigma_px": 2.0, "chosen_in": ["fold1_upper"]},
            {"name": "ca_rts_q1_sigma2", "model": "ca", "q": 1.0, "sigma_px": 2.0, "chosen_in": ["fold1_lower"]}]
BOUNDS = (-9.12, 9.12, -3.1, 28.55)


@pytest.fixture(scope="module")
def clip_run():
    d = _clip(); tracks = gpt.build_tracks(d, BOUNDS, SETTINGS)
    need = [np.isfinite(t["sel"]["hip"]) for t in tracks]
    gpt.smooth_all(tracks, SETTINGS, need)
    return d, tracks


def test_sim_settings_reads_every_condition_and_merges_equal_ones(tmp_path):
    fold = lambda s, q: {"sigma_px_fitted_on_tuning_blocks": s, "settings": {"upper": {"cv_rts": {"q": q}, "ca_rts": {"q": 0.3}}, "lower": {"cv_rts": {"q": q}, "ca_rts": {"q": 10.0}}}}
    p = tmp_path / "sim.json"; p.write_text(json.dumps({"folds": [fold(1.7, 0.1), fold(2.8, 0.03)]}))
    s = gpt.sim_settings(p)
    assert len(s) == 6 and {c["model"] for c in s} == {"cv", "ca"}  # 8 choices, the two equal cv choices of each fold merged
    cv = [c for c in s if c["model"] == "cv" and c["sigma_px"] == 1.7]
    assert len(cv) == 1 and cv[0]["q"] == 0.1 and cv[0]["chosen_in"] == ["fold1_upper", "fold1_lower"]
    real = gpt.sim_settings(gpt.REPO / "results" / "vision" / "kinematics_sim.json")  # the committed simulation result is readable
    assert 2 <= len(real) <= 8 and all(c["q"] > 0 and c["sigma_px"] > 0 for c in real)


def test_load_clip_refuses_everything_but_training_clips():
    for clip in ("G25", "G29", "G37", "gold"):
        with pytest.raises(SystemExit):
            gpt.load_clip(clip)


def test_moving_average_speed_reads_a_steady_walk():
    frames = np.arange(60); xy = np.column_stack([frames / 30.0 * 1.5, np.zeros(60)])
    sp = gpt.moving_average_speed(frames, xy)
    assert np.allclose(sp[12:-12], 1.5) and np.isnan(sp[:7]).all()


def test_synthetic_clip_segments_pick_the_standing_tracks_only(clip_run):
    d, tracks = clip_run
    assert len(tracks) == 8 and all(len(t["frames"]) == 150 for t in tracks)
    for signal, limit in (("hip", 0.25), ("box", 1.2), ("ankle_fallback", 1.2)):  # 3 px of box noise is not "slow" at 0.25 m/s in this far view
        segs = gpt.segments_of(tracks, signal, limit, 45)
        assert segs and 0 not in {i for i, _ in segs}  # the walking track is never "standing"
        assert all(40 not in tracks[i]["frames"][j] for i, j in segs)  # nor is the unregistered frame
    assert {i for i, _ in gpt.segments_of(tracks, "hip", 0.25, 45)} == set(range(1, 8))
    assert 0 in {i for i, _ in gpt.segments_of(tracks, "hip", 3.0, 45)}  # 2 m/s is under a 3 m/s limit


@pytest.mark.filterwarnings("ignore")  # every synthetic box is 140 px tall, so the box-height correlation and four of its fifths are empty
def test_synthetic_clip_finds_the_steadier_point_and_the_offset(clip_run):
    d, tracks = clip_run
    segs = gpt.segments_of(tracks, "hip", 0.25, 45)
    j = gpt.compare(tracks, segs, "jitter_m", True, 50.0, 200)
    assert j["ankle"]["value"] < 0.5 * j["box"]["value"] and j["ankle"]["minus_box"]["ci95"][1] < 0  # 1 px against 3 px
    assert j["ankle"]["minus_box"]["segments_lower"] == j["ankle"]["n_segments"] and j["ankle"]["minus_box"]["sign_test_p"] < 0.05
    assert j["box"]["n_frames"] == j["ankle"]["n_frames"] == j["ankle_fallback"]["n_frames"]  # the same frames for all three
    allf = gpt.compare(tracks, segs, "jitter_m", False, 50.0, 200)
    assert set(allf) == {"box", "ankle_fallback"} and allf["box"]["n_frames"] > j["box"]["n_frames"]
    sp = gpt.compare(tracks, segs, "cv_rts_q0.1_sigma2|speed_mps", True, 95.0, 200)
    assert sp["ankle"]["value"] < sp["box"]["value"] and sp["ankle_fallback"]["value"] < sp["box"]["value"]
    cov = gpt.coverage(tracks, d)
    assert cov["ankle_share_of_registered_track_frames"] == pytest.approx(135 / 149, abs=0.001) and cov["line_3_met"] and cov["registered_track_frames"] == 8 * 149
    off = gpt.offset(tracks, d)
    assert off["in_pixels"]["box_bottom_below_ankles_px_median"] == pytest.approx(12.0, abs=0.5)
    assert off["away_from_camera_m"]["share_positive"] > 0.95 and off["camera_position_used"]["height_m_p25_p50_p75"][1] == pytest.approx(9.0, abs=0.01)
    fifths = [b["median"] for b in off["depends_on"]["metres_per_pixel_down"]["apart_m_median_by_fifths"]]
    assert fifths[-1] > fifths[0] + 0.05 and off["depends_on"]["metres_per_pixel_down"]["spearman"]["rho"] > 0  # a fixed pixel offset is more metres where a pixel is more floor
    assert off["apart_m"]["p25_p75"][0] <= off["apart_m"]["median"] <= off["apart_m"]["p25_p75"][1] and off["frames_with_both"] == 8 * 135


def test_synthetic_clip_standing_and_verdict_shapes(clip_run):
    d, tracks = clip_run
    st = gpt.standing(tracks, SETTINGS, 100)
    assert set(st) == set(gpt.RULES)
    R = st["hip_camera_compensated_0.25"]
    assert R["segments"] >= 7 and R["tracks"] == 7 and not R["at_least_30_segments"] and R["standing"]
    m = R["same_frames_all_three"]["rts"]["cv_rts_q0.1_sigma2"]
    assert set(m["under_line_2_targets"]) == set(ground.VARIANTS) and m["speed_p95_mps"]["box"]["ci95"][0] <= m["speed_p95_mps"]["box"]["value"] <= m["speed_p95_mps"]["box"]["ci95"][1]
    v = gpt.verdict(st, SETTINGS)
    row = next(r for r in v["ankle_against_box|speed_p95_mps"] if r["rule"] == "hip_camera_compensated_0.25")
    assert row["settings"] == 2 and row["lower_ci_excludes_zero"] == 2 and row["ratio_to_box_min_median_max"][2] < 1.0
    text = json.dumps(st) + json.dumps(v)
    assert "/Users" not in text and "frames\": [" not in text  # aggregates only


def test_committed_result_is_aggregate_only_and_complete():
    p = gpt.REPO / "results" / "vision" / "ground_point_G30.json"
    if not p.exists():
        pytest.skip("result not written yet")
    r = json.loads(p.read_text()); text = p.read_text()
    assert r["clip"] == "G30" and r["tier"] == "computable" and "/Users" not in text and "MSU-Alpha-3-private" not in text
    assert {"coverage", "ankle_against_box_offset", "standing", "verdict_counts", "not_done", "confirmation_on_G31"} <= set(r)
    assert set(r["standing"]) == set(gpt.RULES) and len(text) < 400_000
    assert sum(R["rule_set"] == gpt.FIRST for R in r["standing"].values()) >= 2  # at least two selection rules set before any result


# ---------- review: attempts to break it

def test_to_court_and_jacobian_do_not_depend_on_the_scale_of_the_homography():
    """A homography is defined up to scale; an absolute determinant threshold once called a small-scale one singular."""
    Hc = _camera(); px = np.array([[500.0, 420.0], [900.0, 300.0]])
    want, J = ground.to_court(Hc, px), ground.court_jacobian(Hc, px)
    for k in (1e-8, -1.0, 1e8):  # at 1e-8 this camera has a determinant of 2e-17
        assert np.allclose(ground.to_court(k * Hc, px), want) and np.allclose(ground.court_jacobian(k * Hc, px), J)
    assert np.isnan(ground.to_court(1e6 * np.array([[1.0, 2, 3], [2, 4, 6], [0, 0, 1]]), px)).all()  # rank 2 at any scale
    horizon = np.linalg.inv(Hc).T @ [0, 0, 1.0]  # the image line that maps to infinity: a point on it has no floor position
    on_it = np.array([[0.0, -horizon[2] / horizon[1]]])
    assert np.isnan(ground.to_court(Hc, on_it)).all() and np.isnan(ground.court_jacobian(Hc, on_it)).all()


def test_same_frames_are_the_same_for_every_series_not_only_the_jitter(clip_run):
    """The ankle point drops out on every tenth frame, so its steps and its moving average have holes the box
    point does not have; "the same frames" must then shrink for all three, or the box point is read on more frames."""
    d, tracks = clip_run
    segs = gpt.segments_of(tracks, "hip", 0.25, 45)
    for key, q in (("step_m", 50.0), ("moving_average_speed_mps", 95.0), ("jitter_m", 95.0), ("cv_rts_q0.1_sigma2|speed_mps", 95.0)):
        c = gpt.compare(tracks, segs, key, True, q, 50)
        assert c["box"]["n_frames"] == c["ankle"]["n_frames"] == c["ankle_fallback"]["n_frames"] > 0, key
        assert c["box"]["n_segments"] == c["ankle"]["n_segments"] == c["ankle_fallback"]["n_segments"], key
        assert c["ankle"]["minus_box"]["difference"] == pytest.approx(c["ankle"]["value"] - c["box"]["value"], abs=0.002), key
    i, j = segs[0]; t = tracks[i]
    holes = np.isfinite(t["series"]["box"]["step_m"][j]) & ~np.isfinite(t["series"]["ankle"]["step_m"][j])
    assert holes.sum() > 5  # the case is really exercised: frames the box point has and the ankle point lacks


def test_reading_names_a_point_only_when_the_intervals_say_so():
    """1 px against 3 px of noise must read "ankle"; the same noise in both must not produce a winner, whichever
    way the draw falls; and with the roles swapped the reading must say "box" (no built-in preference)."""
    def run(**kw):
        d = _clip(**kw); tracks = gpt.build_tracks(d, BOUNDS, SETTINGS)
        gpt.smooth_all(tracks, SETTINGS, [np.isfinite(t["sel"]["hip"]) for t in tracks])
        st = gpt.standing(tracks, SETTINGS, 200)
        return gpt.reading(st, gpt.verdict(st, SETTINGS))
    r = run()
    assert r["which_is_steadier"] == "ankle" and r["segments"] >= 7 and r["rts_speed_p95_mps"]["settings_where_the_difference_excludes_zero"] == 2
    assert r["typical_jitter_m_p50"]["ankle"] < 0.5 * r["typical_jitter_m_p50"]["box"] and "computable" in r["how_to_read"]
    assert run(box_sd=1.0, ankle_sd=3.0)["which_is_steadier"] == "box"
    for seed in (1, 2, 3):
        e = run(seed=seed, box_sd=2.0, ankle_sd=2.0)
        assert e["which_is_steadier"] == "the data cannot tell", seed
        assert 0.8 < e["typical_jitter_m_p50"]["ankle"] / e["typical_jitter_m_p50"]["box"] < 1.25
    assert gpt.reading({}, {})["which_is_steadier"] == "the data cannot tell"  # no segments, no claim
    assert gpt.reading({gpt.PRIMARY_RULE: {"segments": 1}}, {})["which_is_steadier"] == "the data cannot tell"


def test_a_rule_picked_by_one_point_flatters_that_point_and_the_hip_rule_does_not():
    """The circularity the record warns about, made visible: with the SAME noise in box and ankle, choosing the
    stretches where the box point moved least makes the box point look steadier there, and the hip rule does not."""
    ratios = {"hip": [], "box": []}
    for seed in range(4):
        d = _clip(seed=seed, box_sd=2.0, ankle_sd=2.0, T=240); tracks = gpt.build_tracks(d, BOUNDS, SETTINGS)[1:]  # the standing ones
        lim = {"hip": 0.25, "box": float(np.nanpercentile(np.concatenate([t["sel"]["box"] for t in tracks]), 40))}  # the calmest 40% by the box point
        for signal in ratios:
            segs = gpt.segments_of(tracks, signal, lim[signal], 5)
            assert len(segs) >= 5, (signal, seed)
            net = {v: np.concatenate([tracks[i]["sel"][v][j] for i, j in segs]) for v in ("ankle_fallback", "box")}
            ratios[signal].append(np.nanmean(net["ankle_fallback"]) / np.nanmean(net["box"]))  # 1 s net speed, ankle point over box point
    assert min(ratios["box"]) > 1.2  # the point that did the picking looks steadier, every time
    assert 0.8 < np.mean(ratios["hip"]) < 1.25  # the rule that uses neither point shows no such thing


def test_standing_players_are_still_found_while_the_camera_pans():
    """A 6 px per frame pan moves every player 180 px a second in the image; with the camera affine removed the
    seven standing players are still standing and the walker is not. Without the affine nobody would be."""
    d = _clip(pan_px=6.0, T=120); tracks = gpt.build_tracks(d, BOUNDS, SETTINGS)
    assert {i for i, _ in gpt.segments_of(tracks, "hip", 0.25, 45)} == set(range(1, 8))
    assert {i for i, _ in gpt.segments_of(tracks, "box", 1.2, 45)} == set(range(1, 8))  # the court position does not pan either
    still = d | {"cams": np.tile([1.0, 0, 0, 0, 1.0, 0], (120, 1))}
    assert not gpt.segments_of(gpt.build_tracks(still, BOUNDS, SETTINGS), "hip", 0.25, 45)


# ---------- confirmation on a second clip: the headlines read by fixed rules

def _result(clip="G30", met=True, ci50=(-0.01, 0.003), box95=0.30, ank95=0.10, ank_sp=(0.35, 0.42), box_sp=(0.50, 0.82), median=0.76, ci=(0.72, 0.79), away=0.99, segments=16, standing=True):
    """A result file of the tool with only the fields the headlines read."""
    reading = {"which_is_steadier": "the data cannot tell"}
    if standing:
        reading |= {"primary_rule": gpt.PRIMARY_RULE, "segments": segments, "tracks": 2, "settings": 7,
                    "typical_jitter_m_p50": {"box": 0.044, "ankle": 0.041, "ankle_minus_box_ci95": list(ci50)},
                    "tail_jitter_m_p95": {"box": box95, "box_ci95": [0.09, 0.5], "ankle": ank95, "ankle_ci95": [0.09, 0.11], "ankle_minus_box_ci95": [-0.4, 0.005]},
                    "rts_speed_p95_mps": {"ankle_min_max": list(ank_sp), "box_min_max": list(box_sp), "settings_where_the_difference_excludes_zero": 0}}
    return {"clip": clip, "reading": reading,
            "coverage": {"line_3_met": met, "ankle_share_of_registered_track_frames": 0.87 if met else 0.6, "ankle_share_of_registered_track_frames_on_floor": 0.86 if met else 0.6,
                         "ankle_share_on_floor_ci95_over_tracks": [0.83, 0.89], "registered_track_frames": 1000, "tracks": 20},
            "ankle_against_box_offset": {"apart_m": {"median": median, "median_ci95_over_tracks": list(ci), "p25_p75": [0.6, 0.9]}, "away_from_camera_m": {"share_positive": away},
                                         "in_pixels": {"as_share_of_box_height_median": 0.137}, "floor_metres_per_pixel_down_at_the_feet": {"median": 0.037}, "frames_with_both": 900, "tracks": 15}}


def test_headlines_follow_the_fixed_rules():
    h = gpt.headlines(_result())
    assert [all(v["parts"].values()) for v in h.values()] == [True] * 4 and len(h) == 4
    assert h["typical_jitter_same_and_box_bottom_has_the_large_episodes"]["numbers"]["jitter_m_p95"]["box_over_ankle"] == 3.0
    j = "typical_jitter_same_and_box_bottom_has_the_large_episodes"
    assert gpt.headlines(_result(box95=0.19))[j]["parts"] == {"typical_jitter_same": True, "box_bottom_has_the_large_episodes": False}  # 1.9 times: under the fixed 2
    assert gpt.headlines(_result(box95=0.20))[j]["parts"]["box_bottom_has_the_large_episodes"]  # exactly 2 times counts
    assert gpt.headlines(_result(ci50=(-0.03, -0.002)))[j]["parts"]["typical_jitter_same"] is False  # the paired interval excludes zero
    assert gpt.headlines(_result(ank_sp=(0.35, 0.51)))["smoothed_standing_speed_lower_with_the_ankle_point"]["parts"] == {"ankle_below_box_at_every_setting": False}
    assert gpt.headlines(_result(away=0.89))["systematic_offset_between_ankle_point_and_box_bottom"]["parts"] == {"ankle_point_farther_from_the_camera": False}
    none = gpt.headlines(_result(standing=False))  # fewer than 2 standing segments: the reading has no numbers
    assert none[j]["parts"] == {"typical_jitter_same": None, "box_bottom_has_the_large_episodes": None} and none[j]["numbers"]["segments"] == 0
    assert none["ankle_coverage_above_70_percent"]["parts"] == {"line_3_met": True}


def test_confirmation_says_confirms_in_part_or_not_and_lists_what_disagrees():
    ref = _result("G30"); H = lambda **kw: gpt.confirmation(ref, _result("G31", **kw))
    c = H(); v = {k: x["verdict"] for k, x in c["headlines"].items()}
    assert set(v.values()) == {"confirms"} and c["disagreements"] == [] and c["reference_clip"] == "G30" and c["clip"] == "G31"
    assert set(c["headlines"]["ankle_coverage_above_70_percent"]) == {"verdict", "G30", "G31"}  # both clips' numbers are kept side by side
    assert len(c["cautions"]) == 2 and c["cautions"][0].startswith("G30: 16 standing segments")  # both under the tool's own mark of 30
    assert gpt.confirmation(_result("G30", segments=30), _result("G31", segments=40))["cautions"] == []
    c = H(met=False); assert c["headlines"]["ankle_coverage_above_70_percent"]["verdict"] == "does not confirm" and c["disagreements"] == ["ankle_coverage_above_70_percent: line_3_met"]
    j, o, sp = "typical_jitter_same_and_box_bottom_has_the_large_episodes", "systematic_offset_between_ankle_point_and_box_bottom", "smoothed_standing_speed_lower_with_the_ankle_point"
    c = H(box95=0.12); assert c["headlines"][j]["verdict"] == "confirms in part" and c["disagreements"] == [f"{j}: box_bottom_has_the_large_episodes"]
    assert H(box95=0.12, ci50=(0.001, 0.02))["headlines"][j]["verdict"] == "does not confirm"
    assert H(ank_sp=(0.5, 0.7))["headlines"][sp]["verdict"] == "does not confirm"
    # the offset: same direction but another size is "in part"; the size agrees when the two intervals of the median overlap
    c = H(median=0.60, ci=(0.55, 0.65)); assert c["headlines"][o]["verdict"] == "confirms in part" and c["headlines"][o]["G31"]["parts"] == {"ankle_point_farther_from_the_camera": True, "size_agrees_with_the_reference": False}
    assert H(median=0.70, ci=(0.66, 0.72))["headlines"][o]["verdict"] == "confirms"  # touches the reference interval 0.72-0.79
    assert H(median=0.60, ci=(0.55, 0.65), away=0.5)["headlines"][o]["verdict"] == "does not confirm"
    c = H(standing=False); assert c["headlines"][j]["verdict"] == c["headlines"][sp]["verdict"] == "cannot be read on this clip" and c["headlines"][o]["verdict"] == "confirms"
    # a rule that does not give the headline on the reference clip cannot confirm it on another
    c = gpt.confirmation(_result("G30", met=False), _result("G31")); assert c["headlines"]["ankle_coverage_above_70_percent"]["verdict"].startswith("cannot be read: the rule does not give")
    assert gpt.verdict_of({"a": True, "b": True}, {"a": True, "b": False}) == "confirms in part" and gpt.verdict_of({"a": True}, {"a": None}) == "cannot be read on this clip"


def test_committed_confirmation_uses_the_settings_of_the_fitting_clip():
    a, b = (gpt.REPO / "results" / "vision" / f"ground_point_{c}.json" for c in ("G30", "G31"))
    if not (a.exists() and b.exists()):
        pytest.skip("results not written yet")
    text = b.read_text(); r30, r31 = json.loads(a.read_text()), json.loads(text)
    assert r31["clip"] == "G31" and "/Users" not in text and "MSU-Alpha-3-private" not in text and len(text) < 400_000
    assert set(r31) == set(r30) | {"confirmation"}  # the same structure plus the reading
    for k in ("gates", "standing_definition", "smoother_settings", "tier", "inputs"):
        assert json.dumps(r31[k]).replace("G31", "G30") == json.dumps(r30[k]), k  # nothing was changed for the second clip
    assert set(r31["standing"]) == set(r30["standing"]) == set(gpt.RULES)
    for rule in gpt.RULES:
        assert all(r31["standing"][rule][k] == r30["standing"][rule][k] for k in ("picked_by", "net_speed_limit_mps", "min_segment_frames", "rule_set"))
    assert r31["coverage"]["ankle_min_conf"] == r30["coverage"]["ankle_min_conf"] and r31["coverage"]["line_3_gate"] == 0.7
    c = r31["confirmation"]
    assert c == gpt.confirmation(r30, {k: v for k, v in r31.items() if k != "confirmation"})  # the block is what the code gives on the two committed files
    assert all(set(gpt.headlines(r30)[k]["parts"].values()) == {True} for k in gpt.headlines(r30))  # the rules give every headline on the fitting clip
    assert "not in the cache" not in text and "G31 confirmation are not done" not in text  # texts written for the fitting clip are not repeated here


def _with_rules(res, rules):
    """Add standing and verdict_counts blocks for later rules to a _result file. rules = {rule: (segments, ci50, box95, ank95, ankle speed range, box speed range)}."""
    res["standing"], rows = {}, []
    for rule, (n, ci50, box95, ank95, a_sp, b_sp) in rules.items():
        res["standing"][rule] = {"segments": n, "tracks": 3, "frames": 40 * n, "same_frames_all_three": {"raw": {
            "jitter_m_p50": {"box": {"value": 0.05}, "ankle": {"value": 0.04, "minus_box": {"ci95": list(ci50)}}},
            "jitter_m_p95": {"box": {"value": box95}, "ankle": {"value": ank95, "minus_box": {"ci95": [-0.1, 0.01]}}}}}}
        rows.append({"rule": rule, "value_min_max": list(a_sp), "box_value_min_max": list(b_sp), "ratio_to_box_min_median_max": [0.7, 0.8, 0.9], "lower_ci_excludes_zero": 0, "higher_ci_excludes_zero": 0})
    res["verdict_counts"] = {"ankle_against_box|speed_p95_mps": rows}
    return res


def test_two_standing_segments_can_neither_confirm_nor_hide_a_disagreement():
    """The case of the real confirmation clip: 2 segments under the primary rule. 'The interval includes zero' must not
    count as a confirmation there, and the readings that failed must still be listed."""
    j, sp = "typical_jitter_same_and_box_bottom_has_the_large_episodes", "smoothed_standing_speed_lower_with_the_ankle_point"
    c = gpt.confirmation(_result("G30"), _result("G31", segments=2, box95=0.158, ank95=0.128, ank_sp=(0.53, 0.69), box_sp=(0.52, 0.77)))
    assert gpt.headlines(_result(segments=2))[j]["enough_segments"] is False and gpt.headlines(_result(segments=gpt.MIN_SEGMENTS))[j]["enough_segments"] is True
    for k in (j, sp):
        v = c["headlines"][k]["verdict"]
        assert v.startswith("cannot be read on the primary rule: 2 standing segments on G31 and 16 on G30, at least 6 needed") and "confirms" not in v.replace("does not confirm", "")
    assert c["headlines"][j]["by_the_rules_set_first_alone"] == "confirms in part" and c["headlines"][sp]["by_the_rules_set_first_alone"] == "does not confirm"  # the blind reading is kept beside it
    assert [d.split(" (")[0] for d in c["disagreements"]] == [f"{j}: box_bottom_has_the_large_episodes", f"{sp}: ankle_below_box_at_every_setting"] and all("too few to read" in d for d in c["disagreements"])
    # a clip that agrees on every point value with 2 segments does not confirm either, and a thin REFERENCE cannot be confirmed
    assert gpt.confirmation(_result("G30"), _result("G31", segments=2))["headlines"][j]["verdict"].startswith("cannot be read on the primary rule")
    assert gpt.confirmation(_result("G30", segments=5), _result("G31", segments=40))["headlines"][sp]["verdict"].startswith("cannot be read on the primary rule: 40 standing segments on G31 and 5 on G30")
    assert gpt.confirmation(_result("G30", segments=6), _result("G31", segments=6))["headlines"][j]["verdict"] == "confirms"  # 6 on both is the floor
    assert "not blind" in c["rules_added_in_review"] and "before the confirmation clip was read" in c["rules"]  # which rule was set when is said in the file


def test_the_rules_added_later_are_read_with_the_same_thresholds_and_their_own_segment_floor():
    r1, r2 = gpt.LATER_RULES; j, sp = "typical_jitter_same_and_box_bottom_has_the_large_episodes", "smoothed_standing_speed_lower_with_the_ankle_point"
    assert set(gpt.LATER_RULES) == {r for r, v in gpt.RULES.items() if v[4] == gpt.LATER} and gpt.PRIMARY_RULE not in gpt.LATER_RULES
    ref = _with_rules(_result("G30"), {r1: (29, (-0.015, 0.001), 0.243, 0.104, (0.34, 0.42), (0.46, 0.64)), r2: (44, (-0.012, -0.002), 0.21, 0.14, (0.51, 0.62), (0.60, 0.81))})
    new = _with_rules(_result("G31", segments=2), {r1: (13, (-0.031, -0.002), 0.186, 0.191, (0.74, 0.90), (0.76, 1.01)), r2: (5, (-0.01, 0.01), 0.5, 0.1, (0.1, 0.2), (0.5, 0.6))})
    p = gpt.standing_parts(ref, r1)
    assert p["parts"] == {"typical_jitter_same": True, "box_bottom_has_the_large_episodes": True, "ankle_below_box_at_every_setting": True} and p["numbers"]["jitter_m_p95"]["box_over_ankle"] == 2.337
    assert gpt.standing_parts(new, r1)["parts"] == {"typical_jitter_same": False, "box_bottom_has_the_large_episodes": False, "ankle_below_box_at_every_setting": False}
    assert set(gpt.standing_parts(new, r2)["parts"].values()) == {None} and gpt.standing_parts(new, r2)["enough_segments"] is False  # 5 segments: every point value agrees, and it still says nothing
    assert gpt.standing_parts(new, gpt.PRIMARY_RULE) is None and gpt.standing_parts(_result(), r1) is None  # no comparison block for the rule
    c = gpt.confirmation(ref, new)
    assert c["headlines"][j]["on_the_rules_added_later"] == {r1: "does not confirm", r2: "cannot be read on this clip"} and c["headlines"][sp]["on_the_rules_added_later"][r1] == "does not confirm"
    assert f"{r1}: does not confirm" in c["headlines"][j]["verdict"] and c["headlines"][j]["verdict"].startswith("cannot be read on the primary rule")
    later = [d for d in c["disagreements"] if "added later and not blind" in d]
    assert len(later) == 3 and all(f"rule {r1}" in d and "13 standing segments on G31" in d for d in later)  # the three readings that held on the reference and not here
    # a later rule that does not give the headline on the reference cannot be confirmed or contradicted by it
    swap = gpt.confirmation(_with_rules(_result("G30"), {r2: (44, (-0.012, -0.002), 0.21, 0.14, (0.51, 0.62), (0.60, 0.81))}), _with_rules(_result("G31"), {r2: (20, (-0.02, -0.002), 0.2, 0.19, (0.9, 0.94), (0.8, 1.0))}))
    assert swap["headlines"][j]["on_the_rules_added_later"] == {r2: "cannot be read: the rule does not give the headline on the reference clip"} and swap["disagreements"] == [] and swap["headlines"][j]["verdict"] == "confirms"


def test_a_reference_must_be_the_plain_result_of_another_training_clip():
    gpt.check_reference(_result("G30"), "G31")
    for ref, clip, word in ((_result("G31"), "G31", "itself"), (_result("G27"), "G31", "only results of training clips"), ({**_result("G31"), "confirmation": {"reference_clip": "G30"}}, "G32", "itself a confirmation")):
        with pytest.raises(SystemExit, match=word):
            gpt.check_reference(ref, clip)
    with pytest.raises(SystemExit, match="refusing clip G27"):
        gpt.load_clip("G27")
    assert gpt.confirmation(_result("G30"), _result("G31"))["cautions"][:0] == [] and "registered frames only" in gpt.confirmation(
        _result("G30"), {**_result("G31"), "coverage": {**_result("G31")["coverage"], "registered_frames_of_clip": 1307, "frames_in_clip": 3601}})["cautions"][-1]
