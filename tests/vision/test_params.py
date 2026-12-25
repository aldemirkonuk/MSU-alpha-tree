import json
from pathlib import Path

import numpy as np
import pytest

from msu_alpha.vision import court, params

RESULTS = Path(__file__).resolve().parents[2] / "results" / "vision"


def test_catalogue_is_unique_described_and_tiered():
    cat = params.catalogue(); names = [c["name"] for c in cat]
    assert len(cat) == sum(len(params.stats_for(s[0])) for s in params.SIGNALS) >= 400
    assert len(set(names)) == len(names)
    assert all(c["unit"] and c["definition"] and c["needs"] for c in cat)
    assert len({s[0] for s in params.SIGNALS}) == len(params.SIGNALS)
    assert {c["tier"] for c in cat} == {"computable"} == {params.TIER} and params.TIERS[0] == "computable" and len(params.TIERS) == 5
    assert not any("head" in n or "nose" in n for n in names) and not hasattr(params, "NOSE")


def test_only_the_last_two_tiers_feed_analytics():
    assert [params.feeds_analytics(t) for t in params.TIERS] == [False, False, False, True, True]
    with pytest.raises(ValueError):
        params.feeds_analytics("simulated")


def test_summary_whitelist_drops_exact_repeats():
    every = [st for st, *_ in params.STATS]
    assert "range_p10_p90" not in every  # p90 and p10 are both kept
    for s, *_ in params.SIGNALS:
        kept = params.stats_for(s)
        assert kept == ("mean",) if s in params.FLAG_SIGNALS else ("abs_mean" in kept) == (s in params.SIGNED_SIGNALS) and set(every) - {"abs_mean"} <= set(kept)
    assert params.FLAG_SIGNALS | params.SIGNED_SIGNALS <= {s[0] for s in params.SIGNALS}
    assert "abs_mean" not in params.stats_for("speed_mps") and "abs_mean" in params.stats_for("accel_mps2") and params.stats_for("standing") == ("mean",)
    out = params.summarise({"speed_mps": np.linspace(0, 3, 40), "standing": np.r_[np.ones(10), np.zeros(30)], "accel_mps2": np.r_[-np.ones(20), np.ones(20)]})
    assert set(out) == {c["name"] for c in params.catalogue()}
    assert out["standing__mean"] == 0.25 and out["accel_mps2__mean"] == 0 and out["accel_mps2__abs_mean"] == 1 and out["speed_mps__max"] == 3


def test_three_counts():
    n = len(params.catalogue())
    assert params.counts() == {"defined": n, "measured": 0, "resolved": 0}
    cards = {"x_m__mean": {"error": 0.1}, "y_m__mean": {"error": "unmeasurable"}, "speed_mps__p90": {"error": 0.2, "resolved": True},
             "box_height_px__mean": {"error": "unmeasurable", "resolved": True}, "not_a_parameter": {"error": 1.0, "resolved": True}}
    assert params.counts(cards) == {"defined": n, "measured": 2, "resolved": 1}


def test_counts_take_only_finite_numbers_as_measured():
    """Reviewer's test: a flag, a nan or a missing error is not a measurement, whatever the card claims about resolved."""
    cards = {"x_m__mean": {"error": True, "resolved": True}, "y_m__mean": {"error": float("nan"), "resolved": True}, "speed_mps__mean": {"error": None},
             "speed_mps__max": {}, "x_m__std": {"error": 0, "resolved": 1}, "y_m__std": {"error": np.float64(0.2), "resolved": True}}
    assert params.counts(cards) == {"defined": len(params.catalogue()), "measured": 2, "resolved": 1}  # resolved must be True itself, not 1


def test_dropped_abs_mean_is_documented_where_a_signal_can_be_negative():
    """Reviewer's test: abs_mean is not an exact copy of mean on the three court signals that go negative out of bounds or
    behind the rim line; the catalogue text must say so instead of calling every dropped summary a repeat."""
    frames, boxes, Hs, ok = _walker(2.0, T=120)
    out_of_bounds = boxes + [750.0, 0.0, 750.0, 0.0]  # x = 8.5 m: beyond the sideline (7.62 m), inside the 1.5 m margin
    S = params.court_signals(frames, out_of_bounds, Hs, ok)
    assert np.nanmax(S["dist_sideline_m"]) < 0 and "abs_mean" not in params.stats_for("dist_sideline_m")
    md = params.markdown()
    assert "exact function" not in md and all(f"`{s}`" in md.split("Summaries:")[1].split("\n")[0] for s in ("y_m", "dist_sideline_m", "dist_baseline_m"))


def test_short_tracks_give_nan_instead_of_an_error():
    """Reviewer's test: a track shorter than a smoothing window (31 frames) used to raise inside the moving average."""
    H = np.array([[100.0, 0, 640], [0, 100.0, 100], [0, 0, 1]])
    for T in (1, 8, 14, 20, 30):
        frames = np.arange(T); boxes = np.tile([600.0, 300.0, 640.0, 480.0], (T, 1))
        S = params.court_signals(frames, boxes, {f: H for f in frames}, set(frames.tolist()), {"_own": 1, **{f: (np.array([1, 2]), np.array([[0.0, 3.8], [1.0, 3.8]])) for f in frames}}, teams={1: "team_a", 2: "team_b"})
        assert set(S) == {s for s, g, *_ in params.SIGNALS if g in ("box", "court", "relation", "team")} and all(len(v) == T for v in S.values())
        assert np.isfinite(S["box_height_px"]).all() and np.isnan(S["accel_mps2"]).all() and (T >= 15 or np.isnan(S["x_m"]).all())
        P = params.pose_signals(frames, np.random.default_rng(T).uniform(0, 200, (T, 17, 2)), np.ones((T, 17)))
        assert all(len(v) == T for v in P.values())
        assert all(v is None for k, v in params.summarise(S | P).items() if T < params.MIN_SAMPLES)
    assert np.isnan(params._smooth(np.arange(8.0), 9)).all() and np.allclose(params._smooth(np.arange(9.0), 9)[4], 4.0)
    for empty in (params.ground_point(np.zeros((0, 4))), params.ground_point(np.zeros((0, 4)), np.zeros((0, 17, 2)), np.zeros((0, 17))),
                  params.court_positions(np.zeros(0, int), np.zeros((0, 4)), {}, set())):
        assert empty[0].shape == (0, 2) and empty[1].shape == (0,)


def test_court_position_through_a_perspective_view():
    """Reviewer's test: a real camera view is projective, not the 1 px = 1 cm map of the other tests. Feet placed at the
    image of known court points come back as those points, and ankles on a nearer court point move the position there."""
    H = np.array([[60.0, -25.0, 640.0], [4.0, 18.0, 250.0], [0.0, 0.012, 1.0]])  # court m -> px with a vanishing line
    T = 50; frames = np.arange(T); xy = np.stack([-3.0 + 0.1 * frames, 4.0 + 0.2 * frames], 1)
    foot = court.apply_h(H, xy); boxes = np.stack([foot[:, 0] - 15, foot[:, 1] - 120, foot[:, 0] + 15, foot[:, 1]], 1)
    Hs = {f: H for f in frames}; ok = set(frames.tolist())
    got, src = params.court_positions(frames, boxes, Hs, ok)
    assert np.allclose(got, xy, atol=1e-9) and (src == params.GP_BOX).all()
    ankle = court.apply_h(H, xy + [0.0, 0.5]); kp = np.full((T, 17, 2), np.nan)  # ankles seen half a metre farther along the court
    kp[:, params.L_AN] = ankle - [6.0, 0.0]; kp[:, params.R_AN] = ankle + [6.0, 0.0]
    got, src = params.court_positions(frames, boxes, Hs, ok, kp, np.ones((T, 17)))
    assert np.allclose(got, xy + [0.0, 0.5], atol=1e-9) and (src == params.GP_ANKLE).all()
    S = params.court_signals(frames, boxes, Hs, ok)
    assert abs(np.nanmedian(S["speed_mps"]) - np.hypot(0.1, 0.2) * params.FPS) < 1e-6


def test_ground_point_ignores_ankles_that_are_missing_or_unsure():
    """Reviewer's test: nan ankles with a high confidence, and a nan confidence, never count as ankles; one frame works."""
    boxes = np.tile([100.0, 50.0, 140.0, 250.0], (4, 1)); kp = _pose(boxes, dy=20.0); conf = np.ones((4, 17))
    kp[1, params.L_AN] = np.nan; conf[2, params.R_AN] = np.nan; conf[3, params.L_AN] = params.ANKLE_MIN_CONF  # exactly at the gate: passes
    gp, src = params.ground_point(boxes, kp, conf)
    assert src.tolist() == [params.GP_ANKLE, params.GP_BOX_OFFSET, params.GP_BOX_OFFSET, params.GP_ANKLE] and np.allclose(gp, [120.0, 230.0])
    gp, src = params.ground_point(boxes[:1], kp[:1])  # no confidences at all: finite ankles are taken as they are
    assert src.tolist() == [params.GP_ANKLE] and np.allclose(gp, [120.0, 230.0])
    gp, src = params.ground_point(boxes, np.full((4, 17, 2), np.nan), conf)
    assert (src == params.GP_BOX).all() and np.allclose(gp, [120.0, 250.0])


def _pose(boxes, dy=20.0, dx=0.0, half=8.0):
    """Poses whose ankles sit dy px above and dx px left of the box bottom centre, half px to either side."""
    kp = np.full((len(boxes), 17, 2), np.nan); cx = (boxes[:, 0] + boxes[:, 2]) / 2
    kp[:, params.L_AN] = np.stack([cx - dx - half, boxes[:, 3] - dy], 1); kp[:, params.R_AN] = np.stack([cx - dx + half, boxes[:, 3] - dy], 1)
    return kp


def test_ground_point_sources():
    boxes = np.tile([100.0, 50.0, 140.0, 250.0], (60, 1)); bottom = np.tile([120.0, 250.0], (60, 1))
    gp, src = params.ground_point(boxes)
    assert np.allclose(gp, bottom) and (src == params.GP_BOX).all()
    kp = _pose(boxes, dy=20.0, dx=4.0); conf = np.ones((60, 17)); conf[30:, params.R_AN] = 0.2
    gp, src = params.ground_point(boxes, kp, conf)
    assert (src[:30] == params.GP_ANKLE).all() and (src[30:] == params.GP_BOX_OFFSET).all()
    assert np.allclose(gp, [116.0, 230.0])  # the fallback lands where the ankles were: no jump when one ankle drops out
    gp, src = params.ground_point(boxes, kp, np.full((60, 17), 0.2))
    assert np.allclose(gp, bottom) and (src == params.GP_BOX).all()  # never both ankles: the box bottom alone


def test_ground_point_offset_follows_zoom_and_time():
    boxes = np.tile([100.0, 50.0, 140.0, 250.0], (200, 1)); boxes[100:] = [200.0, 100.0, 280.0, 500.0]  # box height 200, then 400
    kp = _pose(boxes, dy=20.0); kp[100:] = _pose(boxes[100:], dy=40.0); conf = np.ones((200, 17)); conf[90:110] = 0.0
    gp, src = params.ground_point(boxes, kp, conf)
    assert (src[90:110] == params.GP_BOX_OFFSET).all() and np.allclose(gp[90:100, 1], 230.0) and np.allclose(gp[100:110, 1], 460.0)  # 10% of the box height
    # the offset changes over time: a gap uses the ankle frames within the window, and the whole track when none is that close
    kp = _pose(boxes[:100], dy=20.0); kp[50:] = _pose(boxes[50:100], dy=60.0); conf = np.ones((100, 17)); conf[48:52] = 0.0
    frames = np.r_[np.arange(98), 900, 901]; conf[98:] = 0.0
    gp, _ = params.ground_point(boxes[:100], kp, conf, frames, window=5)
    assert np.allclose(gp[48:50, 1], 250.0 - 20.0) and np.allclose(gp[50:52, 1], 250.0 - 60.0)  # the nearer side of the change has more ankle frames in the window
    assert np.allclose(gp[98:, 1], 250.0 - np.median(np.r_[np.full(48, 20.0), np.full(46, 60.0)]))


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


def test_court_position_uses_the_ankles_when_poses_are_given():
    frames, boxes, Hs, ok = _walker(2.0)
    xy, src = params.court_positions(frames, boxes, Hs, ok)
    assert np.allclose(xy[:, 0], 1.0) and np.allclose(xy[:, 1], 2.0 + 2.0 * frames / params.FPS) and (src == params.GP_BOX).all()
    kp = _pose(boxes, dy=20.0); conf = np.ones((len(frames), 17))
    xy_a, src = params.court_positions(frames, boxes, Hs, ok, kp, conf)
    assert np.allclose(xy_a, xy - [0.0, 0.2]) and (src == params.GP_ANKLE).all()  # 20 px = 0.2 m nearer along the court
    S = params.court_signals(frames, boxes, Hs, ok, kp=kp, conf=conf)
    assert abs(np.nanmin(S["y_m"]) - np.nanmin(params.court_signals(frames, boxes, Hs, ok)["y_m"]) + 0.2) < 1e-9
    assert np.array_equal(S["box_foot_y_px"], boxes[:, 3])  # the box signals stay the box
    far = boxes + [5000.0, 0.0, 5000.0, 0.0]  # 50 m off the floor: a registration or box error, not a position
    assert np.isnan(params.court_positions(frames, far, Hs, ok)[0]).all()
    assert np.isnan(params.court_positions(frames, boxes, Hs, set(range(10)))[0][10:]).all()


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
            params.L_AN: (92, 260), params.R_AN: (108, 260), params.L_EL: (90, 140), params.R_EL: (110, 140), params.L_WR: (90, 180), params.R_WR: (110, 60)}
    for k, v in base.items():
        kp[:, k] = v
    S = params.pose_signals(np.arange(40), kp, np.ones((40, 17)))
    assert abs(np.nanmedian(S["knee_l_deg"]) - 180) < 1e-6 and np.nanmedian(S["hands_up"]) == 1
    assert np.nanmedian(S["wrist_r_above_shoulder"]) > 0 > np.nanmedian(S["wrist_l_above_shoulder"])
    assert abs(np.nanmedian(S["crouch_ratio"]) - 100 / 160) < 1e-6 and np.nanmax(np.abs(S["knee_l_rate_dps"][np.isfinite(S["knee_l_rate_dps"])])) < 1e-6
    out = params.summarise(S)
    assert out["knee_l_deg__median"] == 180 and out["x_m__mean"] is None


def test_face_keypoints_are_never_read():
    rng = np.random.default_rng(0); kp = rng.uniform(50, 300, (40, 17, 2)); conf = np.full((40, 17), 0.8)
    S = params.pose_signals(np.arange(40), kp, conf)
    kp2 = kp.copy(); kp2[:, :5] = np.nan; conf2 = conf.copy(); conf2[:, :5] = 0.0  # nose, eyes, ears gone
    S2 = params.pose_signals(np.arange(40), kp2, conf2)
    assert "head_offset_ratio" not in S and set(S) == {s for s, g, *_ in params.SIGNALS if g in ("pose", "pose_rate")}
    assert all(np.array_equal(S[k], S2[k], equal_nan=True) for k in S) and np.allclose(S2["pose_conf"], 0.8)


def test_team_signals():
    frames, boxes, Hs, ok = _walker(2.0)
    pos = lambda f: np.array([[1.0, 2.0 + 2.0 * f / params.FPS], [4.0, 2.0 + 2.0 * f / params.FPS], [1.0, 3.5 + 2.0 * f / params.FPS], [9.0, 0.0]])
    others = {int(f): (np.array([1, 2, 3, 4]), pos(f)) for f in frames}; others["_own"] = 1
    S = params.court_signals(frames, boxes, Hs, ok, others, teams={1: "team_a", 2: "team_a", 3: "team_b", 4: "other"})
    assert abs(np.nanmedian(S["nearest_opponent_m"]) - 1.5) < 0.05 and abs(np.nanmedian(S["nearest_teammate_m"]) - 3.0) < 0.05
    assert np.nanmax(S["opponents_within_2m"]) == 1 and np.nanmax(np.abs(S["closing_speed_nearest_opponent_mps"][np.isfinite(S["closing_speed_nearest_opponent_mps"])])) < 0.05
    S = params.court_signals(frames, boxes, Hs, ok, others, teams={1: "other", 2: "team_a", 3: "team_b"})
    assert np.isnan(S["nearest_opponent_m"]).all()


def test_markdown_states_the_counts_of_the_code():
    n = len(params.catalogue()); md = params.markdown()
    assert f"**{n} parameters per tracked player**" in md and f"| defined | {n} |" in md and "| measured | 0 |" in md and "| resolved | 0 |" in md
    assert f"{len(params.SIGNALS)} per-frame signals" in md and all(f"`{s}`" in md for s, *_ in params.SIGNALS)
    md = params.markdown(error={"cards": {"x_m__mean": {"error": 0.04}, "y_m__mean": {"error": "unmeasurable"}}, "draws": 50})
    assert "| measured | 1 |" in md and "0.04 m" in md and "unmeasurable" in md and "not a validation" in md


def test_published_catalogue_files_match_the_code():
    """results/vision/params_catalogue.md and the two G30 json files are generated; a hand edit or a stale run fails here."""
    run = json.loads((RESULTS / "params_catalogue_G30.json").read_text()); error = json.loads((RESULTS / "param_error_G30.json").read_text())
    cat = params.catalogue()
    assert run["counts"] == error["counts"] == params.counts(error["cards"]) and run["counts"]["defined"] == len(cat) == len(run["parameters"])
    assert [p["name"] for p in run["parameters"]] == [c["name"] for c in cat] == list(error["cards"])
    assert run["tiers"] == {"computable": len(cat)} and {c["tier"] for c in error["cards"].values()} == {"computable"}
    assert sum(run["parameters_by_group"].values()) == len(cat) and run["signals"] == len(params.SIGNALS)
    assert all(isinstance(c["error"], (int, float)) and {"n", "coverage", "tier"} <= set(c) or c["error"] == "unmeasurable" for c in error["cards"].values())
    assert (RESULTS / "params_catalogue.md").read_text() == params.markdown(run, error)
