#!/usr/bin/env python3
"""Fixed-centre pan-tilt-zoom fits from clicked keyframes: held-out error in metres, and the SIFT keyframe test
(decision record results/vision/decisions/02-court-registration.md, first step, items 3 and 4).

  PYTHONPATH=src python tools/vision/ptz_from_clicks.py --points P1.json [P2.json ...] --frames FRAME_DIR \
      --game Minnesota=G32 --game Nebraska=G35 --out results/vision/ptz_from_clicks_g32_g35.json [--private-out DIR]

Clicks: {"<prefix>_<n>": {"FT_end_A": [u, v], ...}} (anchor page); the prefix of a frame name is mapped to its game with
--game, and only development training games are accepted. Per game (one arena, one main camera):
  1. names resolved per frame (ptz.resolve_names), one centre solved jointly (ptz.solve_centre); a frame the common centre
     cannot fit within GATE_PX is dropped as "not this camera" and the solve repeated;
  2. each clicked point of a frame with >= --min-points points is held out in turn, the centre and all frames are solved
     again without it, and the error is the distance in metres between the back-projected click and its court point;
  3. each frame's pan, tilt and focal length are predicted from the OTHER frames by SIFT matches (centre and keyframe fits
     solved without the frame's own clicks) and scored on the frame's clicks, in metres; stills of another camera (a
     dropped frame, the other games' frames) are the negatives that no keyframe may match.
The public output holds aggregates only (its "about" and "reading" keys are written by hand and kept on a re-run);
per-frame rows and the camera centre go to --private-out.
"""
import argparse, json, os
import cv2
import numpy as np
from scipy.stats import spearmanr
from msu_alpha.vision import court, ptz

TRAINING_GAMES = frozenset({"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"})
GATE_PX = 6.0          # a frame the common centre fits worse than this is not from the main camera (or is misclicked)
MIN_INLIERS = 15       # SIFT: a keyframe pair counts as matched with at least this many RANSAC inliers ...
MAX_MATCH_RMS_PX = 3.0  # ... that the three-number camera model also fits this well
BOTTOM_CUT = 0.82      # rows below this share of the picture hold the score graphic (as in court.line_mask)
STATIC_PX = 1.5        # a match that did not move between two clips is a broadcast graphic, not the arena


def training_game(game: str) -> str:
    """Refuse any game that is not a development training game (holdout and gold games are never read or fitted)."""
    if game not in TRAINING_GAMES:
        raise SystemExit(f"{game} is not a development training game; refusing to read its clicks")
    return game


def metres(C: np.ndarray, pan: float, tilt: float, f: float, img: np.ndarray, court_pts: np.ndarray) -> np.ndarray:
    """Distance in metres between each back-projected pixel and its court point, for one fitted frame."""
    return np.linalg.norm(court.apply_h(np.linalg.inv(ptz.homography(C, pan, tilt, f)), np.asarray(img, float)) - court_pts, axis=1)


def stats(v) -> dict:
    v = np.asarray(v, float)
    if len(v) == 0:
        return {"n": 0}
    return {"n": int(len(v)), "median": round(float(np.median(v)), 3), "p90": round(float(np.percentile(v, 90)), 3), "max": round(float(v.max()), 3)}


def rank_corr(rows: list[dict]) -> dict:
    """Spearman rank correlation of the runtime score (disagreement_m) with the error (error_m) over frames that have both;
    None under 3 frames. Per arena as well as pooled: pooling two arenas with different error levels inflates it."""
    rho = float(spearmanr([r["disagreement_m"] for r in rows], [r["error_m"] for r in rows])[0]) if len(rows) >= 3 else None
    return {"n": len(rows), "spearman": None if rho is None or not np.isfinite(rho) else round(rho, 2)}


def solve_game(clicks: dict[str, dict], c: dict, gate_px: float = GATE_PX) -> dict:
    """Names, one centre and every frame's fit for one game. Returns C, frames {name: resolved fit}, dropped [(name, rms px,
    single-frame camera height m)], few (names of frames with 3 points, fitted after the centre and not used for it)."""
    first = {k: r for k, r in ((k, ptz.resolve_names(v, c)) for k, v in clicks.items()) if r is not None}
    use, dropped = dict(first), []
    while True:
        if len(use) < 2:
            raise SystemExit("fewer than 2 frames agree on one camera centre")
        C, _, _ = ptz.solve_centre([(r["court"], r["img"]) for r in use.values()])
        fits = {k: ptz.resolve_names(clicks[k], c, C=C) for k in use}
        worst = max(fits, key=lambda k: fits[k]["rms_px"])
        if fits[worst]["rms_px"] <= gate_px:
            break
        dropped.append((worst, round(fits[worst]["rms_px"], 1), round(-float(first[worst]["C"][2]), 1)))
        del use[worst]
    C, _, _ = ptz.solve_centre([(r["court"], r["img"]) for r in fits.values()], C0=C)  # once more with the names the centre chose
    fits = {k: ptz.resolve_names(clicks[k], c, C=C) for k in fits}
    few = {k: r for k, r in ((k, ptz.resolve_names(v, c, C=C)) for k, v in clicks.items() if k not in first) if r is not None and r["rms_px"] <= gate_px}
    return {"C": C, "frames": fits, "few": few, "dropped": dropped, "single": {k: first[k] for k in fits}}


def held_out(frames: dict[str, dict], C: np.ndarray, min_points: int) -> dict[str, list]:
    """Leave one clicked point out at a time on frames with >= min_points points. Three answers per held-out point, metres:
    joint (centre and every frame solved again without the point), other_frames (centre from the other frames only, the
    frame's three numbers from its remaining points), free_h (a free homography through the remaining points, the method
    this replaces; needs 4 remaining points). Also the shift of the centre in each joint solve."""
    keys = list(frames); out = {"joint": [], "other_frames": [], "free_h": [], "centre_shift_m": [], "rows": []}
    for k in keys:
        X, img = frames[k]["court"], frames[k]["img"]
        if len(X) < min_points:
            continue
        others = [(frames[j]["court"], frames[j]["img"]) for j in keys if j != k]
        C_other = ptz.solve_centre(others, C0=C)[0] if sum(len(o[0]) for o in others) >= 4 and len(others) >= 2 else None
        for p in range(len(X)):
            keep = np.arange(len(X)) != p
            Cj, par, _ = ptz.solve_centre(others + [(X[keep], img[keep])], C0=C)
            e_joint = float(metres(Cj, *par[-1], img[p:p + 1], X[p:p + 1])[0])
            e_other = float(metres(C_other, *ptz.fit_points(C_other, X[keep], img[keep])[:3], img[p:p + 1], X[p:p + 1])[0]) if C_other is not None else None
            e_free = float(np.linalg.norm(court.apply_h(np.linalg.inv(court.fit_h(X[keep], img[keep])), img[p:p + 1])[0] - X[p])) if keep.sum() >= 4 else None
            out["joint"].append(e_joint); out["centre_shift_m"].append(float(np.linalg.norm(Cj - C)))
            out["other_frames"] += [e_other] if e_other is not None else []; out["free_h"] += [e_free] if e_free is not None else []
            out["rows"].append({"frame": k, "point": frames[k]["names"][p], "joint_m": e_joint, "other_frames_m": e_other, "free_h_m": e_free})
    return out


def sift_pairs(names: list[str], frame_dir: str) -> dict[tuple[str, str], tuple[np.ndarray, np.ndarray]]:
    """SIFT matches for every ordered pair of stills (new frame, keyframe): score-graphic band masked, matches that did
    not move between the two clips dropped. No player mask (no detector is run here); RANSAC has to reject players."""
    gray = {}
    for n in names:
        im = cv2.imread(os.path.join(frame_dir, n + ".png"), cv2.IMREAD_GRAYSCALE)
        if im is None:
            raise SystemExit(f"still {n}.png not found in {frame_dir}")
        gray[n] = im
    out = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            mask = np.zeros(gray[a].shape, np.uint8); mask[:int(mask.shape[0] * BOTTOM_CUT)] = 255
            pa, pb = ptz.match_sift(gray[a], gray[b], mask, mask)
            moved = np.linalg.norm(pa - pb, axis=1) > STATIC_PX
            out[(a, b)] = (pa[moved], pb[moved]); out[(b, a)] = (pb[moved], pa[moved])
    return out


def pair_fit(pa: np.ndarray, pb: np.ndarray, key: tuple[float, float, float]):
    """The frozen 'matched' rule for one (new frame, keyframe) pair: the fit of ptz.fit_from_keyframe, or None."""
    fit = ptz.fit_from_keyframe(pa, pb, key)
    return fit if fit is not None and fit[3] >= MIN_INLIERS and fit[4] <= MAX_MATCH_RMS_PX else None


def keyframe_test(solved: dict, frame_dir: str, negatives: tuple[str, ...] = ()) -> dict:
    """Item 4: predict each frame's pan, tilt and focal length from the other frames by SIFT matches. For frame i the centre
    and the keyframes' fits come from a solve WITHOUT frame i's clicks; the keyframe with the most inliers predicts; the
    error is the median distance in metres between frame i's back-projected clicks and their court points. Also the
    record's runtime score where two keyframes match: the mean distance between the two predictions over the frame's clicks.
    negatives: stills that are NOT this game's main camera; any keyframe 'matching' one of them is a false accept."""
    allf = {**solved["frames"], **solved["few"]}; names = list(allf)
    pairs = sift_pairs(names + list(negatives), frame_dir); rows = []; n_pairs = n_pairs_matched = 0
    for i in names:
        base = [k for k in solved["frames"] if k != i]
        C = ptz.solve_centre([(allf[k]["court"], allf[k]["img"]) for k in base], C0=solved["C"])[0]
        preds = [p for p in (pair_fit(*pairs[(i, j)], ptz.fit_points(C, allf[j]["court"], allf[j]["img"])[:3]) for j in names if j != i) if p is not None]
        n_pairs += len(names) - 1; n_pairs_matched += len(preds)
        preds.sort(key=lambda t: -t[3])
        row = {"frame": i, "n_clicks": len(allf[i]["img"]), "keyframes_matched": len(preds)}
        if preds:
            err = metres(C, *preds[0][:3], allf[i]["img"], allf[i]["court"])
            row.update(error_m=float(np.median(err)), inliers=preds[0][3], click_fit_f=float(allf[i]["f"]), predicted_f=float(preds[0][2]))
            if len(preds) > 1:
                back = [court.apply_h(np.linalg.inv(ptz.homography(C, *p[:3])), allf[i]["img"]) for p in preds[:2]]
                row["disagreement_m"] = float(np.linalg.norm(back[0] - back[1], axis=1).mean())
        rows.append(row)
    false_acc = sum(pair_fit(*pairs[(n, j)], (allf[j]["pan"], allf[j]["tilt"], allf[j]["f"])) is not None for n in negatives for j in names)
    hit = [r for r in rows if r["keyframes_matched"]]
    two = [r for r in hit if "disagreement_m" in r]
    return {"rows": rows, "disagreement_vs_error": rank_corr(two), "frames": len(rows), "frames_matched": len(hit), "matched_share": round(len(hit) / max(1, len(rows)), 3),
            "pairs": n_pairs, "pairs_matched": n_pairs_matched, "error_m_matched_frames": stats([r["error_m"] for r in hit]),
            "frames_with_two_keyframes": len(two), "disagreement_m": stats([r["disagreement_m"] for r in two]),
            "negative_pairs": len(negatives) * len(names), "negative_pairs_matched": int(false_acc)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--points", nargs="+", required=True); ap.add_argument("--frames", required=True)
    ap.add_argument("--game", action="append", required=True, help="PREFIX=GAME, e.g. Minnesota=G32")
    ap.add_argument("--out", required=True); ap.add_argument("--private-out"); ap.add_argument("--min-points", type=int, default=6)
    a = ap.parse_args()
    games = {p: training_game(g) for p, g in (s.split("=") for s in a.game)}
    clicks = {}
    for f in a.points:
        clicks.update(json.load(open(f)))
    unknown = sorted({k.rsplit("_", 1)[0] for k in clicks} - set(games))
    if unknown:
        raise SystemExit(f"no --game given for frame prefix(es) {unknown}; refusing to guess the game")
    c = court.court_block(); public = {}; private = {}; pooled = {"joint": [], "other_frames": [], "free_h": []}; kf_all = []
    by_game = {g: {k: v for k, v in clicks.items() if k.rsplit("_", 1)[0] == p} for p, g in games.items()}
    solved = {g: solve_game(cl, c) for g, cl in by_game.items()}
    for game, s in solved.items():
        fr = s["frames"]
        ho = held_out(fr, s["C"], a.min_points); ho_all = held_out(fr, s["C"], 4)
        other_cameras = [d[0] for d in s["dropped"]] + [k for g, o in solved.items() if g != game for k in o["frames"]]
        kf = keyframe_test(s, a.frames, tuple(other_cameras))
        for k in pooled:
            pooled[k] += ho[k]
        kf_all += kf["rows"]
        dist = [float(np.linalg.norm(r["C"][:2] - np.array([0.0, c["division_line_centre_y_m"]]))) for r in s["single"].values()]
        public[game] = {
            "frames_clicked": len(by_game[game]), "frames_in_centre_solve": len(fr), "points_in_centre_solve": int(sum(len(r["img"]) for r in fr.values())),
            "frames_with_3_points_fitted_after": len(s["few"]),
            "frames_dropped_not_main_camera": [{"fit_px_at_common_centre": d[1], "own_camera_height_m": d[2]} for d in s["dropped"]],
            "click_fit_px": {"common_centre": stats([r["rms_px"] for r in fr.values()]), "own_centre_per_frame": stats([r["rms_px"] for r in s["single"].values()]),
                             "runner_up_naming_own_centre": stats([r["runner_up_px"] for r in s["single"].values()])},
            "single_frame_camera_distance_from_court_centre_m": {"min": round(min(dist)), "max": round(max(dist))},
            "held_out_point_m": {"min_points_per_frame": a.min_points, "frames": len({r["frame"] for r in ho["rows"]}),
                                 "ptz_joint": stats(ho["joint"]), "ptz_centre_from_other_frames": stats(ho["other_frames"]), "free_homography": stats(ho["free_h"]),
                                 "centre_shift_m": stats(ho["centre_shift_m"])},
            "held_out_point_m_all_frames_4plus": {"frames": len({r["frame"] for r in ho_all["rows"]}), "ptz_joint": stats(ho_all["joint"]),
                                                  "ptz_centre_from_other_frames": stats(ho_all["other_frames"]),
                                                  "free_homography_frames_5plus": stats(ho_all["free_h"]), "centre_shift_m": stats(ho_all["centre_shift_m"])},
            "sift_keyframe_test": {k: v for k, v in kf.items() if k != "rows"}}
        private[game] = {"C": s["C"].tolist(), "frames": {k: {q: (np.asarray(v).tolist() if isinstance(v, np.ndarray) else v) for q, v in r.items()} for k, r in {**fr, **s["few"]}.items()},
                         "dropped": s["dropped"], "held_out_rows": ho["rows"], "held_out_rows_4plus": ho_all["rows"], "keyframe_rows": kf["rows"]}
    hit = [r for r in kf_all if r["keyframes_matched"]]; two = [r for r in hit if "disagreement_m" in r]
    public["pooled"] = {"held_out_point_m": {"min_points_per_frame": a.min_points, "ptz_joint": stats(pooled["joint"]),
                                             "ptz_centre_from_other_frames": stats(pooled["other_frames"]), "free_homography": stats(pooled["free_h"])},
                        "sift_keyframe_test": {"frames": len(kf_all), "frames_matched": len(hit), "matched_share": round(len(hit) / max(1, len(kf_all)), 3),
                                               "error_m_matched_frames": stats([r["error_m"] for r in hit]),
                                               "negative_pairs": sum(public[g]["sift_keyframe_test"]["negative_pairs"] for g in solved),
                                               "negative_pairs_matched": sum(public[g]["sift_keyframe_test"]["negative_pairs_matched"] for g in solved),
                                               "disagreement_vs_error": rank_corr(two)}}
    if os.path.exists(a.out):  # the hand-written notes of an earlier run stay with the file; the numbers are replaced
        public = {**{k: v for k, v in json.load(open(a.out)).items() if k in ("about", "reading")}, **public}
    json.dump(public, open(a.out, "w"), indent=1)
    if a.private_out:
        os.makedirs(a.private_out, exist_ok=True)
        json.dump(private, open(os.path.join(a.private_out, "ptz_from_clicks_rows.json"), "w"), indent=1)
    print(json.dumps(public, indent=1))


if __name__ == "__main__":
    main()
