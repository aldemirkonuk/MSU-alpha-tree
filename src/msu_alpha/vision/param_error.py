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

from . import court, ground, params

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
        g = params.court_ground_point(frames, boxes, Hs, reg_ok, kp, conf); xy, src, gp = g["xy"], g["src"], g["px"]  # one ground point, read once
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


def _values(sim: dict, Hs, reg_ok, teams: dict | None, keep: set, names: list[str], smoother: str | None = None) -> np.ndarray:
    """Parameter values (tracks in `keep` x names), nan where a parameter has no value, for one simulated world."""
    oth = _others(sim, Hs, reg_ok); rows = []
    for t in sorted(keep):
        o = dict(oth); o["_own"] = t
        v = params.summarise(params.court_signals(*sim[t], Hs, reg_ok, o, teams=teams, smoother=smoother))
        rows.append([np.nan if v[n] is None else v[n] for n in names])
    return np.array(rows, float)


def error_cards(tracks: dict, Hs, reg_ok, blocks: list[np.ndarray], game: str, teams: dict | None = None, draws: int = 50, seed: int = 0,
                min_frames: int = 60, path_frames: int = 31, poses: dict | None = None, smoother: str | None = None) -> dict:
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
    boxes only: the measured jitter (blocks) carries whatever ground point it was measured with.
    smoother: as params.court_signals (default params.DEFAULT_SMOOTHER); the clean and the replayed values use the same one."""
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
    base = _values(clean, Hs, reg_ok, teams, keep, names, smoother) if keep else np.zeros((0, len(names)))
    err = np.stack([_values({t: (f, _shift(b, noise(blocks, len(f), rng))) for t, (f, b) in clean.items()}, Hs, reg_ok, teams, keep, names, smoother) - base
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


def standing_check(segments: list[dict], Hs, reg_ok, draws: int = 50, seed: int = 0, smoother: str | None = None) -> dict:
    """Does the replay reproduce what standing people read? For every standing segment the jitter of the OTHER segments is
    replayed on its trend path (leave one segment out), and the speed that params.court_signals then reports is compared
    with the speed it reports on the segment as observed. Returns the two 95th percentiles (m/s) and their ratio.
    Decision 04, test 2 asks for a ratio within 0.67 to 1.5 on the test game; on the game the blocks come from this is
    only a consistency check."""
    rng = np.random.default_rng(seed); obs, sim = [], []  # one entry per segment: observed speeds, replayed speeds of all draws

    def sp(frames, boxes):
        v = params.court_signals(frames, boxes, Hs, reg_ok, smoother=smoother)["speed_mps"]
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
    """How the ground point of every player-frame was found (ground.ground_points, the catalogue's variant): ankles, the box moved by the track's
    ankle offset, or the box bottom alone. Counted over all track-frames, or over the registered ones when reg_ok is
    given. Also how many tracks use one source only and how many mix them: a track never mixes the plain box with the
    other two, so `tracks_box_only` are exactly the tracks that never show both ankles."""
    n = {params.GP_ANKLE: 0, params.GP_BOX_OFFSET: 0, params.GP_BOX: 0}; kinds = {"ankle_only": 0, "ankle_and_box_with_offset": 0, "box_with_offset_only": 0, "box_only": 0}
    for t, (frames, boxes) in tracks.items():
        kp, conf = poses[t] if poses and t in poses else (None, None)
        src = ground.ground_points(np.asarray(boxes, float), kp, conf, np.asarray(frames))[params.GROUND_VARIANT][1]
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


# ---------- the two smoothers of params.court_signals, compared without truth

# The standing rule of results/vision/ground_point_G30.json (its primary rule, set there before any result; nothing is
# chosen here): a frame is slow when the hip midpoint, camera motion removed and read in floor metres at the box point,
# has a net displacement under net_speed_limit_mps over the centred 1 s window; a segment is min_segment_frames or more
# slow frames in a row inside one piece on which the box point and the catalogue's ground point are both continuous.
HIP_RULE = {"name": "hip_camera_compensated_0.25", "source": "results/vision/ground_point_G30.json (standing_definition and standing.hip_camera_compensated_0.25)",
            "net_speed_window_frames": 30, "hip_min_conf": 0.3, "net_speed_limit_mps": 0.25, "min_segment_frames": 45}
MIN_STANDING_SEGMENTS = 6  # under this a standing reading settles nothing (the reading rule of results/vision/ground_point_G31.json)
SPEED_LIMIT_MPS, ACCEL_LIMIT_MPS2 = 10.0, 10.0  # the stated physical limits of the catalogue run (not fitted)
LINE_2 = {"speed_p95_mps": 0.5, "accel_p95_mps2": 1.0}  # decision 01, line 2; that line asks for free-throw segments, which these are not


def hip_standing_segments(tracks: dict, poses: dict, Hs, reg_ok, cams: np.ndarray, rule: dict = HIP_RULE) -> list[tuple[int, np.ndarray]]:
    """(track id, sample indexes) of every standing segment under HIP_RULE, the way tools/vision/ground_point_test.py
    picks them: without looking at any ground point's smoothed speed. tracks = {id: (frames, boxes)};
    poses = {id: (kp, conf)} AS READ (shared poses not dropped, as in that tool); cams (n, 6) = the 2x3 affine that
    carries frame f - 1 to frame f, nan where unknown. Tracks without a pose have no hips and give no segment."""
    out = []
    for t, (frames, boxes) in tracks.items():
        if t not in poses:
            continue
        frames = np.asarray(frames); kp, conf = poses[t]
        box = params.court_ground_point(frames, boxes, Hs, reg_ok, kp, conf, "box"); fb = params.court_ground_point(frames, boxes, Hs, reg_ok, kp, conf)
        hip = ground.hip_steps_m(frames, kp, conf, cams, ground.court_jacobian(box["H"], box["px"]), rule["hip_min_conf"])
        hip[~np.isfinite(box["xy"]).all(1)] = np.nan  # the picking signal lives where the player is on the floor
        sel = ground.net_speed(hip, rule["net_speed_window_frames"]); inside = np.zeros(len(frames), bool)
        for s in ground.shared_pieces(frames, [box["xy"], fb["xy"]]):
            inside[s] = True
        for s in ground.slow_runs(sel, rule["net_speed_limit_mps"], rule["min_segment_frames"]):
            j = np.arange(s.start, s.stop); j = j[inside[j]]
            if len(j) >= rule["min_segment_frames"]:
                out.append((t, j))
    return out


def _r3(x):
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_r3(v) for v in x]
    return None if x is None or not np.isfinite(x) else round(float(x), 3)


def _paired(a: list[np.ndarray], b: list[np.ndarray], q: float, seed: int) -> dict:
    """Pooled percentile q of a and of b over the same segments and frames, and a minus b with an interval that redraws
    whole segments (ground.bootstrap_segments), plus in how many segments a is the lower of the two."""
    r = ground.bootstrap_segments(a, q, seed=seed, other=b)
    per = [(ground.pooled_percentile([x], q), ground.pooled_percentile([y], q)) for x, y in zip(a, b) if np.isfinite(x).any() and np.isfinite(y).any()]
    return {"rts": _r3(r["value"]), "moving_average": _r3(r.get("other_value")), "rts_minus_moving_average": _r3(r.get("difference")),
            "difference_ci95": _r3(r.get("difference_ci95", [np.nan, np.nan])), "share_of_resamples_below_zero": _r3(r.get("share_of_resamples_below_zero")),
            "segments": r["n_segments"], "frames": r["n_frames"], "segments_where_rts_is_lower": sum(1 for x, y in per if x < y), "segments_where_rts_is_higher": sum(1 for x, y in per if x > y)}


def _beyond(by_unit, high: float, seed: int) -> dict | None:
    """share_outside above `high`, plus the exact number of frames beyond it ("frames_beyond"): the share is rounded to four
    places, so a rare value (under 1 frame in 20000) would read as a share of 0 and pass for "none"."""
    d = share_outside(by_unit, None, high, seed=seed)
    return d if d is None else d | {"frames_beyond": int(sum((np.asarray(v, float)[np.isfinite(v)] > high).sum() for v in by_unit))}


def compare_smoothers(tracks: dict, poses: dict, poses_as_read: dict, Hs, reg_ok, cams, min_frames: int = 60, seed: int = 0, other_settings: list[dict] | None = None) -> dict:
    """params.court_signals with "moving_average" and with "rts" on one clip, read with the checks that need no truth:
    standing people (hip_standing_segments), values beyond the stated physical limits, and coverage. Aggregates only.
    tracks = {id: (frames, boxes)}; poses = what the catalogue uses (shared poses dropped); poses_as_read = for the
    standing rule; cams = camera-motion affines (n, 6), or None: then no standing block. Tracks under min_frames are
    left out, as in the catalogue run. other_settings = [{"name", "model", "q", "sigma_px"}, ...]: other RTS settings to read
    on the standing segments for sensitivity; nothing is chosen from them.
    Every number is a noise or plausibility reading: a smoother that reads less on standing people may also flatten real
    motion, which nothing here can see."""
    keep = [t for t, (f, _) in tracks.items() if len(f) >= min_frames]; S = {m: {} for m in params.SMOOTHERS}; has_xy = {}
    for t in keep:
        frames, boxes = tracks[t]; kp, cf = poses.get(t, (None, None))
        for m in params.SMOOTHERS:
            sig = params.court_signals(frames, boxes, Hs, reg_ok, kp=kp, conf=cf, smoother=m)
            S[m][t] = {"speed": sig["speed_mps"], "accel_t": np.abs(sig["accel_mps2"]), "accel_abs": sig["accel_abs_mps2"]}
        has_xy[t] = np.isfinite(params.court_positions(frames, boxes, Hs, reg_ok, kp, cf)[0]).all(1)
    n_xy = int(sum(m.sum() for m in has_xy.values())); fin = lambda m, k: [np.isfinite(S[m][t][k]) for t in keep]
    cov = {"track_frames_with_a_court_position": n_xy, "tracks": len(keep), "min_samples_for_a_parameter": params.MIN_SAMPLES}
    for m in params.SMOOTHERS:
        cov[m] = {}
        for k in ("speed", "accel_abs"):
            f = fin(m, k); n = int(sum(x.sum() for x in f))
            cov[m][k] = {"frames": n, "share_of_frames_with_a_court_position": round(n / n_xy, 4) if n_xy else None, "tracks_with_a_parameter_value": sum(1 for x in f if x.sum() >= params.MIN_SAMPLES)}
    cov["frames_with_a_speed_in_both"] = int(sum((a & b).sum() for a, b in zip(fin("rts", "speed"), fin("moving_average", "speed"))))
    cov["rts_speed_frames_where_the_moving_average_has_none"] = int(sum((a & ~b).sum() for a, b in zip(fin("rts", "speed"), fin("moving_average", "speed"))))
    cov["moving_average_speed_frames_where_rts_has_none"] = int(sum((b & ~a).sum() for a, b in zip(fin("rts", "speed"), fin("moving_average", "speed"))))
    imp = {"limits": {"speed_mps": SPEED_LIMIT_MPS, "accel_abs_mps2": ACCEL_LIMIT_MPS2}, "note": "share of frames beyond a stated physical limit; interval_95 redraws whole tracks"}
    for m in params.SMOOTHERS:
        both = {k: [S[m][t][k][np.isfinite(S["rts"][t][k]) & np.isfinite(S["moving_average"][t][k])] for t in keep] for k in ("speed", "accel_abs")}
        imp[m] = {"speed_over_limit": _beyond([S[m][t]["speed"] for t in keep], SPEED_LIMIT_MPS, seed),
                  "accel_abs_over_limit": _beyond([S[m][t]["accel_abs"] for t in keep], ACCEL_LIMIT_MPS2, seed),
                  "speed_over_limit_on_frames_both_have": _beyond(both["speed"], SPEED_LIMIT_MPS, seed),
                  "accel_abs_over_limit_on_frames_both_have": _beyond(both["accel_abs"], ACCEL_LIMIT_MPS2, seed),
                  "speed_mps": cluster_quantiles([S[m][t]["speed"] for t in keep], (50, 95, 99, 100), seed=seed),
                  "accel_abs_mps2": cluster_quantiles([S[m][t]["accel_abs"] for t in keep], (50, 95, 99, 100), seed=seed)}
    out = {"tracks": len(keep), "min_frames": min_frames, "coverage": cov, "impossible_values": imp}
    if cams is None:
        return out | {"standing": None}
    segs = [(t, j) for t, j in hip_standing_segments({t: tracks[t] for t in keep}, poses_as_read, Hs, reg_ok, cams)]
    st = {"rule": HIP_RULE, "segments": len(segs), "tracks": len({t for t, _ in segs}), "frames": int(sum(len(j) for _, j in segs)),
          "enough_segments_to_read": len(segs) >= MIN_STANDING_SEGMENTS, "line_2_of_decision_01_for_reference": LINE_2,
          "note": "segments of one track are not independent and one player can hold several track ids; pooled 95th percentiles are carried by a few segments. "
                  "The segments are picked from the hips, never from the smoothed speed under test. Not line 2 itself (that asks for free-throw segments)."}
    names = {"speed": "speed_mps", "accel_t": "accel_tangential_abs_mps2", "accel_abs": "accel_vector_mps2"}
    for k, name in names.items():
        own = {m: [S[m][t][k][j] for t, j in segs] for m in params.SMOOTHERS}
        both = [np.isfinite(a) & np.isfinite(b) for a, b in zip(own["rts"], own["moving_average"])]
        A = [a[m] for a, m in zip(own["rts"], both)]; B = [b[m] for b, m in zip(own["moving_average"], both)]
        st[name] = {"p95_on_frames_both_have": _paired(A, B, 95.0, seed), "p50_on_frames_both_have": _paired(A, B, 50.0, seed),
                    "p95_on_each_smoothers_own_frames": {m: {kk: _r3(v) if kk in ("value", "ci95") else v for kk, v in ground.bootstrap_segments(own[m], 95.0, seed=seed).items()} for m in params.SMOOTHERS},
                    "p95_of_rts_on_standing_frames_the_moving_average_has_no_value": (lambda v: {"value": _r3(ground.pooled_percentile(v, 95.0)), "frames": int(sum(len(x) for x in v))})(
                        [a[np.isfinite(a) & ~np.isfinite(b)] for a, b in zip(own["rts"], own["moving_average"])])}
    if other_settings and segs:
        sens = []
        for cfg in other_settings:
            v = {k: [] for k in names}; common = {k: [] for k in names}; by_t = {}
            for t, j in segs:
                if t not in by_t:
                    frames, boxes = tracks[t]; kp, cf = poses.get(t, (None, None)); by_t[t] = params.court_signals(frames, boxes, Hs, reg_ok, kp=kp, conf=cf, smoother="rts", rts=cfg)
                v["speed"].append(by_t[t]["speed_mps"][j]); v["accel_t"].append(np.abs(by_t[t]["accel_mps2"][j])); v["accel_abs"].append(by_t[t]["accel_abs_mps2"][j])
                for k in names:  # as checks 2 and 3 read it: only the frames this setting and the moving average both have
                    common[k].append(np.where(np.isfinite(S["moving_average"][t][k][j]), v[k][-1], np.nan))
            ma_common = {k: _r3(ground.pooled_percentile([np.where(np.isfinite(c), S["moving_average"][t][k][j], np.nan) for (t, j), c in zip(segs, common[k])], 95.0)) for k in names}
            row = {f"{names[k]}_p95": _r3(ground.pooled_percentile(v[k], 95.0)) for k in names} | {f"{names[k]}_p95_on_frames_both_have": _r3(ground.pooled_percentile(common[k], 95.0)) for k in names}
            row["meets_standing_checks"] = {"speed": bool(row["speed_mps_p95_on_frames_both_have"] <= ma_common["speed"]), "accel_vector": bool(row["accel_vector_mps2_p95_on_frames_both_have"] <= ma_common["accel_abs"])}
            sens.append({"name": cfg.get("name"), "model": cfg["model"], "q": cfg["q"], "sigma_px": cfg["sigma_px"]} | row)
        rng_ = lambda key: [min(x[key] for x in sens), max(x[key] for x in sens)]
        ma_own = {names[k]: st[names[k]]["p95_on_each_smoothers_own_frames"]["moving_average"]["value"] for k in names}
        st["other_rts_settings_of_the_simulation"] = {
            "note": "every distinct setting a tuning condition of the simulation chose, on the same standing segments (each on its own frames); shown for sensitivity, nothing is chosen from it",
            "settings": sens, "p95_lowest_and_highest_over_settings": {names[k]: rng_(f"{names[k]}_p95") for k in names}, "moving_average_p95_on_its_own_frames": ma_own,
            "settings_reading_lower_than_the_moving_average": {names[k]: sum(1 for x in sens if x[f"{names[k]}_p95"] < ma_own[names[k]]) for k in names}, "settings_read": len(sens),
            "settings_that_would_meet_the_standing_checks": {"speed": sum(1 for x in sens if x["meets_standing_checks"]["speed"]), "accel_vector": sum(1 for x in sens if x["meets_standing_checks"]["accel_vector"]),
                                                             "note": "checks 2 and 3 of the choice rule read with each setting on the frames it and the moving average both have; checks 4 and 5 were read with the wired-in setting only"},
            "accel_vector_mps2_p95_on_frames_both_have_lowest_and_highest": [min(x["accel_vector_mps2_p95_on_frames_both_have"] for x in sens), max(x["accel_vector_mps2_p95_on_frames_both_have"] for x in sens)]}
    return out | {"standing": st}


CHOICE_RULE = ("Written before the comparison was run (its author's statement: no commit separates the rule from the first run, so the repository cannot show it). 'rts' becomes the default only if ALL hold on the fitting clip, else 'moving_average' stays: "
               f"(1) at least {MIN_STANDING_SEGMENTS} standing segments; (2) on the standing frames both smoothers have, the pooled 95th percentile of speed is not higher with rts; "
               "(3) the same for the size of the acceleration vector; (4) the share of frames beyond the stated speed limit and beyond the stated acceleration limit is not higher with rts "
               "(each on its own frames, so the frames only rts covers count against it); (5) rts gives a speed on at least as many frames. Point estimates decide; the intervals are reported, not required to exclude zero.")


def _checks(c: dict) -> dict:
    """The five checks of CHOICE_RULE on one compare_smoothers result: {name: True, False or None (not readable)}."""
    st, imp, cov = c.get("standing"), c["impossible_values"], c["coverage"]
    readable = bool(st and st["enough_segments_to_read"])
    le = lambda d: None if not readable or d is None or d["rts_minus_moving_average"] is None else bool(d["rts_minus_moving_average"] <= 0)
    def not_higher(k):  # exact where the counts are there (frames_beyond of frames, compared as fractions), else the rounded shares
        a, b = imp["rts"][k], imp["moving_average"][k]
        if not a or not b or a.get("share") is None or b.get("share") is None:
            return None
        if all("frames_beyond" in d and d.get("frames") for d in (a, b)):
            return bool(a["frames_beyond"] * b["frames"] <= b["frames_beyond"] * a["frames"])
        return bool(a["share"] <= b["share"])
    lim = [not_higher(k) for k in ("speed_over_limit", "accel_abs_over_limit")]
    return {"enough_standing_segments": readable,
            "standing_speed_p95_not_higher_with_rts": le(st["speed_mps"]["p95_on_frames_both_have"]) if st else None,
            "standing_accel_vector_p95_not_higher_with_rts": le(st["accel_vector_mps2"]["p95_on_frames_both_have"]) if st else None,
            "share_beyond_limits_not_higher_with_rts": None if None in lim else bool(all(lim)),
            "speed_frames_not_fewer_with_rts": bool(cov["rts"]["speed"]["frames"] >= cov["moving_average"]["speed"]["frames"])}


def choose_smoother(comparison: dict) -> dict:
    """The default smoother by CHOICE_RULE from a compare_smoothers result of the FITTING clip: {"choice", "checks", "rule"}.
    A check that cannot be read (None) counts as not met: the smoother already in use stays."""
    checks = _checks(comparison)
    return {"choice": "rts" if all(v is True for v in checks.values()) else "moving_average", "checks": checks, "rule": CHOICE_RULE}


def confirm_smoother(choice: dict, test: dict) -> dict:
    """The same five checks on a second clip with everything frozen; nothing is chosen from it. Per check: "confirms"
    (same answer as on the fitting clip), "does not confirm", or "not readable" (too few standing segments, or no value)."""
    got = _checks(test); verdict = {}
    for k, v in choice["checks"].items():
        if k == "enough_standing_segments":
            continue
        verdict[k] = "not readable" if got[k] is None or v is None else "confirms" if got[k] == v else "does not confirm"
    return {"checks_on_this_clip": got, "verdict": verdict, "enough_standing_segments": got["enough_standing_segments"],
            "note": "confirmation only: the default was chosen on the fitting clip and is not changed by anything here"}


def sens_open(o: dict, w: dict) -> str:
    """The sensitivity sentence when at least one other simulation setting would meet both standing checks: the default then hangs on which setting was wired in."""
    return (f" CAUTION: of the {o['settings_read']} settings the simulation's tuning conditions chose, {w['accel_vector']} would meet the standing acceleration check and {w['speed']} the speed check "
            "(frames both have); the default may hang on which setting was wired in, and checks 4 and 5 were not read for the others.")


def choice_text(choice: dict, c: dict) -> str:
    """Why the default is what it is, in one paragraph built from the numbers of the fitting clip's comparison."""
    k = choice["checks"]; st, imp, cov = c.get("standing"), c["impossible_values"], c["coverage"]
    word = lambda v: "not readable" if v is None else "met" if v else "NOT met"
    parts = [f"standing segments {st['segments'] if st else 0} (at least {MIN_STANDING_SEGMENTS} asked): {word(k['enough_standing_segments'])}"]
    if st:
        sp, av = st["speed_mps"]["p95_on_frames_both_have"], st["accel_vector_mps2"]["p95_on_frames_both_have"]
        parts += [f"standing speed not higher with rts ({sp['rts']} against {sp['moving_average']} m/s): {word(k['standing_speed_p95_not_higher_with_rts'])}",
                  f"standing acceleration not higher with rts ({av['rts']} against {av['moving_average']} m/s^2): {word(k['standing_accel_vector_p95_not_higher_with_rts'])}"]
    sh = lambda m, key: (lambda x: "no value" if x is None else f"{100 * x:.2f}%")((imp[m][key] or {}).get("share"))
    parts += [f"share of frames beyond the limits not higher with rts (speed {sh('rts', 'speed_over_limit')} against {sh('moving_average', 'speed_over_limit')}, acceleration "
              f"{sh('rts', 'accel_abs_over_limit')} against {sh('moving_average', 'accel_abs_over_limit')}): {word(k['share_beyond_limits_not_higher_with_rts'])}",
              f"speed frames not fewer with rts ({cov['rts']['speed']['frames']} against {cov['moving_average']['speed']['frames']}): {word(k['speed_frames_not_fewer_with_rts'])}"]
    end = ("All five checks are met, so rts is the default." if choice["choice"] == "rts" else
           "Not all five are met, so the smoother already in use stays the default and rts is available on request (`smoother=\"rts\"`).")
    o = (st or {}).get("other_rts_settings_of_the_simulation")
    w = (o or {}).get("settings_that_would_meet_the_standing_checks")
    if not o:
        sens = ""
    elif w and w["accel_vector"] and w["speed"]:
        sens = sens_open(o, w)
    else:
        sens = (f" The acceleration reading does not hang on the one setting wired in: of the {o['settings_read']} settings the simulation's tuning conditions chose, "
                f"{o['settings_reading_lower_than_the_moving_average']['accel_vector_mps2']} read a lower standing acceleration than the moving average "
                f"({o['p95_lowest_and_highest_over_settings']['accel_vector_mps2'][0]} to {o['p95_lowest_and_highest_over_settings']['accel_vector_mps2'][1]} against "
                f"{o['moving_average_p95_on_its_own_frames']['accel_vector_mps2']} m/s^2, each on its own frames) and {o['settings_reading_lower_than_the_moving_average']['speed_mps']} a lower standing speed.")
        if w:
            sens += (f" Read as the rule reads it (frames both have), {w['accel_vector']} of {o['settings_read']} would meet the acceleration check and {w['speed']} the speed check"
                     + (", so no setting of the simulation would have made rts the default." if w["accel_vector"] == 0 or w["speed"] == 0 else "."))
    return "The rule (`param_error.CHOICE_RULE`) asks for all five checks: " + "; ".join(parts) + ". " + end + sens + \
           " These checks are truth-free: they cannot say which smoother is nearer the real motion."
