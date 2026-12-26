#!/usr/bin/env python3
"""Who is on the floor, asked of the court camera instead of the colour under the feet (decision record 03). Reads no video.

  export PYTHONPATH=src; P=PRIVATE_DIR
  python tools/vision/floor_test.py flags --runs RUNS --ptz PTZ --game G32 --out $P/flags.json
  python tools/vision/floor_test.py trial --runs RUNS --ptz PTZ --game G32 --only today,camera_0.5m --out $P/trial.json
  python tools/vision/floor_test.py freeze --files $P/trial1.json,$P/trial2.json --rule $P/rule.json --out $P/frozen.json
  python tools/vision/floor_test.py confirm --runs RUNS --ptz PTZ --game G34 --frozen $P/frozen.json --out $P/confirm_G34.json
RUNS holds the vclips_* files of the clips notebook, PTZ the ptzloo_* records of the registration notebook. Every output is an
aggregate and still belongs in a private folder until it has been looked at. Training games only.

Two flags. COLOUR is the saved one (m0_track.foot_on_floor: at least 30 percent of a strip under the box has the floor's
colour). CAMERA: the middle of the box's bottom edge, read as a floor point, is below the horizon and at most `margin` metres
outside the court rectangle. It exists on frames with an accepted camera or one filled by the adopted gap bridge; every other
frame keeps the colour flag. Track positions keep to accepted cameras, so in a trial the flag is the only thing that changes.

Hidden feet. A box ends where the body stops being seen. When the lowest part of the body is covered, or the feet are in the air,
the point read is where the line of sight over that height meets the floor: AWAY from the camera, never towards it. A player at
the far line is thus pushed out of the court and someone in front of the near line is pulled in. hidden_feet() gives the size.

Judging is track_diagnose.py's own: passes(), swap_signs() and crossings(), the scenes of the earlier settings. Those scenes are
cut from stretches in which the colour flag never failed, so they can show harm of the new flag and not its gain. confirm looks
at its preconditions first, writes its markers before it runs any setting, and refuses a second time. flags and trial are closed
to the games kept for it. Two conditions of the rule are met by construction and show nothing: more boxes for a flag that lets
more in, and fewer speed breaks for gate_lost, which uses the limit of that very sign.
"""
import argparse, collections, copy, hashlib, json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import id_score, track_diagnose as td
from msu_alpha.vision import camera_track, court, track

MARGINS = (0.25, 0.5, 1.0, 1.5)
OUTSIDE = (-np.inf, -1.0, 0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0, np.inf)   # metres outside the lines, negative inside
GRAPHIC = 0.82                        # rows below this share of the picture hold the score graphic (ptz.BOTTOM_CUT)
FULL_FLOOR = 13                       # ten players and three referees
REPORTED = "gate_hold_camera"         # the same tracker with the colour flag: shown beside the frozen setting, never judged
USED = ("G30", "G31", "G32", "G35")   # no camera, no camera, chosen on, used up
OPEN = ("G30", "G31", "G32")          # flags and trial run on these only: G35 is used up, any other game is kept for confirm
CHOSEN_ON, RULE_OF_CONFIRMATION = "G32", "G35"   # keys of td.RULE
EARLIER_RULE = "bd3bf3b3ffe8cb905aa876a5705cbe2b103f644983f45e9eb27c7b2a4700b057"
MIN_CLIPS, MIN_CAMERA, MIN_PEOPLE, SCENES = 4, 0.5, 15, 150
CODE = (__file__, td.__file__, id_score.__file__, td.team_assign.__file__, track.__file__, court.__file__, camera_track.__file__)
COURT = td.COURT


# ---- the camera's flag ------------------------------------------------------------------------------------------------

def feet(boxes, Hinv, wh=(1280, 720)) -> np.ndarray:
    """Bottom centres of the boxes in court metres; NaN at or above the horizon (the side of it is told by the picture's
    bottom edge, which shows the floor in a main-camera view)."""
    b = np.asarray(boxes, float).reshape(-1, 4); p = np.stack([(b[:, 0] + b[:, 2]) / 2, b[:, 3], np.ones(len(b))], 1) @ Hinv.T
    ref = float(np.array([wh[0] / 2, wh[1], 1.0]) @ Hinv[2]); below = p[:, 2] * np.sign(ref) > 1e-9 * abs(ref)
    out = np.full((len(b), 2), np.nan); out[below] = p[below, :2] / p[below, 2:3]
    return out


def outside_m(xy) -> np.ndarray:
    """Metres outside the court rectangle; inside it minus the distance to the nearest line; infinite for no floor point."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    d = np.stack([np.abs(xy[:, 0]) - COURT["sideline_x_m"], COURT["end_line_y_m"] - xy[:, 1], xy[:, 1] - COURT["far_end_line_y_m"]], 1); d[:, 1] = np.maximum(d[:, 1], d[:, 2]); d = d[:, :2]
    out = np.where((d > 0).any(1), np.hypot(*np.clip(d, 0, None).T), d.max(1))
    return np.where(np.isfinite(xy).all(1), out, np.inf)


def camera_flag(boxes, Hinv, margin: float, wh=(1280, 720)) -> np.ndarray:
    return outside_m(feet(boxes, Hinv, wh)) <= margin


def cameras(clip) -> dict:
    """{frame: picture to court} of the accepted frames and, where add_bridge() ran, the filled ones."""
    return clip.Hinv if clip.Hinv_bridged is None else clip.Hinv_bridged


def with_camera_flag(clip, margin: float):
    """The same clip with the camera's flag on every frame that has a camera. The clip given stays as it is."""
    c, cam = copy.copy(clip), cameras(clip)
    c.at = {f: {**d, "floor": camera_flag(d["box"], cam[f], margin, clip.wh)} if f in cam else d for f, d in clip.at.items()}
    return c


def scenes_with_camera_flag(clips: list, scenes: list, margin: float) -> list:
    """The crossings with the flag of the set-in person asked of the camera too; pictures, boxes and truth are untouched."""
    out = []
    for ci, frames, add, hide, truth in scenes:
        c, cam = clips[ci], cameras(clips[ci])
        out.append((ci, frames, {f: {**d, "floor": camera_flag(d["box"], cam[f], margin, c.wh)} if f in cam else d for f, d in add.items()}, hide, truth))
    return out


# ---- the two flags box by box --------------------------------------------------------------------------------------------

def others_of(d: dict, i: int) -> np.ndarray:
    """The boxes of a frame that show somebody else than box i: confident (0.4), and under IoU 0.5 with it. The detector often
    gives one person several boxes; a second one that ends a little lower must not count as a person in front."""
    v = td.iou_matrix(d["box"][i][None], d["box"])[0]; m = (v < 0.5) & (d["score"] >= 0.4); m[i] = False
    return d["box"][m]


def covered(box, others) -> bool:
    """The lowest fifth of the box is covered for a half or more by one box that ends lower in the picture (stands in front)."""
    o = others[others[:, 3] > box[3] + 1]
    if not len(o):
        return False
    top = box[3] - 0.2 * (box[3] - box[1]); w = np.clip(np.minimum(o[:, 2], box[2]) - np.maximum(o[:, 0], box[0]), 0, None); h = np.clip(box[3] - np.maximum(o[:, 1], top), 0, None)
    return bool((w * h).max() >= 0.5 * (box[2] - box[0]) * (box[3] - top))


def part(xy) -> str:
    """Where a floor point lies: the painted parts are where a colour test of the floor may fail."""
    x, y = xy; ft, lw = COURT["free_throw_line_far_edge_y_m"], COURT["lane_half_width_m"]; div = COURT["division_line_centre_y_m"]
    if abs(x) <= lw and (y <= ft or y >= 2 * div - ft):
        return "lane"
    if np.hypot(x, y - div) <= 1.8288:
        return "centre_circle"
    return "within_1_m_of_a_line_of_the_court_edge" if outside_m([xy])[0] > -1.0 else "elsewhere"


def side(xy) -> str:
    """The line a point outside the court lies beyond (the farther one at a corner)."""
    x, y = xy; d = {"far_sideline": -COURT["sideline_x_m"] - x, "near_sideline": x - COURT["sideline_x_m"], "end_line": max(COURT["end_line_y_m"] - y, y - COURT["far_end_line_y_m"])}
    return max(d, key=d.get)


def box_rows(clips: list, lowest: float = 0.2) -> dict:
    """One entry per person box on a frame with a camera (private, in memory only)."""
    out = collections.defaultdict(list)
    for c in clips:
        cam = cameras(c)
        for f in sorted(cam):
            d = c.at.get(f)
            if d is None:
                continue
            xy = feet(d["box"], cam[f], c.wh); o = outside_m(xy)
            for i in np.where(d["score"] >= lowest)[0]:
                b = d["box"][i]; out["outside"].append(o[i]); out["colour"].append(bool(d["floor"][i])); out["score"].append(d["score"][i])
                out["covered"].append(covered(b, others_of(d, i))); out["cut"].append(b[3] >= GRAPHIC * c.wh[1]); out["filled"].append(f not in c.Hinv)
                out["part"].append(part(xy[i]) if o[i] <= 0 else ""); out["side"].append(side(xy[i]) if 0 < o[i] < np.inf else "")
    return {k: np.array(v) for k, v in out.items()}


def share(a, b):
    return round(float(a) / float(b), 4) if b else None


def compare_flags(clips: list) -> dict:
    """Agreement of the two flags, and by distance outside the lines what the colour lets in."""
    R = box_rows(clips); out = {"frames_with_a_camera": sum(len(cameras(c)) for c in clips), "of_them_filled": sum(len(set(cameras(c)) - set(c.Hinv)) for c in clips), "frames": sum(c.n for c in clips)}
    for name, m in (("boxes_a_track_may_use_score_0.2", R["score"] >= 0.2), ("boxes_an_id_may_start_from_score_0.5", R["score"] >= 0.5)):
        o, k = R["outside"][m], R["colour"][m]; cov, cut, prt, sd = (R[x][m] for x in ("covered", "cut", "part", "side")); T = {"boxes": int(m.sum()), "colour_true": int(k.sum()), "by_margin": {}, "by_metres_outside_the_lines": []}
        for g in MARGINS:
            c = o <= g; T["by_margin"][str(g)] = {"camera_true": int(c.sum()), "agree": share((c == k).sum(), m.sum()), "only_camera": int((c & ~k).sum()), "only_colour": int((~c & k).sum()), "both": int((c & k).sum()), "neither": int((~c & ~k).sum())}
        for a, b in zip(OUTSIDE, OUTSIDE[1:]):
            w = (o > a) & (o <= b); T["by_metres_outside_the_lines"].append({"from": None if a == -np.inf else a, "to": None if b == np.inf else b, "boxes": int(w.sum()), "colour_true": int((w & k).sum()), "colour_true_share": share((w & k).sum(), w.sum())})
        T["inside_the_lines"] = {"colour_false_by_part_of_the_floor": {p: {"boxes": int((prt == p).sum()), "colour_false": int(((prt == p) & ~k).sum()), "share": share(((prt == p) & ~k).sum(), (prt == p).sum())} for p in ("lane", "centre_circle", "within_1_m_of_a_line_of_the_court_edge", "elsewhere")},
                                 "colour_false_by_what_hides_the_feet": {n: {"boxes": int(w.sum()), "colour_false": int((w & ~k).sum()), "share": share((w & ~k).sum(), w.sum())}
                                                                        for n, w in (("lowest_fifth_covered_by_a_box_in_front", (o <= 0) & cov), ("ends_in_the_rows_of_the_score_graphic", (o <= 0) & cut & ~cov), ("neither", (o <= 0) & ~cov & ~cut))}}
        T["outside_the_lines_by_side"] = {s: {"boxes": int((sd == s).sum()), "colour_true": int(((sd == s) & k).sum()), **{f"within_{g}_m": int(((sd == s) & (o <= g)).sum()) for g in MARGINS}} for s in ("far_sideline", "near_sideline", "end_line")}
        out[name] = T
    return out


def hidden_feet(clips: list, shares=(0.05, 0.1, 0.2, 0.3)) -> dict:
    """How far the floor point moves when the lowest `share` of a box is not seen: every confident box inside the lines whose
    feet are neither covered nor cut is shortened from below. toward_far = the movement across the floor away from the camera."""
    got = {(s, h): [] for s in shares for h in ("far_third", "near_third", "all")}; flips = {(s, g): [0, 0] for s in shares for g in MARGINS}
    for c in clips:
        cam = cameras(c)
        for f in sorted(cam)[::5]:
            d = c.at[f]; keep = np.array([d["score"][i] >= 0.5 and d["box"][i][3] < GRAPHIC * c.wh[1] and not covered(d["box"][i], others_of(d, i)) for i in range(len(d["box"]))], bool); b = d["box"][keep]
            if not len(b):
                continue
            p = feet(b, cam[f], c.wh); ins = outside_m(p) <= 0; b, p = b[ins], p[ins]
            for s in shares:
                q = b.copy(); q[:, 3] -= s * (b[:, 3] - b[:, 1]); q = feet(q, cam[f], c.wh); step = np.linalg.norm(q - p, axis=1); o = outside_m(q); third = COURT["sideline_x_m"] / 3
                for x, m, y in zip(p[:, 0], step, p[:, 0] - q[:, 0]):
                    got[s, "all"].append((m, y)); (got[s, "far_third"].append((m, y)) if x < -third else got[s, "near_third"].append((m, y)) if x > third else None)
                for g in MARGINS:
                    flips[s, g][0] += int((o > g).sum()); flips[s, g][1] += len(o)
    return {f"lowest_{round(100 * s)}_percent_hidden": {**{h: {"boxes": len(v), "metres_p10_p50_p90": [round(float(np.nanpercentile([m for m, _ in v], x)), 2) for x in (10, 50, 90)], "share_moved_away_from_the_camera": share(sum(y > 0 for _, y in v), len(v))} for h in ("far_third", "near_third", "all") if (v := got[s, h])},
                                                         "share_of_people_inside_who_would_fail": {str(g): share(*flips[s, g]) for g in MARGINS}} for s in shares}


# ---- the trial ------------------------------------------------------------------------------------------------------------

_B = {"repair": td.Repair(gate_lost=True, hold_size=True, keep_camera_lost=True)}
SETTINGS = {"today": (None, {}), **{f"camera_{m}m": (m, {}) for m in MARGINS}, **{f"camera_{m}m_gate_hold_camera": (m, _B) for m in MARGINS}, "gate_hold_camera": (None, _B)}


def second_boxes(boxes) -> int:
    """How many of the tracked boxes of a frame lie on an earlier one at IoU 0.5 or more: one person under two ids."""
    B = np.asarray(boxes, float).reshape(-1, 4)
    return int((np.triu(td.iou_matrix(B, B), 1) >= 0.5).any(0).sum()) if len(B) > 1 else 0


def people(clips: list, flagged: list, settings: dict) -> dict:
    """Tracked people per frame on the frames of main views with a camera, and why the ids of main views end (the setting's own flag decides what a false flag is)."""
    n, inside, single, away, ends = [], [], [], 0, []
    for c, g in zip(clips, flagged):
        k, q, at = collections.Counter(), collections.Counter(), collections.defaultdict(list); cam = cameras(c); rows = td.replay(g, settings)[0]; ends += td.breaks(g, rows)["ends"]
        for f, _, b, _ in rows:
            if f in cam:
                o = outside_m(feet([b], cam[f], c.wh))[0]; k[f] += 1; q[f] += o <= 0; away += o > 1.5; at[f].append(b)
        main = [f for f in cam if c.main[c.shot_of[f]]]; n += [k[f] for f in main]; inside += [q[f] for f in main]; single += [k[f] - second_boxes(at[f]) for f in main]
    n, inside, single = np.array(n), np.array(inside), np.array(single); T = td.table(ends)
    if not len(n):
        return {"frames": 0}
    return {"frames": len(n), "mean": round(float(n.mean()), 2), "p10_p50_p90": [float(np.percentile(n, q)) for q in (10, 50, 90)], "share_8_to_13": share(((n >= 8) & (n <= FULL_FLOOR)).sum(), len(n)),
            "share_above_13": share((n > FULL_FLOOR).sum(), len(n)), "share_above_13_counting_only_people_inside_the_lines": share((inside > FULL_FLOOR).sum(), len(n)), "share_above_13_without_second_boxes": share((single > FULL_FLOOR).sum(), len(n)), "mean_inside_the_lines": round(float(inside.mean()), 2), "most": int(n.max()),
            "ends_inside_the_picture": {"all": T["inside_the_picture"], **{k: v["n"] for k, v in T["causes"].items()}}, "boxes_more_than_1.5_m_outside_the_lines": away}


def trial(clips: list, names, n: int = SCENES, seed: int = 0) -> dict:
    """Each setting judged exactly as track_diagnose.compare() does, with the kit model and the scenes of the unchanged clips."""
    model = td.kit_model(clips); scenes = {k: td.crossings(clips, k, n, seed) for k in ("cross", "hide")} if clips[0].Hinv else {}; out = {}
    for name in names:
        m, settings = SETTINGS[name]; C = clips if m is None else [with_camera_flag(c, m) for c in clips]
        S = scenes if m is None else {k: scenes_with_camera_flag(clips, v, m) for k, v in scenes.items()}
        out[name] = {**td.judge(C, model, S, settings), "people_per_frame": people(clips, C, settings) if clips[0].Hinv else {"frames": 0}}
        if m is not None:
            out[name]["boxes_of_the_set_in_person_off_the_floor"] = {k: int(sum((~d["floor"]).sum() for x in v for d in x[2].values())) for k, v in S.items()}
    return out


def complete(files: list) -> dict:
    """The trial files joined for freeze(): all from the choosing game, all made by this very code, with every margin of the
    first stage and, unless one of them passes, every margin of the second. A choice from less would not be the written one."""
    res = {}
    for d in files:
        if d.get("game") != CHOSEN_ON or d.get("code_sha256") != fingerprint():
            raise SystemExit(f"a trial file is not of {CHOSEN_ON} or not made by this code")
        if set(res) & set(d["settings"]):
            raise SystemExit("a setting is in two trial files")
        res.update(d["settings"])
    first, second = ([k for k, (m, s) in SETTINGS.items() if m is not None and bool(s) == b] for b in (False, True)); need = ["today", *first]
    if not set(need) - set(res) and not any(held(CHOSEN_ON, res["today"], res[k])["all_hold"] for k in first):
        need += second
    if set(need) - set(res):
        raise SystemExit("settings of the written rule are missing: " + ", ".join(k for k in need if k not in res))
    return res


def held(game_rule: str, today: dict, got: dict) -> dict:
    h = td.passes(game_rule, today, got); return {**h, "all_hold": all(h.values())}


def crowded(today: dict, got: dict) -> bool:
    """The warning sign: more frames with over 13 tracked people than today."""
    return (got["people_per_frame"].get("share_above_13") or 0) > (today["people_per_frame"].get("share_above_13") or 0)


def choose(res: dict) -> tuple[str | None, dict]:
    """(the setting to be confirmed or None, {setting: conditions}) by the rule written before the runs."""
    V = {k: held(CHOSEN_ON, res["today"], v) for k, v in res.items() if SETTINGS[k][0] is not None}
    for stage in ([k for k in V if not SETTINGS[k][1]], [k for k in V if SETTINGS[k][1]]):
        won = [k for k in stage if V[k]["all_hold"]]
        if won:
            return min(won, key=lambda k: (res[k]["ids_in_main_views"], SETTINGS[k][0])), V
    return None, V


# ---- freeze and confirm ------------------------------------------------------------------------------------------------

def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fingerprint() -> dict:
    return {Path(p).name if Path(p) != Path(camera_track.__file__) else "vision/camera_track.py": sha(p) for p in CODE}


def frozen_setting(name: str) -> dict:
    m, s = SETTINGS[name]
    return {"name": name, "margin_m": m, "repair": {k: v for k, v in vars(s["repair"]).items()} if s else None, "scenes_of_each_kind": SCENES, "seed": 0,
            "preconditions": {"clips": MIN_CLIPS, "camera_share_of_main_view_frames": MIN_CAMERA, "different_people_in_clear_stretches": MIN_PEOPLE}, "rule": td.RULE[RULE_OF_CONFIRMATION]}


def digest(setting: dict) -> str:
    return hashlib.sha256(json.dumps(setting, sort_keys=True).encode()).hexdigest()


def readiness(clips: list) -> dict:
    """What the confirmation needs of a game, read from the recorded run and the cameras alone: no setting is run."""
    main = [(c, f) for c in clips for f in c.frames if c.main[c.shot_of[f]]]; cam = share(sum(f in cameras(c) for c, f in main), len(main)) or 0.0
    who = len({p[:2] for p in td.pieces(clips)}) if any(c.Hinv for c in clips) else 0; n = {k: len(td.crossings(clips, k, SCENES, 0)) for k in ("cross", "hide")} if who > 1 else {"cross": 0, "hide": 0}
    out = {"clips": len(clips), "camera_share_of_main_view_frames": cam, "different_people_in_clear_stretches": who, "scenes": n}
    return {**out, "ready": bool(len(clips) >= MIN_CLIPS and cam >= MIN_CAMERA and who >= MIN_PEOPLE and min(n.values()) == SCENES)}


def confirm(game: str, frozen: dict, load, *markers: Path) -> dict:
    """The one reading. load() gives the clips; the markers (beside the frozen file and beside the game's own files, so that a copy
    of the frozen file opens nothing) are written before a setting is run, and any one of them blocks every later call."""
    td.allowed(game)
    if game in USED:
        raise SystemExit(f"{game} cannot confirm: it has no camera, or was used to choose, or is used up")
    if not frozen.get("setting"):
        raise SystemExit("nothing is frozen for confirmation: no setting met the rule")
    s = frozen["setting"]
    if digest(s) != frozen["setting_sha256"] or s["name"] not in SETTINGS or s != json.loads(json.dumps(frozen_setting(s["name"]))):
        raise SystemExit("the setting is not the frozen one")
    if frozen["code_sha256"] != fingerprint():
        raise SystemExit("the code is not the frozen code")
    if not markers:
        raise SystemExit("no place for the marker")
    if done := [m.name for m in markers if m.exists()]:
        raise SystemExit(f"already confirmed once: {done[0]} exists")
    clips = load(); r = readiness(clips)
    if not r["ready"]:
        return {"game": game, "verdict": "not run: a precondition is missing, the game is not used up", "readiness": r}
    for m in markers:
        m.write_text(json.dumps({"game": game, "setting_sha256": frozen["setting_sha256"]}) + "\n")
    res = trial(clips, ["today", s["name"], REPORTED]); h = held(RULE_OF_CONFIRMATION, res["today"], res[s["name"]])
    return {"game": game, "verdict": "confirmed" if h["all_hold"] else "failed", "readiness": r, "conditions": h, "warning_more_frames_above_13": crowded(res["today"], res[s["name"]]), **res}


def outside_the_repository(path: str) -> Path:
    p = Path(path).resolve(); repo = Path(__file__).resolve().parents[2]
    if any(q.exists() and q.samefile(repo) for q in p.parents):
        raise SystemExit("--out is inside the repository: write to a private folder")
    return p


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("what", choices=("flags", "trial", "freeze", "confirm"))
    ap.add_argument("--runs", default=""); ap.add_argument("--ptz", default=""); ap.add_argument("--game", default=""); ap.add_argument("--only", default=""); ap.add_argument("--files", default="")
    ap.add_argument("--rule", default=""); ap.add_argument("--frozen", default=""); ap.add_argument("--out", required=True); a = ap.parse_args(argv); out = outside_the_repository(a.out)

    def load():
        clips = td.load_clips(a.runs, a.game)
        if clips[0].Hinv:
            if not a.ptz:
                raise SystemExit("--ptz is needed: the filled cameras are part of the flag")
            td.add_bridge(clips, a.ptz)
        return clips
    if a.what == "freeze":
        res = complete([json.loads(Path(f).read_text()) for f in a.files.split(",")])
        name, V = choose(res); s = json.loads(json.dumps(frozen_setting(name))) if name else None
        got = {"setting": s, "setting_sha256": digest(s) if s else None, "rule_sha256": sha(a.rule), "earlier_rule_sha256": EARLIER_RULE, "code_sha256": fingerprint(), "conditions_on_G32": V, "warning_more_frames_above_13": {k: crowded(res["today"], res[k]) for k in V}}
    elif a.what == "confirm":
        got = confirm(a.game, json.loads(Path(a.frozen).read_text()), load, Path(a.frozen).with_name("floor_test_confirmed.json"), Path(a.runs) / f"floor_test_confirmed_{a.game}.json")
    else:
        if td.allowed(a.game) not in OPEN:
            raise SystemExit(f"{a.game} is not open to {a.what}: G35 is used up, every other game is kept for the one confirmation")
        clips = load(); got = {"flags": compare_flags(clips), "hidden_feet": hidden_feet(clips)} if a.what == "flags" else {"game": a.game, "code_sha256": fingerprint(), "settings": trial(clips, a.only.split(",") if a.only else list(SETTINGS))}
    text = json.dumps(got, indent=1, default=lambda x: x.item()); out.write_text(text + "\n"); print(text)


if __name__ == "__main__":
    main()
