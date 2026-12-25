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
    assert "has not been run" in md and "Guards against" not in md  # no test clip, no run: nothing is claimed about either
    met = {"standing_speed_confirmation": {"fit_game": "G30", "game": "G31", "segments": 5, "frames": 600, "predicted_p95_mps": 0.6, "observed_p95_mps": 0.5, "ratio": 1.2, "met": True, "interval_95": {"ratio": [0.9, 1.4]}}}
    md = params.markdown(error={"cards": {}}, confirm=met)
    assert "ratio 1.2" in md and "inside the 0.67 to 1.5" in md and "has not been run" not in md and "not that any speed is right" in md
    met["standing_speed_confirmation"] |= {"ratio": 1.9, "met": False}
    assert "outside the 0.67 to 1.5" in params.markdown(error={"cards": {}}, confirm=met)


def _standing(xy, frames):
    """Boxes of one person whose feet are at court point(s) xy (1 px = 1 cm, the homography of _walker) on the given frames."""
    foot = np.broadcast_to(np.asarray(xy, float), (len(frames), 2)) * 100.0 + [640.0, 100.0]
    return np.stack([foot[:, 0] - 20, foot[:, 1] - 180, foot[:, 0] + 20, foot[:, 1]], 1)


H_CM = np.array([[100.0, 0, 640], [0, 100.0, 100], [0, 0, 1]])


def test_runs_smoothing_and_differences_stay_inside_consecutive_frames():
    frames = np.r_[np.arange(10), np.arange(40, 50), 50, 51]
    assert params._run_ids(frames).tolist() == [0] * 10 + [1] * 12 and [(r.start, r.stop) for r in params._runs(frames)] == [(0, 10), (10, 22)]
    assert params._run_ids(frames, {45, 999}).tolist() == [0] * 10 + [1] * 5 + [2] * 7  # a break frame starts a new run
    assert [(r.start, r.stop) for r in params._runs(frames, {0, 45})] == [(0, 10), (10, 15), (15, 22)]  # a break at the first frame cuts nothing
    assert params._run_ids(np.array([7])).tolist() == [0] and params._runs(np.zeros(0, int)) == []
    x = np.r_[np.zeros(10), np.full(12, 100.0)]
    old = params._smooth(x, 5)  # without frame numbers the samples are taken as consecutive: the hole is averaged over
    assert old[8] == 20.0 and old[10] == 60.0
    new = params._smooth(x, 5, frames)
    assert np.isnan(new[[0, 1, 8, 9, 10, 11, 20, 21]]).all() and set(new[np.isfinite(new)]) == {0.0, 100.0}  # never a value between the two sides
    assert np.isfinite(new).sum() == 6 + 8 and np.isnan(params._smooth(x, 5, frames, {45})[13:17]).all()
    assert np.isnan(params._smooth(x, 13, frames)).all()  # no run is as long as the window
    r = params._rate(x, frames, lag=2)
    assert np.isnan(r[8:12]).all() and (r[np.isfinite(r)] == 0).all() and np.isfinite(r).sum() == 6 + 8  # no difference across the hole
    ramp = np.arange(22.0); r = params._rate(ramp, np.arange(22), fps=30.0, lag=2, breaks={11})
    assert np.isnan(r[9:13]).all() and np.allclose(r[np.isfinite(r)], 30.0) and np.isfinite(r).sum() == 22 - 4 - 4


def test_a_track_with_a_gap_gives_no_speed_across_the_gap():
    """Known answer: a person stands at y = 4 m for 90 frames, the id is lost for 30 frames and revived on a person standing
    12 m away. Nobody moved. Averaging positions over array indexes slid the position 12 m in half a second."""
    frames = np.r_[np.arange(90), np.arange(120, 210)]; boxes = _standing(np.r_[np.tile([1.0, 4.0], (90, 1)), np.tile([1.0, 16.0], (90, 1))], frames)
    Hs = {f: H_CM for f in range(210)}; ok = set(range(210))
    faked = np.hypot(*(params._rate(params._smooth(params.court_positions(frames, boxes, Hs, ok)[0][:, j], 15), frames, lag=5) for j in (0, 1)))
    assert np.nanmax(faked) > 15  # the fault this test guards against, reproduced with the index-based average
    others = {f: (np.array([1, 2]), np.array([[1.0, 4.0 if f < 105 else 16.0], [1.0, 10.0]])) for f in range(210)} | {"_own": 1}
    S = params.court_signals(frames, boxes, Hs, ok, others)
    v = S["speed_mps"]; fin = np.isfinite(v)
    assert fin.sum() == 2 * (90 - 24) and (v[fin] == 0).all() and np.isnan(v[90 - 12:90 + 12]).all()
    assert set(np.round(S["y_m"][np.isfinite(S["y_m"])], 9)) == {4.0, 16.0} and np.isnan(S["y_m"][83:97]).all()  # no position between the two people
    for k in ("accel_mps2", "accel_abs_mps2", "closing_speed_nearest_mps"):
        assert np.nanmax(np.abs(S[k])) < 1e-9 and np.isfinite(S[k]).any()
    assert np.nanmax(S["moving_fast"]) == 0 and np.nanmin(S["standing"]) == 1
    # a pose rate does not cross the hole either: the knee is straight before it and bent after it
    kp = np.zeros((180, 17, 2)); kp[:, params.L_HIP] = (0, 0); kp[:, params.L_KN] = (0, 50); kp[:90, params.L_AN] = (0, 100); kp[90:, params.L_AN] = (50, 50)
    P = params.pose_signals(frames, kp, np.ones((180, 17)))
    assert abs(np.nanmedian(P["knee_l_deg"][:90]) - 180) < 1e-6 and abs(np.nanmedian(P["knee_l_deg"][90:]) - 90) < 1e-6
    assert np.nanmax(np.abs(P["knee_l_rate_dps"])) < 1e-6 and np.isnan(P["knee_l_rate_dps"][85:95]).all() and np.isfinite(P["knee_l_rate_dps"]).sum() == 2 * (90 - 10)
    # the same people without a hole: one continuous track that really covers 12 m in a second does get its speed
    frames = np.arange(120); y = np.r_[np.full(45, 4.0), 4.0 + 12.0 * np.arange(30) / 30, np.full(45, 16.0)]
    S = params.court_signals(frames, _standing(np.stack([np.ones(120), y], 1), frames), Hs, ok)
    assert abs(np.nanmax(S["speed_mps"]) - 12.0) < 0.5


def test_a_new_registration_gives_no_speed_across_it():
    """Known answer: a person stands still; from frame 90 on the registration places the same image 6 m to the side."""
    frames = np.arange(180); boxes = _standing([1.0, 4.0], frames); shifted = H_CM.copy(); shifted[0, 2] += 600.0  # same image, court x 6 m less
    Hs = {f: H_CM if f < 90 else shifted for f in frames}; ok = set(frames.tolist())
    assert np.nanmax(params.court_signals(frames, boxes, Hs, ok)["speed_mps"]) > 10  # read as one floor map, the step is a sprint
    S = params.court_signals(frames, boxes, Hs, ok, breaks={90})
    v = S["speed_mps"]; assert np.isfinite(v).sum() == 2 * (90 - 24) and np.nanmax(v) < 1e-9 and np.isnan(v[78:102]).all()
    assert set(np.round(S["x_m"][np.isfinite(S["x_m"])], 9)) == {1.0, -5.0} and np.nanmax(np.abs(S["accel_abs_mps2"])) < 1e-9
    reg = params.Registered(ok, {90})  # the registered frames can carry the breaks themselves, for code that only passes reg_ok on
    R = params.court_signals(frames, boxes, Hs, reg)
    assert 5 in reg and 500 not in reg and len(reg) == 180 and reg.breaks == {90} and all(np.array_equal(S[k], R[k], equal_nan=True) for k in S)
    assert np.nanmax(params.court_signals(frames, boxes, Hs, reg, breaks=set())["speed_mps"]) > 10  # an explicit argument wins


def test_turn_rate_invents_no_heading_where_there_is_no_velocity():
    """Known answers: a player running straight turns at 0 deg/s on every sample that has a turn rate, with or without a
    hole in the track; one running a circle of radius 3 m at 3 m/s turns at 3 / 3 rad/s = 57.3 deg/s. Before, a sample
    without velocity was given heading 0, and the first and last 5 speed samples of every run read over 500 deg/s."""
    Hs = {f: H_CM for f in range(400)}; ok = set(range(400)); t = lambda fr: fr / 30.0
    for frames in (np.arange(120), np.r_[np.arange(100), np.arange(130, 230)]):
        xy = np.stack([4.0 - 2.0 * t(frames) % 8.0, 5.0 + 0.3 * t(frames)], 1)  # heading about 171 degrees, next to the +-180 seam
        if len(frames) > 120:
            xy = np.stack([4.0 - 2.0 * t(np.arange(len(frames))), 5.0 + 0.3 * t(np.arange(len(frames)))], 1)  # the revived id runs on from where it was lost
        S = params.court_signals(frames, _standing(xy, frames), Hs, ok); tr = S["turn_rate_dps"]
        runs = len(params._runs(frames))
        assert np.isfinite(tr).sum() == len(frames) - runs * 2 * (7 + 5 + 5) and np.nanmax(np.abs(tr)) < 1e-6  # 7 smoothing, 5 speed, 5 turn samples at each run end
        assert np.isfinite(S["speed_mps"]).sum() == len(frames) - runs * 2 * (7 + 5) and abs(np.nanmedian(S["speed_mps"]) - np.hypot(2.0, 0.3)) < 1e-6
    frames = np.arange(300); a = t(frames) * 1.0  # 1 rad/s, crossing the +-180 seam more than once
    S = params.court_signals(frames, _standing(np.stack([3.0 * np.cos(a), 14.0 + 3.0 * np.sin(a)], 1), frames), Hs, ok); tr = S["turn_rate_dps"]
    assert np.isfinite(tr).sum() == 300 - 2 * 17 and np.allclose(tr[np.isfinite(tr)], np.degrees(1.0), atol=0.5)
    assert np.isnan(params.court_signals(frames, _standing([1.0, 4.0], frames), Hs, ok)["turn_rate_dps"]).all()  # standing: no direction of travel
    # the function itself: one sample without velocity blanks the 2 * lag + 1 samples that would read it, and nothing else
    vx = np.ones(30); vy = np.zeros(30); vx[15] = np.nan
    r = params._turn_rate(vx, vy, np.arange(30), lag=5)
    assert np.isnan(r[:5]).all() and np.isnan(r[10:21]).all() and np.isnan(r[25:]).all() and (r[5:10] == 0).all() and (r[21:25] == 0).all()
    r = params._turn_rate(np.ones(30), np.zeros(30), np.arange(30), lag=5, breaks={15})
    assert np.isnan(r[10:20]).all() and (r[5:10] == 0).all() and (r[20:25] == 0).all()  # samples 10..19 would difference across the break
    assert np.isnan(params._turn_rate(np.ones(10), np.zeros(10), np.arange(10), lag=5)).all()


def test_the_breaks_cannot_be_lost_on_the_way_to_court_signals():
    """Attempts to get a speed across a new registration past the guard: set operations on the registered frames, the
    error replay of param_error (which only passes reg_ok on), a break that falls where the track or the registration
    has a hole, and a break frame the track does not have."""
    from msu_alpha.vision import param_error as pe
    frames = np.arange(180); boxes = _standing([1.0, 4.0], frames); shifted = H_CM.copy(); shifted[0, 2] += 600.0
    Hs = {f: H_CM if f < 90 else shifted for f in range(180)}; reg = params.Registered(range(180), {90})
    for same in (reg.copy(), reg | {500}, reg & set(range(200)), set(range(200)) & reg, reg - {500}, reg.union({500}), reg.intersection(range(200)), reg.difference({500})):
        assert isinstance(same, params.Registered) and same.breaks == {90}
        assert np.nanmax(params.court_signals(frames, boxes, Hs, same)["speed_mps"]) < 1e-9
    assert (params.Registered({1, 2}, {2}) | params.Registered({3, 4}, {4})).breaks == {2, 4}
    v = pe._values({1: (frames, boxes)}, Hs, reg, None, {1}, ["speed_mps__max", "accel_abs_mps2__max", "x_m__min", "x_m__max"])
    assert v.shape == (1, 4) and abs(v[0, 0]) < 1e-9 and abs(v[0, 1]) < 1e-9 and np.allclose(v[0, 2:], [-5.0, 1.0])  # the replay sees the same two floors and no sprint
    assert np.nanmax(pe._values({1: (frames, boxes)}, Hs, set(range(180)), None, {1}, ["speed_mps__max"])) > 10  # without the breaks the step is a sprint
    # the registration is lost for frames 80-89 and found anew at 90: no value reaches across, and none is invented in between
    lost = params.Registered(set(range(180)) - set(range(80, 90)), {90}); S = params.court_signals(frames, boxes, Hs, lost)
    assert np.nanmax(S["speed_mps"]) < 1e-9 and set(np.round(S["x_m"][np.isfinite(S["x_m"])], 9)) == {1.0, -5.0} and np.isnan(S["x_m"][80:97]).all()
    # the track itself has no box from 86 to 93, the break frame included: the hole cuts the run
    fr = np.r_[np.arange(86), np.arange(94, 180)]; S = params.court_signals(fr, _standing([1.0, 4.0], fr), Hs, reg)
    assert np.nanmax(S["speed_mps"]) < 1e-9 and np.isfinite(S["speed_mps"]).sum() == 2 * (86 - 24)
    # a break at a frame before the track starts, or after it ends, cuts nothing
    assert np.isfinite(params.court_signals(np.arange(100, 180), _standing([1.0, 4.0], np.arange(100, 180)), Hs, reg)["speed_mps"]).sum() == 80 - 24


def test_registration_steps_measure_the_floor_against_the_camera_motion():
    pan = lambda dx: np.array([[100.0, 0, 640 + dx], [0, 100.0, 100], [0, 0, 1]])  # the camera pans: the image of the floor slides by dx px
    Hs = {0: pan(0), 1: pan(10), 2: pan(20), 3: pan(30), 4: pan(40), 5: pan(50) @ np.array([[1.0, 0, 3.0], [0, 1, 0], [0, 0, 1]]), 6: pan(60) @ np.array([[1.0, 0, 3.0], [0, 1, 0], [0, 0, 1]])}
    cam = {f: np.array([1.0, 0, 10.0, 0, 1.0, 0]) for f in range(7)}; cam[0] = np.full(6, np.nan)  # every frame moves the image 10 px
    pts = np.array([[300.0, 400.0], [900.0, 500.0]])
    st = params.registration_steps(Hs, {0, 1, 2, 4, 5, 6}, cam, pts)  # frame 3 is not registered: 2 -> 4 chains two camera steps
    assert [(f, g) for f, g, _ in st] == [(1, 0), (2, 1), (4, 2), (5, 4), (6, 5)]
    assert np.allclose([d for *_, d in st], [0, 0, 0, 3.0, 0], atol=1e-9)  # the registration of frame 5 puts the floor 3 m aside
    cam[4] = np.full(6, np.nan)
    assert [(f, g) for f, g, _ in params.registration_steps(Hs, {0, 1, 2, 4, 5, 6}, cam, pts)] == [(1, 0), (2, 1), (5, 4), (6, 5)]  # unknown camera motion: left out
    assert params.registration_steps(Hs, {3}, cam, pts) == [] and params.registration_steps(Hs, set(), cam, pts) == []


def _skeleton(cx, bottom, lean=0.0):
    """A full COCO-17 pose standing in a box whose bottom centre is (cx, bottom); lean shifts the upper body sideways (px)."""
    kp = np.full((17, 2), np.nan)
    for j, (dx, up) in {params.L_SH: (-8, 150), params.R_SH: (8, 150), params.L_HIP: (-6, 90), params.R_HIP: (6, 90), params.L_KN: (-6, 50), params.R_KN: (6, 50),
                        params.L_AN: (-6, 10), params.R_AN: (6, 10), params.L_EL: (-10, 120), params.R_EL: (10, 120), params.L_WR: (-10, 95), params.R_WR: (10, 95)}.items():
        kp[j] = (cx + dx + lean * up / 150, bottom - up)
    return kp


def test_a_pose_shared_by_two_tracks_is_found_and_dropped_for_both():
    T = 40; frames = np.arange(T)
    box = lambda cx: np.tile([cx - 20.0, 100.0, cx + 20.0, 280.0], (T, 1))
    tracks = {1: (frames, box(500.0)), 2: (frames, box(510.0)), 3: (frames, box(800.0)), 4: (np.arange(5), box(505.0)[:5])}
    own = lambda t: np.stack([_skeleton((tracks[t][1][i, 0] + tracks[t][1][i, 2]) / 2, 280.0) for i in range(len(tracks[t][0]))])
    poses = {t: (own(t), np.ones((len(tracks[t][0]), 17))) for t in (1, 2, 3)}
    assert not any(m.any() for m in params.shared_poses(tracks, poses).values())  # 10 px apart is 0.056 box heights: two people side by side
    poses[2][0][10:20] = poses[1][0][10:20] + 1.0  # frames 10-19: the model returned track 1's body for track 2's box (1 px off)
    poses[3][0][30] = np.nan  # a frame without a pose is never shared
    sh = params.shared_poses(tracks, poses)
    assert set(sh) == {1, 2, 3} and sh[1].tolist() == sh[2].tolist() == [10 <= i < 20 for i in range(T)] and not sh[3].any()
    leaning = {1: poses[1], 2: (np.stack([_skeleton(500.0, 280.0, lean=30.0)] * T), np.ones((T, 17)))}  # same ankles, another upper body: not one skeleton
    assert not any(m.any() for m in params.shared_poses(tracks, leaning).values())
    assert params.shared_poses(tracks, poses, max_dist=0.001)[1].sum() == 0 and params.shared_poses({}, {}) == {}
    clean = params.without_shared_poses(poses, sh)
    assert clean[3][0] is poses[3][0] and np.isnan(clean[1][0][10:20]).all() and (clean[2][1][10:20] == 0).all() and np.isfinite(poses[1][0][10:20, params.BODY]).all()  # the input is not changed
    assert np.array_equal(clean[1][0][:10], poses[1][0][:10], equal_nan=True) and (clean[1][1][20:] == 1).all()
    # the ground point of track 2 no longer sits on track 1's ankles: it is its own box moved by its own ankle offset
    gp_shared, _ = params.ground_point(tracks[2][1], *poses[2]); gp, src = params.ground_point(tracks[2][1], *clean[2], frames)
    assert np.allclose(gp_shared[10:20], [501.0, 271.0]) and np.allclose(gp[10:20], [510.0, 270.0])
    assert (src[10:20] == params.GP_BOX_OFFSET).all() and (src[:10] == params.GP_ANKLE).all()
    assert np.isnan(params.pose_signals(frames, *clean[2])["knee_l_deg"][10:20]).all()


def test_box_iou_nearest_other_and_overlap_pairs():
    a = np.array([[0.0, 0, 10, 10], [0, 0, 10, 10], [0, 0, 10, 10], [5, 5, 5, 5]]); b = np.array([[0.0, 0, 10, 10], [5, 0, 15, 10], [20, 20, 30, 30], [5, 5, 5, 5]])
    assert np.allclose(params.box_iou(a, b), [1.0, 1 / 3, 0.0, 0.0]) and params.box_iou(a[0], b[1]).shape == (1,)
    frames = np.arange(4); xs = np.array([0.0, 0.0, np.nan, 0.0]); ys = np.zeros(4)
    others = {0: (np.array([1, 2, 3]), np.array([[0.0, 0.0], [3.0, 4.0], [1.0, 0.0]])), 1: (np.array([1, 2]), np.array([[0.0, 0.0], [np.nan, np.nan]])),
              2: (np.array([1, 2]), np.array([[0.0, 0.0], [1.0, 0.0]])), "_own": 1}
    ids, d = params.nearest_other(frames, xs, ys, others)
    assert ids.tolist() == [3, -1, -1, -1] and d[0] == 1.0 and np.isnan(d[1:]).all()  # no finite neighbour, no own position, no such frame
    # two long tracks pass in front of each other for 4 frames; a third box sits on track 1 for the whole of its 6 frames
    T = 100; fr = np.arange(T); still = np.tile([100.0, 100, 140, 280], (T, 1)); cross = np.stack([100.0 + 5 * (fr - 50), np.full(T, 100.0), 140.0 + 5 * (fr - 50), np.full(T, 280.0)], 1)
    tracks = {1: (fr, still), 2: (fr, cross), 3: (np.arange(20, 26), still[20:26] + [2.0, 0, 2, 0])}
    o = params.overlap_pairs(tracks)
    n_cross = int((params.box_iou(still, cross) >= 0.5).sum()); assert 2 <= n_cross <= 6
    assert o["pairs"] == 2 and o["pair_frames"] == n_cross + 6 and o["possible_duplicate_pairs"] == 1 and o["possible_duplicate_pair_frames"] == 6
    assert o["passing_pairs"] == 1 and o["passing_pair_frames"] == n_cross and o["longest_shorter_track_of_a_possible_duplicate_frames"] == 6
    assert o["longest_unbroken_overlap_of_any_pair_frames"] == 6 and params.overlap_pairs({})["longest_unbroken_overlap_of_any_pair_frames"] is None
    gone = {1: (fr, still), 3: (np.r_[np.arange(20, 26), np.arange(40, 49)], np.tile(still[0] + [2.0, 0, 2, 0], (15, 1))), 4: (np.arange(200), np.tile(still[0] + [2.0, 0, 2, 0], (200, 1)))}
    o = params.overlap_pairs({1: gone[1], 3: gone[3]}); assert o["pair_frames"] == 15 and o["longest_unbroken_overlap_of_any_pair_frames"] == 9  # two stretches: the longer one counts
    o = params.overlap_pairs({1: gone[1], 4: gone[4]})  # a second box that sits on the person for all 100 common frames
    assert o["possible_duplicate_pairs"] == 1 and o["longest_unbroken_overlap_of_any_pair_frames"] == 100
    assert params.overlap_pairs({1: (fr, still)})["pairs"] == 0 and params.overlap_pairs({})["longest_shorter_track_of_a_possible_duplicate_frames"] is None


def _still_world(n, jitter_px, seed, T=150):
    rng = np.random.default_rng(seed); frames = np.arange(T)
    tracks = {i + 1: (frames, _standing([-4.5 + 3.0 * (i % 4), 4.0 + 3.0 * (i // 4)], frames) + np.tile(rng.normal(0, jitter_px, (T, 2)), 2)) for i in range(n)}
    return tracks, {f: H_CM for f in frames}, set(frames.tolist())


def test_standing_transfer_compares_one_clip_with_the_jitter_of_another():
    from msu_alpha.vision import param_error as pe
    fit, fH, fok = _still_world(6, 2.0, seed=1); test, tH, tok = _still_world(6, 2.0, seed=2)
    blocks = [s["res"] for s in pe.still_segments(fit, fH, fok, "G30")]; seg = pe.still_segments(test, tH, tok, "G31")
    same = params.standing_transfer(blocks, seg, tH, tok, draws=10, seed=0)
    assert same["segments"] == 6 and same["fit_blocks"] == 6 and same["frames"] == 6 * 150 and same["bounds"] == [0.67, 1.5]
    assert 0.8 < same["ratio"] < 1.25 and same["met"] is True and same["interval_95"]["ratio"][0] <= same["ratio"] <= same["interval_95"]["ratio"][1]
    assert abs(same["ratio"] - same["predicted_p95_mps"] / same["observed_p95_mps"]) < 0.01
    lo, hi = same["ratio_leaving_one_test_segment_out"]; assert 0.67 < lo <= hi < 1.5 and hi - lo < 0.5
    assert params.standing_transfer(blocks, seg[:1], tH, tok, draws=5, seed=0)["ratio_leaving_one_test_segment_out"] is None  # one segment: nothing to leave out
    loud = params.standing_transfer([3.0 * b for b in blocks], seg, tH, tok, draws=10, seed=0)  # a fitting clip three times as noisy predicts three times the speed
    assert 2.4 < loud["ratio"] < 3.75 and loud["met"] is False and loud["interval_inside_bounds"] is False
    none = params.standing_transfer(blocks, [], tH, tok)
    assert none["ratio"] is None and none["met"] is None and none["segments"] == 0
    with pytest.raises(ValueError):
        params.standing_transfer([], seg, tH, tok)  # no jitter to replay


def _write_clip(folder, tracks, T, status=None):
    rows = [[int(f), t, [float(v) for v in b], 0.9] for t, (fr, bx) in tracks.items() for f, b in zip(fr, bx)]
    (folder / "tracks.json").write_text(json.dumps({"tracks": rows})); np.save(folder / "H.npy", np.stack([H_CM] * T))
    (folder / "rows.json").write_text(json.dumps({"rows": [[f, (status or {}).get(f, "flow")] for f in range(T)]}))
    return ["--tracks", str(folder / "tracks.json"), "--H", str(folder / "H.npy"), "--H-rows", str(folder / "rows.json")]


def test_the_tool_confirms_on_a_second_clip_and_writes_the_guards(tmp_path):
    import subprocess, sys
    root = RESULTS.parents[1]; tool = [sys.executable, str(root / "tools/vision/params_run.py")]
    run = lambda *more: subprocess.run(tool + [str(m) for m in more], capture_output=True, text=True, env={"PYTHONPATH": str(root / "src")})
    (tmp_path / "fit").mkdir(); (tmp_path / "test").mkdir()
    fit = _write_clip(tmp_path / "fit", _still_world(6, 2.0, seed=1)[0], 150)
    tracks = _still_world(6, 2.0, seed=2)[0]; fr = np.r_[np.arange(60), np.arange(90, 150)]
    tracks[7] = (fr, _standing(np.r_[np.tile([-4.5, 13.0], (60, 1)), np.tile([4.5, 13.0], (60, 1))], fr))  # an id lost and revived 9 m away
    test = _write_clip(tmp_path / "test", tracks, 150, status={100: "search"})
    r = run(*test, "--out", tmp_path / "o", "--agg", tmp_path / "agg.json", "--game", "G31", "--fit-game", "G30", *[x.replace("--", "--fit-") if x.startswith("--") else x for x in fit], "--draws", 5)
    assert r.returncode == 0, r.stderr
    agg = json.loads((tmp_path / "agg.json").read_text()); c = agg["standing_speed_confirmation"]
    assert c["fit_game"] == "G30" and c["game"] == "G31" and c["met"] is True and 0.67 <= c["ratio"] <= 1.5 and c["segments"] >= 6 and agg["error_cards"] is None
    assert agg["counts"]["measured"] == 0 and "speed_and_holes_in_tracks" not in agg and agg["teams"]["used"] is False
    g = agg["guards"]; sp = agg["impossible_values"]["speed_over_10_mps"]
    assert g["runs_of_consecutive_frames"]["tracks_with_a_hole"] == 1 and g["runs_of_consecutive_frames"]["runs"] == 7 * 2 + 1  # the break at frame 100 cuts every track once more
    assert g["registration_breaks"]["new_registrations"] == 1 and g["shared_poses"]["track_frames_with_a_shared_pose"] == 0
    assert sp["as_before"]["frames"] > 0 and sp["as_before"]["tracks"] == 1 and sp["per_run"]["frames"] == 0 == sp["catalogue"]["frames"]  # the revived id is the only sprint
    assert sp["per_run"]["of_frames"] == sp["as_before"]["of_frames"] - 14 and sp["catalogue"]["of_frames"] < sp["per_run"]["of_frames"]
    assert agg["outside_stated_limits"]["speed_mps"]["share"] == 0.0 and agg["plausibility"]["speed_mps"]["p100"] < 2
    tu = agg["impossible_values"]["turn_rate_over_360_dps"]; assert tu["catalogue"]["frames"] == 0 and tu["heading_invented"]["of_frames"] >= tu["catalogue"]["of_frames"]  # nobody here travels: no turn rate
    assert agg["impossible_values"]["boxes_overlapping_iou_0.5_or_more"]["longest_unbroken_overlap_of_any_pair_frames"] is None and "changed_after_the_test_clip_was_first_read" in c
    text = (tmp_path / "agg.json").read_text(); assert "params_per_track" not in text and str(tmp_path) not in text  # aggregates only, no path of the private inputs
    for bad, want in ((("--game", "G31", "--fit-game", "G25"), "not a development training game"), (("--game", "G30", "--fit-game", "G30"), "ANOTHER training game"),
                      (("--game", "G25", "--fit-game", "G30"), "not a development training game"), (("--game", "G31", "--fit-game", "G30", "--error", tmp_path / "e.json"), "no error cards")):
        r = run(*test, "--out", tmp_path / "refused", *bad, *[x.replace("--", "--fit-") if x.startswith("--") else x for x in fit])
        assert r.returncode != 0 and want in r.stderr and not (tmp_path / "refused").exists()


def test_published_catalogue_files_match_the_code():
    """results/vision/params_catalogue.md and the G30 and G31 json files are generated; a hand edit or a stale run fails here."""
    run = json.loads((RESULTS / "params_catalogue_G30.json").read_text()); error = json.loads((RESULTS / "param_error_G30.json").read_text())
    test = json.loads((RESULTS / "params_catalogue_G31.json").read_text()); confirm = test["standing_speed_confirmation"]
    cat = params.catalogue()
    assert run["counts"] == error["counts"] == params.counts(error["cards"]) and run["counts"]["defined"] == len(cat) == len(run["parameters"])
    assert [p["name"] for p in run["parameters"]] == [c["name"] for c in cat] == list(error["cards"]) == [p["name"] for p in test["parameters"]]
    assert run["tiers"] == test["tiers"] == {"computable": len(cat)} and {c["tier"] for c in error["cards"].values()} == {"computable"}
    assert sum(run["parameters_by_group"].values()) == len(cat) and run["signals"] == len(params.SIGNALS)
    assert all(isinstance(c["error"], (int, float)) and {"n", "coverage", "tier"} <= set(c) or c["error"] == "unmeasurable" for c in error["cards"].values())
    assert (RESULTS / "params_catalogue.md").read_text() == params.markdown(run, error, test)
    # the guards hold on both clips: no speed frame beyond the stated limit is left, and the counts by cause are there
    for r in (run, test):
        assert r["impossible_values"]["speed_over_10_mps"]["catalogue"]["frames"] == 0 == r["outside_stated_limits"]["speed_mps"]["share"]
        assert r["guards"]["shared_poses"]["max_joint_distance_in_box_heights"] == params.SHARED_POSE_MAX
        assert set(r["mean_share_of_tracks_with_a_value_by_group"]) == set(params.GROUP_TITLES) and r["plausibility"]["speed_mps"]["p100"] <= 10
    # the confirmation: G30 fits, G31 tests, the verdict follows from the ratio, no error cards and no team labels on the test clip
    assert confirm["fit_game"] == "G30" and confirm["game"] == "G31" and confirm["bounds"] == [0.67, 1.5] and confirm["met"] is (0.67 <= confirm["ratio"] <= 1.5)
    assert test["error_cards"] is None and test["counts"]["measured"] == 0 and test["teams"]["used"] is False and test["standing_speed_confirmation"]["segments"] > 0
    for name in ("params_catalogue_G30.json", "params_catalogue_G31.json", "param_error_G30.json", "params_catalogue.md"):
        text = (RESULTS / name).read_text(); assert "/Users/" not in text and "MSU-Alpha-3-private" not in text and "params_per_track" not in text
