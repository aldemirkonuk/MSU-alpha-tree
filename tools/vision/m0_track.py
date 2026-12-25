#!/usr/bin/env python3
"""M0a: detect and track people on one private segment; write an overlay video and numbers to a private folder.
Court registration is M0b. Aggregates (no frames, no per-player rows) may be copied to results/vision/.

  PYTHONPATH=src python tools/vision/m0_track.py SEGMENT.mp4 --out PRIVATE_DIR [--repo PekingU/rtdetr_r18vd] [--wh 640,640]
      [--save-dets PRIVATE_DIR/dets.npz] [--no-overlay] [--revive] [--fps 59.94]
--save-dets writes every raw detection (before the floor filter) with its floor flag and torso Lab colour, so that
tracking and linking can be redone offline without the video (decision record 03). Online revival is off unless --revive.
Frame rate: --fps, or the rate in the video's header, or 30 when the header has none. Minutes are counted with that
rate; the tracker gets its nominal value (29.97 -> 30, 59.94 -> 60), so its time-based settings mean the same time at
any rate and a 29.97 clip is tracked exactly as before. --fps 30 gives the per-minute numbers of the earlier code.
"""
import argparse, json, os, resource, subprocess, time
import cv2
import numpy as np
import torch
from msu_alpha.vision import court, video
from msu_alpha.vision.detect import HFDetector
from msu_alpha.vision.track import Tracker, camera_motion, nominal_fps, resolve_fps, save_dets, torso_feat, torso_lab


FLOOR_THR = 18.0


def floor_mask(bgr):
    """Adaptive floor mask (court.floor_region) at half resolution: fans, seats and the scorebug are not floor."""
    return cv2.resize(court.floor_region(bgr, thr=FLOOR_THR), (bgr.shape[1] // 2, bgr.shape[0] // 2), interpolation=cv2.INTER_NEAREST)


def foot_on_floor(fm, box, thr=0.30):
    x1, y1, x2, y2 = [v / 2 for v in box]
    cx, w = (x1 + x2) / 2, (x2 - x1)
    xa, xb = int(max(0, cx - w / 3)), int(min(fm.shape[1], cx + w / 3 + 1))
    ya, yb = int(max(0, y2 - 4)), int(min(fm.shape[0], y2 + 8))
    if xb <= xa or yb <= ya:
        return False
    return (fm[ya:yb, xa:xb] > 0).mean() >= thr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segment"); ap.add_argument("--out", required=True)
    ap.add_argument("--repo", default="PekingU/rtdetr_r18vd"); ap.add_argument("--wh", default="640,640")
    ap.add_argument("--floor-thr", type=float, default=18.0); ap.add_argument("--foot-thr", type=float, default=0.30); ap.add_argument("--device", default="mps"); ap.add_argument("--max-frames", type=int, default=0); ap.add_argument("--revive", action="store_true"); ap.add_argument("--H", default=""); ap.add_argument("--H-rows", default=""); ap.add_argument("--revive-app", type=float, default=0.5)
    ap.add_argument("--save-dets", default="", help="write every raw detection per frame to this compressed npz (private)")
    ap.add_argument("--no-overlay", action="store_true", help="skip the overlay video encode")
    ap.add_argument("--fps", type=float, default=0.0, help="frames per second of the segment (default: the video header's rate, or 30 if it has none)")
    a = ap.parse_args()
    global FLOOR_THR
    FLOOR_THR = a.floor_thr
    os.makedirs(a.out, exist_ok=True)
    info = video.probe(a.segment); W, H = info["width"], info["height"]
    wh = tuple(int(v) for v in a.wh.split(",")) if a.wh != "default" else None
    det = HFDetector(a.repo, a.device, wh, score_thr=0.2)
    Hs = np.load(a.H) if a.H else None
    okf = {r[0] for r in json.load(open(a.H_rows))['rows'] if r[1] in ('flow', 'search')} if a.H_rows else set()
    fps, fps_source = resolve_fps(a.fps, info.get("fps"))  # true rate: minutes and the overlay's playback speed
    tr = Tracker(revive=a.revive, revive_app=a.revive_app, fps=nominal_fps(fps))
    ff = None if a.no_overlay else subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{fps:g}", "-i", "-",
         "-c:v", "libx264", "-crf", "26", "-preset", "veryfast", "-pix_fmt", "yuv420p", os.path.join(a.out, "overlay.mp4")], stdin=subprocess.PIPE)
    t_det = t_cmc = t_trk = t_floor = 0.0
    prev = None; n = 0; cuts = []; per_frame = []; spawn = []; seen_ids = {}; rows = []; ball_rows = []; cams = []; det_rows = []
    t_all = time.time()
    for i, im in video.frames(a.segment, 0, a.max_frames or None):
        t0 = time.perf_counter(); d = det([im])[0]; t_det += time.perf_counter() - t0
        t0 = time.perf_counter(); fm = floor_mask(im); t_floor += time.perf_counter() - t0
        on_floor = [(bool(a.save_dets) or x.label == "person") and foot_on_floor(fm, (x.x1, x.y1, x.x2, x.y2), a.foot_thr) for x in d]  # other labels are only tested for the cache
        ppl = [x for x, fl in zip(d, on_floor) if x.label == "person" and fl]
        if a.save_dets:  # before anything is drawn on the frame
            det_rows += [(i, (x.x1, x.y1, x.x2, x.y2), x.score, x.label, fl, torso_lab(im, (x.x1, x.y1, x.x2, x.y2))) for x, fl in zip(d, on_floor)]
        boxes = np.array([[x.x1, x.y1, x.x2, x.y2] for x in ppl]).reshape(-1, 4); sc = np.array([x.score for x in ppl])
        gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        t0 = time.perf_counter(); A = None; inl = 0
        if prev is not None:
            m = cv2.resize(fm, (W, H), interpolation=cv2.INTER_NEAREST)
            for b in boxes: m[int(max(0, b[1] - 6)):int(b[3] + 6), int(max(0, b[0] - 6)):int(b[2] + 6)] = 0
            m[int(H * 0.82):, :] = 0
            A, inl = camera_motion(prev, gray, m)
            if A is None or inl < 30:
                cuts.append(i); A = None
                tr.tracks = []  # a cut or an unusable frame: tracks are not carried across
        t_cmc += time.perf_counter() - t0
        cams.append([i, None if A is None else [round(float(v), 5) for v in A.ravel()]])
        t0 = time.perf_counter(); feats = np.array([torso_feat(im, b) for b in boxes]).reshape(len(boxes), -1) if a.revive and len(boxes) else None; courts = None
        if Hs is not None and len(boxes):
            courts = np.full((len(boxes), 2), np.nan)
            if i in okf:
                Hi = np.linalg.inv(Hs[i]); courts = court.apply_h(Hi, np.stack([(boxes[:, 0] + boxes[:, 2]) / 2, boxes[:, 3]], 1))
        out = tr.update(boxes, sc, i, A, feats, courts); t_trk += time.perf_counter() - t0
        for tid, b, s in out:
            rows.append((i, int(tid), [round(float(v), 1) for v in b], round(float(s), 3)))
            if tid not in seen_ids:
                seen_ids[tid] = i
                edge = b[0] < 25 or b[2] > W - 25 or b[1] < 25 or b[3] > H - 25
                spawn.append((i, tid, bool(edge)))
            cv2.rectangle(im, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), (0, 255, 0), 2)
            cv2.putText(im, str(tid), (int(b[0]), int(b[1]) - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        for x in d:
            if x.label == "sports ball" and x.score >= 0.3:
                ball_rows.append((i, [round(x.x1, 1), round(x.y1, 1), round(x.x2, 1), round(x.y2, 1)], round(x.score, 3)))
                cv2.circle(im, (int((x.x1 + x.x2) / 2), int((x.y1 + x.y2) / 2)), 10, (0, 165, 255), 2)
        cv2.putText(im, f"f{i} tracked {len(out)}", (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        if ff is not None:
            ff.stdin.write(im.tobytes())
        per_frame.append(len(out)); prev = gray; n += 1
    if ff is not None:
        ff.stdin.close(); ff.wait()
    if a.save_dets:
        save_dets(a.save_dets, det_rows, cams)  # private: raw boxes of a specific game
    wall = time.time() - t_all
    pf = np.array(per_frame)
    minutes = n / fps / 60
    res = {"model": a.repo, "input": a.wh, "device": a.device, "frames": n, "fps": fps, "fps_source": fps_source, "clip_seconds": round(n / fps, 2), "wall_s": round(wall, 1), "fps_end_to_end": round(n / wall, 1),
           "ms_per_frame": {"detect": round(1000 * t_det / n, 1), "floor_mask": round(1000 * t_floor / n, 1), "camera_motion": round(1000 * t_cmc / n, 1), "track": round(1000 * t_trk / n, 1)},
           "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6), "mps_alloc_mb": round(torch.mps.driver_allocated_memory() / 1e6) if a.device == "mps" else 0,
           "tracked_persons_per_frame": {"mean": round(float(pf.mean()), 2), "median": float(np.median(pf)), "share_8_to_13": round(float(((pf >= 8) & (pf <= 13)).mean()), 3), "share_lt_5": round(float((pf < 5).mean()), 3)},
           "revivals": tr.revivals, "cut_or_unusable_frames": len(cuts), "track_ids_created": len(seen_ids),
           "spawns_near_a_lost_track_per_min": round(sum(1 for *_, near in tr.spawns if near) / minutes, 1),
           "ids_created_not_at_frame_edge_per_min": round(sum(1 for _, _, e in spawn if not e) / minutes, 1),
           "track_ids_created_per_min": round(len(seen_ids) / minutes, 1),
           "per_min_note": "per minute of real time at fps (the code before --fps divided by 30 frames a second whatever the clip's rate)",
           "tracker_time_settings": tr.settings()}
    json.dump(res, open(os.path.join(a.out, "m0_track.json"), "w"), indent=1)
    json.dump({"revival_log": tr.revival_log, "cuts": cuts, "spawn": spawn, "per_frame": per_frame}, open(os.path.join(a.out, "m0_track_detail.json"), "w"))
    json.dump({"tracks": rows, "balls": ball_rows, "cams": cams}, open(os.path.join(a.out, "tracks_rows.json"), "w"))  # private: per-frame boxes
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
