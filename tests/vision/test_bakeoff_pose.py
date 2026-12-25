"""tools/vision/bakeoff_pose.py: argument parsing, the keypoint cache (pickle + compressed npz) and the label-free summary,
on synthetic keypoints with known answers; the main loop runs on a fake model and fake frames (no video, no inference)."""
import json, os, pickle, sys, types
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools", "vision"))
import bakeoff_pose as bp

ARGS = ["seg.mp4", "tracks.json", "--repo", "r"]


def _poses():
    base = np.arange(34, dtype=np.float32).reshape(17, 2)
    kp = {7: {0: base, 1: base + [3, 4], 5: base}, 2: {1: base * 2}}
    conf = {7: {0: np.full(17, 0.9, np.float32), 1: np.full(17, 0.9, np.float32), 5: np.full(17, 0.2, np.float32)}, 2: {1: np.full(17, 0.6, np.float32)}}
    conf[2][1][15] = 0.4
    return kp, conf, {t: {f: [f, t, f + 10, t + 20] for f in h} for t, h in kp.items()}


def test_selfcheck_passes():
    bp.selfcheck()


def test_frames_zero_means_all_and_other_values_are_unchanged():
    assert bp.parse_args(ARGS).frames == 240 and bp.frame_stop(240) == 240 and bp.frame_stop(1) == 1
    assert bp.parse_args(ARGS + ["--frames", "0"]).frames == 0 and bp.frame_stop(0) is None
    for bad in (["--frames", "-1"], ["--save-kp", "kp.npz"]):
        with pytest.raises(SystemExit):
            bp.parse_args(ARGS + bad)
    assert bp.npz_path("/p/kp.pkl") == "/p/kp.npz" and bp.npz_path("/p/kp") == "/p/kp.npz"


def test_boxes_by_frame_groups_rows():
    assert bp.boxes_by_frame([[3, 7, [0, 0, 1, 1], 0.9], [4, 7, [0, 0, 2, 2], 0.7], [3, 8, [1, 1, 2, 2], 0.8]]) == {3: [(7, [0, 0, 1, 1]), (8, [1, 1, 2, 2])], 4: [(7, [0, 0, 2, 2])]}
    assert bp.boxes_by_frame([]) == {}


def test_summary_known_answers():
    kp, conf, _ = _poses()
    s = bp.summarise(kp, conf)
    assert (s["person_poses"], s["tracks"], s["consecutive_frame_pairs"]) == (4, 2, 1)
    assert (s["median_frame_to_frame_kp_px"], s["p95_frame_to_frame_kp_px"]) == (5.0, 5.0)          # a 3-4-5 shift between frames 0 and 1; frame 5 is not consecutive
    assert s["mean_kp_conf"] == round((0.9 * 34 + 0.2 * 17 + 0.6 * 16 + 0.4) / 68, 3)
    assert (s["share_conf_lt_0.5"], s["share_both_ankles_conf_ge_0.3"], s["share_both_ankles_conf_ge_0.5"]) == (0.25, 0.75, 0.5)
    empty = bp.summarise({}, {})
    assert empty["person_poses"] == 0 and all(v is None for k, v in empty.items() if k not in ("person_poses", "tracks", "consecutive_frame_pairs"))
    json.dumps(empty)


def test_save_keypoints_pickle_is_the_old_format_and_npz_holds_the_same_poses(tmp_path):
    kp, conf, box = _poses()
    pkl, npz = bp.save_keypoints(str(tmp_path / "kp.pkl"), kp, conf, box, {"repo": "r"})
    assert sorted(os.listdir(tmp_path)) == ["kp.npz", "kp.pkl"]
    old = pickle.load(open(pkl, "rb"))
    assert sorted(old) == ["conf", "kp"] and all(np.array_equal(old["kp"][t][f], kp[t][f]) and np.array_equal(old["conf"][t][f], conf[t][f]) for t in kp for f in kp[t])
    z = np.load(npz)                                                                              # no allow_pickle: plain arrays only
    assert sorted(z.files) == ["box", "conf", "frame", "kp", "meta", "track"]
    assert z["frame"].tolist() == [0, 1, 1, 5] and z["track"].tolist() == [7, 2, 7, 7] and z["kp"].dtype == np.float32
    for i, (f, t) in enumerate(zip(z["frame"], z["track"])):
        assert np.array_equal(z["kp"][i], kp[t][f]) and np.array_equal(z["conf"][i], conf[t][f]) and z["box"][i].tolist() == box[t][f]
    meta = json.loads(str(z["meta"]))
    assert meta["repo"] == "r" and "COCO-17" in meta["layout"]
    with open(npz, "rb") as fh:
        assert fh.read(2) == b"PK"
    import zipfile
    assert all(i.compress_type == zipfile.ZIP_DEFLATED for i in zipfile.ZipFile(npz).infolist())  # compressed
    bp.save_keypoints(str(tmp_path / "empty.pkl"), {}, {}, {}, {})
    assert np.load(tmp_path / "empty.npz")["kp"].shape == (0, 17, 2) and np.load(tmp_path / "empty.npz")["box"].shape == (0, 4)


@pytest.mark.parametrize("frames, n_read", [(0, 7), (3, 3), (240, 7)])
def test_main_loop_on_a_fake_model(tmp_path, monkeypatch, capsys, frames, n_read):
    import torch
    from msu_alpha.vision import video

    class Proc:
        from_pretrained = classmethod(lambda cls, repo: cls())
        def __call__(self, rgb, boxes, return_tensors): return type("I", (dict,), {"to": lambda s, d: s})(n=boxes.shape[1])
        def post_process_pose_estimation(self, out, boxes):   # keypoint k of a box sits at (x1 + k, y1): known answer per box
            return [[{"keypoints": torch.stack([torch.arange(17.0) + float(b[0]), torch.full((17,), float(b[1]))], 1), "scores": torch.full((17,), 0.8)} for b in boxes[0]]]

    class Model:
        from_pretrained = classmethod(lambda cls, repo: cls())
        to = eval = lambda self, *a: self
        def __call__(self, n, dataset_index): return n

    monkeypatch.setitem(sys.modules, "transformers", types.SimpleNamespace(AutoProcessor=Proc, VitPoseForPoseEstimation=Model))
    monkeypatch.setattr(video, "frames", lambda path, start=0, stop=None, step=1: ((i, np.zeros((8, 8, 3), np.uint8)) for i in range(7 if stop is None else min(7, stop))))
    rows = [[f, t, [10.0 * t + f, 5.0, 10.0 * t + f + 4, 25.0], 0.9] for f in (0, 1, 2, 4, 6) for t in (1, 2)]   # frames 3 and 5 have no box
    tracks = tmp_path / "tracks.json"; json.dump({"tracks": rows, "balls": [], "cams": []}, open(tracks, "w"))
    bp.main(["seg.mp4", str(tracks), "--repo", "r", "--frames", str(frames), "--device", "cpu", "--out", str(tmp_path / "o.json"), "--save-kp", str(tmp_path / "kp.pkl")])
    res = json.load(open(tmp_path / "o.json"))
    posed = [f for f in (0, 1, 2, 4, 6) if f < n_read]
    assert json.loads(capsys.readouterr().out) == res
    assert (res["frames"], res["frames_read"], res["frames_with_poses"], res["person_poses"], res["tracks"]) == (frames, n_read, len(posed), 2 * len(posed), 2)
    assert res["median_frame_to_frame_kp_px"] == 1.0 and res["mean_kp_conf"] == 0.8 and res["share_both_ankles_conf_ge_0.5"] == 1.0   # boxes move 1 px per frame
    z = np.load(tmp_path / "kp.npz")
    assert z["frame"].tolist() == [f for f in posed for _ in (1, 2)] and z["track"].tolist() == [1, 2] * len(posed)
    assert z["box"][1].tolist() == [20.0, 5.0, 24.0, 25.0] and z["kp"][1, 3].tolist() == [23.0, 5.0]       # track 2, frame 0, keypoint 3
    old = pickle.load(open(tmp_path / "kp.pkl", "rb"))
    assert sorted(old["kp"]) == [1, 2] and sorted(old["kp"][1]) == posed and old["conf"][2][posed[-1]].shape == (17,)


# --- added in review, 2026-12-25 ---

def test_one_pose_has_confidence_but_no_motion():
    kp, conf, _ = _poses()
    s = bp.summarise({2: kp[2]}, {2: conf[2]})
    assert (s["person_poses"], s["tracks"], s["consecutive_frame_pairs"]) == (1, 1, 0) and s["mean_kp_conf"] == round((0.6 * 16 + 0.4) / 17, 3)
    assert (s["share_conf_lt_0.5"], s["share_both_ankles_conf_ge_0.3"], s["share_both_ankles_conf_ge_0.5"]) == (0.0, 1.0, 0.0)
    assert s["median_frame_to_frame_kp_px"] is None and s["p95_frame_to_frame_kp_px"] is None


def test_save_kp_name_cannot_collide_with_the_npz_and_only_coco17_is_written(tmp_path):
    for bad in ("kp.NPZ", "dir/Kp.Npz"):                                                          # the same file as kp.npz on a case-insensitive disk
        with pytest.raises(SystemExit):
            bp.parse_args(ARGS + ["--save-kp", bad])
    assert bp.parse_args(ARGS + ["--save-kp", "kp.npz.pkl"]).save_kp == "kp.npz.pkl" and bp.npz_path("kp.npz.pkl") == "kp.npz.npz"
    wide = {1: {f: np.zeros((133, 2), np.float32) for f in range(17)}}                            # 17 * 133 * 2 values also fill 133 rows of 17 keypoints
    with pytest.raises(ValueError):
        bp.save_keypoints(str(tmp_path / "kp.pkl"), wide, {1: {f: np.zeros(133, np.float32) for f in range(17)}}, {1: {f: [0, 0, 1, 1] for f in range(17)}}, {})
    assert os.listdir(tmp_path) == []                                                             # refused before the pickle was written


def test_main_with_no_tracked_box_writes_strict_json_and_an_empty_cache(tmp_path, monkeypatch, capsys):
    from msu_alpha.vision import video
    never = types.SimpleNamespace(from_pretrained=lambda repo: types.SimpleNamespace(to=lambda d: types.SimpleNamespace(eval=lambda: None)))
    monkeypatch.setitem(sys.modules, "transformers", types.SimpleNamespace(AutoProcessor=never, VitPoseForPoseEstimation=never))
    monkeypatch.setattr(video, "frames", lambda path, start=0, stop=None, step=1: ((i, np.zeros((8, 8, 3), np.uint8)) for i in range(5)))
    tracks = tmp_path / "tracks.json"; json.dump({"tracks": [], "balls": [], "cams": []}, open(tracks, "w"))
    bp.main(["seg.mp4", str(tracks), "--repo", "r", "--frames", "0", "--device", "cpu", "--out", str(tmp_path / "o.json"), "--save-kp", str(tmp_path / "kp.pkl")])

    def no_constant(name): raise AssertionError("not strict JSON: " + name)                       # NaN and Infinity are not JSON
    res = json.loads(open(tmp_path / "o.json").read(), parse_constant=no_constant)
    assert json.loads(capsys.readouterr().out, parse_constant=no_constant) == res
    assert (res["frames_read"], res["frames_with_poses"], res["person_poses"], res["tracks"], res["ms_per_frame_infer"]) == (5, 0, 0, 0, 0.0)
    assert res["mean_kp_conf"] is None and res["share_both_ankles_conf_ge_0.3"] is None and res["p95_frame_to_frame_kp_px"] is None
    z = np.load(tmp_path / "kp.npz")
    assert z["kp"].shape == (0, 17, 2) and z["frame"].shape == (0,) and pickle.load(open(tmp_path / "kp.pkl", "rb")) == {"kp": {}, "conf": {}}
