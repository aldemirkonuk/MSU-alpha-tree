"""Where a tracked player meets the floor, three ways, and the tools to compare them on real clips.

Decision record results/vision/decisions/01-ground-point-and-kinematics.md. Per frame of one track:
  "box"            the bottom centre of the box;
  "ankle"          the midpoint of the two ankles where the pose model is confident about both, nothing elsewhere;
  "ankle_fallback" the record's decision: the ankle midpoint, and on the other frames the box bottom moved by this
                   track's running box-minus-ankle offset (params.ground_point, the point production uses).
Each comes with a source flag per frame (SRC_NONE, params.GP_BOX, GP_BOX_OFFSET, GP_ANKLE) and, through the
court->image homography of the frame, a court position in metres.

The rest serves tools/vision/ground_point_test.py: choosing standing stretches WITHOUT looking at the smoothed
speed of the point under test (camera-compensated hip motion, or the motion of the other point), smoothing all
three points on the same pieces with the smoother of msu_alpha.vision.kinematics, and bootstrap intervals over
segments. Nothing here is fitted; thresholds are arguments.
"""
from __future__ import annotations

import numpy as np

from msu_alpha.vision import kinematics as kin
from msu_alpha.vision import params

FPS = kin.FPS
SRC_NONE = -1  # no ground point of this kind on this frame
VARIANTS = ("box", "ankle", "ankle_fallback")
HIP_MIN_CONF = 0.3  # both hips at or above this for the standing rule; not tuned


# ---------- the three image points

def box_bottom(boxes: np.ndarray) -> np.ndarray:
    """Bottom centre (T, 2) of xyxy boxes (T, 4)."""
    boxes = np.asarray(boxes, float)
    return np.stack([(boxes[:, 0] + boxes[:, 2]) / 2, boxes[:, 3]], 1)


def joint_midpoint(kp: np.ndarray, conf: np.ndarray | None, joints: tuple[int, int], min_conf: float) -> np.ndarray:
    """Midpoint (T, 2) of two COCO-17 joints where both are finite and at or above min_conf; nan elsewhere."""
    p = np.asarray(kp, float)[:, list(joints)]
    good = np.isfinite(p).all((1, 2))
    if conf is not None:
        c = np.asarray(conf, float)[:, list(joints)]
        good &= np.isfinite(c).all(1) & (c >= min_conf).all(1)
    out = np.full((len(p), 2), np.nan); out[good] = p[good].mean(1)
    return out


def ground_points(boxes: np.ndarray, kp: np.ndarray | None = None, conf: np.ndarray | None = None, frames: np.ndarray | None = None,
                  min_conf: float = params.ANKLE_MIN_CONF, window: int = 45) -> dict:
    """The three image ground points of one track: {variant: (px (T, 2), source (T,))}. "ankle" is nan with
    source SRC_NONE where the ankles are not both confident; the other two are defined on every frame."""
    boxes = np.asarray(boxes, float); T = len(boxes)
    box = box_bottom(boxes)
    if kp is None:
        return {"box": (box, np.full(T, params.GP_BOX)), "ankle": (np.full((T, 2), np.nan), np.full(T, SRC_NONE)),
                "ankle_fallback": (box.copy(), np.full(T, params.GP_BOX))}
    an = joint_midpoint(kp, conf, (params.L_AN, params.R_AN), min_conf)
    fb, src = params.ground_point(boxes, kp, conf, frames, min_conf, window)
    return {"box": (box, np.full(T, params.GP_BOX)), "ankle": (an, np.where(np.isfinite(an).all(1), params.GP_ANKLE, SRC_NONE)),
            "ankle_fallback": (fb, src)}


# ---------- image -> court

def to_court(H: np.ndarray, px: np.ndarray) -> np.ndarray:
    """Court metres (T, 2) of image points (T, 2) through court->image homographies H (3, 3) or (T, 3, 3).
    nan where the point or the homography is not finite (or the homography cannot be inverted)."""
    px = np.asarray(px, float); T = len(px)
    H = np.broadcast_to(np.asarray(H, float), (T, 3, 3))
    out = np.full((T, 2), np.nan)
    ok = np.isfinite(px).all(1) & np.isfinite(H).all((1, 2))
    if ok.any():  # a homography is only defined up to scale, so "cannot be inverted" is judged on the unit-norm matrix
        n = np.linalg.norm(H[ok], axis=(1, 2))
        good = n > 0
        good[good] = np.abs(np.linalg.det(H[ok][good] / n[good, None, None])) > 1e-12
        ok[ok] = good
    if ok.any():
        Hn = H[ok] / np.linalg.norm(H[ok], axis=(1, 2))[:, None, None]
        p = np.einsum("tij,tj->ti", np.linalg.inv(Hn), np.column_stack([px[ok], np.ones(int(ok.sum()))]))
        with np.errstate(divide="ignore", invalid="ignore"):
            xy = p[:, :2] / p[:, 2:3]
        out[ok] = np.where(np.isfinite(xy).all(1)[:, None], xy, np.nan)  # a point on the horizon line has no floor position
    return out


def court_jacobian(H: np.ndarray, px: np.ndarray) -> np.ndarray:
    """d(court metres) / d(pixels), (T, 2, 2), at image points px for court->image homographies H; nan where
    to_court is nan. Column 0 is what one pixel to the right is worth on the floor, column 1 one pixel down."""
    px = np.asarray(px, float); T = len(px)
    H = np.broadcast_to(np.asarray(H, float), (T, 3, 3))
    out = np.full((T, 2, 2), np.nan)
    ok = np.isfinite(to_court(H, px)).all(1)
    if ok.any():
        Hi = np.linalg.inv(H[ok] / np.linalg.norm(H[ok], axis=(1, 2))[:, None, None])
        p = np.einsum("tij,tj->ti", Hi, np.column_stack([px[ok], np.ones(int(ok.sum()))]))
        xy = p[:, :2] / p[:, 2:3]
        out[ok] = (Hi[:, :2, :2] - xy[:, :, None] * Hi[:, 2:3, :2]) / p[:, 2, None, None]
    return out


def court_ground(frames: np.ndarray, boxes: np.ndarray, Hs: np.ndarray, registered: np.ndarray, kp: np.ndarray | None = None,
                 conf: np.ndarray | None = None, min_conf: float = params.ANKLE_MIN_CONF, window: int = 45,
                 bounds: tuple[float, float, float, float] | None = None) -> dict:
    """Per variant {"px": (T, 2), "src": (T,), "xy": (T, 2) court metres} for one track.
    Hs[f] = court->image homography of frame f; registered[f] = True where it may be used. xy is nan (and src
    SRC_NONE) on unregistered frames and, with bounds = (x_min, x_max, y_min, y_max) in metres, where the point
    lands outside them (a registration or box error, as in params.court_positions)."""
    frames = np.asarray(frames, int); Hs = np.asarray(Hs, float); registered = np.asarray(registered, bool)
    reg = (frames >= 0) & (frames < len(Hs)); reg[reg] = registered[frames[reg]]
    Hf = np.full((len(frames), 3, 3), np.nan); Hf[reg] = Hs[frames[reg]]
    out = {}
    for name, (px, src) in ground_points(boxes, kp, conf, frames, min_conf, window).items():
        xy = to_court(Hf, px)
        if bounds is not None:
            with np.errstate(invalid="ignore"):
                xy[~((xy[:, 0] >= bounds[0]) & (xy[:, 0] <= bounds[1]) & (xy[:, 1] >= bounds[2]) & (xy[:, 1] <= bounds[3]))] = np.nan
        out[name] = {"px": px, "src": np.where(np.isfinite(xy).all(1), src, SRC_NONE), "xy": xy}
    return out


def camera_centre(H: np.ndarray, size: tuple[int, int]) -> tuple[float, np.ndarray]:
    """(focal length in pixels, camera position (3,) in court metres, z up) from one court->image homography,
    assuming square pixels and the principal point at the image centre; size = (width, height).
    (nan, nans) where the homography admits no such camera. One homography fixes the focal length poorly when the
    view is nearly fronto-parallel in one court direction, so use the median over many frames, as a rough figure."""
    G = np.array([[1, 0, -size[0] / 2], [0, 1, -size[1] / 2], [0, 0, 1.0]]) @ np.asarray(H, float)
    h1, h2, h3 = G[:, 0], G[:, 1], G[:, 2]
    with np.errstate(all="ignore"):
        f2 = -(h1[0] * h2[0] + h1[1] * h2[1]) / (h1[2] * h2[2])
    if not (np.isfinite(f2) and f2 > 0):
        return float("nan"), np.full(3, np.nan)
    f = float(np.sqrt(f2)); Ki = np.diag([1 / f, 1 / f, 1.0])
    r1, r2, t = Ki @ h1, Ki @ h2, Ki @ h3
    s = 1.0 / np.sqrt(np.linalg.norm(r1) * np.linalg.norm(r2))
    R = np.column_stack([r1 * s, r2 * s, np.cross(r1 * s, r2 * s)])
    c = -R.T @ (t * s)
    return f, (c if c[2] >= 0 else c * [1, 1, -1])  # the two signs of the homography mirror the camera through the floor


# ---------- standing stretches chosen without the point under test

def camera_residual(frames: np.ndarray, pts: np.ndarray, cams: np.ndarray) -> np.ndarray:
    """Motion (T, 2) of an image point between consecutive frames after removing the camera's own motion:
    pts[t] - A_t(pts[t - 1]), where cams[f] (6,) is the 2x3 affine that maps frame f - 1 to frame f (row of nan at
    a cut). nan on the first sample and wherever the frames are not consecutive or anything is missing."""
    frames = np.asarray(frames, int); pts = np.asarray(pts, float)
    out = np.full((len(frames), 2), np.nan)
    if len(frames) < 2:
        return out
    ok = (np.diff(frames) == 1) & (frames[1:] < len(cams))
    A = np.full((len(frames) - 1, 2, 3), np.nan); A[ok] = np.asarray(cams, float)[frames[1:][ok]].reshape(-1, 2, 3)
    out[1:] = pts[1:] - (np.einsum("tij,tj->ti", A[:, :, :2], pts[:-1]) + A[:, :, 2])
    return out


def court_steps(frames: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """Frame-to-frame displacement (T, 2) of a court position; nan on the first sample and across frame gaps."""
    frames = np.asarray(frames, int); xy = np.asarray(xy, float)
    out = np.full((len(frames), 2), np.nan)
    if len(frames) > 1:
        out[1:] = np.where((np.diff(frames) == 1)[:, None], np.diff(xy, axis=0), np.nan)
    return out


def net_speed(steps: np.ndarray, k: int = 30, fps: float = FPS) -> np.ndarray:
    """Speed (T,) of the net displacement over a centred window of k steps (k even): |sum of steps t-k/2+1 ..
    t+k/2| / (k / fps). nan where any step of the window is missing. Back-and-forth jitter cancels in the sum, so
    this reads how far the point really went, not how noisy it is."""
    steps = np.asarray(steps, float); T = len(steps); h = k // 2
    out = np.full(T, np.nan)
    if T <= 2 * h:
        return out
    bad = np.cumsum(np.r_[0, (~np.isfinite(steps).all(1)).astype(int)])
    c = np.cumsum(np.vstack([np.zeros((1, 2)), np.nan_to_num(steps)]), 0)
    i = np.arange(h, T - h)
    d = c[i + h + 1] - c[i - h + 1]
    out[i] = np.where((bad[i + h + 1] - bad[i - h + 1]) == 0, np.hypot(d[:, 0], d[:, 1]) / (2 * h / fps), np.nan)
    return out


def slow_runs(speed: np.ndarray, max_mps: float, min_len: int = 45) -> list[slice]:
    """Runs of at least min_len consecutive samples whose speed is finite and below max_mps."""
    with np.errstate(invalid="ignore"):
        hit = np.asarray(speed) < max_mps
    edge = np.diff(np.r_[0, hit.astype(np.int8), 0])
    return [slice(int(a), int(b)) for a, b in zip(np.flatnonzero(edge == 1), np.flatnonzero(edge == -1)) if b - a >= min_len]


def hip_steps_m(frames: np.ndarray, kp: np.ndarray, conf: np.ndarray, cams: np.ndarray, J: np.ndarray, min_conf: float = HIP_MIN_CONF) -> np.ndarray:
    """Frame-to-frame motion (T, 2) of the hip midpoint, camera motion removed, read in floor metres through the
    local image-to-court Jacobian J (T, 2, 2). The Jacobian only needs the player's rough place on the floor, so
    this does not depend on which ground point is used; an up-and-down hip reads as motion in depth, which makes
    the rule stricter, not looser."""
    hip = joint_midpoint(kp, conf, (params.L_HIP, params.R_HIP), min_conf)
    return np.einsum("tij,tj->ti", np.asarray(J, float), camera_residual(frames, hip, cams))


# ---------- noise and smoothing on shared pieces

def detrended(xy: np.ndarray, k: int = 45) -> np.ndarray:
    """xy (T, 2) minus its centred k-sample average (nan samples ignored in the average; nan where fewer than half
    of the window is there or the window leaves the series). What is left is the fast jitter."""
    xy = np.asarray(xy, float); T = len(xy); h = k // 2
    out = np.full((T, 2), np.nan)
    if T < k:
        return out
    ok = np.isfinite(xy).all(1)
    num = np.cumsum(np.vstack([np.zeros((1, 2)), np.where(ok[:, None], xy, 0.0)]), 0); den = np.cumsum(np.r_[0, ok.astype(int)])
    i = np.arange(h, T - h); n = den[i + h + 1] - den[i - h]
    with np.errstate(all="ignore"):
        mean = (num[i + h + 1] - num[i - h]) / n[:, None]
    out[i] = np.where((ok[i] & (n >= h + 1))[:, None], xy[i] - mean, np.nan)
    return out


def shared_pieces(frames: np.ndarray, xys: list[np.ndarray], max_step_m: float = 1.0, min_len: int = 5) -> list[slice]:
    """Pieces of a track on which every given position series may be smoothed as one: all of them finite, frames
    consecutive, and no single-frame step above max_step_m in any of them (kinematics.split_segments, intersected)."""
    frames = np.asarray(frames, int); T = len(frames)
    cut = np.zeros(T, bool); ok = np.ones(T, bool)
    if T:
        cut[0] = True
    for xy in xys:
        xy = np.asarray(xy, float); ok &= np.isfinite(xy).all(1)
        with np.errstate(invalid="ignore"):
            cut[1:] |= np.hypot(*np.diff(xy, axis=0).T) > max_step_m
    cut[1:] |= (np.diff(frames) != 1) | ~ok[1:] | ~ok[:-1]
    piece = np.cumsum(cut); out = []
    for g in np.unique(piece[ok]):
        i = np.flatnonzero((piece == g) & ok)
        if len(i) >= min_len:
            out.append(slice(int(i[0]), int(i[-1]) + 1))
    return out


def smooth_on_pieces(xy: np.ndarray, R: np.ndarray, pieces: list[slice], model: str, q: float, fps: float = FPS) -> dict:
    """RTS-smoothed speed and acceleration of one position series on given pieces; nan outside them. A nan sample
    inside a piece is a missing measurement (the "ankle" point between its confident frames), so all three ground
    points can be smoothed on the very same pieces. R (T, 2, 2) measurement covariance per sample.
    Returns speed_mps, accel_mps2 (|tangential|, as kinematics.smooth_track reports it) and accel_vec_mps2
    (length of the acceleration vector, which does not shrink at low speed)."""
    xy = np.asarray(xy, float); T = len(xy)
    sp, at, av = (np.full(T, np.nan) for _ in range(3))
    for s in pieces:
        if not np.isfinite(xy[s]).all(1).any():
            continue
        m, _ = kin.rts_smooth(xy[s], np.asarray(R, float)[s], 1.0 / fps, model, q)
        v = m[:, 2:4]; a = m[:, 4:6] if model == "ca" else np.gradient(v, 1.0 / fps, axis=0)
        sp[s], at[s], av[s] = np.hypot(v[:, 0], v[:, 1]), np.abs(kin.tangential_accel(v, a)), np.hypot(a[:, 0], a[:, 1])
    return {"speed_mps": sp, "accel_mps2": at, "accel_vec_mps2": av}


# ---------- intervals over segments

def pooled_percentile(groups: list[np.ndarray], q: float = 95.0) -> float:
    """Percentile q of all finite values of all groups pooled; nan when there are none."""
    v = np.concatenate([np.asarray(g, float).ravel() for g in groups]) if groups else np.zeros(0)
    v = v[np.isfinite(v)]
    return float(np.percentile(v, q)) if len(v) else float("nan")


def bootstrap_segments(groups: list[np.ndarray], q: float = 95.0, n_boot: int = 2000, seed: int = 0,
                       other: list[np.ndarray] | None = None) -> dict:
    """Pooled percentile q over segments with a 95% bootstrap interval that resamples whole segments (frames of a
    segment are not independent). With `other` (the same segments, another method) it also gives the paired
    difference groups - other and the share of resamples where it is below zero.
    Segments without a finite value are dropped (from both, when paired). n = segments used."""
    keep = [i for i, g in enumerate(groups) if np.isfinite(g).any() and (other is None or np.isfinite(other[i]).any())]
    G = [np.asarray(groups[i], float)[np.isfinite(groups[i])] for i in keep]
    out = {"n_segments": len(G), "n_frames": int(sum(len(g) for g in G)), "value": pooled_percentile(G, q), "ci95": [float("nan")] * 2}
    O = None if other is None else [np.asarray(other[i], float)[np.isfinite(other[i])] for i in keep]
    if O is not None:
        out["other_value"] = pooled_percentile(O, q); out["difference"] = out["value"] - out["other_value"]
        out["difference_ci95"] = [float("nan")] * 2; out["share_of_resamples_below_zero"] = float("nan")
    if len(G) < 2:
        return out
    rng = np.random.default_rng(seed); vals, diffs = [], []
    for _ in range(n_boot):
        pick = rng.integers(0, len(G), len(G))
        vals.append(pooled_percentile([G[i] for i in pick], q))
        if O is not None:
            diffs.append(vals[-1] - pooled_percentile([O[i] for i in pick], q))
    out["ci95"] = [float(x) for x in np.percentile(vals, [2.5, 97.5])]
    if O is not None:
        out["difference_ci95"] = [float(x) for x in np.percentile(diffs, [2.5, 97.5])]
        out["share_of_resamples_below_zero"] = float(np.mean(np.array(diffs) < 0))
    return out
