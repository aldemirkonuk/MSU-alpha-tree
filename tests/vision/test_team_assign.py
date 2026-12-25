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


# ---- the variant study (record 03, risks): why the groups fail on a second clip, and what was tried ------------------
def test_picture_bottom_finds_a_pile_up_with_a_cliff_and_nothing_else():
    rng = np.random.default_rng(0); feet = rng.uniform(380, 600, 2000)
    assert ta.picture_bottom(np.r_[feet, rng.uniform(616.5, 619.5, 400)]) == 620.0  # boxes cut by a bar at 620 pile up just above it
    assert ta.picture_bottom(feet) == 720.0  # boxes that merely stop at 600 are no pile-up: the picture reaches the frame's edge
    assert ta.picture_bottom(np.r_[feet, np.full(400, 719.0)]) == 720.0  # cut by the frame itself
    assert ta.picture_bottom(np.r_[feet, rng.uniform(616.5, 619.5, 400), rng.uniform(620, 640, 1500)]) == 720.0  # as many boxes end below it: no cliff
    rows = np.repeat(380.0 + 16.0 * np.arange(13), 100)  # thirteen people each on a row of their own: the first row is a pile with a cliff, but nearly all boxes end below it
    assert ta.picture_bottom(rows) == 720.0 and ta.picture_bottom(np.r_[rows, np.full(200, 618.0)]) == 620.0
    assert ta.picture_bottom([618.0] * 49) == 720.0 and ta.picture_bottom([]) == 720.0 and ta.picture_bottom([np.nan, 100.0]) == 720.0
    assert ta.picture_bottom(np.r_[feet, rng.uniform(616.5, 619.5, 400)] / 2, height=360.0, bin_px=2.0) == 310.0  # another frame size


def test_feet_in_picture_drops_the_boxes_cut_by_the_lower_limit():
    by_f = {0: [(1, [0, 100, 20, 400.0]), (2, [0, 500, 20, 618.0])], 1: [(2, [0, 500, 20, 609.0])], 2: [(3, [0, 0, 5, 607.9])]}
    assert ta.feet_in_picture(by_f, 620.0) == {0: [(1, [0, 100, 20, 400.0])], 2: [(3, [0, 0, 5, 607.9])]}  # 608 and below the limit are cut, a frame left empty goes
    assert ta.feet_in_picture(by_f, 720.0) == by_f and ta.feet_in_picture({}, 620.0) == {}


def test_variant_list_has_48_variants_and_the_current_method_first():
    V = ta.variant_list()
    assert len(V) == len(set(V)) == 48 and V[0] == ta.CURRENT_VARIANT and ta.variant_name(V[0]) == "L_a_b_spread|k3|track|all"
    assert ta.variant_name(("L", 5, "detection", "feet_in_picture")) == "L|k5|detection|feet_in_picture"


def test_vote_teams_takes_the_plurality_of_a_tracks_boxes_and_its_vote_margin():
    rng = np.random.default_rng(1); box = lambda c, n: np.array(c) + rng.normal(0, 1.0, (n, 4))
    rows = [box(LIGHT, 40), box(LIGHT, 40), box(DARK, 30), box(GREY, 10), np.vstack([box(LIGHT, 15), box(DARK, 5)]), np.vstack([box(DARK, 6), box(GREY, 6)]), np.full((3, 4), np.nan)]
    labels, margins = ta.vote_teams(rows, (0, 1, 2, 3))
    # boxes: light 95, dark 41, grey 16 -> team_a light, team_b dark, other grey; a tie goes to the group named first
    assert labels == ["team_a", "team_a", "team_b", "other", "team_a", "team_b", ta.UNASSIGNED]
    assert np.allclose(margins, [1, 1, 1, 1, 0.5, 0.0, 0.0])
    assert ta.vote_teams(rows, (0,))[0] == labels  # lightness alone tells these three apart as well
    assert ta.vote_teams([], (0, 1))[0] == [] and ta.vote_teams([np.full((2, 4), np.nan)], (0,)) == ([ta.UNASSIGNED], pytest.approx(np.zeros(1)))
    assert ta.vote_teams([box(LIGHT, 1), box(DARK, 1)], (0, 1, 2, 3), k=3)[0] == [ta.UNASSIGNED] * 2  # fewer boxes than groups


def test_assign_variant_runs_the_old_method_by_default_and_each_other_variant():
    rng = np.random.default_rng(4); kit = [LIGHT] * 6 + [DARK] * 5 + [GREY] * 3
    samples = {t + 1: [np.array(c) + rng.normal(0, 1.0, 4) for _ in range(20)] for t, c in enumerate(kit)}; samples[99] = [np.array(LIGHT)] * 3
    truth = ["team_a"] * 6 + ["team_b"] * 5 + ["other"] * 3
    ids, X, w, short, labels, margins = ta.assign_variant(samples)
    _, X0, w0, _ = ta.track_features(samples); old = ta.cluster_teams(X0.round(3), w0)
    assert ids == list(range(1, 15)) and short == 1 and labels == truth == old[0] and np.allclose(margins, old[1]) and X.shape == (14, 4)
    for f in ("L_a_b", "L", "a_b"):
        for unit in ta.UNITS:
            assert ta.assign_variant(samples, f, 3, unit)[4] == truth, (f, unit)
    # a fourth colour, pure green, on 2 tracks: with 4 groups the two heaviest are still the teams and both small groups are "other"
    green = (120.0, 80.0, 160.0, 5.0); samples.update({20: [np.array(green) + rng.normal(0, 1.0, 4) for _ in range(20)], 21: [np.array(green) + rng.normal(0, 1.0, 4) for _ in range(20)]})
    for unit in ta.UNITS:
        assert ta.assign_variant(samples, "L_a_b_spread", 4, unit)[4] == truth + ["other"] * 2
    with pytest.raises(ValueError):
        ta.assign_variant(samples, "hue")
    with pytest.raises(ValueError):
        ta.assign_variant(samples, unit="pixel")


def test_block_interval_resamples_whole_blocks():
    assert ta.block_interval(np.ones(600)) == [1.0, 1.0] and ta.block_interval(np.zeros(600)) == [0.0, 0.0] and ta.block_interval(np.ones(100)) is None
    x = np.r_[np.ones(150), np.zeros(150)]; lo, hi = ta.block_interval(x)  # two blocks, one all 1 and one all 0: a resample is 0, 0.5 or 1
    assert (lo, hi) == (0.0, 1.0)
    rng = np.random.default_rng(0); y = (rng.random(3000) < 0.3).astype(float); lo, hi = ta.block_interval(y)
    assert lo < y.mean() < hi and hi - lo < 0.1 and ta.block_interval(y) == [lo, hi]  # independent frames: a narrow interval, the same each time
    z = np.repeat((rng.random(20) < 0.3).astype(float), 150); lo2, hi2 = ta.block_interval(z)
    assert hi2 - lo2 > 3 * (hi - lo)  # the same number of frames in runs of 150 alike: far wider, which frames taken as independent would hide


def _frames(n, people):
    """by_f of n frames in which every track id of `people` has one box."""
    return {f: list(people) for f in range(n)}


def test_truth_free_checks_count_frames_boxes_and_group_sizes():
    v2 = {**{t: {"team": "team_a", "margin": 0.9} for t in range(1, 7)}, **{t: {"team": "team_b", "margin": 0.9} for t in range(7, 11)},
          11: {"team": "team_b", "margin": 0.1}, 12: {"team": "other", "margin": 0.9}, 13: {"team": "other", "margin": 0.9}}
    by_f = {**_frames(300, range(1, 14)), **{f: list(range(2, 14)) + [77] for f in range(300, 400)}}  # 300 frames with six of team_a, then 100 with five and an unlabelled track
    c = ta.truth_free_checks(by_f, v2)
    assert c["frames"] == 400 and c["track_boxes"] == 400 * 13 and c["share_of_frames_with_more_than_5_confident_of_one_team"] == 0.75 and c["most_confident_of_one_team_in_a_frame"] == 6
    assert c["share_of_track_boxes_on_a_confident_team"] == round((300 * 10 + 100 * 9) / 5200, 4)  # the unconfident team_b track and the rest do not count
    assert c["frames_with_8_to_13_tracked"] == 400 and c["mean_per_full_frame"] == {"team_a": 5.75, "team_b": 5.0, "rest": 2.0}
    lo, hi = c["interval_95_blocks_of_150_frames"]; assert lo <= 0.75 <= hi and hi - lo > 0.3  # three blocks, two of them all over: wide
    assert ta.truth_free_checks({}, v2) == {"frames": 0, "track_boxes": 0}
    assert ta.truth_free_checks(_frames(10, range(1, 4)), v2)["mean_per_full_frame"] is None  # no frame with 8 to 13 tracked


def _checks(a=0.05, b=0.7, ta_=4.5, tb=4.0, rest=2.5):
    return {"frames": 100, "track_boxes": 1000, "share_of_frames_with_more_than_5_confident_of_one_team": a, "interval_95_blocks_of_150_frames": [a, a], "most_confident_of_one_team_in_a_frame": 6,
            "share_of_track_boxes_on_a_confident_team": b, "frames_with_8_to_13_tracked": 90, "mean_per_full_frame": {"team_a": ta_, "team_b": tb, "rest": rest}}


def test_rule_pass_reads_each_threshold_at_its_edge():
    assert ta.rule_pass(_checks()) == {"a": True, "b": True, "c": True, "passes": True}
    assert ta.rule_pass(_checks(a=0.10, b=0.60, ta_=5.25, tb=3.5, rest=1.5))["passes"] and ta.rule_pass(_checks(rest=4.5))["passes"]
    assert ta.rule_pass(_checks(a=0.1001)) == {"a": False, "b": True, "c": True, "passes": False}
    assert ta.rule_pass(_checks(b=0.5999)) == {"a": True, "b": False, "c": True, "passes": False}
    for kw in ({"ta_": 5.26}, {"tb": 3.49}, {"rest": 1.49}, {"rest": 4.51}):
        assert ta.rule_pass(_checks(**kw)) == {"a": True, "b": True, "c": False, "passes": False}
    assert ta.rule_pass({"frames": 0, "track_boxes": 0}) == {"a": False, "b": False, "c": False, "passes": False}
    assert not ta.rule_pass({**_checks(), "mean_per_full_frame": None})["passes"]


def test_summarise_seeds_needs_every_seed_and_choose_variant_follows_the_rule():
    s = ta.summarise_seeds([_checks(a=0.02), _checks(a=0.08), _checks(a=0.04), _checks(a=0.09), _checks(a=0.03)])
    assert s["a_share_of_frames_over_5"] == {"median": 0.04, "least": 0.02, "most": 0.09, "interval_95_of_the_median_seed": [0.04, 0.04]}
    assert s["seeds"] == 5 and s["seeds_meeting"] == {"a": 5, "b": 5, "c": 5, "passes": 5} and s["passes_in_every_seed"] and s["c_mean_per_full_frame_median_over_seeds"] == {"team_a": 4.5, "team_b": 4.0, "rest": 2.5}
    one_bad = ta.summarise_seeds([_checks()] * 4 + [_checks(a=0.5)])
    assert one_bad["seeds_meeting"]["passes"] == 4 and not one_bad["passes_in_every_seed"]
    S = lambda a, b=0.7: ta.summarise_seeds([_checks(a=a, b=b)] * 5); order = ["cur", "v1", "v2", "v3", "bad"]
    # v1 is lowest on (a); v2 is within 0.01 of it and has more boxes on a team: v2 wins. The current method passes but is 0.03 higher.
    pick = ta.choose_variant({"cur": S(0.06), "v1": S(0.03, 0.65), "v2": S(0.04, 0.75), "v3": S(0.041, 0.9), "bad": one_bad}, order)
    assert pick == {"passing": ["cur", "v1", "v2", "v3"], "chosen": "v2", "tied_on_a": ["v1", "v2"]}
    assert ta.choose_variant({"cur": S(0.04), "v1": S(0.04)}, order)["chosen"] == "cur"  # a full tie goes to the earliest in the listed order
    assert ta.choose_variant({"cur": one_bad, "bad": S(0.5)}, order) == {"passing": [], "chosen": None, "tied_on_a": []}
    assert ta.choose_variant({"v9": S(0.01), "cur": S(0.05)}, order)["chosen"] == "cur"  # a variant outside the listed order cannot be chosen


def court_world(n=320, seed=0, grey_refs=True, cut=2):
    """A clip in which the answer is known: per frame 5 light and 5 dark players and 3 referees with their feet in the picture,
    and `cut` people in the dark kit behind a graphic bar whose upper edge is at 620 (box bottoms at 618). The referees are grey
    with a colour of their own (grey_refs); or the dark kit has no colour, two referees look exactly like it and the thirteenth
    person wears green (the second clip of the study in small). Returns (cache as load_dets gives it, by_f)."""
    rng = np.random.default_rng(seed); dark = DARK if grey_refs else (60.0, 128.0, 128.0, 6.0); green = (120.0, 80.0, 160.0, 5.0)
    kit = [LIGHT] * 5 + [dark] * 5 + ([GREY] * 3 if grey_refs else [dark] * 2 + [green]) + [dark] * cut; frame, box, lab, by_f = [], [], [], {}
    for f in range(n):
        by_f[f] = []
        for t, c in enumerate(kit):
            y2 = 618.0 if t >= 13 else 380.0 + 16.0 * t + rng.uniform(0, 4); b = [60.0 * t, y2 - 120.0, 60.0 * t + 40.0, y2]
            frame.append(f); box.append(b); lab.append(np.array(c) + rng.normal(0, 1.0, 4)); by_f[f].append((t + 1, b))
        frame.append(f); box.append([1000.0, 10.0, 1030.0, 80.0]); lab.append(np.array(GREY))  # a fan off the floor, in no track
    m = len(frame); fan = np.arange(m) % (len(kit) + 1) == len(kit)
    return {"frame": np.array(frame), "box": np.array(box, np.float32), "score": np.full(m, 0.9, np.float32), "label": np.array(["person"] * m), "floor": ~fan,
            "lab": np.array(lab, np.float32), "cam_frame": np.arange(n), "cam": np.zeros((n, 6), np.float32)}, by_f


def test_score_variants_knows_what_the_feet_filter_does_and_does_not_fix():
    pytest.importorskip("scipy")
    cache, by_f = court_world(); V = [ta.CURRENT_VARIANT, ("L_a_b_spread", 3, "track", "feet_in_picture"), ("L_a_b_spread", 3, "detection", "feet_in_picture")]
    S = ta.score_variants(cache, by_f, seeds=[0, 1], which=V)
    cur, feet, det = (S[ta.variant_name(v)] for v in V)
    # all boxes: the two people behind the bar are dark, so seven confident tracks of the dark kit in every frame
    assert cur["a_share_of_frames_over_5"]["median"] == 1.0 and cur["most_confident_of_one_team_in_a_frame"] == 7 and not cur["passes_in_every_seed"] and cur["seeds"] == 2
    # colour only from boxes with feet in the picture: those two tracks get no colour and no team; 5 + 5 + 3 are left
    for s in (feet, det):
        assert s["a_share_of_frames_over_5"]["median"] == 0.0 and s["most_confident_of_one_team_in_a_frame"] == 5 and s["seeds_meeting"] == {"a": 2, "b": 2, "c": 0, "passes": 0}
        assert s["b_share_of_boxes_on_a_confident_team"]["median"] == round(10 / 15, 4) and s["c_mean_per_full_frame_median_over_seeds"] is None  # 15 tracked: no frame with 8 to 13
    # referees that look exactly like the dark kit: no variant of the colour clustering can take them out of that team
    cache, by_f = court_world(grey_refs=False, cut=0)
    S = ta.score_variants(cache, by_f, seeds=[0], which=[ta.CURRENT_VARIANT, ("L", 3, "track", "all"), ("L_a_b", 4, "detection", "all")])
    for v in (ta.CURRENT_VARIANT, ("L", 3, "track", "all")):
        s = S[ta.variant_name(v)]
        assert s["a_share_of_frames_over_5"]["median"] == 1.0 and s["most_confident_of_one_team_in_a_frame"] == 7 and s["c_mean_per_full_frame_median_over_seeds"] == {"team_a": 7.0, "team_b": 5.0, "rest": 1.0}
    assert not any(s["passes_in_every_seed"] for s in S.values())


def test_diagnose_clip_counts_kinds_of_detection_and_where_the_extra_members_stand():
    pytest.importorskip("scipy")
    cache, by_f = court_world(n=60); d = ta.diagnose_clip(cache, by_f)
    assert d["picture_lower_limit_px"] == 620.0 and d["share_of_track_boxes_cut_by_it"] == round(2 / 15, 4) and d["frames"] == 60 and d["track_boxes_per_frame"] == 15.0
    K = d["person_detections_by_kind_and_the_group_their_own_colour_is_nearest_to"]
    assert [K[k]["per_frame"] for k in ("not_floor_flagged", "floor_flagged_in_no_track", "in_a_track_cut_by_the_picture_bottom", "in_a_track_feet_in_the_picture")] == [1.0, 0.0, 2.0, 13.0]
    assert K["not_floor_flagged"]["share_by_nearest_group"] == {"team_a": 0.0, "team_b": 0.0, "other": 1.0}  # the grey fan looks like the referees
    assert K["in_a_track_cut_by_the_picture_bottom"]["share_confident_by_group"] == {"team_a": 1.0, "team_b": 0.0, "other": 0.0}  # the people behind the bar look like the dark kit, here the larger team
    assert K["floor_flagged_in_no_track"]["share_by_nearest_group"] is None
    g = d["current_method_groups"]; assert {k: v["tracks"] for k, v in g.items()} == {"team_a": 7, "team_b": 5, "other": 3} and g["team_a"]["boxes"] == 7 * 60  # the dark kit has more boxes here
    assert abs(d["distance_between_the_two_team_centres"]["L"] - 140) < 2 and abs(d["distance_between_the_two_team_centres"]["a"] - 37) < 2
    e = d["frames_and_teams_with_more_than_5_confident"]
    assert e == {"cases_frame_and_team": 60, "mean_members_cut_by_the_picture_bottom": 2.0, "mean_members_with_feet_in_the_picture": 5.0, "share_still_more_than_5_counting_only_feet_in_the_picture": 0.0}
    assert d["share_of_frames_with_more_than_13_tracked"] == 1.0 and d["most_tracked_in_a_frame"] == 15 and d["share_of_track_boxes_overlapping_another_track_box_by_half"] == 0.0
    assert d["lower_edge_of_the_boxes_of_each_group_px_percentiles_5_50_95"]["team_a"][2] == 618 and abs(sum(d["lightness_of_track_boxes_by_track_median"]["share_of_boxes"]) - 1) < 1e-3
    assert "/" not in json.dumps(d) and len(json.dumps(d)) < 4000  # aggregates only


def test_study_chooses_on_the_first_clip_alone_and_the_second_confirms_or_not(monkeypatch):
    pytest.importorskip("scipy")
    few = [ta.CURRENT_VARIANT, ("L_a_b", 3, "track", "all"), ("L_a_b_spread", 3, "track", "feet_in_picture")]
    monkeypatch.setattr(ta, "variant_list", lambda: few); monkeypatch.setitem(ta.RULE, "seeds", [0, 1])

    def clip(name, **kw):  # 13 tracked per frame, so that the group sizes can be read: 5 + 5 + 3
        cache, by_f = court_world(n=320, **kw); return name, cache, {"pass_1_tracklets": by_f, "tracker_v2_tracks": by_f}
    a = clip("first", cut=0); b_ok = clip("second", cut=0, seed=5); b_bad = clip("second", cut=0, grey_refs=False, seed=5)
    out = ta.study([a, b_ok])
    assert out["fitting_clip"] == "first" and out["tracks_file_of_the_rule"] == "pass_1_tracklets" and out["current_method"] == "L_a_b_spread|k3|track|all"
    c = out["choice_on_the_fitting_clip_alone"]
    assert c["variants_passing"] == 3 and c["chosen"] == "L_a_b_spread|k3|track|all"  # all three are perfect on the first clip: the tie goes to the current method
    assert out["confirmation"]["second"]["confirms"] and out["confirmation"]["second"]["variants_passing_on_both"] == c["passing"]
    assert sorted(out["scores"]) == ["first", "second"] and sorted(out["diagnosis_of_the_current_method"]) == ["first", "second"]
    bad = ta.study([a, b_bad])  # the second clip's referees cannot be told from its dark team
    assert bad["choice_on_the_fitting_clip_alone"] == c  # the choice does not depend on the second clip
    k = bad["confirmation"]["second"]
    assert not k["confirms"] and k["chosen"] == c["chosen"] and k["variants_passing_on_this_clip"] == [] and k["variants_passing_on_both"] == []
    assert k["chosen_on_this_clip"]["a_share_of_frames_over_5"]["median"] == 1.0 and k["chosen_on_this_clip"]["most_confident_of_one_team_in_a_frame"] == 7


def _study_files(tmp_path, names=("G30", "G31")):
    from msu_alpha.vision.track import save_dets
    args = []
    for i, name in enumerate(names):
        cache, by_f = court_world(n=200, seed=i, cut=0)
        rows = [(int(f), tuple(map(float, b)), 0.9, "person", bool(fl), l) for f, b, fl, l in zip(cache["frame"], cache["box"], cache["floor"], cache["lab"])]
        save_dets(tmp_path / f"dets_{name}.npz", rows, [(f, None) for f in range(200)])
        (tmp_path / f"tracks_{name}.json").write_text(json.dumps({"tracks": [[f, t, list(map(float, b)), 0.9] for f, L in by_f.items() for t, b in L]}))
        args += ["--study-clip", name, str(tmp_path / f"dets_{name}.npz"), str(tmp_path / f"tracks_{name}.json"), str(tmp_path / f"tracks_{name}.json")]
    return args


def test_main_writes_the_study_and_refuses_a_game_outside_training(tmp_path, monkeypatch, capsys):
    pytest.importorskip("scipy")
    monkeypatch.setattr(ta, "variant_list", lambda: [ta.CURRENT_VARIANT, ("L", 3, "detection", "feet_in_picture")]); monkeypatch.setitem(ta.RULE, "seeds", [0])
    monkeypatch.setattr(sys, "argv", ["team_assign.py", "--study", str(tmp_path / "study.json"), *_study_files(tmp_path)]); ta.main()
    text = (tmp_path / "study.json").read_text(); s = json.loads(text)
    assert str(tmp_path) not in text and s["clips"] == ["G30", "G31"] and s["rule"] == ta.RULE_TEXT and "nothing here is validated" in s["note"] and s["not_done"]
    assert s["verdict"] == {"chosen_on_the_fitting_clip": "L_a_b_spread|k3|track|all", "confirmed_on": ["G31"], "not_confirmed_on": [], "variants_passing_on_every_clip": s["choice_on_the_fitting_clip_alone"]["passing"]}
    assert s["chosen_against_the_current_method_on_the_fitting_clip"]["intervals_overlap"] is True  # the chosen one is the current method
    with pytest.raises(SystemExit):  # one clip cannot both choose and confirm
        monkeypatch.setattr(sys, "argv", ["team_assign.py", "--study", str(tmp_path / "x.json"), *_study_files(tmp_path)[:5]]); ta.main()
    with pytest.raises(PermissionError):
        monkeypatch.setattr(sys, "argv", ["team_assign.py", "--study", str(tmp_path / "x.json"), *_study_files(tmp_path, ("G30", "G27"))]); ta.main()
    assert not (tmp_path / "x.json").exists()


def test_main_keeps_the_old_behaviour_by_default_and_runs_a_variant_on_request(tmp_path, monkeypatch, capsys):
    pytest.importorskip("scipy")
    from msu_alpha.vision.track import save_dets
    cache, by_f = court_world(n=200)
    save_dets(tmp_path / "dets_G30.npz", [(int(f), tuple(map(float, b)), 0.9, "person", bool(fl), l) for f, b, fl, l in zip(cache["frame"], cache["box"], cache["floor"], cache["lab"])], [(f, None) for f in range(200)])
    (tmp_path / "tracks.json").write_text(json.dumps({"tracks": [[f, t, list(map(float, b)), 0.9] for f, L in by_f.items() for t, b in L]}))
    run = lambda out, *extra: (monkeypatch.setattr(sys, "argv", ["team_assign.py", "--dets", str(tmp_path / "dets_G30.npz"), str(tmp_path / "tracks.json"), "--out", str(tmp_path / out),
                                                                 "--agg", str(tmp_path / "agg.json"), "--agg-key", out, *extra]), ta.main())
    run("old"); run("feet", "--boxes", "feet_in_picture"); run("vote", "--unit", "detection", "--feature-set", "L_a_b", "--k", "4", "--boxes", "feet_in_picture")
    agg = json.load(open(tmp_path / "agg.json")); teams = lambda d: json.load(open(tmp_path / d / "teams_v2.json"))
    assert "variant" not in agg["old"] and "truth_free_checks" not in agg["old"] and agg["old"]["tracks_assigned"] == 15 and agg["old"]["tracks_too_short"] == 0
    assert [teams("old")[str(t)]["team"] for t in (14, 15)] == ["team_a", "team_a"]  # the two behind the bar count for the dark kit, here the larger team
    assert agg["old"]["confident_teams_by_box_and_frame"]["share_of_frames_with_more_than_5_confident_of_one_team"]["all_frames_with_a_box"]["either_team"] == 1.0
    for key, name in (("feet", "L_a_b_spread|k3|track|feet_in_picture"), ("vote", "L_a_b|k4|detection|feet_in_picture")):
        a = agg[key]; assert a["variant"] == name and a["picture_lower_limit_px"] == 620.0 and a["share_of_track_boxes_that_gave_no_colour_because_cut_by_it"] == round(2 / 15, 4)
        assert a["tracks_assigned"] == 13 and a["tracks_too_short"] == 2 and sorted(teams(key)) == sorted(str(t) for t in range(1, 14))  # the two cut tracks have no team
        assert a["truth_free_checks"]["share_of_frames_with_more_than_5_confident_of_one_team"] == 0.0 and a["truth_free_checks"]["track_boxes"] == 200 * 15  # counted over all boxes
        assert set(agg["old"]) | {"variant", "picture_lower_limit_px", "share_of_track_boxes_that_gave_no_colour_because_cut_by_it", "truth_free_checks"} == set(a)
    # the feature cache remembers which boxes it was made from; per-detection clustering cannot run from per-track medians
    again = lambda *extra: (monkeypatch.setattr(sys, "argv", ["team_assign.py", "--features", str(tmp_path / "feet" / "team_features.json"), str(tmp_path / "tracks.json"), "--out", str(tmp_path / "again"), *extra]), ta.main())
    again("--boxes", "feet_in_picture"); assert teams("again") == teams("feet")
    for extra in ((), ("--boxes", "feet_in_picture", "--unit", "detection"), ("--boxes", "feet_in_picture", "--k", "1")):
        with pytest.raises(SystemExit):
            again(*extra)


def test_committed_study_follows_its_own_rule_and_the_per_clip_files_agree_with_it():
    R = TOOLS.parents[1] / "results" / "vision"; p = R / "team_assign_study.json"
    if not p.exists():
        pytest.skip("study not written yet")
    text = p.read_text(); s = json.loads(text)
    assert "/Users" not in text and "MSU-Alpha-3-private" not in text and "@" not in text and s["clips"] == ["G30", "G31"] and s["fitting_clip"] == "G30"
    assert s["rule"] == ta.RULE_TEXT and s["rule_numbers"] == ta.RULE and s["variants_in_listed_order"] == [ta.variant_name(v) for v in ta.variant_list()]
    for clip in s["clips"]:
        for key in ("pass_1_tracklets", "tracker_v2_tracks"):
            assert sorted(s["scores"][clip][key]) == sorted(s["variants_in_listed_order"]) and all(v["seeds"] == 5 for v in s["scores"][clip][key].values())
    S30, S31 = (s["scores"][c]["pass_1_tracklets"] for c in ("G30", "G31")); c = s["choice_on_the_fitting_clip_alone"]
    assert {k: c[k] for k in ("passing", "chosen", "tied_on_a")} == ta.choose_variant(S30, s["variants_in_listed_order"])  # the choice needs G30's numbers only
    k = s["confirmation"]["G31"]
    assert k["chosen"] == c["chosen"] and k["confirms"] == S31[c["chosen"]]["passes_in_every_seed"] and k["chosen_on_this_clip"] == S31[c["chosen"]]
    assert k["variants_passing_on_this_clip"] == [v for v in s["variants_in_listed_order"] if S31[v]["passes_in_every_seed"]]
    assert k["variants_passing_on_both"] == [v for v in c["passing"] if S31[v]["passes_in_every_seed"]] == s["verdict"]["variants_passing_on_every_clip"]
    assert s["verdict"]["not_confirmed_on"] == ([] if k["confirms"] else ["G31"])
    # the per-clip files carry the old method and the variant chosen on G30, and their numbers are the study's seed-0 numbers
    for clip, S in (("G30", S30), ("G31", S31)):
        f = json.loads((R / f"team_assign_{clip}.json").read_text())
        old, new = f["pass_1_tracklets"], f["pass_1_tracklets__feet_in_picture"]
        assert "variant" not in old and new["variant"] == c["chosen"] and s["diagnosis_of_the_current_method"][clip]["picture_lower_limit_px"] == new["picture_lower_limit_px"]
        a_old = old["confident_teams_by_box_and_frame"]["share_of_frames_with_more_than_5_confident_of_one_team"]["all_frames_with_a_box"]["either_team"]
        for a, sc in ((a_old, S[s["current_method"]]), (new["truth_free_checks"]["share_of_frames_with_more_than_5_confident_of_one_team"], S[c["chosen"]])):
            assert sc["a_share_of_frames_over_5"]["least"] <= a <= sc["a_share_of_frames_over_5"]["most"]


# ---- added in review: tries to break the variants and the study ------------------------------------------------------
def test_picture_bottom_refuses_boxes_that_end_below_the_frame_height_it_was_given(tmp_path, monkeypatch, capsys):
    pytest.importorskip("scipy")
    rng = np.random.default_rng(0); feet = rng.uniform(560, 1060, 3000)  # a 1080-line clip without a bar
    with pytest.raises(ValueError, match="frame height"):  # read as 720 lines it would answer 720 and cut every person below y = 708
        ta.picture_bottom(feet)
    assert ta.picture_bottom(feet, height=1080.0) == 1080.0 and ta.picture_bottom(np.r_[feet[feet < 925], np.full(600, 928.0)], height=1080.0) == 932.0
    assert ta.picture_bottom(np.r_[rng.uniform(380, 600, 2000), [720.9, np.nan, np.inf]]) == 720.0  # a rounding pixel, a NaN and an infinity are no proof of another frame size
    # the same through the command line: the variant is refused on such a clip until the frame height is given
    from msu_alpha.vision.track import save_dets
    cache, by_f = court_world(n=60, cut=0); scale = lambda b: [float(v) * 1.5 for v in b]
    save_dets(tmp_path / "dets_G30.npz", [(int(f), tuple(scale(b)), 0.9, "person", bool(fl), l) for f, b, fl, l in zip(cache["frame"], cache["box"], cache["floor"], cache["lab"])], [(f, None) for f in range(60)])
    (tmp_path / "tracks.json").write_text(json.dumps({"tracks": [[f, t, scale(b), 0.9] for f, L in by_f.items() for t, b in L]}))
    run = lambda *extra: (monkeypatch.setattr(sys, "argv", ["team_assign.py", "--dets", str(tmp_path / "dets_G30.npz"), str(tmp_path / "tracks.json"), "--out", str(tmp_path / "o"),
                                                           "--agg", str(tmp_path / "agg.json"), "--boxes", "feet_in_picture", *extra]), ta.main())
    with pytest.raises(ValueError, match="frame height"):
        run()
    assert not (tmp_path / "agg.json").exists()
    run("--frame-height", "1080"); a = json.load(open(tmp_path / "agg.json"))
    assert a["picture_lower_limit_px"] == 1080.0 and a["tracks_assigned"] == 13 and a["share_of_track_boxes_that_gave_no_colour_because_cut_by_it"] == 0.0
    with pytest.raises(ValueError, match="frame height"):
        ta.score_variants(cache, {f: [(t, scale(b)) for t, b in L] for f, L in by_f.items()}, seeds=[0], which=[ta.CURRENT_VARIANT])


def test_a_tracks_file_without_boxes_passes_nothing_and_does_not_crash():
    pytest.importorskip("scipy")
    cache, _ = court_world(n=20); none = {"frames": 0, "track_boxes": 0}
    for runs in ([], [none], [_checks(), none]):  # one seed without boxes is enough: nothing can be read
        s = ta.summarise_seeds(runs)
        assert not s["passes_in_every_seed"] and s["seeds"] == len(runs) and s["seeds_meeting"] == {"a": 0, "b": 0, "c": 0, "passes": 0} and s["a_share_of_frames_over_5"] is None
    S = ta.score_variants(cache, {}, seeds=[0, 1], which=[ta.CURRENT_VARIANT, ("L", 4, "detection", "feet_in_picture")])
    assert len(S) == 2 and not any(s["passes_in_every_seed"] for s in S.values()) and all(s["seeds"] == 2 for s in S.values())
    assert ta.choose_variant(S, list(S)) == {"passing": [], "chosen": None, "tied_on_a": []}
    d = ta.diagnose_clip(cache, {})  # the detections are there, the tracks are not: every floor-flagged person is in no track
    K = d["person_detections_by_kind_and_the_group_their_own_colour_is_nearest_to"]
    assert d["track_boxes_per_frame"] == 0.0 and d["current_method_groups"] == {} and d["distance_between_the_two_team_centres"] is None
    assert K["floor_flagged_in_no_track"]["per_frame"] == 15.0 and K["in_a_track_feet_in_the_picture"]["detections"] == 0 and K["floor_flagged_in_no_track"]["share_by_nearest_group"] is None
    empty = {k: v[:0] for k, v in cache.items()}; d = ta.diagnose_clip(empty, {})  # nothing at all
    assert d["frames"] == 1 and d["frames_and_teams_with_more_than_5_confident"]["cases_frame_and_team"] == 0


def test_a_variant_block_of_the_confirmation_says_that_it_is_not_blind():
    ref = {"p1": _block(), "p1__feet": {**_block(), "variant": "L_a_b_spread|k3|track|feet_in_picture"}}
    new = {"p1": _block(box=0.88), "p1__feet": {**_block(box=0.88), "variant": "L_a_b_spread|k3|track|feet_in_picture"}}
    c = ta.team_confirmation(ref, new, "G30", "G31"); plain = ta.team_confirmation({"p1": ref["p1"]}, {"p1": new["p1"]}, "G30", "G31")
    assert "variant" not in c["headlines"]["p1"] and c["headlines"]["p1"] == plain["headlines"]["p1"]  # the old method's block reads as it always did
    v = c["headlines"]["p1__feet"]["variant"]
    assert v == {"G30": "L_a_b_spread|k3|track|feet_in_picture", "G31": "L_a_b_spread|k3|track|feet_in_picture", "not_blind": ta.VARIANT_NOT_BLIND} and "not a blind confirmation" in v["not_blind"]
    assert "not blind" in c["note"] and "not blind" not in plain["note"]
    assert {k: w for k, w in c["headlines"]["p1__feet"].items() if k != "variant"} == plain["headlines"]["p1"]  # the reading itself is the same code


def test_the_choice_cannot_see_the_second_clip_even_when_the_second_clip_would_prefer_another_variant(monkeypatch):
    pytest.importorskip("scipy")
    few = [ta.CURRENT_VARIANT, ("L_a_b_spread", 3, "track", "feet_in_picture")]
    monkeypatch.setattr(ta, "variant_list", lambda: few); monkeypatch.setitem(ta.RULE, "seeds", [0]); monkeypatch.setitem(ta.RULE, "rest_mean_per_full_frame", [0.5, 4.5])
    seen = []; real = ta.score_variants; real_choose = ta.choose_variant
    monkeypatch.setattr(ta, "score_variants", lambda cache, by_f, *a, **kw: (seen.append(("score", len(by_f))), real(cache, by_f, *a, **kw))[1])
    monkeypatch.setattr(ta, "choose_variant", lambda *a, **kw: (seen.append(("choose", 0)), real_choose(*a, **kw))[1])
    # first clip: 13 tracked, nobody behind the bar, both variants are perfect and the tie goes to the current method;
    # second clip: two dark people behind the bar, so only the feet variant keeps the dark team at five there
    c1, f1 = court_world(n=300, cut=0); c2, f2 = court_world(n=310, cut=2, seed=3)
    f2 = {f: [x for x in L if x[0] not in (12, 13)] for f, L in f2.items()}  # two referees untracked: 13 tracked again, 5 light + 7 dark + 1 referee
    out = ta.study([("first", c1, {"pass_1_tracklets": f1, "v2": f1}), ("second", c2, {"pass_1_tracklets": f2, "v2": f2})])
    assert [s[0] for s in seen] == ["score", "score", "choose", "score", "score"] and [s[1] for s in seen if s[0] == "score"] == [300, 300, 310, 310]  # the choice comes before the second clip is scored
    k = out["confirmation"]["second"]
    assert out["choice_on_the_fitting_clip_alone"]["chosen"] == "L_a_b_spread|k3|track|all" and not k["confirms"]
    assert k["variants_passing_on_this_clip"] == ["L_a_b_spread|k3|track|feet_in_picture"] and k["variants_passing_on_both"] == ["L_a_b_spread|k3|track|feet_in_picture"]
    assert "chosen" in k["note"] and k["chosen"] == "L_a_b_spread|k3|track|all"  # the variant that passes on both is reported, never promoted to the choice


def test_committed_study_says_how_close_to_the_limit_the_fitting_clip_passes_and_how_the_limits_were_set():
    R = TOOLS.parents[1] / "results" / "vision"; p = R / "team_assign_study.json"
    if not p.exists():
        pytest.skip("study not written yet")
    s = json.loads(p.read_text()); x = s["chosen_against_the_current_method_on_the_fitting_clip"]; r = x["interval_reaches_the_limit_of_a"]
    assert s["note"] == ta.STUDY_NOTE and "how the limits were set, not a finding" in s["note"] and r["limit"] == 0.10
    for who in ("chosen", "current_method"):
        assert r[who] == (x[who]["interval_95_of_the_median_seed"][1] > r["limit"])
    assert s["verdict"]["variants_passing_on_every_clip"] == [] and s["verdict"]["confirmed_on"] == []  # the outcome the documents quote: nothing passes on both
    f = json.loads((R / "team_assign_G31.json").read_text())["confirmation"]
    assert sorted(k for k, h in f["headlines"].items() if "variant" in h) == sorted(k for k in f["headlines"] if k.endswith("__feet_in_picture")) and len(f["headlines"]) == 4
