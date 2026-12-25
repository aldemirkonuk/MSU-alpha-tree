"""From the clicked-keyframe camera to parameters: tools/vision/ptz_to_h.py, the axis convention of params_run.py on a drawn
clip with known positions and speeds, the --md rule of params_run.py, and the Colab notebook that runs it all, without Colab.
Drawn cameras and drawn people only; no footage, no private file."""
import ast, hashlib, json, re, shutil, subprocess, sys, types
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]; TOOLS = ROOT / "tools" / "vision"
sys.path.insert(0, str(TOOLS))
import bakeoff_pose, ptz_sequence as seq, ptz_to_h as p2h  # noqa: E402
from msu_alpha.vision import context, court, params, ptz, track  # noqa: E402

C = np.array([24.3, 12.87, -8.5])   # a sideline main camera, 24 m from the basket axis
FAR_RIM = 2 * court.court_block()["division_line_centre_y_m"]
NOTEBOOK = TOOLS / "colab" / "vision_clips_colab.ipynb"


def write_record(folder, rec, H):
    stem = Path(folder) / f"ptzloo_{rec['game']}_{rec['still']}"
    Path(f"{stem}_rows.json").write_text(json.dumps(rec)); np.save(f"{stem}_H.npy", H)
    return ["--rows", f"{stem}_rows.json", "--H", f"{stem}_H.npy"]


def pan_record(ys, accepted=None, f=2200.0, **kw):
    return p2h.example([p2h.aimed(C, 0.0, y, f) for y in ys], accepted=accepted, C=C, **kw)


def pinhole(cam, xy, C=C):
    """Picture point of the floor point xy, from first principles and without the H under test: z points down, so for a
    camera without roll the picture's right is down x forward, and its down completes the set."""
    pan, tilt, f = cam; fwd = np.array([np.cos(tilt) * np.cos(pan), np.cos(tilt) * np.sin(pan), np.sin(tilt)])
    right = np.cross([0, 0, 1.0], fwd); right /= np.linalg.norm(right); v = np.array([*xy, 0.0]) - C
    return np.array([640 + f * (v @ right) / (v @ fwd), 360 + f * (v @ np.cross(fwd, right)) / (v @ fwd)])


def boxes_of(xy, H, cams=None):
    """Boxes (T, 4) of a drawn person whose feet stand at court metres xy (T, 2), seen through H (T, 3, 3), or through the
    pinhole of cams, which does not use H at all."""
    foot = np.array([court.apply_h(h, p[None])[0] for h, p in zip(H, xy)] if cams is None else [pinhole(c, p) for c, p in zip(cams, xy)])
    return np.stack([foot[:, 0] - 26, foot[:, 1] - 150, foot[:, 0] + 26, foot[:, 1]], 1)


# ------------------------------------------------------------------ (1) the conversion
def test_only_accepted_frames_are_handed_on_and_every_homography_is_unchanged():
    ok = np.ones(80, bool); ok[[0, 1, 30, 31, 32]] = False; ok[50:60] = False
    rec, H = pan_record(5.0 + 0.1 * np.arange(80), ok)
    Hs, out, agg = p2h.convert(rec, H)
    assert np.array_equal(np.isfinite(Hs).all((1, 2)), ok) and np.array_equal(Hs[ok], H[ok]) and np.isnan(Hs[~ok]).all()
    st = {r[0]: r[1] for r in out["rows"]}
    assert [f for f in st if st[f] == "none"] == np.flatnonzero(~ok).tolist() and [f for f in st if st[f] == "search"] == [2, 33, 60]   # every gap starts a new piece
    assert out["cuts"] == [] and agg["accepted"] == 65 and agg["with_a_camera_but_not_accepted"] == 15 and agg["pieces"] == 3 and agg["new_piece_after_a_gap"] == 2 and agg["new_piece_at_a_jump"] == 0
    json.dumps(agg, allow_nan=False); assert "rows" not in agg and "C" not in agg
    none = p2h.convert(*pan_record(np.full(4, 5.0), np.zeros(4, bool)))
    assert np.isnan(none[0]).all() and none[1]["cuts"] == [] and none[2]["accepted_share"] == 0.0


def test_jumps_cuts_and_fast_pans():
    y = 4.0 + 0.3 * np.arange(60)                                                                      # a whip pan, 9 m/s along the floor: no jump
    assert p2h.convert(*pan_record(y))[2]["pieces"] == 1
    for size, jump, cut in ((0.1, 0, 0), (0.8, 1, 0), (6.0, 1, 1), (-9.0, 1, 1)):
        z = y.copy(); z[25:] += size; _, out, agg = p2h.convert(*pan_record(z))
        assert (agg["new_piece_at_a_jump"], agg["of_them_cuts"]) == (jump, cut) and out["cuts"] == [25] * cut
        assert [r[0] for r in out["rows"] if r[1] == "search"] == [0] + [25] * jump                    # exactly the first frame of the new view
    z = y.copy(); z[25] += 0.8                                                                         # one bad frame: it stands alone, both sides are cut off from it
    assert [r[0] for r in p2h.convert(*pan_record(z))[1]["rows"] if r[1] == "search"] == [0, 25, 26]
    z = y.copy(); z[25:] += 6.0; ok = np.ones(60, bool); ok[24:27] = False                             # the cut falls into a short gap: found at the next accepted frame
    assert p2h.convert(*pan_record(z, ok))[1]["cuts"] == [27]
    assert p2h.selfcheck()["ptz_to_h_selfcheck"] == "passed"


def test_a_cut_between_accepted_frames_without_neighbours_and_at_the_limit_of_the_gap():
    y = np.r_[np.full(20, 4.0), np.full(20, 21.0)]
    for on, cuts in (([19, 20], [20]), ([14, 20], [20]), ([*range(15), *range(20, 40)], [20]), ([*range(14), *range(20, 40)], [])):   # the last: 6 frames missing, not looked for
        ok = np.zeros(40, bool); ok[on] = True
        assert p2h.convert(*pan_record(y, ok))[1]["cuts"] == cuts, on
    ok = np.zeros(40, bool); ok[[10, 11]] = True
    assert p2h.convert(*pan_record(4.0 + 0.3 * np.arange(40), ok))[1]["cuts"] == []                    # a fast pan between two lone frames is no cut


def test_the_aggregate_says_which_half_the_camera_looks_at():
    agg = p2h.convert(*pan_record(np.r_[np.full(7, 5.0), np.full(12, 21.0)]))[2]
    assert (agg["accepted_frames_looking_at_the_near_half"], agg["accepted_frames_looking_at_the_far_half"]) == (7, 12)


def test_the_split_refuses_other_games_and_the_tracks_of_another_clip(tmp_path, monkeypatch):
    rec, H = pan_record(np.full(40, 5.0)); reg = tmp_path / "register_rows.json"; reg.write_text(json.dumps(p2h.convert(rec, H)[1])); out = tmp_path / "o.json"

    def split(path, match, rows=reg):
        with pytest.raises(SystemExit, match=match):
            p2h.main(["--split-tracks", str(path), "--H-rows", str(rows), "--tracks-out", str(out)])
        assert not out.exists()
    split(tmp_path / "G26_tracks_rows.json", "not a development training game")                         # does not exist: the name is enough
    split(tmp_path / "G37" / "tracks_rows.json", "not a development training game"); split(reg, "not a development training game", tmp_path / "vclips_reg_G05_X.json")
    t = tmp_path / "t.json"; box = [0, 0, 1, 1]
    for data in ({"tracks": [[40, 1, box, 0.9]]}, {"tracks": [[3, 1, box, 0.9]], "cams": [[f, None] for f in range(39)]}):
        t.write_text(json.dumps(data)); split(t, "belong to another clip")
    repo = tmp_path / "Repo"; (repo / "tools" / "vision").mkdir(parents=True); monkeypatch.setattr(p2h, "__file__", str(repo / "tools" / "vision" / "ptz_to_h.py"))
    (tmp_path / "other_name").symlink_to(repo)
    for name in ("Repo", "other_name", *(["rEPO"] if (tmp_path / "rEPO").exists() else [])):           # the last on a disk that ignores case
        with pytest.raises(SystemExit, match="inside the repository"):
            p2h.outside_repo(str(tmp_path / name / "new" / "x.json"), "--out")
    p2h.outside_repo(str(tmp_path / "Repo2" / "x.json"), "--out")


def test_the_new_h_agrees_with_a_pinhole_written_from_first_principles():
    """The other checks draw through H and read through H, which no mirrored or turned H could fail. This one does not."""
    for y in (2.0, 12.0, 23.0):
        cam = p2h.aimed(C, 1.0, y, 2300.0); Hs = p2h.convert(*p2h.example([cam] * 3, C=C))[0]
        for p in ((-6.0, y - 3), (5.0, y + 4), (1.0, y)):
            assert np.allclose(court.apply_h(np.linalg.inv(Hs[1]), pinhole(cam, p)[None])[0], p, atol=1e-6)
        assert pinhole(cam, (0, y))[0] > pinhole(cam, (0, y + 2))[0] and pinhole(cam, (3, y))[1] > pinhole(cam, (0, y))[1]   # near end to the right, the camera's side lower


def test_tracks_are_split_at_cuts_and_nothing_else_changes():
    rows = [[f, t, [f, t, f + 1, t + 1], 0.5] for f in range(10) for t in (4, 2)] + [[8, 5, [0, 0, 1, 1], 0.5]]
    data = {"tracks": rows, "balls": [[1, [0, 0, 1, 1], 0.4]], "cams": [[0, None]]}
    new, n = p2h.split_tracks(data, [3, 7])
    ids = {(r[0], old[1]): r[1] for r, old in zip(new["tracks"], rows)}
    assert [ids[f, 2] for f in range(10)] == [2] * 3 + [6] * 4 + [8] * 3 and [ids[f, 4] for f in range(10)] == [4] * 3 + [7] * 4 + [9] * 3 and ids[8, 5] == 5
    assert [r[:1] + r[2:] for r in new["tracks"]] == [r[:1] + r[2:] for r in rows] and new["balls"] == data["balls"] and new["cams"] == data["cams"]
    assert n == {"cuts": 2, "track_ids_before": 3, "track_ids_after": 7, "tracks_that_crossed_a_cut": 2}
    ok = p2h.on_accepted(new, [[f, "none" if f in (0, 8) else "flow"] for f in range(10)])
    assert ok["tracks"] == [r for r in new["tracks"] if r[0] not in (0, 8)] and ok["balls"] == data["balls"]
    assert p2h.split_tracks(data, [])[0]["tracks"] == rows and p2h.split_tracks({"tracks": []}, [3])[1]["track_ids_after"] == 0


def test_refusals(tmp_path):
    rec, H = pan_record(np.full(6, 5.0)); good = write_record(tmp_path, rec, H); out = tmp_path / "out"

    def stops(match, *args):
        with pytest.raises(SystemExit, match=match):
            p2h.main([str(a) for a in args])
        assert not out.exists()

    for g in ("G05", "G25", "G26", "G27", "G28", "G29", "G37"):                                         # the files do not exist: the name alone is refused, before anything is opened
        stops("not a development training game", "--rows", tmp_path / f"ptzloo_{g}_X_rows.json", "--H", tmp_path / f"ptzloo_{g}_X_H.npy", "--out", out)
    stops("must be ptzloo_", "--rows", tmp_path / "rows.json", "--H", good[3], "--out", out)
    stops("must be ptzloo_", *good[:2], "--H", tmp_path / "ptzloo_G32_Other_H.npy", "--out", out)
    stops("but the files are of G32", *good, "--out", out, "--game", "G35")
    stops("inside the repository", *good, "--out", ROOT / "results")
    hidden = write_record(tmp_path, {**rec, "still": "Renamed"}, H); Path(hidden[1]).write_text(json.dumps({**rec, "still": "Renamed", "game": "G26"}))
    stops("another game or clip", *hidden, "--out", out)                                               # a holdout record under a training name
    with pytest.raises(SystemExit, match="not a development training game"):
        p2h.convert({**rec, "game": "G37"}, H)
    with pytest.raises(SystemExit, match="different runs"):
        p2h.convert(rec, H + 1e-3)
    for bad in ({**rec, "frame_step": 2}, {**rec, "rows": rec["rows"][1:]}):
        with pytest.raises(SystemExit, match="every frame of the clip in order"):
            p2h.convert(bad, H[:len(bad["rows"])])
    p2h.main([*good, "--out", str(out)])
    tr = tmp_path / "t.json"; tr.write_text('{"tracks": []}')
    with pytest.raises(SystemExit, match="inside the repository"):
        p2h.main(["--split-tracks", str(tr), "--H-rows", str(out / "register_rows.json"), "--tracks-out", str(ROOT / "t.json")])
    old = tmp_path / "old_rows.json"; old.write_text('{"rows": []}')
    with pytest.raises(SystemExit, match="no list of cuts"):
        p2h.main(["--split-tracks", str(tr), "--H-rows", str(old), "--tracks-out", str(tmp_path / "s.json")])


# ------------------------------------------------------------------ (2) the axis convention, on a drawn clip read from its pictures
def people(i):
    """{name: court metres} at frame i of the drawn clip: 100 frames at the near end, a cut, 100 frames at the far end."""
    t = i / 30.0; u = (i - 100) / 30.0
    return ({"runs_up_court_3": (2.0, 0.5 + 3.0 * t), "stands_near": (-2.0, 12.0), "crosses_2": (5.0 - 2.0 * t, -1.0)} if i < 100 else
            {"runs_down_court_3.5": (2.0, 25.0 - 3.5 * u), "stands_far": (-3.0, 26.5)})


class ColourDetector:
    """Stands in for the network: a person is a patch of pure blue. It reads the decoded picture, not the drawing list."""

    def __init__(self, *a, **k):
        pass

    def __call__(self, ims):
        out = []
        for im in ims:
            m = ((im[:, :, 0].astype(int) - im[:, :, 1] > 90) & (im[:, :, 0].astype(int) - im[:, :, 2] > 90)).astype(np.uint8)
            _, _, st, _ = cv2.connectedComponentsWithStats(m)
            out.append([types.SimpleNamespace(x1=float(x), y1=float(y), x2=float(x + w), y2=float(y + h), score=0.9, label="person") for x, y, w, h, n in st[1:] if n > 1500])
        return out


def test_a_drawn_clip_gives_the_right_metres_the_right_end_and_the_right_speeds(tmp_path, monkeypatch):
    """Pictures -> m0_track.py (its own cut test, camera motion, tracker with the court-metre gate; only the network is a
    stand-in) -> split -> poses -> params_run.py, with the new camera's H all the way."""
    cams = [p2h.aimed(C, 0.0, 4.5 + 0.015 * i, 2000.0) for i in range(100)] + [p2h.aimed(C, 0.0, 20.5 - 0.015 * i, 2000.0) for i in range(100)]
    ok = np.ones(200, bool); ok[60:63] = False
    rec, H = p2h.example(cams, accepted=ok, C=C); src = write_record(tmp_path, rec, H)
    assert court.apply_h(H[50], np.array([[0.0, 0.0]]))[0, 0] > court.apply_h(H[50], np.array([[0.0, 12.0]]))[0, 0]   # the near rim is to the right for a camera at x > 0
    world = seq.synthetic_world(1); clip = tmp_path / "clip.mp4"; vw = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), 30, (1280, 720))
    for i in range(200):
        im = cv2.cvtColor((100 + 0.3 * (seq.render(world, cams[i], None, noise=0, C=C).astype(float) - 100)).astype(np.uint8), cv2.COLOR_GRAY2BGR)   # low contrast: one floor colour
        for p in people(i).values():
            x1, y1, x2, y2 = np.round(boxes_of([np.array(p)], None, [cams[i]])[0]).astype(int); im[max(0, y1):y2, max(0, x1):x2] = (250, 20, 20)
        vw.write(im)
    vw.release()
    reg = tmp_path / "reg"; p2h.main([*src, "--out", str(reg)]); R = ["--H", str(reg / "H_per_frame.npy"), "--H-rows", str(reg / "register_rows.json")]
    assert json.loads((reg / "register_rows.json").read_text())["cuts"] == [100]
    import m0_track
    monkeypatch.setattr(m0_track, "HFDetector", ColourDetector)
    monkeypatch.setattr(sys, "argv", ["m0_track.py", str(clip), "--out", str(tmp_path / "run"), "--device", "cpu", "--no-overlay", "--revive", "--floor-thr", "26", "--foot-thr", "0.25",
                                      "--fps", "30", "--save-dets", str(tmp_path / "dets.npz"), *R])
    m0_track.main()
    split = tmp_path / "accepted.json"
    p2h.main(["--split-tracks", str(tmp_path / "run" / "tracks_rows.json"), *R[2:], "--tracks-out", str(tmp_path / "all.json"), "--tracks-accepted", str(split)])
    rows = json.loads(split.read_text())["tracks"]; by = {}
    for f, t, b, _ in rows:
        by.setdefault(t, {})[f] = b
    assert len(by) == 5 and all(max(h) < 100 or min(h) >= 100 for h in by.values())                    # five people, and no id lives on both sides of the cut
    kp = {t: {f: np.tile(np.array([(b[0] + b[2]) / 2, b[3]], np.float32), (17, 1)) for f, b in h.items()} for t, h in by.items()}   # both ankles on the ground point
    bakeoff_pose.save_keypoints(str(tmp_path / "kp.pkl"), kp, {t: {f: np.ones(17, np.float32) for f in h} for t, h in by.items()}, by, {})
    r = subprocess.run([sys.executable, str(TOOLS / "params_run.py"), "--tracks", str(split), *R, "--kp", str(tmp_path / "kp.npz"), "--cam", str(tmp_path / "dets.npz"),
                        "--out", str(tmp_path / "p"), "--agg", str(tmp_path / "agg.json"), "--clip", "drawn"], capture_output=True, text=True, env={"PYTHONPATH": str(ROOT / "src")})
    assert r.returncode == 0, r.stderr
    per = json.loads((tmp_path / "p" / "params_per_track.json").read_text()); assert len(per) == 5
    seen = set(); err = []
    for t, h in by.items():
        v = per[str(t)]["params"]; f0 = min(h)
        name = min(people(f0), key=lambda n: np.hypot(*(court.apply_h(np.linalg.inv(H[f0]), np.array([kp[t][f0][0]]))[0] - people(f0)[n]))); seen.add(name)
        S = params.court_signals(np.array(sorted(h)), np.array([h[f] for f in sorted(h)]), np.load(R[1]), set(h))   # only to know which frames carry a position
        used = np.array(sorted(h))[np.isfinite(S["x_m"])]; assert len(used) >= 60
        xy = np.array([people(f)[name] for f in used]); speed = float(name.rsplit("_", 1)[1]) if name[-1].isdigit() else 0.0
        err.append((abs(v["x_m__median"] - np.median(xy[:, 0])), abs(v["y_m__median"] - np.median(xy[:, 1])), abs(v["speed_mps__median"] - speed)))
        assert err[-1][0] < 0.1 and err[-1][1] < 0.1 and err[-1][2] < 0.1, (name, err[-1])
        far = f0 >= 100
        assert (v["y_m__median"] > FAR_RIM / 2) == far                                                  # the right end ...
        near_d, far_d = np.median(np.hypot(*xy.T)), np.median(np.hypot(xy[:, 0], xy[:, 1] - FAR_RIM))
        assert abs(v["dist_near_rim_m__median"] - near_d) < 0.15 and abs(v["dist_far_rim_m__median"] - far_d) < 0.15   # ... and the right rim
        assert abs(v["speed_mps__max"] - speed) < 0.3 and abs(v["speed_mps__min"] - speed) < 0.3                                                        # nothing faked at the cut or the gap
    assert seen == {*people(0), *people(150)}
    agg = json.loads((tmp_path / "agg.json").read_text()); g = agg["guards"]["registration_breaks"]
    assert agg["registered_frames"] == {"registered": 197, "frames": 200} and g["new_registrations"] == 3
    assert g["registration_step"]["between_all_other_registered_frames"]["median_m"] < 0.03             # H and the motion of the picture agree
    assert agg["impossible_values"]["speed_over_10_mps"]["catalogue"]["frames"] == 0
    print("largest error over five people: x %.3f m, y %.3f m, speed %.3f m/s" % tuple(np.max(err, 0)))


def test_a_track_carried_over_a_cut_is_two_tracks_after_the_split_and_fakes_no_speed():
    """The tracker's own cut test can fail. Then one id goes on over a cut: the person standing at the near end before it and the
    one at the far end after it, at the same place in the picture."""
    y = np.r_[np.full(80, 5.0), np.full(80, 21.0)]; rec, H = pan_record(y); Hs, out, _ = p2h.convert(rec, H)
    box = boxes_of(np.tile([0.0, 5.0], (160, 1)), np.repeat(H[:1], 160, 0)); fr = np.arange(160)
    reg = params.Registered((r[0] for r in out["rows"] if r[1] in ("flow", "search")), {r[0] for r in out["rows"] if r[1] == "search"})
    plain = params.court_signals(fr, box, Hs, set(range(160)))["speed_mps"]; kept = params.court_signals(fr, box, Hs, reg)
    assert np.nanmax(plain) > 20 and np.nanmax(kept["speed_mps"]) < 0.01                               # without the break the cut is a sprint; with it nobody moves
    assert 5.0 < np.nanmean(kept["y_m"]) < 21.0 and np.nanstd(kept["y_m"]) > 7                         # but one id still averages two people
    rows = p2h.split_tracks({"tracks": [[int(f), 1, b.tolist(), 0.9] for f, b in zip(fr, box)]}, out["cuts"])[0]["tracks"]
    for tid, end in ((1, 5.0), (2, 21.0)):
        mine = [r for r in rows if r[1] == tid]; S = params.court_signals(np.array([r[0] for r in mine]), np.array([r[2] for r in mine]), Hs, reg)
        assert len(mine) == 80 and np.nanmax(np.abs(S["y_m"] - end)) < 0.05 and np.nanmax(S["speed_mps"]) < 0.01


def test_a_runner_beside_a_gap_keeps_his_speed_with_the_whole_and_the_accepted_only_tracks():
    ok = np.ones(120, bool); ok[50:55] = False; ok[90:] = False; fr = np.arange(120)
    rec, H = pan_record(np.full(120, 6.0), ok); Hs, out, _ = p2h.convert(rec, H); box = boxes_of(np.c_[np.ones(120), 1.0 + 5.0 * fr / 30], H)
    reg = params.Registered((r[0] for r in out["rows"] if r[1] != "none"), {r[0] for r in out["rows"] if r[1] == "search"})
    data = {"tracks": [[int(f), 1, b.tolist(), 0.9] for f, b in zip(fr, box)]}
    err = lambda d: np.abs(params.court_signals(np.array([r[0] for r in d]), np.array([r[2] for r in d]), Hs, reg)["speed_mps"] - 5.0)
    whole, kept = err(data["tracks"]), err(p2h.on_accepted(data, out["rows"])["tracks"])
    assert np.nanmax(whole) < 0.01 and np.nanmax(kept) < 0.01 and np.isfinite(kept).sum() == (50 - 24) + (35 - 24)   # whole read up to 1.75 m/s wrong before params._smooth fitted a line beside gaps


# ------------------------------------------------------------------ (3) params_run.py --md keeps the context sections
def test_params_run_md_keeps_the_context_sections_and_writes_the_total_line_anew(tmp_path):
    rec, H = pan_record(np.full(90, 5.0)); np.save(tmp_path / "H.npy", H); (tmp_path / "r.json").write_text(json.dumps({"rows": [[f, "flow"] for f in range(90)]}))
    box = boxes_of(np.tile([1.0, 5.0], (90, 1)), H); (tmp_path / "t.json").write_text(json.dumps({"tracks": [[f, 1, b.tolist(), 0.9] for f, b in enumerate(box)]}))

    def run(page):
        r = subprocess.run([sys.executable, str(TOOLS / "params_run.py"), "--tracks", str(tmp_path / "t.json"), "--H", str(tmp_path / "H.npy"), "--H-rows", str(tmp_path / "r.json"),
                            "--out", str(tmp_path / "o"), "--md", str(page)], capture_output=True, text=True, env={"PYTHONPATH": str(ROOT / "src")})
        assert r.returncode == 0, r.stderr
        return page.read_text()
    alone = run(tmp_path / "new.md"); assert context.BEGIN not in alone and "Parameters defined in total" not in alone   # no sections there: none invented
    published = (ROOT / "results" / "vision" / "params_catalogue.md").read_text(); total = published.split("\n")[2]
    page = tmp_path / "page.md"; page.write_text(published.replace(total, "**Parameters defined in total: 7** stale"))
    text = run(page); lines = text.split("\n")
    assert text[text.index(context.BEGIN):] == published[published.index(context.BEGIN):]              # byte for byte
    assert lines[2] == total and text.count("**Parameters defined in total: ") == 1 and "stale" not in text
    assert text[:text.index(context.BEGIN)] == alone.replace("\n\n", "\n\n" + total + "\n\n", 1) + "\n"   # the layout params_by_possession.py makes
    assert run(page) == text
    r = subprocess.run([sys.executable, str(TOOLS / "params_by_possession.py"), "--md", str(page), "--agg-in", str(ROOT / "results/vision/params_context_G30.json")],
                       capture_output=True, text=True, env={"PYTHONPATH": str(ROOT / "src")})
    assert r.returncode == 0 and page.read_text() == text                                              # and that tool finds nothing to change


# ------------------------------------------------------------------ (4) the notebook, without Colab
def notebook_cells():
    nb = json.loads(NOTEBOOK.read_text())
    return nb, ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


def settings():
    ns = {}; exec(notebook_cells()[1][0], ns)
    return ns


def test_notebook_structure_and_built_in_rules():
    nb, cells = notebook_cells(); text = NOTEBOOK.read_text()
    assert nb["nbformat"] == 4 and [c["cell_type"] for c in nb["cells"]] == ["markdown"] + ["code"] * 11 and nb["metadata"]["accelerator"] == "GPU"
    assert all(c["cell_type"] != "code" or (c["outputs"] == [] and c["execution_count"] is None) for c in nb["cells"]) and len({c["id"] for c in nb["cells"]}) == 12
    for n, src in enumerate(cells, 1):
        ast.parse(src); assert src.startswith(f"# {n}. ")
    for banned in ("@", "/Users/", "getpass", "userdata", "api_key", "password", "imwrite", "VideoWriter", "G05", "G25", "G26", "G27", "G28", "G29", "G37", "gold"):
        assert banned not in text.replace("No holdout or gold game", ""), banned
    ns, other = settings(), {}
    exec("".join(json.loads((TOOLS / "colab" / "vision_ptz_colab.ipynb").read_text())["cells"][1]["source"]), other)
    assert ns["CLIPS"] == other["CLIPS"] and ns["KEYFRAMES_SHA256"] == other["KEYFRAMES_SHA256"] and ns["PTZ_OUT_DIR"] == other["OUT_DIR"] and ns["PTZ_PREFIX"] == other["PRIVATE_PREFIX"]
    assert set(ns["TRAINING_GAMES"]) == seq.TRAINING_GAMES and re.fullmatch(r"|[0-9a-f]{40}", ns["REPO_REF"])
    assert ns["PRIV_DIR"].endswith("/work/vision_colab_private") and ns["OUT_DIR"].endswith("/work/vision_colab_out_clips")
    assert not any(ns["PRIVATE_PREFIX"].startswith(p) or p.startswith(ns["PRIVATE_PREFIX"]) for p in ("ptzloo_", "dets_", "tracks_", "trackdetail_", "kp_", "jersey", "res_"))   # no other notebook sweeps these
    for msg in re.findall(r'raise RuntimeError\(\s*"([^"]*)', text.replace('\\"', '"')):
        assert msg.startswith(("STOP: ", "CHECK: ")), msg
    tool_src = "".join((TOOLS / t).read_text() for t in ("ptz_to_h.py", "m0_track.py", "bakeoff_pose.py", "params_run.py"))
    flags = set(re.findall(r'"(--[A-Za-z-]+)"', "\n".join(cells[6:9]))) - {"--help"}
    assert {"--H", "--H-rows", "--revive", "--split-tracks", "--save-kp", "--cam"} <= flags
    for flag in flags:
        assert f'"{flag}"' in tool_src or f'"{flag[2:]}"' in tool_src or flag == "--selfcheck", flag
    assert "--game" not in cells[8].split("def parameters")[1] and "--error" not in cells[8]           # no error cards in this run


class FakeColab:
    """Drive, git, the GPU, the package install, the tracker and the pose model are stubbed; ptz_to_h.py and params_run.py run for real
    from a copy of the repository's files, on drawn people seen by drawn cameras."""
    N = 130

    def __init__(self, tmp_path, monkeypatch):
        self.root = tmp_path / "content"; self.cells = notebook_cells()[1]; self.clips = settings()["CLIPS"]; self.calls = []; self.real_run = subprocess.run
        self.gpu = "Tesla T4, 15360 MiB"; self.fail = None; self.short_read = False; self.flushed = 0
        work = self.root / "drive" / "MyDrive" / "MSU-Alpha-3" / "work"; self.clip_dir = work / "vision_ptz_clips"
        self.priv, self.reg, self.out = work / "vision_colab_private", work / "vision_colab_out3", work / "vision_colab_out_clips"
        for d in (self.priv, self.reg):
            d.mkdir(parents=True)
        (self.priv / "tracks_G30_other_notebook.json").write_text("other notebook's cache")
        kf = {}
        for g, files in self.clips.items():
            (self.clip_dir / g).mkdir(parents=True); kf[g] = {}
            for n, (f, size) in enumerate(sorted(files.items())):
                with open(self.clip_dir / g / f, "wb") as fh:                                          # a sparse stand-in of the whitelisted size; never decoded
                    fh.truncate(size)
                kf[g][f"Still_{n}"] = {"clip": f, "time_s": 2.0, "points": {}}
        (self.clip_dir / "ptz_keyframes.json").write_text(json.dumps(kf)); self.sha = hashlib.sha256((self.clip_dir / "ptz_keyframes.json").read_bytes()).hexdigest()
        self.H = {}
        for g, n, ok in (("G32", 0, "all"), ("G32", 3, "all"), ("G35", 2, "all"), ("G35", 5, "none")):   # four of the sixteen have a finished registration
            y = np.r_[np.full(65, 5.0), np.full(65, 20.0)] if n == 3 else np.full(self.N, 5.0 + n)      # G32 Still_3 has a cut at 65
            rec, H = pan_record(y, np.full(self.N, ok == "all"), game=g); rec.update(still=f"Still_{n}", clip=kf[g][f"Still_{n}"]["clip"])
            write_record(self.priv, rec, H); tag = f"{g}_Still_{n}"; self.H[rec["clip"]] = H
            sizes = {f"ptzloo_{tag}{e}": (self.priv / f"ptzloo_{tag}{e}").stat().st_size for e in ("_rows.json", "_H.npy")}
            (self.reg / f"done_ptzloo_{tag}.json").write_text(json.dumps({"repo_commit": "c" * 40, "private_files": sizes,
                                                                          "settings": {"game": g, "clip": {"file": rec["clip"]}, "frame_step": 1, "accept_pairs": "all"}}))
            (self.reg / f"clip_{tag}.json").write_text(json.dumps({"frames": self.N, "accepted": self.N * (ok == "all")}))
        (self.priv / "ptzloo_G35_Still_6_rows.json").write_text("half")                                # files without a completion record: not finished, left out
        self.ptz_before = {p.name: p.read_bytes() for p in self.priv.glob("ptzloo_*")}
        drive = types.SimpleNamespace(mount=lambda path: None, flush_and_unmount=lambda: setattr(self, "flushed", self.flushed + 1))
        google = types.ModuleType("google"); colab = types.ModuleType("google.colab"); colab.drive = drive; google.colab = colab
        monkeypatch.setitem(sys.modules, "google", google); monkeypatch.setitem(sys.modules, "google.colab", colab); monkeypatch.setattr(subprocess, "run", self.run)

    def clone(self, dst):
        for rel in ("src/msu_alpha/__init__.py", "config/vocab/rules_edition.yaml", "results/vision/m0_redo_frozen_settings.json", "results/vision/colab_run1.json",
                    *("tools/vision/" + t for t in ("ptz_to_h.py", "m0_track.py", "bakeoff_pose.py", "params_run.py", "requirements.txt"))):
            Path(dst, rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT / rel, Path(dst, rel))
        shutil.copytree(ROOT / "src/msu_alpha/vision", Path(dst, "src/msu_alpha/vision"), ignore=shutil.ignore_patterns("__pycache__"))

    def run(self, cmd, **kw):
        cmd = [str(c) for c in cmd]; self.calls.append(cmd); done = lambda rc=0, out="", err="": types.SimpleNamespace(returncode=rc, stdout=out, stderr=err)
        arg = lambda k: cmd[cmd.index(k) + 1]; tool = Path(cmd[1]).name if len(cmd) > 1 else ""
        if cmd[0] == "nvidia-smi":
            return done(out=self.gpu)
        if cmd[0] == "git":
            if "clone" in cmd:
                self.clone(cmd[-1])
            return done(out=self.ref + "f" * (40 - len(self.ref)) + "\n" if "rev-parse" in cmd else "")
        if "pip" in cmd:
            return done()
        if cmd[1] == "-c" and "torch" in cmd[2]:
            return done(out=json.dumps({"torch": "stub", "cuda": True}))
        if tool == "m0_track.py" and "--help" in cmd:
            return done(out=(TOOLS / tool).read_text())                                                # the real --help imports torch; the flags are in its source
        if tool == "m0_track.py":
            return self.track(Path(cmd[2]), Path(arg("--out")), arg, cmd) if self.fail != Path(cmd[2]).name else done(1, err="stub: the tracker failed")
        if tool == "bakeoff_pose.py" and "--selfcheck" not in cmd:
            return self.pose(cmd, arg)
        return self.real_run(cmd, **kw)

    def track(self, clip, out, arg, cmd):
        """What m0_track.py writes, for four drawn people (two standing, one at 2 m/s, one at 4 m/s) whose ids go on over a cut."""
        assert self.root / "vision_tmp_clips" in out.parents and clip.parent.parent == self.clip_dir and "--revive" in cmd and "--no-overlay" in cmd and arg("--fps") == "30"
        ok = [r[0] for r in json.load(open(arg("--H-rows")))["rows"] if r[1] in ("flow", "search")]; Hs = np.load(arg("--H"))
        assert np.array_equal(np.flatnonzero(np.isfinite(Hs).all((1, 2))), ok)
        H = self.H[clip.name]; i = np.arange(self.N); s = i / 30.0; base = 4.0 + 15.0 * (H[:, 0, 0] != H[0, 0, 0])
        xy = {1: np.c_[0 * s, base], 2: np.c_[0 * s - 4, base + 2], 3: np.c_[2.0 * s - 5, base - 2], 5: np.c_[0 * s + 3, base - 4 + 4.0 * np.where(base > 10, s - 65 / 30, s)]}
        rows = sorted([int(f), t, [round(float(v), 1) for v in b], 0.9] for t, p in xy.items() for f, b in zip(i, boxes_of(p, H)))
        (out / "tracks_rows.json").write_text(json.dumps({"tracks": rows, "balls": [], "cams": []})); (out / "m0_track_detail.json").write_text("{}")
        cams = [[int(f), None if f == 0 or not np.allclose(H[f], H[f - 1]) else [1, 0, 0, 0, 1, 0]] for f in i]
        track.save_dets(arg("--save-dets"), [(r[0], r[2], r[3], "person", True, np.zeros(4)) for r in rows], cams)
        (out / "m0_track.json").write_text(json.dumps({"frames": self.N - self.short_read, "tracked_persons_per_frame": {"mean": 4.0}, "revivals": 0, "cut_or_unusable_frames": 0}))
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    def pose(self, cmd, arg):
        by = {}
        for f, t, b, _ in json.load(open(cmd[3]))["tracks"]:
            by.setdefault(t, {})[f] = b
        kp = {t: {f: np.stack([np.full(17, (b[0] + b[2]) / 2) + np.arange(17) % 5, np.linspace(b[1], b[3], 17)], 1) for f, b in h.items()} for t, h in by.items()}
        bakeoff_pose.save_keypoints(arg("--save-kp"), kp, {t: {f: np.full(17, 0.9) for f in h} for t, h in by.items()}, by, {})
        Path(arg("--out")).write_text(json.dumps({"frames_read": self.N, "person_poses": sum(map(len, by.values()))}))
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    def execute(self, ref="0123abcd", edit=None, cells=11):
        self.ref = ref; ns = {"__name__": "__main__"}; self.calls.clear()
        for n, src in enumerate(self.cells[:cells]):
            exec(compile(src.replace('"/content', '"' + str(self.root)) if n == 0 else src, f"cell {n + 1}", "exec"), ns)
            if n == 0:
                ns.update(KEYFRAMES_SHA256=self.sha, REPO_REF=ref)
                if edit:
                    edit(ns)
        return ns

    def tools(self, name):
        return [c for c in self.calls if len(c) > 1 and Path(c[1]).name == name and "--help" not in c and "--selfcheck" not in c]


def test_notebook_dry_run_resume_and_clean_up(tmp_path, monkeypatch):
    fake = FakeColab(tmp_path, monkeypatch); ns = fake.execute()
    tags = ["G32_Still_0", "G32_Still_3", "G35_Still_2", "G35_Still_5"]; steps = [s + "_" + t for t in tags for s in ("reg", "track", "pose", "params")]
    out, priv = sorted(p.name for p in fake.out.iterdir()), sorted(p.name for p in fake.priv.iterdir())
    assert out == sorted([s + ".json" for s in steps] + ["done_" + s + ".json" for s in steps] + ["pooled_params.json", "summary.json"])
    mine = [n for n in priv if n.startswith("vclips_")]
    assert mine == sorted(n for n in (f"vclips_{k}_{t}{e}" for t in tags for k, e in (("H", ".npy"), ("reg", ".json"), ("tracks", ".json"), ("tracksok", ".json"), ("trackdetail", ".json"), ("dets", ".npz"), ("kp", ".npz"), ("params", ".json"))) if n not in ("vclips_kp_G35_Still_5.npz", "vclips_params_G35_Still_5.json"))   # nothing to pose or measure without an accepted frame
    assert {p.name: p.read_bytes() for p in fake.priv.glob("ptzloo_*")} == fake.ptz_before and (fake.priv / "tracks_G30_other_notebook.json").exists()   # read, never written
    assert ns["RAN"] == steps and len(ns["NO_REG"]) == 12 and "G35_Still_6" in ns["NO_REG"] and not (fake.root / "vision_tmp_clips").exists() and fake.flushed == 1
    for name in out:
        d = json.loads((fake.out / name).read_text()); assert "rows" not in d and "parameters" not in d and "dropped_as_not_aggregate" not in d, name
    summary, pooled = (json.loads((fake.out / f).read_text()) for f in ("summary.json", "pooled_params.json"))
    cut = summary["per_clip"]["G32_Still_3"]; assert cut["cuts"] == 1 and cut["tracks_that_crossed_a_cut"] == 4 and cut["track_ids"] == 8 and cut["of_them_with_a_court_position"] == 8
    none = summary["per_clip"]["G35_Still_5"]; assert none["accepted_share"] == 0.0 and none["tracks_with_parameters"] == 0 and none["person_poses"] is None and none["of_them_with_a_court_position"] == 0
    assert all((summary["per_clip"][t]["speed_over_10_mps"] or {}).get("frames") == 0 for t in tags[:3])   # the ids that crossed the cut fake no sprint
    # known answers of the pool: 4 + 8 + 4 tracks; a quarter stand each, one walks at 2 m/s, one runs at 4 m/s
    assert pooled["tracks_pooled"] == 16 and pooled["tracks_pooled_per_game"] == {"G32": 12, "G35": 4} and pooled["tracks_left_out_without_a_court_position"] == 0
    sp = pooled["signals"]["court"]["speed_mps"]["median"]
    assert sp["n"] == 16 and abs(sp["p10"]) < 0.05 and abs(sp["median"] - 1.0) < 0.1 and abs(sp["p90"] - 4.0) < 0.1
    assert pooled["signals_per_game"]["G35"]["court"]["speed_mps"]["median"] == {"n": 4}                # under ten tracks: the count only
    assert sum(len(x) for g in pooled["signals"].values() for x in g.values()) == len(params.catalogue())   # every parameter is there, none dropped as a table
    est = summary["wall_time_estimate"]; assert est["frames"] == 520 and est["accepted_frames"] == 390 and summary["errors"] == [] and summary["games"] == ["G32", "G35"]
    # again: everything is provably done; another commit: nothing is
    ns = fake.execute(); assert ns["RAN"] == [] and len(ns["SKIPPED"]) == 16 and fake.tools("m0_track.py") == [] == fake.tools("params_run.py")
    # a changed upstream file sends that clip's later steps to run again, and only those
    p = fake.priv / "vclips_tracksok_G32_Still_0.json"; p.write_text(p.read_text() + " ")
    ns = fake.execute(); assert ns["RAN"] == ["track_G32_Still_0"]                                      # the size gives it away; made again it is the same file, so poses and parameters stand
    # a tool that fails leaves nothing of its step, and a killed session's orphans are swept
    fake.fail = sorted(fake.clips["G35"])[2]; (fake.priv / "vclips_kp_G35_Still_9.npz").write_bytes(b"x"); (fake.priv / "vclips_x.json.part").write_bytes(b"x")
    with pytest.raises(RuntimeError, match="STOP: tools/vision/m0_track.py failed for track_G35_Still_2"):
        fake.execute(ref="89abcdef")
    assert not (fake.priv / "vclips_kp_G35_Still_9.npz").exists() and not (fake.priv / "vclips_x.json.part").exists() and (fake.out / "error_track_G35_Still_2.json").exists()
    assert not (fake.priv / "vclips_tracksok_G35_Still_2.json").exists() and not (fake.out / "done_track_G35_Still_2.json").exists() and (fake.priv / "tracks_G30_other_notebook.json").exists()
    fake.fail = None; fake.short_read = True
    with pytest.raises(RuntimeError, match="STOP: m0_track.py read 129 frames"):
        fake.execute(ref="89abcdef")
    with pytest.raises(RuntimeError, match="STOP: no completion record at this commit"):
        ns = fake.execute(ref="89abcdef", cells=8); exec(fake.cells[9], ns)


def test_notebook_stops_before_anything_is_read(tmp_path, monkeypatch):
    fake = FakeColab(tmp_path, monkeypatch)

    def stops(match, cloned=False, **kw):
        with pytest.raises(RuntimeError, match=match):
            fake.execute(**kw)
        assert any(c[0] == "git" for c in fake.calls) == cloned and not any(p.name.startswith("vclips_") for p in fake.priv.iterdir()) and fake.tools("m0_track.py") == []
    for ref in ("", "main", "012345"):                                                                 # the placeholder, a branch, too short
        stops("STOP: REPO_REF", ref=ref)
    fake.gpu = "Tesla A100"; stops("not the free T4"); fake.gpu = ""; stops("STOP: no GPU"); fake.gpu = "Tesla T4"
    stops("STOP: the settings cell", edit=lambda ns: ns["CLIPS"].update(G26={"001_x.mp4": 1}))
    stray = fake.clip_dir / "G32" / "extra.mp4"; stray.write_bytes(b"x"); stops("STOP: 1 video file"); stray.unlink()
    stops("STOP: ptz_keyframes.json is missing", edit=lambda ns: ns.update(KEYFRAMES_SHA256="0" * 64))
    stops("disagrees with the frozen settings file on: floor threshold", cloned=True, edit=lambda ns: ns.update(FLOOR_THR="18"))
    for p in fake.reg.glob("done_*"):
        p.unlink()
    stops("STOP: no clip has a finished registration")
