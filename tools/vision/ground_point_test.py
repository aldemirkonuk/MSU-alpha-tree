#!/usr/bin/env python3
"""Which ground point is steadier on a real clip: box bottom, ankle midpoint, or ankle with the corrected box fallback?
  PYTHONPATH=src python tools/vision/ground_point_test.py [--clip G30] [--out results/vision/ground_point_G30.json]

Decision record results/vision/decisions/01-ground-point-and-kinematics.md, on the whole-clip poses of the cache.
Measured: (1) how often the ankle point exists on registered player-frames (line 3 asks 70%); (2) how far the ankle
point and the box bottom land apart on the floor and what that depends on; (3) the noise of standing players for
the three points ON THE SAME FRAMES, raw and after the RTS smoother with the settings the simulation chose
(results/vision/kinematics_sim.json; nothing is tuned here), against line 2 (speed p95 0.5 m/s, acceleration p95
1.0 m/s^2). "Standing" is never chosen by the smoothed speed of the point under test: see RULES.
Not line 2 itself: that asks for free-throw segments from play-by-play. There is no position truth here, so every
number is a noise reading at computable tier, not a validated error.
Reads private caches of TRAINING clips only; writes aggregates only (no rows, no track ids, no paths).
"""
from __future__ import annotations

import argparse, json, re, time
from pathlib import Path

import numpy as np
from scipy import stats

from msu_alpha.vision import court, ground, kinematics as kin, params

REPO = Path(__file__).resolve().parents[2]
PRIVATE = Path.home() / "MSU-Alpha-3-private"
TRAIN_CLIPS = ("G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38")  # holdout G25-G29 and gold games are never read
CACHE_TAG = "rtdetr_r18_640"
GATES = {"speed_p95_mps": 0.5, "accel_p95_mps2": 1.0}  # line 2 of the record
COVERAGE_GATE = 0.70  # line 3
FLOOR_MARGIN_M = 1.5  # as params.court_positions
IMAGE_SIZE = (1280, 720)
NET_K = 30  # a frame is slow when the picking signal's net displacement over the centred 1 s window is below the rule's limit
FIRST, LATER = "set before any result", "added after the first run gave fewer than 30 segments per rule and after its results had been seen; meant to raise the segment count, but not blind, so weaker evidence than the rules set first"
PRIMARY_RULE = "hip_camera_compensated_0.25"  # the rule the reading rests on: set first, uses no ground point
HIP_NOTE = "uses none of the three ground points (hips, camera motion removed); the hips come from the same pose model as the ankles, so a pose glitch that moves both drops the frame, which can only favour the ankle points"
# name: (signal that picks the segments, net-speed limit m/s, shortest segment in frames, what the choice does to the comparison, when it was set, standing?)
RULES = {
    "hip_camera_compensated_0.25": ("hip", 0.25, 45, HIP_NOTE, FIRST, True),
    "hip_camera_compensated_0.15": ("hip", 0.15, 45, HIP_NOTE + "; stricter", FIRST, True),
    "other_point_box_0.25": ("box", 0.25, 45, "picked by the box point: fair to the ankle points, flatters the box point", FIRST, True),
    "other_point_ankle_fallback_0.25": ("ankle_fallback", 0.25, 45, "picked by the ankle point with fallback: fair to the box point, flatters the ankle points", FIRST, True),
    "hip_camera_compensated_0.25_1s": ("hip", 0.25, 30, HIP_NOTE + "; segments from 1.0 s", LATER, True),
    "hip_camera_compensated_0.50_1s_slow": ("hip", 0.50, 30, HIP_NOTE + "; slow, NOT standing: real motion up to 0.5 m/s is in every number, so read only the comparison between points, not line 2", LATER, False),
}


def load_clip(clip: str) -> dict:
    """Private pose rows (they carry the track boxes), camera affines and registration of one TRAINING clip."""
    if clip not in TRAIN_CLIPS:
        raise SystemExit(f"refusing clip {clip}: only training clips {TRAIN_CLIPS} may be read")
    cache = PRIVATE / "work" / "vision_cache"
    kp = np.load(cache / f"kp_{clip}_{CACHE_TAG}_v2_frozen_vitpose_base.npz", allow_pickle=True)
    det = np.load(cache / f"dets_{clip}_{CACHE_TAG}.npz", allow_pickle=True)
    reg = PRIVATE / "work" / "vision_m0" / f"reg{clip}c"
    Hs = np.load(reg / "H_per_frame.npy")
    rows = json.loads((reg / "register_rows.json").read_text())["rows"]
    registered = np.zeros(len(Hs), bool)
    for r in rows:
        if r[1] in ("flow", "search") and r[0] < len(Hs):
            registered[r[0]] = True
    registered &= np.isfinite(Hs).all((1, 2))
    cams = np.full((int(max(det["cam_frame"].max() + 1, len(Hs))), 6), np.nan); cams[det["cam_frame"]] = det["cam"]
    return {"frame": kp["frame"].astype(int), "track": kp["track"].astype(int), "kp": kp["kp"].astype(float), "conf": kp["conf"].astype(float),
            "box": kp["box"].astype(float), "Hs": Hs, "registered": registered, "cams": cams, "frames_in_clip": len(Hs)}


def sim_settings(path: Path) -> list[dict]:
    """The distinct smoother settings the simulation chose over its tuning conditions (fold x noise reading), per model."""
    sim = json.loads(path.read_text()); out = {}
    for i, fold in enumerate(sim["folds"], 1):
        for kind in ("upper", "lower"):
            for model in ("cv", "ca"):
                q, sigma = float(fold["settings"][kind][f"{model}_rts"]["q"]), float(fold["sigma_px_fitted_on_tuning_blocks"])
                cfg = out.setdefault((model, q, sigma), {"name": f"{model}_rts_q{q:g}_sigma{sigma:g}", "model": model, "q": q, "sigma_px": sigma, "chosen_in": []})
                cfg["chosen_in"].append(f"fold{i}_{kind}")  # two conditions that chose the same setting are one setting here
    return list(out.values())


def moving_average_speed(frames: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """Today's speed (params.court_signals): 15-frame average, +-5 frame difference."""
    v = np.stack([params._rate(params._smooth(xy[:, i], 15), frames, lag=5) for i in (0, 1)], 1)
    return np.hypot(v[:, 0], v[:, 1])


def build_tracks(d: dict, bounds: tuple, settings: list[dict]) -> list[dict]:
    """Per track: the three court points, selection signals, shared pieces and every noise series (in memory only)."""
    tracks = []
    order = np.lexsort((d["frame"], d["track"])); cut = np.flatnonzero(np.diff(d["track"][order])) + 1
    for idx in np.split(order, cut):
        fr, box, kp, conf = d["frame"][idx], d["box"][idx], d["kp"][idx], d["conf"][idx]
        g = ground.court_ground(fr, box, d["Hs"], d["registered"], kp, conf, bounds=bounds)
        reg = (fr < len(d["registered"])) & d["registered"][np.minimum(fr, len(d["registered"]) - 1)]
        Hf = np.full((len(fr), 3, 3), np.nan); Hf[reg] = d["Hs"][fr[reg]]
        t = {"frames": fr, "registered": reg, "g": g, "box_h": box[:, 3] - box[:, 1], "conf": conf, "kp": kp, "H": Hf}
        J = {v: ground.court_jacobian(Hf, g[v]["px"]) for v in ground.VARIANTS}
        t["J_box"] = J["box"]
        on = np.isfinite(g["box"]["xy"]).all(1)  # the selection signals live on frames where the player is on the floor
        hip = ground.hip_steps_m(fr, kp, conf, d["cams"], J["box"]); hip[~on] = np.nan
        t["sel"] = {"hip": ground.net_speed(hip, NET_K), "box": ground.net_speed(ground.court_steps(fr, g["box"]["xy"]), NET_K),
                    "ankle_fallback": ground.net_speed(ground.court_steps(fr, g["ankle_fallback"]["xy"]), NET_K)}
        t["pieces"] = ground.shared_pieces(fr, [g["box"]["xy"], g["ankle_fallback"]["xy"]])
        in_piece = np.zeros(len(fr), bool)
        for s in t["pieces"]:
            in_piece[s] = True
        t["in_piece"] = in_piece
        t["series"] = {}
        for v in ground.VARIANTS:
            xy = g[v]["xy"]; S = {}
            res = np.full((len(fr), 2), np.nan)
            for s in t["pieces"]:
                res[s] = ground.detrended(xy[s], 45)
            S["jitter_m"] = np.hypot(res[:, 0], res[:, 1])
            st = ground.court_steps(fr, xy); S["step_m"] = np.hypot(st[:, 0], st[:, 1])
            S["moving_average_speed_mps"] = moving_average_speed(fr, xy)
            t["series"][v] = S
        t["JJt"] = {v: J[v] @ np.swapaxes(J[v], 1, 2) for v in ground.VARIANTS}
        tracks.append(t)
    return tracks


def smooth_all(tracks: list[dict], settings: list[dict], need: list[np.ndarray]) -> None:
    """Run the smoother for every setting on the pieces that hold a standing frame of any rule."""
    done = {}
    for t, mask in zip(tracks, need):
        pieces = [s for s in t["pieces"] if mask[s].any()]
        for cfg in settings:
            key = (cfg["model"], cfg["q"], cfg["sigma_px"])
            for v in ground.VARIANTS:
                if key not in done.setdefault(id(t), {}).setdefault(v, {}):
                    done[id(t)][v][key] = ground.smooth_on_pieces(t["g"][v]["xy"], cfg["sigma_px"] ** 2 * t["JJt"][v], pieces, cfg["model"], cfg["q"])
                for k, x in done[id(t)][v][key].items():
                    t["series"][v][f"{cfg['name']}|{k}"] = x


def r3(x):
    if isinstance(x, (list, tuple, np.ndarray)):
        return [r3(v) for v in x]
    return None if not np.isfinite(x) else round(float(x), 3)


def coverage(tracks: list[dict], d: dict) -> dict:
    """Line 3: share of registered player-frames with an ankle point, at the fixed gate and two others for reading."""
    reg = np.concatenate([t["registered"] for t in tracks]); on = np.concatenate([np.isfinite(t["g"]["box"]["xy"]).all(1) for t in tracks])
    conf = np.concatenate([t["conf"] for t in tracks])[:, [params.L_AN, params.R_AN]].min(1)
    src = np.concatenate([t["g"]["ankle_fallback"]["src"] for t in tracks]); asrc = np.concatenate([t["g"]["ankle"]["src"] for t in tracks])
    per_track = np.array([np.mean(t["g"]["ankle"]["src"][t["registered"]] == params.GP_ANKLE) for t in tracks if t["registered"].sum() >= 30])
    out = {"registered_frames_of_clip": int(d["registered"].sum()), "frames_in_clip": int(d["frames_in_clip"]), "tracks": len(tracks),
           "track_frames": int(len(reg)), "registered_track_frames": int(reg.sum()), "registered_track_frames_on_floor": int((reg & on).sum()),
           "ankle_min_conf": params.ANKLE_MIN_CONF,
           "ankle_share_of_registered_track_frames": r3(np.mean(conf[reg] >= params.ANKLE_MIN_CONF)),
           "ankle_share_of_registered_track_frames_on_floor": r3(np.mean(asrc[reg & on] == params.GP_ANKLE)),
           "definitions": "first share: both ankles confident, over every registered track-frame (line 3 as written). Second: the ankle point exists and lands on the floor (within 1.5 m of the lines), over the registered track-frames whose box point does; line_3_met uses the lower of the two.",
           "both_ankles_confident_share_at_other_gates": {str(c): r3(np.mean(conf[reg] >= c)) for c in (0.3, 0.7)},
           "fallback_sources_on_floor": {"ankle": r3(np.mean(src[reg & on] == params.GP_ANKLE)), "box_with_ankle_offset": r3(np.mean(src[reg & on] == params.GP_BOX_OFFSET)),
                                         "box_alone": r3(np.mean(src[reg & on] == params.GP_BOX)), "point_lands_off_the_floor": r3(np.mean(src[reg & on] == ground.SRC_NONE))},
           "per_track_ankle_share_p10_p50_p90": r3(np.percentile(per_track, [10, 50, 90])), "tracks_with_30_registered_frames": int(len(per_track)),
           "line_3_gate": COVERAGE_GATE}
    rng = np.random.default_rng(0); n = np.array([[np.sum((t["g"]["ankle"]["src"] == params.GP_ANKLE) & np.isfinite(t["g"]["box"]["xy"]).all(1)), np.isfinite(t["g"]["box"]["xy"]).all(1).sum()] for t in tracks])
    boot = [(lambda p: n[p, 0].sum() / max(n[p, 1].sum(), 1))(rng.integers(0, len(n), len(n))) for _ in range(2000)]
    out["ankle_share_on_floor_ci95_over_tracks"] = r3(np.percentile(boot, [2.5, 97.5]))
    out["line_3_note"] = "this clip only; the record passes line 3 on the confirmation clip G31, which is not in the cache"
    out["line_3_met"] = bool(min(out["ankle_share_of_registered_track_frames"], out["ankle_share_of_registered_track_frames_on_floor"]) >= COVERAGE_GATE)
    return out


def offset(tracks: list[dict], d: dict) -> dict:
    """Ankle point against box bottom on the frames that have both: size, direction and what it depends on."""
    cen = np.array([ground.camera_centre(H, IMAGE_SIZE)[1] for H in d["Hs"][d["registered"]]])
    cam = np.nanmedian(cen, 0)
    rows = []
    for i, t in enumerate(tracks):
        a, b = t["g"]["ankle"], t["g"]["box"]
        m = np.isfinite(a["xy"]).all(1) & np.isfinite(b["xy"]).all(1)
        if not m.any():
            continue
        dv = a["xy"][m] - b["xy"][m]; dpx = b["px"][m] - a["px"][m]
        away = b["xy"][m] - cam[:2]; dist = np.hypot(away[:, 0], away[:, 1])
        run = np.full((len(t["frames"]), 2), np.nan); run[m] = dv
        med = np.array([np.nanmedian(run[max(0, j - 45):j + 46], 0) for j in np.flatnonzero(m)])  # the fallback's running offset, in metres
        rows.append(np.column_stack([np.full(m.sum(), i), np.hypot(dv[:, 0], dv[:, 1]), (dv * away).sum(1) / np.maximum(dist, 1e-9), dpx[:, 1], dpx[:, 0],
                                     t["box_h"][m], np.hypot(*t["J_box"][m][:, :, 1].T), dist, np.hypot(*(dv - med).T)]))
    R = np.vstack(rows); tid, apart, radial, dy, dx, h, mpp, dist, around = R.T
    def binned(x, by, n=5):
        edges = np.percentile(by, np.linspace(0, 100, n + 1)); k = np.clip(np.searchsorted(edges, by, "right") - 1, 0, n - 1)
        return [{"from": r3(edges[j]), "to": r3(edges[j + 1]), "frames": int((k == j).sum()), "median": r3(np.median(x[k == j]))} for j in range(n)]
    def spearman(x, y, boot=300):
        rng = np.random.default_rng(0); ids = np.unique(tid); where = {i: np.flatnonzero(tid == i) for i in ids}; vals = []
        for _ in range(boot):
            p = np.concatenate([where[i] for i in rng.choice(ids, len(ids))])
            vals.append(stats.spearmanr(x[p], y[p])[0])
        return {"rho": r3(stats.spearmanr(x, y)[0]), "ci95_over_tracks": r3(np.percentile(vals, [2.5, 97.5]))}
    return {"frames_with_both": int(len(R)), "tracks": int(len(np.unique(tid))),
            "apart_m": {"median": r3(np.median(apart)), "p25_p75": r3(np.percentile(apart, [25, 75])), "p10_p90": r3(np.percentile(apart, [10, 90])),
                        "median_ci95_over_tracks": r3(np.percentile([(lambda p: np.median(np.concatenate([apart[tid == i] for i in p])))(np.random.default_rng(s).choice(np.unique(tid), len(np.unique(tid)))) for s in range(300)], [2.5, 97.5]))},
            "earlier_check_said_median_m": 0.78,
            "away_from_camera_m": {"median": r3(np.median(radial)), "p25_p75": r3(np.percentile(radial, [25, 75])), "share_positive": r3(np.mean(radial > 0)),
                                   "note": "the part of (ankle point minus box point) that points away from the camera's rough floor position; positive = the ankle point lands farther from the camera"},
            "in_pixels": {"box_bottom_below_ankles_px_median": r3(np.median(dy)), "p25_p75": r3(np.percentile(dy, [25, 75])),
                          "as_share_of_box_height_median": r3(np.median(dy / h)), "as_share_of_box_height_p25_p75": r3(np.percentile(dy / h, [25, 75])),
                          "sideways_px_median_abs": r3(np.median(np.abs(dx)))},
            "floor_metres_per_pixel_down_at_the_feet": {"median": r3(np.median(mpp)), "p10_p90": r3(np.percentile(mpp, [10, 90]))},
            "depends_on": {
                "box_height_px": {"spearman": spearman(apart, h), "apart_m_median_by_fifths": binned(apart, h), "share_of_box_height_median_by_fifths": binned(dy / h, h)},
                "metres_per_pixel_down": {"spearman": spearman(apart, mpp), "apart_m_median_by_fifths": binned(apart, mpp), "share_of_box_height_median_by_fifths": binned(dy / h, mpp)},
                "rough_distance_from_camera_m": {"spearman": spearman(apart, dist), "apart_m_median_by_fifths": binned(apart, dist), "share_of_box_height_median_by_fifths": binned(dy / h, dist)}},
            "camera_position_used": {"how": "median over registered frames of the camera centre each homography implies (square pixels, principal point at the image centre)",
                                     "frames_with_a_solution": int(np.isfinite(cen).all(1).sum()), "height_m_p25_p50_p75": r3(np.nanpercentile(cen[:, 2], [25, 50, 75])),
                                     "floor_position_spread_m_p25_p75": [r3(np.nanpercentile(cen[:, 0], [25, 75])), r3(np.nanpercentile(cen[:, 1], [25, 75]))],
                                     "note": "rough: line-based homographies fix the focal length poorly, so read the distance as an ordering, not as metres"},
            "around_the_running_offset_m": {"median": r3(np.median(around)), "p95": r3(np.percentile(around, 95)),
                                            "note": "ankle-minus-box floor offset minus its +-45 frame running median on the same track: how far a box point corrected by the running offset would be from the ankle point"}}


def segments_of(tracks: list[dict], signal: str, limit: float, min_len: int) -> list[tuple[int, np.ndarray]]:
    """(track index, frame indices) of the standing segments of one rule, kept to frames inside the shared pieces."""
    out = []
    for i, t in enumerate(tracks):
        for s in ground.slow_runs(t["sel"][signal], limit, min_len):
            j = np.arange(s.start, s.stop); j = j[t["in_piece"][j]]
            if len(j) >= min_len:
                out.append((i, j))
    return out


def compare(tracks: list[dict], segs: list, key: str, same: bool, q: float = 95.0, boot: int = 1000) -> dict:
    """One noise series for the three points on the segments of a rule: pooled percentile, bootstrap interval over
    segments and the paired difference to the box point. same = only frames where the ankle point exists; in both
    modes a frame is used only where every compared point has a finite value of the series, so the frames are identical."""
    use = ground.VARIANTS if same else ("box", "ankle_fallback")
    G = {v: [] for v in use}
    for i, j in segs:
        x = {v: tracks[i]["series"][v][key][j].copy() for v in use}
        drop = ~np.all([np.isfinite(x[v]) for v in use], 0)  # a frame counts only where every compared point has the series
        if same:
            drop |= tracks[i]["g"]["ankle"]["src"][j] != params.GP_ANKLE
        for v in use:
            x[v][drop] = np.nan; G[v].append(x[v])
    out = {}
    for v, g in G.items():
        b = ground.bootstrap_segments(g, q, boot, 0, None if v == "box" else G["box"])
        out[v] = {"value": r3(b["value"]), "ci95": r3(b["ci95"]), "n_segments": b["n_segments"], "n_frames": b["n_frames"]}
        if v != "box":
            with np.errstate(all="ignore"):
                pair = np.array([[np.nanpercentile(x, q), np.nanpercentile(y, q)] for x, y in zip(g, G["box"]) if np.isfinite(x).any() and np.isfinite(y).any()])
            lower, higher = int((pair[:, 0] < pair[:, 1]).sum()), int((pair[:, 0] > pair[:, 1]).sum())
            out[v]["minus_box"] = {"difference": r3(b["difference"]), "ci95": r3(b["difference_ci95"]), "share_of_resamples_below_zero": r3(b["share_of_resamples_below_zero"]),
                                   "segments_lower": lower, "segments_higher": higher,
                                   "sign_test_p": r3(stats.binomtest(lower, lower + higher, 0.5).pvalue) if lower + higher else None}
    return out


def standing(tracks: list[dict], settings: list[dict], boot: int) -> dict:
    out = {}
    for name, (signal, limit, min_len, effect, when, is_standing) in RULES.items():
        segs = segments_of(tracks, signal, limit, min_len)
        L = np.array([len(j) for _, j in segs]); ank = np.array([np.mean(tracks[i]["g"]["ankle"]["src"][j] == params.GP_ANKLE) for i, j in segs])
        R = {"picked_by": signal, "net_speed_limit_mps": limit, "min_segment_frames": min_len, "effect_on_the_comparison": effect, "rule_set": when, "standing": is_standing, "segments": len(segs), "tracks": len({i for i, _ in segs}),
             "frames": int(L.sum()) if len(L) else 0, "segment_frames_p50_p95": r3(np.percentile(L, [50, 95])) if len(L) else None,
             "share_of_frames_with_ankle_point": r3(np.average(ank, weights=L)) if len(L) else None,
             "at_least_30_segments": bool(len(segs) >= 30)}
        if len(segs) >= 2:
            for label, same in (("same_frames_all_three", True), ("all_standing_frames_box_and_fallback", False)):
                B = {"raw": {"jitter_m_p50": compare(tracks, segs, "jitter_m", same, 50.0, boot), "jitter_m_p95": compare(tracks, segs, "jitter_m", same, 95.0, boot),
                             "frame_to_frame_step_m_p50": compare(tracks, segs, "step_m", same, 50.0, boot),
                             "moving_average_speed_p95_mps": compare(tracks, segs, "moving_average_speed_mps", same, 95.0, boot)}, "rts": {}}
                for cfg in settings:
                    sp = compare(tracks, segs, f"{cfg['name']}|speed_mps", same, 95.0, boot)
                    ac = compare(tracks, segs, f"{cfg['name']}|accel_mps2", same, 95.0, boot)
                    av = compare(tracks, segs, f"{cfg['name']}|accel_vec_mps2", same, 95.0, boot) if same else None
                    if not same:  # nearly the same frames (the ankle point is rarely missing where players stand): the two headline series are enough
                        B["rts"][cfg["name"]] = {"speed_p95_mps": sp, "accel_tangential_abs_p95_mps2": ac}
                        continue
                    B["rts"][cfg["name"]] = {"q": cfg["q"], "sigma_px": cfg["sigma_px"], "speed_p95_mps": sp, "accel_tangential_abs_p95_mps2": ac, "accel_vector_p95_mps2": av,
                                             "under_line_2_targets": {v: {"speed": bool(sp[v]["value"] <= GATES["speed_p95_mps"]), "accel_tangential": bool(ac[v]["value"] <= GATES["accel_p95_mps2"]),
                                                                "accel_vector": bool(av[v]["value"] <= GATES["accel_p95_mps2"])} for v in sp}}
                R[label] = B
        out[name] = R
    return out


def verdict(st: dict, settings: list[dict]) -> dict:
    """Count, over rules and simulation settings, how the ankle point compares with the box point on the same frames."""
    out = {}
    for metric in ("speed_p95_mps", "accel_tangential_abs_p95_mps2", "accel_vector_p95_mps2"):
        for v in ("ankle", "ankle_fallback"):
            rows = []
            for rule, R in st.items():
                if "same_frames_all_three" not in R:
                    continue
                vals, box_vals = [], []
                c = {"lower_ci_excludes_zero": 0, "higher_ci_excludes_zero": 0, "ci_includes_zero": 0, "under_target": 0, "box_under_target": 0, "sign_test_p_below_0.05": 0}; rel = []
                for cfg in settings:
                    m = R["same_frames_all_three"]["rts"][cfg["name"]][metric]; lo, hi = m[v]["minus_box"]["ci95"]
                    c["lower_ci_excludes_zero" if hi < 0 else "higher_ci_excludes_zero" if lo > 0 else "ci_includes_zero"] += 1
                    gate = GATES["speed_p95_mps"] if metric.startswith("speed") else GATES["accel_p95_mps2"]
                    c["under_target"] += m[v]["value"] <= gate; c["box_under_target"] += m["box"]["value"] <= gate
                    c["sign_test_p_below_0.05"] += (m[v]["minus_box"]["sign_test_p"] or 1.0) < 0.05
                    rel.append(m[v]["value"] / m["box"]["value"]); vals.append(m[v]["value"]); box_vals.append(m["box"]["value"])
                rows.append({"rule": rule, "standing": R["standing"], "segments": R["segments"], "settings": len(settings), **{k: int(x) for k, x in c.items()}, "value_min_max": r3([min(vals), max(vals)]), "box_value_min_max": r3([min(box_vals), max(box_vals)]),
                             "ratio_to_box_min_median_max": r3([min(rel), float(np.median(rel)), max(rel)])})
            out[f"{v}_against_box|{metric}"] = rows
    return out


def reading(st: dict, vc: dict) -> dict:
    """The plain answer, built from the numbers above: which point is steadier on standing players, or that the
    data cannot tell. "Steadier" is claimed only when, on the primary rule, the paired interval of ankle minus box
    excludes zero for the typical jitter and for the smoothed speed at every simulation setting."""
    R = st.get(PRIMARY_RULE, {})
    if "same_frames_all_three" not in R:
        return {"which_is_steadier": "the data cannot tell", "why": f"fewer than 2 segments under the primary rule {PRIMARY_RULE}"}
    raw = R["same_frames_all_three"]["raw"]; row = lambda metric, rule: next(r for r in vc[f"ankle_against_box|{metric}"] if r["rule"] == rule)
    sp, ac = row("speed_p95_mps", PRIMARY_RULE), row("accel_tangential_abs_p95_mps2", PRIMARY_RULE)
    j50, j95 = raw["jitter_m_p50"], raw["jitter_m_p95"]
    def side(m):  # -1 ankle lower, +1 ankle higher, 0 the interval includes zero
        lo, hi = m["ankle"]["minus_box"]["ci95"]
        return -1 if hi < 0 else 1 if lo > 0 else 0
    n = sp["settings"]
    if side(j50) == -1 and sp["lower_ci_excludes_zero"] == n:
        which = "ankle"
    elif side(j50) == 1 and sp["higher_ci_excludes_zero"] == n:
        which = "box"
    else:
        which = "the data cannot tell"
    lower = [R["same_frames_all_three"]["rts"][k]["speed_p95_mps"]["ankle"]["minus_box"]["segments_lower"] for k in R["same_frames_all_three"]["rts"]]
    others = {}
    for rule, S in st.items():
        if rule == PRIMARY_RULE or "same_frames_all_three" not in S:
            continue
        a, b = row("speed_p95_mps", rule), row("accel_tangential_abs_p95_mps2", rule)
        others[rule] = {"rule_set": S["rule_set"], "standing": S["standing"], "segments": S["segments"], "effect_on_the_comparison": S["effect_on_the_comparison"],
                        "speed_p95_ankle_over_box_min_median_max": a["ratio_to_box_min_median_max"],
                        "speed_settings_where_ankle_is_lower_higher_undecided": [a["lower_ci_excludes_zero"], a["higher_ci_excludes_zero"], a["ci_includes_zero"]],
                        "accel_settings_where_ankle_is_lower_higher_undecided": [b["lower_ci_excludes_zero"], b["higher_ci_excludes_zero"], b["ci_includes_zero"]]}
    return {"which_is_steadier": which, "primary_rule": PRIMARY_RULE, "segments": R["segments"], "tracks": R["tracks"], "settings": n,
            "typical_jitter_m_p50": {"box": j50["box"]["value"], "ankle": j50["ankle"]["value"], "ankle_minus_box_ci95": j50["ankle"]["minus_box"]["ci95"]},
            "tail_jitter_m_p95": {"box": j95["box"]["value"], "box_ci95": j95["box"]["ci95"], "ankle": j95["ankle"]["value"], "ankle_ci95": j95["ankle"]["ci95"], "ankle_minus_box_ci95": j95["ankle"]["minus_box"]["ci95"],
                                  "segments_where_ankle_is_lower": j95["ankle"]["minus_box"]["segments_lower"], "segments_where_ankle_is_higher": j95["ankle"]["minus_box"]["segments_higher"]},
            "rts_speed_p95_mps": {"ankle_min_max": sp["value_min_max"], "box_min_max": sp["box_value_min_max"], "settings_where_the_difference_excludes_zero": sp["lower_ci_excludes_zero"] + sp["higher_ci_excludes_zero"],
                                  "segments_where_ankle_is_lower_min_max_over_settings": [min(lower), max(lower)]},
            "rts_accel_tangential_p95_mps2": {"ankle_min_max": ac["value_min_max"], "box_min_max": ac["box_value_min_max"], "settings_where_the_difference_excludes_zero": ac["lower_ci_excludes_zero"] + ac["higher_ci_excludes_zero"]},
            "other_rules": others,
            "how_to_read": "which_is_steadier names a point only when, on the primary rule, the paired 95% interval of ankle minus box excludes zero for the median jitter and for the smoothed speed p95 at every setting. Pooled p95 figures are carried by a few segments, so a lower pooled value with an interval that includes zero is a tendency, not a finding. Rules picked by one of the points are circular in that point's favour; rules added later were not blind. Segments are resampled as independent although several share a track and a player can hold several track ids. No position truth: noise readings at computable tier, nothing validated; line 2 proper (30 free-throw segments per game) and the G31 confirmation are not done."}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--clip", default="G30"); ap.add_argument("--out", default=None); ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--sim", default=str(REPO / "results" / "vision" / "kinematics_sim.json"))
    a = ap.parse_args(); t0 = time.time()
    d = load_clip(a.clip); settings = sim_settings(Path(a.sim))
    c = court.court_block()
    bounds = (-c["sideline_x_m"] - FLOOR_MARGIN_M, c["sideline_x_m"] + FLOOR_MARGIN_M, c["end_line_y_m"] - FLOOR_MARGIN_M, c["far_end_line_y_m"] + FLOOR_MARGIN_M)
    tracks = build_tracks(d, bounds, settings)
    need = []
    for i, t in enumerate(tracks):
        m = np.zeros(len(t["frames"]), bool)
        for signal, limit, min_len, *_ in RULES.values():
            for s in ground.slow_runs(t["sel"][signal], limit, min_len):
                m[s] = True
        need.append(m)
    smooth_all(tracks, settings, need)
    st = standing(tracks, settings, a.boot); vc = verdict(st, settings)
    g31 = sorted(p.name for p in (PRIVATE / "work" / "vision_cache").glob("*G31*"))
    res = {"note": __doc__.split("\n\n")[1].replace("\n", " "), "clip": a.clip, "tier": params.TIER,
           "inputs": {"poses": f"kp_{a.clip}_{CACHE_TAG}_v2_frozen_vitpose_base (COCO-17, every frame of the tracker-v2 tracks)", "registration": "line-based per-frame homographies; registered = flow or search",
                      "camera_motion": "cached per-frame affine of the detection cache", "smoother_settings": "results/vision/kinematics_sim.json, all four tuning conditions, both models; the simulation chose no single one",
                      "sigma_px_note": "the simulation fitted sigma_px on box-bottom residuals; the same value is used for all three points here"},
           "gates": {"line_2": GATES, "line_3_ankle_coverage": COVERAGE_GATE},
           "standing_definition": {"net_speed_window_frames": NET_K, "hip_min_conf": ground.HIP_MIN_CONF,
                                   "text": "a frame is slow when the picking signal's net displacement over the centred 1 s window is below the rule's limit; a segment is a run of slow frames of the rule's shortest length or more inside one smoothing piece. Each rule says when it was set. Segments of one track are not independent, and one player can hold several track ids."},
           "coverage": coverage(tracks, d), "ankle_against_box_offset": offset(tracks, d), "standing": st, "verdict_counts": vc, "reading": reading(st, vc),
           "smoother_settings": settings,
           "confirmation_on_G31": "not run: no G31 file in the cache" if (a.clip == "G30" and not g31) else f"{len(g31)} G31 files in the cache; run this tool with --clip G31 (nothing is fitted here)",
           "not_done": ["line 2 proper (30 or more free-throw segments from play-by-play)", "line 4 (clicked foot contacts): no position truth is used anywhere here",
                        "any tuning: thresholds and smoother settings are fixed inputs"],
           "seconds": round(time.time() - t0)}
    out = Path(a.out) if a.out else REPO / "results" / "vision" / f"ground_point_{a.clip}.json"
    text = re.sub(r"\[\s+((?:-?[\d.eE+-]+|null)(?:,\s+(?:-?[\d.eE+-]+|null))*)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m.group(1)) + "]", json.dumps(res, indent=1))
    out.write_text(text + "\n")  # short lists of numbers on one line
    print(json.dumps({"coverage": res["coverage"], "seconds": res["seconds"], "out": out.name}, indent=1))


if __name__ == "__main__":
    main()
