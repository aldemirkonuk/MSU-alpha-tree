#!/usr/bin/env python3
"""Compute the parameter catalogue (msu_alpha.vision.params) for every track of one private clip run, with tiers, the three
counts (defined, measured, resolved) and, for a training game, the error cards (msu_alpha.vision.param_error).
  PYTHONPATH=src python tools/vision/params_run.py --tracks RUN/tracks_rows.json --H REG/H_per_frame.npy --H-rows REG/register_rows.json
      [--kp kp.pkl | kp.npz] [--teams teams.json [--teams-tracks RUN/tracks.json]] --out PRIVATE_DIR
      [--game G30 --error results/vision/param_error_G30.json] [--agg results/vision/params_catalogue_G30.json] [--md results/vision/params_catalogue.md]
--tracks: {"tracks": [[frame, id, [x1, y1, x2, y2], score], ...]} (tracks_rows.json of m0_track.py or a Colab tracks_*.json).
--kp: the pickle of bakeoff_pose.py, or the npz keypoint cache of a Colab run (frame, track, kp, conf, box; one row per
person pose). Track ids mean nothing across runs: an npz whose rows are not the boxes of --tracks is refused.
--teams: {id: group} or {id: {"team": group, "margin": m}}. Pass --teams-tracks (the tracks the labels were made on) unless
that is --tracks itself: labels whose ids do not name the same boxes in at least 90% of their frames are refused, and so
are labels with an id that --tracks does not have. Every label is used whatever its margin; the margins are only counted.
Per-track values go to PRIVATE_DIR (private). --agg, --error and --md get aggregates only. --game turns the error replay on and
must be a development training game. Nothing here is checked against truth: every parameter is tier "computable", and an error
card is a simulated precision, not a validation."""
import argparse, collections, json, os, pickle
import numpy as np
from msu_alpha.vision import param_error, params

ap = argparse.ArgumentParser(); ap.add_argument("--tracks", required=True); ap.add_argument("--H", required=True); ap.add_argument("--H-rows", required=True)
ap.add_argument("--kp", default=""); ap.add_argument("--out", required=True); ap.add_argument("--agg", default=""); ap.add_argument("--min-frames", type=int, default=60)
ap.add_argument("--clip", default=""); ap.add_argument("--teams", default=""); ap.add_argument("--teams-tracks", default=""); ap.add_argument("--md", default="")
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
poses = {}; pose_report = None
if a.kp.endswith(".npz"):
    z = np.load(a.kp)
    if "box" not in z.files:
        raise SystemExit("--kp: this npz has no 'box' array, so its rows cannot be checked against the boxes of --tracks; keypoints that may be of another run are not used.")
    poses, pose_report = param_error.poses_from_rows(tracks, z["frame"], z["track"], z["kp"], z["conf"], z["box"])
elif a.kp:
    pose = pickle.load(open(a.kp, "rb"))
    for tid in pose["kp"]:
        frames = tracks[tid][0]; kp = np.full((len(frames), 17, 2), np.nan); cf = np.zeros((len(frames), 17))
        for i, f in enumerate(frames):
            if f in pose["kp"][tid]:
                kp[i] = pose["kp"][tid][f]; cf[i] = pose["conf"][tid][f]
        poses[tid] = (kp, cf)
teams = None; teams_report = None
if a.teams:
    raw = json.load(open(a.teams)); teams = {int(k): (v["team"] if isinstance(v, dict) else v) for k, v in raw.items()}
    margins = [float(v.get("margin") or 0.0) for k, v in raw.items() if isinstance(v, dict) and v.get("team") in ("team_a", "team_b")]
    unknown = sorted(set(teams) - set(tracks))
    if unknown:
        raise SystemExit(f"--teams: {len(unknown)} of {len(teams)} labelled ids are not in --tracks; labels of another run are not used. Run without --teams.")
    if a.teams_tracks and os.path.abspath(a.teams_tracks) != os.path.abspath(a.tracks):
        ot = collections.defaultdict(list)
        for f, tid, b, s in json.load(open(a.teams_tracks))["tracks"]:
            ot[tid].append((f, b))
        other = {int(t): (np.array([f for f, _ in L]), np.array([b for _, b in L], float)) for t, L in ot.items()}
        teams_report = param_error.id_agreement(tracks, other, list(teams))
        if not (teams_report["share_of_frames_agreeing"] or 0) >= 0.9:
            raise SystemExit(f"--teams: the labelled ids name the same boxes in this run on {teams_report['share_of_frames_agreeing']} of their frames "
                             f"({teams_report['frames']} frames, {teams_report['ids']} ids); labels of another run are not used. Run without --teams.")
# every track's court position from its ground point (ankles where a pose exists), then who is where in each frame
at = collections.defaultdict(list); source = {}
for tid, (frames, boxes) in tracks.items():
    xy, source[tid] = params.court_positions(frames, boxes, Hs, reg_ok, *poses.get(tid, (None, None)))
    for f, p in zip(frames, xy):
        if f in reg_ok:
            at[int(f)].append((tid, p))
others = {f: (np.array([t for t, _ in L]), np.array([p for _, p in L])) for f, L in at.items()}
cat = params.catalogue(); kept = [t for t, (frames, _) in tracks.items() if len(frames) >= a.min_frames]
per_track = {}; avail = collections.Counter(); pooled = collections.defaultdict(list); apart = []
# A speed value reads positions of the 12 samples either side of it (0.5 s smoothing, half 7, then a difference over +-5).
# params.court_signals smooths over array indexes, so where that window crosses a hole in the track (a revived id) the
# value mixes positions that are not neighbours in time. The frames it touches are counted, never removed from the catalogue.
SPEED_HALF = 15 // 2 + 5; HOLE = 15; holes = collections.defaultdict(list); tracks_with_a_hole = 0
for tid in kept:
    frames, boxes = tracks[tid]; o = dict(others); o["_own"] = tid; kp, cf = poses.get(tid, (None, None))
    S = params.court_signals(frames, boxes, Hs, reg_ok, o, teams=teams, kp=kp, conf=cf)
    if kp is not None:
        S.update(params.pose_signals(frames, kp, cf))
        xa, sa = params.court_positions(frames, boxes, Hs, reg_ok, kp, cf); xb, _ = params.court_positions(frames, boxes, Hs, reg_ok)
        m = (sa == params.GP_ANKLE) & np.isfinite(xa).all(1) & np.isfinite(xb).all(1); apart.append(np.hypot(*(xa[m] - xb[m]).T))
    vals = params.summarise(S); per_track[tid] = {"frames": int(len(frames)), "params": vals}
    avail.update(k for k, v in vals.items() if v is not None)
    fin = np.isfinite(S["speed_mps"]); tracks_with_a_hole += bool((np.diff(frames) > 1).any())
    for k, v in (("speed", S["speed_mps"]), ("hole", param_error.gap_spanning(frames, SPEED_HALF)), ("long_hole", param_error.gap_spanning(frames, SPEED_HALF, HOLE)),
                 ("switch", param_error.near_change(np.diff(source[tid]) != 0, SPEED_HALF))):
        holes[k].append(v[fin])
    for k in ("speed_mps", "accel_abs_mps2", "nearest_player_m", "nearest_opponent_m", "nearest_teammate_m", "own_team_spread_m", "knee_l_deg", "crouch_ratio", "hands_up"):
        if k in S:
            pooled[k].append(S[k][np.isfinite(S[k])])  # one array per track: the intervals below redraw whole tracks
json.dump(per_track, open(os.path.join(a.out, "params_per_track.json"), "w"))
n_tracks = len(kept); apart = np.concatenate(apart) if apart else np.array([])
kept_tracks = {t: tracks[t] for t in kept}; gp_reg = param_error.ground_point_split(kept_tracks, poses, reg_ok)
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
    error["cards"] = param_error.error_cards(tracks, Hs, reg_ok, [s["res"] for s in segments], a.game, teams, a.draws, a.seed, a.min_frames, poses=poses)
    error["counts"] = params.counts(error["cards"])
    if a.error:
        json.dump(error, open(a.error, "w"), indent=1)
groups = collections.defaultdict(lambda: [0, 0.0, []])
hv = {k: np.concatenate(v) if v else np.array([]) for k, v in holes.items()}; over = hv["speed"] > 10.0 if len(hv["speed"]) else np.zeros(0, bool)
mean = lambda m: round(float(m.mean()), 4) if len(m) else None
no_hole = [v[~h] for v, h in zip(holes["speed"], holes["hole"])]
speed_and_holes = {
    "note": "Diagnostic of the speed tail, no truth involved. A hole is a run of frames in which a track has no box (the tracker lost the id and revived it). "
            f"A speed frame 'spans a hole' when the {SPEED_HALF} samples either side of it, which its smoothing and difference read, include one. "
            "Counts are associations on few tracks, not a proof of cause; holes fall where players are occluded, so the frames without one are not a fair sample of all play. "
            f"The two hole sizes (any, {HOLE} or more missing frames) are descriptive and were not fitted.",
    "window_half_samples": SPEED_HALF, "tracks": n_tracks, "tracks_with_a_hole": tracks_with_a_hole, "speed_frames": int(len(hv["speed"])),
    "share_of_speed_frames": {"spanning_a_hole": mean(hv["hole"]), f"spanning_a_hole_of_{HOLE}_or_more_frames": mean(hv["long_hole"]),
                              "near_a_change_of_ground_point_source": mean(hv["switch"])},
    "frames_over_10_mps": {"frames": int(over.sum()), "tracks": sum(1 for v in holes["speed"] if (v > 10.0).any()), "spanning_a_hole": int(hv["hole"][over].sum()),
                           f"spanning_a_hole_of_{HOLE}_or_more_frames": int(hv["long_hole"][over].sum()), "near_a_change_of_ground_point_source": int(hv["switch"][over].sum())},
    "speed_mps_of_frames_spanning_no_hole": param_error.cluster_quantiles(no_hole, (50, 95, 99, 100), seed=a.seed),
    "over_10_mps_among_frames_spanning_no_hole": param_error.share_outside(no_hole, None, 10.0, seed=a.seed)} if len(hv["speed"]) else None
for c in cat:
    groups[c["group"]][0] += 1; groups[c["group"]][1] += avail[c["name"]] / max(1, n_tracks); groups[c["group"]][2].append(avail[c["name"]] / max(1, n_tracks))
q = lambda k, ps: param_error.cluster_quantiles(pooled[k], ps, seed=a.seed)
# Stated physical limits (not fitted): nobody on a court runs faster than 10 m/s or changes velocity by more than 10 m/s^2
# over the 1 s the acceleration is smoothed on; two people's ground points closer than 0.3 m stand inside each other; an
# upright body has its hips between ankles and shoulders (crouch_ratio 0 to 1). Knee angles are 0 to 180 and hands_up 0, 1
# or 2 by construction, so they have no limit to break: only their percentiles can look wrong.
LIMITS = {"speed_mps": (None, 10.0), "accel_abs_mps2": (None, 10.0), "nearest_player_m": (0.3, None), "crouch_ratio": (0.0, 1.0)}
agg = {"note": "Parameter catalogue run. Every parameter is tier 'computable': no value here has been checked against labelled truth. 'measured' counts error cards, "
               "which are a simulated precision, not a validation. Aggregates only.",
       "clip": a.clip, "tracks": len(tracks), "track_frames": int(sum(len(f) for f, _ in tracks.values())), "tracks_with_min_frames": n_tracks, "min_frames": a.min_frames, "signals": len(params.SIGNALS),
       "registered_frames": {"registered": len(reg_ok), "frames": int(len(Hs))},
       "poses": pose_report | {"note": "keypoint rows checked against the track boxes of the same run"} if pose_report else ("pickle" if a.kp else None),
       "teams": ({"tracks_with_a_team": sum(1 for t in tracks if teams.get(t) in ("team_a", "team_b")), "same_run_check": teams_report or "every labelled id is an id of --tracks; that the labels were made on --tracks itself is stated by the caller, not checked",
                  "tracks_with_a_team_and_margin_under_0.3": sum(1 for m in margins if m < 0.3) if margins else None, "all_labels_used_whatever_the_margin": True,
                  "note": "unsupervised jersey-colour groups, not validated against labels"} if teams else
                 {"used": False, "note": "No team labels of this tracking run exist. Every team-aware parameter is without a value and its error card says unmeasurable."}),
       "counts": params.counts(error["cards"] if error else None),
       "counts_meaning": {"defined": "in the catalogue", "measured": "has an error card with a number (simulated precision; see the error-card file)",
                       "resolved": "error variance at most 25% of the variance between possessions or labelled windows and |r| under 0.95 with every kept parameter; no such units exist yet"},
       "error_cards": a.error if error else None,
       "tiers": dict(collections.Counter(c["tier"] for c in cat)),
       "parameters_by_group": {g: v[0] for g, v in groups.items()},
       "signals_by_number_of_summaries": {str(k): v for k, v in sorted(collections.Counter(len(params.stats_for(s)) for s, *_ in params.SIGNALS).items())},
       "mean_share_of_tracks_with_a_value_by_group": {g: round(v[1] / v[0], 3) for g, v in groups.items()},
       "share_of_tracks_with_a_value_by_group_lowest_and_highest_parameter": {g: [round(min(v[2]), 3), round(max(v[2]), 3)] for g, v in groups.items()},
       "parameters_with_a_value_on_half_the_tracks_or_more": sum(1 for c in cat if avail[c["name"]] >= n_tracks / 2),
       "ground_point_share_of_registered_frames": gp_reg | {"scope": f"registered frames of the tracks of {a.min_frames} frames or more"},
       "ground_point_share_of_all_track_frames": param_error.ground_point_split(tracks, poses) | {"scope": "every frame of every track, registered or not"},
       "ankle_against_box_bottom_m": {"median": round(float(np.median(apart)), 2), "p90": round(float(np.percentile(apart, 90)), 2), "frames": int(len(apart)),
                                      "note": "court distance between the ankle point and the box bottom of the same frame; which is nearer the true foot position is not measured"} if len(apart) else None,
       "plausibility_note": "Percentiles over frames pooled from all tracks; interval_95 redraws whole tracks (frames of one track are not independent). "
                            "outside_stated_limits = share of frames beyond a stated physical limit. A plausible distribution is not a correct one: nothing here is compared with truth. "
                            "The interval of p100 (a maximum) only shows how much it hangs on single tracks. Speed and acceleration are smoothed across holes in a track: see speed_and_holes_in_tracks.",
       "outside_stated_limits": {k: param_error.share_outside(pooled[k], lo, hi, seed=a.seed) for k, (lo, hi) in LIMITS.items()},
       "speed_and_holes_in_tracks": speed_and_holes,
       "plausibility": {"speed_mps": q("speed_mps", (50, 95, 99, 100)), "accel_abs_mps2": q("accel_abs_mps2", (50, 95, 99)), "nearest_player_m": q("nearest_player_m", (5, 50, 95)), "nearest_opponent_m": q("nearest_opponent_m", (5, 50, 95)), "nearest_teammate_m": q("nearest_teammate_m", (5, 50, 95)), "own_team_spread_m": q("own_team_spread_m", (5, 50, 95)),
                        "knee_l_deg": q("knee_l_deg", (1, 5, 50, 95)), "crouch_ratio": q("crouch_ratio", (1, 5, 50, 95, 99)), "hands_up": q("hands_up", (50, 95)),
                        "hands_up_share_of_frames": {str(n): round(float(np.mean(np.concatenate(pooled["hands_up"]) == n)), 3) for n in (0, 1, 2)} if pooled["hands_up"] else None},
       "parameters": [{"name": c["name"], "group": c["group"], "unit": c["unit"], "tier": c["tier"], "share_of_tracks_with_a_value": round(avail[c["name"]] / max(1, n_tracks), 3)} for c in cat]}
print(json.dumps({k: v for k, v in agg.items() if k != "parameters"}, indent=1))
if error:
    print(json.dumps({k: v for k, v in error.items() if k != "cards"}, indent=1))
if a.agg:
    json.dump(agg, open(a.agg, "w"), indent=1)
if a.md:
    open(a.md, "w").write(params.markdown(agg, error))
