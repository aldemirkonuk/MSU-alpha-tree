"""Court template in metres and homography helpers (layer L1).

Frame: origin on the floor under the centre of the NEAR rim; x along the baseline (to the attacker's right when
facing the basket), y from the baseline toward half-court (config/vocab/rules_edition.yaml, src/msu_alpha/geometry.py).
The far half is the mirror image about the division line, so one frame covers the whole floor.
"""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
import yaml

CONFIG = Path(__file__).resolve().parents[3] / "config" / "vocab" / "rules_edition.yaml"
EDITION = "ncaa_m_2026_27"


def court_block(path: Path = CONFIG, edition: str = EDITION) -> dict:
    doc = yaml.safe_load(path.read_text())
    return next(e for e in doc["editions"] if e["rules_edition_id"] == edition)["court"]


def _arc(cx, cy, r, a0, a1, n=60):
    t = np.radians(np.linspace(a0, a1, n))
    return np.stack([cx + r * np.cos(t), cy + r * np.sin(t)], 1)


def template(c: dict | None = None) -> dict[str, np.ndarray]:
    """Named polylines (N x 2, metres) for the whole floor. Names: end_*, side_*, division, lane_*, ft_*, arc3_*, corner3_*, ra_*."""
    c = c or court_block()
    sx, e0, e1 = c["sideline_x_m"], c["end_line_y_m"], c["far_end_line_y_m"]
    div = c["division_line_centre_y_m"]
    lw, ft, R, cx3, br = c["lane_half_width_m"], c["free_throw_line_far_edge_y_m"], c["three_point_arc_m"], c["three_point_corner_m"], c["three_point_break_y_m"]
    ra = c["restricted_area_outer_edge_m"]
    th = math.degrees(math.atan2(br, cx3))
    near = {
        "lane_l": np.array([[-lw, e0], [-lw, ft]]), "lane_r": np.array([[lw, e0], [lw, ft]]), "ft_line": np.array([[-lw, ft], [lw, ft]]),
        "ft_circle_out": _arc(0, ft, lw, 0, 180), "ft_circle_in": _arc(0, ft, lw, 180, 360),
        "arc3": _arc(0, 0, R, th, 180 - th, 120), "corner3_l": np.array([[-cx3, e0], [-cx3, br]]), "corner3_r": np.array([[cx3, e0], [cx3, br]]),
        "ra": _arc(0, 0, ra, 0, 180, 60),
    }
    out = {"end_near": np.array([[-sx, e0], [sx, e0]]), "end_far": np.array([[-sx, e1], [sx, e1]]),
           "side_l": np.array([[-sx, e0], [-sx, e1]]), "side_r": np.array([[sx, e0], [sx, e1]]),
           "division": np.array([[-sx, div], [sx, div]]), "center_circle": _arc(0, div, lw, 0, 360, 90)}
    for k, v in near.items():
        out[k + "_n"] = v
        m = v.copy(); m[:, 1] = 2 * div - m[:, 1]
        out[k + "_f"] = m
    return out


def apply_h(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    p = np.hstack([pts, np.ones((len(pts), 1))]) @ H.T
    return p[:, :2] / p[:, 2:3]


def fit_h(court_pts: np.ndarray, img_pts: np.ndarray) -> np.ndarray:
    """Homography mapping court metres to pixels from >= 4 correspondences (least squares, no outlier rejection)."""
    H, _ = cv2.findHomography(np.asarray(court_pts, float), np.asarray(img_pts, float), 0)
    return H


def draw(img: np.ndarray, H: np.ndarray, only: tuple[str, ...] = (), thickness: int = 2) -> np.ndarray:
    out = img.copy()
    h, w = img.shape[:2]
    col = {"end": (0, 0, 255), "side": (0, 0, 255), "division": (255, 0, 255), "lane": (0, 255, 255), "ft": (0, 255, 0), "arc3": (255, 128, 0),
           "corner3": (255, 128, 0), "ra": (0, 165, 255), "center": (255, 0, 255)}
    for name, pts in template().items():
        if only and not name.startswith(only):
            continue
        p = apply_h(H, pts)
        ok = np.isfinite(p).all(1) & (np.abs(p) < 1e5).all(1)
        p = p[ok].astype(np.int32)
        if len(p) > 1:
            cv2.polylines(out, [p.reshape(-1, 1, 2)], False, col.get(name.split("_")[0], (255, 255, 255)), thickness, cv2.LINE_AA)
    return out


# ---------------------------------------------------------------------------------------------- line-based refinement
def floor_region(bgr: np.ndarray, adaptive: bool = True, thr: float = 18.0) -> np.ndarray:
    """Floor mask (full resolution, 0/255); fans, seats and graphics are not floor.

    Adaptive: the dominant colour of the lower-central part of the frame (the floor in a main-camera shot) is found by
    k-means in Lab space and everything close to it is floor, so light maple, dark hardwood and painted floors all work
    without a per-arena setting. adaptive=False keeps the fixed hardwood/green thresholds of the first M0 run."""
    if not adaptive:
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        wood = cv2.inRange(hsv, (5, 50, 90), (28, 210, 255))
        green = cv2.inRange(hsv, (45, 70, 40), (90, 255, 200))
        m = cv2.morphologyEx(wood | green, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
        return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    h, w = bgr.shape[:2]
    small = cv2.resize(bgr, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)
    sh, sw = lab.shape[:2]
    reg = lab[int(sh * 0.45):int(sh * 0.80), int(sw * 0.10):int(sw * 0.90)].reshape(-1, 3)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 0.5)
    _, lbl, cen = cv2.kmeans(reg.astype(np.float32), 3, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(lbl.ravel(), minlength=3)
    c = cen[int(np.argmax(counts))]
    d = np.linalg.norm(lab - c, axis=2)
    m = (d < thr).astype(np.uint8) * 255
    m = cv2.resize(m, (w, h), interpolation=cv2.INTER_NEAREST)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))


def line_mask(bgr: np.ndarray, boxes: np.ndarray | None = None, bottom_cut: float = 0.82) -> np.ndarray:
    """Thin bright structures on the floor (court lines), without players and the scorebug band."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    v = hsv[:, :, 2]
    th = cv2.morphologyEx(v, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
    white = (th > 28) & (hsv[:, :, 1] < 90)
    fr = cv2.dilate(floor_region(bgr), np.ones((11, 11), np.uint8)) > 0
    m = (white & fr).astype(np.uint8) * 255
    h = m.shape[0]
    m[int(h * bottom_cut):, :] = 0
    if boxes is not None:
        for b in np.asarray(boxes).reshape(-1, 4):
            m[int(max(0, b[1] - 6)):int(b[3] + 6), int(max(0, b[0] - 6)):int(b[2] + 6)] = 0
    return m


def sample_template(step: float = 0.2, skip: tuple[str, ...] = ("ft_circle_in_n", "ft_circle_in_f")) -> np.ndarray:
    pts = []
    for name, pl in template().items():
        if name in skip:
            continue
        for a, b in zip(pl[:-1], pl[1:]):
            n = max(1, int(np.linalg.norm(b - a) / step))
            pts.append(a + (b - a) * (np.arange(n)[:, None] / n))
    return np.vstack(pts)


def line_cost(H: np.ndarray, dt: np.ndarray, pts: np.ndarray, cap: float = 10.0, bottom_cut: float = 0.82, min_pts: int = 80):
    """Mean capped distance (pixels) from visible template points to the nearest line pixel; also the number used."""
    h, w = dt.shape
    p = apply_h(H, pts)
    ok = np.isfinite(p).all(1) & (p[:, 0] >= 3) & (p[:, 0] < w - 3) & (p[:, 1] >= 3) & (p[:, 1] < h * bottom_cut)
    q = p[ok]
    if len(q) < min_pts:
        return 1e3, int(len(q))
    d = dt[q[:, 1].astype(int), q[:, 0].astype(int)]
    return float(np.minimum(d, cap).mean()), int(len(q))


def refine_h(H: np.ndarray, mask: np.ndarray, pts: np.ndarray | None = None, iters: int = 400, cap: float = 10.0):
    """Nudge a court->image homography so the template lines sit on the detected line pixels. Returns (H, cost, n_points)."""
    from scipy.optimize import minimize
    pts = sample_template() if pts is None else pts
    dt = cv2.distanceTransform(255 - mask, cv2.DIST_L2, 3)
    scale = np.array([0.01, 0.01, 4.0, 0.01, 0.01, 4.0, 2e-5, 2e-5])

    def build(x):
        G = np.array([[1 + x[0] * scale[0], x[1] * scale[1], x[2] * scale[2]], [x[3] * scale[3], 1 + x[4] * scale[4], x[5] * scale[5]],
                      [x[6] * scale[6], x[7] * scale[7], 1.0]])
        return G @ H

    f = lambda x: line_cost(build(x), dt, pts, cap)[0]
    best = minimize(f, np.zeros(8), method="Powell", options={"maxiter": iters, "xtol": 1e-2, "ftol": 1e-4})
    Hn = build(best.x)
    c, n = line_cost(Hn, dt, pts, cap)
    return Hn, c, n


def plausible(H: np.ndarray, shape: tuple[int, int], px_per_m: tuple[float, float] = (15.0, 220.0), pts: np.ndarray | None = None) -> bool:
    """Reject degenerate registrations: the scale at the image centre and the court point under it must be sane,
    and the visible template points must spread over the picture (a collapsed template matches any white blob)."""
    h, w = shape
    try:
        Hi = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return False
    c0 = apply_h(Hi, np.array([[w / 2, h / 2], [w / 2 + 100, h / 2], [w / 2, h / 2 + 100]]))
    if not np.isfinite(c0).all():
        return False
    d = max(np.linalg.norm(c0[1] - c0[0]), np.linalg.norm(c0[2] - c0[0]), 1e-6)
    if not (px_per_m[0] < 100.0 / d < px_per_m[1]):
        return False
    if not (-14 < c0[0, 0] < 14 and -10 < c0[0, 1] < 37):
        return False
    if pts is not None:
        p = apply_h(H, pts)
        ok = np.isfinite(p).all(1) & (p[:, 0] > 0) & (p[:, 0] < w) & (p[:, 1] > 0) & (p[:, 1] < h * 0.82)
        if ok.sum() < 80 or min(p[ok, 0].std(), p[ok, 1].std()) < 45:
            return False
    return True


def quality(H: np.ndarray, mask: np.ndarray, pts: np.ndarray | None = None, cap: float = 12.0, bottom_cut: float = 0.82) -> dict:
    """Registration quality against a line mask: mean capped distance (px), visible template points, the share of them within
    3 px of a line pixel (inl), and the share of line pixels explained by the projected template (rec)."""
    pts = sample_template() if pts is None else pts
    dt = cv2.distanceTransform(255 - mask, cv2.DIST_L2, 3)
    h, w = dt.shape
    p = apply_h(H, pts)
    ok = np.isfinite(p).all(1) & (p[:, 0] >= 3) & (p[:, 0] < w - 3) & (p[:, 1] >= 3) & (p[:, 1] < h * bottom_cut)
    if ok.sum() < 20:
        return {"cost": 1e3, "n": int(ok.sum()), "inl": 0.0, "rec": 0.0}
    d = dt[p[ok, 1].astype(int), p[ok, 0].astype(int)]
    drawn = np.zeros_like(mask)
    for name, pl in template().items():
        if name.startswith("ft_circle_in"):
            continue
        q = apply_h(H, pl)
        if np.isfinite(q).all() and (np.abs(q) < 1e5).all():
            cv2.polylines(drawn, [q.astype(np.int32).reshape(-1, 1, 2)], False, 255, 7)
    rec = float(((mask > 0) & (drawn > 0)).sum() / max(1, (mask > 0).sum()))
    return {"cost": float(np.minimum(d, cap).mean()), "n": int(ok.sum()), "inl": float((d < 3).mean()), "rec": rec}
