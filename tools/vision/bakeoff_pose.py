#!/usr/bin/env python3
"""Pose bake-off on tracked boxes of a private training segment (no labels: speed, confidence, temporal jitter only).
  python tools/vision/bakeoff_pose.py SEGMENT.mp4 TRACKS_ROWS.json --repo usyd-community/vitpose-base-simple --frames 240
"""
import argparse, json, time
import numpy as np, torch
from transformers import AutoProcessor, VitPoseForPoseEstimation
from msu_alpha.vision import video

ap = argparse.ArgumentParser(); ap.add_argument("segment"); ap.add_argument("tracks"); ap.add_argument("--repo", required=True)
ap.add_argument("--frames", type=int, default=240); ap.add_argument("--device", default="mps"); ap.add_argument("--out", default=""); ap.add_argument("--save-kp", default="")
a = ap.parse_args()
rows = json.load(open(a.tracks))["tracks"]; by = {}
for f, tid, b, s in rows:
    by.setdefault(f, []).append((tid, b))
proc = AutoProcessor.from_pretrained(a.repo); model = VitPoseForPoseEstimation.from_pretrained(a.repo).to(a.device).eval()
kp_hist = {}; conf_hist = {}; confs = []; t_inf = 0.0; n_ppl = 0
for i, im in video.frames(a.segment, 0, a.frames):
    items = by.get(i, [])
    if not items:
        continue
    rgb = im[:, :, ::-1].copy()
    boxes = np.array([[b[0], b[1], b[2] - b[0], b[3] - b[1]] for _, b in items], dtype=np.float32)[None]
    inp = proc(rgb, boxes=boxes, return_tensors="pt").to(a.device)
    t0 = time.perf_counter()
    with torch.no_grad():
        out = model(**inp, dataset_index=torch.tensor([0], device=a.device))
    if a.device == "mps": torch.mps.synchronize()
    elif a.device == "cuda": torch.cuda.synchronize()
    t_inf += time.perf_counter() - t0
    res = proc.post_process_pose_estimation(out, boxes=boxes)[0]
    for (tid, _), r in zip(items, res):
        k = r["keypoints"].cpu().numpy(); c = r["scores"].cpu().numpy()
        confs.append(float(c.mean())); n_ppl += 1; kp_hist.setdefault(tid, {})[i] = k; conf_hist.setdefault(tid, {})[i] = c
jit = []
for tid, h in kp_hist.items():
    fs = sorted(h)
    for f0, f1 in zip(fs, fs[1:]):
        if f1 == f0 + 1: jit.append(float(np.linalg.norm(h[f1] - h[f0], axis=1).mean()))
res = {"repo": a.repo, "device": a.device, "frames": a.frames, "person_poses": n_ppl, "ms_per_frame_infer": round(1000 * t_inf / max(1, len(set(f for h in kp_hist.values() for f in h))), 1),
       "mean_kp_conf": round(float(np.mean(confs)), 3), "share_conf_lt_0.5": round(float((np.array(confs) < 0.5).mean()), 3),
       "median_frame_to_frame_kp_px": round(float(np.median(jit)), 2), "p95_frame_to_frame_kp_px": round(float(np.percentile(jit, 95)), 2)}
print(json.dumps(res, indent=1))
if a.save_kp:  # private: per-person keypoints
    import pickle; pickle.dump({'kp': kp_hist, 'conf': conf_hist}, open(a.save_kp, 'wb'))
if a.out: json.dump(res, open(a.out, "w"), indent=1)
