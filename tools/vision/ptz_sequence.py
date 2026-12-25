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

Input: the game's camera centre and its clicked keyframes with fitted pan, tilt and focal length, as the private rows file
of tools/vision/ptz_from_clicks.py holds them ({game: {"C": [...], "frames": {still name: {"pan", "tilt", "f", ...}}}}),
and the keyframe stills <name>.png. Only development training games are accepted. Frames of another size than the stills
are resized to the stills' size (the fits are in the stills' pixels).

Per frame (msu_alpha.vision.ptz.SequenceRegistrar): features are matched to the keyframes (SIFT now; ptz.MATCHERS is where
a stronger matcher is added), every keyframe that passes the matched rule is one source, pan, tilt and focal length are
fitted to all sources' inlier rays with the centre fixed, starting from the previous frame's fit. Written per frame
(PRIVATE_OUT/ptz_sequence_rows.json, and H_court_to_px.npy with NaN where there is no camera): the camera, the number of
inliers, which keyframes matched, and the runtime score of the record: the disagreement in metres over the visible floor
between the fits from two different keyframes. One source only means unaccepted. The summary holds aggregates only.
PRIVATE_OUT must lie outside the repository (the tool refuses otherwise); the keyframe stills must be 1280x720, the size
the clicked fits are in.

What the score cannot see (synthetic, tests/vision/test_ptz_sequence.py): an error all keyframes share. A camera centre
3 m too far from the floor, with every keyframe refitted to its own clicks, leaves frames accepted at about 0.5 m error.

The runtime score is truth-free. Nothing this tool writes about a real clip is an accuracy: that needs clicked truth
frames (the record's acceptance test), which this tool never reads.
"""
import argparse, json, os, time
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


def summarise(rows: list[dict], accept_m: float = ptz.ACCEPT_M) -> dict:
    """Aggregates over the frames of one clip. Truth-free: shares, inliers and the runtime score, no error.
    accepted_although_a_pair_disagrees counts accepted frames where some pair of sources (not the two scored ones) is
    further apart than accept_m: the frames the two-source score lets through with a third keyframe objecting."""
    n = len(rows); by = lambda s: sum(r["status"] == s for r in rows)
    two = [r for r in rows if r["n_sources"] >= 2]
    return {"frames": n, "registered_from_keyframes": by("keyframes"), "chained_from_previous_frame": by("chained"), "lost": by("lost"),
            "one_source_only_unaccepted": sum(r["n_sources"] == 1 for r in rows), "two_or_more_sources": len(two),
            "accepted": sum(r["accepted"] for r in rows), "accepted_share": round(sum(r["accepted"] for r in rows) / max(1, n), 3),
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
                "accepted_wrong": sum(b["accepted"] for _, b in third),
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


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--selftest", action="store_true"); ap.add_argument("--frames", type=int, default=90); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--clip"); ap.add_argument("--frames-dir"); ap.add_argument("--game"); ap.add_argument("--fits"); ap.add_argument("--stills")
    ap.add_argument("--out-dir"); ap.add_argument("--summary"); ap.add_argument("--dets"); ap.add_argument("--mask")
    ap.add_argument("--start", type=int, default=0); ap.add_argument("--stop", type=int); ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--matcher", default="sift"); ap.add_argument("--max-keyframes", type=int, default=0); ap.add_argument("--max-chain", type=int, default=30)
    ap.add_argument("--accept-m", type=float, default=ptz.ACCEPT_M)
    a = ap.parse_args()
    if a.selftest:
        print(json.dumps(selftest(a.frames, a.seed), indent=1))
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
                    max_keyframes=a.max_keyframes, max_chain=a.max_chain, accept_m=a.accept_m)
    if not rows:
        raise SystemExit("no frames read")
    os.makedirs(a.out_dir, exist_ok=True)
    json.dump({"game": a.game, "rows": rows}, open(os.path.join(a.out_dir, "ptz_sequence_rows.json"), "w"))
    np.save(os.path.join(a.out_dir, "H_court_to_px.npy"), homographies(rows, C, (shape[1] / 2.0, shape[0] / 2.0)))
    public = {"game": a.game, "matcher": a.matcher, "keyframes": len(keys), "picture": list(shape), "frame_step": a.step, "people_masked": bool(a.dets),
              "settings": {"min_inliers": ptz.MIN_INLIERS, "max_match_rms_px": ptz.MAX_MATCH_RMS_PX, "min_spread_share": ptz.MIN_SPREAD_SHARE,
                           "accept_m": a.accept_m, "max_chain": a.max_chain, "max_keyframes": a.max_keyframes},
              "tier": "computable", "note": "truth-free: shares, inliers and the runtime score of record 02; no error against clicked truth is in this file",
              **summarise(rows, a.accept_m)}
    if a.summary:
        json.dump(public, open(a.summary, "w"), indent=1)
    print(json.dumps(public, indent=1))


if __name__ == "__main__":
    main()
