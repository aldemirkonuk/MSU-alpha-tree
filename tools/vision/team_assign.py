#!/usr/bin/env python3
"""Team assignment of tracks from jersey colour (torso region only; no face, skin or hair), with a confidence per track.
  PYTHONPATH=src python tools/vision/team_assign.py SEGMENT.mp4 RUN/tracks_rows.json --out PRIVATE_DIR [--every 5] [--agg results/vision/x.json]
  PYTHONPATH=src python tools/vision/team_assign.py --features PRIVATE_DIR/team_features.json RUN/tracks_rows.json --out PRIVATE_DIR   (no video)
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
import argparse, collections, json, os
import numpy as np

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


def cluster_teams(X, weights=None, k: int = 3, seed: int = 0) -> tuple[list, np.ndarray]:
    """Features in, labels and a margin per track out. X: one row of features per track; weights: samples per track
    (decides which groups are the teams: the two heaviest are team_a and team_b, ties go to the lower cluster index).
    Returns (labels, margins): labels[i] in GROUPS, margins[i] in [0, 1] as defined in the module text.
    With fewer tracks than groups nothing can be clustered: every track is "unassigned" with margin 0, no error.
    A row with a NaN or an infinite value is "unassigned" with margin 0 and takes no part in the clustering (one such
    row would otherwise turn every margin into NaN)."""
    import cv2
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
    Z = ((X - X.mean(0)) / (X.std(0) + 1e-6)).astype(np.float32)
    cv2.setRNGSeed(seed)
    _, lab, cen = cv2.kmeans(Z, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 1e-4), 10, cv2.KMEANS_PP_CENTERS)
    lab = lab.ravel(); mass = [float(w[lab == j].sum()) for j in range(k)]
    order = sorted(range(k), key=lambda j: (-mass[j], j))
    name = {j: (GROUPS[r] if r < 2 else "other") for r, j in enumerate(order)}
    d = np.linalg.norm(Z[:, None] - cen[None], axis=2); own = d[np.arange(n), lab]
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
    argv = ap.parse_args()
    if bool(argv.segment) == bool(argv.features):
        ap.error("give either SEGMENT.mp4 TRACKS or --features FILE TRACKS")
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
        ids, X, w, short = track_features(sample_video(argv.segment, boxes_f, argv.every), argv.min_samples)
        X = X.round(3)  # cluster on exactly what the cache stores, so a rerun from the cache gives the same file
        json.dump({"ids": ids, "features": X.tolist(), "samples": [int(v) for v in w], "tracks_too_short": short,
                   "columns": ["L", "a", "b", "spread_L"], "every": argv.every, "min_samples": argv.min_samples},
                  open(os.path.join(argv.out, "team_features.json"), "w"))
    labels, margins = cluster_teams(X, w, seed=argv.seed); v2 = teams_v2(ids, labels, margins)
    json.dump({str(t): g for t, g in labels_only(v2).items()}, open(os.path.join(argv.out, "teams.json"), "w"))
    json.dump({str(t): r for t, r in v2.items()}, open(os.path.join(argv.out, "teams_v2.json"), "w"))
    agg = aggregate(ids, X, w, short, v2, {f: [t for t, _ in L] for f, L in boxes_f.items()}, argv.clip)
    print(json.dumps(agg, indent=1))
    if argv.agg:
        json.dump(agg, open(argv.agg, "w"), indent=1)


if __name__ == "__main__":
    main()
