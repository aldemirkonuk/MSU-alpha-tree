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


def _mean_smooth(x, k):
    """The moving average as it was before windows with missing samples were read by a line; kept here as the reference."""
    ok = np.isfinite(x); num = np.convolve(np.where(ok, x, 0.0), np.ones(k), "same"); den = np.convolve(ok.astype(float), np.ones(k), "same")
    with np.errstate(all="ignore"):
        out = num / den
    out[~ok | (den < k // 2 + 1)] = np.nan; out[:k // 2] = np.nan; out[len(out) - k // 2:] = np.nan
    return out


def test_a_full_window_keeps_the_mean_to_the_last_bit_and_a_partial_one_reads_the_fitted_line():
    rng = np.random.default_rng(11); x = rng.normal(0, 3, 300).cumsum()
    for k in (5, 9, 15, 31, 45):
        assert np.array_equal(params._smooth(x, k), _mean_smooth(x, k), equal_nan=True)  # nothing missing: bit-identical
    y = x.copy(); y[rng.random(300) < 0.12] = np.nan; y[100:140] = np.nan; y[200] = np.nan
    for k in (5, 9, 15, 31):
        h = k // 2; new, old, drop = params._smooth(y, k), _mean_smooth(y, k), params._smooth(y, k, gaps="drop"); full = np.convolve(np.isfinite(y).astype(float), np.ones(k), "same") == k
        assert np.array_equal(np.isfinite(new), np.isfinite(old)) and np.array_equal(params._smooth(y, k, gaps="mean"), old, equal_nan=True)  # the nan rules and the minimum count stand
        assert np.array_equal(new[full], old[full], equal_nan=True) and np.array_equal(np.isfinite(drop), np.isfinite(old) & full)
        part = np.flatnonzero(np.isfinite(new) & ~full); assert len(part) > 20
        for i in part:
            w = np.arange(i - h, i + h + 1); m = np.isfinite(y[w])
            assert new[i] == pytest.approx(np.polyfit(w[m] - i, y[w][m], 1)[1], abs=1e-9)  # an independent least-squares fit
    sym = np.arange(15.0) ** 2; sym[[3, 11]] = np.nan
    assert params._smooth(sym, 15)[7] == pytest.approx(np.nanmean(sym))  # samples missing on both sides alike: the line gives the mean
    with pytest.raises(ValueError):
        params._smooth(x, 9, gaps="guess")


def test_a_runner_beside_unregistered_frames_keeps_his_speed():
    """Known answer: 5 m/s all the way, boxes on every frame, no registration on frames 100 to 129. With the mean of what a
    one-sided window has left the runner reads up to 1.75 m/s (35%) wrong beside the gap."""
    T = 240; frames = np.arange(T); xy = np.stack([np.full(T, 1.0), 5.0 / 30.0 * frames], 1); xy[100:130] = np.nan
    old = params._rate(_mean_smooth(xy[:, 1], 15), frames, lag=5); assert np.nanmax(np.abs(old - 5.0)) == pytest.approx(1.75)
    k = params.court_kinematics(frames, xy); fin = np.isfinite(k["speed"])
    assert np.array_equal(fin, np.isfinite(old)) and fin[[94, 135]].all() and not fin[95:135].any()  # the same frames have a speed as before
    assert np.allclose(k["speed"][fin], 5.0) and np.nanmax(np.abs(k["accel_t"])) < 1e-9 and np.nanmax(k["accel_abs"]) < 1e-9
    f = np.isfinite(k["y"]); assert np.allclose(k["y"][f], xy[f, 1]) and np.isfinite(k["y"][[99, 130]]).all()


def test_the_line_costs_noise_beside_a_gap_and_still_wins_for_a_runner():
    """Fixed seed, independent noise of 5 cm. Right beside a long gap (8 of 15 samples) the position noise is sqrt(5 / 12 * 15) = 2.5
    times that of a full window with the line, sqrt(15 / 8) = 1.37 times with the mean; the bias it removes is 0.58 m at 5 m/s."""
    rng = np.random.default_rng(5); s = 0.05; n = 4000; at = {"line": [], "mean": []}; full = []; v = {"line": [], "mean": []}
    base = 5.0 / 30.0 * np.arange(60)
    for _ in range(n):
        y = base + rng.normal(0, s, 60); y[30:45] = np.nan
        for g in at:
            m = params._smooth(y, 15, gaps=g); at[g].append(m[29] - base[29]); v[g].append(params._rate(m, np.arange(60), lag=5)[24] - 5.0)
        full.append(m[15] - base[15])
    sd = lambda e: float(np.std(e)); rms = lambda e: float(np.sqrt(np.mean(np.square(e))))
    assert sd(at["line"]) / sd(full) == pytest.approx(2.5, abs=0.1) and sd(at["mean"]) / sd(full) == pytest.approx(1.37, abs=0.06)
    assert abs(np.mean(at["line"])) < 0.003 and np.mean(at["mean"]) == pytest.approx(-3.5 * 5 / 30, abs=0.003)
    assert np.mean(v["mean"]) == pytest.approx(-1.75, abs=0.01) and abs(np.mean(v["line"])) < 0.01
    assert sd(v["mean"]) < sd(v["line"]) < 0.13 and rms(v["line"]) < 0.1 * rms(v["mean"])  # noisier, but an order of magnitude nearer the truth


def test_closing_speeds_are_exact_beside_a_gap():
    """First why a line is no way to read a series that steps (the distance to whoever is nearest): it comes nearer than anyone
    ever was. The distance to ONE player does not step, so the closing speeds may read the line. Then the known answer: a player comes closer at 1 m/s, and the camera is lost on frames 60 to 69."""
    step = np.r_[np.full(20, 6.0), np.full(4, 1.0), np.full(6, np.nan)]
    line, mean = params._smooth(step, 9), params._smooth(step, 9, gaps="mean")
    assert np.nanmin(line) < 1.0 < np.nanmin(mean)  # nearer than anyone ever was
    T = 120; frames = np.arange(T); ok = set(range(T)) - set(range(60, 70)); Hs = {f: H_CM for f in frames}
    others = {f: (np.array([1, 2]), np.array([[1.0, 4.0], [1.0, 10.0 - f / 30.0]])) for f in ok} | {"_own": 1}
    S = params.court_signals(frames, _standing([1.0, 4.0], frames), Hs, ok, others, teams={1: "team_a", 2: "team_b"})
    for k in ("closing_speed_nearest_mps", "closing_speed_nearest_opponent_mps"):
        fin = np.isfinite(S[k]); assert np.allclose(S[k][fin], 1.0)
        # the own position runs from frame 7 to 112; three more for the difference; the same beside the gap
        assert np.flatnonzero(fin).tolist() == [*range(10, 57), *range(73, 110)]


CLOSING = ("closing_speed_nearest_mps", "closing_speed_nearest_opponent_mps")


def _closing_of(paths, T=120):
    """The two closing speeds of a person standing at (1, 4) with other people on paths {id: f -> (x, y) or None}, all opponents."""
    frames = np.arange(T); others = {"_own": 1}
    for f in range(T):
        L = [(1, (1.0, 4.0))] + [(t, p(f)) for t, p in paths.items() if p(f) is not None]
        others[f] = (np.array([t for t, _ in L]), np.array([q for _, q in L], float))
    return params.court_signals(frames, _standing([1.0, 4.0], frames), {f: H_CM for f in range(T)}, set(range(T)), others, teams={1: "team_a"} | {t: "team_b" for t in paths})


def _old_closing(S, key="nearest_player_m"):
    return -params._rate(params._smooth(S[key], 9, np.arange(len(S[key])), gaps="drop"), np.arange(len(S[key])))


def test_closing_speed_follows_one_player_when_the_closest_changes():
    """Player 2 comes at 2 m/s along y, player 3 leaves at 1 m/s along x; the closest changes from 3 to 2 at 3.6 m, on frame 78."""
    S = _closing_of({2: lambda f: (1.0, 12.8 - 2.0 * f / 30), 3: lambda f: (2.0 + f / 30, 4.0)})
    for k in CLOSING:
        assert np.allclose(S[k][10:78], -1.0) and np.allclose(S[k][79:110], 2.0) and np.isnan(S[k][:10]).all() and np.isnan(S[k][110:]).all()
        assert abs(S[k][78] + 1.0) < 1e-6 or abs(S[k][78] - 2.0) < 1e-6   # a tie: one of the two, nothing in between


def test_a_player_who_appears_or_changes_id_fakes_no_closing_speed():
    """Player 2 comes at 1 m/s from 10 m; on frame 50 a third person is there, standing 1 m away. Nobody closes faster than 1 m/s;
    the distance to whoever is nearest said 25 m/s. On frame 80 the id of that person changes from 3 to 4."""
    S = _closing_of({2: lambda f: (1.0, 14.0 - f / 30), 3: lambda f: (2.0, 4.0) if 50 <= f < 80 else None, 4: lambda f: (2.0, 4.0) if f >= 80 else None})
    assert np.nanmax(np.abs(_old_closing(S))) > 25
    for k in CLOSING:
        assert np.allclose(S[k][10:50], 1.0)                                                       # player 2 is there throughout: a value up to the last frame
        assert np.flatnonzero(np.isfinite(S[k])).tolist() == [*range(10, 50), *range(53, 77), *range(83, 110)]  # 3 samples to a side of the followed id
        assert np.nanmax(np.abs(S[k][53:])) < 1e-9
    # a follower without a position (off the floor) on one frame counts as missing there, although it keeps its id
    S = _closing_of({2: lambda f: (np.nan, np.nan) if f == 60 else (1.0, 14.0 - f / 30)})
    for k in CLOSING:
        assert np.flatnonzero(np.isfinite(S[k])).tolist() == [f for f in range(10, 110) if f not in (57, 60, 63)] and np.allclose(S[k][np.isfinite(S[k])], 1.0)
    alone = params.court_signals(np.arange(60), _standing([1.0, 4.0], np.arange(60)), {f: H_CM for f in range(60)}, set(range(60)))
    assert all(np.isnan(alone[k]).all() for k in CLOSING)


def test_the_closest_opponent_is_followed_past_a_closer_teammate():
    """A teammate at 1 m leaves at 0.5 m/s; the only opponent comes at 2 m/s from 9 m; a referee (no team) stands at 0.5 m. Each signal follows its own player."""
    T = 90; frames = np.arange(T); at = lambda f: np.array([[1.0, 4.0], [2.0 + f / 60, 4.0], [1.0, 13.0 - f / 15], [0.5, 4.0]])
    others = {f: (np.array([1, 2, 3, 9]), at(f)) for f in range(T)} | {"_own": 1}; arg = (frames, _standing([1.0, 4.0], frames), {f: H_CM for f in range(T)}, set(range(T)))
    S = params.court_signals(*arg, others, teams={1: "team_a", 2: "team_a", 3: "team_b", 9: "other"})
    assert np.allclose(S[CLOSING[0]][14:76], 0.0, atol=1e-9) and np.allclose(S[CLOSING[1]][14:76], 2.0)
    no_ref = {f: (others[f][0][:3], others[f][1][:3]) for f in range(T)} | {"_own": 1}; S = params.court_signals(*arg, no_ref, fps=60.0, teams={1: "team_a", 2: "team_a", 3: "team_b"})
    assert np.allclose(S[CLOSING[0]][14:76], -1.0) and np.allclose(S[CLOSING[1]][14:76], 4.0)          # the same frames at 60 a second: twice the speed
    assert np.isnan(params.court_signals(*arg, others, teams={2: "team_a", 3: "team_b"})[CLOSING[1]]).all()   # no team of its own: no opponent


def test_closing_to_nearest_reads_nothing_across_a_new_registration():
    """The own position has a value on every frame (as with the rts smoother); at frame 50 the floor map steps by 5 m under the other player only."""
    f = np.arange(100); others = {i: (np.array([2]), np.array([[0.0, 10.0 - i / 30 + 5.0 * (i >= 50)]])) for i in range(100)}; z = np.zeros(100); near = np.full(100, 2.0)
    v = params.closing_to_nearest(f, z, z, others, near, breaks={50})
    assert np.flatnonzero(np.isfinite(v)).tolist() == [*range(7, 43), *range(57, 93)] and np.allclose(v[np.isfinite(v)], 1.0)
    assert np.nanmax(np.abs(params.closing_to_nearest(f, z, z, others, near))) > 15                   # the break is what keeps the step out
    assert np.isnan(params.closing_to_nearest(f, z, z, {}, near)).all() and np.isnan(params.closing_to_nearest(f, z, z, others, z * np.nan)).all()


def test_closing_speed_error_is_under_half_of_the_old_one_in_a_crowd():
    """Fixed seed: eight people on straight lines, each seen on two stretches of the clip, 3 cm of independent noise. The truth
    is the closing speed of the player read as closest. The acceptance rule asked for half the old error and at most a fifth of the old values lost."""
    rng = np.random.default_rng(11); T = 300; new, old, lost = [], [], []
    for _ in range(6):
        p0, v = rng.uniform((-5, 1), (5, 14), (8, 2)), rng.uniform(-1.0, 1.0, (8, 2)); seen = [set(range(a, a + 110)) | set(range(a + 140, 300)) for a in rng.integers(0, 60, 8)]
        paths = {i + 2: (lambda f, i=i, e=rng.normal(0, 0.03, (T, 2)): p0[i] + v[i] * f / 30 + e[f] if f in seen[i] else None) for i in range(8)}
        S = _closing_of(paths, T); o = _old_closing(S); u = p0[None] + v[None] * np.arange(T)[:, None, None] / 30 - np.array([1.0, 4.0]); d = np.linalg.norm(u, axis=2)
        d_seen = np.array([[np.linalg.norm(paths[i + 2](f) - np.array([1.0, 4.0])) if f in seen[i] else np.inf for i in range(8)] for f in range(T)]); k = d_seen.argmin(1); a = np.arange(T)
        truth = -(u[a, k] * v[k]).sum(1) / d[a, k]; c = S[CLOSING[0]]; lost.append(np.isfinite(o) & ~np.isfinite(c))
        new.append((c - truth)[np.isfinite(c)]); old.append((o - truth)[np.isfinite(o)])
    new, old = np.concatenate(new), np.concatenate(old); rms = lambda e: float(np.sqrt(np.mean(e ** 2)))
    assert rms(new) < 0.5 * rms(old) and np.sum(lost) <= 0.2 * len(old), (rms(new), rms(old), np.sum(lost), len(old))


def test_pose_rates_have_no_value_beside_a_missing_keypoint():
    """A knee opening at a steady 30 deg/s (1 degree a frame); the ankle is not seen on frames 30 to 34 and on frame 60. A rate reads five samples
    three frames before and five three frames after, so it is there only where all of them are, and then it is 30."""
    T = 100; frames = np.arange(T); kp = np.full((T, 17, 2), 100.0); a = np.radians(60.0 + frames[:, None])
    kp[:, params.L_HIP] = [100.0, 50.0]; kp[:, params.L_KN] = [100.0, 100.0]
    kp[:, params.L_AN] = [100.0, 100.0] + 50.0 * np.hstack([np.sin(a), -np.cos(a)]); conf = np.ones((T, 17)); conf[30:35, params.L_AN] = 0.0; conf[60, params.L_AN] = 0.0
    S = params.pose_signals(frames, kp, conf); r = S["knee_l_rate_dps"]; bad = ~np.isfinite(S["knee_l_deg"]); assert np.flatnonzero(bad).tolist() == [30, 31, 32, 33, 34, 60]
    want = [i for i in range(5, T - 5) if not bad[i - 5:i].any() and not bad[i + 1:i + 6].any()]  # i - 3 +- 2 and i + 3 +- 2
    assert np.flatnonzero(np.isfinite(r)).tolist() == want and np.allclose(r[want], 30.0)
    assert {d for _, d in params.POSE_RATES} == {s for s, g, *_ in params.SIGNALS if g == "pose_rate"}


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


# ------------------------------------------------------------------ filled cameras (the gap bridge of decision record 02)
def test_registered_knows_its_filled_frames_through_every_set_operation():
    reg = params.Registered(range(10), {0}, {3, 4, 99})
    assert reg.filled == {3, 4} and reg.measured == set(range(10)) - {3, 4} and params.Registered(range(4), {1}).filled == frozenset()
    for same in (reg.copy(), reg | {50}, reg & set(range(20)), set(range(20)) & reg, reg - {50}, reg.union({50}), reg.intersection(range(20))):
        assert same.filled == {3, 4} and same.breaks == {0} and not same.measured & {3, 4}
    assert (reg - {3}).filled == {4} and (reg & {1, 2}).filled == frozenset() and (reg | params.Registered({11, 12}, (), {12})).filled == {3, 4, 12}


def test_a_rate_with_a_fill_in_its_window_is_flagged_and_dropped_under_half_measured():
    """Known answers for a runner at 3 m/s on 200 frames: which samples read a filled camera, and which lose their value."""
    n = 200; frames = np.arange(n); xy = np.stack([np.full(n, 1.0), 3.0 + 3.0 * frames / 30], 1); boxes = _standing(xy, frames); Hs = {f: H_CM for f in range(n)}
    plain = params.court_signals(frames, boxes, Hs, params.Registered(range(n), {0}))
    assert not any(k.startswith("uses_filled") for k in plain)
    S = params.court_signals(frames, boxes, Hs, params.Registered(range(n), {0}, range(100, 105)))
    for key, half, signal in (("uses_filled", 12, "speed_mps"), ("uses_filled_accel", 31, "accel_abs_mps2"), ("uses_filled_turn", 17, "turn_rate_dps"), ("uses_filled_position", 7, "x_m"), ("uses_filled_closing", 14, None)):
        assert np.flatnonzero(S[key]).tolist() == list(range(100 - half, 105 + half)), key
        assert signal is None or np.array_equal(S[signal], plain[signal], equal_nan=True)                 # five of 25 filled: every value stays, and stays the same
    assert np.nanmax(np.abs(S["speed_mps"] - 3.0)) < 1e-6
    # brute force on a clip with many fills: a value goes exactly when a fill is in its window and under half of it is measured
    rng = np.random.default_rng(3); filled = set(rng.choice(np.arange(20, 180), 85, replace=False).tolist()); reg = params.Registered(range(n), {0}, filled); S = params.court_signals(frames, boxes, Hs, reg); gone = 0
    for key, half in params.FILL_WINDOWS.items():
        uses, few = params.filled_windows(frames, reg, half, {0})
        for i in range(half, n - half):
            k = sum(f in filled for f in range(i - half, i + half + 1)); assert uses[i] == (k > 0) and few[i] == (k > 0 and 2 * half + 1 - k < (2 * half + 1) / 2)
        for s in {"speed": ("speed_mps", "standing", "moving_fast"), "accel": ("accel_mps2", "accel_abs_mps2"), "turn": ("turn_rate_dps",)}.get(key, ()):
            lost = np.isfinite(plain[s]) & np.isnan(S[s]); gone += lost.sum(); assert not (np.isfinite(S[s]) & few).any() and (key == "turn" or np.array_equal(lost, np.isfinite(plain[s]) & few)), s
    assert gone > 0 and np.nanmax(np.abs(S["speed_mps"] - 3.0)) < 1e-6
    with pytest.raises(ValueError, match="moving average only"):
        params.court_signals(frames, boxes, Hs, reg, smoother="rts")


def test_a_measured_camera_without_the_person_does_not_support_a_speed():
    """Ten filled frames of 25 leave a speed; with five of the fifteen measured ones off the floor (no position there) only ten are left, and it goes."""
    n = 80; frames = np.arange(n); Hs = {f: H_CM for f in range(n)}; xy = np.tile([1.0, 5.0], (n, 1)); reg = params.Registered(range(n), {0}, [*range(33, 38), *range(43, 48)]); gone = xy.copy(); gone[[30, 31, 40, 49, 50], 0] = 30.0
    kept, S = (params.court_signals(frames, _standing(p, frames), Hs, reg)["speed_mps"][40 + 1] for p in (xy, gone))
    assert np.isfinite(kept) and np.isnan(S) and np.isfinite(params.court_kinematics(frames, np.where(gone > 20, np.nan, gone))["speed"][41])   # the average itself would have given one


def test_closing_speeds_obey_the_same_rule():
    n = 120; frames = np.arange(n); me = _standing([1.0, 5.0], frames); Hs = {f: H_CM for f in range(n)}
    others = {f: (np.array([1, 2]), np.array([[1.0, 5.0], [1.0, 15.0 - 2.0 * f / 30]])) for f in range(n)} | {"_own": 1}; teams = {1: "team_a", 2: "team_b"}; names = ("closing_speed_nearest_mps", "closing_speed_nearest_opponent_mps")
    few_filled, many = (params.court_signals(frames, me, Hs, params.Registered(range(n), {0}, f), others, teams=teams) for f in (range(50, 55), range(50, 70)))
    for s in names:
        assert few_filled[s][60] == pytest.approx(2.0) and few_filled["uses_filled_closing"][60] and np.isnan(many[s][60]) and many[s][90] == pytest.approx(2.0) and not many["uses_filled_closing"][90]


def test_bridged_files_are_refused_where_registered_frames_are_read_and_when_they_do_not_fit():
    n = 12; H = np.tile(H_CM, (n, 1, 1)); H[9:] = np.nan; row = lambda f: {"frame": f, "camera_source": None if f > 8 else "filled" if f in (4, 5) else "measured", "accepted": f <= 8 and f not in (4, 5)}
    rec = {"limit_frames": 5, "breaks": [0], "rows": [row(f) for f in range(n)]}; reg_rows = [[f, "none" if f in (4, 5) or f > 8 else "search" if f in (0, 6) else "flow", 0.1, 2] for f in range(n)]
    Hm = H.copy(); Hm[[4, 5]] = np.nan; got = params.bridged_frames(rec, H, reg_rows, Hm)
    assert got == set(range(9)) and got.filled == {4, 5} and got.breaks == {0} and params.measured_rows({"rows": reg_rows}) == reg_rows
    for bad in (rec, {"rows": rec["rows"]}, {"rows": [[0, "search"], [1, "filled"]]}):
        with pytest.raises(ValueError, match="bridged"):
            params.measured_rows(bad)
    moved = Hm.copy(); moved[2, 0, 2] += 1e-9; more = H.copy(); more[9] = H_CM; called = json.loads(json.dumps(rec)); called["rows"][4]["accepted"] = True
    for args, why in (((rec, more), "do not belong together"), ((called, H), "accepted"), (({"rows": reg_rows}, H), "not a bridged_rows"), ((rec, H, reg_rows, moved), "same registration"),
                      ((rec, H, [[f, "flow"] for f in range(9)], Hm), "same registration"), ((rec | {"breaks": [0, 3]}, H, reg_rows, Hm), "same registration"), ((rec | {"breaks": []}, H, reg_rows, Hm), "same registration"), ((rec | {"breaks": [0, 6]}, H, reg_rows, Hm), "same registration"),
                      ((rec | {"limit_frames": 1}, H), "more than limit_frames")):
        with pytest.raises(ValueError, match=why):
            params.bridged_frames(*args)
    # a new piece at a jump (frame 2, no gap before it) must still be one in the bridged file: without it a speed would run across the jump
    jump = [[f, "search" if f == 2 else s, *r] for f, s, *r in reg_rows]; assert params.bridged_frames(rec | {"breaks": [0, 2]}, H, jump, Hm).breaks == {0, 2}
    with pytest.raises(ValueError, match="same registration"):
        params.bridged_frames(rec, H, jump, Hm)
    open_end = json.loads(json.dumps(rec)); open_end["rows"][8].update(camera_source="filled", accepted=False)   # a fill with nothing measured after it is an extrapolation
    with pytest.raises(ValueError, match="both sides"):
        params.bridged_frames(open_end, H)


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
    mw = g["windows_with_missing_samples"]; assert mw["speed"]["values"] == sp["catalogue"]["of_frames"] and mw["speed"]["values_beside_a_gap"] == 0 == mw["acceleration"]["values_beside_a_gap"]
    assert mw["closing_speeds"]["readable_with_the_mean"] > 0 and set(mw["pose_rates"]) == {"readable_with_the_mean", "dropped"}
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


def _run_context_md(path, agg_in=None):
    """tools/vision/params_by_possession.py --md path [--agg-in agg_in]: definitions only, no private data is read."""
    import subprocess, sys
    root = Path(__file__).resolve().parents[2]; cmd = [sys.executable, str(root / "tools/vision/params_by_possession.py"), "--md", str(path)] + (["--agg-in", str(agg_in)] if agg_in else [])
    r = subprocess.run(cmd, capture_output=True, text=True, env={"PYTHONPATH": str(root / "src")}); assert r.returncode == 0, r.stderr
    return Path(path).read_text()


def _split_catalogue_page(text):
    """The published page -> (per-track part with the total line taken out, the total line, the context part from the marker on).
    ONE marker line splits the page: context.BEGIN. Above it stands what tools/vision/params_run.py --md writes
    (params.markdown) plus one line of tools/vision/params_by_possession.py, the total line, as third line under the title."""
    from msu_alpha.vision import context
    redo = ("results/vision/params_catalogue.md has no context sections: tools/vision/params_run.py --md rewrites the whole file and drops them. Run "
            "`tools/vision/params_by_possession.py --md results/vision/params_catalogue.md --agg-in results/vision/params_context_G30.json` after it.")
    assert text.count(context.BEGIN) == 1 and text.count(context.END) == 1, redo
    i = text.index(context.BEGIN); head, tail = text[:i], text[i:]
    rows = head.split("\n")
    assert rows[0].startswith("# ") and rows[1] == "" and rows[3] == "", "the total line is the third line, between two empty lines, under the title"
    return "\n".join(rows[:2] + rows[4:]), rows[2], tail


def _published_catalogue_page_is_generated(per_track_md):
    """The three parts of results/vision/params_catalogue.md, each against its generator:
    above the marker (total line apart) = params.markdown(...) byte for byte, as before the context sections were added;
    from the marker on = what params_by_possession.py --md makes of results/vision/params_context_G30.json alone;
    the whole page = what that tool makes of a fresh params.markdown(...) text, the order in which the file is regenerated."""
    import tempfile
    from msu_alpha.vision import context
    text = (RESULTS / "params_catalogue.md").read_text(); head, total, tail = _split_catalogue_page(text)
    assert per_track_md.endswith("\n") and not per_track_md.endswith("\n\n")
    assert head == per_track_md + "\n"                                  # the generated per-track part, byte for byte, and one empty line before the marker
    assert tail.endswith(context.END + "\n")                            # nothing stands below the context sections
    n, m = len(params.catalogue()), len(context.catalogue())
    assert f"defined in total: {n + m}**" in total and f"{n} per tracked player" in total and f"{m} by possession and by player pair" in total
    assert f"All {n + m} are tier `computable`" in total and {c["tier"] for c in params.catalogue() + context.catalogue()} == {"computable"}
    assert "params_run.py --md" in total and "params_by_possession.py --md results/vision/params_catalogue.md --agg-in results/vision/params_context_G30.json" in total
    assert total.index("params_run.py --md") < total.index("params_by_possession.py --md")          # the order matters: the first drops what the second writes
    with tempfile.TemporaryDirectory() as d:
        alone = _run_context_md(Path(d) / "alone.md", RESULTS / "params_context_G30.json")           # no file there: the tool's own output and nothing else
        assert alone == total + "\n\n" + tail
        fresh = Path(d) / "fresh.md"; fresh.write_text(per_track_md)                                 # what params_run.py --md leaves behind
        assert context.BEGIN not in per_track_md and total not in per_track_md                       # ... holds neither, so the regeneration needs the second step
        assert _run_context_md(fresh, RESULTS / "params_context_G30.json") == text
        assert _run_context_md(fresh, RESULTS / "params_context_G30.json") == text                   # and a second run changes nothing
    agg = json.loads((RESULTS / "params_context_G30.json").read_text())
    assert agg["counts"]["defined"] == m and [p["name"] for p in agg["parameters"]] == [c["name"] for c in context.catalogue()] and agg["tier"] == "computable"
    assert all(f"| `{c['name']}` |" in tail for c in context.catalogue()) and "NOT yet sections" not in text and "are NOT yet" not in text


def test_catalogue_page_check_fails_on_a_dropped_or_edited_part(monkeypatch, tmp_path):
    """Known answers for the page check on copies of the published page: the page itself passes; a page as params_run.py --md leaves it
    (no total line, no context sections), a hand edit above the marker, one below it, a stale total and text after the end
    marker each fail."""
    from msu_alpha.vision import context
    good = (RESULTS / "params_catalogue.md").read_text(); head, total, tail = _split_catalogue_page(good)
    per_track = head[:-1]; folder = tmp_path / "results"; folder.mkdir()
    (folder / "params_context_G30.json").write_text((RESULTS / "params_context_G30.json").read_text())
    assert head.split("\n")[0] == "# Vision parameter catalogue" and good == head[:len("# Vision parameter catalogue\n\n")] + total + "\n\n" + head[len("# Vision parameter catalogue\n\n"):] + tail
    def check(page):
        import sys
        (folder / "params_catalogue.md").write_text(page)
        with monkeypatch.context() as m:
            m.setattr(sys.modules[__name__], "RESULTS", folder); _published_catalogue_page_is_generated(per_track)
    check(good)
    bad = {"as params_run.py --md leaves it": per_track,
           "total line dropped": good.replace(total + "\n\n", "", 1),
           "edit above the marker": good.replace("## Ground point", "## Ground point (edited)", 1),
           "edit below the marker": good.replace("| `pair_common_s` | s |", "| `pair_common_s` | min |", 1),
           "stale total": good.replace(total, total.replace("559", "560"), 1) if "559" in total else good.replace(total, total + " x", 1),
           "text after the end marker": good + "\nadded by hand\n",
           "two context sections": good + "\n" + tail}
    for what, page in bad.items():
        assert page != good, what
        with pytest.raises(AssertionError):
            check(page)
    assert context.BEGIN in good and good.index(total) < good.index("Generated from") < good.index(context.BEGIN)   # the total stands near the top


def test_review_catalogue_page_parts_from_independent_sources_and_more_damage(monkeypatch, tmp_path):
    """Review. The page check above goes through the tool; here the three parts are rebuilt WITHOUT it, so a tool that
    silently dropped or changed text would not be its own witness: the context part is context.markdown of the published
    aggregate with at most the one stale entry taken out, and every other entry of that aggregate's not_done list is on the page.
    Then more damaged pages that the page check must refuse: total line moved under the first paragraph, moved below the
    marker, a trailing blank on it, the two parts in the wrong order, the end marker cut off, a context row removed, the
    empty line before the marker removed, and an aggregate whose parameter list is not the code's."""
    import sys
    from msu_alpha.vision import context
    good = (RESULTS / "params_catalogue.md").read_text(); head, total, tail = _split_catalogue_page(good); per_track = head[:-1]
    agg = json.loads((RESULTS / "params_context_G30.json").read_text())
    stale = [t for t in agg["not_done"] if t.startswith("The two families are NOT yet sections")]; kept = [t for t in agg["not_done"] if t not in stale]
    assert len(stale) <= 1 and tail == context.markdown(agg | {"not_done": kept}) and all(f"- {t}\n" in tail for t in kept)
    n, m = len(params.catalogue()), len(context.catalogue())
    assert (n, m, n + m) == (483, 76, 559) and total.count("559") == 2 and good.count("**Parameters defined in total: ") == 1   # the numbers of the board row and of record 04
    assert sum(1 for row in tail.split("\n") if row.startswith("| `")) == m and good.count("\n") == per_track.count("\n") + 3 + tail.count("\n")
    assert len(total) == len(total.strip()) and "\n" not in total and good.split("\n").index(total) == 2 and "/Users/" not in good and "@" not in good
    folder = tmp_path / "results"; folder.mkdir(); agg_text = (RESULTS / "params_context_G30.json").read_text()
    def check(page, aggregate=agg_text):
        (folder / "params_catalogue.md").write_text(page); (folder / "params_context_G30.json").write_text(aggregate)
        with monkeypatch.context() as mp:
            mp.setattr(sys.modules[__name__], "RESULTS", folder); _published_catalogue_page_is_generated(per_track)
    check(good)
    title = "# Vision parameter catalogue\n\n"; body = per_track[len(title):]; first, rest = body.split("\n\n", 1)
    row = next(r for r in tail.split("\n") if r.startswith("| `pair_"))
    bad = {"total under the first paragraph": title + first + "\n\n" + total + "\n\n" + rest + "\n" + tail,
           "total below the marker": per_track + "\n" + tail.replace(context.BEGIN + "\n", context.BEGIN + "\n\n" + total + "\n", 1),
           "trailing blank on the total": good.replace(total + "\n", total + " \n", 1),
           "context part first": title + total + "\n\n" + tail + "\n" + body,
           "end marker cut off": good[:good.index(context.END)],
           "a context row removed": good.replace(row + "\n", "", 1),
           "no empty line before the marker": good.replace("\n\n" + context.BEGIN, "\n" + context.BEGIN, 1)}
    for what, page in bad.items():
        assert page != good, what
        with pytest.raises(AssertionError):
            check(page)
    other = dict(agg); other["parameters"] = agg["parameters"][:-1]; other["counts"] = dict(agg["counts"], defined=m - 1)
    with pytest.raises(AssertionError):
        check(good, json.dumps(other))                                                                # the aggregate must hold the code's parameters


def test_published_catalogue_files_match_the_code():
    """results/vision/params_catalogue.md and the G30 and G31 json files are generated; a hand edit or a stale run fails here.
    The page has two writers (see _published_catalogue_page_is_generated): the per-track part above the marker line and the
    context sections from the marker line on."""
    run = json.loads((RESULTS / "params_catalogue_G30.json").read_text()); error = json.loads((RESULTS / "param_error_G30.json").read_text())
    test = json.loads((RESULTS / "params_catalogue_G31.json").read_text()); confirm = test["standing_speed_confirmation"]
    cat = params.catalogue()
    assert run["counts"] == error["counts"] == params.counts(error["cards"]) and run["counts"]["defined"] == len(cat) == len(run["parameters"])
    assert [p["name"] for p in run["parameters"]] == [c["name"] for c in cat] == list(error["cards"]) == [p["name"] for p in test["parameters"]]
    assert run["tiers"] == test["tiers"] == {"computable": len(cat)} and {c["tier"] for c in error["cards"].values()} == {"computable"}
    assert sum(run["parameters_by_group"].values()) == len(cat) and run["signals"] == len(params.SIGNALS)
    assert all(isinstance(c["error"], (int, float)) and {"n", "coverage", "tier"} <= set(c) or c["error"] == "unmeasurable" for c in error["cards"].values())
    kin = json.loads((RESULTS / "kinematics_in_params.json").read_text())
    _published_catalogue_page_is_generated(params.markdown(run, error, test, kin))
    assert run["court_kinematics"]["smoother"] == test["court_kinematics"]["smoother"] == params.DEFAULT_SMOOTHER == kin["default_in_code"]
    # the guards hold on both clips: no speed frame beyond the stated limit is left, and the counts by cause are there
    for r in (run, test):
        assert r["impossible_values"]["speed_over_10_mps"]["catalogue"]["frames"] == 0 == r["outside_stated_limits"]["speed_mps"]["share"]
        assert r["guards"]["shared_poses"]["max_joint_distance_in_box_heights"] == params.SHARED_POSE_MAX
        mw = r["guards"]["windows_with_missing_samples"]
        for kind, sig in (("speed", "speed_mps"), ("acceleration", "accel_abs_mps2")):
            assert 0 < mw[kind]["values_beside_a_gap"] < mw[kind]["values"] == r["plausibility"][sig]["frames"] and mw[kind]["change_from_the_mean"]["max"] > 0
        assert all(0 < mw[k]["dropped"] < mw[k]["readable_with_the_mean"] for k in ("closing_speeds", "pose_rates"))
        assert set(r["mean_share_of_tracks_with_a_value_by_group"]) == set(params.GROUP_TITLES) and r["plausibility"]["speed_mps"]["p100"] <= 10
    # the confirmation: G30 fits, G31 tests, the verdict follows from the ratio, no error cards and no team labels on the test clip
    assert confirm["fit_game"] == "G30" and confirm["game"] == "G31" and confirm["bounds"] == [0.67, 1.5] and confirm["met"] is (0.67 <= confirm["ratio"] <= 1.5)
    assert test["error_cards"] is None and test["counts"]["measured"] == 0 and test["teams"]["used"] is False and test["standing_speed_confirmation"]["segments"] > 0
    for name in ("params_catalogue_G30.json", "params_catalogue_G31.json", "param_error_G30.json", "params_catalogue.md", "kinematics_in_params.json"):
        text = (RESULTS / name).read_text(); assert "/Users/" not in text and "MSU-Alpha-3-private" not in text and "params_per_track" not in text


# ---------- one ground point and two smoothers (decision records 01 and 04)

H_VIEW = np.array([[60.0, -25.0, 640.0], [4.0, 18.0, 250.0], [0.0, 0.012, 1.0]])  # court m -> px with a vanishing line


def test_rts_setting_is_the_one_the_most_simulation_conditions_chose():
    fold = lambda sigma, up, lo: {"sigma_px_fitted_on_tuning_blocks": sigma, "settings": {"upper": {"cv_rts": {"q": up[0]}, "ca_rts": {"q": up[1]}}, "lower": {"cv_rts": {"q": lo[0]}, "ca_rts": {"q": lo[1]}}}}
    sim = {"folds": [fold(1.5, (0.1, 1.0), (0.3, 3.0)), fold(2.5, (0.1, 1.0), (0.1, 9.0))]}
    every = params.rts_settings_in_sim(sim)
    assert [(c["model"], c["q"], c["sigma_px"], c["chosen_in"]) for c in every] == [
        ("cv", 0.1, 1.5, ["fold1_upper"]), ("ca", 1.0, 1.5, ["fold1_upper"]), ("cv", 0.3, 1.5, ["fold1_lower"]), ("ca", 3.0, 1.5, ["fold1_lower"]),
        ("cv", 0.1, 2.5, ["fold2_upper", "fold2_lower"]), ("ca", 1.0, 2.5, ["fold2_upper"]), ("ca", 9.0, 2.5, ["fold2_lower"])]
    got = params.rts_setting_from_sim(sim)
    assert (got["model"], got["q"], got["sigma_px"], got["chosen_in"], got["name"]) == ("cv", 0.1, 2.5, ["fold2_upper", "fold2_lower"], "cv_rts_q0.1_sigma2.5")
    # a tie in the count goes to the model with the lower mean gate ratio, whatever the order of the file
    tie = {"folds": [fold(1.5, (0.1, 1.0), (0.1, 1.0))], "overall": {"gate_ratio": {"cv_rts": [1.6, 1.8], "ca_rts": [1.5, 1.7]}}}
    assert params.rts_setting_from_sim(tie)["model"] == "ca" and params.rts_setting_from_sim(tie | {"overall": {}})["model"] == "cv"
    # the constants in code are what the rule gives on the published simulation file, which is named as their source
    pub = params.rts_setting_from_sim(json.loads((RESULTS.parents[1] / params.RTS_SOURCE).read_text()))
    assert (pub["model"], pub["q"], pub["sigma_px"]) == (params.RTS_MODEL, params.RTS_Q, params.RTS_SIGMA_PX) and len(pub["chosen_in"]) == 2
    assert params.DEFAULT_SMOOTHER in params.SMOOTHERS == ("moving_average", "rts") and params.GROUND_VARIANT == "ankle_fallback"


def test_the_ground_point_of_the_catalogue_is_the_one_of_ground_py():
    """One definition: court_ground_point gives exactly what msu_alpha.vision.ground gives for the same track."""
    from msu_alpha.vision import ground
    T = 60; frames = np.r_[np.arange(40), np.arange(50, 70)]; xy = np.stack([-3.0 + 0.1 * np.arange(T), 4.0 + 0.2 * np.arange(T)], 1)
    foot = court.apply_h(H_VIEW, xy); boxes = np.stack([foot[:, 0] - 15, foot[:, 1] - 120, foot[:, 0] + 15, foot[:, 1]], 1)
    kp = _pose(boxes, dy=12.0, dx=2.0); conf = np.ones((T, 17)); conf[20:30, params.L_AN] = 0.1  # ten frames fall back to the box with the ankle offset
    Hs = np.stack([H_VIEW] * 70); reg = set(range(70)) - {5, 6}
    c = court.court_block(); bounds = (-c["sideline_x_m"] - 1.5, c["sideline_x_m"] + 1.5, c["end_line_y_m"] - 1.5, c["far_end_line_y_m"] + 1.5)
    registered = np.array([f in reg for f in range(70)])
    want = ground.court_ground(frames, boxes, Hs, registered, kp, conf, bounds=bounds)
    for variant in ground.VARIANTS:
        g = params.court_ground_point(frames, boxes, Hs, reg, kp, conf, variant)
        assert np.array_equal(g["xy"], want[variant]["xy"], equal_nan=True) and np.array_equal(g["px"], want[variant]["px"], equal_nan=True)
        assert np.isnan(g["H"][[5, 6]]).all() and np.isfinite(g["H"][[0, 7]]).all()
    g = params.court_ground_point(frames, boxes, Hs, reg, kp, conf)
    assert sorted(set(g["src"].tolist())) == [params.GP_BOX_OFFSET, params.GP_ANKLE] and np.isnan(g["xy"][[5, 6]]).all() and np.isfinite(g["xy"][7]).all()
    xy2, src2 = params.court_positions(frames, boxes, {f: H_VIEW for f in range(70)}, reg, kp, conf)  # a dict of homographies reads the same
    assert np.array_equal(xy2, g["xy"], equal_nan=True) and np.array_equal(src2, g["src"])
    assert np.array_equal(params.court_signals(frames, boxes, Hs, reg, kp=kp, conf=conf, smoother="moving_average")["x_m"],
                          params._smooth(g["xy"][:, 0], 15, frames), equal_nan=True)  # and court_signals smooths that very point


def test_court_kinematics_known_answers_for_both_smoothers():
    from msu_alpha.vision import kinematics as kin
    T = 90; frames = np.arange(T); xy = np.stack([np.full(T, 1.0), 2.0 + 3.0 * frames / params.FPS], 1)  # 3 m/s along the court, no noise
    ma = params.court_kinematics(frames, xy, "moving_average"); rts = params.court_kinematics(frames, xy, "rts")
    assert np.isfinite(ma["speed"]).sum() == T - 24 and np.isfinite(ma["accel_abs"]).sum() == T - 62 and np.allclose(ma["speed"][12:-12], 3.0)
    assert np.isfinite(rts["speed"]).all() and np.allclose(rts["speed"], 3.0, atol=1e-3) and np.allclose(rts["y"], xy[:, 1], atol=1e-3)  # every sample, the ends too
    assert np.nanmax(np.abs(rts["accel_t"])) < 0.05 and np.nanmax(rts["accel_abs"]) < 0.05 and (rts["piece"] == 0).all() and (ma["piece"] == 0).all()
    assert all(np.array_equal(params.court_kinematics(frames, xy)[k], params.court_kinematics(frames, xy, params.DEFAULT_SMOOTHER)[k], equal_nan=True) for k in ma)
    with pytest.raises(ValueError, match="smoother must be one of"):
        params.court_kinematics(frames, xy, "savgol")
    # it is the smoother of kinematics.py with the frozen settings, run by run
    rng = np.random.default_rng(3); noisy = xy + rng.normal(0, 0.05, xy.shape); R = np.full(T, 0.05 ** 2)
    want = kin.smooth_track(frames, noisy, R, params.FPS, params.RTS_MODEL, params.RTS_Q, params.RTS_MAX_STEP_M, params.RTS_MIN_LEN)
    got = params.court_kinematics(frames, noisy, "rts", R=R)
    assert np.allclose(got["speed"], want["speed_mps"]) and np.allclose(got["accel_t"], want["accel_mps2"]) and np.allclose(got["accel_abs"], np.hypot(want["ax"], want["ay"]))
    other = params.court_kinematics(frames, noisy, "rts", R=R, rts={"model": "ca", "q": 10.0, "sigma_px": 9.9})  # another setting is another reading
    assert np.allclose(other["speed"], kin.smooth_track(frames, noisy, R, params.FPS, "ca", 10.0)["speed_mps"]) and not np.allclose(other["speed"], got["speed"])
    assert np.std(got["speed"]) < np.std(np.hypot(*np.diff(noisy, axis=0).T) * params.FPS) / 5  # and it does smooth
    # a hole in the frame numbers, a registration break, a missing position and a 1 m step each end a piece; nothing is carried across
    f2 = np.r_[np.arange(30), np.arange(60, 90)]; two = np.r_[np.tile([1.0, 4.0], (30, 1)), np.tile([1.0, 16.0], (30, 1))]
    r = params.court_kinematics(f2, two, "rts")
    assert np.allclose(r["speed"], 0.0, atol=1e-9) and set(np.round(r["y"], 9)) == {4.0, 16.0} and r["piece"].tolist() == [0] * 30 + [1] * 30
    still = np.tile([1.0, 4.0], (60, 1)); still[30:] += [6.0, 0.0]
    assert np.nanmax(params.court_kinematics(np.arange(60), still, "rts", breaks={30})["speed"]) < 1e-9  # a new registration 6 m away is not a sprint
    r = params.court_kinematics(np.arange(60), still, "rts")  # without the break the 6 m step is above RTS_MAX_STEP_M: still two pieces
    assert np.nanmax(r["speed"]) < 1e-9 and r["piece"].tolist() == [0] * 30 + [1] * 30
    creep = np.stack([1.0 + 0.9 * (np.arange(60) >= 30), np.full(60, 4.0)], 1)  # a 0.9 m step is under the limit: one piece, and it reads as motion
    r = params.court_kinematics(np.arange(60), creep, "rts"); assert (r["piece"] == 0).all() and np.nanmax(r["speed"]) > 1.0
    gap = np.tile([1.0, 4.0], (40, 1)); gap[20] = np.nan; gap[37] = np.nan  # pieces of 20, 16 and 2 samples: the last is under RTS_MIN_LEN
    r = params.court_kinematics(np.arange(40), gap, "rts")
    assert np.isfinite(r["speed"]).tolist() == [True] * 20 + [False] + [True] * 16 + [False] * 3 and len(set(r["piece"].tolist())) == 2 + 4
    r = params.court_kinematics(np.arange(4), np.tile([1.0, 4.0], (4, 1)), "rts"); assert np.isnan(r["speed"]).all() and len(r["x"]) == 4
    assert len(params.court_kinematics(np.zeros(0, int), np.zeros((0, 2)), "rts")["speed"]) == 0


def test_court_signals_with_the_rts_smoother():
    frames, boxes, Hs, ok = _walker(3.0, T=120)
    S = params.court_signals(frames, boxes, Hs, ok, smoother="rts"); M = params.court_signals(frames, boxes, Hs, ok, smoother="moving_average")
    assert np.isfinite(S["speed_mps"]).all() and np.allclose(S["speed_mps"], 3.0, atol=1e-3) and np.isfinite(M["speed_mps"]).sum() == 120 - 24
    assert np.nanmax(np.abs(S["accel_mps2"])) < 0.05 and np.nanmax(S["accel_abs_mps2"]) < 0.05 and np.allclose(S["x_m"], 1.0, atol=1e-6)
    assert np.nanmax(S["moving_fast"]) == 0 and np.nanmax(S["standing"]) == 0 and np.allclose(S["turn_rate_dps"][np.isfinite(S["turn_rate_dps"])], 0.0, atol=1e-3)
    assert np.array_equal(S["box_height_px"], M["box_height_px"]) and set(S) == set(M)  # same signals, and the box signals do not depend on the smoother
    D = params.court_signals(frames, boxes, Hs, ok)
    assert all(np.array_equal(D[k], (S if params.DEFAULT_SMOOTHER == "rts" else M)[k], equal_nan=True) for k in D)
    with pytest.raises(ValueError):
        params.court_signals(frames, boxes, Hs, ok, smoother="kalman")
    # an id lost for 30 frames and revived 12 m away: no speed, no position in between, and no turn across the two pieces
    f2 = np.r_[np.arange(90), np.arange(120, 210)]; b2 = _standing(np.r_[np.tile([1.0, 4.0], (90, 1)), np.tile([1.0, 16.0], (90, 1))], f2)
    H2 = {f: H_CM for f in range(210)}; S = params.court_signals(f2, b2, H2, set(range(210)), smoother="rts")
    assert np.isfinite(S["speed_mps"]).all() and np.nanmax(S["speed_mps"]) < 1e-9 and set(np.round(S["y_m"], 6)) == {4.0, 16.0} and np.nanmin(S["standing"]) == 1
    # two straight runs at right angles in one run of frames, joined by a 3 m jump: the turn rate never reads the 90 degrees between the pieces
    a = np.stack([1.0 + 2.0 * np.arange(40) / 30, np.full(40, 4.0)], 1); b = np.stack([np.full(40, 8.0), 4.0 + 2.0 * np.arange(40) / 30], 1)
    S = params.court_signals(np.arange(80), _standing(np.r_[a, b], np.arange(80)), H2, set(range(80)), smoother="rts")
    t = S["turn_rate_dps"]; assert np.isfinite(t).sum() == 2 * (40 - 10) and np.nanmax(np.abs(t)) < 1.0 and np.allclose(S["speed_mps"], 2.0, atol=0.01)
    # the weight of a sample follows what a pixel is worth on the floor: through a perspective view the frozen pixel noise is used
    T = 80; fr = np.arange(T); xy = np.stack([-3.0 + 0.05 * fr, 6.0 + 0.1 * fr], 1); foot = court.apply_h(H_VIEW, xy)
    rng = np.random.default_rng(5); foot = foot + rng.normal(0, 2.0, foot.shape); bx = np.stack([foot[:, 0] - 15, foot[:, 1] - 120, foot[:, 0] + 15, foot[:, 1]], 1)
    S = params.court_signals(fr, bx, {f: H_VIEW for f in fr}, set(fr.tolist()), smoother="rts")
    true = np.hypot(0.05, 0.1) * params.FPS
    assert abs(np.median(S["speed_mps"]) - true) < 0.3 and np.isfinite(S["speed_mps"]).all()
    loose = params.court_signals(fr, bx, {f: H_VIEW for f in fr}, set(fr.tolist()), smoother="rts", rts={"sigma_px": 0.05})  # told the pixels are exact, it follows the jitter
    assert np.std(loose["speed_mps"]) > 2 * np.std(S["speed_mps"])


def _kin_fixture(choice="moving_average", confirmation=None):
    pair = lambda a, b: {"rts": a, "moving_average": b, "rts_minus_moving_average": round(a - b, 3), "difference_ci95": [-0.1, 0.2], "segments": 8, "frames": 400}
    lim = lambda s, n: {"share": s, "frames": n}
    cov = lambda n, sh: {"speed": {"frames": n, "share_of_frames_with_a_court_position": sh}, "accel_abs": {"frames": n, "share_of_frames_with_a_court_position": sh / 2}}
    comp = {"game": "G30", "standing": {"segments": 8, "tracks": 5, "frames": 400, "speed_mps": {"p95_on_frames_both_have": pair(0.31, 0.42)},
                                        "accel_vector_mps2": {"p95_on_frames_both_have": pair(1.25, 0.55)}, "accel_tangential_abs_mps2": {"p95_on_frames_both_have": pair(0.8, 0.4)}},
            "coverage": {"track_frames_with_a_court_position": 1000, "rts": cov(930, 0.93), "moving_average": cov(610, 0.61)},
            "impossible_values": {"limits": {"speed_mps": 10.0, "accel_abs_mps2": 10.0}, "rts": {"speed_over_limit": lim(0.0125, 930), "accel_abs_over_limit": lim(0.0, 930)},
                                  "moving_average": {"speed_over_limit": lim(0.0, 610), "accel_abs_over_limit": lim(0.0, 300)}}}
    return {"ground_point": {"variant": "ankle_fallback"}, "default_in_code": choice, "fit": comp, "choice": {"choice": choice, "why": "Because of the numbers."}, "confirmation": confirmation,
            "smoothers": {"moving_average": {"speed_window_and_lag_frames": [15, 5], "accel_window_and_lag_frames": [31, 8]},
                          "rts": {"model": "cv", "q": 0.1, "sigma_px": 2.84, "source": "results/vision/kinematics_sim.json", "chosen_in": ["a", "b"], "tuning_conditions": 4}}}


def test_markdown_has_the_court_kinematics_section_only_with_a_comparison():
    assert "## Court kinematics" not in params.markdown()
    md = params.markdown(kin=_kin_fixture())
    assert "## Court kinematics" in md and "**The default is `moving_average`.**" in md and "Choice: `moving_average`. Because of the numbers." in md
    assert "rts 0.31 against moving average 0.42 (difference -0.11, 95% interval -0.1 to 0.2" in md and "8 segments on 5 tracks (400 frames)" in md
    assert "speed 1.25% of 930 frames with rts against none of 610 with the moving average" in md and "speed on 93% with rts against 61%" in md
    assert "model `cv`, q = 0.1, pixel noise 2.84 px" in md and "(2 of 4)" in md and "Confirmation on a second clip: not run." in md
    assert all(t in md for t in params.CANNOT_SHOW) and "no position truth" in md and "Against this stands the simulation" not in md
    sim = {"source": "results/vision/kinematics_sim.json", "conditions": ["a", "b", "c"], "gate_ratio": {"moving_average_current": [3.1, 3.0, 3.2], "cv_rts": [1.5, 1.8, 1.4]}}
    md = params.markdown(kin=_kin_fixture() | {"simulation": sim})
    assert "worst line over its threshold 3.0 to 3.2 over 3 conditions, against 1.4 to 1.8 for this RTS model; 1.0 or less passes, nothing passes" in md and "position truth (clicked foot contacts) is needed" in md
    conf = {"game": "G31", "enough_standing_segments": False, "comparison": {"standing": {"segments": 2}}, "verdict": {"standing_speed_p95_not_higher_with_rts": "not readable", "speed_frames_not_fewer_with_rts": "confirms"}}
    md = params.markdown(kin=_kin_fixture("rts", conf))
    assert "**The default is `rts`.**" in md and "Confirmation on G31 with everything frozen (nothing chosen there): 2 standing segments, too few to read the standing checks (known beforehand from the ground-point test of that clip)." in md and "whichever way that answer went" in md
    assert "standing speed p95 not higher with rts: not readable; speed frames not fewer with rts: confirms." in md and "not run" not in md


def test_published_kinematics_comparison_matches_the_code():
    """results/vision/kinematics_in_params.json is generated: the default in code is the choice its rule gives on the fitting
    clip, the RTS constants are the simulation's, and the confirmation is a reading of the stored numbers, nothing else."""
    from msu_alpha.vision import param_error as pe
    kin = json.loads((RESULTS / "kinematics_in_params.json").read_text()); fit, ch, cf = kin["fit"], kin["choice"], kin["confirmation"]
    assert kin["tier"] == "computable" and kin["default_in_code"] == params.DEFAULT_SMOOTHER == ch["choice"] and ch["matches_default_in_code"] is True
    again = pe.choose_smoother(fit); assert again["choice"] == ch["choice"] and again["checks"] == ch["checks"] and ch["rule"] == pe.CHOICE_RULE and ch["why"] == pe.choice_text(again, fit)
    r = kin["smoothers"]["rts"]; assert (r["model"], r["q"], r["sigma_px"]) == (params.RTS_MODEL, params.RTS_Q, params.RTS_SIGMA_PX) and r["code_matches_rule"] is True and r["source"] == params.RTS_SOURCE
    assert kin["smoothers"]["moving_average"]["speed_window_and_lag_frames"] == list(params.MA_SPEED) and kin["ground_point"]["variant"] == params.GROUND_VARIANT
    st = fit["standing"]; assert fit["game"] == "G30" and st["rule"] == pe.HIP_RULE
    ref = json.loads((RESULTS / "ground_point_G30.json").read_text())  # the same rule gives the same standing segments as the ground-point test
    assert (st["segments"], st["tracks"], st["frames"]) == tuple(ref["standing"][pe.HIP_RULE["name"]][k] for k in ("segments", "tracks", "frames"))
    assert ref["standing_definition"]["net_speed_window_frames"] == pe.HIP_RULE["net_speed_window_frames"] and ref["standing_definition"]["hip_min_conf"] == pe.HIP_RULE["hip_min_conf"]
    assert all(ref["standing"][pe.HIP_RULE["name"]][k] == pe.HIP_RULE[k] for k in ("net_speed_limit_mps", "min_segment_frames"))
    for m in params.SMOOTHERS:  # every share comes with its n
        assert fit["impossible_values"][m]["speed_over_limit"]["frames"] == fit["coverage"][m]["speed"]["frames"] <= fit["coverage"]["track_frames_with_a_court_position"]
    assert cf["game"] == "G31" and "frozen" in cf and pe.confirm_smoother(ch, cf["comparison"])["verdict"] == cf["verdict"]
    assert cf["enough_standing_segments"] is (cf["comparison"]["standing"]["segments"] >= pe.MIN_STANDING_SEGMENTS)
    assert kin["cannot_show"] == list(params.CANNOT_SHOW) and any("truth" in t for t in kin["not_done"]) and "validated" in kin["note"]


def _clip_with_poses(folder, tracks, T, cam_shift=0.0):
    """_write_clip plus a keypoint cache (a standing skeleton in every box) and a camera-motion cache (a still camera)."""
    args = _write_clip(folder, tracks, T)
    rows = [(int(f), t, b) for t, (fr, bx) in tracks.items() for f, b in zip(fr, bx)]
    kp = np.array([_skeleton((b[0] + b[2]) / 2, b[3]) for _, _, b in rows]); kp[~np.isfinite(kp)] = 0.0
    np.savez(folder / "kp.npz", frame=[r[0] for r in rows], track=[r[1] for r in rows], kp=kp, conf=np.ones((len(rows), 17)), box=np.array([r[2] for r in rows]))
    np.savez(folder / "dets.npz", cam_frame=np.arange(T), cam=np.tile([1.0, 0, cam_shift, 0, 1.0, 0], (T, 1)))
    return args + ["--kp", str(folder / "kp.npz"), "--cam", str(folder / "dets.npz")]


def test_the_tool_compares_the_smoothers_and_confirms_without_choosing(tmp_path):
    import subprocess, sys
    root = RESULTS.parents[1]; tool = [sys.executable, str(root / "tools/vision/params_run.py")]
    run = lambda *more: subprocess.run(tool + [str(m) for m in more], capture_output=True, text=True, env={"PYTHONPATH": str(root / "src")})
    (tmp_path / "fit").mkdir(); (tmp_path / "test").mkdir(); kinf = tmp_path / "kin.json"
    fit = _clip_with_poses(tmp_path / "fit", _still_world(8, 2.0, seed=1)[0], 150); test = _clip_with_poses(tmp_path / "test", _still_world(3, 2.0, seed=2)[0], 150)
    r = run(*fit[:6], "--out", tmp_path / "x", "--game", "G30", "--kinematics", kinf)
    assert r.returncode != 0 and "needs --game" in r.stderr and not (tmp_path / "x").exists()  # no hips and no camera motion: refused before anything is made
    r = run(*test, "--out", tmp_path / "x", "--game", "G31", "--kinematics", kinf, "--fit-game", "G30", *[x.replace("--", "--fit-") if x.startswith("--") else x for x in fit[:6]])
    assert r.returncode != 0 and "does not exist" in r.stderr  # a confirmation without the fitting clip's file
    r = run(*fit, "--out", tmp_path / "o", "--agg", tmp_path / "agg.json", "--md", tmp_path / "cat.md", "--game", "G30", "--kinematics", kinf, "--draws", 3)
    assert r.returncode == 0, r.stderr
    kin = json.loads(kinf.read_text()); st = kin["fit"]["standing"]; cov = kin["fit"]["coverage"]
    assert kin["fit"]["game"] == "G30" and kin["confirmation"] is None and kin["default_in_code"] == params.DEFAULT_SMOOTHER and kin["smoothers"]["rts"]["code_matches_rule"] is True
    assert st["segments"] == 8 and st["tracks"] == 8 and st["frames"] == 8 * (150 - 30) and st["enough_segments_to_read"] is True  # the hips never move: every sample with a full 1 s window
    assert cov["track_frames_with_a_court_position"] == 8 * 150 == cov["rts"]["speed"]["frames"] and cov["moving_average"]["speed"]["frames"] == 8 * (150 - 24)
    assert kin["choice"]["choice"] in params.SMOOTHERS and kin["choice"]["checks"]["speed_frames_not_fewer_with_rts"] is True and len(st["other_rts_settings_of_the_simulation"]["settings"]) == 7
    assert kin["choice"]["matches_default_in_code"] is (kin["choice"]["choice"] == params.DEFAULT_SMOOTHER)
    assert json.loads((tmp_path / "agg.json").read_text())["court_kinematics"]["smoother"] == params.DEFAULT_SMOOTHER and "## Court kinematics" in (tmp_path / "cat.md").read_text()
    # the page has a second writer: what this tool wrote gets the total line and the context sections from params_by_possession.py --md
    # and keeps every byte; this tool run again on that page (it rewrites the whole file) must be followed by that step again
    from msu_alpha.vision import context
    written = (tmp_path / "cat.md").read_text(); assert context.BEGIN not in written and "defined in total" not in written
    done = _run_context_md(tmp_path / "cat.md"); head, total, tail = _split_catalogue_page(done)
    assert head == written + "\n" and total.startswith(f"**Parameters defined in total: {len(params.catalogue()) + len(context.catalogue())}**") and tail == context.markdown()
    r = run(*fit, "--out", tmp_path / "o", "--md", tmp_path / "cat.md", "--game", "G30", "--kinematics", kinf, "--draws", 3); assert r.returncode == 0, r.stderr
    again = (tmp_path / "cat.md").read_text(); head, total2, tail = _split_catalogue_page(_run_context_md(tmp_path / "cat.md"))
    assert total2 == total and tail == context.markdown() and (head == again + "\n" or again.count(context.BEGIN) == 1)   # one copy of each, whatever the first step left
    text = kinf.read_text(); assert str(tmp_path) not in text and "params_per_track" not in text  # aggregates only
    conf = lambda: run(*test, "--out", tmp_path / "o2", "--agg", tmp_path / "agg2.json", "--game", "G31", "--kinematics", kinf, "--fit-game", "G30", "--draws", 3,
                       *[x.replace("--", "--fit-") if x.startswith("--") else x for x in fit[:6]])
    r = conf()
    if not kin["choice"]["matches_default_in_code"]:  # the synthetic clip may favour the other smoother: then the tool refuses to confirm a default the code does not have
        assert r.returncode != 0 and "run the fitting clip first" in r.stderr
        return
    assert r.returncode == 0, r.stderr
    k2 = json.loads(kinf.read_text()); c = k2["confirmation"]
    assert k2["fit"] == kin["fit"] and k2["choice"] == kin["choice"] and c["game"] == "G31" and c["comparison"]["standing"]["segments"] == 3
    assert c["enough_standing_segments"] is False and c["verdict"]["standing_speed_p95_not_higher_with_rts"] == "not readable" and c["verdict"]["speed_frames_not_fewer_with_rts"] == "confirms"
    r = run(*fit, "--out", tmp_path / "o", "--agg", tmp_path / "agg.json", "--game", "G30", "--kinematics", kinf, "--draws", 3)  # the fitting clip again, unchanged: the confirmation stays
    assert r.returncode == 0 and json.loads(kinf.read_text())["confirmation"] == c



# ---------- added in review

def test_rts_carries_nothing_across_unregistered_frames_or_a_broken_homography():
    """A walker whose frames 50-59 are not registered, and a registered frame whose homography is nan: the rts smoother
    has no value there, a value everywhere else, and each side reads exactly what it reads when it is smoothed alone."""
    frames, boxes, Hs, ok = _walker(3.0, T=120); rng = np.random.default_rng(5); boxes = boxes + np.tile(rng.normal(0, 3.0, (120, 2)), 2)
    part = ok - set(range(50, 60))
    S = params.court_signals(frames, boxes, Hs, part, smoother="rts")
    assert np.isnan(S["speed_mps"][50:60]).all() and np.isfinite(S["speed_mps"][:50]).all() and np.isfinite(S["speed_mps"][60:]).all()
    A = params.court_signals(frames[:50], boxes[:50], Hs, part, smoother="rts"); B = params.court_signals(frames[60:], boxes[60:], Hs, part, smoother="rts")
    for k in ("x_m", "y_m", "speed_mps", "accel_mps2", "accel_abs_mps2"):
        assert np.allclose(S[k][:50], A[k]) and np.allclose(S[k][60:], B[k]), k
    assert np.isnan(S["turn_rate_dps"][45:65]).all()  # no change of heading is read through the hole either
    bad = dict(Hs); bad[70] = np.full((3, 3), np.nan)
    S2 = params.court_signals(frames, boxes, bad, ok, smoother="rts"); M2 = params.court_signals(frames, boxes, bad, ok, smoother="moving_average")
    assert np.isnan(S2["speed_mps"][70]) and np.isfinite(np.delete(S2["speed_mps"], 70)).all() and np.isnan(M2["x_m"][70])
    assert np.allclose(S2["speed_mps"][:70], params.court_signals(frames[:70], boxes[:70], Hs, ok, smoother="rts")["speed_mps"])
    g = params.court_ground_point(frames, boxes, bad, ok)
    assert np.isnan(g["xy"][70]).all() and np.isfinite(np.delete(g["xy"], 70, 0)).all()


def test_a_hard_stop_is_flattened_by_both_smoothers_and_more_by_the_default():
    """What the standing checks cannot see. A noise-free stop from 5 m/s to rest in 0.5 s is 10 m/s^2. The default moving
    average reads under half of it; the rts smoother with the frozen q reads more of it but not all. Synthetic, no noise:
    this says how much each flattens, not which is nearer the truth on real clips."""
    fps = params.FPS; T = 150; t = np.arange(T) / fps
    v = np.where(t < 2.0, 5.0, np.where(t < 2.5, 5.0 - 10.0 * (t - 2.0), 0.0)); xy = np.stack([np.full(T, 1.0), 2.0 + np.cumsum(v) / fps], 1)
    ma = params.court_kinematics(np.arange(T), xy, "moving_average"); rts = params.court_kinematics(np.arange(T), xy, "rts")
    peak = lambda k: float(-np.nanmin(k["accel_t"]))
    assert 4.0 < peak(ma) < 5.0 and peak(ma) < peak(rts) < 10.0 and abs(peak(rts) - 6.45) < 0.2
    assert abs(float(np.nanmax(ma["accel_abs"])) - peak(ma)) < 1e-6  # straight-line braking: the vector is all along the path
    assert int((ma["accel_t"] < -3).sum()) > 15 and int((rts["accel_t"] < -3).sum()) > 15  # and both smear it over more than its 15 frames
    tight = params.court_kinematics(np.arange(T), xy, "rts", R=0.0008)  # a ground point trusted to 3 cm, as near the camera
    assert peak(rts) < peak(tight) < 10.0


def test_published_kinematics_section_is_the_one_the_code_writes_and_says_what_it_did_not_do_blind():
    kin = json.loads((RESULTS / "kinematics_in_params.json").read_text()); md = (RESULTS / "params_catalogue.md").read_text()
    for line in params.kinematics_markdown(kin):
        assert line in md, line[:80]
    imp = kin["fit"]["impossible_values"]
    for m in params.SMOOTHERS:
        for k in ("speed_over_limit", "accel_abs_over_limit"):
            d = imp[m][k]; assert d["share"] == round(d["frames_beyond"] / d["frames"], 4)
    assert imp["moving_average"]["speed_over_limit"]["frames_beyond"] == 0 < imp["rts"]["speed_over_limit"]["frames_beyond"]
    assert imp["rts"]["speed_over_limit_on_frames_both_have"]["frames_beyond"] == 0  # every rts speed over the limit sits where the moving average has no value
    o = kin["fit"]["standing"]["other_rts_settings_of_the_simulation"]
    assert o["settings_read"] == 7 and o["settings_that_would_meet_the_standing_checks"]["accel_vector"] == 0  # the default does not hang on the setting wired in
    assert "not_blind" in kin["smoothers"]["rts"] and "not_blind" in kin["confirmation"] and "not picked blind" in md
    assert "12 no speed, 31 no acceleration" in md and "15 for the acceleration" not in md
