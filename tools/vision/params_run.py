#!/usr/bin/env python3
"""Compute the parameter catalogue (msu_alpha.vision.params) for every track of one private clip run, with tiers, the three
counts (defined, measured, resolved) and, for a training game, the error cards (msu_alpha.vision.param_error).
  PYTHONPATH=src python tools/vision/params_run.py --tracks RUN/tracks_rows.json --H REG/H_per_frame.npy --H-rows REG/register_rows.json
      [--kp kp.pkl] [--teams teams.json] --out PRIVATE_DIR [--game G30 --error results/vision/param_error_G30.json]
      [--agg results/vision/params_catalogue_G30.json] [--md results/vision/params_catalogue.md]
Per-track values go to PRIVATE_DIR (private). --agg, --error and --md get aggregates only. --game turns the error replay on and
must be a development training game. Nothing here is checked against truth: every parameter is tier "computable", and an error
card is a simulated precision, not a validation."""
import argparse, collections, json, os, pickle
import numpy as np
from msu_alpha.vision import param_error, params

ap = argparse.ArgumentParser(); ap.add_argument("--tracks", required=True); ap.add_argument("--H", required=True); ap.add_argument("--H-rows", required=True)
ap.add_argument("--kp", default=""); ap.add_argument("--out", required=True); ap.add_argument("--agg", default=""); ap.add_argument("--min-frames", type=int, default=60)
ap.add_argument("--clip", default=""); ap.add_argument("--teams", default=""); ap.add_argument("--md", default="")
ap.add_argument("--game", default=""); ap.add_argument("--error", default=""); ap.add_argument("--draws", type=int, default=50); ap.add_argument("--seed", type=int, default=0)
a = ap.parse_args()
if a.game:
    param_error.require_training(a.game)  # before anything is created or read
os.makedirs(a.out, exist_ok=True)
rows = json.load(open(a.tracks))["tracks"]; Hs = np.load(a.H)
reg_ok = {r[0] for r in json.load(open(a.H_rows))["rows"] if r[1] in ("flow", "search")}
by_t = collections.defaultdict(list)
for f, tid, b, s in rows:
    by_t[tid].append((f, b))
tracks = {int(t): (np.array([f for f, _ in L]), np.array([b for _, b in L], float)) for t, L in ((t, sorted(L)) for t, L in by_t.items())}
pose = pickle.load(open(a.kp, "rb")) if a.kp else {"kp": {}, "conf": {}}
poses = {}
for tid in pose["kp"]:
    frames = tracks[tid][0]; kp = np.full((len(frames), 17, 2), np.nan); cf = np.zeros((len(frames), 17))
    for i, f in enumerate(frames):
        if f in pose["kp"][tid]:
            kp[i] = pose["kp"][tid][f]; cf[i] = pose["conf"][tid][f]
    poses[tid] = (kp, cf)
teams = {int(k): v for k, v in json.load(open(a.teams)).items()} if a.teams else None
# every track's court position from its ground point (ankles where a pose exists), then who is where in each frame
at = collections.defaultdict(list); source = {}
for tid, (frames, boxes) in tracks.items():
    xy, source[tid] = params.court_positions(frames, boxes, Hs, reg_ok, *poses.get(tid, (None, None)))
    for f, p in zip(frames, xy):
        if f in reg_ok:
            at[int(f)].append((tid, p))
others = {f: (np.array([t for t, _ in L]), np.array([p for _, p in L])) for f, L in at.items()}
cat = params.catalogue(); kept = [t for t, (frames, _) in tracks.items() if len(frames) >= a.min_frames]
per_track = {}; avail = collections.Counter(); pooled = collections.defaultdict(list); src = []; apart = []
for tid in kept:
    frames, boxes = tracks[tid]; o = dict(others); o["_own"] = tid; kp, cf = poses.get(tid, (None, None))
    S = params.court_signals(frames, boxes, Hs, reg_ok, o, teams=teams, kp=kp, conf=cf)
    if kp is not None:
        S.update(params.pose_signals(frames, kp, cf))
        xa, sa = params.court_positions(frames, boxes, Hs, reg_ok, kp, cf); xb, _ = params.court_positions(frames, boxes, Hs, reg_ok)
        m = (sa == params.GP_ANKLE) & np.isfinite(xa).all(1) & np.isfinite(xb).all(1); apart.append(np.hypot(*(xa[m] - xb[m]).T))
    vals = params.summarise(S); per_track[tid] = {"frames": int(len(frames)), "params": vals}
    avail.update(k for k, v in vals.items() if v is not None)
    src.append(source[tid][[f in reg_ok for f in frames]])
    for k in ("speed_mps", "accel_abs_mps2", "nearest_player_m", "nearest_opponent_m", "nearest_teammate_m", "own_team_spread_m", "knee_l_deg", "crouch_ratio", "hands_up"):
        if k in S:
            pooled[k].append(S[k][np.isfinite(S[k])])
json.dump(per_track, open(os.path.join(a.out, "params_per_track.json"), "w"))
n_tracks = len(kept); src = np.concatenate(src) if src else np.array([]); apart = np.concatenate(apart) if apart else np.array([])
error = None
if a.game:
    segments = param_error.still_segments(tracks, Hs, reg_ok, a.game, poses)
    error = {"note": "Error cards of the vision parameters: a SIMULATED PRECISION, not a validation. Ground-point jitter of people standing still on a training clip is "
                     "replayed in time blocks on every track's smoothed path and every parameter is recomputed; error = root mean square of replayed minus clean value. "
                     "No truth is involved. Bias is invisible here (wrong registration, identity or team), standing people are the easy frames and jitter slower than 1.5 s "
                     "is not replayed, so real errors are larger. No card raises a tier. Aggregates only.",
             "card_fields": "error and bias and error_p95 and typical and track_sd in the parameter's unit; n = tracks with a value; coverage = share of track-draws with a value; "
                            "typical, track_sd = median and spread of the clean value between tracks (context only, not the unit of the resolved test).",
             "game": a.game, "clip": a.clip, "file": a.error, "draws": a.draws, "seed": a.seed, "tracks": n_tracks, "min_frames": a.min_frames,
             "residual_pool": param_error.pool_summary(segments), "standing_speed_check": param_error.standing_check(segments, Hs, reg_ok, a.draws, a.seed)}
    error["standing_speed_check"]["note"] = "Same clip the jitter comes from, each stretch predicted from the others: a consistency check. Decision 04 test 2 needs G31; not run."
    error["cards"] = param_error.error_cards(tracks, Hs, reg_ok, [s["res"] for s in segments], a.game, teams, a.draws, a.seed, a.min_frames)
    error["counts"] = params.counts(error["cards"])
    if a.error:
        json.dump(error, open(a.error, "w"), indent=1)
groups = collections.defaultdict(lambda: [0, 0.0])
for c in cat:
    groups[c["group"]][0] += 1; groups[c["group"]][1] += avail[c["name"]] / max(1, n_tracks)
def q(k, ps):
    v = np.concatenate(pooled[k]) if pooled[k] else np.array([])
    return None if not len(v) else {f"p{p}": round(float(np.percentile(v, p)), 2) for p in ps} | {"frames": int(len(v))}
share = lambda code: round(float(np.mean(src == code)), 3) if len(src) else None
agg = {"note": "Parameter catalogue run. Every parameter is tier 'computable': no value here has been checked against labelled truth. 'measured' counts error cards, "
               "which are a simulated precision, not a validation. Aggregates only.",
       "clip": a.clip, "tracks_with_min_frames": n_tracks, "min_frames": a.min_frames, "signals": len(params.SIGNALS),
       "counts": params.counts(error["cards"] if error else None),
       "counts_meaning": {"defined": "in the catalogue", "measured": "has an error card with a number (simulated precision; see the error-card file)",
                       "resolved": "error variance at most 25% of the variance between possessions or labelled windows and |r| under 0.95 with every kept parameter; no such units exist yet"},
       "error_cards": a.error if error else None,
       "tiers": dict(collections.Counter(c["tier"] for c in cat)),
       "parameters_by_group": {g: v[0] for g, v in groups.items()},
       "signals_by_number_of_summaries": {str(k): v for k, v in sorted(collections.Counter(len(params.stats_for(s)) for s, *_ in params.SIGNALS).items())},
       "mean_share_of_tracks_with_a_value_by_group": {g: round(v[1] / v[0], 3) for g, v in groups.items()},
       "parameters_with_a_value_on_half_the_tracks_or_more": sum(1 for c in cat if avail[c["name"]] >= n_tracks / 2),
       "ground_point_share_of_registered_frames": {"ankle": share(params.GP_ANKLE), "box_with_ankle_offset": share(params.GP_BOX_OFFSET), "box": share(params.GP_BOX), "frames": int(len(src))},
       "ankle_against_box_bottom_m": {"median": round(float(np.median(apart)), 2), "p90": round(float(np.percentile(apart, 90)), 2), "frames": int(len(apart)),
                                      "note": "court distance between the ankle point and the box bottom of the same frame; which is nearer the true foot position is not measured"} if len(apart) else None,
       "plausibility": {"speed_mps": q("speed_mps", (50, 95, 99, 100)), "accel_abs_mps2": q("accel_abs_mps2", (50, 95, 99)), "nearest_player_m": q("nearest_player_m", (5, 50, 95)), "nearest_opponent_m": q("nearest_opponent_m", (5, 50, 95)), "nearest_teammate_m": q("nearest_teammate_m", (5, 50, 95)), "own_team_spread_m": q("own_team_spread_m", (5, 50, 95)),
                        "knee_l_deg": q("knee_l_deg", (5, 50, 95)), "crouch_ratio": q("crouch_ratio", (5, 50, 95)), "hands_up": q("hands_up", (50, 95))},
       "parameters": [{"name": c["name"], "group": c["group"], "unit": c["unit"], "tier": c["tier"], "share_of_tracks_with_a_value": round(avail[c["name"]] / max(1, n_tracks), 3)} for c in cat]}
print(json.dumps({k: v for k, v in agg.items() if k != "parameters"}, indent=1))
if error:
    print(json.dumps({k: v for k, v in error.items() if k != "cards"}, indent=1))
if a.agg:
    json.dump(agg, open(a.agg, "w"), indent=1)
if a.md:
    open(a.md, "w").write(params.markdown(agg, error))
