#!/usr/bin/env python3
"""Why tracks break, and whether a tracker setting repairs it: diagnosis and a truth-free plus known-answer comparison on
saved detections (decision record 03). Reads no video.

  PYTHONPATH=src python tools/vision/track_diagnose.py diagnose --runs PRIVATE_DIR --game G32 --out PRIVATE.json
  PYTHONPATH=src python tools/vision/track_diagnose.py compare  --runs PRIVATE_DIR --game G32 --out PRIVATE.json [--only a,b] [--ptz DIR] [--pairs 300]
  PYTHONPATH=src python tools/vision/track_diagnose.py verdict --runs - --game G32 --files "G32=a.json,b.json;G35=c.json" --out PRIVATE.json
PRIVATE_DIR holds the files of the clips notebook (vclips_dets_*, vclips_tracks_*, vclips_reg_*, vclips_H_*). For G30 and
G31 give the cache folder of the first Colab run (dets_G30_*, tracks_G30_*_v2_frozen.json); they have no camera position here.
Every output is an aggregate: counts and shares, no frame, box, track or name. Training games only (G30-G36, G38).

Replay. The cache has the median kit colour of a box, not the a/b histogram that online revival compares. A stand-in
histogram is made from the medians (a normal spread of STANDIN_SIGMA around them); "today" in a comparison is the default
tracker replayed with it, and "recorded_run" beside it is what the files hold.

Words. A SHOT ends at a frame whose camera motion failed AND whose people do not continue (under CONTINUES of the last
frame's confident boxes find a box at IoU 0.4). A failed camera motion inside a continuing picture is a FALSE RESET: the
tool m0_track.py throws all tracks away there. A shot with MIN_ACCEPTED or more frames with a camera position is a MAIN
view, any other a shot WITHOUT A CAMERA: close-ups and replays, but also main views the registration never placed. Those
whose people are no taller than in the game's main views are counted apart (at playing scale); no picture was looked at. An id is ON THE FLOOR when at least half of its frames with a camera position have the foot
point inside the court lines (referees count: nothing here tells them apart).

Judging a setting. Swap signs without truth (swap_signs), and real people set into real scenes with known identities
(crossings), scored by id_score.py. The settings tried are in SETTINGS; the rule is passes(). None was adopted.
Limits: the kit sign and a setting that gates on kit colour read the same colour, and the speed sign and gate_lost the same
court distance. gate_lost even uses the very limit of the speed sign (1 m + 8 m/s), so a better speed sign is by construction and
a better kit sign partly so; the crossings are not.
"""
import argparse, collections, copy, glob, json, os, sys
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from scipy.special import ndtr
sys.path.insert(0, str(Path(__file__).resolve().parent))
import id_score, team_assign
from msu_alpha.vision import court
from msu_alpha.vision.track import Track, Tracker, Kalman, iou_matrix, load_dets, xyxy_to_z, z_to_xyxy

TRAIN_GAMES = id_score.TRAIN_GAMES
ACCEPTED = ("init", "flow", "search")
STANDIN_SIGMA = 10.0
CONTINUES, MIN_ACCEPTED = 0.4, 30
EDGE_PX, EDGE_AHEAD = 25, 15          # an id that ends this near the picture's side or bottom, or is carried there within so many frames, left the picture
LO, NEW = 0.2, 0.5                    # what the tracker asks of a box: to carry a track on (its second pass), to start or revive one
LOOK = 5                              # frames after an end (before a start) whose state is voted on
BODY_M, SPEED, SLACK = 1.9, 8.0, 1.0  # box height in metres; the reach of a person during a gap
SUCCESSOR_S = 3.0
LAST_OK = "last seen height passes"
CAUSES = ("camera_motion_failed_tracks_thrown_away", "detection_there_but_not_matched", "detection_below_the_score_threshold", "floor_flag_false", "merged_or_hidden_behind_another_tracked_person", "detection_missing")


# ---- reading -------------------------------------------------------------------------------------------------------

class Clip:
    """The saved detections of one clip, its camera motion and (when there is one) its court registration."""

    def __init__(self, name: str, dets: dict, H=None, accepted=(), rows=None, wh=(1280, 720), fps: float = 30.0):
        self.name, self.d, self.wh, self.fps, self.rows = name, dets, wh, fps, rows
        self.frames = dets["cam_frame"].tolist(); self.n = len(self.frames)
        self.cam = {f: None if np.isnan(a).any() else a.astype(float).reshape(2, 3) for f, a in zip(self.frames, dets["cam"])}
        self.accepted = {int(f) for f in accepted}
        self.Hinv = {f: np.linalg.inv(H[f]) for f in self.accepted} if H is not None else {}
        self.Hinv_bridged = None   # with --ptz: the same with the short camera gaps filled; only a setting that asks for it sees them
        person = np.where(dets["label"] == "person")[0]; person = person[np.argsort(dets["frame"][person], kind="stable")]
        cut = np.searchsorted(dets["frame"][person], self.frames + [self.frames[-1] + 1])
        self.at = {}
        for k, f in enumerate(self.frames):
            i = person[cut[k]:cut[k + 1]]
            self.at[f] = {"box": dets["box"][i].astype(float), "score": dets["score"][i].astype(float), "floor": dets["floor"][i], "lab": dets["lab"][i].astype(float)}
        self._shots()

    def _shots(self):
        self.cuts, self.resets = [self.frames[0]], []
        for p, f in zip(self.frames, self.frames[1:]):
            if self.cam[f] is None:
                a, b = (self.at[k]["box"][self.at[k]["score"] >= 0.4] for k in (p, f))
                share = (iou_matrix(a, b).max(1) >= 0.4).mean() if len(a) and len(b) else 0.0
                (self.resets if share >= CONTINUES else self.cuts).append(f)
        self.shot_of = {f: int(np.searchsorted(self.cuts, f, side="right")) - 1 for f in self.frames}
        self.span = [(a, b - 1) for a, b in zip(self.cuts, self.cuts[1:] + [self.frames[-1] + 1])]
        acc = collections.Counter(self.shot_of[f] for f in self.accepted)
        self.main = [acc[s] >= MIN_ACCEPTED for s in range(len(self.span))]
        self.C, M = {}, np.eye(3)  # shot reference -> frame; a failed camera motion inside a shot counts as no motion
        for f in self.frames:
            M = np.eye(3) if f in self.cuts else M if self.cam[f] is None else np.vstack([self.cam[f], [0, 0, 1.0]]) @ M
            self.C[f] = M

    def carry(self, box, a: int, b: int):
        """A box of frame a moved with the camera to frame b of the same shot."""
        return Tracker._warp_box(np.asarray(box, float), (self.C[b] @ np.linalg.inv(self.C[a]))[:2])

    def court(self, box, f: int):
        """Foot point in court metres, or None without a camera position."""
        return None if f not in self.Hinv else court.apply_h(self.Hinv[f], np.array([[(box[0] + box[2]) / 2, box[3]]]))[0]


def allowed(game: str) -> str:
    if game not in TRAIN_GAMES:
        raise PermissionError(f"refused: {game!r} is not a development training game")
    return game


def load_clips(runs: str, game: str) -> list:
    allowed(game); out = []; team_assign.refuse_other_games(runs)
    for p in sorted(glob.glob(os.path.join(runs, f"vclips_dets_{game}_*.npz"))):
        tag = os.path.basename(p)[12:-4]; at = lambda k, e: os.path.join(runs, f"vclips_{k}_{tag}.{e}")
        reg = json.load(open(at("reg", "json"))); rec = json.load(open(at("tracks", "json")))["tracks"]
        out.append(Clip(tag, load_dets(p), np.load(at("H", "npy")), [r[0] for r in reg["rows"] if r[1] in ACCEPTED], rec))
    if not out:
        p = glob.glob(os.path.join(runs, f"dets_{game}_*.npz")); t = glob.glob(os.path.join(runs, f"tracks_{game}_*v2_frozen.json"))
        if len(p) != 1 or len(t) != 1:
            raise SystemExit(f"no detection files of {game} in the folder")
        out = [Clip(game, load_dets(p[0]), rows=json.load(open(t[0]))["tracks"])]
    return out


def add_bridge(clips: list, ptz_dir: str) -> None:
    """Fill the camera gaps of at most 5 frames as ptz_to_h.py --bridge does (camera_track.py, adopted and frozen)."""
    import ptz_to_h
    for c in clips:
        rec = json.load(open(os.path.join(ptz_dir, f"ptzloo_{c.name}_rows.json"))); H = np.load(os.path.join(ptz_dir, f"ptzloo_{c.name}_H.npy"))
        reg = ptz_to_h.convert(rec, H)[1]; Hb, rows, _ = ptz_to_h.bridge(rec, H, reg); first = rec["rows"][0]["frame"]
        c.Hinv_bridged = {**{r["frame"]: np.linalg.inv(Hb[r["frame"] - first]) for r in rows["rows"] if r["camera_source"] is not None}, **c.Hinv}


def by_id(rows) -> dict:
    """[frame, id, box, score] rows -> {id: (frames, boxes)} in time order."""
    d = collections.defaultdict(list)
    for r in rows:
        d[int(r[1])].append((int(r[0]), r[2]))
    return {t: (np.array([f for f, _ in sorted(v, key=lambda x: x[0])]), np.array([b for _, b in sorted(v, key=lambda x: x[0])], float)) for t, v in d.items()}


# ---- the settings that were tried ------------------------------------------------------------------------------------

@dataclass
class TrialTrack(Track):
    seen: list = field(default_factory=list)   # the last matched (width, height), newest last
    path: list = field(default_factory=list)   # the last (frame, court position), newest last
    light: list = field(default_factory=list)  # torso lightness of the last matched boxes, newest last
    floor_frame: int = -1                      # last frame matched to a box that stands on the floor


@dataclass(frozen=True)
class Repair:
    """The settings tried against broken tracks, each off by default. None is recommended: see the results file.
    hold_size: a lost track keeps the median size of its last 15 boxes, placed under its last top edge, instead of
        letting the filter go on shrinking or growing it (a box shrinks while someone steps in front, and 60 frames of
        that speed leave a box no person fits); its own motion fades by `fade` per 1/30 s.
    floor_keep_s: a confirmed track may go on with a box that fails the floor test for this long; such a box never starts
        or revives a track. update() then needs every detection with its floor flag.
    keep_camera_lost: a frame without a camera motion ends the tracks only when the people do not continue (camera_lost).
    revive_court_m: when both ends have a court position, revival allows 1 m plus max_speed times the gap, at most this many
        metres, instead of the picture distance from the coasted box.
    near_court_m: after the two overlap passes, a track lost for at most near_s takes a free box within this many metres of
        where its last court steps lead, whatever its colour.
    gate_lost: the overlap passes hand a box to a track that was lost for gate_after frames or more only when revival would
        too: within 1 m plus max_speed times the gap on the court (when both ends have a position) and with a like kit
        colour. The frozen tracker gives any overlapping box to a track lost for up to 2 s, unasked.
    kit_light: with torso Lab rows (labs), a lost track also refuses a box whose lightness is further than this from the
        median of its last 15 boxes; the a/b histogram of torso_feat cannot tell a white kit from a dark one.
    clear_by: a revival is refused when another lost track or another free box would do nearly as well (cost within this)."""
    hold_size: bool = False
    fade: float = 0.9
    floor_keep_s: float = 0.0
    keep_camera_lost: bool = False
    revive_court_m: float = 0.0
    near_court_m: float = 0.0
    near_s: float = 0.5
    clear_by: float = 0.0
    gate_lost: bool = False
    gate_after: int = 1
    kit_light: float = 0.0


class TrialTracker(Tracker):
    """The tracker of src/msu_alpha/vision/track.py with the settings of Repair added to a copy of its update(). It lives
    here and not in the package because no setting passed. With repair=None it gives the package's ids and boxes exactly
    (tests/vision/test_track_diagnose.py)."""

    def __init__(self, *a, repair: Repair | None = None, **k):
        super().__init__(*a, **k); self.repair = repair

    @property
    def wants_all_detections(self) -> bool:
        """True when update() must be given the boxes that fail the floor test too, with floor=..."""
        return self.repair is not None and self.repair.floor_keep_s > 0

    def camera_lost(self, dets: np.ndarray, scores: np.ndarray) -> bool:
        """Call before update() when the camera motion of a frame is missing: throws all tracks away, as a cut needs. With
        keep_camera_lost they stay (returns True) when at least 3 people were tracked in the last frame and at least half of
        them find a confident box at IoU 0.4 without any motion: the picture goes on, only its motion was not measured."""
        if self.repair is not None and self.repair.keep_camera_lost:
            now = [t.box for t in self.tracks if t.lost == 0 and t.confirmed]; d = dets[scores >= self.hi]
            if len(now) >= 3 and len(d) and (iou_matrix(np.array(now), d).max(1) >= 0.4).mean() >= 0.5:
                return True
        self.tracks = []
        return False

    def _remember(self, t: Track, box, court, on_floor: bool, frame: int, lab=None) -> None:
        """What the opt-in settings need of a matched box."""
        t.seen = (t.seen + [(box[2] - box[0], box[3] - box[1])])[-15:]
        if lab is not None and np.isfinite(lab[0]):
            t.light = (t.light + [float(lab[0])])[-15:]
        if on_floor:
            t.floor_frame = frame
        if court is not None and np.all(np.isfinite(court)):
            t.path = (t.path + [(frame, np.asarray(court, float))])[-10:]

    def _expected(self, t: Track, frame: int) -> np.ndarray:
        """Court position the track's last steps lead to, its speed held under max_speed."""
        (f0, a), (f1, b) = t.path[0], t.path[-1]
        if f1 - f0 < 3:
            return b
        v = (b - a) / (f1 - f0) * self.fps; v = v * min(1.0, self.max_speed / max(float(np.linalg.norm(v)), 1e-9))
        return b + v * (frame - f1) / self.fps

    def _take(self, t: Track, j: int, dets, scores, feats, courts, frame: int, labs=None) -> None:
        """Give box j to track t (near_court_m)."""
        t.kf.update(xyxy_to_z(dets[j])); t.score, t.last, t.hits, t.lost = float(scores[j]), frame, t.hits + 1, 0
        t.court, t.court_frame = courts[j].copy(), frame
        if feats is not None:
            t.feat = feats[j] if t.feat is None else self.feat_keep * t.feat + self.feat_new * feats[j]
        self._remember(t, dets[j], courts[j], True, frame, None if labs is None else labs[j])

    def update(self, dets: np.ndarray, scores: np.ndarray, frame: int, cam: np.ndarray | None = None, feats: np.ndarray | None = None, courts: np.ndarray | None = None, floor: np.ndarray | None = None, labs: np.ndarray | None = None):
        """dets: (n,4) xyxy; scores: (n,); cam: 2x3 affine mapping the previous frame to this one (or None).
        labs: (n,4) torso_lab rows, only read with Repair.kit_light. floor: (n,) floor flags, only with Repair.floor_keep_s; without it every box given stands on the floor."""
        self.frame = frame; R = self.repair
        if floor is not None and not self.wants_all_detections:
            raise ValueError("floor flags are only read with Repair.floor_keep_s; pass the boxes on the floor alone")
        ground = np.ones(len(scores), bool) if floor is None else np.asarray(floor, bool)
        for t in self.tracks:
            if cam is not None:  # move the state with the camera, then predict the player's own motion
                b = self._warp_box(z_to_xyxy(t.kf.x[:4]), cam)
                t.kf.x[:4] = xyxy_to_z(b)
                t.kf.x[4:6] *= 1.0
            if R is not None and R.hold_size and t.lost > 0:
                t.kf.x[4:6] *= R.fade ** self.dt; t.kf.x[6:8] = 0.0
            t.kf.predict()
        hi = (scores >= self.hi) & ground
        lo = (scores >= self.lo) & ~hi & ground
        tracks = [t for t in self.tracks]
        matched: set[int] = set()
        used_det: set[int] = set()

        def light_ok(t, j):
            if R.kit_light <= 0 or labs is None or not t.light or not np.isfinite(labs[j][0]):
                return True
            return abs(float(np.median(t.light)) - float(labs[j][0])) <= R.kit_light

        def allowed(t, j):  # may a lost track take box j? (gate_lost)
            if courts is not None and t.court is not None and np.all(np.isfinite(courts[j])) \
                    and np.linalg.norm(courts[j] - t.court) > 1.0 + self.max_speed * (frame - t.court_frame) / self.fps:
                return False
            if feats is not None and t.feat is not None and np.linalg.norm(np.sqrt(t.feat) - np.sqrt(feats[j])) / np.sqrt(2) > self.revive_app:
                return False
            return light_ok(t, j)

        def associate(det_idx, trk_idx, thr):
            if len(det_idx) == 0 or len(trk_idx) == 0:
                return
            tb = np.array([tracks[i].box for i in trk_idx])
            iou = iou_matrix(tb, dets[det_idx])
            if R is not None and R.gate_lost:
                for a_, b_ in zip(*np.where(iou >= thr)):
                    if tracks[trk_idx[a_]].lost >= R.gate_after and not allowed(tracks[trk_idx[a_]], det_idx[b_]):
                        iou[a_, b_] = 0.0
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
                    if R is not None:
                        self._remember(t, dets[det_idx[ci]], None if courts is None else courts[det_idx[ci]], bool(ground[det_idx[ci]]), frame, None if labs is None else labs[det_idx[ci]])
                    matched.add(trk_idx[ri]); used_det.add(det_idx[ci])

        all_idx = list(range(len(tracks)))
        associate(list(np.where(hi)[0]), all_idx, self.iou_hi)
        rest = [i for i in all_idx if i not in matched]
        associate(list(np.where(lo)[0]), rest, self.iou_lo)
        if R is not None and R.near_court_m > 0 and courts is not None:
            free = [j for j in np.where(hi)[0] if j not in used_det and np.all(np.isfinite(courts[j]))]
            near = [i for i in all_idx if i not in matched and tracks[i].confirmed and tracks[i].path and frame - tracks[i].path[-1][0] <= R.near_s * self.fps]
            if free and near:
                far = np.array([[np.linalg.norm(self._expected(tracks[i], frame) - courts[j]) for j in free] for i in near])
                for a_, b_ in zip(*linear_sum_assignment(np.minimum(far, 1e3))):
                    others = np.r_[np.delete(far[a_], b_), np.delete(far[:, b_], a_)]
                    h0, h1 = np.median([h for _, h in tracks[near[a_]].seen]), dets[free[b_]][3] - dets[free[b_]][1]
                    if far[a_, b_] <= R.near_court_m and (not len(others) or others.min() > 1.5 * far[a_, b_]) and 0.6 < h0 / max(h1, 1) < 1.7:
                        self._take(tracks[near[a_]], free[b_], dets, scores, feats, courts, frame, labs); matched.add(near[a_]); used_det.add(free[b_])
        if floor is not None:
            rest = [i for i in all_idx if i not in matched and tracks[i].confirmed and frame - tracks[i].floor_frame <= R.floor_keep_s * self.fps]
            associate(list(np.where((scores >= self.hi) & ~ground)[0]), rest, self.iou_lo)
        for i, t in enumerate(tracks):
            if i not in matched:
                t.lost += 1
                if R is not None and R.hold_size and t.lost == 1 and t.seen:  # the usual size under the last top edge
                    w_, h_ = np.median(np.array(t.seen), 0); top = t.kf.x[1] - t.kf.x[3] / 2
                    t.kf.x[1:4] = top + h_ / 2, w_ / max(h_, 1e-6), h_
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
                        if R is not None and R.revive_court_m > 0 and courts is not None and t.court is not None and np.all(np.isfinite(courts[j])):
                            m = float(np.linalg.norm(courts[j] - t.court)); d = m / 1.9  # in body heights, as the picture distance is
                            if m > min(1.0 + self.max_speed * (frame - t.court_frame) / self.fps, R.revive_court_m):
                                continue
                        elif d > min(self.revive_reach + self.revive_grow * (t.lost * self.dt), 2.5):
                            continue
                        if courts is not None and t.court is not None and np.all(np.isfinite(courts[j])) and not (R is not None and R.revive_court_m > 0):
                            if np.linalg.norm(courts[j] - t.court) / max((frame - t.court_frame) / self.fps, 1 / self.fps) > self.max_speed:
                                continue
                        app = float(np.linalg.norm(np.sqrt(t.feat) - np.sqrt(feats[j])) / np.sqrt(2))  # Hellinger
                        if app > self.revive_app or (R is not None and not light_ok(t, j)):
                            continue
                        cost[a_, b_] = d + 2 * app
                r, c = linear_sum_assignment(cost)
                for a_, b_ in zip(r, c):
                    if cost[a_, b_] < 1e5 and R is not None and R.clear_by > 0:
                        others = np.r_[np.delete(cost[a_], b_), np.delete(cost[:, b_], a_)]
                        if len(others) and others.min() - cost[a_, b_] < R.clear_by:
                            continue
                    if cost[a_, b_] < 1e5:
                        t = tracks[lost_t[a_]]; j = cand[b_]
                        lost_before = t.lost
                        t.kf.update(xyxy_to_z(dets[j]))
                        t.score, t.last, t.lost, t.hits = float(scores[j]), frame, 0, t.hits + 1
                        t.feat = self.feat_keep * t.feat + self.feat_new * feats[j]
                        if courts is not None and np.all(np.isfinite(courts[j])):
                            t.court, t.court_frame = courts[j].copy(), frame
                        if R is not None:
                            self._remember(t, dets[j], None if courts is None else courts[j], True, frame, None if labs is None else labs[j])
                        self.revival_log.append((frame, t.tid, int(lost_before))); matched.add(lost_t[a_]); used_det.add(j); self.revivals += 1
        for j in np.where(hi)[0]:
            if j not in used_det and scores[j] >= self.new:
                # a new id that appears where a track was just lost is most likely a break of that track, not a new player
                bj = dets[j]; hj = bj[3] - bj[1]; cj = np.array([(bj[0] + bj[2]) / 2, (bj[1] + bj[3]) / 2])
                near = any(
                    0 < t.lost <= self.near_lost and 0.6 < (t.box[3] - t.box[1]) / max(hj, 1) < 1.7
                    and np.linalg.norm(np.array([(t.box[0] + t.box[2]) / 2, (t.box[1] + t.box[3]) / 2]) - cj) < 0.8 * max(hj, 1)
                    for t in self.tracks)
                self.tracks.append(TrialTrack(self.next_id, Kalman(xyxy_to_z(dets[j]), self.dt), float(scores[j]), frame, frame, feat=None if feats is None else feats[j].copy()))
                if R is not None:
                    self._remember(self.tracks[-1], dets[j], None if courts is None else courts[j], True, frame, None if labs is None else labs[j])
                self.spawns.append((frame, self.next_id, bool(near)))
                self.next_id += 1
        self.tracks = [t for t in self.tracks if t.lost <= self.max_lost]
        out = []
        for t in self.tracks:
            if t.lost == 0 and t.confirmed:
                out.append((t.tid, t.box.copy(), t.score))
        return out


# ---- replay --------------------------------------------------------------------------------------------------------

def standin_feats(lab: np.ndarray, sigma: float = STANDIN_SIGMA) -> np.ndarray:
    """An 8 x 8 a/b histogram for each (L, a, b, spread) row: a normal spread around the medians; even when they are NaN."""
    e = np.arange(9) * 32.0; pa = np.diff(ndtr((e - lab[:, 1:2]) / sigma), axis=1); pb = np.diff(ndtr((e - lab[:, 2:3]) / sigma), axis=1)
    h = (pa[:, :, None] * pb[:, None, :]).reshape(len(lab), 64); bad = ~np.isfinite(lab).all(1); h[bad] = 1 / 64
    return h / h.sum(1, keepdims=True)


def replay(clip: Clip, settings: dict | None = None, make=TrialTracker, frames=None, extra=None, watch=None, hide=None) -> tuple[list, object]:
    """Run the tracker on the saved detections as m0_track.py --revive --H does. extra = {frame: dict of boxes added},
    hide = {frame: mask of the clip's own detections that are taken away} (both for the crossings). watch(tracker, frame,
    A, boxes, scores, feats, courts) is called before every update."""
    settings = dict(settings or {}); Hinv = clip.Hinv
    if settings.pop("bridged_camera", False):
        if clip.Hinv_bridged is None:
            raise SystemExit("this setting needs --ptz (the registration records the camera gaps are filled from)")
        Hinv = clip.Hinv_bridged
    tr = make(**{"revive": True, "fps": clip.fps, **settings}); rows = []; soft = getattr(tr, "wants_all_detections", False)
    for k, f in enumerate(clip.frames if frames is None else frames):
        d = clip.at[f]
        if hide and f in hide:
            d = {k_: v[~hide[f]] for k_, v in d.items()}
        if extra and f in extra:
            d = {k_: np.concatenate([d[k_], extra[f][k_]]) for k_ in d}
        if not soft:
            d = {k_: v[d["floor"]] for k_, v in d.items()}
        b, A = d["box"], None if k == 0 else clip.cam[f]; c = None
        if len(b) and Hinv:
            c = np.full((len(b), 2), np.nan)
            if f in Hinv:
                c = court.apply_h(Hinv[f], np.stack([(b[:, 0] + b[:, 2]) / 2, b[:, 3]], 1))
        ft = standin_feats(d["lab"]) if len(b) else None
        if A is None:
            if k == 0 or not hasattr(tr, "camera_lost"):
                tr.tracks = []
            else:
                tr.camera_lost(b[d["floor"]], d["score"][d["floor"]])
        if watch:
            watch(tr, f, A, b, d["score"], ft, c)
        more = {**({"floor": d["floor"]} if soft else {}), **({"labs": d["lab"]} if getattr(tr, "repair", None) else {})}
        rows += [(f, int(t), x, s) for t, x, s in tr.update(b, d["score"], f, A, ft, c, **more)]
    return rows, tr


# ---- who the ids are -------------------------------------------------------------------------------------------------

def place_of(clip: Clip, fr, bx) -> str:
    """on_the_floor, outside_the_lines, no_camera_position (main view) or shot_without_a_camera."""
    if not clip.main[clip.shot_of[int(fr[0])]]:
        return "shot_without_a_camera"
    p = [clip.court(b, f) for f, b in zip(fr.tolist(), bx) if f in clip.Hinv]
    if not p:
        return "no_camera_position"
    p = np.array(p); c = COURT
    inside = (np.abs(p[:, 0]) <= c["sideline_x_m"]) & (p[:, 1] >= c["end_line_y_m"]) & (p[:, 1] <= c["far_end_line_y_m"])
    return "on_the_floor" if inside.mean() >= 0.5 else "outside_the_lines"


COURT = court.court_block()


def lives(L) -> dict:
    L = np.asarray(L, float)
    if not len(L):
        return {"ids": 0}
    return {"ids": len(L), "boxes": int(L.sum()), "life_s_p10_p50_p90": [round(float(np.percentile(L, q)) / 30, 2) for q in (10, 50, 90)],
            "under_0.33_s": int((L < 10).sum()), "under_1_s": int((L < 30).sum()), "5_s_or_more": int((L >= 150).sum()),
            "life_of_an_average_box_s": round(float((L * L).sum() / L.sum()) / 30, 2)}


def reach(clip: Clip, a, b) -> float:
    """Metres between the end of a and the start of b = (frame, box): court metres when both have a camera position, else
    the picture distance of the feet carried with the camera, in body heights of BODY_M (a loose measure)."""
    p, q = clip.court(a[1], a[0]), clip.court(b[1], b[0])
    if p is not None and q is not None:
        return float(np.linalg.norm(p - q))
    w = clip.carry(a[1], a[0], b[0]); h = max(w[3] - w[1], b[1][3] - b[1][1], 1.0)
    return float(np.hypot((w[0] + w[2] - b[1][0] - b[1][2]) / 2, w[3] - b[1][3])) * BODY_M / h


def fewest_ids(clip: Clip, T: dict, ids) -> dict:
    """What a perfect linker could not go below, per shot: the smallest number of chains when an id may follow another
    that ended before it began and lies within SPEED (+ SLACK m), at any gap. Also the most ids seen in one frame. Both
    take every id as one person all its life."""
    chains = most = 0
    for s in range(len(clip.span)):
        I = [t for t in ids if clip.shot_of[int(T[t][0][0])] == s]
        if not I:
            continue
        M = np.zeros((len(I), len(I)), int)
        for i, a in enumerate(I):
            ea = (int(T[a][0][-1]), T[a][1][-1])
            for j, b in enumerate(I):
                sb = (int(T[b][0][0]), T[b][1][0])
                M[i, j] = sb[0] > ea[0] and reach(clip, ea, sb) <= SLACK + SPEED * (sb[0] - ea[0]) / clip.fps
        chains += len(I) - int((maximum_bipartite_matching(csr_matrix(M), perm_type="column") >= 0).sum())
        n = np.zeros(clip.span[s][1] + 2, int)
        for t in I:
            n[T[t][0]] += 1
        most += int(n.max())
    return {"fewest_chains": chains, "most_ids_in_one_frame_summed_over_shots": most}


# ---- why they break -------------------------------------------------------------------------------------------------

def near_edge(b, wh) -> bool:
    return b[0] < EDGE_PX or b[2] > wh[0] - EDGE_PX or b[3] > wh[1] - 5


def owners(rows) -> dict:
    d = collections.defaultdict(list)
    for r in rows:
        d[int(r[0])].append((int(r[1]), np.asarray(r[2], float)))
    return d


def state(clip: Clip, own: dict, tid: int, box, f: int, alive: set, score_thr: float) -> str:
    """What the detections of frame f say about a person expected at `box` who has no track there. alive = ids that had a
    box when this one was last seen: a detection that one of them took is another person's."""
    d = clip.at[f]; o = [(t, b) for t, b in own.get(f, []) if t != tid]
    others = np.array([b for t, b in o if t in alive]).reshape(-1, 4)
    v = iou_matrix(np.asarray(box)[None], d["box"])[0] if len(d["box"]) else np.zeros(0)
    free = v >= 0.35
    if len(others) and len(v):
        free &= iou_matrix(d["box"], others).max(1) < 0.7
    if free.any():
        if (free & d["floor"] & (d["score"] >= score_thr)).any():
            return CAUSES[1]
        if (free & ~d["floor"] & (d["score"] >= score_thr)).any():
            return CAUSES[3]
        return CAUSES[2]   # only weak ones (with or without the floor flag)
    if len(others):
        x = np.minimum(others[:, 2], box[2]) - np.maximum(others[:, 0], box[0]); y = np.minimum(others[:, 3], box[3]) - np.maximum(others[:, 1], box[1])
        if (np.clip(x, 0, None) * np.clip(y, 0, None)).max() >= 0.4 * (box[2] - box[0]) * (box[3] - box[1]):
            return CAUSES[4]
    return CAUSES[5]


def step_of(clip: Clip, fr, bx, k: int = 8) -> np.ndarray:
    """Own motion in pixels per frame over the first k boxes, camera motion taken out."""
    m = min(k, len(fr) - 1)
    if m < 2:
        return np.zeros(2)
    w = clip.carry(bx[0], int(fr[0]), int(fr[m])); mid = lambda b: np.array([(b[0] + b[2]) / 2, (b[1] + b[3]) / 2])
    return (mid(bx[m]) - mid(w)) / (fr[m] - fr[0])


def breaks(clip: Clip, rows, look: int = LOOK) -> dict:
    """Every end and start of an id in a main view, with its cause; ends are also paired with the id that takes over."""
    T, own, res = by_id(rows), owners(rows), set(clip.resets); E, S = [], []
    for t, (fr, bx) in T.items():
        s = clip.shot_of[int(fr[0])]
        if not clip.main[s]:
            continue
        lo, hi = clip.span[s]
        for side in ("end", "start"):
            back = side == "start"; e, box = (int(fr[0]), bx[0]) if back else (int(fr[-1]), bx[-1]); sg = -1 if back else 1
            v = step_of(clip, fr, bx) if back else step_of(clip, fr[-9:], bx[-9:])
            rec = {"id": t, "f": e, "box": box, "place": place_of(clip, fr, bx), "why": None, "gap": None}
            (S if back else E).append(rec)
            to = lambda k: clip.carry(box, e, e + sg * k) + np.tile(v * sg * min(k, 10), 2)
            # an id is written from its second matched frame on, so a start is looked at from two frames before
            first = 2 if back else 1
            if (e - lo <= 3) if back else (hi - e <= 2):
                rec["why"] = "clip_or_shot_border"; continue
            reset = [f for f in ((e, e - 1) if back else (e + 1, e + 2)) if f in res]
            if reset:
                rec["why"] = CAUSES[0]; continue
            ahead = [k for k in range(0, EDGE_AHEAD + 1) if lo <= e + sg * k <= hi]
            if any(near_edge(to(k), clip.wh) for k in ahead):
                rec["why"] = "edge_of_the_picture"; continue
            alive = {o for o, _ in own.get(e, [])}
            st = [state(clip, own, t, to(k), e + sg * k, alive, NEW if back else LO) for k in range(first, first + look) if lo <= e + sg * k <= hi]
            c = collections.Counter(st); rec["why"] = max(c, key=lambda x: (c[x], -st.index(x))) if st else "clip_or_shot_border"
            n = 0   # frames until a detection that would have done is there again at the carried place
            for k in range(first, 61):
                if not lo <= e + sg * k <= hi:
                    n = None; break
                if state(clip, own, t, to(k), e + sg * k, alive, NEW if back else LO) == CAUSES[1]:
                    break
                n += 1
            rec["absent"] = n
    # which new id carries an ended one on: nearest within reach, each used once
    if E and S:
        cost = np.full((len(E), len(S)), 1e6)
        for i, a in enumerate(E):
            for j, b in enumerate(S):
                g = b["f"] - a["f"]
                if a["why"] != "clip_or_shot_border" and 0 < g <= SUCCESSOR_S * clip.fps and clip.shot_of[a["f"]] == clip.shot_of[b["f"]] and a["id"] != b["id"]:
                    m = reach(clip, (a["f"], a["box"]), (b["f"], b["box"]))
                    if m <= min(SLACK + SPEED * g / clip.fps, 6.0):
                        cost[i, j] = m + 2 * g / clip.fps
        for i, j in zip(*linear_sum_assignment(cost)):
            if cost[i, j] < 1e5:
                E[i]["next"], E[i]["gap"] = S[j]["id"], S[j]["f"] - E[i]["f"]
    return {"ends": E, "starts": S}


def gate_log(clip: Clip) -> list:
    """In a replay of today's tracker: every id of a main view born away from a border, with the revival gates that kept the
    nearest lost id within reach from taking the box (None: no lost id within reach). [(id, gates or None)]."""
    out, last_box, prev = [], {}, []

    def judge(tr):
        f, pre, b, ft, c, n0 = prev.pop()
        for g, tid, _ in tr.spawns[n0:]:
            new = next((t for t in tr.tracks if t.tid == tid), None)
            if new is None or not clip.main[clip.shot_of[f]] or f - clip.span[clip.shot_of[f]][0] <= 3:
                continue
            j = int(np.argmax(iou_matrix(new.box[None], b)[0])); bj = b[j]; hj = bj[3] - bj[1]; best = None
            for t, (cx, cy, _, h), lost in pre:
                if t.lost == 0 or not t.confirmed:
                    continue
                at, box = last_box[t.tid]; m = reach(clip, (at, box), (f, bj))
                if m <= SLACK + SPEED * (f - at) / clip.fps and (best is None or m < best[0]):
                    best = (m, t, cx, cy, h, lost)
            if best is None:
                out.append((tid, None)); continue
            _, t, cx, cy, h, lost = best; why = []
            if not 0.6 < h / max(hj, 1) < 1.7:
                why.append("height_of_the_coasted_box")
                w = clip.carry(last_box[t.tid][1], last_box[t.tid][0], f)
                if 0.6 < (w[3] - w[1]) / max(hj, 1) < 1.7:
                    why.append(LAST_OK)
            if np.hypot(cx - (bj[0] + bj[2]) / 2, cy - (bj[1] + bj[3]) / 2) / max(hj, 1) > min(tr.revive_reach + tr.revive_grow * lost * tr.dt, 2.5):
                why.append("distance_from_the_coasted_box")
            if c is not None and t.court is not None and np.isfinite(c[j]).all() and np.linalg.norm(c[j] - t.court) / max((f - t.court_frame) / clip.fps, 1 / clip.fps) > tr.max_speed:
                why.append("speed")
            if np.linalg.norm(np.sqrt(t.feat) - np.sqrt(ft[j])) / np.sqrt(2) > tr.revive_app:
                why.append("colour")
            out.append((tid, tuple(why) or ("none",)))

    def watch(tr, f, A, b, sc, ft, c):
        if prev:
            judge(tr)
        pre = []
        for t in tr.tracks:
            if t.lost == 0:
                last_box[t.tid] = (t.last, t.box.copy())
            k = copy.deepcopy(t.kf)
            if A is not None:
                k.x[:4] = xyxy_to_z(Tracker._warp_box(t.box, A))
            pre.append((t, k.predict().copy(), t.lost + 1))
        prev.append((f, pre, b, ft, c, len(tr.spawns)))
    rows, tr = replay(clip, watch=watch)
    if prev:
        judge(tr)
    shown = {r[1] for r in rows}
    return [x for x in out if x[0] in shown]


def table(recs) -> dict:
    n = collections.Counter(r["why"] for r in recs); inner = [r for r in recs if r["why"] in CAUSES]; out = {"all": len(recs), "at_a_clip_or_shot_border": n["clip_or_shot_border"], "at_the_edge_of_the_picture": n["edge_of_the_picture"], "inside_the_picture": len(inner), "causes": {}}
    for c in CAUSES:
        R = [r for r in inner if r["why"] == c]; a = [r["absent"] for r in R if r.get("absent") is not None]
        out["causes"][c] = {"n": len(R), "share": round(len(R) / len(inner), 3) if inner else None,
                            **({"frames_until_a_usable_detection_p50_p90": [float(np.percentile(a, 50)), float(np.percentile(a, 90))], "none_within_2_s": int(sum(x >= 59 for x in a))} if a else {})}
    return out


def playing_scale(clips: list) -> dict:
    """{(clip name, shot): True} for the shots without a camera whose people (median height of the confident boxes) are no
    taller than in the tallest main view of the game: they may be main views the registration never placed."""
    h = {}
    for c in clips:
        for s, (a, z) in enumerate(c.span):
            v = np.concatenate([(d["box"][:, 3] - d["box"][:, 1])[d["score"] >= 0.4] for d in (c.at[f] for f in c.frames if a <= f <= z)])
            h[c.name, s] = (c.main[s], float(np.median(v)) if len(v) else np.inf)
    top = max((x for m, x in h.values() if m and np.isfinite(x)), default=-np.inf)
    return {k: x <= top for k, (m, x) in h.items() if not m}


def diagnose(clips: list) -> dict:
    ids = collections.defaultdict(list); E, S = [], []; low, seen, gates = collections.Counter(), collections.Counter(), collections.Counter(); resets = cuts = 0; seconds = collections.Counter()
    for c in clips:
        T = by_id(c.rows); P = {t: place_of(c, *v) for t, v in T.items()}; b = breaks(c, c.rows)
        for t, p in P.items():
            ids[p].append(len(T[t][0]))
        E += b["ends"]; S += b["starts"]; resets += len(c.resets); cuts += len(c.cuts) - 1
        for name, want in (("on_the_floor", ("on_the_floor",)), ("main_view_all", ("on_the_floor", "outside_the_lines", "no_camera_position")), ("all_ids", ("on_the_floor", "outside_the_lines", "no_camera_position", "shot_without_a_camera"))):
            q = fewest_ids(c, T, [t for t in T if P[t] in want]); low.update({(name, k): v for k, v in q.items()}); seen[name] += sum(p in want for p in P.values())
        for _, w in gate_log(c):
            gates["births"] += 1; gates["no_lost_id_within_reach"] += w is None
            w = set(w or ()); gates["height_refused_but_the_last_seen_height_would_pass"] += LAST_OK in w; w -= {LAST_OK}
            for x in w:
                gates["refused_by_" + x] += 1; gates["refused_by_" + x + "_alone"] += len(w) == 1
        for s, (a, z) in enumerate(c.span):
            seconds["main" if c.main[s] else "without_a_camera"] += (z - a + 1) / c.fps
    scale = playing_scale(clips); at_scale = sum(scale.get((c.name, c.shot_of[int(fr[0])]), False) for c in clips for fr, _ in by_id(c.rows).values())
    causes = lambda k: collections.Counter(r["why"] for c in clips for r in breaks(c, c.rows, k)["ends"])
    pool = pieces(clips) if clips[0].Hinv else []
    pairs = [r for r in E if r["why"] != "clip_or_shot_border" and r["gap"] is not None]; g = [r["gap"] for r in pairs]
    fl = lambda R: [r for r in R if r["place"] == "on_the_floor"]
    return {"clips": len(clips), "ids": sum(len(v) for v in ids.values()), "seconds": {k: round(v, 1) for k, v in seconds.items()}, "cuts_inside_clips": cuts, "false_resets": resets,
            "false_resets_in_main_views": sum(c.main[c.shot_of[f]] for c in clips for f in c.resets),
            "ids_by_place": {p: lives(v) for p, v in ids.items()}, "ids_without_a_camera_in_shots_at_playing_scale": at_scale, "all_lives": lives(sum(ids.values(), [])),
            "a_perfect_linker_needs_at_least": {n: {"ids_now": seen[n], **{k: v for (m, k), v in low.items() if m == n}} for n in seen},
            "ends_in_main_views": table(E), "starts_in_main_views": table(S),
            "ends_by_the_number_of_frames_looked_at": {str(k): {x: n[x] for x in CAUSES} for k, n in ((k, causes(k)) for k in (3, 5, 10, 20))},
            "the_crossings_are_drawn_from": {"clear_stretches": len(pool), "different_ids": len({x[:2] for x in pool})}, "ends_of_ids_on_the_floor": table(fl(E)), "starts_of_ids_on_the_floor": table(fl(S)),
            "ends_with_a_new_id_within_reach_in_3_s": {"n": len(g), "of_ends_not_at_a_border": sum(r["why"] != "clip_or_shot_border" for r in E), "gap_frames_p50_p90": [float(np.percentile(g, 50)), float(np.percentile(g, 90))] if g else None, "gap_over_the_2_s_window": int(sum(x > 60 for x in g)),
                                                       "by_cause_of_the_end": dict(collections.Counter(r["why"] for r in pairs))},
            "why_a_lost_track_was_not_revived_at_a_birth": dict(gates.most_common()), "the_size_of_a_lost_box": coasting(clips)}


# ---- judging a setting: swap signs without truth ----------------------------------------------------------------------

WINDOW, MARGIN = 10, 0.3   # boxes in a colour window; the confidence a kit group needs


def clean_colours(clip: Clip, rows) -> dict:
    """{id: [(frame, lab row)]} from the boxes that found their detection and overlap no other tracked box (IoU 0.3)."""
    own, out = owners(rows), collections.defaultdict(list)
    for f, L in own.items():
        B = np.array([b for _, b in L]); o = iou_matrix(B, B); np.fill_diagonal(o, 0); d = clip.at[f]
        if not len(d["box"]):
            continue
        v = iou_matrix(B, d["box"]); j = v.argmax(1)
        for i, (t, _) in enumerate(L):
            if o[i].max() < 0.3 and v[i, j[i]] >= 0.5 and np.isfinite(d["lab"][j[i]]).all():
                out[t].append((f, d["lab"][j[i]]))
    return out


def kit_model(clips: list):
    """Three kit groups fitted once per game on the recorded ids (30 clean boxes or more), the same for every setting."""
    X = [(np.median([r for _, r in v], 0), len(v)) for c in clips for v in clean_colours(c, c.rows).values() if len(v) >= 30]
    return team_assign.fit_teams([x for x, _ in X], [n for _, n in X])


def swap_signs(clip: Clip, rows, model) -> collections.Counter:
    """Signs of a wrong hand-over inside an id. kit: consecutive windows of WINDOW clean boxes, both confident, of different
    kit groups. speed: a step over missing frames that needs more than SPEED + SLACK, both ends with a camera position. A
    swap between two players of one team shows in neither."""
    n = collections.Counter()
    for v in clean_colours(clip, rows).values():
        L = [np.median([r for _, r in v[k:k + WINDOW]], 0) for k in range(0, len(v) - WINDOW + 1, WINDOW)]
        if len(L) > 1:
            g, m = team_assign.apply_teams(model, np.array(L)); g = [x for x, y in zip(g, m) if y >= MARGIN]
            n["kit_pairs"] += len(g) - 1 if g else 0; n["kit_changes"] += sum(a != b for a, b in zip(g, g[1:]))
    for fr, bx in by_id(rows).values():
        for i in np.where(np.diff(fr) > 1)[0]:
            p, q = clip.court(bx[i], int(fr[i])), clip.court(bx[i + 1], int(fr[i + 1])); n["steps_over_missing_frames"] += 1
            if p is not None and q is not None:
                n["speed_pairs"] += 1; n["speed_breaks"] += np.linalg.norm(p - q) > SLACK + SPEED * (fr[i + 1] - fr[i]) / clip.fps
    return n


# ---- judging a setting: crossings with known identities ------------------------------------------------------------------

HALF = 60   # frames on either side of the meeting


def pieces(clips: list, every: int = 20) -> list:
    """Stretches of 2 * HALF frames in which one recorded id is seen in at least 95 percent of the frames, is on the floor and
    overlaps nobody (IoU 0.3): (clip index, id, middle frame, {frame: index of its detection})."""
    out = []
    for ci, c in enumerate(clips):
        own = owners(c.rows); clear = collections.defaultdict(dict)
        for f, L in own.items():
            B = np.array([b for _, b in L]); o = iou_matrix(B, B); np.fill_diagonal(o, 0); d = c.at[f]
            v = iou_matrix(B, d["box"]) if len(d["box"]) else np.zeros((len(L), 1)); j = v.argmax(1)
            for i, (t, _) in enumerate(L):
                clear[t][f] = int(j[i]) if o[i].max() < 0.3 and v[i, j[i]] >= 0.6 and d["floor"][j[i]] else None
        for t, m in clear.items():
            fr = sorted(m)
            for mid in range(fr[0] + HALF, fr[-1] - HALF + 1, every):
                F = [f for f in range(mid - HALF, mid + HALF) if f in m]
                if len(F) >= 0.95 * 2 * HALF and all(m[f] is not None for f in F) and mid in m and c.main[c.shot_of[mid]] and c.shot_of[F[0]] == c.shot_of[F[-1]] \
                        and not any(f in c.resets for f in F) and place_of(c, np.array(F), [c.at[f]["box"][m[f]] for f in F]) == "on_the_floor":
                    out.append((ci, t, mid, {f: m[f] for f in F}))
    return out


def crossings(clips: list, kind: str, n: int = 150, seed: int = 0) -> list:
    """Real scenes with one more real person set into them, so that two identities are known. The added person (donor) is a clear
    stretch of another id, usually of another clip; its boxes, scores and colours are its own, its path keeps its shape,
    is scaled to the host's height and moved with the host's camera.
      cross  the two feet meet in the middle frame and the boxes are apart (IoU under 0.1) at both ends; whoever stands
             behind loses the detection while the one in front covers a drawn share (0.4 to 0.8) of the box or more;
      hide   the host is gone for 15 to 75 frames; the donor is first seen half way through, 0.3 to 1.5 body heights from
             where the host is then. A tracker that hands the host's id to the donor is caught here.
    A scene is (clip index, frames, boxes added per frame, own detections hidden per frame, truth rows)."""
    P = pieces(clips); rng = np.random.default_rng(seed); out = []; tries = 0
    while len(out) < n and tries < 60 * n and len(P) > 1:
        tries += 1; (ci, t, m, hj), (cd, td, md, dj) = (P[int(rng.integers(len(P)))] for _ in range(2)); c, d = clips[ci], clips[cd]
        if (ci, t) == (cd, td) or (ci == cd and abs(m - md) < 2 * HALF):
            continue
        hb, db = c.at[m]["box"][hj[m]], d.at[md]["box"][dj[md]]; hh = hb[3] - hb[1]; z = hh / max(db[3] - db[1], 1.0)
        share = rng.uniform(0.4, 0.8); gap = int(rng.integers(15, 76)); far = rng.uniform(0.3, 1.5); side = rng.choice([-1, 1]); dy = rng.choice([-1, 1]) * rng.uniform(0.03, 0.12) * hh
        aim = np.array([(hb[0] + hb[2]) / 2 + (side * far * hh if kind == "hide" else 0.0), hb[3] + dy]); src = np.array([(db[0] + db[2]) / 2, db[3]])
        add, hide, truth, near = {}, {}, [], {}
        for k in range(-HALF, HALF):
            f, g = m + k, md + k; D = c.at[f]; mask = np.zeros(len(D["box"]), bool); x = None
            if g in dj:
                q = d.carry(d.at[g]["box"][dj[g]], g, md); q = (q.reshape(2, 2) - src) * z + aim; x = c.carry(q.ravel(), m, f)
            if f in hj and x is not None:
                near[k] = iou_matrix(x[None], D["box"][hj[f]][None])[0, 0]
            gone_h = kind == "hide" and -gap / 2 <= k < gap / 2; gone_d = kind == "hide" and k < 0
            if gone_h and f in hj:   # the host and any second box on him
                mask |= iou_matrix(D["box"], D["box"][hj[f]][None])[:, 0] >= 0.5
            if x is not None and not gone_d:
                w = np.clip(np.minimum(D["box"][:, 2], x[2]) - np.maximum(D["box"][:, 0], x[0]), 0, None) * np.clip(np.minimum(D["box"][:, 3], x[3]) - np.maximum(D["box"][:, 1], x[1]), 0, None)
                area = (D["box"][:, 2] - D["box"][:, 0]) * (D["box"][:, 3] - D["box"][:, 1]); front = D["box"][:, 3] > x[3]
                seen = ~mask & (D["score"] >= 0.4)
                mask |= ~front & (w >= share * area)
                if not (seen & front & (w >= share * (x[2] - x[0]) * (x[3] - x[1]))).any():
                    e = d.at[g]; i = dj[g]; add[f] = {"box": x[None], "score": e["score"][i:i + 1], "floor": np.array([True]), "lab": e["lab"][i:i + 1]}
                    truth.append((f, "donor", x))
            if f in hj and not mask[hj[f]]:
                truth.append((f, "host", D["box"][hj[f]]))
            hide[f] = mask
        ends = [near.get(k, 0.0) for k in (*range(-HALF, -HALF + 5), *range(HALF - 5, HALF))]
        if kind == "cross" and (max(ends) >= 0.1 or max(near.values(), default=0) < 0.3):
            continue
        if min(sum(r[1] == w for r in truth) for w in ("host", "donor")) < 20:
            continue
        out.append((ci, list(range(m - HALF, m + HALF)), add, hide, truth))
    return out


def judge_crossings(clips: list, scenes: list, settings: dict | None = None, make=TrialTracker) -> dict:
    """The tracker on every scene, scored by id_score.py on the two known people only (boxes of others are left out)."""
    T, P, cuts, clean = [], [], [], 0
    for k, (ci, frames, add, hide, truth) in enumerate(scenes):
        off = k * 1000 - frames[0]; cuts.append(k * 1000); rows, _ = replay(clips[ci], settings, make, frames, add, None, hide)
        at = collections.defaultdict(list); got = collections.defaultdict(set)
        for f, who, b in truth:
            at[f].append((who, b)); T.append((f + off, who, b))
        for f, t, b, s in rows:
            v = iou_matrix(np.asarray(b)[None], np.array([x for _, x in at[f]]).reshape(-1, 4))[0] if at[f] else np.zeros(0)
            if len(v) and v.max() >= 0.5:
                P.append((f + off, t, b, s)); got[at[f][int(v.argmax())][0]].add(t)
        clean += len(got) == 2 and all(len(v) == 1 for v in got.values()) and got["host"] != got["donor"]
    if not scenes:
        return {"scenes": 0}
    r = id_score.score(T, P, cuts)
    return {"scenes": len(scenes), "scenes_without_break_or_swap": clean, **{k: r[k] for k in ("swaps", "ids_per_player_per_shot", "idf1", "assa", "purity", "true_positives", "truth_boxes")}}


def judge(clips: list, model, scenes: dict, settings: dict | None = None, make=TrialTracker, recorded: bool = False) -> dict:
    """One setting on one game. recorded: the files' own ids instead of a replay (no crossings)."""
    n = collections.Counter(); L = []; near = 0
    for c in clips:
        rows = c.rows if recorded else replay(c, settings, make)[0]; T = by_id(rows); n.update(swap_signs(c, rows, model))
        for fr, bx in T.values():
            L.append(len(fr)); p = place_of(c, fr, bx) if c.accepted else "on_the_floor"
            n["ids_in_main_views"] += p != "shot_without_a_camera"; n["ids_on_the_floor"] += p == "on_the_floor"; n["boxes_on_the_floor"] += len(fr) * (p == "on_the_floor")
    out = {"ids": len(L), "ids_in_main_views": n["ids_in_main_views"], "ids_on_the_floor": n["ids_on_the_floor"], "boxes": sum(L), "boxes_on_the_floor": n["boxes_on_the_floor"], **{k: v for k, v in lives(L).items() if k not in ("ids", "boxes")},
           "swap_signs": {"kit_changes": n["kit_changes"], "kit_window_pairs": n["kit_pairs"], "speed_breaks": n["speed_breaks"], "speed_pairs": n["speed_pairs"], "steps_over_missing_frames": n["steps_over_missing_frames"]}}
    if not recorded:
        out["known_identities"] = {k: judge_crossings(clips, v, settings, make) for k, v in scenes.items()}
    return out


_R = lambda **k: {"repair": Repair(**k)}
_ALL = dict(hold_size=True, floor_keep_s=0.5, keep_camera_lost=True, revive_court_m=5.0, clear_by=0.3)
SETTINGS = {"today": {}, "hold": _R(hold_size=True), "floor_0.5s": _R(floor_keep_s=0.5), "floor_2s": _R(floor_keep_s=2.0), "camera": _R(keep_camera_lost=True), "near": _R(near_court_m=1.0),
            "court": _R(revive_court_m=5.0), "hold_clear": _R(hold_size=True, clear_by=0.3), "hold_camera_clear": _R(hold_size=True, keep_camera_lost=True, clear_by=0.3),
            "hold_floor_camera_clear": _R(**{**_ALL, "revive_court_m": 0.0}), "hold_floor_camera_court": _R(**{**_ALL, "clear_by": 0.0}), "all": _R(**_ALL), "all_near": _R(**_ALL, near_court_m=1.0),
            "gate": _R(gate_lost=True), "gate_light": _R(gate_lost=True, kit_light=60.0), "gate_after3": _R(gate_lost=True, gate_after=3), "gate_hold": _R(gate_lost=True, hold_size=True), "gate_hold_light": _R(gate_lost=True, hold_size=True, kit_light=60.0),
            "gate_hold_clear": _R(gate_lost=True, hold_size=True, clear_by=0.3), "gate_hold_light_clear_camera": _R(gate_lost=True, hold_size=True, kit_light=60.0, clear_by=0.3, keep_camera_lost=True),
            "gate_hold_light_clear_camera_floor": _R(gate_lost=True, hold_size=True, kit_light=60.0, clear_by=0.3, keep_camera_lost=True, floor_keep_s=0.5)}
_GH = dict(gate_lost=True, hold_size=True, keep_camera_lost=True)
SETTINGS |= {"gate_hold_camera": _R(**_GH), "gate_hold_camera_floor": _R(**_GH, floor_keep_s=0.5), "gate_hold_light_camera_floor": _R(**_GH, floor_keep_s=0.5, kit_light=60.0),
             "gate_hold_light_camera_floor_near": _R(**_GH, floor_keep_s=0.5, kit_light=60.0, near_court_m=1.0),
             "gate_hold_light_camera_floor_court": _R(**_GH, floor_keep_s=0.5, kit_light=60.0, revive_court_m=5.0),
             "gate_hold_light_camera_floor_bridged": {**_R(**_GH, floor_keep_s=0.5, kit_light=60.0), "bridged_camera": True}}


RULE = {"G32": {"ids": 0.90, "boxes": 0.99, "kit": 1.0, "speed": True, "crossings": True}, "G35": {"ids": 0.95, "boxes": 0.99, "kit": 1.0, "speed": True, "crossings": True},
        "G30": {"ids": 1.0, "boxes": 0.99, "kit": 1.1, "speed": False, "crossings": False}, "G31": {"ids": 1.0, "boxes": 0.99, "kit": 1.1, "speed": False, "crossings": False}}


def passes(game: str, today: dict, got: dict) -> dict:
    """The acceptance rule, written before any setting was run: {condition: held}. All must hold on G32 (choice), G35 (one
    confirmation), G30 and G31 (nothing got worse)."""
    R = RULE[game]; share = lambda d, a, b: d["swap_signs"][a] / max(d["swap_signs"][b], 1)
    out = {"ids_in_main_views": got["ids_in_main_views"] <= R["ids"] * today["ids_in_main_views"], "boxes": got["boxes"] >= R["boxes"] * today["boxes"],
           "kit_change_share": share(got, "kit_changes", "kit_window_pairs") <= R["kit"] * share(today, "kit_changes", "kit_window_pairs")}
    if R["speed"]:
        out["speed_break_share"] = share(got, "speed_breaks", "speed_pairs") <= share(today, "speed_breaks", "speed_pairs")
    for k in ("cross", "hide") if R["crossings"] else ():
        a, b = today["known_identities"][k], got["known_identities"][k]; out[k + "_swaps"] = b["swaps"] <= a["swaps"]; out[k + "_idf1"] = b["idf1"] >= a["idf1"]
    return out


def coasting(clips: list, at=(1, 15, 30, 60)) -> dict:
    """What today's filter does to the size of a lost box: its height over the last seen one after so many missed frames."""
    far = {k: [] for k in at}
    for c in clips:
        seen = {}

        def watch(tr, f, *_):
            for t in tr.tracks:
                h = t.box[3] - t.box[1]
                if t.lost == 0:
                    seen[t.tid] = h
                elif t.lost in far and t.confirmed:
                    far[t.lost].append(h / seen[t.tid])
        replay(c, watch=watch)
    return {f"after_{k}_missed_frames": {"n": len(v), "height_ratio_p10_p50_p90": [round(float(np.percentile(v, q)), 2) for q in (10, 50, 90)],
                                         "share_outside_the_revival_height_gate": round(float(np.mean([not 0.6 < x < 1.7 for x in v])), 3)} for k, v in far.items() if v}


def compare(clips: list, names, n: int = 150, seed: int = 0) -> dict:
    model = kit_model(clips); scenes = {k: crossings(clips, k, n, seed) for k in ("cross", "hide")} if clips[0].Hinv else {}
    return {"recorded_run": judge(clips, model, scenes, recorded=True), **{k: judge(clips, model, scenes, SETTINGS[k]) for k in names}}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("what", choices=("diagnose", "compare", "verdict")); ap.add_argument("--runs", required=True)
    ap.add_argument("--game", required=True); ap.add_argument("--out", required=True); ap.add_argument("--only", default=""); ap.add_argument("--pairs", type=int, default=150); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--ptz", default="")
    ap.add_argument("--files", default="", help="verdict: GAME=compare output[,more][;GAME=...]")
    a = ap.parse_args(argv)
    if a.what == "verdict":
        res = {}
        for part in a.files.split(";"):
            g, names = part.split("="); d = {}
            for f in names.split(","):
                d.update(json.loads(Path(f).read_text()))
            res[allowed(g)] = {k: {**(h := passes(g, d["today"], v)), "all_hold": all(h.values())} for k, v in d.items() if k not in ("today", "recorded_run")}
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n"); print(json.dumps(res, indent=1)); return
    clips = load_clips(a.runs, a.game)
    if a.ptz:
        add_bridge(clips, a.ptz)
    res = diagnose(clips) if a.what == "diagnose" else compare(clips, a.only.split(",") if a.only else list(SETTINGS), a.pairs, a.seed)
    text = json.dumps(res, indent=1, default=lambda x: x.item())
    Path(a.out).write_text(text + "\n"); print(text)


if __name__ == "__main__":
    main()
