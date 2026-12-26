"""Known-answer tests of the context families (msu_alpha.vision.context): team possession and player pair.
Everything here is synthetic: drawn positions with an answer that can be worked out by hand."""
from pathlib import Path

import numpy as np
import pytest

from msu_alpha.vision import context as cx, court, params

C = court.court_block()
DIV, E0, E1 = C["division_line_centre_y_m"], C["end_line_y_m"], C["far_end_line_y_m"]
FPS = cx.FPS


def _table(paths, T, speeds=None, ids=None):
    """by_frame table from drawn paths: paths[k] = (T, 2) positions of person k; speeds[k] = (T,) or a number."""
    out = {}
    for f in range(T):
        xy = np.array([p[f] for p in paths], float); n = len(paths)
        sp = np.array([np.nan if speeds is None else (speeds[k][f] if np.ndim(speeds[k]) else speeds[k]) for k in range(n)], float)
        out[f] = {"id": np.array(ids if ids is not None else range(n)), "xy": xy, "v": np.full((n, 2), np.nan), "speed": sp}
    return out


def _still(points, T):
    return [np.tile(np.asarray(p, float), (T, 1)) for p in points]


def _state(frames, x, y, fps=FPS):
    """A pair state with exact velocities from the drawn path (np.gradient), no smoothing."""
    frames = np.asarray(frames); x, y = np.asarray(x, float), np.asarray(y, float)
    vx, vy = np.gradient(x) * fps, np.gradient(y) * fps
    return {"frames": frames, "x": x, "y": y, "vx": vx, "vy": vy, "speed": np.hypot(vx, vy)}


# ------------------------------------------------------------------------------------------------------- catalogue

def test_catalogue_form_matches_the_per_track_catalogue():
    cat = cx.catalogue(); nm = [c["name"] for c in cat]
    assert len(set(nm)) == len(nm) == len(cx.PARAMS)
    assert all(c["unit"] and c["definition"] and c["needs"] and c["tier"] == "computable" == params.TIER for c in cat)
    assert {"name", "unit", "needs", "definition", "tier"} <= set(params.catalogue()[0]) and {"name", "unit", "needs", "definition", "tier"} <= set(cat[0])
    assert {c["family"] for c in cat} == set(cx.FAMILY_TITLES) == {"possession", "possession_team", "possession_role", "pair"}
    # the label-free families carry no flag; every parameter that reads a team label is flagged and says so in its needs
    for c in cat:
        assert bool(c["flag"]) == ("teams" in c["needs"]) == c["family"].startswith("possession_")
    assert all("G31" in c["flag"] and "unvalidated" in c["flag"] for c in cat if c["flag"])
    assert not set(nm) & {c["name"] for c in params.catalogue()}
    assert not any(w in " ".join(nm).lower() for w in ("face", "skin", "hair", "nose"))


def test_names_and_counts():
    n = cx.counts()
    assert n["defined"] == len(cx.PARAMS) == sum(n["defined_by_family"].values()) and n["measured"] == 0 and n["resolved"] == 0
    assert n["defined_by_family"] == {f: len(cx.names(f)) for f in cx.FAMILY_TITLES}
    assert cx.names("pair")[0] == "pair_common_s" and all(x.startswith("pair_") for x in cx.names("pair"))
    with pytest.raises(ValueError):
        cx.names("team")


def test_every_function_returns_exactly_the_catalogue_names():
    T = 60; tb = _table(_still([(0, 1), (1, 2), (-1, 3), (2, 4), (-2, 5), (0, 6)], T), T, speeds=[1.0] * 6)
    p = cx.possession_params(tb, [(0, T)], teams={0: "team_a", 1: "team_a", 2: "team_a", 3: "team_b", 4: "team_b", 5: "team_b"}, offense="team_a")
    assert set(p) == set(cx.names("possession") + cx.names("possession_team") + cx.names("possession_role"))
    a = _state(np.arange(T), np.zeros(T), np.zeros(T)); b = _state(np.arange(T), np.full(T, 3.0), np.zeros(T))
    assert set(cx.pair_params(a, b, [(0, T)])) == set(cx.names("pair"))
    assert set(cx.possession_params({}, [])) == set(p) and all(v is None for v in cx.possession_params({}, []).values())


# ---------------------------------------------------------------------------------------------------------- inputs

def test_windows_in_clip_cuts_at_the_clip_edges():
    # the clip shows recording seconds 580 to 700 at 30 fps: frame = (seconds - 580) * 30
    assert cx.windows_in_clip([[611.0, 13.5]], 580, 120) == [(930, 1335)]
    assert cx.windows_in_clip([[529.0, 6.5], [577.0, 3.5]], 580, 120) == [(0, 15)]            # only 0.5 s reaches into the clip
    assert cx.windows_in_clip([[689.0, 11.5], [733.0, 9.5], [746.0, 3.5]], 580, 120) == [(3270, 3600)]  # cut at the end
    assert cx.windows_in_clip([[100.0, 20.0]], 580, 120) == [] and cx.windows_in_clip([], 580, 120) == []
    assert cx.windows_in_clip([[600.0, 2.0], [590.0, 1.0]], 580, 120) == [(300, 330), (600, 660)]
    assert cx.windows_in_clip([[10.0, 2.0]], 0, 60, fps=60) == [(600, 720)]


def test_window_frames():
    assert cx.window_frames([(3, 6), (10, 12)]).tolist() == [3, 4, 5, 10, 11]
    assert cx.window_frames([(3, 6), (5, 8)]).tolist() == [3, 4, 5, 6, 7] and len(cx.window_frames([])) == 0


def test_inside_lines():
    x = np.array([0.0, 7.62, 7.7, -7.7, 0.0, 0.0, np.nan]); y = np.array([5.0, 5.0, 5.0, 5.0, -1.7, 27.1, 5.0])
    assert cx.inside_lines(x, y).tolist() == [True, True, False, False, False, False, False]
    assert cx.inside_lines(x, y, margin=0.2).tolist() == [True, True, True, True, True, True, False]


def _walk(x0, speed, T=120, y0=2.0):
    H = np.array([[100.0, 0, 640], [0, 100.0, 100], [0, 0, 1]])  # court m -> px
    frames = np.arange(T); foot = court.apply_h(H, np.stack([np.full(T, x0), y0 + speed * frames / FPS], 1))
    return frames, np.stack([foot[:, 0] - 20, foot[:, 1] - 180, foot[:, 0] + 20, foot[:, 1]], 1), H


def test_track_states_reads_positions_and_speed_like_the_per_track_catalogue():
    f1, b1, H = _walk(1.0, 3.0); f2, b2, _ = _walk(8.5, 2.0)   # the second walks beside the court (sideline at 7.62 m)
    Hs = {f: H for f in f1}; ok = set(f1.tolist())
    S = cx.track_states({1: (f1, b1), 2: (f2, b2)}, Hs, ok)
    ref = params.court_signals(f1, b1, Hs, ok)
    assert np.allclose(S[1]["speed"], ref["speed_mps"], equal_nan=True) and np.allclose(S[1]["y"], ref["y_m"], equal_nan=True)
    v = S[1]["speed"][np.isfinite(S[1]["speed"])]
    assert len(v) > 60 and abs(np.median(v) - 3.0) < 0.05 and abs(np.nanmedian(S[1]["vy"]) - 3.0) < 0.05 and abs(np.nanmedian(S[1]["vx"])) < 1e-6
    assert not np.isfinite(S[2]["x"]).any() and not np.isfinite(S[2]["speed"]).any()            # outside the lines: no value
    out = cx.track_states({2: (f2, b2)}, Hs, ok, in_bounds=False)[2]
    assert abs(np.nanmedian(out["x"]) - 8.5) < 1e-6 and abs(np.nanmedian(out["speed"]) - 2.0) < 0.05
    # a frame that is not registered has no position
    S = cx.track_states({1: (f1, b1)}, Hs, set(range(60)))
    assert not np.isfinite(S[1]["x"][60:]).any() and np.isfinite(S[1]["x"][10:50]).all()


def test_by_frame_keeps_positions_without_a_speed():
    s = {7: {"frames": np.array([0, 1, 2]), "x": np.array([1.0, np.nan, 3.0]), "y": np.array([2.0, 2.0, 2.0]), "vx": np.array([np.nan, 0, 1.0]), "vy": np.zeros(3), "speed": np.array([np.nan, 0, 1.0])},
         9: {"frames": np.array([2, 3]), "x": np.array([0.0, 0.0]), "y": np.array([5.0, 6.0]), "vx": np.zeros(2), "vy": np.full(2, 30.0), "speed": np.full(2, 30.0)}}
    tb = cx.by_frame(s)
    assert sorted(tb) == [0, 2, 3] and tb[0]["id"].tolist() == [7] and np.isnan(tb[0]["speed"][0]) and tb[0]["xy"].tolist() == [[1.0, 2.0]]
    assert sorted(tb[2]["id"].tolist()) == [7, 9] and tb[2]["xy"].shape == (2, 2) and tb[3]["speed"].tolist() == [30.0]


# -------------------------------------------------------------------------------------------------------- geometry

def test_hull_area_spread_and_nearest():
    sq = [(0, 0), (2, 0), (2, 2), (0, 2)]
    assert cx.hull_area(sq) == pytest.approx(4.0) and cx.hull_area(sq + [(1, 1), (0.5, 1.5)]) == pytest.approx(4.0)   # inner points do not count
    assert cx.hull_area([(0, 0), (4, 0), (0, 3)]) == pytest.approx(6.0)
    assert cx.hull_area([(0, 0), (1, 1), (2, 2), (3, 3)]) == 0.0 and cx.hull_area([(0, 0), (1, 1)]) == 0.0 and cx.hull_area([(0, 0)] * 5) == 0.0
    assert cx.spread([(-3, 0), (3, 0), (0, 4), (0, -4)]) == pytest.approx(3.5) and cx.spread([(1, 1)]) == 0.0
    assert cx.nearest_to([(0, 0), (10, 0)], [(3, 4), (10, 1)]).tolist() == pytest.approx([5.0, 1.0])


def test_helpers_longest_run_first_time_thirds():
    assert cx._longest_run([0, 1, 2, 3, 4, 5], [1, 1, 0, 1, 1, 1]) == 3
    assert cx._longest_run([0, 1, 2, 10, 11, 12], [1, 1, 1, 1, 1, 0]) == 3      # a hole in the frame numbers breaks the stretch
    assert cx._longest_run([0, 1], [0, 0]) == 0 and cx._longest_run([], []) == 0
    fr = np.arange(100, 200); valid = np.r_[np.zeros(10, bool), np.ones(90, bool)]
    assert cx._first_time(fr >= 160, valid, fr, 30.0) == pytest.approx(50 / 30)   # from the first VALID frame (110), not the window start
    assert cx._first_time(fr >= 100, valid, fr, 30.0) is None                    # true at the first valid frame: nothing was crossed
    assert cx._first_time(fr >= 500, valid, fr, 30.0) is None and cx._first_time(fr >= 0, np.zeros(100, bool), fr, 30.0) is None
    v = np.r_[np.full(30, 1.0), np.full(30, 9.0), np.full(30, 4.0)]
    assert cx._thirds(v, np.arange(90)) == pytest.approx((3.0, 1.0, 4.0))
    v[70:] = np.nan
    assert cx._thirds(v, np.arange(90)) == (None, None, None)                    # 10 values in the last third: under MIN_SAMPLES


# ------------------------------------------------------------------------------------------------ possession level

SIX = [(-3, 2), (3, 2), (0, 6), (0, -1), (-1, 3), (1, 3)]   # centre (0, 2.5); the first four are the hull


def test_possession_static_group_known_answers():
    T = 90; tb = _table(_still(SIX, T), T, speeds=[0.0, 0.2, 1.0, 2.0, 3.0, 6.0])
    p = cx.possession_params(tb, [(0, T)])
    pts = np.array(SIX, float); d = np.hypot(*(pts - [0, 2.5]).T)
    assert p["valid_s"] == pytest.approx(3.0) and p["first_valid_frame_s"] == 0.0 and p["people_in_bounds__mean"] == 6
    assert p["spread_m__mean"] == pytest.approx(d.mean()) == p["spread_m__min"] == p["spread_m__max"]
    assert p["spread_change_m"] == pytest.approx(0.0) and p["spread_slope_mps"] == pytest.approx(0.0, abs=1e-9) and p["hull_area_change_m2"] == pytest.approx(0.0)
    assert p["spread_across_m__mean"] == pytest.approx(pts[:, 0].std()) and p["spread_along_m__mean"] == pytest.approx(pts[:, 1].std())
    assert p["hull_area_m2__mean"] == pytest.approx(21.0)                         # kite with diagonals 6 and 7
    # nearest neighbours: (-3,2)->(-1,3) sqrt5, (3,2)->(1,3) sqrt5, (0,6)->(+-1,3) sqrt10, (0,-1)->(+-1,3) sqrt17, the two inner ones 2 apart
    assert p["nearest_neighbour_m__mean"] == pytest.approx((2 * 5 ** 0.5 + 10 ** 0.5 + 17 ** 0.5 + 2 + 2) / 6)
    assert p["top5_speed_mps__mean"] == pytest.approx(12.2 / 5) == p["top5_speed_mps__peak"] and p["fastest_speed_mps__p95"] == pytest.approx(6.0)
    assert p["distance_per_person_second_m"] == pytest.approx(12.2 / 6) and p["distance_all_per_second_m"] == pytest.approx(12.2)
    assert p["standing_share"] == pytest.approx(2 / 6) and p["moving_fast_share"] == pytest.approx(1 / 6)
    # near lane: |x| <= 1.83 and y from the end line to 4.19: (0,-1), (-1,3), (1,3)
    assert p["near_paint_occupied_share"] == 1.0 and p["far_paint_occupied_share"] == 0.0 and p["paint_people__mean"] == 3
    assert p["centre_along_m__mean"] == pytest.approx(2.5) and p["centre_travel_along_m"] == pytest.approx(0.0) and p["plays_at_far_end"] == 0.0
    assert p["share_past_half__mean"] == 1.0 and p["deepest_to_end_m__mean"] == pytest.approx(-1 - E0) == p["deepest_to_end_m__min"]
    assert p["first_cross_half_s"] is None and p["fifth_cross_half_s"] is None and p["centre_cross_half_s"] is None   # everyone is there from the start
    assert all(p[n] is None for n in cx.names("possession_team") + cx.names("possession_role"))                    # no labels given, none invented


def test_possession_needs_enough_people_and_enough_frames():
    T = 90; five = _table(_still(SIX[:5], T), T, speeds=[1.0] * 5)
    p = cx.possession_params(five, [(0, T)])
    assert p["valid_s"] == 0.0 and p["first_valid_frame_s"] is None and all(v is None for k, v in p.items() if k != "valid_s")
    assert cx.possession_params(five, [(0, T)], min_people=5)["people_in_bounds__mean"] == 5
    short = _table(_still(SIX, 10), 10, speeds=[1.0] * 6)                         # 10 valid frames: under MIN_SAMPLES
    p = cx.possession_params(short, [(0, 10)])
    assert p["valid_s"] == pytest.approx(10 / 30) and p["spread_m__mean"] is None and p["top5_speed_mps__mean"] is None
    # four of six have a speed: positions count, speeds do not
    T = 60; tb = _table(_still(SIX, T), T, speeds=[1.0, 1.0, 1.0, 1.0, np.nan, np.nan])
    p = cx.possession_params(tb, [(0, T)])
    assert p["spread_m__mean"] is not None and p["top5_speed_mps__mean"] is None and p["distance_per_person_second_m"] is None and p["standing_share"] is None
    assert cx.possession_coverage(tb, [(0, T)]) == {"frames": 60, "with_anyone": 60, "valid": 60, "valid_with_speeds": 0, "team_valid": None}


def test_possession_transition_crossing_times_and_change():
    """Six people start between y = 6.7 and 11.7 m and run to the far end at 3 m/s for 6 s: the leader (1 m short of the
    division line at 12.7254) crosses after 1.0254 / 3 s, the fifth (y0 = 7.7) after 5.0254 / 3 s, the centre
    (y0 = 9.2) after 3.5254 / 3 s. They also fan out across the court at 0.5 m/s each."""
    T = 180; t = np.arange(T) / FPS; y0 = [11.7254, 10.7254, 9.7254, 8.7254, 7.7254, 6.7254]; x0 = [-2.5, -1.5, -0.5, 0.5, 1.5, 2.5]
    paths = [np.stack([x * (1 + 0.2 * t), y + 3.0 * t], 1) for x, y in zip(x0, y0)]
    tb = _table(paths, T, speeds=[3.0] * 6)
    p = cx.possession_params(tb, [(0, T)])
    assert p["plays_at_far_end"] == 1.0
    assert p["first_cross_half_s"] == pytest.approx(1.0 / 3, abs=1 / FPS) and p["fifth_cross_half_s"] == pytest.approx(5.0 / 3, abs=1 / FPS)
    assert p["centre_cross_half_s"] == pytest.approx(3.5 / 3, abs=1 / FPS)
    assert p["first_cross_half_s"] < p["centre_cross_half_s"] < p["fifth_cross_half_s"]
    assert p["centre_travel_along_m"] == pytest.approx(3.0 * 4.0, abs=0.01)       # the thirds are 4 s apart
    assert p["spread_change_m"] > 0 and p["spread_slope_mps"] > 0 and p["hull_area_change_m2"] > 0
    # across spread = std(x0) * (1 + 0.2 t): mean over 0..6 s (179 frame steps) and its growth are known
    assert p["spread_across_m__mean"] == pytest.approx(np.std(x0) * (1 + 0.2 * t.mean())) and p["spread_along_m__mean"] == pytest.approx(np.std(y0))
    lead = 11.7254 + 3.0 * t
    assert p["deepest_to_end_m__mean"] == pytest.approx((E1 - lead).mean()) and p["deepest_to_end_m__min"] == pytest.approx(E1 - lead[-1])
    assert p["top5_speed_mps__mean"] == pytest.approx(3.0) and p["standing_share"] == 0.0
    # the same run mirrored to the near end gives the same times
    mirrored = _table([np.stack([q[:, 0], 2 * DIV - q[:, 1]], 1) for q in paths], T, speeds=[3.0] * 6)
    q = cx.possession_params(mirrored, [(0, T)])
    assert q["plays_at_far_end"] == 0.0 and q["first_cross_half_s"] == pytest.approx(p["first_cross_half_s"], abs=1 / FPS) and q["fifth_cross_half_s"] == pytest.approx(p["fifth_cross_half_s"], abs=1 / FPS)  # a person exactly on the line may fall one frame either way
    assert q["centre_travel_along_m"] == pytest.approx(-p["centre_travel_along_m"]) and q["deepest_to_end_m__min"] == pytest.approx(p["deepest_to_end_m__min"])
    # unregistered frames at the start: the clock starts at the first valid frame, and the delay is reported
    late = {f: r for f, r in tb.items() if f >= 30}
    r = cx.possession_params(late, [(0, T)])
    assert r["first_valid_frame_s"] == pytest.approx(1.0) and r["valid_s"] == pytest.approx(5.0) and r["first_cross_half_s"] is None   # the leader crossed while nothing was seen
    assert r["fifth_cross_half_s"] == pytest.approx(5.0 / 3 - 1.0, abs=1 / FPS)


def test_attacked_end_is_read_on_the_last_valid_frames_not_on_the_end_of_the_window():
    """Nothing is seen in the last two thirds of the window: the change between thirds has no value, the attacked end has."""
    T = 180; far = [(x, y + 18.0) for x, y in SIX]
    tb = {f: r for f, r in _table(_still(far, T), T, speeds=[1.0] * 6).items() if f < 50}
    p = cx.possession_params(tb, [(0, T)])
    assert p["centre_travel_along_m"] is None and p["spread_change_m"] is None
    assert p["plays_at_far_end"] == 1.0 and p["share_past_half__mean"] == 1.0 and p["deepest_to_end_m__mean"] == pytest.approx(E1 - 24.0)
    # the group runs from the near half to the far half: the END decides, so the far end is the attacked one
    t = np.arange(T) / FPS; run = [np.stack([np.full(T, x), y + 3.0 * t], 1) for x, y in SIX]
    assert cx.possession_params(_table(run, T, speeds=[3.0] * 6), [(0, T)])["plays_at_far_end"] == 1.0
    assert cx.possession_params(_table(run, 60, speeds=[3.0] * 6), [(0, 60)])["plays_at_far_end"] == 0.0      # stopped after 2 s: still in the near half


def test_possession_window_of_two_ranges_reads_only_its_frames():
    T = 200; tb = _table(_still(SIX, T), T, speeds=[1.0] * 6)
    p = cx.possession_params(tb, [(0, 30), (100, 130)])
    assert p["valid_s"] == pytest.approx(2.0) and p["spread_m__mean"] is not None
    assert cx.possession_coverage(tb, [(0, 30), (100, 130)])["frames"] == 60 and cx.possession_coverage(tb, [(190, 230)]) == {"frames": 40, "with_anyone": 10, "valid": 10, "valid_with_speeds": 10, "team_valid": None}


TEAM_A = [(-2, 4), (0, 4), (2, 4)]            # centre (0, 4), spread (2 + 0 + 2) / 3
TEAM_B = [(-1, 1), (0, 1), (1, 1)]            # centre (0, 1), spread 2 / 3
REFS = [(6, 10), (-6, 10)]
LABELS = {0: "team_a", 1: "team_a", 2: "team_a", 3: "team_b", 4: "team_b", 5: "team_b", 6: "other"}   # id 7 has no label


def test_team_set_is_symmetric_and_known():
    T = 60; tb = _table(_still(TEAM_A + TEAM_B + REFS, T), T, speeds=[1.0] * 8)
    p = cx.possession_params(tb, [(0, T)], teams=LABELS)
    assert p["team_valid_s"] == pytest.approx(2.0) and p["team_centre_gap_m__mean"] == pytest.approx(3.0) == p["team_centre_gap_along_m__mean"]
    assert p["team_spread_larger_m__mean"] == pytest.approx(4 / 3) and p["team_spread_smaller_m__mean"] == pytest.approx(2 / 3) and p["team_spread_ratio__mean"] == pytest.approx(2.0)
    # a -> nearest b: sqrt(10), 3, sqrt(10); b -> nearest a: sqrt(10), 3, sqrt(10)
    assert p["cross_team_nearest_m__mean"] == pytest.approx((4 * 10 ** 0.5 + 6) / 6) and p["cross_team_within_2m__mean"] == 0.0
    assert p["team_people_larger__mean"] == 3 == p["team_people_smaller__mean"] and p["team_more_than_five_share"] == 0.0 and p["other_group_people__mean"] == 2
    assert all(p[n] is None for n in cx.names("possession_role"))                 # which group has the ball was not given
    swapped = {k: {"team_a": "team_b", "team_b": "team_a"}.get(v, v) for k, v in LABELS.items()}
    q = cx.possession_params(tb, [(0, T)], teams=swapped)
    assert all(q[n] == pytest.approx(p[n]) for n in cx.names("possession_team"))  # the group names carry no meaning
    assert cx.possession_coverage(tb, [(0, T)], teams=LABELS)["team_valid"] == 60
    two = dict(LABELS) | {5: "other"}                                             # only two of group b: no team value
    assert cx.possession_params(tb, [(0, T)], teams=two)["team_centre_gap_m__mean"] is None and cx.possession_coverage(tb, [(0, T)], teams=two)["team_valid"] == 0
    crowd = {i: "team_a" for i in range(6)} | {6: "team_b", 7: "team_b", 8: "team_b"}
    tb9 = _table(_still(TEAM_A + TEAM_B + REFS + [(0, 8)], T), T, speeds=[1.0] * 9)
    assert cx.possession_params(tb9, [(0, T)], teams=crowd)["team_more_than_five_share"] == 1.0   # six in one group: the warning fires


def test_role_set_known_answers_and_swaps_with_the_offense():
    T = 60; tb = _table(_still(TEAM_A + TEAM_B + REFS, T), T, speeds=[1.0] * 8)
    p = cx.possession_params(tb, [(0, T)], teams=LABELS, offense="team_a")        # near end attacked (everyone is in the near half)
    assert p["plays_at_far_end"] == 0.0
    assert p["offense_spread_m__mean"] == pytest.approx(4 / 3) and p["defense_spread_m__mean"] == pytest.approx(2 / 3)
    assert p["offense_hull_area_m2__mean"] == 0.0 and p["defense_hull_area_m2__mean"] == 0.0     # each group stands on one line
    assert p["defender_gap_m__mean"] == pytest.approx((2 * 10 ** 0.5 + 3) / 3) and p["most_open_gap_m__mean"] == pytest.approx(10 ** 0.5)
    assert p["defenders_in_attacked_paint__mean"] == 3 and p["offense_in_attacked_paint__mean"] == 1   # (0, 4) is in the lane, (+-2, 4) are not
    assert p["offense_deepest_to_end_m__mean"] == pytest.approx(4 - E0)
    assert p["offense_centre_to_rim_m__mean"] == pytest.approx(4.0) and p["defense_centre_to_rim_m__mean"] == pytest.approx(1.0)
    assert p["offense_first_cross_half_s"] is None
    q = cx.possession_params(tb, [(0, T)], teams=LABELS, offense="team_b")
    assert q["offense_spread_m__mean"] == pytest.approx(p["defense_spread_m__mean"]) and q["offense_centre_to_rim_m__mean"] == pytest.approx(1.0)
    assert q["defender_gap_m__mean"] == pytest.approx((2 * 10 ** 0.5 + 3) / 3) and q["offense_in_attacked_paint__mean"] == 3
    with pytest.raises(ValueError):
        cx.possession_params(tb, [(0, T)], teams=LABELS, offense="home")
    # offense runs to the far end, defense waits there: the first offense player crosses after (12.7254 - 11) / 3 s
    T = 120; t = np.arange(T) / FPS
    off = [np.stack([np.full(T, x), y + 3.0 * t], 1) for x, y in [(-2, 11.0), (0, 9.0), (2, 8.0)]]
    tb = _table(off + _still([(-1, 24), (0, 25), (1, 24)], T), T, speeds=[3.0] * 3 + [0.0] * 3)
    p = cx.possession_params(tb, [(0, T)], teams=LABELS, offense="team_a")
    assert p["plays_at_far_end"] == 1.0 and p["offense_first_cross_half_s"] == pytest.approx((DIV - 11.0) / 3, abs=1 / FPS)
    assert p["first_cross_half_s"] is None                                        # label-free: the defenders are past half court from the start
    assert p["defense_centre_to_rim_m__mean"] == pytest.approx(abs(2 * DIV - 73 / 3))


# ------------------------------------------------------------------------------------------------------ pair level

def test_pair_approach_known_answers():
    """b walks straight at a standing a from 10 m to 1 m at 1 m/s (9 s), along x."""
    T = 271; fr = np.arange(T); t = fr / FPS
    a = _state(fr, np.zeros(T), np.full(T, 5.0)); b = _state(fr, 10.0 - t, np.full(T, 5.0))
    p = cx.pair_params(a, b, [(0, T)]); d = 10.0 - t
    assert p["pair_common_s"] == pytest.approx(T / FPS)
    assert p["pair_dist_m__mean"] == pytest.approx(5.5) and p["pair_dist_m__min"] == pytest.approx(1.0) and p["pair_dist_m__max"] == pytest.approx(10.0)
    assert p["pair_dist_m__median"] == pytest.approx(5.5) and p["pair_dist_m__p10"] == pytest.approx(1.9) and p["pair_dist_m__std"] == pytest.approx(d.std())
    assert p["pair_dist_change_m"] == pytest.approx(-(T - 15) / FPS)
    assert p["pair_closing_speed_mps__mean"] == pytest.approx(1.0) == p["pair_closing_speed_mps__max"] and p["pair_opening_speed_mps__max"] == pytest.approx(-1.0)
    within = int((d < 2.0).sum())                                                 # the last second, 30 frames
    assert within == 30 and p["pair_time_within_2m_s"] == pytest.approx(1.0) == p["pair_longest_within_2m_s"] and p["pair_share_within_2m"] == pytest.approx(30 / T)
    assert p["pair_entries_within_2m"] == 1
    assert p["pair_bearing_change_deg"] == pytest.approx(0.0, abs=1e-9) and p["pair_bearing_travel_deg"] == pytest.approx(0.0, abs=1e-9) and p["pair_bearing_rate_dps__abs_mean"] == pytest.approx(0.0, abs=1e-9)
    assert p["pair_relative_speed_mps__mean"] == pytest.approx(1.0) and p["pair_heading_alignment__mean"] is None   # a stands: no direction of travel
    q = cx.pair_params(b, a, [(0, T)])
    assert all(q[k] == pytest.approx(p[k]) for k in p if p[k] is not None)        # the order of the two changes nothing


def test_pair_circling_bearing_and_side_by_side_alignment():
    T = 180; fr = np.arange(T); t = fr / FPS; w = np.radians(30.0)               # b circles a at 3 m, 30 degrees per second, 6 s
    a = _state(fr, np.full(T, 1.0), np.full(T, 8.0)); b = _state(fr, 1.0 + 3 * np.cos(w * t), 8.0 + 3 * np.sin(w * t))
    p = cx.pair_params(a, b, [(0, T)])
    assert p["pair_dist_m__mean"] == pytest.approx(3.0) and p["pair_dist_m__std"] == pytest.approx(0.0, abs=1e-9) and p["pair_dist_change_m"] == pytest.approx(0.0, abs=1e-9)
    assert p["pair_closing_speed_mps__max"] == pytest.approx(0.0, abs=1e-6) and p["pair_time_within_2m_s"] == 0.0 and p["pair_entries_within_2m"] == 0
    assert p["pair_bearing_change_deg"] == pytest.approx(30.0 * (T - 1) / FPS)    # counter-clockwise positive
    assert p["pair_bearing_travel_deg"] == pytest.approx(30.0 * 165 / FPS) and p["pair_bearing_rate_dps__abs_mean"] == pytest.approx(30.0)   # read every 15 frames: 0, 15, ..., 165
    c = _state(fr, 1.0 + 3 * np.cos(-w * t), 8.0 + 3 * np.sin(-w * t))
    assert cx.pair_params(a, c, [(0, T)])["pair_bearing_change_deg"] == pytest.approx(-30.0 * (T - 1) / FPS)       # clockwise is negative, travel is not
    assert cx.pair_params(a, c, [(0, T)])["pair_bearing_travel_deg"] == pytest.approx(p["pair_bearing_travel_deg"])
    assert p["pair_relative_speed_mps__mean"] == pytest.approx(3 * w, rel=1e-3)
    # two people running side by side at 4 m/s, 1.5 m apart; then one of them the other way
    u = _state(fr, np.zeros(T), 2.0 + 4 * t); v = _state(fr, np.full(T, 1.5), 2.0 + 4 * t); back = _state(fr, np.full(T, 1.5), 26.0 - 4 * t)
    s = cx.pair_params(u, v, [(0, T)])
    assert s["pair_heading_alignment__mean"] == pytest.approx(1.0) and s["pair_relative_speed_mps__mean"] == pytest.approx(0.0, abs=1e-9)
    assert s["pair_share_within_2m"] == 1.0 and s["pair_longest_within_2m_s"] == pytest.approx(6.0) and s["pair_entries_within_2m"] == 0 and s["pair_bearing_change_deg"] == pytest.approx(0.0, abs=1e-9)
    o = cx.pair_params(u, back, [(0, T)])
    assert o["pair_heading_alignment__mean"] == pytest.approx(-1.0) and o["pair_relative_speed_mps__mean"] == pytest.approx(8.0) and o["pair_closing_speed_mps__max"] == pytest.approx(8.0, rel=0.02)


def test_pair_needs_common_time_and_skips_bearing_when_too_close_or_across_holes():
    T = 120; fr = np.arange(T)
    a = _state(fr, np.zeros(T), np.full(T, 5.0)); b = _state(fr + 100, np.full(T, 3.0), np.full(T, 5.0))   # 20 common frames
    assert all(v is None for v in cx.pair_params(a, b, [(0, 300)]).values())
    assert all(v is None for v in cx.pair_params(a, _state(fr, np.full(T, 3.0), np.full(T, 5.0)), [(0, 20)]).values())   # the window is too short
    nan = _state(fr, np.full(T, np.nan), np.full(T, 5.0))
    assert all(v is None for v in cx.pair_params(a, nan, [(0, T)]).values())
    near = cx.pair_params(a, _state(fr, np.full(T, 0.3), np.full(T, 5.0)), [(0, T)])       # 0.3 m apart: the direction between them is noise
    assert near["pair_dist_m__mean"] == pytest.approx(0.3) and near["pair_bearing_change_deg"] is None and near["pair_bearing_travel_deg"] is None and near["pair_bearing_rate_dps__abs_mean"] is None
    # two entries within 2 m, and a hole in the common frames that does not count as an entry or join two stretches
    x = np.r_[np.full(30, 5.0), np.full(30, 1.0), np.full(30, 5.0), np.full(30, 1.0)]
    p = cx.pair_params(a, _state(fr, x, np.full(T, 5.0)), [(0, T)])
    assert p["pair_entries_within_2m"] == 2 and p["pair_time_within_2m_s"] == pytest.approx(2.0) and p["pair_longest_within_2m_s"] == pytest.approx(1.0)
    f2 = np.r_[np.arange(0, 40), np.arange(60, 140)]; x2 = np.r_[np.full(40, 5.0), np.full(80, 1.0)]
    b2 = _state(f2, x2, np.full(120, 5.0)); a2 = _state(np.arange(140), np.zeros(140), np.full(140, 5.0))
    p = cx.pair_params(a2, b2, [(0, 140)])
    assert p["pair_common_s"] == pytest.approx(4.0) and p["pair_entries_within_2m"] == 0 and p["pair_longest_within_2m_s"] == pytest.approx(80 / FPS)
    # only the frames of the window are read
    p = cx.pair_params(a, _state(fr, x, np.full(T, 5.0)), [(0, 60)])
    assert p["pair_common_s"] == pytest.approx(2.0) and p["pair_entries_within_2m"] == 1 and p["pair_time_within_2m_s"] == pytest.approx(1.0)


def test_pairs_in_window_lists_every_pair_once():
    T = 90; fr = np.arange(T); st = lambda x, frames=fr: _state(frames, np.full(len(frames), x), np.full(len(frames), 5.0))
    states = {3: st(0.0), 1: st(3.0), 2: st(7.0), 9: st(1.0, np.arange(200, 290)), 8: st(np.nan)}
    P = cx.pairs_in_window(states, [(0, T)])
    assert sorted(P) == [(1, 2), (1, 3), (2, 3)]
    assert P[(1, 3)]["pair_dist_m__mean"] == pytest.approx(3.0) and P[(1, 2)]["pair_dist_m__mean"] == pytest.approx(4.0) and P[(2, 3)]["pair_dist_m__mean"] == pytest.approx(7.0)
    assert cx.pairs_in_window(states, [(200, 290)]) == {}                          # one track alone is not a pair


# ------------------------------------------------------------------------------------------------- aggregates, text

def test_distribution_reports_n_and_range_only():
    assert cx.distribution([3.0, None, 1.0, float("nan"), 2.0]) == {"n": 3, "min": 1.0, "median": 2.0, "max": 3.0}
    assert cx.distribution([None, None]) == {"n": 0, "min": None, "median": None, "max": None} == cx.distribution([])
    assert set(cx.distribution([1.0])) == {"n", "min", "median", "max"}           # no mean, no error bar, no test


def test_markdown_and_splice_keep_the_generated_part_intact():
    md = cx.markdown()
    assert md.startswith(cx.BEGIN) and md.rstrip("\n").endswith(cx.END)
    assert all(f"`{n}`" in md for n, *_ in cx.PARAMS) and all(t in md for t in cx.FAMILY_TITLES.values())
    assert "computable" in md and "params_by_possession.py --md" in md and "params_run.py --md" in md and "FLAGGED" in md
    generated = "# Vision parameter catalogue\n\nGenerated ...\n\n## Not in the catalogue yet\n\n- something\n"
    once = cx.splice_markdown(generated, md)
    assert once.startswith(generated) and once.count(cx.BEGIN) == 1 and once.endswith(cx.END + "\n")
    agg = {"clip": "a drawn clip", "possessions": {"touching_the_clip": 7, "used": 6, "min_seconds_inside": 5, "whole": 5, "cut_by_a_clip_edge": 1},
           "families": {"possession": {"coverage": {"share_of_possession_seconds_with_a_value": 0.5, "how": "valid frames"}, "across_possessions": {"spread_m__mean": {"n": 6, "min": 3.0, "median": 4.5, "max": 6.0}}},
                        "possession_role": {"not_computed": "Not computed: nobody has seen which kit is which."}},
           "not_done": ["no error cards"], "cautions": ["Every possession reads the same end."]}
    md2 = cx.markdown(agg); twice = cx.splice_markdown(once, md2)
    assert twice.startswith(generated) and twice.count(cx.BEGIN) == 1 == twice.count(cx.END) and twice.endswith(cx.END + "\n")   # replaced, not added again
    assert "| `spread_m__mean` | m | 6 | 3 | 4.5 | 6 |" in twice and "| `valid_s` | s | 0 |  |  |  |" in twice
    assert "nothing statistical can be said" in twice and "Not computed: nobody has seen which kit is which." in twice and "- no error cards" in twice and "**Caution.** Every possession reads the same end." in twice and "50% of the possession-seconds" in twice
    assert cx.splice_markdown(twice, md2) == twice


# ------------------------------------------------------------------------------- review: tests that try to break it

def _mirror_table(tb):
    """The same table seen from the other end of the floor: y -> 2 * DIV - y (the floor is symmetric about the division line)."""
    return {f: r | {"xy": np.stack([r["xy"][:, 0], 2 * DIV - r["xy"][:, 1]], 1)} for f, r in tb.items()}


def test_review_every_value_survives_a_mirror_of_the_floor_and_repeated_window_pieces():
    """Nothing but the names 'near' and 'far' may depend on which end the play is at: team and role values are the same at
    the far end (the lane and the rim of the role set are picked by index there), and a window given as overlapping or
    repeated pieces counts every frame once."""
    T = 60; tb = _table(_still(TEAM_A + TEAM_B + REFS, T), T, speeds=[1.0] * 8)
    p = cx.possession_params(tb, [(0, T)], teams=LABELS, offense="team_a"); q = cx.possession_params(_mirror_table(tb), [(0, T)], teams=LABELS, offense="team_a")
    assert p["plays_at_far_end"] == 0.0 and q["plays_at_far_end"] == 1.0
    assert q["near_paint_occupied_share"] == p["far_paint_occupied_share"] == 0.0 and q["far_paint_occupied_share"] == p["near_paint_occupied_share"] == 1.0
    end_named = {"plays_at_far_end", "near_paint_occupied_share", "far_paint_occupied_share", "centre_along_m__mean", "centre_travel_along_m"}
    for n in set(p) - end_named:
        assert (p[n] is None and q[n] is None) or q[n] == pytest.approx(p[n], abs=1e-9), n
    assert q["defenders_in_attacked_paint__mean"] == 3 and q["offense_in_attacked_paint__mean"] == 1 and q["offense_centre_to_rim_m__mean"] == pytest.approx(4.0)
    assert q["centre_along_m__mean"] == pytest.approx(2 * DIV - p["centre_along_m__mean"])
    # the same frames as one piece, as overlapping pieces and as a repeated piece (what a possession with a doubled seg gives)
    pieces = cx.windows_in_clip([[2.0, 1.0], [2.5, 1.5], [2.0, 1.0]], 2.0, 2.0)
    assert cx.window_frames(pieces).tolist() == list(range(60))
    r = cx.possession_params(tb, pieces, teams=LABELS, offense="team_a")
    assert all((r[n] is None and p[n] is None) or r[n] == pytest.approx(p[n]) for n in p) and r["valid_s"] == pytest.approx(2.0)
    assert cx.possession_coverage(tb, pieces, teams=LABELS) == cx.possession_coverage(tb, [(0, T)], teams=LABELS)
    a = _state(np.arange(T), np.zeros(T), np.full(T, 5.0)); b = _state(np.arange(T), np.full(T, 3.0), np.full(T, 5.0))
    assert cx.pair_params(a, b, pieces) == cx.pair_params(a, b, [(0, T)]) and cx.pair_params(a, b, pieces)["pair_common_s"] == pytest.approx(2.0)
    # two tracks on one person (a doubled box): no crash, the hull ignores the repeat, and the nearest neighbour is 0 for both
    twin = _table(_still(SIX + [SIX[0]], T), T, speeds=[1.0] * 7); t7 = cx.possession_params(twin, [(0, T)])
    assert t7["people_in_bounds__mean"] == 7 and t7["hull_area_m2__mean"] == pytest.approx(21.0)
    assert t7["nearest_neighbour_m__mean"] == pytest.approx((0 + 0 + 5 ** 0.5 + 10 ** 0.5 + 17 ** 0.5 + 2 + 2) / 7)


def test_track_states_keep_a_runners_speed_beside_unregistered_frames():
    """Known answer: 5 m/s along the court with boxes on every frame and no registration on frames 60 to 79."""
    T = 140; frames = np.arange(T); H = np.array([[100.0, 0, 640], [0, 100.0, 100], [0, 0, 1]]); y = 1.0 + 5.0 / 30.0 * frames
    u, v = 640 + 100.0, 100 + 100.0 * y; boxes = np.stack([np.full(T, u - 20), v - 180, np.full(T, u + 20), v], 1)
    s = cx.track_states({1: (frames, boxes)}, {f: H for f in frames}, set(range(T)) - set(range(60, 80)))[1]; fin = np.isfinite(s["speed"])
    assert np.allclose(s["speed"][fin], 5.0) and np.allclose(s["y"][np.isfinite(s["y"])], y[np.isfinite(s["y"])]) and fin[[54, 85]].all() and not fin[55:85].any()


def test_review_a_jump_across_a_hole_is_not_a_closing_speed_and_missing_velocities_give_no_value():
    """A pair whose distance drops from 5 m to 1 m while one of them is not seen for a single frame: the drop is in the
    distance statistics, but no closing speed, entry within 2 m or bearing may be read across the hole."""
    fa = np.arange(121); a = _state(fa, np.zeros(121), np.full(121, 5.0))
    fb = np.r_[np.arange(60), np.arange(61, 121)]; b = _state(fb, np.r_[np.full(60, 5.0), np.full(60, 1.0)], np.r_[np.full(60, 5.0), np.full(60, 5.5)])
    b["vx"][:] = np.nan; b["vy"][:] = np.nan; b["speed"][:] = np.nan             # and no velocity at all for one of the two
    p = cx.pair_params(a, b, [(0, 121)])
    assert p["pair_common_s"] == pytest.approx(4.0) and p["pair_dist_m__max"] == pytest.approx(5.0) and p["pair_dist_m__min"] == pytest.approx(np.hypot(1.0, 0.5))
    assert p["pair_dist_change_m"] == pytest.approx(np.hypot(1.0, 0.5) - 5.0)
    assert p["pair_closing_speed_mps__max"] == pytest.approx(0.0, abs=1e-9) and p["pair_opening_speed_mps__max"] == pytest.approx(0.0, abs=1e-9)
    assert p["pair_entries_within_2m"] == 0 and p["pair_time_within_2m_s"] == pytest.approx(2.0) == p["pair_longest_within_2m_s"]
    assert p["pair_bearing_change_deg"] == pytest.approx(0.0, abs=1e-9) and p["pair_bearing_travel_deg"] == pytest.approx(0.0, abs=1e-9)   # the turn of the direction happened unseen
    assert p["pair_relative_speed_mps__mean"] is None and p["pair_heading_alignment__mean"] is None
    q = cx.pair_params(b, a, [(0, 121)])
    assert all((q[k] is None and p[k] is None) or q[k] == pytest.approx(p[k], abs=1e-9) for k in p)
    # infinities are not values, and a cut-off catalogue file (begin marker, no end marker) does not get a second copy
    assert cx.distribution([1.0, float("inf"), -float("inf"), 3.0]) == {"n": 2, "min": 1.0, "median": 2.0, "max": 3.0}
    md = cx.markdown(); cut = "generated part\n\n" + md[: len(md) // 2]
    fixed = cx.splice_markdown(cut, md)
    assert fixed == "generated part\n\n" + md and fixed.count(cx.BEGIN) == 1 == fixed.count(cx.END)
    assert cx.splice_markdown(cx.END + "\nstray end marker first\n", md).count(cx.BEGIN) == 1    # an end marker before any begin marker is not a section


def _clip(folder, tracks, T, unregistered=()):
    H = np.array([[40.0, 0, 640], [0, 20.0, 100], [0, 0, 1]])                    # court m -> px
    rows = []
    for t, (frames, pts) in tracks.items():
        foot = court.apply_h(H, np.asarray(pts, float))
        rows += [[int(f), t, [float(u - 10), float(v - 60), float(u + 10), float(v)], 0.9] for f, (u, v) in zip(frames, foot)]
    folder.mkdir(exist_ok=True); (folder / "tracks.json").write_text(__import__("json").dumps({"tracks": rows})); np.save(folder / "H.npy", np.stack([H] * T))
    (folder / "rows.json").write_text(__import__("json").dumps({"rows": [[f, "none" if f in unregistered else "flow"] for f in range(T)]}))
    return ["--tracks", folder / "tracks.json", "--H", folder / "H.npy", "--H-rows", folder / "rows.json"]


def _possession_file(path, segs_team):
    import json
    secret = {"lines": ["Jane Doe makes a layup"], "lineups": {"home": ["Jane Doe"], "away": ["John Roe"]}}
    games = [{"meta": {"key": "2025-01-01_Decoy_at_Nowhere_1", "home": "Nowhere", "away": "Decoy"}, "possessions": [{"segs": [[100.0, 20.0]], "team": "Decoy", "result": "decoyresult"} | secret]},
             {"meta": {"key": "2025-01-02_Alpha_at_Beta_2", "home": "Beta", "away": "Alpha"}, "possessions": [{"segs": s, "team": t, "result": r} | secret for s, t, r in segs_team]}]
    path.write_text("window.SCREENS = " + json.dumps({"games": games}) + ";\n")
    return path


def test_review_the_tool_end_to_end_counts_overlap_and_writes_aggregates_only(tmp_path):
    """The tool on a drawn clip of 20 s (recording seconds 100 to 120). First clip: six people at the near end for 10 s, six
    others at the far end for 10 s, and two possessions of the two teams. Second clip: the registration finds the far end
    only, so the first possession has values on nothing but the frames it shares with the second."""
    import json, subprocess, sys
    root = Path(__file__).resolve().parents[2]; tool = [sys.executable, str(root / "tools/vision/params_by_possession.py")]
    run = lambda *more: subprocess.run(tool + [str(m) for m in more], capture_output=True, text=True, env={"PYTHONPATH": str(root / "src")})
    far = [(x, y + 18.0) for x, y in SIX]; T = 600
    near_then_far = {1 + k: (np.arange(300), np.tile(p, (300, 1))) for k, p in enumerate(SIX)} | {11 + k: (np.arange(300, T), np.tile(p, (300, 1))) for k, p in enumerate(far)}
    clip = _clip(tmp_path / "a", near_then_far, T)
    poss = _possession_file(tmp_path / "data.js", [([[90.0, 10.5]], "Beta", "FT"), ([[100.0, 10.0]], "Alpha", "miss"), ([[109.0, 11.0]], "Beta", "2"), ([[118.0, 6.0]], "Alpha", "miss"), ([[300.0, 5.0]], "Beta", "3")])
    common = ["--game", "G30", "--game-key", "Alpha_at_Beta", "--clip-start", 100, "--clip-seconds", 20]
    r = run(*common, "--possessions", poss, *clip, "--out", tmp_path / "priv", "--agg", tmp_path / "agg.json")
    assert r.returncode == 0, r.stderr
    text = (tmp_path / "agg.json").read_text(); agg = json.loads(text); ps = agg["possessions"]
    assert ps["in_the_game"] == 5 and ps["touching_the_clip"] == 4 and ps["used"] == 2 and ps["left_out_as_too_short_inside"] == 2 and ps["whole"] == 2
    assert ps["possession_seconds"] == 21.0 and ps["clip_seconds_in_at_least_one_possession"] == 20.0
    # a standing track has a smoothed position on all but its first and last 7 samples: 286 valid frames per group of six
    assert [x["share_valid"] for x in ps["per_possession"]] == [round(286 / 300, 3), round((23 + 286) / 330, 3)]
    assert [x["share_of_valid_frames_also_in_another_used_possession"] for x in ps["per_possession"]] == [round(23 / 286, 3), round(23 / 309, 3)]
    assert ps["valid_seconds_summed_over_possessions"] == round(595 / 30, 1) and ps["valid_seconds_each_counted_once"] == round(572 / 30, 1) and ps["used_possessions_with_most_valid_frames_shared_with_another"] == 0
    cov = agg["families"]["possession"]["coverage"]
    assert cov["share_of_possession_seconds_with_a_value"] == round(595 / 630, 4) and cov["share_of_the_seconds_in_any_used_possession_with_a_value_each_counted_once"] == round(572 / 600, 4)
    e = agg["end_of_floor_check"]
    assert e["possessions_reading_the_far_end"] == 1 == e["possessions_reading_the_near_end"] and agg["cautions"] == []          # two teams, two ends: nothing to warn about
    d = agg["families"]["possession"]["across_possessions"]
    assert d["spread_m__mean"]["n"] == 2 and d["spread_m__mean"]["min"] == d["spread_m__mean"]["max"] == round(float(np.hypot(*(np.array(SIX, float) - [0, 2.5]).T).mean()), 3)
    assert d["plays_at_far_end"] == {"n": 2, "min": 0.0, "median": 0.5, "max": 1.0} and d["top5_speed_mps__mean"]["max"] == pytest.approx(0.0, abs=1e-6)
    assert agg["families"]["pair"]["pairs_with_values_per_possession"] == {"n": 2, "min": 15.0, "median": 15.0, "max": 15.0}     # 6 choose 2 in each; no pair across the two groups has a second in common
    assert agg["families"]["possession_team"]["not_computed"] and agg["families"]["possession_role"]["not_computed"] and agg["team_labels"] is None
    assert agg["counts"] == cx.counts() and [p["name"] for p in agg["parameters"]] == [n for n, *_ in cx.PARAMS] and agg["tier"] == "computable"
    # aggregates only: no path, nothing of the other game, no line of play or lineup, no row per track, no team or result on a possession row
    for bad in (str(tmp_path), "Decoy", "decoyresult", "Jane Doe", "John Roe", "lineups", "Alpha", "Beta", "/Users/"):
        assert bad not in text, bad
    assert all(set(x) == {"seconds_inside", "whole", "share_registered", "share_valid", "share_of_valid_frames_also_in_another_used_possession", "share_team_valid", "pairs_with_values"} for x in ps["per_possession"])
    assert "NOTHING STATISTICAL CAN BE SAID WITH 2 POSSESSIONS" in agg["note"] and ps["description_only_not_a_comparison"]["by_team_on_offense"] == {"away": 1, "home": 1}
    priv = (tmp_path / "priv" / "context_values_G30.json").read_text()
    assert "Jane Doe" not in priv and "Decoy" not in priv and "PRIVATE" in priv                      # the private file holds values, not the lines of play
    # ---- second clip: only the far end is ever registered, and the windows overlap by 2 s
    far_only = {11 + k: (np.arange(T), np.tile(p, (T, 1))) for k, p in enumerate(far)}
    clip2 = _clip(tmp_path / "b", far_only, T, unregistered=set(range(240)))
    poss2 = _possession_file(tmp_path / "data2.js", [([[100.0, 10.0]], "Alpha", "miss"), ([[108.0, 12.0]], "Beta", "2")])
    labels = tmp_path / "teams.json"; labels.write_text(json.dumps({str(11 + k): {"team": "team_a" if k < 3 else "team_b"} for k in range(6)}))
    r = run(*common, "--possessions", poss2, *clip2, "--teams", labels, "--out", tmp_path / "priv2", "--agg", tmp_path / "agg2.json")
    assert r.returncode == 0, r.stderr
    agg2 = json.loads((tmp_path / "agg2.json").read_text()); pp = agg2["possessions"]["per_possession"]; e = agg2["end_of_floor_check"]
    assert [x["share_registered"] for x in pp] == [0.2, 1.0] and [x["share_valid"] for x in pp] == [0.2, round(353 / 360, 3)]
    assert [x["share_of_valid_frames_also_in_another_used_possession"] for x in pp] == [1.0, round(60 / 353, 3)]
    assert agg2["possessions"]["used_possessions_with_most_valid_frames_shared_with_another"] == 1 and agg2["possessions"]["valid_seconds_each_counted_once"] == round(353 / 30, 1)
    assert e["possessions_reading_the_far_end"] == 2 and e["possessions_reading_the_near_end"] == 0 and e["both_teams_have_possessions_among_the_used"] is True
    assert e["frames_of_used_windows_with_anyone_inside_the_lines"] == 353 == e["of_them_with_the_centre_of_people_beyond_the_division_line"] and e["registered_share_of_a_possession_min_max"] == [0.2, 1.0]
    assert len(agg2["cautions"]) == 2 and "finds only one of them" in agg2["cautions"][0] and "20% to 100%" in agg2["cautions"][0] and "not confirmed" in agg2["cautions"][0]
    assert "1 of the 2 used possessions take more than half of their valid frames" in agg2["cautions"][1]
    assert agg2["families"]["possession_team"]["across_possessions"]["team_people_larger__mean"] == {"n": 2, "min": 3.0, "median": 3.0, "max": 3.0} and agg2["team_labels"]["tracks_in_a_colour_group"] == 6
    assert "across_possessions" not in agg2["families"]["possession_role"]                            # the labels alone do not say who has the ball
    # ---- a gap of five frames, filled: every block stays as it is without the option, and the speeds of both readings stand side by side
    clip3 = _clip(tmp_path / "c", far_only, T, unregistered=set(range(400, 405))); c3 = dict(zip(clip3[::2], clip3[1::2])); rows3 = json.loads(Path(c3["--H-rows"]).read_text())
    for r3 in rows3["rows"]:
        r3[1] = "search" if r3[0] in (0, 405) else r3[1]
    Path(c3["--H-rows"]).write_text(json.dumps(rows3)); H3 = np.load(c3["--H"]); ok3 = [r3[1] in ("flow", "search") for r3 in rows3["rows"]]; Hb = H3.copy(); Hb[400:405] = H3[399]
    np.save(tmp_path / "Hb.npy", Hb); (tmp_path / "b.json").write_text(json.dumps({"limit_frames": 5, "breaks": [0], "rows": [{"frame": f, "accepted": k, "camera_source": "measured" if k else "filled"} for f, k in enumerate(ok3)]}))
    aggs = []
    for name, more in (("c_plain", ()), ("c_both", ("--bridged-H", tmp_path / "Hb.npy", "--bridged-rows", tmp_path / "b.json"))):
        r = run(*common, "--possessions", poss2, *clip3, "--out", tmp_path / name, "--agg", tmp_path / f"{name}.json", *more); assert r.returncode == 0, r.stderr
        aggs.append(json.loads((tmp_path / f"{name}.json").read_text()))
    fills = aggs[1].pop("speed_with_fills"); sp = fills["signals"]["speed_mps"]; assert aggs[0] == aggs[1] and (tmp_path / "c_plain" / "context_values_G30.json").read_bytes() == (tmp_path / "c_both" / "context_values_G30.json").read_bytes()
    # these tracks keep their boxes in the gap, so the measured-only reading fits a line up to five samples nearer to it; with fills those five read a filled camera and say so
    assert sp["measured_only"]["track_frames"] == 6 * (400 - 24 + 195 - 24 + 5) and sp["with_fills"]["of_them_using_no_filled_camera"] == 6 * (400 - 24 + 195 - 24) and sp["read_measured_only_but_not_with_fills"] == 0 and sp["with_fills"]["of_them_using_a_filled_camera"] == 6 * 29 and fills["clip_frames"]["filled"] == 5
    assert [p["speed_mps"]["with_fills_using_a_filled_camera"] for p in fills["per_possession"]] == [0, 6 * 29] and sp["over_10_mps"]["with_fills_using_a_filled_camera"] == 0
    r = run(*common, "--possessions", poss2, *clip3[:-1], tmp_path / "b.json", "--out", tmp_path / "c_bad"); assert clip3[-2] == "--H-rows" and r.returncode != 0 and "holds bridged (filled) cameras" in r.stderr
    # ---- the sections go into a copy of the catalogue file and leave the part above the marker byte for byte as it was
    published = (root / "results/vision/params_catalogue.md").read_text(); cat = tmp_path / "cat.md"; cat.write_text(published)
    for _ in range(2):
        r = run("--md", cat, "--agg-in", tmp_path / "agg2.json"); assert r.returncode == 0, r.stderr
    out = cat.read_text(); above = published[:published.index(cx.BEGIN)]
    assert published.count(cx.BEGIN) == 1 == published.count(cx.END)                                  # the published file carries the context sections (test_params.py checks them)
    assert out.startswith(above + cx.BEGIN) and out.count(cx.BEGIN) == 1 == out.count(cx.END) and out.endswith(cx.END + "\n") and "**Caution.** 1 of the 2 used possessions" in out
    assert out[len(above):] == cx.markdown(agg2) and out != published                                 # the other run's sections replaced the published ones
    # ---- refusals: a game that is not a training game is refused before any file is opened; labels of another run; a key that names no game or two
    r = run("--game", "G25", "--game-key", "Alpha_at_Beta", "--clip-start", 100, "--clip-seconds", 20, "--possessions", tmp_path / "missing.js", "--tracks", tmp_path / "missing.json", "--H", "x", "--H-rows", "y", "--out", tmp_path / "refused")
    assert r.returncode != 0 and "not a development training game" in r.stderr and "missing" not in r.stderr and not (tmp_path / "refused").exists()
    other = tmp_path / "other.json"; other.write_text(json.dumps({"999": {"team": "team_a"}}))
    r = run(*common, "--possessions", poss2, *clip2, "--teams", other, "--out", tmp_path / "priv3", "--agg", tmp_path / "agg3.json")
    assert r.returncode != 0 and "labels of another run are not used" in r.stderr and not (tmp_path / "agg3.json").exists()
    for key, n in (("Gamma", 0), ("2025-01", 2)):
        r = run("--game", "G30", "--game-key", key, "--clip-start", 100, "--clip-seconds", 20, "--possessions", poss2, *clip2, "--out", tmp_path / "priv4", "--agg", tmp_path / "agg4.json")
        assert r.returncode != 0 and f"names {n} games" in r.stderr and not (tmp_path / "agg4.json").exists()


def test_the_tool_md_writes_the_total_line_and_the_sections_and_nothing_else(tmp_path):
    """--md alone (no clip, no private file). Known answers on drawn pages: the total line is the third line under a title
    and the first line without one, it counts both catalogues, an older copy of it is replaced, a second run changes
    nothing, and an aggregate that says the sections are not in the file does not say so on the page."""
    import json, subprocess, sys
    root = Path(__file__).resolve().parents[2]; tool = [sys.executable, str(root / "tools/vision/params_by_possession.py")]
    run = lambda *more: subprocess.run(tool + [str(m) for m in more], capture_output=True, text=True, env={"PYTHONPATH": str(root / "src")})
    n, m = len(params.catalogue()), len(cx.PARAMS); section = cx.markdown()
    # no file yet: the total line, an empty line, the sections
    f = tmp_path / "new.md"; r = run("--md", f); assert r.returncode == 0, r.stderr
    text = f.read_text(); total = text.split("\n")[0]
    assert text == total + "\n\n" + section and total.startswith(f"**Parameters defined in total: {n + m}** = {n} per tracked player")
    assert f"+ {m} by possession and by player pair" in total and f"**All {n + m} are tier `computable`**" in total and "\n" not in total
    assert "params_run.py --md results/vision/params_catalogue.md" in total and "params_by_possession.py --md results/vision/params_catalogue.md --agg-in results/vision/params_context_G30.json" in total
    assert cx.BEGIN not in total and "/Users/" not in text                                           # the line names the marker without being one
    # a page with a title: third line, the rest byte for byte; twice is once
    page = "# A title\n\nGenerated text.\n\n## A section\n\n- a row\n"; g = tmp_path / "page.md"; g.write_text(page)
    for _ in range(2):
        r = run("--md", g); assert r.returncode == 0, r.stderr
        assert g.read_text() == "# A title\n\n" + total + "\n\nGenerated text.\n\n## A section\n\n- a row\n\n" + section
    # an older total line (another number) above the marker and older sections below it are replaced, not kept beside the new ones
    old = "# A title\n\n**Parameters defined in total: 7** = old text.\n\nGenerated text.\n\n" + cx.BEGIN + "\nold sections\n" + cx.END + "\n"
    g.write_text(old); r = run("--md", g); assert r.returncode == 0, r.stderr
    assert g.read_text() == "# A title\n\n" + total + "\n\nGenerated text.\n\n" + section and "old text" not in g.read_text() and "old sections" not in g.read_text()
    # a page with no title gets the line first
    h = tmp_path / "plain.md"; h.write_text("no title here\n"); r = run("--md", h); assert r.returncode == 0, r.stderr
    assert h.read_text() == total + "\n\nno title here\n\n" + section
    # an aggregate written before the sections were in the file: that not_done entry stays off the page, the others stay on it
    agg = {"not_done": ["The two families are NOT yet sections of results/vision/params_catalogue.md: a test asks for it.", "no error cards"]}
    a_in = tmp_path / "agg.json"; a_in.write_text(json.dumps(agg)); k = tmp_path / "k.md"; r = run("--md", k, "--agg-in", a_in); assert r.returncode == 0, r.stderr
    assert "NOT yet sections" not in k.read_text() and "- no error cards" in k.read_text() and k.read_text() == total + "\n\n" + cx.markdown({"not_done": ["no error cards"]})
    assert json.loads(a_in.read_text()) == agg                                                        # the aggregate itself is not touched
    r = run(); assert r.returncode != 0 and "nothing to do" in r.stderr


def test_review_md_refusal_leaves_the_file_whole_and_damaged_pages_come_out_with_one_copy_of_each(tmp_path):
    """Review. (1) When a catalogue holds a tier other than 'computable' the tool refuses, and the catalogue file is byte for
    byte what it was (it was emptied before the refusal: the file was opened for writing before the line was made).
    (2) Known answers on damaged pages: a title with nothing under it, two stale total lines above a section that is cut off
    (begin marker, no end marker), and an empty file each come out with one total line and one section, and a second run
    changes nothing."""
    import subprocess, sys
    root = Path(__file__).resolve().parents[2]; tool = str(root / "tools/vision/params_by_possession.py"); env = {"PYTHONPATH": str(root / "src")}
    run = lambda f: subprocess.run([sys.executable, tool, "--md", str(f)], capture_output=True, text=True, env=env)
    section = cx.markdown(); n = len(params.catalogue()) + len(cx.PARAMS)
    # (1) the tool run with one context parameter at another tier
    patched = ("import sys, runpy\nimport msu_alpha.vision.context as cx\norig = cx.catalogue\n"
               "cx.catalogue = lambda: [dict(c, tier='measured') if i == 0 else c for i, c in enumerate(orig())]\n"
               "tool = sys.argv[1]; sys.argv = [tool, '--md', sys.argv[2]]\nrunpy.run_path(tool, run_name='__main__')\n")
    page = "# A title\n\nGenerated text.\n"; f = tmp_path / "kept.md"; f.write_text(page)
    r = subprocess.run([sys.executable, "-c", patched, tool, str(f)], capture_output=True, text=True, env=env)
    assert r.returncode != 0 and "tier 'computable'" in r.stderr and "measured" in r.stderr and f.read_text() == page
    g = tmp_path / "absent.md"; r = subprocess.run([sys.executable, "-c", patched, tool, str(g)], capture_output=True, text=True, env=env)
    assert r.returncode != 0 and not g.exists()                                                       # and no empty file is left where none was
    r = run(f); assert r.returncode == 0, r.stderr                                                    # unpatched, the same page is written
    total = f.read_text().split("\n")[2]; assert total.startswith(f"**Parameters defined in total: {n}**") and f.read_text() == "# A title\n\n" + total + "\n\nGenerated text.\n\n" + section
    # (2) damaged pages
    cases = {"title.md": ("# T\n", "# T\n\n" + total + "\n\n" + section),
             "stale.md": ("# T\n\n**Parameters defined in total: 1** a\n\n**Parameters defined in total: 2** b\n\nbody\n\n" + cx.BEGIN + "\ncut off", "# T\n\n" + total + "\n\nbody\n\n" + section),
             "empty.md": ("", total + "\n\n" + section)}
    for name, (before, want) in cases.items():
        h = tmp_path / name; h.write_text(before)
        for _ in range(2):
            r = run(h); assert r.returncode == 0, r.stderr
            out = h.read_text(); assert out == want, name
            assert out.count("**Parameters defined in total: ") == 1 and out.count(cx.BEGIN) == 1 == out.count(cx.END) and "cut off" not in out
