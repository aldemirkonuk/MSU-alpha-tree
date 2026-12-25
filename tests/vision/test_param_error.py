import numpy as np
import pytest

from msu_alpha.vision import court, param_error as pe, params

H = np.array([[100.0, 0, 640], [0, 100.0, 100], [0, 0, 1]])  # court m -> px, 1 px = 1 cm
BOX_H = 180.0


def _track(xy):
    """Boxes (T, 4), BOX_H px tall, whose bottom centre is the image of court path xy (T, 2)."""
    foot = xy * 100.0 + [640.0, 100.0]
    return np.stack([foot[:, 0] - 20, foot[:, 1] - BOX_H, foot[:, 0] + 20, foot[:, 1]], 1)


def _world(T=150, n=12, jitter_px=0.0, seed=0):
    """n people standing 3 m apart on a 4 x 3 grid, each with independent white jitter of jitter_px per image axis."""
    rng = np.random.default_rng(seed); frames = np.arange(T); tracks = {}
    for i in range(n):
        xy = np.tile([-4.5 + 3.0 * (i % 4), 4.0 + 3.0 * (i // 4)], (T, 1))
        b = _track(xy); d = rng.normal(0, jitter_px, (T, 2)) if jitter_px else np.zeros((T, 2))
        tracks[i + 1] = (frames, b + np.hstack([d, d]))
    return tracks, {f: H for f in frames}, set(frames.tolist())


def test_only_training_games_are_read():
    for g in ("G30", "G31", "G36", "G38"):
        pe.require_training(g)
    for g in ("G25", "G26", "G29", "G37", "gold", "", "g30"):
        with pytest.raises(ValueError):
            pe.require_training(g)
    tracks, Hs, ok = _world(T=90, n=2)
    with pytest.raises(ValueError):
        pe.still_segments(tracks, Hs, ok, "G27")
    with pytest.raises(ValueError):
        pe.error_cards(tracks, Hs, ok, [np.zeros((80, 2))], "G25")


def test_lowpass_keeps_a_straight_path_and_never_crosses_a_gap():
    t = np.arange(40.0); xy = np.stack([2.0 + 0.1 * t, 5.0 - 0.3 * t], 1)
    assert np.allclose(pe.lowpass(xy, np.arange(40), 15), xy)  # a symmetric average of a line is the line, ends included
    xy = np.r_[np.zeros((20, 2)), np.ones((20, 2))]; frames = np.r_[np.arange(20), np.arange(100, 120)]
    assert np.array_equal(pe.lowpass(xy, frames, 15), xy)  # two runs of frames: the step between them is not smeared
    xy[5] = np.nan; out = pe.lowpass(xy, frames, 15)
    assert np.isnan(out[5]).all() and np.isfinite(np.delete(out, 5, 0)).all()
    saw = np.stack([np.tile([1.0, -1.0], 20), np.zeros(40)], 1); out = pe.lowpass(saw, np.arange(40), 5)
    assert np.allclose(np.abs(out[2:-2, 0]), 0.2) and abs(out[0, 0]) == 1.0  # five alternating values average to 1/5; a lone end value stays


def test_noise_keeps_size_and_time_correlation_of_the_blocks():
    rng = np.random.default_rng(1); white = [rng.normal(0, 0.03, (n, 2)) for n in (300, 500, 80, 1000)]
    out = pe.noise(white, 20000, np.random.default_rng(2))
    assert out.shape == (20000, 2) and np.allclose(out.std(0), 0.03, rtol=0.05) and abs(out.mean()) < 0.002
    ar = []
    for n in (400, 600, 900):  # AR(1) series, lag-1 correlation 0.9, unit variance
        e = rng.normal(0, np.sqrt(1 - 0.81), (n, 2)); x = np.zeros((n, 2)); x[0] = rng.normal(0, 1, 2)
        for i in range(1, n):
            x[i] = 0.9 * x[i - 1] + e[i]
        ar.append(x)
    out = pe.noise(ar, 20000, np.random.default_rng(3))
    pool = np.vstack(ar); r_in = np.corrcoef(pool[:-1, 0], pool[1:, 0])[0, 1]; r_out = np.corrcoef(out[:-1, 0], out[1:, 0])[0, 1]
    assert abs(r_out - r_in) < 0.03 and np.allclose(out.std(0), pool.std(0), rtol=0.15)
    one = pe.noise([np.ones((100, 2))], 500, np.random.default_rng(0), block=90, fade=10)
    assert one.min() >= 1.0 - 1e-9 and one.max() <= np.sqrt(2) + 1e-9 and (one[:80] == 1.0).all()  # only block values; the join is a cross-fade, never a gap
    assert pe.noise(white, 7, np.random.default_rng(0)).shape == (7, 2)
    assert np.array_equal(pe.noise(white, 300, np.random.default_rng(5)), pe.noise(white, 300, np.random.default_rng(5)))


def test_still_segments_find_the_standing_person_and_measure_the_jitter():
    T = 150; frames = np.arange(T); amp = 3.6  # px; 3.6 / 180 = 0.02 box heights
    stand = _track(np.tile([1.0, 6.0], (T, 1))); wob = amp * np.sin(2 * np.pi * frames / 15.0)  # period 0.5 s: all of it is faster than the 1.5 s trend
    stand[:, [0, 2]] += wob[:, None]
    walk = _track(np.stack([np.full(T, -3.0), 3.0 + 2.0 * frames / params.FPS], 1))
    Hs = {f: H for f in frames}; ok = set(frames.tolist())
    seg = pe.still_segments({1: (frames, stand), 2: (frames, walk)}, Hs, ok, "G30")
    assert len(seg) == 1 and len(seg[0]["frames"]) == T and (seg[0]["src"] == params.GP_BOX).all()
    res = seg[0]["res"][22:-22]  # away from the ends the 45-frame average of three full periods is exactly the resting point
    assert np.allclose(res[:, 0], wob[22:-22] / BOX_H, atol=1e-9) and np.allclose(res[:, 1], 0, atol=1e-9)
    assert np.allclose(seg[0]["res_m"][22:-22, 0], wob[22:-22] / 100.0, atol=1e-9) and np.allclose(seg[0]["trend"][22:-22], [1.0, 6.0], atol=1e-9)
    s = pe.pool_summary(seg)
    assert s["segments"] == 1 and s["frames"] == T and abs(s["rms_box_heights"]["image_x"] - 0.02 / np.sqrt(2)) < 0.002 and s["rms_box_heights"]["image_y"] == 0
    assert s["share_of_frames_by_ground_point"] == {"ankle": 0.0, "box_with_ankle_offset": 0.0, "box": 1.0}
    # registration lost in the middle: two stretches, and the short one is dropped
    seg = pe.still_segments({1: (frames, stand)}, Hs, set(range(80)) | set(range(90, T)), "G30")
    assert [len(s["frames"]) for s in seg] == [80]
    assert pe.still_segments({2: (frames, walk)}, Hs, ok, "G30") == [] and pe.pool_summary([]) == {"segments": 0, "frames": 0}


def test_error_cards_match_the_known_effect_of_white_jitter():
    """12 people standing still, white jitter of 0.01 box heights = 1.8 px = 0.018 m per axis, replayed 50 times.
    Known answers: the mean of T positions has error sigma / sqrt(T - 14) (the 15-frame average drops 7 frames at each end);
    speed is the size of a difference of two 15-frame averages 10 frames apart, per axis variance 0.8 sigma^2, so a
    standing person reads a Rayleigh speed with mean sqrt(pi / 2) * sqrt(0.8) * sigma = 1.121 sigma (m/s per m)."""
    T = 150; sigma = 0.01 * BOX_H / 100.0; tracks, Hs, ok = _world(T)
    blocks = [(lambda b: b - b.mean(0))(np.random.default_rng(9 + n).normal(0, 0.01, (n, 2))) for n in (700, 900, 1100)]  # zero-mean, like a residual
    teams = {t: "team_a" if t % 2 else "team_b" for t in tracks}
    cards = pe.error_cards(tracks, Hs, ok, blocks, "G30", teams=teams, draws=50, seed=1)
    assert list(cards) == [c["name"] for c in params.catalogue()]
    assert all(c["tier"] == "computable" and "simulated" in c["kind"] and "not a validation" in c["kind"] for c in cards.values())
    x = cards["x_m__mean"]
    assert x["n"] == 12 and x["draws"] == 50 and x["coverage"] == 1.0 and x["unit"] == "m"
    assert 0.8 < x["error"] / (sigma / np.sqrt(T - 14)) < 1.2 and abs(x["bias"]) < x["error"] / 5
    v = cards["speed_mps__mean"]
    assert abs(v["bias"] / (1.121 * sigma) - 1) < 0.08 and v["typical"] == 0 and v["error"] >= v["bias"]  # jitter only ever adds speed
    assert cards["standing__mean"]["error"] == 0 and cards["in_paint__mean"]["error"] == 0  # 0.02 m/s and 2 cm flip no flag here
    near = cards["nearest_player_m__mean"]  # two to four neighbours at exactly 3 m: the smallest of several jittered distances reads low
    assert abs(near["typical"] - 3.0) < 1e-6 and -2 * sigma < near["bias"] < 0 and abs(near["bias"]) <= near["error"] < 2 * sigma
    assert abs(cards["nearest_opponent_m__mean"]["typical"] - 3.0) < 1e-6 and cards["nearest_opponent_m__mean"]["n"] == 12
    for name in ("box_height_px__mean", "knee_l_deg__median", "crouch_rate_ps__std"):
        assert cards[name]["error"] == "unmeasurable" and cards[name]["tier"] == "computable" and "n" not in cards[name]
    assert cards["turn_rate_dps__mean"]["error"] == "unmeasurable" and cards["turn_rate_dps__mean"]["n"] == 0  # nobody moves: no value, so no card
    n = params.counts(cards)
    assert n["measured"] == sum(1 for c in cards.values() if c["error"] != "unmeasurable") > 100 and n["resolved"] == 0
    assert all({"error", "n", "coverage", "tier"} <= set(c) for c in cards.values() if c["error"] != "unmeasurable")


def test_no_jitter_no_error_and_too_few_tracks_is_unmeasurable():
    tracks, Hs, ok = _world(T=90)
    cards = pe.error_cards(tracks, Hs, ok, [np.zeros((100, 2))], "G30", draws=3)
    assert all(c["error"] == 0 and c["bias"] == 0 for c in cards.values() if c["error"] != "unmeasurable") and cards["y_m__median"]["error"] == 0
    assert cards["nearest_opponent_m__mean"]["error"] == "unmeasurable"  # no team labels were given
    few, Hs, ok = _world(T=90, n=pe.MIN_UNITS - 1)
    cards = pe.error_cards(few, Hs, ok, [np.full((100, 2), 0.01)], "G30", draws=3)
    assert all(c["error"] == "unmeasurable" for c in cards.values()) and cards["x_m__mean"]["n"] == pe.MIN_UNITS - 1
    assert params.counts(cards)["measured"] == 0


def test_replay_moves_a_walker_by_the_block_offset():
    """A constant block of 0.1 box heights along the court is a pure 18 px = 0.18 m shift: positions move, speed does not."""
    T = 120; frames = np.arange(T); Hs = {f: H for f in frames}; ok = set(frames.tolist())
    tracks = {i: (frames, _track(np.stack([np.full(T, -6.0 + i), 3.0 + 2.0 * frames / params.FPS], 1))) for i in range(12)}
    cards = pe.error_cards(tracks, Hs, ok, [np.tile([0.0, 0.1], (95, 1))], "G30", draws=2, path_frames=1)
    y = cards["y_m__mean"]
    assert 0.18 - 1e-6 <= y["bias"] <= 0.18 * np.sqrt(2) + 1e-6 and abs(cards["x_m__mean"]["bias"]) < 1e-9  # sqrt(2) only inside a cross-fade
    assert abs(cards["speed_mps__median"]["bias"]) < 1e-6 and abs(cards["speed_mps__median"]["typical"] - 2.0) < 1e-6
    assert abs(cards["nearest_player_m__mean"]["bias"]) < 0.02  # everybody shifts together


def test_standing_check_predicts_standing_speed_from_the_other_segments():
    tracks, Hs, ok = _world(T=200, n=8, jitter_px=1.8, seed=4)
    seg = pe.still_segments(tracks, Hs, ok, "G30")
    assert len(seg) == 8
    chk = pe.standing_check(seg, Hs, ok, draws=20, seed=0)
    assert chk["segments"] == 8 and chk["frames"] == 1600 and 0.85 < chk["ratio"] < 1.18 and chk["observed_p95_mps"] > 0
    # white jitter of 0.018 m: Rayleigh speed with scale sqrt(0.8) * 0.018, 95th percentile 2.448 * scale
    assert abs(chk["observed_p95_mps"] / (2.448 * np.sqrt(0.8) * 0.018) - 1) < 0.25
    assert pe.standing_check(seg[:1], Hs, ok)["ratio"] is None and pe.standing_check([], Hs, ok)["ratio"] is None


def test_nothing_to_replay_is_unmeasurable_not_a_crash():
    """Reviewer's test: a clip without a standing segment has no jitter to replay. Every card says so; no number is made up."""
    tracks, Hs, ok = _world(T=90)
    for blocks in ([], [np.zeros((0, 2))]):
        cards = pe.error_cards(tracks, Hs, ok, blocks, "G30", draws=2)
        assert list(cards) == [c["name"] for c in params.catalogue()] and params.counts(cards)["measured"] == 0
        assert all(c["error"] == "unmeasurable" and "standing" in c["reason"] and c["tier"] == "computable" and c["kind"] == pe.KIND for c in cards.values())
        with pytest.raises(ValueError, match="no residual"):
            pe.noise(blocks, 10, np.random.default_rng(0))
    cards = pe.error_cards({}, Hs, ok, [np.zeros((80, 2))], "G30", draws=2)  # no track at all
    assert all(c["error"] == "unmeasurable" for c in cards.values()) and cards["x_m__mean"]["n"] == 0
    cards = pe.error_cards(tracks, Hs, set(), [np.full((80, 2), 0.01)], "G30", draws=2)  # nothing registered
    assert all(c["error"] == "unmeasurable" for c in cards.values())
    with pytest.raises(ValueError):  # the guard comes before the empty-input answer
        pe.error_cards(tracks, Hs, ok, [], "G28")
    assert pe.noise([np.ones((1, 2))], 5, np.random.default_rng(0)).tolist() == [[1.0, 1.0]] * 5 and pe.noise([np.ones((5, 2))], 0, np.random.default_rng(0)).shape == (0, 2)


def test_replay_through_a_perspective_view_and_ankle_residuals():
    """Reviewer's test, projective camera: with zero jitter the replay changes nothing (the boxes are put back exactly on the
    path), and a standing person whose ANKLES wobble inside a fixed box shows that wobble as residual, in box heights."""
    Hp = np.array([[60.0, -25.0, 640.0], [4.0, 18.0, 250.0], [0.0, 0.012, 1.0]]); T = 120; frames = np.arange(T)
    Hs = {f: Hp for f in frames}; ok = set(frames.tolist()); tracks = {}
    for i in range(12):
        xy = np.stack([-5.0 + i + 0.02 * frames, 3.0 + 0.5 * i + 0.05 * frames], 1); foot = court.apply_h(Hp, xy)
        tracks[i] = (frames, np.stack([foot[:, 0] - 15, foot[:, 1] - 120, foot[:, 0] + 15, foot[:, 1]], 1))
    xy0 = params.court_positions(*tracks[3], Hs, ok)[0]
    assert np.allclose(params.court_positions(frames, pe._boxes_at(xy0 + [0.3, -0.2], *tracks[3], Hs), Hs, ok)[0], xy0 + [0.3, -0.2], atol=1e-9)
    cards = pe.error_cards(tracks, Hs, ok, [np.zeros((100, 2))], "G30", draws=2)
    assert cards["y_m__mean"]["n"] == 12 and all(abs(c["error"]) < 1e-9 for c in cards.values() if c["error"] != "unmeasurable")
    foot = court.apply_h(Hp, np.tile([1.0, 6.0], (T, 1))); box = np.stack([foot[:, 0] - 15, foot[:, 1] - 120, foot[:, 0] + 15, foot[:, 1]], 1)
    wob = 2.4 * np.sin(2 * np.pi * frames / 15.0); kp = np.full((T, 17, 2), np.nan)  # 2.4 px = 0.02 box heights, period 0.5 s
    kp[:, params.L_AN] = np.stack([foot[:, 0] - 6 + wob, foot[:, 1] - 12], 1); kp[:, params.R_AN] = np.stack([foot[:, 0] + 6 + wob, foot[:, 1] - 12], 1)
    seg = pe.still_segments({1: (frames, box)}, Hs, ok, "G31", {1: (kp, np.ones((T, 17)))})
    assert len(seg) == 1 and (seg[0]["src"] == params.GP_ANKLE).all()
    assert np.allclose(seg[0]["res"][22:-22, 0], wob[22:-22] / 120.0, atol=2e-4) and np.abs(seg[0]["res"][22:-22, 1]).max() < 2e-4  # the view is not affine: tiny second-order terms
    assert pe.still_segments({1: (frames, box)}, Hs, ok, "G31")[0]["res"][22:-22].std() < 1e-9  # the box itself does not move


def test_the_tool_refuses_a_holdout_game_before_it_reads_anything(tmp_path):
    """Reviewer's test: --game G25 stops tools/vision/params_run.py at the guard, before any file is opened or folder made."""
    import subprocess, sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    for game, want in (("G25", "not a development training game"), ("G30", "No such file")):  # a training game gets past the guard, to the missing file
        r = subprocess.run([sys.executable, str(root / "tools/vision/params_run.py"), "--tracks", "/nonexistent/t.json", "--H", "/nonexistent/H.npy", "--H-rows", "/nonexistent/r.json",
                            "--out", str(tmp_path / game), "--game", game], capture_output=True, text=True, env={"PYTHONPATH": str(root / "src")})
        assert r.returncode != 0 and want in r.stderr and (tmp_path / game).exists() == (game == "G30")


def test_poses_from_rows_lays_keypoints_on_the_same_run_and_refuses_another():
    """Rows of a keypoint cache go to the right track and frame whatever their order; a row of another run is refused."""
    fa = np.array([3, 4, 5, 9]); fb = np.array([4, 5]); ba = np.arange(16.0).reshape(4, 4) + [0, 0, 50, 90]; bb = np.array([[100.0, 10, 140, 110], [102.0, 10, 142, 110]])
    tracks = {7: (fa, ba), 2: (fb, bb)}
    frame = np.array([5, 4, 9, 3, 4]); track = np.array([2, 7, 7, 7, 2])  # no row for track 7 in frame 5
    kp = np.arange(5 * 34, dtype=float).reshape(5, 17, 2); conf = np.linspace(0.1, 0.9, 5)[:, None] * np.ones((5, 17))
    box = np.array([bb[1], ba[1], ba[3], ba[0], bb[0]])
    poses, rep = pe.poses_from_rows(tracks, frame, track, kp, conf, box)
    assert set(poses) == {2, 7} and poses[7][0].shape == (4, 17, 2) and poses[2][1].shape == (2, 17)
    assert np.array_equal(poses[7][0][1], kp[1]) and np.array_equal(poses[7][0][3], kp[2]) and np.array_equal(poses[7][0][0], kp[3])
    assert np.isnan(poses[7][0][2]).all() and (poses[7][1][2] == 0).all()  # the frame without a row: no pose, confidence 0
    assert np.array_equal(poses[2][0][0], kp[4]) and np.array_equal(poses[2][0][1], kp[0]) and np.allclose(poses[2][1][1], 0.1)
    assert rep == {"rows": 5, "track_frames": 6, "share_of_track_frames_with_a_pose": 0.8333, "tracks_with_a_pose": 2, "tracks": 2, "box_max_diff_px": 0.0}
    assert pe.poses_from_rows(tracks, frame, track, kp, conf)[1]["box_max_diff_px"] is None  # without boxes only the (frame, id) pairs are checked
    moved = box.copy(); moved[2] += 0.6
    assert pe.poses_from_rows(tracks, frame, track, kp, conf, moved)[1]["box_max_diff_px"] == 0.6  # rounding of a cache file is tolerated
    moved[2] += 30.0
    with pytest.raises(ValueError, match="different run"):  # same id and frame, another person's box
        pe.poses_from_rows(tracks, frame, track, kp, conf, moved)
    with pytest.raises(ValueError, match="different run"):  # an id the tracks do not have
        pe.poses_from_rows(tracks, np.r_[frame, 4], np.r_[track, 11], np.r_[kp, kp[:1]], np.r_[conf, conf[:1]])
    with pytest.raises(ValueError, match="different run"):  # a known id in a frame it has no box in
        pe.poses_from_rows(tracks, np.r_[frame, 8], np.r_[track, 7], np.r_[kp, kp[:1]], np.r_[conf, conf[:1]])
    with pytest.raises(ValueError, match="twice"):
        pe.poses_from_rows(tracks, np.r_[frame, 4], np.r_[track, 2], np.r_[kp, kp[:1]], np.r_[conf, conf[:1]])
    poses, rep = pe.poses_from_rows(tracks, [], [], np.zeros((0, 17, 2)), np.zeros((0, 17)))
    assert poses == {} and rep["share_of_track_frames_with_a_pose"] == 0 and rep["tracks_with_a_pose"] == 0
    # the poses move the ground point: ankles 10 px above the box bottom put the whole track on the ankle source
    T = 40; frames = np.arange(T); b = _track(np.tile([1.0, 6.0], (T, 1))); k = np.full((T, 17, 2), np.nan)
    k[:, params.L_AN] = [734.0, 690.0]; k[:, params.R_AN] = [746.0, 690.0]
    poses, _ = pe.poses_from_rows({1: (frames, b)}, frames[::-1], np.ones(T, int), k[::-1], np.ones((T, 17)), b[::-1])
    xy, src = params.court_positions(frames, b, {f: H for f in frames}, set(frames.tolist()), *poses[1])
    assert (src == params.GP_ANKLE).all() and np.allclose(xy, [1.0, 5.9])


def test_id_agreement_tells_the_same_run_from_one_with_other_ids():
    f = np.arange(10); a = np.tile([0.0, 0, 10, 20], (10, 1)); b = np.tile([100.0, 0, 110, 20], (10, 1))
    this = {1: (f, a), 2: (f, b), 3: (f[:5], a[:5] + 500)}
    same = pe.id_agreement(this, {1: (f, a), 2: (f, b)})
    assert same == {"ids": 2, "ids_in_both": 2, "frames": 20, "min_iou": 0.5, "share_of_frames_agreeing": 1.0}
    assert pe.id_agreement(this, {1: (f, b), 2: (f, a)})["share_of_frames_agreeing"] == 0.0  # the same boxes under swapped ids
    half = pe.id_agreement(this, {1: (f, np.r_[a[:5], b[5:]]), 9: (f, a)})  # id 1 right on 5 of 10 frames; id 9 unknown here: its 10 frames disagree
    assert half["share_of_frames_agreeing"] == 0.25 and half["frames"] == 20 and half["ids_in_both"] == 1
    assert pe.id_agreement(this, {1: (f, np.r_[a[:5], b[5:]]), 9: (f, a)}, ids=[1])["share_of_frames_agreeing"] == 0.5
    assert pe.id_agreement(this, {3: (f, np.tile(a[0] + 500, (10, 1)))})["share_of_frames_agreeing"] == 0.5  # this run has id 3 on 5 of the 10 frames
    # overlap: a box shifted by a third of its width has IoU 0.5 exactly (kept); shifted by half, 1/3 (not kept)
    third = a + [10 / 3, 0, 10 / 3, 0]; assert pe.id_agreement(this, {1: (f, a + [5.0, 0, 5.0, 0])})["share_of_frames_agreeing"] == 0.0
    assert pe.id_agreement(this, {1: (f, third)}, min_iou=0.49)["share_of_frames_agreeing"] == 1.0
    assert pe.id_agreement(this, {}, ids=[1, 2]) == {"ids": 2, "ids_in_both": 0, "frames": 0, "min_iou": 0.5, "share_of_frames_agreeing": None}


def test_cluster_quantiles_and_share_outside_use_tracks_as_the_unit():
    same = [np.arange(101.0)] * 6  # six identical tracks: every redraw is the same pool, so the interval has no width
    q = pe.cluster_quantiles(same, (5, 50, 100), draws=50)
    assert q == {"p5": 5.0, "p50": 50.0, "p100": 100.0, "interval_95": {"p5": [5.0, 5.0], "p50": [50.0, 50.0], "p100": [100.0, 100.0]}, "frames": 606, "tracks": 6}
    # ten tracks, each constant at 0 or at 10, 1000 frames each: the pooled median sits between the two kinds, and although
    # there are 10,000 frames the interval spans both values, because a redraw of ten TRACKS is often mostly one kind
    two = [np.full(1000, 0.0)] * 5 + [np.full(1000, 10.0)] * 5
    q = pe.cluster_quantiles(two, (50,), draws=400, seed=1)
    assert q["p50"] == 5.0 and q["interval_95"]["p50"] == [0.0, 10.0] and q["frames"] == 10000 and q["tracks"] == 10
    nan = pe.cluster_quantiles([np.array([np.nan, 1.0, 3.0]), np.full(4, np.nan), np.array([])], (50,))
    assert nan["p50"] == 2.0 and nan["frames"] == 2 and nan["tracks"] == 1 and nan["interval_95"]["p50"] == [2.0, 2.0]
    assert pe.cluster_quantiles([], (50,)) is None and pe.cluster_quantiles([np.full(3, np.nan)], (50,)) is None
    assert pe.cluster_quantiles(two, (50,), seed=3) == pe.cluster_quantiles(two, (50,), seed=3)
    # share beyond a stated limit: 30 of 600 frames above 10, all of them in one of the six tracks
    t = [np.r_[np.zeros(70), np.full(30, 11.0)]] + [np.zeros(100)] * 5
    s = pe.share_outside(t, high=10.0, draws=400, seed=0)
    assert s["share"] == 0.05 and s["frames"] == 600 and s["tracks"] == 6 and s["low"] is None and s["high"] == 10.0
    assert s["interval_95"][0] == 0.0 and 0.1 <= s["interval_95"][1] <= 0.2  # the bad track drawn 0 to 3 or 4 times of 6
    assert pe.share_outside(t, high=11.0)["share"] == 0.0 and pe.share_outside(t, low=0.0)["share"] == 0.0  # strict bounds
    both = pe.share_outside([np.array([-1.0, 0.0, 0.5, 1.0, 2.0, np.nan])], low=0.0, high=1.0)
    assert both["share"] == 0.4 and both["frames"] == 5 and both["interval_95"] == [0.4, 0.4]
    assert pe.share_outside([], high=1.0) is None and pe.share_outside(t)["share"] == 0.0


def test_ground_point_split_counts_frames_and_tracks_by_source():
    T = 100; frames = np.arange(T); b = _track(np.tile([0.0, 5.0], (T, 1))); ones = np.ones((T, 17))
    def kp(good):
        k = np.full((T, 17, 2), np.nan); k[good, params.L_AN] = [634.0, 590.0]; k[good, params.R_AN] = [646.0, 590.0]
        return k
    all_, some = np.ones(T, bool), frames < 40
    low = ones.copy(); low[:, params.L_AN] = 0.2  # a pose on every frame whose left ankle is never confident
    tracks = {1: (frames, b), 2: (frames, b), 3: (frames, b), 4: (frames, b)}
    poses = {1: (kp(all_), ones), 2: (kp(some), ones), 3: (kp(all_), low)}  # track 4 has no pose at all
    s = pe.ground_point_split(tracks, poses)
    assert s["frames"] == 400 and s["frames_by_source"] == {"ankle": 140, "box_with_ankle_offset": 60, "box": 200}
    assert (s["ankle"], s["box_with_ankle_offset"], s["box"]) == (0.35, 0.15, 0.5) and s["tracks"] == 4
    assert s["tracks_by_sources_used"] == {"ankle_only": 1, "ankle_and_box_with_offset": 1, "box_with_offset_only": 0, "box_only": 2}
    reg = pe.ground_point_split(tracks, poses, reg_ok=set(range(50, 100)))  # only frames 50 to 99 count: track 2 has no ankle frame left there
    assert reg["frames"] == 200 and reg["frames_by_source"] == {"ankle": 50, "box_with_ankle_offset": 50, "box": 100}
    assert reg["tracks_by_sources_used"] == {"ankle_only": 1, "ankle_and_box_with_offset": 0, "box_with_offset_only": 1, "box_only": 2}
    none = pe.ground_point_split(tracks, poses, reg_ok=set())
    assert none["frames"] == 0 and none["ankle"] is None and none["tracks"] == 0
    assert pe.ground_point_split(tracks)["frames_by_source"] == {"ankle": 0, "box_with_ankle_offset": 0, "box": 400}


def test_error_cards_put_the_clean_path_on_the_ankles_when_poses_are_given():
    """12 standing people whose ankles are 20 px (0.2 m along the court) above the box bottom: with the poses the clean
    value of y is the ankle's, 0.2 m short of the box's, and a track without a pose keeps its box path."""
    T = 90; tracks, Hs, ok = _world(T); poses = {}
    for t, (frames, b) in tracks.items():
        if t == 12:
            continue
        k = np.full((T, 17, 2), np.nan); cx = (b[:, 0] + b[:, 2]) / 2
        k[:, params.L_AN] = np.stack([cx - 6, b[:, 3] - 20], 1); k[:, params.R_AN] = np.stack([cx + 6, b[:, 3] - 20], 1); poses[t] = (k, np.ones((T, 17)))
    zero = [np.zeros((100, 2))]
    box = pe.error_cards(tracks, Hs, ok, zero, "G30", draws=2); ank = pe.error_cards(tracks, Hs, ok, zero, "G30", draws=2, poses=poses)
    assert box["y_m__mean"]["typical"] == 7.0 and ank["y_m__mean"]["typical"] == 6.8 and ank["x_m__mean"]["typical"] == box["x_m__mean"]["typical"]
    # rows of four at y = 4, 7, 10: spread sqrt(6); with poses 3.8 x 4, 6.8 x 4, 9.8 x 3 and track 12 still at 10.0 on its box path: 2.4704
    assert abs(box["y_m__mean"]["track_sd"] - np.sqrt(6)) < 0.001 and abs(ank["y_m__mean"]["track_sd"] - 2.4704) < 0.001
    assert ank["y_m__mean"]["error"] == 0 and ank["y_m__mean"]["n"] == 12
    blocks = [np.random.default_rng(3).normal(0, 0.01, (800, 2))]
    a = pe.error_cards(tracks, Hs, ok, blocks, "G30", draws=20, seed=2, poses=poses)["x_m__mean"]; b = pe.error_cards(tracks, Hs, ok, blocks, "G30", draws=20, seed=2)["x_m__mean"]
    assert a["error"] == b["error"] > 0  # the same jitter on a path moved along the court: the error across it is unchanged


def test_standing_check_gives_an_interval_over_segments():
    tracks, Hs, ok = _world(T=200, n=8, jitter_px=1.8, seed=4)
    chk = pe.standing_check(pe.still_segments(tracks, Hs, ok, "G30"), Hs, ok, draws=20, seed=0)
    iv = chk["interval_95"]
    assert iv["ratio"][0] <= chk["ratio"] <= iv["ratio"][1] and iv["observed_p95_mps"][0] <= chk["observed_p95_mps"] <= iv["observed_p95_mps"][1]
    assert iv["ratio"][1] - iv["ratio"][0] < 0.3 and "segments" in iv["how"]  # eight alike segments: a narrow interval


def test_the_tool_reads_an_npz_cache_and_refuses_keypoints_and_teams_of_another_run(tmp_path):
    """End to end on a synthetic clip: tools/vision/params_run.py with an npz keypoint cache writes the aggregates; the
    same cache against tracks with other boxes, and team labels made on other tracks, stop the run."""
    import json, subprocess, sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]; T = 90; tracks, Hs, ok = _world(T, n=12, jitter_px=0.5, seed=2)
    rows = [[int(f), t, [float(v) for v in b], 0.9] for t, (fr, bx) in tracks.items() for f, b in zip(fr, bx)]
    (tmp_path / "tracks.json").write_text(json.dumps({"tracks": rows}))
    np.save(tmp_path / "H.npy", np.stack([H] * T)); (tmp_path / "rows.json").write_text(json.dumps({"rows": [[f, "flow"] for f in range(T)]}))
    fr = np.array([r[0] for r in rows]); tr = np.array([r[1] for r in rows]); bx = np.array([r[2] for r in rows]); kp = np.full((len(rows), 17, 2), np.nan)
    cx = (bx[:, 0] + bx[:, 2]) / 2
    for j, (dx, up) in {params.L_SH: (-8, 150), params.R_SH: (8, 150), params.L_HIP: (-6, 90), params.R_HIP: (6, 90), params.L_KN: (-6, 50), params.R_KN: (6, 50),
                        params.L_AN: (-6, 10), params.R_AN: (6, 10), params.L_EL: (-10, 120), params.R_EL: (10, 120), params.L_WR: (-10, 95), params.R_WR: (10, 95)}.items():
        kp[:, j] = np.stack([cx + dx, bx[:, 3] - up], 1)
    np.savez(tmp_path / "kp.npz", frame=fr, track=tr, kp=np.nan_to_num(kp), conf=np.ones((len(rows), 17)), box=bx)
    base = [sys.executable, str(root / "tools/vision/params_run.py"), "--H", str(tmp_path / "H.npy"), "--H-rows", str(tmp_path / "rows.json"), "--kp", str(tmp_path / "kp.npz")]
    run = lambda *more: subprocess.run(base + list(more), capture_output=True, text=True, env={"PYTHONPATH": str(root / "src")})
    r = run("--tracks", str(tmp_path / "tracks.json"), "--out", str(tmp_path / "out"), "--agg", str(tmp_path / "agg.json"))
    assert r.returncode == 0, r.stderr
    agg = json.loads((tmp_path / "agg.json").read_text())
    assert agg["poses"]["share_of_track_frames_with_a_pose"] == 1.0 and agg["poses"]["tracks_with_a_pose"] == 12 and agg["tracks"] == 12 and agg["track_frames"] == 12 * T
    assert agg["ground_point_share_of_all_track_frames"]["frames_by_source"] == {"ankle": 12 * T, "box_with_ankle_offset": 0, "box": 0}
    assert agg["ground_point_share_of_registered_frames"]["ankle"] == 1.0 and agg["teams"]["used"] is False and agg["counts"]["measured"] == 0
    assert agg["mean_share_of_tracks_with_a_value_by_group"]["pose"] == 1.0 and agg["mean_share_of_tracks_with_a_value_by_group"]["team"] == 0.0
    knee = agg["plausibility"]["knee_l_deg"]  # hip, knee and ankle on one vertical line: a straight leg
    assert knee["p50"] == 180.0 and knee["tracks"] == 12 and knee["frames"] == 12 * T and knee["interval_95"]["p50"] == [180.0, 180.0]
    assert abs(agg["plausibility"]["crouch_ratio"]["p50"] - 80 / 140) < 0.01 and agg["outside_stated_limits"]["crouch_ratio"]["share"] == 0.0
    assert agg["plausibility"]["nearest_player_m"]["p50"] == 3.0 and agg["outside_stated_limits"]["speed_mps"]["share"] == 0.0
    assert agg["plausibility"]["hands_up_share_of_frames"] == {"0": 1.0, "1": 0.0, "2": 0.0}
    # the same keypoints against a run whose ids sit on other boxes
    other = [[f, t, [b[0] + 200, b[1], b[2] + 200, b[3]], s] for f, t, b, s in rows]; (tmp_path / "other.json").write_text(json.dumps({"tracks": other}))
    r = run("--tracks", str(tmp_path / "other.json"), "--out", str(tmp_path / "out2"))
    assert r.returncode != 0 and "different run" in r.stderr
    (tmp_path / "teams.json").write_text(json.dumps({str(t): {"team": "team_a" if t % 2 else "team_b", "margin": 0.8} for t in tracks}))
    r = run("--tracks", str(tmp_path / "tracks.json"), "--out", str(tmp_path / "out3"), "--teams", str(tmp_path / "teams.json"), "--teams-tracks", str(tmp_path / "other.json"))
    assert r.returncode != 0 and "labels of another run are not used" in r.stderr
    r = run("--tracks", str(tmp_path / "tracks.json"), "--out", str(tmp_path / "out4"), "--agg", str(tmp_path / "agg4.json"), "--teams", str(tmp_path / "teams.json"), "--teams-tracks", str(tmp_path / "tracks.json"))
    assert r.returncode == 0, r.stderr
    agg = json.loads((tmp_path / "agg4.json").read_text())
    assert agg["teams"]["tracks_with_a_team"] == 12 and agg["plausibility"]["nearest_opponent_m"]["p50"] == 3.0
    assert agg["teams"]["tracks_with_a_team_and_margin_under_0.3"] == 0 and agg["mean_share_of_tracks_with_a_value_by_group"]["team"] > 0.5
    (tmp_path / "teams_bad.json").write_text(json.dumps({"1": "team_a", "99": "team_b"}))  # id 99 is no track of this run
    r = run("--tracks", str(tmp_path / "tracks.json"), "--out", str(tmp_path / "out5"), "--teams", str(tmp_path / "teams_bad.json"))
    assert r.returncode != 0 and "1 of 2 labelled ids are not in --tracks" in r.stderr


def test_near_change_and_gap_spanning_known_answers():
    ch = np.zeros(9, bool); ch[4] = True  # ten samples, one change between sample 4 and sample 5
    assert pe.near_change(ch, 0).sum() == 0  # a window of one sample holds no pair
    assert pe.near_change(ch, 1).tolist() == [False] * 4 + [True, True] + [False] * 4
    assert pe.near_change(ch, 3).tolist() == [False] * 2 + [True] * 6 + [False] * 2
    assert pe.near_change(ch, 50).all() and not pe.near_change(np.zeros(9, bool), 50).any()  # the window is cut at the ends
    assert pe.near_change([], 5).tolist() == [False]  # a single sample
    frames = np.r_[np.arange(10), np.arange(12, 20), np.arange(40, 50)]  # holes of 2 frames (after index 9) and of 20 (after index 17)
    assert np.flatnonzero(pe.gap_spanning(frames, 2)).tolist() == [8, 9, 10, 11, 16, 17, 18, 19]
    assert np.flatnonzero(pe.gap_spanning(frames, 2, min_missing=2)).tolist() == [8, 9, 10, 11, 16, 17, 18, 19]
    assert np.flatnonzero(pe.gap_spanning(frames, 2, min_missing=3)).tolist() == [16, 17, 18, 19]
    assert not pe.gap_spanning(frames, 2, min_missing=21).any() and not pe.gap_spanning(np.arange(30), 12).any()


def test_a_revived_track_reads_speed_only_where_gap_spanning_says_so():
    """Someone stands still, the track is lost for 30 frames and revived on a person 12 m away. Whatever speed the
    catalogue reads for this track can only come from the hole: every frame gap_spanning leaves unmarked reads zero."""
    xy = np.r_[np.tile([0.0, 4.0], (60, 1)), np.tile([0.0, 16.0], (60, 1))]; frames = np.r_[np.arange(60), np.arange(90, 150)]
    Hs = {f: H for f in range(150)}
    sp = params.court_signals(frames, _track(xy), Hs, set(range(150)))["speed_mps"]; fin = np.isfinite(sp)
    span = pe.gap_spanning(frames, 15 // 2 + 5)
    assert span.sum() == 24 and fin[~span].sum() > 60 and np.allclose(sp[fin & ~span], 0.0, atol=1e-9)
    assert (sp[fin] > 10.0).sum() in (0, 6)  # 6 today (three either side, 12 to 16.8 m/s): the 0.5 s average runs over array indexes, across the hole


def test_pool_summary_gives_the_spread_between_segments():
    seg = lambda a, n: dict(res=np.full((n, 2), a), res_m=np.full((n, 2), 10 * a), src=np.full(n, params.GP_ANKLE))
    s = pe.pool_summary([seg(0.01, 80), seg(0.03, 200)])["spread_between_segments"]  # sizes 1 : 3 -> sd / mean = 1 / 2
    assert s["box_heights"] == 0.5 and s["court_m"] == 0.5
    assert pe.pool_summary([seg(0.02, 80)])["spread_between_segments"]["box_heights"] is None  # one segment has no spread
    assert pe.pool_summary([seg(0.0, 80), seg(0.0, 90)])["spread_between_segments"]["court_m"] is None


def test_edge_inputs_do_not_crash_or_invent_numbers():
    assert pe.cluster_quantiles([]) is None and pe.cluster_quantiles([np.array([np.nan, np.nan]), np.array([])]) is None
    assert pe.share_outside([np.array([np.nan])], 0.0, 1.0) is None
    s = pe.share_outside([np.array([1.0, 2.0, 3.0])])  # no bound given: nothing can lie outside
    assert s["share"] == 0.0 and s["interval_95"] == [0.0, 0.0]
    box = np.array([[0.0, 0, 10, 20]])
    a = pe.id_agreement({1: (np.array([0]), box)}, {1: (np.array([0]), box)}, ids=[7])  # the labelled id is in neither run
    assert a["share_of_frames_agreeing"] is None and a["frames"] == 0
    flat = np.array([[5.0, 5, 5, 5]])  # a box without area overlaps nothing, itself included
    assert pe.id_agreement({1: (np.array([0]), flat)}, {1: (np.array([0]), flat)})["share_of_frames_agreeing"] == 0.0
    poses, rep = pe.poses_from_rows({1: (np.arange(3), np.tile(box, (3, 1)))}, np.zeros(0, int), np.zeros(0, int), np.zeros((0, 17, 2)), np.zeros((0, 17)), np.zeros((0, 4)))
    assert poses == {} and rep["share_of_track_frames_with_a_pose"] == 0.0 and rep["tracks_with_a_pose"] == 0
    g = pe.ground_point_split({1: (np.arange(3), np.tile(box, (3, 1)))}, None, reg_ok=set())  # no registered frame at all
    assert g["frames"] == 0 and g["ankle"] is None and g["tracks"] == 0
    tracks, Hs, ok = _world(T=120, n=1, jitter_px=1.0, seed=3)
    chk = pe.standing_check(pe.still_segments(tracks, Hs, ok, "G30"), Hs, ok, draws=5)  # one segment: no others to predict it from
    assert chk["segments"] == 1 and chk["ratio"] is None and chk["predicted_p95_mps"] is None


def test_the_tool_counts_the_speed_frames_that_span_a_hole_and_refuses_an_npz_without_boxes(tmp_path):
    import json, subprocess, sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]; T = 150; tracks, Hs, ok = _world(T, n=12)
    fr = np.r_[np.arange(60), np.arange(90, T)]; xy = np.r_[np.tile([-4.5, 4.0], (60, 1)), np.tile([-4.5, 16.0], (60, 1))]
    tracks[1] = (fr, _track(xy))  # lost for 30 frames and revived 12 m away; the other eleven stand still without a hole
    rows = [[int(f), t, [float(v) for v in b], 0.9] for t, (f_, bx) in tracks.items() for f, b in zip(f_, bx)]
    (tmp_path / "tracks.json").write_text(json.dumps({"tracks": rows}))
    np.save(tmp_path / "H.npy", np.stack([H] * T)); (tmp_path / "rows.json").write_text(json.dumps({"rows": [[f, "flow"] for f in range(T)]}))
    base = [sys.executable, str(root / "tools/vision/params_run.py"), "--tracks", str(tmp_path / "tracks.json"), "--H", str(tmp_path / "H.npy"), "--H-rows", str(tmp_path / "rows.json")]
    run = lambda *more: subprocess.run(base + list(more), capture_output=True, text=True, env={"PYTHONPATH": str(root / "src")})
    r = run("--out", str(tmp_path / "out"), "--agg", str(tmp_path / "agg.json"))
    assert r.returncode == 0, r.stderr
    h = json.loads((tmp_path / "agg.json").read_text())["speed_and_holes_in_tracks"]; fast = h["frames_over_10_mps"]
    assert h["tracks"] == 12 and h["tracks_with_a_hole"] == 1 and h["window_half_samples"] == 12
    n = 11 * (T - 24) + (120 - 24 - 10)  # frames with a speed: all but 12 at each end of a track, and the 10 whose difference straddles the hole
    assert h["speed_frames"] == n and h["share_of_speed_frames"]["spanning_a_hole"] == round(14 / n, 4)
    assert h["share_of_speed_frames"]["spanning_a_hole_of_15_or_more_frames"] == round(14 / n, 4) and h["share_of_speed_frames"]["near_a_change_of_ground_point_source"] == 0.0
    assert fast["frames"] in (0, 6) and fast["spanning_a_hole"] == fast["frames"] == fast["spanning_a_hole_of_15_or_more_frames"] and fast["tracks"] == (fast["frames"] > 0)
    assert h["speed_mps_of_frames_spanning_no_hole"]["p100"] == 0.0 and h["over_10_mps_among_frames_spanning_no_hole"]["share"] == 0.0
    n_rows = len(rows); np.savez(tmp_path / "kp.npz", frame=[r[0] for r in rows], track=[r[1] for r in rows], kp=np.zeros((n_rows, 17, 2)), conf=np.ones((n_rows, 17)))
    r = run("--out", str(tmp_path / "out2"), "--kp", str(tmp_path / "kp.npz"))
    assert r.returncode != 0 and "no 'box' array" in r.stderr
