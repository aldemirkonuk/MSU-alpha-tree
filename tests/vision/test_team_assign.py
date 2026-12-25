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
