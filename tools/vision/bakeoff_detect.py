#!/usr/bin/env python3
"""M0 detector bake-off on frames of one private segment. Aggregates go to results/vision/, overlays stay private.

  PYTHONPATH=src python tools/vision/bakeoff_detect.py SEGMENT.mp4 --out PRIVATE_DIR [--n 12]
Models are Hugging Face repos with permissive licences; the licence of each is recorded in the result.
"""
import argparse, json, os, resource, sys, time
import cv2
import numpy as np
import torch
from msu_alpha.vision import video
from msu_alpha.vision.detect import HFDetector, timed

CONFIGS = [  # name, repo, input (w,h) or None for the processor default, licence (checked on the model card)
    ("rtdetr_r18_640", "PekingU/rtdetr_r18vd", None, "Apache-2.0"),
    ("rtdetr_r18_1280", "PekingU/rtdetr_r18vd", (1280, 736), "Apache-2.0"),
    ("rtdetr_r50_1280", "PekingU/rtdetr_r50vd", (1280, 736), "Apache-2.0"),
]


def draw(img, dets, title):
    out = img.copy()
    for d in dets:
        col = (0, 255, 0) if d.label == "person" else (0, 165, 255)
        cv2.rectangle(out, (int(d.x1), int(d.y1)), (int(d.x2), int(d.y2)), col, 2)
    cv2.putText(out, title, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segment"); ap.add_argument("--out", required=True); ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--device", default="mps"); ap.add_argument("--only", default="")
    a = ap.parse_args()
    info = video.probe(a.segment)
    idx = np.linspace(150, info["frames"] - 150, a.n).astype(int)
    imgs = []
    for i, im in video.frames(a.segment, int(idx[0]), int(idx[-1]) + 1):
        if i in set(idx.tolist()):
            imgs.append((i, im))
    os.makedirs(a.out, exist_ok=True)
    result = {"segment_frames": info["frames"], "fps": info["fps"], "frame_indices": [i for i, _ in imgs], "device": a.device, "models": []}
    for name, repo, wh, lic in CONFIGS:
        if a.only and a.only not in name:
            continue
        t0 = time.time()
        det = HFDetector(repo, a.device, wh, score_thr=0.25)
        load_s = time.time() - t0
        dets, spf = timed(det, [im for _, im in imgs])
        rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
        mps_mb = torch.mps.driver_allocated_memory() / 1e6 if a.device == "mps" else 0
        persons = [sum(d.label == "person" and d.score >= 0.5 for d in f) for f in dets]
        balls = [sum(d.label == "sports ball" for d in f) for f in dets]
        small = [sum(d.label == "person" and d.score >= 0.5 and (d.y2 - d.y1) < 70 for d in f) for f in dets]
        result["models"].append({"name": name, "repo": repo, "licence": lic, "input": wh or "default", "params_M": round(det.n_params / 1e6, 1),
                                 "load_s": round(load_s, 1), "s_per_frame": round(spf, 3), "fps": round(1 / spf, 1),
                                 "peak_rss_mb": round(rss_mb), "mps_alloc_mb": round(mps_mb),
                                 "persons_ge0.5_per_frame": persons, "persons_mean": round(float(np.mean(persons)), 2),
                                 "small_persons_h_lt_70_mean": round(float(np.mean(small)), 2), "ball_dets_total": int(sum(balls))})
        for k in (0, 5, 10):
            if k < len(imgs):
                cv2.imwrite(os.path.join(a.out, f"{name}_f{imgs[k][0]:05d}.jpg"), draw(imgs[k][1], [d for d in dets[k] if d.score >= 0.5 or d.label == "sports ball"], f"{name} f{imgs[k][0]}"))
        print(name, result["models"][-1]["fps"], "fps; persons mean", result["models"][-1]["persons_mean"], flush=True)
        del det
    json.dump(result, open(os.path.join(a.out, "bakeoff_detect.json"), "w"), indent=1)
    print("saved", os.path.join(a.out, "bakeoff_detect.json"))


if __name__ == "__main__":
    main()
