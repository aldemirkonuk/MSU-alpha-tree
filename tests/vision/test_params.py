import numpy as np
from msu_alpha.vision import court, params


def test_catalogue_is_large_unique_and_described():
    cat = params.catalogue(); names = [c["name"] for c in cat]
    assert len(cat) == len(params.SIGNALS) * len(params.STATS) >= 500
    assert len(set(names)) == len(names)
    assert all(c["unit"] and c["definition"] and c["needs"] for c in cat)
    assert len({s[0] for s in params.SIGNALS}) == len(params.SIGNALS)


def _walker(speed=3.0, T=90):
    """A player walking along the court at constant speed, seen through an identity-like homography (1 px = 1 cm)."""
    H = np.array([[100.0, 0, 640], [0, 100.0, 100], [0, 0, 1]])  # court m -> px
    frames = np.arange(T); y = 2.0 + speed * frames / params.FPS; x = np.full(T, 1.0)
    foot = court.apply_h(H, np.stack([x, y], 1))
    boxes = np.stack([foot[:, 0] - 20, foot[:, 1] - 180, foot[:, 0] + 20, foot[:, 1]], 1)
    return frames, boxes, {f: H for f in frames}, set(frames.tolist())


def test_constant_speed_and_positions():
    frames, boxes, Hs, ok = _walker(3.0, T=120)
    S = params.court_signals(frames, boxes, Hs, ok)
    v = S["speed_mps"][np.isfinite(S["speed_mps"])]
    assert len(v) > 60 and abs(np.median(v) - 3.0) < 0.05
    assert abs(np.nanmedian(S["x_m"]) - 1.0) < 1e-6 and np.nanmax(np.abs(S["accel_mps2"])) < 0.2
    assert np.nanmax(S["moving_fast"]) == 0 and np.nanmax(S["standing"]) == 0


def test_unregistered_frames_give_no_court_value_and_other_players_are_used():
    frames, boxes, Hs, ok = _walker(2.0)
    S = params.court_signals(frames, boxes, Hs, set(range(30)))
    assert np.isnan(S["x_m"][40:]).all() and np.isfinite(S["box_height_px"]).all()
    others = {int(f): (np.array([1, 2]), np.array([[1.0, 2.0 + 2.0 * f / params.FPS], [4.0, 2.0 + 2.0 * f / params.FPS]])) for f in frames}
    others["_own"] = 1
    S = params.court_signals(frames, boxes, Hs, ok, others)
    assert abs(np.nanmedian(S["nearest_player_m"]) - 3.0) < 0.05 and np.nanmax(S["players_within_2m"]) == 0 and np.nanmin(S["players_within_4m"]) == 1


def test_pose_signals_and_summary():
    kp = np.zeros((40, 17, 2))
    base = {params.L_SH: (90, 100), params.R_SH: (110, 100), params.L_HIP: (92, 160), params.R_HIP: (108, 160), params.L_KN: (92, 210), params.R_KN: (108, 210),
            params.L_AN: (92, 260), params.R_AN: (108, 260), params.L_EL: (90, 140), params.R_EL: (110, 140), params.L_WR: (90, 180), params.R_WR: (110, 60), params.NOSE: (100, 80)}
    for k, v in base.items():
        kp[:, k] = v
    S = params.pose_signals(np.arange(40), kp, np.ones((40, 17)))
    assert abs(np.nanmedian(S["knee_l_deg"]) - 180) < 1e-6 and np.nanmedian(S["hands_up"]) == 1
    assert np.nanmedian(S["wrist_r_above_shoulder"]) > 0 > np.nanmedian(S["wrist_l_above_shoulder"])
    assert abs(np.nanmedian(S["crouch_ratio"]) - 100 / 160) < 1e-6 and np.nanmax(np.abs(S["knee_l_rate_dps"][np.isfinite(S["knee_l_rate_dps"])])) < 1e-6
    out = params.summarise(S)
    assert out["knee_l_deg__median"] == 180 and out["x_m__mean"] is None


def test_team_signals():
    frames, boxes, Hs, ok = _walker(2.0)
    pos = lambda f: np.array([[1.0, 2.0 + 2.0 * f / params.FPS], [4.0, 2.0 + 2.0 * f / params.FPS], [1.0, 3.5 + 2.0 * f / params.FPS], [9.0, 0.0]])
    others = {int(f): (np.array([1, 2, 3, 4]), pos(f)) for f in frames}; others["_own"] = 1
    S = params.court_signals(frames, boxes, Hs, ok, others, teams={1: "team_a", 2: "team_a", 3: "team_b", 4: "other"})
    assert abs(np.nanmedian(S["nearest_opponent_m"]) - 1.5) < 0.05 and abs(np.nanmedian(S["nearest_teammate_m"]) - 3.0) < 0.05
    assert np.nanmax(S["opponents_within_2m"]) == 1 and np.nanmax(np.abs(S["closing_speed_nearest_opponent_mps"][np.isfinite(S["closing_speed_nearest_opponent_mps"])])) < 0.05
    S = params.court_signals(frames, boxes, Hs, ok, others, teams={1: "other", 2: "team_a", 3: "team_b"})
    assert np.isnan(S["nearest_opponent_m"]).all()
