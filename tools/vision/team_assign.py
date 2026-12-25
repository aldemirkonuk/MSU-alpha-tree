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
On a second clip, --confirm-of FIRST_AGG.json [--confirm-names G30,G31] (with --agg and --agg-key) adds a "confirmation"
block to the --agg file: do the margins of the blocks with the same key look the same on the two clips, by fixed rules.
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
--agg gets counts and margin summaries only. Unsupervised and not validated against labels.

Variants (the default is the behaviour described above, unchanged): --feature-set {L_a_b_spread,L_a_b,L,a_b}, --k N colour
groups (the two with the most boxes are the teams), --unit detection (cluster every box, a track takes the group most of
its boxes fall in, margin = that share minus the runner-up's) and --boxes feet_in_picture (colour only from boxes above the
picture's lower limit, where a graphic bar cuts people off; every box is still counted; give --frame-height for a
clip that is not 720 lines high). A variant adds its name and the rule's truth-free checks to --agg.
  PYTHONPATH=src python tools/vision/team_assign.py --study results/vision/team_assign_study.json --study-clip G30 DETS PASS1_TRACKS V2_TRACKS --study-clip G31 DETS PASS1_TRACKS V2_TRACKS
scores all 48 variants on both clips, chooses on the first clip alone by RULE and lets the second confirm or not. On the
two training clips of 2026-12-25 the variant chosen on G30 (--boxes feet_in_picture) is NOT confirmed by G31 and no variant
passes on both, so the default stays the old behaviour and the team groups of a clip like G31 must not be used as a veto."""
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


CONFIRM_TOL = {"share_of_track_boxes_with_a_confident_group": 0.05, "share_of_tracks_confident": 0.10, "cluster_margin_median": 0.10}
LIGHTNESS_D_PRIME = 2.0
RULE_FIRST = "set before the confirmation clip was read"
RULE_LATER = ("added after the confirmation clip's result had been seen, because the rules set first do not look at who is in the groups; not blind. Rule: the 95% "
              "intervals (frames taken as independent, so too narrow) of the share of frames with more than 5 confident tracks of one team overlap on the two clips")
REST_GROUP_FACTOR = 2.0  # the rest groups are "alike" when their head count per full frame differs by less than this factor between the clips
RULE_REVIEW = ("added in review after the confirmation clip's result had been seen; not blind. Rule: the mean number of rest-group tracks per frame with 8 to 13 "
               f"tracked differs by less than a factor of {REST_GROUP_FACTOR:g} between the two clips. Where it does not, the 'rest group' of the two clips is not the same "
               "kind of group (on the fitting clip it was read as the referees), and a lightness distance to it is not the same finding")
VARIANT_NOT_BLIND = ("This block is a variant of the method. The variants were devised after the confirmation clip had been looked at, so 'set before the confirmation "
                     "clip was read' holds for the reading rules only, not for the variant: its comparison is not a blind confirmation.")
CONFIRM_RULES = ("Reading rules of the confirmation, written before the confirmation clip was read; conventions, not fitted values and not intervals. "
                 "Margins look the same: per tracks file, the share of track boxes on a confident group differs by at most 0.05, the share of confident "
                 "tracks by at most 0.10 and the median margin by at most 0.10 between the two clips; all three = confirms, some = confirms in part. "
                 f"Lightness separates the lighter kit from the rest group: their distance in lightness is at least {LIGHTNESS_D_PRIME:g} pooled spreads "
                 "(d-prime, weighted by boxes). The two clips are different games with different kits, so group names are not comparable across them. "
                 "Nothing in the analysis depends on these rules.")


def team_headlines(block: dict) -> dict:
    """The numbers of ONE aggregate block (one tracks file of one clip) that the team headlines of round three rest on."""
    cb, li = block.get("confident_teams_by_box_and_frame") or {}, block.get("lightness_between_lighter_kit_and_rest_group") or {}
    over = (cb.get("share_of_frames_with_more_than_5_confident_of_one_team") or {}).get("all_frames_with_a_box") or {}
    ok = bool(li.get("computable"))
    return {"margins": {"share_of_track_boxes_with_a_confident_group": cb.get("share_of_track_boxes_with_a_confident_group"),
                        "share_of_tracks_confident": (block.get("margins") or {}).get("share_of_tracks_confident"), "cluster_margin_median": block.get("cluster_margin_median")},
            "also": {"tracks_assigned": block.get("tracks_assigned"), "track_boxes": cb.get("track_boxes"), "margin_quartiles": (block.get("margins") or {}).get("margin_quartiles"),
                     "share_of_track_boxes_with_a_confident_team_of_five": cb.get("share_of_track_boxes_with_a_confident_team_of_five"),
                     "share_confident_among_boxes_of_each_group": cb.get("share_confident_among_boxes_of_each_group"),
                     "share_of_frames_with_more_than_5_confident_of_one_team": over.get("either_team"),
                     "group_colour_lab_median": block.get("group_colour_lab_median")},
            "five_per_team": {"share_of_frames_with_more_than_5_confident_of_one_team": over.get("either_team"), "frames": over.get("frames"),
                              "interval_95_frames_as_independent": over.get("either_team_interval_95_frames_as_independent"),
                              "most_confident_of_one_team_in_a_frame": over.get("most_confident_of_one_team_in_a_frame"), "tracks_by_group": block.get("tracks_by_group"),
                              "mean_per_frame_in_frames_with_8_to_13_tracked": block.get("mean_per_frame_in_those"), "frames_with_8_to_13_tracked": block.get("frames_with_8_to_13_tracked"),
                              "share_of_frames_with_8_to_13_tracked_with_at_most_5_per_team": block.get("share_of_those_frames_with_at_most_5_per_team")},
            "lightness": {"computable": ok, "d_prime_lightness": li["lightness_L"]["d_prime"] if ok else None,
                          "d_prime_colour_a": li["colour_a"]["d_prime"] if ok else None, "d_prime_colour_b": li["colour_b"]["d_prime"] if ok else None,
                          "share_of_boxes_of_both_that_change_group_without_lightness": li["clustered_again_without_lightness"]["share_of_the_boxes_of_both_that_change_group"] if ok else None,
                          "separates": bool(li["lightness_L"]["d_prime"] is not None and li["lightness_L"]["d_prime"] >= LIGHTNESS_D_PRIME) if ok else None}}


def team_confirmation(ref: dict, new: dict, ref_name: str = "reference", new_name: str = "confirmation") -> dict:
    """Do the team aggregates of a second clip (`new`) look like those of the first (`ref`)? Both are --agg files of the
    cache route with the same keys (one block per tracks file); every block present in both is read by the rules of
    CONFIRM_RULES. Unsupervised on both clips: 'confirms' is the same reading twice, not a validated team assignment."""
    if "confirmation" in ref:
        raise ValueError(f"the reference file is itself a confirmation (of {ref['confirmation'].get('reference_clip')}): the reference must be the fitting clip's own --agg file")
    out = {"reference_clip": ref_name, "clip": new_name, "rules": CONFIRM_RULES, "headlines": {}}
    for key in ref:
        if isinstance(ref[key], dict) and isinstance(new.get(key), dict):
            ga, gb = (set(re.findall(r"G\d\d", str(d.get("clip", "")))) for d in (ref[key], new[key]))
            if ga and gb and ga & gb:
                raise ValueError(f"block {key}: the reference file and this run are both of {sorted(ga & gb)}: a clip cannot confirm its own headlines")
            for name, games, what in ((ref_name, ga, "reference"), (new_name, gb, "confirmation")):
                if games and re.fullmatch(r"G\d\d", name) and name not in games:
                    raise ValueError(f"block {key}: the {what} clip is called {name} but its block says {sorted(games)}")
        if not (isinstance(ref[key], dict) and isinstance(new.get(key), dict) and "tracks_assigned" in ref[key] and "tracks_assigned" in new[key]):
            continue
        a, b = team_headlines(ref[key]), team_headlines(new[key]); rows = {}
        for m, tol in CONFIRM_TOL.items():
            x, y = a["margins"][m], b["margins"][m]
            rows[m] = {ref_name: x, new_name: y, "difference": None if x is None or y is None else round(y - x, 4), "tolerance": tol,
                       "within": None if x is None or y is None else bool(abs(y - x) <= tol + 1e-9)}
        w = [r["within"] for r in rows.values()]
        same = "cannot be read on this clip" if None in w else "confirms" if all(w) else "confirms in part" if any(w) else "does not confirm"
        la, lb = a["lightness"]["separates"], b["lightness"]["separates"]
        light = ("cannot be read on this clip" if lb is None else "cannot be read: the rule does not give the headline on the reference clip" if not la
                 else "confirms" if lb else "does not confirm")
        ia, ib = a["five_per_team"]["interval_95_frames_as_independent"], b["five_per_team"]["interval_95_frames_as_independent"]
        five = "cannot be read on this clip" if not ia or not ib else "confirms" if (ib[0] <= ia[1] and ia[0] <= ib[1]) else "does not confirm"
        rest = lambda h: {"rest_group_tracks": (h["five_per_team"]["tracks_by_group"] or {}).get("other", 0), "rest_group_mean_per_frame_with_8_to_13_tracked": (h["five_per_team"]["mean_per_frame_in_frames_with_8_to_13_tracked"] or {}).get("other"),
                          "frames_with_8_to_13_tracked": h["five_per_team"]["frames_with_8_to_13_tracked"], "d_prime_colour_a_to_the_lighter_kit": h["lightness"]["d_prime_colour_a"]}
        ra, rb = rest(a), rest(b); xa, xb = ra["rest_group_mean_per_frame_with_8_to_13_tracked"], rb["rest_group_mean_per_frame_with_8_to_13_tracked"]
        alike = ("cannot be read on this clip" if xa is None or xb is None else "confirms" if max(xa, xb) < REST_GROUP_FACTOR * min(xa, xb) or xa == xb else "does not confirm")
        first = light
        if light == "confirms" and alike == "does not confirm":
            light = "confirms by the rule set first only: the rest group is not alike on the two clips (rest_group_looks_the_same), so this is not the same finding"
        out["headlines"][key] = {"team_margins_look_the_same": {"verdict": same, "rule_set": RULE_FIRST, "numbers": rows, "also": {new_name: b["also"], ref_name: a["also"]}},
                                 "lightness_separates_the_lighter_kit_from_the_rest_group": {"verdict": light, "by_the_rule_set_first_alone": first, "rule_set": RULE_FIRST, new_name: b["lightness"], ref_name: a["lightness"]},
                                 "five_per_team_check_looks_the_same": {"verdict": five, "rule_set": RULE_LATER, new_name: b["five_per_team"], ref_name: a["five_per_team"]},
                                 "rest_group_looks_the_same": {"verdict": alike, "rule_set": RULE_REVIEW, new_name: rb, ref_name: ra}}
        named = {n: d.get("variant") for n, d in ((ref_name, ref[key]), (new_name, new[key])) if d.get("variant")}
        if named:
            out["headlines"][key]["variant"] = {**named, "not_blind": VARIANT_NOT_BLIND}
    out["disagreements"] = [f"{key}: {h}{': ' + m if m else ''}" for key, H in out["headlines"].items() for h, v in H.items() if h != "variant"
                            for m in ([n for n, r in v["numbers"].items() if r["within"] is False] if "numbers" in v else ([""] if v["verdict"] == "does not confirm" else []))]
    out["reading"] = ("The margin says how clearly a track sits in its colour group, not that the groups are the two teams and a rest group: where the five-per-team "
                      "check or the rest-group check does not confirm, alike margins do not make the team labels alike, and the 0.3 margin does not protect a rule "
                      "that needs teams of five.")
    out["note"] = (f"Settings and thresholds are those of the {ref_name} run; nothing was chosen on {new_name}. No team labels on either clip. One clip each, one game each.")
    if any("variant" in h for h in out["headlines"].values()):
        out["note"] += " Blocks with a 'variant' entry are of a variant of the method and are not blind: see that entry."
    return out


# ---- study of the failure on a second clip (decision record 03, risks) and the variants it compares ------------------
FEATURE_SETS = {"L_a_b_spread": (0, 1, 2, 3), "L_a_b": (0, 1, 2), "L": (0,), "a_b": (1, 2)}  # columns of (L, a, b, spread of L)
STUDY_K, UNITS, BOXES = (3, 4, 5), ("track", "detection"), ("all", "feet_in_picture")
CURRENT_VARIANT = ("L_a_b_spread", 3, "track", "all")  # what this tool has done since its first version
RULE = {"max_share_of_frames_with_more_than_5_confident_of_one_team": 0.10, "min_share_of_track_boxes_on_a_confident_team": 0.60,
        "team_mean_per_full_frame": [3.5, 5.25], "rest_mean_per_full_frame": [1.5, 4.5], "seeds": [0, 1, 2, 3, 4], "tie_width": 0.01}
RULE_TEXT = ("Written before any variant was run on either clip. Checks on a clip, pass-1 tracklets, counted over all track boxes: (a) the share of frames with a box "
             "that have more than 5 confident tracks (margin at least 0.3) of one team is at most 0.10; (b) the share of track boxes on a confident track of one of "
             "the two teams is at least 0.60; (c) in frames with 8 to 13 tracked, the mean number of tracks per frame is 3.5 to 5.25 for each team (all labelled "
             "tracks) and 1.5 to 4.5 for the rest groups together. A variant passes on a clip when all three hold in every one of the seeds 0 to 4. Choice, on the "
             "fitting clip alone: among the variants that pass there, the lowest median over seeds of (a); variants within 0.01 of the lowest are tied and the highest "
             "median (b) wins; still tied, the earliest in the listed order (the current method is first). The second clip confirms when the chosen variant passes "
             "there in every seed; if it does not, nothing is chosen again on the second clip. Thresholds are conventions set beforehand, not fitted values.")


def variant_list() -> list:
    """The 48 variants in the listed order of the rule, the current method first: (features, k, unit, boxes)."""
    return [(f, k, u, b) for b in BOXES for u in UNITS for k in STUDY_K for f in FEATURE_SETS]


def variant_name(v) -> str:
    return "{}|k{}|{}|{}".format(*v)


def picture_bottom(y2, height: float = 720.0, bin_px: float = 4.0, cliff: float = 4.0, pile: float = 1.5, below: float = 0.05) -> float:
    """Lower limit of the picture, from where box bottoms pile up: a graphic bar across the bottom hides the floor, the
    boxes of people standing behind it all end on its upper edge, and almost none end below it. The lower edges y2 of
    the boxes in the lower half are counted in bins of bin_px; the limit is the upper end of the bin with the largest
    drop to the next bin, when that next bin holds at most 1/cliff of it (a cliff) and the bin itself holds at least
    `pile` times the mean of the five bins above it (a pile-up: where boxes merely stop, the counts taper instead),
    and at most the share `below` of these boxes end under the limit (a limit in mid-picture is none).
    Without all three (or with under 50 boxes) the picture is taken to reach the frame's own lower edge, `height`.
    cliff, pile and below are conventions; on the two clips of the study the bin is 1.9 and 9.9 times the five above
    it and about 1 percent of the boxes end under the limit.
    `height` must be the frame's height. A tracker's predicted box may end a little below the frame, so single boxes
    prove nothing; but when more than the share `below` of all boxes end under `height`, it is not the frame's height
    (a 1080-line clip read with 720) and the function raises instead of answering 720, which would cut every person
    in the lower third of such a clip."""
    y = np.asarray(y2, float).ravel(); y = y[np.isfinite(y)]
    if len(y) >= 50 and (y > height + 1.0).mean() > below:
        raise ValueError(f"{(y > height + 1.0).mean():.0%} of the boxes end below the frame height {height:g} given: give the clip's frame height (--frame-height)")
    y = y[(y >= height / 2) & (y <= height)]
    if len(y) < 50:
        return float(height)
    e = np.arange(height / 2, height + bin_px, bin_px); h = np.histogram(y, e)[0].astype(float); i = int((h[:-1] - h[1:]).argmax())
    ok = i >= 5 and h[i] > 0 and h[i + 1] * cliff <= h[i] and h[i] >= pile * h[i - 5:i].mean() and (y >= e[i + 1]).mean() <= below
    return float(e[i + 1]) if ok else float(height)


def feet_in_picture(by_f: dict, bottom: float, margin: float = 12.0) -> dict:
    """by_f = {frame: [(track id, box xyxy), ...]} without the boxes whose lower edge is within `margin` pixels of the
    picture's lower limit or below it: those people are cut off, their feet are not seen, and the 'torso region' of the
    box is not their torso. Frames that lose every box are left out."""
    out = {f: [(t, b) for t, b in L if b[3] < bottom - margin] for f, L in by_f.items()}
    return {f: L for f, L in out.items() if L}


def vote_teams(rows: list, cols, k: int = 3, seed: int = 0) -> tuple[list, np.ndarray]:
    """Per-detection clustering. rows: per track its (n, 4) colour rows. All finite rows of all tracks are clustered
    together on the columns `cols` (each box counts once; the two groups with the most boxes are the teams, every
    other group is "other"); a track takes the group most of its boxes fall in (ties: team_a, team_b, other in that
    order) and its margin is that group's share of the track's boxes minus the runner-up's share: 1 = every box in one
    group, 0 = a tie. This margin is a vote share, not the distance margin of cluster_teams. A track without a finite
    row, or any track when there are fewer rows than groups, is "unassigned" with margin 0."""
    cols = list(cols); R = [np.asarray(r, float).reshape(-1, 4) for r in rows]; R = [r[np.isfinite(r).all(1)][:, cols] for r in R]
    n = len(R); labels, margins = [UNASSIGNED] * n, np.zeros(n)
    model = fit_teams(np.vstack(R) if n else np.zeros((0, len(cols))), None, k, seed) if sum(len(r) for r in R) else None
    if model is None:
        return labels, margins
    name = np.array(model["names"], object)[model["labels"]]; at = np.cumsum([0] + [len(r) for r in R])
    for i in range(n):
        if at[i + 1] > at[i]:
            share = np.array([(name[at[i]:at[i + 1]] == g).mean() for g in GROUPS]); o = np.argsort(-share, kind="stable")
            labels[i] = GROUPS[int(o[0])]; margins[i] = float(share[o[0]] - share[o[1]])
    return labels, margins


def assign_variant(samples: dict, features: str = "L_a_b_spread", k: int = 3, unit: str = "track", min_samples: int = 6, seed: int = 0):
    """One variant of the assignment on colour samples {track id: rows of (L, a, b, spread of L)}. features: a key of
    FEATURE_SETS; k: number of colour groups (the two with the most boxes are the teams, the others "other"); unit:
    "track" (k-means on per-track medians, distance margin: the old behaviour) or "detection" (vote_teams).
    Returns (ids, X, weights, too_short, labels, margins) with X the per-track medians of all four columns."""
    if features not in FEATURE_SETS or unit not in UNITS:
        raise ValueError(f"unknown variant: features {features!r}, unit {unit!r}")
    ids, X, w, short = track_features(samples, min_samples); X = X.round(3); cols = list(FEATURE_SETS[features])
    if unit == "track":
        labels, margins = cluster_teams(X[:, cols], w, k=k, seed=seed)
    else:
        labels, margins = vote_teams([samples[t] if t in samples else samples[str(t)] for t in ids], cols, k, seed)
    return ids, X, w, short, labels, margins


def block_interval(flags, block: int = 150, n_boot: int = 1000, seed: int = 0) -> list | None:
    """95 percent interval of the mean of a per-frame 0/1 series by resampling blocks of `block` consecutive frames
    (5 s at 30 fps) with replacement: frames of one clip are not independent, neighbouring blocks nearly are. The last
    block may be shorter. None with fewer than 2 blocks. One clip only: it says nothing about other games."""
    x = np.asarray(flags, float).ravel(); parts = [x[i:i + block] for i in range(0, len(x), block)]
    if len(parts) < 2:
        return None
    s = np.array([p.sum() for p in parts]); m = np.array([len(p) for p in parts]); rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(parts), (n_boot, len(parts))); v = s[pick].sum(1) / m[pick].sum(1)
    return [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]


def truth_free_checks(by_f: dict, v2: dict, min_margin: float = CONFIDENT_MARGIN, cap: int = 5) -> dict:
    """The numbers the rule reads, for labels with a margin. by_f = {frame: [track id, ...]} with ALL track boxes.
    (a) share of frames with more than `cap` confident tracks of one team, with a block-bootstrap interval; (b) share
    of track boxes on a confident track of a team; (c) mean tracks per frame of team_a, team_b (all labelled tracks)
    and of the rest group in frames with 8 to 13 tracked. No labels: these say whether the groups could be two teams
    of five and a few others, not that they are."""
    grp = {t: r["team"] for t, r in v2.items() if r["team"] in GROUPS}; conf = {t: g for t, g in grp.items() if v2[t]["margin"] >= min_margin}
    rows = np.array([[len(by_f[f])] + [sum(conf.get(t) == g for t in by_f[f]) for g in GROUPS[:2]] + [sum(grp.get(t) == g for t in by_f[f]) for g in GROUPS]
                     for f in sorted(by_f) if by_f[f]], float).reshape(-1, 6)
    n_box = int(rows[:, 0].sum())
    if not n_box:
        return {"frames": 0, "track_boxes": 0}
    over = (rows[:, 1] > cap) | (rows[:, 2] > cap); full = rows[(rows[:, 0] >= 8) & (rows[:, 0] <= 13)]
    return {"frames": len(rows), "track_boxes": n_box,
            "share_of_frames_with_more_than_5_confident_of_one_team": round(float(over.mean()), 4), "interval_95_blocks_of_150_frames": block_interval(over),
            "most_confident_of_one_team_in_a_frame": int(rows[:, 1:3].max()),
            "share_of_track_boxes_on_a_confident_team": round(float(rows[:, 1:3].sum()) / n_box, 4),
            "frames_with_8_to_13_tracked": len(full),
            "mean_per_full_frame": {g: round(float(full[:, 3 + i].mean()), 2) for i, g in enumerate(("team_a", "team_b", "rest"))} if len(full) else None}


def rule_pass(c: dict, rule: dict = RULE) -> dict:
    """Do the checks of one run meet (a), (b), (c) of the rule? A run without boxes or without full frames passes none."""
    m = c.get("mean_per_full_frame"); lo, hi = rule["team_mean_per_full_frame"]; rlo, rhi = rule["rest_mean_per_full_frame"]
    a = bool(c.get("track_boxes")) and c["share_of_frames_with_more_than_5_confident_of_one_team"] <= rule["max_share_of_frames_with_more_than_5_confident_of_one_team"]
    b = bool(c.get("track_boxes")) and c["share_of_track_boxes_on_a_confident_team"] >= rule["min_share_of_track_boxes_on_a_confident_team"]
    cc = bool(m) and lo <= m["team_a"] <= hi and lo <= m["team_b"] <= hi and rlo <= m["rest"] <= rhi
    return {"a": bool(a), "b": bool(b), "c": bool(cc), "passes": bool(a and b and cc)}


def summarise_seeds(runs: list, rule: dict = RULE) -> dict:
    """One variant on one tracks file: the checks of its seeds in a few numbers (median, least and most over seeds)."""
    if not runs or not all(c.get("track_boxes") for c in runs):  # a tracks file without boxes: nothing to read, nothing passes
        return {"a_share_of_frames_over_5": None, "b_share_of_boxes_on_a_confident_team": None, "c_mean_per_full_frame_median_over_seeds": None, "most_confident_of_one_team_in_a_frame": None,
                "seeds": len(runs), "seeds_meeting": {k: 0 for k in ("a", "b", "c", "passes")}, "passes_in_every_seed": False}
    P = [rule_pass(c, rule) for c in runs]; a = [c["share_of_frames_with_more_than_5_confident_of_one_team"] for c in runs]; b = [c["share_of_track_boxes_on_a_confident_team"] for c in runs]
    mid = runs[int(np.argsort(a, kind="stable")[len(a) // 2])]; M = [c["mean_per_full_frame"] for c in runs if c.get("mean_per_full_frame")]
    return {"a_share_of_frames_over_5": {"median": round(float(np.median(a)), 4), "least": min(a), "most": max(a), "interval_95_of_the_median_seed": mid["interval_95_blocks_of_150_frames"]},
            "b_share_of_boxes_on_a_confident_team": {"median": round(float(np.median(b)), 4), "least": min(b), "most": max(b)},
            "c_mean_per_full_frame_median_over_seeds": {g: round(float(np.median([m[g] for m in M])), 2) for g in ("team_a", "team_b", "rest")} if M else None,
            "most_confident_of_one_team_in_a_frame": max(c["most_confident_of_one_team_in_a_frame"] for c in runs),
            "seeds": len(runs), "seeds_meeting": {k: sum(p[k] for p in P) for k in ("a", "b", "c", "passes")}, "passes_in_every_seed": all(p["passes"] for p in P)}


def choose_variant(summaries: dict, order: list, rule: dict = RULE) -> dict:
    """The choice of the rule from the summaries of ONE clip ({variant name: summarise_seeds(...)}): among the variants
    that pass in every seed, the lowest median (a); those within tie_width of it are tied, the highest median (b) wins,
    then the earliest in `order`. chosen is None when nothing passes."""
    ok = [v for v in order if v in summaries and summaries[v]["passes_in_every_seed"]]
    if not ok:
        return {"passing": [], "chosen": None, "tied_on_a": []}
    A = lambda v: summaries[v]["a_share_of_frames_over_5"]["median"]; B = lambda v: summaries[v]["b_share_of_boxes_on_a_confident_team"]["median"]
    best = min(A(v) for v in ok); tied = [v for v in ok if A(v) <= best + rule["tie_width"] + 1e-12]
    return {"passing": ok, "chosen": max(tied, key=lambda v: (B(v), -order.index(v))), "tied_on_a": tied}


def _ids(by_f: dict) -> dict:
    return {f: [t for t, _ in L] for f, L in by_f.items()}


def score_variants(cache: dict, by_f: dict, seeds=None, min_iou: float = 0.5, min_samples: int = 6, which: list | None = None, height: float = 720.0) -> dict:
    """Every variant (or those in `which`) on one tracks file of one clip: {variant name: summarise_seeds(...)}. The
    colour of each track box comes from the detection cache; the feet_in_picture variants take their colour only from
    boxes above the picture's lower limit, but every variant is counted over all track boxes."""
    seeds = RULE["seeds"] if seeds is None else seeds; ids_f = _ids(by_f)
    bottom = picture_bottom([b[3] for L in by_f.values() for _, b in L], height)
    S = {"all": match_detections(by_f, cache, min_iou)[0], "feet_in_picture": match_detections(feet_in_picture(by_f, bottom), cache, min_iou)[0]}
    S = {k: {t: [row for _, row in v] for t, v in s.items()} for k, s in S.items()}; out = {}
    for v in (variant_list() if which is None else which):
        runs = []
        for seed in seeds:
            ids, X, w, short, labels, margins = assign_variant(S[v[3]], v[0], v[1], v[2], min_samples, seed)
            runs.append(truth_free_checks(ids_f, teams_v2(ids, labels, margins)))
        out[variant_name(v)] = summarise_seeds(runs)
    return out


def diagnose_clip(cache: dict, by_f: dict, min_iou: float = 0.5, min_samples: int = 6, seed: int = 0, height: float = 720.0) -> dict:
    """Why the current method does what it does on a clip, in aggregates: the picture's lower limit and how many track
    boxes it cuts; person detections per frame by kind (not floor-flagged, floor-flagged but in no track, in a track
    and cut, in a track with feet in the picture) and the group each kind lands in by its own colour (nearest centre
    of the current method's groups, and the confident share); the colour of the groups and how far the two teams are
    apart on each axis; the lightness of the track boxes; and where the members stand in frames with more than 5
    confident of one team. Nothing here knows who is a player: 'not a player' is read from the floor flag and the box."""
    from msu_alpha.vision.track import iou_matrix
    bottom = picture_bottom([b[3] for L in by_f.values() for _, b in L], height); n_frames = int(len(cache["cam_frame"])) or len(by_f) or 1
    samples = {t: [row for _, row in v] for t, v in match_detections(by_f, cache, min_iou)[0].items()}
    ids, X, w, short = track_features(samples, min_samples); X = X.round(3); model = fit_teams(X, w, 3, seed)
    labels, margins = cluster_teams(X, w, seed=seed); v2 = teams_v2(ids, labels, margins); lab = np.array(labels, object)
    person = cache["label"] == "person"; idx = np.where(person)[0]; order = idx[np.argsort(cache["frame"][idx], kind="stable")]; fr = cache["frame"][order]
    kind = np.zeros(len(cache["frame"]), int)  # 0 not a person, 1 not floor-flagged, 2 floor-flagged in no track, 3 in a track and cut, 4 in a track with feet in the picture
    kind[person] = np.where(cache["floor"][person], 2, 1)
    for f, L in by_f.items():
        sel = order[np.searchsorted(fr, f, "left"):np.searchsorted(fr, f, "right")]; sel = sel[cache["floor"][sel]]
        if len(L) and len(sel):
            iou = iou_matrix(np.array([b for _, b in L], float).reshape(-1, 4), cache["box"][sel].astype(float)); j, v = iou.argmax(1), iou.max(1)
            for (t, b), jj, vv in zip(L, j, v):
                if vv >= min_iou:
                    kind[sel[jj]] = 3 if b[3] >= bottom - 12.0 else 4
    g_det, m_det = apply_teams(model, cache["lab"].astype(float)); g_det = np.array(g_det, object)
    names = {1: "not_floor_flagged", 2: "floor_flagged_in_no_track", 3: "in_a_track_cut_by_the_picture_bottom", 4: "in_a_track_feet_in_the_picture"}

    def landing(sel):
        n = int(sel.sum()); ok = sel & (g_det != UNASSIGNED); k = max(int(ok.sum()), 1)
        return {"detections": n, "per_frame": round(n / n_frames, 2), "share_with_a_usable_colour": round(int(ok.sum()) / n, 4) if n else None,
                "share_by_nearest_group": {g: round(float((g_det[ok] == g).mean()), 4) for g in GROUPS} if ok.any() else None,
                "share_confident_by_group": {g: round(float(((g_det[ok] == g) & (m_det[ok] >= CONFIDENT_MARGIN)).sum()) / k, 4) for g in GROUPS} if ok.any() else None}
    teams = [g for g in GROUPS[:2] if (lab == g).any()]; cen = {g: (X[lab == g] * w[lab == g, None]).sum(0) / w[lab == g].sum() for g in GROUPS if (lab == g).any()}
    wstd = lambda c: float(np.sqrt(((X[:, c] - (X[:, c] * w).sum() / w.sum()) ** 2 * w).sum() / w.sum())) if len(X) else float("nan")
    conf = {t: r["team"] for t, r in v2.items() if r["team"] in GROUPS[:2] and r["margin"] >= CONFIDENT_MARGIN}; ex = []
    for f, L in by_f.items():
        for g in GROUPS[:2]:
            mine = [b[3] >= bottom - 12.0 for t, b in L if conf.get(t) == g]
            if len(mine) > 5:
                ex.append((sum(mine), len(mine) - sum(mine)))
    ex = np.array(ex, float).reshape(-1, 2); boxes = np.array([b[3] for L in by_f.values() for _, b in L], float)
    per = np.array([len(L) for L in by_f.values() if L], float); dup = 0
    for L in by_f.values():
        if len(L) > 1:
            B = np.array([b for _, b in L], float).reshape(-1, 4); dup += int(((iou_matrix(B, B) >= 0.5).sum(1) > 1).sum())
    grp = {t: r["team"] for t, r in v2.items()}; y_of = collections.defaultdict(list)
    for L in by_f.values():
        for t, b in L:
            y_of[grp.get(t, UNASSIGNED)].append(b[3])
    return {"picture_lower_limit_px": bottom, "share_of_track_boxes_cut_by_it": round(float((boxes >= bottom - 12.0).mean()), 4) if len(boxes) else None,
            "frames": n_frames, "track_boxes_per_frame": round(len(boxes) / n_frames, 2),
            "share_of_frames_with_more_than_13_tracked": round(float((per > 13).mean()), 4) if len(per) else None, "most_tracked_in_a_frame": int(per.max()) if len(per) else None,
            "share_of_track_boxes_overlapping_another_track_box_by_half": round(dup / max(len(boxes), 1), 4),
            "lower_edge_of_the_boxes_of_each_group_px_percentiles_5_50_95": {g: [round(float(q)) for q in np.percentile(y_of[g], [5, 50, 95])] for g in GROUPS if y_of.get(g)},
            "person_detections_by_kind_and_the_group_their_own_colour_is_nearest_to": {names[k]: landing(kind == k) for k in names},
            "current_method_groups": {g: {"tracks": int((lab == g).sum()), "boxes": int(w[lab == g].sum()), "colour_L_a_b_spread_weighted_by_boxes": [round(float(x), 1) for x in cen[g]]} for g in cen},
            "distance_between_the_two_team_centres": {n: round(abs(float(cen[teams[0]][c] - cen[teams[1]][c])), 1) for c, n in enumerate(("L", "a", "b", "spread_of_L"))} if len(teams) == 2 else None,
            "spread_over_track_boxes": {n: round(wstd(c), 1) for c, n in enumerate(("L", "a", "b", "spread_of_L"))},
            "lightness_of_track_boxes_by_track_median": {"bin_edges": list(range(0, 260, 20)), "share_of_boxes": [round(float(x), 4) for x in np.histogram(X[:, 0], np.arange(0, 260, 20), weights=w)[0] / max(w.sum(), 1e-9)]},
            "frames_and_teams_with_more_than_5_confident": {"cases_frame_and_team": len(ex), "mean_members_cut_by_the_picture_bottom": round(float(ex[:, 0].mean()), 2) if len(ex) else None,
                                                             "mean_members_with_feet_in_the_picture": round(float(ex[:, 1].mean()), 2) if len(ex) else None,
                                                             "share_still_more_than_5_counting_only_feet_in_the_picture": round(float((ex[:, 1] > 5).mean()), 4) if len(ex) else None}}


def study(clips: list, seeds=None, height: float = 720.0) -> dict:
    """The whole study. clips = [(name, cache, {tracks file key: by_f}), ...]: the FIRST clip is the fitting clip and
    the first tracks file of each clip is the one the rule reads (pass-1 tracklets). The choice is made from the
    first clip's summaries before any other clip is scored; the other clips then confirm it or not, by RULE."""
    order = [variant_name(v) for v in variant_list()]; (name0, cache0, tracks0) = clips[0]; key = next(iter(tracks0))
    out = {"rule": RULE_TEXT, "rule_numbers": RULE, "variants_in_listed_order": order, "current_method": variant_name(CURRENT_VARIANT), "fitting_clip": name0, "tracks_file_of_the_rule": key,
           "scores": {name0: {k: score_variants(cache0, b, seeds, height=height) for k, b in tracks0.items()}}}
    choice = choose_variant(out["scores"][name0][key], order); out["choice_on_the_fitting_clip_alone"] = {**choice, "variants_passing": len(choice["passing"])}
    out["confirmation"] = {}
    for name, cache, tracks in clips[1:]:
        out["scores"][name] = {k: score_variants(cache, b, seeds, height=height) for k, b in tracks.items()}; S = out["scores"][name][key]
        both = [v for v in choice["passing"] if S[v]["passes_in_every_seed"]]
        out["confirmation"][name] = {"chosen": choice["chosen"], "chosen_on_this_clip": S.get(choice["chosen"]) if choice["chosen"] else None,
                                     "confirms": bool(choice["chosen"] and S[choice["chosen"]]["passes_in_every_seed"]),
                                     "variants_passing_on_this_clip": [v for v in order if S[v]["passes_in_every_seed"]],
                                     "variants_passing_on_both": both,
                                     "note": "Variants that pass here are reported, not chosen: picking one of them now would be a choice made on this clip."}
    out["diagnosis_of_the_current_method"] = {name: diagnose_clip(cache, tracks[next(iter(tracks))], height=height) for name, cache, tracks in clips}
    return out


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


STUDY_NOTE = ("Study of the team assignment from jersey colour on two 120 s training clips, from cached detections and tracks only (no video). Truth-free: there are no team "
              "or identity labels, so nothing here is validated; a variant that 'passes' gives groups that COULD be two teams of five and a few others, no more. The variant "
              "list was written after the current method's failure on the second clip had been looked at (its colours and positions), so the list is informed by that clip; "
              "the choice among the variants is made by the rule on the fitting clip alone, and the code scores the second clip only after the choice. One clip per game, "
              "two games: intervals resample 5 s blocks of one clip and say nothing about other games. The pile-up and nothing-below conditions of picture_bottom were added after "
              "the first run of the study, to keep the function from inventing a limit on a clip without a bar; they changed no number here. The limits of the rule were "
              "written knowing the current method's earlier numbers on both clips (for (a) about 0.09 on the first and 0.50 on the second, against the limit 0.10): that the "
              "current method meets them on the first clip and not on the second is how the limits were set, not a finding of this study. The picture's lower limit is inferred from where the lower edges "
              "of the boxes pile up; no frame was looked at, so that a graphic bar is what hides the floor there is an assumption. Counts and summaries only.")
STUDY_NOT_DONE = ["No team labels exist: neither the old method nor any variant is checked against truth on either clip.",
                  "Who the extra people are (referees, bench, staff, track duplicates) is read from the floor flag and box position only; the far-side bench cannot be told from "
                  "far-side players without a court registration, which is not used here.",
                  "A third training clip to choose or confirm on; with two clips a variant that fails on the second cannot be replaced without choosing on it.",
                  "Supervised or semi-supervised alternatives (a few labelled kit colours per game, the roster kit colours, a learned embedding) are outside this study."]


def run_study(ap, argv) -> None:
    """--study: read the clips' caches and tracks, run study(), add the notes and write the aggregates."""
    from msu_alpha.vision.track import load_dets
    if len(argv.study_clip) < 2 or len({c[0] for c in argv.study_clip}) != len(argv.study_clip):
        ap.error("--study needs --study-clip twice or more with different names, the fitting clip first")
    refuse_other_games(*[p for c in argv.study_clip for p in c])

    def rows(path):
        by_f = collections.defaultdict(list)
        for row in json.load(open(path))["tracks"]:
            by_f[row[0]].append((row[1], row[2]))
        return dict(by_f)
    clips = [(name, load_dets(dets), {"pass_1_tracklets": rows(p1), "tracker_v2_tracks": rows(p2)}) for name, dets, p1, p2 in argv.study_clip]
    out = {"note": STUDY_NOTE, "clips": [c[0] for c in clips], **study(clips, height=argv.frame_height), "not_done": STUDY_NOT_DONE}
    c = out["choice_on_the_fitting_clip_alone"]; conf = out["confirmation"]
    S0 = out["scores"][out["fitting_clip"]][out["tracks_file_of_the_rule"]]; ia, ib = ((S0[v]["a_share_of_frames_over_5"] or {}).get("interval_95_of_the_median_seed") if v else None for v in (c["chosen"], out["current_method"]))
    out["chosen_against_the_current_method_on_the_fitting_clip"] = None if not c["chosen"] else {
        "chosen": S0[c["chosen"]]["a_share_of_frames_over_5"], "current_method": S0[out["current_method"]]["a_share_of_frames_over_5"],
        "intervals_overlap": bool(ia and ib and ia[0] <= ib[1] and ib[0] <= ia[1]),
        "interval_reaches_the_limit_of_a": {"limit": RULE["max_share_of_frames_with_more_than_5_confident_of_one_team"],
                                            "chosen": bool(ia and ia[1] > RULE["max_share_of_frames_with_more_than_5_confident_of_one_team"]),
                                            "current_method": bool(ib and ib[1] > RULE["max_share_of_frames_with_more_than_5_confident_of_one_team"]),
                                            "note": "true = that method's pass of (a) on the fitting clip is not told apart from the limit by this clip's own interval"},
        "note": "Where the intervals overlap, or the chosen median lies inside the current method's range over seeds, the rule's choice is not a measured improvement on the fitting clip."}
    out["verdict"] = {"chosen_on_the_fitting_clip": c["chosen"], "confirmed_on": [n for n, v in conf.items() if v["confirms"]], "not_confirmed_on": [n for n, v in conf.items() if not v["confirms"]],
                      "variants_passing_on_every_clip": [v for v in c["passing"] if all(v in x["variants_passing_on_both"] for x in conf.values())]}
    os.makedirs(os.path.dirname(os.path.abspath(argv.study)), exist_ok=True); json.dump(out, open(argv.study, "w"), indent=1)
    print(json.dumps({"choice": c, "verdict": out["verdict"]}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("segment", nargs="?", default=""); ap.add_argument("tracks", nargs="?", default=None); ap.add_argument("--out", default="")
    ap.add_argument("--features", default="", help="team_features.json of an earlier run: cluster again without the video")
    ap.add_argument("--every", type=int, default=5); ap.add_argument("--agg", default=""); ap.add_argument("--min-samples", type=int, default=6)
    ap.add_argument("--clip", default=""); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--dets", default="", help="raw detection cache (m0_track.py --save-dets): kit colour from the cache, no video")
    ap.add_argument("--match-iou", type=float, default=0.5, help="with --dets: least IoU of a track box with its cached detection")
    ap.add_argument("--agg-key", default="", help="write the aggregates under this key of the --agg file and keep its other keys")
    ap.add_argument("--confirm-of", default="", help="with --dets and --agg: the --agg file of the fitting clip; adds the looks the same / does not reading to the --agg file")
    ap.add_argument("--confirm-names", default="G30,G31", help="with --confirm-of: short names of the fitting clip and of this clip")
    ap.add_argument("--feature-set", default=CURRENT_VARIANT[0], choices=sorted(FEATURE_SETS), help="colour columns to cluster on")
    ap.add_argument("--k", type=int, default=CURRENT_VARIANT[1], help="number of colour groups; the two with the most boxes are the teams")
    ap.add_argument("--unit", default=CURRENT_VARIANT[2], choices=UNITS, help="cluster per-track medians, or all boxes with a vote per track")
    ap.add_argument("--boxes", default=CURRENT_VARIANT[3], choices=BOXES, help="feet_in_picture: colour only from boxes above the picture's lower limit")
    ap.add_argument("--frame-height", type=float, default=720.0, help="with --boxes feet_in_picture and --study: the clip's frame height in pixels")
    ap.add_argument("--study", default="", help="write the variant study to this file; give --study-clip twice, the fitting clip first; nothing else is run")
    ap.add_argument("--study-clip", nargs=4, action="append", default=[], metavar=("NAME", "DETS", "PASS1_TRACKS", "V2_TRACKS"))
    argv = ap.parse_args()
    if argv.study:
        return run_study(ap, argv)
    if argv.tracks is None:
        argv.tracks, argv.segment = argv.segment, ""
    if not argv.tracks or not argv.out:
        ap.error("give the tracks file and --out")
    if argv.k < 2:
        ap.error("--k must be at least 2")
    if argv.features and (argv.unit != "track"):
        ap.error("--features holds per-track medians only: --unit detection needs the video or --dets")
    variant = (argv.feature_set, argv.k, argv.unit, argv.boxes)
    if argv.confirm_of and not (argv.dets and argv.agg and argv.agg_key):
        ap.error("--confirm-of needs --dets, --agg and --agg-key (the blocks of the two files are matched by their key)")
    if argv.dets and (argv.segment or argv.features):
        ap.error("with --dets give the tracks file only (no video, no feature cache)")
    if not argv.dets and bool(argv.segment) == bool(argv.features):
        ap.error("give either SEGMENT.mp4 TRACKS or --features FILE TRACKS or --dets CACHE TRACKS")
    if argv.dets and argv.agg:
        refuse_other_games(argv.dets, argv.tracks, argv.confirm_of)
    os.makedirs(argv.out, exist_ok=True)
    boxes_f = collections.defaultdict(list)
    for row in json.load(open(argv.tracks))["tracks"]:
        boxes_f[row[0]].append((row[1], row[2]))
    if argv.features:
        c = json.load(open(argv.features)); ids = [int(t) for t in c["ids"]]; X = np.array(c["features"], float).reshape(-1, 4)
        if c.get("boxes", "all") != argv.boxes:
            ap.error(f"the feature cache was made with --boxes {c.get('boxes', 'all')}, not {argv.boxes}")
        w = np.array(c["samples"], float); short = int(c["tracks_too_short"])
        seen = {t for L in boxes_f.values() for t, _ in L}; strangers = [t for t in ids if t not in seen]
        if strangers or len(set(ids)) != len(ids) or not (len(ids) == len(X) == len(w)):
            ap.error(f"the feature cache does not belong to this tracks file ({len(strangers)} of its {len(ids)} track ids are not in it, "
                     f"{len(X)} feature rows, {len(w)} sample counts): track ids change when tracks are made or linked again")
    else:
        match = None; colour_f = boxes_f
        if argv.boxes == "feet_in_picture":  # colour only from boxes whose feet are in the picture; every box is still counted
            bottom = picture_bottom([b[3] for L in boxes_f.values() for _, b in L], argv.frame_height); colour_f = feet_in_picture(boxes_f, bottom)
        if argv.dets:
            from msu_alpha.vision.track import load_dets
            found, match = match_detections(colour_f, load_dets(argv.dets), argv.match_iou)
            samples = {t: [row for _, row in v] for t, v in found.items()}
        else:
            samples = sample_video(argv.segment, colour_f, argv.every)
        ids, X, w, short = track_features(samples, argv.min_samples)
        short += len({t for L in boxes_f.values() for t, _ in L} - set(samples)) if (argv.dets or argv.boxes != "all") else 0  # tracks none of whose boxes gave a colour
        X = X.round(3)  # cluster on exactly what the cache stores, so a rerun from the cache gives the same file
        json.dump({"ids": ids, "features": X.tolist(), "samples": [int(v) for v in w], "tracks_too_short": short, "boxes": argv.boxes,
                   "columns": ["L", "a", "b", "spread_L"], "every": 1 if argv.dets else argv.every, "min_samples": argv.min_samples},
                  open(os.path.join(argv.out, "team_features.json"), "w"))
    if variant == CURRENT_VARIANT:
        labels, margins = cluster_teams(X, w, seed=argv.seed)  # the old behaviour, unchanged
    elif argv.unit == "track":
        labels, margins = cluster_teams(X[:, list(FEATURE_SETS[argv.feature_set])], w, k=argv.k, seed=argv.seed)
    else:
        labels, margins = vote_teams([samples[t] for t in ids], FEATURE_SETS[argv.feature_set], argv.k, argv.seed)
    v2 = teams_v2(ids, labels, margins)
    json.dump({str(t): g for t, g in labels_only(v2).items()}, open(os.path.join(argv.out, "teams.json"), "w"))
    json.dump({str(t): r for t, r in v2.items()}, open(os.path.join(argv.out, "teams_v2.json"), "w"))
    ids_f = {f: [t for t, _ in L] for f, L in boxes_f.items()}
    agg = aggregate(ids, X, w, short, v2, ids_f, argv.clip)
    if variant != CURRENT_VARIANT:  # the old behaviour writes exactly the old aggregates
        agg["variant"] = variant_name(variant)
        if argv.boxes == "feet_in_picture" and not argv.features:
            agg["picture_lower_limit_px"] = bottom; agg["share_of_track_boxes_that_gave_no_colour_because_cut_by_it"] = round(1 - sum(len(L) for L in colour_f.values()) / max(sum(len(L) for L in boxes_f.values()), 1), 4)
        agg["truth_free_checks"] = {**truth_free_checks(ids_f, v2), "note": "read by the rule of results/vision/team_assign_study.json; no labels"}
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
        if argv.confirm_of:
            names = [n.strip() for n in argv.confirm_names.split(",")]
            if len(names) != 2 or not all(names) or names[0] == names[1]:
                ap.error("--confirm-names takes two different names: FITTING,THIS")
            agg["confirmation"] = team_confirmation(json.load(open(argv.confirm_of)), {k: v for k, v in agg.items() if k != "confirmation"}, *names)
        json.dump(agg, open(argv.agg, "w"), indent=1)


if __name__ == "__main__":
    main()
