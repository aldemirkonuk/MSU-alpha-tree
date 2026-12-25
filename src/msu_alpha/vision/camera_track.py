"""Bridging short gaps between accepted cameras of one registered clip, and the held-out test of it. Opt-in.

Decision record results/vision/decisions/02-court-registration.md, amendment "bridging short camera gaps". Between the two
accepted cameras a and b beside a gap of at most `limit` frames, pan (the short way round), tilt and ln(focal length) go in a
straight line; the camera centre is the record's own. Accepted cameras never change and nothing is extrapolated. A filled
camera is an assumption about how a camera moves, NOT a measurement: it is marked, never counted as accepted, and a speed
that uses one says so. The whole gap stays open when any veto of VETOES holds.

The rules of what a cut, a jump, a refused frame and a point on the court are belong to tools/vision/ptz_clip_check.py and
tools/vision/ptz_to_h.py; they are passed in as Rules, so there is one copy of each. Everything here is pure: no file is read.
"""
from __future__ import annotations

from typing import Callable, NamedTuple

import numpy as np

from msu_alpha.vision import ptz

VETOES = ("jump", "bad_frame_inside", "clip_end", "floor_step", "no_source_near")   # numbered 1 to 5 in the decision
BAD = ("lost", "chained", "absurd_fit")   # refusals after which the frame may not show the main camera's view at all
JUMP_SCALE = 0.5            # veto 1 uses half the cut limits: stricter than the cut rule, so it holds at every cut too
NEAR_FRAMES = 5             # a test stretch is hard when a frame without an accepted camera lies this near to a border
MOVE_SHARE, MOVE_M = 0.25, 0.02   # a test stretch matches a real gap when its floor movement per frame is within the wider of these
MIN_MEASURED = 0.5          # a speed window needs at least this share of measured frames


class Rules(NamedTuple):
    turn: Callable              # ptz_clip_check.turn
    is_jump: Callable           # ptz_clip_check.is_jump
    segments: Callable          # ptz_clip_check.segments
    reason: Callable            # ptz_clip_check.reason
    on_court: Callable          # ptz_clip_check.on_court
    points_uv: tuple            # ptz_clip_check.POINTS_UV
    floor_steps: Callable       # ptz_to_h.floor_steps
    jump_m: float               # ptz_to_h.JUMP_M
    court: dict                 # court.court_block()


class Clip:
    """One private record of ptz_sequence.py --loo-clip with its homographies, looked up by frame number."""

    def __init__(self, rec: dict, H: np.ndarray, rules: Rules):
        self.rec, self.H, self.rules = rec, np.asarray(H, float), rules
        self.C, self.fps, self.shape = np.asarray(rec["C"], float), rec["frames_per_second"], tuple(rec["picture"])
        self.pp = (self.shape[1] / 2, self.shape[0] / 2)
        self.rows = {r["frame"]: r for r in rec["rows"]}
        self.first, self.last = min(self.rows), max(self.rows)
        self.ok = [k for k in sorted(self.rows) if self.rows[k]["accepted"] and self.rows[k].get("in_step", True)]
        self.place = {k: i for i, k in enumerate(self.ok)}
        self.px = np.array([(u * self.shape[1], v * self.shape[0]) for u, v in rules.points_uv])
        self._floor: dict[int, np.ndarray] = {}

    def cam(self, k: int) -> tuple[float, float, float]:
        r = self.rows[k]
        return r["pan"], r["tilt"], r["f"]

    def floor(self, cam) -> np.ndarray:
        return ptz.to_floor(self.C, *cam, self.px, pp=self.pp)

    def floor_at(self, k: int) -> np.ndarray:
        if k not in self._floor:
            self._floor[k] = self.floor(self.cam(k))
        return self._floor[k]

    def names(self, k: int) -> frozenset:
        return frozenset(s["keyframe"] for s in self.rows[k]["keyframes"])

    def gaps(self) -> list[tuple[int | None, int | None]]:
        """The accepted frames (before, after) of every stretch without one; None at the clip's start or end."""
        if not self.ok:
            return [(None, None)]
        out = [(a, b) for a, b in zip(self.ok, self.ok[1:]) if b > a + 1]
        return ([(None, self.ok[0])] if self.ok[0] > self.first else []) + out + ([(self.ok[-1], None)] if self.ok[-1] < self.last else [])


def line(a: dict, b: dict, k: int, turn: Callable) -> tuple[float, float, float]:
    """The camera (pan, tilt, f) of frame k on the straight line between the rows a and b. The pan is unwrapped for this pair only."""
    s = (k - a["frame"]) / (b["frame"] - a["frame"])
    return (float(a["pan"] + s * turn(a["pan"], b["pan"])), float(a["tilt"] + s * (b["tilt"] - a["tilt"])),
            float(np.exp(np.log(a["f"]) + s * (np.log(b["f"]) - np.log(a["f"])))))


def floor_gap(X: np.ndarray, Y: np.ndarray, on: np.ndarray) -> float:
    """Largest distance (m) between the floor points X and Y of the same picture points, over those marked `on`. A distance
    that is not finite (one camera looks over the horizon) is infinite, and so is a frame without any point on the court."""
    d = np.linalg.norm(X - Y, axis=1)[on]
    return float(np.where(np.isfinite(d), d, np.inf).max()) if len(d) else np.inf


def _pair_vetoes(clip: Clip, a: int, b: int) -> set[str]:
    """Vetoes 1 and 4, which need only the accepted cameras outside the stretch: a, b and one accepted neighbour on each side
    (all that floor_steps looks at for this step), so whatever lies between a and b has no say, accepted or not."""
    r, i, j = clip.rules, clip.place[a], clip.place[b]
    out = {"jump"} if r.is_jump(clip.rows[a], clip.rows[b], clip.fps, scale=JUMP_SCALE) else set()
    around = clip.ok[max(i - 1, 0):i + 1] + clip.ok[j:j + 2]
    off = r.floor_steps(clip.H, around, clip.shape)[1][around.index(a)]
    return out if off <= r.jump_m else out | {"floor_step"}


def gap_vetoes(clip: Clip, a: int | None, b: int | None) -> set[str]:
    """Every veto that holds for the real gap between the accepted frames a and b; empty = the gap may be filled."""
    if a is None or b is None:
        return {"clip_end"}
    r, out, inside = clip.rules, _pair_vetoes(clip, a, b), range(a + 1, b)
    if any(k not in clip.rows or not clip.rows[k].get("in_step", True) or r.reason(clip.rows[k]) in BAD for k in inside):
        out.add("bad_frame_inside")
    for k in inside:
        cam = line(clip.rows[a], clip.rows[b], k, r.turn)
        px = ptz.floor_pixels(clip.C, cam, r.court, clip.shape, pp=clip.pp)
        if not any(ptz.disagreement_m(clip.C, cam, (s["pan"], s["tilt"], s["f"]), px, pp=clip.pp) <= ptz.ACCEPT_M
                   for s in clip.rows.get(k, {}).get("keyframes", [])):
            out.add("no_source_near"); break
    return out


def bridge(clip: Clip, limit: int) -> dict:
    """The clip with its short gaps filled: "H" (NaN where there is no camera; accepted ones are the record's own, bit for bit),
    "rows" (one per frame, see the keys) and "gaps" (per gap: length, None or the set of vetoes, whether it was filled)."""
    H = np.full((clip.last + 1, 3, 3), np.nan); H[clip.ok] = clip.H[clip.ok]
    ok = np.array(clip.ok, int); rows, gaps = {}, []
    for k in range(clip.first, clip.last + 1):
        here = k in clip.place; r = clip.rows.get(k, {})
        rows[k] = {"frame": k, "camera_source": "measured" if here else None, "accepted": bool(r.get("accepted", False)), "gap_len": 0, "anchor_frames": None,
                   "frames_to_nearest_measured": int(np.abs(ok - k).min()) if len(ok) else None, **dict(zip(("pan", "tilt", "f"), clip.cam(k) if here else (None,) * 3))}
    for a, b in clip.gaps():
        lo, hi = clip.first if a is None else a + 1, clip.last if b is None else b - 1; g = hi - lo + 1
        vetoes = gap_vetoes(clip, a, b) if g <= limit else None; fill = vetoes == set()
        gaps.append({"a": a, "b": b, "len": g, "vetoes": vetoes, "filled": fill})
        for k in range(lo, hi + 1):
            rows[k]["gap_len"] = g
            if fill:
                cam = line(clip.rows[a], clip.rows[b], k, clip.rules.turn)
                H[k] = ptz.homography(clip.C, *cam, pp=clip.pp)
                rows[k].update(camera_source="filled", anchor_frames=[a, b], pan=cam[0], tilt=cam[1], f=cam[2])
    return {"H": H, "rows": [rows[k] for k in sorted(rows)], "gaps": gaps}


# ------------------------------------------------------------------ which frames can carry a speed
def runs(rows: list[dict], breaks) -> list[tuple[int, int]]:
    """(first, last) index of the stretches of consecutive rows with a camera, cut at the frame numbers in breaks."""
    out: list[list[int]] = []
    for i, r in enumerate(rows):
        if r["camera_source"] is None:
            continue
        if out and out[-1][1] == i - 1 and r["frame"] == rows[i - 1]["frame"] + 1 and r["frame"] not in breaks:
            out[-1][1] = i
        else:
            out.append([i, i])
    return [tuple(x) for x in out]


def speed_windows(rows: list[dict], breaks, half: int) -> list[dict]:
    """The frames at which a person standing on the floor throughout could be given a speed: the window of `half` frames on
    either side lies inside one run and at least MIN_MEASURED of it is measured. uses_filled = a filled camera is in the window."""
    m = np.cumsum([0] + [r["camera_source"] == "measured" for r in rows]); n = 2 * half + 1; out = []
    for s, e in runs(rows, breaks):
        for i in range(s + half, e - half + 1):
            got = int(m[i + half + 1] - m[i - half])
            if got >= MIN_MEASURED * n:
                out.append({"frame": rows[i]["frame"], "uses_filled": got < n, "filled_itself": rows[i]["camera_source"] == "filled", "measured_share": got / n})
    return out


# ------------------------------------------------------------------ the held-out test
def movement(clip: Clip, a: int, b: int) -> float:
    """Largest floor displacement (m per frame) of the picture points between the cameras of a and b; points on the court in a."""
    X = clip.floor_at(a)
    return floor_gap(X, clip.floor_at(b), clip.rules.on_court(X, clip.rules.court)) / (b - a)


def candidates(clip: Clip, g: int) -> list[dict]:
    """Every stretch of g consecutive accepted frames with an accepted frame on each side inside one segment, overlapping ones
    included. hard = the borders were matched to different keyframes, or a frame without an accepted camera lies within NEAR_FRAMES."""
    out = []
    for s, e in clip.rules.segments([clip.rows[k] for k in clip.ok], clip.fps):
        for a in range(s, e - g):
            b = a + g + 1
            near = any(k not in clip.place for k in range(max(clip.first, a - NEAR_FRAMES), min(clip.last, b + NEAR_FRAMES) + 1))
            out.append({"a": a, "b": b, "hard": near or clip.names(a) != clip.names(b)})
    return out


def overlaps(p: dict, q: dict) -> bool:
    """Two stretches of one clip overlap when they share more than a border frame."""
    return p["a"] < q["b"] and q["a"] < p["b"]


def greedy(blocks: list[dict]) -> list[dict]:
    """The stretches of one clip that do not overlap, taken from the start."""
    out: list[dict] = []
    for x in sorted(blocks, key=lambda x: x["a"]):
        if not out or not overlaps(out[-1], x):
            out.append(x)
    return out


def score(clip: Clip, a: int, b: int) -> dict:
    """Hides the accepted cameras between a and b, fills the stretch with the same line and compares. error_m: the largest floor
    distance over the hidden frames and the picture points on the court of the hidden camera. hold_m: the same with the nearer
    border's camera held (the earlier one in the middle) instead of the line. vetoed = the vetoes that would leave it open; only
    1 and 4 can: the hidden frames are accepted, so 2 and 5 cannot hold, and both borders exist (3)."""
    line_m = hold_m = 0.0
    for k in range(a + 1, b):
        T = clip.floor_at(k); on = clip.rules.on_court(T, clip.rules.court)
        line_m = max(line_m, floor_gap(clip.floor(line(clip.rows[a], clip.rows[b], k, clip.rules.turn)), T, on))
        hold_m = max(hold_m, floor_gap(clip.floor_at(a if k - a <= b - k else b), T, on))
    return {"vetoed": sorted(_pair_vetoes(clip, a, b)), "error_m": line_m, "hold_m": hold_m, "move_m": movement(clip, a, b), "len": b - a - 1}


def matched_draw(real: list[dict], pool: list[dict], rng: np.random.Generator, per_gap: int = 3) -> tuple[list[dict], list[int]]:
    """Arm A: for each real gap {"len", "move_m"}, in order, up to per_gap stretches of the pool {"clip", "a", "b", "move_m"} of
    the same length whose movement per frame is within MOVE_SHARE or MOVE_M of the gap's, whichever is wider. No stretch is
    used twice and none overlaps another. Returns the draws and how many each real gap got."""
    taken: list[dict] = []; got = []
    for g in real:
        tol = max(MOVE_SHARE * g["move_m"], MOVE_M)
        fits = [x for x in pool if x["b"] - x["a"] - 1 == g["len"] and abs(x["move_m"] - g["move_m"]) <= tol]; n = 0
        for i in rng.permutation(len(fits)):
            if n == per_gap:
                break
            if not any(x["clip"] == fits[i]["clip"] and overlaps(x, fits[i]) for x in taken):
                taken.append(fits[i]); n += 1
        got.append(n)
    return taken, got


def quantile(v, q: float) -> float:
    """np.quantile that stays infinite, not undefined, when infinite errors are reached."""
    with np.errstate(invalid="ignore"):
        x = float(np.quantile(np.asarray(v, float), q))
    return np.inf if np.isnan(x) else x
