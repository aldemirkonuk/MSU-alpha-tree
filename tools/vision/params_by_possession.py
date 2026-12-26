#!/usr/bin/env python3
"""Cut one tracked training clip into possessions and compute the context families of msu_alpha.vision.context on each:
team-possession parameters (no team labels; with the colour groups as a separate, flagged set) and pair parameters.
  PYTHONPATH=src python tools/vision/params_by_possession.py --game G30 --possessions PRIVATE/screens/data.js --game-key DetroitMercy
      --clip-start 580 --clip-seconds 120 --tracks CACHE/tracks_G30_....json --kp CACHE/kp_G30_....npz
      --H REG/H_per_frame.npy --H-rows REG/register_rows.json [--teams PRIVATE/teams_v2.json [--offense-group-of-home team_a|team_b]]
      --out PRIVATE_DIR [--agg results/vision/params_context_G30.json] [--md results/vision/params_catalogue.md]
  definitions only, no data read:   ... params_by_possession.py --md results/vision/params_catalogue.md [--agg-in results/vision/params_context_G30.json]
--possessions: the private possession file (window.X = {"games": [{"meta": {"key", "home", "away"}, "possessions": [...]}]}), opened
read-only. Only the game whose key contains --game-key is taken from it, and of each possession only "segs"
([[recording start seconds, duration], ...]), the team on offense and the result; the lines of play and the lineups are never read.
That --game-key names the game --game is stated by the caller, not checked. --game must be a development training game.
--clip-start, --clip-seconds: the recording seconds the tracked clip shows; frame = (recording seconds - clip start) * 30.
--teams: {id: {"team": "team_a" | "team_b" | other}} made on the SAME tracks (ids not in --tracks are refused). The labels are
unsupervised and unvalidated, and fail on clips like G31 (results/vision/team_assign_study.json): their parameters are a flagged set.
--offense-group-of-home: which colour group is the home team. Give it only when a person has seen it on video; without it
the offense-against-defense parameters stay defined and are not computed.
--md: writes the two things this tool owns in the catalogue file and leaves every other byte as it was:
  1. the context sections, from the ONE marker line context.BEGIN ("<!-- context families: begin ... -->") to the closing line
     context.END, which is the file's last line (replaced in place; added at the end when the marker is missing);
  2. the total line, third line of the file, directly under the title: how many parameters are defined in all (per track
     plus context), their tier, and how the file is regenerated (total_line(); an older copy of it is replaced).
Everything else above the marker is written by tools/vision/params_run.py --md, which rewrites the WHOLE file and so drops both:
run this tool with --md after it. tests/vision/test_params.py (test_published_catalogue_files_match_the_code) fails until that is
done: it asks the part above the marker, without the total line, to equal params.markdown(...) byte for byte, and the file to
equal what this tool makes of that text and --agg-in results/vision/params_context_G30.json. No private data is read for --md.
An aggregate written before the sections were added says in its not_done list that they are not in the file; that entry
(NOT_YET_SECTIONS) is left out of the page, where it would be false, and is no longer written into a new aggregate.
--bridged-H, --bridged-rows, --bridged-tracks (opt-in, as in tools/vision/params_run.py): the same clip with short camera gaps filled.
Every value stays measured only; --agg gets one more block, "speed_with_fills": the track frames with a speed, acceleration or
turn rate in the used possessions, measured only and with fills side by side.
Per-possession values go to --out (private). --agg gets aggregates only: counts, coverage and the smallest, median and largest
value across possessions. A clip holds a handful of possessions: nothing statistical can be said, and no comparison between
teams on offense or between results is made or written. Every parameter is tier "computable": no truth is involved."""
import argparse, collections, json, os
import numpy as np
from msu_alpha.vision import context, param_error, params

MIN_INSIDE_S = 5.0  # a possession is used with at least this many seconds inside the clip; not tuned

ap = argparse.ArgumentParser()
for k in ("game", "possessions", "game-key", "tracks", "kp", "H", "H-rows", "teams", "offense-group-of-home", "out", "agg", "md", "agg-in", "bridged-H", "bridged-rows", "bridged-tracks"):
    ap.add_argument("--" + k, default="")
ap.add_argument("--clip-start", type=float, default=0.0); ap.add_argument("--clip-seconds", type=float, default=0.0)
a = ap.parse_args()


TOTAL_START = "**Parameters defined in total: "   # how the total line begins; a line that begins so above the marker is this tool's
NOT_YET_SECTIONS = "The two families are NOT yet sections of results/vision/params_catalogue.md"  # not_done entry of aggregates written before the sections were added


def total_line():
    """The one line under the title of the catalogue file: parameters defined in all, their tier, how to regenerate."""
    per_track, ctx = params.catalogue(), context.catalogue(); tiers = {c["tier"] for c in per_track + ctx}
    if tiers != {params.TIER} or context.TIER != params.TIER:
        raise SystemExit(f"--md: the total line says every parameter is tier '{params.TIER}', but the catalogues hold {sorted(tiers)}; the line must be rewritten first")
    n, m = len(per_track), len(ctx)
    return (f"{TOTAL_START}{n + m}** = {n} per tracked player (the sections that follow) + {m} by possession and by player pair (the context families, from the marker line "
            f"`<!-- context families: begin` near the end of this file). **All {n + m} are tier `{params.TIER}`**: defined and computed, none checked against truth. "
            "To regenerate this file: `tools/vision/params_run.py --md results/vision/params_catalogue.md` writes everything above the marker line and drops the rest, then "
            "`tools/vision/params_by_possession.py --md results/vision/params_catalogue.md --agg-in results/vision/params_context_G30.json` puts this line and the context sections back.")


def put_total_line(text, line):
    """text with `line` as its third line, under the title (first line when the text has no '# ' title). A total line
    already standing above the marker is replaced, so a second copy is never added; nothing else changes."""
    i = text.find(context.BEGIN); head, tail = (text[:i], text[i:]) if i >= 0 else (text, "")
    rows = head.split("\n"); k = 0
    while k < len(rows):
        if rows[k].startswith(TOTAL_START):
            del rows[k: k + 2 if k + 1 < len(rows) and rows[k + 1] == "" else k + 1]
        else:
            k += 1
    head = "\n".join(rows)
    if head.startswith("# ") and "\n\n" in head and head.index("\n\n") == head.index("\n"):
        j = head.index("\n\n") + 2
        return head[:j] + line + "\n\n" + head[j:] + tail
    return line + "\n\n" + head.lstrip("\n") + tail


def write_md(agg):
    text = open(a.md).read() if os.path.exists(a.md) else ""
    if agg and agg.get("not_done"):   # the page would deny its own sections
        agg = agg | {"not_done": [t for t in agg["not_done"] if not t.startswith(NOT_YET_SECTIONS)]}
    new = put_total_line(context.splice_markdown(text, context.markdown(agg)), total_line())   # made in full BEFORE the file is opened for writing:
    with open(a.md, "w") as f:                                                                # a refusal in total_line() must leave the file as it was, not empty
        f.write(new)


if not a.tracks:  # definitions only
    if not a.md:
        raise SystemExit("nothing to do: give the clip inputs (see the top of this file) or --md alone for the definitions")
    write_md(json.load(open(a.agg_in)) if a.agg_in else None); raise SystemExit(0)
param_error.require_training(a.game)  # before anything is read
if not (a.possessions and a.game_key and a.H and a.H_rows and a.out and a.clip_seconds > 0):
    raise SystemExit("a run needs --possessions, --game-key, --clip-start, --clip-seconds, --tracks, --H, --H-rows and --out")
if a.offense_group_of_home and (a.offense_group_of_home not in context.TEAMS or not a.teams):
    raise SystemExit(f"--offense-group-of-home is one of {context.TEAMS} and needs --teams")
if bool(a.bridged_H) != bool(a.bridged_rows) or (a.bridged_tracks and not a.bridged_H):
    raise SystemExit("--bridged-H and --bridged-rows go together, and --bridged-tracks with them")
os.makedirs(a.out, exist_ok=True)

# ---- possessions of this game: segs, team on offense, result; nothing else is taken
raw = open(a.possessions).read(); raw = raw[raw.index("{"):raw.rindex("}") + 1]
games = [g for g in json.loads(raw)["games"] if a.game_key in g["meta"]["key"]]; del raw
if len(games) != 1:
    raise SystemExit(f"--game-key {a.game_key!r} names {len(games)} games of the possession file; it must name one")
side = {games[0]["meta"]["home"]: "home", games[0]["meta"]["away"]: "away"}
poss = [{"segs": p["segs"], "offense": side.get(p["team"], "unknown"), "result": str(p.get("result"))} for p in games[0]["possessions"]]; del games
for p in poss:
    p["ranges"] = context.windows_in_clip(p["segs"], a.clip_start, a.clip_seconds); p["frames_inside"] = int(len(context.window_frames(p["ranges"])))
    p["whole"] = bool(all(s0 >= a.clip_start and s0 + d <= a.clip_start + a.clip_seconds for s0, d in p["segs"]))
touching = [p for p in poss if p["frames_inside"]]; used = [p for p in touching if p["frames_inside"] >= MIN_INSIDE_S * context.FPS]

# ---- the tracked clip, loaded as tools/vision/params_run.py loads it
rows = json.load(open(a.tracks))["tracks"]; Hs = np.load(a.H); reg_rows = params.measured_rows(json.load(open(a.H_rows)))
reg_ok = params.Registered((r[0] for r in reg_rows if r[1] in ("flow", "search")), {r[0] for r in reg_rows if r[1] == "search"})


def by_track(rows):
    by_t = collections.defaultdict(list)
    for f, tid, b, s in rows:
        by_t[tid].append((f, b))
    return {int(t): (np.array([f for f, _ in L]), np.array([b for _, b in L], float)) for t, L in ((t, sorted(L)) for t, L in by_t.items())}


tracks = by_track(rows)
poses = {}
if a.kp:
    z = np.load(a.kp)
    if "box" not in z.files:
        raise SystemExit("--kp: this npz has no 'box' array, so its rows cannot be checked against the boxes of --tracks")
    poses, _ = param_error.poses_from_rows(tracks, z["frame"], z["track"], z["kp"], z["conf"], z["box"])
    poses = params.without_shared_poses(poses, params.shared_poses(tracks, poses))
teams = None
if a.teams:
    t_raw = json.load(open(a.teams)); teams = {int(k): (v["team"] if isinstance(v, dict) else v) for k, v in t_raw.items()}
    if set(teams) - set(tracks):
        raise SystemExit(f"--teams: {len(set(teams) - set(tracks))} labelled ids are not in --tracks; labels of another run are not used")
offense_of = None
if a.offense_group_of_home:
    other = context.TEAMS[1 - context.TEAMS.index(a.offense_group_of_home)]; offense_of = {"home": a.offense_group_of_home, "away": other}

states = context.track_states(tracks, Hs, reg_ok, poses); table = context.by_frame(states)
box_frames = {t: set(fr.tolist()) for t, (fr, _) in tracks.items()}
pair2 = lambda n: n * (n - 1) // 2
FAM = ("possession", "possession_team", "possession_role", "pair")
values = []; cov = collections.Counter(); per_pos = []
# the windows of the file are padded and overlap: how often a frame lies in a used window, and which frames are valid
in_windows = collections.Counter(f for p in used for f in context.window_frames(p["ranges"]).tolist())
is_valid = lambda f: f in table and len(table[f]["id"]) >= context.MIN_PEOPLE
div_y = params._court()["division_line_centre_y_m"]
for p in used:
    fr = context.window_frames(p["ranges"]); c = context.possession_coverage(table, p["ranges"], teams)
    valid_fr = [f for f in fr.tolist() if is_valid(f)]; n_reg = sum(1 for f in fr.tolist() if f in reg_ok)
    shared = sum(1 for f in valid_fr if in_windows[f] > 1)
    v = context.possession_params(table, p["ranges"], teams=teams, offense=(offense_of or {}).get(p["offense"]))
    P = context.pairs_in_window(states, p["ranges"])
    # pair coverage: frames on which at least one valued pair has both positions; pair-frames with boxes, positions, values
    idx = {int(f): i for i, f in enumerate(fr.tolist())}; pres = {}
    for t in {t for pr in P for t in pr}:
        m = np.zeros(len(fr), bool); s = states[t]
        for f in s["frames"][np.isfinite(s["x"]) & np.isin(s["frames"], fr)].tolist():
            m[idx[int(f)]] = True
        pres[t] = m
    any_pair = np.zeros(len(fr), bool)
    for ta, tb in P:
        any_pair |= pres[ta] & pres[tb]
    n_box = np.array([sum(1 for t in box_frames if f in box_frames[t]) for f in fr.tolist()]); n_pos = np.array([len(table[f]["id"]) if f in table else 0 for f in fr.tolist()])
    med = {n: (float(np.median(x)) if len(x) else None) for n in context.names("pair") for x in [[q[n] for q in P.values() if q[n] is not None]]}
    cov.update({"frames": c["frames"], "registered": n_reg, "valid_shared": shared, "with_anyone": c["with_anyone"], "valid": c["valid"], "valid_with_speeds": c["valid_with_speeds"],
                "team_valid": c["team_valid"] or 0, "frames_with_a_valued_pair": int(any_pair.sum()), "pair_frames_both_boxed": int(sum(pair2(int(n)) for n in n_box)),
                "pair_frames_both_positioned": int(sum(pair2(int(n)) for n in n_pos)), "pair_frames_valued": int(round(sum(q["pair_common_s"] for q in P.values()) * context.FPS))})
    values.append({"possession": v, "pair_median": med, "pairs": len(P)})
    per_pos.append({"seconds_inside": round(c["frames"] / context.FPS, 1), "whole": p["whole"], "share_registered": round(n_reg / c["frames"], 3), "share_valid": round(c["valid"] / c["frames"], 3),
                    "share_of_valid_frames_also_in_another_used_possession": round(shared / len(valid_fr), 3) if valid_fr else None,
                    "share_team_valid": None if teams is None else round((c["team_valid"] or 0) / c["frames"], 3), "pairs_with_values": len(P)})

json.dump({"note": "PRIVATE: per-possession values of the context families; not for the repository.", "game": a.game,
           "possessions": [{"ranges": p["ranges"], "offense": p["offense"], "result": p["result"], "whole": p["whole"]} | v for p, v in zip(used, values)]},
          open(os.path.join(a.out, f"context_values_{a.game}.json"), "w"), indent=1)

n_used = len(used); share = lambda k, of="frames": round(cov[k] / cov[of], 4) if cov[of] else None
unique_frames = len(set().union(*[set(context.window_frames(p["ranges"]).tolist()) for p in used])) if used else 0
unique_valid = sum(1 for f in in_windows if is_valid(f))
mostly_shared = sum(1 for x in per_pos if (x["share_of_valid_frames_also_in_another_used_possession"] or 0) > 0.5)
with_people = [f for f in in_windows if f in table]; n_far_frames = sum(1 for f in with_people if table[f]["xy"][:, 1].mean() > div_y)
dist_pos = lambda fam: {n: context.distribution([v["possession"][n] for v in values]) for n in context.names(fam)}
with_value = lambda d: sum(1 for x in d.values() if x["n"] > 0)
families = {
    "possession": {"parameters_defined": len(context.names("possession")), "flag": None,
                   "coverage": {"share_of_possession_seconds_with_a_value": share("valid"),
                                "how": f"frames with at least {context.MIN_PEOPLE} tracked people inside the lines, over all frames of the used possessions",
                                "share_of_possession_seconds_how": "a second that lies in two overlapping windows is counted once per window, above and below",
                                "share_of_the_seconds_in_any_used_possession_with_a_value_each_counted_once": round(unique_valid / unique_frames, 4) if unique_frames else None,
                                "share_registered": share("registered"), "share_with_anyone_inside_the_lines": share("with_anyone"),
                                "share_with_five_speeds_too": share("valid_with_speeds")},
                   "across_possessions": dist_pos("possession")},
    "possession_team": {"parameters_defined": len(context.names("possession_team")), "flag": context.FLAG_TEAM}
    | ({"coverage": {"share_of_possession_seconds_with_a_value": share("team_valid"),
                     "how": f"frames with at least {context.MIN_PER_TEAM} people of each colour group inside the lines, over all frames of the used possessions"},
        "across_possessions": dist_pos("possession_team")} if teams is not None else {"not_computed": "Not computed: no team labels were given."}),
    "possession_role": {"parameters_defined": len(context.names("possession_role")), "flag": context.FLAG_ROLE}
    | ({"coverage": {"share_of_possession_seconds_with_a_value": share("team_valid"), "how": "as the two colour groups; which group is the home team was given by the caller"},
        "across_possessions": dist_pos("possession_role")} if offense_of else
       {"not_computed": "Not computed in this run: which colour group is which team has not been seen on video by anyone (the private kit note is a convention, home in white), "
                        "so offense and defense cannot be told apart."}),
    "pair": {"parameters_defined": len(context.names("pair")), "flag": None,
             "coverage": {"share_of_possession_seconds_with_a_value": share("frames_with_a_valued_pair"),
                          "how": f"frames on which at least one pair with {context.PAIR_MIN_COMMON_S:g} s or more of common time has both positions, over all frames of the used possessions",
                          "share_of_pair_seconds_with_a_distance": share("pair_frames_valued", "pair_frames_both_boxed"),
                          "share_of_pair_seconds_how": "pair-frames of pairs with values, over the pair-frames in which both tracks have a box in the picture (people beside the court included)",
                          "share_of_pair_seconds_both_inside_the_lines": share("pair_frames_both_positioned", "pair_frames_both_boxed")},
             "pairs_with_values_per_possession": context.distribution([v["pairs"] for v in values]),
             "across_possessions_how": "the value of a possession is the median over its pairs; a pair is two track ids (tracklets), not two players",
             "across_possessions": {n: context.distribution([v["pair_median"][n] for v in values]) for n in context.names("pair")}},
}
for f in FAM:
    if "across_possessions" in families[f]:
        families[f]["parameters_with_a_value_in_at_least_one_possession"] = with_value(families[f]["across_possessions"])
        families[f]["parameters_with_a_value_in_every_possession"] = sum(1 for x in families[f]["across_possessions"].values() if x["n"] == n_used)
# ---- does the registration tell the two ends of the floor apart? Two teams attack opposite ends, so possessions of both
# teams that all read the same end say it does not (or that it only ever finds one end); a check of the input, not a finding
ends = [v["possession"]["plays_at_far_end"] for v in values]; n_far, n_near = sum(1 for e in ends if e == 1.0), sum(1 for e in ends if e == 0.0)
both_teams = len({p["offense"] for p in used} & {"home", "away"}) == 2
reg_shares = [x["share_registered"] for x in per_pos]
cautions = []
if both_teams and n_far + n_near >= 2 and min(n_far, n_near) == 0:
    cautions.append(f"All {n_far + n_near} possessions with a reading have the tracked people at the {'far' if n_far else 'near'} end of the floor, although both teams have possessions among them and "
                    "the two teams attack opposite ends. So this court registration either does not tell the two ends apart or finds only one of them. "
                    f"What the numbers of this run show (no video was looked at): in {n_far_frames} of the {len(with_people)} frames of the used windows with a tracked person inside the lines the centre of the people is "
                    f"beyond the division line, and the registered share of a possession runs from {min(reg_shares):.0%} to {max(reg_shares):.0%} (per_possession). Possessions with little registration next to "
                    "well registered ones fit a registration that finds one end only, with the play at the other end left unregistered; that reading is not confirmed. "
                    "Until it is settled, 'near' and 'far' in these values (the two lane shares, the position along the court, the attacked end, the crossing times) name an end of the registration's "
                    "floor map, not a known end of the real floor, and a possession played at the other end may be missing or mapped onto this one.")
if mostly_shared:
    cautions.append(f"{mostly_shared} of the {n_used} used possessions take more than half of their valid frames from frames that also lie in another used possession's window (the windows are padded and overlap; "
                    "per_possession gives the share for each). Their values are then largely a second reading of a neighbour's frames, not of their own play, so fewer than "
                    f"{n_used} separate stretches of play stand behind every 'n = {n_used}' of this file. Counted once, {unique_valid / context.FPS:.1f} s of the {unique_frames / context.FPS:.1f} s in any used window are valid frames; "
                    f"summed over the windows it is {cov['valid'] / context.FPS:.1f} s of {cov['frames'] / context.FPS:.1f} s.")
agg = {
    "note": "Context families of msu_alpha.vision.context on one training clip, cut into possessions by the private play-by-play possession file. Aggregates only. "
            "Every parameter is tier 'computable': defined and computed, checked against no truth, with no error card. "
            f"NOTHING STATISTICAL CAN BE SAID WITH {n_used} POSSESSIONS of one clip of one game: the smallest, median and largest value show that a parameter gives values of a believable size, no more. "
            "No value is split by the team on offense or by the possession result, and no such difference is a finding of this file.",
    "clip": f"training clip {a.game}, {a.clip_seconds:g} s (recording seconds {a.clip_start:g} to {a.clip_start + a.clip_seconds:g}), {len(tracks)} track ids, poses from the keypoint cache" + ("" if a.kp else " not used"),
    "game": a.game, "tier": context.TIER, "counts": context.counts(),
    "counts_meaning": "defined = in context.catalogue(); measured = has an error card with a number (none exists for a context parameter); resolved = needs such a card and many possessions",
    "possessions": {"in_the_game": len(poss), "touching_the_clip": len(touching), "min_seconds_inside": MIN_INSIDE_S, "used": n_used,
                    "left_out_as_too_short_inside": len(touching) - n_used, "whole": sum(1 for p in used if p["whole"]), "cut_by_a_clip_edge": sum(1 for p in used if not p["whole"]),
                    "possession_seconds": round(cov["frames"] / context.FPS, 1), "clip_seconds_in_at_least_one_possession": round(unique_frames / context.FPS, 1),
                    "valid_seconds_summed_over_possessions": round(cov["valid"] / context.FPS, 1), "valid_seconds_each_counted_once": round(unique_valid / context.FPS, 1),
                    "valid_seconds_that_lie_in_two_used_possessions_summed": round(cov["valid_shared"] / context.FPS, 1),
                    "used_possessions_with_most_valid_frames_shared_with_another": mostly_shared,
                    "overlap_note": "the possession windows of the file carry padding, so consecutive windows overlap; possession-seconds count an overlapping second once per possession",
                    "description_only_not_a_comparison": {"by_team_on_offense": dict(collections.Counter(p["offense"] for p in used)), "by_result": dict(collections.Counter(p["result"] for p in used))},
                    "per_possession": per_pos},
    "end_of_floor_check": {"possessions_reading_the_far_end": n_far, "possessions_reading_the_near_end": n_near, "both_teams_have_possessions_among_the_used": both_teams,
                           "frames_of_used_windows_with_anyone_inside_the_lines": len(with_people), "of_them_with_the_centre_of_people_beyond_the_division_line": n_far_frames,
                           "registered_share_of_a_possession_min_max": [min(reg_shares), max(reg_shares)] if reg_shares else None,
                           "what": "a check of the court registration, not a basketball value: possessions of two teams should not all be at one end"},
    "cautions": cautions,
    "interval_note": f"n = {n_used} for every row unless its own n says less. The smallest and largest value stand in for an interval: were the {n_used} possessions independent draws from one population, "
                     f"that range would cover the population median with probability {max(0.0, 1 - 2 * 0.5 ** n_used):.3f}" + (" (order statistics)" if n_used else "") + "; they are consecutive possessions of one clip whose padded windows share frames (see cautions), so they are not independent and the range is a description.",
    "settings": {"min_people_for_a_valid_frame": context.MIN_PEOPLE, "min_per_colour_group": context.MIN_PER_TEAM, "min_frames_for_a_summary": context.MIN_SAMPLES,
                 "pair_min_common_s": context.PAIR_MIN_COMMON_S, "inside_the_lines_only": True, "smoother": params.DEFAULT_SMOOTHER, "none_of_these_is_tuned": True},
    "team_labels": None if teams is None else {"tracks_labelled": len(teams), "tracks_in_a_colour_group": sum(1 for v in teams.values() if v in context.TEAMS),
                                               "note": "unsupervised jersey-colour groups, not validated against labels; they fail on clips like G31 (results/vision/team_assign_study.json)"},
    "parameters": context.catalogue(),
    "families": families,
    "not_done": [
        "No error card for any context parameter: the standing-jitter replay of param_error.py has not been run through them, so measured = 0 and resolved = 0.",
        "Resolved needs the spread between many possessions (decision 04, line 5); a clip gives about six. More tracked training clips are needed before that line can be read.",
        "Offense-against-defense parameters are defined and tested on drawn positions but not computed here: nobody has confirmed on video which colour group is which team."
        if not offense_of else "Offense-against-defense parameters rest on the caller's statement of which colour group is the home team.",
        "The attacked end is a guess from where the tracked people are at the end of the window, not the play-by-play direction; the crossing times are read from the first valid frame, not from the change of possession.",
        "A pair is two track ids. With about 200 ids in two minutes an id is a tracklet, so pair values are not values of two named players.",
        "Referees and anyone else inside the lines count as people in the label-free family; people outside the picture are missing.",
        "The possession windows are the file's (padded, from the game clock read off the broadcast); their start and end were not checked against the video here.",
        "Labelled-action-window parameters (the third context of decision 04) are not built: no owner-confirmed windows exist on a training game.",
        "One clip of one game: nothing here is confirmed on a second clip.",
    ] + (["Whether the court registration tells the two ends of the floor apart (see cautions): not looked into; it is an input of this tool, made elsewhere."] if cautions else []),
}
if a.bridged_H:
    rec = json.load(open(a.bridged_rows)); Hb = np.load(a.bridged_H); bridged = params.bridged_frames(rec, Hb, reg_rows, Hs)
    read = params.read_with_fills(tracks, poses, Hs, reg_ok, by_track(json.load(open(a.bridged_tracks))["tracks"]) if a.bridged_tracks else tracks, Hb, bridged)
    in_play = lambda ranges: params.fill_coverage(read, bridged, len(Hb), rec["limit_frames"], set(context.window_frames(ranges).tolist()))
    agg["speed_with_fills"] = in_play([r for p in used for r in p["ranges"]]) | {
        "scope": "every track, frames in any used possession counted once; people outside the lines are counted here and not in the families, so the numbers differ from the coverage blocks",
        "per_possession": [{"track_frames": c["track_frames"], **{s: {"measured_only": v["measured_only"]["track_frames"], "with_fills_using_no_filled_camera": v["with_fills"]["of_them_using_no_filled_camera"],
                                                                     "with_fills_using_a_filled_camera": v["with_fills"]["of_them_using_a_filled_camera"]} for s, v in c["signals"].items()}}
                           for c in (in_play(p["ranges"]) for p in used)]}
if a.agg:
    json.dump(agg, open(a.agg, "w"), indent=1); print("wrote", a.agg)
if a.md:
    write_md(agg); print("updated", a.md)
print(json.dumps({"used": n_used, "touching": len(touching), "coverage": {f: families[f].get("coverage", {}).get("share_of_possession_seconds_with_a_value") for f in FAM},
                  "defined": context.counts()["defined_by_family"]}, indent=1))
