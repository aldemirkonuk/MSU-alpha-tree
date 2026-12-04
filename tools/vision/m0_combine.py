#!/usr/bin/env python3
"""M0c: put tracks into court metres using the accepted registrations; write an overlay with a top-down court map and numbers.

  PYTHONPATH=src python tools/vision/m0_combine.py SEGMENT.mp4 --tracks run/tracks_rows.json --H reg/H_per_frame.npy --H-first 600 --metrics reg/metrics.json --out OUT_DIR
Only frames that pass the registration gate get court coordinates; the rest are reported as unregistered, never guessed.
Outputs go to a private folder; only the printed aggregates may be copied to results/vision/.
"""
import argparse, collections, json, os, subprocess
import cv2
import numpy as np
from msu_alpha.vision import court, video

GATE = dict(n=250, rec=0.09, inl=0.55, cost=4.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segment"); ap.add_argument("--tracks", required=True); ap.add_argument("--H", required=True)
    ap.add_argument("--H-first", type=int, required=True); ap.add_argument("--metrics", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    info = video.probe(a.segment); W, Hh = info["width"], info["height"]
    Hs = np.load(a.H)
    ok_frames = {m[0] for m in json.load(open(a.metrics)) if m[3] >= GATE["n"] and m[5] >= GATE["rec"] and m[4] >= GATE["inl"] and m[2] <= GATE["cost"]}
    by_frame = collections.defaultdict(list)
    for f, tid, box, sc in json.load(open(a.tracks))["tracks"]:
        by_frame[f].append((tid, box, sc))
    c = court.court_block(); sx, e0, e1 = c["sideline_x_m"], c["end_line_y_m"], c["far_end_line_y_m"]
    # top-down map: court length along the horizontal axis
    mw, mh = 420, 180
    def to_map(x, y):
        return int(10 + (y - e0) / (e1 - e0) * (mw - 20)), int(10 + (x + sx) / (2 * sx) * (mh - 20))
    base = np.full((mh, mw, 3), 30, np.uint8)
    for name, pl in court.template().items():
        if name.startswith("ft_circle_in"):
            continue
        pts = np.array([to_map(x, y) for x, y in pl], np.int32).reshape(-1, 1, 2)
        cv2.polylines(base, [pts], False, (90, 90, 90), 1, cv2.LINE_AA)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{Hh}", "-r", "30", "-i", "-", "-c:v", "libx264",
                           "-crf", "27", "-preset", "veryfast", "-pix_fmt", "yuv420p", os.path.join(a.out, "overlay_court.mp4")], stdin=subprocess.PIPE)
    last_xy = {}; pos = {}; speeds10 = []; speeds = []; on_court_counts = []; reg_frames = 0; person_frames = 0; person_frames_reg = 0; off_court = 0; in_court = 0; n = 0
    for i, im in video.frames(a.segment, a.H_first):
        n += 1
        reg = i in ok_frames
        H = Hs[i - a.H_first] if reg else None
        mp = base.copy()
        if reg:
            reg_frames += 1; Hi = np.linalg.inv(H); im = court.draw(im, H, thickness=1)
            cnt = 0
            for tid, b, sc in by_frame.get(i, []):
                person_frames += 1; person_frames_reg += 1
                foot = court.apply_h(Hi, np.array([[(b[0] + b[2]) / 2, b[3]]]))[0]
                inside = -sx - 1.0 <= foot[0] <= sx + 1.0 and e0 - 1.5 <= foot[1] <= e1 + 1.5
                if inside:
                    in_court += 1; cnt += 1
                    cv2.circle(mp, to_map(*foot), 4, (0, 255, 0), -1); cv2.putText(mp, str(tid), (to_map(*foot)[0] + 4, to_map(*foot)[1] - 3), 0, 0.35, (0, 255, 255), 1)
                    if tid in last_xy and last_xy[tid][0] == i - 1:
                        speeds.append(float(np.linalg.norm(foot - last_xy[tid][1]) * 30))
                    last_xy[tid] = (i, foot); pos[(tid, i)] = foot
                    if (tid, i - 10) in pos:
                        speeds10.append(float(np.linalg.norm(foot - pos[(tid, i - 10)]) / (10 / 30)))
                else:
                    off_court += 1
                col = (0, 255, 0) if inside else (0, 0, 255)
                cv2.rectangle(im, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), col, 2)
            on_court_counts.append(cnt)
        else:
            for tid, b, sc in by_frame.get(i, []):
                person_frames += 1
                cv2.rectangle(im, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), (160, 160, 160), 1)
        im[10:10 + mh, 10:10 + mw] = mp
        cv2.putText(im, f"f{i} {'registered' if reg else 'unregistered'}", (10, mh + 35), 0, 0.7, (0, 255, 0) if reg else (0, 0, 255), 2)
        ff.stdin.write(im.tobytes())
    ff.stdin.close(); ff.wait()
    oc = np.array(on_court_counts) if on_court_counts else np.zeros(1)
    sp = np.array(speeds) if speeds else np.zeros(1)
    s10 = np.array(speeds10) if speeds10 else np.zeros(1)
    res = {"frames": n, "registered_frames_gate": reg_frames, "registered_share": round(reg_frames / n, 3),
           "tracked_persons_in_registered_frames": person_frames_reg, "inside_court_bounds_share": round(in_court / max(1, in_court + off_court), 3),
           "on_court_persons_per_registered_frame": {"mean": round(float(oc.mean()), 2), "median": float(np.median(oc)), "share_8_to_13": round(float(((oc >= 8) & (oc <= 13)).mean()), 3)},
           "frame_to_frame_speed_m_s": {"median": round(float(np.median(sp)), 2), "p95": round(float(np.percentile(sp, 95)), 2), "share_over_12": round(float((sp > 12).mean()), 4)},
           "speed_over_10_frames_m_s": {"median": round(float(np.median(s10)), 2), "p95": round(float(np.percentile(s10, 95)), 2), "share_over_10": round(float((s10 > 10).mean()), 4)}}
    json.dump(res, open(os.path.join(a.out, "m0_combine.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
