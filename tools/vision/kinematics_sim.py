#!/usr/bin/env python3
"""Simulation for acceptance line 1 of results/vision/decisions/01-ground-point-and-kinematics.md: which filter
recovers speed and decelerations from a ground point as noisy as ours?
  PYTHONPATH=src python tools/vision/kinematics_sim.py [--clip G30] [--out results/vision/kinematics_sim.json]

Truth: NBA SportVU 2015-16 player paths (research-only, private), low-passed and resampled from 25 Hz to our 30 fps,
cut into windows as long as our real track pieces. Noise: the residuals of standing players on a training clip,
recomputed as results/vision/params_noise_floor_G30.json describes and replayed as blocks of frame-to-frame
increments, so their correlation in time is kept. What a standing player's residual is made of is not known (jitter
or real shuffling), so two readings bracket it: "upper" = everything left after a straight-line drift, "lower" =
what is left after a 1.5 s moving average. Each is run at 1x and 2x.
Methods: the moving averages of params.court_signals, Savitzky-Golay, and the RTS smoother of
msu_alpha.vision.kinematics with a constant-velocity and a constant-acceleration model. Settings are tuned on one
half (one SportVU game, half of the noise blocks) and scored on the other; then the halves swap.
Only aggregates are written. Nothing is frozen for game clips here.
"""
from __future__ import annotations

import argparse, collections, functools, json, time
from pathlib import Path

import numpy as np
from scipy import interpolate, signal

from msu_alpha.vision import kinematics as kin

REPO = Path(__file__).resolve().parents[2]
PRIVATE = Path.home() / "MSU-Alpha-3-private"
TRAIN_CLIPS = ("G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38")  # holdout G25-G29 and gold games are never read
SPORTVU_CACHE = PRIVATE / "work" / "identity_harness_2026-10-25" / "cache"  # written by tools/specgen/identity/sportvu_truth.py
SPORTVU_GAMES = ("0021500492", "0021500493", "0021500495")
SPORTVU_FPS, FPS = 25.0, kin.FPS
GATES_THR = 3.0  # a deceleration, by the record: 3 m/s^2 or more
SOFT_THR = 2.0  # a detection next to a true deceleration of at least this is "not a pure false alarm" (reported, not gated)
MA_EDGE = 15 // 2 + 5  # frames at each end of a piece where today's moving average gives no speed (its window leaves the piece)
GATES = {"speed_rmse_mps": 0.5, "peak_speed_mae_mps": 0.5, "precision": 0.7, "recall": 0.7, "onset_median_abs_s": 0.2}
THR_GRID = (1.5, 2.0, 2.5, 3.0, 3.5)  # detection threshold on the estimate; the true events are always at 3.0
PAIRS = (("ca_rts", "cv_rts"), ("ca_rts", "savgol"), ("cv_rts", "savgol"), ("ca_rts", "ca_rts_constant_R"), ("cv_rts", "cv_rts_constant_R"))
GRID = {"savgol": [{"window": w, "poly": p} for w in (15, 21, 31, 45) for p in (2, 3)],
        "cv_rts": [{"q": float(q)} for q in np.logspace(-3, 1.5, 10).round(4)],
        "ca_rts": [{"q": float(q)} for q in np.logspace(-2, 4, 13).round(3)]}
# Light smoothing, fixed and not tuned: the reference for what the event rule itself can find on noise-free paths.
LIGHT = {"moving_average": {"thr": GATES_THR}, "savgol": {"window": 9, "poly": 3, "thr": GATES_THR},
         "cv_rts": {"q": GRID["cv_rts"][-1]["q"], "thr": GATES_THR}, "ca_rts": {"q": GRID["ca_rts"][-1]["q"], "thr": GATES_THR}}


# ---------- the four methods: positions (T, 2) of one gap-free piece -> speed (T,), tangential acceleration (T,)

def moving_average_kinematics(xy: np.ndarray, fps: float = FPS, k_speed: int = 15, lag_speed: int = 5, k_acc: int = 31, lag_acc: int = 8):
    """What params.court_signals computes today on a gap-free piece: speed from a k_speed-frame average and a
    +-lag_speed difference, acceleration as the +-lag_acc difference of the speed from a k_acc-frame average.
    Samples whose window leaves the piece are nan (12 at each end for speed, 31 for acceleration)."""
    def smooth(x, k):
        out = np.full(x.shape, np.nan); h = k // 2
        if len(x) >= k:
            c = np.cumsum(np.vstack([np.zeros((1,) + x.shape[1:]), x]), 0)
            out[h:len(x) - h] = (c[k:] - c[:-k]) / k
        return out
    def rate(x, lag):
        out = np.full(x.shape, np.nan)
        if len(x) > 2 * lag:
            out[lag:-lag] = (x[2 * lag:] - x[:-2 * lag]) / (2 * lag / fps)
        return out
    v = rate(smooth(xy, k_speed), lag_speed)
    return np.hypot(v[:, 0], v[:, 1]), rate(np.hypot(*rate(smooth(xy, k_acc), lag_acc).T), lag_acc)


@functools.lru_cache(maxsize=None)
def _savgol_operators(window: int, poly: int, fps: float) -> tuple[np.ndarray, np.ndarray]:
    """(window, window) matrices: row i applied to a window of samples gives the first (second) time derivative at
    position i of the least-squares polynomial of degree poly through that window."""
    t = (np.arange(window) - window // 2) / fps; j = np.arange(poly + 1)
    fit = np.linalg.pinv(t[:, None] ** j)
    with np.errstate(divide="ignore", invalid="ignore"):
        d1 = np.where(j >= 1, j * t[:, None] ** np.maximum(j - 1, 0), 0.0); d2 = np.where(j >= 2, j * (j - 1) * t[:, None] ** np.maximum(j - 2, 0), 0.0)
    return d1 @ fit, d2 @ fit


def savgol_kinematics(xy: np.ndarray, fps: float = FPS, window: int = 21, poly: int = 3):
    """Savitzky-Golay: a local polynomial of degree poly over window frames gives velocity and acceleration at
    every sample; the first and last window // 2 samples are read off the polynomial of the first and last full
    window (scipy's mode "interp"). A piece shorter than the window uses the longest odd window that fits."""
    w = min(window, len(xy) - (1 - len(xy) % 2)); h = w // 2
    if w <= poly:
        return np.full(len(xy), np.nan), np.full(len(xy), np.nan)
    va = []
    for D in _savgol_operators(w, poly, fps):
        mid = np.lib.stride_tricks.sliding_window_view(xy, w, axis=0) @ D[h]
        va.append(np.vstack([D[:h] @ xy[:w], mid, D[h + 1:] @ xy[-w:]]))
    return np.hypot(va[0][:, 0], va[0][:, 1]), kin.tangential_accel(*va)


def rts_kinematics(zs: list[np.ndarray], Rs: list[np.ndarray], model: str, q: float, fps: float = FPS, chunk: int = 256):
    """RTS smoother on many gap-free pieces at once (padded with missing samples to a common length, sorted by
    length so the padding stays small). Returns one (speed, acceleration) pair per piece, in the order given."""
    out = [None] * len(zs)
    order = np.argsort([len(z) for z in zs], kind="stable")
    for c in range(0, len(order), chunk):
        idx = order[c:c + chunk]; T = len(zs[idx[-1]])
        z = np.full((len(idx), T, 2), np.nan); R = np.broadcast_to(np.eye(2), (len(idx), T, 2, 2)).copy()
        for j, i in enumerate(idx):
            z[j, :len(zs[i])] = zs[i]; R[j, :len(zs[i])] = Rs[i]
        m, _ = kin.rts_smooth(z, R, 1 / fps, model, q)
        for j, i in enumerate(idx):
            v = m[j, :len(zs[i]), 2:4]
            a = m[j, :len(zs[i]), 4:6] if model == "ca" else np.gradient(v, 1 / fps, axis=0)
            out[i] = (np.hypot(v[:, 0], v[:, 1]), kin.tangential_accel(v, a))
    return out


# ---------- noise: residuals of standing players on a training clip (private rows in, arrays stay in memory)

def still_segments(tracks: list, Hs: np.ndarray, reg_ok: set, min_frames: int = 75, k_still: int = 45, lag: int = 5, still_mps: float = 0.25, fps: float = FPS) -> dict:
    """The selection behind params_noise_floor_G30.json: per track, runs of consecutive registered frames of
    min_frames or more (box-bottom ground point through the frame's homography); "still" = median of the
    k_still-frame-smoothed speed under still_mps. tracks = rows [frame, track id, xyxy box, score].
    Returns segments (count), frames, lengths and still = [(xy (L, 2), cov (L, 2, 2) for 1 px of foot noise)]."""
    by = collections.defaultdict(list)
    for f, tid, b, _ in tracks:
        if f in reg_ok and f < len(Hs):
            by[tid].append((f, (b[0] + b[2]) / 2, b[3]))
    Hinv = np.linalg.inv(Hs)
    lengths, still = [], []
    for rows in by.values():
        rows.sort(); fr = np.array([r[0] for r in rows]); px = np.array([r[1:] for r in rows], float)
        for run in np.split(np.arange(len(fr)), np.flatnonzero(np.diff(fr) != 1) + 1):
            if len(run) < min_frames:
                continue
            lengths.append(len(run))
            p = np.einsum("tij,tj->ti", Hinv[fr[run]], np.column_stack([px[run], np.ones(len(run))])); xy = p[:, :2] / p[:, 2:3]
            sp = moving_average_kinematics(xy, fps, k_still, lag)[0]
            if np.isfinite(sp).any() and np.nanmedian(sp) < still_mps:
                still.append((xy, kin.ground_cov(Hinv[fr[run]], px[run])))
    return {"segments": len(lengths), "frames": int(sum(lengths)), "lengths": np.array(lengths), "still": still}


def residual(xy: np.ndarray, kind: str, k: int = 45) -> tuple[np.ndarray, slice]:
    """Residual of a standing segment and the slice of samples it covers. "upper": minus a straight-line drift
    (all the rest counts as noise). "lower": minus a k-frame centred average (only the fast part counts)."""
    if kind == "upper":
        t = np.arange(len(xy)) - (len(xy) - 1) / 2
        return xy - xy.mean(0) - np.outer(t, (t @ (xy - xy.mean(0))) / (t @ t)), slice(0, len(xy))
    if kind == "lower":
        h = k // 2; c = np.cumsum(np.vstack([np.zeros((1, 2)), xy]), 0)
        return xy[h:len(xy) - h] - (c[k:] - c[:-k]) / k, slice(h, len(xy) - h)
    raise ValueError(kind)


def noise_path(blocks: list[tuple[np.ndarray, np.ndarray]], n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """n samples of noise (n, 2) and their 1-px covariances (n, 2, 2) from blocks = [(residual, cov)]: whole blocks
    (or one contiguous part of a block when less is needed) are drawn at random and their frame-to-frame increments
    are chained, so the correlation inside a block is kept and no jump is made where two blocks meet. A constant
    offset is irrelevant to speed and acceleration. The axes get one random sign each per path."""
    if n < 2 or not blocks or min(len(b[0]) for b in blocks) < 2:
        raise ValueError("noise_path needs n >= 2 and blocks of at least 2 samples (a shorter block has no increment)")
    inc, cov, have = [], [], 1
    while have < n:
        r, c = blocks[rng.integers(len(blocks))]
        take = min(len(r), n - have + 1); a = rng.integers(len(r) - take + 1)
        inc.append(np.diff(r[a:a + take], axis=0)); cov.append(c[a + (1 if cov else 0):a + take]); have += take - 1
    s = rng.choice([-1.0, 1.0], 2)
    path = np.vstack([np.zeros((1, 2)), np.cumsum(np.vstack(inc), 0)]) * s
    return path, np.vstack(cov) * np.outer(s, s)


# ---------- truth: SportVU paths (private cache), low-passed, as splines sampled at our frame rate

def sportvu_runs(gid: str, min_s: float = 10.0, cache: Path | None = None) -> list[np.ndarray]:
    """Gap-free stretches of one player, (n, 2) metres at 25 Hz, from the private cache of sportvu_truth.build
    (pos (F, N, 2) with nan off court; gap[f] = a cut before frame f). Research-only data: read, never copied."""
    cache = Path(cache or SPORTVU_CACHE)
    if gid not in SPORTVU_GAMES or not cache.resolve().is_relative_to(PRIVATE.resolve()):
        raise SystemExit(f"refusing to read truth outside the private research set: {gid} in {cache}")
    z = np.load(cache / f"{gid}.npz")
    pos, piece = z["pos"].astype(float), np.cumsum(z["gap"])
    runs = []
    for i in range(pos.shape[1]):
        ok = np.isfinite(pos[:, i, 0])
        idx = np.flatnonzero(ok)
        for run in np.split(idx, np.flatnonzero((np.diff(idx) != 1) | (np.diff(piece[idx]) != 0)) + 1):
            if len(run) >= min_s * SPORTVU_FPS:
                runs.append(pos[run, i][:, ::-1])  # SportVU x runs along the floor, ours across it: swap to our axes
    return runs


def truth_window(run: np.ndarray, start_s: float, n: int, lowpass_hz: float, fps: float = FPS, src_fps: float = SPORTVU_FPS, pad_s: float = 2.0):
    """n samples at fps starting start_s into a run sampled at src_fps: zero-phase Butterworth low-pass (order 4,
    applied both ways), then a cubic spline whose derivatives are the true velocity and acceleration.
    Returns pos, vel, acc, each (n, 2). pad_s of path on both sides keeps filter ends out of the window."""
    a = int(round((start_s - pad_s) * src_fps)); b = int(np.ceil((start_s + n / fps + pad_s) * src_fps)) + 1
    if a < 0 or b > len(run):
        raise ValueError("window plus padding leaves the run")
    p = signal.sosfiltfilt(signal.butter(4, lowpass_hz, fs=src_fps, output="sos"), run[a:b], axis=0)
    sp = interpolate.CubicSpline(np.arange(a, b) / src_fps, p, axis=0)
    t = start_s + np.arange(n) / fps
    return sp(t), sp(t, 1), sp(t, 2)


def make_windows(runs: list[np.ndarray], lengths: np.ndarray, blocks: dict, n: int, rng: np.random.Generator, lowpass_hz: float,
                 max_speed: float = 10.5, max_acc: float = 15.0, pad_s: float = 2.0) -> tuple[list[dict], int]:
    """n simulated track pieces: a truth window (run drawn in proportion to its length, length drawn from the real
    piece lengths) plus one noise path per reading in blocks = {"upper": [...], "lower": [...]}.
    Windows with a truth speed above max_speed or acceleration above max_acc are source glitches and are dropped
    (their count is returned); runs that yield almost nothing else are refused rather than searched for ever."""
    w = np.array([len(r) for r in runs], float); out, dropped = [], 0
    while len(out) < n:
        run = runs[rng.choice(len(runs), p=w / w.sum())]; L = int(rng.choice(lengths))
        room = len(run) / SPORTVU_FPS - L / FPS - 2 * pad_s - 0.2
        if room <= 0:
            continue
        pos, vel, acc = truth_window(run, pad_s + 0.1 + rng.uniform(0, room), L, lowpass_hz, pad_s=pad_s)
        speed = np.hypot(vel[:, 0], vel[:, 1])
        if speed.max() > max_speed or np.abs(acc).max() > max_acc:
            dropped += 1
            if dropped > 20 * n + 100:
                raise RuntimeError("truth runs are almost all glitches: wrong units or wrong file?")
            continue
        at = kin.tangential_accel(vel, acc)
        out.append({"pos": pos, "speed": speed, "accel": at, "events": kin.decel_events(at, FPS, GATES_THR), "events_soft": kin.decel_events(at, FPS, SOFT_THR),
                    "noise": {k: noise_path(b, L, rng) for k, b in blocks.items()}})
    return out, dropped



# ---------- scoring

def match_events(truth: list, det: list, fps: float = FPS, tol_s: float = 0.5) -> list[tuple[int, int]]:
    """One-to-one pairs (truth index, detected index): two events may pair when they overlap or their onsets are
    within tol_s; the pairs with the closest onsets are taken first."""
    cand = sorted((abs(t[0] - d[0]), i, j) for i, t in enumerate(truth) for j, d in enumerate(det)
                  if abs(t[0] - d[0]) <= tol_s * fps or (t[0] < d[1] and d[0] < t[1]))
    pairs, used_t, used_d = [], set(), set()
    for _, i, j in cand:
        if i not in used_t and j not in used_d:
            pairs.append((i, j)); used_t.add(i); used_d.add(j)
    return pairs


def window_stats(windows: list[dict], est: list[tuple[np.ndarray, np.ndarray]], thr: float, hard: float = 4.5) -> dict:
    """Per-window sums from which every reported number (and its bootstrap) is formed. est[i] = (speed, accel)."""
    S = collections.defaultdict(list); onset, owner = [], []
    for i, (w, (sp, ac)) in enumerate(zip(windows, est)):
        ok = np.isfinite(sp); e = sp[ok] - w["speed"][ok]
        det = kin.decel_events(ac, FPS, thr); pairs = match_events(w["events"], det)
        S["frames"].append(len(sp)); S["n"].append(ok.sum()); S["se"].append((e**2).sum()); S["e"].append(e.sum())
        core = ok.copy(); core[:MA_EDGE] = False; core[len(sp) - MA_EDGE:] = False  # the frames the moving average also covers
        S["n_core"].append(core.sum()); S["se_core"].append(((sp[core] - w["speed"][core])**2).sum())
        S["n_acc"].append(np.isfinite(ac).sum())
        S["peak"].append(sp[ok].max() - w["speed"].max() if ok.any() else np.nan)
        S["truth"].append(len(w["events"])); S["det"].append(len(det)); S["hit"].append(len(pairs)); S["hit_soft"].append(len(match_events(w["events_soft"], det)))
        S["truth_hard"].append(sum(t[2] >= hard for t in w["events"])); S["hit_hard"].append(sum(w["events"][a][2] >= hard for a, _ in pairs))
        onset += [(det[b][0] - w["events"][a][0]) / FPS for a, b in pairs]; owner += [i] * len(pairs)
    out = {k: np.array(v, float) for k, v in S.items()}
    out["onset"], out["onset_owner"] = np.array(onset, float), np.array(owner, int)
    return out


def _wquantile(x: np.ndarray, w: np.ndarray, q: float) -> float:
    if not len(x) or w.sum() <= 0:
        return float("nan")
    o = np.argsort(x); c = np.cumsum(w[o])
    return float(x[o][min(np.searchsorted(c, q * c[-1]), len(x) - 1)])


def aggregate(S: dict, weight: np.ndarray | None = None) -> dict:
    """The acceptance numbers from window_stats; weight = how often each window counts (bootstrap), default once."""
    w = np.ones(len(S["n"])) if weight is None else weight
    tot = lambda k: float((S[k] * w).sum())
    pk = np.isfinite(S["peak"]); ow = w[S["onset_owner"]]
    div = lambda a, b: a / b if b else float("nan")
    return {"windows": int(w.sum()), "frames": int(tot("frames")), "speed_coverage": div(tot("n"), tot("frames")), "accel_coverage": div(tot("n_acc"), tot("frames")),
            "speed_rmse_mps": float(np.sqrt(div(tot("se"), tot("n")))), "speed_bias_mps": div(tot("e"), tot("n")),
            "speed_rmse_on_moving_average_frames_mps": float(np.sqrt(div(tot("se_core"), tot("n_core")))),
            "peak_speed_mae_mps": div(float((np.abs(S["peak"][pk]) * w[pk]).sum()), float(w[pk].sum())),
            "peak_speed_bias_mps": div(float((S["peak"][pk] * w[pk]).sum()), float(w[pk].sum())),
            "peak_speed_abs_p90_mps": _wquantile(np.abs(S["peak"][pk]), w[pk], 0.9),
            "decel_truth_n": int(tot("truth")), "decel_detected_n": int(tot("det")), "decel_matched_n": int(tot("hit")),
            "precision": div(tot("hit"), tot("det")), "recall": div(tot("hit"), tot("truth")), "precision_vs_true_decel_2mps2": div(tot("hit_soft"), tot("det")),
            "recall_hard_4p5": div(tot("hit_hard"), tot("truth_hard")), "decel_truth_hard_n": int(tot("truth_hard")),
            "onset_median_abs_s": _wquantile(np.abs(S["onset"]), ow, 0.5), "onset_abs_p90_s": _wquantile(np.abs(S["onset"]), ow, 0.9),
            "onset_bias_s": div(float((S["onset"] * ow).sum()), float(ow.sum()))}


def _num(v):
    """JSON-safe number: floats rounded to 3 places, nan and inf as null."""
    return (round(v, 3) if np.isfinite(v) else None) if isinstance(v, float) else v


def gate_ratio(m: dict) -> float:
    """Worst acceptance line as a ratio: at most 1.0 = all five thresholds of line 1 met; lower is better.
    Precision and recall count by their shortfall from 1 (0.7 required = 0.3 allowed)."""
    r = [m["speed_rmse_mps"] / GATES["speed_rmse_mps"], m["peak_speed_mae_mps"] / GATES["peak_speed_mae_mps"],
         (1 - m["precision"]) / (1 - GATES["precision"]), (1 - m["recall"]) / (1 - GATES["recall"]), m["onset_median_abs_s"] / GATES["onset_median_abs_s"]]
    return float(max(x if np.isfinite(x) else np.inf for x in r))


def estimate(method: str, cfg: dict, zs: list[np.ndarray], Rs: list[np.ndarray]) -> list:
    if method == "moving_average":
        return [moving_average_kinematics(z) for z in zs]
    if method == "savgol":
        return [savgol_kinematics(z, FPS, cfg["window"], cfg["poly"]) for z in zs]
    model = method[:2]
    return rts_kinematics(zs, [np.eye(2) * np.trace(R, axis1=1, axis2=2).mean() / 2 for R in Rs] if cfg.get("const_R") else Rs, model, cfg["q"])


def observe(windows: list[dict], kind: str, scale: float, sigma_px: float):
    """Noisy positions and the measurement covariances the filter is told (always the 1x belief: a filter does
    not know when its noise has doubled)."""
    return [w["pos"] + scale * w["noise"][kind][0] for w in windows], [sigma_px**2 * w["noise"][kind][1] for w in windows]


def tune(windows: list[dict], kind: str, sigma_px: float) -> dict:
    """Best setting per method on the tuning half at 1x: the grid point and detection threshold with the lowest
    gate_ratio. The moving average has no setting; its threshold alone is tuned for the fair comparison."""
    zs, Rs = observe(windows, kind, 1.0, sigma_px); best = {}
    for method, grid in {"moving_average": [{}], **GRID}.items():
        rows = []
        for cfg in grid:
            est = estimate(method, cfg, zs, Rs)
            for thr in THR_GRID:
                rows.append((gate_ratio(aggregate(window_stats(windows, est, thr))), {**cfg, "thr": thr}))
        score, cfg = min(rows, key=lambda r: r[0])
        key = next((k for k in ("q", "window") if k in cfg), None)
        edge = [k for k, ends in ((key, (grid[0].get(key), grid[-1].get(key))), ("thr", (THR_GRID[0], THR_GRID[-1]))) if k and cfg[k] in ends]
        best[method] = {**cfg, "tuning_gate_ratio": _num(score), "at_grid_end": edge}
    return best


def evaluate(windows: list[dict], kind: str, scale: float, sigma_px: float, settings: dict, rng: np.random.Generator | None = None, boot: int = 0) -> dict:
    """Every method with its frozen setting on one noise condition. With boot > 0: 95% bootstrap intervals over
    windows for the five gated numbers, how often each method beats the moving average as it is, the paired
    differences of PAIRS, and the ablation that tells the smoother one average noise level per piece instead of one
    per sample. The intervals resample windows only: they do not cover the small number of noise blocks."""
    zs, Rs = observe(windows, kind, scale, sigma_px)
    runs = {"moving_average_current": ("moving_average", {"thr": GATES_THR}), "moving_average_thr_tuned": ("moving_average", settings["moving_average"]),
            "savgol": ("savgol", settings["savgol"]), "cv_rts": ("cv_rts", settings["cv_rts"]), "ca_rts": ("ca_rts", settings["ca_rts"])}
    if boot:
        runs.update(cv_rts_constant_R=("cv_rts", {**settings["cv_rts"], "const_R": True}), ca_rts_constant_R=("ca_rts", {**settings["ca_rts"], "const_R": True}))
    stats = {name: window_stats(windows, estimate(m, cfg, zs, Rs), cfg["thr"]) for name, (m, cfg) in runs.items()}
    out = {}
    for name, S in stats.items():
        m = aggregate(S); m["gate_ratio"] = gate_ratio(m)
        m["meets_all_five"] = bool(m["gate_ratio"] <= 1.0)
        out[name] = {k: _num(v) for k, v in m.items()}
    if boot:
        W = rng.multinomial(len(windows), np.full(len(windows), 1 / len(windows)), size=boot).astype(float)
        keys = list(GATES) + ["gate_ratio"]
        B = {name: [(lambda m: dict(m, gate_ratio=gate_ratio(m)))(aggregate(S, w)) for w in W] for name, S in stats.items()}
        ci = lambda v: [_num(float(x)) for x in np.percentile(np.where(np.isnan(v), np.inf, v), [2.5, 97.5], method="nearest")]
        ratio = {name: np.array([b["gate_ratio"] for b in B[name]]) for name in stats}
        for name in stats:
            out[name]["ci95"] = {k: ci(np.array([b[k] for b in B[name]], float)) for k in keys}
            if name != "moving_average_current":
                with np.errstate(invalid="ignore"):
                    d = ratio[name] - ratio["moving_average_current"]
                out[name]["share_of_resamples_better_than_moving_average"] = round(float((d < -1e-9).mean()), 3)
        for a, b in PAIRS:  # paired on the same resampled windows
            with np.errstate(invalid="ignore"):
                d = ratio[a] - ratio[b]
            out[a][f"gate_ratio_minus_{b}"] = {"ci95": ci(np.round(d, 9) + 0.0), "share_of_resamples_lower": round(float((d < -1e-9).mean()), 3)}
    return out


def standing_preview(blocks: list[tuple[np.ndarray, np.ndarray]], sigma_px: float, settings: dict) -> dict:
    """What each frozen method reads on the standing residuals alone (true speed zero). A preview of acceptance
    line 2 on box-bottom points; not line 2 itself, which needs free-throw segments and the ankle point."""
    zs, Rs = [b[0] for b in blocks], [sigma_px**2 * b[1] for b in blocks]; out = {}
    for name, (m, cfg) in {"moving_average_current": ("moving_average", {}), "savgol": ("savgol", settings["savgol"]),
                           "cv_rts": ("cv_rts", settings["cv_rts"]), "ca_rts": ("ca_rts", settings["ca_rts"])}.items():
        est = estimate(m, cfg, zs, Rs)
        sp = np.concatenate([e[0] for e in est]); ac = np.abs(np.concatenate([e[1] for e in est]))
        out[name] = {"blocks": len(blocks), "frames": int(np.isfinite(sp).sum()), "speed_p95_mps": round(float(np.nanpercentile(sp, 95)), 2),
                     "accel_abs_p95_mps2": round(float(np.nanpercentile(ac, 95)), 2)}
    return out


def load_clip(clip: str) -> tuple[list, np.ndarray, set]:
    """Private track rows, per-frame homographies and the registered frames of one TRAINING clip."""
    if clip not in TRAIN_CLIPS:
        raise SystemExit(f"refusing clip {clip}: only training clips {TRAIN_CLIPS} may be read")
    base = PRIVATE / "work" / "vision_m0"
    tracks = json.loads((base / f"trk3_{clip}" / "tracks_rows.json").read_text())["tracks"]
    rows = json.loads((base / f"reg{clip}c" / "register_rows.json").read_text())["rows"]
    return tracks, np.load(base / f"reg{clip}c" / "H_per_frame.npy"), {r[0] for r in rows if r[1] in ("flow", "search")}


def summarise(results: dict) -> dict:
    """Mechanical reading of one fold: per 1x condition the method with the lowest gate_ratio among the four
    candidates, which candidates meet all five thresholds, and which beat the moving average as it is today."""
    cand = ("moving_average_current", "savgol", "cv_rts", "ca_rts"); out = {}
    for cond in ("upper_1x", "lower_1x"):
        r = results[cond]
        ratio = lambda m: np.inf if r[m]["gate_ratio"] is None else r[m]["gate_ratio"]
        out[cond] = {"lowest_gate_ratio": min(cand, key=ratio), "gate_ratio": {m: r[m]["gate_ratio"] for m in cand},
                     "meet_all_five": [m for m in cand if r[m]["meets_all_five"]],
                     "beat_moving_average_in_97p5pct_of_resamples": [m for m in cand[1:] if r[m].get("share_of_resamples_better_than_moving_average", 0) >= 0.975]}
    return out


def overall(folds: list[dict]) -> dict:
    """Mechanical reading across folds: who meets line 1 at 1x everywhere, who has the lowest gate_ratio in each
    of the fold x reading conditions, and what the constant-acceleration model gains over the others there."""
    cand = ("moving_average_current", "savgol", "cv_rts", "ca_rts"); conds = [(i, c) for i in range(len(folds)) for c in ("upper_1x", "lower_1x")]
    row = lambda i, c, m: folds[i]["results"][c][m]
    return {"conditions": [f"fold{i + 1}_{c}" for i, c in conds],
            "meets_all_five_in_every_condition": [m for m in cand if all(row(i, c, m)["meets_all_five"] for i, c in conds)],
            "lowest_gate_ratio": [folds[i]["summary"][c]["lowest_gate_ratio"] for i, c in conds],
            "gate_ratio": {m: [row(i, c, m)["gate_ratio"] for i, c in conds] for m in cand},
            "lines_met": {m: [[g for g in GATES if (row(i, c, m)[g] is not None and ((row(i, c, m)[g] >= GATES[g]) if g in ("precision", "recall") else (row(i, c, m)[g] <= GATES[g])))] for i, c in conds] for m in cand},
            "ca_rts_minus_cv_rts_gate_ratio_ci95": [row(i, c, "ca_rts")["gate_ratio_minus_cv_rts"]["ci95"] for i, c in conds],
            "ca_rts_minus_savgol_gate_ratio_ci95": [row(i, c, "ca_rts")["gate_ratio_minus_savgol"]["ci95"] for i, c in conds],
            "settings": {m: [{k: v for k, v in folds[i]["settings"][c[:5]][m].items() if k in ("q", "window", "poly", "thr")} for i, c in conds] for m in cand[1:]}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--clip", default="G30"); ap.add_argument("--out", default=str(REPO / "results" / "vision" / "kinematics_sim.json"))
    ap.add_argument("--n-tune", type=int, default=1000); ap.add_argument("--n-eval", type=int, default=2600)
    ap.add_argument("--lowpass-hz", type=float, default=2.0); ap.add_argument("--boot", type=int, default=300); ap.add_argument("--seed", type=int, default=20261225)
    a = ap.parse_args(); t0 = time.time(); rng = np.random.default_rng(a.seed)
    sel = still_segments(*load_clip(a.clip)); still = sel["still"]; kinds = ("upper", "lower")
    res = {k: [(lambda r, s: (r, cov[s]))(*residual(xy, k)) for xy, cov in still] for k in kinds}
    blocks = lambda idx: {k: [res[k][i] for i in idx] for k in kinds}
    order = rng.permutation(len(still)); halves = [sorted(int(i) for i in order[:len(still) // 2]), sorted(int(i) for i in order[len(still) // 2:])]
    rad = lambda B: [round(float(x), 3) for x in np.percentile(np.hypot(*np.vstack([b[0] for b in B]).T), [50, 95])]
    speed_still = np.concatenate([moving_average_kinematics(xy)[0] for xy, _ in still])
    noise = {"clip": a.clip, "registered_segments_2p5s_or_more": sel["segments"], "frames_in_them": sel["frames"], "still_segments": len(still),
             "still_frames": int(sum(len(s[0]) for s in still)), "segment_length_frames_p50_p95": [float(x) for x in np.percentile(sel["lengths"], [50, 95])],
             "lower_residual_radial_m_p50_p95": rad(res["lower"]), "upper_residual_radial_m_p50_p95": rad(res["upper"]),
             "still_speed_p95_mps_k15_lag5": round(float(np.nanpercentile(speed_still, 95)), 2),
             "noise_floor_file_says": {"segments": 113, "frames": 16059, "still_segments": 20, "scatter_m_p50_p95": [0.059, 0.238], "still_speed_p95": 1.03}}
    runs = {g: sportvu_runs(g) for g in SPORTVU_GAMES}
    folds = [{"tune_game": SPORTVU_GAMES[0], "eval_games": SPORTVU_GAMES[1:], "tune_blocks": halves[0], "eval_blocks": halves[1]},
             {"tune_game": SPORTVU_GAMES[2], "eval_games": SPORTVU_GAMES[:2], "tune_blocks": halves[1], "eval_blocks": halves[0]}]
    result = {"note": " ".join(__doc__.split("\n\n")[0].split()) + " Aggregates only. Simulation: no number here is measured on game video, and nothing is frozen for game clips.",
              "gates_line_1": GATES,
              "gate_reading": "This tool's reading of line 1 (the record does not spell it out): speed RMSE over all frames a method gives a value for (the moving average gives none in the first and last 12 frames of a piece, the others do: speed_rmse_on_moving_average_frames_mps is the like-for-like number, reported and not gated); peak speed = mean absolute error of the per-window maximum; a deceleration = tangential acceleration <= -3 m/s^2 for 0.1 s or more (runs closer than 0.2 s joined); a detection is right when it pairs one-to-one with a true event (overlap, or onsets within 0.5 s); onset = median absolute onset error of the pairs. gate_ratio = the worst of the five as a ratio to its threshold (precision and recall by their shortfall from 1); 1.0 or less = all five met.",
              "noise_readings": {"upper": "standing residual after removing a straight-line drift: every slow wobble counts as noise (this is what reproduces the 1.0 m/s standing speed)", "lower": "standing residual after removing a 1.5 s moving average: only the fast jitter counts (this is the 6 cm scatter)", "0x": "no noise, but the settings tuned for 1x noise: what smoothing that strong loses on its own. Not a limit of the event rule: see no_noise_light_settings in each fold, the same noise-free paths with light, untuned smoothing"},
              "noise_source": noise, "truth": {"source": "NBA SportVU 2015-16, 3 games, private research set", "lowpass_hz": a.lowpass_hz, "resampled_to_fps": FPS,
                                               "runs_of_10s_or_more": [len(runs[g]) for g in SPORTVU_GAMES]},
              "grids": {"threshold_mps2": THR_GRID, **GRID}, "folds": []}
    for k, f in enumerate(folds):
        tb, eb = blocks(f["tune_blocks"]), blocks(f["eval_blocks"])
        sigma_px = float(np.sqrt(sum((b[0]**2).sum() for b in tb["lower"]) / sum(np.trace(b[1], axis1=1, axis2=2).sum() for b in tb["lower"])))
        eval_runs = [r for g in f["eval_games"] for r in runs[g]]
        wt, drop_t = make_windows(runs[f["tune_game"]], sel["lengths"], tb, a.n_tune, rng, a.lowpass_hz)
        we, drop_e = make_windows(eval_runs, sel["lengths"], eb, a.n_eval, rng, a.lowpass_hz)
        settings = {kind: tune(wt, kind, sigma_px) for kind in kinds}
        fold = {"tune": {"games": 1, "windows": len(wt), "glitch_windows_dropped": drop_t, "noise_blocks": len(f["tune_blocks"])},
                "eval": {"games": 2, "windows": len(we), "glitch_windows_dropped": drop_e, "noise_blocks": len(f["eval_blocks"])},
                "sigma_px_fitted_on_tuning_blocks": round(sigma_px, 2), "settings": settings, "results": {}, "standing_preview": {}}
        for kind in kinds:
            other = kinds[1 - kinds.index(kind)]
            for scale in (1.0, 2.0, 0.0):
                fold["results"][f"{kind}_{scale:g}x"] = evaluate(we, kind, scale, sigma_px, settings[kind], rng, a.boot if scale == 1.0 else 0)
            fold["results"][f"{kind}_1x_with_settings_tuned_on_{other}"] = evaluate(we, kind, 1.0, sigma_px, settings[other])
            fold["standing_preview"][kind] = standing_preview(eb[kind], sigma_px, settings[kind])
        fold["no_noise_light_settings"] = {"settings": LIGHT, "results": evaluate(we, "lower", 0.0, sigma_px, LIGHT)}
        fold["summary"] = summarise(fold["results"])
        if k == 0:  # how far the frozen fold-1 settings depend on two choices of this simulation
            w1, _ = make_windows(eval_runs, sel["lengths"], eb, a.n_eval // 2, rng, 1.0)
            wl, _ = make_windows(eval_runs, np.array([300]), eb, a.n_eval // 4, rng, a.lowpass_hz)
            fold["sensitivity"] = {f"{kind}_1x": {"truth_lowpass_1hz": evaluate(w1, kind, 1.0, sigma_px, settings[kind]),
                                                  "pieces_of_10s": evaluate(wl, kind, 1.0, sigma_px, settings[kind])} for kind in kinds}
        result["folds"].append(fold)
        print(f"fold {k + 1} done at {time.time() - t0:.0f} s", flush=True)
    result["overall"] = overall(result["folds"]); result["seconds"] = round(time.time() - t0)
    Path(a.out).write_text(json.dumps(result, indent=1) + "\n")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
