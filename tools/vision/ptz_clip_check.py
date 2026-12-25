#!/usr/bin/env python3
"""Truth-free health check of clips registered by tools/vision/ptz_sequence.py --loo-clip, as one aggregate JSON.

  PYTHONPATH=src python tools/vision/ptz_clip_check.py --rows-dir PRIVATE_RUNS --out results/vision/ptz_clips_g32_g35.json \
      [--keyframes KEYFRAMES.json]

Reads the private ptzloo_*_rows.json of a folder; run it again when more clips have arrived. --keyframes (the file the runs
were made from) only adds which clicked clips have no record yet. Written: the pooled report of ptz_sequence.py
(loo_report, without its list of single truth frames, which stays private) and, over the rows,
  steadiness    distance in metres between a floor point and the midpoint of the same picture point's floor points one frame
                earlier and later (half the second difference), the largest over a fixed 3 x 3 set of picture points that lie
                on the court; three consecutive accepted frames; with and without the triples that span a cut
  cuts          changes between accepted frames that no broadcast camera makes (cut_frames, the rule is CUT_RULE)
  halves        which half of the court the picture's centre looks at
  not accepted  one reason per frame, in counts
  segments      runs of consecutive accepted frames, split at cuts, in seconds
Steadiness is NOT accuracy: a wrong but steady camera passes all of this. The only accuracy is the report's truth block, one
clicked frame per clip. cut_frames and segments are pure functions of the rows: whatever smooths or differences a
registered clip must work inside one segment.
"""
import argparse, json, sys
from collections import Counter
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ptz_sequence as seq
from msu_alpha.vision import court, ptz

MAX_TURN_DEG_S = 60.0      # pan or tilt faster than this is a cut: 2 degrees from one frame to the next at 30 fps
MAX_ZOOM_LOG_S = 3.0       # |change of ln(focal length)| per second above this is a cut: 10% from frame to frame, 20-fold in a second
CUT_RULE = (f"pan or tilt changes by more than {MAX_TURN_DEG_S:g} degrees per second, or the focal length by more than a factor e^{MAX_ZOOM_LOG_S:g} per second, "
            "between an accepted frame and the accepted frame before it (at 30 fps: 2 degrees or about 10% from one frame to the next; the allowance grows with "
            "the frames between). Reason: from 26 m, the nearer of the two cameras seen so far, 60 degrees per second sweeps the floor at about 27 m/s, some three times a sprinter. "
            "The limits were chosen after looking at these clips, so the count is a description and not a test of the rule.")
FOCAL_RANGE_PX = (1000.0, 10000.0)
FOCAL_WHY = ("a 1280 px picture from the 26 and 37 m of the two cameras seen so far (nearest view centre) shows 33 and 47 m of width at 1000 px (the court is 28.65 m long) and 3 and 5 m "
             "at 10000 px; a choice, wider than any main-camera shot needs")
POINTS_UV = tuple((u, v) for v in (0.5, 0.65, 0.8) for u in (0.25, 0.5, 0.75))   # shares of the picture's width and height
MIN_END_SHARE = 0.05       # an end counts as found when at least this share of a game's accepted frames looks at its half
REASONS = ("lost", "chained", "absurd_fit", "one_source", "pair_disagreement")
LIMIT_SCALES = (0.5, 0.75, 1.5, 2.0)   # the cut count is repeated with both limits times these
OUTLIER_M = 0.3            # steadiness events above this are counted


def turn(a: float, b: float) -> float:
    """b - a in radians, the short way round: a fitted pan near 180 degrees flips between +180 and -180 without any motion."""
    return (b - a + np.pi) % (2 * np.pi) - np.pi


def is_jump(a: dict, b: dict, fps: float, scale: float = 1.0) -> bool:
    """Whether the camera changes from row a to the later row b faster than CUT_RULE allows (scale: both limits times this)."""
    dt = scale * (b["frame"] - a["frame"]) / fps
    return bool(max(abs(turn(a["pan"], b["pan"])), abs(b["tilt"] - a["tilt"])) > np.radians(MAX_TURN_DEG_S) * dt
                or abs(np.log(b["f"] / a["f"])) > MAX_ZOOM_LOG_S * dt)


def cut_frames(rows: list[dict], fps: float, scale: float = 1.0) -> list[int]:
    """The frame numbers that START a new shot: accepted frames whose camera cannot have come from the previous accepted
    frame's (CUT_RULE). Rows in frame order. Frames that are not accepted are skipped (their jumps are mostly bad fits), so a
    cut inside an unaccepted stretch is found only when the two sides differ by more than a camera could have moved
    meanwhile: work within segments(), which also ends at every gap."""
    if any(b["frame"] <= a["frame"] for a, b in zip(rows, rows[1:])):
        raise ValueError("rows must be in frame order, each frame once: a jump is judged by the time between two rows")
    ok = [r for r in rows if r["accepted"]]
    return [b["frame"] for a, b in zip(ok, ok[1:]) if is_jump(a, b, fps, scale)]


def segments(rows: list[dict], fps: float) -> list[tuple[int, int]]:
    """(first, last) frame numbers of the runs of consecutive accepted frames, split at cuts."""
    cuts, out = set(cut_frames(rows, fps)), []
    for r in rows:
        if not r["accepted"]:
            continue
        k = r["frame"]
        if out and k == out[-1][1] + 1 and k not in cuts:
            out[-1][1] = k
        else:
            out.append([k, k])
    return [tuple(s) for s in out]


def reason(r: dict) -> str | None:
    """Why a frame is not accepted: the first of REASONS that holds; None for an accepted frame."""
    if r["accepted"]:
        return None
    if r["status"] in ("lost", "chained"):
        return r["status"]
    lo, hi = FOCAL_RANGE_PX
    if any(not lo <= f <= hi for f in [r["f"], *(k["f"] for k in r["keyframes"])]):
        return "absurd_fit"
    return "one_source" if r["n_sources"] < 2 else "pair_disagreement"


def on_court(X: np.ndarray, c: dict, margin: float = 1.0) -> np.ndarray:
    with np.errstate(invalid="ignore"):
        return (np.abs(X[..., 0]) <= c["sideline_x_m"] + margin) & (X[..., 1] >= c["end_line_y_m"] - margin) & (X[..., 1] <= c["far_end_line_y_m"] + margin)


def steadiness(rows: list[dict], C, shape, c: dict, fps: float) -> list[dict]:
    """One entry per accepted frame whose two neighbours are accepted: residual_m (see the module text; None when no point
    of the set is on the court and on the floor in all three frames: across a cut a neighbour may look over the horizon), set_changes (the matched keyframes differ within the three frames), spans_cut."""
    h, w = shape
    px = np.array([(u * w, v * h) for u, v in POINTS_UV])
    X = {r["frame"]: ptz.to_floor(C, r["pan"], r["tilt"], r["f"], px, pp=(w / 2, h / 2)) for r in rows if r["accepted"]}
    names = {r["frame"]: frozenset(k["keyframe"] for k in r["keyframes"]) for r in rows}
    cuts, out = set(cut_frames(rows, fps)), []
    for k in X:
        if k - 1 not in X or k + 1 not in X:
            continue
        d = np.linalg.norm(X[k] - (X[k - 1] + X[k + 1]) / 2, axis=1); d = d[on_court(X[k], c) & np.isfinite(d)]
        out.append({"frame": k, "residual_m": float(d.max()) if len(d) else None, "set_changes": not names[k - 1] == names[k] == names[k + 1],
                    "spans_cut": k in cuts or k + 1 in cuts})
    return out


def _dist(v) -> dict:
    v = np.asarray([x for x in v if x is not None], float)
    if not len(v):
        return {"n": 0}
    return {"n": len(v), **{k: round(float(x), 4) for k, x in zip(("median", "p90", "p99", "max"), np.percentile(v, [50, 90, 99, 100]))}}


def _share(n: int, of: int) -> float | None:
    return round(n / of, 3) if of else None


def check_record(rec: dict) -> None:
    """Stops on a record that report()'s wording would be false for."""
    who = f"{rec['game']} {rec['still']}"
    if rec["frame_step"] != 1:
        raise SystemExit(f"{who}: frame step {rec['frame_step']}; steadiness and cuts need every frame")
    if rec.get("named_settings", {}).get("mode", "every_frame") != "every_frame":
        raise SystemExit(f"{who}: not made in mode every_frame; a camera carried from frame to frame is steady by construction and has other statuses")
    if rec["still"] in rec["keyframes"] or any(k["keyframe"] == rec["still"] for r in rec["rows"] for k in r["keyframes"]):
        raise SystemExit(f"{who}: the clip's own clicked still is among its keyframes; its truth frame would be no truth")
    for r in rec["rows"]:
        within = r["n_sources"] >= 2 and r["score_max_m"] is not None and r["score_max_m"] <= ptz.ACCEPT_M
        if bool(r["accepted"]) != within:
            raise SystemExit(f"{who} frame {r['frame']}: accepted is not 'every pair of sources within {ptz.ACCEPT_M} m'; the run used another accept rule")


def check_clip(rec: dict, c: dict) -> dict:
    """The private per-clip pieces that report() pools."""
    check_record(rec)
    rows, fps, (h, w) = rec["rows"], rec["frames_per_second"], rec["picture"]
    centre = np.array([ptz.to_floor(rec["C"], r["pan"], r["tilt"], r["f"], np.array([[w / 2, h / 2]]), pp=(w / 2, h / 2))[0] for r in rows if r["accepted"]]).reshape(-1, 2)
    by_frame = {r["frame"]: r for r in rows}
    ok = [r["frame"] for r in rows if r["accepted"]]; prev = dict(zip(ok[1:], ok))
    cuts = []
    for k in cut_frames(rows, fps):
        a, b = by_frame[prev[k]], by_frame[k]
        back = [r for r in rows if r["accepted"] and k < r["frame"] <= k + 5]
        cuts.append({"game": rec["game"], "still": rec["still"], "frame": k, "previous_accepted_frame": a["frame"], "pan_change_deg": round(float(np.degrees(turn(a["pan"], b["pan"]))), 2),
                     "tilt_change_deg": round(float(np.degrees(b["tilt"] - a["tilt"])), 2), "focal_ratio": round(b["f"] / a["f"], 3),
                     "returns_within_5_frames": any(not is_jump(a, r, fps) and is_jump(b, r, fps) for r in back)})
    ok_pairs = [(a, b) for a, b in zip(rows, rows[1:]) if a["accepted"] and b["accepted"] and b["frame"] == a["frame"] + 1 and not is_jump(a, b, fps)]
    reg = [(a, b) for a, b in zip(rows, rows[1:]) if a["f"] is not None and b["f"] is not None and not (a["accepted"] and b["accepted"])]
    return {"game": rec["game"], "still": rec["still"], "frames": len(rows), "accepted": len(centre), "cuts_scaled": {s: len(cut_frames(rows, fps, s)) for s in LIMIT_SCALES}, "steady": steadiness(rows, rec["C"], (h, w), c, fps), "cuts": cuts,
            "turn_deg_s": [float(np.degrees(max(abs(turn(a["pan"], b["pan"])), abs(b["tilt"] - a["tilt"]))) * fps) for a, b in ok_pairs],
            "zoom_log_s": [float(abs(np.log(b["f"] / a["f"])) * fps) for a, b in ok_pairs],
            "unaccepted_jumps": sum(is_jump(a, b, fps) for a, b in reg), "centre": centre, "reasons": Counter(filter(None, map(reason, rows))),
            "disagreement_m": [r["score_max_m"] if r["score_max_m"] is not None else np.inf for r in rows if reason(r) == "pair_disagreement"],
            "top_two_agree": sum(reason(r) == "pair_disagreement" and r["accepted_top_two"] for r in rows),
            "accepted_absurd": sum(r["accepted"] and not FOCAL_RANGE_PX[0] <= r["f"] <= FOCAL_RANGE_PX[1] for r in rows),
            "accepted_f": [r["f"] for r in rows if r["accepted"]], "segments_s": [(b - a + 1) / fps for a, b in segments(rows, fps)]}


def _pool(clips: list[dict], c: dict) -> dict:
    cat = lambda k: [x for p in clips for x in p[k]]
    frames, acc = sum(p["frames"] for p in clips), sum(p["accepted"] for p in clips)
    st = cat("steady"); inside = [s for s in st if not s["spans_cut"]]; res = lambda v: _dist(s["residual_m"] for s in v)
    big = [s for s in st if s["residual_m"] is not None and s["residual_m"] > OUTLIER_M]
    X = np.vstack([p["centre"] for p in clips]); mid = (c["end_line_y_m"] + c["far_end_line_y_m"]) / 2
    low, high = int((X[:, 1] < mid).sum()), int((X[:, 1] >= mid).sum())
    why = sum((p["reasons"] for p in clips), Counter()); dis = np.array(cat("disagreement_m")); seg = np.array(cat("segments_s")); f = cat("accepted_f")
    both = lambda x: bool(len(x) and min((x[:, 1] < mid).mean(), (x[:, 1] >= mid).mean()) >= MIN_END_SHARE)
    return {"clips": len(clips), "frames": frames, "accepted": acc, "accepted_share": _share(acc, frames),
            "steadiness_m": {"triples_of_accepted_frames": len(st), "no_point_on_court": sum(s["residual_m"] is None for s in st), "all": res(st), "within_a_shot": res(inside),
                             "within_a_shot_keyframe_set_changes": res([s for s in inside if s["set_changes"]]), "within_a_shot_same_keyframe_set": res([s for s in inside if not s["set_changes"]]),
                             f"above_{OUTLIER_M}_m": len(big), f"above_{OUTLIER_M}_m_spanning_a_cut": sum(s["spans_cut"] for s in big)},
            "cuts": {"count": len(cat("cuts")), "between_consecutive_frames": sum(x["frame"] == x["previous_accepted_frame"] + 1 for x in cat("cuts")),
                     "count_with_both_limits_times": {f"{s:g}": sum(p["cuts_scaled"][s] for p in clips) for s in LIMIT_SCALES},
                     "fastest_without_a_cut": {"pan_or_tilt_deg_per_s": _dist(cat("turn_deg_s")), "ln_focal_per_s": _dist(cat("zoom_log_s"))},
                     "jumps_touching_an_unaccepted_frame": sum(p["unaccepted_jumps"] for p in clips)},
            "view_centre": {"low_y_half": low, "low_y_half_share": _share(low, acc), "high_y_half": high, "high_y_half_share": _share(high, acc),
                            "off_the_court_by_over_1_m": int((~on_court(X, c)).sum()), "both_ends_found": both(X), "clips_with_both_ends": sum(both(p["centre"]) for p in clips)},
            "accepted_focal_px": {"min": round(min(f)), "median": round(float(np.median(f))), "max": round(max(f)), "outside_stated_range": sum(p["accepted_absurd"] for p in clips)} if f else None,
            "not_accepted": {"frames": frames - acc, "by_reason": {k: why[k] for k in REASONS},
                             "pair_disagreement": {"top_two_sources_agree": sum(p["top_two_agree"] for p in clips), "le_0.5_m": int((dis <= 0.5).sum()), "le_0.7_m": int((dis <= 0.7).sum()),
                                                   "le_1_m": int((dis <= 1).sum()), "gt_1_m": int((dis > 1).sum())}},
            "segments": {"count": len(seg), "seconds": _dist(seg), "accepted_seconds": round(float(seg.sum()), 1), "at_least_1_s": int((seg >= 1).sum()),
                         "share_of_accepted_time_in_segments_of_1_s_or_more": _share(float(seg[seg >= 1].sum()), float(seg.sum())),
                         "longest_s": [round(float(s), 2) for s in np.sort(seg)[::-1][:5]]}}


def report(recs: list[dict], expected: dict[str, list[str]] | None = None) -> dict:
    """The public aggregate over the private records. expected: {game: clicked stills}, to name the clips without a record."""
    for r in recs:
        seq.training_game(r["game"])
    twice = [k for k, n in Counter((r["game"], r["still"]) for r in recs).items() if n > 1]
    if twice:
        raise SystemExit(f"more than one record of {twice}: a clip would be counted twice")
    c = court.court_block(); recs = [{**r, "rows": [x for x in r["rows"] if x.get("in_step", True)]} for r in recs]
    clips = [check_clip(r, c) for r in recs]; games = sorted({p["game"] for p in clips})
    loo = seq.loo_report(recs); t = loo["pooled_over_games"]
    for g in loo["games"].values():
        g["truth"].pop("frames")                                                     # one row per clicked frame: private, only its aggregates are public
    out = {"what": "health check without truth of clips registered frame by frame (fixed camera centre, mode every_frame, each clip's own clicked still left out of the keyframes)",
           "steadiness_is_not_accuracy": "a wrong but steady camera passes every check here except the report's truth block; that block is one clicked frame per clip, a few clicks inside the key, "
                                         f"and only {t['truth_frames_accepted']} of the {t['truth_frames_with_an_error']} clicked frames with an error were themselves accepted",
           **({"named_settings": loo["named_settings"]} if "named_settings" in loo else {}),
           "covers": {"clips": len(clips), "by_game": {g: sorted(p["still"] for p in clips if p["game"] == g) for g in games}},
           "definitions": {
               "steadiness": "metres between a floor point and the midpoint of the same picture point's floor points one frame before and after (half the second difference); largest over the points "
                             "on the court (1 m margin) that show the floor in all three frames; three consecutive accepted frames. Real acceleration of the pan is in it. "
                             "All triples of a clip are pooled and neighbours are not independent, so n overstates the evidence",
               "picture_points_share_of_width_and_height": [list(p) for p in POINTS_UV], "cut": CUT_RULE + " A cut into or out of a stretch without accepted frames is counted only when the two sides are further "
                                 "apart than the allowance, so the count is a lower bound on the broadcast's cuts",
               "jumps_touching_an_unaccepted_frame": "the same limits between neighbouring frames with a camera, at least one of them not accepted: bad fits or cuts, not told apart",
               "view_centre": f"floor point at the middle of the picture, accepted frames; the halves meet at y = {(c['end_line_y_m'] + c['far_end_line_y_m']) / 2:.2f} m; an end is found when "
                              f"its half has at least {MIN_END_SHARE:.0%} of the accepted frames",
               "not_accepted": "one reason per frame, the first that holds in the order listed; pair_disagreement: some pair of keyframes differs by more than the accept limit",
               "absurd_fit": f"focal length of the frame or of any of its sources outside {FOCAL_RANGE_PX[0]:g} to {FOCAL_RANGE_PX[1]:g} px: {FOCAL_WHY}",
               "segments": "runs of consecutive accepted frames, split at cuts; frames divided by the clip's frame rate"},
           "pooled": _pool(clips, c), "games": {g: _pool([p for p in clips if p["game"] == g], c) for g in games},
           "cut_events": [x for p in clips for x in p["cuts"]], "loo_report": loo}
    if expected is not None:
        have = {(p["game"], p["still"]) for p in clips}
        out["covers"]["clicked_clips_without_a_record"] = {g: sorted(s for s in expected.get(g, []) if (g, s) not in have) for g in sorted({*games, *expected})}
    return seq.json_safe(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows-dir", required=True); ap.add_argument("--out", required=True); ap.add_argument("--keyframes")
    a = ap.parse_args()
    expected = {g: list(v) for g, v in json.load(open(a.keyframes)).items() if g in seq.TRAINING_GAMES} if a.keyframes else None
    out = report(seq.read_loo_rows(a.rows_dir), expected)
    text = json.dumps(out, indent=1, allow_nan=False)
    Path(a.out).write_text(text + "\n")
    print(json.dumps({k: out[k] for k in ("covers", "pooled", "cut_events")}, indent=1))


if __name__ == "__main__":
    main()
