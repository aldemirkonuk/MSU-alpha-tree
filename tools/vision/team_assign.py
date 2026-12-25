#!/usr/bin/env python3
"""Team assignment of tracks from jersey colour (torso region only; no face, skin or hair), with a confidence per track.
  PYTHONPATH=src python tools/vision/team_assign.py SEGMENT.mp4 RUN/tracks_rows.json --out PRIVATE_DIR [--every 5] [--agg results/vision/x.json]
  PYTHONPATH=src python tools/vision/team_assign.py --features PRIVATE_DIR/team_features.json RUN/tracks_rows.json --out PRIVATE_DIR   (no video)
  PYTHONPATH=src python tools/vision/team_assign.py --dets CACHE/dets.npz RUN/tracks_rows.json --out PRIVATE_DIR [--match-iou 0.5] [--agg x.json [--agg-key NAME]]   (no video)
The --dets route reads the kit colour from the raw detection cache (m0_track.py --save-dets: torso Lab WITH lightness
per detection): every track box takes the colour of the cached person detection of its frame that it overlaps most,
when that overlap is at least --match-iou; the share of track boxes that found their detection is reported. Its
--agg also reports the margins by box, how often more than 5 confident players of one team are seen at once, and what
lightness does to the split between the lighter kit and the rest group; it is refused for a game outside training.
Per track: median Lab colour of the torso region (box rows 18-50 percent, columns 25-75 percent) and the spread of its
lightness over sampled frames; standardised; k-means with 3 groups (two teams and a rest group for referees and others).
The two groups with the most samples are team_a and team_b, the third is "other".

Margin (the confidence): (distance to the second-nearest group centre - distance to the own centre) / distance to the
second-nearest, in standardised feature space. 0 = exactly between two groups, 1 = on its own centre. Decision record
03 lets a team rule veto a link only when the team is confident: readers take a team only at or above a margin of
their choosing (CONFIDENT_MARGIN = 0.3 here, the linker's own default); the margin is NOT a calibrated probability.

Writes into PRIVATE_DIR (all three are per-track and stay private):
  teams.json          {track id: group}                       the old file, labels only, for the readers that exist
  teams_v2.json       {track id: {"team": group, "margin": m}} the new file; read either one with load_teams()
  team_features.json  the per-track features and sample counts, so a rerun needs no video (--features)
--agg gets counts and margin summaries only. Unsupervised and not validated against labels."""
import argparse, collections, json, os, re
import numpy as np

TRAIN_GAMES = frozenset({"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"})

GROUPS = ("team_a", "team_b", "other")
UNASSIGNED = "unassigned"  # a track that was clustered with too few others to form the groups; margin 0
CONFIDENT_MARGIN = 0.3  # same as the default --team-margin of link_tracklets.py; a convention, not a fitted value


def track_features(samples: dict, min_samples: int = 6) -> tuple[list, np.ndarray, np.ndarray, int]:
    """samples = {track id: rows of (L, a, b, spread of L), one per sampled box}. Rows with a NaN are dropped.
    Returns (ids, X, weights, too_short): per kept track the median row and the number of rows; tracks with fewer than
    min_samples finite rows are left out and counted in too_short."""
    ids, X, w, short = [], [], [], 0
    for t in sorted(samples):
        v = np.asarray(samples[t], float).reshape(-1, 4); v = v[np.isfinite(v).all(1)]
        if len(v) >= max(min_samples, 1):
            ids.append(int(t)); X.append(np.median(v, 0)); w.append(len(v))
        else:
            short += 1
    return ids, np.array(X, float).reshape(-1, 4), np.array(w, float), short


def refuse_other_games(*paths) -> None:
    """Aggregates of the cache route are only made on development training games: any game code in a path (G25, g25)
    outside G30-G36 and G38 is refused (holdout and gold)."""
    named = {g.upper() for p in paths for g in re.findall(r"G\d\d|(?<![A-Za-z])g\d\d", str(p))}
    if named - TRAIN_GAMES:
        raise PermissionError(f"refused: {sorted(named - TRAIN_GAMES)} in the input paths is not a development training game")


def match_detections(by_f: dict, cache: dict, min_iou: float = 0.5, use_floor: bool = True) -> tuple[dict, dict]:
    """Kit colour per track from the detection cache. by_f = {frame: [(track id, box xyxy), ...]}; cache as read by
    msu_alpha.vision.track.load_dets. Every track box takes the cached person detection of its frame with the highest
    IoU (among those that pass the floor filter, as the tracker saw them, unless use_floor is False); it found its
    detection when that IoU is at least min_iou. Returns ({track id: [(frame, lab row), ...]} for the boxes that found
    one, counts): track boxes, how many found a detection, how many of those have a usable colour (no NaN), and the
    median IoU of the matches. Two track boxes may sit on the same detection; that is counted as found for both."""
    from msu_alpha.vision.track import iou_matrix
    keep = (cache["label"] == "person") & (cache["floor"] | (not use_floor)); idx = np.where(keep)[0]
    order = idx[np.argsort(cache["frame"][idx], kind="stable")]; fr = cache["frame"][order]
    samples, n, found, colour, ious = collections.defaultdict(list), 0, 0, 0, []
    for f in sorted(by_f):
        L = by_f[f]; n += len(L); sel = order[np.searchsorted(fr, f, "left"):np.searchsorted(fr, f, "right")]
        if not len(L) or not len(sel):
            continue
        iou = iou_matrix(np.array([b for _, b in L], float).reshape(-1, 4), cache["box"][sel].astype(float)); j = iou.argmax(1); v = iou.max(1)
        for (t, _), jj, vv in zip(L, j, v):
            if vv >= min_iou:
                row = cache["lab"][sel[jj]].astype(float); found += 1; ious.append(float(vv)); colour += bool(np.isfinite(row).all())
                samples[int(t)].append((int(f), row))
    return dict(samples), {"track_boxes": n, "found_their_detection": found, "share_found": round(found / n, 4) if n else None, "min_iou": min_iou,
                           "median_iou_of_the_matches": round(float(np.median(ious)), 3) if ious else None,
                           "share_of_track_boxes_with_a_usable_colour": round(colour / n, 4) if n else None}


def fit_teams(X, weights=None, k: int = 3, seed: int = 0) -> dict | None:
    """The clustering of cluster_teams as a model that can label other colour samples later (apply_teams): the mean
    and spread used to standardise, the k group centres and their names. None when there are fewer finite rows than
    groups. The names follow the weights exactly as in cluster_teams."""
    import cv2
    X = np.asarray(X, float); X = X.reshape(len(X), -1) if len(X) else X.reshape(0, 1)
    w = np.ones(len(X)) if weights is None else np.asarray(weights, float).reshape(-1)
    if len(w) != len(X):
        raise ValueError(f"{len(X)} tracks but {len(w)} weights")
    good = np.isfinite(X).all(1); X, w = X[good], w[good]
    if len(X) < k:
        return None
    mean, std = X.mean(0), X.std(0) + 1e-6; Z = ((X - mean) / std).astype(np.float32)
    cv2.setRNGSeed(seed)
    _, lab, cen = cv2.kmeans(Z, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 1e-4), 10, cv2.KMEANS_PP_CENTERS)
    lab = lab.ravel(); mass = [float(w[lab == j].sum()) for j in range(k)]
    order = sorted(range(k), key=lambda j: (-mass[j], j))
    return {"mean": mean, "std": std, "centres": cen.astype(float), "names": [GROUPS[order.index(j)] if order.index(j) < 2 else "other" for j in range(k)],
            "labels": lab, "Z": Z}


def apply_teams(model: dict | None, X) -> tuple[list, np.ndarray]:
    """Label colour rows with a fitted model: the nearest group centre in the model's standardised space and the same
    margin as cluster_teams. A row with a NaN, or any row when there is no model, is "unassigned" with margin 0."""
    X = np.asarray(X, float); n = len(X); X = X.reshape(n, -1) if n else X.reshape(0, 1)
    labels, margins = np.full(n, UNASSIGNED, object), np.zeros(n)
    good = np.isfinite(X).all(1) if n else np.zeros(0, bool)
    if model is not None and good.any():
        Z = ((X[good] - model["mean"]) / model["std"]).astype(np.float32)
        dist = np.linalg.norm(Z[:, None] - model["centres"][None].astype(np.float32), axis=2); d = np.sort(dist, axis=1)
        labels[good] = [model["names"][int(j)] for j in dist.argmin(1)]; margins[good] = np.clip((d[:, 1] - d[:, 0]) / (d[:, 1] + 1e-9), 0.0, 1.0)
    return labels.tolist(), margins


def cluster_teams(X, weights=None, k: int = 3, seed: int = 0) -> tuple[list, np.ndarray]:
    """Features in, labels and a margin per track out. X: one row of features per track; weights: samples per track
    (decides which groups are the teams: the two heaviest are team_a and team_b, ties go to the lower cluster index).
    Returns (labels, margins): labels[i] in GROUPS, margins[i] in [0, 1] as defined in the module text.
    With fewer tracks than groups nothing can be clustered: every track is "unassigned" with margin 0, no error.
    A row with a NaN or an infinite value is "unassigned" with margin 0 and takes no part in the clustering (one such
    row would otherwise turn every margin into NaN)."""
    X = np.asarray(X, float); n_all = len(X); X = X.reshape(n_all, -1) if n_all else X.reshape(0, 1)
    w = np.ones(n_all) if weights is None else np.asarray(weights, float).reshape(-1)
    if len(w) != n_all:
        raise ValueError(f"{n_all} tracks but {len(w)} weights")
    good = np.isfinite(X).all(1)
    if not good.all():
        lab_g, m_g = cluster_teams(X[good], w[good], k, seed)
        labels = np.full(n_all, UNASSIGNED, object); labels[good] = lab_g
        margins = np.zeros(n_all); margins[good] = m_g
        return labels.tolist(), margins
    n = n_all
    if n < k:
        return [UNASSIGNED] * n, np.zeros(n)
    model = fit_teams(X, w, k, seed); Z, lab, name = model["Z"], model["labels"], dict(enumerate(model["names"]))
    d = np.linalg.norm(Z[:, None] - model["centres"][None].astype(np.float32), axis=2); own = d[np.arange(n), lab]
    d[np.arange(n), lab] = np.inf; nxt = d.min(1)
    return [name[int(j)] for j in lab], np.clip((nxt - own) / (nxt + 1e-9), 0.0, 1.0)


def teams_v2(ids, labels, margins) -> dict:
    """{track id: {"team": group, "margin": m}}, the content of teams_v2.json (ids are ints here, strings in the file)."""
    return {int(t): {"team": g, "margin": round(float(m), 4)} for t, g, m in zip(ids, labels, margins)}


def labels_only(v2: dict) -> dict:
    """The old teams.json content {track id: group}; tracks that are "unassigned" are left out, as they always were."""
    return {int(t): r["team"] for t, r in v2.items() if r["team"] in GROUPS}


def load_teams(path) -> tuple[dict, dict | None]:
    """Read teams.json (old, labels only) or teams_v2.json. Returns (labels, margins): labels = {track id: group} as
    every existing reader expects it; margins = {track id: margin}, or None for the old file (confidence unknown)."""
    raw = json.load(open(path))
    if not any(isinstance(v, dict) for v in raw.values()):
        return {int(t): v for t, v in raw.items()}, None
    if not all(isinstance(v, dict) and "team" in v for v in raw.values()):
        raise ValueError(f"{os.path.basename(str(path))}: mixes the labels-only and the team-and-margin form")
    margins = {int(t): float(v["margin"]) if v.get("margin") is not None else 0.0 for t, v in raw.items()}
    return {int(t): v["team"] for t, v in raw.items() if v["team"] in GROUPS}, {t: (m if np.isfinite(m) else 0.0) for t, m in margins.items()}


def confident_teams(path, min_margin: float = CONFIDENT_MARGIN) -> dict:
    """{track id: group} of the tracks whose team may be used as a veto. An old labels-only file has no margin, so it
    yields nothing here: a rule that needs confidence must not treat an unknown confidence as confident."""
    labels, margins = load_teams(path)
    return {} if margins is None else {t: g for t, g in labels.items() if margins.get(t, 0.0) >= min_margin}


def margin_summary(v2: dict, weights: dict | None = None, min_margin: float = CONFIDENT_MARGIN) -> dict:
    """Aggregates of the margins (no per-track rows): quartiles, the share of tracks at or above min_margin overall
    and by group, and that share weighted by samples per track when weights = {track id: samples} is given."""
    rows = [(t, r["team"], r["margin"]) for t, r in v2.items() if r["team"] in GROUPS]
    if not rows:
        return {"n_tracks": 0, "confident_margin": min_margin}
    m = np.array([r[2] for r in rows]); ok = m >= min_margin; g = np.array([r[1] for r in rows])
    out = {"n_tracks": len(rows), "confident_margin": min_margin,
           "margin_quartiles": [round(float(q), 3) for q in np.percentile(m, [25, 50, 75])],
           "share_of_tracks_confident": round(float(ok.mean()), 3), "tracks_below_margin": int((~ok).sum()),
           "share_confident_by_group": {k: round(float(ok[g == k].mean()), 3) for k in GROUPS if (g == k).any()}}
    if weights:
        w = np.array([float(weights.get(r[0], 0)) for r in rows])
        out["share_of_samples_on_confident_tracks"] = round(float(w[ok].sum() / max(w.sum(), 1e-9)), 3)
    return out


def frame_counts(by_f: dict, teams: dict) -> dict:
    """Per-frame head counts by group over frames with 8 to 13 tracked boxes. by_f = {frame: [track id, ...]}."""
    per = np.array([[len(L)] + [sum(teams.get(t, UNASSIGNED) == g for t in L) for g in GROUPS + (UNASSIGNED,)] for L in by_f.values()], float).reshape(-1, 5)
    full = per[(per[:, 0] >= 8) & (per[:, 0] <= 13)]
    if not len(full):
        return {"frames_with_8_to_13_tracked": 0}
    return {"frames_with_8_to_13_tracked": int(len(full)),
            "mean_per_frame_in_those": {g: round(float(full[:, i + 1].mean()), 2) for i, g in enumerate(GROUPS + (UNASSIGNED,))},
            "share_of_those_frames_with_at_most_5_per_team": round(float(((full[:, 1] <= 5) & (full[:, 2] <= 5)).mean()), 3),
            "share_with_4_or_5_in_both_teams": round(float(((full[:, 1] >= 4) & (full[:, 1] <= 5) & (full[:, 2] >= 4) & (full[:, 2] <= 5)).mean()), 3)}


def wilson(k: int, n: int, z: float = 1.96) -> list | None:
    """95 percent Wilson interval of a share k of n, rounded to 4 places; None when n is 0. It treats the n units as
    independent, which frames of one clip are not: for per-frame shares it is too narrow."""
    if n <= 0:
        return None
    p = k / n; c = p + z * z / (2 * n); h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)); d = 1 + z * z / n
    return [round(max(0.0, float((c - h) / d)), 4), round(min(1.0, float((c + h) / d)), 4)]


def confident_per_frame(by_f: dict, v2: dict, min_margin: float = CONFIDENT_MARGIN, cap: int = 5) -> dict:
    """By box and by frame, for labels with a margin. by_f = {frame: [track id, ...]}. Returns the share of track
    boxes (track-frames) on a track with a confident group (margin at or above min_margin; any of the three groups,
    and a team of five), the same by group of the track, and how often more than `cap` confident tracks of one team
    are seen in one frame: over all frames with a box and over the frames with 8 to 13 boxes (a full floor)."""
    conf = {t: r["team"] for t, r in v2.items() if r["team"] in GROUPS and r["margin"] >= min_margin}
    grp = {t: r["team"] for t, r in v2.items() if r["team"] in GROUPS}
    rows = np.array([[len(L), sum(t in conf for t in L)] + [sum(conf.get(t) == g for t in L) for g in GROUPS] + [sum(grp.get(t) == g for t in L) for g in GROUPS]
                     for L in by_f.values()], float).reshape(-1, 8)
    n_box, n_fr = int(rows[:, 0].sum()), len(rows)
    if not n_box:
        return {"track_boxes": 0, "frames": n_fr, "confident_margin": min_margin}
    full = (rows[:, 0] >= 8) & (rows[:, 0] <= 13)

    def over(sel):
        k = int(sel.sum()); a, b = int((rows[sel, 2] > cap).sum()), int((rows[sel, 3] > cap).sum()); e = int(((rows[sel, 2] > cap) | (rows[sel, 3] > cap)).sum())
        return {"frames": k, "team_a": round(a / k, 4) if k else None, "team_b": round(b / k, 4) if k else None, "either_team": round(e / k, 4) if k else None,
                "either_team_frames": e, "either_team_interval_95_frames_as_independent": wilson(e, k),
                "most_confident_of_one_team_in_a_frame": int(rows[sel, 2:4].max()) if k else None}
    return {"track_boxes": n_box, "frames": n_fr, "confident_margin": min_margin,
            "share_of_track_boxes_with_a_confident_group": round(float(rows[:, 1].sum()) / n_box, 4),
            "share_of_track_boxes_with_a_confident_team_of_five": round(float(rows[:, 2:4].sum()) / n_box, 4),
            "share_of_track_boxes_on_tracks_too_short_or_unassigned": round(1 - float(rows[:, 5:8].sum()) / n_box, 4),
            "share_confident_among_boxes_of_each_group": {g: round(float(rows[:, 2 + i].sum()) / float(rows[:, 5 + i].sum()), 4) for i, g in enumerate(GROUPS) if rows[:, 5 + i].sum()},
            f"share_of_frames_with_more_than_{cap}_confident_of_one_team": {"all_frames_with_a_box": over(np.ones(n_fr, bool)), "frames_with_8_to_13_boxes": over(full)},
            "confident_rest_group_per_frame": {"mean": round(float(rows[:, 4].mean()), 2), "share_of_frames_with_more_than_3": round(float((rows[:, 4] > 3).mean()), 4)}}


def margin_distribution(v2: dict, weights: dict) -> dict:
    """Deciles of the margin over tracks and over boxes (each track counted once per box), all groups and by group."""
    rows = [(r["team"], r["margin"], float(weights.get(t, 0))) for t, r in v2.items() if r["team"] in GROUPS]
    if not rows:
        return {"n_tracks": 0}
    g = np.array([r[0] for r in rows]); m = np.array([r[1] for r in rows]); w = np.array([r[2] for r in rows]); q = [10, 25, 50, 75, 90]

    def wq(mm, ww):
        o = np.argsort(mm); c = np.cumsum(ww[o]) / max(ww.sum(), 1e-9)
        return [round(float(mm[o][min(np.searchsorted(c, p / 100), len(mm) - 1)]), 3) for p in q]
    return {"n_tracks": len(rows), "percentiles": q, "over_tracks": [round(float(v), 3) for v in np.percentile(m, q)], "over_boxes": wq(m, w),
            "by_group": {k: {"tracks": int((g == k).sum()), "boxes": int(w[g == k].sum()), "over_tracks": [round(float(v), 3) for v in np.percentile(m[g == k], q)],
                             "over_boxes": wq(m[g == k], w[g == k])} for k in GROUPS if (g == k).any()},
            "share_of_tracks_under": {str(t): round(float((m < t).mean()), 3) for t in (0.1, 0.2, 0.3, 0.5)},
            "share_of_boxes_on_tracks_under": {str(t): round(float(w[m < t].sum() / max(w.sum(), 1e-9)), 3) for t in (0.1, 0.2, 0.3, 0.5)}}


def lightness_check(X, weights, labels, seed: int = 0) -> dict:
    """What lightness does to the split between the lighter of the two kits and the rest group (referees and others).
    X: per-track (L, a, b, spread of L); labels from cluster_teams on all four. Reports, weighted by boxes: the
    lightness of the two groups, their distance in pooled spreads (d-prime), the share of each group's boxes on the
    wrong side of the midpoint between the two means, the same for the colour axes a and b, and what happens to the
    two groups when the clustering is run again without lightness (a, b and the spread of L) and on a and b only.
    Truth-free: it says whether the two GROUPS differ in lightness, not whether the rest group is the referees."""
    X = np.asarray(X, float).reshape(-1, 4); w = np.asarray(weights, float); lab = np.array(labels, object)
    teams = [g for g in GROUPS[:2] if (lab == g).any()]
    if len(teams) < 2 or not (lab == "other").any():
        return {"computable": False}
    wmean = lambda v, ww: float((v * ww).sum() / ww.sum())
    light = max(teams, key=lambda g: wmean(X[lab == g, 0], w[lab == g])); dark = [g for g in teams if g != light][0]
    A, B = lab == light, lab == "other"

    def apart(P, Q, c):  # (mean of P, mean of Q, pooled spread, distance in pooled spreads), weighted by boxes
        ma, mb = wmean(X[P, c], w[P]), wmean(X[Q, c], w[Q])
        pooled = float(np.sqrt((wmean((X[P, c] - ma) ** 2, w[P]) + wmean((X[Q, c] - mb) ** 2, w[Q])) / 2))
        return ma, mb, pooled, (round(abs(ma - mb) / pooled, 2) if pooled > 0 else None)

    def axis(c):
        ma, mb, pooled, dp = apart(A, B, c)
        mid = (ma + mb) / 2; wrong_a = float(w[A][(X[A, c] - mid) * (ma - mid) < 0].sum() / w[A].sum()); wrong_b = float(w[B][(X[B, c] - mid) * (mb - mid) < 0].sum() / w[B].sum())
        return {"mean_lighter_kit": round(ma, 1), "mean_rest_group": round(mb, 1), "pooled_spread": round(pooled, 1), "d_prime": dp,
                "share_of_boxes_on_the_wrong_side_of_the_midpoint": {"lighter_kit": round(wrong_a, 4), "rest_group": round(wrong_b, 4)}}

    def without(cols):
        l2, _ = cluster_teams(X[:, cols], w, seed=seed); l2 = np.array(l2, object); tot = float(w[A | B].sum())
        # the names of the second run follow box counts and may swap: follow each of its groups by where its boxes come from
        same = {g2: max(GROUPS, key=lambda g: float(w[(l2 == g2) & (lab == g)].sum())) for g2 in GROUPS}
        mapped = np.array([same.get(v, UNASSIGNED) for v in l2], object)
        return {"share_of_lighter_kit_boxes_now_with_the_rest_group": round(float(w[A & (mapped == "other")].sum() / w[A].sum()), 4),
                "share_of_rest_group_boxes_now_with_the_lighter_kit": round(float(w[B & (mapped == light)].sum() / w[B].sum()), 4),
                "share_of_the_boxes_of_both_that_change_group": round(float(w[(A | B) & (mapped != lab)].sum() / tot), 4),
                "groups_of_this_run_that_map_to_distinct_groups": len(set(same.values()))}
    return {"computable": True, "note": "The groups compared here were formed by a clustering that used lightness, so a large lightness distance between two of them is "
                                        "partly circular; the runs without lightness are the check that is not. No labels say the rest group is the referees.",
            "lighter_kit": light, "darker_kit": dark, "tracks": {"lighter_kit": int(A.sum()), "rest_group": int(B.sum())},
            "boxes": {"lighter_kit": int(w[A].sum()), "rest_group": int(w[B].sum())},
            "lightness_L": axis(0), "colour_a": axis(1), "colour_b": axis(2), "spread_of_L": axis(3),
            "darker_kit_against_rest_group_d_prime": {n: apart(lab == dark, B, c)[3] for n, c in (("lightness_L", 0), ("colour_a", 1), ("colour_b", 2), ("spread_of_L", 3))},
            "clustered_again_without_lightness": without([1, 2, 3]), "clustered_again_on_a_and_b_only": without([1, 2])}


def aggregate(ids, X, weights, too_short: int, v2: dict, by_f: dict, clip: str = "") -> dict:
    """The public result: counts, group colours and margin summaries only."""
    teams = labels_only(v2); X = np.asarray(X, float).reshape(-1, 4); lab = np.array([v2[t]["team"] for t in ids])
    conf = {t: g for t, g in teams.items() if v2[t]["margin"] >= CONFIDENT_MARGIN}
    return {"note": "Unsupervised team assignment from torso colour; not validated against labels. Counts only.", "clip": clip,
            "tracks_assigned": len(teams), "tracks_too_short": int(too_short), "tracks_by_group": dict(collections.Counter(teams.values())),
            "group_colour_lab_median": {g: [round(float(v), 1) for v in X[lab == g].mean(0)[:3]] for g in GROUPS if (lab == g).any()},
            **frame_counts(by_f, teams),
            "cluster_margin_median": round(float(np.median([v2[t]["margin"] for t in teams])), 3) if teams else None,
            "margins": margin_summary(v2, dict(zip(ids, weights))),
            "with_confident_teams_only": frame_counts(by_f, conf)}


def sample_video(segment: str, by_f: dict, every: int) -> dict:
    """{track id: rows of (L, a, b, spread of L)} from the video, one row per box on every `every`-th frame."""
    from msu_alpha.vision import video
    from msu_alpha.vision.track import torso_lab
    feat = collections.defaultdict(list)
    for i, im in video.frames(segment, 0, None):
        if i % every or i not in by_f:
            continue
        for tid, box in by_f[i]:
            v = torso_lab(im, box)
            if np.isfinite(v).all():
                feat[tid].append(v)
    return feat


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("segment", nargs="?", default=""); ap.add_argument("tracks"); ap.add_argument("--out", required=True)
    ap.add_argument("--features", default="", help="team_features.json of an earlier run: cluster again without the video")
    ap.add_argument("--every", type=int, default=5); ap.add_argument("--agg", default=""); ap.add_argument("--min-samples", type=int, default=6)
    ap.add_argument("--clip", default=""); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--dets", default="", help="raw detection cache (m0_track.py --save-dets): kit colour from the cache, no video")
    ap.add_argument("--match-iou", type=float, default=0.5, help="with --dets: least IoU of a track box with its cached detection")
    ap.add_argument("--agg-key", default="", help="write the aggregates under this key of the --agg file and keep its other keys")
    argv = ap.parse_args()
    if argv.dets and (argv.segment or argv.features):
        ap.error("with --dets give the tracks file only (no video, no feature cache)")
    if not argv.dets and bool(argv.segment) == bool(argv.features):
        ap.error("give either SEGMENT.mp4 TRACKS or --features FILE TRACKS or --dets CACHE TRACKS")
    if argv.dets and argv.agg:
        refuse_other_games(argv.dets, argv.tracks)
    os.makedirs(argv.out, exist_ok=True)
    boxes_f = collections.defaultdict(list)
    for row in json.load(open(argv.tracks))["tracks"]:
        boxes_f[row[0]].append((row[1], row[2]))
    if argv.features:
        c = json.load(open(argv.features)); ids = [int(t) for t in c["ids"]]; X = np.array(c["features"], float).reshape(-1, 4)
        w = np.array(c["samples"], float); short = int(c["tracks_too_short"])
        seen = {t for L in boxes_f.values() for t, _ in L}; strangers = [t for t in ids if t not in seen]
        if strangers or len(set(ids)) != len(ids) or not (len(ids) == len(X) == len(w)):
            ap.error(f"the feature cache does not belong to this tracks file ({len(strangers)} of its {len(ids)} track ids are not in it, "
                     f"{len(X)} feature rows, {len(w)} sample counts): track ids change when tracks are made or linked again")
    else:
        match = None
        if argv.dets:
            from msu_alpha.vision.track import load_dets
            found, match = match_detections(boxes_f, load_dets(argv.dets), argv.match_iou)
            samples = {t: [row for _, row in v] for t, v in found.items()}
        else:
            samples = sample_video(argv.segment, boxes_f, argv.every)
        ids, X, w, short = track_features(samples, argv.min_samples)
        short += len({t for L in boxes_f.values() for t, _ in L} - set(samples)) if argv.dets else 0  # tracks none of whose boxes found a detection
        X = X.round(3)  # cluster on exactly what the cache stores, so a rerun from the cache gives the same file
        json.dump({"ids": ids, "features": X.tolist(), "samples": [int(v) for v in w], "tracks_too_short": short,
                   "columns": ["L", "a", "b", "spread_L"], "every": 1 if argv.dets else argv.every, "min_samples": argv.min_samples},
                  open(os.path.join(argv.out, "team_features.json"), "w"))
    labels, margins = cluster_teams(X, w, seed=argv.seed); v2 = teams_v2(ids, labels, margins)
    json.dump({str(t): g for t, g in labels_only(v2).items()}, open(os.path.join(argv.out, "teams.json"), "w"))
    json.dump({str(t): r for t, r in v2.items()}, open(os.path.join(argv.out, "teams_v2.json"), "w"))
    ids_f = {f: [t for t, _ in L] for f, L in boxes_f.items()}
    agg = aggregate(ids, X, w, short, v2, ids_f, argv.clip)
    if argv.dets:
        boxes_of = collections.Counter(t for L in ids_f.values() for t in L)
        agg["note"] = ("Unsupervised team assignment from the torso colour of the cached detections (Lab with lightness); NOT validated against labels: "
                       "no team or identity labels exist. The margin is not a calibrated probability and 0.3 is a convention, not a fitted value. "
                       "Frames of one clip are not independent, so the intervals on per-frame shares are too narrow. Counts and summaries only.")
        agg["colour_source"] = "detection cache"; agg["detection_match"] = match
        agg["margin_distribution"] = margin_distribution(v2, dict(boxes_of))
        agg["confident_teams_by_box_and_frame"] = confident_per_frame(ids_f, v2)
        agg["lightness_between_lighter_kit_and_rest_group"] = lightness_check(X, w, labels, argv.seed)
    print(json.dumps(agg, indent=1))
    if argv.agg:
        if argv.agg_key:
            old = json.load(open(argv.agg)) if os.path.exists(argv.agg) else {}
            agg = {**(old if isinstance(old, dict) and "tracks_assigned" not in old else {}), argv.agg_key: agg}
        json.dump(agg, open(argv.agg, "w"), indent=1)


if __name__ == "__main__":
    main()
