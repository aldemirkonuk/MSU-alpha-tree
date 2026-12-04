"""Fixed-centre pan-tilt-zoom camera model for a broadcast main camera (layer L1, primary method of docs/build/ARCHITECTURE.md).

The main camera sits at one fixed point C (court metres) and only pans, tilts and zooms, so every frame needs three numbers
(pan, tilt, focal length) instead of the eight of a free homography. Court plane z = 0; the court frame's z axis points
DOWN relative to the camera (the camera has C_z < 0), which is what the decomposition of well-registered frames returns.
Principal point at the image centre; square pixels; no distortion (a distortion term is a later addition).
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares

PP = (640.0, 360.0)


def rotation(pan: float, tilt: float, sign: float = 1.0) -> np.ndarray:
    """World -> camera rotation with zero roll. pan, tilt in radians; rows are the camera right, down and forward axes."""
    fwd = np.array([np.cos(tilt) * np.cos(pan), np.cos(tilt) * np.sin(pan), np.sin(tilt)])
    right = sign * np.array([-np.sin(pan), np.cos(pan), 0.0])
    down = np.cross(fwd, right)
    return np.stack([right, down, fwd])


def homography(C: np.ndarray, pan: float, tilt: float, f: float, sign: float = 1.0, pp=PP) -> np.ndarray:
    """Court (x, y) metres -> pixels for a camera at C looking along (pan, tilt) with focal length f pixels."""
    R = rotation(pan, tilt, sign)
    K = np.array([[f, 0, pp[0]], [0, f, pp[1]], [0, 0, 1.0]])
    M = np.stack([R[:, 0], R[:, 1], -R @ C], 1)
    H = K @ M
    return H / H[2, 2]


def decompose(H: np.ndarray, pp=PP):
    """Free homography -> (f, C, R) assuming square pixels and the principal point at the centre; None when degenerate."""
    H = H / H[2, 2]
    cx, cy = pp
    u1 = np.array([H[0, 0] - cx * H[2, 0], H[1, 0] - cy * H[2, 0]]); u2 = np.array([H[0, 1] - cx * H[2, 1], H[1, 1] - cy * H[2, 1]])
    w1, w2 = H[2, 0], H[2, 1]
    if abs(w1 * w2) < 1e-14:
        return None
    f2 = -(u1 @ u2) / (w1 * w2)
    if not np.isfinite(f2) or f2 <= 0:
        return None
    f = float(np.sqrt(f2))
    Hc = np.array([[1 / f, 0, -cx / f], [0, 1 / f, -cy / f], [0, 0, 1.0]]) @ H
    lam = (np.linalg.norm(Hc[:, 0]) + np.linalg.norm(Hc[:, 1])) / 2
    Hi = np.linalg.inv(H); c0 = Hi @ np.array([cx, cy, 1.0]); c0 = c0[:2] / c0[2]
    for s in (1.0, -1.0):
        A = s * Hc / lam
        r1, r2, t = A[:, 0], A[:, 1], A[:, 2]
        R = np.stack([r1, r2, np.cross(r1, r2)], 1)
        if (A @ np.array([c0[0], c0[1], 1.0]))[2] > 0:
            return f, -R.T @ t, R
    return None


def angles(R: np.ndarray):
    """(pan, tilt, roll) in radians of a world -> camera rotation (rows right, down, forward)."""
    fwd, right = R[2], R[0]
    return float(np.arctan2(fwd[1], fwd[0])), float(np.arcsin(np.clip(fwd[2], -1, 1))), float(np.arcsin(np.clip(right[2], -1, 1)))


def fit_to_homography(H_target: np.ndarray, C: np.ndarray, x0: tuple[float, float, float], sign: float = 1.0, pts: np.ndarray | None = None):
    """Best (pan, tilt, f) of the fixed-centre model for a free homography: least squares on the pixel positions of court points."""
    if pts is None:
        gx, gy = np.meshgrid(np.linspace(-7, 7, 8), np.linspace(-1, 26, 12))
        pts = np.stack([gx.ravel(), gy.ravel()], 1)
    def proj(H):
        p = np.hstack([pts, np.ones((len(pts), 1))]) @ H.T
        return p[:, :2] / p[:, 2:3]
    tgt = proj(H_target)
    ok = np.isfinite(tgt).all(1) & (np.abs(tgt) < 5000).all(1)
    def res(x):
        d = (proj(homography(C, x[0], x[1], np.exp(x[2]), sign)) - tgt)[ok]
        return np.nan_to_num(d.ravel(), nan=1e3, posinf=1e3, neginf=-1e3)
    sol = least_squares(res, [x0[0], x0[1], np.log(x0[2])], loss="soft_l1", f_scale=5.0)
    return float(sol.x[0]), float(sol.x[1]), float(np.exp(sol.x[2])), float(np.sqrt(np.mean(sol.fun ** 2)))
