#!/usr/bin/env python3
"""Do per-track pose profiles carry identity-like signal? Within-track stability vs between-track spread (private keypoint pickle in).
  python tools/vision/pose_profile_check.py kp.pkl [--min-frames 60]
For each track with enough frames, split its frames in two halves, take the median of each feature per half. Reports per feature:
  within = median |half1 - half2| over tracks; between = median |track_a - track_b| over random track pairs (halves of different tracks); ratio = within / between (lower = more stable than spread).
Tracks are tracker ids, NOT verified players: an id break puts two players in one track and inflates 'within'."""
import argparse, json, pickle, numpy as np
from msu_alpha.vision import pose_features as pf

ap = argparse.ArgumentParser(); ap.add_argument("kp"); ap.add_argument("--min-frames", type=int, default=60); ap.add_argument("--out", default="")
a = ap.parse_args()
d = pickle.load(open(a.kp, "rb")); H1, H2 = {}, {}
for tid, h in d["kp"].items():
    fs = sorted(h)
    if len(fs) < a.min_frames: continue
    F = np.array([pf.frame_features(h[f], d["conf"][tid][f]) for f in fs]); m = len(fs) // 2
    with np.errstate(all="ignore"):
        H1[tid], H2[tid] = np.nanmedian(F[:m], 0), np.nanmedian(F[m:], 0)
ids = list(H1); rng = np.random.default_rng(0); res = {"tracks": len(ids)}
for j, n in enumerate(pf.NAMES):
    w = [abs(H1[t][j] - H2[t][j]) for t in ids if np.isfinite(H1[t][j]) and np.isfinite(H2[t][j])]
    b = []
    for _ in range(2000):
        s, t = rng.choice(len(ids), 2, replace=False); x, y = H1[ids[s]][j], H2[ids[t]][j]
        if np.isfinite(x) and np.isfinite(y): b.append(abs(x - y))
    res[n] = {"within": round(float(np.median(w)), 3), "between": round(float(np.median(b)), 3), "ratio": round(float(np.median(w) / max(np.median(b), 1e-9)), 2)}
print(json.dumps(res, indent=1))
if a.out: json.dump(res, open(a.out, "w"), indent=1)
