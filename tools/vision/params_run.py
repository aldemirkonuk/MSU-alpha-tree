#!/usr/bin/env python3
"""Compute the parameter catalogue (msu_alpha.vision.params) for every track of one private clip run, with tiers, the three
counts (defined, measured, resolved) and, for a training game, the error cards (msu_alpha.vision.param_error).
  PYTHONPATH=src python tools/vision/params_run.py --tracks RUN/tracks_rows.json --H REG/H_per_frame.npy --H-rows REG/register_rows.json
      [--kp kp.pkl | kp.npz] [--teams teams.json [--teams-tracks RUN/tracks.json]] --out PRIVATE_DIR
      [--game G30 --error results/vision/param_error_G30.json] [--agg results/vision/params_catalogue_G30.json] [--md results/vision/params_catalogue.md]
      [--cam dets.npz] [--confirm results/vision/params_catalogue_G31.json] [--kinematics results/vision/kinematics_in_params.json]
  confirmation on a second training clip, every setting frozen (decision 04, test 2):
      --game G31 --fit-game G30 --fit-tracks ... --fit-H ... --fit-H-rows ... [--fit-kp ...] --agg results/vision/params_catalogue_G31.json
--tracks: {"tracks": [[frame, id, [x1, y1, x2, y2], score], ...]} (tracks_rows.json of m0_track.py or a Colab tracks_*.json).
--kp: the pickle of bakeoff_pose.py, or the npz keypoint cache of a Colab run (frame, track, kp, conf, box; one row per
person pose). Track ids mean nothing across runs: an npz whose rows are not the boxes of --tracks is refused.
--teams: {id: group} or {id: {"team": group, "margin": m}}. Pass --teams-tracks (the tracks the labels were made on) unless
that is --tracks itself: labels whose ids do not name the same boxes in at least 90% of their frames are refused, and so
are labels with an id that --tracks does not have. Every label is used whatever its margin; the margins are only counted.
Per-track values go to PRIVATE_DIR (private). --agg, --error and --md get aggregates only. --game turns the error replay on and
must be a development training game. Nothing here is checked against truth: every parameter is tier "computable", and an error
card is a simulated precision, not a validation.
Three guards against measurement artefacts, each shown on training clip G30 (block "guards" of the aggregate):
- every smoothing and difference stays inside one run of consecutive frames of a track (no value across a hole);
- a frame whose registration status is "search" (the registration was found anew) starts a new run: positions before
  and after it are not on one floor map. --cam (a detection cache with the camera-motion affine per frame) only adds
  the measurement of how far the registration steps there; the break itself needs --H-rows alone;
- a pose that two tracks of one frame share (one skeleton for two overlapping boxes) is dropped for both.
The registered frames are passed on as a params.Registered, which carries the breaks, so the error replay and the standing
checks of msu_alpha.vision.param_error use the same runs as the catalogue.
--fit-*: the standing jitter is measured on the fitting clip and replayed on the standing people of --game; nothing is
chosen on --game, no error card is written for it (--error is refused) and both games must be training games.
--kinematics FILE (needs --game, --kp as an npz and --cam): the two smoothers of params.court_signals ("moving_average" and
"rts") compared on this clip without truth (param_error.compare_smoothers: standing people picked from the hips, values
beyond the stated limits, coverage). On the fitting clip the file is written with the comparison and the default that the
written rule gives (param_error.choose_smoother); the default in code is params.DEFAULT_SMOOTHER and the file says whether
the two agree. With --fit-* the comparison of this clip is added to the same file as a confirmation: nothing is chosen
from it. The catalogue itself is always computed with params.DEFAULT_SMOOTHER.
--bridged-H FILE --bridged-rows FILE [--bridged-tracks FILE] (opt-in): H_bridged.npy and bridged_rows.json of ptz_to_h.py --bridge, the
same clip with camera gaps of a few frames filled. --bridged-tracks is the track file with the boxes on every frame (--tracks-out
of ptz_to_h.py --split-tracks); without it --tracks is read, which has no box on a filled frame when it holds accepted frames
only. Everything above stays measured only. Added: the block "speed_with_fills" of --agg (speed, acceleration and turn rate on
the same tracks, measured only and with fills side by side, values that read a filled camera apart) and the private
params_with_fills.json. The bridge was adopted for speeds, so no position, distance or court share is read with fills.
--md FILE: writes the per-track part of the catalogue page. A page that already holds the context sections of
tools/vision/params_by_possession.py (everything from the marker context.BEGIN on) keeps them as they are, and the total line
under the title is written anew by that tool; a page without the marker gets the per-track part alone, as before."""
import argparse, collections, json, os, pickle, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from msu_alpha.vision import context, param_error, params

ap = argparse.ArgumentParser(); ap.add_argument("--tracks", required=True); ap.add_argument("--H", required=True); ap.add_argument("--H-rows", required=True)
ap.add_argument("--kp", default=""); ap.add_argument("--out", required=True); ap.add_argument("--agg", default=""); ap.add_argument("--min-frames", type=int, default=60)
ap.add_argument("--clip", default=""); ap.add_argument("--teams", default=""); ap.add_argument("--teams-tracks", default=""); ap.add_argument("--md", default="")
ap.add_argument("--game", default=""); ap.add_argument("--error", default=""); ap.add_argument("--draws", type=int, default=50); ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--cam", default=""); ap.add_argument("--confirm", default=""); ap.add_argument("--kinematics", default="")
ap.add_argument("--fit-game", default=""); ap.add_argument("--fit-tracks", default=""); ap.add_argument("--fit-H", default=""); ap.add_argument("--fit-H-rows", default=""); ap.add_argument("--fit-kp", default="")
for k in ("bridged-H", "bridged-rows", "bridged-tracks"):
    ap.add_argument("--" + k, default="")
a = ap.parse_args()
if bool(a.bridged_H) != bool(a.bridged_rows) or (a.bridged_tracks and not a.bridged_H):
    raise SystemExit("--bridged-H and --bridged-rows go together, and --bridged-tracks with them")
if a.game:
    param_error.require_training(a.game)  # before anything is created or read
if a.fit_game or a.fit_tracks:
    param_error.require_training(a.fit_game); param_error.require_training(a.game)
    if a.fit_game == a.game or a.error or not (a.fit_tracks and a.fit_H and a.fit_H_rows):
        raise SystemExit("--fit-*: a confirmation needs --fit-game, --fit-tracks, --fit-H and --fit-H-rows of ANOTHER training game than --game, and writes no error cards (no --error).")
if a.kinematics and not (a.game and a.cam and a.kp.endswith(".npz")):
    raise SystemExit("--kinematics: the comparison of the smoothers needs --game (a training game), --cam (camera motion, for the standing rule) and --kp as an npz (hips).")
if a.kinematics and a.fit_tracks and not os.path.exists(a.kinematics):
    raise SystemExit("--kinematics with --fit-*: a confirmation is added to the file the fitting clip wrote; that file does not exist.")
os.makedirs(a.out, exist_ok=True)


def by_track(rows):
    """{id: (frames, boxes)} of the rows of a track file, in order of frame."""
    by_t = collections.defaultdict(list)
    for f, tid, b, s in rows:
        by_t[tid].append((f, b))
    return {int(t): (np.array([f for f, _ in L]), np.array([b for _, b in L], float)) for t, L in ((t, sorted(L)) for t, L in by_t.items())}


def load_clip(tracks_path, H_path, rows_path, kp_path, flag="--kp"):
    """One private clip run: tracks {id: (frames, boxes)}, Hs, the registered frames, the frames at which the registration
    was found anew ("search"), the poses laid on the tracks (same run only) with every shared pose dropped, and two reports."""
    rows = json.load(open(tracks_path))["tracks"]; Hs = np.load(H_path); reg_rows = params.measured_rows(json.load(open(rows_path)))
    breaks = {r[0] for r in reg_rows if r[1] == "search"}; reg_ok = params.Registered((r[0] for r in reg_rows if r[1] in ("flow", "search")), breaks)
    tracks = by_track(rows); poses = {}; pose_report = None
    if kp_path.endswith(".npz"):
        z = np.load(kp_path)
        if "box" not in z.files:
            raise SystemExit(f"{flag}: this npz has no 'box' array, so its rows cannot be checked against the boxes of --tracks; keypoints that may be of another run are not used.")
        poses, pose_report = param_error.poses_from_rows(tracks, z["frame"], z["track"], z["kp"], z["conf"], z["box"])
    elif kp_path:
        pose = pickle.load(open(kp_path, "rb"))
        for tid in pose["kp"]:
            frames = tracks[tid][0]; kp = np.full((len(frames), 17, 2), np.nan); cf = np.zeros((len(frames), 17))
            for i, f in enumerate(frames):
                if f in pose["kp"][tid]:
                    kp[i] = pose["kp"][tid][f]; cf[i] = pose["conf"][tid][f]
            poses[tid] = (kp, cf)
    shared = params.shared_poses(tracks, poses); n_shared = int(sum(m.sum() for m in shared.values())); n_pose = int(sum(np.isfinite(k[:, params.BODY, 0]).any(1).sum() for k, _ in poses.values()))
    shared_report = {"max_joint_distance_in_box_heights": params.SHARED_POSE_MAX, "track_frames_with_a_shared_pose": n_shared, "track_frames_with_a_pose": n_pose,
                     "share": round(n_shared / n_pose, 4) if n_pose else None, "tracks_with_a_shared_pose": sum(1 for m in shared.values() if m.any()),
                     "track_frames_at_other_limits": {str(d): int(sum(m.sum() for m in params.shared_poses(tracks, poses, d).values())) for d in (0.03, 0.1)} if n_shared else None}
    return tracks, Hs, reg_ok, breaks, params.without_shared_poses(poses, shared), poses, shared, pose_report, shared_report


tracks, Hs, reg_ok, breaks, poses, poses_as_read, shared, pose_report, shared_report = load_clip(a.tracks, a.H, a.H_rows, a.kp)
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
def world(pz):
    """Unsmoothed court positions and ground-point sources of every track, and others[f] = (ids, positions) per registered frame."""
    at = collections.defaultdict(list); xy = {}; src = {}
    for tid, (frames, boxes) in tracks.items():
        xy[tid], src[tid] = params.court_positions(frames, boxes, Hs, reg_ok, *pz.get(tid, (None, None)))
        for f, q in zip(frames, xy[tid]):
            if f in reg_ok:
                at[int(f)].append((tid, q))
    return xy, src, {f: (np.array([t for t, _ in L]), np.array([q for _, q in L])) for f, L in at.items()}


raw, source, others = world(poses)
raw_as_read, _, others_as_read = world(poses_as_read) if shared_report["track_frames_with_a_shared_pose"] else (raw, source, others)
row_of = {t: {int(f): i for i, f in enumerate(fr)} for t, (fr, _) in tracks.items()}
cat = params.catalogue(); kept = [t for t, (frames, _) in tracks.items() if len(frames) >= a.min_frames]
per_track = {}; avail = collections.Counter(); pooled = collections.defaultdict(list); apart = []
# speed_and_holes_in_tracks describes the speed read the OLD way (smoothed over array indexes, as before the per-run rule):
# a value read 12 samples either side of it (0.5 s smoothing, half 7, then a difference over +-5), so where that window
# crossed a hole in the track (a revived id) it mixed positions that are not neighbours in time. The catalogue no longer
# has those values; the block stays to count what the rule removes.
SPEED_HALF = 15 // 2 + 5; HOLE = 15; holes = collections.defaultdict(list); tracks_with_a_hole = 0; n_runs = 0
# the catalogue's speed (0.5 s average, difference over +-5 frames) with the average taken over array indexes (runs=None, as
# before the per-run rule) or inside each run of consecutive frames (runs=frames); neither knows the registration breaks, and
# both take the plain mean of whatever samples a window has (gaps="mean"), as was done before params._smooth read a line there
speed_of = lambda xy, frames, runs: np.hypot(*(params._rate(params._smooth(xy[:, j], params.MA_SPEED[0], runs, gaps="mean"), frames, lag=params.MA_SPEED[1]) for j in (0, 1)))
speed_by = collections.defaultdict(list); close = []; close_as_read = [0, 0, set()]; n_near = 0; turn_by = collections.defaultdict(list); gap_by = collections.defaultdict(list); dropped = collections.defaultdict(lambda: [0, 0])


def beside_gaps(xy, frames):
    """Speed and acceleration of the moving average beside missing positions: per kind the values, which of them read a
    window that lacks a sample, and the size of the change from the plain mean of what such a window has (used before)."""
    out = {}
    for kind, (k, lag) in (("speed", params.MA_SPEED), ("acceleration", params.MA_ACCEL)):
        def read(gaps):
            v = [params._rate(params._smooth(xy[:, j], k, frames, breaks, gaps), frames, lag=lag, breaks=breaks) for j in (0, 1)]
            return np.stack(v if kind == "speed" else [params._rate(w, frames, lag=lag, breaks=breaks) for w in v], 1)
        line, mean, full = read("line"), read("mean"), np.isfinite(read("drop")).all(1); fin = np.isfinite(line).all(1); near = fin & ~full
        out[kind] = (int(fin.sum()), np.abs(np.hypot(*line[near].T) - np.hypot(*mean[near].T)))
    return out


def turn_with_invented_heading(xy, frames):
    """The turn rate as it was read before: a sample without velocity was given heading 0 and the difference read it."""
    vx, vy = (params._rate(params._smooth(xy[:, j], 15, frames, breaks, "mean"), frames, lag=5, breaks=breaks) for j in (0, 1))
    tr = np.degrees(params._rate(np.unwrap(np.where(np.isfinite(vx), np.arctan2(vy, vx), 0.0)), frames, lag=5, breaks=breaks)); tr[~(np.hypot(vx, vy) > 1.5)] = np.nan
    return tr[np.isfinite(tr)]


for tid in kept:
    frames, boxes = tracks[tid]; o = dict(others); o["_own"] = tid; kp, cf = poses.get(tid, (None, None))
    S = params.court_signals(frames, boxes, Hs, reg_ok, o, teams=teams, kp=kp, conf=cf, breaks=breaks)
    if kp is not None:
        S.update(params.pose_signals(frames, kp, cf))
        xb, _ = params.court_positions(frames, boxes, Hs, reg_ok)
        m = (source[tid] == params.GP_ANKLE) & np.isfinite(raw[tid]).all(1) & np.isfinite(xb).all(1); apart.append(np.hypot(*(raw[tid][m] - xb[m]).T))
    # how many values the plain mean would have given, and how many of those are left out now (the pose rates: every one beside a missing sample).
    # For the closing speeds the plain mean is that of the distance to whoever is nearest; left out are those whose one followed player has too few positions
    for kind, k, br, pairs in (("closing_speeds", 9, breaks, (("nearest_player_m", "closing_speed_nearest_mps"), ("nearest_opponent_m", "closing_speed_nearest_opponent_mps"))),
                               ("pose_rates", 5, None, params.POSE_RATES)):
        for src, dst in pairs:
            if src in S:
                could = np.isfinite(params._rate(params._smooth(S[src], k, frames, br, "mean"), frames, breaks=br))
                dropped[kind][0] += int(could.sum()); dropped[kind][1] += int((could & ~np.isfinite(S[dst])).sum())
    vals = params.summarise(S); per_track[tid] = {"frames": int(len(frames)), "params": vals}
    avail.update(k for k, v in vals.items() if v is not None)
    tracks_with_a_hole += bool((np.diff(frames) > 1).any()); n_runs += len(params._runs(frames, breaks))
    old = speed_of(raw[tid], frames, None); fin = np.isfinite(old); per_run = speed_of(raw[tid], frames, frames)
    speed_by["as_before"].append(old[fin]); speed_by["per_run"].append(per_run[np.isfinite(per_run)]); speed_by["catalogue"].append(S["speed_mps"][np.isfinite(S["speed_mps"])])
    turn_by["heading_invented"].append(turn_with_invented_heading(raw[tid], frames)); turn_by["catalogue"].append(S["turn_rate_dps"][np.isfinite(S["turn_rate_dps"])])
    for k, v in beside_gaps(raw[tid], frames).items():
        gap_by[k].append(v)
    for k, v in (("speed", old), ("hole", param_error.gap_spanning(frames, SPEED_HALF)), ("long_hole", param_error.gap_spanning(frames, SPEED_HALF, HOLE)),
                 ("switch", param_error.near_change(np.diff(source[tid]) != 0, SPEED_HALF))):
        holes[k].append(v[fin])
    # frames in which the closest other player is nearer than a body allows, and what the two boxes and ground points are like
    near_id, near_d = params.nearest_other(frames, S["x_m"], S["y_m"], o); n_near += int(np.isfinite(near_d).sum())
    for i in np.flatnonzero(near_d < 0.3):
        u = int(near_id[i]); j = row_of[u][int(frames[i])]
        close.append((tid, u, float(params.box_iou(boxes[i], tracks[u][1][j])[0]), int(source[tid][i]), int(source[u][j]),
                      bool(shared.get(tid, np.zeros(len(frames), bool))[i] or shared.get(u, np.zeros(len(tracks[u][0]), bool))[j]), len(tracks[u][0]) < a.min_frames))
    if raw_as_read is not raw:
        oa = dict(others_as_read); oa["_own"] = tid
        da = params.nearest_other(frames, *(params._smooth(raw_as_read[tid][:, j], 15, frames, breaks) for j in (0, 1)), oa)[1]
        close_as_read[0] += int((da < 0.3).sum()); close_as_read[1] += int(np.isfinite(da).sum()); close_as_read[2] |= {tid} if (da < 0.3).any() else set()
    for k in ("speed_mps", "accel_abs_mps2", "nearest_player_m", "nearest_opponent_m", "nearest_teammate_m", "own_team_spread_m", "knee_l_deg", "crouch_ratio", "hands_up"):
        if k in S:
            pooled[k].append(S[k][np.isfinite(S[k])])  # one array per track: the intervals below redraw whole tracks
json.dump(per_track, open(os.path.join(a.out, "params_per_track.json"), "w"))
n_tracks = len(kept); apart = np.concatenate(apart) if apart else np.array([])
kept_tracks = {t: tracks[t] for t in kept}; gp_reg = param_error.ground_point_split(kept_tracks, poses, reg_ok)
error = None; confirmation = None
test_run = json.load(open(a.confirm)) if a.confirm and os.path.exists(a.confirm) else None  # the aggregate of the run on the test clip, for the texts only
confirm = (test_run or {}).get("standing_speed_confirmation")
if a.fit_tracks:
    # decision 04, test 2: the jitter of the fitting clip's standing people, replayed on the standing people of this clip
    f_tracks, f_Hs, f_reg, _, f_poses, *_ = load_clip(a.fit_tracks, a.fit_H, a.fit_H_rows, a.fit_kp, "--fit-kp")
    fit_segments = param_error.still_segments(f_tracks, f_Hs, f_reg, a.fit_game, f_poses); segments = param_error.still_segments(tracks, Hs, reg_ok, a.game, poses)
    confirmation = {"note": f"Decision 04, test 2. Ground-point jitter of people standing still on {a.fit_game} is replayed on the trend paths of the people standing still on "
                            f"{a.game}; the predicted and the observed 95th percentile of their speed are compared. Every setting was fixed before {a.game} was read; nothing is "
                            f"chosen on it. No truth is involved: 'met' says the replay reproduces the standing noise of a second clip, not that any speed is right.",
                    "fit_game": a.fit_game, "game": a.game, "seed": a.seed,
                    "residual_pool_of_the_fit_game": param_error.pool_summary(fit_segments), "residual_pool_of_this_game": param_error.pool_summary(segments),
                    "standing_segments_spanning_a_registration_break": sum(1 for sg in segments if breaks & set(sg["frames"][1:].tolist())),
                    "changed_after_the_test_clip_was_first_read": "Two faults found in review on synthetic known answers, not on this clip, were fixed after its first run: the turn rate no "
                                                                  "longer reads an invented heading (turn-rate values and their share of tracks changed on both clips), and set operations on "
                                                                  "the registered frames keep the breaks (no number changed). No limit, window or rule was changed; the speed, acceleration and "
                                                                  "distance blocks and this confirmation block were reproduced unchanged. A third fault was fixed later, again found and settled without this clip: "
                                                                  "a smoothing window that lacks samples is read by a straight line instead of their mean (guards.windows_with_missing_samples). "
                                                                  "That one does change speeds, accelerations and distances beside a gap. Leaving out the pose rates beside "
                                                                  "a missing keypoint was decided last, on G30 alone, after this clip had been read with the line in their place; no court value changed with it. "
                                                                  "The two closing speeds were redefined after that, on synthetic paths and G30 before this clip was read with them: each value follows the one player "
                                                                  "closest at that moment instead of whoever is closest at each sample. Beside a missing position they first had no value; this clip was "
                                                                  "read once so. That lost more values than the rule written beforehand allowed, so they now read the line there, which meets that "
                                                                  "rule on synthetic paths and on G30; this clip had no part in it."}
    confirmation |= params.standing_transfer([sg["res"] for sg in fit_segments], segments, Hs, reg_ok, a.draws, a.seed)
elif a.game:
    segments = param_error.still_segments(tracks, Hs, reg_ok, a.game, poses)
    error = {"note": "Error cards of the vision parameters: a SIMULATED PRECISION, not a validation. Ground-point jitter of people standing still on a training clip is "
                     "replayed in time blocks on every track's smoothed path and every parameter is recomputed; error = root mean square of replayed minus clean value. "
                     "No truth is involved. Bias is invisible here (wrong registration, identity or team), standing people are the easy frames and jitter slower than 1.5 s "
                     "is not replayed, so real errors are larger. No card raises a tier. Aggregates only.",
             "card_fields": "error and bias and error_p95 and typical and track_sd in the parameter's unit; n = tracks with a value; coverage = share of track-draws with a value; "
                            "typical, track_sd = median and spread of the clean value between tracks (context only, not the unit of the resolved test).",
             "game": a.game, "clip": a.clip, "file": a.error, "draws": a.draws, "seed": a.seed, "tracks": n_tracks, "min_frames": a.min_frames,
             "residual_pool": param_error.pool_summary(segments), "standing_speed_check": param_error.standing_check(segments, Hs, reg_ok, a.draws, a.seed)}
    error["standing_speed_check"]["note"] = ("Same clip the jitter comes from, each stretch predicted from the others: a consistency check. Decision 04 test 2 is the transfer to a second training clip: "
                                             + (f"{a.confirm} (ratio {confirm['ratio']}, {'met' if confirm['met'] else 'not met'})." if confirm else "not run."))
    error["cards"] = param_error.error_cards(tracks, Hs, reg_ok, [s["res"] for s in segments], a.game, teams, a.draws, a.seed, a.min_frames, poses=poses)
    error["counts"] = params.counts(error["cards"])
    if a.error:
        json.dump(error, open(a.error, "w"), indent=1)
kin = None
if a.kinematics:
    # the two smoothers of court_signals on this clip, read without truth; the catalogue above used params.DEFAULT_SMOOTHER
    cz = np.load(a.cam); cams = np.full((int(max(cz["cam_frame"].max() + 1, len(Hs))), 6), np.nan); cams[cz["cam_frame"]] = cz["cam"]
    sim = json.loads((Path(__file__).resolve().parents[2] / params.RTS_SOURCE).read_text()); by_rule = params.rts_setting_from_sim(sim)
    comp = param_error.compare_smoothers(tracks, poses, poses_as_read, Hs, reg_ok, cams, a.min_frames, a.seed, params.rts_settings_in_sim(sim))
    if a.fit_tracks:
        kin = json.load(open(a.kinematics))
        if kin.get("fit", {}).get("game") != a.fit_game or kin.get("default_in_code") != params.DEFAULT_SMOOTHER or not kin["choice"]["matches_default_in_code"]:
            raise SystemExit(f"--kinematics: {a.kinematics} does not hold a comparison on {a.fit_game} whose choice is the default in code; run the fitting clip first.")
        kin["confirmation"] = {"game": a.game, "clip": a.clip, "frozen": "smoother settings, standing rule, limits, choice rule and the default were fixed on the fitting clip before this clip was read for this comparison",
                               "not_blind": "results/vision/ground_point_G31.json had already shown that the hip rule finds 2 standing segments on this clip, and what the seven simulation settings read on them; "
                                            "the limits and coverage checks had not been read on this clip before",
                               "comparison": comp} | param_error.confirm_smoother(kin["choice"], comp)
    else:
        old = json.load(open(a.kinematics)) if os.path.exists(a.kinematics) else {}
        fit = {"game": a.game, "clip": a.clip} | comp; choice = param_error.choose_smoother(comp)
        choice |= {"why": param_error.choice_text(choice, comp), "matches_default_in_code": choice["choice"] == params.DEFAULT_SMOOTHER}
        fit, choice = json.loads(json.dumps(fit)), json.loads(json.dumps(choice))  # as the file holds them, to tell below whether an earlier confirmation still belongs to them
        code = {"model": params.RTS_MODEL, "q": params.RTS_Q, "sigma_px": params.RTS_SIGMA_PX}
        kin = {"note": "The two smoothers of params.court_signals compared without truth on a training clip (decision records 01 and 04). Standing people are picked from the hips "
                       "(the rule of results/vision/ground_point_G30.json), never from the speed under test. Every number is a noise, plausibility or coverage reading at tier "
                       "'computable': none is validated, and none says which smoother is nearer the real motion. Aggregates only. Written by tools/vision/params_run.py --kinematics.",
               "tier": params.TIER,
               "ground_point": {"variant": params.GROUND_VARIANT, "definition": "msu_alpha.vision.ground (ground_points and to_court), read in one place: params.court_ground_point. "
                                                                                 "Ankle midpoint where both ankles are confident, else the box bottom moved by the track's running ankle offset, else the box bottom.",
                                "floor_margin_m": params.FLOOR_MARGIN_M},
               "smoothers": {"moving_average": {"speed_window_and_lag_frames": list(params.MA_SPEED), "accel_window_and_lag_frames": list(params.MA_ACCEL), "source": "results/vision/params_noise_floor_G30.json"},
                             "rts": code | {"max_step_m": params.RTS_MAX_STEP_M, "min_len": params.RTS_MIN_LEN, "source": params.RTS_SOURCE,
                                            "rule": "the distinct (model, q, sigma_px) chosen in the most tuning conditions of the simulation (params.rts_setting_from_sim); the rule reads the simulation file only",
                                            "chosen_in": by_rule["chosen_in"], "tuning_conditions": 2 * len(sim["folds"]), "code_matches_rule": all(code[k] == by_rule[k] for k in code),
                                            "caution": "the simulation froze nothing and no method met its line; sigma_px was fitted on box-bottom residuals and is used unchanged for the ankle point",
                                            "not_blind": "results/vision/ground_point_G30.json and ground_point_G31.json had already read all seven simulation settings on the standing segments of both clips "
                                                         "(speed and rate of change of speed) before this one was picked, so the pick is not blind to either clip; fit.standing.other_rts_settings_of_the_simulation "
                                                         "reads all seven and says how many would meet the standing checks"}},
               "default_in_code": params.DEFAULT_SMOOTHER, "fit": fit, "choice": choice,
               "simulation": {"source": params.RTS_SOURCE, "conditions": sim["overall"]["conditions"],
                              "gate_ratio": {k: sim["overall"]["gate_ratio"][k] for k in ("moving_average_current", "cv_rts", "ca_rts")},
                              "note": "the only reading with a truth, and that truth is simulated (research tracking paths plus replayed G30 standing noise): worst of five accuracy lines as a ratio to its "
                                      "threshold, 1.0 or less passes. No method passes; the moving average is the farthest off, because it misses decelerations. The standing checks of this file cannot see that."},
               "confirmation": old.get("confirmation") if old.get("fit") == fit and old.get("choice") == choice else None,
               "cannot_show": list(params.CANNOT_SHOW),
               "not_done": ["position truth: no clicked foot contacts on any clip (decision 01, line 4)", "line 2 of decision 01 proper (30 or more free-throw segments from play-by-play)",
                            "an abstention rule for the RTS smoother (its own speed uncertainty, a longer shortest piece): not fitted, so its values at the ends of pieces are reported as they come",
                            "an RTS setting tuned on game clips: the setting is the simulation's, and only one of its seven was wired in; the others are read on the standing segments for sensitivity only",
                            "error cards with the RTS smoother: the cards describe the default smoother only", "a third training clip"]}
    json.dump(kin, open(a.kinematics, "w"), indent=1)
steps = None
if a.cam:
    cz = np.load(a.cam); cam = {int(f): c for f, c in zip(cz["cam_frame"], cz["cam"])} | {f: np.full(6, np.nan) for f in range(len(Hs)) if f not in set(cz["cam_frame"].tolist())}
    foot = np.vstack([np.stack([(b[:, 0] + b[:, 2]) / 2, b[:, 3]], 1) for _, b in tracks.values()])  # where the players stand in the image
    grid = np.array([(x, y) for x in np.percentile(foot[:, 0], [10, 50, 90]) for y in np.percentile(foot[:, 1], [25, 75])])
    st = params.registration_steps(Hs, reg_ok, cam, grid); new = np.array([d for f, g, d in st if f in breaks]); old_ = np.array([d for f, g, d in st if f not in breaks])
    r3 = lambda x: round(float(x), 3)
    steps = {"how": "six image points where the players stand, carried from one registered frame to the next by the camera motion measured on the image, read as court positions in both; "
                    "median distance. No truth involved: a step says the two frames disagree, not which is right.",
             "at_a_new_registration": {"n": int(len(new)), "min_m": r3(new.min()), "median_m": r3(np.median(new)), "max_m": r3(new.max())} if len(new) else {"n": 0},
             "new_registrations_without_a_measurable_step": len(breaks & reg_ok) - int(len(new)),
             "between_all_other_registered_frames": {"n": int(len(old_)), "median_m": r3(np.median(old_)), "p95_m": r3(np.percentile(old_, 95)), "max_m": r3(old_.max())} if len(old_) else {"n": 0}}
def gap_block(kind, unit):
    v = gap_by[kind]; d = np.concatenate([x for _, x in v]) if v else np.array([]); r = lambda x: round(float(x), 3)
    return {"values": sum(n for n, _ in v), "values_beside_a_gap": int(len(d)), "tracks": sum(1 for _, x in v if len(x)), "unit": unit,
            "change_from_the_mean": {"median": r(np.median(d)), "p95": r(np.percentile(d, 95)), "max": r(d.max())} if len(d) else {"median": 0.0, "p95": 0.0, "max": 0.0}}


guards = {
    "note": "Three rules that keep measurement artefacts out of the values, and how a window with missing samples is read. Each was shown on training clip G30 and is applied unchanged to any other clip. None involves truth.",
    "runs_of_consecutive_frames": {"rule": "every smoothing and every difference stays inside one run of consecutive frames of a track; the 7 samples either side of a hole "
                                           "have no court value (15 for the acceleration)", "tracks": n_tracks, "tracks_with_a_hole": tracks_with_a_hole, "runs": n_runs},
    "registration_breaks": {"rule": "a frame at which the court registration was found anew (status 'search') starts a new run: positions before and after are not on one floor map",
                            "new_registrations": len(breaks & reg_ok), "registration_step": steps or "not measured in this run (no camera-motion cache given)",
                            "consequence": "where the registration steps by metres, the positions on at least one side of the step are wrong by about that much; the rule removes "
                                           "the speed this fakes, not the wrong positions"},
    "windows_with_missing_samples": {"rule": "where a smoothing window lacks samples (frames of the run without a court position) the value is that of the least-squares straight line through the samples "
                                             "it has, at its centre, not their mean, which belongs to another moment; a closing speed does the same with the distance to the one other player it follows; the pose rates have no value there. Moving average only; the other three rules stand unchanged",
                                     "speed": gap_block("speed", "m/s"), "acceleration": gap_block("acceleration", "m/s^2 (size of the vector)"),
                                     **{k: {"readable_with_the_mean": dropped[k][0], "dropped": dropped[k][1]} for k in ("closing_speeds", "pose_rates")}},
    "shared_poses": {"rule": "a pose that two tracks of one frame share (median joint distance under 0.05 heights of the smaller box: one skeleton returned for two overlapping "
                             "boxes) is dropped for both; the ground point of such a frame is the box moved by the track's own ankle offset"} | shared_report}
count = lambda units, bad: {"frames": int(sum(bad(v).sum() for v in units)), "of_frames": int(sum(len(v) for v in units)), "tracks": sum(1 for v in units if bad(v).any())}
iou_c = np.array([c[2] for c in close]); src_c = [(c[3] == params.GP_ANKLE) + (c[4] == params.GP_ANKLE) for c in close]
impossible = {
    "note": "Frames beyond a stated physical limit, counted by cause. No truth involved. 'as_before' = positions averaged over array indexes, across holes in a track (the "
            "reviewed fault); 'per_run' = averaged inside runs of consecutive frames only; 'catalogue' = per run and broken at new registrations (what the catalogue holds). The first two rows take the plain mean "
            "of the samples a window has, the catalogue a straight line where some are missing. "
            "Frames near a hole or a break have no value in the later rows, so the three rows count different frames.",
    "speed_over_10_mps": {k: count(speed_by[k], lambda v: v > 10.0) for k in ("as_before", "per_run", "catalogue")},
    "turn_rate_over_360_dps": {"note": "Not a physical limit (a hard cut can turn the direction of travel that fast): a count of what one fault added. Before, a sample without "
                                       "velocity was given heading 0, so the 5 turn-rate samples at each end of every stretch of speed read the difference to that 0 "
                                       "('heading_invented'); the catalogue has no turn rate there. Shown on a synthetic straight run (tests), counted here.",
                               } | {k: count(turn_by[k], lambda v: np.abs(v) > 360.0) for k in ("heading_invented", "catalogue")},
    "nearest_player_under_0.3_m": {
        "with_shared_poses_kept": {"frames": close_as_read[0], "of_frames": close_as_read[1], "tracks": len(close_as_read[2])} if raw_as_read is not raw else "no shared pose in this run: same as catalogue",
        "catalogue": {"frames": len(close), "of_frames": n_near, "tracks": len({c[0] for c in close}), "pairs_of_tracks": len({(min(c[0], c[1]), max(c[0], c[1])) for c in close}),
                      "by_box_overlap_with_that_neighbour": {"iou_0.5_or_more": int((iou_c >= 0.5).sum()), "iou_0.3_to_0.5": int(((iou_c >= 0.3) & (iou_c < 0.5)).sum()),
                                                             "iou_0.1_to_0.3": int(((iou_c >= 0.1) & (iou_c < 0.3)).sum()), "iou_under_0.1": int((iou_c < 0.1).sum())},
                      "by_ground_point_of_the_two": {"both_ankles": src_c.count(2), "one_ankles_one_box": src_c.count(1), "both_box": src_c.count(0)},
                      "the_two_shared_a_pose_in_that_frame": sum(c[5] for c in close), "neighbour_is_a_track_shorter_than_min_frames": sum(c[6] for c in close)},
        "reading": "What is left sits where two boxes overlap: one player in front of another, the feet of the one behind hidden. Whether the two are then truly that close "
                   "on the floor is not measured, so no rule removes these frames."},
    "boxes_overlapping_iou_0.5_or_more": params.overlap_pairs(tracks) | {"reading": "a pair counts as a possible duplicate (one person boxed twice) when the overlap lasts half of the "
                                                                                "shorter track or more; every other pair is two tracks passing"}}
groups = collections.defaultdict(lambda: [0, 0.0, []])
hv = {k: np.concatenate(v) if v else np.array([]) for k, v in holes.items()}; over = hv["speed"] > 10.0 if len(hv["speed"]) else np.zeros(0, bool)
mean = lambda m: round(float(m.mean()), 4) if len(m) else None
no_hole = [v[~h] for v, h in zip(holes["speed"], holes["hole"])]
speed_and_holes = {
    "note": "THE SPEED AS IT WAS READ BEFORE the per-run rule (positions averaged over array indexes, across holes), kept to count what the rule removes; the catalogue "
            "holds none of the frames that span a hole. Diagnostic of the speed tail, no truth involved. A hole is a run of frames in which a track has no box (the tracker lost the id and revived it). "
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
       "court_kinematics": {"smoother": params.DEFAULT_SMOOTHER, "ground_point": params.GROUND_VARIANT, "smoothers_available": list(params.SMOOTHERS),
                            "comparison": "results/vision/kinematics_in_params.json"},
       "poses": pose_report | {"note": "keypoint rows checked against the track boxes of the same run"} if pose_report else ("pickle" if a.kp else None),
       "teams": ({"tracks_with_a_team": sum(1 for t in tracks if teams.get(t) in ("team_a", "team_b")), "same_run_check": teams_report or "every labelled id is an id of --tracks; that the labels were made on --tracks itself is stated by the caller, not checked",
                  "tracks_with_a_team_and_margin_under_0.3": sum(1 for m in margins if m < 0.3) if margins else None, "all_labels_used_whatever_the_margin": True,
                  "note": "unsupervised jersey-colour groups, not validated against labels"} if teams else
                 {"used": False, "note": "No team labels of this tracking run exist. Every team-aware parameter is without a value and its error card says unmeasurable."}),
       "counts": params.counts(error["cards"] if error else None),
       "counts_meaning": {"defined": "in the catalogue", "measured": "has an error card with a number (simulated precision; see the error-card file)",
                       "resolved": "error variance at most 25% of the variance between possessions or labelled windows and |r| under 0.95 with every kept parameter; no such units exist yet"},
       "error_cards": a.error if error else None, "standing_speed_confirmation": confirmation,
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
                            "The interval of p100 (a maximum) only shows how much it hangs on single tracks. Nothing is smoothed or differenced across a hole in a track or a new registration: see guards and impossible_values.",
       "outside_stated_limits": {k: param_error.share_outside(pooled[k], lo, hi, seed=a.seed) for k, (lo, hi) in LIMITS.items()},
       "guards": guards, "impossible_values": impossible, "speed_and_holes_in_tracks": speed_and_holes,
       "plausibility": {"speed_mps": q("speed_mps", (50, 95, 99, 100)), "accel_abs_mps2": q("accel_abs_mps2", (50, 95, 99)), "nearest_player_m": q("nearest_player_m", (5, 50, 95)), "nearest_opponent_m": q("nearest_opponent_m", (5, 50, 95)), "nearest_teammate_m": q("nearest_teammate_m", (5, 50, 95)), "own_team_spread_m": q("own_team_spread_m", (5, 50, 95)),
                        "knee_l_deg": q("knee_l_deg", (1, 5, 50, 95)), "crouch_ratio": q("crouch_ratio", (1, 5, 50, 95, 99)), "hands_up": q("hands_up", (50, 95)),
                        "hands_up_share_of_frames": {str(n): round(float(np.mean(np.concatenate(pooled["hands_up"]) == n)), 3) for n in (0, 1, 2)} if pooled["hands_up"] else None},
       "parameters": [{"name": c["name"], "group": c["group"], "unit": c["unit"], "tier": c["tier"], "share_of_tracks_with_a_value": round(avail[c["name"]] / max(1, n_tracks), 3)} for c in cat]}
if a.bridged_H:
    rec = json.load(open(a.bridged_rows)); Hb = np.load(a.bridged_H); bridged = params.bridged_frames(rec, Hb, json.load(open(a.H_rows))["rows"], Hs)
    read = params.read_with_fills(tracks, poses, Hs, reg_ok, by_track(json.load(open(a.bridged_tracks))["tracks"]) if a.bridged_tracks else tracks, Hb, bridged, kept)
    agg["speed_with_fills"] = params.fill_coverage(read, bridged, len(Hb), rec["limit_frames"]) | {
        "scope": f"the {n_tracks} tracks with {a.min_frames} boxes or more in --tracks, in both readings; track_frames counts their boxes in " + ("--bridged-tracks" if a.bridged_tracks else "--tracks")}
    json.dump(params.fill_summaries(read), open(os.path.join(a.out, "params_with_fills.json"), "w"))
if confirmation:
    del agg["speed_and_holes_in_tracks"]  # a record of the fitting clip's old reading; not part of a confirmation
print(json.dumps({k: v for k, v in agg.items() if k != "parameters"}, indent=1))
if error:
    print(json.dumps({k: v for k, v in error.items() if k != "cards"}, indent=1))
if a.agg:
    json.dump(agg, open(a.agg, "w"), indent=1)


def with_context(page, md):
    """The new per-track page md followed by the context sections of the page as it stands, and with the total line: the first
    line params_by_possession.py --md writes into a file that does not exist yet, so its numbers are those of today's code."""
    if context.BEGIN not in page:
        return md
    with tempfile.TemporaryDirectory() as d:
        fresh = os.path.join(d, "definitions.md"); src = str(Path(params.__file__).resolve().parents[2])
        subprocess.run([sys.executable, str(Path(__file__).resolve().with_name("params_by_possession.py")), "--md", fresh], check=True, env=dict(os.environ, PYTHONPATH=src))
        total = Path(fresh).read_text().split("\n", 1)[0]
    title, rest = md.split("\n\n", 1)
    return f"{title}\n\n{total}\n\n" + rest.rstrip("\n") + "\n\n" + page[page.index(context.BEGIN):]


if a.md:
    new = with_context(Path(a.md).read_text() if os.path.exists(a.md) else "", params.markdown(agg, error, test_run, kin or (json.load(open(a.kinematics)) if a.kinematics and os.path.exists(a.kinematics) else None)))
    Path(a.md).write_text(new)  # made in full before the file is opened for writing
