"""Multi-object tracker for broadcast video: ByteTrack-style two-stage association with a constant-velocity
Kalman filter and camera-motion compensation (our own code, numpy and scipy only).

Boxes are (x1, y1, x2, y2). A track keeps its id for as long as it is matched; ids are never reused.

Frame rate. The settings were made on 30 fps clips (29.97 in the file header, counted as 30). Tracker takes the clip's
frame rate (fps, default 30.0) and keeps every time-based setting as a time: the lost-track limit and the "near a lost
track" window in seconds, the revival reach growth per second, the appearance memory per second, the court speed check
in metres per second, and the Kalman filter with the real frame interval. At fps = 30.0 every number is exactly what the
frame-counting code computed (tests/vision/test_track_fps.py holds a frozen copy of that code and compares ids and boxes).
Not scaled: min_hits (a count of matched detections, not a time) and everything set in pixels.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import math

import numpy as np
from scipy.optimize import linear_sum_assignment

REF_FPS = 30.0  # the frame rate the settings were made at; constructor values given in frames mean frames at this rate


def nominal_fps(fps: float) -> float:
    """The round rate a broadcast rate stands for: 29.97 -> 30.0, 59.94 -> 60.0, 23.976 -> 24.0 (n * 1000 / 1001, also
    when the header rounds it to two decimals); any other rate is returned unchanged. The tracker's settings were made on
    29.97 fps clips counted as 30, so the tracker is given the nominal rate and a 29.97 clip still runs exactly as
    before. Minutes of real time are counted with the true rate, not with this."""
    fps = float(fps)
    if not math.isfinite(fps) or fps == round(fps):  # a whole rate is already nominal (1000 is not "1001 / 1.001")
        return fps
    n = round(fps * 1.001)
    return float(n) if n > 0 and abs(fps - n / 1.001) < 0.006 else fps


def resolve_fps(flag: float | None, header: float | None, fallback: float = REF_FPS) -> tuple[float, str]:
    """The frame rate to use and where it came from: the value given by hand if there is one ("flag"), else the video
    header's rate if it is a usable number ("header"), else `fallback` ("fallback": the header had no rate).
    A rate is usable when it is finite and between 1 and 1000."""
    def ok(v):
        try:
            return v is not None and math.isfinite(float(v)) and 1.0 <= float(v) <= 1000.0
        except (TypeError, ValueError):
            return False
    if flag is not None and flag != 0:
        if not ok(flag):
            raise ValueError(f"fps must be between 1 and 1000, got {flag!r}")
        return float(flag), "flag"
    return (float(header), "header") if ok(header) else (float(fallback), "fallback")


def cv_process_noise(p: float, v: float, dt: float) -> tuple[float, float, float]:
    """Process noise of one (position, velocity) pair of a constant-velocity model over a step of `dt` reference
    frames, as (var position, covariance, var velocity). The frozen filter adds diag(p^2, v^2) per frame at the
    reference rate. That is the one-frame noise of a continuous white-noise model with intensity
    [[p^2 + v^2/6, -v^2/2], [-v^2/2, v^2]] per reference frame (valid for p^2 >= v^2/12), and this is the same model
    integrated over dt: n steps of 1/n give exactly one reference step, and steps of any length add up to the same
    uncertainty over the same time. At dt = 1 it is (p^2, 0, v^2)."""
    if p * p < v * v / 12:
        raise ValueError("no constant-velocity noise model has diag(p^2, v^2) per frame when p^2 < v^2 / 12")
    return p * p * dt + v * v * (dt / 6 - dt * dt / 2 + dt ** 3 / 3), v * v * (dt * dt - dt) / 2, v * v * dt


def xyxy_to_z(b):  # centre x, centre y, aspect (w/h), height
    w, h = b[2] - b[0], b[3] - b[1]
    return np.array([b[0] + w / 2, b[1] + h / 2, w / max(h, 1e-6), h])


def z_to_xyxy(z):
    cx, cy, a, h = z[:4]
    w = a * h
    return np.array([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2])


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]); ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (aa[:, None] + ab[None, :] - inter + 1e-9)


class Kalman:
    """Constant-velocity filter on (cx, cy, aspect, h) with velocities for all four.

    dt is the frame interval in reference frames (REF_FPS / fps: 1.0 at 30 fps, 0.5 at 60). Velocities are kept per
    reference frame (1/30 s) at every rate, so the start uncertainty and the noise settings mean the same motion; the
    transition uses dt and the process noise is cv_process_noise over dt. With dt = 1.0 the arithmetic is the frozen
    per-frame filter, unchanged."""

    def __init__(self, z, dt: float = 1.0):
        self.dt = float(dt)
        self.x = np.concatenate([z, np.zeros(4)])
        self.P = np.diag([10, 10, 1e-2, 10, 1e4, 1e4, 1e-1, 1e4]).astype(float)
        self.F = np.eye(8); self.F[:4, 4:] = np.eye(4) if self.dt == 1.0 else self.dt * np.eye(4)
        self.H = np.eye(4, 8)

    def _q(self, h):
        sp, sv = 1 / 20 * h, 1 / 160 * h
        if self.dt == 1.0:  # the frozen per-frame noise, bit for bit
            return np.diag([sp, sp, 1e-2, sp, sv, sv, 1e-5, sv]) ** 2
        Q = np.zeros((8, 8))
        for i, (p, v) in enumerate([(sp, sv), (sp, sv), (1e-2, 1e-5), (sp, sv)]):
            Q[i, i], Q[i, i + 4], Q[i + 4, i + 4] = cv_process_noise(p, v, self.dt)
            Q[i + 4, i] = Q[i, i + 4]
        return Q

    def predict(self):
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self._q(max(self.x[3], 10))
        return self.x[:4]

    def update(self, z):
        h = max(self.x[3], 10)
        R = np.diag([h / 20, h / 20, 1e-1, h / 20]) ** 2
        S = self.H @ self.P @ self.H.T + R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ (z - self.H @ self.x)
        self.P = (np.eye(8) - K @ self.H) @ self.P


@dataclass
class Track:
    tid: int
    kf: Kalman
    score: float
    start: int
    last: int
    hits: int = 1
    lost: int = 0
    confirmed: bool = False
    history: list = field(default_factory=list)
    feat: np.ndarray | None = None
    court: np.ndarray | None = None  # last court-metre foot position (None if unregistered), with its frame in court_frame
    court_frame: int = -1

    @property
    def box(self):
        return z_to_xyxy(self.kf.x[:4])


class Tracker:
    def __init__(self, hi: float = 0.4, lo: float = 0.2, new: float = 0.5, iou_hi: float = 0.25, iou_lo: float = 0.35,
                 max_lost: int = 60, min_hits: int = 2, revive: bool = False, revive_app: float = 0.5,
                 revive_reach: float = 0.6, revive_grow: float = 0.04, max_speed: float = 8.0, fps: float = REF_FPS,
                 max_lost_s: float | None = None, near_lost_s: float = 60 / REF_FPS):
        """max_lost and revive_grow keep their meaning at 30 fps (frames, and reach growth per lost frame; the frozen
        settings file gives max_lost_frames = 60) and are held as times: max_lost_s = max_lost / 30 seconds unless
        max_lost_s is given, revive growth = revive_grow * 30 per second, near_lost_s = 2 s (the 60-frame window in
        which a new id counts as "near a lost track"). fps is the clip's frame rate (pass nominal_fps of the header
        rate); frame counts used at run time are these times at that rate, e.g. 120 frames for 2 s at 60 fps.
        min_hits is a number of matched detections and is not scaled."""
        fps = float(fps)
        if not (math.isfinite(fps) and fps > 0):
            raise ValueError(f"fps must be a positive number, got {fps!r}")
        self.fps = fps
        self.dt = 1.0 if fps == REF_FPS else REF_FPS / fps  # frame interval in reference frames (1/30 s)
        self.max_lost_s = max_lost / REF_FPS if max_lost_s is None else float(max_lost_s)
        self.near_lost_s = float(near_lost_s)
        self.revive_grow_per_s = revive_grow * REF_FPS
        # frames at this rate; at 30 fps the given numbers themselves (no rounding of a product)
        max_lost = max_lost if fps == REF_FPS and max_lost_s is None else int(round(self.max_lost_s * fps))
        self.near_lost = 60 if fps == REF_FPS and near_lost_s == 60 / REF_FPS else int(round(self.near_lost_s * fps))
        self.feat_keep = 0.9 if self.dt == 1.0 else 0.9 ** self.dt  # appearance memory: 0.9 per reference frame
        self.feat_new = 0.1 if self.dt == 1.0 else 1.0 - self.feat_keep
        self.max_speed = max_speed
        self.revive, self.revive_app, self.revive_reach, self.revive_grow = revive, revive_app, revive_reach, revive_grow
        self.revivals = 0
        self.revival_log: list[tuple[int, int, int]] = []  # (frame, track id, frames lost)
        self.hi, self.lo, self.new, self.iou_hi, self.iou_lo = hi, lo, new, iou_hi, iou_lo
        self.max_lost, self.min_hits = max_lost, min_hits
        self.tracks: list[Track] = []
        self.spawns: list[tuple[int, int, bool]] = []  # (frame, id, near_a_lost_track)
        self.next_id = 1
        self.frame = -1

    def settings(self) -> dict:
        """The time-based settings as used at this frame rate (for a run's aggregate file)."""
        return {"fps": self.fps, "reference_fps": REF_FPS, "frame_interval_in_reference_frames": self.dt,
                "max_lost_s": self.max_lost_s, "max_lost_frames": self.max_lost, "near_lost_s": self.near_lost_s,
                "near_lost_frames": self.near_lost, "revive_grow_per_s": self.revive_grow_per_s,
                "revive_grow_per_frame": self.revive_grow * self.dt, "feat_keep_per_frame": self.feat_keep,
                "min_hits": self.min_hits, "max_speed_m_s": self.max_speed}

    @staticmethod
    def _warp_box(b, A):
        pts = np.array([[b[0], b[1]], [b[2], b[1]], [b[0], b[3]], [b[2], b[3]]])
        w = pts @ A[:, :2].T + A[:, 2]
        return np.array([w[:, 0].min(), w[:, 1].min(), w[:, 0].max(), w[:, 1].max()])

    def update(self, dets: np.ndarray, scores: np.ndarray, frame: int, cam: np.ndarray | None = None, feats: np.ndarray | None = None, courts: np.ndarray | None = None):
        """dets: (n,4) xyxy; scores: (n,); cam: 2x3 affine mapping the previous frame to this one (or None)."""
        self.frame = frame
        for t in self.tracks:
            if cam is not None:  # move the state with the camera, then predict the player's own motion
                b = self._warp_box(z_to_xyxy(t.kf.x[:4]), cam)
                t.kf.x[:4] = xyxy_to_z(b)
                t.kf.x[4:6] *= 1.0
            t.kf.predict()
        hi = scores >= self.hi
        lo = (scores >= self.lo) & ~hi
        tracks = [t for t in self.tracks]
        matched: set[int] = set()
        used_det: set[int] = set()

        def associate(det_idx, trk_idx, thr):
            if len(det_idx) == 0 or len(trk_idx) == 0:
                return
            tb = np.array([tracks[i].box for i in trk_idx])
            iou = iou_matrix(tb, dets[det_idx])
            r, c = linear_sum_assignment(1 - iou)
            for ri, ci in zip(r, c):
                if iou[ri, ci] >= thr:
                    t = tracks[trk_idx[ri]]
                    t.kf.update(xyxy_to_z(dets[det_idx[ci]]))
                    t.score, t.last, t.hits, t.lost = float(scores[det_idx[ci]]), frame, t.hits + 1, 0
                    t.confirmed = t.confirmed or t.hits >= self.min_hits
                    if courts is not None and np.all(np.isfinite(courts[det_idx[ci]])):
                        t.court, t.court_frame = courts[det_idx[ci]].copy(), frame
                    if feats is not None:
                        f = feats[det_idx[ci]]
                        t.feat = f if t.feat is None else self.feat_keep * t.feat + self.feat_new * f
                    matched.add(trk_idx[ri]); used_det.add(det_idx[ci])

        all_idx = list(range(len(tracks)))
        associate(list(np.where(hi)[0]), all_idx, self.iou_hi)
        rest = [i for i in all_idx if i not in matched]
        associate(list(np.where(lo)[0]), rest, self.iou_lo)
        for i, t in enumerate(tracks):
            if i not in matched:
                t.lost += 1
        if self.revive and feats is not None:
            cand = [j for j in np.where(hi)[0] if j not in used_det and scores[j] >= self.new]
            lost_t = [i for i, t in enumerate(tracks) if i not in matched and 0 < t.lost <= self.max_lost and t.feat is not None and t.confirmed]
            if cand and lost_t:
                cost = np.full((len(lost_t), len(cand)), 1e6)
                for a_, ti in enumerate(lost_t):
                    t = tracks[ti]; tb = t.box; th = tb[3] - tb[1]; tc = np.array([(tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2])
                    for b_, j in enumerate(cand):
                        bj = dets[j]; hj = bj[3] - bj[1]
                        if not 0.6 < th / max(hj, 1) < 1.7:
                            continue
                        d = np.linalg.norm(tc - np.array([(bj[0] + bj[2]) / 2, (bj[1] + bj[3]) / 2])) / max(hj, 1)
                        if d > min(self.revive_reach + self.revive_grow * (t.lost * self.dt), 2.5):
                            continue
                        if courts is not None and t.court is not None and np.all(np.isfinite(courts[j])):
                            if np.linalg.norm(courts[j] - t.court) / max((frame - t.court_frame) / self.fps, 1 / self.fps) > self.max_speed:
                                continue
                        app = float(np.linalg.norm(np.sqrt(t.feat) - np.sqrt(feats[j])) / np.sqrt(2))  # Hellinger
                        if app > self.revive_app:
                            continue
                        cost[a_, b_] = d + 2 * app
                r, c = linear_sum_assignment(cost)
                for a_, b_ in zip(r, c):
                    if cost[a_, b_] < 1e5:
                        t = tracks[lost_t[a_]]; j = cand[b_]
                        lost_before = t.lost
                        t.kf.update(xyxy_to_z(dets[j]))
                        t.score, t.last, t.lost, t.hits = float(scores[j]), frame, 0, t.hits + 1
                        t.feat = self.feat_keep * t.feat + self.feat_new * feats[j]
                        if courts is not None and np.all(np.isfinite(courts[j])):
                            t.court, t.court_frame = courts[j].copy(), frame
                        self.revival_log.append((frame, t.tid, int(lost_before))); matched.add(lost_t[a_]); used_det.add(j); self.revivals += 1
        for j in np.where(hi)[0]:
            if j not in used_det and scores[j] >= self.new:
                # a new id that appears where a track was just lost is most likely a break of that track, not a new player
                bj = dets[j]; hj = bj[3] - bj[1]; cj = np.array([(bj[0] + bj[2]) / 2, (bj[1] + bj[3]) / 2])
                near = any(
                    0 < t.lost <= self.near_lost and 0.6 < (t.box[3] - t.box[1]) / max(hj, 1) < 1.7
                    and np.linalg.norm(np.array([(t.box[0] + t.box[2]) / 2, (t.box[1] + t.box[3]) / 2]) - cj) < 0.8 * max(hj, 1)
                    for t in self.tracks)
                self.tracks.append(Track(self.next_id, Kalman(xyxy_to_z(dets[j]), self.dt), float(scores[j]), frame, frame, feat=None if feats is None else feats[j].copy()))
                self.spawns.append((frame, self.next_id, bool(near)))
                self.next_id += 1
        self.tracks = [t for t in self.tracks if t.lost <= self.max_lost]
        out = []
        for t in self.tracks:
            if t.lost == 0 and t.confirmed:
                out.append((t.tid, t.box.copy(), t.score))
        return out


def camera_motion(prev_gray: np.ndarray, gray: np.ndarray, mask: np.ndarray | None = None):
    """2x3 similarity transform mapping points of prev_gray to gray from sparse optical flow on the background.
    Returns (A, n_inliers); A is None when the frames share too little (a cut)."""
    import cv2
    pts = cv2.goodFeaturesToTrack(prev_gray, 400, 0.01, 8, mask=mask)
    if pts is None or len(pts) < 20:
        return None, 0
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, pts, None, winSize=(21, 21), maxLevel=3)
    ok = st.ravel() == 1
    if ok.sum() < 20:
        return None, int(ok.sum())
    A, inl = cv2.estimateAffinePartial2D(pts[ok], nxt[ok], method=cv2.RANSAC, ransacReprojThreshold=2.5)
    if A is None:
        return None, 0
    return A, int(inl.sum())


def torso_feat(im, box, bins=(8, 8)):
    """Colour descriptor of the torso (jersey) region only: Lab a/b histogram of the central upper body, L-weighted out.
    No face, skin or hair region is used (box rows 18-50 percent, columns 25-75 percent). Returns a unit-sum vector."""
    import cv2
    x1, y1, x2, y2 = box; w, h = x2 - x1, y2 - y1
    xa, xb = int(max(0, x1 + 0.25 * w)), int(min(im.shape[1], x1 + 0.75 * w)); ya, yb = int(max(0, y1 + 0.18 * h)), int(min(im.shape[0], y1 + 0.50 * h))
    if xb - xa < 2 or yb - ya < 2:
        return np.full(bins[0] * bins[1], 1.0 / (bins[0] * bins[1]))
    lab = cv2.cvtColor(im[ya:yb, xa:xb], cv2.COLOR_BGR2LAB)
    hst = cv2.calcHist([lab], [1, 2], None, list(bins), [0, 256, 0, 256]).ravel()
    return hst / max(hst.sum(), 1e-9)


def torso_lab(im, box) -> np.ndarray:
    """Kit colour of the torso region WITH lightness: (median L, median a, median b, spread of L) in OpenCV 8-bit Lab.
    Same region as torso_feat (box rows 18-50 percent, columns 25-75 percent; no face, skin or hair region), but
    lightness is kept, because a white kit, a dark kit and a referee's grey differ mostly in L and torso_feat drops it.
    Returns four NaN when the region is too small to trust (under 12 pixels)."""
    import cv2
    x1, y1, x2, y2 = box; w, h = x2 - x1, y2 - y1
    xa, xb = int(max(0, x1 + 0.25 * w)), int(min(im.shape[1], x1 + 0.75 * w)); ya, yb = int(max(0, y1 + 0.18 * h)), int(min(im.shape[0], y1 + 0.50 * h))
    if xb <= xa or yb <= ya or (xb - xa) * (yb - ya) < 12:
        return np.full(4, np.nan)
    p = cv2.cvtColor(im[ya:yb, xa:xb], cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(float)
    return np.r_[np.median(p, 0), p[:, 0].std()]


def save_dets(path, rows: list, cams: list) -> None:
    """Write the raw detection cache of one segment as a compressed npz (private: boxes of a specific game).
    rows: one (frame, box xyxy, score, label, on_floor, lab4) per raw detection, before any filter;
    cams: one (frame, 2x3 camera affine or None at a cut) per processed frame, so that tracking can be re-run and
    shots can be told apart from the cache alone. Read it back with load_dets."""
    cam = np.array([np.full(6, np.nan) if A is None else np.asarray(A, float).ravel() for _, A in cams], np.float32).reshape(-1, 6)
    with open(path, "wb") as fh:  # a file handle keeps the name exactly as given (numpy would append .npz)
        np.savez_compressed(fh, frame=np.array([r[0] for r in rows], np.int32), box=np.array([r[1] for r in rows], np.float32).reshape(-1, 4),
                            score=np.array([r[2] for r in rows], np.float32), label=np.array([r[3] for r in rows], dtype="U16"),
                            floor=np.array([r[4] for r in rows], bool), lab=np.array([r[5] for r in rows], np.float32).reshape(-1, 4),
                            cam_frame=np.array([f for f, _ in cams], np.int32), cam=cam)


def load_dets(path) -> dict:
    """Read a detection cache written by save_dets: arrays frame, box, score, label, floor, lab (one row per detection)
    and cam_frame, cam (one row per frame; a row of NaN marks a cut)."""
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k] for k in ("frame", "box", "score", "label", "floor", "lab", "cam_frame", "cam")}
