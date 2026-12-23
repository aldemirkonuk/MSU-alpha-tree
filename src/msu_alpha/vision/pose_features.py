"""Pose features for the movement fingerprint (goal 9): joint angles and body-lean from COCO-17 keypoints of one person.

Body-geometry only (no face, skin, hair or appearance). Keypoint order is COCO-17:
0 nose, 1-2 eyes, 3-4 ears, 5-6 shoulders (L, R), 7-8 elbows, 9-10 wrists, 11-12 hips, 13-14 knees, 15-16 ankles.
Angles are in degrees; image-plane angles, so they are only as good as the camera view (the court-plane lift comes later).
"""
from __future__ import annotations

import numpy as np

L_SH, R_SH, L_EL, R_EL, L_WR, R_WR, L_HIP, R_HIP, L_KN, R_KN, L_AN, R_AN = 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16
NAMES = ["knee_l", "knee_r", "elbow_l", "elbow_r", "hip_l", "hip_r", "torso_lean", "shoulder_tilt", "stance_width", "height_px"]


def _angle(a, b, c) -> float:
    """Interior angle at b between a-b and c-b, degrees (nan if a limb has zero length)."""
    u, v = a - b, c - b
    nu, nv = np.linalg.norm(u), np.linalg.norm(v)
    if nu < 1e-6 or nv < 1e-6:
        return float("nan")
    return float(np.degrees(np.arccos(np.clip(u @ v / (nu * nv), -1, 1))))


def frame_features(kp: np.ndarray, conf: np.ndarray | None = None, min_conf: float = 0.3) -> np.ndarray:
    """kp (17, 2) pixel keypoints (+ conf (17,)). Returns the 10 features in NAMES order; a feature is nan when a keypoint it needs is below min_conf.
    torso_lean: angle of hip-centre -> shoulder-centre from vertical (positive = leaning toward image right).
    shoulder_tilt: angle of the shoulder line from horizontal, folded into [-90, 90). stance_width: ankle distance over body height. height_px: shoulder-centre to ankle-centre."""
    kp = np.asarray(kp, float)
    ok = np.ones(17, bool) if conf is None else np.asarray(conf) >= min_conf
    def need(*idx):
        return all(ok[i] for i in idx)
    f = np.full(len(NAMES), np.nan)
    if need(L_HIP, L_KN, L_AN): f[0] = _angle(kp[L_HIP], kp[L_KN], kp[L_AN])
    if need(R_HIP, R_KN, R_AN): f[1] = _angle(kp[R_HIP], kp[R_KN], kp[R_AN])
    if need(L_SH, L_EL, L_WR): f[2] = _angle(kp[L_SH], kp[L_EL], kp[L_WR])
    if need(R_SH, R_EL, R_WR): f[3] = _angle(kp[R_SH], kp[R_EL], kp[R_WR])
    if need(L_SH, L_HIP, L_KN): f[4] = _angle(kp[L_SH], kp[L_HIP], kp[L_KN])
    if need(R_SH, R_HIP, R_KN): f[5] = _angle(kp[R_SH], kp[R_HIP], kp[R_KN])
    if need(L_SH, R_SH, L_HIP, R_HIP):
        d = (kp[L_SH] + kp[R_SH]) / 2 - (kp[L_HIP] + kp[R_HIP]) / 2
        f[6] = float(np.degrees(np.arctan2(d[0], -d[1])))
    if need(L_SH, R_SH):
        d = kp[R_SH] - kp[L_SH]; a = float(np.degrees(np.arctan2(d[1], d[0]))); f[7] = (a + 90.0) % 180.0 - 90.0  # folded: left/right swap when the player faces away
    if need(L_SH, R_SH, L_AN, R_AN):
        h = np.linalg.norm((kp[L_SH] + kp[R_SH]) / 2 - (kp[L_AN] + kp[R_AN]) / 2); f[9] = float(h)
        if h > 1e-6: f[8] = float(np.linalg.norm(kp[L_AN] - kp[R_AN]) / h)
    return f


def track_profile(feats: np.ndarray) -> dict:
    """feats (T, 10) over one track -> per-feature median, 10th/90th percentile and range of motion, ignoring nan."""
    out = {}
    with np.errstate(all="ignore"):
        for j, n in enumerate(NAMES):
            x = feats[:, j]; x = x[np.isfinite(x)]
            if len(x) < 5:
                out[n] = None; continue
            p10, p50, p90 = np.percentile(x, [10, 50, 90])
            out[n] = {"median": float(p50), "p10": float(p10), "p90": float(p90), "range": float(p90 - p10), "n": int(len(x))}
    return out
