#!/usr/bin/env python3
"""Court check of the scorer on the private clicked frames (decision record 06, first step); aggregates to results/vision/validation.json.

  PYTHONPATH=src python tools/vision/score_run.py [ANCHOR_DIR] [OUT.json]

Reads the two click files of the anchor page (training games G32 and G35) and the homographies the old fit tool saved.
Three things come out, each as report lines (value, unit, tier, interval, n, games, view class, coverage, read count):
  1. the old check again: clicks against the old hand fit and the old line-refined fit, in pixels and in metres, under the
     naming the old tool chose (the two A/B pairs swapped together);
  2. the scorer's own fit with the two A/B pairs resolved independently: in-sample error (5 or more points) and the
     leave-one-out error in metres (6 or more points);
  3. an injected 0.5 m shift, to see that the reported error moves by what was injected.
The read goes through the game guard and is logged; per-frame rows stay in the private scratch folder."""
import json, sys
from pathlib import Path
import numpy as np
from msu_alpha.vision import court, score

ANCHOR = Path.home() / "MSU-Alpha-3-private" / "work" / "vision_m0" / "anchor_tool"
OUT = Path(__file__).resolve().parents[2] / "results" / "vision" / "validation.json"
BATCHES = (("points_1.json", "out"), ("points_2.json", "out2"))   # click file, folder of the old fits
GAME_OF = {"Minnesota": "G32", "Nebraska": "G35"}                  # frame-name prefix of the anchor page -> game code
SHAPE = (720, 1280)                                                # the anchor page showed 1280 x 720 stills
SHIFT_M = 0.5


def old_court_points(names: list[str], end: str, side: int) -> np.ndarray:
    """Court points as the old fit tool named them: both pairs on the same `side`, mirrored to the far basket for end 'far'."""
    div = court.court_block()["division_line_centre_y_m"]
    table = score.court_points(side, side)
    return np.array([(table[k][0], 2 * div - table[k][1]) if end == "far" else table[k] for k in names], float)


def frame_rows(anchor: Path) -> list[dict]:
    """One private row per clicked frame: game, points, the old fits against the clicks and the scorer's own numbers."""
    rows = []
    for click_file, fit_dir in BATCHES:
        old = json.loads((anchor / fit_dir / "fit_rows.json").read_text())
        for name, clicks in json.loads((anchor / click_file).read_text()).items():
            r = score.resolve_names(clicks)
            row = {"frame": name, "game": GAME_OF[name.rsplit("_", 1)[0]], "n_points": len(r["names"]), "relative": r["relative"], "resolved": bool(r["resolved"]),
                   "rms_px": r["rms_px"]}
            if "end" in old.get(name, {}):
                C = old_court_points(r["names"], old[name]["end"], old[name]["side"])
                for tag in ("hand", "refined"):
                    H = np.load(anchor / fit_dir / f"{name}_H{tag}.npy")
                    row[f"old_{tag}_px"] = float(np.median(np.linalg.norm(court.apply_h(H, C) - r["img"], axis=1)))
                    row[f"old_{tag}_m"] = float(np.median(score.court_error_m(H, r["img"], C)))
            if r["resolved"] and len(r["names"]) >= score.MIN_POINTS_FIT:
                H = court.fit_h(r["court"], r["img"])
                row["view"] = score.view_class(H, SHAPE)
                row["fit_px"] = np.linalg.norm(court.apply_h(H, r["court"]) - r["img"], axis=1).tolist()
                row["fit_m"] = score.court_error_m(H, r["img"], r["court"]).tolist()
                row["fit_shift_m"] = score.court_error_m(score.shift_h(H, SHIFT_M, 0.0), r["img"], r["court"]).tolist()
                if len(r["names"]) >= score.MIN_POINTS_LOO:
                    row["loo_m"] = score.loo_error_m(r["court"], r["img"]).tolist()
                    row["loo_shift_m"] = score.loo_error_m(r["court"], r["img"], (SHIFT_M, 0.0)).tolist()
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
            if key.startswith("old_"):  # frames the old tool fitted under a naming the independent resolution contradicts
                n_note += f"; {sum(r['resolved'] and r['relative'] == -1 for r in use)} of these frames carry the naming bug"
            out.append(score.report_line(f"{name}_{stat}", value, unit, tier, len(vals), games, view, len(use) / len(sel), rc, interval, f"{note}; {n_note}"))

        not_truth = ("the earlier check again, not a measured error: line refinement starts from the hand fit, which used these clicks, "
                     "and the click names are wrong where the naming bug applies")
        old = "naming of the old fit tool (both A/B pairs swapped together); frames where that tool found a fit"
        add("court_old_hand_fit_click_error", "old_hand_px", "px", "computable", "median", f"in-sample: the fit used these clicks; {old}", pooled=False)
        add("court_old_line_refined_click_error", "old_refined_px", "px", "computable", "median", f"{not_truth}; {old}", pooled=False)
        add("court_old_hand_fit_click_error", "old_hand_m", "m", "computable", "median", f"in-sample; {old}", pooled=False)
        add("court_old_line_refined_click_error", "old_refined_m", "m", "computable", "median", f"{not_truth}; {old}", pooled=False)
        new = "homography fitted to the clicks with the two A/B pairs resolved independently"
        add("court_fit_click_error_in_sample", "fit_px", "px", "computable", "median", f"in-sample, 5 or more points, naming resolved; {new}", pooled=False)
        for stat in ("median", "p90"):
            add("court_fit_error_in_sample", "fit_m", "m", "computable", stat, f"in-sample, 5 or more points, naming resolved; {new}")
        for stat in ("median", "p90", "max"):
            add("court_error_leave_one_out", "loo_m", "m", "measured-dev", stat,
                f"each click against the fit to the other points of its frame, 6 or more points (the A/B naming was chosen on all points of the frame); {new}; a harness test at this n, not a result")
    return out


def main():
    anchor = Path(sys.argv[1]) if len(sys.argv) > 1 else ANCHOR
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    reads = score.guard(sorted(set(GAME_OF.values())), "court check: clicked anchor points and saved fits (tools/vision/score_run.py)")
    refused = {}
    for games, flag in ((["G25"], None), (["G01"], "trying a gold game with a reason given")):
        try:
            score.guard(games, "guard self-check, no data is opened", flag)
            refused[games[0]] = False
        except score.GameRefused:
            refused[games[0]] = True
    rows = frame_rows(anchor)
    score.READ_LOG.with_name("court_frame_rows.json").write_text(json.dumps(rows, indent=1))
    lines = lines_for(rows, reads)
    med = lambda key: float(np.median(np.concatenate([r[key] for r in rows if key in r])))
    old_px = {tag: round(float(np.median([r[f"old_{tag}_px"] for r in rows if f"old_{tag}_px" in r])), 2) for tag in ("hand", "refined")}
    rise = {"in_sample": round(med("fit_shift_m") - med("fit_m"), 3), "leave_one_out": round(med("loo_shift_m") - med("loo_m"), 3)}
    cat = score.catalogue_tiers()
    doc = {
        "note": "Scorer of decision record 06, first step: court error against hand-clicked points on training games G32 and G35. Aggregates only. "
                "With four frames of 6 points the leave-one-out number tests the harness; it is not a result. Tiers: " + " < ".join(score.TIERS) + ".",
        "frames": {"clicked": len(rows), "with_4_or_more_points": sum(r["n_points"] >= 4 for r in rows), "naming_resolved_5_or_more_points": sum("fit_m" in r for r in rows),
                   "leave_one_out_6_or_more_points": sum("loo_m" in r for r in rows), "naming_not_resolved": sum(not r["resolved"] and r["n_points"] >= 4 for r in rows),
                   "naming_opposite_sides": sum(r["relative"] == -1 and r["resolved"] for r in rows),
                   "rule": f"the wrong relative naming must fit {score.RESOLVE_RATIO:g} times worse in reprojection RMS; chosen after seeing these frames"},
        "view_class_rule": f"tight when the middle row of the picture spans less than one half-court length ({score.tight_below_m():.2f} m); a scorer proposal, not an owner definition",
        "lines": lines,
        "acceptance": {
            "old_check_reproduced_px": {"hand": old_px["hand"], "line_refined": old_px["refined"], "expected": [1.3, 10.2],
                                        "passed": abs(old_px["hand"] - 1.3) <= 0.1 and abs(old_px["refined"] - 10.2) <= 0.1,
                                        "note": "passes within 0.1 px: the earlier 10.2 is the median of per-frame values that had been rounded to 0.1 px (9.4 and 11.1)"},
            "injected_shift_m": {"injected": SHIFT_M, "median_rise_m": rise, "passed_in_sample": abs(rise["in_sample"] - SHIFT_M) <= 0.05,
                                 "passed_leave_one_out": abs(rise["leave_one_out"] - SHIFT_M) <= 0.05,
                                 "passed": all(abs(v - SHIFT_M) <= 0.05 for v in rise.values()),
                                 "median_error_before_m": {"in_sample": round(med("fit_m"), 3), "leave_one_out": round(med("loo_m"), 3)},
                                 "note": "the shift adds to each error as a vector, so the median rises by the shift minus at most twice the median error before it; "
                                         "the line can only hold where that error is under 0.025 m, and is exact on clean synthetic clicks (tests/vision/test_score.py); "
                                         "as record 06 words it the line is not met on the real leave-one-out errors, and the record owner has to decide where it applies"},
            "catalogue_tiers": {**cat, "n_in_record_06": 639, "count_matches_record": cat["n"] == 639,
                                "passed": cat["highest"] == "computable" and sum(cat["per_tier"].values()) == cat["n"],
                                "note": "n is the catalogue as it stood when this ran; the pass is on the tiers, not on the count"},
            "game_guard": {"holdout_without_flag_refused": refused["G25"], "gold_with_flag_refused": refused["G01"], "passed": all(refused.values())},
            "identity_swap_lowers_AssA": "not scored here (id_score.py)",
        },
    }
    out.write_text(json.dumps(doc, indent=1) + "\n")
    for ln in lines:
        print(f'{ln["name"]:48s} {ln["value"]:8.3f} {ln["unit"]:3s} {ln["tier"]:13s} n={ln["n"]:3d} {",".join(ln["games"]):8s} {ln["view_class"]:6s} cov={ln["coverage"]:.2f} reads={ln["read_count"]} {ln["interval"]}')
    print(json.dumps(doc["acceptance"], indent=1))


if __name__ == "__main__":
    main()
