"""Synthetic tests with known answers for the team assignment and its confidence (decision record 03: a team rule
may veto only when the team is confident). No footage: every "track" here is a made-up kit colour with a little noise."""
import importlib.util, json, pathlib, sys
import numpy as np
import pytest

pytest.importorskip("cv2")

TOOLS = pathlib.Path(__file__).resolve().parents[2] / "tools" / "vision"
spec = importlib.util.spec_from_file_location("team_assign", TOOLS / "team_assign.py"); ta = importlib.util.module_from_spec(spec)
sys.modules["team_assign"] = ta; spec.loader.exec_module(ta)

LIGHT, DARK, GREY = (200.0, 128.0, 128.0, 6.0), (60.0, 165.0, 150.0, 6.0), (110.0, 100.0, 105.0, 20.0)  # (L, a, b, spread of L)


def world(n=(10, 8, 4), noise=1.5, seed=0):
    """Three kit colours: n[0] light tracks, n[1] dark tracks, n[2] grey ones. Returns (X, weights, truth)."""
    rng = np.random.default_rng(seed)
    X = np.vstack([np.array(c) + rng.normal(0, noise, (k, 4)) for c, k in zip((LIGHT, DARK, GREY), n)])
    truth = ["team_a"] * n[0] + ["team_b"] * n[1] + ["other"] * n[2]
    return X, np.full(len(X), 40.0), truth


def test_three_separated_colour_groups_are_recovered_and_named_by_size():
    X, w, truth = world()
    labels, margins = ta.cluster_teams(X, w)
    assert labels == truth  # the two groups with the most samples are the teams, the smallest is "other"
    assert margins.shape == (22,) and margins.min() > 0.8 and margins.max() <= 1.0


def test_names_follow_the_samples_not_the_number_of_tracks():
    X, w, truth = world()
    w[18:] = 400.0  # the 4 grey tracks now hold the most boxes, the 8 dark ones the fewest
    labels, _ = ta.cluster_teams(X, w)
    assert labels[18:] == ["team_a"] * 4 and labels[:10] == ["team_b"] * 10 and labels[10:18] == ["other"] * 8


def test_a_track_between_two_groups_gets_a_low_margin():
    X, w, truth = world()
    mid = (np.array(LIGHT) + np.array(DARK)) / 2
    labels, margins = ta.cluster_teams(np.vstack([X, mid]), np.r_[w, 40.0])
    assert labels[:-1] == truth and labels[-1] in ("team_a", "team_b")
    assert margins[-1] < 0.15 and margins[:-1].min() > 0.8
    # a track a quarter of the way from light to dark is nearer to light and has a margin in between
    quarter = np.array(LIGHT) + 0.25 * (np.array(DARK) - np.array(LIGHT))
    labels, margins = ta.cluster_teams(np.vstack([X, quarter]), np.r_[w, 40.0])
    assert labels[-1] == "team_a" and 0.3 < margins[-1] < 0.8


def test_margin_is_zero_at_the_midpoint_and_one_on_the_centre():
    # one feature, three groups of equal tracks at -10, 0, 10: every track sits on its centre (margin 1)
    X = np.repeat(np.array([[-10.0], [0.0], [10.0]]), 4, axis=0)
    labels, margins = ta.cluster_teams(X)
    assert len(set(labels)) == 3 and np.allclose(margins, 1.0, atol=1e-6)
    assert all(len({labels[i] for i in range(j, j + 4)}) == 1 for j in (0, 4, 8))


def test_same_input_gives_the_same_answer():
    X, w, _ = world(noise=12.0, seed=3)
    a, b = ta.cluster_teams(X, w, seed=0), ta.cluster_teams(X, w, seed=0)
    assert a[0] == b[0] and np.array_equal(a[1], b[1])


@pytest.mark.parametrize("n", [0, 1, 2])
def test_fewer_tracks_than_groups_does_not_crash(n):
    X = np.array([LIGHT, DARK])[:n].reshape(n, 4)
    labels, margins = ta.cluster_teams(X, np.full(n, 40.0))
    assert labels == [ta.UNASSIGNED] * n and margins.tolist() == [0.0] * n
    v2 = ta.teams_v2(list(range(n)), labels, margins)
    assert ta.labels_only(v2) == {} and ta.margin_summary(v2)["n_tracks"] == 0
    agg = ta.aggregate(list(range(n)), X, np.full(n, 40.0), 0, v2, {0: list(range(n))})
    assert agg["tracks_assigned"] == 0 and agg["frames_with_8_to_13_tracked"] == 0


def test_exactly_three_tracks_and_identical_tracks_do_not_crash():
    labels, margins = ta.cluster_teams(np.array([LIGHT, DARK, GREY]))
    assert sorted(labels) == ["other", "team_a", "team_b"] and np.allclose(margins, 1.0, atol=1e-5)
    labels, margins = ta.cluster_teams(np.tile(np.array(LIGHT), (5, 1)))  # no colour difference at all
    assert len(labels) == 5 and np.isfinite(margins).all() and ((margins >= 0) & (margins <= 1)).all()


def test_track_features_takes_the_median_and_drops_short_and_empty_tracks():
    rows = np.tile(np.array(LIGHT), (9, 1)); rows[0] = (0, 0, 0, 0); rows[1] = (255, 255, 255, 90)  # two outlier boxes
    samples = {7: rows, 3: np.tile(np.array(DARK), (5, 1)), 9: np.vstack([np.tile(np.array(GREY), (6, 1)), np.full((4, 4), np.nan)]), 4: []}
    ids, X, w, short = ta.track_features(samples, min_samples=6)
    assert ids == [7, 9] and short == 2 and w.tolist() == [9.0, 6.0]  # NaN rows do not count as samples
    assert np.allclose(X[0], LIGHT) and np.allclose(X[1], GREY)
    ids, X, w, short = ta.track_features({}, 6)
    assert ids == [] and X.shape == (0, 4) and short == 0


def test_files_old_name_keeps_labels_only_and_both_are_read(tmp_path):
    X, w, truth = world()
    mid = (np.array(LIGHT) + np.array(DARK)) / 2
    labels, margins = ta.cluster_teams(np.vstack([X, mid]), np.r_[w, 40.0]); ids = list(range(100, 123))
    v2 = ta.teams_v2(ids, labels, margins)
    (tmp_path / "teams.json").write_text(json.dumps({str(t): g for t, g in ta.labels_only(v2).items()}))
    (tmp_path / "teams_v2.json").write_text(json.dumps({str(t): r for t, r in v2.items()}))
    # the old file is what the existing readers parse: {int(k): v for k, v in json.load(...).items()} gives plain group names
    old = {int(k): v for k, v in json.load(open(tmp_path / "teams.json")).items()}
    assert old == dict(zip(ids, labels)) and all(isinstance(v, str) for v in old.values())
    lab_old, m_old = ta.load_teams(tmp_path / "teams.json"); lab_new, m_new = ta.load_teams(tmp_path / "teams_v2.json")
    assert lab_old == lab_new == old and m_old is None
    assert set(m_new) == set(ids) and m_new[122] < 0.15 and all(0.0 <= m <= 1.0 for m in m_new.values())
    conf = ta.confident_teams(tmp_path / "teams_v2.json")
    assert 122 not in conf and conf == {t: g for t, g in old.items() if t != 122}  # only the in-between track loses its team
    assert ta.confident_teams(tmp_path / "teams_v2.json", min_margin=0.0) == old
    assert ta.confident_teams(tmp_path / "teams.json") == {}  # no margin on file: nothing is confident


def test_margin_summary_and_aggregate_are_counts_only():
    X, w, truth = world()
    mid = (np.array(LIGHT) + np.array(DARK)) / 2
    Xm, wm = np.vstack([X, mid]), np.r_[w, 160.0]; ids = list(range(23))
    labels, margins = ta.cluster_teams(Xm, wm); v2 = ta.teams_v2(ids, labels, margins)
    s = ta.margin_summary(v2, dict(zip(ids, wm)))
    assert s["n_tracks"] == 23 and s["tracks_below_margin"] == 1 and s["share_of_tracks_confident"] == round(22 / 23, 3)
    assert s["share_of_samples_on_confident_tracks"] == round(880 / 1040, 3)
    assert s["share_confident_by_group"]["other"] == 1.0 and min(s["share_confident_by_group"].values()) < 1.0
    # 10 frames with 5 light, 5 dark and 2 grey tracks seen; the in-between track is seen in half of them
    by_f = {f: list(range(0, 5)) + list(range(10, 15)) + [18, 19] + ([22] if f % 2 else []) for f in range(10)}
    agg = ta.aggregate(ids, Xm, wm, 3, v2, by_f, "synthetic")
    assert agg["tracks_assigned"] == 23 and agg["tracks_too_short"] == 3 and sum(agg["tracks_by_group"].values()) == 23
    assert agg["frames_with_8_to_13_tracked"] == 10 and agg["share_of_those_frames_with_at_most_5_per_team"] == 0.5
    c = agg["with_confident_teams_only"]  # without the in-between track no frame shows 6 in a team
    assert c["share_of_those_frames_with_at_most_5_per_team"] == 1.0 and c["mean_per_frame_in_those"]["unassigned"] == 0.5
    assert abs(agg["group_colour_lab_median"]["other"][0] - GREY[0]) < 3

    def leaves(o):
        return [x for v in o.values() for x in leaves(v)] if isinstance(o, dict) else [o]
    assert len(json.dumps(agg)) < 2500 and not any(isinstance(v, list) and len(v) > 3 for v in leaves(agg))  # no per-track rows


def test_main_from_cached_features_needs_no_video(tmp_path, monkeypatch):
    X, w, truth = world(); ids = list(range(22))
    (tmp_path / "f.json").write_text(json.dumps({"ids": ids, "features": X.tolist(), "samples": w.tolist(), "tracks_too_short": 2}))
    rows = [[f, t, [0, 0, 10, 30], 0.9] for f in range(4) for t in (0, 1, 2, 3, 4, 10, 11, 12, 13, 14)] + [[9, t, [0, 0, 10, 30], 0.9] for t in ids]
    (tmp_path / "tracks_rows.json").write_text(json.dumps({"tracks": rows}))
    monkeypatch.setattr(sys, "argv", ["team_assign.py", str(tmp_path / "tracks_rows.json"), "--features", str(tmp_path / "f.json"),
                                      "--out", str(tmp_path / "out"), "--agg", str(tmp_path / "agg.json")])
    ta.main()
    old = json.load(open(tmp_path / "out" / "teams.json")); new = json.load(open(tmp_path / "out" / "teams_v2.json"))
    assert [old[str(t)] for t in ids] == truth and set(new["0"]) == {"team", "margin"} and {t: r["team"] for t, r in new.items()} == old
    agg = json.load(open(tmp_path / "agg.json"))
    assert agg["tracks_assigned"] == 22 and agg["tracks_too_short"] == 2 and agg["mean_per_frame_in_those"]["team_a"] == 5.0
    monkeypatch.setattr(sys, "argv", ["team_assign.py", str(tmp_path / "tracks_rows.json"), "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit):  # neither a video nor cached features
        ta.main()


# ---- added in review: attempts to break it

def test_a_track_with_a_nan_feature_does_not_poison_the_others():
    X, w, truth = world()
    bad = X.copy(); bad[3] = np.nan; bad[12, 1] = np.inf
    labels, margins = ta.cluster_teams(bad, w)
    assert labels[3] == labels[12] == ta.UNASSIGNED and margins[3] == margins[12] == 0.0
    keep = [i for i in range(22) if i not in (3, 12)]
    assert [labels[i] for i in keep] == [truth[i] for i in keep] and np.isfinite(margins).all() and margins[keep].min() > 0.8
    v2 = ta.teams_v2(range(22), labels, margins)
    json.loads(json.dumps(v2), parse_constant=lambda c: pytest.fail(f"{c} in the file"))  # strict JSON: no NaN written
    assert 3 not in ta.labels_only(v2) and ta.margin_summary(v2)["n_tracks"] == 20
    with pytest.raises(ValueError):
        ta.cluster_teams(X, w[:-1])  # one weight short: an error, not a silent misnaming of the groups


def test_tracks_that_are_all_the_same_colour_are_never_confident():
    X = np.tile(np.array(LIGHT), (12, 1))
    labels, margins = ta.cluster_teams(X, np.full(12, 40.0))
    v2 = ta.teams_v2(range(12), labels, margins)
    assert margins.tolist() == [0.0] * 12 and ta.margin_summary(v2)["share_of_tracks_confident"] == 0.0
    # two colours only, asked for three groups: whatever the third group is, both real kits stay apart
    X = np.vstack([np.tile(np.array(LIGHT), (6, 1)), np.tile(np.array(DARK), (6, 1))])
    labels, margins = ta.cluster_teams(X, np.full(12, 40.0))
    assert not set(labels[:6]) & set(labels[6:]) and np.isfinite(margins).all() and ((margins >= 0) & (margins <= 1)).all()


def test_margin_matches_a_hand_computation_and_ignores_feature_scale():
    # one feature; groups at 0, 10 and 30 (4 tracks each) and one extra track at 4: its group centre moves to 0.8
    x = np.r_[np.zeros(4), 4.0, np.full(4, 10.0), np.full(4, 30.0)].reshape(-1, 1)
    labels, margins = ta.cluster_teams(x)
    assert labels[4] == labels[0] != labels[5]
    assert margins[4] == pytest.approx(((10 - 4) - (4 - 0.8)) / (10 - 4), abs=1e-4)  # 0.4667
    assert margins[0] == pytest.approx((10 - 0.8) / 10, abs=1e-4) and margins[5] == pytest.approx(1.0, abs=1e-4)  # 0.92; on its centre
    l2, m2 = ta.cluster_teams(x * 1000.0 + 7.0)  # another unit and offset: standardising removes both
    assert l2 == labels and np.allclose(m2, margins, atol=1e-4)


def test_video_run_and_rerun_from_its_cache_write_the_same_files(tmp_path, monkeypatch):
    X, w, truth = world(noise=9.0, seed=5); rng = np.random.default_rng(1)
    samples = {t: X[t] + rng.normal(0, 2.0, (8 + t % 3, 4)) for t in range(22)}; samples[40] = samples[0][:2]  # one short track
    rows = [[f, t, [0, 0, 10, 30], 0.9] for f in range(3) for t in list(range(22)) + [40]]
    (tmp_path / "tracks_rows.json").write_text(json.dumps({"tracks": rows}))
    monkeypatch.setattr(ta, "sample_video", lambda segment, by_f, every: samples)  # stands in for the footage
    monkeypatch.setattr(sys, "argv", ["team_assign.py", "clip.mp4", str(tmp_path / "tracks_rows.json"), "--out", str(tmp_path / "a")])
    ta.main()
    monkeypatch.setattr(sys, "argv", ["team_assign.py", str(tmp_path / "tracks_rows.json"), "--features", str(tmp_path / "a" / "team_features.json"),
                                      "--out", str(tmp_path / "b"), "--agg", str(tmp_path / "agg.json")])
    ta.main()
    for name in ("teams.json", "teams_v2.json"):
        assert (tmp_path / "a" / name).read_text() == (tmp_path / "b" / name).read_text()
    assert not (tmp_path / "b" / "team_features.json").exists() and json.load(open(tmp_path / "agg.json"))["tracks_too_short"] == 1
    assert "40" not in json.load(open(tmp_path / "a" / "teams_v2.json"))
    # the same cache against tracks whose ids were made again (here: shifted by 100) is refused, not silently mislabelled
    (tmp_path / "other_rows.json").write_text(json.dumps({"tracks": [[f, t + 100, b, s] for f, t, b, s in rows]}))
    monkeypatch.setattr(sys, "argv", ["team_assign.py", str(tmp_path / "other_rows.json"), "--features", str(tmp_path / "a" / "team_features.json"), "--out", str(tmp_path / "c")])
    with pytest.raises(SystemExit):
        ta.main()
    assert not (tmp_path / "c" / "teams.json").exists()


def test_load_teams_refuses_a_mixed_file_and_treats_a_missing_margin_as_not_confident(tmp_path):
    (tmp_path / "mixed.json").write_text(json.dumps({"1": "team_a", "2": {"team": "team_b", "margin": 0.9}}))
    with pytest.raises(ValueError):
        ta.load_teams(tmp_path / "mixed.json")
    (tmp_path / "v2.json").write_text('{"1": {"team": "team_a", "margin": null}, "2": {"team": "team_b", "margin": NaN}, '
                                      '"3": {"team": "unassigned", "margin": 0.99}, "4": {"team": "other", "margin": 0.3}}')
    labels, margins = ta.load_teams(tmp_path / "v2.json")
    assert labels == {1: "team_a", 2: "team_b", 4: "other"} and margins[1] == margins[2] == 0.0
    assert ta.confident_teams(tmp_path / "v2.json") == {4: "other"}  # at the threshold counts; unassigned never does
    (tmp_path / "empty.json").write_text("{}")
    assert ta.load_teams(tmp_path / "empty.json") == ({}, None) and ta.confident_teams(tmp_path / "empty.json") == {}


# ---- second step of decision record 03: kit colour from the detection cache ----------------------------------------

def test_wilson_interval_matches_a_hand_computation():
    assert ta.wilson(0, 0) is None
    assert ta.wilson(5, 10) == [0.2366, 0.7634]  # centre 0.5, half width 1.96 * sqrt(0.025 + 0.009604) / 1.38416
    assert ta.wilson(0, 10) == [0.0, round(3.8416 / 13.8416, 4)] and ta.wilson(10, 10)[1] == 1.0


def test_match_detections_takes_the_best_overlap_among_persons_on_the_floor():
    nan = np.full(4, np.nan); rows = []
    for f in (0, 1):
        rows += [(f, (0.0, 0, 10, 30), 0.9, "person", True, np.array(LIGHT)), (f, (100.0, 0, 110, 30), 0.9, "person", True, np.array(DARK) if f == 0 else nan),
                 (f, (200.0, 0, 210, 30), 0.9, "person", False, np.array(GREY)), (f, (300.0, 0, 310, 30), 0.9, "sports ball", True, nan)]
    cache = {"frame": np.array([r[0] for r in rows]), "box": np.array([r[1] for r in rows], np.float32), "label": np.array([r[3] for r in rows]),
             "floor": np.array([r[4] for r in rows]), "lab": np.array([r[5] for r in rows], np.float32)}
    by_f = {f: [(1, [1.0, 0, 11, 30]), (2, [100.0, 0, 110, 30]), (3, [200.0, 0, 210, 30]), (4, [300.0, 0, 310, 30]), (5, [6.0, 0, 16, 30])] for f in (0, 1)}
    by_f[2] = [(1, [1.0, 0, 11, 30])]  # a frame without any cached detection
    got, st = ta.match_detections(by_f, cache)
    # track 1 overlaps the light detection by 9/11, track 2 sits on the dark one; 3 is on a fan (floor filter), 4 on a ball, 5 overlaps by 4/16 only
    assert sorted(got) == [1, 2] and [f for f, _ in got[1]] == [0, 1] and np.allclose(got[1][0][1], LIGHT) and np.allclose(got[2][0][1], DARK)
    assert st == {"track_boxes": 11, "found_their_detection": 4, "share_found": round(4 / 11, 4), "min_iou": 0.5, "median_iou_of_the_matches": round((9 / 11 + 1) / 2, 3),
                  "share_of_track_boxes_with_a_usable_colour": round(3 / 11, 4)}  # the dark detection of frame 1 has no colour
    got, st = ta.match_detections(by_f, cache, use_floor=False)
    assert sorted(got) == [1, 2, 3] and st["found_their_detection"] == 6 and np.allclose(got[3][0][1], GREY)
    assert sorted(ta.match_detections(by_f, cache, min_iou=0.2)[0]) == [1, 2, 5]
    assert ta.match_detections({}, cache)[1]["share_found"] is None


def test_a_fitted_model_labels_new_colours_as_the_clustering_does():
    X, w, truth = world()
    model = ta.fit_teams(X, w); labels, margins = ta.cluster_teams(X, w)
    again, m2 = ta.apply_teams(model, X)
    assert again == labels == truth and np.allclose(m2, margins, atol=1e-5)
    mid = (np.array(LIGHT) + np.array(DARK)) / 2
    g, m = ta.apply_teams(model, np.array([LIGHT, DARK, GREY, mid, [np.nan] * 4]))
    assert g[:3] == ["team_a", "team_b", "other"] and m[:3].min() > 0.8 and m[3] < 0.15 and g[4] == ta.UNASSIGNED and m[4] == 0.0
    assert ta.fit_teams(X[:2], w[:2]) is None and ta.apply_teams(None, X[:3]) == ([ta.UNASSIGNED] * 3, pytest.approx([0, 0, 0]))
    assert ta.apply_teams(model, np.zeros((0, 4)))[0] == []
    with pytest.raises(ValueError):
        ta.fit_teams(X, w[:-1])


def test_confident_per_frame_counts_boxes_and_frames_with_six_of_a_team():
    v2 = {t: {"team": "team_a", "margin": 0.9} for t in range(6)} | {6: {"team": "team_a", "margin": 0.1}} | {t: {"team": "team_b", "margin": 0.9} for t in range(10, 15)}
    v2 |= {20: {"team": "other", "margin": 0.9}, 21: {"team": "other", "margin": 0.3}, 30: {"team": ta.UNASSIGNED, "margin": 0.0}}
    by_f = {f: list(range(6)) + list(range(10, 15)) + [20] for f in range(5)} | {f: list(range(5)) + [6] + list(range(10, 15)) + [20, 21, 30, 77] for f in range(5, 10)}
    c = ta.confident_per_frame(by_f, v2)
    assert c["track_boxes"] == 135 and c["frames"] == 10
    assert c["share_of_track_boxes_with_a_confident_group"] == round(120 / 135, 4) and c["share_of_track_boxes_with_a_confident_team_of_five"] == round(105 / 135, 4)
    assert c["share_of_track_boxes_on_tracks_too_short_or_unassigned"] == round(10 / 135, 4)  # track 30 and track 77, which has no label at all
    assert c["share_confident_among_boxes_of_each_group"] == {"team_a": round(55 / 60, 4), "team_b": 1.0, "other": 1.0}
    over = c["share_of_frames_with_more_than_5_confident_of_one_team"]
    assert over["all_frames_with_a_box"] == {"frames": 10, "team_a": 0.5, "team_b": 0.0, "either_team": 0.5, "either_team_frames": 5,
                                             "either_team_interval_95_frames_as_independent": ta.wilson(5, 10), "most_confident_of_one_team_in_a_frame": 6}
    assert over["frames_with_8_to_13_boxes"]["frames"] == 5 and over["frames_with_8_to_13_boxes"]["either_team"] == 1.0  # the other five frames hold 15 boxes
    assert c["confident_rest_group_per_frame"] == {"mean": 1.5, "share_of_frames_with_more_than_3": 0.0}
    assert ta.confident_per_frame(by_f, v2, min_margin=0.95)["share_of_track_boxes_with_a_confident_group"] == 0.0
    assert ta.confident_per_frame({}, v2) == {"track_boxes": 0, "frames": 0, "confident_margin": 0.3}


def test_margin_distribution_over_tracks_and_over_boxes():
    v2 = {1: {"team": "team_a", "margin": 0.1}, 2: {"team": "team_a", "margin": 0.2}, 3: {"team": "team_b", "margin": 0.6}, 4: {"team": "team_b", "margin": 0.8},
          5: {"team": ta.UNASSIGNED, "margin": 0.0}}
    d = ta.margin_distribution(v2, {1: 10, 2: 10, 3: 10, 4: 70, 5: 500})
    assert d["n_tracks"] == 4 and d["over_tracks"] == [0.13, 0.175, 0.4, 0.65, 0.74]
    assert d["over_boxes"] == [0.1, 0.6, 0.8, 0.8, 0.8]  # 70 of the 100 boxes are on the track with margin 0.8
    assert d["share_of_tracks_under"]["0.3"] == 0.5 and d["share_of_boxes_on_tracks_under"] == {"0.1": 0.0, "0.2": 0.1, "0.3": 0.2, "0.5": 0.2}
    assert d["by_group"]["team_b"] == {"tracks": 2, "boxes": 80, "over_tracks": [0.62, 0.65, 0.7, 0.75, 0.78], "over_boxes": [0.6, 0.8, 0.8, 0.8, 0.8]}
    assert ta.margin_distribution({}, {}) == {"n_tracks": 0}


def test_lightness_check_says_which_axis_separates_the_lighter_kit_from_the_rest_group():
    rng = np.random.default_rng(0); w = np.full(24, 40.0)
    # a rest group that is as neutral as the light kit and as dark as the dark kit: only lightness tells it from the light kit
    X = np.vstack([np.array(c) + rng.normal(0, 1.5, (8, 4)) for c in (LIGHT, DARK, (60.0, 128.0, 128.0, 6.0))]); w[16:] = 30.0
    labels, _ = ta.cluster_teams(X, w)
    assert labels == ["team_a"] * 8 + ["team_b"] * 8 + ["other"] * 8
    c = ta.lightness_check(X, w, labels)
    assert c["computable"] and c["lighter_kit"] == "team_a" and c["darker_kit"] == "team_b" and c["boxes"] == {"lighter_kit": 320, "rest_group": 240}
    assert c["lightness_L"]["d_prime"] > 50 and c["lightness_L"]["share_of_boxes_on_the_wrong_side_of_the_midpoint"] == {"lighter_kit": 0.0, "rest_group": 0.0}
    assert abs(c["lightness_L"]["mean_lighter_kit"] - 200) < 2 and abs(c["lightness_L"]["mean_rest_group"] - 60) < 2
    assert c["colour_a"]["d_prime"] < 1.5 and c["colour_b"]["d_prime"] < 1.5  # no colour difference was put in
    assert c["darker_kit_against_rest_group_d_prime"]["colour_a"] > 10 and c["darker_kit_against_rest_group_d_prime"]["lightness_L"] < 1.5
    assert c["clustered_again_without_lightness"]["share_of_the_boxes_of_both_that_change_group"] > 0.1  # without L the two cannot be told apart
    # the usual world: the rest group also differs in colour, so dropping lightness changes nothing
    X, w, truth = world(); c = ta.lightness_check(X, w, truth)
    assert c["clustered_again_without_lightness"]["share_of_the_boxes_of_both_that_change_group"] == 0.0 and c["clustered_again_on_a_and_b_only"]["groups_of_this_run_that_map_to_distinct_groups"] == 3
    assert ta.lightness_check(X[:18], w[:18], truth[:18]) == {"computable": False}  # no rest group


def cache_world(tmp_path, name="dets_G30.npz"):
    """Six light, five dark and two grey people standing still for 12 frames, saved as a detection cache, and tracks on them."""
    from msu_alpha.vision.track import save_dets
    rng = np.random.default_rng(2); kit = [LIGHT] * 6 + [DARK] * 5 + [GREY] * 2; rows, tracks = [], []
    for f in range(12):
        for t, c in enumerate(kit):
            b = (50.0 * t, 100.0, 50.0 * t + 20, 160.0)
            rows.append((f, b, 0.9, "person", True, np.array(c) + rng.normal(0, 1.0, 4))); tracks.append([f, t + 1, [b[0] + 1, b[1], b[2] + 1, b[3]], 0.9])
        rows.append((f, (900.0, 0.0, 920.0, 60.0), 0.9, "person", False, np.array(GREY)))  # a fan off the floor
    tracks += [[f, 99, [900.0, 0.0, 920.0, 60.0], 0.9] for f in range(12)] + [[0, 50, [0.0, 100.0, 20.0, 160.0], 0.9]]  # a track on the fan, and one box only
    save_dets(tmp_path / name, rows, [(f, None if f == 0 else np.array([[1.0, 0, 0], [0, 1.0, 0]])) for f in range(12)])
    (tmp_path / "tracks_rows.json").write_text(json.dumps({"tracks": tracks}))
    return tmp_path / name, tmp_path / "tracks_rows.json"


def test_main_from_the_detection_cache_needs_no_video(tmp_path, monkeypatch, capsys):
    pytest.importorskip("scipy")
    dets, tracks = cache_world(tmp_path)
    monkeypatch.setattr(sys, "argv", ["team_assign.py", "--dets", str(dets), str(tracks), "--out", str(tmp_path / "out"), "--agg", str(tmp_path / "agg.json"), "--agg-key", "pass_1"])
    ta.main()
    new = json.load(open(tmp_path / "out" / "teams_v2.json")); old = json.load(open(tmp_path / "out" / "teams.json"))
    assert {t: r["team"] for t, r in new.items()} == old == {str(t): g for t, g in zip(range(1, 14), ["team_a"] * 6 + ["team_b"] * 5 + ["other"] * 2)}
    assert min(r["margin"] for r in new.values()) > 0.8
    agg = json.load(open(tmp_path / "agg.json"))["pass_1"]
    assert agg["colour_source"] == "detection cache" and "NOT validated" in agg["note"] and agg["tracks_assigned"] == 13 and agg["tracks_too_short"] == 2
    assert agg["detection_match"]["track_boxes"] == 13 * 12 + 13 and agg["detection_match"]["found_their_detection"] == 13 * 12 + 1  # the fan's track finds nothing
    c = agg["confident_teams_by_box_and_frame"]
    assert c["share_of_frames_with_more_than_5_confident_of_one_team"]["all_frames_with_a_box"]["team_a"] == 1.0  # six light players in every frame
    assert c["share_of_frames_with_more_than_5_confident_of_one_team"]["all_frames_with_a_box"]["team_b"] == 0.0
    assert agg["lightness_between_lighter_kit_and_rest_group"]["lighter_kit"] == "team_a" and agg["margin_distribution"]["n_tracks"] == 13
    assert len(json.dumps(agg)) < 6000  # aggregates only
    # a second run under another key keeps the first; a video or a feature cache next to --dets is refused
    monkeypatch.setattr(sys, "argv", ["team_assign.py", "--dets", str(dets), str(tracks), "--out", str(tmp_path / "out"), "--agg", str(tmp_path / "agg.json"), "--agg-key", "again"])
    ta.main()
    assert sorted(json.load(open(tmp_path / "agg.json"))) == ["again", "pass_1"]
    monkeypatch.setattr(sys, "argv", ["team_assign.py", "clip.mp4", str(tracks), "--dets", str(dets), "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit):
        ta.main()


def test_cache_aggregates_are_refused_for_a_game_outside_training(tmp_path, monkeypatch):
    pytest.importorskip("scipy")
    dets, tracks = cache_world(tmp_path, "dets_G27.npz")
    monkeypatch.setattr(sys, "argv", ["team_assign.py", "--dets", str(dets), str(tracks), "--out", str(tmp_path / "out"), "--agg", str(tmp_path / "agg.json")])
    with pytest.raises(PermissionError):
        ta.main()
    assert not (tmp_path / "out").exists() and not (tmp_path / "agg.json").exists()
    ta.refuse_other_games("/x/dets_G30.npz", "/x/G38/tracks.json")


# ---- review of the cache route: tests that try to break it -----------------------------------------------------------

def test_lightness_check_follows_the_lighter_kit_when_the_darker_kit_has_more_boxes():
    """The lighter kit is not always team_a: names follow box counts. With more dark boxes the dark kit is team_a, and
    the check must still compare the LIGHT kit with the rest group, and say so in its note."""
    rng = np.random.default_rng(1)
    X = np.vstack([np.array(c) + rng.normal(0, 1.5, (n, 4)) for c, n in ((DARK, 10), (LIGHT, 8), (GREY, 4))]); w = np.full(22, 40.0)
    labels, _ = ta.cluster_teams(X, w)
    assert labels == ["team_a"] * 10 + ["team_b"] * 8 + ["other"] * 4
    c = ta.lightness_check(X, w, labels)
    assert c["lighter_kit"] == "team_b" and c["darker_kit"] == "team_a" and c["boxes"] == {"lighter_kit": 320, "rest_group": 160} and "circular" in c["note"]
    assert abs(c["lightness_L"]["mean_lighter_kit"] - LIGHT[0]) < 2 and abs(c["lightness_L"]["mean_rest_group"] - GREY[0]) < 2
    assert c["lightness_L"]["share_of_boxes_on_the_wrong_side_of_the_midpoint"] == {"lighter_kit": 0.0, "rest_group": 0.0}
    assert c["clustered_again_without_lightness"]["groups_of_this_run_that_map_to_distinct_groups"] == 3
    # one track per group: no spread, so no distance in spreads; nothing divides by zero
    one = ta.lightness_check(X[[0, 10, 18]], w[[0, 10, 18]], ["team_a", "team_b", "other"])
    assert one["lightness_L"]["d_prime"] is None and one["lightness_L"]["pooled_spread"] == 0.0


def test_a_track_whose_detections_have_no_colour_is_too_short_and_not_a_team(tmp_path, monkeypatch, capsys):
    """Every box of a track finds its detection, but the cache holds no colour for it (NaN rows): the track must be
    counted as found, get no team, and must not turn the margins of the others into NaN."""
    pytest.importorskip("scipy")
    from msu_alpha.vision.track import save_dets
    dets, tracks = cache_world(tmp_path); t = json.loads(tracks.read_text())["tracks"]
    z = np.load(dets); rows = [(int(f), tuple(b), float(s), str(l), bool(fl), lab) for f, b, s, l, fl, lab in zip(z["frame"], z["box"], z["score"], z["label"], z["floor"], z["lab"])]
    rows += [(f, (700.0, 100.0, 720.0, 160.0), 0.9, "person", True, np.full(4, np.nan)) for f in range(12)]; t += [[f, 60, [700.0, 100.0, 720.0, 160.0], 0.9] for f in range(12)]
    save_dets(dets, rows, [(f, None if f == 0 else np.array([[1.0, 0, 0], [0, 1.0, 0]])) for f in range(12)]); tracks.write_text(json.dumps({"tracks": t}))
    monkeypatch.setattr(sys, "argv", ["team_assign.py", "--dets", str(dets), str(tracks), "--out", str(tmp_path / "out"), "--agg", str(tmp_path / "agg.json")])
    ta.main()
    agg = json.load(open(tmp_path / "agg.json")); new = json.load(open(tmp_path / "out" / "teams_v2.json"))
    assert "60" not in new and agg["tracks_assigned"] == 13 and agg["tracks_too_short"] == 3 and all(np.isfinite(r["margin"]) and r["margin"] > 0.8 for r in new.values())
    assert agg["detection_match"]["found_their_detection"] == 13 * 12 + 1 + 12 and agg["detection_match"]["share_of_track_boxes_with_a_usable_colour"] == round((13 * 12 + 1) / (13 * 12 + 13 + 12), 4)



# ---------- confirmation on a second clip

def _block(box=0.83, tracks=0.80, median=0.61, d=3.0, over=(317, 3550), light=True, rest=2.43, clip=None):
    """One aggregate block of the cache route with only the fields the confirmation reads."""
    return {"tracks_assigned": 225, "cluster_margin_median": median, "margins": {"share_of_tracks_confident": tracks, "margin_quartiles": [0.3, median, 0.7]},
            "tracks_by_group": {"team_a": 98, "team_b": 74, "other": 53}, "share_of_those_frames_with_at_most_5_per_team": 0.7, **({"clip": clip} if clip else {}),
            "frames_with_8_to_13_tracked": 3020 if rest is not None else 0, **({"mean_per_frame_in_those": {"team_a": 4.6, "other": rest}} if rest is not None else {}),
            "confident_teams_by_box_and_frame": {"track_boxes": 1000, "share_of_track_boxes_with_a_confident_group": box, "share_of_frames_with_more_than_5_confident_of_one_team": {
                "all_frames_with_a_box": {"frames": over[1], "either_team": round(over[0] / over[1], 4), "either_team_interval_95_frames_as_independent": ta.wilson(*over), "most_confident_of_one_team_in_a_frame": 7}}},
            "lightness_between_lighter_kit_and_rest_group": {"computable": True, "lightness_L": {"d_prime": d}, "colour_a": {"d_prime": 0.1}, "colour_b": {"d_prime": 2.0},
                                                             "clustered_again_without_lightness": {"share_of_the_boxes_of_both_that_change_group": 0.25}} if light else {"computable": False}}


def test_team_confirmation_reads_every_block_by_the_fixed_tolerances():
    ref = {"p1": _block(), "v2": _block(box=0.87), "written": "a key that is not a block"}
    c = ta.team_confirmation(ref, {"p1": _block(box=0.88, median=0.56), "v2": _block(box=0.875), "only_here": _block()}, "G30", "G31")
    assert sorted(c["headlines"]) == ["p1", "v2"]  # blocks are matched by their key; anything that is not a block of both files is left out
    m = c["headlines"]["p1"]["team_margins_look_the_same"]
    assert m["verdict"] == "confirms" and m["numbers"]["share_of_track_boxes_with_a_confident_group"] == {"G30": 0.83, "G31": 0.88, "difference": 0.05, "tolerance": 0.05, "within": True}
    assert m["numbers"]["cluster_margin_median"]["difference"] == -0.05 and m["rule_set"] == ta.RULE_FIRST and c["disagreements"] == []
    assert {h["verdict"] for H in c["headlines"].values() for h in H.values()} == {"confirms"}
    c = ta.team_confirmation(ref, {"p1": _block(box=0.89), "v2": _block(box=0.5, tracks=0.5, median=0.3)}, "G30", "G31")
    assert c["headlines"]["p1"]["team_margins_look_the_same"]["verdict"] == "confirms in part" and c["headlines"]["v2"]["team_margins_look_the_same"]["verdict"] == "does not confirm"
    assert c["disagreements"][0] == "p1: team_margins_look_the_same: share_of_track_boxes_with_a_confident_group" and len(c["disagreements"]) == 4
    # lightness: the fixed 2 pooled spreads; a clip without a rest group cannot say
    L = "lightness_separates_the_lighter_kit_from_the_rest_group"; one = lambda **kw: ta.team_confirmation({"p1": _block()}, {"p1": _block(**kw)}, "G30", "G31")["headlines"]["p1"]
    assert one(d=2.0)[L]["verdict"] == "confirms" and one(d=1.9)[L]["verdict"] == "does not confirm" and one(light=False)[L]["verdict"] == "cannot be read on this clip"
    assert ta.team_confirmation({"p1": _block(d=1.0)}, {"p1": _block()})["headlines"]["p1"][L]["verdict"].startswith("cannot be read: the rule does not give")
    # the five-per-team check was added after the second clip was seen and says so; alike margins do not hide it
    F = "five_per_team_check_looks_the_same"; h = one(over=(1770, 3570))
    assert h[F]["verdict"] == "does not confirm" and h["team_margins_look_the_same"]["verdict"] == "confirms" and "not blind" in h[F]["rule_set"]
    assert h[F]["G31"]["share_of_frames_with_more_than_5_confident_of_one_team"] == 0.4958 and one(over=(330, 3570))[F]["verdict"] == "confirms"  # 9.2% against 8.9%: the intervals overlap
    c = ta.team_confirmation({"p1": _block()}, {"p1": _block(over=(1770, 3570))}, "G30", "G31")
    assert c["disagreements"] == ["p1: five_per_team_check_looks_the_same"] and "alike margins do not make the team labels alike" in c["reading"]


def test_a_rest_group_of_another_kind_is_not_the_same_lightness_finding():
    """The case of the real confirmation clip: lightness d-prime passes the rule set first, but the 'rest group' is 0.41
    tracks per full frame against 2.43 on the fitting clip. That must not read as a plain 'confirms'."""
    L, G = "lightness_separates_the_lighter_kit_from_the_rest_group", "rest_group_looks_the_same"
    one = lambda **kw: ta.team_confirmation({"p1": _block()}, {"p1": _block(**kw)}, "G30", "G31")
    c = one(rest=0.41, d=3.76); h = c["headlines"]["p1"]
    assert h[G]["verdict"] == "does not confirm" and "not blind" in h[G]["rule_set"] and h[G]["G31"]["rest_group_mean_per_frame_with_8_to_13_tracked"] == 0.41 and h[G]["G30"]["rest_group_tracks"] == 53
    assert h[L]["verdict"].startswith("confirms by the rule set first only") and h[L]["by_the_rule_set_first_alone"] == "confirms" and "p1: rest_group_looks_the_same" in c["disagreements"]
    assert one(rest=1.3)["headlines"]["p1"][G]["verdict"] == "confirms" and one(rest=1.3)["headlines"]["p1"][L]["verdict"] == "confirms"  # 2.43 against 1.3: under a factor of 2
    assert one(rest=1.2)["headlines"]["p1"][G]["verdict"] == "does not confirm" and one(rest=4.86)["headlines"]["p1"][G]["verdict"] == "does not confirm"  # a factor of 2 or more, either way
    assert one(rest=0.41, d=1.0)["headlines"]["p1"][L]["verdict"] == "does not confirm"  # a failed lightness reading is not softened by the rest-group check
    assert one(rest=None)["headlines"]["p1"][G]["verdict"] == "cannot be read on this clip" and one(rest=None)["headlines"]["p1"][L]["verdict"] == "confirms"
    assert ta.team_confirmation({"p1": _block(rest=0.0)}, {"p1": _block(rest=0.0)})["headlines"]["p1"][G]["verdict"] == "confirms"  # no rest group on either clip is alike
    assert "does not protect a rule that needs teams of five" in c["reading"]


def test_team_confirmation_refuses_a_wrong_reference():
    ref, new = {"p1": _block(clip="training clip G30, pass 1")}, {"p1": _block(clip="training clip G31, pass 1")}
    assert sorted(ta.team_confirmation(ref, new, "G30", "G31")["headlines"]) == ["p1"]
    for a, b, names, word in ((ref, {"p1": _block(clip="training clip G30 again")}, ("G30", "G31"), "cannot confirm its own"), ({**new, "confirmation": {"reference_clip": "G30"}}, {"p1": _block(clip="G32")}, ("G31", "G32"), "itself a confirmation"),
                              (ref, new, ("G31", "G30"), "is called G31 but its block says"), (ref, new, ("G30", "G33"), "is called G33 but its block says")):
        with pytest.raises(ValueError, match=word):
            ta.team_confirmation(a, b, *names)


def test_main_adds_the_confirmation_to_the_aggregates_of_a_second_clip(tmp_path, monkeypatch, capsys):
    pytest.importorskip("scipy")
    dets, tracks = cache_world(tmp_path); run = lambda *extra: (monkeypatch.setattr(sys, "argv", ["team_assign.py", "--dets", str(dets), str(tracks), "--out", str(tmp_path / "out"), *extra]), ta.main())
    run("--agg", str(tmp_path / "first.json"), "--agg-key", "pass_1"); first = (tmp_path / "first.json").read_text()
    for key in ("pass_1", "again"):  # two tracks files of the second clip, written one after the other into one file
        run("--agg", str(tmp_path / "second.json"), "--agg-key", key, "--confirm-of", str(tmp_path / "first.json"), "--confirm-names", "first,second")
    b = json.load(open(tmp_path / "second.json")); c = b["confirmation"]
    assert sorted(b) == ["again", "confirmation", "pass_1"] and b["pass_1"] == json.loads(first)["pass_1"] and (tmp_path / "first.json").read_text() == first
    R = c["headlines"]["pass_1"].pop("rest_group_looks_the_same")  # this small world has no frame with 8 to 13 tracked, so the rest groups cannot be compared
    assert R["verdict"] == "cannot be read on this clip" and R["second"]["frames_with_8_to_13_tracked"] == 0
    assert sorted(c["headlines"]) == ["pass_1"] and {h["verdict"] for h in c["headlines"]["pass_1"].values()} == {"confirms"} and c["disagreements"] == []
    c["headlines"]["pass_1"]["rest_group_looks_the_same"] = R
    assert c == ta.team_confirmation(json.loads(first), {k: v for k, v in b.items() if k != "confirmation"}, "first", "second") and len(json.dumps(c)) < 6000
    with pytest.raises(SystemExit):  # the blocks are matched by key, so a key is needed
        run("--agg", str(tmp_path / "x.json"), "--confirm-of", str(tmp_path / "first.json"))
    with pytest.raises(SystemExit):  # one name, or the same name twice, cannot tell the two clips apart
        run("--agg", str(tmp_path / "x.json"), "--agg-key", "pass_1", "--confirm-of", str(tmp_path / "first.json"), "--confirm-names", "same,same")
    with pytest.raises(ValueError, match="itself a confirmation"):  # the second clip's file may not serve as the reference of a third
        run("--agg", str(tmp_path / "x.json"), "--agg-key", "pass_1", "--confirm-of", str(tmp_path / "second.json"), "--confirm-names", "second,third")
    (tmp_path / "G27").mkdir(); (tmp_path / "G27" / "agg.json").write_text(first)
    with pytest.raises(PermissionError):  # a reference file of a game outside training is refused like any other input
        run("--agg", str(tmp_path / "y.json"), "--agg-key", "pass_1", "--confirm-of", str(tmp_path / "G27" / "agg.json"))
    assert not (tmp_path / "x.json").exists() and not (tmp_path / "y.json").exists()


def test_committed_team_confirmation_is_what_the_code_gives_on_the_two_files():
    a, b = (TOOLS.parents[1] / "results" / "vision" / f"team_assign_{c}.json" for c in ("G30", "G31"))
    if not (a.exists() and b.exists()):
        pytest.skip("results not written yet")
    text = b.read_text(); r30, r31 = json.loads(a.read_text()), json.loads(text)
    assert "/Users" not in text and "MSU-Alpha-3-private" not in text and set(r31) == set(r30) | {"confirmation"}
    assert all("G31" in r31[k]["clip"] and set(r31[k]) == set(r30[k]) and r31[k]["margins"]["confident_margin"] == r30[k]["margins"]["confident_margin"] == ta.CONFIDENT_MARGIN
               and r31[k]["detection_match"]["min_iou"] == r30[k]["detection_match"]["min_iou"] for k in r30)
    assert r31["confirmation"] == ta.team_confirmation(r30, {k: v for k, v in r31.items() if k != "confirmation"}, "G30", "G31")
