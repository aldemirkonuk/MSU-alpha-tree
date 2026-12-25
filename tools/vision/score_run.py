#!/usr/bin/env python3
"""Court check of the scorer on the private clicked frames (decision record 06, first step); aggregates to results/vision/validation.json.

  PYTHONPATH=src python tools/vision/score_run.py [ANCHOR_DIR] [OUT.json] [PRIVATE_DIR]

Reads the two click files of the anchor page (training games G32 and G35) and nothing else from that folder: every fit is
made here, from the clicks, through the reviewed fixed-centre camera of record 02 (ptz.resolve_names for the point names,
ptz.solve_centre for the one centre of a game, ptz.fit_points for a frame's pan, tilt and focal length; the per-game
procedure with its 6 px gate is solve_game of tools/vision/ptz_from_clicks.py). No saved fit is trusted.
Out come report lines (value, unit, tier, interval, n, games, view class, coverage, read count):
  1. in-sample: the clicks against their own frame's fit, in pixels and in metres on the floor;
  2. leave-one-out on frames with 6 or more points: each click against a fit that never saw it (the centre and every frame
     solved again without the point), and the same for the free homography that the camera model replaces;
  3. an injected 0.5 m shift, to see that the reported error moves by what was injected.
The read goes through the game guard and is logged; per-frame rows stay in the private folder."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np
from msu_alpha.vision import court, ptz, score

# The reviewed per-game solve lives in the sibling tool; a second copy here would drift. Loaded by file, so that importing
# this module (the tests do) leaves sys.path alone.
_spec = importlib.util.spec_from_file_location("_ptz_from_clicks_for_score_run", Path(__file__).resolve().parent / "ptz_from_clicks.py")
_sibling = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_sibling)
GATE_PX, solve_game = _sibling.GATE_PX, _sibling.solve_game

ANCHOR = Path.home() / "MSU-Alpha-3-private" / "work" / "vision_m0" / "anchor_tool"
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "vision" / "validation.json"
REVIEWED = ROOT / "results" / "vision" / "ptz_from_clicks_g32_g35.json"   # the reviewed first step of record 02 on the same clicks
CLICK_FILES = ("points_1.json", "points_2.json")
GAME_OF = {"Minnesota": "G32", "Nebraska": "G35"}                  # frame-name prefix of the anchor page -> game code
SHAPE = (720, 1280)                                                # the anchor page showed 1280 x 720 stills
SHIFT_M = 0.5


def read_clicks(anchor: Path) -> dict[str, dict[str, dict]]:
    """{game: {frame: clicks}} from the click files. A frame whose prefix names no game of GAME_OF is an error, and so is a
    frame that is in both files (the second would silently replace the first)."""
    out: dict[str, dict] = {g: {} for g in GAME_OF.values()}
    for click_file in CLICK_FILES:
        for name, clicks in json.loads((Path(anchor) / click_file).read_text()).items():
            prefix = name.rsplit("_", 1)[0]
            if prefix not in GAME_OF:
                raise ValueError(f"{click_file}: the frame prefix {prefix!r} names no game of GAME_OF; refusing to guess the game")
            if name in out[GAME_OF[prefix]]:
                raise ValueError(f"{click_file}: a frame of this name is already in an earlier click file")
            out[GAME_OF[prefix]][name] = clicks
    return out


def leave_one_out(frames: dict[str, dict], C: np.ndarray, name: str, shift_m: float = SHIFT_M) -> dict[str, list]:
    """Each clicked point of one frame held out in turn, metres on the floor. loo_m: the centre and every frame solved again
    without the point (ptz.solve_centre), the held-out click back-projected through that frame's camera. free_loo_m: a free
    homography through the frame's remaining points. *_shift_m: the same with the court moved by shift_m along x."""
    X, img = frames[name]["court"], frames[name]["img"]
    others = [(f["court"], f["img"]) for k, f in frames.items() if k != name]
    out = {"loo_m": [], "loo_shift_m": []}
    for p in range(len(X)):
        keep = np.arange(len(X)) != p
        Cj, par, _ = ptz.solve_centre(others + [(X[keep], img[keep])], C0=C)
        H = ptz.homography(Cj, *par[-1])
        out["loo_m"].append(float(score.court_error_m(H, img[p:p + 1], X[p:p + 1])[0]))
        out["loo_shift_m"].append(float(score.court_error_m(score.shift_h(H, shift_m, 0.0), img[p:p + 1], X[p:p + 1])[0]))
    out["free_loo_m"] = score.loo_error_m(X, img).tolist()
    return out


def frame_rows(anchor: Path) -> list[dict]:
    """One private row per clicked frame: game, points, how the frame fared in its game's solve and the scorer's numbers."""
    c, rows = court.court_block(), []
    for game, clicks in read_clicks(anchor).items():
        if not clicks:
            continue
        s = solve_game(clicks, c)
        dropped = {d[0] for d in s["dropped"]}
        for name, cl in clicks.items():
            fit = s["frames"].get(name) or s["few"].get(name)
            row = {"frame": name, "game": game, "n_points": sum(k in ptz.landmarks(c) for k in cl),
                   "status": "centre solve" if name in s["frames"] else "fitted after the centre" if name in s["few"] else "not this camera" if name in dropped else "not fitted"}
            if fit is not None:
                both = all(any(k.startswith(pair) for k in fit["names"]) for pair in ("FT_end", "Base_corner"))
                row.update(end=fit["end"], relative=fit["s_ft"] * fit["s_base"] if both else 0, rms_px=fit["rms_px"], runner_up_px=fit["runner_up_px"],
                           decided=score.naming_decided(fit))
            if row.get("decided"):
                H = ptz.homography(s["C"], fit["pan"], fit["tilt"], fit["f"])
                row["view"] = score.view_class(H, SHAPE)
                row["fit_px"] = np.linalg.norm(court.apply_h(H, fit["court"]) - fit["img"], axis=1).tolist()
                row["fit_m"] = score.court_error_m(H, fit["img"], fit["court"]).tolist()
                row["fit_shift_m"] = score.court_error_m(score.shift_h(H, SHIFT_M, 0.0), fit["img"], fit["court"]).tolist()
                if name in s["frames"] and len(fit["names"]) >= score.MIN_POINTS_LOO:
                    row.update(leave_one_out(s["frames"], s["C"], name))
            rows.append(row)
    return rows


def lines_for(rows: list[dict], reads: dict[str, int]) -> list[dict]:
    """Report lines for both games together and, where a game has data, per game."""
    out = []
    for games in (sorted(reads), *([g] for g in sorted(reads))):
        sel = [r for r in rows if r["game"] in games]
        rc = max(reads[g] for g in games)

        def add(name, key, unit, tier, stat, note, pooled=True):
            use = [r for r in sel if key in r]
            if not use:
                return
            groups = [np.atleast_1d(r[key]) for r in use]
            vals = np.concatenate(groups) if pooled else np.array([float(np.median(g)) for g in groups])
            views = {r["view"] for r in use if "view" in r}
            view = views.pop() if len(views) == 1 else "mixed" if views else "not classified"
            value = {"median": np.median, "p90": lambda v: np.percentile(v, 90), "max": np.max}[stat](vals)
            interval = score.median_interval(groups if pooled else [np.array([v]) for v in vals]) if stat == "median" else None
            n_note = f"n = clicked points on {len(use)} frames" if pooled else "n = frames (per-frame median over its points)"
            out.append(score.report_line(f"{name}_{stat}", value, unit, tier, len(vals), games, view, len(use) / len(sel), rc, interval, f"{note}; {n_note}"))

        model = ("fixed-centre pan-tilt-zoom camera fitted to the clicks (one centre per game, three numbers per frame), point names read by ptz.resolve_names; "
                 "frames the game's centre fits within the gate")
        add("court_ptz_click_error_in_sample", "fit_px", "px", "computable", "median", f"in-sample: the fit used these clicks; {model}", pooled=False)
        for stat in ("median", "p90"):
            add("court_ptz_error_in_sample", "fit_m", "m", "computable", stat, f"in-sample: the fit used these clicks; {model}")
        loo = "frames with 6 or more points; the point names were read on all points of the frame; a harness test at this n, not a result"
        for stat in ("median", "p90", "max"):
            add("court_error_leave_one_out", "loo_m", "m", "measured-dev", stat,
                f"each click against a fit that never saw it: the centre and every frame of the game solved again without the point; {model}; {loo}")
        for stat in ("median", "p90", "max"):
            add("court_free_homography_error_leave_one_out", "free_loo_m", "m", "measured-dev", stat,
                f"the method the camera model replaces, for comparison: each click against a free homography through the other points of its frame; same frames and point names; {loo}")
    return out


def stats3(v) -> dict:
    v = np.asarray(v, float)
    return {"n": int(len(v)), "median": round(float(np.median(v)), 3), "p90": round(float(np.percentile(v, 90)), 3), "max": round(float(v.max()), 3)} if len(v) else {"n": 0}


def agreement(rows: list[dict], reviewed: Path = REVIEWED) -> dict:
    """The leave-one-out numbers of this run against the reviewed result file of record 02 on the same clicks (pooled, frames
    with 6 or more points). The loop here is this tool's own, the per-game solve is shared, so this checks the loop."""
    if not Path(reviewed).exists():
        return {"run": False, "passed": None, "note": "the reviewed result file is not there"}
    want = json.loads(Path(reviewed).read_text())["pooled"]["held_out_point_m"]
    got = {"ptz_joint": stats3([v for r in rows for v in r.get("loo_m", [])]), "free_homography": stats3([v for r in rows for v in r.get("free_loo_m", [])])}
    same = all(got[k].get(q) is not None and want[k]["n"] == got[k]["n"] and abs(got[k][q] - want[k][q]) <= 0.0015 for k in got for q in ("median", "p90", "max"))
    return {"run": True, "this_run": got, "reviewed_file": {k: want[k] for k in got}, "passed": same,
            "note": "results/vision/ptz_from_clicks_g32_g35.json, pooled held_out_point_m; equal n and every figure within 0.0015 m (that file is rounded to 0.001)"}


def build_doc(rows: list[dict], reads: dict[str, int], refused: dict[str, bool], reviewed: Path = REVIEWED) -> dict:
    """The public document from the private rows: report lines, frame counts and the acceptance entries. A number that no
    frame could give (no frame with 6 or more points, no decided frame) is None with passed None: not measured is not a fail,
    and never a crash after the read was logged."""
    lines = lines_for(rows, reads)

    def med(key):
        vals = [v for r in rows for v in r.get(key, [])]
        return float(np.median(vals)) if vals else None
    before = {"in_sample": med("fit_m"), "leave_one_out": med("loo_m")}
    after = {"in_sample": med("fit_shift_m"), "leave_one_out": med("loo_shift_m")}
    rise = {k: None if before[k] is None else round(after[k] - before[k], 3) for k in before}
    met = {k: None if v is None else bool(abs(v - SHIFT_M) <= 0.05) for k, v in rise.items()}
    cat = score.catalogue_tiers()
    count = lambda status: sum(r["status"] == status for r in rows)
    n_loo = sum("loo_m" in r for r in rows)
    return {
        "note": "Scorer of decision record 06, first step: court error against hand-clicked points on training games " + " and ".join(sorted(reads)) + ". Aggregates only. "
                "Every fit is made by this run from the clicks with the fixed-centre camera of record 02; no saved fit is read. "
                f"With {n_loo} frame(s) of 6 or more points the leave-one-out number tests the harness; it is not a result. Tiers: " + " < ".join(score.TIERS) + ".",
        "frames": {"clicked": len(rows), "with_4_or_more_points": sum(r["n_points"] >= 4 for r in rows),
                   "in_centre_solve": count("centre solve"), "fitted_after_the_centre_3_points": count("fitted after the centre"),
                   "dropped_not_this_camera": count("not this camera"), "not_fitted": count("not fitted"),
                   "scored_in_sample": sum("fit_m" in r for r in rows), "leave_one_out_6_or_more_points": n_loo,
                   "naming_not_decided": sum(r.get("decided") is False for r in rows),
                   "naming_opposite_sides": sum(r.get("relative") == -1 and r.get("decided", False) for r in rows),
                   "rule": f"a frame is in when its game's one camera centre fits its clicks within {GATE_PX:g} px rms (gate of the reviewed tool) and the best other reading of "
                           f"its point names fits at least {score.RESOLVE_RATIO:g} times worse; both chosen after seeing these frames"},
        "view_class_rule": f"tight when the middle row of the picture spans less than one half-court length ({score.tight_below_m():.2f} m); a scorer proposal, not an owner definition",
        "lines": lines,
        "acceptance": {
            "old_check_reproduced_px": {"run": False, "passed": None, "expected": [1.3, 10.2],
                                        "note": "not run any more: the 1.3 and 10.2 px of record 06 are the clicks against the hand fits and line-refined fits that the old fit "
                                                "tool saved before its naming fix, and this tool no longer reads saved fits. The line-refined fit cannot be made from clicks "
                                                "(it needs the picture). The last run that read them gave 1.31 and 10.29 px (earlier version of this file, in the git history)"},
            "injected_shift_m": {"injected": SHIFT_M, "median_rise_m": rise, "passed_in_sample": met["in_sample"], "passed_leave_one_out": met["leave_one_out"],
                                 "passed": None if None in met.values() else all(met.values()),
                                 "median_error_before_m": {k: None if v is None else round(v, 3) for k, v in before.items()},
                                 "note": "the shift adds to each error as a vector, so the median rises by the shift minus at most twice the median error before it; "
                                         "the line can only hold where that error is under 0.025 m, and is exact on clean synthetic clicks (tests/vision/test_score.py); "
                                         "where it is not met on the real errors the record owner has to decide where it applies"},
            "leave_one_out_agrees_with_reviewed_result": agreement(rows, reviewed),
            "catalogue_tiers": {**cat, "passed": cat["highest"] == "computable" and sum(cat["per_tier"].values()) == cat["n"],
                                "note": "n is counted from params.catalogue() when this ran; the pass is on the tiers (every parameter has one, none above computable), "
                                        "not on a count (record 06 wrote 639; the code is the source of the count)"},
            "game_guard": {"holdout_without_flag_refused": refused["G25"], "gold_with_flag_refused": refused["G01"], "passed": all(refused.values())},
            "identity_swap_lowers_AssA": "not scored here (id_score.py)",
        },
    }


def main():
    anchor = Path(sys.argv[1]) if len(sys.argv) > 1 else ANCHOR
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    private = Path(sys.argv[3]) if len(sys.argv) > 3 else score.READ_LOG.parent
    reads = score.guard(sorted(set(GAME_OF.values())), "court check: clicked anchor points, fitted here (tools/vision/score_run.py)")
    refused = {}
    for games, flag in ((["G25"], None), (["G01"], "trying a gold game with a reason given")):
        try:
            score.guard(games, "guard self-check, no data is opened", flag)
            refused[games[0]] = False
        except score.GameRefused:
            refused[games[0]] = True
    rows = frame_rows(anchor)
    private.mkdir(parents=True, exist_ok=True)
    (private / "court_frame_rows.json").write_text(json.dumps(rows, indent=1))
    doc = build_doc(rows, reads, refused)
    lines = doc["lines"]
    out.write_text(json.dumps(doc, indent=1) + "\n")
    for ln in lines:
        print(f'{ln["name"]:48s} {ln["value"]:8.3f} {ln["unit"]:3s} {ln["tier"]:13s} n={ln["n"]:3d} {",".join(ln["games"]):8s} {ln["view_class"]:6s} cov={ln["coverage"]:.2f} reads={ln["read_count"]} {ln["interval"]}')
    print(json.dumps(doc["frames"], indent=1)); print(json.dumps(doc["acceptance"], indent=1))


if __name__ == "__main__":
    main()
