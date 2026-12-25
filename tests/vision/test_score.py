"""Scorer acceptance lines of decision record 06 that need no video, on synthetic clicks with a known answer."""
import json

import numpy as np
import pytest

from msu_alpha.vision import court, params, ptz, score

COURT = court.court_block()
DIV = COURT["division_line_centre_y_m"]
C_TRUE = np.array([28.0, 12.7, -9.0])  # a sideline main camera, 9 m above the floor (z points down, as in ptz.py)


def _view(end="near", dx=0.0, f=2500.0, C=C_TRUE) -> tuple[float, float, float]:
    """(pan, tilt, f) of a camera at C that puts a point of one key, dx metres along the floor, on the centre pixel."""
    d = np.array([dx, 4.0 if end == "near" else 2 * DIV - 4.0, 0.0]) - C
    return float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d))), f


H_TRUE = ptz.homography(C_TRUE, *_view())  # court metres -> pixels of a 1280 x 720 picture of the near lane


def _clicks(ft_sign=1, base_sign=1, noise_px=0.0, seed=0, drop=(), H=H_TRUE, end="near"):
    """Clicks of the six names seen through H, with the clicker's A/B sides as given."""
    table = ptz.landmarks(COURT, end, ft_sign, base_sign)
    names = [k for k in table if k not in drop]
    img = court.apply_h(H, np.array([table[k] for k in names])) + np.random.default_rng(seed).normal(0, noise_px, (len(names), 2))
    return {k: tuple(p) for k, p in zip(names, img)}


# ------------------------------------------------------------------------------------------------------------- tiers
def test_tier_names_order_and_analytics_border():
    assert score.TIERS == ("computable", "checked", "measured-dev", "validated", "gold-confirmed")
    assert [score.tier_rank(t) for t in score.TIERS] == [0, 1, 2, 3, 4]
    assert [score.feeds_analytics(t) for t in score.TIERS] == [False, False, False, True, True]
    with pytest.raises(ValueError):
        score.tier_rank("validated on training games")
    with pytest.raises(ValueError):
        score.feeds_analytics("validated on training games")


def test_tiers_and_point_names_have_one_source_each():
    """The scorer defines neither the tiers nor the reading of the clicked names: it hands on params.py and ptz.py."""
    assert score.TIERS is params.TIERS and score.feeds_analytics is params.feeds_analytics
    assert score.DEFAULT_TIER == params.TIER and score.ANALYTICS_FROM == "validated"
    assert not hasattr(score, "resolve_names") and not hasattr(score, "reprojection_rms_px")
    for sides in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        assert score.court_points(*sides) == ptz.landmarks(COURT, "near", *sides)


def test_every_catalogue_parameter_carries_a_tier_and_none_is_above_computable():
    cat = params.catalogue()
    got = score.catalogue_tiers(cat)
    assert got["n"] == len(cat) > 0 and sum(got["per_tier"].values()) == len(cat)  # every entry counted, whatever the catalogue's size
    assert all(score.tier_rank(c.get("tier", score.DEFAULT_TIER)) == 0 for c in cat)
    assert got["highest"] == "computable" and got["feeding_analytics"] == 0
    assert sum("tier" in c for c in cat) in (0, len(cat))  # the field is on every entry or (before it is added) on none


def test_catalogue_tiers_counts_and_rejects_an_unknown_tier():
    got = score.catalogue_tiers([{"name": "a"}, {"name": "b", "tier": "checked"}, {"name": "c", "tier": "validated"}])
    assert got["per_tier"] == {"computable": 1, "checked": 1, "measured-dev": 0, "validated": 1, "gold-confirmed": 0}
    assert got["highest"] == "validated" and got["feeding_analytics"] == 1
    with pytest.raises(ValueError):
        score.catalogue_tiers([{"name": "a", "tier": "proven"}])


# -------------------------------------------------------------------------------------------- game guard and read log
def test_game_sets_come_from_the_gold_pack():
    sets = score.game_sets()
    assert sets["training"] == {"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"}
    assert sets["holdout"] == {"G25", "G26", "G27", "G28", "G29"}
    assert {"G01", "G04", "G05", "G17", "G24", "G37"} <= sets["gold"] and len(sets["gold"]) == 25
    assert [score.game_set(g, sets) for g in ("G30", "G27", "G37", "G99")] == ["training", "holdout", "gold", "unknown"]


def test_guard_passes_training_games_and_counts_reads(tmp_path):
    log = tmp_path / "private" / "read_log.jsonl"
    assert score.guard(["G32", "G35"], "court check", log=log) == {"G32": 1, "G35": 1}
    assert score.guard(["G32"], "second read", log=log) == {"G32": 2}
    rows = [json.loads(ln) for ln in log.read_text().splitlines()]
    assert [(r["game"], r["set"], r["holdout_flag"]) for r in rows] == [("G32", "training", None), ("G35", "training", None), ("G32", "training", None)]
    assert score.read_counts(log) == {**score.PRIOR_READS, "G32": 2, "G35": 1} and score.read_counts(tmp_path / "none.jsonl") == score.PRIOR_READS


def test_guard_refuses_holdout_without_a_logged_flag_and_always_refuses_gold(tmp_path):
    log = tmp_path / "read_log.jsonl"
    for g in ("G25", "G26", "G27", "G28", "G29"):
        with pytest.raises(score.GameRefused):
            score.guard([g], "bake-off", log=log)
        with pytest.raises(score.GameRefused):
            score.guard([g], "bake-off", holdout_flag="yes", log=log)  # a switch is not a reason
    for g in sorted(score.game_sets()["gold"]) + ["G99", "g32", "Minnesota"]:
        with pytest.raises(score.GameRefused):
            score.guard([g], "anything", holdout_flag="the owner asked for this read in writing", log=log)
    with pytest.raises(score.GameRefused):
        score.guard(["G32", "G25"], "a mixed list", log=log)
    assert not log.exists()  # a refused call leaves no read behind, not even of the training game in the list
    assert score.guard(["G27"], "the one holdout read of release 1", holdout_flag="holdout read of record 06, release 1", log=log) == {"G27": 1}
    row = json.loads(log.read_text())
    assert row["set"] == "holdout" and row["holdout_flag"] == "holdout read of record 06, release 1" and row["what"].startswith("the one holdout")


def test_report_line_carries_every_field_and_refuses_a_tier_above_its_games():
    ln = score.report_line("court_error_median", 0.20412, "m", "measured-dev", 24, ["G35", "G32"], "wide", 0.25, 1, [0.1, 0.3], "note")
    assert ln == {"name": "court_error_median", "value": 0.2041, "unit": "m", "tier": "measured-dev", "interval": [0.1, 0.3], "n": 24, "games": ["G32", "G35"],
                  "view_class": "wide", "coverage": 0.25, "read_count": 1, "note": "note"}
    assert score.tier_ceiling(["G32"]) == "measured-dev" and score.tier_ceiling(["G25", "G32"]) == "measured-dev" and score.tier_ceiling(["G25"]) == "validated"
    assert score.report_line("x", 1.0, "m", "validated", 3, ["G25"], "wide", 1.0, 1)["tier"] == "validated"
    for bad in (dict(tier="validated"), dict(tier="gold-confirmed"), dict(coverage=1.2), dict(read_count=0), dict(unit="")):
        kw = {"tier": "checked", "coverage": 0.5, "read_count": 1, "unit": "m", **bad}
        with pytest.raises(ValueError):
            score.report_line("x", 1.0, kw["unit"], kw["tier"], 3, ["G32"], "wide", kw["coverage"], kw["read_count"])
    with pytest.raises(score.GameRefused):
        score.tier_ceiling(["G01"])


# -------------------------------------------------------------------------------------------- court error in metres
def test_court_points_are_the_lane_marks_and_the_two_pairs_swap_independently():
    c = court.court_block(); lw = c["lane_half_width_m"]
    p = score.court_points()
    assert p["FT_end_A"] == (-lw, c["free_throw_line_far_edge_y_m"]) and p["Base_corner_B"] == (lw, c["end_line_y_m"])
    assert p["FT_circle_top"] == (0.0, c["free_throw_line_far_edge_y_m"] + lw) and p["Arc_axis"] == (0.0, c["three_point_arc_m"])
    q = score.court_points(1, -1)
    assert q["FT_end_A"] == p["FT_end_A"] and q["Base_corner_A"] == p["Base_corner_B"] and q["Base_corner_B"] == p["Base_corner_A"]


@pytest.mark.parametrize("ft_sign,base_sign", [(1, 1), (-1, -1), (1, -1), (-1, 1)])
def test_naming_read_by_ptz_is_decided_whichever_sides_the_clicker_meant(ft_sign, base_sign):
    r = ptz.resolve_names(_clicks(ft_sign, base_sign, noise_px=1.0), COURT)
    assert (r["end"], r["s_ft"], r["s_base"]) == ("near", ft_sign, base_sign) and score.naming_decided(r)
    assert r["rms_px"] < 3.0 < 10.0 < r["runner_up_px"]
    H = court.fit_h(r["court"], r["img"])
    assert np.median(score.court_error_m(H, r["img"], r["court"])) < 0.1


def test_naming_decided_needs_a_fit_and_a_clear_margin():
    assert not score.naming_decided(None)
    assert not score.naming_decided(ptz.resolve_names(_clicks(drop=("Base_corner_A", "Base_corner_B", "Arc_axis")), COURT))  # 3 points, no centre: no reading
    assert score.naming_decided({"rms_px": 2.0, "runner_up_px": 6.0}) and not score.naming_decided({"rms_px": 2.0, "runner_up_px": 5.9})
    assert score.naming_decided({"rms_px": 2.0, "runner_up_px": 5.0}, ratio=2.5)
    assert score.naming_decided({"rms_px": 2.0, "runner_up_px": float("nan")}) and score.naming_decided({"rms_px": 0.0, "runner_up_px": 1e-6})  # one reading only; an exact fit
    assert not score.naming_decided({"rms_px": float("nan"), "runner_up_px": 50.0})


def test_court_error_is_zero_for_the_true_registration_and_reads_a_known_offset_in_metres():
    C = np.array(list(score.court_points().values())); img = court.apply_h(H_TRUE, C)
    assert np.allclose(score.court_error_m(H_TRUE, img, C), 0.0, atol=1e-9)
    moved = court.apply_h(H_TRUE, C + np.array([0.3, 0.4]))  # clicks that sit 0.5 m off on the floor
    assert np.allclose(score.court_error_m(H_TRUE, moved, C), 0.5, atol=1e-9)


def test_an_injected_half_metre_shift_raises_the_median_court_error_by_half_a_metre():
    """The acceptance line of record 06. The shift adds to each error as a vector, so the median rises by the shift minus at
    most twice the median error before it: exactly 0.5 m on clean clicks, within 0.05 m while that error is under 0.025 m."""
    med = lambda e: float(np.median(e))
    for noise_px, exact in ((0.0, True), (0.3, False), (1.0, False)):
        r = ptz.resolve_names(_clicks(noise_px=noise_px, seed=3), COURT)
        H = court.fit_h(r["court"], r["img"])
        base, loo_base = med(score.court_error_m(H, r["img"], r["court"])), med(score.loo_error_m(r["court"], r["img"]))
        for dx, dy in ((0.5, 0.0), (0.0, 0.5), (0.3, -0.4)):
            rise = med(score.court_error_m(score.shift_h(H, dx, dy), r["img"], r["court"])) - base
            loo_rise = med(score.loo_error_m(r["court"], r["img"], (dx, dy))) - loo_base
            assert 0.5 - 2 * base - 1e-9 <= rise <= 0.5 + 1e-9 and 0.5 - 2 * loo_base - 1e-9 <= loo_rise <= 0.5 + 1e-9
            if exact:
                assert abs(rise - 0.5) < 1e-4 and abs(loo_rise - 0.5) < 1e-4
            if noise_px <= 0.3:
                assert base < 0.025 and abs(rise - 0.5) <= 0.05


def test_leave_one_out_needs_six_points_and_sees_one_bad_click():
    r = ptz.resolve_names(_clicks(), COURT)
    assert np.allclose(score.loo_error_m(r["court"], r["img"]), 0.0, atol=1e-4)
    with pytest.raises(ValueError):
        score.loo_error_m(r["court"][:5], r["img"][:5])
    i = r["names"].index("Arc_axis")
    img = r["img"].copy(); img[i] = court.apply_h(H_TRUE, r["court"][i:i + 1] + np.array([0.0, 0.5]))[0]  # one click 0.5 m off on the floor
    loo = score.loo_error_m(r["court"], img)
    assert abs(loo[i] - 0.5) < 1e-6 and np.linalg.norm(court.apply_h(court.fit_h(r["court"], img), r["court"][i:i + 1])[0] - img[i]) < np.linalg.norm(
        court.apply_h(H_TRUE, r["court"][i:i + 1])[0] - img[i])  # held out, the click shows its full error; fitted in, part of it is absorbed


def test_view_class_follows_the_court_width_in_the_picture():
    border = score.tight_below_m()
    assert abs(border - 14.3256) < 1e-3
    for px_per_m, want in ((1280 / (border - 1.0), "tight"), (1280 / (border + 1.0), "wide")):
        H = np.array([[px_per_m, 0.0, 640.0], [0.0, -px_per_m, 600.0], [0.0, 0.0, 1.0]])
        assert score.view_class(H, (720, 1280)) == want


def test_median_interval_resamples_frames_and_abstains_on_few():
    assert score.median_interval([np.array([0.2, 0.2])] * 5) is None
    assert score.median_interval([np.array([0.2, 0.2])] * 8) == [0.2, 0.2]
    lo, hi = score.median_interval([np.full(4, v) for v in np.linspace(0.1, 0.9, 9)])
    assert 0.1 <= lo < 0.5 < hi <= 0.9 and score.median_interval([np.full(4, v) for v in np.linspace(0.1, 0.9, 9)]) == [lo, hi]  # seeded


# ------------------------------------------------------------------------------------------- reviewer's breaking tests
def test_spent_holdout_games_count_their_earlier_reads_and_cannot_carry_a_validated_line(tmp_path):
    """Record 06: G25 and G26 were read twice before the log existed. A flagged read of them is the third, and a validated
    line (one logged holdout read) is refused on it; a first read of G27 can carry one."""
    log = tmp_path / "read_log.jsonl"
    flag = "holdout read of record 06, release 1"
    assert score.PRIOR_READS == {"G25": 2, "G26": 2} and set(score.PRIOR_READS) <= score.game_sets()["holdout"]
    reads = score.guard(["G25", "G27"], "the holdout read", holdout_flag=flag, log=log)
    assert reads == {"G25": 3, "G27": 1}
    with pytest.raises(ValueError):
        score.report_line("court_median", 0.2, "m", "validated", 150, ["G25"], "wide", 1.0, reads["G25"])
    assert score.report_line("court_median", 0.2, "m", "validated", 150, ["G27"], "wide", 1.0, reads["G27"])["tier"] == "validated"
    assert score.guard(["G27"], "a second look", holdout_flag=flag, log=log) == {"G27": 2}
    with pytest.raises(ValueError):
        score.report_line("court_median", 0.2, "m", "validated", 150, ["G27"], "wide", 1.0, 2)
    assert score.report_line("court_median", 0.2, "m", "measured-dev", 150, ["G27"], "wide", 1.0, 2)["read_count"] == 2  # still reportable, one tier lower


def test_guard_refuses_empty_and_malformed_input_without_logging(tmp_path):
    log = tmp_path / "read_log.jsonl"
    for games, what in (([], "nothing"), (["G32"], "   ")):
        with pytest.raises(ValueError):
            score.guard(games, what, log=log)
    for games in ("G32", [32], [None], ["G32", ""], ["G32 "], ["G032"], ["G25-G29"]):  # a bare string is read letter by letter
        with pytest.raises(score.GameRefused):
            score.guard(games, "malformed", holdout_flag="a reason that is long enough", log=log)
    for flag in ("", "   ", "short", True, 1):  # an empty, short or non-text flag never opens a holdout game
        with pytest.raises(score.GameRefused):
            score.guard(["G28"], "holdout try", holdout_flag=flag, log=log)
    assert not log.exists()
    assert score.guard(["G32", "G32"], "listed twice, read once", log=log) == {"G32": 1} and len(log.read_text().splitlines()) == 1


def test_game_sets_refuses_a_pack_whose_sets_overlap(tmp_path):
    def pack(dev_codes, holdout, gold):
        p = tmp_path / "core.yaml"
        p.write_text(json.dumps({"game_pool": {"roles": {"core": {"codes": gold}, "development": {"codes": dev_codes, "holdout_codes": holdout}}}}))
        return p
    assert score.game_sets(pack(["G02", "G03"], ["G02"], ["G01"])) == {"training": {"G03"}, "holdout": {"G02"}, "gold": {"G01"}}
    for bad in ((["G01", "G03"], [], ["G01"]),       # a development game that is also gold
                (["G03"], ["G02"], ["G01"]),          # a holdout code that is no development game
                (["G02"], ["G02"], ["G01"])):         # no training game left
        with pytest.raises(ValueError):
            score.game_sets(pack(*bad))


def test_report_line_refuses_a_value_that_is_not_a_number_and_takes_none():
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            score.report_line("x", bad, "m", "computable", 3, ["G32"], "wide", 0.5, 1)
    ln = score.report_line("x", None, "m", "computable", 0, ["G32"], "not classified", 0.0, 1)
    assert ln["value"] is None and ln["n"] == 0 and json.loads(json.dumps(ln)) == ln
    with pytest.raises(score.GameRefused):
        score.report_line("x", 1.0, "m", "computable", 3, [], "wide", 0.5, 1)  # a number of no game has no tier


def test_no_clicks_and_unknown_names_are_never_scored():
    for clicks in ({}, {"Rim": (1.0, 2.0), "Logo": (3.0, 4.0)}):
        assert ptz.resolve_names(clicks, COURT) is None and not score.naming_decided(ptz.resolve_names(clicks, COURT))
    extra = ptz.resolve_names({**_clicks(1, -1), "Rim": (640.0, 360.0)}, COURT)
    assert extra["names"] == list(score.court_points()) and score.naming_decided(extra) and (extra["s_ft"], extra["s_base"]) == (1, -1)  # an unknown name is ignored
    assert score.median_interval([]) is None and score.median_interval([np.array([])] * 9) is None


def test_five_points_with_a_weak_cue_stay_undecided():
    """When the best other reading of the names does not fit RESOLVE_RATIO times worse the frame is left out, not guessed.
    Here the only corner click sits halfway between the two readings."""
    clicks = _clicks(drop=("Base_corner_B",))
    exact = ptz.resolve_names(clicks, COURT)
    assert score.naming_decided(exact) and (exact["s_ft"], exact["s_base"]) == (1, 1)
    other = court.apply_h(H_TRUE, np.array([ptz.landmarks(COURT, "near", 1, -1)["Base_corner_A"]]))[0]
    clicks["Base_corner_A"] = tuple((np.array(clicks["Base_corner_A"]) + other) / 2)
    r = ptz.resolve_names(clicks, COURT)
    assert not score.naming_decided(r) and r["runner_up_px"] < score.RESOLVE_RATIO * r["rms_px"]


def _tool():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("score_run", Path(__file__).resolve().parents[2] / "tools" / "vision" / "score_run.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def _anchor_folder(tmp_path, small=False):
    """Click files of two synthetic games. G32: four main-camera frames with six clicks (both baskets, the A/B sides read
    four ways), one with five, one with three, one still of a camera on the floor. G35: two frames with six clicks.
    small: only the first three frames of G32 (a quicker solve)."""
    low = np.array([9.0, 3.0, -1.5])
    d = np.array([0.0, 2.0, 0.0]) - low
    H_low = ptz.homography(low, float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d))), 900.0)
    cam = lambda end, dx, f: ptz.homography(C_TRUE, *_view(end, dx, f))
    g32 = {"Minnesota_1": _clicks(1, -1, H=cam("near", 0.0, 2500.0)), "Minnesota_2": _clicks(-1, 1, H=cam("near", 2.0, 1800.0)),
           "Minnesota_3": _clicks(1, 1, H=cam("far", 0.0, 2600.0), end="far"), "Minnesota_4": _clicks(-1, -1, H=cam("far", -3.0, 3200.0), end="far"),
           "Minnesota_5": _clicks(1, 1, H=cam("near", -2.0, 3000.0), drop=("Base_corner_B",)),
           "Minnesota_6": _clicks(1, 1, H=cam("near", 1.0, 2200.0), drop=("FT_end_B", "Base_corner_A", "Base_corner_B")),
           "Minnesota_7": _clicks(1, 1, H=H_low)}
    g35 = {"Nebraska_1": _clicks(1, 1, H=cam("near", 0.5, 2400.0)), "Nebraska_2": _clicks(-1, 1, H=cam("far", 1.0, 2900.0), end="far")}
    if small:
        g32 = {k: g32[k] for k in ("Minnesota_1", "Minnesota_2", "Minnesota_3")}
    for click_file, clicks in (("points_1.json", g32), ("points_2.json", g35)):
        (tmp_path / click_file).write_text(json.dumps({k: {n: list(p) for n, p in v.items()} for k, v in clicks.items()}))
    return tmp_path


def test_score_run_fits_from_the_clicks_and_reads_no_saved_fit(tmp_path):
    """The tool on clean synthetic clicks of a known camera: the folder holds the two click files and nothing else, so no
    saved fit can be read. Known answers: every fit and every held-out point 0 m, the shift 0.5 m, the floor camera
    dropped, the three-point frame fitted after the centre, counts and coverage of the lines."""
    tool = _tool()
    rows = {r["frame"]: r for r in tool.frame_rows(_anchor_folder(tmp_path))}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["points_1.json", "points_2.json"]
    assert [(r["game"], r["n_points"], r["status"]) for r in rows.values()] == [
        ("G32", 6, "centre solve"), ("G32", 6, "centre solve"), ("G32", 6, "centre solve"), ("G32", 6, "centre solve"), ("G32", 5, "centre solve"),
        ("G32", 3, "fitted after the centre"), ("G32", 6, "not this camera"), ("G35", 6, "centre solve"), ("G35", 6, "centre solve")]
    assert [rows[f"Minnesota_{n}"]["relative"] for n in range(1, 7)] == [-1, -1, 1, 1, 1, 0] and [rows[f"Minnesota_{n}"]["end"] for n in (1, 3)] == ["near", "far"]
    assert "fit_m" not in rows["Minnesota_7"] and "decided" not in rows["Minnesota_7"]
    assert "loo_m" not in rows["Minnesota_5"] and "loo_m" not in rows["Minnesota_6"]
    for name, r in rows.items():
        if name != "Minnesota_7":
            assert r["decided"] and np.allclose(r["fit_m"], 0.0, atol=1e-3) and np.allclose(r["fit_px"], 0.0, atol=0.05) and np.allclose(r["fit_shift_m"], 0.5, atol=1e-3)
        if r["n_points"] == 6 and name != "Minnesota_7":
            assert len(r["loo_m"]) == 6 and np.allclose(r["loo_m"], 0.0, atol=2e-3) and np.allclose(r["loo_shift_m"], 0.5, atol=2e-3)
            assert np.allclose(r["free_loo_m"], 0.0, atol=1e-4)
    lines = {(ln["name"], ln["unit"], tuple(ln["games"])): ln for ln in tool.lines_for(list(rows.values()), {"G32": 2, "G35": 1})}
    both = lines[("court_error_leave_one_out_median", "m", ("G32", "G35"))]
    assert (both["n"], both["coverage"], both["read_count"], both["tier"], both["interval"]) == (36, round(6 / 9, 4), 2, "measured-dev", [0.0, 0.0]) and abs(both["value"]) < 2e-3
    g32 = lines[("court_ptz_error_in_sample_median", "m", ("G32",))]
    assert (g32["n"], g32["coverage"], g32["read_count"], g32["tier"]) == (32, round(6 / 7, 4), 2, "computable")
    free = lines[("court_free_homography_error_leave_one_out_max", "m", ("G35",))]
    assert (free["n"], free["coverage"], free["read_count"], free["tier"]) == (12, 1.0, 1, "measured-dev") and free["value"] < 1e-4
    assert len(lines) == 27 and all(ln["tier"] in ("computable", "measured-dev") for ln in lines.values())
    assert not any("Minnesota" in json.dumps(ln) or "Nebraska" in json.dumps(ln) for ln in lines.values())  # no frame name leaves the private rows


def test_score_run_leave_one_out_shows_a_bad_click_and_the_agreement_check_compares(tmp_path):
    """One click moved 0.1 m on the floor (more would put the frame outside the 6 px gate): held out, it reads about 0.1 m;
    fitted in, part of it is absorbed. The agreement check passes on equal figures, fails on a different one and says so
    when the reviewed file is missing."""
    tool = _tool()
    folder = _anchor_folder(tmp_path, small=True)
    clicks = json.loads((folder / "points_1.json").read_text())
    X = np.array([ptz.landmarks(COURT, "near")["Arc_axis"]])
    clicks["Minnesota_1"]["Arc_axis"] = court.apply_h(ptz.homography(C_TRUE, *_view("near", 0.0, 2500.0)), X + np.array([0.0, 0.1]))[0].tolist()
    (folder / "points_1.json").write_text(json.dumps(clicks))
    rows = tool.frame_rows(folder)
    r = next(r for r in rows if r["frame"] == "Minnesota_1")
    i = list(clicks["Minnesota_1"]).index("Arc_axis")
    assert r["status"] == "centre solve" and r["decided"] and 0.07 < r["loo_m"][i] < 0.13 and r["fit_m"][i] < r["loo_m"][i]
    got = {"ptz_joint": tool.stats3([v for q in rows for v in q.get("loo_m", [])]), "free_homography": tool.stats3([v for q in rows for v in q.get("free_loo_m", [])])}
    ref = tmp_path / "reviewed.json"
    ref.write_text(json.dumps({"pooled": {"held_out_point_m": got}}))
    assert tool.agreement(rows, ref)["passed"] is True
    ref.write_text(json.dumps({"pooled": {"held_out_point_m": {**got, "ptz_joint": {**got["ptz_joint"], "max": got["ptz_joint"]["max"] + 0.01}}}}))
    assert tool.agreement(rows, ref)["passed"] is False
    assert tool.agreement(rows, tmp_path / "none.json") == {"run": False, "passed": None, "note": "the reviewed result file is not there"}
    assert tool.stats3([]) == {"n": 0}


# ------------------------------------------------------------------------------- second reviewer's breaking tests (refactor)
def _five_point_folder(tmp_path):
    """Two synthetic games in which no frame has six clicks, so nothing can be held out."""
    cam = lambda end, dx, f: ptz.homography(C_TRUE, *_view(end, dx, f))
    g32 = {"Minnesota_1": _clicks(1, -1, H=cam("near", 0.0, 2500.0), drop=("Base_corner_B",)), "Minnesota_2": _clicks(1, 1, H=cam("near", 2.0, 1800.0), drop=("FT_end_A",)),
           "Minnesota_3": _clicks(1, 1, H=cam("far", 0.0, 2600.0), end="far", drop=("Arc_axis",))}
    g35 = {"Nebraska_1": _clicks(1, 1, H=cam("near", 0.5, 2400.0), drop=("Base_corner_A",)), "Nebraska_2": _clicks(-1, 1, H=cam("far", 1.0, 2900.0), end="far", drop=("FT_end_B",))}
    for click_file, clicks in (("points_1.json", g32), ("points_2.json", g35)):
        (tmp_path / click_file).write_text(json.dumps({k: {n: list(p) for n, p in v.items()} for k, v in clicks.items()}))
    return tmp_path


def test_score_run_opens_only_the_click_files_even_when_saved_fits_lie_beside_them(tmp_path, monkeypatch):
    """The folder of the anchor page holds saved fits (out/, out2/, a rows file). They are planted here with nonsense in
    them; the tool must not open one, and its numbers must be those of the known camera, not of the planted files."""
    import builtins
    from pathlib import Path
    folder = _five_point_folder(tmp_path)
    for sub in ("out", "out2"):
        (folder / sub).mkdir()
        for frame in ("Minnesota_1", "Nebraska_1"):
            np.save(folder / sub / f"{frame}_Hhand.npy", np.diag([9.0, -9.0, 1.0])); np.save(folder / sub / f"{frame}_Hrefined.npy", np.full((3, 3), 7.0))
    (folder / "click_error_rows.json").write_text(json.dumps([{"frame": "Minnesota_1", "fit_m": [99.0]}]))
    opened = []

    def spy(owner, name):
        real = getattr(owner, name)

        def wrapped(*a, **k):
            opened.append(Path(str(a[0])))
            return real(*a, **k)
        monkeypatch.setattr(owner, name, wrapped)
    for owner, name in ((Path, "read_text"), (Path, "read_bytes"), (Path, "open"), (builtins, "open"), (np, "load")):
        spy(owner, name)
    path_before = list(__import__("sys").path)
    tool = _tool()
    rows = tool.frame_rows(folder)
    in_folder = {p.resolve().relative_to(folder.resolve()).as_posix() for p in opened if folder.resolve() in p.resolve().parents}
    assert in_folder == {"points_1.json", "points_2.json"}
    assert len(rows) == 5 and all(r["status"] == "centre solve" and r["decided"] and np.allclose(r["fit_m"], 0.0, atol=1e-3) for r in rows)
    assert __import__("sys").path == path_before  # loading the tool and its sibling leaves sys.path alone


def test_score_run_reports_not_measured_instead_of_crashing_when_nothing_can_be_held_out_or_scored(tmp_path, monkeypatch):
    """No frame with six clicks: the leave-one-out entries are None (not measured), never a crash after the read was logged
    and never a silent pass. Then every naming undecided: nothing is scored at all, and the frames are counted."""
    tool = _tool()
    folder = _five_point_folder(tmp_path)
    rows = tool.frame_rows(folder)
    doc = tool.build_doc(rows, {"G32": 3, "G35": 3}, {"G25": True, "G01": True}, reviewed=tmp_path / "none.json")
    shift = doc["acceptance"]["injected_shift_m"]
    assert shift["median_rise_m"]["leave_one_out"] is None and shift["passed_leave_one_out"] is None and shift["passed"] is None
    assert abs(shift["median_rise_m"]["in_sample"] - 0.5) < 1e-3 and shift["passed_in_sample"] is True and shift["median_error_before_m"] == {"in_sample": 0.0, "leave_one_out": None}
    assert doc["frames"]["leave_one_out_6_or_more_points"] == 0 and doc["frames"]["scored_in_sample"] == 5 and "With 0 frame(s) of 6 or more points" in doc["note"]
    assert not any("leave_one_out" in ln["name"] for ln in doc["lines"]) and len(doc["lines"]) == 9 and all(ln["read_count"] == 3 for ln in doc["lines"])
    assert doc["acceptance"]["leave_one_out_agrees_with_reviewed_result"]["passed"] is None and doc["acceptance"]["old_check_reproduced_px"]["passed"] is None
    assert doc["acceptance"]["catalogue_tiers"]["n"] == len(params.catalogue()) and "Minnesota" not in json.dumps(doc) and json.loads(json.dumps(doc)) == doc
    monkeypatch.setattr(score, "naming_decided", lambda fit, ratio=3.0: False)
    none = tool.build_doc(tool.frame_rows(folder), {"G32": 3, "G35": 3}, {"G25": True, "G01": False}, reviewed=tmp_path / "none.json")
    assert none["lines"] == [] and none["frames"]["naming_not_decided"] == 5 and none["frames"]["scored_in_sample"] == 0 and none["frames"]["naming_opposite_sides"] == 0
    assert none["acceptance"]["injected_shift_m"]["median_rise_m"] == {"in_sample": None, "leave_one_out": None} and none["acceptance"]["injected_shift_m"]["passed"] is None
    assert none["acceptance"]["game_guard"] == {"holdout_without_flag_refused": True, "gold_with_flag_refused": False, "passed": False}


def test_score_run_refuses_an_unknown_frame_prefix_and_a_frame_that_is_in_both_click_files(tmp_path):
    tool = _tool()
    one = {"FT_end_A": [1.0, 2.0]}
    (tmp_path / "points_1.json").write_text(json.dumps({"Minnesota_3": one})); (tmp_path / "points_2.json").write_text(json.dumps({"Nebraska_3": one}))
    assert {g: list(v) for g, v in tool.read_clicks(tmp_path).items()} == {"G32": ["Minnesota_3"], "G35": ["Nebraska_3"]}
    (tmp_path / "points_2.json").write_text(json.dumps({"Minnesota_3": one}))
    with pytest.raises(ValueError):
        tool.read_clicks(tmp_path)
    (tmp_path / "points_2.json").write_text(json.dumps({"Purdue_3": one}))  # a prefix with no game: never guessed, never read as a known game
    with pytest.raises(ValueError):
        tool.read_clicks(tmp_path)
