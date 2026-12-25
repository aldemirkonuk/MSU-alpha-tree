"""Fixed-centre pan-tilt-zoom camera model for a broadcast main camera (layer L1, primary method of docs/build/ARCHITECTURE.md).

The main camera sits at one fixed point C (court metres) and only pans, tilts and zooms, so every frame needs three numbers
(pan, tilt, focal length) instead of the eight of a free homography. Court plane z = 0; the court frame's z axis points
DOWN relative to the camera (the camera has C_z < 0), which is what the decomposition of well-registered frames returns.
Principal point at the image centre; square pixels; no distortion (a distortion term is a later addition).

Decision record results/vision/decisions/02-court-registration.md makes this the registration model: one centre per game
solved jointly from clicked frames (solve_centre), then three numbers per frame fitted to point matches (fit_points), the
matches coming from clicked keyframes of the same game (match_sift, fit_from_keyframe). Line pixels fit nothing here.
The per-game procedure with its 6 px gate is solve_game; every frame of a clip is registered by SequenceRegistrar (matches to
keyframes through a swappable matcher, MATCHERS), with the record's runtime score: the disagreement in metres over the
visible floor between the fits from two different keyframes. A frame is accepted only when EVERY pair of its keyframe
sources agrees within the limit (the stream owner's call of 2026-12-25); the score of the two sources with the most
inliers is kept as a reported extra.

Two named modes register a clip (MODES). "every_frame" is SequenceRegistrar as described above: every frame is matched
to every keyframe. "anchored" (AnchoredRegistrar) does that only at ANCHORS, every anchor_every-th frame and whenever a
cheap per-frame check fails, and carries the camera between anchors from frame to frame with sparse optical flow on
background points: consecutive pictures of a camera that only rotates and zooms differ by a change of pan, tilt and focal
length, which flow_camera fits with the centre fixed and RANSAC against moving players. Tested on rendered clips only.
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares

PP = (640.0, 360.0)
GATE_PX = 6.0            # a clicked frame the game's common centre fits worse than this is not the main camera (or is misclicked)
MIN_INLIERS = 15         # a (frame, keyframe) pair counts as matched with at least this many RANSAC inliers ...
MAX_MATCH_RMS_PX = 3.0   # ... that the three-number camera model also fits this well
BOTTOM_CUT = 0.82        # rows below this share of the picture hold the score graphic (as in court.line_mask)
STATIC_PX = 1.5          # a match that did not move between two pictures of different views is a broadcast graphic
MIN_SPREAD_SHARE = 0.025 # sequence only: inliers that cover less of the picture than this (a logo, one board) fix no camera;
#                          0.025 is an evenly filled box of 4% of the picture (spread_share).
#                          Provisional: set on synthetic clips, not fitted on any real clip.
ACCEPT_PAIRS = ("all", "top2")  # sequence only: which pairs of sources must agree within ACCEPT_M; "all" is the default
ACCEPT_M = 0.30          # sequence only: largest runtime score of an accepted frame. Provisional (the size of R-CG-03's median
#                          line); the acceptance test of record 02 has not been run, so this threshold is not validated.
MODES = ("every_frame", "anchored")   # how a clip is registered; "every_frame" is the mode of record 02's first runs and the default
# Settings of the "anchored" mode. All provisional: chosen on rendered clips, not fitted on any real clip.
ANCHOR_EVERY = 15        # frames from one scheduled anchor to the next (0.5 s at 30 fps)
FLOW_MAX_POINTS = 400    # background corners followed from frame to frame
FLOW_REFILL_POINTS = 200 # fewer followed points than this: corners are detected afresh in the present frame
FLOW_QUALITY = 0.01      # corner quality of cv2.goodFeaturesToTrack
FLOW_MIN_DISTANCE_PX = 12.0   # smallest distance between two corners, in full-size pixels
FLOW_WIN = 21            # Lucas-Kanade window (pixels of the picture the flow runs on)
FLOW_LEVELS = 4          # pyramid levels above the picture itself: what decides how many pixels per frame the flow can follow
#                          (rendered clips, full size: no failed check up to 79 px per frame with 4, up to 63 with 3)
FLOW_RANSAC_PX = 2.0     # a followed point is an inlier of the pan, tilt and zoom change within this many pixels
FLOW_HYPOTHESES = 64     # two-point hypotheses tried by flow_camera
FLOW_TIGHT = 3.0         # after the first refit the inlier gate is this many times the median inlier residual ...
FLOW_TIGHT_MIN_PX = 0.5  # ... but at least this and at most FLOW_RANSAC_PX. Slow movers that slip under the wide gate are what
#                          made the chain drift on rendered clips (2 to 5 cm in 29 frames without it, 1 to 3 mm with it)
FLOW_MIN_INLIERS = 30    # check: at least this many flow inliers ...
FLOW_MIN_SHARE = 0.5     # ... that are at least this share of the points followed (lost points count against it)
ANCHOR_CHECK_POINTS = 200     # at most this many of the anchor's inlier points are looked up again in each later frame
ANCHOR_FB_PX = 1.0       # an anchor point counts as found again when tracking it there and back ends within this many pixels
#                          (pixels of the picture the flow runs on, as FLOW_WIN: at flow_scale 0.5 that is 2 full-size pixels)
ANCHOR_REPROJ_MAX_PX = MAX_MATCH_RMS_PX   # check: median distance between where the carried camera puts the anchor's
#                          points and where they are found again; the pixel residual the matched rule allows a source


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


# ------------------------------------------------------------------ point matches (decision record 02, first step)
def project(C: np.ndarray, pan: float, tilt: float, f: float, X: np.ndarray, pp=PP) -> np.ndarray:
    """World points (N x 2 on the floor, or N x 3) -> pixels for the upright camera at C; points behind it give NaN."""
    X = np.asarray(X, float)
    if X.shape[1] == 2:
        X = np.hstack([X, np.zeros((len(X), 1))])
    p = (X - np.asarray(C, float)) @ rotation(pan, tilt).T
    z = np.where(p[:, 2] > 1e-9, p[:, 2], np.nan)
    return np.stack([pp[0] + f * p[:, 0] / z, pp[1] + f * p[:, 1] / z], 1)


def rays(pan: float, tilt: float, f: float, px: np.ndarray, pp=PP) -> np.ndarray:
    """Unit world directions of pixels seen by a camera with these angles and focal length (no centre needed: a camera
    that only rotates sees the same ray for the same scene point, which is what carries a keyframe's fit to a new frame)."""
    px = np.asarray(px, float)
    d = np.stack([(px[:, 0] - pp[0]) / f, (px[:, 1] - pp[1]) / f, np.ones(len(px))], 1) @ rotation(pan, tilt)
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def _aim(C: np.ndarray, X: np.ndarray, img: np.ndarray, pp=PP) -> tuple[float, float, float]:
    """Closed-form start for fit_points: focal length from pixel distance over angle of point pairs, then pan and tilt
    that put the mean direction on the mean pixel."""
    d = X - C; d = d / np.linalg.norm(d, axis=1, keepdims=True)
    i, j = np.triu_indices(len(d), 1)
    ang = np.arccos(np.clip((d[i] * d[j]).sum(1), -1, 1)); pix = np.linalg.norm(img[i] - img[j], axis=1)
    ok = ang > 1e-6
    f = float(np.clip(np.median(pix[ok] / ang[ok]), 200.0, 2e4)) if ok.any() else 2000.0
    m = d.mean(0); m /= np.linalg.norm(m)
    pan, tilt = np.arctan2(m[1], m[0]), np.arcsin(np.clip(m[2], -1, 1))
    u, v = img.mean(0)
    return float(pan - np.arctan((u - pp[0]) / f) / max(np.cos(tilt), 0.2)), float(tilt - np.arctan((v - pp[1]) / f)), f


def fit_points(C: np.ndarray, world_pts: np.ndarray, img_pts: np.ndarray, x0: tuple[float, float, float] | None = None,
               loss: str = "linear", f_scale: float = 2.0, pp=PP) -> tuple[float, float, float, float]:
    """Pan, tilt and focal length of the camera at the known centre C that best put world points on their pixels
    (>= 2 matches; court points N x 2 or world points N x 3). Returns (pan, tilt, f, rms pixel residual).

    Three unknowns per frame against the eight of a free homography: with 4 to 6 clicks a homography has almost no
    redundancy and swings outside the clicked area, the fixed-centre fit cannot."""
    C = np.asarray(C, float); X = np.asarray(world_pts, float); img = np.asarray(img_pts, float)
    if len(X) < 2 or len(X) != len(img) or not (np.isfinite(X).all() and np.isfinite(img).all()):
        raise ValueError("fit_points needs at least 2 finite matches, one pixel per point (one match leaves the focal length free)")
    if X.shape[1] == 2:
        X = np.hstack([X, np.zeros((len(X), 1))])
    p0 = x0 if x0 is not None else _aim(C, X, img, pp)

    def res(x):
        return np.nan_to_num((project(C, x[0], x[1], np.exp(x[2]), X, pp) - img).ravel(), nan=1e4)
    sol = least_squares(res, [p0[0], p0[1], np.log(p0[2])], loss=loss, f_scale=f_scale, x_scale=[0.01, 0.01, 0.05])
    r = res(sol.x)
    return float(sol.x[0]), float(sol.x[1]), float(np.exp(sol.x[2])), float(np.sqrt(np.mean(r ** 2)))


def _dlt(X: np.ndarray, img: np.ndarray) -> np.ndarray:
    """Least-squares homography floor -> pixels (normalised direct linear transform), >= 4 points."""
    def norm(p):
        m, s = p.mean(0), max(p.std(), 1e-9)
        return np.array([[1 / s, 0, -m[0] / s], [0, 1 / s, -m[1] / s], [0, 0, 1.0]])
    Tx, Ti = norm(X), norm(img)
    a = np.hstack([X, np.ones((len(X), 1))]) @ Tx.T; b = np.hstack([img, np.ones((len(img), 1))]) @ Ti.T
    A = np.vstack([np.hstack([a, np.zeros_like(a), -b[:, :1] * a]), np.hstack([np.zeros_like(a), a, -b[:, 1:2] * a])])
    H = np.linalg.inv(Ti) @ np.linalg.svd(A)[2][-1].reshape(3, 3) @ Tx
    return H / H[2, 2]


def fit_camera(court_pts: np.ndarray, img_pts: np.ndarray, min_height: float = 1.0, pp=PP):
    """Full camera of ONE frame from >= 4 floor points: centre, pan, tilt, focal length (zero roll, square pixels), with the
    centre held above the floor (C_z <= -min_height; z points down). Returns (C, pan, tilt, f, rms px) or None.

    Used only to start solve_centre and to tell a mirrored point naming from the true one: a mirrored floor is the view
    from below the floor, so it cannot be fitted by a camera above it. One frame fixes the depth of C poorly."""
    X = np.asarray(court_pts, float); img = np.asarray(img_pts, float)
    if len(X) < 4:
        return None
    starts = []
    d = decompose(_dlt(X, img), pp)
    if d is not None and d[1][2] < 0:
        starts.append(d[1])
    mid = X.mean(0)
    starts += [np.array([mid[0] + sx * r, mid[1] + dy, -h]) for sx in (1, -1) for r, h in ((25.0, 8.0), (40.0, 12.0)) for dy in (-8.0, 8.0)]

    def res(x):
        return np.nan_to_num((project(x[:3], x[3], x[4], np.exp(x[5]), X, pp) - img).ravel(), nan=1e4)
    lo, hi = np.array([-200, -200, -60, -np.inf, -np.inf, 4.0]), np.array([200, 200, -min_height, np.inf, np.inf, 11.0])
    best = None
    for C0 in starts:
        C0 = np.clip(C0, lo[:3] + 0.1, hi[:3] - 0.1)
        pan, tilt, f, _ = fit_points(C0, X, img, pp=pp)
        sol = least_squares(res, [*C0, pan, tilt, np.clip(np.log(f), 4.1, 10.9)], bounds=(lo, hi),
                            x_scale=[1, 1, 1, 0.01, 0.01, 0.05])
        rms = float(np.sqrt(np.mean(sol.fun ** 2)))
        if best is None or rms < best[4] - 1e-9:
            best = (sol.x[:3].copy(), float(sol.x[3]), float(sol.x[4]), float(np.exp(sol.x[5])), rms)
    return best


def solve_centre(frames: list[tuple[np.ndarray, np.ndarray]], C0: np.ndarray | None = None, min_height: float = 1.0, pp=PP):
    """One camera centre for a game from several clicked frames: joint least squares over C and each frame's pan, tilt and
    focal length on the pixel positions of the clicked floor points. frames: [(court N x 2, pixels N x 2), ...], each
    with >= 2 points, at least 4 points in one of them. Returns (C, params n x 3 as pan, tilt, f, rms px).

    Why joint: a single frame trades distance against focal length; frames at different pan and zoom share one centre and
    pin it down together. Start: C0, or the median of the single-frame centres (fit_camera) of the frames with >= 4 points."""
    fr = [(np.asarray(X, float), np.asarray(i, float)) for X, i in frames]
    if C0 is None:
        one = [c for c in (fit_camera(X, i, min_height, pp) for X, i in fr if len(X) >= 4) if c is not None]
        if not one:
            raise ValueError("solve_centre needs a start centre or a frame with at least 4 points")
        C0 = np.median([c[0] for c in one], axis=0)
    C0 = np.array([C0[0], C0[1], min(C0[2], -min_height - 0.1)])
    x0 = np.concatenate([C0] + [[p, t, np.log(f)] for p, t, f, _ in (fit_points(C0, X, i, pp=pp) for X, i in fr)])

    def res(x):
        return np.nan_to_num(np.concatenate([(project(x[:3], *x[3 + 3 * k:5 + 3 * k], np.exp(x[5 + 3 * k]), X, pp) - i).ravel()
                                             for k, (X, i) in enumerate(fr)]), nan=1e4)
    lo = np.full(len(x0), -np.inf); hi = np.full(len(x0), np.inf); hi[2] = -min_height
    sol = least_squares(res, x0, bounds=(lo, hi), x_scale=np.concatenate([[1, 1, 1]] + [[0.01, 0.01, 0.05]] * len(fr)))
    par = sol.x[3:].reshape(-1, 3).copy(); par[:, 2] = np.exp(par[:, 2])
    return sol.x[:3].copy(), par, float(np.sqrt(np.mean(sol.fun ** 2)))


class NoCommonCentre(ValueError):
    """Fewer than two clicked frames of a game agree on one camera centre."""


# ------------------------------------------------------------------ clicked landmark names (anchor page)
def landmarks(c: dict, end: str = "near", s_ft: int = 1, s_base: int = 1) -> dict[str, tuple[float, float]]:
    """Court metres of the anchor page's six point names for one reading of the names. The page cannot say which lane
    side its "A" is, and it asks that separately for the free-throw line ends (s_ft) and for the lane corners on the end
    line (s_base): the two pairs are independent. end "far" is the same key at the other basket (the floor turned by
    180 degrees about its centre, not mirrored). c: court block of rules_edition.yaml (court.court_block())."""
    lw, ft, e0, arc, div = c["lane_half_width_m"], c["free_throw_line_far_edge_y_m"], c["end_line_y_m"], c["three_point_arc_m"], c["division_line_centre_y_m"]
    near = {"FT_end_A": (-s_ft * lw, ft), "FT_end_B": (s_ft * lw, ft), "FT_circle_top": (0.0, ft + lw), "Arc_axis": (0.0, arc),
            "Base_corner_A": (-s_base * lw, e0), "Base_corner_B": (s_base * lw, e0)}
    return near if end == "near" else {k: (-x, 2 * div - y) for k, (x, y) in near.items()}


def resolve_names(clicks: dict[str, tuple[float, float]], c: dict, C: np.ndarray | None = None, camera_side: int = 1, pp=PP):
    """Pick the reading of the clicked names (end, s_ft, s_base) that a real camera can have seen; None under 4 usable points
    without a centre (3 with one).

    Without a centre: each reading of the two name pairs gets its own single-frame camera above the floor (fit_camera); the
    lowest pixel residual wins. The basket end cannot be told from one frame (both ends look alike from opposite sides),
    so it follows the convention that the main camera stands at x of sign camera_side. With the game's centre C all eight
    readings are fitted with three unknowns each (fit_points), which also decides the end.
    Returns end, s_ft, s_base, names, court (N x 2), img (N x 2), pan, tilt, f, C, rms_px and runner_up_px (the residual of
    the best OTHER reading: close to rms_px means the clicks do not decide the naming)."""
    div = c["division_line_centre_y_m"]
    names = [k for k in clicks if k in landmarks(c) and np.isfinite(np.asarray(clicks[k], float)).all()]
    img = np.array([clicks[k] for k in names], float)
    if len(names) < (4 if C is None else 3):
        return None
    ft_opts = (1, -1) if any(k.startswith("FT_end") for k in names) else (1,)
    base_opts = (1, -1) if any(k.startswith("Base_corner") for k in names) else (1,)
    cands = []
    for end in (("near",) if C is None else ("near", "far")):
        for s_ft in ft_opts:
            for s_base in base_opts:
                L = landmarks(c, end, s_ft, s_base); X = np.array([L[k] for k in names]); seen = end
                if C is None:
                    fit = fit_camera(X, img, pp=pp)
                    if fit is None:
                        continue
                    Cf, pan, tilt, f, rms = fit
                    if np.sign(Cf[0]) == -camera_side:  # same picture from the other side of the floor: it is the other basket
                        seen, X = "far", np.stack([-X[:, 0], 2 * div - X[:, 1]], 1)
                        Cf, pan = np.array([-Cf[0], 2 * div - Cf[1], Cf[2]]), pan + np.pi
                else:
                    Cf = np.asarray(C, float); pan, tilt, f, rms = fit_points(Cf, X, img, pp=pp)
                cands.append({"end": seen, "s_ft": s_ft, "s_base": s_base, "names": names, "court": X, "img": img, "pan": pan, "tilt": tilt,
                              "f": f, "C": Cf, "rms_px": rms})
    if not cands:
        return None
    cands.sort(key=lambda d: d["rms_px"])
    return {**cands[0], "runner_up_px": cands[1]["rms_px"] if len(cands) > 1 else float("nan")}


def solve_game(clicks: dict[str, dict], c: dict, gate_px: float = GATE_PX) -> dict:
    """Names, one centre and every frame's fit for one game (one arena, one main camera) from its clicked frames
    {frame: {point name: (u, v)}}. The frame the common centre fits worst is dropped as "not this camera" while that fit is
    above gate_px, and the centre solved again. Returns C, frames {name: resolved fit}, dropped [(name, rms px,
    single-frame camera height m)], few (frames with 3 points, fitted after the centre and not used for it), single (each
    kept frame's own single-frame reading). Raises NoCommonCentre when fewer than 2 frames are left."""
    first = {k: r for k, r in ((k, resolve_names(v, c)) for k, v in clicks.items()) if r is not None}
    use, dropped = dict(first), []
    while True:
        if len(use) < 2:
            raise NoCommonCentre("fewer than 2 frames agree on one camera centre")
        C, _, _ = solve_centre([(r["court"], r["img"]) for r in use.values()])
        fits = {k: resolve_names(clicks[k], c, C=C) for k in use}
        worst = max(fits, key=lambda k: fits[k]["rms_px"])
        if fits[worst]["rms_px"] <= gate_px:
            break
        dropped.append((worst, round(fits[worst]["rms_px"], 1), round(-float(first[worst]["C"][2]), 1)))
        del use[worst]
    C, _, _ = solve_centre([(r["court"], r["img"]) for r in fits.values()], C0=C)  # once more with the names the centre chose
    fits = {k: resolve_names(clicks[k], c, C=C) for k in fits}
    few = {k: r for k, r in ((k, resolve_names(v, c, C=C)) for k, v in clicks.items() if k not in first) if r is not None and r["rms_px"] <= gate_px}
    return {"C": C, "frames": fits, "few": few, "dropped": dropped, "single": {k: first[k] for k in fits}}


# ------------------------------------------------------------------ keyframe matching (decision record 02, item 4)
class SiftMatcher:
    """SIFT features with Lowe's ratio test in both directions. The matcher interface of the sequence registration is these
    two methods: features(gray, mask) -> anything the same matcher's match() understands, and match(a, b) -> matched pixels
    (N x 2 in a, N x 2 in b). A stronger matcher (learned features, a dense matcher that keeps the picture as its
    'features') is one more class with these two methods and an entry in MATCHERS; nothing else changes."""
    name = "sift"

    def __init__(self, n_features: int = 4000, ratio: float = 0.75):
        import cv2
        self._sift = cv2.SIFT_create(nfeatures=n_features); self._bf = cv2.BFMatcher(cv2.NORM_L2); self.ratio = ratio

    def features(self, gray: np.ndarray, mask: np.ndarray | None = None):
        k, d = self._sift.detectAndCompute(gray, mask)
        return np.array([p.pt for p in k], float).reshape(-1, 2), d

    def match(self, a, b) -> tuple[np.ndarray, np.ndarray]:
        (pa, da), (pb, db) = a, b
        if da is None or db is None or len(pa) < 2 or len(pb) < 2:
            return np.zeros((0, 2)), np.zeros((0, 2))
        fwd = {m.queryIdx: m.trainIdx for m, n in self._bf.knnMatch(da, db, k=2) if m.distance < self.ratio * n.distance}
        # The backward test is asked only for the features of b that some feature of a chose: a brute-force neighbour
        # search answers each query row on its own, so these rows get the answers the search over all of b gave them,
        # and no other row of b can be part of a kept pair. Same matches, in the same order, for less work.
        tgt = sorted(set(fwd.values()))
        back = {tgt[m.queryIdx]: m.trainIdx for m, n in (self._bf.knnMatch(db[tgt], da, k=2) if tgt else ()) if m.distance < self.ratio * n.distance}
        keep = [(i, j) for i, j in fwd.items() if back.get(j) == i]
        return pa[[i for i, _ in keep]].reshape(-1, 2), pb[[j for _, j in keep]].reshape(-1, 2)


MATCHERS = {"sift": SiftMatcher}


class ScaledMatcher:
    """A matcher that takes its features from the picture shrunk by `scale` (0 < scale < 1) and reports them in the pixels
    of the full picture. A NAMED setting, never a default: fewer and coarser features change which keyframes match, so a
    run at a reduced scale is another run than one at full size and says so in its name (e.g. "sift@0.5")."""

    def __init__(self, inner, scale: float):
        if not 0.0 < float(scale) < 1.0:
            raise ValueError("ScaledMatcher is for a scale between 0 and 1; at scale 1 use the matcher itself")
        self.inner, self.scale = inner, float(scale); self.name = f"{getattr(inner, 'name', 'matcher')}@{self.scale:g}"

    def features(self, gray: np.ndarray, mask: np.ndarray | None = None):
        import cv2
        size = (max(1, int(round(gray.shape[1] * self.scale))), max(1, int(round(gray.shape[0] * self.scale))))
        small = cv2.resize(gray, size, interpolation=cv2.INTER_AREA)
        m = None if mask is None else cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST)
        px, d = self.inner.features(small, m)
        return np.asarray(px, float).reshape(-1, 2) * [gray.shape[1] / size[0], gray.shape[0] / size[1]], d

    def match(self, a, b):
        return self.inner.match(a, b)


def make_matcher(name: str = "sift", **kw):
    """A matcher by name; an unknown name is an error, not a silent fall back to SIFT."""
    if name not in MATCHERS:
        raise ValueError(f"unknown matcher {name!r}; known: {', '.join(sorted(MATCHERS))}")
    return MATCHERS[name](**kw)


def match_sift(gray_a: np.ndarray, gray_b: np.ndarray, mask_a: np.ndarray | None = None, mask_b: np.ndarray | None = None,
               ratio: float = 0.75, n_features: int = 4000) -> tuple[np.ndarray, np.ndarray]:
    """SIFT matches between two grey pictures that pass Lowe's ratio test in both directions. Returns pixels (N x 2, N x 2)."""
    m = SiftMatcher(n_features, ratio)
    return m.match(m.features(gray_a, mask_a), m.features(gray_b, mask_b))


def _keyframe_inliers(px_new: np.ndarray, px_key: np.ndarray, key: tuple[float, float, float], ransac_px: float = 3.0, pp=PP):
    """fit_from_keyframe with the inlier mask instead of its count: (pan, tilt, f, mask, rms px) or None."""
    import cv2
    a = np.asarray(px_new, float); b = np.asarray(px_key, float)
    if len(a) < 8:
        return None
    _, inl = cv2.findHomography(b, a, cv2.RANSAC, ransac_px)
    if inl is None or int(inl.sum()) < 8:
        return None
    k = inl.ravel().astype(bool)
    pan, tilt, f, rms = fit_points(np.zeros(3), rays(*key, b[k], pp), a[k], pp=pp)
    return pan, tilt, f, k, rms


def fit_from_keyframe(px_new: np.ndarray, px_key: np.ndarray, key: tuple[float, float, float], ransac_px: float = 3.0, pp=PP):
    """Pan, tilt and focal length of a new frame from pixel matches to a keyframe whose (pan, tilt, f) is known, same
    camera centre. Each keyframe pixel is a fixed world ray (rays()); the new frame's three numbers are fitted to put those
    rays on the matched pixels. Outliers (players, crowd, graphics) are removed first with a RANSAC homography, which a
    rotating camera obeys for the whole scene, not only the floor. Returns (pan, tilt, f, inliers, rms px) or None under 8 inliers."""
    r = _keyframe_inliers(px_new, px_key, key, ransac_px, pp)
    return None if r is None else (r[0], r[1], r[2], int(r[3].sum()), r[4])


def matched_fit(px_new: np.ndarray, px_key: np.ndarray, key: tuple[float, float, float], pp=PP):
    """The frozen 'matched' rule of record 02's first step for one (new frame, keyframe) pair: the fit of fit_from_keyframe
    when it has at least MIN_INLIERS inliers fitted within MAX_MATCH_RMS_PX, else None."""
    fit = fit_from_keyframe(px_new, px_key, key, pp=pp)
    return fit if fit is not None and fit[3] >= MIN_INLIERS and fit[4] <= MAX_MATCH_RMS_PX else None


# ------------------------------------------------------------------ every frame of a clip (decision record 02, next step)
def to_floor(C: np.ndarray, pan: float, tilt: float, f: float, px: np.ndarray, pp=PP) -> np.ndarray:
    """Floor points (N x 2, metres) seen at pixels by the camera at C; NaN for a pixel whose ray does not come down to the floor."""
    C = np.asarray(C, float); d = rays(pan, tilt, f, px, pp)
    t = -C[2] / np.where(d[:, 2] > 1e-9, d[:, 2], np.nan)
    return C[:2] + d[:, :2] * t[:, None]


def floor_pixels(C: np.ndarray, cam: tuple[float, float, float], c: dict, shape: tuple[int, int] = (720, 1280), n: tuple[int, int] = (16, 9),
                 margin: float = 1.0, pp=PP) -> np.ndarray:
    """The pixels of an n[0] x n[1] lattice over the picture that show the playing floor (court plus margin metres) for
    this camera: the 'visible floor' the runtime score is taken over. Returns M x 2 pixels, possibly none."""
    h, w = shape
    u, v = np.meshgrid((np.arange(n[0]) + 0.5) * w / n[0], (np.arange(n[1]) + 0.5) * h / n[1])
    px = np.stack([u.ravel(), v.ravel()], 1)
    X = to_floor(C, *cam, px, pp)
    with np.errstate(invalid="ignore"):
        on = np.isfinite(X).all(1) & (np.abs(X[:, 0]) <= c["sideline_x_m"] + margin) & (X[:, 1] >= c["end_line_y_m"] - margin) & (X[:, 1] <= c["far_end_line_y_m"] + margin)
    return px[on]


def disagreement_m(C: np.ndarray, cam_a: tuple[float, float, float], cam_b: tuple[float, float, float], px: np.ndarray, pp=PP) -> float:
    """Mean distance in metres between the floor points two cameras at the same centre give the same pixels. NaN without
    pixels; inf when one camera does not see the floor at one of them (the two fits then disagree without bound)."""
    if len(px) == 0:
        return float("nan")
    d = np.linalg.norm(to_floor(C, *cam_a, px, pp) - to_floor(C, *cam_b, px, pp), axis=1)
    return float(d.mean()) if np.isfinite(d).all() else float("inf")


def spread_share(px: np.ndarray, shape: tuple[int, int]) -> float:
    """How much of the picture pixels cover: the box between their 10th and 90th percentiles in u and in v, as a share of
    the picture (0 under 3 points). Percentiles, not the hull: one stray inlier far from a logo must not make the logo 'wide'.
    Points spread evenly over the whole picture give 0.64."""
    px = np.asarray(px, float).reshape(-1, 2)
    if len(px) < 3:
        return 0.0
    lo, hi = np.percentile(px, [10, 90], axis=0)
    return float((hi[0] - lo[0]) * (hi[1] - lo[1]) / (shape[0] * shape[1]))


def keyframe_source(px_new: np.ndarray, px_key: np.ndarray, key: tuple[float, float, float], shape: tuple[int, int] = (720, 1280),
                    drop_static: bool = True, min_inliers: int = MIN_INLIERS, max_rms_px: float = MAX_MATCH_RMS_PX,
                    min_spread: float = MIN_SPREAD_SHARE, pp=PP) -> dict | None:
    """One keyframe as a SOURCE for a frame: the matched rule (min_inliers RANSAC inliers that the three-number model fits
    within max_rms_px) plus two guards a clip needs. (1) Matches that did not move (STATIC_PX) are broadcast graphics when
    the view changed, so they are left out whenever enough moving matches remain; if the moving matches alone give no fit
    (the frame IS the keyframe's view) all matches are used. (2) The inliers must cover min_spread of the picture (spread_share).
    Returns pan, tilt, f, inliers, rms_px, spread, px (inlier pixels in the frame) and rays (their world rays), or None."""
    a = np.asarray(px_new, float).reshape(-1, 2); b = np.asarray(px_key, float).reshape(-1, 2)
    tries = []
    if drop_static and len(a):
        moved = np.linalg.norm(a - b, axis=1) > STATIC_PX
        if min_inliers <= int(moved.sum()) < len(a):
            tries.append((a[moved], b[moved]))
    tries.append((a, b))
    for a_, b_ in tries:
        r = _keyframe_inliers(a_, b_, key, pp=pp)
        if r is None or int(r[3].sum()) < min_inliers or r[4] > max_rms_px or not (np.isfinite(r[2]) and 100.0 < r[2] < 5e4):
            continue
        spread = spread_share(a_[r[3]], shape)
        if spread < min_spread:
            continue
        return {"pan": r[0], "tilt": r[1], "f": r[2], "inliers": int(r[3].sum()), "rms_px": r[4], "spread": spread, "px": a_[r[3]], "rays": rays(*key, b_[r[3]], pp)}
    return None


class SequenceRegistrar:
    """Registers the frames of one clip, in order, against clicked keyframes of the same game (fixed centre C).

    Per frame (step): the frame's features are matched to the keyframes; each keyframe that passes keyframe_source is one
    SOURCE with its own pan, tilt and focal length; the frame's camera is one three-number fit to the inlier rays of all
    sources together, started at the previous frame's fit (the chain through time; the best source's fit is the start of
    the first frame and the fallback when the chained start ends above the matched rule's residual).
    Runtime score (record 02): the disagreement in metres over the visible floor between the fits of two sources:
    score_max_m is the largest over ALL pairs of sources, score_m that of the two sources with the most inliers (a
    reported extra). One source only: no score, not accepted. Acceptance (accept_pairs "all", the default, the stream
    owner's call of 2026-12-25): every pair must agree within accept_m, so one source that disagrees with any other
    unaccepts the frame (accepted is score_max_m <= accept_m). accepted_top_two says what the earlier rule, the top two
    sources alone, would have decided; accept_pairs "top2" makes that rule the acceptance again. Neither sees an error
    ALL keyframes share (a wrong camera centre, the same misclick): it moves no score at all.
    A frame no keyframe matches is carried from the previous registered frame by the same matching for at most
    max_chain frames (status 'chained': usable for continuity, never accepted, drift unbounded by anything measured here);
    after that it is 'lost'.
    keyframes: [{"name", "cam": (pan, tilt, f), "feat": matcher.features(...)}]. max_keyframes > 0 tries the keyframes
    nearest in viewing direction to the previous fit first and stops after that many once two sources are found (all are
    tried when there is no previous fit, and the search goes on past that many while fewer than two have matched). That
    early stop leaves keyframes untried, so "every pair agrees" could not be said of the frame: max_keyframes > 0 goes
    with accept_pairs "top2" only and is refused with "all"."""

    def __init__(self, C: np.ndarray, keyframes: list[dict], matcher, c: dict, shape: tuple[int, int] = (720, 1280), max_keyframes: int = 0,
                 max_chain: int = 30, accept_m: float = ACCEPT_M, pp=None, accept_pairs: str = "all"):
        if accept_pairs not in ACCEPT_PAIRS:
            raise ValueError(f"accept_pairs must be one of {ACCEPT_PAIRS}, not {accept_pairs!r}")
        self.accept_pairs = accept_pairs
        if int(max_keyframes) > 0 and accept_pairs == "all":  # a keyframe that was never tried cannot object to anything
            raise ValueError("max_keyframes > 0 stops the search before every keyframe is tried, so a frame could be accepted although an untried "
                             "keyframe disagrees; use it with accept_pairs='top2' only")
        names = [k["name"] for k in keyframes]
        if len(set(names)) != len(names):
            raise ValueError("keyframe names must be unique: the score needs two DIFFERENT keyframes")
        cams = [tuple(float(v) for v in k["cam"]) for k in keyframes]
        if any(len(cam) != 3 or not np.isfinite(cam).all() or cam[2] <= 0 for cam in cams):
            raise ValueError("every keyframe needs a finite pan, tilt and a positive focal length")
        if len(set(cams)) != len(cams):  # the same fit twice (one still under two names) would agree with itself and accept every frame
            raise ValueError("two keyframes carry the identical camera: the same fit under two names is one source, not two")
        self.C = np.asarray(C, float); self.keyframes = list(keyframes); self.matcher = matcher; self.c = c; self.shape = tuple(shape)
        self.max_keyframes = int(max_keyframes); self.max_chain = int(max_chain); self.accept_m = float(accept_m)
        self.pp = (shape[1] / 2.0, shape[0] / 2.0) if pp is None else pp
        self.prev_cam = None; self.prev_feat = None; self.chain = 0; self.n = 0

    def _order(self) -> list[dict]:
        if self.prev_cam is None or not self.max_keyframes:
            return self.keyframes
        axis = lambda cam: rotation(cam[0], cam[1])[2]
        a = axis(self.prev_cam)
        return sorted(self.keyframes, key=lambda k: -float(a @ axis(k["cam"])))

    def _from_keyframes(self, feat, index: int) -> tuple[dict, tuple | None, list[dict]]:
        """The keyframe part of one step: (row, camera or None when no keyframe matched, sources). The row is complete for
        a frame with a source except pan, tilt and f, which step() writes. Changes no state."""
        sources, tried = [], 0
        for k in self._order():
            if self.max_keyframes and self.prev_cam is not None and tried >= self.max_keyframes and len(sources) >= 2:
                break
            tried += 1
            s = keyframe_source(*self.matcher.match(feat, k["feat"]), k["cam"], self.shape, pp=self.pp)
            if s is not None:
                sources.append({**s, "keyframe": k["name"]})
        sources.sort(key=lambda s: -s["inliers"])
        row = {"frame": int(index), "status": "lost", "pan": None, "tilt": None, "f": None, "inliers": 0, "rms_px": None, "n_sources": len(sources),
               "keyframes": [{"keyframe": s["keyframe"], "inliers": s["inliers"], "rms_px": round(float(s["rms_px"]), 3), "pan": float(s["pan"]),
                              "tilt": float(s["tilt"]), "f": float(s["f"])} for s in sources],
               "score_m": None, "score_max_m": None, "accepted": False, "accepted_top_two": False, "chain": 0, "keyframes_tried": tried}
        if not sources:
            return row, None, sources
        R_, P_ = np.vstack([s["rays"] for s in sources]), np.vstack([s["px"] for s in sources])
        best = (sources[0]["pan"], sources[0]["tilt"], sources[0]["f"])
        fit = fit_points(np.zeros(3), R_, P_, x0=self.prev_cam or best, loss="soft_l1", f_scale=2.0, pp=self.pp)
        if self.prev_cam is not None and not fit[3] <= MAX_MATCH_RMS_PX:
            alt = fit_points(np.zeros(3), R_, P_, x0=best, loss="soft_l1", f_scale=2.0, pp=self.pp)
            fit = alt if alt[3] < fit[3] or not np.isfinite(fit[3]) else fit
        cam = fit[:3]
        row.update(status="keyframes", inliers=int(len(P_)), rms_px=round(float(fit[3]), 3))
        if len(sources) >= 2:
            row.update(self._score([(s["pan"], s["tilt"], s["f"]) for s in sources], cam))
        return row, cam, sources

    def _score(self, cams: list[tuple], cam: tuple) -> dict:
        """The runtime score of a frame with camera cam from its sources' cameras (most inliers first): score_m of the
        first two, score_max_m the largest over all pairs, and the two acceptance answers."""
        px = floor_pixels(self.C, cam, self.c, self.shape, pp=self.pp)
        d = [[disagreement_m(self.C, cams[i], cams[j], px, self.pp) for j in range(i + 1, len(cams))] for i in range(len(cams) - 1)]
        score, worst = d[0][0], max(v for r in d for v in r) if not any(np.isnan(v) for r in d for v in r) else float("nan")
        top_two, every = bool(np.isfinite(score) and score <= self.accept_m), bool(np.isfinite(worst) and worst <= self.accept_m)
        return dict(score_m=None if np.isnan(score) else score, score_max_m=None if np.isnan(worst) else worst,
                    accepted=every if self.accept_pairs == "all" else top_two, accepted_top_two=top_two)

    def step(self, feat, index: int | None = None) -> dict:
        index = self.n if index is None else index; self.n += 1
        row, cam, _ = self._from_keyframes(feat, index)
        if cam is not None:
            self.chain = 0
        elif self.prev_cam is not None and self.chain < self.max_chain:
            s = keyframe_source(*self.matcher.match(feat, self.prev_feat), self.prev_cam, self.shape, drop_static=False, pp=self.pp)
            if s is None:
                self.prev_cam = self.prev_feat = None
                return row
            cam = (s["pan"], s["tilt"], s["f"]); self.chain += 1
            row.update(status="chained", inliers=s["inliers"], rms_px=round(float(s["rms_px"]), 3), chain=self.chain)
        else:
            self.prev_cam = self.prev_feat = None
            return row
        row.update(pan=float(cam[0]), tilt=float(cam[1]), f=float(cam[2]))
        self.prev_cam, self.prev_feat = tuple(float(v) for v in cam), feat
        return row


# ------------------------------------------------------------------ the "anchored" mode: keyframes at anchors, flow between them
def background_points(gray: np.ndarray, mask: np.ndarray | None = None, max_points: int = FLOW_MAX_POINTS, quality: float = FLOW_QUALITY,
                      min_distance: float = FLOW_MIN_DISTANCE_PX) -> np.ndarray:
    """Corners worth following in a grey picture (Shi-Tomasi, cv2.goodFeaturesToTrack), none where mask is 0: N x 2 pixels,
    at most max_points, at least min_distance apart. The mask is what makes them BACKGROUND points: the score graphic and
    the boxes of detected people are masked by the caller."""
    import cv2
    p = cv2.goodFeaturesToTrack(gray, int(max_points), float(quality), float(min_distance), mask=mask)
    return np.zeros((0, 2)) if p is None else p.reshape(-1, 2).astype(float)


def lk_track(img_a: np.ndarray, img_b: np.ndarray, pts_a: np.ndarray, guess_b: np.ndarray | None = None, win: int = FLOW_WIN,
             levels: int = FLOW_LEVELS) -> tuple[np.ndarray, np.ndarray]:
    """Where the points of picture a are in picture b by pyramidal Lucas-Kanade flow: (N x 2 pixels in b, N booleans, False
    where the tracker lost the point). guess_b starts the search at given pixels of b instead of at the point's own place."""
    import cv2
    a = np.asarray(pts_a, np.float32).reshape(-1, 1, 2)
    if len(a) == 0:
        return np.zeros((0, 2)), np.zeros(0, bool)
    kw = dict(winSize=(int(win), int(win)), maxLevel=int(levels), criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    if guess_b is None:
        b, st, _ = cv2.calcOpticalFlowPyrLK(img_a, img_b, a, None, **kw)
    else:
        b, st, _ = cv2.calcOpticalFlowPyrLK(img_a, img_b, a, np.asarray(guess_b, np.float32).reshape(-1, 1, 2).copy(), flags=cv2.OPTFLOW_USE_INITIAL_FLOW, **kw)
    b = b.reshape(-1, 2).astype(float)
    return b, (st.ravel() == 1) & np.isfinite(b).all(1)


def lk_track_checked(img_a: np.ndarray, img_b: np.ndarray, pts_a: np.ndarray, guess_b: np.ndarray | None = None, fb_px: float = ANCHOR_FB_PX,
                     win: int = FLOW_WIN, levels: int = FLOW_LEVELS) -> tuple[np.ndarray, np.ndarray]:
    """lk_track with the there-and-back test: a point counts as found in b only when tracking it back from b ends within
    fb_px of where it started in a. Most points that are covered in b (an occluder, another shot) fail that test, not
    all: the tracker can settle on a stable wrong patch (about one covered point in six on painted textures). So what
    is built on found points must not trust each of them: the check takes their median, the drift fit is robust."""
    pa = np.asarray(pts_a, float).reshape(-1, 2)
    b, ok = lk_track(img_a, img_b, pa, guess_b, win, levels)
    if not ok.any():
        return b, ok
    back, ok2 = lk_track(img_b, img_a, b, pa, win, levels)
    return b, ok & ok2 & (np.linalg.norm(back - pa, axis=1) <= fb_px)


def project_many(x: np.ndarray, world_rays: np.ndarray, pp=PP) -> np.ndarray:
    """project() for H cameras at once, all at the origin: x is H x 3 rows of (pan, tilt, log f), world_rays N x 3 world
    directions. Returns H x N x 2 pixels, NaN for a ray behind a camera. The same numbers as project(zeros, pan, tilt,
    exp(log f), world_rays) row by row; written out so that RANSAC can score many cameras without a Python loop."""
    x = np.asarray(x, float).reshape(-1, 3); r = np.asarray(world_rays, float)
    cp, sp, ct, st, f = np.cos(x[:, 0:1]), np.sin(x[:, 0:1]), np.cos(x[:, 1:2]), np.sin(x[:, 1:2]), np.exp(x[:, 2:3])
    r0, r1, r2 = r[None, :, 0], r[None, :, 1], r[None, :, 2]
    u = -sp * r0 + cp * r1                                # along the camera's right axis
    v = -st * cp * r0 - st * sp * r1 + ct * r2            # down
    z = ct * cp * r0 + ct * sp * r1 + st * r2             # forward
    z = np.where(z > 1e-9, z, np.nan)
    return np.stack([pp[0] + f * u / z, pp[1] + f * v / z], -1)


def rays_camera(cam0: tuple[float, float, float], world_rays: np.ndarray, px: np.ndarray, ransac_px: float = FLOW_RANSAC_PX,
                n_hyp: int = FLOW_HYPOTHESES, rng=None, pp=PP, tight: float = FLOW_TIGHT):
    """The camera (pan, tilt, f) at the origin that puts world rays on pixels, robust against wrong pairs, from a start
    cam0 that is close (the previous frame's camera, or the camera being checked): a pure rotation and zoom away from
    it, three numbers, no translation, no free homography.
    RANSAC: each hypothesis is the change of pan, tilt and log f that two sampled pairs ask for (least squares on the
    projection linearised at cam0; the first hypothesis uses all pairs), it is scored on ALL pairs with the exact
    projection (truncated squared residual at ransac_px), and the best one is refitted to its inliers by least squares
    on the exact projection (Gauss-Newton to convergence). After a refit the inliers are taken again with a gate of
    tight times the median inlier residual (between FLOW_TIGHT_MIN_PX and ransac_px; tight = 0 keeps ransac_px), and
    the refit is repeated while the inlier set changes, at most three times: a point on a slowly moving player passes
    a gate of two pixels and would pull every frame's fit the same way.
    Returns (pan, tilt, f, inlier mask, rms px of the inliers), or None under 3 pairs or when no hypothesis has 3 inliers."""
    R0 = np.asarray(world_rays, float).reshape(-1, 3); b = np.asarray(px, float).reshape(-1, 2)
    n = len(R0)
    if n < 3 or len(b) != n or not (np.isfinite(R0).all() and np.isfinite(b).all()):
        return None
    x0 = np.array([cam0[0], cam0[1], np.log(cam0[2])])
    eps = 1e-6; steps = np.vstack([eps * np.eye(3), -eps * np.eye(3)])

    def resid(x):                                                                                      # H x 3 -> H x n pixel distances, inf behind the camera
        with np.errstate(invalid="ignore"):
            return np.nan_to_num(np.linalg.norm(project_many(x, R0, pp) - b, axis=2), nan=np.inf)

    def jac(x, keep):                                                                                  # (2k) x 3: pixels per unit of pan, tilt, log f
        P = project_many(x + steps, R0[keep], pp)
        return ((P[:3] - P[3:]) / (2 * eps)).transpose(1, 2, 0).reshape(-1, 3)

    every = np.ones(n, bool)
    a = project_many(x0, R0, pp)[0]
    if not np.isfinite(a).all():
        return None
    J = jac(x0, every).reshape(n, 2, 3); d = b - a
    rng = np.random.default_rng(0) if rng is None else rng
    i = rng.integers(0, n, n_hyp); j = (i + 1 + rng.integers(0, n - 1, n_hyp)) % n                      # two different pairs per hypothesis
    A = np.concatenate([J[i], J[j]], 1); y = np.concatenate([d[i], d[j]], 1)                            # h x 4 x 3, h x 4
    AtA = np.einsum("hki,hkj->hij", A, A) + 1e-9 * np.eye(3); Aty = np.einsum("hki,hk->hi", A, y)
    deltas = np.vstack([np.linalg.lstsq(J.reshape(-1, 3), d.ravel(), rcond=None)[0][None], np.linalg.solve(AtA, Aty[..., None])[..., 0]])
    deltas = deltas[np.isfinite(deltas).all(1) & (np.abs(deltas[:, 2]) < 2.0)]
    if len(deltas) == 0:
        return None
    res = resid(x0 + deltas)
    k = int(np.argmin((np.minimum(res, ransac_px) ** 2).sum(1)))                                       # the first of equal costs: deterministic
    x, inl = x0 + deltas[k], res[k] <= ransac_px
    for _ in range(3):
        if int(inl.sum()) < 3:
            return None
        for _ in range(20):                                                                            # Gauss-Newton on the inliers
            r = (project_many(x, R0[inl], pp)[0] - b[inl]).ravel()
            if not np.isfinite(r).all():
                return None
            dx = np.linalg.lstsq(jac(x, inl), -r, rcond=None)[0]
            x = x + dx
            if np.abs(dx).max() < 1e-11:
                break
        res1 = resid(x)[0]
        again = res1 <= float(np.clip(tight * np.median(res1[inl]), min(FLOW_TIGHT_MIN_PX, ransac_px), ransac_px)) if tight else res1 <= ransac_px
        if (again == inl).all():
            break
        inl = again
    if int(inl.sum()) < 3:
        return None
    return float(x[0]), float(x[1]), float(np.exp(x[2])), inl, float(np.sqrt(np.mean(resid(x)[0][inl] ** 2)))


def flow_camera(cam_prev: tuple[float, float, float], px_prev: np.ndarray, px_new: np.ndarray, ransac_px: float = FLOW_RANSAC_PX,
                n_hyp: int = FLOW_HYPOTHESES, rng=None, pp=PP, tight: float = FLOW_TIGHT):
    """The camera (pan, tilt, f) of a new frame from points followed out of the previous frame, whose camera is known.
    The centre is fixed, so each previous pixel is a world ray (rays) and the new camera is the three numbers that put
    those rays on the followed pixels (rays_camera: RANSAC against points on moving players, then an exact refit).
    Returns (pan, tilt, f, inlier mask, rms px of the inliers), or None under 3 points or when no hypothesis has 3 inliers."""
    a = np.asarray(px_prev, float).reshape(-1, 2); b = np.asarray(px_new, float).reshape(-1, 2)
    if len(a) < 3 or len(b) != len(a) or not (np.isfinite(a).all() and np.isfinite(b).all()):
        return None
    return rays_camera(cam_prev, rays(*cam_prev, a, pp), b, ransac_px, n_hyp, rng, pp, tight)


def carried_cameras(source_cams: list[tuple], anchor_cam: tuple, cam: tuple) -> list[tuple]:
    """The anchor's source cameras moved along with the frame's camera: each source's pan and tilt shifted by the change of
    pan and tilt since the anchor, its focal length scaled by the change of zoom. It is what each keyframe would say about
    the present frame if its matches had simply ridden along with the camera head; the keyframes' disagreement at the
    anchor is thereby re-read on the floor the PRESENT frame shows (the same angular disagreement is more metres further
    from the camera). First-order in the tilt and zoom differences between the sources, exact in pan."""
    dp, dt, s = cam[0] - anchor_cam[0], cam[1] - anchor_cam[1], cam[2] / anchor_cam[2]
    return [(c[0] + dp, c[1] + dt, c[2] * s) for c in source_cams]


class AnchoredRegistrar:
    """The "anchored" mode: a clip registered against its keyframes only at ANCHORS, the camera carried between them.

    step(gray, mask, index) takes the grey picture itself (flow needs pictures, not features). Per frame:
      1. CARRY. Background corners of the previous frame (background_points under its mask, followed on from frame to frame
         and detected afresh at every anchor and when fewer than FLOW_REFILL_POINTS are left) are followed into this frame
         (lk_track); flow_camera fits the change of pan, tilt and zoom with the centre fixed, RANSAC against movers.
      2. CHECK, cheap, every carried frame; one failed line makes this frame an anchor:
         flow_points / flow_inliers / flow_share / flow_spread: the flow gives no camera at all (fewer than 3 points
           followed, or no hypothesis with 3 inliers), fewer than FLOW_MIN_INLIERS inliers, inliers under FLOW_MIN_SHARE
           of the points followed, or inliers covering under MIN_SPREAD_SHARE of the picture;
         anchor_points: the last anchor's inlier points (at most ANCHOR_CHECK_POINTS of them, as world rays of the anchor's
           camera) are looked up again in this picture straight from the ANCHOR's picture (lk_track_checked, started
           where the carried camera says they are); fewer than MIN_INLIERS found, or covering under MIN_SPREAD_SHARE;
         anchor_reprojection: the median distance between where the carried camera puts those points and where they were
           found is above ANCHOR_REPROJ_MAX_PX. This line does not ride on the chain of frame-to-frame fits: it compares
           the carried camera with the anchor's own picture, so it sees drift the flow itself cannot.
      0. GAP. The frames must be consecutive: frames_since_anchor counts steps, and the schedule with it. A frame whose
         number is not the previous frame's plus one is never carried: an anchor is tried (anchor_reason "gap"), and the
         frame is lost when no keyframe matches.
      3. ANCHOR when the check failed, when anchor_every frames have passed since the last anchor, at the first frame and
         after a lost one: features are taken and matched to the keyframes exactly as the every-frame mode does
         (SequenceRegistrar._from_keyframes: same sources, same fit, same score, same acceptance; the fit starts from the
         carried camera when the check passed). No keyframe matches at an anchor that was due by the schedule alone: the
         frame stays carried by flow, unaccepted, and the anchor is tried again at every frame, for at most max_chain
         frames. No keyframe matches after a failed check: the frame is LOST. A camera is never carried past a failed check.
    Score and acceptance of a carried frame. The record's runtime score is measured at the anchor. For a carried frame
    it is re-read on the floor that frame shows (carried_cameras: score_m of the two sources with the most inliers,
    score_max_m over all pairs) and the DRIFT is added: drift_m is the disagreement in metres over the visible floor
    between the carried camera and the camera fitted directly (rays_camera) to the anchor's points as found again in
    this picture (measured every frame, not assumed; None when fewer than MIN_INLIERS found points agree on a camera). accepted: the chain started at an accepted anchor, no anchor is overdue, and
    score + drift_m <= accept_m. A chain that started at an unaccepted anchor is unaccepted to its end.
    What that bound does not cover: an error the anchor itself has that its keyframes share (as in the every-frame mode),
    and a drift_m that is itself wrong because the anchor's points were found again in the wrong place consistently.
    anchor_every = 1 is the every-frame mode on every frame with a source (no flow is computed).
    reanchor_on_check=False is for measuring drift only: failed checks are recorded and the camera is carried on regardless.

    Row: the fields of SequenceRegistrar's row, with status "keyframes" (an anchor), "flow" (carried) or "lost", plus
    camera_from ("keyframes", "flow" or None), anchor_frame, frames_since_anchor, anchor_reason (why an anchor was tried at
    this frame: "start", "schedule", "retry", "gap" or "check:<line>"; None when none was tried), anchor_accepted, check ("ok" or
    the failed line; None when nothing was carried), flow {points, inliers, share, rms_px, spread}, anchor_points_found,
    anchor_reproj_px, drift_m, anchor_score_m and anchor_score_max_m (the re-read scores before the drift is added).
    On a carried row n_sources is its anchor's, keyframes is empty and inliers and rms_px are the flow's. On an anchor
    row check, flow, anchor_points_found, anchor_reproj_px and drift_m describe the carried camera the anchor replaced."""

    def __init__(self, C: np.ndarray, keyframes: list[dict], matcher, c: dict, shape: tuple[int, int] = (720, 1280), anchor_every: int = ANCHOR_EVERY,
                 flow_scale: float = 1.0, reanchor_on_check: bool = True, seed: int = 0, **kw):
        if int(anchor_every) != anchor_every or int(anchor_every) < 1:
            raise ValueError("anchor_every is a whole number of frames, at least 1")
        if not 0.0 < float(flow_scale) <= 1.0:
            raise ValueError("flow_scale is the size of the picture the flow runs on, above 0 and at most 1 (full size)")
        self.kf = SequenceRegistrar(C, keyframes, matcher, c, shape, **kw)
        self.anchor_every, self.flow_scale, self.reanchor_on_check = int(anchor_every), float(flow_scale), bool(reanchor_on_check)
        self.shape = self.kf.shape; self.rng = np.random.default_rng(seed)
        self.cam = None; self.prev = None; self.pts = None; self.anchor = None; self.since = 0; self.overdue = 0; self.n = 0; self.last = None

    # -- pictures and points at the flow scale
    def _small(self, gray: np.ndarray, mask: np.ndarray | None):
        if self.flow_scale == 1.0:
            return gray, mask
        import cv2
        size = (int(round(self.shape[1] * self.flow_scale)), int(round(self.shape[0] * self.flow_scale)))
        return cv2.resize(gray, size, interpolation=cv2.INTER_AREA), None if mask is None else cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST)

    def _to_small(self, px: np.ndarray) -> np.ndarray:
        """Full-size pixels -> pixels of the picture the flow runs on (pixel centres kept: pixel 0 of a half-size picture
        covers full-size pixels 0 and 1, so its centre is full-size 0.5)."""
        return px if self.flow_scale == 1.0 else (np.asarray(px, float) + 0.5) * self.flow_scale - 0.5

    def _to_full(self, px: np.ndarray) -> np.ndarray:
        return px if self.flow_scale == 1.0 else (np.asarray(px, float) + 0.5) / self.flow_scale - 0.5

    def _refill(self, img: np.ndarray, m: np.ndarray | None) -> None:
        self.pts = self._to_full(background_points(img, m, min_distance=max(3.0, FLOW_MIN_DISTANCE_PX * self.flow_scale)))

    def _free(self, px: np.ndarray, mask: np.ndarray | None) -> np.ndarray:
        """Which full-size pixels lie inside the picture and where the mask allows features."""
        h, w = self.shape
        with np.errstate(invalid="ignore"):
            ok = np.isfinite(px).all(1) & (px[:, 0] >= 0) & (px[:, 0] <= w - 1) & (px[:, 1] >= 0) & (px[:, 1] <= h - 1)
        if mask is not None and ok.any():
            q = np.round(px[ok]).astype(int)
            ok[np.flatnonzero(ok)] = mask[q[:, 1], q[:, 0]] != 0
        return ok

    def _carry(self, img: np.ndarray, mask: np.ndarray | None) -> dict:
        """Steps 1 and 2 for one frame: the carried camera (None when the flow gives none) and every number of the check."""
        kf = self.kf
        out = {"cam": None, "why": None, "points": 0, "inliers": 0, "share": 0.0, "rms_px": None, "spread": 0.0, "pts": None,
               "found": 0, "reproj_px": None, "drift_m": None}
        p0 = self.pts if self.pts is not None else np.zeros((0, 2))
        out["points"] = int(len(p0))
        p1, ok = lk_track(self.prev, img, self._to_small(p0))
        p1 = self._to_full(p1)
        if len(p0):
            ok = ok & self._free(p1, mask)
        fit = flow_camera(self.cam, p0[ok], p1[ok], rng=self.rng, pp=kf.pp) if int(ok.sum()) >= 3 else None
        if fit is None:
            out["why"] = "flow_points"
            return out
        cam, inl = tuple(float(v) for v in fit[:3]), fit[3]
        moved = p1[ok][inl]
        out.update(cam=cam, inliers=int(inl.sum()), share=float(inl.sum() / len(p0)), rms_px=float(fit[4]), spread=spread_share(moved, self.shape), pts=moved)
        if out["inliers"] < FLOW_MIN_INLIERS:
            out["why"] = "flow_inliers"
        elif out["share"] < FLOW_MIN_SHARE:
            out["why"] = "flow_share"
        elif out["spread"] < MIN_SPREAD_SHARE:
            out["why"] = "flow_spread"
        A = self.anchor; spread_a = 0.0
        pred = project(np.zeros(3), *cam, A["rays"], kf.pp)
        vis = self._free(pred, mask)
        if int(vis.sum()) >= 3:
            got, okk = lk_track_checked(A["img"], img, self._to_small(A["px"][vis]), self._to_small(pred[vis]))
            got = self._to_full(got); okk = okk & self._free(got, mask)
            out["found"] = int(okk.sum())
            if out["found"] >= 3:
                got, want, ray = got[okk], pred[vis][okk], A["rays"][vis][okk]
                spread_a = spread_share(got, self.shape)
                out["reproj_px"] = float(np.median(np.linalg.norm(got - want, axis=1)))
                direct = rays_camera(cam, ray, got, ransac_px=ANCHOR_REPROJ_MAX_PX, rng=self.rng, pp=kf.pp)   # robust: a found point can be a wrong patch
                if direct is not None and int(direct[3].sum()) >= MIN_INLIERS:
                    drift = disagreement_m(kf.C, cam, direct[:3], floor_pixels(kf.C, cam, kf.c, self.shape, pp=kf.pp), kf.pp)
                    out["drift_m"] = None if np.isnan(drift) else drift
        if out["why"] is None:
            if out["found"] < MIN_INLIERS or spread_a < MIN_SPREAD_SHARE:
                out["why"] = "anchor_points"
            elif out["reproj_px"] > ANCHOR_REPROJ_MAX_PX:
                out["why"] = "anchor_reprojection"
        return out

    def _extra(self, carry: dict | None, reason: str | None, camera_from: str | None) -> dict:
        A = self.anchor
        e = {"camera_from": camera_from, "anchor_frame": None if A is None else A["frame"], "frames_since_anchor": None if A is None else self.since,
             "anchor_reason": reason, "anchor_accepted": None if A is None else A["accepted"], "check": None, "flow": None,
             "anchor_points_found": None, "anchor_reproj_px": None, "drift_m": None, "anchor_score_m": None, "anchor_score_max_m": None}
        if carry is not None:
            e.update(check=carry["why"] or "ok", anchor_points_found=carry["found"], anchor_reproj_px=carry["reproj_px"],
                     flow={"points": carry["points"], "inliers": carry["inliers"], "share": round(carry["share"], 3),
                           "rms_px": None if carry["rms_px"] is None else round(carry["rms_px"], 3), "spread": round(carry["spread"], 4)})
        return e

    def step(self, gray: np.ndarray, mask: np.ndarray | None = None, index: int | None = None) -> dict:
        index = self.n if index is None else index; self.n += 1
        if gray.shape != self.shape:
            raise ValueError(f"picture is {gray.shape}, the registrar was made for {self.shape}")
        img, m = self._small(gray, mask); kf = self.kf
        gap = self.last is not None and int(index) != self.last + 1; self.last = int(index)   # frames are missing (or out of order) before this one
        carry = self._carry(img, mask) if self.cam is not None and self.anchor_every > 1 and not gap else None
        usable = carry is not None and carry["cam"] is not None and (carry["why"] is None or not self.reanchor_on_check)
        if self.cam is None:
            reason = "start"
        elif gap:
            reason = "gap"
        elif carry is None:
            reason = "schedule"
        elif not usable:
            reason = "check:" + carry["why"]
        elif self.overdue:
            reason = "retry"
        else:
            reason = "schedule" if self.since + 1 >= self.anchor_every else None
        if reason is not None:
            kf.prev_cam = carry["cam"] if usable else self.cam                                       # only the start of the anchor's fit
            row, cam, sources = kf._from_keyframes(kf.matcher.features(gray, mask), index)
            if cam is not None:
                cam = tuple(float(v) for v in cam)
                px = np.unique(np.round(np.vstack([s["px"] for s in sources]), 3), axis=0)
                if len(px) > ANCHOR_CHECK_POINTS:
                    px = px[np.sort(self.rng.choice(len(px), ANCHOR_CHECK_POINTS, replace=False))]
                check_at_anchor = self._extra(carry, reason, "keyframes")
                self.anchor = {"frame": int(index), "cam": cam, "img": img, "px": px, "rays": rays(*cam, px, kf.pp), "accepted": bool(row["accepted"]),
                               "accepted_top_two": bool(row["accepted_top_two"]), "n_sources": len(sources),
                               "cams": [(s["pan"], s["tilt"], s["f"]) for s in sources]}
                self.since = 0; self.overdue = 0
                row.update(pan=cam[0], tilt=cam[1], f=cam[2])
                row.update({**check_at_anchor, "anchor_frame": int(index), "frames_since_anchor": 0, "anchor_accepted": self.anchor["accepted"],
                            "drift_m": None if carry is None else carry["drift_m"]})
                self.cam, self.prev = cam, img; self._refill(img, m)
                return row
            if not (usable and reason in ("schedule", "retry") and self.overdue < kf.max_chain):
                self.cam = None; self.anchor = None; self.pts = None; self.prev = img; self.since = 0; self.overdue = 0
                row.update(self._extra(carry, reason, None))                                           # lost: no camera, no anchor
                row.update(drift_m=None if carry is None else carry["drift_m"])
                return row
            self.overdue += 1                                                                          # due, no keyframe, check passed: carried on, unaccepted
            tried = row["keyframes_tried"]
        else:
            tried = 0
        A = self.anchor; cam = carry["cam"]; self.since += 1
        row = {"frame": int(index), "status": "flow", "pan": cam[0], "tilt": cam[1], "f": cam[2], "inliers": carry["inliers"], "rms_px": round(carry["rms_px"], 3),
               "n_sources": A["n_sources"], "keyframes": [], "score_m": None, "score_max_m": None, "accepted": False, "accepted_top_two": False, "chain": 0,
               "keyframes_tried": tried, **self._extra(carry, reason, "flow"), "drift_m": carry["drift_m"]}
        if A["n_sources"] >= 2:
            sc = kf._score(carried_cameras(A["cams"], A["cam"], cam), cam)
            row.update(anchor_score_m=sc["score_m"], anchor_score_max_m=sc["score_max_m"])
            if carry["drift_m"] is not None:
                top = None if sc["score_m"] is None else sc["score_m"] + carry["drift_m"]; worst = None if sc["score_max_m"] is None else sc["score_max_m"] + carry["drift_m"]
                within = lambda v: bool(v is not None and np.isfinite(v) and v <= kf.accept_m)
                good = carry["why"] is None and not self.overdue
                row.update(score_m=top, score_max_m=worst,
                           accepted=bool(good and A["accepted"] and within(worst if kf.accept_pairs == "all" else top)),
                           accepted_top_two=bool(good and A["accepted_top_two"] and within(top)))
        self.cam, self.prev = cam, img
        self.pts = carry["pts"]
        if len(self.pts) < FLOW_REFILL_POINTS:
            self._refill(img, m)
        return row
