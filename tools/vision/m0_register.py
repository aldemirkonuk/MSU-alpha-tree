#!/usr/bin/env python3
"""M0b: register the court on every frame of a private segment (L1) and write per-frame homographies and aggregates.

  PYTHONPATH=src python tools/vision/m0_register.py SEGMENT.mp4 --out PRIVATE_DIR --anchor ANCHOR_FRAME:H.npy [--anchor ...]
The first anchor seeds the chain; all anchors seed re-acquisition. Homographies are private (they describe a specific game).
"""
import argparse, collections, json, os, time
import cv2
import numpy as np
from msu_alpha.vision import court, video
from msu_alpha.vision.register import Registrar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segment"); ap.add_argument("--out", required=True)
    ap.add_argument("--anchor", action="append", required=True, help="FRAME:path.npy (court->image homography of that frame)")
    ap.add_argument("--start", type=int, default=0); ap.add_argument("--stop", type=int, default=0)
    ap.add_argument("--overlay-every", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    anchors = [(int(x.split(":")[0]), np.load(x.split(":")[1])) for x in a.anchor]
    info = video.probe(a.segment)
    first = min(anchors)[0]
    reg = Registrar(None, anchors=[h for _, h in anchors])
    Hs, rows = {}, []
    t0 = time.time()
    # run forward from the first anchor frame, then backward from it by re-reading the head of the clip in reverse order
    order = [("fwd", first, a.stop or info["frames"])]
    for how_dir, s0, s1 in order:
        reg.H = dict(anchors)[first]; reg.H_last = reg.H; reg.prev_gray = None
        for i, im in video.frames(a.segment, s0, s1):
            r = reg.step(im, np.zeros((0, 4)))
            rows.append((i, r.how, round(r.cost, 2), r.n_pts)); Hs[i] = r.H
            if a.overlay_every and i % a.overlay_every == 0:
                cv2.imwrite(os.path.join(a.out, f"ov_{i:05d}.jpg"), court.draw(im, r.H) if r.H is not None else im)
    n = len(rows); c = collections.Counter(h for _, h, _, _ in rows)
    good = [r for r in rows if r[1] not in ("none", "coast")]
    res = {"frames_processed": n, "from_frame": first, "ways": dict(c), "registered_share": round(len(good) / n, 3),
           "coast_share": round(c["coast"] / n, 3), "unregistered_share": round(c["none"] / n, 3),
           "line_cost_px": {"median": round(float(np.median([r[2] for r in good])), 2), "p90": round(float(np.percentile([r[2] for r in good], 90)), 2)},
           "ms_per_frame": round(1000 * (time.time() - t0) / n, 1)}
    np.save(os.path.join(a.out, "H_per_frame.npy"), np.array([Hs.get(i) if Hs.get(i) is not None else np.full((3, 3), np.nan) for i in range(first, first + n)]))
    json.dump({"rows": rows}, open(os.path.join(a.out, "register_rows.json"), "w"))
    json.dump(res, open(os.path.join(a.out, "m0_register.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
