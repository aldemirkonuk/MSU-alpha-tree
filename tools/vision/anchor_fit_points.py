#!/usr/bin/env python3
"""Fit the court template to hand points marked on single frames (anchor page output), trying both lane sides and both ends.
  PYTHONPATH=src python tools/vision/anchor_fit_points.py POINTS.json FRAME_DIR OUT_DIR
Names: FT_end_A/B (free-throw line ends, A/B sides unknown), FT_circle_top, Arc_axis (3-point arc on the basket axis), Base_corner_A/B (lane meets end line).
For each frame, 4 hypotheses (lane sides swapped or not, near or far basket); the one with the lowest line cost wins; overlays and numbers go to OUT_DIR (private)."""
import json, os, sys
import cv2, numpy as np
from msu_alpha.vision import court

pts_all = json.load(open(sys.argv[1])); frame_dir, out = sys.argv[2], sys.argv[3]; os.makedirs(out, exist_ok=True)
c = court.court_block(); lw = c["lane_half_width_m"]; e0 = c["end_line_y_m"]; ft = c["free_throw_line_far_edge_y_m"]; arc = c["three_point_arc_m"]; div = c["division_line_centre_y_m"]
def near(s):  # court coordinates, near basket; s = +1 or -1 swaps which lane side is "A"
    return {"FT_end_A": (-s * lw, ft), "FT_end_B": (s * lw, ft), "FT_circle_top": (0.0, ft + lw), "Arc_axis": (0.0, arc),
            "Base_corner_A": (-s * lw, e0), "Base_corner_B": (s * lw, e0)}
def far(s):
    return {k: (x, 2 * div - y) for k, (x, y) in near(s).items()}
tpl = court.sample_template(); rows = {}
for name, pts in pts_all.items():
    im = cv2.imread(os.path.join(frame_dir, name + ".png")); mask = court.line_mask(im); best = None
    for end, fn in (("near", near), ("far", far)):
        for s in (1, -1):
            P = fn(s); ks = [k for k in pts if k in P]
            if len(ks) < 4: continue
            H = court.fit_h(np.array([P[k] for k in ks]), np.array([pts[k] for k in ks], float))
            if not court.plausible(H, im.shape[:2]):
                continue
            q = court.quality(H, mask, tpl)
            cand = (q["cost"] if "cost" in q else 99.0, end, s, H, q)
            if best is None or cand[0] < best[0]: best = cand
    if best is None:
        rows[name] = {"result": "no plausible fit"}; continue
    cost, end, s, H, q = best
    Hr, cr, nr = court.refine_h(H, mask, tpl)
    ok = court.plausible(Hr, im.shape[:2]); q2 = court.quality(Hr, mask, tpl)
    np.save(os.path.join(out, f'{name}_Hrefined.npy'), Hr); np.save(os.path.join(out, f'{name}_Hhand.npy'), H)
    for tag, HH in (("hand", H), ("refined", Hr)):
        o = court.draw(im.copy(), HH, thickness=2); cv2.imwrite(os.path.join(out, f"{name}_{tag}.jpg"), cv2.resize(o, (640, 360)))
    rows[name] = {"end": end, "side": s, "n_points": len([k for k in pts if k in near(1)]), "hand": {k: (round(float(v), 3) if isinstance(v, (int, float, np.floating)) else v) for k, v in q.items()},
                  "refined": {k: (round(float(v), 3) if isinstance(v, (int, float, np.floating)) else v) for k, v in q2.items()}, "refined_plausible": bool(ok)}
    print(name, rows[name])
json.dump(rows, open(os.path.join(out, "fit_rows.json"), "w"), indent=1)
