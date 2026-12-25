"""Parameter catalogue of the vision pipeline: every number the pipeline can state about one tracked player over a window.

A parameter = one per-frame SIGNAL (a time series for one track) summarised by one STAT over a window. The catalogue is
generated, so every parameter carries a name, a unit, a definition and what it NEEDS (court registration, pose, other players).
Being in the catalogue means "defined and computable", NOT "validated": accuracy is unknown until it is measured against
labelled truth (see docs/build/MEASUREMENT_LAB.md). Body geometry only: no face, skin, hair or appearance signal is defined here.

Court frame: metres, origin under the near rim, x across the court, y along it (config/vocab/rules_edition.yaml via court.court_block()).
"""
from __future__ import annotations

import numpy as np

from . import court

FPS = 30.0
# COCO-17 keypoints
NOSE, L_SH, R_SH, L_EL, R_EL, L_WR, R_WR, L_HIP, R_HIP, L_KN, R_KN, L_AN, R_AN = 0, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16

# (name, group, unit, needs, definition)
SIGNALS: list[tuple[str, str, str, str, str]] = [
    # --- image box (always available)
    ("box_height_px", "box", "px", "track", "Height of the player's box in the image."),
    ("box_aspect", "box", "ratio", "track", "Box width over box height (low when upright, high when crouched or on the floor)."),
    ("box_foot_y_px", "box", "px", "track", "Image row of the bottom of the box (the feet)."),
    # --- court kinematics (need registration)
    ("x_m", "court", "m", "registration", "Foot position across the court (0 = rim line, positive to one sideline)."),
    ("y_m", "court", "m", "registration", "Foot position along the court from the near rim."),
    ("speed_mps", "court", "m/s", "registration", "Speed of the foot point on the floor, from smoothed positions."),
    ("accel_mps2", "court", "m/s^2", "registration", "Rate of change of speed (positive = speeding up, negative = braking); coarse, about 1 s resolution."),
    ("accel_abs_mps2", "court", "m/s^2", "registration", "Size of the acceleration vector (speeding up, braking and turning together); coarse, about 1 s resolution."),
    ("turn_rate_dps", "court", "deg/s", "registration", "How fast the direction of travel changes; only while moving faster than 1.5 m/s."),
    ("dist_near_rim_m", "court", "m", "registration", "Distance from the near rim."),
    ("dist_far_rim_m", "court", "m", "registration", "Distance from the far rim."),
    ("dist_closest_rim_m", "court", "m", "registration", "Distance from whichever rim is closer."),
    ("dist_sideline_m", "court", "m", "registration", "Distance from the nearer sideline."),
    ("dist_baseline_m", "court", "m", "registration", "Distance from the nearer end line."),
    ("in_paint", "court", "share", "registration", "1 while inside either lane (between the lane lines, end line to free-throw line)."),
    ("beyond_arc", "court", "share", "registration", "1 while farther than the three-point distance from the closer rim."),
    ("in_corner", "court", "share", "registration", "1 while within 4.5 m of an end line and within 2 m of a sideline."),
    ("moving_fast", "court", "share", "registration", "1 while faster than 5 m/s (sprint)."),
    ("standing", "court", "share", "registration", "1 while slower than 0.5 m/s."),
    # --- relations to the other tracked players (need registration; no team labels yet)
    ("nearest_player_m", "relation", "m", "registration+others", "Distance to the closest other tracked player."),
    ("second_nearest_player_m", "relation", "m", "registration+others", "Distance to the second closest other tracked player."),
    ("players_within_2m", "relation", "count", "registration+others", "Other tracked players within 2 m."),
    ("players_within_4m", "relation", "count", "registration+others", "Other tracked players within 4 m."),
    ("mean_dist_others_m", "relation", "m", "registration+others", "Mean distance to all other tracked players in the frame."),
    ("dist_group_centre_m", "relation", "m", "registration+others", "Distance from the centre of all tracked players in the frame."),
    ("closing_speed_nearest_mps", "relation", "m/s", "registration+others", "Rate at which the distance to the closest other player shrinks (positive = closing)."),
    # --- team-aware relations (need registration and a team label per track; teams come from jersey colour, unvalidated)
    ("nearest_opponent_m", "team", "m", "registration+teams", "Distance to the closest tracked player of the other team."),
    ("nearest_teammate_m", "team", "m", "registration+teams", "Distance to the closest tracked player of the same team."),
    ("opponents_within_2m", "team", "count", "registration+teams", "Players of the other team within 2 m."),
    ("opponents_within_4m", "team", "count", "registration+teams", "Players of the other team within 4 m."),
    ("teammates_within_4m", "team", "count", "registration+teams", "Players of the same team within 4 m."),
    ("closing_speed_nearest_opponent_mps", "team", "m/s", "registration+teams", "Rate at which the distance to the closest opponent shrinks (positive = closing)."),
    ("dist_own_team_centre_m", "team", "m", "registration+teams", "Distance from the centre of the tracked players of the same team."),
    ("own_team_spread_m", "team", "m", "registration+teams", "Mean distance of the same team's tracked players from their centre (spacing)."),
    ("opp_team_spread_m", "team", "m", "registration+teams", "Mean distance of the other team's tracked players from their centre."),
    # --- pose (need keypoints)
    ("knee_l_deg", "pose", "deg", "pose", "Left knee angle (hip-knee-ankle); 180 = straight."),
    ("knee_r_deg", "pose", "deg", "pose", "Right knee angle."),
    ("hip_l_deg", "pose", "deg", "pose", "Left hip angle (shoulder-hip-knee); 180 = upright."),
    ("hip_r_deg", "pose", "deg", "pose", "Right hip angle."),
    ("elbow_l_deg", "pose", "deg", "pose", "Left elbow angle (shoulder-elbow-wrist)."),
    ("elbow_r_deg", "pose", "deg", "pose", "Right elbow angle."),
    ("arm_raise_l_deg", "pose", "deg", "pose", "Left upper arm against the torso line (hip-shoulder-elbow); 0 = arm down, 180 = straight up."),
    ("arm_raise_r_deg", "pose", "deg", "pose", "Right upper arm against the torso line."),
    ("torso_lean_deg", "pose", "deg", "pose", "Hip-centre to shoulder-centre against vertical, in the image."),
    ("shoulder_tilt_deg", "pose", "deg", "pose", "Shoulder line against horizontal, folded to -90..90."),
    ("hip_tilt_deg", "pose", "deg", "pose", "Hip line against horizontal, folded to -90..90."),
    ("head_offset_ratio", "pose", "ratio", "pose", "Nose ahead of the shoulder centre, over shoulder width."),
    ("wrist_l_above_shoulder", "pose", "ratio", "pose", "Left wrist height above the left shoulder, over torso length (positive = hand up)."),
    ("wrist_r_above_shoulder", "pose", "ratio", "pose", "Right wrist height above the right shoulder, over torso length."),
    ("hands_up", "pose", "count", "pose", "Number of wrists above the shoulder line (0, 1 or 2)."),
    ("wrist_spread_ratio", "pose", "ratio", "pose", "Distance between the wrists over shoulder width."),
    ("stance_width_ratio", "pose", "ratio", "pose", "Distance between the ankles over shoulder width."),
    ("knee_spread_ratio", "pose", "ratio", "pose", "Distance between the knees over the distance between the ankles."),
    ("crouch_ratio", "pose", "ratio", "pose", "Hip height above the ankles over shoulder height above the ankles (lower = deeper crouch)."),
    ("torso_length_px", "pose", "px", "pose", "Shoulder centre to hip centre."),
    ("leg_length_px", "pose", "px", "pose", "Hip centre to ankle centre."),
    ("torso_leg_ratio", "pose", "ratio", "pose", "Torso length over leg length, as seen."),
    ("knee_asym_deg", "pose", "deg", "pose", "Left knee angle minus right knee angle."),
    ("elbow_asym_deg", "pose", "deg", "pose", "Left elbow angle minus right elbow angle."),
    ("arm_raise_asym_deg", "pose", "deg", "pose", "Left arm raise minus right arm raise."),
    ("pose_conf", "pose", "0-1", "pose", "Mean keypoint confidence reported by the pose model."),
    # --- pose rates
    ("knee_l_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the left knee angle."),
    ("knee_r_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the right knee angle."),
    ("hip_l_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the left hip angle."),
    ("hip_r_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the right hip angle."),
    ("elbow_l_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the left elbow angle."),
    ("elbow_r_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the right elbow angle."),
    ("arm_raise_l_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the left arm raise."),
    ("arm_raise_r_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the right arm raise."),
    ("torso_lean_rate_dps", "pose_rate", "deg/s", "pose", "Rate of change of the torso lean."),
    ("crouch_rate_ps", "pose_rate", "1/s", "pose", "Rate of change of the crouch ratio (negative = dropping)."),
]

# (name, definition, function on the finite values of a signal)
STATS = [
    ("mean", "mean over the window", np.mean),
    ("std", "standard deviation over the window", np.std),
    ("min", "smallest value", np.min),
    ("p10", "10th percentile", lambda v: np.percentile(v, 10)),
    ("median", "median", np.median),
    ("p90", "90th percentile", lambda v: np.percentile(v, 90)),
    ("max", "largest value", np.max),
    ("range_p10_p90", "90th minus 10th percentile", lambda v: np.percentile(v, 90) - np.percentile(v, 10)),
    ("abs_mean", "mean of the absolute value", lambda v: np.mean(np.abs(v))),
]
MIN_SAMPLES = 15  # a stat needs at least this many frames of the signal (0.5 s)


def catalogue() -> list[dict]:
    """Every parameter: signal x stat, with unit, needs and definition."""
    return [dict(name=f"{s}__{st}", signal=s, stat=st, group=g, unit=u, needs=n, definition=f"{d} Summary: {sd}.")
            for s, g, u, n, d in SIGNALS for st, sd, _ in STATS]


def _angle(a, b, c):
    """Interior angle at b (degrees) for arrays of points (T, 2); nan where a limb has no length."""
    u, v = a - b, c - b
    nu, nv = np.linalg.norm(u, axis=1), np.linalg.norm(v, axis=1)
    with np.errstate(all="ignore"):
        cos = np.einsum("ij,ij->i", u, v) / (nu * nv)
    out = np.degrees(np.arccos(np.clip(cos, -1, 1)))
    out[(nu < 1e-6) | (nv < 1e-6)] = np.nan
    return out


def _fold(deg):
    return (deg + 90.0) % 180.0 - 90.0


def _smooth(x, k=9):
    """Centred moving average that ignores nan; nan stays nan, and so do the first and last k // 2 samples."""
    ok = np.isfinite(x)
    num = np.convolve(np.where(ok, x, 0.0), np.ones(k), "same"); den = np.convolve(ok.astype(float), np.ones(k), "same")
    with np.errstate(all="ignore"):
        out = num / den
    out[~ok | (den < k // 2 + 1)] = np.nan
    h = k // 2
    out[:h] = np.nan; out[len(out) - h:] = np.nan  # a one-sided window would shift the value and fake an acceleration
    return out


def _rate(x, frames, fps=FPS, lag=3):
    """Centred finite difference over +-lag frames where the frames are consecutive; nan elsewhere."""
    out = np.full(len(x), np.nan)
    if len(x) > 2 * lag:
        good = (frames[2 * lag:] - frames[:-2 * lag]) == 2 * lag
        d = (x[2 * lag:] - x[:-2 * lag]) / (2 * lag / fps)
        out[lag:-lag] = np.where(good, d, np.nan)
    return out


def court_signals(frames: np.ndarray, boxes: np.ndarray, Hs, reg_ok, others: dict | None = None, fps: float = FPS, teams: dict | None = None) -> dict:
    """Signals of groups box, court and relation for one track.
    frames (T,), boxes (T, 4) xyxy; Hs[f] = court->image homography of frame f; reg_ok = set of registered frames;
    others[f] = (ids (n,), court positions (n, 2)) of all tracked players in frame f, own id included; own_id via others['_own'].
    teams = {track id: "team_a" | "team_b" | anything else}; team signals stay nan for a track that is in neither team."""
    T = len(frames); nan = np.full(T, np.nan); S = {}
    w, h = boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]
    S["box_height_px"], S["box_aspect"], S["box_foot_y_px"] = h, w / np.maximum(h, 1e-6), boxes[:, 3].astype(float)
    xy = np.full((T, 2), np.nan)
    for i, f in enumerate(frames):
        if f in reg_ok:
            xy[i] = court.apply_h(np.linalg.inv(Hs[f]), np.array([[(boxes[i, 0] + boxes[i, 2]) / 2, boxes[i, 3]]]))[0]
    c = court.court_block(); sx, e0, e1 = c["sideline_x_m"], c["end_line_y_m"], c["far_end_line_y_m"]
    lw, ft, arc, far_rim = c["lane_half_width_m"], c["free_throw_line_far_edge_y_m"], c["three_point_arc_m"], 2 * c["division_line_centre_y_m"]
    inside = (np.abs(xy[:, 0]) <= sx + 1.5) & (xy[:, 1] >= e0 - 1.5) & (xy[:, 1] <= e1 + 1.5)
    xy[~inside] = np.nan  # a foot point outside the floor is a registration or box error, not a position
    # Smoothing chosen on training clip G30 from players who stand still (results/vision/params_noise_floor_G30.json):
    # positions and speed use 0.5 s (a standing player still reads up to about 1 m/s at the 95th percentile);
    # acceleration needs about 1 s plus a wider difference and is still only a coarse signal (floor about 1.2 m/s^2).
    xs, ys = _smooth(xy[:, 0], 15), _smooth(xy[:, 1], 15)
    vx, vy = _rate(xs, frames, fps, 5), _rate(ys, frames, fps, 5)
    speed = np.hypot(vx, vy)
    xa, ya = _smooth(xy[:, 0], 31), _smooth(xy[:, 1], 31)
    vxa, vya = _rate(xa, frames, fps, 8), _rate(ya, frames, fps, 8)
    ax, ay = _rate(vxa, frames, fps, 8), _rate(vya, frames, fps, 8)
    head = np.unwrap(np.where(np.isfinite(vx), np.arctan2(vy, vx), 0.0))
    turn = np.degrees(_rate(head, frames, fps, 5)); turn[~(speed > 1.5)] = np.nan
    dn, df = np.hypot(xs, ys), np.hypot(xs, ys - far_rim)
    dc = np.fmin(dn, df); dside = sx - np.abs(xs); dbase = np.fmin(ys - e0, e1 - ys)
    fin = np.isfinite(xs)
    def flag(cond):
        out = np.where(cond, 1.0, 0.0); out[~fin] = np.nan; return out
    paint = (np.abs(xs) <= lw) & (((ys >= e0) & (ys <= ft)) | ((ys <= e1) & (ys >= far_rim - ft)))
    S.update(x_m=xs, y_m=ys, speed_mps=speed, accel_mps2=_rate(np.hypot(vxa, vya), frames, fps, 8), accel_abs_mps2=np.hypot(ax, ay), turn_rate_dps=turn,
             dist_near_rim_m=dn, dist_far_rim_m=df, dist_closest_rim_m=dc, dist_sideline_m=dside, dist_baseline_m=dbase,
             in_paint=flag(paint), beyond_arc=flag(dc > arc), in_corner=flag((dbase < 4.5) & (dside < 2.0)))
    S["moving_fast"] = np.where(np.isfinite(speed), (speed > 5.0).astype(float), np.nan)
    S["standing"] = np.where(np.isfinite(speed), (speed < 0.5).astype(float), np.nan)
    for k in ("nearest_player_m", "second_nearest_player_m", "players_within_2m", "players_within_4m", "mean_dist_others_m", "dist_group_centre_m"):
        S[k] = nan.copy()
    if others is not None:
        own = others.get("_own")
        for i, f in enumerate(frames):
            if not np.isfinite(xs[i]) or f not in others:
                continue
            ids, pos = others[f]
            m = (ids != own) & np.isfinite(pos[:, 0])
            if m.sum() < 1:
                continue
            d = np.sort(np.hypot(pos[m, 0] - xs[i], pos[m, 1] - ys[i]))
            S["nearest_player_m"][i] = d[0]; S["second_nearest_player_m"][i] = d[1] if len(d) > 1 else np.nan
            S["players_within_2m"][i] = float((d < 2).sum()); S["players_within_4m"][i] = float((d < 4).sum())
            S["mean_dist_others_m"][i] = d.mean()
            cen = np.vstack([pos[m], [[xs[i], ys[i]]]]).mean(0); S["dist_group_centre_m"][i] = float(np.hypot(xs[i] - cen[0], ys[i] - cen[1]))
    S["closing_speed_nearest_mps"] = -_rate(_smooth(S["nearest_player_m"]), frames, fps)
    TK = ("nearest_opponent_m", "nearest_teammate_m", "opponents_within_2m", "opponents_within_4m", "teammates_within_4m", "dist_own_team_centre_m", "own_team_spread_m", "opp_team_spread_m")
    for k in TK:
        S[k] = nan.copy()
    own = others.get("_own") if others is not None else None
    mine = teams.get(own) if teams else None
    if mine in ("team_a", "team_b"):
        for i, f in enumerate(frames):
            if not np.isfinite(xs[i]) or f not in others:
                continue
            ids, pos = others[f]
            grp = np.array([teams.get(int(t)) for t in ids]); fin_o = np.isfinite(pos[:, 0]); me = np.array([xs[i], ys[i]])
            opp = pos[fin_o & (grp != mine) & np.isin(grp, ("team_a", "team_b"))]; mates = pos[fin_o & (grp == mine) & (ids != own)]
            if len(opp):
                d = np.hypot(opp[:, 0] - me[0], opp[:, 1] - me[1]); S["nearest_opponent_m"][i] = d.min()
                S["opponents_within_2m"][i] = float((d < 2).sum()); S["opponents_within_4m"][i] = float((d < 4).sum())
                if len(opp) >= 3:
                    S["opp_team_spread_m"][i] = float(np.hypot(*(opp - opp.mean(0)).T).mean())
            if len(mates):
                d = np.hypot(mates[:, 0] - me[0], mates[:, 1] - me[1]); S["nearest_teammate_m"][i] = d.min(); S["teammates_within_4m"][i] = float((d < 4).sum())
                if len(mates) >= 2:
                    team = np.vstack([mates, me]); cen = team.mean(0)
                    S["dist_own_team_centre_m"][i] = float(np.hypot(*(me - cen))); S["own_team_spread_m"][i] = float(np.hypot(*(team - cen).T).mean())
    S["closing_speed_nearest_opponent_mps"] = -_rate(_smooth(S["nearest_opponent_m"]), frames, fps)
    return S


def pose_signals(frames: np.ndarray, kp: np.ndarray, conf: np.ndarray | None = None, min_conf: float = 0.3, fps: float = FPS) -> dict:
    """Signals of groups pose and pose_rate. kp (T, 17, 2) pixels (nan rows where no pose), conf (T, 17)."""
    K = np.array(kp, float)
    if conf is not None:
        K[np.asarray(conf) < min_conf] = np.nan
    P = lambda i: K[:, i]
    sh_c, hip_c, an_c = (P(L_SH) + P(R_SH)) / 2, (P(L_HIP) + P(R_HIP)) / 2, (P(L_AN) + P(R_AN)) / 2
    sh_w = np.linalg.norm(P(R_SH) - P(L_SH), axis=1); torso = np.linalg.norm(sh_c - hip_c, axis=1); leg = np.linalg.norm(hip_c - an_c, axis=1)
    S = {}
    S["knee_l_deg"], S["knee_r_deg"] = _angle(P(L_HIP), P(L_KN), P(L_AN)), _angle(P(R_HIP), P(R_KN), P(R_AN))
    S["hip_l_deg"], S["hip_r_deg"] = _angle(P(L_SH), P(L_HIP), P(L_KN)), _angle(P(R_SH), P(R_HIP), P(R_KN))
    S["elbow_l_deg"], S["elbow_r_deg"] = _angle(P(L_SH), P(L_EL), P(L_WR)), _angle(P(R_SH), P(R_EL), P(R_WR))
    S["arm_raise_l_deg"], S["arm_raise_r_deg"] = _angle(P(L_HIP), P(L_SH), P(L_EL)), _angle(P(R_HIP), P(R_SH), P(R_EL))
    d = sh_c - hip_c; S["torso_lean_deg"] = np.degrees(np.arctan2(d[:, 0], -d[:, 1]))
    d = P(R_SH) - P(L_SH); S["shoulder_tilt_deg"] = _fold(np.degrees(np.arctan2(d[:, 1], d[:, 0])))
    d = P(R_HIP) - P(L_HIP); S["hip_tilt_deg"] = _fold(np.degrees(np.arctan2(d[:, 1], d[:, 0])))
    with np.errstate(all="ignore"):
        S["head_offset_ratio"] = (P(NOSE)[:, 0] - sh_c[:, 0]) / sh_w
        S["wrist_l_above_shoulder"] = (P(L_SH)[:, 1] - P(L_WR)[:, 1]) / torso
        S["wrist_r_above_shoulder"] = (P(R_SH)[:, 1] - P(R_WR)[:, 1]) / torso
        up = np.stack([S["wrist_l_above_shoulder"] > 0, S["wrist_r_above_shoulder"] > 0]).sum(0).astype(float)
        up[~(np.isfinite(S["wrist_l_above_shoulder"]) & np.isfinite(S["wrist_r_above_shoulder"]))] = np.nan
        S["hands_up"] = up
        S["wrist_spread_ratio"] = np.linalg.norm(P(L_WR) - P(R_WR), axis=1) / sh_w
        an_w = np.linalg.norm(P(L_AN) - P(R_AN), axis=1)
        S["stance_width_ratio"] = an_w / sh_w
        S["knee_spread_ratio"] = np.linalg.norm(P(L_KN) - P(R_KN), axis=1) / an_w
        S["crouch_ratio"] = (an_c[:, 1] - hip_c[:, 1]) / (an_c[:, 1] - sh_c[:, 1])
        S["torso_leg_ratio"] = torso / leg
    for k in ("head_offset_ratio", "wrist_l_above_shoulder", "wrist_r_above_shoulder", "wrist_spread_ratio", "stance_width_ratio", "knee_spread_ratio", "crouch_ratio", "torso_leg_ratio"):
        S[k] = np.where(np.isfinite(S[k]), S[k], np.nan)
    S["torso_length_px"], S["leg_length_px"] = torso, leg
    S["knee_asym_deg"], S["elbow_asym_deg"] = S["knee_l_deg"] - S["knee_r_deg"], S["elbow_l_deg"] - S["elbow_r_deg"]
    S["arm_raise_asym_deg"] = S["arm_raise_l_deg"] - S["arm_raise_r_deg"]
    S["pose_conf"] = np.full(len(frames), np.nan) if conf is None else np.where(np.isfinite(K[:, :, 0]).any(1), np.asarray(conf, float).mean(1), np.nan)
    for src, dst in (("knee_l_deg", "knee_l_rate_dps"), ("knee_r_deg", "knee_r_rate_dps"), ("hip_l_deg", "hip_l_rate_dps"), ("hip_r_deg", "hip_r_rate_dps"),
                     ("elbow_l_deg", "elbow_l_rate_dps"), ("elbow_r_deg", "elbow_r_rate_dps"), ("arm_raise_l_deg", "arm_raise_l_rate_dps"),
                     ("arm_raise_r_deg", "arm_raise_r_rate_dps"), ("torso_lean_deg", "torso_lean_rate_dps"), ("crouch_ratio", "crouch_rate_ps")):
        S[dst] = _rate(_smooth(S[src], 5), frames, fps)
    return S


def summarise(signals: dict) -> dict:
    """signal dict -> {parameter name: value or None}; a parameter is None when its signal has fewer than MIN_SAMPLES finite frames."""
    out = {}
    for s, *_ in SIGNALS:
        v = signals.get(s)
        v = v[np.isfinite(v)] if v is not None else np.array([])
        for st, _, fn in STATS:
            out[f"{s}__{st}"] = float(fn(v)) if len(v) >= MIN_SAMPLES else None
    return out
