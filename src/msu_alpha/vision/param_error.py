"""Error cards for the court, relation and team parameters: a SIMULATED PRECISION, not a validation.

Decision 04 (first step): a parameter counts only with an error card (error, n, coverage, tier, or "unmeasurable").
No truth exists yet, so the error is simulated. People who stand still in a training clip show how much the ground
point jitters; that jitter (the residual about each person's own 1.5 s moving average) is cut into time blocks, which
keeps its correlation in time, and replayed on every track's low-passed path through params.court_signals. The error
of a parameter is how far the replayed value lands from the value of the clean path, over 50 draws.

What a card does NOT show (decisions 04 and 06): bias. A wrong registration, a swapped identity or a wrong team label
moves the clean and the replayed value together. Standing people are the easy frames (no blur, few occlusions), and
jitter slower than 1.5 s is not replayed, so the card understates the error of a running player and of slow drift.
The clean path is the observed one smoothed, so it still carries the slow part of the real jitter as if it were motion.
The error is pooled over all tracks of the clip: small where a player runs, much larger where one stands.
A card never raises a tier: every parameter stays "computable".

Also here, for the catalogue run on a cached Colab clip (tools/vision/params_run.py): poses_from_rows and id_agreement
keep keypoints and per-track labels of ANOTHER tracking run out (track ids mean nothing across runs); cluster_quantiles
and share_outside give the plausibility percentiles an interval whose unit is a track, not a frame; ground_point_split
counts where the ground point of every player-frame came from; gap_spanning and near_change mark the frames whose
smoothing window crosses a hole in the track or a change of ground-point source. None of them involves truth either.

Residuals are kept in the image, in units of the person's box height. Whether that unit transfers better between people
than court metres is not settled: on the G30 run with whole-clip poses the spread of the residual size between the 16
standing segments (standard deviation over mean of the per-segment root mean square; pool_summary) is 59% in box heights
against 77% in court metres, and box heights are the lower of the two in about 9 of 10 redraws of the segments. An
earlier run (first 600 frames of poses) gave 26% against 57%.
"""
from __future__ import annotations

import numpy as np

from . import court, params

TRAINING_GAMES = frozenset({"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"})
KIND = "simulated precision, not a validation"  # on every card: replayed standing-player jitter, no truth involved
GROUPS = ("court", "relation", "team")  # the groups the replay reaches; box and pose parameters get "unmeasurable"
MIN_UNITS = 10  # tracks with a value below which a card says "unmeasurable"
BOOT = 200  # redraws behind every 95% interval here; the unit redrawn is a whole track or a whole standing segment


def require_training(game: str) -> None:
    """Residuals are fitted on development training games only; a holdout or gold game (anything else) is refused."""
    if game not in TRAINING_GAMES:
        raise ValueError(f"{game!r} is not a development training game ({', '.join(sorted(TRAINING_GAMES))}); holdout and gold games are never read here")


def _runs(frames: np.ndarray, ok: np.ndarray) -> list[np.ndarray]:
    """Index arrays of the maximal runs of consecutive frame numbers on which ok is true."""
    idx = np.flatnonzero(ok)
    return [] if not len(idx) else np.split(idx, np.flatnonzero((np.diff(idx) != 1) | (np.diff(frames[idx]) != 1)) + 1)


def lowpass(xy: np.ndarray, frames: np.ndarray, k: int) -> np.ndarray:
    """Centred k-frame moving average of a path (T, 2), separately on every run of consecutive finite frames; the
    window shrinks symmetrically towards the ends of a run, so no frame is lost and nothing is averaged across a gap."""
    out = np.full(xy.shape, np.nan)
    for r in _runs(frames, np.isfinite(xy).all(1)):
        n = len(r); i = np.arange(n); w = np.minimum(k // 2, np.minimum(i, n - 1 - i))
        c = np.vstack([np.zeros((1, 2)), np.cumsum(xy[r], 0)])
        out[r] = (c[i + w + 1] - c[i - w]) / (2 * w + 1)[:, None]
    return out


def still_segments(tracks: dict, Hs, reg_ok, game: str, poses: dict | None = None, min_len: int = 75, trend: int = 45, max_speed: float = 0.25) -> list[dict]:
    """Standing stretches of one training clip and their ground-point residuals.
    tracks = {id: (frames (T,), boxes (T, 4))}; poses = {id: (kp (T, 17, 2), conf (T, 17))}, optional.
    A segment is min_len or more consecutive registered frames of one track whose trend-smoothed speed has a median under
    max_speed (the rule of results/vision/params_noise_floor_G30.json). Its residual is the image ground point minus the
    image of the segment's trend-frame moving average on the floor, over the box height: the jitter faster than the trend.
    Returns dicts with frames, boxes, trend (L, 2) court metres, res (L, 2) box heights, res_m (L, 2) court metres, src (L,)."""
    require_training(game); out = []
    for tid, (frames, boxes) in tracks.items():
        kp, conf = poses[tid] if poses and tid in poses else (None, None)
        xy, src = params.court_positions(frames, boxes, Hs, reg_ok, kp, conf); gp, _ = params.ground_point(boxes, kp, conf, frames)
        for r in _runs(frames, np.isfinite(xy).all(1)):
            if len(r) < min_len:
                continue
            slow = np.stack([params._smooth(xy[r, j], trend) for j in (0, 1)], 1)
            v = np.hypot(params._rate(slow[:, 0], frames[r], lag=5), params._rate(slow[:, 1], frames[r], lag=5))
            if not np.nanmedian(v) < max_speed:
                continue
            tr = lowpass(xy[r], frames[r], trend); h = boxes[r, 3] - boxes[r, 1]
            img = np.stack([court.apply_h(Hs[f], p[None])[0] for f, p in zip(frames[r], tr)])
            out.append(dict(frames=frames[r], boxes=boxes[r], trend=tr, res=(gp[r] - img) / h[:, None], res_m=xy[r] - tr, src=src[r]))
    return out


def noise(blocks: list[np.ndarray], T: int, rng: np.random.Generator, block: int = 90, fade: int = 10) -> np.ndarray:
    """T frames of jitter (T, 2) built from measured time blocks: stretches of up to `block` frames are cut at random
    from the residual series (a series is drawn in proportion to its length) and joined with an equal-power cross-fade
    of `fade` frames, so the correlation inside a block is the measured one, the size is kept and no jump is added.
    Without a single residual frame there is nothing to replay: a ValueError."""
    out = np.zeros((T, 2)); p = np.array([len(b) for b in blocks], float); pos = 0
    if not p.sum():
        raise ValueError("no residual frames to replay: no standing segment was found")
    p /= p.sum()
    while pos < T:
        b = blocks[rng.choice(len(blocks), p=p)]; L = min(block, len(b)); s = int(rng.integers(0, len(b) - L + 1))
        w = np.ones(L); f = min(fade, L // 2); ramp = np.sin(np.pi / 2 * (np.arange(f) + 0.5) / f)
        w[L - f:] = ramp[::-1]
        if pos:
            w[:f] = ramp
        n = min(L, T - pos); out[pos:pos + n] += (w[:, None] * b[s:s + L])[:n]; pos += L - f
    return out


def _boxes_at(xy: np.ndarray, frames: np.ndarray, boxes: np.ndarray, Hs) -> np.ndarray:
    """The track's boxes moved so that the bottom centre sits on court point xy (T, 2); a frame without one keeps its box."""
    out = np.array(boxes, float); m = np.isfinite(xy).all(1)
    if m.any():
        p = np.einsum("tij,tj->ti", np.stack([Hs[f] for f in frames[m]]), np.hstack([xy[m], np.ones((int(m.sum()), 1))]))
        d = p[:, :2] / p[:, 2:3] - np.stack([(out[m, 0] + out[m, 2]) / 2, out[m, 3]], 1)
        out[m] += np.hstack([d, d])
    return out


def _shift(boxes: np.ndarray, res: np.ndarray) -> np.ndarray:
    """Boxes moved by a residual given in box heights."""
    d = res * (boxes[:, 3] - boxes[:, 1])[:, None]
    return boxes + np.hstack([d, d])


def _others(sim: dict, Hs, reg_ok) -> dict:
    """others[f] = (ids, court positions) of every simulated track in frame f, in the form params.court_signals expects."""
    ids = np.concatenate([np.full(len(f), t) for t, (f, _) in sim.items()]); fr = np.concatenate([f for f, _ in sim.values()])
    xy = np.vstack([params.court_positions(f, b, Hs, reg_ok)[0] for f, b in sim.values()])
    o = np.argsort(fr, kind="stable"); cut = np.flatnonzero(np.diff(fr[o])) + 1
    return {int(fr[i[0]]): (ids[i], xy[i]) for i in np.split(o, cut) if fr[i[0]] in reg_ok}


def _values(sim: dict, Hs, reg_ok, teams: dict | None, keep: set, names: list[str]) -> np.ndarray:
    """Parameter values (tracks in `keep` x names), nan where a parameter has no value, for one simulated world."""
    oth = _others(sim, Hs, reg_ok); rows = []
    for t in sorted(keep):
        o = dict(oth); o["_own"] = t
        v = params.summarise(params.court_signals(*sim[t], Hs, reg_ok, o, teams=teams))
        rows.append([np.nan if v[n] is None else v[n] for n in names])
    return np.array(rows, float)


def error_cards(tracks: dict, Hs, reg_ok, blocks: list[np.ndarray], game: str, teams: dict | None = None, draws: int = 50, seed: int = 0,
                min_frames: int = 60, path_frames: int = 31, poses: dict | None = None) -> dict:
    """{parameter name: card} for every catalogue parameter.
    tracks = {id: (frames, boxes)} of a training clip; blocks = residual series in box heights (still_segments(...)['res']).
    Each track's observed court path, low-passed over path_frames, stands in for the true path (a plausible one, not the
    truth). Every draw adds an independent block-built jitter to every track and recomputes all parameters, the other
    players' positions included. Card of a court, relation or team parameter: error = root mean square of (replayed minus
    clean) over tracks and draws, bias = its mean, error_p95 = 95th percentile of its size, n = tracks of min_frames or
    more that have a value, coverage = share of all track-draws with a value, typical and track_sd = median and spread of
    the clean value between tracks (track_sd is context only: the "resolved" test needs possessions or labelled windows).
    Every other parameter, and any with fewer than MIN_UNITS tracks, gets error = "unmeasurable" and the reason; so does
    every parameter when no residual frame exists (no standing segment), because nothing can be replayed.
    poses = {id: (kp (T, 17, 2), conf (T, 17))}, optional: where given, the clean path of that track is the path of the
    ground point the catalogue itself uses (params.ground_point: ankles, or the box moved by the ankle offset), so the
    cards describe the values as computed; a track without poses keeps its box-bottom path. The replay itself moves
    boxes only: the measured jitter (blocks) carries whatever ground point it was measured with."""
    require_training(game); rng = np.random.default_rng(seed); cat = params.catalogue()
    if not sum(len(b) for b in blocks):
        return {c["name"]: {"unit": c["unit"], "tier": c["tier"], "kind": KIND, "error": "unmeasurable", "reason": "no standing segment, so no jitter to replay"} for c in cat}
    names = [c["name"] for c in cat if c["group"] in GROUPS]
    clean = {}
    for t, (frames, boxes) in tracks.items():
        frames = np.asarray(frames); boxes = np.asarray(boxes, float)
        kp, conf = poses[t] if poses and t in poses else (None, None)
        clean[t] = (frames, _boxes_at(lowpass(params.court_positions(frames, boxes, Hs, reg_ok, kp, conf)[0], frames, path_frames), frames, boxes, Hs))
    keep = {t for t, (f, _) in clean.items() if len(f) >= min_frames}
    base = _values(clean, Hs, reg_ok, teams, keep, names) if keep else np.zeros((0, len(names)))
    err = np.stack([_values({t: (f, _shift(b, noise(blocks, len(f), rng))) for t, (f, b) in clean.items()}, Hs, reg_ok, teams, keep, names) - base
                    for _ in range(draws)]) if keep else np.zeros((draws, 0, len(names)))
    cards = {}
    for c in cat:
        card = {"unit": c["unit"], "tier": c["tier"], "kind": KIND}
        if c["group"] not in GROUPS:
            cards[c["name"]] = card | {"error": "unmeasurable", "reason": "no jitter replay exists for image-box and pose parameters; they need labelled keypoints"}
            continue
        j = names.index(c["name"]); e = err[:, :, j]; ok = np.isfinite(e); n = int((np.isfinite(base[:, j]) & ok.any(0)).sum()) if keep else 0
        if n < MIN_UNITS:
            cards[c["name"]] = card | {"error": "unmeasurable", "reason": f"a value on {n} tracks, fewer than {MIN_UNITS}", "n": n}
            continue
        b = base[np.isfinite(base[:, j]), j]
        cards[c["name"]] = card | {"error": _r(np.sqrt(np.mean(e[ok] ** 2))), "bias": _r(np.mean(e[ok])), "error_p95": _r(np.percentile(np.abs(e[ok]), 95)),
                                   "n": n, "draws": draws, "coverage": round(float(ok.mean()), 3), "typical": _r(np.median(b)), "track_sd": _r(np.std(b))}
    return cards


def _r(x: float) -> float:
    """Four significant digits: enough for an error estimate, and stable to print."""
    return float(f"{float(x):.4g}")


def standing_check(segments: list[dict], Hs, reg_ok, draws: int = 50, seed: int = 0) -> dict:
    """Does the replay reproduce what standing people read? For every standing segment the jitter of the OTHER segments is
    replayed on its trend path (leave one segment out), and the speed that params.court_signals then reports is compared
    with the speed it reports on the segment as observed. Returns the two 95th percentiles (m/s) and their ratio.
    Decision 04, test 2 asks for a ratio within 0.67 to 1.5 on the test game; on the game the blocks come from this is
    only a consistency check."""
    rng = np.random.default_rng(seed); obs, sim = [], []  # one entry per segment: observed speeds, replayed speeds of all draws

    def sp(frames, boxes):
        v = params.court_signals(frames, boxes, Hs, reg_ok)["speed_mps"]
        return v[np.isfinite(v)]

    for i, s in enumerate(segments):
        rest = [o["res"] for k, o in enumerate(segments) if k != i]
        if not rest:
            break
        base = _boxes_at(s["trend"], s["frames"], s["boxes"], Hs)
        obs.append(sp(s["frames"], _shift(base, s["res"])))
        sim.append(np.concatenate([sp(s["frames"], _shift(base, noise(rest, len(s["frames"]), rng))) for _ in range(draws)]))
    if not obs:
        return {"segments": len(segments), "observed_p95_mps": None, "predicted_p95_mps": None, "ratio": None}
    o, p = float(np.percentile(np.concatenate(obs), 95)), float(np.percentile(np.concatenate(sim), 95))
    # 95% interval: the standing segments are the sample, so whole segments are redrawn (observed and replayed together)
    boot = []
    for _ in range(BOOT):
        i = rng.integers(0, len(obs), len(obs)); bo = np.concatenate([obs[k] for k in i]); bs = np.concatenate([sim[k] for k in i])
        if len(bo) and len(bs) and np.percentile(bo, 95) > 0:
            boot.append([np.percentile(bo, 95), np.percentile(bs, 95), np.percentile(bs, 95) / np.percentile(bo, 95)])
    lo, hi = (np.percentile(np.array(boot), [2.5, 97.5], axis=0) if boot else np.full((2, 3), np.nan)); iv = lambda j: [round(float(lo[j]), 3), round(float(hi[j]), 3)]
    return {"segments": len(segments), "frames": int(sum(len(s["frames"]) for s in segments)), "draws": draws,
            "observed_p95_mps": round(o, 3), "predicted_p95_mps": round(p, 3), "ratio": round(p / o, 3),
            "interval_95": {"observed_p95_mps": iv(0), "predicted_p95_mps": iv(1), "ratio": iv(2), "how": f"{BOOT} redraws of whole segments"}}


def pool_summary(segments: list[dict]) -> dict:
    """Aggregates of the residual pool: how much jitter is replayed, and from which ground point it was measured."""
    if not segments:
        return {"segments": 0, "frames": 0}
    res = np.vstack([s["res"] for s in segments]); m = np.hypot(*np.vstack([s["res_m"] for s in segments]).T); src = np.concatenate([s["src"] for s in segments])
    size = lambda key: np.array([np.sqrt((s[key] ** 2).sum(1).mean()) for s in segments])  # one root mean square per segment
    cv = lambda v: round(float(v.std() / v.mean()), 3) if len(v) > 1 and v.mean() > 0 else None
    return {"segments": len(segments), "frames": int(len(res)),
            "spread_between_segments": {"box_heights": cv(size("res")), "court_m": cv(size("res_m")),
                                        "how": "standard deviation over mean of the per-segment root mean square residual"},
            "rms_box_heights": {"image_x": round(float(np.sqrt(np.mean(res[:, 0] ** 2))), 4), "image_y": round(float(np.sqrt(np.mean(res[:, 1] ** 2))), 4)},
            "scatter_m": {"median": round(float(np.median(m)), 3), "p95": round(float(np.percentile(m, 95)), 3)},
            "share_of_frames_by_ground_point": {"ankle": round(float(np.mean(src == params.GP_ANKLE)), 3),
                                                "box_with_ankle_offset": round(float(np.mean(src == params.GP_BOX_OFFSET)), 3),
                                                "box": round(float(np.mean(src == params.GP_BOX)), 3)}}


def poses_from_rows(tracks: dict, frame, track, kp, conf, box=None, tol_px: float = 1.0) -> tuple[dict, dict]:
    """Keypoint rows of a cache file (one row per person pose: frame, track id, kp (17, 2), conf (17,), box xyxy) laid on
    the tracks of THE SAME run: {id: (kp (T, 17, 2), conf (T, 17))} in the order of tracks[id][0], nan and 0 where a
    track-frame has no row, and a report. Track ids mean nothing across runs, so rows that do not belong are refused
    with a ValueError: a row whose (frame, id) is not in the tracks, a (frame, id) given twice, or (when box is given)
    a box more than tol_px from the track's box of that frame.
    Report: rows, track_frames, share_of_track_frames_with_a_pose, tracks_with_a_pose, tracks, box_max_diff_px (None without box)."""
    frame = np.asarray(frame).astype(int); track = np.asarray(track).astype(int); kp = np.asarray(kp, float); conf = np.asarray(conf, float)
    at = {(int(t), int(f)): i for t, (fr, _) in tracks.items() for i, f in enumerate(fr)}
    poses = {}; seen = set(); worst = 0.0
    for r, (f, t) in enumerate(zip(frame.tolist(), track.tolist())):
        if (t, f) not in at:
            raise ValueError(f"keypoint row {r}: track {t} has no box in frame {f}; these keypoints are from a different run than the tracks")
        if (t, f) in seen:
            raise ValueError(f"keypoint row {r}: track {t} in frame {f} is given twice")
        seen.add((t, f)); i = at[(t, f)]
        if box is not None:
            d = float(np.abs(np.asarray(box[r], float) - tracks[t][1][i]).max()); worst = max(worst, d)
            if d > tol_px:
                raise ValueError(f"keypoint row {r}: box of track {t} in frame {f} is {d:.1f} px from the track's box; these keypoints are from a different run than the tracks")
        if t not in poses:
            n = len(tracks[t][0]); poses[t] = (np.full((n, 17, 2), np.nan), np.zeros((n, 17)))
        poses[t][0][i] = kp[r]; poses[t][1][i] = conf[r]
    total = sum(len(fr) for fr, _ in tracks.values())
    return poses, {"rows": int(len(frame)), "track_frames": int(total), "share_of_track_frames_with_a_pose": round(len(seen) / total, 4) if total else None,
                   "tracks_with_a_pose": len(poses), "tracks": len(tracks), "box_max_diff_px": None if box is None else round(worst, 3)}


def id_agreement(tracks: dict, other: dict, ids=None, min_iou: float = 0.5) -> dict:
    """Do the ids of another run (other = {id: (frames, boxes)}) name the same people as the ids of this run (tracks)?
    For every id in ids (default: all ids of other), each of its frames in other counts as agreeing when this run has
    the same id in that frame with a box overlap (intersection over union) of min_iou or more.
    Returns ids, ids_in_both, frames (of other, over ids) and share_of_frames_agreeing (None without a frame). Per-track
    labels made on another run (team labels, say) may be used on this one only when the share is close to 1."""
    ids = [int(t) for t in (other if ids is None else ids)]; n = good = both = 0
    for t in ids:
        if t not in other:
            continue
        fo, bo = other[t]; n += len(fo)
        if t not in tracks:
            continue
        both += 1; mine = {int(f): b for f, b in zip(*tracks[t])}
        for f, q in zip(fo, np.asarray(bo, float)):
            p = mine.get(int(f))
            if p is None:
                continue
            w = min(p[2], q[2]) - max(p[0], q[0]); h = min(p[3], q[3]) - max(p[1], q[1]); inter = max(w, 0.0) * max(h, 0.0)
            union = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - inter
            good += bool(union > 0 and inter / union >= min_iou)
    return {"ids": len(ids), "ids_in_both": both, "frames": int(n), "min_iou": min_iou, "share_of_frames_agreeing": round(good / n, 4) if n else None}


def near_change(change, half: int) -> np.ndarray:
    """change (T - 1,) says whether something changes between sample i and sample i + 1 of a series of T samples.
    Returns (T,) bool: True where the index window i - half .. i + half (cut at the ends) contains such a change."""
    c = np.concatenate([[0], np.cumsum(np.asarray(change, bool))]); T = len(c); i = np.arange(T)
    return c[np.minimum(i + half, T - 1)] > c[np.maximum(i - half, 0)]


def gap_spanning(frames, half: int, min_missing: int = 1) -> np.ndarray:
    """(T,) bool: True where the index window i - half .. i + half of one track's frame numbers contains a hole of
    min_missing or more missing frames. params.court_signals smooths over array indexes, so a value whose window
    spans a hole mixes positions from before and after it as if they were neighbours in time (a revived track)."""
    return near_change(np.diff(np.asarray(frames)) - 1 >= min_missing, half)


def _finite(by_unit) -> list[np.ndarray]:
    """The finite values of every unit, units without one dropped."""
    out = [np.asarray(v, float) for v in by_unit]
    return [v[np.isfinite(v)] for v in out if np.isfinite(v).any()]


def cluster_quantiles(by_unit, ps=(50, 95), draws: int = BOOT, seed: int = 0, digits: int = 2) -> dict | None:
    """Percentiles of a per-frame signal pooled over units (one array of frames per track), each with a 95% interval.
    Frames of one track are not independent, so the interval redraws whole tracks (with replacement, `draws` times),
    not frames. Returns {"p50": value, ..., "interval_95": {"p50": [low, high], ...}, "frames": n, "tracks": units with a
    finite frame}, None when no unit has a finite frame; with a single unit the interval is that value twice (no spread
    between tracks can be seen)."""
    units = _finite(by_unit)
    if not units:
        return None
    rng = np.random.default_rng(seed); r = lambda x: round(float(x), digits)
    val = np.percentile(np.concatenate(units), ps)
    boot = np.array([np.percentile(np.concatenate([units[k] for k in rng.integers(0, len(units), len(units))]), ps) for _ in range(draws)])
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    return {f"p{p}": r(v) for p, v in zip(ps, val)} | {"interval_95": {f"p{p}": [r(a), r(b)] for p, a, b in zip(ps, lo, hi)},
                                                        "frames": int(sum(len(u) for u in units)), "tracks": len(units)}


def share_outside(by_unit, low: float | None = None, high: float | None = None, draws: int = BOOT, seed: int = 0) -> dict | None:
    """Share of the pooled finite frames below `low` or above `high` (strictly; a bound of None is not applied), with a
    95% interval from redrawing whole tracks. The bounds are stated physical limits, not fitted values.
    Returns {"low", "high", "share", "interval_95": [low, high], "frames", "tracks"}; None when no unit has a finite frame."""
    units = _finite(by_unit)
    if not units:
        return None
    bad = lambda v: ((v < low) if low is not None else np.zeros(len(v), bool)) | ((v > high) if high is not None else np.zeros(len(v), bool))
    k = np.array([int(bad(u).sum()) for u in units], float); n = np.array([len(u) for u in units], float)
    rng = np.random.default_rng(seed); i = rng.integers(0, len(units), (draws, len(units)))
    lo, hi = np.percentile(k[i].sum(1) / n[i].sum(1), [2.5, 97.5])
    return {"low": low, "high": high, "share": round(float(k.sum() / n.sum()), 4), "interval_95": [round(float(lo), 4), round(float(hi), 4)],
            "frames": int(n.sum()), "tracks": len(units)}


def ground_point_split(tracks: dict, poses: dict | None = None, reg_ok=None) -> dict:
    """How the ground point of every player-frame was found (params.ground_point): ankles, the box moved by the track's
    ankle offset, or the box bottom alone. Counted over all track-frames, or over the registered ones when reg_ok is
    given. Also how many tracks use one source only and how many mix them: a track never mixes the plain box with the
    other two, so `tracks_box_only` are exactly the tracks that never show both ankles."""
    n = {params.GP_ANKLE: 0, params.GP_BOX_OFFSET: 0, params.GP_BOX: 0}; kinds = {"ankle_only": 0, "ankle_and_box_with_offset": 0, "box_with_offset_only": 0, "box_only": 0}
    for t, (frames, boxes) in tracks.items():
        kp, conf = poses[t] if poses and t in poses else (None, None)
        src = params.ground_point(np.asarray(boxes, float), kp, conf, np.asarray(frames))[1]
        if reg_ok is not None:
            src = src[[f in reg_ok for f in frames]]
        if not len(src):
            continue
        for c in n:
            n[c] += int((src == c).sum())
        a, o, b = (bool((src == c).any()) for c in (params.GP_ANKLE, params.GP_BOX_OFFSET, params.GP_BOX))
        kinds["box_only" if b else "ankle_and_box_with_offset" if a and o else "ankle_only" if a else "box_with_offset_only"] += 1
    total = sum(n.values()); sh = lambda c: round(n[c] / total, 4) if total else None
    return {"frames": int(total), "ankle": sh(params.GP_ANKLE), "box_with_ankle_offset": sh(params.GP_BOX_OFFSET), "box": sh(params.GP_BOX),
            "frames_by_source": {"ankle": n[params.GP_ANKLE], "box_with_ankle_offset": n[params.GP_BOX_OFFSET], "box": n[params.GP_BOX]},
            "tracks": int(sum(kinds.values())), "tracks_by_sources_used": kinds}
