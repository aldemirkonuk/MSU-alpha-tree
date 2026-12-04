#!/usr/bin/env python3
"""Solve the fixed camera centre of a broadcast main camera from well-registered frames (joint fit of C and per-frame pan, tilt, focal).

  PYTHONPATH=src python tools/vision/ptz_calibrate.py SEGMENT.mp4 --H H_per_frame.npy --H-first 600 --metrics metrics.json --out calib.json [--n 40]
Private output (camera position of one arena); the repo keeps only this code.
"""
import argparse, json
import cv2
import numpy as np
from scipy.ndimage import map_coordinates
from scipy.optimize import least_squares
from msu_alpha.vision import court, ptz


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segment"); ap.add_argument("--H", required=True); ap.add_argument("--H-first", type=int, required=True)
    ap.add_argument("--metrics", required=True); ap.add_argument("--out", required=True); ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    Hs = np.load(a.H); met = json.load(open(a.metrics))
    good = [m for m in met if m[3] >= 250 and m[5] >= 0.09 and m[4] >= 0.6 and m[2] <= 3.0]
    dec = []
    for m in good:
        d = ptz.decompose(Hs[m[0] - a.H_first])
        if d is not None:
            f, C, R = d; pan, tilt, roll = ptz.angles(R)
            if abs(np.degrees(roll)) < 4.0:
                dec.append((m[0], f, pan, tilt, C))
    dec.sort(key=lambda t: t[1])
    rng = np.random.default_rng(a.seed)
    idx = np.unique(np.linspace(0, len(dec) - 1, a.n).astype(int))
    sel = [dec[i] for i in idx]
    C0 = np.median([d[4] for d in dec], axis=0)
    cap = cv2.VideoCapture(a.segment); pts = court.sample_template(); dts = []
    for fr, *_ in sel:
        cap.set(cv2.CAP_PROP_POS_FRAMES, fr); ok, im = cap.read()
        dts.append(cv2.distanceTransform(255 - court.line_mask(im), cv2.DIST_L2, 3).astype(np.float32))
    h, w = dts[0].shape
    def resid_one(C, k, p):
        H = ptz.homography(C, p[0], p[1], np.exp(p[2]))
        q = court.apply_h(H, pts)
        okp = np.isfinite(q).all(1) & (q[:, 0] >= 3) & (q[:, 0] < w - 3) & (q[:, 1] >= 3) & (q[:, 1] < h * 0.82)
        r = np.full(len(pts), 12.0)
        if okp.sum() >= 40:
            r[okp] = np.minimum(map_coordinates(dts[k], [q[okp, 1], q[okp, 0]], order=1, mode="nearest"), 12.0)
        return r
    def fun(x):
        C = x[:3]
        return np.concatenate([resid_one(C, k, x[3 + 3 * k:6 + 3 * k]) for k in range(len(sel))])
    x0 = np.concatenate([C0] + [[d[2], d[3], np.log(d[1])] for d in sel])
    f0 = fun(x0)
    sol = least_squares(fun, x0, loss="soft_l1", f_scale=3.0, max_nfev=25, x_scale=np.concatenate([[1, 1, 1]] + [[0.01, 0.01, 0.05]] * len(sel)))
    C = sol.x[:3]
    per = [float(np.minimum(resid_one(C, k, sol.x[3 + 3 * k:6 + 3 * k]), 12).mean()) for k in range(len(sel))]
    print("frames", len(sel), "C start", np.round(C0, 2).tolist(), "C fit", np.round(C, 2).tolist(), "mean cost px start", round(float(f0.mean()), 2), "end", round(float(np.mean(per)), 2))
    json.dump({"C": C.tolist(), "C_start": C0.tolist(), "frames": [s[0] for s in sel], "per_frame_cost_px": per, "params": sol.x[3:].reshape(-1, 3).tolist()}, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
