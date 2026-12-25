#!/usr/bin/env python3
"""Fit the court template to hand points marked on single frames (anchor page output).
  PYTHONPATH=src python tools/vision/anchor_fit_points.py POINTS.json FRAME_DIR OUT_DIR
Names: FT_end_A/B (free-throw line ends), FT_circle_top, Arc_axis (3-point arc on the basket axis), Base_corner_A/B (lane meets end line).
The page does not know which lane side "A" is, and the two pairs are clicked separately, so each pair is resolved on its
own (ptz.resolve_names: the reading a camera ABOVE the floor fits best; the basket end follows the camera-side convention).
The first version swapped both pairs together and chose by line cost, which left frames whose pairs differ 30 to 43 px
off their clicks. Line pixels no longer choose or refine anything (decision record 02).
Per frame to OUT_DIR (private): the free homography through the clicks (NAME_Hhand.npy, overlay) and a row in
fit_rows.json with the reading, the pixel distance of the clicks to that homography and to the single-frame camera fit,
the residual of the next-best reading and the height of the fitted camera."""
import json, os, sys
import cv2, numpy as np
from msu_alpha.vision import court, ptz

pts_all = json.load(open(sys.argv[1])); frame_dir, out = sys.argv[2], sys.argv[3]; os.makedirs(out, exist_ok=True)
c = court.court_block(); rows = {}
for name, pts in pts_all.items():
    r = ptz.resolve_names(pts, c)
    if r is None:
        rows[name] = {"result": "fewer than 4 usable points", "n_points": len([k for k in pts if k in ptz.landmarks(c)])}; print(name, rows[name]); continue
    H = court.fit_h(r["court"], r["img"])
    np.save(os.path.join(out, f"{name}_Hhand.npy"), H)
    im = cv2.imread(os.path.join(frame_dir, name + ".png"))
    if im is not None:
        cv2.imwrite(os.path.join(out, f"{name}_hand.jpg"), cv2.resize(court.draw(im, H, thickness=2), (640, 360)))
    rows[name] = {"end": r["end"], "s_ft": r["s_ft"], "s_base": r["s_base"], "n_points": len(r["names"]),
                  "hand_px": round(float(np.median(np.linalg.norm(court.apply_h(H, r["court"]) - r["img"], axis=1))), 2),
                  "camera_fit_rms_px": round(r["rms_px"], 2), "runner_up_rms_px": round(r["runner_up_px"], 2), "camera_height_m": round(-float(r["C"][2]), 1)}
    print(name, rows[name])
json.dump(rows, open(os.path.join(out, "fit_rows.json"), "w"), indent=1)
