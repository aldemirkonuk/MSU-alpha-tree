"""Court-plane kinematics from a noisy ground point: an offline forward-backward Kalman (RTS) smoother.

Decision record results/vision/decisions/01-ground-point-and-kinematics.md: the moving averages of params.court_signals
lose 2 s around every acceleration sample and run across track gaps. Here a track is cut at gaps and registration
jumps, every piece is smoothed on its own in court metres with a constant-velocity ("cv") or constant-acceleration
("ca") model, and each sample carries its own measurement noise (the image-to-court Jacobian at the foot point).
Nothing here is frozen: q and sigma_px are chosen in tools/vision/kinematics_sim.py, not on game clips.
State order: x, y, vx, vy (, ax, ay); positions in metres, time in seconds.
"""
from __future__ import annotations

import numpy as np

FPS = 30.0
MODELS = ("cv", "ca")
_PRIOR_VAR = 100.0  # start of every piece: position known to 10 m, velocity to 10 m/s, acceleration to 10 m/s^2


def transition(model: str, dt: float, q: float) -> tuple[np.ndarray, np.ndarray]:
    """(F, Q) of one time step for both axes. q is the spectral density of the driving white noise: acceleration
    for "cv" (m^2/s^3), jerk for "ca" (m^2/s^5). Larger q follows the measurements more closely."""
    if model == "cv":
        F1 = np.array([[1, dt], [0, 1.0]])
        Q1 = q * np.array([[dt**3 / 3, dt**2 / 2], [dt**2 / 2, dt]])
    elif model == "ca":
        F1 = np.array([[1, dt, dt**2 / 2], [0, 1, dt], [0, 0, 1.0]])
        Q1 = q * np.array([[dt**5 / 20, dt**4 / 8, dt**3 / 6], [dt**4 / 8, dt**3 / 3, dt**2 / 2], [dt**3 / 6, dt**2 / 2, dt]])
    else:
        raise ValueError(f"model must be one of {MODELS}, got {model!r}")
    return np.kron(F1, np.eye(2)), np.kron(Q1, np.eye(2))


def _noise(R, shape: tuple) -> np.ndarray:
    """Measurement covariance per sample, shape + (2, 2), from a scalar variance, one variance per sample (T,) or
    full matrices (..., T, 2, 2)."""
    R = np.asarray(R, float)
    if R.ndim >= 2 and R.shape[-2:] == (2, 2):
        return np.broadcast_to(R, shape + (2, 2))
    out = np.zeros(shape + (2, 2)); out[..., 0, 0] = out[..., 1, 1] = np.broadcast_to(R, shape)
    return out


def rts_smooth(z: np.ndarray, R, dt: float, model: str = "ca", q: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Smoothed states m (..., T, n) and covariances P (..., T, n, n) of equally spaced samples z (..., T, 2).
    A nan sample, or one whose noise is not finite (no usable homography there), is a missing measurement (the
    state is carried by the model through it; otherwise one bad covariance would turn the whole piece to nan);
    leading axes are independent tracks smoothed in one pass. R: see _noise. n = 4 for "cv", 6 for "ca"."""
    z = np.asarray(z, float)
    F, Q = transition(model, dt, q)
    n, T, lead = len(F), z.shape[-2], z.shape[:-2]
    if T == 0:
        return np.zeros(lead + (0, n)), np.zeros(lead + (0, n, n))
    Rm = _noise(R, z.shape[:-1])
    seen = np.isfinite(z).all(-1) & np.isfinite(Rm).all((-1, -2))
    Rm = np.where(seen[..., None, None], Rm, np.eye(2))
    z0 = np.where(seen[..., None], z, 0.0)
    first = np.take_along_axis(z0, np.argmax(seen, -1)[..., None, None], -2)[..., 0, :]  # first seen position
    m = np.zeros(lead + (n,)); m[..., :2] = first
    P = np.broadcast_to(_PRIOR_VAR * np.eye(n), lead + (n, n)).copy()
    mf, Pf, mp, Pp = (np.empty(lead + (T, n)), np.empty(lead + (T, n, n)), np.empty(lead + (T, n)), np.empty(lead + (T, n, n)))
    for t in range(T):
        if t:
            m, P = m @ F.T, F @ P @ F.T + Q
        mp[..., t, :], Pp[..., t, :, :] = m, P
        S = P[..., :2, :2] + Rm[..., t, :, :]
        Sinv = np.stack([S[..., 1, 1], -S[..., 0, 1], -S[..., 1, 0], S[..., 0, 0]], -1).reshape(S.shape) / (S[..., 0, 0] * S[..., 1, 1] - S[..., 0, 1] * S[..., 1, 0])[..., None, None]
        K = P[..., :, :2] @ Sinv * seen[..., t, None, None]  # zero gain where the sample is missing
        m = m + (K @ (z0[..., t, :] - m[..., :2])[..., None])[..., 0]
        P = P - K @ P[..., :2, :]
        P = (P + np.swapaxes(P, -1, -2)) / 2
        mf[..., t, :], Pf[..., t, :, :] = m, P
    ms, Ps = mf.copy(), Pf.copy()
    for t in range(T - 2, -1, -1):
        G = np.swapaxes(np.linalg.solve(Pp[..., t + 1, :, :], F @ Pf[..., t, :, :]), -1, -2)
        ms[..., t, :] = mf[..., t, :] + (G @ (ms[..., t + 1, :] - mp[..., t + 1, :])[..., None])[..., 0]
        Ps[..., t, :, :] = Pf[..., t, :, :] + G @ (Ps[..., t + 1, :, :] - Pp[..., t + 1, :, :]) @ np.swapaxes(G, -1, -2)
    return ms, Ps


def split_segments(frames: np.ndarray, xy: np.ndarray, max_step_m: float = 1.0, min_len: int = 5) -> list[slice]:
    """Pieces of a track that may be smoothed as one: consecutive frames, finite positions and no single-frame
    step above max_step_m (a registration jump or an identity switch; 1 m in a frame is 30 m/s). Pieces shorter
    than min_len samples are dropped."""
    frames, xy = np.asarray(frames), np.asarray(xy, float)
    ok = np.isfinite(xy).all(1)
    cut = np.ones(len(frames), bool)
    with np.errstate(invalid="ignore"):
        cut[1:] = (np.diff(frames) != 1) | ~ok[1:] | ~ok[:-1] | (np.hypot(*np.diff(xy, axis=0).T) > max_step_m)
    piece = np.cumsum(cut)
    out = []
    for g in np.unique(piece[ok]):
        i = np.flatnonzero((piece == g) & ok)
        if len(i) >= min_len:
            out.append(slice(int(i[0]), int(i[-1]) + 1))
    return out


def ground_cov(Hinv: np.ndarray, px: np.ndarray, sigma_px: float = 1.0) -> np.ndarray:
    """Covariance (T, 2, 2) in court m^2 of a foot point with sigma_px of isotropic pixel noise.
    Hinv (3, 3) or (T, 3, 3) maps image to court; px (T, 2). A pixel is worth more metres far from the camera and
    along the viewing direction, so the smoother should trust such samples less; this is that weight."""
    Hinv = np.broadcast_to(np.asarray(Hinv, float), (len(px), 3, 3))
    p = np.einsum("tij,tj->ti", Hinv, np.column_stack([px, np.ones(len(px))]))
    xy = p[:, :2] / p[:, 2:3]
    J = (Hinv[:, :2, :2] - xy[:, :, None] * Hinv[:, 2:3, :2]) / p[:, 2, None, None]
    return sigma_px**2 * J @ np.swapaxes(J, 1, 2)


def tangential_accel(v: np.ndarray, a: np.ndarray, min_speed: float = 0.2) -> np.ndarray:
    """Rate of change of speed (m/s^2, negative = slowing): the acceleration along the direction of travel.
    Below min_speed the direction is noise, so the value is scaled down in proportion instead of dividing by it."""
    return (v * a).sum(-1) / np.maximum(np.hypot(v[..., 0], v[..., 1]), min_speed)


def smooth_track(frames: np.ndarray, xy: np.ndarray, R=0.01, fps: float = FPS, model: str = "ca", q: float = 1.0,
                 max_step_m: float = 1.0, min_len: int = 5) -> dict:
    """Smoothed position, velocity and acceleration of one track, piece by piece (split_segments); nan outside.
    frames (T,) ascending, xy (T, 2) court metres with nan where there is no ground point, R as in rts_smooth with
    T samples. Returns x_m, y_m, vx, vy, ax, ay, speed_mps, accel_mps2 (tangential), speed_sd_mps (the smoother's
    own 1-sigma of speed, to abstain on) and segment (piece number, -1 outside). For "cv" the acceleration is the
    centred difference of the smoothed velocity inside the piece."""
    frames, xy = np.asarray(frames), np.asarray(xy, float)
    T = len(frames)
    Rm = _noise(R, (T,))
    pos, vel, acc = (np.full((T, 2), np.nan) for _ in range(3))
    sd, seg = np.full(T, np.nan), np.full(T, -1)
    for k, s in enumerate(split_segments(frames, xy, max_step_m, min_len)):
        m, P = rts_smooth(xy[s], Rm[s], 1.0 / fps, model, q)
        pos[s], vel[s], seg[s] = m[:, :2], m[:, 2:4], k
        acc[s] = m[:, 4:6] if model == "ca" else np.gradient(m[:, 2:4], 1.0 / fps, axis=0)
        u = m[:, 2:4] / np.maximum(np.hypot(m[:, 2], m[:, 3]), 1e-9)[:, None]
        sd[s] = np.sqrt(np.einsum("ti,tij,tj->t", u, P[:, 2:4, 2:4], u))
    return {"x_m": pos[:, 0], "y_m": pos[:, 1], "vx": vel[:, 0], "vy": vel[:, 1], "ax": acc[:, 0], "ay": acc[:, 1],
            "speed_mps": np.hypot(vel[:, 0], vel[:, 1]), "accel_mps2": tangential_accel(vel, acc), "speed_sd_mps": sd, "segment": seg}


def decel_events(accel: np.ndarray, fps: float = FPS, thr: float = 3.0, min_s: float = 0.1, merge_s: float = 0.2) -> list[tuple[int, int, float]]:
    """Decelerations in a tangential-acceleration series: runs with accel <= -thr, runs closer than merge_s joined,
    runs shorter than min_s dropped. Returns (onset index, end index exclusive, strongest deceleration in m/s^2 > 0).
    A nan sample ends a run (no event is carried across a gap)."""
    with np.errstate(invalid="ignore"):
        hit = np.asarray(accel) <= -thr
    edge = np.diff(np.r_[0, hit.astype(np.int8), 0])
    runs = list(zip(np.flatnonzero(edge == 1), np.flatnonzero(edge == -1)))
    merged: list[list[int]] = []
    for a, b in runs:
        if merged and a - merged[-1][1] < merge_s * fps and np.isfinite(accel[merged[-1][1]:a]).all():
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(int(a), int(b), float(-np.nanmin(accel[a:b]))) for a, b in merged if b - a >= min_s * fps]
