"""Synthetic tests with known answers for the identity scorer, the detection cache and the offline linker
(decision record 03). No footage, no labels: every world here is made of rectangles that walk in straight lines."""
import importlib.util, json, pathlib, sys
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
pytest.importorskip("scipy")

from msu_alpha.vision.track import load_dets, save_dets, torso_feat, torso_lab

TOOLS = pathlib.Path(__file__).resolve().parents[2] / "tools" / "vision"


def tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py"); mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


ids, lt = tool("id_score"), tool("link_tracklets")
PX = 20.0  # pixels per court metre in these worlds; a 1.9 m player is a 38 px box
IMG_TO_COURT = np.diag([1 / PX, 1 / PX, 1.0])


def box(cx, foot_y, w=14.0, h=38.0):
    return [cx - w / 2, foot_y - h, cx + w / 2, foot_y]


def walk(frames, x0, y, vx=2.0):
    """Boxes of a player walking along the image x axis at vx px per frame (2 px = 0.1 m per frame = 3 m/s at 30 fps)."""
    frames = np.asarray(list(frames)); return frames, np.array([box(x0 + vx * f, y) for f in frames]), np.full(len(frames), 0.9)


def cams(n, cuts=(0,)):
    return [(f, None if f in cuts else np.array([[1.0, 0, 0], [0, 1.0, 0]])) for f in range(n)]


def tracklets(rows, n=200, cuts=(0,), teams=None, registered=True, split=False, R=None):
    C, cut_frames = lt.cam_chain(cams(n, cuts)); R = R or lt.Rules()
    Hinv = {f: IMG_TO_COURT for f in range(n)} if registered else None
    tl, why = lt.split_tracklets(rows, C, cut_frames, R, split, teams, Hinv)
    return tl, C, why


def truth_rows(people):
    return [[int(f), g, list(b)] for g, (fr, bx, _) in people.items() for f, b in zip(fr, bx)]


# ---- id_score ----------------------------------------------------------------------------------------------------

def two_players(T=20):
    return {"p": walk(range(T), 100, 200, 0.0), "q": walk(range(T), 300, 200, 0.0)}


def test_a_clean_track_scores_one_everywhere():
    t = truth_rows(two_players()); s = ids.score(t, [[f, {"p": 1, "q": 2}[g], b, 0.9] for f, g, b in t])
    assert s["idf1"] == s["assa"] == s["deta"] == s["purity"] == 1.0
    assert s["ids_per_player_per_shot"] == 1.0 and s["swaps"] == 0 and s["links"] == 0 and s["wrong_link_share"] is None
    assert (s["truth_boxes"], s["predicted_boxes"], s["true_positives"], s["people"]) == (40, 40, 40, 2)


def test_one_swap_halves_idf1_and_purity():
    # ids 1 and 2 trade people at frame 10: each id has 10 boxes on each person
    t = truth_rows(two_players())
    pred = [[f, (1 if g == "p" else 2) if f < 10 else (2 if g == "p" else 1), b, 0.9, f"{g}{f >= 10}"] for f, g, b in t]
    s = ids.score(t, pred)
    assert s["idf1"] == pytest.approx(0.5)  # IDTP 20 of 40 truth and 40 predicted boxes
    assert s["assa"] == pytest.approx(1 / 3, abs=1e-4)  # every TP: 10 / (20 + 20 - 10)
    assert s["deta"] == 1.0 and s["purity"] == pytest.approx(0.5) and s["ids_per_player_per_shot"] == 2.0
    assert s["swaps"] == 2 and s["links"] == 2 and s["wrong_links"] == 2 and s["wrong_link_share"] == 1.0
    # without tracklet ids a link is a resumption after missing frames; this swap has none, so no link is judged
    s = ids.score(t, [r[:4] for r in pred])
    assert s["swaps"] == 2 and s["links"] == 0 and s["wrong_link_share"] is None


def test_one_split_keeps_purity_and_halves_association():
    t = truth_rows({"p": walk(range(20), 100, 200, 0.0)})
    s = ids.score(t, [[f, 1 if f < 10 else 2, b, 0.9] for f, g, b in t])
    assert s["idf1"] == pytest.approx(0.5)  # IDTP 10; 20 truth, 20 predicted
    assert s["assa"] == pytest.approx(0.5)  # every TP: 10 / (20 + 10 - 10)
    assert s["purity"] == 1.0 and s["ids_per_player_per_shot"] == 2.0 and s["swaps"] == 0 and s["predicted_ids"] == 2


def test_a_right_link_over_missing_frames_is_counted_and_not_wrong():
    t = truth_rows({"p": walk(range(20), 100, 200, 0.0)})
    s = ids.score(t, [[f, 1, b, 0.9] for f, g, b in t if not 8 <= f < 12])
    assert s["links"] == 1 and s["wrong_links"] == 0 and s["wrong_link_share"] == 0.0 and s["purity"] == 1.0
    assert s["idf1"] == pytest.approx(2 * 16 / 36, abs=1e-4) and s["deta"] == pytest.approx(16 / 20)


def test_identities_are_judged_inside_shots_unless_asked():
    # the tracker gives a new id after the cut at frame 10; inside shots that is perfect, across shots it is a split
    t = truth_rows({"p": walk(range(20), 100, 200, 0.0)}); pred = [[f, 1 if f < 10 else 2, b, 0.9] for f, g, b in t]
    inside = ids.score(t, pred, cuts=[10]); whole = ids.score(t, pred, cuts=[10], across_shots=True)
    assert inside["idf1"] == 1.0 and inside["assa"] == 1.0 and inside["person_shots"] == 2 and inside["ids_per_player_per_shot"] == 1.0
    assert whole["idf1"] == pytest.approx(0.5) and whole["ids_per_player_per_shot"] == 1.0 and whole["people"] == 1


def test_a_box_that_misses_is_no_match():
    t = truth_rows({"p": walk(range(10), 100, 200, 0.0)})
    s = ids.score(t, [[f, 1, [b[0] + 10, b[1], b[2] + 10, b[3]], 0.9] for f, g, b in t])  # IoU 4/24, under 0.5
    assert s["true_positives"] == 0 and s["idf1"] == 0.0 and s["deta"] == 0.0 and s["person_shots_never_matched"] == 1
    assert ids.score(t, [[f, 1, [b[0] + 10, b[1], b[2] + 10, b[3]], 0.9] for f, g, b in t], iou_thr=0.1)["idf1"] == 1.0


def test_truth_of_a_game_outside_training_is_refused(tmp_path):
    rows = truth_rows({"p": walk(range(3), 100, 200, 0.0)})
    ok = tmp_path / "truth_G30.json"; ok.write_text(json.dumps({"game": "G30", "tracks": rows, "cuts": [2]}))
    assert ids.load_truth(ok)["game"] == "G30" and ids.cuts_of(ids.load_truth(ok)) == [2]
    for name, game in (("truth_G30.json", "G27"), ("truth_G27.json", "G30"), ("truth_x.json", None), ("truth_y.json", "G37")):
        bad = tmp_path / "sub" / name; bad.parent.mkdir(exist_ok=True); bad.write_text(json.dumps({"game": game, "tracks": rows} if game else {"tracks": rows}))
        with pytest.raises(PermissionError):
            ids.load_truth(bad)
    assert ids.cuts_of({"cams": [[0, None], [1, [1, 0, 0, 0, 1, 0]], [2, None]]}) == [0, 2]


def test_id_score_command_line_writes_aggregates_only(tmp_path, monkeypatch, capsys):
    t = truth_rows(two_players()); truth = tmp_path / "truth_G31.json"; pred = tmp_path / "pred.json"; agg = tmp_path / "agg.json"
    truth.write_text(json.dumps({"game": "G31", "tracks": t})); pred.write_text(json.dumps({"tracks": [[f, g, b, 0.9] for f, g, b in t], "cams": [[0, None]]}))
    monkeypatch.setattr(sys, "argv", ["id_score.py", "--truth", str(truth), "--pred", str(pred), "--agg", str(agg)]); ids.main()
    out = json.loads(agg.read_text())
    assert out["game"] == "G31" and out["idf1"] == 1.0 and all(not isinstance(v, (list, dict)) for v in out.values())


def test_an_uneven_split_has_a_known_idf1_and_assa():
    # one person, 20 frames: id 1 on the first 15, id 2 on the last 5
    t = truth_rows({"p": walk(range(20), 100, 200, 0.0)}); s = ids.score(t, [[f, 1 if f < 15 else 2, b, 0.9] for f, g, b in t])
    assert s["idf1"] == pytest.approx(2 * 15 / 40) and s["assa"] == pytest.approx((15 * 15 / 20 + 5 * 5 / 20) / 20) and s["purity"] == 1.0
    assert s["deta"] == 1.0 and s["ids_per_player_per_shot"] == 2.0 and s["links"] == 0 and s["purity_mean_over_chains"] == 1.0


def test_empty_truth_or_prediction_scores_zero_without_failing():
    t = truth_rows(two_players(5)); none = ids.score([], [])
    assert none["idf1"] == 0.0 and none["assa"] == 0.0 and none["ids_per_player_per_shot"] is None and none["wrong_link_share"] is None and none["purity_mean_over_chains"] is None
    missed = ids.score(t, [])  # a tracker that finds nobody
    assert (missed["truth_boxes"], missed["predicted_boxes"], missed["true_positives"], missed["idf1"], missed["deta"]) == (10, 0, 0, 0.0, 0.0)
    assert missed["person_shots"] == 2 and missed["person_shots_never_matched"] == 2 and missed["ids_per_player_per_shot"] is None
    ghost = ids.score([], [[f, 1, b, 0.9] for f, g, b in t if g == "p"])  # boxes where nobody is
    assert ghost["predicted_ids"] == 1 and ghost["idf1"] == 0.0 and ghost["people"] == 0


def test_a_box_that_is_there_but_matches_nobody_is_no_link():
    # the chain has a box in every frame, but on frames 8-11 it sits beside the player: no missing frame, so no link
    t = truth_rows({"p": walk(range(20), 100, 200, 0.0)})
    s = ids.score(t, [[f, 1, b if not 8 <= f < 12 else [b[0] + 40, b[1], b[2] + 40, b[3]], 0.9] for f, g, b in t])
    assert s["true_positives"] == 16 and s["links"] == 0 and s["wrong_link_share"] is None and s["swaps"] == 0


def test_one_id_twice_in_a_frame_is_refused():
    t = truth_rows(two_players(3))
    with pytest.raises(ValueError, match="more than one box"):
        ids.score(t, [[f, 1, b, 0.9] for f, g, b in t])  # both players carry id 1
    with pytest.raises(ValueError, match="more than one box"):
        ids.score(t + t[:1], [[f, g, b, 0.9] for f, g, b in t])  # a truth row given twice


def test_a_lower_case_game_code_in_the_path_is_refused_and_other_words_are_not(tmp_path):
    rows = truth_rows({"p": walk(range(3), 100, 200, 0.0)}); body = json.dumps({"game": "G30", "tracks": rows})
    for folder in ("g27_labels", "run_g25", "G29"):  # a holdout folder with a truth file that claims to be G30
        (tmp_path / folder).mkdir(); (tmp_path / folder / "truth.json").write_text(body)
        with pytest.raises(PermissionError):
            ids.load_truth(tmp_path / folder / "truth.json")
    (tmp_path / "seg01_img25_g31").mkdir(); (tmp_path / "seg01_img25_g31" / "truth.json").write_text(body)  # "g01" and "g25" inside words are no game codes
    assert ids.load_truth(tmp_path / "seg01_img25_g31" / "truth.json")["game"] == "G30"


# ---- torso colour with lightness and the detection cache -----------------------------------------------------------

def kit_image(bgr):
    im = np.full((240, 320, 3), (60, 140, 190), np.uint8); im[60:200, 100:160] = bgr
    return im


def test_torso_lab_keeps_the_lightness_that_torso_feat_drops():
    b = (100, 60, 160, 200); white, dark = kit_image((245, 245, 245)), kit_image((40, 40, 40))
    assert np.abs(torso_feat(white, b) - torso_feat(dark, b)).sum() < 1e-6  # both neutral: the a/b histogram cannot tell them apart
    lw, ld = torso_lab(white, b), torso_lab(dark, b)
    assert lw[0] - ld[0] > 150 and abs(lw[1] - 128) <= 1 and abs(lw[2] - 128) <= 1 and lw[3] == 0.0
    assert lw[0] == pytest.approx(cv2.cvtColor(np.uint8([[[245, 245, 245]]]), cv2.COLOR_BGR2LAB)[0, 0, 0])
    assert np.isnan(torso_lab(white, (10, 10, 14, 16))).all()  # a region under 12 pixels is not trusted


def test_detection_cache_round_trip(tmp_path):
    rows = [(0, (1.0, 2.0, 3.0, 4.0), 0.9, "person", True, np.array([200.0, 128, 128, 3])), (0, (5.0, 6.0, 7.0, 8.0), 0.4, "sports ball", False, np.full(4, np.nan)),
            (2, (1.5, 2.0, 3.5, 4.0), 0.8, "person", False, np.array([50.0, 120, 130, 9]))]
    path = tmp_path / "dets_cache"; save_dets(path, rows, [(0, None), (1, [1, 0, 2.5, 0, 1, -1]), (2, np.array([[1, 0, 0], [0, 1, 0.0]]))])
    assert path.exists() and not (tmp_path / "dets_cache.npz").exists()  # the name is kept exactly as given
    c = load_dets(path)
    assert c["frame"].tolist() == [0, 0, 2] and c["label"].tolist() == ["person", "sports ball", "person"] and c["floor"].tolist() == [True, False, False]
    assert np.allclose(c["box"][1], [5, 6, 7, 8]) and np.allclose(c["score"], [0.9, 0.4, 0.8]) and np.allclose(c["lab"][2], [50, 120, 130, 9]) and np.isnan(c["lab"][1]).all()
    assert c["cam_frame"].tolist() == [0, 1, 2] and np.isnan(c["cam"][0]).all() and np.allclose(c["cam"][1], [1, 0, 2.5, 0, 1, -1])
    empty = tmp_path / "empty.npz"; save_dets(empty, [], [(0, None)])
    assert load_dets(empty)["box"].shape == (0, 4) and load_dets(empty)["lab"].shape == (0, 4)


def test_m0_track_flags_save_every_raw_detection_and_skip_the_overlay(tmp_path, monkeypatch):
    pytest.importorskip("torch"); pytest.importorskip("transformers")
    m0 = tool("m0_track"); from msu_alpha.vision.detect import Det
    rng = np.random.default_rng(0); floor = np.full((360, 640, 3), (110, 160, 200), np.uint8); floor[:70] = (70, 70, 70)  # stands above the floor
    for x, y in zip(rng.integers(5, 635, 500), rng.integers(75, 355, 500)):
        cv2.circle(floor, (int(x), int(y)), 2, tuple(int(v) for v in rng.integers(0, 255, 3)), -1)  # texture for the camera-motion estimate
    people = [((200, 150, 240, 260), (245, 245, 245)), ((400, 150, 440, 260), (40, 40, 40))]; fan = (300, 10, 330, 60); ball = (500, 200, 512, 212)

    def frames(path, start=0, stop=None, step=1):
        for i in range(4):
            im = floor.copy()
            for (x1, y1, x2, y2), col in people:
                im[y1:y2, x1:x2] = col
            yield i, im

    class FakeDetector:
        def __init__(self, *a, **k): pass

        def __call__(self, ims):
            return [[Det(*b, 0.9, "person") for b, _ in people] + [Det(*fan, 0.6, "person"), Det(*ball, 0.5, "sports ball")] for _ in ims]

    monkeypatch.setattr(m0.video, "probe", lambda p: {"fps": 30.0, "frames": 4, "width": 640, "height": 360})
    monkeypatch.setattr(m0.video, "frames", frames); monkeypatch.setattr(m0, "HFDetector", FakeDetector)
    out = tmp_path / "run"; cache = tmp_path / "dets.npz"
    monkeypatch.setattr(sys, "argv", ["m0_track.py", "seg.mp4", "--out", str(out), "--device", "cpu", "--save-dets", str(cache), "--no-overlay"]); m0.main()
    assert not (out / "overlay.mp4").exists() and (out / "tracks_rows.json").exists()
    assert json.loads((out / "m0_track.json").read_text())["revivals"] == 0  # revival stays opt-in
    c = load_dets(cache)
    assert len(c["frame"]) == 16 and np.bincount(c["frame"]).tolist() == [4, 4, 4, 4]  # every raw detection of every frame, ball and fan included
    first = {k: v[c["frame"] == 0] for k, v in c.items() if k not in ("cam", "cam_frame")}
    assert first["label"].tolist() == ["person", "person", "person", "sports ball"] and first["floor"].tolist()[:3] == [True, True, False]
    assert np.allclose(first["box"][2], fan) and np.allclose(first["score"], [0.9, 0.9, 0.6, 0.5])
    assert first["lab"][0, 0] - first["lab"][1, 0] > 150  # white and dark kit differ in the saved lightness
    assert c["cam_frame"].tolist() == [0, 1, 2, 3] and np.isnan(c["cam"][0]).all() and np.allclose(c["cam"][1:], [1, 0, 0, 0, 1, 0], atol=1e-3)
    tracked = json.loads((out / "tracks_rows.json").read_text())["tracks"]
    assert {r[1] for r in tracked} == {1, 2} and len(tracked) == 6  # the fan fails the floor filter; tracks confirm on their second frame
    monkeypatch.setattr(sys, "argv", ["m0_track.py", "seg.mp4", "--out", str(tmp_path / "plain"), "--device", "cpu", "--no-overlay"]); m0.main()
    assert json.loads((tmp_path / "plain" / "tracks_rows.json").read_text())["tracks"] == tracked  # the cache changes nothing in the tracking
    assert sorted(q.name for q in (tmp_path / "plain").iterdir()) == ["m0_track.json", "m0_track_detail.json", "tracks_rows.json"]  # and no cache unless asked


# ---- pass 1 proxy: cutting tracks into tracklets ---------------------------------------------------------------------

def test_cam_chain_composes_the_camera_motion_and_restarts_at_a_cut():
    pan = np.array([[1.0, 0, -3], [0, 1.0, 0]])
    C, cuts = lt.cam_chain([(0, None), (1, pan), (2, pan), (3, None), (4, pan)])
    assert cuts == [0, 3] and np.allclose(C[2] @ [10, 5, 1], [4, 5, 1]) and np.allclose(C[3], np.eye(3)) and np.allclose(C[4] @ [10, 5, 1], [7, 5, 1])


def test_read_tracks_and_load_reg(tmp_path):
    p = tmp_path / "tracks_rows.json"
    p.write_text(json.dumps({"tracks": [[2, 7, [0, 0, 10, 20], 0.8], [1, 7, [1, 0, 11, 20], 0.9], [1, 3, [5, 5, 9, 9], 0.5]], "balls": [], "cams": [[0, None], [1, [1, 0, 0, 0, 1, 0]]]}))
    rows, cm = lt.read_tracks(p)
    assert rows[7][0].tolist() == [1, 2] and rows[7][1][0].tolist() == [1, 0, 11, 20] and rows[7][2].tolist() == [0.9, 0.8] and cm[0] == (0, None) and cm[1][1].shape == (2, 3)
    H = np.diag([PX, PX, 1.0]); np.save(tmp_path / "H_per_frame.npy", np.array([H, np.full((3, 3), np.nan), H, H]))
    (tmp_path / "register_rows.json").write_text(json.dumps({"rows": [[5, "init", 1.0, 300], [6, "none", 0.0, 0], [7, "coast", 2.0, 300], [8, "flow", 2.0, 300]]}))
    Hinv = lt.load_reg(tmp_path)
    assert sorted(Hinv) == [5, 8] and np.allclose(Hinv[8], IMG_TO_COURT)  # coasted and failed frames are not registered


def crossing_world():
    """Two players cross (boxes overlap by IoU >= 0.3 on frames 24-26 only); a third resumes twice after missing frames,
    once where it stood and once 100 px away; a fourth is tracked across the cut at frame 60."""
    stand = lambda fr, x: (np.array(list(fr)), np.array([box(x, 300)] * len(fr)), np.full(len(fr), 0.9))
    a, b, c = stand(range(0, 10), 300), stand(range(20, 30), 300), stand(range(40, 50), 400)
    return {1: walk(range(50), 100, 200, 2.0), 2: walk(range(50), 200, 200, -2.0), 3: tuple(np.concatenate(v) for v in zip(a, b, c)), 4: walk(range(55, 66), 100, 100, 0.0)}


def test_split_cuts_at_overlap_at_a_far_resumption_and_at_a_shot_boundary():
    tl, C, why = tracklets(crossing_world(), n=70, cuts=(0, 60), split=True)
    assert why == {"overlap": 4, "resumes_far_from_last_box": 1, "shot": 1}
    assert [(x.src, int(x.frames[0]), int(x.frames[-1]), x.overlapped) for x in sorted(tl, key=lambda x: (x.src, x.frames[0]))] == [
        (1, 0, 23, False), (1, 24, 26, True), (1, 27, 49, False), (2, 0, 23, False), (2, 24, 26, True), (2, 27, 49, False),
        (3, 0, 29, False), (3, 40, 49, False), (4, 55, 59, False), (4, 60, 65, False)]
    assert [x.tid for x in tl] == list(range(1, 11)) and [int(x.frames[0]) for x in tl] == sorted(int(x.frames[0]) for x in tl)
    assert {x.shot for x in tl if x.src == 4} == {1, 2}
    whole, _, why = tracklets(crossing_world(), n=70, cuts=(0, 60), split=False)
    assert len(whole) == 5 and why == {"shot": 1}  # without the split only the shot boundary cuts


def test_tracklets_carry_team_and_court_metres_only_where_registered():
    C, cuts = lt.cam_chain(cams(10))
    tl, _ = lt.split_tracklets({1: walk(range(10), 100, 200), 2: walk(range(10), 100, 300)}, C, cuts, teams={1: "team_a"}, Hinv={f: IMG_TO_COURT for f in range(5)})
    assert tl[0].team == "team_a" and tl[1].team is None
    assert np.allclose(tl[0].court[:5], [[(100 + 2 * f) / PX, 10.0] for f in range(5)]) and np.isnan(tl[0].court[5:]).all()


# ---- pass 2: the hard rules -----------------------------------------------------------------------------------------

def test_a_broken_track_is_linked_and_the_implied_speed_is_right():
    rows = {1: walk(range(0, 30), 100, 200), 2: walk(range(40, 70), 100, 200)}  # the same walk, 10 frames missing
    tl, C, _ = tracklets(rows); res = lt.link(tl, C)
    (a, b, kind, gap, cost, speed, bad), = res["links"]
    assert (a, b, kind, gap, bad) == (1, 2, "kinematic", 11, []) and speed == pytest.approx(3.0) and cost == pytest.approx(22 / PX + 2 * 11 / 30)
    assert res["chain"] == {1: 1, 2: 1} and res["funnel"]["pass_every_rule"] == 1 and res["funnel"]["both_ends_registered"] == 1


def test_no_link_between_tracklets_that_overlap_in_time_or_lie_too_far_apart_in_time():
    tl, C, _ = tracklets({1: walk(range(0, 30), 100, 200), 2: walk(range(25, 70), 100, 240)}); res = lt.link(tl, C)
    assert res["links"] == [] and res["funnel"] == {"pairs_close_in_time": 1, "removed_by_time_overlap": 1}
    tl, C, _ = tracklets({1: walk(range(0, 30), 100, 200, 0.0), 2: walk(range(100, 130), 100, 200, 0.0)})
    assert lt.link(tl, C)["links"] == [] and len(lt.link(tl, C, lt.Rules(max_gap=70))["links"]) == 0 and len(lt.link(tl, C, lt.Rules(max_gap=71))["links"]) == 1


def test_team_rule_only_vetoes_two_confident_and_different_teams():
    rows = {1: walk(range(0, 30), 100, 200), 2: walk(range(40, 70), 100, 200)}
    for teams, links in (({1: "team_a", 2: "team_b"}, 0), ({1: "team_a", 2: "team_a"}, 1), ({1: "team_a"}, 1), ({1: "team_a", 2: "other"}, 0)):
        tl, C, _ = tracklets(rows, teams=teams); res = lt.link(tl, C)
        assert len(res["links"]) == links and res["funnel"].get("broken_team", 0) == 1 - links
    tl, C, _ = tracklets(rows, teams={1: "team_a", 2: "team_b"})
    (link,) = lt.link(tl, C, lt.Rules(use=lt.Rules().use - {"team"}))["links"]
    assert link[6] == ["team"]  # with the rule switched off the link is made and marked


def test_speed_rule_in_court_metres_and_reach_rule_without_registration():
    # 4 frames of gap allow 1 m slack + 10 m/s * 4/30 s = 2.33 m; the second tracklet starts 5 m (100 px) or 2 m (40 px) away
    far = {1: walk(range(0, 30), 100, 200, 0.0), 2: walk(range(33, 60), 200, 200, 0.0)}; near = {1: far[1], 2: walk(range(33, 60), 140, 200, 0.0)}
    for rows, registered, broken in ((far, True, "broken_speed"), (far, False, "broken_reach"), (near, True, None), (near, False, None)):
        tl, C, _ = tracklets(rows, registered=registered); res = lt.link(tl, C)
        assert len(res["links"]) == (broken is None) and all(k == broken for k in res["funnel"] if k.startswith("broken"))
        assert res["funnel"]["both_ends_registered"] == registered
    tl, C, _ = tracklets(far)
    assert len(lt.link(tl, C, lt.Rules(slack_m=4.0))["links"]) == 1 and len(lt.link(tl, C, lt.Rules(max_speed=40.0))["links"]) == 1
    assert lt.speed_visible(tl, C, lt.Rules()) == {"links_without_speed_rule": 1, "both_ends_registered": 1, "share_breaking_speed_rule": 1.0}
    tl, C, _ = tracklets(near)
    assert lt.speed_visible(tl, C, lt.Rules())["share_breaking_speed_rule"] == 0.0


def test_reach_rule_follows_the_camera():
    # the camera pans 5 px per frame; the player stands still in the world, so the box slides 5 px per frame in the image
    n = 40; cm = [(f, None if f == 0 else np.array([[1.0, 0, -5.0], [0, 1.0, 0]])) for f in range(n)]; C, cuts = lt.cam_chain(cm)
    rows = {1: walk(range(0, 10), 400, 200, -5.0), 2: walk(range(30, 40), 400, 200, -5.0)}
    tl, _ = lt.split_tracklets(rows, C, cuts, split=False); R = lt.Rules(max_gap=30); (link,) = lt.link(tl, C, R)["links"]
    assert link[4] == pytest.approx(2 * 21 / 30) and link[5] is None  # no distance left after the camera motion: the cost is the gap term alone
    still = {f: np.eye(3) for f in range(n)}  # without the compensation the 105 px slide would look like 5.25 m in 0.7 s, still within reach
    assert lt.link(tl, still, R)["links"][0][4] == pytest.approx(105 / PX + 2 * 21 / 30)


def test_cheapest_link_wins_and_each_tracklet_gets_one_successor():
    rows = {1: walk(range(0, 30), 100, 200, 0.0), 2: walk(range(35, 60), 104, 200, 0.0), 3: walk(range(35, 60), 130, 200, 0.0), 4: walk(range(0, 31), 128, 240, 0.0)}
    tl, C, _ = tracklets(rows); res = lt.link(tl, C)
    src = {x.tid: x.src for x in tl}
    assert sorted((src[a], src[b]) for a, b, *_ in res["links"]) == [(1, 2), (4, 3)]  # 1 -> 2 is 0.2 m apart and taken first; 3 is left for 4, never a second successor of 1
    assert len(set(res["chain"].values())) == 2 and res["funnel"]["pass_every_rule"] == 4


def test_two_teams_are_not_joined_through_a_tracklet_without_a_team():
    rows = {1: walk(range(0, 10), 100, 200), 2: walk(range(12, 22), 100, 200), 3: walk(range(24, 34), 100, 200)}
    tl, C, _ = tracklets(rows, teams={1: "team_a", 3: "team_b"}); res = lt.link(tl, C)
    assert len(res["links"]) == 1 and res["funnel"]["refused_team_through_chain"] == 1 and len(set(res["chain"].values())) == 2


def team_of_five(extra):
    """Four team_a players seen throughout frames 0-200 in their own lanes, plus the tracklets in extra (all team_a)."""
    rows = {10 + k: walk(range(0, 201), 100, 100 + 60 * k, 0.0) for k in range(4)}; rows.update(extra)
    return rows, {t: "team_a" for t in rows}


def test_cap_rule_vetoes_a_link_that_would_make_six_and_is_off_when_its_premise_fails():
    # player 1 is lost on frames 30-39; a fifth other team_a player is seen exactly then, far away: with 1 -> 2 there would be six
    rows, teams = team_of_five({1: walk(range(0, 30), 400, 100, 0.0), 2: walk(range(40, 70), 400, 100, 0.0), 3: walk(range(30, 40), 400, 400, 0.0)})
    tl, C, _ = tracklets(rows, n=201, teams=teams); res = lt.link(tl, C); src = {x.tid: x.src for x in tl}
    assert res["links"] == [] and res["funnel"]["broken_cap"] == 1 and (1, "team_a") in res["cap_rule_used_for"] and res["frames_over_cap"] == {"team_a": 0.0, "team_b": 0.0}
    assert [(src[a], src[b]) for a, b, *_ in lt.link(tl, C, lt.Rules(use=lt.Rules().use - {"cap", "forced"}))["links"]] == [(1, 2)]
    # the same, but a sixth team_a label is seen at once on frames 100-200: the labels break the premise, so the rule is not used
    rows[4] = walk(range(100, 201), 600, 400, 0.0); rows[5] = walk(range(100, 201), 600, 100, 0.0); teams.update({4: "team_a", 5: "team_a"})
    tl, C, _ = tracklets(rows, n=201, teams=teams); res = lt.link(tl, C); src = {x.tid: x.src for x in tl}
    assert (1, "team_a") not in res["cap_rule_used_for"] and res["frames_over_cap"]["team_a"] == pytest.approx(101 / 201, abs=1e-4)
    assert (1, 2) in [(src[a], src[b]) for a, b, *_ in res["links"]] and "broken_cap" not in res["funnel"]
    assert lt.link(tl, C, lt.Rules(cap_tol=1.0))["funnel"]["broken_cap"] >= 1


def test_five_per_team_forces_a_link_over_a_long_absence():
    # the fifth player is seen on frames 0-29 and again from frame 150, 6 m away: too long for a kinematic link (max 60 frames)
    rows, teams = team_of_five({1: walk(range(0, 30), 400, 100, 0.0), 2: walk(range(150, 201), 520, 100, 0.0)})
    tl, C, _ = tracklets(rows, n=201, teams=teams); res = lt.link(tl, C); src = {x.tid: x.src for x in tl}
    (a, b, kind, gap, cost, speed, bad), = res["links"]
    assert (src[a], src[b], kind, gap) == (1, 2, "forced", 121) and res["chain"][a] == res["chain"][b]
    assert lt.link(tl, C, lt.Rules(use=lt.Rules().use - {"forced"}))["links"] == []
    # with only three others seen together with both, the two could be different players: no link
    del rows[13]; tl, C, _ = tracklets(rows, n=201, teams={t: "team_a" for t in rows})
    assert lt.link(tl, C)["links"] == []
    # without a confident team there is nothing to count
    rows, _ = team_of_five({1: walk(range(0, 30), 400, 100, 0.0), 2: walk(range(150, 201), 520, 100, 0.0)}); tl, C, _ = tracklets(rows, n=201)
    assert lt.link(tl, C)["links"] == []


def test_no_forced_link_when_the_four_others_could_be_three_people():
    # as above, but two of the four "others" never share a frame (each is seen in two pieces, one early and one late):
    # they can be one player tracked twice, so the early and the late tracklet may be two different players
    piece = lambda a, b, y: tuple(np.concatenate(v) for v in zip(walk(a, 100, y, 0.0), walk(b, 100, y, 0.0)))
    rows = {10 + k: walk(range(0, 201), 100, 100 + 60 * k, 0.0) for k in range(2)}
    rows.update({20: piece(range(0, 15), range(150, 171), 220), 21: piece(range(15, 30), range(180, 201), 280),
                 1: walk(range(0, 30), 400, 100, 0.0), 2: walk(range(150, 201), 520, 100, 0.0)})
    tl, C, _ = tracklets(rows, n=201, teams={t: "team_a" for t in rows}); res = lt.link(tl, C)
    assert (1, "team_a") in res["cap_rule_used_for"] and res["links"] == [] and len(set(res["chain"].values())) == 6
    together = np.array([[0, 1, 1, 1], [1, 0, 1, 1], [1, 1, 0, 0], [1, 1, 0, 0]], bool)
    assert lt.others_are_distinct(together, 2, 3, 2) and not lt.others_are_distinct(together, 0, 1, 2) and not lt.others_are_distinct(together, 2, 3, 3)


def test_the_baseline_is_refused_for_a_game_outside_training(tmp_path, monkeypatch):
    lt.refuse_other_games("/x/trk3_G30/tracks_rows.json", "", "/x/regG31c", "/x/seg01/img25.json")  # training codes and plain words pass
    for path in ("/x/trk3_G27/tracks_rows.json", "/x/g25/teams.json", "/x/regG37c"):
        with pytest.raises(PermissionError):
            lt.refuse_other_games("/x/trk3_G30/tracks_rows.json", path)
    held = tmp_path / "trk_G26"; held.mkdir(); (held / "tracks_rows.json").write_text(json.dumps({"tracks": [], "balls": [], "cams": [[0, None]]}))
    monkeypatch.setattr(sys, "argv", ["link_tracklets.py", "--tracks", str(held / "tracks_rows.json"), "--out", str(tmp_path / "out"), "--agg", str(tmp_path / "agg.json")])
    with pytest.raises(PermissionError):
        lt.main()
    assert not (tmp_path / "agg.json").exists() and not (tmp_path / "out").exists()  # refused before anything is read or written


def test_linking_nothing_gives_nothing(tmp_path, monkeypatch, capsys):
    C, cuts = lt.cam_chain(cams(5)); tl, why = lt.split_tracklets({}, C, cuts)
    res = lt.link(tl, C)
    assert tl == [] and why == {} and res["links"] == [] and res["chain"] == {} and lt.link_summary(tl, res)["links"] == 0 and lt.id_counts(tl, {})["ids"] == 0
    p = tmp_path / "tracks_rows.json"; p.write_text(json.dumps({"tracks": [], "balls": [], "cams": [[f, None if f == 0 else [1, 0, 0, 0, 1, 0]] for f in range(5)]}))
    monkeypatch.setattr(sys, "argv", ["link_tracklets.py", "--tracks", str(p), "--out", str(tmp_path / "out")]); lt.main()
    assert json.loads((tmp_path / "out" / "linked_rows.json").read_text()) == {"tracks": [], "cuts": [0]}


# ---- the detection cache route: pass 1 and teams from cached colour ---------------------------------------------------

def test_pass1_runs_the_frozen_tracker_on_the_cache_and_resets_at_a_cut(tmp_path, monkeypatch, capsys):
    kit = {"w": [230.0, 128, 128, 4], "d": [40.0, 128, 128, 4]}; rows = []
    for f in range(60):
        for k, name in enumerate("wwdd"):
            rows.append((f, box(100 + 100 * k + f, 200), 0.9, "person", True, np.array(kit[name]) + k))
        rows.append((f, box(500, 50), 0.9, "person", False, np.array([90.0, 128, 128, 30])))  # a fan: fails the floor filter
        rows.append((f, (300.0, 300, 310, 310), 0.9, "sports ball", True, np.full(4, np.nan)))
    path = tmp_path / "dets.npz"; save_dets(path, rows, cams(60, cuts=(0, 30)))
    tr, cm, lab = lt.pass1(load_dets(path))
    assert len(tr) == 8 and sorted((int(fr[0]), int(fr[-1])) for fr, _, _ in tr.values()) == [(1, 29)] * 4 + [(31, 59)] * 4  # confirmed on the second frame, new ids after the cut
    assert [A is None for _, A in cm] == [f in (0, 30) for f in range(60)]
    assert sorted({tuple(np.unique(v, axis=0)[0]) for v in lab.values()}) == sorted(tuple(np.array(kit[n]) + k) for k, n in enumerate("wwdd"))  # each track reads its own detection's colour
    assert all(len(np.unique(v, axis=0)) == 1 for v in lab.values())
    assert len(lt.pass1(load_dets(path), use_floor=False)[0]) == 10  # the ablation tracks the fan too
    monkeypatch.setattr(sys, "argv", ["link_tracklets.py", "--dets", str(path), "--out", str(tmp_path / "out")]); lt.main()
    remap = json.loads((tmp_path / "out" / "links.json").read_text())["remap"]
    assert len(remap) == 8 and len(set(remap.values())) == 8  # nothing is linked across the cut
    monkeypatch.setattr(sys, "argv", ["link_tracklets.py", "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit):
        lt.main()  # neither tracks nor a cache


def test_team_groups_names_the_two_largest_groups_and_leaves_unclear_tracks_out():
    rng = np.random.default_rng(1); blob = lambda c, n: np.array(c, float) + rng.normal(0, 1.0, (n, 4))
    lab = {t: blob([230, 128, 128, 5], 60) for t in range(1, 9)} | {t: blob([40, 128, 128, 12], 50) for t in range(9, 15)} | {t: blob([120, 100, 170, 25], 40) for t in (15, 16)}
    lab[17] = blob([130, 128, 128, 8.5], 60)  # a kit between white and dark: no clear team
    lab[18] = blob([230, 128, 128, 5], 5)  # too few boxes
    lab[1][::7] = np.nan  # boxes without a usable torso region are ignored
    teams = lt.team_groups(lab)
    assert teams == {t: "team_a" for t in range(1, 9)} | {t: "team_b" for t in range(9, 15)} | {15: "other", 16: "other"}
    assert lt.team_groups(lab, min_margin=0.0)[17] in ("team_a", "team_b") and lt.team_groups({1: lab[1], 2: lab[9]}) == {}


# ---- truth-free checks and the whole chain against a known world ---------------------------------------------------

def test_inner_joins_counts_the_joins_the_speed_rule_can_see():
    fr = np.array([0, 1, 2, 5, 6, 20, 21, 30]); x = np.array([100, 100, 100, 100, 100, 100, 100, 400.0])  # the last join jumps 15 m in 0.3 s
    rows = {1: (fr, np.array([box(v, 200) for v in x]), np.full(len(fr), 0.9))}; Hinv = {f: IMG_TO_COURT for f in range(31) if f != 20}
    assert lt.inner_joins(rows, Hinv, lt.Rules()) == {"joins": 3, "both_ends_registered": 2, "share_over_max_speed_no_slack": 0.5, "share_breaking_speed_rule_with_slack": 0.5}


def test_cut_test_relinks_every_cut_in_an_easy_world():
    rows = {k: walk(range(0, 200), 100 + 5 * k, 100 + 60 * k, 1.0) for k in range(6)}; tl, C, _ = tracklets(rows)
    res = lt.cut_test(tl, C, lt.Rules(), gap=15, share=0.5, seeds=3)
    assert res["cuts"] >= 3 and res["relinked_to_own_half"] == 1.0 and res["linked_to_something_else"] == 0.0 and res["left_open"] == 0.0
    assert lt.cut_test(tl[:1], C, lt.Rules(), gap=180)["cuts"] == 0  # nothing long enough to cut


def broken_world():
    """Two shots (cut at frame 120), four players in lanes 3 m apart, two per team, walking at 3 m/s; the tracker loses
    each for 10 frames in the middle of each shot and comes back with a new id. Returns (truth people, tracker rows, teams)."""
    people, rows, teams, tid = {}, {}, {}, 0
    for k in range(4):
        people[f"player{k}"] = walk(range(240), 60, 100 + 60 * k, 1.5 if k % 2 else -0.5)
        for lo, hi in ((0, 50 + 5 * k), (60 + 5 * k, 120), (120, 170 + 5 * k), (180 + 5 * k, 240)):
            tid += 1; rows[tid] = tuple(v[lo:hi] for v in people[f"player{k}"]); teams[tid] = "team_a" if k < 2 else "team_b"
    return people, rows, teams


def test_pass_2_restores_one_id_per_player_per_shot_in_a_known_world(tmp_path, monkeypatch, capsys):
    people, rows, teams = broken_world(); truth = truth_rows(people)
    before = ids.score(truth, [[int(f), t, list(b), 0.9] for t, (fr, bx, _) in rows.items() for f, b in zip(fr, bx)], cuts=[0, 120])
    assert before["ids_per_player_per_shot"] == 2.0 and before["purity"] == 1.0 and before["idf1"] < 0.6
    (tmp_path / "tracks_rows.json").write_text(json.dumps({"tracks": [[int(f), t, list(b), 0.9] for t, (fr, bx, _) in rows.items() for f, b in zip(fr, bx)], "balls": [],
                                                           "cams": [[f, None if f in (0, 120) else [1, 0, 0, 0, 1, 0]] for f in range(240)]}))
    (tmp_path / "teams.json").write_text(json.dumps({str(t): g for t, g in teams.items()}))
    reg = tmp_path / "reg"; reg.mkdir(); np.save(reg / "H_per_frame.npy", np.array([np.diag([PX, PX, 1.0])] * 240))
    (reg / "register_rows.json").write_text(json.dumps({"rows": [[f, "flow" if f < 190 else "none", 2.0, 300] for f in range(240)]}))
    out = tmp_path / "out"; agg = tmp_path / "agg.json"
    monkeypatch.setattr(sys, "argv", ["link_tracklets.py", "--tracks", str(tmp_path / "tracks_rows.json"), "--teams", str(tmp_path / "teams.json"), "--reg", str(reg),
                                      "--out", str(out), "--agg", str(agg), "--clip", "synthetic"]); lt.main()
    linked = json.loads((out / "linked_rows.json").read_text()); links = json.loads((out / "links.json").read_text())
    assert linked["cuts"] == [0, 120] and len(links["links"]) == 8 and len(set(links["remap"].values())) == 8
    after = ids.score(truth, linked["tracks"], cuts=linked["cuts"])
    assert after["ids_per_player_per_shot"] == 1.0 and after["purity"] == 1.0 and after["links"] == 8 and after["wrong_link_share"] == 0.0
    assert after["idf1"] == pytest.approx(2 * 880 / (960 + 880), abs=1e-4) and after["assa"] == pytest.approx(880 / 960, abs=1e-4)  # only the 10 lost frames per player and shot are missing
    a = json.loads(agg.read_text())
    assert "NOT reportable" in a["note"] and a["clip"] == "synthetic" and a["registered_frame_share"] == pytest.approx(190 / 240, abs=1e-3)
    assert a["ids"]["tracks_as_they_are"]["ids"] == 16 and a["ids"]["tracks_as_they_are_after_pass_2"]["ids"] == 8 and a["ids"]["split_tracklets_after_pass_2"]["ids"] == 8
    assert a["ids"]["tracks_as_they_are_after_pass_2"]["ids_per_most_boxes_in_one_frame"] == [1.0, 1.0] and a["ids"]["tracks_as_they_are"]["shots_rated"] == 2
    s = a["pass_2_on_tracks_as_they_are"]
    assert s["links"] == 8 and s["links_kinematic"] == 8 and s["share_of_links_where_the_rule_could_act"] == {
        "speed_both_ends_registered": 0.75, "reach_an_end_not_registered": 0.25, "team_both_confident": 1.0, "cap_team_of_five_known_and_gap_over_1_frame": 1.0}
    assert s["link_gap_frames"] == {"median": 11.0, "p90": 11.0, "max": 11} and s["candidate_pairs"]["share_broken_by_team_among_both_teams_confident"] == 0.3333  # 6 of the 18 pairs that are 1 to 15 frames apart
    assert a["wrong_links_the_speed_rule_can_see"]["pass_2_on_tracks_as_they_are_speed_rule_off"] == {"links_without_speed_rule": 8, "both_ends_registered": 6, "share_breaking_speed_rule": 0.0}
    assert a["split"]["cuts_by_reason"] == {} and a["chains_after_pass_2_if_max_gap_frames"]["15"] == {"split_tracklets": 8, "tracks_as_they_are": 8}
    assert a["chains_after_pass_2_if_max_gap_frames"]["10"] == {"split_tracklets": 16, "tracks_as_they_are": 16}  # the tracker's gaps are 11 frames
    assert a["chains_after_pass_2_on_split_tracklets_if"]["rule_off"] == {"team": 8, "speed": 8, "reach": 8, "cap": 8, "forced": 8} and a["cap_rule"]["of_shot_team_pairs"] == 4
    assert a["cut_test_on_split_tracklets"]["max_gap_15_frames"]["cut_of_15_frames"] == {"cuts": 0, "relinked_to_own_half": None, "linked_to_something_else": None, "left_open": None}  # no tracklet here is long enough to cut

    def leaves(v):
        return [x for u in (v.values() if isinstance(v, dict) else v) for x in leaves(u)] if isinstance(v, (dict, list)) else [v]
    assert len(leaves(a)) < 400  # aggregates only: nothing in the public file grows with the number of tracks or frames


def test_cut_consistency_reports_what_pass_2_does_at_the_cuts_of_the_split():
    tl, C, _ = tracklets(crossing_world(), n=70, cuts=(0, 60), split=True); res = lt.link(tl, C)
    cc = lt.cut_consistency(tl, res, C, lt.Rules())
    assert cc["on_consecutive_frames"] == {"cuts": 4, "linked_straight_back": 4, "same_chain_by_another_route": 0, "both_ends_registered": 4}
    assert cc["after_missing_frames"] == {"cuts": 1, "linked_straight_back": 0, "same_chain_by_another_route": 0, "both_ends_registered": 1, "refused_by_speed": 1}
    counts = lt.id_counts(tl, res["chain"])
    assert counts["ids"] == 6 and counts["shots"] == 2 and counts["shots_rated"] == 1 and counts["ids_in_rated_shots"] == [5] and counts["most_boxes_in_one_frame"] == [3]
    assert lt.link_summary(tl, res)["links"] == 4 and lt.link_summary(tl, res)["chains"] == 6
