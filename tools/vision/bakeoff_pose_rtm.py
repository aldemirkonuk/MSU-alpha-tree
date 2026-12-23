#!/usr/bin/env python3
"""RTMPose (rtmlib, ONNX Runtime) on the same tracked boxes as bakeoff_pose.py; same metrics, no ground truth.
  python tools/vision/bakeoff_pose_rtm.py SEGMENT.mp4 TRACKS_ROWS.json --frames 150 --out out.json [--device cpu]
"""
import argparse, json, time
import numpy as np
from rtmlib import RTMPose
from msu_alpha.vision import video

URL = "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.zip"  # fetched with curl into a private folder (python.org certificates fail here); pass --onnx
ap = argparse.ArgumentParser(); ap.add_argument("segment"); ap.add_argument("tracks"); ap.add_argument("--frames", type=int, default=150)
ap.add_argument("--device", default="cpu"); ap.add_argument("--onnx", default=""); ap.add_argument("--out", default="")
a = ap.parse_args()
rows = json.load(open(a.tracks))["tracks"]; by = {}
for f, tid, b, s in rows:
    by.setdefault(f, []).append((tid, b))
model = RTMPose(a.onnx or URL, model_input_size=(192, 256), to_openpose=False, backend="onnxruntime", device=a.device)
kp_hist = {}; confs = []; t_inf = 0.0; nfr = 0
for i, im in video.frames(a.segment, 0, a.frames):
    items = by.get(i, [])
    if not items:
        continue
    t0 = time.perf_counter(); kps, sc = model(im, [b for _, b in items]); t_inf += time.perf_counter() - t0; nfr += 1
    for (tid, _), k, c in zip(items, kps, sc):
        confs.append(float(np.mean(c))); kp_hist.setdefault(tid, {})[i] = np.asarray(k)
jit = []
for tid, h in kp_hist.items():
    fs = sorted(h)
    for f0, f1 in zip(fs, fs[1:]):
        if f1 == f0 + 1: jit.append(float(np.linalg.norm(h[f1] - h[f0], axis=1).mean()))
res = {"repo": "rtmpose-m body7 256x192", "device": a.device, "frames": a.frames, "person_poses": len(confs), "ms_per_frame_infer": round(1000 * t_inf / max(1, nfr), 1),
       "mean_kp_conf": round(float(np.mean(confs)), 3), "share_conf_lt_0.5": round(float((np.array(confs) < 0.5).mean()), 3),
       "median_frame_to_frame_kp_px": round(float(np.median(jit)), 2), "p95_frame_to_frame_kp_px": round(float(np.percentile(jit, 95)), 2)}
print(json.dumps(res, indent=1))
if a.out: json.dump(res, open(a.out, "w"), indent=1)
