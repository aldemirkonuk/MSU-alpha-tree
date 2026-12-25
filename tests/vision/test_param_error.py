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
