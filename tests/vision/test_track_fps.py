"""The tracker and its frame rate (synthetic sequences only; no footage).

The tracker's settings were made on 30 fps clips and the code counted in frames. It now takes the clip's frame rate.
Two promises are tested here:
 1. at 30 fps nothing changes: LegacyTracker below is the code as it was before the fps input (copied unchanged from
    commit 8856aeb, only the three class names carry the prefix Legacy), and the tracker must give the same ids and
    the same boxes, bit for bit, on sequences that use every branch (two-stage matching, camera motion, lost tracks,
    revival with appearance and the court speed check, the "near a lost track" flag);
 2. at another rate the time-based settings mean the same time, and the Kalman noise is the same constant-velocity
    model integrated over the real frame interval, so a player moving at constant speed is tracked the same at 30 and 60.
"""
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy")
from scipy.optimize import linear_sum_assignment

from msu_alpha.vision.track import (REF_FPS, Kalman, Tracker, cv_process_noise, iou_matrix, nominal_fps, resolve_fps,
                                    xyxy_to_z, z_to_xyxy)

ROOT = Path(__file__).resolve().parents[2]


# ---- the code before the fps input, frozen ---------------------------------------------------------------------------

class LegacyKalman:
    """Constant-velocity filter on (cx, cy, aspect, h) with velocities for all four."""

    def __init__(self, z):
        self.x = np.concatenate([z, np.zeros(4)])
        self.P = np.diag([10, 10, 1e-2, 10, 1e4, 1e4, 1e-1, 1e4]).astype(float)
        self.F = np.eye(8); self.F[:4, 4:] = np.eye(4)
        self.H = np.eye(4, 8)

    def _q(self, h):
        sp, sv = 1 / 20 * h, 1 / 160 * h
        return np.diag([sp, sp, 1e-2, sp, sv, sv, 1e-5, sv]) ** 2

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
class LegacyTrack:
    tid: int
    kf: LegacyKalman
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


class LegacyTracker:
    def __init__(self, hi: float = 0.4, lo: float = 0.2, new: float = 0.5, iou_hi: float = 0.25, iou_lo: float = 0.35,
                 max_lost: int = 60, min_hits: int = 2, revive: bool = False, revive_app: float = 0.5,
                 revive_reach: float = 0.6, revive_grow: float = 0.04, max_speed: float = 8.0):
        self.max_speed = max_speed
        self.revive, self.revive_app, self.revive_reach, self.revive_grow = revive, revive_app, revive_reach, revive_grow
        self.revivals = 0
        self.revival_log: list[tuple[int, int, int]] = []  # (frame, track id, frames lost)
        self.hi, self.lo, self.new, self.iou_hi, self.iou_lo = hi, lo, new, iou_hi, iou_lo
        self.max_lost, self.min_hits = max_lost, min_hits
        self.tracks: list[LegacyTrack] = []
        self.spawns: list[tuple[int, int, bool]] = []  # (frame, id, near_a_lost_track)
        self.next_id = 1
        self.frame = -1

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
                        t.feat = f if t.feat is None else 0.9 * t.feat + 0.1 * f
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
                        if d > min(self.revive_reach + self.revive_grow * t.lost, 2.5):
                            continue
                        if courts is not None and t.court is not None and np.all(np.isfinite(courts[j])):
                            if np.linalg.norm(courts[j] - t.court) / max((frame - t.court_frame) / 30.0, 1 / 30.0) > self.max_speed:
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
                        t.feat = 0.9 * t.feat + 0.1 * feats[j]
                        if courts is not None and np.all(np.isfinite(courts[j])):
                            t.court, t.court_frame = courts[j].copy(), frame
                        self.revival_log.append((frame, t.tid, int(lost_before))); matched.add(lost_t[a_]); used_det.add(j); self.revivals += 1
        for j in np.where(hi)[0]:
            if j not in used_det and scores[j] >= self.new:
                # a new id that appears where a track was just lost is most likely a break of that track, not a new player
                bj = dets[j]; hj = bj[3] - bj[1]; cj = np.array([(bj[0] + bj[2]) / 2, (bj[1] + bj[3]) / 2])
                near = any(
                    0 < t.lost <= 60 and 0.6 < (t.box[3] - t.box[1]) / max(hj, 1) < 1.7
                    and np.linalg.norm(np.array([(t.box[0] + t.box[2]) / 2, (t.box[1] + t.box[3]) / 2]) - cj) < 0.8 * max(hj, 1)
                    for t in self.tracks)
                self.tracks.append(LegacyTrack(self.next_id, LegacyKalman(xyxy_to_z(dets[j])), float(scores[j]), frame, frame, feat=None if feats is None else feats[j].copy()))
                self.spawns.append((frame, self.next_id, bool(near)))
                self.next_id += 1
        self.tracks = [t for t in self.tracks if t.lost <= self.max_lost]
        out = []
        for t in self.tracks:
            if t.lost == 0 and t.confirmed:
                out.append((t.tid, t.box.copy(), t.score))
        return out


# ---- synthetic worlds ------------------------------------------------------------------------------------------------

def _hist(rng, k=16):
    v = rng.random(k) ** 3 + 1e-3
    return v / v.sum()


def busy_scene(n_frames=420, n_players=9, seed=0):
    """A crowded 30 fps world: players walk and cross, the camera pans, detections drop out for up to 2.5 s, come back
    displaced, and scores fall between the two thresholds. Returns one (boxes, scores, cam, feats, courts) per frame."""
    rng = np.random.default_rng(seed)
    x0 = rng.uniform(100, 1100, n_players); y0 = rng.uniform(250, 520, n_players)
    vx = rng.uniform(-5, 5, n_players); vy = rng.uniform(-1.5, 1.5, n_players); h = rng.uniform(70, 130, n_players)
    base = [_hist(rng) for _ in range(n_players)]
    gaps = [[(int(s), int(s + d)) for s, d in zip(rng.integers(20, n_frames - 90, 4), rng.choice([3, 8, 20, 45, 75], 4))] for _ in range(n_players)]
    jump = rng.uniform(-90, 90, (n_players, n_frames)) * (rng.random((n_players, n_frames)) < 0.01)  # rare sideways jumps
    out = []; pan = 0.0
    for f in range(n_frames):
        step = 2.5 * np.sin(f / 37.0); pan += step
        cam = None if f == 0 else np.array([[1.0, 0.0, -step], [0.0, 1.0, 0.0]])
        boxes, scores, feats, courts = [], [], [], []
        for p in range(n_players):
            if any(a <= f < b for a, b in gaps[p]):
                continue
            cx = x0[p] + vx[p] * f + 60 * np.sin(f / 23.0 + p) + jump[p, :f + 1].sum() - pan + rng.normal(0, 1.0)
            cy = y0[p] + vy[p] * f + rng.normal(0, 1.0); hh = h[p] * (1 + rng.normal(0, 0.02)); w = 0.4 * hh
            boxes.append([cx - w / 2, cy - hh / 2, cx + w / 2, cy + hh / 2])
            scores.append(float(rng.choice([0.9, 0.8, 0.55, 0.45, 0.3, 0.25], p=[0.5, 0.2, 0.1, 0.08, 0.07, 0.05])))
            ft = np.abs(base[p] + rng.normal(0, 0.004, 16)); feats.append(ft / ft.sum())
            courts.append([np.nan, np.nan] if rng.random() < 0.2 else [(cx + pan) / 40.0, cy / 40.0])
        out.append((np.array(boxes).reshape(-1, 4), np.array(scores), cam, np.array(feats).reshape(-1, 16), np.array(courts).reshape(-1, 2)))
    return out


def run(tr, scene, feats=True, courts=True):
    rows = []
    for f, (b, s, cam, ft, ct) in enumerate(scene):
        out = tr.update(b, s, f, cam, ft if feats else None, ct if courts else None)
        rows.append([(tid, box.tobytes(), score) for tid, box, score in out])
    return rows


def walkers(fps, seconds, players, gaps=(), noise=0.0, seed=0):
    """Players walking at constant speed, sampled at `fps`: players = [(x0 px, y0 px, vx px/s, vy px/s, height px)].
    gaps = [(player, from s, to s)]: no detection of that player in that time. One (boxes, scores) per frame.
    The same world sampled at another rate is the same call with another fps."""
    rng = np.random.default_rng(seed); out = []
    for k in range(int(round(seconds * fps))):
        t = k / fps; boxes = []
        for p, (x0, y0, vx, vy, h) in enumerate(players):
            if any(q == p and a <= t < b for q, a, b in gaps):
                continue
            cx, cy = x0 + vx * t + rng.normal(0, noise), y0 + vy * t + rng.normal(0, noise); w = 0.4 * h
            boxes.append([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2])
        out.append((np.array(boxes).reshape(-1, 4), np.full(len(boxes), 0.9)))
    return out


def ids_of(tr, frames):
    seen = set()
    for f, (b, s) in enumerate(frames):
        seen |= {tid for tid, _, _ in tr.update(b, s, f)}
    return seen


# ---- 1. nothing changes at 30 fps -------------------------------------------------------------------------------------

@pytest.mark.parametrize("revive,feats,courts", [(False, False, False), (True, True, True), (True, True, False), (False, True, True)])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_at_30_fps_ids_and_boxes_are_bit_for_bit_those_of_the_frame_counting_code(revive, feats, courts, seed):
    scene = busy_scene(seed=seed)
    old, new = LegacyTracker(revive=revive), Tracker(revive=revive, fps=30.0)
    a, b = run(old, scene, feats, courts), run(new, scene, feats, courts)
    assert a == b  # same ids, same box bytes, same scores, frame by frame
    assert old.spawns == new.spawns and old.revival_log == new.revival_log and old.next_id == new.next_id
    for t0, t1 in zip(old.tracks, new.tracks):  # and the whole filter state, not only what is reported
        assert t0.tid == t1.tid and t0.lost == t1.lost and t0.kf.x.tobytes() == t1.kf.x.tobytes() and t0.kf.P.tobytes() == t1.kf.P.tobytes()
        assert (t0.feat is None and t1.feat is None) or t0.feat.tobytes() == t1.feat.tobytes()
    # the world is hard enough to use every branch
    assert old.next_id > 15 and any(not near for *_, near in old.spawns) and sum(len(r) for r in a) > 2000
    if revive and feats:
        assert old.revivals >= 5 and max(lost for *_, lost in old.revival_log) > 40
    else:
        assert sum(near for *_, near in old.spawns) >= 15  # breaks that revival would have taken are flagged as near a lost track


def test_the_busy_world_uses_the_court_speed_check():
    scene = busy_scene(seed=0); with_court, without = LegacyTracker(revive=True), LegacyTracker(revive=True)
    run(with_court, scene, True, True); run(without, scene, True, False)
    assert with_court.revivals < without.revivals  # some revivals are refused for speed, so the comparison above covers that branch


def test_the_default_tracker_is_the_30_fps_tracker():
    scene = busy_scene(n_frames=200, seed=5)
    assert run(Tracker(revive=True), scene) == run(LegacyTracker(revive=True), scene) == run(Tracker(revive=True, fps=REF_FPS), scene)
    assert run(Tracker(max_lost=5), scene, False, False) == run(LegacyTracker(max_lost=5), scene, False, False)


def test_frozen_settings_file_still_describes_the_default_tracker():
    frozen = json.loads((ROOT / "results" / "vision" / "m0_redo_frozen_settings.json").read_text())["tracker"]
    tr = Tracker()
    assert (tr.hi, tr.lo, tr.new, tr.iou_hi, tr.iou_lo, tr.min_hits) == tuple(frozen[k] for k in ("hi", "lo", "new", "iou_hi", "iou_lo", "min_hits"))
    assert tr.max_lost == frozen["max_lost_frames"] == 60 and isinstance(tr.max_lost, int) and tr.max_lost_s == 2.0
    assert tr.near_lost == 60 and tr.near_lost_s == 2.0 and tr.fps == 30.0 and tr.dt == 1.0
    assert (tr.feat_keep, tr.feat_new) == (0.9, 0.1) and tr.revive_grow == 0.04 and tr.revive_grow_per_s == pytest.approx(1.2)
    s = tr.settings()
    assert s["max_lost_frames"] == 60 and s["max_lost_s"] == 2.0 and s["revive_grow_per_frame"] == 0.04 and s["fps"] == 30.0


def test_kalman_with_unit_interval_is_the_frozen_filter():
    rng = np.random.default_rng(3); z = xyxy_to_z(np.array([100.0, 200.0, 140.0, 300.0]))
    a, b = LegacyKalman(z), Kalman(z)
    for i in range(80):
        assert a.predict().tobytes() == b.predict().tobytes()
        if i % 7 not in (3, 4):
            m = z + np.array([4.0 * i, 1.0 * i, 0.0, 0.2 * i]) + rng.normal(0, 1, 4) * [1, 1, 0.01, 1]
            a.update(m); b.update(m)
        assert a.x.tobytes() == b.x.tobytes() and a.P.tobytes() == b.P.tobytes()


# ---- 2. the settings are times ---------------------------------------------------------------------------------------

def test_frame_counts_scale_with_the_frame_rate():
    assert Tracker(fps=60.0).max_lost == 120 and Tracker(fps=60.0).near_lost == 120  # 2 s
    assert Tracker(fps=59.94).max_lost == 120  # 119.88 rounds to 120
    assert Tracker(fps=nominal_fps(59.94)).fps == 60.0 and Tracker(fps=nominal_fps(29.97)).dt == 1.0
    assert Tracker(fps=15.0).max_lost == 30 and Tracker(fps=25.0).max_lost == 50 and Tracker(fps=120.0).near_lost == 240
    assert Tracker(max_lost=5, fps=60.0).max_lost == 10 and Tracker(max_lost=5).max_lost == 5
    assert Tracker(max_lost_s=1.0).max_lost == 30 and Tracker(max_lost_s=1.0, fps=60.0).max_lost == 60  # the setting in seconds wins
    assert Tracker(near_lost_s=1.0, fps=60.0).near_lost == 60 and Tracker(near_lost_s=1.0).near_lost == 30
    t = Tracker(fps=60.0)
    assert t.dt == 0.5 and t.max_lost_s == 2.0 and t.min_hits == 2  # min_hits is a count of detections, not a time
    assert t.feat_keep ** 2 == pytest.approx(0.9) and t.feat_keep + t.feat_new == pytest.approx(1.0)  # two frames at 60 forget what one does at 30
    assert t.settings()["revive_grow_per_frame"] == pytest.approx(0.02) and t.settings()["revive_grow_per_s"] == pytest.approx(1.2)
    for bad in (0, -30, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            Tracker(fps=bad)


def test_nominal_fps_known_answers():
    assert nominal_fps(29.97) == 30.0 and nominal_fps(30000 / 1001) == 30.0 and nominal_fps(59.94) == 60.0 and nominal_fps(60000 / 1001) == 60.0
    assert nominal_fps(23.976) == 24.0 and nominal_fps(23.98) == 24.0 and nominal_fps(119.88) == 120.0
    for exact in (30.0, 60.0, 25.0, 50.0, 24.0, 15.0, 120.0):
        assert nominal_fps(exact) == exact
    assert nominal_fps(29.9) == 29.9 and nominal_fps(59.8) == 59.8 and nominal_fps(27.5) == 27.5  # not a broadcast rate: left alone


def test_resolve_fps_known_answers():
    assert resolve_fps(0.0, 59.94) == (59.94, "header") and resolve_fps(None, 29.97) == (29.97, "header")
    assert resolve_fps(59.94, 30.0) == (59.94, "flag") and resolve_fps(30.0, 59.94) == (30.0, "flag")
    for broken in (0.0, None, float("nan"), float("inf"), -1.0, 0.5, 90000.0, "n/a"):
        assert resolve_fps(0.0, broken) == (30.0, "fallback")
    assert resolve_fps(None, None, fallback=25.0) == (25.0, "fallback")
    for bad in (-5.0, float("nan"), 5000.0):
        with pytest.raises(ValueError):
            resolve_fps(bad, 30.0)


# ---- 3. Kalman process noise for a constant-velocity model -----------------------------------------------------------

def _q2(p, v, dt):
    a, c, b = cv_process_noise(p, v, dt)
    return np.array([[a, c], [c, b]])


def _f2(dt):
    return np.array([[1.0, dt], [0.0, 1.0]])


def test_process_noise_known_answers():
    p, v = 5.0, 0.625  # the filter's own ratio: h/20 and h/160 at h = 100 px
    assert cv_process_noise(p, v, 1.0) == pytest.approx((25.0, 0.0, 0.390625), abs=1e-12)  # one reference frame: the frozen diagonal
    assert cv_process_noise(p, v, 0.5) == pytest.approx((12.5, -0.048828125, 0.1953125), abs=1e-12)  # worked by hand: p^2/2, -v^2/8, v^2/2
    # two half steps are one whole step; a double step is two whole steps (covariance carried through the motion model)
    h = _q2(p, v, 0.5); assert _f2(0.5) @ h @ _f2(0.5).T + h == pytest.approx(np.diag([25.0, 0.390625]), abs=1e-12)
    one = _q2(p, v, 1.0); assert _q2(p, v, 2.0) == pytest.approx(_f2(1.0) @ one @ _f2(1.0).T + one, abs=1e-12)
    for dt in (30 / 59.94, 0.5, 0.25, 1.2, 2.0, 30 / 25):  # n steps of dt add up to the noise of one step of n * dt, for any dt
        acc = np.zeros((2, 2))
        for _ in range(7):
            acc = _f2(dt) @ acc @ _f2(dt).T + _q2(p, v, dt)
        assert acc == pytest.approx(_q2(p, v, 7 * dt), rel=1e-10, abs=1e-12)
        assert np.linalg.eigvalsh(_q2(p, v, dt)).min() > 0  # a valid covariance
    assert np.linalg.eigvalsh(_q2(1e-2, 1e-5, 0.5)).min() > 0  # the aspect-ratio pair too
    with pytest.raises(ValueError):
        cv_process_noise(1.0, 4.0, 0.5)  # position noise too small against velocity noise: no such model


def test_uncertainty_after_one_second_without_detections_is_the_same_at_every_rate():
    z = xyxy_to_z(np.array([100.0, 200.0, 140.0, 300.0])); ref = None
    for fps in (30.0, 60.0, 15.0, 120.0, 10.0):
        k = Kalman(z, REF_FPS / fps); k.x[4:] = [4.0, -1.0, 0.0, 0.0]  # 4 px per 1/30 s to the right = 120 px/s
        for _ in range(int(fps)):
            k.predict()
        assert k.x[:4] == pytest.approx([240.0, 220.0, 0.4, 100.0])  # 120 px right and 30 px up in one second, whatever the rate
        if ref is None:
            ref = k.P.copy()
        assert k.P == pytest.approx(ref, rel=1e-9, abs=1e-9)
    # the frame-counting filter fed 60 fps frames lets the uncertainty grow as if two seconds had passed
    old = LegacyKalman(z)
    for _ in range(60):
        old.predict()
    assert old.P[0, 0] > 3 * ref[0, 0]


def test_filter_follows_a_constant_speed_equally_at_30_and_60():
    """Same walk at 150 px/s, 2 px detection noise per frame, 20 noise draws: after 3 s the velocity estimate is off by
    a few px/s at both rates (3.5 at 30 fps and 3.7 at 60 when this was written), within 10 percent of each other."""
    err = {}
    for fps in (30.0, 60.0):
        e = []
        for seed in range(20):
            rng = np.random.default_rng(seed); dt = REF_FPS / fps
            k = Kalman(xyxy_to_z(np.array([80.0, 200.0, 120.0, 300.0])), dt)
            for i in range(1, int(3 * fps)):
                t = i / fps; k.predict()
                k.update(np.array([100.0 + 150.0 * t + rng.normal(0, 2.0), 250.0 + rng.normal(0, 2.0), 0.4, 100.0]))
            e.append(abs(k.x[4] * REF_FPS - 150.0))  # velocity is kept per 1/30 s at every rate
        err[fps] = float(np.mean(e))
    assert err[30.0] < 15.0 and err[60.0] < 15.0 and err[60.0] <= err[30.0] * 1.1


# ---- 4. the tracker at 30 and at 60 ----------------------------------------------------------------------------------

PLAYERS = [(100.0, 250.0, 150.0, 0.0, 100.0), (900.0, 330.0, -120.0, 10.0, 110.0), (500.0, 420.0, 0.0, 0.0, 120.0), (300.0, 520.0, 60.0, -15.0, 90.0)]


@pytest.mark.parametrize("noise", [0.0, 1.0])
def test_constant_speed_players_get_the_same_ids_at_30_and_60(noise):
    counts = {}
    for fps in (30.0, 60.0, 59.94, 15.0):
        tr = Tracker(fps=nominal_fps(fps)); frames = walkers(fps, 5.0, PLAYERS, noise=noise, seed=1)
        per_frame = [len(tr.update(b, s, f)) for f, (b, s) in enumerate(frames)]
        counts[fps] = tr.next_id - 1
        assert per_frame[2:] == [4] * (len(frames) - 2)  # everyone tracked from the confirming frame on
    assert counts == {30.0: 4, 60.0: 4, 59.94: 4, 15.0: 4}


@pytest.mark.parametrize("noise", [0.0, 0.5])
def test_a_player_hidden_for_over_a_second_keeps_the_id_at_both_rates(noise):
    """Hidden for 1.2 s while walking at constant speed: 36 frames at 30 fps, 72 at 60. The limit is 2 s at both rates.
    The frame-counting tracker fed 60 fps frames drops the track after 60 frames (1 s) and makes a second id."""
    gaps = [(0, 2.0, 3.2)]
    assert len(ids_of(Tracker(fps=30.0), walkers(30.0, 5.0, PLAYERS[:1], gaps, noise, seed=2))) == 1
    assert len(ids_of(Tracker(fps=60.0), walkers(60.0, 5.0, PLAYERS[:1], gaps, noise, seed=2))) == 1
    assert len(ids_of(LegacyTracker(), walkers(30.0, 5.0, PLAYERS[:1], gaps, noise, seed=2))) == 1
    assert len(ids_of(LegacyTracker(), walkers(60.0, 5.0, PLAYERS[:1], gaps, noise, seed=2))) == 2
    assert len(ids_of(Tracker(fps=30.0), walkers(60.0, 5.0, PLAYERS[:1], gaps, noise, seed=2))) == 2  # the wrong rate given: as before


def test_a_track_is_dropped_after_two_seconds_at_both_rates():
    for fps in (30.0, 60.0):
        for hidden, alive in ((1.9, True), (2.1, False)):
            tr = Tracker(fps=fps); n0 = int(fps)
            for f in range(n0):
                tr.update(np.array([[100.0, 200.0, 140.0, 300.0]]), np.array([0.9]), f)
            for f in range(n0, n0 + int(round(hidden * fps))):
                tr.update(np.zeros((0, 4)), np.zeros(0), f)
            assert (len(tr.tracks) == 1) == alive, (fps, hidden)


def _revive_world(fps, shift_heights, hidden_s=0.5, court_jump_m=None):
    """One standing player (box 40 x 100), hidden for hidden_s, back `shift_heights` box heights to the side with the
    same jersey colour. Returns the number of ids and of revivals."""
    tr = Tracker(revive=True, fps=fps); feat = np.full((1, 16), 1 / 16.0); n0 = int(fps); f = 0
    def step(x, court_x):
        nonlocal f
        b = np.array([[x, 200.0, x + 40.0, 300.0]]) if x is not None else np.zeros((0, 4))
        c = None if court_jump_m is None else (np.array([[court_x, 5.0]]) if x is not None else np.zeros((0, 2)))
        tr.update(b, np.full(len(b), 0.9), f, None, feat[:len(b)], c); f += 1
    for _ in range(n0):
        step(100.0, 10.0)
    for _ in range(int(round(hidden_s * fps))):
        step(None, None)
    for _ in range(5):
        step(100.0 + 100.0 * shift_heights, 10.0 + (court_jump_m or 0.0))
    return tr.next_id - 1, tr.revivals


def test_revival_reach_grows_per_second_not_per_frame():
    # reach after 0.5 s hidden: 0.6 + 0.04 * 16 = 1.24 box heights at 30 fps (16 = 15 hidden frames and the frame of return),
    # 0.6 + 0.02 * 31 = 1.22 at 60
    for fps in (30.0, 60.0):
        assert _revive_world(fps, 1.0) == (1, 1)   # inside the reach: the same id
        assert _revive_world(fps, 1.5) == (2, 0)   # outside: a new id
    # counting frames at 60 fps would have let the reach grow to 0.6 + 0.04 * 31 = 1.84 and taken the far box
    assert 0.6 + Tracker().revive_grow * 31 > 1.5 > 0.6 + Tracker(fps=60.0).settings()["revive_grow_per_frame"] * 31


def test_court_speed_check_uses_real_seconds():
    # back 1.0 box height to the side after 0.5 s, and 3 m away on the court: about 6 m/s, allowed (limit 8 m/s)
    for fps in (30.0, 60.0):
        assert _revive_world(fps, 1.0, court_jump_m=3.0) == (1, 1)
        assert _revive_world(fps, 1.0, court_jump_m=5.0) == (2, 0)  # about 10 m/s: refused at both rates
    # dividing 31 frames by 30 at 60 fps would have read 5 m as 4.8 m/s and allowed it
    assert 5.0 / (31 / 30.0) < 8.0 < 5.0 / (31 / 60.0)


def test_near_a_lost_track_window_is_two_seconds_at_both_rates():
    for fps in (30.0, 60.0):
        for hidden, near in ((1.5, True), (1.95, True)):
            tr = Tracker(fps=fps, max_lost_s=10.0); n0 = int(fps); f = 0
            for _ in range(n0):
                tr.update(np.array([[100.0, 200.0, 140.0, 300.0]]), np.array([0.9]), f); f += 1
            for _ in range(int(round(hidden * fps)) - 1):
                tr.update(np.zeros((0, 4)), np.zeros(0), f); f += 1
            tr.update(np.array([[150.0, 200.0, 190.0, 300.0]]), np.array([0.9]), f)  # half a box height away: no overlap, a new id
            assert tr.spawns[-1][2] is near and tr.next_id == 3, (fps, hidden)
        tr = Tracker(fps=fps, max_lost_s=10.0); f = 0
        for _ in range(int(fps)):
            tr.update(np.array([[100.0, 200.0, 140.0, 300.0]]), np.array([0.9]), f); f += 1
        for _ in range(int(round(2.5 * fps))):
            tr.update(np.zeros((0, 4)), np.zeros(0), f); f += 1
        tr.update(np.array([[150.0, 200.0, 190.0, 300.0]]), np.array([0.9]), f)
        assert tr.spawns[-1][2] is False  # lost for longer than the 2 s window


# ---- 5. m0_track.py: --fps, the header rate and minutes of real time ---------------------------------------------------

def _m0_run(tmp_path, monkeypatch, header_fps, extra=(), n=12):
    pytest.importorskip("cv2"); pytest.importorskip("torch"); pytest.importorskip("transformers")
    import importlib.util
    import cv2
    spec = importlib.util.spec_from_file_location("m0_track", ROOT / "tools" / "vision" / "m0_track.py"); m0 = importlib.util.module_from_spec(spec)
    sys.modules["m0_track"] = m0; spec.loader.exec_module(m0)
    from msu_alpha.vision.detect import Det
    rng = np.random.default_rng(0); floor = np.full((360, 640, 3), (110, 160, 200), np.uint8); floor[:70] = (70, 70, 70)
    for x, y in zip(rng.integers(5, 635, 500), rng.integers(75, 355, 500)):
        cv2.circle(floor, (int(x), int(y)), 2, tuple(int(v) for v in rng.integers(0, 255, 3)), -1)
    people = [((200, 150, 240, 260), (245, 245, 245)), ((400, 150, 440, 260), (40, 40, 40))]

    def frames(path, start=0, stop=None, step=1):
        for i in range(n):
            im = floor.copy()
            for (x1, y1, x2, y2), col in people:
                im[y1:y2, x1:x2] = col
            yield i, im

    class FakeDetector:
        def __init__(self, *a, **k): pass

        def __call__(self, ims):
            return [[Det(*b, 0.9, "person") for b, _ in people] for _ in ims]

    made = []

    class SpyTracker(m0.Tracker):
        def __init__(self, *a, **k):
            super().__init__(*a, **k); made.append(self)

    monkeypatch.setattr(m0.video, "probe", lambda p: {"fps": header_fps, "frames": n, "width": 640, "height": 360})
    monkeypatch.setattr(m0.video, "frames", frames); monkeypatch.setattr(m0, "HFDetector", FakeDetector); monkeypatch.setattr(m0, "Tracker", SpyTracker)
    out = tmp_path / ("run_%s_%s" % (header_fps, "_".join(extra)))
    monkeypatch.setattr(sys, "argv", ["m0_track.py", "seg.mp4", "--out", str(out), "--device", "cpu", "--no-overlay", *extra]); m0.main()
    return json.loads((out / "m0_track.json").read_text()), json.loads((out / "tracks_rows.json").read_text())["tracks"], made[0]


def test_m0_track_reads_the_frame_rate_from_the_header_and_counts_real_minutes(tmp_path, monkeypatch):
    res, rows, tr = _m0_run(tmp_path, monkeypatch, 59.94)
    assert res["fps"] == 59.94 and res["fps_source"] == "header" and res["clip_seconds"] == round(12 / 59.94, 2)
    assert tr.fps == 60.0 and tr.max_lost == 120 and res["tracker_time_settings"]["max_lost_frames"] == 120 and res["tracker_time_settings"]["max_lost_s"] == 2.0
    minutes = 12 / 59.94 / 60  # two ids, neither at the frame edge, in 0.2 s
    assert res["track_ids_created"] == 2 and res["ids_created_not_at_frame_edge_per_min"] == round(2 / minutes, 1) == res["track_ids_created_per_min"]
    assert res["spawns_near_a_lost_track_per_min"] == 0.0


def test_m0_track_at_30_fps_reports_what_it_always_did(tmp_path, monkeypatch):
    res, rows, tr = _m0_run(tmp_path, monkeypatch, 30.0)
    assert res["fps"] == 30.0 and res["fps_source"] == "header" and tr.fps == 30.0 and tr.dt == 1.0 and tr.max_lost == 60
    assert res["ids_created_not_at_frame_edge_per_min"] == round(2 / (12 / 30 / 60), 1)  # the old formula
    # a 29.97 header: tracked exactly as a 30 fps clip (the settings were made on such clips), minutes counted with 29.97
    res2, rows2, tr2 = _m0_run(tmp_path, monkeypatch, 29.97)
    assert tr2.fps == 30.0 and tr2.dt == 1.0 and rows2 == rows and res2["fps"] == 29.97
    assert res2["ids_created_not_at_frame_edge_per_min"] == round(2 / (12 / 29.97 / 60), 1)
    # --fps 30 on that clip gives the earlier code's per-minute numbers back
    res3, rows3, _ = _m0_run(tmp_path, monkeypatch, 29.97, ("--fps", "30"))
    assert res3["fps_source"] == "flag" and res3["ids_created_not_at_frame_edge_per_min"] == res["ids_created_not_at_frame_edge_per_min"] and rows3 == rows


def test_m0_track_fps_flag_wins_and_a_header_without_a_rate_falls_back_to_30(tmp_path, monkeypatch):
    res, _, tr = _m0_run(tmp_path, monkeypatch, 30.0, ("--fps", "59.94"))
    assert res["fps"] == 59.94 and res["fps_source"] == "flag" and tr.fps == 60.0
    for broken in (0.0, float("nan")):
        res, _, tr = _m0_run(tmp_path, monkeypatch, broken)
        assert res["fps"] == 30.0 and res["fps_source"] == "fallback" and tr.fps == 30.0


def test_m0_track_overlay_is_encoded_at_the_clip_rate():
    src = (ROOT / "tools" / "vision" / "m0_track.py").read_text()
    assert '"-r", f"{fps:g}"' in src and '"-r", "30"' not in src and "/ 30 / 60" not in src
    assert f"{30.0:g}" == "30" and f"{59.94:g}" == "59.94"  # a 30 fps clip gets the same ffmpeg argument as before


# ---- 6. review: attempts to break it ---------------------------------------------------------------------------------

def _wild_scene(seed, n=260, n_players=10):
    """Another 30 fps world than busy_scene: players accelerate, the camera zooms and rolls a little, there are false
    detections and hard cuts (cam None after frame 0: the caller empties the tracks, as m0_track.py does)."""
    r = np.random.default_rng(500 + seed)
    pos = np.c_[r.uniform(50, 1230, n_players), r.uniform(200, 600, n_players)]; vel = r.normal(0, 4, (n_players, 2))
    h = r.uniform(50, 160, n_players); base = r.dirichlet(np.ones(32) * 0.3, n_players); hide = np.zeros(n_players, int); out = []
    for f in range(n):
        vel += r.normal(0, 0.6, (n_players, 2)); vel *= 0.97; pos += vel
        start = (r.random(n_players) < 0.015) & (hide == 0); hide[start] = r.integers(1, 90, start.sum()); vis = hide == 0; hide = np.maximum(hide - 1, 0)
        cam = None
        if f and r.random() > 0.01:
            s, th = 1 + r.normal(0, 0.002), r.normal(0, 0.001)
            cam = np.array([[s * np.cos(th), -s * np.sin(th), r.normal(0, 3)], [s * np.sin(th), s * np.cos(th), r.normal(0, 1)]])
            pos[:] = pos @ cam[:, :2].T + cam[:, 2]
        bx, sc, ft, ct = [], [], [], []
        for p in np.where(vis)[0]:
            c = pos[p] + r.normal(0, 1.5, 2); hh = h[p] * (1 + r.normal(0, 0.03)); w = hh * r.uniform(0.3, 0.5)
            bx.append([c[0] - w / 2, c[1] - hh / 2, c[0] + w / 2, c[1] + hh / 2]); sc.append(r.uniform(0.15, 0.99))
            v = np.abs(base[p] + r.normal(0, 0.003, 32)); ft.append(v / v.sum()); ct.append([np.nan, np.nan] if r.random() < 0.15 else list(pos[p] / 45))
        for _ in range(r.poisson(0.3)):
            c = r.uniform([0, 150], [1280, 700]); bx.append([c[0] - 20, c[1] - 50, c[0] + 20, c[1] + 50]); sc.append(r.uniform(0.2, 0.7))
            ft.append(np.full(32, 1 / 32)); ct.append([np.nan, np.nan])
        out.append((np.array(bx).reshape(-1, 4), np.array(sc), cam, np.array(ft).reshape(-1, 32), np.array(ct).reshape(-1, 2)))
    return out


def _run_wild(tr, scene):
    rows = []
    for f, (b, s, cam, ft, ct) in enumerate(scene):
        if f and cam is None:
            tr.tracks = []
        rows.append([(tid, box.tobytes(), score) for tid, box, score in tr.update(b, s, f, cam, ft, ct)])
    return rows


@pytest.mark.parametrize("cfg", [
    dict(revive=True, revive_app=0.3, revive_reach=0.9, revive_grow=0.07, max_speed=5.0),
    dict(max_lost=7), dict(max_lost=150, revive=True, min_hits=3),
    dict(hi=0.5, lo=0.1, new=0.6, iou_hi=0.3, iou_lo=0.4, max_lost=30, min_hits=1, revive=True)])
def test_settings_other_than_the_defaults_are_also_unchanged_at_30_fps(cfg):
    """The promise is for every old setting, not only the defaults: any value of the twelve old arguments gives the
    frame-counting code's output when fps is left out, is 30, is the integer 30, or is the nominal rate of a 29.97 header."""
    scene = _wild_scene(seed=len(cfg)); old = LegacyTracker(**cfg); a = _run_wild(old, scene)
    assert sum(len(r) for r in a) > 800 and (not cfg.get("revive") or old.revivals > 0)
    for kw in (dict(), dict(fps=30.0), dict(fps=30), dict(fps=nominal_fps(29.97)), dict(fps=nominal_fps(30000 / 1001))):
        new = Tracker(**cfg, **kw)
        assert _run_wild(new, scene) == a and new.spawns == old.spawns and new.revival_log == old.revival_log and new.max_lost == old.max_lost
    assert _run_wild(Tracker(**cfg, fps=60.0), scene) != a  # and the comparison can fail: another rate is another result


def test_the_twelve_old_arguments_keep_their_positions():
    args = (0.45, 0.2, 0.55, 0.25, 0.35, 40, 2, True, 0.4, 0.7, 0.05, 6.0); scene = _wild_scene(seed=9, n=200)
    assert _run_wild(Tracker(*args), scene) == _run_wild(LegacyTracker(*args), scene)


def test_the_whole_filter_is_the_same_filter_at_a_finer_frame_interval():
    """Known answer for predict and update together: a filter stepped at 60 or 120 fps that gets a detection only at
    the 30 fps instants must hold the 30 fps filter's state and covariance (the box height is constant here, so the
    noise terms, which scale with it, are the same in all three)."""
    rng = np.random.default_rng(0); z = xyxy_to_z(np.array([100.0, 200.0, 140.0, 300.0]))
    a, b, c = Kalman(z, 1.0), Kalman(z, 0.5), Kalman(z, 0.25)
    for i in range(1, 120):
        a.predict(); b.predict(); b.predict()
        for _ in range(4):
            c.predict()
        if i % 9 not in (4, 5, 6):  # with gaps of three reference frames
            m = np.array([120.0 + 5.0 * i + rng.normal(0, 2), 250.0 - 1.0 * i + rng.normal(0, 2), 0.4 + rng.normal(0, 0.01), 100.0])
            a.update(m); b.update(m); c.update(m)
        for k in (b, c):
            assert k.x == pytest.approx(a.x, rel=1e-9, abs=1e-9) and k.P == pytest.approx(a.P, rel=1e-9, abs=1e-9)


def test_a_60_fps_tracker_that_sees_only_every_second_frame_is_the_30_fps_tracker():
    """The same walk given to Tracker(fps=30) frame by frame and to Tracker(fps=60) with an empty frame in between
    (frame numbers doubled): same ids on every frame and the same boxes, through two hidden stretches of 1.2 and 1.9 s.
    The frame-counting code fed the doubled sequence loses both hidden players (72 and 114 frames, over its 60)."""
    gaps = [(0, 2.0, 3.2), (2, 1.0, 2.9)]; frames = walkers(30.0, 6.0, PLAYERS, gaps, noise=1.5, seed=4)
    t30, t60, legacy = Tracker(fps=30.0), Tracker(fps=60.0), LegacyTracker(); n = 0
    for f, (bx, sc) in enumerate(frames):
        o30, o60 = t30.update(bx, sc, f), t60.update(bx, sc, 2 * f); legacy.update(bx, sc, 2 * f)
        assert [tid for tid, _, _ in o30] == [tid for tid, _, _ in o60]
        for (_, b30, _), (_, b60, _) in zip(o30, o60):
            assert b60 == pytest.approx(b30, abs=1e-6); n += 1
        assert t60.update(np.zeros((0, 4)), np.zeros(0), 2 * f + 1) == []; legacy.update(np.zeros((0, 4)), np.zeros(0), 2 * f + 1)
    assert n > 600 and t30.next_id - 1 == t60.next_id - 1 == 4 and legacy.next_id - 1 == 6


def _turner(fps, hide, seed, amp=120.0):
    """One player (box 40 x 100) who runs, stops and reverses: up to 300 px/s and 760 px/s^2 (about 6 m/s and
    15 m/s^2 for a 2 m player, harder than a real cut), hidden from hide[0] to hide[1] seconds."""
    r = np.random.default_rng(seed); out = []
    for k in range(int(round(5 * fps))):
        t = k / fps; cx = 400 + amp * np.sin(2 * np.pi * t / 2.5) + r.normal(0, 1.0); cy = 300 + 40 * np.cos(2 * np.pi * t / 1.7) + r.normal(0, 1.0)
        out.append((np.zeros((0, 4)), np.zeros(0)) if hide[0] <= t < hide[1] else (np.array([[cx - 20, cy - 50, cx + 20, cy + 50]]), np.array([0.9])))
    return out


@pytest.mark.parametrize("hide,expected", [((9.0, 9.0), 1), ((1.4, 1.6), 1), ((1.4, 1.9), 2), ((0.5, 1.2), 2)])
def test_a_player_who_stops_and_turns_gets_the_same_number_of_ids_at_30_and_60(hide, expected):
    """Not constant speed: the filter's constant-velocity guess is wrong through the turn. The id count is the same at
    30, 60 and 59.94 fps, also where a long hidden stretch through the turn costs a second id at every rate."""
    for seed in range(3):
        for fps in (30.0, 60.0, 59.94):
            assert len(ids_of(Tracker(fps=nominal_fps(fps)), _turner(fps, hide, seed))) == expected, (fps, seed)


def test_header_rates_as_opencv_reports_them_and_rates_that_are_not_broadcast_rates():
    assert nominal_fps(29.97002997002997) == 30.0 and nominal_fps(59.94005994005994) == 60.0  # CAP_PROP_FPS of 30000/1001 and 60000/1001
    assert Tracker(fps=nominal_fps(resolve_fps(0.0, 29.97002997002997)[0])).dt == 1.0
    assert Tracker(fps=nominal_fps(resolve_fps(0.0, 59.94005994005994)[0])).max_lost == 120
    for whole in (1.0, 5.0, 100.0, 240.0, 1000.0):  # a whole rate is never moved (1000 is 1001 / 1.001, and is not 1001)
        assert nominal_fps(whole) == whole
    # a header a little off 29.97 is not a 30 fps clip: the tracker then runs with that rate (close to, not bit for bit, the 30 fps result)
    assert nominal_fps(29.96) == 29.96 and Tracker(fps=nominal_fps(29.96)).dt == pytest.approx(30 / 29.96) and Tracker(fps=29.96).max_lost == 60
