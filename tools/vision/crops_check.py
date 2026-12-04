#!/usr/bin/env python3
"""Make zoomed crops of projected court landmarks on chosen frames so a person can judge the registration error by eye.

  PYTHONPATH=src python tools/vision/crops_check.py SEGMENT.mp4 H_per_frame.npy FIRST_FRAME OUT.jpg FRAME [FRAME ...]
Crosshair = where the registration puts a known court corner; the offset to the real line junction is the error (px).
Output is private (it contains a frame of a game).
"""
import sys
import cv2
import numpy as np
from msu_alpha.vision import court

LM = {"FTl_n": lambda c: (-c["lane_half_width_m"], c["free_throw_line_far_edge_y_m"]), "FTr_n": lambda c: (c["lane_half_width_m"], c["free_throw_line_far_edge_y_m"]),
      "Ll_n": lambda c: (-c["lane_half_width_m"], c["end_line_y_m"]), "Lr_n": lambda c: (c["lane_half_width_m"], c["end_line_y_m"])}


def landmarks(c):
    div = c["division_line_centre_y_m"]
    out = {}
    for k, f in LM.items():
        x, y = f(c)
        out[k] = (x, y)
        out[k.replace("_n", "_f")] = (x, 2 * div - y)
    return out


def main():
    seg, hp, first, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    frames = [int(x) for x in sys.argv[5:]]
    Hs = np.load(hp)
    c = court.court_block(); lm = landmarks(c)
    cap = cv2.VideoCapture(seg)
    rows = []
    for f in frames:
        cap.set(cv2.CAP_PROP_POS_FRAMES, f); ok, im = cap.read()
        H = Hs[f - first]
        tiles = []
        if np.isnan(H).any():
            rows.append(np.full((140, 640, 3), 40, np.uint8)); cv2.putText(rows[-1], f"frame {f}: unregistered", (10, 80), 0, 0.8, (255, 255, 255), 2); continue
        for name, (x, y) in lm.items():
            p = court.apply_h(H, np.array([[x, y]]))[0]
            if 50 < p[0] < im.shape[1] - 50 and 50 < p[1] < im.shape[0] * 0.8:
                crop = im[int(p[1]) - 35:int(p[1]) + 35, int(p[0]) - 35:int(p[0]) + 35]
                crop = cv2.resize(crop, (140, 140), interpolation=cv2.INTER_CUBIC)
                cv2.line(crop, (70, 0), (70, 58), (0, 0, 255), 1); cv2.line(crop, (70, 82), (70, 139), (0, 0, 255), 1)
                cv2.line(crop, (0, 70), (58, 70), (0, 0, 255), 1); cv2.line(crop, (82, 70), (139, 70), (0, 0, 255), 1)
                cv2.putText(crop, name, (3, 12), 0, 0.4, (0, 255, 255), 1)
                tiles.append(crop)
        row = np.hstack(tiles) if tiles else np.full((140, 140, 3), 40, np.uint8)
        pad = np.full((140, max(0, 700 - row.shape[1]), 3), 20, np.uint8)
        row = np.hstack([row, pad]); cv2.putText(row, f"f{f}", (row.shape[1] - 60, 20), 0, 0.6, (0, 255, 0), 2)
        rows.append(row[:, :700])
    cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 90])


if __name__ == "__main__":
    main()
