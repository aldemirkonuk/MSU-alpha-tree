#!/usr/bin/env python3
"""Pose bake-off on tracked boxes of a private training segment (no labels: speed, confidence, temporal jitter only).
  python tools/vision/bakeoff_pose.py SEGMENT.mp4 TRACKS_ROWS.json --repo usyd-community/vitpose-base-simple --frames 240

--frames 0 runs every frame of the segment: the full-clip keypoint cache that decision records 01 and 04 ask for.
--save-kp PATH writes the per-person keypoints (PRIVATE, never in the repo) twice: the pickle at PATH that params_run.py and
pose_profile_check.py read, and a compressed npz next to it (flat arrays with the box each pose was run on, loadable without pickle).
--selfcheck runs the checks that need no video and no model (argument parsing, keypoint save, summary) and exits.
"""
from __future__ import annotations

import argparse, contextlib, io, json, os, pickle, sys, tempfile, time
import numpy as np
from msu_alpha.vision.pose_features import L_AN, R_AN

NPZ_LAYOUT = "one row per person pose, sorted by (frame, track): frame, track, kp (17, 2) x,y px, conf (17,), box x1,y1,x2,y2 px; COCO-17 order"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("segment"); ap.add_argument("tracks"); ap.add_argument("--repo", required=True)
    ap.add_argument("--frames", type=int, default=240, help="read frames 0..N-1; 0 = every frame of the segment")
    ap.add_argument("--device", default="mps"); ap.add_argument("--out", default=""); ap.add_argument("--save-kp", default="")
    a = ap.parse_args(argv)
    if a.frames < 0:
        ap.error("--frames must be 0 (every frame) or a positive count")
    if a.save_kp.lower().endswith(".npz"):  # also .NPZ: on a case-insensitive disk the npz would overwrite the pickle
        ap.error("--save-kp names the pickle; the npz is written next to it, so the name must not end in .npz")
    return a


def frame_stop(frames: int) -> int | None:
    """Stop index for video.frames: N reads frames 0..N-1 as before, 0 reads to the end of the segment."""
    return frames or None


def boxes_by_frame(rows: list) -> dict[int, list[tuple[int, list[float]]]]:
    """tracks_rows.json rows (frame, track id, box x1,y1,x2,y2, score) grouped by frame."""
    by: dict[int, list] = {}
    for f, tid, b, _ in rows:
        by.setdefault(int(f), []).append((int(tid), b))
    return by


def npz_path(save_kp: str) -> str:
    return os.path.splitext(save_kp)[0] + ".npz"


def save_keypoints(save_kp: str, kp: dict, conf: dict, box: dict, meta: dict) -> tuple[str, str]:
    """Write the keypoint cache: pickle {'kp','conf'}: {track: {frame: array}} (the format the existing readers use) and a
    compressed npz with the same poses as flat arrays plus the box of each pose, so the cache survives re-linking of track ids.
    Both go through a temporary name, so a run that dies mid-write never leaves a file that looks complete. Returns the two paths.
    Poses that are not COCO-17 raise ValueError before anything is written (the npz layout is fixed at 17 keypoints)."""
    keys = sorted((f, t) for t, h in kp.items() for f in h)
    arr = {"frame": np.array([f for f, _ in keys], np.int32), "track": np.array([t for _, t in keys], np.int32),
           "kp": np.array([kp[t][f] for f, t in keys], np.float32).reshape(len(keys), 17, 2),
           "conf": np.array([conf[t][f] for f, t in keys], np.float32).reshape(len(keys), 17),
           "box": np.array([box[t][f] for f, t in keys], np.float32).reshape(len(keys), 4),
           "meta": np.array(json.dumps({**meta, "layout": NPZ_LAYOUT}))}
    out = (save_kp, npz_path(save_kp))
    for path, write in ((out[0], lambda fh: pickle.dump({"kp": kp, "conf": conf}, fh)), (out[1], lambda fh: np.savez_compressed(fh, **arr))):
        with open(path + ".part", "wb") as fh:
            write(fh)
        os.replace(path + ".part", path)
    return out


def summarise(kp: dict, conf: dict) -> dict:
    """Label-free aggregates over all poses: confidence, ankle presence (the ground point of record 01 needs both ankles) and
    frame-to-frame keypoint motion on consecutive frames of a track. No per-person or per-frame value leaves this function."""
    c = np.array([conf[t][f] for t, h in kp.items() for f in h], float).reshape(-1, 17)
    jit = [float(np.linalg.norm(h[f1] - h[f0], axis=1).mean()) for h in kp.values() for f0, f1 in zip(sorted(h), sorted(h)[1:]) if f1 == f0 + 1]
    r = lambda v, nd: round(float(v), nd)
    res = {"person_poses": len(c), "tracks": len(kp), "consecutive_frame_pairs": len(jit),
           "mean_kp_conf": None, "share_conf_lt_0.5": None, "share_both_ankles_conf_ge_0.3": None, "share_both_ankles_conf_ge_0.5": None,
           "median_frame_to_frame_kp_px": None, "p95_frame_to_frame_kp_px": None}
    if len(c):
        ank = c[:, [L_AN, R_AN]].min(axis=1)
        res.update({"mean_kp_conf": r(c.mean(), 3), "share_conf_lt_0.5": r((c.mean(axis=1) < 0.5).mean(), 3),
                    "share_both_ankles_conf_ge_0.3": r((ank >= 0.3).mean(), 3), "share_both_ankles_conf_ge_0.5": r((ank >= 0.5).mean(), 3)})
    if jit:
        res.update({"median_frame_to_frame_kp_px": r(np.median(jit), 2), "p95_frame_to_frame_kp_px": r(np.percentile(jit, 95), 2)})
    return res


def selfcheck() -> None:
    """Checks with known answers that need no video and no model; raises AssertionError on the first failure."""
    a = parse_args(["s.mp4", "t.json", "--repo", "r"])
    assert (a.frames, frame_stop(a.frames), a.device, a.save_kp) == (240, 240, "mps", "")
    assert frame_stop(parse_args(["s.mp4", "t.json", "--repo", "r", "--frames", "0"]).frames) is None
    for bad in (["--frames", "-1"], ["--save-kp", "kp.npz"], ["--save-kp", "kp.NPZ"]):
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                parse_args(["s.mp4", "t.json", "--repo", "r"] + bad)
            raise AssertionError("accepted " + " ".join(bad))
        except SystemExit:
            pass
    assert boxes_by_frame([[3, 7, [0, 0, 1, 1], 0.9], [3, 8, [1, 1, 2, 2], 0.8], [4, 7, [0, 0, 1, 1], 0.7]]) == {3: [(7, [0, 0, 1, 1]), (8, [1, 1, 2, 2])], 4: [(7, [0, 0, 1, 1])]}
    base = np.arange(34, dtype=np.float32).reshape(17, 2)
    kp = {7: {0: base, 1: base + [3, 4], 5: base}, 2: {1: base * 2}}          # track 7 moves 5 px between frames 0 and 1; frame 5 is not consecutive
    conf = {7: {0: np.full(17, 0.9, np.float32), 1: np.full(17, 0.9, np.float32), 5: np.full(17, 0.2, np.float32)}, 2: {1: np.full(17, 0.6, np.float32)}}
    conf[2][1][L_AN] = 0.4                                                     # one ankle between the two gates
    box = {t: {f: [f, t, f + 10, t + 20] for f in h} for t, h in kp.items()}
    s = summarise(kp, conf)
    assert (s["person_poses"], s["tracks"], s["consecutive_frame_pairs"]) == (4, 2, 1)
    assert (s["median_frame_to_frame_kp_px"], s["p95_frame_to_frame_kp_px"]) == (5.0, 5.0)
    assert (s["share_conf_lt_0.5"], s["share_both_ankles_conf_ge_0.3"], s["share_both_ankles_conf_ge_0.5"]) == (0.25, 0.75, 0.5)
    assert summarise({}, {})["person_poses"] == 0 and summarise({}, {})["mean_kp_conf"] is None
    one = summarise({2: kp[2]}, {2: conf[2]})                                  # a single pose: confidence is known, motion is not
    assert (one["person_poses"], one["consecutive_frame_pairs"], one["median_frame_to_frame_kp_px"], one["share_both_ankles_conf_ge_0.5"]) == (1, 0, None, 0.0)
    assert one["mean_kp_conf"] == round((0.6 * 16 + 0.4) / 17, 3)
    with tempfile.TemporaryDirectory() as d:
        pkl, npz = save_keypoints(os.path.join(d, "kp.pkl"), kp, conf, box, {"repo": "r"})
        assert sorted(os.listdir(d)) == ["kp.npz", "kp.pkl"]                    # no .part left behind
        old = pickle.load(open(pkl, "rb"))
        assert sorted(old) == ["conf", "kp"] and np.array_equal(old["kp"][7][1], kp[7][1]) and np.array_equal(old["conf"][2][1], conf[2][1])
        z = np.load(npz)                                                       # allow_pickle stays False: plain arrays only
        assert z["frame"].tolist() == [0, 1, 1, 5] and z["track"].tolist() == [7, 2, 7, 7]
        assert z["kp"].shape == (4, 17, 2) and z["conf"].shape == (4, 17) and z["box"].tolist()[1] == [1, 2, 11, 22]
        assert np.array_equal(z["kp"][1], kp[2][1]) and np.array_equal(z["conf"][3], conf[7][5]) and json.loads(str(z["meta"]))["repo"] == "r"
        save_keypoints(os.path.join(d, "empty.pkl"), {}, {}, {}, {})
        assert np.load(os.path.join(d, "empty.npz"))["kp"].shape == (0, 17, 2)
        wide = {1: {f: np.zeros((133, 2), np.float32) for f in range(17)}}      # 17 whole-body poses: 17 * 133 * 2 values would fit 133 rows of 17
        try:
            save_keypoints(os.path.join(d, "wide.pkl"), wide, {1: {f: np.zeros(133, np.float32) for f in range(17)}}, {1: {f: [0, 0, 1, 1] for f in range(17)}}, {})
            raise AssertionError("accepted poses that are not COCO-17")
        except ValueError:
            assert not [f for f in os.listdir(d) if f.startswith("wide")]       # refused before either file was written
    print("bakeoff_pose selfcheck ok")


def main(argv: list[str] | None = None) -> None:
    a = parse_args(argv)
    import torch
    from transformers import AutoProcessor, VitPoseForPoseEstimation
    from msu_alpha.vision import video
    by = boxes_by_frame(json.load(open(a.tracks))["tracks"])
    proc = AutoProcessor.from_pretrained(a.repo); model = VitPoseForPoseEstimation.from_pretrained(a.repo).to(a.device).eval()
    kp_hist: dict = {}; conf_hist: dict = {}; box_hist: dict = {}; t_inf = 0.0; n_read = n_posed = 0
    for i, im in video.frames(a.segment, 0, frame_stop(a.frames)):
        n_read += 1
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
        t_inf += time.perf_counter() - t0; n_posed += 1
        for (tid, b), r in zip(items, proc.post_process_pose_estimation(out, boxes=boxes)[0]):
            kp_hist.setdefault(tid, {})[i] = r["keypoints"].cpu().numpy(); conf_hist.setdefault(tid, {})[i] = r["scores"].cpu().numpy(); box_hist.setdefault(tid, {})[i] = b
    res = {"repo": a.repo, "device": a.device, "frames": a.frames, "frames_read": n_read, "frames_with_poses": n_posed,
           "ms_per_frame_infer": round(1000 * t_inf / max(1, n_posed), 1), **summarise(kp_hist, conf_hist)}
    print(json.dumps(res, indent=1))
    if a.save_kp:  # private: per-person keypoints
        save_keypoints(a.save_kp, kp_hist, conf_hist, box_hist, {"repo": a.repo, "segment": os.path.basename(a.segment), "frames": a.frames, "frames_read": n_read})
    if a.out: json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    selfcheck() if sys.argv[1:] == ["--selfcheck"] else main()
