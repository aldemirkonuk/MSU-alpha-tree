#!/usr/bin/env python3
"""Register EVERY frame of a clip with the fixed-centre camera of decision record 02 (results/vision/decisions/02-court-registration.md).

  # a real clip (Colab: video is not decoded on the Mac); nothing public is written unless --summary is given
  PYTHONPATH=src python tools/vision/ptz_sequence.py --clip CLIP.mp4 --game G32 --fits PRIVATE/ptz_from_clicks_rows.json \
      --stills STILLS_DIR --out-dir PRIVATE_OUT [--summary results/vision/ptz_sequence_G32.json] [--dets dets_<clip>.npz]
      [--start 0 --stop N --step 1] [--matcher sift] [--max-keyframes 0] [--mask MASK.png]
  # the same on a folder of stills named <frame number>.png instead of a video
  ... --frames-dir DIR instead of --clip
  # the synthetic check (no footage): a rendered floor, wall and moving occluders through a known panning, zooming camera
  PYTHONPATH=src python tools/vision/ptz_sequence.py --selftest [--frames 90] [--seed 0]
  # FIRST REAL RUN (Colab, tools/vision/colab/vision_ptz_colab.ipynb): one clip whose own clicked still is left out
  ... --loo-clip STILL --game G32 --keyframes KEYFRAMES.json --clips-dir DIR --out-dir PRIVATE_OUT [--summary CLIP.json] [--step 1]
  # ... then the per-game aggregate over the private rows of those runs
  ... --loo-report --rows-dir PRIVATE_OUT --summary REPORT.json
  # ... and the known-answer check of that route on rendered clips (no footage, about half a minute)
  ... --loo-selfcheck

Input: the game's camera centre and its clicked keyframes with fitted pan, tilt and focal length, as the private rows file
of tools/vision/ptz_from_clicks.py holds them ({game: {"C": [...], "frames": {still name: {"pan", "tilt", "f", ...}}}}),
and the keyframe stills <name>.png. Only development training games are accepted. Frames of another size than the stills
are resized to the stills' size (the fits are in the stills' pixels).

Per frame (msu_alpha.vision.ptz.SequenceRegistrar): features are matched to the keyframes (SIFT now; ptz.MATCHERS is where
a stronger matcher is added), every keyframe that passes the matched rule is one source, pan, tilt and focal length are
fitted to all sources' inlier rays with the centre fixed, starting from the previous frame's fit. Written per frame
(PRIVATE_OUT/ptz_sequence_rows.json, and H_court_to_px.npy with NaN where there is no camera): the camera, the number of
inliers, which keyframes matched, and the runtime score of the record: the disagreement in metres over the visible floor
between the fits from two different keyframes. A frame is accepted only when EVERY pair of its sources agrees within
--accept-m (the stream owner's call of 2026-12-25; --accept-pairs top2 is the earlier rule, whose count stays in the
summary as accepted_by_top_two_score). One source only means unaccepted. --max-keyframes above 0 leaves keyframes untried
and is therefore refused unless --accept-pairs top2 is given. The summary holds aggregates only.
PRIVATE_OUT must lie outside the repository (the tool refuses otherwise); the keyframe stills must be 1280x720, the size
the clicked fits are in.

What the score cannot see (synthetic, tests/vision/test_ptz_sequence.py): an error all keyframes share. A camera centre
3 m too far from the floor, with every keyframe refitted to its own clicks, leaves frames accepted at about 0.5 m error.

The runtime score is truth-free. Without --loo-clip nothing this tool writes about a real clip is an accuracy.

--loo-clip (leave the clip's own click out). KEYFRAMES.json is {game: {still: {"clip": file name, "time_s": seconds,
"points": {point name: [u, v]}}}}: each clicked still is one frame of one clip. The game's names are resolved from all its
clicks (ptz.solve_game); then, for the clip of STILL, the camera centre and every keyframe camera are solved again WITHOUT
that still's clicks, the keyframe pictures are the clicked stills of the OTHER clips of the game (taken from the clips
with ffmpeg, as the stills were made), and every frame of the clip is registered. The clip's own clicks are the truth: the
error is the distance in metres between its clicked court points and where the registered camera of that one frame puts
the clicked pixels. That is ONE truth frame per clip (tight views, points inside the key), measured-dev at best: it is
not the acceptance test of record 02. The frame of the clip that IS the still is found by comparing pictures around
time_s; when none matches, the clip has no truth frame and says so. A still the game's common centre cannot fit (not the
main camera) is no keyframe and no truth; its clip is still registered, truth-free.
"""
import argparse, json, os, re, subprocess, time
from pathlib import Path
import cv2
import numpy as np
from msu_alpha.vision import court, ptz

TRAINING_GAMES = frozenset({"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"})
SYN_C = np.array([28.0, 12.7, -9.0])   # synthetic check: a sideline main camera 28 m from the basket axis, 9 m up (z points down)
SYN_SHAPE = (720, 1280)
WRONG_PAN_DEG = (0.5, 2.0)             # synthetic check: the deliberate errors put on one keyframe's pan (about 0.25 m and 1 m on the floor)
CLICK_NOISE_PX = 1.5                   # synthetic check: click noise of the 'clicked' keyframe variant


def training_game(game: str) -> str:
    """Refuse any game that is not a development training game (holdout and gold games are never read or fitted)."""
    if game not in TRAINING_GAMES:
        raise SystemExit(f"{game} is not a development training game; refusing to read its keyframes or its clip")
    return game


def stats(v) -> dict:
    v = np.asarray([x for x in v if x is not None], float)
    if len(v) == 0:
        return {"n": 0}
    return {"n": int(len(v)), "median": round(float(np.median(v)), 3), "p90": round(float(np.percentile(v, 90)), 3), "max": round(float(v.max()), 3)}


def median_interval(v, n_boot: int = 2000, seed: int = 0) -> list | None:
    """95% percentile-bootstrap interval of the median, resampling frames (frames of one clip are not independent, so this
    is narrower than an interval over clips would be); None under 5 values."""
    v = np.asarray([x for x in v if x is not None], float)
    if len(v) < 5:
        return None
    rng = np.random.default_rng(seed)
    m = np.median(v[rng.integers(0, len(v), (n_boot, len(v)))], axis=1)
    return [round(float(np.percentile(m, 2.5)), 3), round(float(np.percentile(m, 97.5)), 3)]


def frame_mask(shape: tuple[int, int], boxes: np.ndarray | None = None, base: np.ndarray | None = None, pad: int = 4) -> np.ndarray:
    """Where features may be taken: not the score-graphic band at the bottom, not base == 0 (a hand-made overlay mask),
    not inside the boxes of detected people (x0, y0, x1, y1 in this picture's pixels)."""
    h, w = shape
    m = np.zeros((h, w), np.uint8); m[:int(h * ptz.BOTTOM_CUT)] = 255
    if base is not None:
        m[base == 0] = 0
    for x0, y0, x1, y1 in (np.asarray(boxes, float).reshape(-1, 4) if boxes is not None else ()):
        m[max(0, int(y0) - pad):max(0, int(y1) + pad), max(0, int(x0) - pad):max(0, int(x1) + pad)] = 0
    return m


def load_keyframes(fits_path: str, game: str, stills_dir: str, matcher, base_mask: np.ndarray | None = None):
    """(C, keyframes, shape) for one training game from the private rows file of ptz_from_clicks.py and its stills."""
    training_game(game)
    data = json.load(open(fits_path))
    if game not in data:
        raise SystemExit(f"no clicked keyframes of {game} in {fits_path} (games there: {sorted(data)}); a clip is registered against keyframes of ITS OWN game only")
    C = np.asarray(data[game]["C"], float); keys = []; shape = None
    for name, r in sorted(data[game]["frames"].items()):
        im = cv2.imread(os.path.join(stills_dir, name + ".png"), cv2.IMREAD_GRAYSCALE)
        if im is None:
            raise SystemExit(f"keyframe still {name}.png not found in {stills_dir}")
        if shape is not None and im.shape != shape:
            raise SystemExit(f"keyframe still {name}.png is {im.shape}, the others are {shape}")
        shape = im.shape
        keys.append({"name": name, "cam": (float(r["pan"]), float(r["tilt"]), float(r["f"])), "feat": matcher.features(im, frame_mask(shape, base=base_mask))})
    if shape is not None and (shape[1] / 2.0, shape[0] / 2.0) != tuple(ptz.PP):
        raise SystemExit(f"keyframe stills are {shape[1]}x{shape[0]}; the clicked fits of ptz_from_clicks.py are in 1280x720 pixels "
                         f"(principal point {ptz.PP}), so stills of another size would be registered with the wrong camera")
    if len(keys) < 2:
        raise SystemExit(f"{len(keys)} keyframe(s) for {game}: the runtime score needs fits from two different keyframes, so no frame could be accepted")
    return C, keys, shape


def boxes_by_frame(dets_path: str) -> dict[int, np.ndarray]:
    """{frame: boxes} from a detection cache (dets_<clip>_*.npz with 'frame' and 'box')."""
    d = np.load(dets_path, allow_pickle=True)
    fr, box = d["frame"], d["box"]; order = np.argsort(fr, kind="stable"); fr, box = fr[order], box[order]
    cut = np.flatnonzero(np.diff(fr)) + 1
    return {int(f[0]): b for f, b in zip(np.split(fr, cut), np.split(box, cut))} if len(fr) else {}


def register(frames, C: np.ndarray, keys: list[dict], shape: tuple[int, int], matcher, c: dict, boxes: dict | None = None,
             base_mask: np.ndarray | None = None, **kw) -> list[dict]:
    """Rows of ptz.SequenceRegistrar for an iterator of (frame number, picture: grey or BGR), in order."""
    reg = ptz.SequenceRegistrar(C, keys, matcher, c, shape, **kw); rows = []
    for i, im in frames:
        if im is None:
            raise SystemExit(f"frame {i} could not be read")
        if abs(im.shape[1] * shape[0] / (im.shape[0] * shape[1]) - 1.0) > 0.01:
            raise SystemExit(f"frame {i} is {im.shape[1]}x{im.shape[0]}, another aspect ratio than the {shape[1]}x{shape[0]} keyframe stills: resizing would distort it")
        if im.ndim == 3:
            im = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        sy, sx = shape[0] / im.shape[0], shape[1] / im.shape[1]
        if (sy, sx) != (1.0, 1.0):
            im = cv2.resize(im, (shape[1], shape[0]), interpolation=cv2.INTER_AREA if sx < 1 else cv2.INTER_LINEAR)
        b = boxes.get(int(i)) if boxes else None
        t0 = time.perf_counter()
        row = reg.step(matcher.features(im, frame_mask(shape, None if b is None else np.asarray(b, float) * [sx, sy, sx, sy], base_mask)), int(i))
        row["seconds"] = round(time.perf_counter() - t0, 3)
        rows.append(row)
    return rows


def _within(v, accept_m: float) -> bool:
    return v is not None and bool(np.isfinite(v)) and v <= accept_m


def summarise(rows: list[dict], accept_m: float = ptz.ACCEPT_M) -> dict:
    """Aggregates over the frames of one clip. Truth-free: shares, inliers and the runtime score, no error.
    accepted is what the registrar decided (every pair of sources within accept_m, unless it was run with the top-two
    rule). accepted_by_top_two_score is the reported extra: the frames the two sources with the most inliers alone would
    accept; top_two_would_accept_but_a_pair_disagrees are the frames the all-pairs rule takes away from those.
    accepted_although_a_pair_disagrees counts accepted frames where some pair of sources is further apart than accept_m:
    zero under the all-pairs rule, the frames a third keyframe objects to under the top-two rule."""
    n = len(rows); by = lambda s: sum(r["status"] == s for r in rows)
    two = [r for r in rows if r["n_sources"] >= 2]
    top = [_within(r["score_m"], accept_m) for r in rows]; every = [_within(r["score_max_m"], accept_m) for r in rows]
    return {"frames": n, "registered_from_keyframes": by("keyframes"), "chained_from_previous_frame": by("chained"), "lost": by("lost"),
            "one_source_only_unaccepted": sum(r["n_sources"] == 1 for r in rows), "two_or_more_sources": len(two),
            "accepted": sum(r["accepted"] for r in rows), "accepted_share": round(sum(r["accepted"] for r in rows) / max(1, n), 3),
            "accepted_by_top_two_score": sum(top), "accepted_by_top_two_score_share": round(sum(top) / max(1, n), 3),
            "top_two_would_accept_but_a_pair_disagrees": sum(t and not e for t, e in zip(top, every)),
            "accepted_although_a_pair_disagrees": sum(bool(r["accepted"]) and r["score_max_m"] is not None and r["score_max_m"] > accept_m for r in rows),
            "runtime_score_m": stats([r["score_m"] for r in two]), "runtime_score_max_pair_m": stats([r["score_max_m"] for r in two]),
            "inliers_registered_frames": stats([r["inliers"] for r in rows if r["status"] != "lost"]),
            "keyframes_matched_per_frame": stats([r["n_sources"] for r in rows]), "seconds_per_frame": stats([r.get("seconds") for r in rows])}


def homographies(rows: list[dict], C: np.ndarray, pp) -> np.ndarray:
    """Court metres -> pixels per row (n x 3 x 3), NaN where the frame has no camera."""
    H = np.full((len(rows), 3, 3), np.nan)
    for k, r in enumerate(rows):
        if r["pan"] is not None:
            H[k] = ptz.homography(C, r["pan"], r["tilt"], r["f"], pp=pp)
    return H


# ------------------------------------------------------------------ synthetic clip (no footage)
def _paint(rng, w: int, h: int, n: int) -> np.ndarray:
    im = cv2.GaussianBlur(rng.integers(90, 170, (h, w), dtype=np.uint8), (0, 0), 3)
    for _ in range(n):
        p = (int(rng.integers(0, w)), int(rng.integers(0, h))); s = int(rng.integers(6, 28)); col = int(rng.integers(1, 255))
        if rng.random() < 0.5:
            cv2.circle(im, p, s, col, -1)
        else:
            cv2.rectangle(im, p, (p[0] + s, p[1] + int(s * rng.uniform(0.4, 2.0))), col, -1)
    return im


def synthetic_world(seed: int = 0, px_per_m: int = 40, n_occluders: int = 6) -> dict:
    """A painted floor with the court lines, a painted wall behind the far sideline (off the floor plane, so that the
    'whole scene obeys a rotating camera' part is exercised too) and occluders that walk over the floor."""
    rng = np.random.default_rng(seed); c = court.court_block(); x0, x1, y0, y1, top = -9.5, 9.5, -4.0, 29.5, 7.0
    floor = _paint(rng, int((x1 - x0) * px_per_m), int((y1 - y0) * px_per_m), 900)
    Tf = np.array([[px_per_m, 0, -x0 * px_per_m], [0, px_per_m, -y0 * px_per_m], [0, 0, 1.0]])
    for line in court.template(c).values():
        cv2.polylines(floor, [np.round(court.apply_h(Tf, line)).astype(np.int32)], False, 255, 2, cv2.LINE_AA)
    wall = _paint(rng, int((y1 - y0) * px_per_m), int(top * px_per_m), 500)
    Tw = np.array([[px_per_m, 0, -y0 * px_per_m], [0, px_per_m, top * px_per_m], [0, 0, 1.0]])       # (y, z) -> wall pixels; z = -top is its upper edge
    occ = [{"p0": np.array([rng.uniform(-6, 6), rng.uniform(0, 24)]), "v": rng.uniform(-2.5, 2.5, 2), "tex": rng.integers(1, 255, (12, 6), dtype=np.uint8)}
           for _ in range(n_occluders)]
    return {"floor": np.maximum(floor, 1), "Tf": Tf, "wall": np.maximum(wall, 1), "Tw": Tw, "wall_x": x0, "occluders": occ, "court": c}


def render(world: dict, cam: tuple[float, float, float], t: float | None = 0.0, noise: float = 2.0, seed: int = 0, C: np.ndarray = SYN_C,
           shape: tuple[int, int] = SYN_SHAPE) -> np.ndarray:
    """The grey picture the camera (pan, tilt, f) at C sees at time t (seconds; None: no occluders), with sensor noise."""
    h, w = shape; pp = (w / 2.0, h / 2.0)
    img = cv2.warpPerspective(world["floor"], ptz.homography(C, *cam, pp=pp) @ np.linalg.inv(world["Tf"]), (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    R = ptz.rotation(cam[0], cam[1]); K = np.array([[cam[2], 0, pp[0]], [0, cam[2], pp[1]], [0, 0, 1.0]])
    M = K @ np.stack([R[:, 1], R[:, 2], world["wall_x"] * R[:, 0] - R @ C], 1)                         # wall point (y, z, 1) -> pixels
    wall = cv2.warpPerspective(world["wall"], M @ np.linalg.inv(world["Tw"]), (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    img = np.where(img > 0, img, wall)
    for o in (world["occluders"] if t is not None else ()):
        p = o["p0"] + o["v"] * t
        foot, head = ptz.project(C, *cam, np.array([[p[0], p[1], 0.0], [p[0], p[1], -1.9]]), pp)
        if not np.isfinite([foot, head]).all():
            continue
        hh = int(round(foot[1] - head[1])); ww = max(2, int(0.35 * hh)); u0, v0 = int(round(head[0] - ww / 2)), int(round(head[1]))
        if hh < 4 or u0 >= w or v0 >= h or u0 + ww <= 0 or v0 + hh <= 0:
            continue
        patch = cv2.resize(o["tex"], (ww, hh), interpolation=cv2.INTER_NEAREST)
        a0, b0, a1, b1 = max(u0, 0), max(v0, 0), min(u0 + ww, w), min(v0 + hh, h)
        img[b0:b1, a0:a1] = patch[b0 - v0:b1 - v0, a0 - u0:a1 - u0]
    if noise:
        img = np.clip(img.astype(float) + np.random.default_rng(seed).normal(0, noise, img.shape), 0, 255)
    return img.astype(np.uint8)


def aim(xy, C: np.ndarray = SYN_C) -> tuple[float, float]:
    """Pan and tilt that put a floor point on the principal point."""
    d = np.array([xy[0], xy[1], 0.0]) - C
    return float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d)))


def synthetic_path(n: int, fps: float = 30.0, y=(3.0, 31.0), f=(1900.0, 3400.0)) -> list[tuple[float, tuple[float, float, float]]]:
    """[(t seconds, (pan, tilt, f))]: a pan along the floor from y[0] to y[1] m with a smooth start and stop, a sideways
    wobble and a zoom from f[0] to f[1] px that breathes on the way."""
    out = []
    for i in range(n):
        s = i / max(1, n - 1); e = s * s * (3 - 2 * s)
        out.append((i / fps, (*aim((0.8 * np.sin(2 * np.pi * s), y[0] + (y[1] - y[0]) * e)), f[0] + (f[1] - f[0]) * s + 150.0 * np.sin(4 * np.pi * s))))
    return out


# name, aim x, aim y (m), f (px). The clip ends past the far key, where only K3 still shares enough floor: frames with one source.
SYN_KEYS = (("K0", 0.0, 2.0, 2100.0), ("K1", 1.0, 7.0, 1800.0), ("K2", -1.0, 12.0, 2400.0), ("K3", 0.5, 22.0, 3000.0))


def synthetic_keyframes(world: dict, matcher, click_noise: float = 0.0, seed: int = 0, specs=SYN_KEYS) -> list[dict]:
    """Keyframe stills of the world (occluders somewhere else than in the clip) with their cameras. click_noise > 0: the
    camera is not the true one but the fit to six 'clicked' floor points with that many pixels of noise, as a real keyframe's is."""
    rng = np.random.default_rng(1000 + seed); keys = []; c = world["court"]
    for n, (name, x, y, f) in enumerate(specs):
        true = (*aim((x, y)), f); cam = true
        if click_noise:
            px = ptz.floor_pixels(SYN_C, true, c, SYN_SHAPE, n=(8, 5)); px = px[rng.choice(len(px), 6, replace=False)]
            cam = ptz.fit_points(SYN_C, ptz.to_floor(SYN_C, *true, px), px + rng.normal(0, click_noise, px.shape))[:3]
        im = render(world, true, t=-20.0 - 7.0 * n, seed=500 + n)
        keys.append({"name": name, "cam": tuple(float(v) for v in cam), "true": true, "feat": matcher.features(im, frame_mask(SYN_SHAPE))})
    return keys


def floor_error_m(cam, true, c: dict, C: np.ndarray = SYN_C, shape=SYN_SHAPE) -> float:
    """Mean distance in metres, over the visible floor of the TRUE camera, between where a fitted camera and the true one put the same pixels."""
    return ptz.disagreement_m(C, cam, true, ptz.floor_pixels(C, true, c, shape))


class _Memo:
    """Matcher wrapper for the synthetic check: the same (frame, keyframe) pair is matched once across the variants."""
    def __init__(self, m):
        self.m, self.cache = m, {}

    def features(self, gray, mask=None):
        return self.m.features(gray, mask)

    def match(self, a, b):
        k = (id(a), id(b))
        if k not in self.cache:
            self.cache[k] = self.m.match(a, b)
        return self.cache[k]


def _run(feats, keys, matcher, c, true_cams, **kw) -> list[dict]:
    reg = ptz.SequenceRegistrar(SYN_C, keys, matcher, c, SYN_SHAPE, **kw); rows = []
    for i, (feat, true) in enumerate(zip(feats, true_cams)):
        r = reg.step(feat, i)
        r["error_m"] = floor_error_m((r["pan"], r["tilt"], r["f"]), true, c) if r["pan"] is not None else None
        rows.append(r)
    return rows


def _spearman(a, b) -> float | None:
    from scipy.stats import spearmanr
    if len(a) < 3 or len(set(a)) < 2 or len(set(b)) < 2:      # a constant column ranks nothing
        return None
    rho = float(spearmanr(a, b)[0])
    return round(rho, 2) if np.isfinite(rho) else None


def _variant(rows: list[dict]) -> dict:
    reg = [r for r in rows if r["status"] == "keyframes"]; two = [r for r in rows if r["score_m"] is not None]; one = [r for r in rows if r["n_sources"] == 1]
    acc = [r for r in rows if r["accepted"]]
    return {**{k: v for k, v in summarise(rows).items() if k != "seconds_per_frame"},
            "error_m_frames_from_keyframes": {**stats([r["error_m"] for r in reg]), "median_interval_95": median_interval([r["error_m"] for r in reg])},
            "error_m_accepted_frames": stats([r["error_m"] for r in acc]),
            "error_m_one_source_frames": stats([r["error_m"] for r in one]), "error_m_chained_frames": stats([r["error_m"] for r in rows if r["status"] == "chained"]),
            "one_source_frames_all_unaccepted": all(not r["accepted"] for r in one),
            "score_vs_error_spearman": {"n": len(two), "rho": _spearman([r["score_m"] for r in two], [r["error_m"] for r in two])}}


def wrong_effect(clean: list[dict], bad: list[dict], wrong: str, deg: float) -> dict:
    """What one deliberately wrong keyframe does, frame by frame against the run with the exact keyframes."""
    both = list(zip(clean, bad))
    pair = [(a, b) for a, b in both if a["score_m"] is not None and b["score_m"] is not None and wrong in [s["keyframe"] for s in b["keyframes"][:2]]]
    third = [(a, b) for a, b in both if a["score_m"] is not None and b["score_m"] is not None and wrong in [s["keyframe"] for s in b["keyframes"][2:]]]
    single = [(a, b) for a, b in both if b["n_sources"] == 1 and b["keyframes"][0]["keyframe"] == wrong]
    return {"keyframe": wrong, "pan_error_deg": deg,
            "among_the_two_scored_sources": {
                "frames": len(pair), "score_m_clean": stats([a["score_m"] for a, _ in pair]), "score_m_wrong": stats([b["score_m"] for _, b in pair]),
                "score_rose_frames": sum(b["score_m"] > a["score_m"] for a, b in pair),
                "accepted_clean": sum(a["accepted"] for a, _ in pair), "accepted_wrong": sum(b["accepted"] for _, b in pair),
                "error_m_clean": stats([a["error_m"] for a, _ in pair]), "error_m_wrong": stats([b["error_m"] for _, b in pair])},
            "a_source_but_not_among_the_two_scored": {
                "frames": len(third), "score_m_clean": stats([a["score_m"] for a, _ in third]), "score_m_wrong": stats([b["score_m"] for _, b in third]),
                "score_rose_frames": sum(b["score_m"] > a["score_m"] for a, b in third),
                "score_max_pair_m_wrong": stats([b["score_max_m"] for _, b in third]), "score_max_pair_rose_frames": sum(b["score_max_m"] > a["score_max_m"] for a, b in third),
                "accepted_wrong": sum(b["accepted"] for _, b in third), "accepted_by_top_two_score_wrong": sum(b["accepted_top_two"] for _, b in third),
                "error_m_clean": stats([a["error_m"] for a, _ in third]), "error_m_wrong": stats([b["error_m"] for _, b in third])},
            "the_only_source": {"frames": len(single), "accepted_wrong": sum(b["accepted"] for _, b in single),
                                "error_m_clean": stats([a["error_m"] for a, _ in single]), "error_m_wrong": stats([b["error_m"] for _, b in single])}}


def selftest(n_frames: int = 90, seed: int = 0, n_features: int = 4000, wrong: str = "K3") -> dict:
    """The synthetic check: one rendered clip, registered several times against the same keyframe stills (matches shared):
    exact keyframe cameras, keyframe cameras fitted to noisy clicks, and exact cameras with ONE keyframe's pan deliberately
    off by each of WRONG_PAN_DEG. Errors are against the known camera, in metres over the visible floor."""
    t0 = time.perf_counter()
    world = synthetic_world(seed); c = world["court"]; matcher = _Memo(ptz.make_matcher("sift", n_features=n_features))
    path = synthetic_path(n_frames); true_cams = [cam for _, cam in path]
    feats = [matcher.features(render(world, cam, t, seed=i), frame_mask(SYN_SHAPE)) for i, (t, cam) in enumerate(path)]
    exact = synthetic_keyframes(world, matcher)
    clicked = [{**k, "cam": n["cam"]} for k, n in zip(exact, synthetic_keyframes(world, ptz.make_matcher("sift", n_features=8), CLICK_NOISE_PX, seed))]
    rows = {"exact_keyframes": _run(feats, exact, matcher, c, true_cams), "clicked_keyframes": _run(feats, clicked, matcher, c, true_cams)}
    out = {"what": "synthetic clip only: a rendered floor, wall and moving occluders through a known panning and zooming camera; no real clip has been registered",
           "frames": n_frames, "keyframes": len(exact), "seed": seed, "picture": list(SYN_SHAPE), "sift_features": n_features,
           "camera_path": {"pan_along_floor_m": [3.0, 31.0], "focal_px": [round(min(c_[2] for c_ in true_cams)), round(max(c_[2] for c_ in true_cams))]},
           "keyframe_click_noise_px": CLICK_NOISE_PX, "keyframe_camera_error_m_clicked": stats([floor_error_m(k["cam"], k["true"], c) for k in clicked])}
    out.update({k: _variant(v) for k, v in rows.items()})
    out["wrong_keyframe"] = []
    for deg in WRONG_PAN_DEG:
        bad = [{**k, "cam": (k["cam"][0] + np.radians(deg), k["cam"][1], k["cam"][2])} if k["name"] == wrong else k for k in exact]
        out["wrong_keyframe"].append(wrong_effect(rows["exact_keyframes"], _run(feats, bad, matcher, c, true_cams), wrong, deg))
    out["seconds_total"] = round(time.perf_counter() - t0, 1)
    return out


# ------------------------------------------------------------------ first real run: the clip's own click is the truth
TRUTH_WINDOW = 3          # the frame that IS the clicked still is looked for this many frames either side of time_s * fps
TRUTH_MAX_DIFF = 4.0      # ... and counts as found when its mean absolute grey difference to the still is at most this (0-255)
SCORE_EDGES_M = (0.05, 0.1, 0.2, 0.3, 0.5, 1.0)   # upper edges of the runtime-score histogram of the report, metres
LOO_PREFIX = "ptzloo_"    # private files of the --loo-clip runs: ptzloo_<game>_<still>_rows.json and ..._H.npy
STILL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")   # a clicked still's name: it becomes part of those file names, so it is never a path


def json_safe(o):
    """The object with every float that is not finite replaced by the text "inf", "-inf" or "nan": aggregate files are strict JSON."""
    if isinstance(o, dict):
        return {k: json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [json_safe(v) for v in o]
    if isinstance(o, (float, np.floating)) and not np.isfinite(o):
        return "nan" if np.isnan(o) else ("inf" if o > 0 else "-inf")
    return o


def load_clicked_stills(path: str, game: str) -> dict[str, dict]:
    """{still: {"clip", "time_s", "points"}} of ONE training game from the keyframes file ({game: {still: {...}}}); stops
    on a game that is not a training game, on a clip name that is a path, and on anything but the three fields."""
    training_game(game)
    data = json.load(open(path))
    if game not in data:
        raise SystemExit(f"no clicked stills of {game} in {path} (games there: {sorted(data)})")
    out = {}
    for name, r in sorted(data[game].items()):
        if set(r) != {"clip", "time_s", "points"}:
            raise SystemExit(f"still {name}: the keyframes file holds clip, time_s and points per still and nothing else, found {sorted(r)}")
        if not STILL_NAME.fullmatch(name):
            raise SystemExit(f"still {name!r}: a still's name becomes part of file names, so it is letters, digits, '_' and '-' only")
        clip, t = str(r["clip"]), float(r["time_s"])
        if os.path.basename(clip) != clip or clip in ("", ".", "..") or not np.isfinite(t) or t < 0:
            raise SystemExit(f"still {name}: clip must be a bare file name and time_s a time in seconds")
        out[name] = {"clip": clip, "time_s": t, "points": {k: (float(u), float(v)) for k, (u, v) in r["points"].items()}}
    clips = [r["clip"] for r in out.values()]
    if len(set(clips)) != len(clips):
        raise SystemExit(f"two clicked stills of {game} name the same clip: leaving one out would leave the other as a keyframe of its own clip")
    return out


def grab_still(clip_path: str, time_s: float) -> np.ndarray:
    """The grey picture at time_s of a clip, taken the way the clicked stills were made (ffmpeg, -ss before -i, first frame)."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", repr(float(time_s)), "-i", clip_path, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                           capture_output=True)
    except FileNotFoundError:
        raise SystemExit("ffmpeg is not installed: the keyframe stills are taken from the clips with it")
    im = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_GRAYSCALE) if r.returncode == 0 and r.stdout else None
    if im is None:
        raise SystemExit(f"ffmpeg gave no picture at {time_s} s of {os.path.basename(clip_path)}: {r.stderr.decode(errors='replace')[-300:]}")
    return im


def loo_cameras(solved: dict, own: str) -> tuple[np.ndarray, dict[str, tuple[float, float, float]], dict | None]:
    """The camera centre and the keyframe cameras for the clip of still `own`, solved WITHOUT its clicks, and its truth.
    solved: ptz.solve_game of all the game's clicks (it settles the point names and which stills are the main camera).
    Centre: ptz.solve_centre over the kept stills other than own. Keyframes: every other still the game fits (those with 3
    points too, as in the first step's keyframe test), each refitted to its own clicks under that centre.
    Truth: {"court", "img", "names"} of own when the game's solve kept it, else None (a dropped still is no truth)."""
    allf = {**solved["frames"], **solved["few"]}
    base = [k for k in solved["frames"] if k != own]
    if len(base) < 2:
        raise SystemExit(f"fewer than 2 clicked stills besides {own} agree on a camera centre: nothing to register its clip against")
    C = ptz.solve_centre([(allf[k]["court"], allf[k]["img"]) for k in base], C0=solved["C"])[0]
    cams = {k: tuple(float(v) for v in ptz.fit_points(C, r["court"], r["img"])[:3]) for k, r in allf.items() if k != own}
    truth = {k: allf[own][k] for k in ("court", "img", "names")} if own in allf else None
    return C, cams, truth


def click_error_m(C: np.ndarray, cam: tuple[float, float, float], img: np.ndarray, court_pts: np.ndarray, pp=ptz.PP) -> np.ndarray:
    """Metres between each clicked court point and where the camera (C, cam) puts its clicked pixel on the floor (inf for
    a pixel whose ray does not reach the floor)."""
    d = np.linalg.norm(ptz.to_floor(C, *cam, np.asarray(img, float), pp) - np.asarray(court_pts, float), axis=1)
    return np.where(np.isfinite(d), d, np.inf)


def picture_diff(a: np.ndarray, b: np.ndarray) -> float:
    """Mean absolute grey difference of two pictures (0-255); inf when they are not the same size."""
    return float(np.abs(a.astype(np.float32) - b.astype(np.float32)).mean()) if a.shape == b.shape else float("inf")


def _grey(im: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) if im.ndim == 3 else im


def loo_register(frames, still: np.ndarray | None, k0: int, C: np.ndarray, keys: list[dict], shape: tuple[int, int], matcher, c: dict,
                 step: int = 1, **kw) -> tuple[list[dict], dict]:
    """Register a clip and find the frame that is its own clicked still. frames: (index, picture) for EVERY frame, in
    order. Registered are the frames with index % step == 0 and, whatever the step, the frames within TRUTH_WINDOW of k0
    (rows carry in_step: only in_step rows count in the clip's shares). Returns (rows, found) with found = {"frame": the
    index nearest to the still by picture_diff or None, "diff", "offset_frames": frame - k0}; frame is None when no frame
    of the window is within TRUTH_MAX_DIFF of the still (or there is no still)."""
    diffs = {}

    def picked():
        for i, im in frames:
            near = still is not None and abs(int(i) - k0) <= TRUTH_WINDOW
            if near and im is not None:
                diffs[int(i)] = picture_diff(_grey(im), still)
            if near or int(i) % step == 0:
                yield i, im
    rows = register(picked(), C, keys, shape, matcher, c, **kw)
    for r in rows:
        r["in_step"] = r["frame"] % step == 0
    best = min(diffs, key=lambda i: (diffs[i], abs(i - k0))) if diffs else None
    ok = best is not None and diffs[best] <= TRUTH_MAX_DIFF
    return rows, {"frame": best if ok else None, "diff": None if best is None else round(diffs[best], 3), "offset_frames": best - k0 if ok else None}


def truth_row(rows: list[dict], found: dict, C: np.ndarray, truth: dict | None, pp=ptz.PP) -> dict:
    """The clip's one truth frame: the error in metres of the registered camera at the clicked frame against the clip's
    own clicks (median, mean and max over its clicked points), beside what the runtime saw there. why says what is
    missing when there is no error: not_main_camera (the game's solve dropped the still), still_not_found, not_registered."""
    out = {"frame": found["frame"], "picture_diff": found["diff"], "offset_frames": found["offset_frames"], "n_clicks": 0 if truth is None else len(truth["img"]),
           "error_m_median": None, "error_m_mean": None, "error_m_max": None, "status": None, "n_sources": None, "score_m": None, "score_max_m": None,
           "accepted": None, "accepted_top_two": None, "why": None}
    if truth is None:
        return {**out, "why": "not_main_camera"}
    if found["frame"] is None:
        return {**out, "why": "still_not_found"}
    r = next(r for r in rows if r["frame"] == found["frame"])
    out.update({k: r[k] for k in ("status", "n_sources", "score_m", "score_max_m", "accepted", "accepted_top_two")})
    if r["pan"] is None:
        return {**out, "why": "not_registered"}
    e = click_error_m(C, (r["pan"], r["tilt"], r["f"]), truth["img"], truth["court"], pp)
    return {**out, "error_m_median": float(np.median(e)), "error_m_mean": float(e.mean()), "error_m_max": float(e.max())}


def solve_stills(game: str, stills: dict[str, dict], c: dict) -> dict:
    """ptz.solve_game over all clicked stills of one training game (names, kept and dropped stills, the all-stills centre)."""
    training_game(game)
    try:
        return ptz.solve_game({k: r["points"] for k, r in stills.items()}, c)
    except ptz.NoCommonCentre as e:
        raise SystemExit(f"{game}: {e}")


def loo_clip(game: str, own: str, stills: dict[str, dict], c: dict, matcher, frames_of, grab, fps_of, step: int = 1, solved: dict | None = None, **kw) -> dict:
    """One clip with its own click left out (see the module text). stills: load_clicked_stills. frames_of(clip) -> iterator
    of (index, picture) over every frame; grab(clip, time_s) -> grey still; fps_of(clip) -> frames per second. solved:
    solve_stills(game, stills, c) when it was done already (it is the same for every clip of the game).
    Returns the private record: game, still, clip, C, keyframes {name: cam}, rows, truth (truth_row), frames_per_second, seconds."""
    training_game(game)
    if own not in stills:
        raise SystemExit(f"{own} is not a clicked still of {game}")
    t0 = time.perf_counter()
    solved = solve_stills(game, stills, c) if solved is None else solved
    C, cams, truth = loo_cameras(solved, own)
    keys, shape = [], None
    for name, cam in sorted(cams.items()):
        im = grab(stills[name]["clip"], stills[name]["time_s"])
        if shape is not None and im.shape != shape:
            raise SystemExit(f"keyframe still {name} is {im.shape}, the others are {shape}")
        shape = im.shape
        keys.append({"name": name, "cam": cam, "feat": matcher.features(im, frame_mask(shape))})
    if (shape[1] / 2.0, shape[0] / 2.0) != tuple(ptz.PP):
        raise SystemExit(f"keyframe stills are {shape[1]}x{shape[0]}; the clicks are in 1280x720 pixels (principal point {ptz.PP})")
    assert own not in {k["name"] for k in keys}                                      # the clip's own still is never one of its keyframes
    clip = stills[own]["clip"]; fps = float(fps_of(clip))
    if not np.isfinite(fps) or fps <= 0:
        raise SystemExit(f"{clip}: no frame rate")
    still = grab(clip, stills[own]["time_s"]) if truth is not None else None
    rows, found = loo_register(frames_of(clip), still, int(round(stills[own]["time_s"] * fps)), C, keys, shape, matcher, c, step=step, **kw)
    if not rows:
        raise SystemExit(f"no frame of {clip} could be read")
    return {"game": game, "still": own, "clip": clip, "C": C.tolist(), "keyframes": {k["name"]: list(k["cam"]) for k in keys}, "picture": list(shape),
            "frame_step": step, "frames_per_second": fps, "stills_dropped_as_not_main_camera": [d[0] for d in solved["dropped"]],
            "rows": rows, "truth": truth_row(rows, found, C, truth, (shape[1] / 2.0, shape[0] / 2.0)), "seconds": round(time.perf_counter() - t0, 1)}


def loo_clip_summary(rec: dict, accept_m: float = ptz.ACCEPT_M) -> dict:
    """The aggregate of one --loo-clip run: the clip's shares and scores (in_step frames), and its one truth frame."""
    rows = [r for r in rec["rows"] if r.get("in_step", True)]
    tr = {k: (round(v, 3) if isinstance(v, float) and np.isfinite(v) else v) for k, v in rec["truth"].items()}
    return {"game": rec["game"], "still": rec["still"], "keyframes": len(rec["keyframes"]), "own_still_is_a_keyframe": rec["still"] in rec["keyframes"],
            "frame_step": rec["frame_step"], "frames_per_second": rec["frames_per_second"], "seconds_total": rec["seconds"],
            **summarise(rows, accept_m), "truth_frame": tr}


def spearman_interval(a, b, n_boot: int = 2000, seed: int = 0) -> list | None:
    """95% percentile-bootstrap interval of Spearman's rho, resampling pairs; None under 5 pairs or when fewer than half
    of the resamples rank anything. With the 6 to 8 truth frames of one game this is wide, as it should be."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 5:
        return None
    rng = np.random.default_rng(seed); out = []
    for idx in rng.integers(0, len(a), (n_boot, len(a))):
        rho = _spearman(list(a[idx]), list(b[idx]))
        if rho is not None:
            out.append(rho)
    return [round(float(np.percentile(out, 2.5)), 2), round(float(np.percentile(out, 97.5)), 2)] if len(out) >= n_boot / 2 else None


def score_histogram(v, edges=SCORE_EDGES_M) -> dict:
    """Share of the scores in each bin (upper edges in metres, then everything above the last, inf included)."""
    v = np.asarray([x for x in v if x is not None], float)
    if len(v) == 0:
        return {"n": 0}
    lo = -np.inf; out = {"n": int(len(v))}
    for e in edges:
        out[f"le_{e:g}"] = round(float(((v > lo) & (v <= e)).mean()), 3); lo = e
    out[f"gt_{edges[-1]:g}"] = round(float((v > lo).mean()), 3)
    return out


def _dist(v) -> dict:
    v = [x for x in v if x is not None]
    fin = [x for x in v if np.isfinite(x)]
    return {**stats(fin), "not_finite": len(v) - len(fin), "median_interval_95": median_interval(fin), "share_by_bin_m": score_histogram(v)}


def _rank(pairs: list[tuple[float, float]]) -> dict:
    a, b = [p[0] for p in pairs], [p[1] for p in pairs]
    return {"n": len(pairs), "spearman": _spearman(a, b), "interval_95": spearman_interval(a, b)}


def _truth_block(truths: list[dict]) -> dict:
    """Aggregates over truth frames (one per clip): the error and how the runtime score ranks it."""
    have = [t for t in truths if t["error_m_median"] is not None]
    err = [t["error_m_median"] for t in have]
    fin = lambda k: [(t[k], t["error_m_median"]) for t in have if t[k] is not None and np.isfinite(t[k]) and np.isfinite(t["error_m_median"])]
    return {"clips": len(truths), "truth_frames_with_an_error": len(have),
            "no_truth": {w: sum(t["why"] == w for t in truths) for w in ("not_main_camera", "still_not_found", "not_registered")},
            "clicked_points": sum(t["n_clicks"] for t in have),
            "error_m_at_clicked_frame": {**stats([e for e in err if np.isfinite(e)]), "not_finite": sum(not np.isfinite(e) for e in err),
                                         "median_interval_95": median_interval([e for e in err if np.isfinite(e)])},
            "error_m_worst_click_per_frame": stats([t["error_m_max"] for t in have if np.isfinite(t["error_m_max"])]),
            "truth_frames_accepted": sum(bool(t["accepted"]) for t in have), "error_m_accepted": stats([t["error_m_median"] for t in have if t["accepted"] and np.isfinite(t["error_m_median"])]),
            "error_m_not_accepted": stats([t["error_m_median"] for t in have if not t["accepted"] and np.isfinite(t["error_m_median"])]),
            "truth_frames_one_source": sum(t["n_sources"] == 1 for t in have),
            "rank_correlation_all_pairs_score_vs_error": _rank(fin("score_max_m")), "rank_correlation_top_two_score_vs_error": _rank(fin("score_m")),
            "frames": [{"error_m": round(t["error_m_median"], 3), "score_max_m": None if t["score_max_m"] is None else round(t["score_max_m"], 3),
                        "score_m": None if t["score_m"] is None else round(t["score_m"], 3), "n_sources": t["n_sources"], "accepted": t["accepted"],
                        "n_clicks": t["n_clicks"]} for t in sorted(have, key=lambda t: t["error_m_median"])]}


def loo_report(recs: list[dict], accept_m: float = ptz.ACCEPT_M) -> dict:
    """Per game, over its --loo-clip records: accepted share of frames, the runtime score distribution, the rank
    correlation of runtime score and error at the truth frames, frames with one source, run time per frame. Plus the
    truth block pooled over the games (pooling arenas with different error levels inflates a rank correlation)."""
    out = {"what": "fixed-centre registration of every frame of clips whose own clicked still is left out of the keyframes; the error is against "
                   "that one clicked frame per clip (tight views, points inside the key). Not the acceptance test of record 02.",
           "tier": "measured-dev at best: one clicked frame per clip, on the games the settings were looked at on", "accept_m": accept_m, "games": {}}
    for game in sorted({r["game"] for r in recs}):
        training_game(game)
        mine = [r for r in recs if r["game"] == game]
        rows = [x for r in mine for x in r["rows"] if x.get("in_step", True)]; two = [x for x in rows if x["n_sources"] >= 2]
        per_clip = [summarise([x for x in r["rows"] if x.get("in_step", True)], accept_m) for r in mine]
        s = summarise(rows, accept_m)
        out["games"][game] = {
            "clips": len(mine), "keyframes_per_clip": stats([len(r["keyframes"]) for r in mine]), "any_own_still_among_keyframes": any(r["still"] in r["keyframes"] for r in mine),
            "frame_step": sorted({r["frame_step"] for r in mine}), "frames": s["frames"],
            "accepted": s["accepted"], "accepted_share": s["accepted_share"], "accepted_share_per_clip": stats([p["accepted_share"] for p in per_clip]),
            "accepted_by_top_two_score": s["accepted_by_top_two_score"], "accepted_by_top_two_score_share": s["accepted_by_top_two_score_share"],
            "top_two_would_accept_but_a_pair_disagrees": s["top_two_would_accept_but_a_pair_disagrees"],
            "one_source_only_unaccepted": s["one_source_only_unaccepted"], "one_source_share": round(s["one_source_only_unaccepted"] / max(1, s["frames"]), 3),
            "registered_from_keyframes": s["registered_from_keyframes"], "chained_from_previous_frame": s["chained_from_previous_frame"], "lost": s["lost"],
            "two_or_more_sources": s["two_or_more_sources"],
            "runtime_score_all_pairs_m": _dist([x["score_max_m"] for x in two]), "runtime_score_top_two_m": _dist([x["score_m"] for x in two]),
            "keyframes_matched_per_frame": s["keyframes_matched_per_frame"], "inliers_registered_frames": s["inliers_registered_frames"],
            "seconds_per_frame": {**s["seconds_per_frame"], "what": "features of the frame, matching to the keyframes and the fits; decoding is not in it"},
            "seconds_total_per_clip": stats([r["seconds"] for r in mine]),
            "truth": _truth_block([r["truth"] for r in mine])}
    pooled = _truth_block([r["truth"] for r in recs]); pooled.pop("frames")
    out["pooled_over_games"] = {"games": sorted(out["games"]), **pooled}
    return out


def read_loo_rows(rows_dir: str) -> list[dict]:
    """The private records of the --loo-clip runs in a folder (ptzloo_*_rows.json)."""
    recs = [json.load(open(p)) for p in sorted(Path(rows_dir).glob(LOO_PREFIX + "*_rows.json"))]
    if not recs:
        raise SystemExit(f"no {LOO_PREFIX}*_rows.json in {rows_dir}")
    return recs


def _outside_repo(out_dir: str) -> None:
    if Path(out_dir).resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise SystemExit("--out-dir is inside the repository: per-frame rows and homographies are private, write them outside it")


def loo_main(a) -> dict:
    """--loo-clip: the private record and homographies to --out-dir, the clip's aggregate to --summary (and returned)."""
    training_game(a.game); _outside_repo(a.out_dir)
    stills = load_clicked_stills(a.keyframes, a.game)
    path = lambda clip: os.path.join(a.clips_dir, clip)
    for r in stills.values():
        if not os.path.isfile(path(r["clip"])):
            raise SystemExit(f"clip {r['clip']} of {a.game} is not in {a.clips_dir}")
    from msu_alpha.vision import video
    rec = loo_clip(a.game, a.loo_clip, stills, court.court_block(), ptz.make_matcher(a.matcher), lambda clip: video.frames(path(clip)),
                   lambda clip, t: grab_still(path(clip), t), lambda clip: video.probe(path(clip))["fps"], step=a.step,
                   max_keyframes=a.max_keyframes, max_chain=a.max_chain, accept_m=a.accept_m, accept_pairs=a.accept_pairs)
    os.makedirs(a.out_dir, exist_ok=True)
    stem = os.path.join(a.out_dir, f"{LOO_PREFIX}{a.game}_{a.loo_clip}")
    json.dump(rec, open(stem + "_rows.json", "w"))
    np.save(stem + "_H.npy", homographies(rec["rows"], np.asarray(rec["C"]), (rec["picture"][1] / 2.0, rec["picture"][0] / 2.0)))
    public = {**json_safe(loo_clip_summary(rec, a.accept_m)), "matcher": a.matcher, "people_masked": False,
              "settings": {"min_inliers": ptz.MIN_INLIERS, "max_match_rms_px": ptz.MAX_MATCH_RMS_PX, "min_spread_share": ptz.MIN_SPREAD_SHARE,
                           "accept_m": a.accept_m, "accept_pairs": a.accept_pairs, "max_chain": a.max_chain, "max_keyframes": a.max_keyframes,
                           "truth_window_frames": TRUTH_WINDOW, "truth_max_picture_diff": TRUTH_MAX_DIFF},
              "note": "one clip, its own clicked still left out of the keyframes; truth_frame is ONE clicked frame, not an accuracy of the clip"}
    if a.summary:
        json.dump(public, open(a.summary, "w"), indent=1, allow_nan=False)
    return public


# ---- the same route on rendered clips (no footage)
SYN_LOO_VIEWS = ((0.0, 3.0, 2000.0), (1.5, 5.0, 2300.0), (-1.5, 4.0, 1900.0), (0.5, 6.5, 2500.0))   # the clicked view of each clip: aim x, y (m), f (px)


def synthetic_game(seed: int = 0, n_frames: int = 7, click_frame: int = 4, click_noise: float = 0.0, fps: float = 30.0, views=SYN_LOO_VIEWS) -> dict:
    """A rendered 'game' for the leave-own-click-out route: one clip per view, each a short pan and zoom through its
    clicked view at frame click_frame; the clicks are the anchor page's six points seen by the true camera of that frame
    (those inside the picture), with click_noise pixels of noise. Returns stills (as load_clicked_stills gives them),
    cams {clip: [true camera per frame]}, world, fps."""
    world = synthetic_world(seed); c = world["court"]; rng = np.random.default_rng(100 + seed); L = ptz.landmarks(c)
    stills, cams = {}, {}
    for n, (x, y, f) in enumerate(views):
        clip = f"{n:03d}_syn.mp4"
        cams[clip] = [(*aim((x + 0.25 * (i - click_frame), y + 0.6 * (i - click_frame))), f * (1.0 + 0.02 * (i - click_frame))) for i in range(n_frames)]
        px = ptz.project(SYN_C, *cams[clip][click_frame], np.array(list(L.values())))
        ok = (px[:, 0] > 5) & (px[:, 0] < SYN_SHAPE[1] - 5) & (px[:, 1] > 5) & (px[:, 1] < SYN_SHAPE[0] * ptz.BOTTOM_CUT)
        px = px + rng.normal(0, click_noise, px.shape) if click_noise else px
        stills[f"Syn_{n}"] = {"clip": clip, "time_s": click_frame / fps, "points": {k: (float(u), float(v)) for k, (u, v), o in zip(L, px, ok) if o}}
    return {"stills": stills, "cams": cams, "world": world, "fps": fps}


def synthetic_sources(g: dict):
    """(frames_of, grab, fps_of) that render the synthetic game's clips: what video decoding and ffmpeg are for a real one."""
    index = {r["clip"]: n for n, r in enumerate(g["stills"].values())}
    pic = lambda clip, i: render(g["world"], g["cams"][clip][i], t=i / g["fps"] + 10.0 * index[clip], seed=1000 * index[clip] + i)
    frames_of = lambda clip: ((i, pic(clip, i)) for i in range(len(g["cams"][clip])))
    grab = lambda clip, t: pic(clip, int(round(t * g["fps"])))
    return frames_of, grab, lambda clip: g["fps"]


def loo_selfcheck(seed: int = 0, n_features: int = 1500) -> dict:
    """Known answers for the leave-own-click-out route on a rendered game (4 clips of 7 frames, exact clicks): every
    clip's own still is found at its clicked frame, is never one of its keyframes, and the error at the clicked frame
    against the clip's own clicks is under 5 cm; the report counts what was run. Raises SystemExit when one fails."""
    g = synthetic_game(seed); c = g["world"]["court"]; matcher = ptz.make_matcher("sift", n_features=n_features)
    frames_of, grab, fps_of = synthetic_sources(g)
    solved = solve_stills("G32", g["stills"], c)
    recs = [loo_clip("G32", own, g["stills"], c, matcher, frames_of, grab, fps_of, solved=solved) for own in g["stills"]]
    rep = loo_report(recs)["games"]["G32"]; bad = []
    for r in recs:
        t = r["truth"]; true = g["cams"][r["clip"]]
        if r["still"] in r["keyframes"] or len(r["keyframes"]) != len(g["stills"]) - 1:
            bad.append(f"{r['still']}: its own still is among its keyframes")
        if t["frame"] != 4 or t["picture_diff"] != 0.0:
            bad.append(f"{r['still']}: the clicked frame was not found (frame {t['frame']}, picture difference {t['picture_diff']})")
        if t["error_m_median"] is None or not t["error_m_max"] < 0.05:
            bad.append(f"{r['still']}: error at the clicked frame {t['error_m_max']} m, expected under 0.05")
        worst = max(floor_error_m((x["pan"], x["tilt"], x["f"]), true[x["frame"]], c) if x["pan"] is not None else np.inf for x in r["rows"])
        if not worst < 0.05:
            bad.append(f"{r['still']}: a frame is {worst} m from the known camera")
    if rep["frames"] != sum(len(v) for v in g["cams"].values()) or rep["truth"]["truth_frames_with_an_error"] != len(recs) or rep["any_own_still_among_keyframes"]:
        bad.append("the report does not count the frames and truth frames that were run")
    if bad:
        raise SystemExit("loo selfcheck FAILED: " + "; ".join(bad))
    return {"loo_selfcheck": "passed", "what": "rendered clips only, no footage", "clips": len(recs), "frames": rep["frames"], "accepted_share": rep["accepted_share"],
            "error_m_at_clicked_frame": rep["truth"]["error_m_at_clicked_frame"], "seconds_per_frame": rep["seconds_per_frame"]["median"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--selftest", action="store_true"); ap.add_argument("--frames", type=int, default=90); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--clip"); ap.add_argument("--frames-dir"); ap.add_argument("--game"); ap.add_argument("--fits"); ap.add_argument("--stills")
    ap.add_argument("--out-dir"); ap.add_argument("--summary"); ap.add_argument("--dets"); ap.add_argument("--mask")
    ap.add_argument("--start", type=int, default=0); ap.add_argument("--stop", type=int); ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--matcher", default="sift"); ap.add_argument("--max-keyframes", type=int, default=0); ap.add_argument("--max-chain", type=int, default=30)
    ap.add_argument("--accept-m", type=float, default=ptz.ACCEPT_M); ap.add_argument("--accept-pairs", choices=ptz.ACCEPT_PAIRS, default="all")
    ap.add_argument("--loo-clip", metavar="STILL"); ap.add_argument("--keyframes"); ap.add_argument("--clips-dir")
    ap.add_argument("--loo-report", action="store_true"); ap.add_argument("--rows-dir"); ap.add_argument("--loo-selfcheck", action="store_true")
    a = ap.parse_args()
    if a.max_keyframes > 0 and a.accept_pairs == "all":
        raise SystemExit("--max-keyframes stops the search before every keyframe is tried, so 'every pair of sources agrees' could not be said of a frame: "
                         "use it with --accept-pairs top2 only")
    if a.selftest:
        print(json.dumps(selftest(a.frames, a.seed), indent=1))
        return
    if a.loo_selfcheck:
        print(json.dumps(loo_selfcheck(a.seed), indent=1))
        return
    if a.loo_report:
        if not (a.rows_dir and a.summary):
            raise SystemExit("--loo-report needs --rows-dir (the private folder of the --loo-clip runs) and --summary")
        report = json_safe(loo_report(read_loo_rows(a.rows_dir), a.accept_m))
        json.dump(report, open(a.summary, "w"), indent=1, allow_nan=False)
        print(json.dumps(report, indent=1))
        return
    if a.loo_clip:
        if not (a.game and a.keyframes and a.clips_dir and a.out_dir):
            raise SystemExit("--loo-clip needs --game, --keyframes, --clips-dir and --out-dir")
        public = loo_main(a)
        print(json.dumps(public, indent=1))
        return
    if not (a.game and a.fits and a.stills and a.out_dir) or bool(a.clip) == bool(a.frames_dir):
        raise SystemExit("needs --game, --fits, --stills, --out-dir and exactly one of --clip and --frames-dir (or --selftest)")
    training_game(a.game)
    repo = Path(__file__).resolve().parents[2]
    if Path(a.out_dir).resolve().is_relative_to(repo):
        raise SystemExit("--out-dir is inside the repository: per-frame rows and homographies are private, write them outside it")
    matcher = ptz.make_matcher(a.matcher)
    base = cv2.imread(a.mask, cv2.IMREAD_GRAYSCALE) if a.mask else None
    if a.mask and base is None:
        raise SystemExit(f"mask {a.mask} not found")
    C, keys, shape = load_keyframes(a.fits, a.game, a.stills, matcher, base)
    if a.clip:
        from msu_alpha.vision import video
        frames = video.frames(a.clip, a.start, a.stop, a.step)
    else:
        nums = sorted(int(p.stem) for p in Path(a.frames_dir).glob("*.png") if p.stem.isdigit())
        nums = [n for n in nums if n >= a.start and (a.stop is None or n < a.stop)][::a.step]
        frames = ((n, cv2.imread(str(Path(a.frames_dir) / f"{n}.png"), cv2.IMREAD_GRAYSCALE)) for n in nums)
    rows = register(frames, C, keys, shape, matcher, court.court_block(), boxes_by_frame(a.dets) if a.dets else None, base,
                    max_keyframes=a.max_keyframes, max_chain=a.max_chain, accept_m=a.accept_m, accept_pairs=a.accept_pairs)
    if not rows:
        raise SystemExit("no frames read")
    os.makedirs(a.out_dir, exist_ok=True)
    json.dump({"game": a.game, "rows": rows}, open(os.path.join(a.out_dir, "ptz_sequence_rows.json"), "w"))
    np.save(os.path.join(a.out_dir, "H_court_to_px.npy"), homographies(rows, C, (shape[1] / 2.0, shape[0] / 2.0)))
    public = {"game": a.game, "matcher": a.matcher, "keyframes": len(keys), "picture": list(shape), "frame_step": a.step, "people_masked": bool(a.dets),
              "settings": {"min_inliers": ptz.MIN_INLIERS, "max_match_rms_px": ptz.MAX_MATCH_RMS_PX, "min_spread_share": ptz.MIN_SPREAD_SHARE,
                           "accept_m": a.accept_m, "accept_pairs": a.accept_pairs, "max_chain": a.max_chain, "max_keyframes": a.max_keyframes},
              "tier": "computable", "note": "truth-free: shares, inliers and the runtime score of record 02; no error against clicked truth is in this file",
              **summarise(rows, a.accept_m)}
    if a.summary:
        json.dump(public, open(a.summary, "w"), indent=1)
    print(json.dumps(public, indent=1))


if __name__ == "__main__":
    main()
