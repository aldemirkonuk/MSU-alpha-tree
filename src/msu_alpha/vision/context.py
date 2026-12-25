"""Context parameters of the vision pipeline: numbers about a TEAM POSSESSION and about a PAIR of tracked people.

Decision 04 (results/vision/decisions/04-pose-3d-and-parameter-scale.md): the catalogue grows by context, not by more
summaries, and the unit behind "resolved" is a possession or a labelled window, not a track id. msu_alpha.vision.params
holds the per-track catalogue; this module adds the first two context families in the same catalogue form (name, unit,
definition, what it needs, tier). It reads params and changes nothing there: the ground point is params.court_positions,
the smoother params.court_kinematics, the closing speed params._smooth and params._rate.

Families (catalogue()):
- "possession": one value per possession window from the court positions of ALL tracked people inside the lines. No
  team label is read. Referees are tracked people too, and so is anyone else who stands inside the lines, so "people"
  here is not "the ten players".
- "possession_team": the same window with the two jersey-colour groups told apart, without saying which of them has
  the ball. FLAGGED: the groups are unsupervised and unvalidated, and they fail on clips like G31
  (results/vision/team_assign_study.json).
- "possession_role": offense against defense. FLAGGED twice: it needs the colour groups AND which group is the team on
  offense, which nobody has confirmed on video for any clip.
- "pair": two tracks over a window. A track is a tracklet (about 200 ids per two minutes), not a player, so a pair of
  ids is not a pair of players until identities exist.

Every parameter is tier "computable": defined and computed, checked against no truth. None has an error card, so the
counts are defined = len(catalogue()), measured = 0, resolved = 0. Body geometry and floor positions only: nothing here
reads a face, skin, hair or any appearance cue (the colour groups arrive as labels made elsewhere from jersey colour).

Court frame as in params: metres, origin under the near rim, x across the court, y along it.
"""
from __future__ import annotations

import numpy as np

from . import params

FPS = params.FPS
TIER = params.TIER
MIN_SAMPLES = params.MIN_SAMPLES  # a summary needs this many frames with a value (0.5 s), as in params.summarise
MIN_PEOPLE = 6        # a frame counts for the possession family with at least this many people inside the lines; not tuned
TOP_K = 5             # "the five fastest"
MIN_PER_TEAM = 3      # a frame counts for the team sets with at least this many of each colour group; not tuned
NEAR_M = 2.0          # "within 2 m"
STANDING_MPS, FAST_MPS = 0.5, 5.0   # the limits of params' "standing" and "moving_fast"
MOVING_MPS = 1.5      # a direction of travel is read only above this speed, as params' turn rate
BEARING_MIN_DIST_M = 0.5   # the bearing between two people closer than this is noise and is not read
BEARING_STEP = 15     # frames between two bearings whose difference counts as travel (0.5 s at 30 fps)
PAIR_MIN_COMMON_S = 1.0    # a pair gets values with at least this much common time in the window
EDGE = 15             # frames at each end of a pair's common time behind "distance change"
TEAMS = ("team_a", "team_b")

FLAG_TEAM = "needs jersey-colour groups: unsupervised, unvalidated, and failing on clips like G31 (results/vision/team_assign_study.json)"
FLAG_ROLE = FLAG_TEAM + "; also needs which colour group is the team on offense, which nobody has confirmed on video"

FAMILY_TITLES = {
    "possession": "Possession, no team labels (needs court registration)",
    "possession_team": "Possession, two colour groups (FLAGGED: needs unvalidated team labels)",
    "possession_role": "Possession, offense against defense (FLAGGED: needs unvalidated team labels and which group has the ball)",
    "pair": "Pair of tracks over a window (needs court registration)",
}
_NEEDS = {"possession": "registration+others", "possession_team": "registration+teams", "possession_role": "registration+teams+offense", "pair": "registration+pair"}
_FLAG = {"possession": "", "possession_team": FLAG_TEAM, "possession_role": FLAG_ROLE, "pair": ""}
_END = "the attacked end (the end of the floor nearer the centre of the tracked people over the last third of the valid frames; a guess from positions, not the play-by-play direction)"

# (name, family, unit, definition). "People" = tracked people with a court position inside the lines in that frame;
# a "valid frame" has at least MIN_PEOPLE of them; a summary needs MIN_SAMPLES valid frames.
PARAMS: list[tuple[str, str, str, str]] = [
    ("valid_s", "possession", "s", "Seconds of the window with at least 6 people inside the lines (the frames every other value of this family is read on)."),
    ("first_valid_frame_s", "possession", "s", "Seconds from the start of the window to its first valid frame."),
    ("people_in_bounds__mean", "possession", "count", "People inside the lines per valid frame, mean."),
    ("spread_m__mean", "possession", "m", "Mean distance of the people from their centre, mean over valid frames."),
    ("spread_m__min", "possession", "m", "Smallest value of that spread over the valid frames."),
    ("spread_m__max", "possession", "m", "Largest value of that spread over the valid frames."),
    ("spread_change_m", "possession", "m", "Spread over the last third of the window minus the first third (positive = spreading out)."),
    ("spread_slope_mps", "possession", "m/s", "Least-squares slope of the spread against time over the valid frames."),
    ("spread_across_m__mean", "possession", "m", "Standard deviation of the people's positions across the court (x), mean over valid frames."),
    ("spread_along_m__mean", "possession", "m", "Standard deviation of the people's positions along the court (y), mean over valid frames."),
    ("hull_area_m2__mean", "possession", "m^2", "Area of the convex hull of the people, mean over valid frames."),
    ("hull_area_change_m2", "possession", "m^2", "Hull area over the last third of the window minus the first third."),
    ("nearest_neighbour_m__mean", "possession", "m", "Distance from each person to the closest other person, mean over people and valid frames."),
    ("top5_speed_mps__mean", "possession", "m/s", "Mean speed of the five fastest people of a frame, mean over the valid frames with five speeds."),
    ("top5_speed_mps__peak", "possession", "m/s", "Largest value over those frames of the mean speed of the five fastest."),
    ("fastest_speed_mps__p95", "possession", "m/s", "Speed of the fastest person of a frame, 95th percentile over the valid frames with five speeds."),
    ("distance_per_person_second_m", "possession", "m/s", "Distance covered per person and second: the mean speed over all people and valid frames with five speeds."),
    ("distance_all_per_second_m", "possession", "m/s", "Distance covered by all people together per second: the sum of their speeds, mean over the valid frames with five speeds. Grows with the number of people tracked."),
    ("standing_share", "possession", "share", "Share of person-frames slower than 0.5 m/s, over the valid frames with five speeds."),
    ("moving_fast_share", "possession", "share", "Share of person-frames faster than 5 m/s, over the valid frames with five speeds."),
    ("near_paint_occupied_share", "possession", "share", "Share of valid frames with at least one person in the lane at the near end."),
    ("far_paint_occupied_share", "possession", "share", "Share of valid frames with at least one person in the lane at the far end."),
    ("paint_people__mean", "possession", "count", "People in either lane per valid frame, mean."),
    ("centre_along_m__mean", "possession", "m", "Position along the court (y) of the centre of the people, mean over valid frames."),
    ("centre_travel_along_m", "possession", "m", "That centre over the last third of the window minus the first third (positive = towards the far end)."),
    ("plays_at_far_end", "possession", "0/1", "1 when the centre of the people over the last third of the valid frames lies beyond the division line, else 0: the attacked end as guessed from positions."),
    ("share_past_half__mean", "possession", "share", f"Share of the people in the half of {_END}, mean over valid frames."),
    ("deepest_to_end_m__mean", "possession", "m", f"Distance from the end line of {_END} of the person nearest that line, mean over valid frames."),
    ("deepest_to_end_m__min", "possession", "m", "Smallest value of that distance over the valid frames."),
    ("first_cross_half_s", "possession", "s", "Seconds from the first valid frame until the first person is in the attacked half. No value when someone is there at the first valid frame, or nobody ever is."),
    ("fifth_cross_half_s", "possession", "s", "Seconds from the first valid frame until five people are in the attacked half. No value when five are there at the first valid frame, or never."),
    ("centre_cross_half_s", "possession", "s", "Seconds from the first valid frame until the centre of the people is in the attacked half. No value when it is there at the first valid frame, or never."),
    # --- two colour groups, symmetric: no statement about which group is which team. A valid frame has 3 or more of each.
    ("team_valid_s", "possession_team", "s", "Seconds of the window with at least 3 people of each colour group inside the lines."),
    ("team_centre_gap_m__mean", "possession_team", "m", "Distance between the centres of the two colour groups, mean over valid frames."),
    ("team_centre_gap_along_m__mean", "possession_team", "m", "Distance along the court (y) between the two group centres, mean over valid frames."),
    ("team_spread_larger_m__mean", "possession_team", "m", "Spread (mean distance from the own centre) of whichever group is more spread in a frame, mean over valid frames."),
    ("team_spread_smaller_m__mean", "possession_team", "m", "Spread of whichever group is less spread in a frame, mean over valid frames."),
    ("team_spread_ratio__mean", "possession_team", "ratio", "Larger over smaller group spread, mean over valid frames."),
    ("cross_team_nearest_m__mean", "possession_team", "m", "Distance from each person of one group to the closest person of the other, mean over both groups and valid frames."),
    ("cross_team_within_2m__mean", "possession_team", "count", "People with someone of the other group within 2 m, per valid frame, mean."),
    ("team_people_larger__mean", "possession_team", "count", "People in the larger colour group of a frame, mean over valid frames."),
    ("team_people_smaller__mean", "possession_team", "count", "People in the smaller colour group of a frame, mean over valid frames."),
    ("team_more_than_five_share", "possession_team", "share", "Share of valid frames with more than five people in one colour group: a warning sign of the labels, not a basketball value."),
    ("other_group_people__mean", "possession_team", "count", "People inside the lines in neither colour group (referees and unassigned tracks), per valid frame, mean."),
    # --- offense against defense: the colour groups and which of them is on offense
    ("offense_spread_m__mean", "possession_role", "m", "Spread of the group on offense, mean over valid frames."),
    ("defense_spread_m__mean", "possession_role", "m", "Spread of the group on defense, mean over valid frames."),
    ("offense_hull_area_m2__mean", "possession_role", "m^2", "Convex hull area of the group on offense, mean over valid frames."),
    ("defense_hull_area_m2__mean", "possession_role", "m^2", "Convex hull area of the group on defense, mean over valid frames."),
    ("defender_gap_m__mean", "possession_role", "m", "Distance from each offense person to the closest defender, mean over offense people and valid frames."),
    ("most_open_gap_m__mean", "possession_role", "m", "Distance to the closest defender of the offense person who is farthest from one, mean over valid frames."),
    ("defenders_in_attacked_paint__mean", "possession_role", "count", "Defenders in the lane at the attacked end per valid frame, mean."),
    ("offense_in_attacked_paint__mean", "possession_role", "count", "Offense people in the lane at the attacked end per valid frame, mean."),
    ("offense_deepest_to_end_m__mean", "possession_role", "m", "Distance from the attacked end line of the offense person nearest it, mean over valid frames."),
    ("offense_centre_to_rim_m__mean", "possession_role", "m", "Distance from the centre of the offense to the rim at the attacked end, mean over valid frames."),
    ("defense_centre_to_rim_m__mean", "possession_role", "m", "Distance from the centre of the defense to the rim at the attacked end, mean over valid frames."),
    ("offense_first_cross_half_s", "possession_role", "s", "Seconds from the first valid frame until the first offense person is in the attacked half. No value when one is there at the first valid frame, or never."),
    # --- a pair of tracks. Common frames = frames of the window in which both have a court position.
    ("pair_common_s", "pair", "s", "Seconds of the window in which both tracks have a court position."),
    ("pair_dist_m__mean", "pair", "m", "Distance between the two, mean over the common frames."),
    ("pair_dist_m__std", "pair", "m", "Standard deviation of that distance."),
    ("pair_dist_m__min", "pair", "m", "Smallest distance."),
    ("pair_dist_m__p10", "pair", "m", "10th percentile of the distance."),
    ("pair_dist_m__median", "pair", "m", "Median distance."),
    ("pair_dist_m__max", "pair", "m", "Largest distance."),
    ("pair_dist_change_m", "pair", "m", "Median distance over the last 15 common frames minus the first 15 (negative = ended closer)."),
    ("pair_closing_speed_mps__mean", "pair", "m/s", "Rate at which the distance shrinks (positive = closing), mean; smoothed and differenced as params' closing speed, inside runs of consecutive common frames."),
    ("pair_closing_speed_mps__max", "pair", "m/s", "Largest closing speed."),
    ("pair_opening_speed_mps__max", "pair", "m/s", "Largest rate at which the distance grows."),
    ("pair_time_within_2m_s", "pair", "s", "Seconds of common time with the two within 2 m."),
    ("pair_share_within_2m", "pair", "share", "Share of the common frames with the two within 2 m."),
    ("pair_longest_within_2m_s", "pair", "s", "Longest unbroken stretch of consecutive frames within 2 m."),
    ("pair_entries_within_2m", "pair", "count", "Times the distance drops from 2 m or more to under 2 m between two consecutive frames."),
    ("pair_bearing_change_deg", "pair", "deg", "Net change of the direction from the first track to the second (counter-clockwise positive), summed over consecutive common frames at 0.5 m or more apart."),
    ("pair_bearing_travel_deg", "pair", "deg", "Total turning of that direction whatever its sign, read every 15 frames inside runs of such frames."),
    ("pair_bearing_rate_dps__abs_mean", "pair", "deg/s", "That travel over the time it was read on."),
    ("pair_relative_speed_mps__mean", "pair", "m/s", "Size of the difference of the two velocities, mean over the common frames with both velocities."),
    ("pair_heading_alignment__mean", "pair", "-1..1", "Cosine of the angle between the two directions of travel while both move faster than 1.5 m/s, mean (1 = same way, -1 = opposite)."),
]


def catalogue() -> list[dict]:
    """Every context parameter: name, family, unit, needs, definition, tier and flag ("" where no flagged input is read)."""
    return [dict(name=n, family=f, unit=u, needs=_NEEDS[f], definition=d, tier=TIER, flag=_FLAG[f]) for n, f, u, d in PARAMS]


def names(family: str) -> list[str]:
    """The parameter names of one family, in catalogue order."""
    if family not in _NEEDS:
        raise ValueError(f"family must be one of {tuple(_NEEDS)}, got {family!r}")
    return [n for n, f, *_ in PARAMS if f == family]


def counts() -> dict:
    """The three counts of decision 04 for the context families. No error card exists for any of them, so measured and
    resolved are 0 by construction, not by a test that failed."""
    return {"defined": len(PARAMS), "defined_by_family": {f: len(names(f)) for f in _NEEDS}, "measured": 0, "resolved": 0}


# ---------------------------------------------------------------------------------------------------------- inputs

def windows_in_clip(segs, clip_start_s: float, clip_seconds: float, fps: float = FPS) -> list[tuple[int, int]]:
    """Frame ranges [f0, f1) of one possession inside a clip. segs = [[recording start seconds, duration], ...];
    the clip shows recording seconds clip_start_s to clip_start_s + clip_seconds and frame = (seconds - clip_start_s) * fps.
    Pieces outside the clip are dropped, pieces across an edge are cut there; ranges come back in time order."""
    n = int(round(clip_seconds * fps)); out = []
    for s0, dur in segs:
        f0, f1 = int(round((float(s0) - clip_start_s) * fps)), int(round((float(s0) + float(dur) - clip_start_s) * fps))
        f0, f1 = max(f0, 0), min(f1, n)
        if f1 > f0:
            out.append((f0, f1))
    return sorted(out)


def window_frames(ranges) -> np.ndarray:
    """The frame numbers of a window given as ranges [f0, f1), in order and without repeats."""
    return np.unique(np.concatenate([np.arange(a, b) for a, b in ranges])) if len(ranges) else np.zeros(0, int)


def inside_lines(x, y, margin: float = 0.0) -> np.ndarray:
    """True where a court point lies inside the sidelines and end lines (margin metres more on every side); False for nan."""
    c = params._court(); x, y = np.asarray(x, float), np.asarray(y, float)
    with np.errstate(invalid="ignore"):
        return (np.abs(x) <= c["sideline_x_m"] + margin) & (y >= c["end_line_y_m"] - margin) & (y <= c["far_end_line_y_m"] + margin)


def track_states(tracks: dict, Hs, reg_ok, poses: dict | None = None, smoother: str | None = None, fps: float = FPS, in_bounds: bool = True) -> dict:
    """{track id: {"frames", "x", "y", "vx", "vy", "speed"}}: the smoothed court path of every track, read the way the
    per-track catalogue reads it (params.court_positions for the ground point, params.court_kinematics for the
    smoother, runs cut at holes and at new registrations). tracks = {id: (frames (T,), boxes (T, 4))};
    poses = {id: (kp, conf)}. in_bounds: a sample outside the lines gets no position and no velocity, so people beside
    the court (bench, coaches, a referee on the sideline) do not enter a context value."""
    breaks = getattr(reg_ok, "breaks", None); out = {}
    for t, (frames, boxes) in tracks.items():
        frames = np.asarray(frames); kp, conf = poses[t] if poses and t in poses else (None, None)
        xy, _ = params.court_positions(frames, np.asarray(boxes, float), Hs, reg_ok, kp, conf)
        k = params.court_kinematics(frames, xy, smoother, fps, breaks)
        s = {"frames": frames} | {n: np.array(k[n], float) for n in ("x", "y", "vx", "vy", "speed")}
        if in_bounds:
            bad = ~inside_lines(s["x"], s["y"])
            for n in ("x", "y", "vx", "vy", "speed"):
                s[n][bad] = np.nan
        out[t] = s
    return out


def by_frame(states: dict) -> dict:
    """{frame: {"id" (n,), "xy" (n, 2), "v" (n, 2), "speed" (n,)}} of every track sample with a position (v and speed
    may be nan: a position exists 5 samples nearer the end of a run than a speed)."""
    rows: dict = {}
    for t, s in states.items():
        for i in np.flatnonzero(np.isfinite(s["x"]) & np.isfinite(s["y"])):
            rows.setdefault(int(s["frames"][i]), []).append((t, s["x"][i], s["y"][i], s["vx"][i], s["vy"][i], s["speed"][i]))
    out = {}
    for f, L in rows.items():
        a = np.array([r[1:] for r in L], float)
        out[f] = {"id": np.array([r[0] for r in L]), "xy": a[:, :2], "v": a[:, 2:4], "speed": a[:, 4]}
    return out


# ------------------------------------------------------------------------------------------------------- geometry

def hull_area(points) -> float:
    """Area of the convex hull of points (n, 2); 0 for fewer than three distinct points or points on one line."""
    p = sorted({(float(x), float(y)) for x, y in np.asarray(points, float).reshape(-1, 2)})
    if len(p) < 3:
        return 0.0
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    def half(seq):
        h = []
        for q in seq:
            while len(h) >= 2 and cross(h[-2], h[-1], q) <= 0:
                h.pop()
            h.append(q)
        return h[:-1]
    h = half(p) + half(p[::-1])
    return 0.5 * abs(sum(h[i][0] * h[(i + 1) % len(h)][1] - h[(i + 1) % len(h)][0] * h[i][1] for i in range(len(h))))


def spread(points) -> float:
    """Mean distance of points (n, 2) from their centre."""
    p = np.asarray(points, float).reshape(-1, 2)
    return float(np.hypot(*(p - p.mean(0)).T).mean())


def nearest_to(a, b) -> np.ndarray:
    """For every point of a (n, 2): the distance to the closest point of b (m, 2)."""
    a, b = np.asarray(a, float).reshape(-1, 2), np.asarray(b, float).reshape(-1, 2)
    return np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1]).min(1)


def _paint(xy, c) -> tuple[np.ndarray, np.ndarray]:
    """(in the near lane, in the far lane) for points (n, 2), by the rule of params' in_paint."""
    lw, ft, e0, e1, far_rim = c["lane_half_width_m"], c["free_throw_line_far_edge_y_m"], c["end_line_y_m"], c["far_end_line_y_m"], 2 * c["division_line_centre_y_m"]
    x, y = xy[:, 0], xy[:, 1]; lane = np.abs(x) <= lw
    return lane & (y >= e0) & (y <= ft), lane & (y <= e1) & (y >= far_rim - ft)


def _summary(v, fn):
    v = np.asarray(v, float); v = v[np.isfinite(v)]
    return float(fn(v)) if len(v) >= MIN_SAMPLES else None


def _thirds(v, frames):
    """Mean of v over the last third of the window minus the first third (by frame number); None unless both thirds
    hold MIN_SAMPLES values."""
    lo, hi = frames[0], frames[-1] + 1; a, b = lo + (hi - lo) / 3.0, lo + 2 * (hi - lo) / 3.0
    first, last = _summary(v[frames < a], np.mean), _summary(v[frames >= b], np.mean)
    return (None, None, None) if first is None or last is None else (last - first, first, last)


def _first_time(cond, valid, frames, fps):
    """Seconds from the first valid frame to the first valid frame at which cond holds; None when cond holds at the
    first valid frame already, when it never holds, or when no frame is valid."""
    i = np.flatnonzero(valid)
    if not len(i) or cond[i[0]]:
        return None
    hit = i[cond[i]]
    return float((frames[hit[0]] - frames[i[0]]) / fps) if len(hit) else None


# ------------------------------------------------------------------------------------------------ possession level

def possession_coverage(table: dict, ranges, teams: dict | None = None, min_people: int = MIN_PEOPLE) -> dict:
    """Frame counts of one window: all frames, frames with any person inside the lines, valid frames (min_people or
    more), valid frames with TOP_K speeds, and frames with MIN_PER_TEAM of each colour group (None without teams)."""
    fr = window_frames(ranges); n = np.array([len(table[f]["id"]) if f in table else 0 for f in fr.tolist()])
    sp = np.array([int(np.isfinite(table[f]["speed"]).sum()) if f in table else 0 for f in fr.tolist()])
    out = {"frames": int(len(fr)), "with_anyone": int((n > 0).sum()), "valid": int((n >= min_people).sum()), "valid_with_speeds": int(((n >= min_people) & (sp >= TOP_K)).sum())}
    if teams is None:
        return out | {"team_valid": None}
    tv = 0
    for f in fr.tolist():
        if f in table:
            g = np.array([teams.get(int(t)) for t in table[f]["id"]])
            tv += int((g == TEAMS[0]).sum() >= MIN_PER_TEAM and (g == TEAMS[1]).sum() >= MIN_PER_TEAM)
    return out | {"team_valid": tv}


def possession_params(table: dict, ranges, fps: float = FPS, teams: dict | None = None, offense: str | None = None, min_people: int = MIN_PEOPLE) -> dict:
    """{parameter name: value or None} for the families possession, possession_team and possession_role over one window.
    table = by_frame(track_states(...)); ranges = [(f0, f1), ...] frame ranges of the window (windows_in_clip).
    teams = {track id: "team_a" | "team_b" | anything else}: without it the two team families are None.
    offense = "team_a" or "team_b", the colour group of the team on offense: without it the role family is None.
    A value is None when fewer than MIN_SAMPLES frames carry it; see PARAMS for every definition."""
    if offense is not None and offense not in TEAMS:
        raise ValueError(f"offense must be one of {TEAMS} or None, got {offense!r}")
    out = {n: None for n, f, *_ in PARAMS if f != "pair"}
    fr = window_frames(ranges); N = len(fr)
    if not N:
        return out
    c = params._court(); div, e0, e1 = c["division_line_centre_y_m"], c["end_line_y_m"], c["far_end_line_y_m"]
    S = {k: np.full(N, np.nan) for k in ("n", "spread", "sx", "sy", "hull", "nn", "cy", "top5", "fastest", "meanspeed", "sumspeed", "standing", "fast",
                                         "near_paint", "far_paint", "ymin", "ymax", "past_far")}
    for i, f in enumerate(fr.tolist()):
        r = table.get(f)
        if r is None or len(r["id"]) < min_people:
            continue
        p = r["xy"]; near, far = _paint(p, c)
        S["n"][i], S["spread"][i], S["sx"][i], S["sy"][i], S["hull"][i] = len(p), spread(p), p[:, 0].std(), p[:, 1].std(), hull_area(p)
        d = np.hypot(p[:, None, 0] - p[None, :, 0], p[:, None, 1] - p[None, :, 1]); np.fill_diagonal(d, np.inf); S["nn"][i] = d.min(1).mean()
        S["cy"][i], S["near_paint"][i], S["far_paint"][i] = p[:, 1].mean(), near.sum(), far.sum()
        S["ymin"][i], S["ymax"][i], S["past_far"][i] = p[:, 1].min(), p[:, 1].max(), (p[:, 1] > div).sum()
        sp = r["speed"][np.isfinite(r["speed"])]
        if len(sp) >= TOP_K:
            S["top5"][i], S["fastest"][i], S["meanspeed"][i], S["sumspeed"][i] = np.sort(sp)[-TOP_K:].mean(), sp.max(), sp.mean(), sp.sum()
            S["standing"][i], S["fast"][i] = (sp < STANDING_MPS).sum(), (sp > FAST_MPS).sum()
    valid = np.isfinite(S["n"]); nv = int(valid.sum())
    out["valid_s"] = nv / fps
    out["first_valid_frame_s"] = float((fr[np.flatnonzero(valid)[0]] - fr[0]) / fps) if nv else None
    m = lambda k, fn=np.mean: _summary(S[k], fn)
    out.update({"people_in_bounds__mean": m("n"), "spread_m__mean": m("spread"), "spread_m__min": m("spread", np.min), "spread_m__max": m("spread", np.max),
                "spread_across_m__mean": m("sx"), "spread_along_m__mean": m("sy"), "hull_area_m2__mean": m("hull"), "nearest_neighbour_m__mean": m("nn"),
                "top5_speed_mps__mean": m("top5"), "top5_speed_mps__peak": m("top5", np.max), "fastest_speed_mps__p95": m("fastest", lambda v: np.percentile(v, 95)),
                "distance_all_per_second_m": m("sumspeed"), "near_paint_occupied_share": m("near_paint", lambda v: np.mean(v > 0)),
                "far_paint_occupied_share": m("far_paint", lambda v: np.mean(v > 0)), "centre_along_m__mean": m("cy")})
    both = S["near_paint"] + S["far_paint"]; out["paint_people__mean"] = _summary(both, np.mean)
    ws = np.isfinite(S["sumspeed"])
    if ws.sum() >= MIN_SAMPLES:
        people = float(sum(int(np.isfinite(table[f]["speed"]).sum()) for f in fr[ws].tolist()))  # person-frames with a speed
        out["distance_per_person_second_m"] = float(S["sumspeed"][ws].sum() / people)
        out["standing_share"], out["moving_fast_share"] = float(S["standing"][ws].sum() / people), float(S["fast"][ws].sum() / people)
    out["spread_change_m"] = _thirds(S["spread"], fr)[0]; out["hull_area_change_m2"] = _thirds(S["hull"], fr)[0]
    if nv >= MIN_SAMPLES and np.ptp(fr[valid]) >= fps:
        out["spread_slope_mps"] = float(np.polyfit(fr[valid] / fps, S["spread"][valid], 1)[0])
    out["centre_travel_along_m"] = _thirds(S["cy"], fr)[0]
    # the attacked end is read on the last third of the VALID frames, not of the window: a window whose last seconds have
    # no registration would otherwise have no end, and with it none of the values below
    far_end = bool(S["cy"][valid][-(-nv // 3):].mean() > div) if nv >= MIN_SAMPLES else None
    past = deep = None
    if far_end is not None:
        out["plays_at_far_end"] = float(far_end)
        past = S["past_far"] if far_end else S["n"] - S["past_far"]; deep = e1 - S["ymax"] if far_end else S["ymin"] - e0
        with np.errstate(invalid="ignore"):
            out["share_past_half__mean"] = _summary(past / S["n"], np.mean)
            out["deepest_to_end_m__mean"], out["deepest_to_end_m__min"] = _summary(deep, np.mean), _summary(deep, np.min)
            out["first_cross_half_s"] = _first_time(past >= 1, valid, fr, fps); out["fifth_cross_half_s"] = _first_time(past >= TOP_K, valid, fr, fps)
            out["centre_cross_half_s"] = _first_time((S["cy"] > div) if far_end else (S["cy"] < div), valid, fr, fps)
    if teams is None:
        return out
    # ---- the two colour groups
    T = {k: np.full(N, np.nan) for k in ("gap", "gap_y", "big", "small", "cross", "cross2", "nbig", "nsmall", "over5", "other",
                                         "off_spread", "def_spread", "off_hull", "def_hull", "dgap", "open", "def_paint", "off_paint", "off_deep", "off_rim", "def_rim", "off_past")}
    rim = np.array([0.0, 2 * div if far_end else 0.0])
    for i, f in enumerate(fr.tolist()):
        r = table.get(f)
        if r is None:
            continue
        g = np.array([teams.get(int(t)) for t in r["id"]]); A, B = r["xy"][g == TEAMS[0]], r["xy"][g == TEAMS[1]]
        if min(len(A), len(B)) < MIN_PER_TEAM:
            continue
        sa, sb = spread(A), spread(B); ca, cb = A.mean(0), B.mean(0); dab, dba = nearest_to(A, B), nearest_to(B, A)
        T["gap"][i], T["gap_y"][i], T["big"][i], T["small"][i] = np.hypot(*(ca - cb)), abs(ca[1] - cb[1]), max(sa, sb), min(sa, sb)
        T["cross"][i], T["cross2"][i] = np.r_[dab, dba].mean(), (np.r_[dab, dba] < NEAR_M).sum()
        T["nbig"][i], T["nsmall"][i], T["over5"][i], T["other"][i] = max(len(A), len(B)), min(len(A), len(B)), max(len(A), len(B)) > 5, len(g) - len(A) - len(B)
        if offense is None or far_end is None:
            continue
        O, D = (A, B) if offense == TEAMS[0] else (B, A); dod = nearest_to(O, D)
        T["off_spread"][i], T["def_spread"][i], T["off_hull"][i], T["def_hull"][i] = spread(O), spread(D), hull_area(O), hull_area(D)
        T["dgap"][i], T["open"][i] = dod.mean(), dod.max()
        T["def_paint"][i], T["off_paint"][i] = _paint(D, c)[int(far_end)].sum(), _paint(O, c)[int(far_end)].sum()
        T["off_deep"][i] = e1 - O[:, 1].max() if far_end else O[:, 1].min() - e0
        T["off_rim"][i], T["def_rim"][i] = np.hypot(*(O.mean(0) - rim)), np.hypot(*(D.mean(0) - rim))
        T["off_past"][i] = (O[:, 1] > div).sum() if far_end else (O[:, 1] < div).sum()
    t = lambda k, fn=np.mean: _summary(T[k], fn); tvalid = np.isfinite(T["gap"])
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = np.where(T["small"] > 0, T["big"] / T["small"], np.nan)
    out.update({"team_valid_s": int(tvalid.sum()) / fps, "team_centre_gap_m__mean": t("gap"), "team_centre_gap_along_m__mean": t("gap_y"), "team_spread_larger_m__mean": t("big"),
                "team_spread_smaller_m__mean": t("small"), "team_spread_ratio__mean": _summary(ratio, np.mean), "cross_team_nearest_m__mean": t("cross"),
                "cross_team_within_2m__mean": t("cross2"), "team_people_larger__mean": t("nbig"), "team_people_smaller__mean": t("nsmall"),
                "team_more_than_five_share": t("over5"), "other_group_people__mean": t("other")})
    if offense is not None and far_end is not None:
        rvalid = np.isfinite(T["off_spread"])
        with np.errstate(invalid="ignore"):
            cross = _first_time(T["off_past"] >= 1, rvalid, fr, fps)
        out.update({"offense_spread_m__mean": t("off_spread"), "defense_spread_m__mean": t("def_spread"), "offense_hull_area_m2__mean": t("off_hull"),
                    "defense_hull_area_m2__mean": t("def_hull"), "defender_gap_m__mean": t("dgap"), "most_open_gap_m__mean": t("open"),
                    "defenders_in_attacked_paint__mean": t("def_paint"), "offense_in_attacked_paint__mean": t("off_paint"), "offense_deepest_to_end_m__mean": t("off_deep"),
                    "offense_centre_to_rim_m__mean": t("off_rim"), "defense_centre_to_rim_m__mean": t("def_rim"), "offense_first_cross_half_s": cross})
    return out


# ------------------------------------------------------------------------------------------------------ pair level

def _longest_run(frames, ok) -> int:
    """Length in frames of the longest stretch of consecutive frame numbers on which ok is true."""
    best = cur = 0; prev = None
    for f, o in zip(np.asarray(frames).tolist(), np.asarray(ok).tolist()):
        cur = (cur + 1 if prev is not None and f == prev + 1 and cur else 1) if o else 0
        best = max(best, cur); prev = f
    return best


def pair_params(a: dict, b: dict, ranges, fps: float = FPS) -> dict:
    """{parameter name: value or None} of the pair family for two tracks over one window.
    a, b = states of track_states ({"frames", "x", "y", "vx", "vy", "speed"}); ranges = frame ranges of the window.
    Every value is None when the two have less than PAIR_MIN_COMMON_S of common time (frames of the window in which
    both have a court position). The bearing is the direction from a to b, so swapping the two turns every bearing by
    180 degrees and leaves its changes as they are: all values are the same for (a, b) and (b, a)."""
    out = {n: None for n in names("pair")}
    fr = window_frames(ranges)
    ia = np.flatnonzero(np.isin(a["frames"], fr) & np.isfinite(a["x"]) & np.isfinite(a["y"]))
    ib = np.flatnonzero(np.isin(b["frames"], fr) & np.isfinite(b["x"]) & np.isfinite(b["y"]))
    f, ja, jb = np.intersect1d(np.asarray(a["frames"])[ia], np.asarray(b["frames"])[ib], return_indices=True)
    if len(f) < max(PAIR_MIN_COMMON_S * fps, 2):
        return out
    ia, ib = ia[ja], ib[jb]; dx, dy = b["x"][ib] - a["x"][ia], b["y"][ib] - a["y"][ia]; d = np.hypot(dx, dy)
    out.update({"pair_common_s": len(f) / fps, "pair_dist_m__mean": float(d.mean()), "pair_dist_m__std": float(d.std()), "pair_dist_m__min": float(d.min()),
                "pair_dist_m__p10": float(np.percentile(d, 10)), "pair_dist_m__median": float(np.median(d)), "pair_dist_m__max": float(d.max())})
    if len(d) >= 2 * EDGE:
        out["pair_dist_change_m"] = float(np.median(d[-EDGE:]) - np.median(d[:EDGE]))
    closing = -params._rate(params._smooth(d, frames=f), f, fps); closing = closing[np.isfinite(closing)]
    if len(closing) >= MIN_SAMPLES:
        out["pair_closing_speed_mps__mean"], out["pair_closing_speed_mps__max"], out["pair_opening_speed_mps__max"] = float(closing.mean()), float(closing.max()), float((-closing).max())
    near = d < NEAR_M; step = np.diff(f) == 1
    out.update({"pair_time_within_2m_s": float(near.sum() / fps), "pair_share_within_2m": float(near.mean()), "pair_longest_within_2m_s": _longest_run(f, near) / fps,
                "pair_entries_within_2m": float((step & ~near[:-1] & near[1:]).sum())})
    # bearing: only at BEARING_MIN_DIST_M or more apart, and only between frames of one run of consecutive such frames
    far = d >= BEARING_MIN_DIST_M; th = np.arctan2(dy, dx); wrap = lambda x: (x + np.pi) % (2 * np.pi) - np.pi
    ok = step & far[:-1] & far[1:]
    if ok.sum() >= MIN_SAMPLES:
        out["pair_bearing_change_deg"] = float(np.degrees(wrap(np.diff(th))[ok].sum()))
    run = np.r_[0, np.cumsum(~ok)]; travel = 0.0; seconds = 0.0
    for r in np.unique(run):
        i = np.flatnonzero(run == r)[::BEARING_STEP]
        if len(i) >= 2 and far[i].all():
            travel += float(np.abs(wrap(np.diff(th[i]))).sum()); seconds += (f[i[-1]] - f[i[0]]) / fps
    if seconds > 0:
        out["pair_bearing_travel_deg"] = float(np.degrees(travel)); out["pair_bearing_rate_dps__abs_mean"] = float(np.degrees(travel) / seconds)
    va, vb = np.stack([a["vx"][ia], a["vy"][ia]], 1), np.stack([b["vx"][ib], b["vy"][ib]], 1); rel = np.hypot(*(va - vb).T)
    out["pair_relative_speed_mps__mean"] = _summary(rel, np.mean)
    sa, sb = np.hypot(*va.T), np.hypot(*vb.T)
    with np.errstate(invalid="ignore", divide="ignore"):
        cos = np.where((sa > MOVING_MPS) & (sb > MOVING_MPS), (va * vb).sum(1) / (sa * sb), np.nan)
    out["pair_heading_alignment__mean"] = _summary(cos, np.mean)
    return out


def pairs_in_window(states: dict, ranges, fps: float = FPS) -> dict:
    """{(id a, id b): pair_params} for every unordered pair of tracks (a < b) that has values in the window."""
    fr = window_frames(ranges); ids = sorted(t for t, s in states.items() if (np.isin(s["frames"], fr) & np.isfinite(s["x"])).sum() >= PAIR_MIN_COMMON_S * fps)
    out = {}
    for i, ta in enumerate(ids):
        for tb in ids[i + 1:]:
            p = pair_params(states[ta], states[tb], ranges, fps)
            if p["pair_common_s"] is not None:
                out[(ta, tb)] = p
    return out


# -------------------------------------------------------------------------------------------------- aggregates, text

def distribution(values) -> dict:
    """What can be said about one parameter across a handful of units: how many have a value, and the smallest, the
    median and the largest. No mean with an error bar and no test: see the note of the caller on n."""
    v = np.array([x for x in values if x is not None and np.isfinite(x)], float)
    if not len(v):
        return {"n": 0, "min": None, "median": None, "max": None}
    r = lambda x: round(float(x), 3)
    return {"n": int(len(v)), "min": r(v.min()), "median": r(np.median(v)), "max": r(v.max())}


BEGIN, END = "<!-- context families: begin (written by tools/vision/params_by_possession.py) -->", "<!-- context families: end -->"


def markdown(agg: dict | None = None) -> str:
    """The two context families as sections of results/vision/params_catalogue.md, between the markers BEGIN and END.
    agg = the aggregate written by tools/vision/params_by_possession.py (results/vision/params_context_<game>.json);
    without it only the definitions are printed."""
    n = counts(); fam = (agg or {}).get("families", {}); pos = (agg or {}).get("possessions", {})
    L = [BEGIN, "", "# Context families: team possession and player pair", "",
         "Written by `tools/vision/params_by_possession.py --md` from `src/msu_alpha/vision/context.py`; do not edit by hand. Everything above the first marker line is generated by "
         "`tools/vision/params_run.py --md`, which rewrites the whole file: run `params_by_possession.py --md` after it to put these sections back "
         "(it replaces the text between the two marker lines, or adds it at the end when the markers are gone). The definitions are also the `parameters` list of `results/vision/params_context_G30.json`.", "",
         "Decision 04: the catalogue grows by context, and the unit behind \"resolved\" is a possession or a labelled window, not a track id. "
         f"These are the first two context families, **{n['defined']} parameters**: "
         + ", ".join(f"{k} `{f}`" for f, k in n["defined_by_family"].items()) + ". "
         "The bullet under \"Not in the catalogue yet\" above that lists player-pair and team-possession parameters is generated from `params.py` and is out of date for these two; labelled-action-window parameters are still missing.", "",
         "| Count | Parameters | Meaning |", "|---|---|---|",
         f"| defined | {n['defined']} | Name, unit, definition, needs and tier in `context.catalogue()`. |",
         "| measured | 0 | No error card exists for a context parameter: the jitter replay of `param_error.py` has not been run through them. |",
         "| resolved | 0 | Needs an error card and the spread between many possessions. |", "",
         f"**Tier of every parameter: `{TIER}`.** Nothing is checked against truth. Positions and speeds are the per-track catalogue's "
         "(same ground point, same smoother, runs cut at holes and new registrations), so every limit stated above for them holds here too.", "",
         f"Words used below: *people* = tracked people with a court position inside the lines in that frame (referees and anyone else standing on the floor included; people beside the court are left out); "
         f"a *valid frame* has at least {MIN_PEOPLE} people; a summary needs {MIN_SAMPLES} frames with a value. The broadcast camera shows part of the floor, so people outside the picture are missing from every value.", ""]
    if agg:
        L += [f"Run behind the coverage and ranges below: {agg.get('clip')}. {pos.get('touching_the_clip')} possessions of the play-by-play touch the clip; {pos.get('used')} have "
              f"{pos.get('min_seconds_inside')} s or more inside it and are used ({pos.get('whole')} whole, {pos.get('cut_by_a_clip_edge')} cut by a clip edge). "
              f"**With {pos.get('used')} possessions of one clip of one game nothing statistical can be said.** The ranges show that the parameters produce values of a believable size, no more; "
              "no difference between teams on offense or between possession results is reported, and none should be read into them.", ""]
        for t in agg.get("cautions", []):   # one paragraph each
            L += [f"**Caution.** {t}", ""]
    for f, title in FAMILY_TITLES.items():
        a = fam.get(f, {}); cov = a.get("coverage", {}); dist = a.get("across_possessions", {})
        L += [f"## {title}", "", f"{len(names(f))} parameters." + (f" Flag: {_FLAG[f]}." if _FLAG[f] else "")
              + (f" Coverage in this run: {cov['share_of_possession_seconds_with_a_value']:.0%} of the possession-seconds have a value ({cov.get('how', '')})." if cov.get("share_of_possession_seconds_with_a_value") is not None else "")
              + (f" {a['not_computed']}" if a.get("not_computed") else ""), ""]
        head = "| Parameter | Unit | Possessions with a value | Smallest | Median | Largest | Definition |" if dist else "| Parameter | Unit | Definition |"
        L += [head, "|---|---|---|---|---|---|---|" if dist else "|---|---|---|"]
        for name, fam_, u, d in PARAMS:
            if fam_ != f:
                continue
            if dist:
                x = dist.get(name, {"n": 0}); g = lambda k: "" if x.get(k) is None else f"{x[k]:g}"
                L.append(f"| `{name}` | {u} | {x['n']} | {g('min')} | {g('median')} | {g('max')} | {d} |")
            else:
                L.append(f"| `{name}` | {u} | {d} |")
        if f == "pair" and dist:
            L += ["", "For the pair family the value of a possession is the median over its pairs, so the three columns are the smallest, middle and largest of those medians. "
                  "A pair is two track ids, and an id is a tracklet, not a player."]
        L.append("")
    if agg and agg.get("not_done"):
        L += ["## Context families: not done", ""] + [f"- {t}" for t in agg["not_done"]] + [""]
    L.append(END)
    return "\n".join(L) + "\n"


def splice_markdown(text: str, section: str) -> str:
    """The catalogue file's text with the context section put in: in place of what stands between the markers, or at the
    end when the file has none. Everything outside the markers is returned unchanged. A begin marker whose end marker
    is gone (a cut-off file) is replaced from the begin marker to the end of the text, so a second copy is never added."""
    i = text.find(BEGIN); j = text.find(END, i) if i >= 0 else -1
    if i >= 0 and j > i:
        return text[:i] + section.rstrip("\n") + text[j + len(END):]
    if i >= 0:
        return text[:i] + section
    return text.rstrip("\n") + "\n\n" + section
