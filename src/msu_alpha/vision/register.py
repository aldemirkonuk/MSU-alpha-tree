"""Frame-by-frame court registration (L1): flow propagation, line refinement, keyframe re-acquisition after cuts.

Hc2i maps court metres to pixels. A frame is 'registered' only when the template lines sit on detected line pixels
(mean distance and enough visible template points); otherwise it is reported unregistered, never guessed.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from scipy.ndimage import map_coordinates
from scipy.optimize import least_squares

from . import court

SCALE = np.array([0.01, 0.01, 4.0, 0.01, 0.01, 4.0, 2e-5, 2e-5])


def _build(H, x):
    G = np.array([[1 + x[0] * SCALE[0], x[1] * SCALE[1], x[2] * SCALE[2]], [x[3] * SCALE[3], 1 + x[4] * SCALE[4], x[5] * SCALE[5]],
                  [x[6] * SCALE[6], x[7] * SCALE[7], 1.0]])
    return G @ H


def refine_ls(H, mask, pts, cap: float = 12.0, bottom_cut: float = 0.82):
    """Robust least-squares version of court.refine_h (smooth, about 20x faster). Returns (H, mean capped distance, n points)."""
    h, w = mask.shape
    dt = cv2.distanceTransform(255 - mask, cv2.DIST_L2, 3).astype(np.float32)

    def resid(x):
        p = court.apply_h(_build(H, x), pts)
        if not np.isfinite(p).all():
            return np.full(len(pts) + 8, cap, np.float64)
        ok = np.isfinite(p).all(1) & (p[:, 0] >= 3) & (p[:, 0] < w - 3) & (p[:, 1] >= 3) & (p[:, 1] < h * bottom_cut)
        r = np.full(len(pts), cap, np.float64)
        if ok.sum() >= 40:
            r[ok] = np.minimum(map_coordinates(dt, [p[ok, 1], p[ok, 0]], order=1, mode="nearest"), cap)
        return np.concatenate([r, 0.6 * x])  # ridge: stay close to the starting registration

    sol = least_squares(resid, np.zeros(8), loss="soft_l1", f_scale=3.0, max_nfev=40, x_scale=1.0)
    Hn = _build(H, sol.x)
    c, n = court.line_cost(Hn, dt, pts, cap, bottom_cut)
    if not court.plausible(Hn, mask.shape, pts=pts):
        return Hn, 1e3, 0
    return Hn, c, n


def flow_homography(prev_gray, gray, mask=None):
    """Image homography prev -> current from sparse optical flow on the floor (planar, so exact up to flow noise)."""
    pts = cv2.goodFeaturesToTrack(prev_gray, 500, 0.01, 8, mask=mask)
    if pts is None or len(pts) < 30:
        return None, 0
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, pts, None, winSize=(21, 21), maxLevel=3)
    ok = st.ravel() == 1
    if ok.sum() < 30:
        return None, int(ok.sum())
    G, inl = cv2.findHomography(pts[ok], nxt[ok], cv2.RANSAC, 2.5)
    if G is None:
        return None, 0
    return G, int(inl.sum())


@dataclass
class Result:
    H: np.ndarray | None  # court -> image, None when unregistered
    cost: float
    n_pts: int
    how: str  # 'flow', 'keyframe', 'init' or 'none'


class Registrar:
    def __init__(self, H0: np.ndarray | None = None, accept_cost: float = 7.0, min_pts: int = 250, keyframe_every: int = 20, bank_size: int = 24,
                 anchors: list[np.ndarray] | None = None, min_inl: float = 0.35, min_rec: float = 0.09):
        self.H, self.prev_gray = H0, None
        self.pts = court.sample_template()
        self.accept_cost, self.min_pts = accept_cost, min_pts
        self.sift = cv2.SIFT_create(1500, contrastThreshold=0.012, edgeThreshold=20)
        self.bank: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []  # (keypoint xy, descriptors, Hc2i)
        self.keyframe_every, self.bank_size, self.n = keyframe_every, bank_size, 0
        self.H_last = H0                 # last accepted registration (anchor for coasting and search)
        self.fails = 0                   # consecutive frames without an accepted registration
        self.coast_max = 45
        self.min_inl, self.min_rec = min_inl, min_rec
        self.anchors = list(anchors or [])  # hand-anchored registrations of known viewpoints (re-acquisition seeds)

    def _feat_mask(self, bgr, boxes):
        m = court.floor_region(bgr)
        for b in np.asarray(boxes).reshape(-1, 4):
            m[int(max(0, b[1] - 6)):int(b[3] + 6), int(max(0, b[0] - 6)):int(b[2] + 6)] = 0
        m[int(bgr.shape[0] * 0.82):, :] = 0
        return m

    def _reacquire(self, gray, fmask):
        if not self.bank:
            return None
        kp, des = self.sift.detectAndCompute(gray, fmask)
        if des is None or len(kp) < 30:
            return None
        xy = np.array([k.pt for k in kp], np.float32)
        bf = cv2.BFMatcher(cv2.NORM_L2)
        best = None
        for kxy, kd, Hk in self.bank[::-1]:
            m = bf.knnMatch(kd, des, k=2)
            good = [a for a, b in (x for x in m if len(x) == 2) if a.distance < 0.75 * b.distance]
            if len(good) < 25:
                continue
            G, inl = cv2.findHomography(kxy[[g.queryIdx for g in good]], xy[[g.trainIdx for g in good]], cv2.RANSAC, 3.0)
            if G is None:
                continue
            n_in = int(inl.sum())
            if best is None or n_in > best[0]:
                best = (n_in, G @ Hk)
        return best[1] if best and best[0] >= 25 else None

    def _accept(self, H, cost, n, lmask) -> bool:
        """Quality gate: enough visible template points, a decent line fit, most of them on line pixels, and the template explains
        a fair share of the line pixels (a wrong placement scores well on distance alone)."""
        if H is None or cost >= self.accept_cost or n < self.min_pts:
            return False
        q = court.quality(H, lmask, self.pts)
        return q["inl"] >= self.min_inl and q["rec"] >= self.min_rec

    def _search(self, lmask, H_ref, topk: int = 3):
        """Hypothesise pan/zoom of a known registration (image-space similarity grid), keep the best by line cost, refine."""
        h, w = lmask.shape
        dt = cv2.distanceTransform(255 - lmask, cv2.DIST_L2, 3)
        c = np.array([w / 2, h / 2])
        scored = []
        for sc in np.geomspace(0.55, 1.8, 13):
            for tx in np.arange(-640, 641, 40):
                for ty in np.arange(-360, 361, 30):
                    S = np.array([[sc, 0, c[0] * (1 - sc) + tx], [0, sc, c[1] * (1 - sc) + ty], [0, 0, 1.0]])
                    cost, n = court.line_cost(S @ H_ref, dt, self.pts, cap=12.0)
                    if n >= self.min_pts and court.plausible(S @ H_ref, lmask.shape, pts=self.pts):
                        scored.append((cost, S @ H_ref))
        scored.sort(key=lambda t: t[0])
        out = []
        for cost, Hc in scored[:topk]:
            Hn, c2, n2 = refine_ls(Hc, lmask, self.pts)
            out.append((c2, n2, Hn))
        out.sort(key=lambda t: t[0])
        return out[0] if out else None

    def step(self, bgr: np.ndarray, boxes: np.ndarray, bounds_cut: float = 0.82) -> Result:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        fmask = self._feat_mask(bgr, boxes)
        lmask = court.line_mask(bgr, boxes, bounds_cut)
        cand = []
        if self.H is not None and self.prev_gray is not None:
            G, inl = flow_homography(self.prev_gray, gray, fmask)
            if G is not None and inl >= 30:
                cand.append(("flow", G @ self.H))
        elif self.H is not None:
            cand.append(("init", self.H))
        if not cand or self.H is None:
            Hk = self._reacquire(gray, fmask)
            if Hk is not None:
                cand.append(("keyframe", Hk))
        res = Result(None, 1e3, 0, "none")
        for how, H in cand:
            Hn, c, n = refine_ls(H, lmask, self.pts)
            if self._accept(Hn, c, n, lmask):
                res = Result(Hn, c, n, how)
                break
        coast = cand[0][1] if cand else None
        if res.H is None and self.fails >= 2 and self.n % 5 == 0:
            best = None
            for ref in ([self.H_last] if self.H_last is not None else []) + self.anchors:
                r = self._search(lmask, ref)  # pan/zoom search around each known registration
                if r is not None and self._accept(r[2], r[0], r[1], lmask) and (best is None or r[0] < best[0]):
                    best = r
            if best is not None:
                res = Result(best[2], best[0], best[1], "search")
        self.prev_gray = gray
        if res.H is not None:
            self.H = self.H_last = res.H
            self.fails = 0
            if self.n % self.keyframe_every == 0:
                kp, des = self.sift.detectAndCompute(gray, fmask)
                if des is not None and len(kp) >= 50:
                    self.bank.append((np.array([k.pt for k in kp], np.float32), des, res.H.copy()))
                    self.bank = self.bank[-self.bank_size:]
        else:
            self.fails += 1
            # coast on the flow-propagated estimate (unrefined) for a while so one bad frame does not end the chain
            self.H = coast if (coast is not None and self.fails <= self.coast_max) else None
            res = Result(None, 1e3, 0, "coast" if self.H is not None else "none")
        self.n += 1
        return res
