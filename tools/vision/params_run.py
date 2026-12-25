#!/usr/bin/env python3
"""Compute the parameter catalogue (msu_alpha.vision.params) for every track of one private clip run.
  PYTHONPATH=src python tools/vision/params_run.py --tracks RUN/tracks_rows.json --H REG/H_per_frame.npy --H-rows REG/register_rows.json [--kp kp.pkl] --out PRIVATE_DIR [--agg results/vision/x.json]
Per-track values go to PRIVATE_DIR (private). --agg gets aggregates only: how many parameters exist, how often each group can be computed, and plausibility checks.
Nothing here is validated against truth; a computed value is not a measured one."""
import argparse, collections, json, os, pickle
import numpy as np
from msu_alpha.vision import court, params

ap = argparse.ArgumentParser(); ap.add_argument("--tracks", required=True); ap.add_argument("--H", required=True); ap.add_argument("--H-rows", required=True)
ap.add_argument("--kp", default=""); ap.add_argument("--out", required=True); ap.add_argument("--agg", default=""); ap.add_argument("--min-frames", type=int, default=60)
ap.add_argument("--clip", default=""); ap.add_argument("--teams", default="")
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
rows = json.load(open(a.tracks))["tracks"]; Hs = np.load(a.H)
reg_ok = {r[0] for r in json.load(open(a.H_rows))["rows"] if r[1] in ("flow", "search")}
by_t = collections.defaultdict(list); by_f = collections.defaultdict(list)
for f, tid, b, s in rows:
    by_t[tid].append((f, b)); by_f[f].append((tid, b))
others = {}
for f, L in by_f.items():
    if f in reg_ok:
        ids = np.array([t for t, _ in L]); feet = np.array([[(b[0] + b[2]) / 2, b[3]] for _, b in L])
        others[f] = (ids, court.apply_h(np.linalg.inv(Hs[f]), feet))
pose = pickle.load(open(a.kp, "rb")) if a.kp else None
teams = {int(k): v for k, v in json.load(open(a.teams)).items()} if a.teams else None
cat = params.catalogue(); grp = {c["name"]: c["group"] for c in cat}
per_track = {}; avail = collections.Counter(); n_tracks = 0; pooled = collections.defaultdict(list)
for tid, L in by_t.items():
    if len(L) < a.min_frames:
        continue
    n_tracks += 1; L.sort(); frames = np.array([f for f, _ in L]); boxes = np.array([b for _, b in L], float)
    o = dict(others); o["_own"] = tid
    S = params.court_signals(frames, boxes, Hs, reg_ok, o, teams=teams)
    if pose is not None and tid in pose["kp"]:
        kp = np.full((len(frames), 17, 2), np.nan); cf = np.zeros((len(frames), 17))
        for i, f in enumerate(frames):
            if f in pose["kp"][tid]:
                kp[i] = pose["kp"][tid][f]; cf[i] = pose["conf"][tid][f]
        S.update(params.pose_signals(frames, kp, cf))
    vals = params.summarise(S); per_track[int(tid)] = {"frames": int(len(frames)), "params": vals}
    for k, v in vals.items():
        if v is not None:
            avail[k] += 1
    for k in ("speed_mps", "accel_abs_mps2", "nearest_player_m", "nearest_opponent_m", "nearest_teammate_m", "own_team_spread_m", "knee_l_deg", "crouch_ratio", "hands_up"):
        if k in S:
            pooled[k].append(S[k][np.isfinite(S[k])])
json.dump(per_track, open(os.path.join(a.out, "params_per_track.json"), "w"))
groups = collections.defaultdict(lambda: [0, 0.0])
for c in cat:
    groups[c["group"]][0] += 1; groups[c["group"]][1] += avail[c["name"]] / max(1, n_tracks)
def q(k, ps):
    v = np.concatenate(pooled[k]) if pooled[k] else np.array([])
    return None if not len(v) else {f"p{p}": round(float(np.percentile(v, p)), 2) for p in ps} | {"frames": int(len(v))}
agg = {"note": "Parameter catalogue run. Computable is not validated: no value here has been checked against labelled truth. Aggregates only.",
       "clip": a.clip, "tracks_with_min_frames": n_tracks, "min_frames": a.min_frames,
       "signals": len(params.SIGNALS), "stats_per_signal": len(params.STATS), "parameters_defined": len(cat),
       "parameters_by_group": {g: v[0] for g, v in groups.items()},
       "mean_share_of_tracks_with_a_value_by_group": {g: round(v[1] / v[0], 3) for g, v in groups.items()},
       "parameters_with_a_value_on_half_the_tracks_or_more": sum(1 for c in cat if avail[c["name"]] >= n_tracks / 2),
       "plausibility": {"speed_mps": q("speed_mps", (50, 95, 99, 100)), "accel_abs_mps2": q("accel_abs_mps2", (50, 95, 99)), "nearest_player_m": q("nearest_player_m", (5, 50, 95)), "nearest_opponent_m": q("nearest_opponent_m", (5, 50, 95)), "nearest_teammate_m": q("nearest_teammate_m", (5, 50, 95)), "own_team_spread_m": q("own_team_spread_m", (5, 50, 95)),
                        "knee_l_deg": q("knee_l_deg", (5, 50, 95)), "crouch_ratio": q("crouch_ratio", (5, 50, 95)), "hands_up": q("hands_up", (50, 95))}}
print(json.dumps(agg, indent=1))
if a.agg:
    json.dump(agg, open(a.agg, "w"), indent=1)
