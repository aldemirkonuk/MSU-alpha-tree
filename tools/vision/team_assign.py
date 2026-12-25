#!/usr/bin/env python3
"""Team assignment of tracks from jersey colour (torso region only; no face, skin or hair), for team-aware parameters.
  PYTHONPATH=src python tools/vision/team_assign.py SEGMENT.mp4 RUN/tracks_rows.json --out PRIVATE_DIR [--every 5] [--agg results/vision/x.json]
Per track: median Lab colour of the torso region (box rows 18-50 percent, columns 25-75 percent) over sampled frames; k-means with 3 groups
(two teams and a rest group for referees and others). Writes PRIVATE_DIR/teams.json {track id: group}; --agg gets counts only. Unsupervised and unvalidated."""
import argparse, collections, json, os
import cv2
import numpy as np
from msu_alpha.vision import video

ap = argparse.ArgumentParser(); ap.add_argument("segment"); ap.add_argument("tracks"); ap.add_argument("--out", required=True)
ap.add_argument("--every", type=int, default=5); ap.add_argument("--agg", default=""); ap.add_argument("--min-samples", type=int, default=6); ap.add_argument("--clip", default="")
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
by_f = collections.defaultdict(list)
for f, tid, b, s in json.load(open(a.tracks))["tracks"]:
    by_f[f].append((tid, b))
feat = collections.defaultdict(list)
for i, im in video.frames(a.segment, 0, None):
    if i % a.every or i not in by_f:
        continue
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB)
    for tid, (x1, y1, x2, y2) in by_f[i]:
        w, h = x2 - x1, y2 - y1
        xa, xb, ya, yb = int(x1 + 0.25 * w), int(x1 + 0.75 * w), int(y1 + 0.18 * h), int(y1 + 0.50 * h)
        p = lab[max(0, ya):yb, max(0, xa):xb].reshape(-1, 3)
        if len(p) >= 12:
            feat[tid].append(np.r_[np.median(p, 0), p[:, 0].std()])
ids = [t for t, v in feat.items() if len(v) >= a.min_samples]
X = np.array([np.median(feat[t], 0) for t in ids], np.float32)
Z = (X - X.mean(0)) / (X.std(0) + 1e-6)
_, lab_k, cen = cv2.kmeans(Z, 3, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 1e-4), 10, cv2.KMEANS_PP_CENTERS)
lab_k = lab_k.ravel()
weight = [sum(len(feat[t]) for t, l in zip(ids, lab_k) if l == k) for k in range(3)]
order = np.argsort(weight)[::-1]; name = {int(order[0]): "team_a", int(order[1]): "team_b", int(order[2]): "other"}
teams = {int(t): name[int(l)] for t, l in zip(ids, lab_k)}
json.dump(teams, open(os.path.join(a.out, "teams.json"), "w"))
per = []
for f, L in by_f.items():
    c = collections.Counter(teams.get(t, "unassigned") for t, _ in L)
    per.append((len(L), c["team_a"], c["team_b"], c["other"], c["unassigned"]))
per = np.array(per); full = per[(per[:, 0] >= 8) & (per[:, 0] <= 13)]
d = np.linalg.norm(Z - cen[lab_k], axis=1); d2 = np.sort(np.linalg.norm(Z[:, None] - cen[None], axis=2), axis=1)
agg = {"note": "Unsupervised team assignment from torso colour; not validated against labels. Counts only.", "clip": a.clip,
       "tracks_assigned": len(ids), "tracks_too_short": len(feat) - len(ids), "tracks_by_group": dict(collections.Counter(teams.values())),
       "group_colour_lab_median": {name[k]: [round(float(v), 1) for v in X[lab_k == k].mean(0)[:3]] for k in range(3)},
       "frames_with_8_to_13_tracked": int(len(full)),
       "mean_per_frame_in_those": {"team_a": round(float(full[:, 1].mean()), 2), "team_b": round(float(full[:, 2].mean()), 2), "other": round(float(full[:, 3].mean()), 2), "unassigned": round(float(full[:, 4].mean()), 2)},
       "share_of_those_frames_with_at_most_5_per_team": round(float(((full[:, 1] <= 5) & (full[:, 2] <= 5)).mean()), 3),
       "share_with_4_or_5_in_both_teams": round(float(((full[:, 1] >= 4) & (full[:, 1] <= 5) & (full[:, 2] >= 4) & (full[:, 2] <= 5)).mean()), 3),
       "cluster_margin_median": round(float(np.median((d2[:, 1] - d2[:, 0]) / (d2[:, 1] + 1e-9))), 3)}
print(json.dumps(agg, indent=1))
if a.agg:
    json.dump(agg, open(a.agg, "w"), indent=1)
