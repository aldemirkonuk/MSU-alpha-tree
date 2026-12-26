#!/usr/bin/env python3
"""Quality metrics per registered frame: visible template points, share on line pixels, line recall, line cost (private output).

  PYTHONPATH=src python tools/vision/reg_metrics.py SEGMENT.mp4 reg_dir FIRST_FRAME
"""
import json, sys
import cv2
import numpy as np
from msu_alpha.vision import court, params


def main():
    seg, rdir, first = sys.argv[1], sys.argv[2], int(sys.argv[3])
    Hs = np.load(f"{rdir}/H_per_frame.npy"); rows = params.measured_rows(json.load(open(f"{rdir}/register_rows.json")), "register_rows.json")
    pts = court.sample_template(); cap = cv2.VideoCapture(seg); cap.set(cv2.CAP_PROP_POS_FRAMES, first)
    out = []
    for k, (i, how, cost, n) in enumerate(rows):
        ok, im = cap.read()
        H = Hs[k]
        if how in ("none", "coast") or np.isnan(H).any():
            continue
        q = court.quality(H, court.line_mask(im), pts)
        v_n, inl, rec = q["n"], q["inl"], q["rec"]
        out.append((i, how, cost, int(v_n), float(inl), float(rec)))
    json.dump(out, open(f"{rdir}/metrics.json", "w"))
    print("frames with metrics", len(out))


if __name__ == "__main__":
    main()
