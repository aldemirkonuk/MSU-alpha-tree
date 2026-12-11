#!/usr/bin/env python3
"""Hand anchor for the far basket of a sideline broadcast view: fit the court template to a few pixel readings, then refine on line pixels.

  PYTHONPATH=src python tools/vision/anchor_far.py FRAME.png OUT_PREFIX FTt=x,y FTb=x,y Lt=x,y Lb=x,y [FTc=x,y] [ARC=x,y]
Names (far basket, baseline on the left, near sideline at the bottom): FTt/FTb = free-throw line ends on the far/near lane line,
Lt/Lb = lane lines meeting the baseline, FTc = free-throw circle point farthest from the baseline, ARC = three-point arc point on the axis.
Writes OUT_PREFIX_Hms.npy (court -> pixels, multi-start refined) and an overlay image. Private outputs.
"""
import sys
import cv2
import numpy as np
from msu_alpha.vision import court
from msu_alpha.vision.register import refine_ls


def main():
    im = cv2.imread(sys.argv[1]); prefix = sys.argv[2]
    px = {a.split("=")[0]: tuple(float(v) for v in a.split("=")[1].split(",")) for a in sys.argv[3:]}
    c = court.court_block()
    lw, ft, div, far_end = c["lane_half_width_m"], c["free_throw_line_far_edge_y_m"], c["division_line_centre_y_m"], c["far_end_line_y_m"]
    yf = 2 * div; far_ft = yf - ft; arcy = yf - c["three_point_arc_m"]
    P = {"FTt": (-lw, far_ft), "FTb": (lw, far_ft), "Lt": (-lw, far_end), "Lb": (lw, far_end), "FTc": (0, far_ft - lw), "ARC": (0, arcy)}
    pairs = [(P[k], v) for k, v in px.items()]
    H = court.fit_h(np.array([p for p, _ in pairs]), np.array([q for _, q in pairs], float))
    pts = court.sample_template(); m = court.line_mask(im)
    rng = np.random.default_rng(3); best = (1e9, H, 0); c0 = np.array([640, 360])
    for _ in range(50):
        s = np.exp(rng.normal(0, 0.05)); t = rng.normal(0, 18, 2); th = rng.normal(0, 0.02)
        S = np.array([[s * np.cos(th), -s * np.sin(th), c0[0] * (1 - s * np.cos(th)) + c0[1] * s * np.sin(th) + t[0]],
                      [s * np.sin(th), s * np.cos(th), c0[1] * (1 - s * np.cos(th)) - c0[0] * s * np.sin(th) + t[1]], [0, 0, 1.0]])
        Hh = S @ H
        for cap in (25, 12):
            Hh, cost, n = refine_ls(Hh, m, pts, cap=cap)
        if cost < best[0] and court.plausible(Hh, im.shape[:2], pts=pts):
            best = (cost, Hh, n)
    print("multistart cost", round(best[0], 2), "n", best[2], court.quality(best[1], m, pts))
    np.save(prefix + "_Hms.npy", best[1]); cv2.imwrite(prefix + "_overlay_ms.png", court.draw(im, best[1]))


if __name__ == "__main__":
    main()
