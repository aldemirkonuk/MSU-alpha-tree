"""Parameter catalogue of the vision pipeline: every number the pipeline can state about one tracked player over a window.

A parameter = one per-frame SIGNAL (a time series for one track) summarised by one STAT over a window. The catalogue is
generated, so every parameter carries a name, a unit, a definition, what it NEEDS (court registration, pose, other players)
and a TIER. Every parameter is "computable" today: defined and computed, NOT checked against labelled truth (see
docs/build/MEASUREMENT_LAB.md and results/vision/decisions/06-measurement-and-validation.md). Three counts are reported
(decision 04): defined, measured (has an error card with a number) and resolved (error small against real differences).
Each signal keeps only the summaries that say something new (stats_for). Body geometry only: no face, skin, hair or
appearance signal is defined here, and no face keypoint is read.

Court frame: metres, origin under the near rim, x across the court, y along it (config/vocab/rules_edition.yaml via court.court_block()).
"""
from __future__ import annotations

import functools
import warnings

import numpy as np

from . import court

FPS = 30.0
# COCO-17 body joints; indices 0-4 (nose, eyes, ears) are face points and are never read
L_SH, R_SH, L_EL, R_EL, L_WR, R_WR, L_HIP, R_HIP, L_KN, R_KN, L_AN, R_AN = 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16
BODY = slice(5, 17)

# Lowest to highest (decision 06). Only the last two may feed analytics; a simulated error is an estimate, not a tier.
TIERS = ("computable", "checked", "measured-dev", "validated", "gold-confirmed")
TIER = "computable"  # the tier of every parameter until a scorer raises it against human-confirmed truth

# Where a ground point came from (ground_point): the higher, the better
GP_BOX, GP_BOX_OFFSET, GP_ANKLE = 0, 1, 2
ANKLE_MIN_CONF = 0.5  # both ankles at or above this; not tuned (86% of the G30 pose frames pass)

# ---- court kinematics: the ground point and the smoother that turns it into position, speed and acceleration
# One definition of the ground point: the "ankle_fallback" point of msu_alpha.vision.ground (ground.ground_points and
# ground.to_court); court_ground_point below is the only place this module reads it.
GROUND_VARIANT = "ankle_fallback"
FLOOR_MARGIN_M = 1.5  # a ground point farther than this outside the lines is a registration or box error, not a position
SMOOTHERS = ("moving_average", "rts")
# Settings of the "rts" smoother (kinematics.smooth_track). SOURCE: results/vision/kinematics_sim.json, the simulation of
# decision 01 line 1 (research tracking paths with the replayed standing noise of training clip G30). The simulation froze
# nothing: its four tuning conditions (2 folds x 2 readings of the noise) did not agree on one setting and no method met
# line 1. The rule used here reads the simulation file only (rts_setting_from_sim): the distinct (model, q, sigma_px)
# that the most tuning conditions chose. That is the constant-velocity model with q = 0.1 m^2/s^3 and sigma_px = 2.84
# (both conditions of fold 2; fold1_upper chose the same model and q with its own sigma_px of 1.73).
# sigma_px was fitted on box-bottom residuals and is used unchanged for the ankle point. Not tuned on any game clip, but
# NOT BLIND to the clips either: results/vision/ground_point_G30.json and ground_point_G31.json had already read all seven
# simulation settings on the standing segments of both clips (speed and rate of change of speed) before this one was
# picked. The comparison therefore reads all seven (param_error.compare_smoothers, other_settings) and says whether the
# default would come out differently with another of them.
RTS_SOURCE = "results/vision/kinematics_sim.json"
RTS_MODEL, RTS_Q, RTS_SIGMA_PX = "cv", 0.1, 2.84
RTS_MAX_STEP_M, RTS_MIN_LEN = 1.0, 5  # kinematics.split_segments defaults: a piece ends at a 1 m single-frame step; shorter pieces get no value
# The moving average, as chosen on standing players of G30 (results/vision/params_noise_floor_G30.json): window and
# difference lag in frames for speed, and for acceleration.
MA_SPEED, MA_ACCEL = (15, 5), (31, 8)
# Default of court_signals. Chosen by the truth-free comparison of the two smoothers on training clip G30
# (results/vision/kinematics_in_params.json, block "choice"; rule in param_error.choose_smoother); G31 is confirmation only.
DEFAULT_SMOOTHER = "moving_average"


def rts_settings_in_sim(sim: dict) -> list[dict]:
    """Every distinct RTS setting a tuning condition of the simulation chose (sim = the dict of
    results/vision/kinematics_sim.json; a condition is a fold with one reading of the noise, and sigma_px is fitted per
    fold): [{"name", "model", "q", "sigma_px", "chosen_in": [conditions]}], in the order of the file."""
    out: dict = {}
    for i, fold in enumerate(sim["folds"], 1):
        for kind in ("upper", "lower"):
            for model in ("cv", "ca"):
                q, sigma = float(fold["settings"][kind][f"{model}_rts"]["q"]), float(fold["sigma_px_fitted_on_tuning_blocks"])
                out.setdefault((model, q, sigma), {"name": f"{model}_rts_q{q:g}_sigma{sigma:g}", "model": model, "q": q, "sigma_px": sigma, "chosen_in": []})["chosen_in"].append(f"fold{i}_{kind}")
    return list(out.values())


def rts_setting_from_sim(sim: dict) -> dict:
    """The one RTS setting this module takes from the simulation file: the distinct (model, q, sigma_px) chosen in the
    most tuning conditions (rts_settings_in_sim). A tie is broken by the lower mean gate ratio of the model over all
    conditions, then by cv before ca, then by the lower q and sigma_px, so the answer never depends on the order of the file."""
    ratio = {m: float(np.mean(sim.get("overall", {}).get("gate_ratio", {}).get(f"{m}_rts", [np.inf]))) for m in ("cv", "ca")}
    return min(rts_settings_in_sim(sim), key=lambda c: (-len(c["chosen_in"]), ratio[c["model"]], c["model"] != "cv", c["q"], c["sigma_px"]))


# (name, group, unit, needs, definition)
SIGNALS: list[tuple[str, str, str, str, str]] = [
    # --- image box (always available)
    ("box_height_px", "box", "px", "track", "Height of the player's box in the image."),
    ("box_aspect", "box", "ratio", "track", "Box width over box height (low when upright, high when crouched or on the floor)."),
    ("box_foot_y_px", "box", "px", "track", "Image row of the bottom of the box (the feet)."),
    # --- court kinematics (need registration)
    ("x_m", "court", "m", "registration", "Ground-point position across the court (0 = rim line, positive to one sideline)."),
    ("y_m", "court", "m", "registration", "Ground-point position along the court from the near rim."),
    ("speed_mps", "court", "m/s", "registration", "Speed of the ground point on the floor, from smoothed positions."),
    ("accel_mps2", "court", "m/s^2", "registration", "Rate of change of speed (positive = speeding up, negative = braking); coarse: see Court kinematics for its noise floor."),
    ("accel_abs_mps2", "court", "m/s^2", "registration", "Size of the acceleration vector (speeding up, braking and turning together); coarse: see Court kinematics for its noise floor."),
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
    ("closing_speed_nearest_mps", "relation", "m/s", "registration+others", "Rate at which the distance to the player who is closest at that moment shrinks (positive = closing). Every value follows that one player and never switches; beside a missing position it reads a straight line."),
    # --- team-aware relations (need registration and a team label per track; teams come from jersey colour, unvalidated)
    ("nearest_opponent_m", "team", "m", "registration+teams", "Distance to the closest tracked player of the other team."),
    ("nearest_teammate_m", "team", "m", "registration+teams", "Distance to the closest tracked player of the same team."),
    ("opponents_within_2m", "team", "count", "registration+teams", "Players of the other team within 2 m."),
    ("opponents_within_4m", "team", "count", "registration+teams", "Players of the other team within 4 m."),
    ("teammates_within_4m", "team", "count", "registration+teams", "Players of the same team within 4 m."),
    ("closing_speed_nearest_opponent_mps", "team", "m/s", "registration+teams", "Rate at which the distance to the opponent who is closest at that moment shrinks (positive = closing). Every value follows that one opponent and never switches; beside a missing position it reads a straight line."),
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
    ("pose_conf", "pose", "0-1", "pose", "Mean confidence of the 12 body joints reported by the pose model."),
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
    ("abs_mean", "mean of the absolute value", lambda v: np.mean(np.abs(v))),
]
MIN_SAMPLES = 15  # a stat needs at least this many frames of the signal (0.5 s)

# Summary whitelist. A summary is dropped where it says nothing the kept ones do not:
# - a 0/1 flag keeps only its mean (the share of frames); its spread and every percentile follow from that share;
# - abs_mean stays only where the sign is a direction (left or right, speeding up or braking, raised or lowered). On a
#   signal that is never negative it equals mean. Three signals are negative now and then without the size meaning
#   anything of its own, and lose it too: y_m (behind the near rim line), dist_sideline_m and dist_baseline_m (out of
#   bounds: 9% and 3% of the G30 frames, mostly people beside the court);
# - "p90 minus p10" was a summary of its own and is gone everywhere: both percentiles are kept.
FLAG_SIGNALS = frozenset({"in_paint", "beyond_arc", "in_corner", "moving_fast", "standing"})
SIGNED_SIGNALS = frozenset({
    "x_m", "accel_mps2", "turn_rate_dps", "closing_speed_nearest_mps", "closing_speed_nearest_opponent_mps",
    "torso_lean_deg", "shoulder_tilt_deg", "hip_tilt_deg", "wrist_l_above_shoulder", "wrist_r_above_shoulder",
    "knee_asym_deg", "elbow_asym_deg", "arm_raise_asym_deg"} | {s for s, g, *_ in SIGNALS if g == "pose_rate"})


def stats_for(signal: str) -> tuple[str, ...]:
    """Names of the summaries kept for one signal (see the whitelist rules above)."""
    if signal in FLAG_SIGNALS:
        return ("mean",)
    return tuple(st for st, *_ in STATS if st != "abs_mean" or signal in SIGNED_SIGNALS)


def feeds_analytics(tier: str) -> bool:
    """Only validated and gold-confirmed numbers may feed analytics (decision 06); an unknown tier is an error."""
    return TIERS.index(tier) >= TIERS.index("validated")


def catalogue() -> list[dict]:
    """Every parameter: signal x kept summary, with unit, needs, definition and tier."""
    text = {st: sd for st, sd, _ in STATS}
    return [dict(name=f"{s}__{st}", signal=s, stat=st, group=g, unit=u, needs=n, definition=f"{d} Summary: {text[st]}.", tier=TIER)
            for s, g, u, n, d in SIGNALS for st in stats_for(s)]


def counts(cards: dict | None = None) -> dict:
    """The three counts of decision 04. defined = in the catalogue; measured = has an error card whose error is a number
    (a finite one; cards = {parameter name: card}, see param_error; such a card is a simulated precision, not a check against truth);
    resolved = that card also says resolved=True (error variance at most 25% of the variance between possessions or
    labelled windows, and |r| under 0.95 with every kept parameter). Nothing can be resolved before such units exist."""
    cards = cards or {}; names = [c["name"] for c in catalogue()]
    number = lambda e: isinstance(e, (int, float)) and not isinstance(e, bool) and bool(np.isfinite(e))
    measured = [n for n in names if number(cards.get(n, {}).get("error"))]
    return {"defined": len(names), "measured": len(measured), "resolved": sum(1 for n in measured if cards[n].get("resolved") is True)}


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


class Registered(set):
    """The registered frames of one clip (a set of frame numbers) that also knows `breaks`: the frames at which the court
    registration was found anew instead of being carried on from the frame before. Anything that takes reg_ok takes this;
    court_signals reads the breaks from it, so code that only passes reg_ok on (the error replay) keeps them too.
    `filled` = those of the frames whose camera was drawn between two accepted ones and not measured (camera_track.bridge,
    opt-in; empty everywhere else). They are in the set because they have a camera; len() and `in` therefore count them, and
    whoever counts registered frames counts `measured`."""

    def __init__(self, frames=(), breaks=(), filled=()):
        super().__init__(frames); self.breaks = frozenset(breaks); self.filled = frozenset(filled) & self

    @property
    def measured(self) -> frozenset:
        return frozenset(self) - self.filled


def _keeping_breaks(name):
    def op(self, *others):   # a frame that is filled on either side is filled in the result
        return Registered(getattr(set, name)(self, *others), self.breaks.union(*(getattr(o, "breaks", ()) for o in others)),
                          self.filled.union(*(getattr(o, "filled", ()) for o in others)))
    return op


# A plain set method returns a plain set, which would drop the breaks without a word (reg_ok & frames, reg_ok.copy()):
# every operation that makes a new set from a Registered gives a Registered with the same breaks.
for _n in ("copy", "union", "intersection", "difference", "symmetric_difference", "__or__", "__and__", "__sub__", "__xor__", "__ror__", "__rand__", "__rxor__"):
    setattr(Registered, _n, _keeping_breaks(_n.replace("__r", "__") if _n.startswith("__r") else _n))


def _run_ids(frames, breaks=None) -> np.ndarray:
    """(T,) run number of every sample of one track (frames sorted, one sample per frame). A new run starts where the
    frame numbers are not consecutive (the tracker lost the id and revived it later) and at every frame in `breaks`
    (frames at which the court registration was found anew, see registration_steps). Two samples are neighbours in
    time and on the same floor map only when they are in the same run."""
    frames = np.asarray(frames)
    if len(frames) < 2:
        return np.zeros(len(frames), int)
    cut = np.diff(frames) != 1
    if breaks:
        cut = cut | np.isin(frames[1:], np.fromiter(breaks, int, len(breaks)))
    return np.r_[0, np.cumsum(cut)]


def _runs(frames, breaks=None) -> list[slice]:
    """Slices of the maximal runs of one track (see _run_ids); nothing may be averaged or differenced across two runs."""
    cut = np.flatnonzero(np.diff(_run_ids(frames, breaks))) + 1
    return [slice(int(a), int(b)) for a, b in zip(np.r_[0, cut], np.r_[cut, len(frames)]) if b > a]


def filled_windows(frames, reg_ok, half: int, breaks=None, has=None) -> tuple[np.ndarray, np.ndarray]:
    """For every sample of one track and a value that reads the `half` samples on either side of it, inside its run (_runs):
    (uses_filled, too_few), both (T,) bool. uses_filled = a frame with a filled camera (Registered.filled) lies in the window;
    too_few = that, and under camera_track.MIN_MEASURED (half) of the window's 2 * half + 1 frames have a measured camera; with
    has (T,) bool = the samples with a position, also under half of them have both: a measured camera without the person measures nothing."""
    from .camera_track import MIN_MEASURED  # at call time: only a bridged clip needs it
    frames = np.asarray(frames); uses = np.zeros(len(frames), bool); few = uses.copy(); filled = getattr(reg_ok, "filled", frozenset())
    fill = np.array([f in filled for f in frames.tolist()], bool); measured = np.array([f in reg_ok for f in frames.tolist()], bool) & ~fill & (True if has is None else has)
    for r in _runs(frames, breaks):
        i = np.arange(r.stop - r.start); lo, hi = np.maximum(i - half, 0), np.minimum(i + half + 1, len(i))
        n = lambda m: (lambda c: c[hi] - c[lo])(np.r_[0, np.cumsum(m[r])])
        uses[r] = n(fill) > 0; few[r] = uses[r] & (n(measured) < MIN_MEASURED * (2 * half + 1))
    return uses, few


GAPS = ("line", "mean", "drop")  # what _smooth does with a window that lacks samples


def _smooth(x, k=9, frames=None, breaks=None, gaps="line"):
    """Centred moving average; nan stays nan, and so do the first and last k // 2 samples and every sample with fewer than
    k // 2 + 1 finite samples in its window. A series shorter than the window has no full window and comes back all nan.
    A window with every sample gives their mean. A window that LACKS samples (a track keeps its boxes on frames without a
    registration, and has no position there) is one-sided, and the mean of what is left belongs to another moment: beside
    a gap it dragged the position of a 5 m/s runner by up to 0.6 m and the speed read from it by up to 1.75 m/s. There
    gaps = "line" (default) takes the least-squares straight line through the finite samples, read at the centre of the
    window, which is exact for steady motion. It pays in noise: with independent noise the sample right beside a long gap
    (8 of 15) has 2.5 times the noise of a full window, against 1.4 times for the mean (tests). On synthetic paths with
    the gaps and the standing jitter of G30 the values beside a gap are then no worse than those with full windows (speed
    error 0.22 against 0.24 m/s root mean square; 0.44 with the mean), so they are kept. The same on real paths: with the
    gaps of G30 cut into its own fully registered stretches, the speed beside a cut lies 0.11 m/s from the reading with every
    sample (0.22 with the mean), the acceleration 0.20 m/s^2 (0.46). "mean" = the old value, for comparisons only; "drop" = no
    value where a sample is missing: the pose rates (pose_signals).
    frames = the frame number of every sample: the average is then taken separately on every run (_runs: consecutive
    frame numbers, cut at `breaks`), so no window reaches across a hole in the track or a new registration, and the
    k // 2 samples either side of one are nan, like the ends of the track. Without frames the samples are taken to be
    consecutive in time."""
    x = np.asarray(x, float)
    if gaps not in GAPS:
        raise ValueError(f"gaps must be one of {GAPS}, got {gaps!r}")
    if frames is not None:
        out = np.full(len(x), np.nan)
        for r in _runs(frames, breaks):
            out[r] = _smooth(x[r], k, gaps=gaps)
        return out
    if len(x) < k:
        return np.full(len(x), np.nan)
    ok = np.isfinite(x)
    num = np.convolve(np.where(ok, x, 0.0), np.ones(k), "same"); den = np.convolve(ok.astype(float), np.ones(k), "same")
    with np.errstate(all="ignore"):
        out = num / den
    part = den < k
    if gaps == "line" and part.any():
        o = (k - 1) // 2 - np.arange(k, dtype=float)  # time of every window sample from the centre, in np.convolve's order
        c = lambda v, w: np.convolve(v, w, "same")
        so, soo, soy = c(ok.astype(float), o), c(ok.astype(float), o * o), c(np.where(ok, x, 0.0), o)
        with np.errstate(all="ignore"):
            line = (soo * num - so * soy) / (den * soo - so * so)
        out = np.where(part, line, out)  # full windows keep the mean to the last bit
    elif gaps == "drop":
        out[part] = np.nan
    out[~ok | (den < k // 2 + 1)] = np.nan
    h = k // 2
    out[:h] = np.nan; out[len(out) - h:] = np.nan  # a one-sided window would shift the value and fake an acceleration
    return out


def _rate(x, frames, fps=FPS, lag=3, breaks=None):
    """Centred finite difference over +-lag frames where the sample lag before and the sample lag after lie in the same
    run (_run_ids: consecutive frame numbers, no frame of `breaks` in between); nan elsewhere, so no difference is taken
    across a hole in the track or a new registration."""
    out = np.full(len(x), np.nan)
    if len(x) > 2 * lag:
        run = _run_ids(frames, breaks)
        d = (x[2 * lag:] - x[:-2 * lag]) / (2 * lag / fps)
        out[lag:-lag] = np.where(run[2 * lag:] == run[:-2 * lag], d, np.nan)
    return out


def _turn_rate(vx, vy, frames, fps=FPS, lag=5, breaks=None, piece=None):
    """Rate of change of the direction of travel (rad/s) over +-lag frames: the sum of the 2 * lag frame-to-frame changes of
    the heading, each taken the short way round. nan where any of the 2 * lag + 1 samples has no velocity or lies in
    another run (_run_ids). A sample without velocity has no heading: giving it one (0 was used before) made a player
    running straight read hundreds of degrees per second on the first and last `lag` speed samples of every run."""
    out = np.full(len(vx), np.nan)
    if len(vx) > 2 * lag:
        step = np.diff(np.arctan2(vy, vx)); step = (step + np.pi) % (2 * np.pi) - np.pi
        step[np.diff(_run_ids(frames, breaks) if piece is None else np.asarray(piece)) != 0] = np.nan  # piece = an own run number per sample
        out[lag:-lag] = np.convolve(step, np.ones(2 * lag), "valid") / (2 * lag / fps)
    return out


_court = functools.lru_cache(maxsize=1)(court.court_block)  # the court block is read from yaml once, not per track


def ground_point(boxes: np.ndarray, kp: np.ndarray | None = None, conf: np.ndarray | None = None, frames: np.ndarray | None = None,
                 min_conf: float = ANKLE_MIN_CONF, window: int = 45) -> tuple[np.ndarray, np.ndarray]:
    """Image point (T, 2) where one track meets the floor, and its source per frame (GP_ANKLE, GP_BOX_OFFSET or GP_BOX).
    Decision 01: the midpoint of the two ankles where both are confident; elsewhere the box bottom centre moved by this
    track's running box-minus-ankle offset, so the point does not jump when the ankles drop out; the box bottom alone for
    a track that never shows both ankles (or has no pose). The offset is kept in box heights, so it follows the zoom: it is
    the median over the ankle frames within +-window frames, or over the whole track when none is that close.
    boxes (T, 4) xyxy; kp (T, 17, 2) pixels and conf (T, 17), nan or low confidence where no pose; frames (T,) frame numbers."""
    boxes = np.asarray(boxes, float); T = len(boxes); h = np.maximum(boxes[:, 3] - boxes[:, 1], 1e-6)
    box = np.stack([(boxes[:, 0] + boxes[:, 2]) / 2, boxes[:, 3]], 1); src = np.full(T, GP_BOX)
    if kp is None:
        return box, src
    an = np.asarray(kp, float)[:, [L_AN, R_AN]]
    good = np.isfinite(an).all((1, 2)) if conf is None else np.isfinite(an).all((1, 2)) & (np.asarray(conf)[:, [L_AN, R_AN]] >= min_conf).all(1)
    if not good.any():
        return box, src
    out = box.copy(); out[good] = an[good].mean(1); src[good] = GP_ANKLE
    off = (box[good] - out[good]) / h[good, None]; whole = np.median(off, 0)
    t = np.arange(T) if frames is None else np.asarray(frames); tg = t[good]
    for i in np.flatnonzero(~good):
        near = np.abs(tg - t[i]) <= window
        out[i] = box[i] - (np.median(off[near], 0) if near.any() else whole) * h[i]; src[i] = GP_BOX_OFFSET
    return out, src


def court_ground_point(frames: np.ndarray, boxes: np.ndarray, Hs, reg_ok, kp: np.ndarray | None = None, conf: np.ndarray | None = None,
                       variant: str = GROUND_VARIANT) -> dict:
    """The ground point of one track as msu_alpha.vision.ground defines it (the one definition): {"px": image point (T, 2),
    "src": its source per frame (GP_ANKLE, GP_BOX_OFFSET, GP_BOX), "xy": court metres (T, 2), "H": the court->image
    homography of every sample (T, 3, 3)}. xy and H are nan on frames that are not registered; xy is also nan where the
    point lands more than FLOOR_MARGIN_M outside the floor. Hs[f] = homography of frame f (array or dict); reg_ok = set of
    registered frames. variant: "ankle_fallback" (what the catalogue uses), "box" or "ankle" (ground.VARIANTS)."""
    from . import ground  # at call time: ground imports this module
    frames = np.asarray(frames); T = len(frames)
    m = np.fromiter((f in reg_ok for f in frames.tolist()), bool, T); Hf = np.full((T, 3, 3), np.nan)
    if m.any():
        Hf[m] = np.stack([Hs[f] for f in frames[m]])
    px, src = ground.ground_points(np.asarray(boxes, float), kp, conf, frames)[variant]
    xy = ground.to_court(Hf, px); c = _court()
    with np.errstate(invalid="ignore"):
        inside = (np.abs(xy[:, 0]) <= c["sideline_x_m"] + FLOOR_MARGIN_M) & (xy[:, 1] >= c["end_line_y_m"] - FLOOR_MARGIN_M) & (xy[:, 1] <= c["far_end_line_y_m"] + FLOOR_MARGIN_M)
    xy[~inside] = np.nan
    return {"px": px, "src": src, "xy": xy, "H": Hf}


def court_positions(frames: np.ndarray, boxes: np.ndarray, Hs, reg_ok, kp: np.ndarray | None = None, conf: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Unsmoothed court position (T, 2) of one track's ground point, nan on frames that are not registered or where the
    point falls more than 1.5 m outside the floor (a registration or box error, not a position), and the ground-point source (T,).
    Hs[f] = court->image homography of frame f; reg_ok = set of registered frames. The point is court_ground_point's."""
    g = court_ground_point(frames, boxes, Hs, reg_ok, kp, conf)
    return g["xy"], g["src"]


def court_kinematics(frames: np.ndarray, xy: np.ndarray, smoother: str | None = None, fps: float = FPS, breaks=None, R=None, rts: dict | None = None) -> dict:
    """Smoothed position, velocity and acceleration of one track's court path xy (T, 2; nan where there is no position).
    Returns x, y, vx, vy, speed (m/s), accel_t (rate of change of speed, m/s^2), accel_abs (size of the acceleration vector)
    and piece (T,): the number of the stretch every sample was smoothed in. Nothing is smoothed or differenced across a
    hole in the frame numbers or a frame of `breaks` (_runs).
    smoother "moving_average": centred averages and differences (MA_SPEED for position and speed, MA_ACCEL for acceleration);
    the first and last 12 samples of a run have no speed and 31 no acceleration.
    smoother "rts": the forward-backward Kalman smoother of msu_alpha.vision.kinematics with RTS_MODEL, RTS_Q (or the
    model and q of `rts`), run on every piece of a run (pieces end at a missing position and at a single-frame step
    above RTS_MAX_STEP_M; pieces under RTS_MIN_LEN samples get no value). Every sample of a piece gets a value, the
    first and last included, where the estimate leans on one side only and is less certain. R = measurement covariance per
    sample ((T, 2, 2), a (T,) variance or a scalar, in m^2); nan there makes the sample a missing measurement.
    accel_t under "rts" is kinematics.tangential_accel (scaled down below 0.2 m/s, where the direction of travel is noise)."""
    smoother = DEFAULT_SMOOTHER if smoother is None else smoother
    frames = np.asarray(frames); xy = np.asarray(xy, float)
    if smoother == "moving_average":
        (ks, ls), (ka, la) = MA_SPEED, MA_ACCEL
        xs, ys = _smooth(xy[:, 0], ks, frames, breaks), _smooth(xy[:, 1], ks, frames, breaks)
        vx, vy = _rate(xs, frames, fps, ls, breaks), _rate(ys, frames, fps, ls, breaks)
        xa, ya = _smooth(xy[:, 0], ka, frames, breaks), _smooth(xy[:, 1], ka, frames, breaks)
        vxa, vya = _rate(xa, frames, fps, la, breaks), _rate(ya, frames, fps, la, breaks)
        ax, ay = _rate(vxa, frames, fps, la, breaks), _rate(vya, frames, fps, la, breaks)
        return {"x": xs, "y": ys, "vx": vx, "vy": vy, "speed": np.hypot(vx, vy), "accel_t": _rate(np.hypot(vxa, vya), frames, fps, la, breaks),
                "accel_abs": np.hypot(ax, ay), "piece": _run_ids(frames, breaks)}
    if smoother != "rts":
        raise ValueError(f"smoother must be one of {SMOOTHERS}, got {smoother!r}")
    from . import kinematics as kin
    cfg = {"model": RTS_MODEL, "q": RTS_Q} | {k: v for k, v in (rts or {}).items() if k in ("model", "q")}
    T = len(frames); out = {k: np.full(T, np.nan) for k in ("x", "y", "vx", "vy", "speed", "accel_t", "accel_abs")}; piece = np.full(T, -1); n = 0
    Rm = kin._noise(0.01 if R is None else R, (T,))
    for r in _runs(frames, breaks):
        k = kin.smooth_track(frames[r], xy[r], Rm[r], fps, cfg["model"], cfg["q"], RTS_MAX_STEP_M, RTS_MIN_LEN)
        for dst, src in (("x", "x_m"), ("y", "y_m"), ("vx", "vx"), ("vy", "vy"), ("speed", "speed_mps"), ("accel_t", "accel_mps2")):
            out[dst][r] = k[src]
        out["accel_abs"][r] = np.hypot(k["ax"], k["ay"])
        piece[r] = np.where(k["segment"] >= 0, k["segment"] + n, -1); n += int(k["segment"].max()) + 1
    # samples outside every piece get a number of their own, so no difference is ever taken through them
    piece = np.where(piece >= 0, piece, n + np.arange(T))
    return out | {"piece": piece}


SHARED_POSE_MAX = 0.05  # median joint distance of two tracks' poses, in heights of the smaller box, under which they are one skeleton


def shared_poses(tracks: dict, poses: dict, max_dist: float = SHARED_POSE_MAX, min_joints: int = 6) -> dict:
    """{track id: (T,) bool}: frames in which this track's pose is also the pose of another track of the same frame.
    tracks = {id: (frames (T,), boxes (T, 4))}; poses = {id: (kp (T, 17, 2), conf (T, 17))} in the order of the track's frames.
    A top-down pose model is run once per box; where two boxes overlap (one player in front of another) it can return
    the SAME body for both. Two poses count as one skeleton when the median distance between their body joints (the 12
    of BODY; at least min_joints finite in both) is under max_dist heights of the smaller box. On training clip G30 the
    pair-frames with overlapping boxes pile up under 0.03 (577) and thin out to a floor of about 14 per 0.01 between 0.05
    and 0.15 before the bulk of separate bodies (over 0.15): 0.05 sits where that floor begins. It is not a clean gap:
    76 pair-frames lie between 0.03 and 0.05 (counted as shared) and 70 between 0.05 and 0.1 (kept); the run reports the
    count at 0.03 and at 0.1 beside the one used. Whose body it is cannot be told from the keypoints, so the frame is
    marked for both tracks (see without_shared_poses)."""
    at: dict = {}
    for t, (frames, boxes) in tracks.items():
        if t in poses:
            for i, f in enumerate(np.asarray(frames).tolist()):
                at.setdefault(f, []).append((t, i))
    out = {t: np.zeros(len(tracks[t][0]), bool) for t in poses}
    for L in at.values():
        if len(L) < 2:
            continue
        K = np.array([poses[t][0][i, BODY] for t, i in L], float); h = np.array([tracks[t][1][i][3] - tracks[t][1][i][1] for t, i in L], float)
        d = np.linalg.norm(K[:, None] - K[None], axis=3); n = np.isfinite(d).sum(2)
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(d, axis=2) / np.maximum(np.minimum(h[:, None], h[None]), 1e-6)
        same = (n >= min_joints) & (med < max_dist); np.fill_diagonal(same, False)
        for j in np.flatnonzero(same.any(1)):
            t, i = L[j]; out[t][i] = True
    return out


def without_shared_poses(poses: dict, shared: dict) -> dict:
    """The poses with every shared frame (shared_poses) emptied: keypoints nan, confidences 0. Such a frame then has no
    pose value, and its ground point falls back from the ankles to the box moved by the track's own ankle offset
    (ground_point), so two tracks no longer stand on one pair of ankles."""
    out = {}
    for t, (kp, conf) in poses.items():
        m = shared.get(t)
        if m is None or not m.any():
            out[t] = (kp, conf); continue
        kp, conf = np.array(kp, float), np.array(conf, float); kp[m] = np.nan; conf[m] = 0.0; out[t] = (kp, conf)
    return out


def registration_steps(Hs, reg_ok, cam, points) -> list[tuple[int, int, float]]:
    """How far the court registration moves the floor between one registered frame and the next, beyond what the camera did.
    Hs[f] = court->image homography; reg_ok = registered frames; cam[f] = the six numbers of the 2x3 affine that carries
    image points of frame f - 1 to frame f (camera motion, measured on the image alone; nan where unknown);
    points (n, 2) = image points on the floor. For every registered frame f with an earlier registered frame g, the
    points are carried from g to f by the chained camera motion and read as court positions in both frames.
    Returns (f, g, step) with step = median court distance (m) between the two readings; pairs with an unknown camera
    motion in between are left out. A registration that is continuous in time gives a step near 0; a registration that
    was found anew on a different part of the floor gives the size of its jump. No truth is involved: a step says that
    the two frames disagree, not which of them is right."""
    reg = sorted(int(f) for f in reg_ok); pts = np.hstack([np.asarray(points, float), np.ones((len(points), 1))]); out = []
    court_of = lambda f, p: (lambda q: q[:, :2] / q[:, 2:3])(p @ np.linalg.inv(Hs[f]).T)
    for g, f in zip(reg[:-1], reg[1:]):
        p = pts
        for k in range(g + 1, f + 1):
            a = np.asarray(cam[k], float)
            if not np.isfinite(a).all():
                p = None; break
            p = np.hstack([p @ a.reshape(2, 3).T, np.ones((len(p), 1))])
        if p is not None:
            out.append((f, g, float(np.median(np.hypot(*(court_of(f, p) - court_of(g, pts)).T)))))
    return out


def box_iou(a, b) -> np.ndarray:
    """Intersection over union of boxes a (n, 4) and b (n, 4), xyxy, row by row; 0 where the union is empty."""
    a, b = np.asarray(a, float).reshape(-1, 4), np.asarray(b, float).reshape(-1, 4)
    inter = np.clip(np.minimum(a[:, 2], b[:, 2]) - np.maximum(a[:, 0], b[:, 0]), 0, None) * np.clip(np.minimum(a[:, 3], b[:, 3]) - np.maximum(a[:, 1], b[:, 1]), 0, None)
    union = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - inter
    with np.errstate(all="ignore"):
        return np.where(union > 0, inter / union, 0.0)


def nearest_other(frames, xs, ys, others: dict) -> tuple[np.ndarray, np.ndarray]:
    """For every frame of one track at position (xs, ys): the id of the closest other tracked player (-1 where there is
    none) and the distance to it (nan there), both (T,). The same neighbour and distance as nearest_player_m of
    court_signals. others as in court_signals ('_own' = own id)."""
    own = others.get("_own"); ids_out = np.full(len(frames), -1, int); dist = np.full(len(frames), np.nan)
    for i, f in enumerate(np.asarray(frames).tolist()):
        if not np.isfinite(xs[i]) or f not in others:
            continue
        ids, pos = others[f][:2]; m = (ids != own) & np.isfinite(pos[:, 0])
        if m.any():
            d = np.hypot(pos[m, 0] - xs[i], pos[m, 1] - ys[i]); k = int(np.argmin(d)); ids_out[i] = int(ids[m][k]); dist[i] = float(d[k])
    return ids_out, dist


def closing_to_nearest(frames, xs, ys, others: dict, near, breaks=None, fps: float = FPS) -> np.ndarray:
    """(T,) closing speed (m/s, positive = closing) of one track at (xs, ys) towards the track near[i] that is the closest at
    sample i (nan = nobody). Each value follows that ONE track: its distance, average of 9, difference over +-3, so it reads
    samples i - 7 .. i + 7. Beside a missing position of that track the average is the straight line of _smooth (the distance to
    ONE player does not step); nothing is read across the end of a run (_runs).
    The distance to WHOEVER is closest was differentiated before; it steps when a third track appears, ends or loses its
    position. On synthetic paths with the tracks, gaps and standing jitter of G30 (seeds not used for the choice) the error
    against the speed towards the truly closest tracked player was 3.3 m/s root mean square (6.1 for the closest opponent) and is
    0.7 (0.6). It loses 11 % of the old values there (12) and 9 % on G30 (8), within the 20 % allowed beforehand, and gains
    about as many. Leaving out every value beside a missing position is no more accurate and loses a quarter of them."""
    frames = np.asarray(frames); near = np.asarray(near, float); out = np.full(len(frames), np.nan)
    at = [i for i, f in enumerate(frames.tolist()) if f in others]; want = np.unique(near[np.isfinite(near)])
    if not at or not len(want):
        return out
    ids, pos = (np.concatenate([np.asarray(others[frames[i]][k]) for i in at]) for k in (0, 1)); row = np.repeat(at, [len(others[frames[i]][0]) for i in at])
    d = np.hypot(pos[:, 0] - np.asarray(xs)[row], pos[:, 1] - np.asarray(ys)[row])
    for t in want:
        m = ids == t; x = np.full(len(frames), np.nan); x[row[m]] = d[m]; here = near == t
        out[here] = -_rate(_smooth(x, frames=frames, breaks=breaks), frames, fps, breaks=breaks)[here]
    return out


def overlap_pairs(tracks: dict, min_iou: float = 0.5, lasting: float = 0.5) -> dict:
    """Are two tracks whose boxes overlap strongly one person boxed twice, or two people passing in front of each other?
    tracks = {id: (frames, boxes)}. For every pair of tracks with at least one common frame at box overlap min_iou or more
    (intersection over union): the share of the SHORTER track's frames spent at that overlap. A second box on one
    person stays on that person, so the share is high (`lasting` or more: counted as a possible duplicate); two people
    crossing overlap for a few frames of much longer tracks. Returns the counts of pairs and of pair-frames, split so,
    and the longest stretch of consecutive frames any pair spends at that overlap (a second box that stays on a person
    for a while and then leaves is not caught by the share of the shorter track, but it is by this).
    A box overlap alone does not say which case a frame is; this only says how the pairs divide."""
    at: dict = {}
    for t, (frames, boxes) in tracks.items():
        for f, b in zip(np.asarray(frames).tolist(), np.asarray(boxes, float)):
            at.setdefault(f, []).append((t, b))
    n: dict = {}; seen: dict = {}
    for f, L in at.items():
        for i in range(len(L) - 1):
            io = box_iou(np.tile(L[i][1], (len(L) - i - 1, 1)), np.array([b for _, b in L[i + 1:]]))
            for k in np.flatnonzero(io >= min_iou):
                key = (L[i][0], L[i + 1 + k][0]); n[key] = n.get(key, 0) + 1; seen.setdefault(key, []).append(f)
    dup = {k: v for k, v in n.items() if v / min(len(tracks[k[0]][0]), len(tracks[k[1]][0])) >= lasting}
    longest = max((int(np.diff(np.flatnonzero(np.r_[True, np.diff(np.sort(fs)) != 1, True])).max()) for fs in seen.values()), default=None)
    return {"min_iou": min_iou, "lasting_share_of_the_shorter_track": lasting, "pairs": len(n), "pair_frames": int(sum(n.values())),
            "longest_unbroken_overlap_of_any_pair_frames": longest,
            "possible_duplicate_pairs": len(dup), "possible_duplicate_pair_frames": int(sum(dup.values())),
            "longest_shorter_track_of_a_possible_duplicate_frames": max((min(len(tracks[a][0]), len(tracks[b][0])) for a, b in dup), default=None),
            "passing_pairs": len(n) - len(dup), "passing_pair_frames": int(sum(n.values()) - sum(dup.values()))}


def standing_transfer(blocks: list, segments: list[dict], Hs, reg_ok, draws: int = 50, seed: int = 0, boot: int = 200, smoother: str | None = None) -> dict:
    """Decision 04, test 2: does jitter measured on ONE clip predict what standing people read on ANOTHER?
    blocks = residual series of the fitting clip, in box heights (param_error.still_segments(...)['res'] of that clip);
    segments, Hs, reg_ok = the standing segments (param_error.still_segments) and registration of the test clip.
    The fitting clip's jitter is replayed, `draws` times, on the trend path of every standing segment of the test clip,
    and the speed court_signals then reports is compared with the speed it reports on the segment as observed.
    Returns the two 95th percentiles (m/s), their ratio, a 95% interval from redrawing whole test segments (the fitting
    blocks are held fixed, so the interval leaves out how well the fitting clip is known; with a handful of segments a
    redraw interval is too narrow), the smallest and largest ratio when one test segment is left out, and `met`: ratio
    within 0.67 to 1.5 (None without a ratio). No truth is involved: both sides are readings of people chosen as standing."""
    from . import param_error as pe  # at call time: param_error imports this module
    rng = np.random.default_rng(seed); obs, sim = [], []

    def sp(frames, boxes):
        v = court_signals(frames, boxes, Hs, reg_ok, smoother=smoother)["speed_mps"]
        return v[np.isfinite(v)]

    for s in segments:
        base = pe._boxes_at(s["trend"], s["frames"], s["boxes"], Hs)
        obs.append(sp(s["frames"], pe._shift(base, s["res"])))
        sim.append(np.concatenate([sp(s["frames"], pe._shift(base, pe.noise(blocks, len(s["frames"]), rng))) for _ in range(draws)]))
    out = {"fit_blocks": len(blocks), "fit_frames": int(sum(len(b) for b in blocks)), "segments": len(segments), "frames": int(sum(len(s["frames"]) for s in segments)),
           "draws": draws, "bounds": [0.67, 1.5]}
    if not obs or not len(np.concatenate(obs)) or not len(np.concatenate(sim)):
        return out | {"observed_p95_mps": None, "predicted_p95_mps": None, "ratio": None, "met": None}
    o, p = float(np.percentile(np.concatenate(obs), 95)), float(np.percentile(np.concatenate(sim), 95)); bt = []
    for _ in range(boot):
        i = rng.integers(0, len(obs), len(obs)); bo = np.concatenate([obs[k] for k in i]); bs = np.concatenate([sim[k] for k in i])
        if len(bo) and len(bs) and np.percentile(bo, 95) > 0:
            bt.append([np.percentile(bo, 95), np.percentile(bs, 95), np.percentile(bs, 95) / np.percentile(bo, 95)])
    lo, hi = np.percentile(np.array(bt), [2.5, 97.5], axis=0) if bt else np.full((2, 3), np.nan); iv = lambda j: [round(float(lo[j]), 3), round(float(hi[j]), 3)]
    ratio = p / o if o > 0 else None
    cat = lambda L, skip: np.concatenate([v for k, v in enumerate(L) if k != skip])
    loo = [float(np.percentile(cat(sim, i), 95) / np.percentile(cat(obs, i), 95)) for i in range(len(obs))
           if len(obs) > 1 and len(cat(obs, i)) and len(cat(sim, i)) and np.percentile(cat(obs, i), 95) > 0]
    return out | {"observed_p95_mps": round(o, 3), "predicted_p95_mps": round(p, 3), "ratio": None if ratio is None else round(ratio, 3),
                  "met": None if ratio is None else bool(0.67 <= ratio <= 1.5),
                  "ratio_leaving_one_test_segment_out": [round(min(loo), 3), round(max(loo), 3)] if loo else None,
                  "interval_95": {"observed_p95_mps": iv(0), "predicted_p95_mps": iv(1), "ratio": iv(2), "how": f"{boot} redraws of whole standing segments of the test clip; the fitting clip's jitter held fixed"},
                  "interval_inside_bounds": bool(0.67 <= lo[2] and hi[2] <= 1.5) if bt else None}


# samples on either side of a value that the moving average reads for it, per kind of value (the closing speeds: average of 9 and
# difference over +-3 of a distance between positions that are themselves smoothed)
FILL_WINDOWS = {"position": MA_SPEED[0] // 2, "speed": MA_SPEED[0] // 2 + MA_SPEED[1], "turn": MA_SPEED[0] // 2 + MA_SPEED[1] + 5,
                "accel": MA_ACCEL[0] // 2 + 2 * MA_ACCEL[1], "closing": MA_SPEED[0] // 2 + 9 // 2 + 3}


def court_signals(frames: np.ndarray, boxes: np.ndarray, Hs, reg_ok, others: dict | None = None, fps: float = FPS, teams: dict | None = None,
                  kp: np.ndarray | None = None, conf: np.ndarray | None = None, breaks=None, smoother: str | None = None, rts: dict | None = None) -> dict:
    """Signals of groups box, court, relation and team for one track.
    frames (T,), boxes (T, 4) xyxy; Hs[f] = court->image homography of frame f; reg_ok = set of registered frames;
    others[f] = (ids (n,), court positions (n, 2)) of all tracked players in frame f, own id included; own_id via others['_own'].
    teams = {track id: "team_a" | "team_b" | anything else}; team signals stay nan for a track that is in neither team.
    kp (T, 17, 2), conf (T, 17): the track's poses, if any; they move the ground point from the box bottom to the ankles (ground_point).
    breaks = frames at which the court registration was found anew (registration_steps), if known; when not given they
    are read from reg_ok where that is a Registered.
    smoother = "moving_average" or "rts" (court_kinematics; default DEFAULT_SMOOTHER); rts = {"model", "q", "sigma_px"} to
    read another setting than the frozen one (comparisons only). The ground point is court_ground_point's in both.
    Every smoothing and every difference stays inside one run of the track (_run_ids): consecutive frame numbers with no
    frame of `breaks` in between. With the moving average the 7 samples either side of a hole or a break therefore have no
    position (12 no speed, 31 no acceleration), like the ends of the track; with "rts" every sample of a piece has a value.
    The two closing speeds are rates of the distance to ONE other player, the closest at that sample (closing_to_nearest), and
    keep their own short moving average in both.
    Beside a missing sample the moving average reads a straight line through the samples there are (_smooth, gaps="line").
    Filled cameras (reg_ok a Registered with `filled`; moving average only): every rate whose window (FILL_WINDOWS) holds a
    filled frame and under half measured ones (a measured camera and a position of this person) has no value. The result then also has one flag per sample and window, true
    where the value reads a filled camera: "uses_filled" for the speed (and moving_fast, standing), "uses_filled_accel",
    "uses_filled_turn", "uses_filled_closing", and "uses_filled_position" for x_m, y_m and everything read from them alone.
    Without a filled frame there are no such keys and every value is what it was."""
    T = len(frames); nan = np.full(T, np.nan); S = {}
    breaks = getattr(reg_ok, "breaks", None) if breaks is None else breaks
    w, h = boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]
    S["box_height_px"], S["box_aspect"], S["box_foot_y_px"] = h, w / np.maximum(h, 1e-6), boxes[:, 3].astype(float)
    g = court_ground_point(frames, boxes, Hs, reg_ok, kp, conf); xy = g["xy"]
    c = _court(); sx, e0, e1 = c["sideline_x_m"], c["end_line_y_m"], c["far_end_line_y_m"]
    lw, ft, arc, far_rim = c["lane_half_width_m"], c["free_throw_line_far_edge_y_m"], c["three_point_arc_m"], 2 * c["division_line_centre_y_m"]
    smoother = DEFAULT_SMOOTHER if smoother is None else smoother; R = None
    if smoother == "rts":
        # every sample is weighted by what a pixel is worth on the floor at its ground point (far from the camera = less trusted)
        from . import ground
        J = ground.court_jacobian(g["H"], g["px"]); R = float((rts or {}).get("sigma_px", RTS_SIGMA_PX)) ** 2 * J @ np.swapaxes(J, 1, 2)
    k = court_kinematics(frames, xy, smoother, fps, breaks, R, rts); few = None
    if getattr(reg_ok, "filled", None):
        if smoother != "moving_average":
            raise ValueError("filled cameras are read with the moving average only: the bridge was adopted for its speed window, and a value of 'rts' leans on its whole piece")
        has = np.isfinite(xy).all(1); flags = {n: filled_windows(frames, reg_ok, half, breaks, has) for n, half in FILL_WINDOWS.items()}; few = {n: v[1] for n, v in flags.items()}
        for n, kind in (("vx", "speed"), ("vy", "speed"), ("speed", "speed"), ("accel_t", "accel"), ("accel_abs", "accel")):
            k[n][few[kind]] = np.nan
        S.update({"uses_filled" if n == "speed" else "uses_filled_" + n: v[0] for n, v in flags.items()})
    xs, ys, vx, vy, speed = k["x"], k["y"], k["vx"], k["vy"], k["speed"]
    turn = np.degrees(_turn_rate(vx, vy, frames, fps, 5, breaks, k["piece"])); turn[~(speed > 1.5)] = np.nan
    if few:
        turn[few["turn"]] = np.nan
    dn, df = np.hypot(xs, ys), np.hypot(xs, ys - far_rim)
    dc = np.fmin(dn, df); dside = sx - np.abs(xs); dbase = np.fmin(ys - e0, e1 - ys)
    fin = np.isfinite(xs)
    def flag(cond):
        out = np.where(cond, 1.0, 0.0); out[~fin] = np.nan; return out
    paint = (np.abs(xs) <= lw) & (((ys >= e0) & (ys <= ft)) | ((ys <= e1) & (ys >= far_rim - ft)))
    S.update(x_m=xs, y_m=ys, speed_mps=speed, accel_mps2=k["accel_t"], accel_abs_mps2=k["accel_abs"], turn_rate_dps=turn,
             dist_near_rim_m=dn, dist_far_rim_m=df, dist_closest_rim_m=dc, dist_sideline_m=dside, dist_baseline_m=dbase,
             in_paint=flag(paint), beyond_arc=flag(dc > arc), in_corner=flag((dbase < 4.5) & (dside < 2.0)))
    S["moving_fast"] = np.where(np.isfinite(speed), (speed > 5.0).astype(float), np.nan)
    S["standing"] = np.where(np.isfinite(speed), (speed < 0.5).astype(float), np.nan)
    for k in ("nearest_player_m", "second_nearest_player_m", "players_within_2m", "players_within_4m", "mean_dist_others_m", "dist_group_centre_m"):
        S[k] = nan.copy()
    if others is not None:
        own = others.get("_own"); near = nan.copy()
        for i, f in enumerate(frames):
            if not np.isfinite(xs[i]) or f not in others:
                continue
            ids, pos = others[f][:2]
            m = (ids != own) & np.isfinite(pos[:, 0])
            if m.sum() < 1:
                continue
            d = np.hypot(pos[m, 0] - xs[i], pos[m, 1] - ys[i]); near[i] = ids[m][np.argmin(d)]; d = np.sort(d)
            S["nearest_player_m"][i] = d[0]; S["second_nearest_player_m"][i] = d[1] if len(d) > 1 else np.nan
            S["players_within_2m"][i] = float((d < 2).sum()); S["players_within_4m"][i] = float((d < 4).sum())
            S["mean_dist_others_m"][i] = d.mean()
            cen = np.vstack([pos[m], [[xs[i], ys[i]]]]).mean(0); S["dist_group_centre_m"][i] = float(np.hypot(xs[i] - cen[0], ys[i] - cen[1]))
    S["closing_speed_nearest_mps"] = nan.copy() if others is None else closing_to_nearest(frames, xs, ys, others, near, breaks, fps)
    TK = ("nearest_opponent_m", "nearest_teammate_m", "opponents_within_2m", "opponents_within_4m", "teammates_within_4m", "dist_own_team_centre_m", "own_team_spread_m", "opp_team_spread_m")
    for k in TK:
        S[k] = nan.copy()
    own = others.get("_own") if others is not None else None
    mine = teams.get(own) if teams else None; near = nan.copy()
    if mine in ("team_a", "team_b"):
        for i, f in enumerate(frames):
            if not np.isfinite(xs[i]) or f not in others:
                continue
            ids, pos = others[f][:2]
            grp = np.array([teams.get(int(t)) for t in ids]); fin_o = np.isfinite(pos[:, 0]); me = np.array([xs[i], ys[i]])
            rival = fin_o & (grp != mine) & np.isin(grp, ("team_a", "team_b")); opp = pos[rival]; mates = pos[fin_o & (grp == mine) & (ids != own)]
            if len(opp):
                d = np.hypot(opp[:, 0] - me[0], opp[:, 1] - me[1]); S["nearest_opponent_m"][i] = d.min(); near[i] = ids[rival][np.argmin(d)]
                S["opponents_within_2m"][i] = float((d < 2).sum()); S["opponents_within_4m"][i] = float((d < 4).sum())
                if len(opp) >= 3:
                    S["opp_team_spread_m"][i] = float(np.hypot(*(opp - opp.mean(0)).T).mean())
            if len(mates):
                d = np.hypot(mates[:, 0] - me[0], mates[:, 1] - me[1]); S["nearest_teammate_m"][i] = d.min(); S["teammates_within_4m"][i] = float((d < 4).sum())
                if len(mates) >= 2:
                    team = np.vstack([mates, me]); cen = team.mean(0)
                    S["dist_own_team_centre_m"][i] = float(np.hypot(*(me - cen))); S["own_team_spread_m"][i] = float(np.hypot(*(team - cen).T).mean())
    S["closing_speed_nearest_opponent_mps"] = closing_to_nearest(frames, xs, ys, others or {}, near, breaks, fps)
    if few:
        for k in ("closing_speed_nearest_mps", "closing_speed_nearest_opponent_mps"):
            S[k][few["closing"]] = np.nan
    return S


# ---- bridged camera gaps (tools/vision/ptz_to_h.py --bridge, decision record 02): read beside the measured-only values, never in their place
MOTION = {"speed_mps": "uses_filled", "accel_mps2": "uses_filled_accel", "accel_abs_mps2": "uses_filled_accel", "turn_rate_dps": "uses_filled_turn",
          "moving_fast": "uses_filled", "standing": "uses_filled"}   # the signals read with fills, and the flag of each: the bridge was adopted for speeds only


def measured_rows(record: dict, who: str = "--H-rows") -> list:
    """The rows of a register_rows.json. A bridged_rows.json, or any row with the status "filled", is refused: a reader that
    takes every status but "none" for a registered frame would count a camera nobody measured."""
    rows = record["rows"]
    if "limit_frames" in record or any(isinstance(r, dict) or r[1] == "filled" for r in rows):
        raise ValueError(f"{who}: this file holds bridged (filled) cameras; it is not a list of registered frames. Give register_rows.json here; only the --bridged-* options read bridged_rows.json")
    return rows


def bridged_frames(record: dict, H, reg_rows=None, H_measured=None) -> Registered:
    """The Registered of one bridged_rows.json and its H_bridged.npy: measured and filled frames, the filled ones named, and the
    breaks that are left. Refused (ValueError) unless every frame has a homography exactly where it has a camera and no filled
    frame says accepted, and every fill is at most limit_frames long between two measured frames; with reg_rows and H_measured (register_rows.json and H_per_frame.npy of the same clip) also unless
    the measured frames are the registered ones with the same homographies to the last bit."""
    rows, H = record.get("rows", []), np.asarray(H)
    if "limit_frames" not in record or "breaks" not in record or not all(isinstance(r, dict) and r.get("camera_source") in ("measured", "filled", None) for r in rows):
        raise ValueError("not a bridged_rows.json")
    at = {s: {r["frame"] for r in rows if r["camera_source"] == s} for s in ("measured", "filled")}; has = at["measured"] | at["filled"]
    if [r["frame"] for r in rows] != list(range(len(H))) or set(np.flatnonzero(np.isfinite(H).all((1, 2))).tolist()) != has:
        raise ValueError("bridged_rows.json and H_bridged.npy do not belong together: a frame has a camera in one and none in the other")
    if any(r["accepted"] for r in rows if r["camera_source"] == "filled"):
        raise ValueError("bridged_rows.json calls a filled camera accepted")
    for r in _runs(sorted(at["filled"])):   # a fill is a short gap between two measured cameras, whoever wrote the file
        a, b = (sorted(at["filled"])[r][k] for k in (0, -1))
        if b - a + 1 > record["limit_frames"] or not {a - 1, b + 1} <= at["measured"]:
            raise ValueError("bridged_rows.json fills more than limit_frames in a row, or a gap without a measured camera on both sides")
    if reg_rows is not None:   # a new piece goes away only where the gap before it was filled; one dropped at a jump would let a speed run across it
        ok = {r[0] for r in reg_rows if r[1] in ("flow", "search")}; i = sorted(ok); Hm = np.asarray(H_measured); new = {r[0] for r in reg_rows if r[1] == "search" and r[0] - 1 not in at["filled"]}
        if ok != at["measured"] or len(Hm) != len(H) or not np.array_equal(Hm[i], H[i]) or set(record["breaks"]) != new:
            raise ValueError("the bridged files are not of the same registration as --H and --H-rows: the measured frames, their homographies or their new pieces differ")
    return Registered(has, record["breaks"], at["filled"])


def read_with_fills(tracks: dict, poses: dict, Hs, reg_ok, all_tracks: dict, Hb, bridged: Registered, ids=None) -> dict:
    """Both readings of the MOTION signals of every track of ids: {id: {"frames": every frame with a box, "measured_only":
    (frames, signals), "with_fills": (frames, signals)}}. tracks, poses, Hs, reg_ok = the measured-only inputs, as court_signals
    takes them. all_tracks = the same tracks with their boxes on the frames without a camera too (tracks may hold accepted
    frames only, and then have no box where a gap was filled); refused unless it holds every box of tracks. Filled frames
    have no pose of their own when the poses were made on tracks: their ground point is the box moved by the track's ankle offset."""
    out = {}
    for t in tracks if ids is None else ids:
        frames, boxes = tracks[t]; fa, ba = all_tracks.get(t, (np.array([], int), np.zeros((0, 4)))); at = np.searchsorted(fa, frames)
        if len(fa) < len(frames) or not np.array_equal(fa[np.minimum(at, len(fa) - 1)], frames) or not np.array_equal(ba[at], boxes):
            raise ValueError(f"the tracks for the bridged reading do not hold every box of track {t}: they are of another run than --tracks")
        own = np.zeros(len(fa), bool); own[at] = True; keep = own | np.array([f in bridged for f in fa.tolist()], bool); fr = fa[keep]; kp = cf = None
        if t in poses:
            kp = np.full((len(fr), 17, 2), np.nan); cf = np.zeros((len(fr), 17)); kp[own[keep]], cf[own[keep]] = poses[t]
        M = court_signals(frames, boxes, Hs, reg_ok, kp=poses[t][0] if t in poses else None, conf=poses[t][1] if t in poses else None)
        W = court_signals(fr, ba[keep], Hb, bridged, kp=kp, conf=cf); none = np.zeros(len(fr), bool)
        out[t] = {"frames": fa, "measured_only": (frames, {s: M[s] for s in MOTION}),
                  "with_fills": (fr, {s: W[s] for s in MOTION} | {f: W.get(f, none) for f in set(MOTION.values())})}
    return out


def fill_coverage(read: dict, bridged: Registered, n_frames: int, limit: int, frames=None) -> dict:
    """What the bridge changes on the tracks of read_with_fills, measured-only and with fills side by side. Counts of track
    frames (over `frames` when given); values that read a filled camera always stand apart from those that do not."""
    inside = lambda f: np.ones(len(f), bool) if frames is None else np.array([x in frames for x in f.tolist()], bool)
    total = int(sum(inside(r["frames"]).sum() for r in read.values())); share = lambda n: round(n / total, 4) if total else None
    here = set(range(n_frames)) if frames is None else set(frames); out = {}
    q = lambda v: {"n": len(v)} | ({"median": round(float(np.median(v)), 3), "p95": round(float(np.percentile(v, 95)), 3), "max": round(float(v.max()), 3)} if len(v) else {})
    for s, flag in MOTION.items():
        if s in FLAG_SIGNALS:
            continue
        only, plain, used = [], [], []; on_fill = lost = 0; worst = 0.0
        for r in read.values():
            (fm, M), (fw, W) = r["measured_only"], r["with_fills"]; m, w = np.isfinite(M[s]) & inside(fm), np.isfinite(W[s]) & inside(fw)
            only.append(M[s][m]); plain.append(W[s][w & ~W[flag]]); used.append(W[s][w & W[flag]]); on_fill += sum(f in bridged.filled for f in fw[w].tolist())
            at = np.searchsorted(fw, fm); lost += int((m & ~w[at]).sum()); same = m & w[at] & ~W[flag][at]
            worst = max(worst, float(np.abs(M[s][same] - W[s][at][same]).max(initial=0.0)))
        only, plain, used = (np.abs(np.concatenate(v)) if v else np.array([]) for v in (only, plain, used))
        out[s] = {"measured_only": {"track_frames": len(only), "share": share(len(only))},
                  "with_fills": {"track_frames": len(plain) + len(used), "share": share(len(plain) + len(used)), "of_them_using_no_filled_camera": len(plain),
                                 "of_them_using_a_filled_camera": len(used), "of_them_on_a_filled_frame": on_fill},
                  "size_of_the_values": {"measured_only": q(only), "with_fills_using_no_filled_camera": q(plain), "with_fills_using_a_filled_camera": q(used)},
                  "read_measured_only_but_not_with_fills": lost, "largest_difference_where_no_filled_camera_is_used": round(worst, 6)}
        if s == "speed_mps":
            out[s]["over_10_mps"] = {k: int((v > 10).sum()) for k, v in (("measured_only", only), ("with_fills_using_no_filled_camera", plain), ("with_fills_using_a_filled_camera", used))}
    return {"note": "Camera gaps of at most limit_frames filled with a straight line (decision record 02, bridging). A filled camera is an assumption, not a measurement: it is never counted as registered, "
                    "a value that reads one is counted apart, and a speed, acceleration or turn rate whose window has under half measured frames is left out. Every other block of this file is measured only. No truth is involved.",
            "limit_frames": limit, "clip_frames": {"all": len(here), "measured": len(bridged.measured & here), "filled": len(bridged.filled & here), "without_a_camera": len(here - bridged)},
            "tracks": len(read), "track_frames": total, "track_frames_on_a_filled_camera": int(sum(sum(f in bridged.filled for f in r["frames"][inside(r["frames"])].tolist()) for r in read.values())),
            "signals": out}


def fill_summaries(read: dict) -> dict:
    """PRIVATE, per track: the summaries of the MOTION signals in both readings, and how many speeds stand behind each."""
    pick = lambda S: {k: v for k, v in summarise({s: S[s] for s in MOTION}).items() if k.split("__")[0] in MOTION}; out = {}
    for t, r in read.items():
        M, W = r["measured_only"][1], r["with_fills"][1]; w = np.isfinite(W["speed_mps"])
        out[t] = {"track_frames": int(len(r["frames"])), "speed_frames": {"measured_only": int(np.isfinite(M["speed_mps"]).sum()), "with_fills_using_no_filled_camera": int((w & ~W["uses_filled"]).sum()),
                                                                         "with_fills_using_a_filled_camera": int((w & W["uses_filled"]).sum())}, "measured_only": pick(M), "with_fills": pick(W)}
    return out


POSE_RATES = (("knee_l_deg", "knee_l_rate_dps"), ("knee_r_deg", "knee_r_rate_dps"), ("hip_l_deg", "hip_l_rate_dps"), ("hip_r_deg", "hip_r_rate_dps"),
              ("elbow_l_deg", "elbow_l_rate_dps"), ("elbow_r_deg", "elbow_r_rate_dps"), ("arm_raise_l_deg", "arm_raise_l_rate_dps"),
              ("arm_raise_r_deg", "arm_raise_r_rate_dps"), ("torso_lean_deg", "torso_lean_rate_dps"), ("crouch_ratio", "crouch_rate_ps"))  # signal, its rate


def pose_signals(frames: np.ndarray, kp: np.ndarray, conf: np.ndarray | None = None, min_conf: float = 0.3, fps: float = FPS) -> dict:
    """Signals of groups pose and pose_rate. kp (T, 17, 2) pixels (nan rows where no pose), conf (T, 17). Only the 12 body joints are read.
    A pose rate beside a missing keypoint has no value (_smooth, gaps="drop"): with the missing-keypoint patterns of G30 cut into
    its own complete stretches, a straight line lies farther from the reading with every sample than the one-sided mean does, for
    each of the ten signals (root mean square, 13% on average; its median error is smaller, its tail larger), and the mean is biased."""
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
    for k in ("wrist_l_above_shoulder", "wrist_r_above_shoulder", "wrist_spread_ratio", "stance_width_ratio", "knee_spread_ratio", "crouch_ratio", "torso_leg_ratio"):
        S[k] = np.where(np.isfinite(S[k]), S[k], np.nan)
    S["torso_length_px"], S["leg_length_px"] = torso, leg
    S["knee_asym_deg"], S["elbow_asym_deg"] = S["knee_l_deg"] - S["knee_r_deg"], S["elbow_l_deg"] - S["elbow_r_deg"]
    S["arm_raise_asym_deg"] = S["arm_raise_l_deg"] - S["arm_raise_r_deg"]
    S["pose_conf"] = np.full(len(frames), np.nan) if conf is None else np.where(np.isfinite(K[:, BODY, 0]).any(1), np.asarray(conf, float)[:, BODY].mean(1), np.nan)
    for src, dst in POSE_RATES:
        S[dst] = _rate(_smooth(S[src], 5, frames, gaps="drop"), frames, fps)
    return S


def summarise(signals: dict) -> dict:
    """signal dict -> {parameter name: value or None} for every catalogue parameter; None when its signal has fewer than MIN_SAMPLES finite frames."""
    out = {}; fn = {st: f for st, _, f in STATS}
    for s, *_ in SIGNALS:
        v = signals.get(s)
        v = v[np.isfinite(v)] if v is not None else np.array([])
        for st in stats_for(s):
            out[f"{s}__{st}"] = float(fn[st](v)) if len(v) >= MIN_SAMPLES else None
    return out


GROUP_TITLES = {"box": "Image box", "court": "Court movement (needs court registration)", "relation": "Relation to other tracked players (needs court registration)",
                "team": "Team-aware relations (needs court registration and team labels; teams come from jersey colour, unvalidated)",
                "pose": "Body pose (needs keypoints)", "pose_rate": "Body pose rates (needs keypoints)"}
NOT_YET = ("Offense and defense roles per possession: need the possession's team from play-by-play joined to the team labels.",
           "Labelled-action-window parameters (decision 04): need owner-confirmed windows on a training game. The other two contexts of that decision exist, "
           "defined by msu_alpha.vision.context in sections of their own: team-possession and player-pair parameters.",
           "Ball-related parameters: need a reliable ball track.",
           "Identity-level parameters (per named player): need jersey-number identity (stream C).",
           "Three-dimensional pose and joint loads: no 3D parameter enters before the 3D trial of decision 04.",
           "Event parameters (closeouts, screens, cuts): need owner-confirmed events on training games.",
           "`head_offset_ratio` was removed: it read the nose, a face point.")


CANNOT_SHOW = ("Which smoother is nearer the true speed or acceleration: there is no position truth on any clip, so every number of the comparison is a noise, plausibility or coverage reading.",
               "Lag and flattening: a smoother that reads less on standing people may also flatten a real stop or cut. The standing checks reward heavier smoothing by construction; "
               "the moving average's acceleration spans about 2 s, which is what the simulation counted against it.",
               "Bias shared by both smoothers: a wrong registration, a ground point that is not the foot, a swapped identity.",
               "Whether a value on the samples only the RTS smoother covers (the ends of a piece, short pieces) is usable: its own uncertainty is larger there and no abstention rule is fitted.")


def kinematics_markdown(kin: dict) -> list[str]:
    """The lines of the "Court kinematics" section from the dict of results/vision/kinematics_in_params.json."""
    sm, fit, ch, cf = kin["smoothers"], kin["fit"], kin["choice"], kin.get("confirmation")
    r, ma = sm["rts"], sm["moving_average"]; st, cov, imp = fit["standing"], fit["coverage"], fit["impossible_values"]
    pct = lambda x: "none" if not x else f"{100 * x:.2f}%"
    L = ["## Court kinematics", "",
         f"Positions, speed and acceleration come from one ground point (the `{kin['ground_point']['variant']}` point of `msu_alpha.vision.ground`) through one of two smoothers, "
         f"`court_signals(smoother=...)`. **The default is `{kin['default_in_code']}`.** Both stay inside one run of consecutive frames and never cross a new registration.", "",
         f"- `moving_average`: a {ma['speed_window_and_lag_frames'][0]}-frame average and a difference over +-{ma['speed_window_and_lag_frames'][1]} frames for position and speed, "
         f"{ma['accel_window_and_lag_frames'][0]} and +-{ma['accel_window_and_lag_frames'][1]} (twice) for acceleration. The first and last 12 samples of a run have no speed, 31 no acceleration.",
         f"- `rts`: the forward-backward Kalman smoother of `msu_alpha.vision.kinematics`, model `{r['model']}`, q = {r['q']}, pixel noise {r['sigma_px']} px weighted by what a pixel is worth on the floor at the ground point. "
         f"Settings from `{r['source']}`: the setting chosen in the most tuning conditions of the simulation ({len(r['chosen_in'])} of {r['tuning_conditions']}); the simulation itself froze nothing and no method met its line. "
         "Not tuned on any game clip, but not picked blind either: `results/vision/ground_point_G30.json` had already read all seven simulation settings on the same standing segments. "
         "Every sample of a piece gets a value, the ends included.", ""]
    if st:
        sp, av, at = st["speed_mps"]["p95_on_frames_both_have"], st["accel_vector_mps2"]["p95_on_frames_both_have"], st["accel_tangential_abs_mps2"]["p95_on_frames_both_have"]
        d = lambda x: f"rts {x['rts']} against moving average {x['moving_average']} (difference {x['rts_minus_moving_average']}, 95% interval {x['difference_ci95'][0]} to {x['difference_ci95'][1]}, whole segments redrawn)"
        L += [f"Comparison on {fit['game']} (fitting clip), no truth involved. Standing people: {st['segments']} segments on {st['tracks']} tracks ({st['frames']} frames), picked from the hips by the rule of "
              f"`results/vision/ground_point_{fit['game']}.json`, never from the speed under test. 95th percentile on the frames both smoothers have: speed in m/s {d(sp)}; "
              f"size of the acceleration vector in m/s^2 {d(av)}; rate of change of speed in m/s^2 {d(at)}.", ""]
    L += [f"Beyond the stated limits ({imp['limits']['speed_mps']:g} m/s, {imp['limits']['accel_abs_mps2']:g} m/s^2), each smoother on its own frames: speed "
          f"{pct(imp['rts']['speed_over_limit']['share'])} of {imp['rts']['speed_over_limit']['frames']} frames with rts against {pct(imp['moving_average']['speed_over_limit']['share'])} of {imp['moving_average']['speed_over_limit']['frames']} with the moving average; "
          f"acceleration {pct(imp['rts']['accel_abs_over_limit']['share'])} against {pct(imp['moving_average']['accel_abs_over_limit']['share'])}. "
          f"Coverage of the {cov['track_frames_with_a_court_position']} track-frames with a court position: speed on {cov['rts']['speed']['share_of_frames_with_a_court_position']:.0%} with rts against "
          f"{cov['moving_average']['speed']['share_of_frames_with_a_court_position']:.0%}, acceleration on {cov['rts']['accel_abs']['share_of_frames_with_a_court_position']:.0%} against {cov['moving_average']['accel_abs']['share_of_frames_with_a_court_position']:.0%}.", "",
          f"Choice: `{ch['choice']}`. {ch['why']}", ""]
    sim = kin.get("simulation")
    if sim:
        g = sim["gate_ratio"]; span = lambda v: f"{min(v)} to {max(v)}"
        L += [f"Against this stands the simulation (`{sim['source']}`), the only reading with a truth, and a simulated one: there the moving average is the farthest from the accuracy line "
              f"(worst line over its threshold {span(g['moving_average_current'])} over {len(sim['conditions'])} conditions, against {span(g['cv_rts'])} for this RTS model; 1.0 or less passes, nothing passes), "
              "because it misses decelerations. The standing checks above cannot see a missed deceleration, so the two readings do not contradict each other and neither settles the choice: "
              "position truth (clicked foot contacts) is needed for that.", ""]
    if cf:
        v = cf["verdict"]; cst = cf["comparison"]["standing"] or {}
        L += [f"Confirmation on {cf['game']} with everything frozen (nothing chosen there): {cst.get('segments', 0)} standing segments"
              + ("" if cf["enough_standing_segments"] else ", too few to read the standing checks (known beforehand from the ground-point test of that clip)") + ". "
              + "; ".join(f"{k.replace('_', ' ')}: {x}" for k, x in v.items()) + ". \"Confirms\" means the same answer as on the fitting clip, whichever way that answer went.", ""]
    else:
        L += ["Confirmation on a second clip: not run.", ""]
    L += ["What this comparison cannot show:", ""] + [f"- {t}" for t in kin.get("cannot_show", CANNOT_SHOW)] + [""]
    return L


def markdown(run: dict | None = None, error: dict | None = None, confirm: dict | None = None, kin: dict | None = None) -> str:
    """The readable catalogue (results/vision/params_catalogue.md), generated so that its counts cannot drift from the code.
    run = the aggregate of one clip run written by tools/vision/params_run.py; error = the error-card file of the same run
    (a dict with "cards", "standing_speed_check" and "residual_pool"); confirm = the aggregate of the run on the test clip,
    whose "standing_speed_confirmation" block is the result of standing_transfer. All are optional; without them only
    definitions are printed. kin = the dict of results/vision/kinematics_in_params.json (the two smoothers compared)."""
    test_run = confirm or {}; confirm = test_run.get("standing_speed_confirmation")
    cat = catalogue(); cards = (error or {}).get("cards", {}); n = counts(cards); clip = (run or {}).get("clip", "")
    share = (run or {}).get("mean_share_of_tracks_with_a_value_by_group", {})
    kept = {k: sum(1 for s, *_ in SIGNALS if len(stats_for(s)) == k) for k in sorted({len(stats_for(s)) for s, *_ in SIGNALS})}
    L = ["# Vision parameter catalogue", "",
         f"Generated from `src/msu_alpha/vision/params.py` by `tools/vision/params_run.py`; do not edit by hand. {len(SIGNALS)} per-frame signals, "
         f"each with the summaries that say something new, give **{n['defined']} parameters per tracked player**.", "",
         "| Count | Parameters | Meaning |", "|---|---|---|",
         f"| defined | {n['defined']} | In the catalogue, with name, unit, definition and tier. |",
         f"| measured | {n['measured']} | Has an error card with a number. Today that number is a simulated precision, not a check against truth. |",
         f"| resolved | {n['resolved']} | Error variance at most 25% of the variance between possessions or labelled windows, and not a copy of a kept parameter (correlation under 0.95 in size). No such units exist yet, so nothing can be resolved. |", "",
         f"**Tier of every parameter: `{TIER}`.** The tiers are {', '.join('`' + t + '`' for t in TIERS)}; only the last two may feed analytics. "
         "No value has been checked against labelled truth. Body geometry only: no face, skin, hair or appearance signal, and no face keypoint is read.", "",
         "Summaries: " + ", ".join(f"`{st}` ({sd})" for st, sd, _ in STATS) + ". A parameter is named `signal__summary`, for example `speed_mps__p90`. "
         "A summary is dropped where it says nothing the kept ones do not: a 0/1 flag keeps only `mean` (the share of frames); `abs_mean` stays only where the sign is a direction "
         "(on a signal that is never negative it equals `mean`; `y_m`, `dist_sideline_m` and `dist_baseline_m` go negative behind the rim line or out of bounds and lose it too); "
         "the former `range_p10_p90` is gone because both percentiles are kept. " + "; ".join(f"{v} signals keep {k}" for k, v in kept.items()) + ".", ""]
    if run:
        L += [f"Run behind the shares and errors below: {clip}; {run.get('tracks_with_min_frames')} tracks of {run.get('min_frames')} frames or more.", ""]
    if run and run.get("ground_point_share_of_registered_frames"):
        g = run["ground_point_share_of_registered_frames"]; d = run.get("ankle_against_box_bottom_m")
        L += ["## Ground point", "",
              "Court positions come from the point where the player meets the floor: the midpoint of the two ankles where the pose model is confident about both "
              f"(at least {ANKLE_MIN_CONF}), elsewhere the box bottom moved by that track's running box-minus-ankle offset, and the box bottom alone for a track without poses. "
              f"In this run: ankles {g['ankle']:.0%}, box with ankle offset {g['box_with_ankle_offset']:.0%}, box alone {g['box']:.0%} of the {g['frames']} registered track-frames. "
              + (f"On the {d['frames']} frames that have both, the ankle point and the box bottom land {d['median']} m apart on the floor (median; 90th percentile {d['p90']} m), "
                 "so a distance between a track with poses and one without can be off by up to about that much. " if d else "")
              + "Which of the two is nearer the true foot position is not measured yet (decision 01, tests 2 to 4).", ""]
    if kin:
        L += kinematics_markdown(kin)
    if run and run.get("guards"):
        gd, im = run["guards"], run.get("impossible_values", {}); rb, shp = gd["registration_breaks"], gd["shared_poses"]; stp = rb.get("registration_step")
        sp, nr, ov = im.get("speed_over_10_mps", {}), im.get("nearest_player_under_0.3_m", {}), im.get("boxes_overlapping_iou_0.5_or_more", {}); tu = im.get("turn_rate_over_360_dps")
        fr = lambda d: f"{d['frames']} of {d['of_frames']} frames ({d['tracks']} tracks)" if isinstance(d, dict) else "the same"
        L += ["## Guards against measurement artefacts", "",
              "Three rules keep values out that the measurement itself fakes. Each was shown on training clip G30; none involves truth, and a value that passes them is still only `computable`.", "",
              f"1. **Runs of consecutive frames.** A track whose id was lost and revived has a hole in its frame numbers ({gd['runs_of_consecutive_frames']['tracks_with_a_hole']} of "
              f"{gd['runs_of_consecutive_frames']['tracks']} tracks here). Every smoothing and every difference stays inside one run of consecutive frames; the 7 samples either side of a hole "
              "have no position (12 no speed, 31 no acceleration, with the moving average), like the ends of a track. Before this rule positions were averaged over array indexes, across holes."
              + (f" Speed above 10 m/s: {fr(sp['as_before'])} before, {fr(sp['per_run'])} with the rule." if sp else "")
              + (f" The direction of travel follows the same rule: a sample without velocity has no heading (it was given heading 0 before, which put {tu['heading_invented']['frames']} "
                 f"turn-rate frames above 360 deg/s; {tu['catalogue']['frames']} of {tu['catalogue']['of_frames']} are left)." if tu else ""),
              f"2. **New registrations.** A frame at which the court registration was found anew starts a new run ({rb['new_registrations']} such frames here)."
              + (f" Measured against the camera motion, the floor steps by {stp['at_a_new_registration'].get('median_m')} m at such a frame (median; smallest {stp['at_a_new_registration'].get('min_m')} m, "
                 f"largest {stp['at_a_new_registration'].get('max_m')} m; n = {stp['at_a_new_registration']['n']}) against {stp['between_all_other_registered_frames'].get('median_m')} m between all other registered frames "
                 f"(largest {stp['between_all_other_registered_frames'].get('max_m')} m; n = {stp['between_all_other_registered_frames']['n']})." if isinstance(stp, dict) else "")
              + (f" With this rule too: {fr(sp['catalogue'])} above 10 m/s." if sp else "")
              + " The rule removes the faked speed only: where the registration steps by metres, the positions on at least one side of the step are wrong by about that much, and which side is not known.",
              f"3. **Shared poses.** Where two boxes overlap, the pose model can return one skeleton for both; the ankles of one track are then the other player's. A pose shared by two tracks of a frame "
              f"(median joint distance under {SHARED_POSE_MAX} heights of the smaller box) is dropped for both: {shp.get('track_frames_with_a_shared_pose')} of {shp.get('track_frames_with_a_pose')} track-frames here. "
              "Such a frame has no pose value, and its ground point is the box moved by the track's own ankle offset."
              + (f" The limit is not a clean gap in the distances: {shp['track_frames_at_other_limits']['0.03']} track-frames would be dropped at 0.03 and {shp['track_frames_at_other_limits']['0.1']} at 0.1."
                 if shp.get("track_frames_at_other_limits") else "")
              + (f" Closest other player nearer than 0.3 m: {fr(nr['with_shared_poses_kept'])} with the shared poses kept, {fr(nr['catalogue'])} with the rule." if nr else ""), ""]
        mw = gd.get("windows_with_missing_samples")
        if mw:
            v, ac = mw["speed"], mw["acceleration"]
            L += [f"A window that lacks samples (the track has no court position on some of its frames) is read by a straight line through the samples it has, at the window's centre: their plain mean belongs to "
                  f"another moment and dragged the position. This concerns {v['values_beside_a_gap']} of {v['values']} speed values and {ac['values_beside_a_gap']} of {ac['values']} acceleration values here; "
                  f"the speeds among them moved by {v['change_from_the_mean']['median']} m/s (median; 95th percentile {v['change_from_the_mean']['p95']}, largest {v['change_from_the_mean']['max']}). "
                  "The two closing speeds follow one other player through the window, the one closest at that moment, and read the same line where that player lacks a position. "
                  "The pose rates have no value there instead: on real poses the line was farther from the reading with every sample than the mean. "
                  f"Values left out: {mw['closing_speeds']['dropped']} of {mw['closing_speeds']['readable_with_the_mean']} closing speeds and "
                  f"{mw['pose_rates']['dropped']} of {mw['pose_rates']['readable_with_the_mean']} pose rates.", ""]
        if nr and ov:
            c = nr["catalogue"]; o = c["by_box_overlap_with_that_neighbour"]
            L += [f"Not guarded: the {c['frames']} frames left with another player nearer than 0.3 m. In {o['iou_0.5_or_more'] + o['iou_0.3_to_0.5']} of them the two boxes overlap by 0.3 or more "
                  "(one player in front of another, the feet of the one behind hidden); whether the two are then that close on the floor is not measured. "
                  f"The suspicion that these are one person boxed twice does not hold: of the {ov['pairs']} pairs of tracks whose boxes ever overlap by 0.5 or more ({ov['pair_frames']} pair-frames), "
                  f"{ov['possible_duplicate_pairs']} pairs ({ov['possible_duplicate_pair_frames']} pair-frames) overlap for half of the shorter track or more; the others are two tracks passing"
                  + (f", and no pair stays at that overlap for more than {ov['longest_unbroken_overlap_of_any_pair_frames']} frames in a row" if ov.get("longest_unbroken_overlap_of_any_pair_frames") else "")
                  + ". This is a count of boxes, not a check of identities against labels.", ""]
        if test_run.get("guards") and test_run.get("impossible_values"):
            tg, ti = test_run["guards"], test_run["impossible_values"]; ts, tn, to = ti["speed_over_10_mps"], ti["nearest_player_under_0.3_m"], ti["boxes_overlapping_iou_0.5_or_more"]
            tst = tg["registration_breaks"].get("registration_step"); game = (confirm or {}).get("game", "the test clip")
            L += [f"The same rules on {game}, unchanged (confirmation only; nothing was chosen there). Speed above 10 m/s: {fr(ts['as_before'])} before, {fr(ts['per_run'])} with rule 1, "
                  f"{fr(ts['catalogue'])} with rules 1 and 2. Closest other player nearer than 0.3 m: {fr(tn['with_shared_poses_kept'])} with the shared poses kept, {fr(tn['catalogue'])} with rule 3. "
                  f"Boxes overlapping by 0.5 or more: {to['pairs']} pairs, {to['possible_duplicate_pairs']} of them possible duplicates."
                  + ((f" The floor steps by {tst['at_a_new_registration'].get('median_m')} m at a new registration there (median; smallest {tst['at_a_new_registration'].get('min_m')} m, largest "
                      f"{tst['at_a_new_registration'].get('max_m')} m; n = {tst['at_a_new_registration']['n']}) and by up to {tst['between_all_other_registered_frames'].get('max_m')} m between other registered frames "
                      f"(95th percentile {tst['between_all_other_registered_frames'].get('p95_m')} m; n = {tst['between_all_other_registered_frames']['n']}).")
                     + (" So the clean split seen on G30 is NOT confirmed: on that clip a new registration often does not step, and the registration also steps at frames rule 2 does not mark. "
                        "Rule 2 is kept as frozen; a rule that follows the measured step itself has to be fitted on a third training clip."
                        if (tst['between_all_other_registered_frames'].get('max_m') or 0) > (tst['at_a_new_registration'].get('min_m') or 0) else " The split seen on G30 holds there too.")
                     if isinstance(tst, dict) and tst["at_a_new_registration"]["n"] and tst["between_all_other_registered_frames"]["n"] else ""), ""]
    for g, title in GROUP_TITLES.items():
        sig = [s for s in SIGNALS if s[1] == g]; npar = sum(1 for c in cat if c["group"] == g)
        L += [f"## {title}", "", f"{len(sig)} signals, {npar} parameters." + (f" In this run a parameter of this group has a value on {share[g]:.0%} of tracks on average." if g in share else ""), "",
              "| Signal | Unit | Summaries | Simulated error of the mean | Definition |", "|---|---|---|---|---|"]
        for s, _, u, _, d in sig:
            st = stats_for(s); e = cards.get(f"{s}__mean", {}).get("error")
            L.append(f"| `{s}` | {u} | {'`mean` only' if st == ('mean',) else str(len(st)) + (', with `abs_mean`' if 'abs_mean' in st else '')} | "
                     f"{'' if e is None else e if isinstance(e, str) else f'{e:.2g} {u}'} | {d} |")
        L.append("")
    if error:
        chk, pool = error.get("standing_speed_check", {}), error.get("residual_pool", {})
        L += ["## Error cards: a simulated precision, not a validation", "",
              f"Every parameter has a card in `{error.get('file', 'the error-card file')}`: error, n, coverage and tier, or \"unmeasurable\". "
              f"{n['measured']} cards carry a number, {n['defined'] - n['measured']} say unmeasurable (the image-box and pose parameters: no jitter replay exists for them).", "",
              f"How the number is made: {pool.get('segments')} stretches ({pool.get('frames')} frames) of people standing still on {error.get('game', clip)} show how much the ground point jitters "
              f"(median {pool.get('scatter_m', {}).get('median')} m about their own 1.5 s average). That jitter is replayed in time blocks, {error.get('draws')} times, on every track's "
              "smoothed path, and each parameter is recomputed. The error is the root mean square distance between the replayed and the clean value, pooled over all tracks: "
              "it is small for a running player and much larger for a standing one, whose whole reading is jitter.", "",
              f"Check on the same clip: the replay predicts that a standing person reads {chk.get('predicted_p95_mps')} m/s at the 95th percentile; the observed value is "
              f"{chk.get('observed_p95_mps')} m/s (ratio {chk.get('ratio')}, each stretch predicted from the others). "
              + (f"Test on a second clip (decision 04, test 2; every setting fixed before it was read): the jitter of {confirm.get('fit_game')} replayed on the {confirm.get('segments')} standing stretches "
                 f"({confirm.get('frames')} frames) of {confirm.get('game')} predicts {confirm.get('predicted_p95_mps')} m/s against {confirm.get('observed_p95_mps')} m/s observed: ratio {confirm.get('ratio')} "
                 f"(95% interval {(confirm.get('interval_95') or {}).get('ratio')}, whole stretches redrawn), {'inside' if confirm.get('met') else 'outside'} the 0.67 to 1.5 the test asks for. "
                 + (f"With {confirm.get('segments')} stretches that interval is too narrow to lean on; with any one stretch left out the ratio stays between "
                    f"{confirm['ratio_leaving_one_test_segment_out'][0]} and {confirm['ratio_leaving_one_test_segment_out'][1]}. " if confirm.get("ratio_leaving_one_test_segment_out") else "")
                 + "No truth is involved: this says the replay reproduces the standing noise of a second clip, not that any speed is right."
                 if confirm else "The test on a second clip (decision 04, test 2) has not been run."), "",
              "What the cards do not show: bias. A wrong court registration, a swapped identity or a wrong team label moves the clean and the replayed value together. "
              "Standing people are the easy frames, and jitter slower than 1.5 s is not replayed, so the real error of a running player is larger. A card never raises a tier.", ""]
    L += ["## Not in the catalogue yet", ""] + [f"- {t}" for t in NOT_YET]
    return "\n".join(L) + "\n"
