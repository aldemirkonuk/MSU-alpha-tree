"""Kinematics smoother (msu_alpha.vision.kinematics) and its simulation tool (tools/vision/kinematics_sim.py).
Synthetic data with known answers only; the private tracking logs and track rows are never read here."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy import signal

from msu_alpha.vision import kinematics as kin

_spec = importlib.util.spec_from_file_location("kinematics_sim", Path(__file__).resolve().parents[2] / "tools" / "vision" / "kinematics_sim.py")
ks = importlib.util.module_from_spec(_spec); sys.modules["kinematics_sim"] = ks; _spec.loader.exec_module(ks)

DT = 1 / 30


def _stop_path(T=150, v0=5.0, decel=4.0, t_brake=2.0):
    """A player running at v0 along x who brakes at `decel` from t_brake until standing. Returns t, pos, speed, accel."""
    t = np.arange(T) * DT; stop = t_brake + v0 / decel
    speed = np.where(t < t_brake, v0, np.where(t < stop, v0 - decel * (t - t_brake), 0.0))
    x = np.where(t < t_brake, v0 * t, np.where(t < stop, v0 * t - decel * (t - t_brake) ** 2 / 2, v0 * stop - decel * (stop - t_brake) ** 2 / 2))
    return t, np.column_stack([x, np.full(T, 3.0)]), speed, np.where((t >= t_brake) & (t < stop), -decel, 0.0)


# ---------- the smoother

def test_transition_matrices_are_the_textbook_ones():
    F, Q = kin.transition("cv", 0.5, 2.0)
    assert F.shape == Q.shape == (4, 4)
    assert np.allclose(F @ [1, 2, 3, 4], [1 + 1.5, 2 + 2, 3, 4])  # x += vx dt, y += vy dt
    assert np.allclose(Q[::2, ::2], 2.0 * np.array([[0.125 / 3, 0.125], [0.125, 0.5]])) and np.allclose(Q[::2, 1::2], 0)
    F, Q = kin.transition("ca", 0.5, 1.0)
    assert F.shape == (6, 6) and np.allclose(F @ [0, 0, 0, 0, 2, 4], [0.25, 0.5, 1, 2, 2, 4])  # x += a dt^2 / 2, v += a dt
    assert np.isclose(Q[0, 0], 0.5**5 / 20) and np.isclose(Q[4, 4], 0.5) and np.allclose(Q, Q.T) and np.linalg.eigvalsh(Q).min() > -1e-12
    with pytest.raises(ValueError):
        kin.transition("jerk", 0.5, 1.0)


@pytest.mark.parametrize("model", kin.MODELS)
def test_rts_equals_the_exact_posterior_mean_of_the_same_model(model):
    """For a linear Gaussian model the smoother must return the mean and variance of the joint posterior; here that
    posterior is computed the slow way, as one dense least-squares problem over all states."""
    rng = np.random.default_rng(1); T = 12; dt = 0.5  # a long step keeps the dense problem well conditioned
    z = np.cumsum(rng.normal(size=(T, 2)), 0); z[5] = np.nan
    R = np.array([np.diag(rng.uniform(0.05, 0.5, 2)) + 0.02 for _ in range(T)])
    F, Q = kin.transition(model, dt, 3.0); n = len(F)
    m, P = kin.rts_smooth(z, R, dt, model, 3.0)
    A = np.zeros((T * n, T * n)); b = np.zeros(T * n)  # information form: A x = b
    m0 = np.zeros(n); m0[:2] = z[0]
    A[:n, :n] += np.eye(n) / 100.0; b[:n] += m0 / 100.0
    Qi = np.linalg.inv(Q); H = np.eye(2, n)
    for t in range(T):
        s = slice(t * n, (t + 1) * n)
        if np.isfinite(z[t]).all():
            Ri = np.linalg.inv(R[t]); A[s, s] += H.T @ Ri @ H; b[s] += H.T @ Ri @ z[t]
        if t:
            p = slice((t - 1) * n, t * n)
            A[s, s] += Qi; A[p, p] += F.T @ Qi @ F; A[s, p] -= Qi @ F; A[p, s] -= F.T @ Qi
    cov = np.linalg.inv(A)
    assert np.allclose(m.ravel(), cov @ b, atol=1e-6)
    assert np.allclose(np.concatenate([np.diag(P[t]) for t in range(T)]), np.diag(cov), rtol=1e-5, atol=1e-9)


def test_rts_recovers_velocity_and_acceleration_of_noise_free_paths():
    t = np.arange(60) * DT
    line = np.column_stack([2.0 + 3.0 * t, 1.0 - 1.5 * t])
    for model in kin.MODELS:
        m, _ = kin.rts_smooth(line, 1e-4, DT, model, 1.0)
        assert np.allclose(m[:, :2], line, atol=1e-3) and np.allclose(m[:, 2:4], [3.0, -1.5], atol=1e-2)
    para = np.column_stack([0.5 * 2.0 * t**2, 4.0 * t])
    m, _ = kin.rts_smooth(para, 1e-6, DT, "ca", 1.0)
    assert np.allclose(m[5:-5, 4:6], [2.0, 0.0], atol=0.05) and np.allclose(m[:, 2], 2.0 * t, atol=0.02)


def test_rts_beats_raw_differences_on_white_noise():
    rng = np.random.default_rng(2); t = np.arange(300) * DT
    truth = np.column_stack([3 * np.sin(0.8 * t), 2 * np.cos(0.5 * t)]); v = np.column_stack([2.4 * np.cos(0.8 * t), -np.sin(0.5 * t)])
    z = truth + rng.normal(0, 0.05, truth.shape)
    raw = np.gradient(z, DT, axis=0)
    for model, q in (("cv", 5.0), ("ca", 50.0)):
        m, P = kin.rts_smooth(z, 0.05**2, DT, model, q)
        err = np.sqrt(((m[:, 2:4] - v) ** 2).mean())
        assert err < 0.3 < 1.0 < np.sqrt(((raw - v) ** 2).mean())  # raw frame differences: about 1 m/s of noise
        assert np.sqrt(((m[:, :2] - truth) ** 2).mean()) < 0.03  # positions tighter than the 5 cm that went in
        inside = np.abs(m[:, 2] - v[:, 0]) < 2 * np.sqrt(P[:, 2, 2])  # its own 2-sigma band holds about 95% of the time
        assert 0.85 < inside.mean() <= 1.0


def test_rts_missing_samples_batches_and_per_sample_noise():
    rng = np.random.default_rng(3); t = np.arange(50) * DT
    a = np.column_stack([4 * t, 1 + 0 * t]) + rng.normal(0, 0.03, (50, 2)); b = np.column_stack([1 + 0 * t, -2 * t]) + rng.normal(0, 0.03, (50, 2))
    gap = a.copy(); gap[20:25] = np.nan
    m, P = kin.rts_smooth(gap, 1e-3, DT, "ca", 10.0)
    assert np.isfinite(m).all() and np.abs(m[20:25, 0] - 4 * t[20:25]).max() < 0.1  # carried through the hole by the model
    assert P[22, 0, 0] > P[10, 0, 0]  # and less sure there
    # a batch is the same as one track at a time, and padding a short track with missing samples changes nothing
    short = np.vstack([b[:30], np.full((20, 2), np.nan)])
    mb, _ = kin.rts_smooth(np.stack([a, short]), 1e-3, DT, "ca", 10.0)
    assert np.allclose(mb[0], kin.rts_smooth(a, 1e-3, DT, "ca", 10.0)[0]) and np.allclose(mb[1, :30], kin.rts_smooth(b[:30], 1e-3, DT, "ca", 10.0)[0])
    # a wild sample that is declared very noisy is as good as missing; declared precise, it drags the path
    wild = a.copy(); wild[25] += [3.0, 3.0]; hole = a.copy(); hole[25] = np.nan
    R = np.full(50, 1e-3); trusted = kin.rts_smooth(wild, R, DT, "cv", 10.0)[0]
    R[25] = 1e6; distrusted = kin.rts_smooth(wild, R, DT, "cv", 10.0)[0]
    ref = kin.rts_smooth(hole, 1e-3, DT, "cv", 10.0)[0]
    assert np.allclose(distrusted, ref, atol=1e-4) and np.abs(trusted[25, :2] - ref[25, :2]).max() > 0.5
    # the three ways to give R agree
    full = kin.rts_smooth(a, np.broadcast_to(1e-3 * np.eye(2), (50, 2, 2)), DT, "cv", 10.0)[0]
    assert np.allclose(full, kin.rts_smooth(a, 1e-3, DT, "cv", 10.0)[0]) and np.allclose(full, kin.rts_smooth(a, np.full(50, 1e-3), DT, "cv", 10.0)[0])


def test_split_segments_cuts_at_gaps_missing_points_and_jumps():
    frames = np.array([0, 1, 2, 3, 4, 5, 6, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22])
    xy = np.column_stack([np.arange(20) * 0.1, np.zeros(20)])
    xy[13:] += [5.0, 0.0]  # a registration jump between rows 12 and 13
    xy[17] = np.nan
    assert kin.split_segments(frames, xy, max_step_m=1.0, min_len=3) == [slice(0, 7), slice(7, 13), slice(13, 17)]  # rows 18-19 too short
    assert kin.split_segments(frames, xy, max_step_m=1.0, min_len=2)[-1] == slice(18, 20)
    assert kin.split_segments(frames, xy, max_step_m=10.0, min_len=3) == [slice(0, 7), slice(7, 17)]
    assert kin.split_segments(np.arange(4), np.full((4, 2), np.nan)) == []


def test_ground_cov_is_the_jacobian_of_the_image_to_court_map():
    S = np.diag([1 / 50.0, 1 / 50.0, 1.0])  # 50 px per metre everywhere
    c = kin.ground_cov(S, np.array([[100.0, 200.0], [900.0, 400.0]]), sigma_px=2.0)
    assert c.shape == (2, 2, 2) and np.allclose(c, (2.0 / 50) ** 2 * np.eye(2))
    Hinv = np.array([[0.02, 0.001, -3.0], [0.0005, 0.03, -2.0], [0.0, 0.0012, 1.0]])  # perspective: far rows are worth more metres
    px = np.array([[640.0, 300.0], [640.0, 600.0]])
    def to_court(p):
        q = Hinv @ np.append(p, 1.0); return q[:2] / q[2]
    for i, p in enumerate(px):
        J = np.column_stack([(to_court(p + d) - to_court(p - d)) / 2e-3 for d in (np.array([1e-3, 0]), np.array([0, 1e-3]))])
        assert np.allclose(kin.ground_cov(Hinv, px)[i], J @ J.T, rtol=1e-5)
    both = kin.ground_cov(np.stack([S, Hinv]), px)  # one homography per sample
    assert np.allclose(both[0], np.eye(2) / 2500) and np.allclose(both[1], kin.ground_cov(Hinv, px)[1])


def test_tangential_accel_sign_and_low_speed_guard():
    v = np.array([[4.0, 0.0], [0.0, 3.0], [3.0, 4.0], [0.05, 0.0]]); a = np.array([[-3.0, 5.0], [2.0, 0.0], [3.0, 4.0], [-1.0, 0.0]])
    out = kin.tangential_accel(v, a)
    assert np.allclose(out[:3], [-3.0, 0.0, 5.0])  # braking; pure turning; speeding up along the path
    assert np.isclose(out[3], -0.05 / 0.2)  # nearly standing: scaled down, not blown up


@pytest.mark.parametrize("model", kin.MODELS)
def test_smooth_track_keeps_pieces_apart_and_finds_a_stop(model):
    rng = np.random.default_rng(4)
    t, pos, speed, acc = _stop_path()
    other = np.column_stack([10.0 - 6.0 * t[:60], np.full(60, 8.0)])  # a different player's path after an identity switch
    frames = np.r_[np.arange(150), 160 + np.arange(60)]
    xy = np.vstack([pos, other]) + rng.normal(0, 0.01, (210, 2)); xy[100] = np.nan
    out = kin.smooth_track(frames, xy, R=1e-4, model=model, q=30.0 if model == "ca" else 3.0)
    assert set(out) == {"x_m", "y_m", "vx", "vy", "ax", "ay", "speed_mps", "accel_mps2", "speed_sd_mps", "segment"}
    assert list(np.unique(out["segment"])) == [-1, 0, 1, 2] and out["segment"][100] == -1 and np.isnan(out["speed_mps"][100])
    assert (out["segment"][:100] == 0).all() and (out["segment"][101:150] == 1).all() and (out["segment"][150:] == 2).all()
    assert np.allclose(out["speed_mps"][5:55], 5.0, atol=0.25) and np.allclose(out["speed_mps"][155:205], 6.0, atol=0.25)
    assert np.abs(out["speed_mps"][120:140]).max() < 0.4  # standing after the stop
    alone = kin.smooth_track(frames[:100], xy[:100], R=1e-4, model=model, q=30.0 if model == "ca" else 3.0)
    assert np.allclose(out["speed_mps"][:100], alone["speed_mps"])  # nothing leaks in from the pieces after the hole
    brake = out["accel_mps2"][70:95]
    assert -5.0 < np.median(brake) < -3.0 and np.abs(np.median(out["accel_mps2"][10:50])) < 0.5
    assert (out["speed_sd_mps"][np.isfinite(out["speed_mps"])] > 0).all() and out["speed_sd_mps"][50] < out["speed_sd_mps"][0]


def test_decel_events_runs_merging_duration_and_gaps():
    a = np.zeros(120)
    a[10:20] = -4.0  # one clear event
    a[30:33] = -3.5; a[35:40] = -6.0  # two runs 2 frames apart: one event
    a[60:62] = -9.0  # 2 frames = 0.07 s: too short
    a[80:85] = -3.2; a[86] = np.nan; a[87:92] = -3.2  # a missing sample between two runs: not joined
    a[100:110] = 4.0  # speeding up is not a deceleration
    ev = kin.decel_events(a, fps=30.0, thr=3.0)
    assert [(e[0], e[1]) for e in ev] == [(10, 20), (30, 40), (80, 85), (87, 92)]
    assert [e[2] for e in ev] == [4.0, 6.0, 3.2, 3.2]
    assert kin.decel_events(a, fps=30.0, thr=5.0) == [(35, 40, 6.0)]
    assert kin.decel_events(a, fps=30.0, thr=3.0, min_s=0.0)[2][:2] == (60, 62)
    assert kin.decel_events(np.full(10, np.nan)) == [] and kin.decel_events(np.zeros(0)) == []


# ---------- the simulation tool: methods

def test_moving_average_baseline_is_exact_on_constant_acceleration_and_loses_its_ends():
    t = np.arange(120) * DT
    xy = np.column_stack([1.0 * t + 0.5 * 2.0 * t**2, np.zeros(120)])  # speed 1 + 2 t, acceleration 2
    sp, ac = ks.moving_average_kinematics(xy)
    assert np.isnan(sp[:12]).all() and np.isnan(sp[-12:]).all() and np.isfinite(sp[12:-12]).all()
    assert np.isnan(ac[:31]).all() and np.isnan(ac[-31:]).all() and np.isfinite(ac[31:-31]).all()  # 62 of every piece's frames carry no acceleration
    assert np.allclose(sp[12:-12], 1.0 + 2.0 * t[12:-12]) and np.allclose(ac[31:-31], 2.0)
    assert np.isnan(ks.moving_average_kinematics(xy[:60])[1]).all()  # a 2 s piece has no acceleration at all


def test_moving_average_baseline_smears_a_stop_that_the_smoother_keeps():
    t, pos, speed, acc = _stop_path(T=240, t_brake=4.0)
    _, ac = ks.moving_average_kinematics(pos)
    ev = kin.decel_events(ac, thr=3.0)  # true: 4 m/s^2 from frame 120 for 1.25 s
    assert np.nanmin(ac) > -3.8 and (not ev or abs(ev[0][0] - 120) > 6)  # flattened, and found more than 0.2 s off if at all
    out = kin.smooth_track(np.arange(240), pos, R=1e-4, model="ca", q=100.0)
    assert abs(kin.decel_events(out["accel_mps2"], thr=3.0)[0][0] - 120) <= 3


def test_savgol_matches_scipy_and_is_exact_on_a_cubic():
    rng = np.random.default_rng(5)
    for T, w, p in ((200, 21, 3), (80, 31, 2), (20, 45, 2)):  # the last one is shorter than its window
        xy = np.cumsum(rng.normal(size=(T, 2)), 0) * 0.05; ww = min(w, T - (1 - T % 2))
        v = signal.savgol_filter(xy, ww, p, deriv=1, delta=DT, axis=0); a = signal.savgol_filter(xy, ww, p, deriv=2, delta=DT, axis=0)
        sp, ac = ks.savgol_kinematics(xy, 30.0, w, p)
        assert np.allclose(sp, np.hypot(v[:, 0], v[:, 1])) and np.allclose(ac, kin.tangential_accel(v, a))
    t = np.arange(90) * DT
    sp, ac = ks.savgol_kinematics(np.column_stack([2 + 3 * t + 0.5 * t**2 + 0.2 * t**3, np.zeros(90)]), 30.0, 21, 3)
    assert np.allclose(sp, 3 + t + 0.6 * t**2) and np.allclose(ac, 1 + 1.2 * t)  # including the ends
    assert np.isnan(ks.savgol_kinematics(np.zeros((3, 2)), 30.0, 21, 3)[0]).all()


def test_rts_kinematics_batch_keeps_order_and_equals_single_tracks():
    rng = np.random.default_rng(6)
    zs = [np.cumsum(rng.normal(0, 0.05, (n, 2)), 0) for n in (90, 40, 130, 75, 40)]
    Rs = [np.broadcast_to(0.01 * np.eye(2), (len(z), 2, 2)) * rng.uniform(0.5, 2) for z in zs]
    for model, q in (("cv", 1.0), ("ca", 20.0)):
        got = ks.rts_kinematics(zs, Rs, model, q, chunk=2)
        for z, R, (sp, ac) in zip(zs, Rs, got):
            one = kin.smooth_track(np.arange(len(z)), z, R, model=model, q=q, max_step_m=1e9)
            assert sp.shape == (len(z),) and np.allclose(sp, one["speed_mps"]) and np.allclose(ac, one["accel_mps2"])


# ---------- the simulation tool: noise and truth

def _clip(rng, px_per_m=40.0):
    """Synthetic clip: Hs maps court metres to pixels by a pure scale. Track 1 stands (jitter 4 cm), 2 walks at 2 m/s,
    3 is short, 4 stands but loses registration in the middle, 5 stands with a slow drift."""
    Hs = np.broadcast_to(np.diag([px_per_m, px_per_m, 1.0]), (400, 3, 3)).copy(); rows = []
    def add(tid, f0, n, xy):
        for i in range(n):
            x, y = xy(i) * px_per_m
            rows.append([f0 + i, tid, [x - 10, y - 80, x + 10, y], 0.9])
    add(1, 0, 200, lambda i: np.array([5.0, 6.0]) + rng.normal(0, 0.04, 2))
    add(2, 0, 150, lambda i: np.array([1.0 + 2.0 * i / 30, 3.0]) + rng.normal(0, 0.04, 2))
    add(3, 0, 50, lambda i: np.array([8.0, 8.0]))
    add(4, 100, 200, lambda i: np.array([9.0, 2.0]) + rng.normal(0, 0.04, 2))
    add(5, 200, 180, lambda i: np.array([3.0 + 0.1 * i / 30, 9.0]) + rng.normal(0, 0.04, 2))
    reg_ok = set(range(400)) - {190, 191}
    return rows, Hs, reg_ok


def test_still_segments_reproduces_the_selection_rule():
    rows, Hs, reg_ok = _clip(np.random.default_rng(7))
    sel = ks.still_segments(rows, Hs, reg_ok)
    # track 1: 190 + (8 left over: too short); track 2: 150; track 3: too short; track 4: 90 + 108; track 5: 180
    assert sorted(sel["lengths"]) == [90, 108, 150, 180, 190] and sel["segments"] == 5 and sel["frames"] == 718
    assert sorted(len(xy) for xy, _ in sel["still"]) == [90, 108, 180, 190]  # the walker is not still; the slow drifter is
    xy, cov = next(s for s in sel["still"] if len(s[0]) == 190)
    assert np.allclose(xy.mean(0), [5.0, 6.0], atol=0.02) and cov.shape == (190, 2, 2) and np.allclose(cov, np.eye(2) / 40.0**2)


def test_residual_upper_removes_a_line_and_lower_removes_the_slow_part():
    rng = np.random.default_rng(8); n = 120; i = np.arange(n)
    jitter = rng.normal(0, 0.05, (n, 2)); drift = np.column_stack([2.0 + 0.01 * i, -1.0 - 0.003 * i])
    up, s = ks.residual(drift + jitter, "upper")
    assert s == slice(0, n) and np.allclose(up.mean(0), 0, atol=1e-12) and np.allclose(i @ up, 0, atol=1e-9)
    assert np.allclose(ks.residual(drift, "upper")[0], 0, atol=1e-12) and np.abs(up - jitter).max() < 0.03
    lo, s = ks.residual(drift + jitter, "lower")
    assert s == slice(22, n - 22) and len(lo) == n - 44 and np.allclose(ks.residual(drift, "lower")[0], 0, atol=1e-12)
    slow = np.column_stack([0.3 * np.sin(2 * np.pi * i / 600), np.zeros(n)])  # a 20 s sway: kept by "upper", removed by "lower"
    assert np.abs(ks.residual(slow, "lower")[0]).max() < 0.01 < np.abs(ks.residual(slow, "upper")[0]).max()
    with pytest.raises(ValueError):
        ks.residual(drift, "middle")


def test_noise_path_chains_block_increments_and_carries_covariances():
    rng = np.random.default_rng(9)
    r1 = np.column_stack([np.arange(10.0) ** 2, -np.arange(10.0)]); c1 = np.broadcast_to(np.array([[1.0, 0.5], [0.5, 2.0]]), (10, 2, 2))
    path, cov = ks.noise_path([(r1, c1)], 25, rng)
    assert path.shape == (25, 2) and cov.shape == (25, 2, 2) and np.allclose(path[0], 0)
    d = np.abs(np.diff(path, axis=0))
    assert set(np.unique(d[:, 0])) <= set(np.arange(1.0, 19.0, 2.0)) and np.allclose(d[:, 1], 1.0)  # only increments the block has
    assert np.allclose(d[:9, 0], np.arange(1.0, 19.0, 2.0))  # the first block is replayed whole and in order
    assert np.allclose(np.abs(cov), np.abs(c1[0])) and np.allclose(cov[:, 0, 1], cov[0, 0, 1])
    sx, sy = np.sign(path[1, 0]), np.sign(-path[1, 1])
    assert np.isclose(cov[0, 0, 1], 0.5 * sx * sy)  # mirroring one axis flips the sign of the covariance between them
    short, cs = ks.noise_path([(r1, c1)], 4, rng)
    assert short.shape == (4, 2) and cs.shape == (4, 2, 2) and np.allclose(np.diff(np.abs(np.diff(short[:, 0]))), 2.0)  # one contiguous part


def test_truth_window_gives_analytic_velocity_and_acceleration_at_30_fps():
    t25 = np.arange(25 * 20) / 25.0; w = 2 * np.pi * 0.4  # 0.4 Hz motion, far below the 2 Hz low-pass
    run = np.column_stack([3 * np.sin(w * t25), 2 * t25])
    pos, vel, acc = ks.truth_window(run, 5.0, 90, lowpass_hz=2.0)
    t = 5.0 + np.arange(90) / 30.0
    assert pos.shape == vel.shape == acc.shape == (90, 2)
    assert np.allclose(pos[:, 0], 3 * np.sin(w * t), atol=5e-3) and np.allclose(vel[:, 0], 3 * w * np.cos(w * t), atol=0.02)
    assert np.allclose(acc[:, 0], -3 * w * w * np.sin(w * t), atol=0.1) and np.allclose(vel[:, 1], 2.0, atol=0.02)
    buzz = run + np.column_stack([0.05 * np.sin(2 * np.pi * 8 * t25), np.zeros(len(t25))])  # 8 Hz tracking buzz is filtered out
    assert np.allclose(ks.truth_window(buzz, 5.0, 90, lowpass_hz=2.0)[1][:, 0], vel[:, 0], atol=0.05)
    with pytest.raises(ValueError):
        ks.truth_window(run, 0.5, 90, lowpass_hz=2.0)
    with pytest.raises(ValueError):
        ks.truth_window(run, 17.5, 90, lowpass_hz=2.0)


def _runs(rng, n=4, seconds=30):
    """Synthetic 25 Hz paths with stops in them: shuttle runs of random pace."""
    t = np.arange(25 * seconds) / 25.0
    return [np.column_stack([7 + 4 * np.sin(2 * np.pi * rng.uniform(0.15, 0.3) * t + rng.uniform(0, 6)), 14 + 3 * np.sin(2 * np.pi * 0.1 * t)]) for _ in range(n)]


def test_make_windows_structure_and_glitch_filter():
    rng = np.random.default_rng(10); runs = _runs(rng)
    blocks = {"upper": [(rng.normal(0, 0.05, (100, 2)), np.broadcast_to(np.eye(2) * 1e-3, (100, 2, 2)))], "lower": [(rng.normal(0, 0.02, (60, 2)), np.broadcast_to(np.eye(2) * 1e-3, (60, 2, 2)))]}
    wins, dropped = ks.make_windows(runs, np.array([75, 120]), blocks, 12, rng, 2.0)
    assert len(wins) == 12 and dropped == 0
    for w in wins:
        L = len(w["pos"])
        assert L in (75, 120) and w["speed"].shape == w["accel"].shape == (L,) and set(w["noise"]) == {"upper", "lower"}
        assert w["noise"]["upper"][0].shape == (L, 2) and w["noise"]["lower"][1].shape == (L, 2, 2)
        assert np.median(np.abs(np.gradient(w["speed"], DT) - w["accel"])) < 0.05  # tangential acceleration is the slope of speed
        assert all(e[2] >= 3.0 for e in w["events"]) and len(w["events_soft"]) >= len(w["events"])
    assert sum(len(w["events"]) for w in wins) > 0
    t = np.arange(25 * 30) / 25.0
    teleport = [np.column_stack([np.where(t < 15, 0.0, 9.0), 0.5 * t])]  # a 9 m jump in one frame: a source glitch, not a sprint
    wins, dropped = ks.make_windows(teleport, np.array([120]), blocks, 30, rng, 2.0)
    assert dropped > 0 and all(w["speed"].max() < 1.0 for w in wins)  # only the windows away from the jump are kept
    with pytest.raises(RuntimeError):
        ks.make_windows([np.column_stack([12.0 * t, t])], np.array([120]), blocks, 2, rng, 2.0)  # 12 m/s throughout: not a basketball path


# ---------- the simulation tool: scoring

def test_match_events_is_one_to_one_and_prefers_the_closest_onset():
    truth = [(100, 110, 4.0), (200, 215, 5.0), (400, 410, 3.5)]
    det = [(96, 108, 4.0), (104, 112, 3.0), (228, 240, 4.0), (300, 310, 3.3)]
    assert sorted(ks.match_events(truth, det)) == [(0, 0)]  # det 1 is a duplicate, det 2 starts 0.93 s late and does not overlap
    assert sorted(ks.match_events(truth, det, tol_s=1.0)) == [(0, 0), (1, 2)]
    assert ks.match_events(truth, [(190, 201, 3.0)], tol_s=0.1) == [(1, 0)]  # overlap alone is enough
    assert ks.match_events([], det) == [] and ks.match_events(truth, []) == []


def _windows_from_stop():
    t, pos, speed, acc = _stop_path()
    return [{"pos": pos, "speed": speed, "accel": acc, "events": kin.decel_events(acc, thr=3.0), "events_soft": kin.decel_events(acc, thr=2.0)} for _ in range(2)]


def test_window_stats_and_aggregate_known_numbers():
    wins = _windows_from_stop(); w = wins[0]
    assert w["events"] == [(60, 98, 4.0)]
    perfect = (w["speed"].copy(), w["accel"].copy())
    late = (np.r_[np.full(3, np.nan), w["speed"][:-3] + 0.4], np.r_[np.zeros(3), w["accel"][:-3]])  # 0.1 s late, 0.4 m/s fast, 3 frames missing
    m = ks.aggregate(ks.window_stats(wins, [perfect, perfect], 3.0))
    assert m["windows"] == 2 and m["frames"] == 300 and m["speed_coverage"] == 1.0 and m["speed_rmse_mps"] == 0.0 and m["peak_speed_mae_mps"] == 0.0
    assert (m["decel_truth_n"], m["decel_detected_n"], m["decel_matched_n"], m["precision"], m["recall"], m["onset_median_abs_s"]) == (2, 2, 2, 1.0, 1.0, 0.0)
    assert m["recall_hard_4p5"] != m["recall_hard_4p5"] and m["decel_truth_hard_n"] == 0  # no 4.5 m/s^2 event here: nan, not 1
    assert ks.gate_ratio(m) == 0.0
    S = ks.window_stats(wins, [perfect, late], 3.0); m = ks.aggregate(S)
    e = late[0][3:] - w["speed"][3:]
    assert np.isclose(m["speed_coverage"], 297 / 300) and np.isclose(m["speed_rmse_mps"], np.sqrt((e**2).sum() / 297)) and np.isclose(m["speed_bias_mps"], e.sum() / 297)
    assert np.isclose(m["peak_speed_mae_mps"], 0.2) and np.isclose(m["peak_speed_bias_mps"], 0.2) and np.isclose(m["onset_abs_p90_s"], 0.1) and np.isclose(m["onset_bias_s"], 0.05)
    assert m["precision"] == m["recall"] == m["precision_vs_true_decel_2mps2"] == 1.0
    # weights: counting only the second window is the same as scoring it alone
    only = ks.aggregate(S, np.array([0.0, 1.0])); alone = ks.aggregate(ks.window_stats(wins[1:], [late], 3.0))
    assert all(np.isclose(only[k], alone[k], equal_nan=True) for k in alone)
    # a false alarm and a miss
    alarm = (w["speed"], np.where(np.arange(150) < 20, -5.0, w["accel"]))  # the true stop plus one false alarm
    m = ks.aggregate(ks.window_stats(wins[:1], [alarm], 3.0))
    assert (m["precision"], m["recall"], m["decel_detected_n"]) == (0.5, 1.0, 2) and ks.gate_ratio(m) == pytest.approx(0.5 / 0.3)
    wrong = ks.aggregate(ks.window_stats(wins[:1], [(w["speed"], np.where(np.arange(150) < 20, -5.0, 0.0))], 3.0))
    assert (wrong["precision"], wrong["recall"]) == (0.0, 0.0) and ks.gate_ratio(wrong) == float("inf")  # nothing paired: no onset, never a pass
    nothing = ks.aggregate(ks.window_stats(wins[:1], [(w["speed"], np.zeros(150))], 3.0))
    assert nothing["precision"] != nothing["precision"] and ks.gate_ratio(nothing) == float("inf")  # no detections: never a pass


def test_gate_ratio_is_the_worst_line_and_wquantile_is_weighted():
    ok = {"speed_rmse_mps": 0.25, "peak_speed_mae_mps": 0.1, "precision": 0.85, "recall": 0.7, "onset_median_abs_s": 0.1}
    assert ks.gate_ratio(ok) == pytest.approx(1.0)  # recall exactly at 0.7 is the binding line
    assert ks.gate_ratio({**ok, "speed_rmse_mps": 0.75}) == pytest.approx(1.5) and ks.gate_ratio({**ok, "precision": 0.4}) == pytest.approx(2.0)
    x = np.array([3.0, 1.0, 2.0])
    assert ks._wquantile(x, np.ones(3), 0.5) == 2.0 and ks._wquantile(x, np.array([0.0, 5.0, 1.0]), 0.5) == 1.0
    assert ks._wquantile(np.array([]), np.array([]), 0.5) != ks._wquantile(np.array([]), np.array([]), 0.5)


def _sim_windows(rng, n=40, sd=0.03):
    runs = _runs(rng, 5); cov = np.broadcast_to(np.eye(2), (120, 2, 2)) / 40.0**2
    blocks = {k: [(np.cumsum(rng.normal(0, sd / 3, (120, 2)), 0) * 0.3 + rng.normal(0, sd, (120, 2)), cov) for _ in range(4)] for k in ("upper", "lower")}
    return ks.make_windows(runs, np.array([90, 150]), blocks, n, rng, 2.0)[0], blocks


def test_tune_evaluate_and_summarise_on_a_small_synthetic_set(monkeypatch):
    monkeypatch.setattr(ks, "GRID", {"savgol": [{"window": 15, "poly": 2}, {"window": 31, "poly": 2}], "cv_rts": [{"q": 0.1}, {"q": 3.0}], "ca_rts": [{"q": 3.0}, {"q": 300.0}]})
    rng = np.random.default_rng(11); wins, blocks = _sim_windows(rng)
    zs, Rs = ks.observe(wins, "upper", 2.0, 1.5)
    assert np.allclose(zs[0], wins[0]["pos"] + 2.0 * wins[0]["noise"]["upper"][0]) and np.allclose(Rs[0], 1.5**2 * wins[0]["noise"]["upper"][1])
    const = ks.estimate("ca_rts", {"q": 30.0, "const_R": True}, zs, Rs)
    assert np.allclose(const[0][0], ks.estimate("ca_rts", {"q": 30.0}, zs, Rs)[0][0])  # R is the same on every sample here, so the ablation changes nothing
    s = ks.tune(wins, "upper", 1.5)
    assert set(s) == {"moving_average", "savgol", "cv_rts", "ca_rts"} and all(v["thr"] in ks.THR_GRID for v in s.values())
    assert s["savgol"]["window"] in (15, 31) and s["cv_rts"]["q"] in (0.1, 3.0) and s["cv_rts"]["at_grid_end"] and "q" in s["ca_rts"]["at_grid_end"]
    r = ks.evaluate(wins, "upper", 1.0, 1.5, s, rng, boot=20)
    assert set(r) == {"moving_average_current", "moving_average_thr_tuned", "savgol", "cv_rts", "ca_rts", "cv_rts_constant_R", "ca_rts_constant_R"}
    # the tuned setting scores on the same windows exactly what the tuning said
    assert r["ca_rts"]["gate_ratio"] == pytest.approx(s["ca_rts"]["tuning_gate_ratio"], abs=2e-3)
    assert r["moving_average_current"]["accel_coverage"] < 0.6 < r["ca_rts"]["accel_coverage"] == 1.0
    assert r["ca_rts"]["recall"] > r["moving_average_current"]["recall"]  # shuttle-run stops survive the smoother, not the 2 s averages
    lo, hi = r["ca_rts"]["ci95"]["speed_rmse_mps"]
    assert lo <= r["ca_rts"]["speed_rmse_mps"] <= hi and 0.0 <= r["ca_rts"]["share_of_resamples_better_than_moving_average"] <= 1.0
    pair = r["ca_rts"]["gate_ratio_minus_ca_rts_constant_R"]  # identical estimates: the paired difference is exactly zero
    assert pair == {"ci95": [0.0, 0.0], "share_of_resamples_lower": 0.0} and set(r["ca_rts"]["gate_ratio_minus_cv_rts"]) == {"ci95", "share_of_resamples_lower"}
    clean = ks.evaluate(wins, "upper", 0.0, 1.5, s)
    assert "ca_rts_constant_R" not in clean and "ci95" not in clean["ca_rts"] and clean["ca_rts"]["speed_rmse_mps"] <= r["ca_rts"]["speed_rmse_mps"]
    summ = ks.summarise({"upper_1x": r, "lower_1x": r})
    both = ks.overall([{"results": {"upper_1x": r, "lower_1x": r}, "summary": summ, "settings": {"upper": s, "lower": s}}])
    assert both["conditions"] == ["fold1_upper_1x", "fold1_lower_1x"] and both["lowest_gate_ratio"] == [summ["upper_1x"]["lowest_gate_ratio"]] * 2
    assert both["gate_ratio"]["ca_rts"] == [r["ca_rts"]["gate_ratio"]] * 2 and both["settings"]["ca_rts"][0] == {"q": s["ca_rts"]["q"], "thr": s["ca_rts"]["thr"]}
    assert ("speed_rmse_mps" in both["lines_met"]["ca_rts"][0]) == (r["ca_rts"]["speed_rmse_mps"] <= 0.5)
    assert both["meets_all_five_in_every_condition"] == summ["upper_1x"]["meet_all_five"]
    assert summ["upper_1x"]["lowest_gate_ratio"] == min(("moving_average_current", "savgol", "cv_rts", "ca_rts"), key=lambda m: r[m]["gate_ratio"])
    assert set(summ["upper_1x"]["meet_all_five"]) == {m for m in ("moving_average_current", "savgol", "cv_rts", "ca_rts") if r[m]["gate_ratio"] <= 1.0}
    still = ks.standing_preview(blocks["lower"], 1.5, s)
    assert set(still) == {"moving_average_current", "savgol", "cv_rts", "ca_rts"} and still["ca_rts"]["blocks"] == 4 and still["ca_rts"]["frames"] == 480
    assert 0 < still["ca_rts"]["speed_p95_mps"] < 3 and still["moving_average_current"]["frames"] == 4 * (120 - 24)


# ---------- the simulation tool: data guards and the whole run on a synthetic private folder

def _fake_private(tmp_path, rng):
    rows, Hs, reg_ok = _clip(rng)
    rows += [[f, 10 + k, [400 + 40 * k - 10, 300.0 + rng.normal(0, 1.5) - 80, 400 + 40 * k + 10, 300.0 + rng.normal(0, 1.5)], 0.9] for k in range(4) for f in range(0, 180)]
    base = tmp_path / "work" / "vision_m0"; (base / "trk3_G30").mkdir(parents=True); (base / "regG30c").mkdir()
    (base / "trk3_G30" / "tracks_rows.json").write_text(json.dumps({"tracks": rows}))
    np.save(base / "regG30c" / "H_per_frame.npy", Hs)
    (base / "regG30c" / "register_rows.json").write_text(json.dumps({"rows": [[f, "flow" if f in reg_ok else "coast", 1.0, 100] for f in range(400)]}))
    cache = tmp_path / "cache"; cache.mkdir()
    for gid in ks.SPORTVU_GAMES:
        runs = _runs(rng, 3, 40); pos = np.full((1000 + 20, 4, 2), np.nan, dtype=np.float32); gap = np.zeros(1020, bool); gap[0] = True
        for i, r in enumerate(runs):
            pos[:1000, i] = r[:, ::-1]  # the cache holds x along the floor
        pos[:400, 3] = runs[0][:400, ::-1]; pos[420:1020, 3] = runs[1][:600, ::-1]; gap[700] = True
        np.savez(cache / f"{gid}.npz", pos=pos, gap=gap)
    return cache


def test_loaders_refuse_holdout_clips_and_truth_outside_the_private_set(tmp_path, monkeypatch):
    for clip in ("G25", "G29", "G37", "gold_01"):
        with pytest.raises(SystemExit):
            ks.load_clip(clip)
    with pytest.raises(SystemExit):
        ks.sportvu_runs("0021500001")  # not one of the three research games
    with pytest.raises(SystemExit):
        ks.sportvu_runs(ks.SPORTVU_GAMES[0], cache=Path(__file__).parent)  # a cache inside the repository
    monkeypatch.setattr(ks, "PRIVATE", tmp_path); cache = _fake_private(tmp_path, np.random.default_rng(12))
    tracks, Hs, reg_ok = ks.load_clip("G30")
    assert Hs.shape == (400, 3, 3) and reg_ok == set(range(400)) - {190, 191} and len(tracks) == 780 + 720
    runs = ks.sportvu_runs(ks.SPORTVU_GAMES[0], cache=cache)
    # players 0-2: 1000 frames cut at the gap flag (700 + 300); player 3: 400, then (after 20 missing) 280 + 320
    assert sorted(len(r) for r in runs) == [280, 300, 300, 300, 320, 400, 700, 700, 700]
    assert all(r[:, 1].mean() > r[:, 0].mean() for r in runs)  # swapped to our axes: the long side of the floor is y


def test_whole_simulation_runs_on_synthetic_data_and_writes_aggregates_only(tmp_path, monkeypatch):
    monkeypatch.setattr(ks, "PRIVATE", tmp_path); cache = _fake_private(tmp_path, np.random.default_rng(13))
    monkeypatch.setattr(ks, "SPORTVU_CACHE", cache)
    monkeypatch.setattr(ks, "GRID", {"savgol": [{"window": 21, "poly": 2}], "cv_rts": [{"q": 1.0}], "ca_rts": [{"q": 30.0}]})
    monkeypatch.setattr(ks, "THR_GRID", (2.5, 3.0))
    out = tmp_path / "sim.json"
    monkeypatch.setattr(sys, "argv", ["kinematics_sim.py", "--out", str(out), "--n-tune", "16", "--n-eval", "24", "--boot", "5"])
    ks.main()
    d = json.loads(out.read_text())
    assert d["noise_source"]["still_segments"] == 8 and d["gates_line_1"] == ks.GATES and len(d["folds"]) == 2
    assert len(d["overall"]["conditions"]) == 4 == len(d["overall"]["gate_ratio"]["ca_rts"])
    f = d["folds"][0]
    assert f["tune"]["noise_blocks"] + f["eval"]["noise_blocks"] == 8 and f["eval"]["windows"] == 24
    assert set(f["results"]) == {"upper_1x", "upper_2x", "upper_0x", "upper_1x_with_settings_tuned_on_lower", "lower_1x", "lower_2x", "lower_0x", "lower_1x_with_settings_tuned_on_upper"}
    assert set(f["sensitivity"]["upper_1x"]) == {"truth_lowpass_1hz", "pieces_of_10s"} and "sensitivity" not in d["folds"][1]
    light = f["no_noise_light_settings"]["results"]  # shuttle runs without noise and with light smoothing: every stop is found
    assert f["no_noise_light_settings"]["settings"] == ks.LIGHT and light["ca_rts"]["recall"] >= 0.9 and light["ca_rts"]["precision"] >= 0.9
    assert f["results"]["upper_0x"]["ca_rts"]["speed_rmse_mps"] <= f["results"]["upper_2x"]["ca_rts"]["speed_rmse_mps"]
    def longest(x):  # no list of per-frame, per-track or per-window values may reach the results file
        return max([len(x)] + [longest(v) for v in x]) if isinstance(x, list) else max([0] + [longest(v) for v in x.values()]) if isinstance(x, dict) else 0
    assert longest({k: v for k, v in d.items() if k != "grids"}) <= 5
    assert "track" not in json.dumps(d["folds"]) and "player" not in json.dumps(d["folds"])


# ---------- reviewer's additions: known answers and inputs that try to break it

def test_cv_smoother_without_process_noise_is_the_least_squares_line():
    rng = np.random.default_rng(21); T = 60; t = np.arange(T) * DT
    z = np.column_stack([1.0 + 2.0 * t, 4.0 - 0.5 * t]) + rng.normal(0, 0.05, (T, 2))
    m, P = kin.rts_smooth(z, 0.05**2, DT, "cv", q=0.0)  # no process noise: the model is one straight line for the whole piece
    for ax in (0, 1):
        slope, icpt = np.polyfit(t, z[:, ax], 1)
        assert np.allclose(m[:, ax], icpt + slope * t, atol=1e-3) and np.allclose(m[:, 2 + ax], slope, atol=1e-3)
    sd_slope = 0.05 / np.sqrt(((t - t.mean()) ** 2).sum())  # textbook standard error of a fitted slope
    assert np.allclose(np.sqrt(P[:, 2, 2]), sd_slope, rtol=1e-2)


@pytest.mark.parametrize("model", kin.MODELS)
def test_smoother_does_not_care_which_way_time_runs(model):
    _, pos, _, _ = _stop_path(); z = pos + np.random.default_rng(22).normal(0, 0.03, pos.shape)
    q = 1.0 if model == "cv" else 30.0
    fwd, _ = kin.rts_smooth(z, 0.03**2, DT, model, q); back, _ = kin.rts_smooth(z[::-1], 0.03**2, DT, model, q)
    assert np.allclose(fwd[:, :2], back[::-1, :2], atol=2e-3) and np.allclose(fwd[:, 2:4], -back[::-1, 2:4], atol=2e-2)  # a lagging filter would fail this


def test_bad_noise_values_and_empty_or_useless_tracks_do_not_poison_or_crash():
    _, pos, _, _ = _stop_path(T=90); z = pos + np.random.default_rng(23).normal(0, 0.03, pos.shape)
    R = np.full(90, 0.03**2); R[[20, 21, 50]] = [np.nan, np.inf, np.nan]  # e.g. a frame without a usable homography
    gap = z.copy(); gap[[20, 21, 50]] = np.nan
    assert np.allclose(kin.rts_smooth(z, R, DT, "ca", 30.0)[0], kin.rts_smooth(gap, 0.03**2, DT, "ca", 30.0)[0])  # = missing samples
    assert np.isfinite(kin.smooth_track(np.arange(90), z, R)["speed_mps"]).all()
    for model, n in (("cv", 4), ("ca", 6)):
        m, P = kin.rts_smooth(np.zeros((3, 0, 2)), 0.01, DT, model)
        assert m.shape == (3, 0, n) and P.shape == (3, 0, n, n)
    empty = kin.smooth_track(np.array([], int), np.zeros((0, 2)))
    assert all(len(v) == 0 for v in empty.values())
    for frames, xy in ((np.arange(12), np.full((12, 2), np.nan)), (np.array([0, 1, 2, 10, 11, 12]), np.zeros((6, 2)))):  # no point at all; only pieces under min_len
        out = kin.smooth_track(frames, xy)
        assert np.isnan(out["speed_mps"]).all() and np.isnan(out["accel_mps2"]).all() and (out["segment"] == -1).all()
    with pytest.raises(ValueError):
        kin.smooth_track(np.arange(10), np.zeros((10, 2)), R=np.ones(9))  # one variance per sample means one per sample
    assert kin.decel_events(np.array([])) == [] and kin.decel_events(np.full(20, np.nan)) == []
    assert kin.decel_events(np.r_[np.zeros(10), np.full(5, -4.0)]) == [(10, 15, 4.0)]  # an event still running when the piece ends


def test_noise_path_refuses_blocks_it_cannot_replay_instead_of_hanging():
    rng = np.random.default_rng(24); good = (np.zeros((10, 2)), np.zeros((10, 2, 2))); one = (np.zeros((1, 2)), np.zeros((1, 2, 2)))
    for blocks, n in (([one], 5), ([good, one], 5), ([], 5), ([good], 1)):  # a 1-sample block has no increment: it used to loop for ever
        with pytest.raises(ValueError):
            ks.noise_path(blocks, n, rng)
    assert ks.noise_path([good], 2, rng)[0].shape == (2, 2)


def test_like_for_like_speed_error_counts_only_frames_the_moving_average_has():
    wins = _windows_from_stop()[:1]; w = wins[0]; T = len(w["speed"]); edge = ks.MA_EDGE
    assert edge == 12 and np.isfinite(ks.moving_average_kinematics(w["pos"])[0]).nonzero()[0][[0, -1]].tolist() == [edge, T - edge - 1]
    sp = w["speed"].copy(); sp[:edge] += 3.0; sp[edge:] += 0.1  # wrong by 3 m/s where the moving average is silent, by 0.1 elsewhere
    m = ks.aggregate(ks.window_stats(wins, [(sp, w["accel"])], 3.0))
    assert m["speed_rmse_on_moving_average_frames_mps"] == pytest.approx(0.1) and m["speed_rmse_mps"] == pytest.approx(np.sqrt((edge * 9.0 + (T - edge) * 0.01) / T))
    ma = ks.aggregate(ks.window_stats(wins, [ks.moving_average_kinematics(w["pos"])], 3.0))
    assert ma["speed_rmse_on_moving_average_frames_mps"] == pytest.approx(ma["speed_rmse_mps"])  # for the moving average the two are the same frames


def test_command_line_refuses_a_holdout_clip_before_reading_or_writing(tmp_path, monkeypatch):
    monkeypatch.setattr(ks, "PRIVATE", tmp_path); cache = _fake_private(tmp_path, np.random.default_rng(25)); monkeypatch.setattr(ks, "SPORTVU_CACHE", cache)
    base = tmp_path / "work" / "vision_m0"
    for clip in ("G25", "G37"):  # the rows exist, so only the guard can stop the run
        (base / f"trk3_{clip}").mkdir(); (base / f"reg{clip}c").mkdir()
        for name in ("tracks_rows.json",):
            (base / f"trk3_{clip}" / name).write_text((base / "trk3_G30" / name).read_text())
        (base / f"reg{clip}c" / "register_rows.json").write_text((base / "regG30c" / "register_rows.json").read_text())
        np.save(base / f"reg{clip}c" / "H_per_frame.npy", np.load(base / "regG30c" / "H_per_frame.npy"))
        out = tmp_path / f"{clip}.json"
        monkeypatch.setattr(sys, "argv", ["kinematics_sim.py", "--clip", clip, "--out", str(out), "--n-tune", "4", "--n-eval", "4", "--boot", "0"])
        with pytest.raises(SystemExit, match="refusing clip"):
            ks.main()
        assert not out.exists()


def test_committed_results_file_holds_aggregates_only_and_is_consistent_with_itself():
    path = Path(__file__).resolve().parents[2] / "results" / "vision" / "kinematics_sim.json"
    if not path.exists():
        pytest.skip("results file not written yet")
    text = path.read_text(); d = json.loads(text)
    def longest(x):
        return max([len(x)] + [longest(v) for v in x]) if isinstance(x, list) else max([0] + [longest(v) for v in x.values()]) if isinstance(x, dict) else 0
    assert longest({k: v for k, v in d.items() if k != "grids"}) <= 5  # no per-frame, per-track or per-window list
    assert not any(g in text for g in ks.SPORTVU_GAMES) and "jersey" not in text and "/Users/" not in text
    assert d["gates_line_1"] == ks.GATES and len(d["folds"]) == 2
    for f in d["folds"]:
        assert f["tune"]["noise_blocks"] + f["eval"]["noise_blocks"] == d["noise_source"]["still_segments"]
        for cond, res in {**f["results"], "light": f["no_noise_light_settings"]["results"]}.items():
            for name, r in res.items():
                assert r["windows"] == f["eval"]["windows"] and r["decel_matched_n"] <= min(r["decel_truth_n"], r["decel_detected_n"])
                if r["decel_detected_n"]:
                    assert r["precision"] == pytest.approx(r["decel_matched_n"] / r["decel_detected_n"], abs=6e-4) and r["recall"] == pytest.approx(r["decel_matched_n"] / r["decel_truth_n"], abs=6e-4)
                    assert r["meets_all_five"] == (r["gate_ratio"] <= 1.0) == (r["speed_rmse_mps"] <= 0.5 and r["peak_speed_mae_mps"] <= 0.5 and r["precision"] >= 0.7 and r["recall"] >= 0.7 and r["onset_median_abs_s"] <= 0.2)
                if name.startswith("moving_average"):
                    assert r["speed_rmse_on_moving_average_frames_mps"] == r["speed_rmse_mps"] and r["accel_coverage"] < r["speed_coverage"] < 1
        truth_n = {r["decel_truth_n"] for res in f["results"].values() for r in res.values()}
        assert len(truth_n) == 1  # every method and noise condition of a fold is scored against the same true events
    o = d["overall"]
    assert o["meets_all_five_in_every_condition"] == [m for m in o["gate_ratio"] if all(g <= 1.0 for g in o["gate_ratio"][m])]
