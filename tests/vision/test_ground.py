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
