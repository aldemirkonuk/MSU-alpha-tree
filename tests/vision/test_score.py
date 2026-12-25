"""Scorer acceptance lines of decision record 06 that need no video, on synthetic clicks with a known answer."""
import json

import numpy as np
import pytest

from msu_alpha.vision import court, params, score


def _camera(centre=(-18.0, 12.7, 8.0), target=(0.0, 3.5, 0.0), f=1700.0) -> np.ndarray:
    """Court metres -> pixels of a 1280 x 720 pinhole camera on the sideline, 8 m up, looking at the near lane."""
    C, fwd = np.array(centre), np.array(target) - np.array(centre)
    fwd = fwd / np.linalg.norm(fwd); right = np.cross(fwd, [0.0, 0.0, 1.0]); right /= np.linalg.norm(right)
    R = np.stack([right, np.cross(fwd, right), fwd])
    H = np.array([[f, 0, 640.0], [0, f, 360.0], [0, 0, 1.0]]) @ np.stack([R[:, 0], R[:, 1], -R @ C], 1)
    return H / H[2, 2]


H_TRUE = _camera()


def _clicks(ft_sign=1, base_sign=1, noise_px=0.0, seed=0, drop=()):
    """Clicks of the six names seen through H_TRUE, with the clicker's A/B sides as given."""
    table = score.court_points(ft_sign, base_sign)
    names = [k for k in table if k not in drop]
    img = court.apply_h(H_TRUE, np.array([table[k] for k in names])) + np.random.default_rng(seed).normal(0, noise_px, (len(names), 2))
    return {k: tuple(p) for k, p in zip(names, img)}


# ------------------------------------------------------------------------------------------------------------- tiers
def test_tier_names_order_and_analytics_border():
    assert score.TIERS == ("computable", "checked", "measured-dev", "validated", "gold-confirmed")
    assert [score.tier_rank(t) for t in score.TIERS] == [0, 1, 2, 3, 4]
    assert [score.feeds_analytics(t) for t in score.TIERS] == [False, False, False, True, True]
    with pytest.raises(ValueError):
        score.tier_rank("validated on training games")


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


@pytest.mark.parametrize("ft_sign,base_sign,relative", [(1, 1, 1), (-1, -1, 1), (1, -1, -1), (-1, 1, -1)])
def test_naming_is_resolved_whichever_sides_the_clicker_meant(ft_sign, base_sign, relative):
    r = score.resolve_names(_clicks(ft_sign, base_sign, noise_px=1.0))
    assert r["resolved"] and r["relative"] == relative and r["rms_px"][0] < 3.0 < 10 * 3.0 < r["rms_px"][1]
    H = court.fit_h(r["court"], r["img"])
    assert np.median(score.court_error_m(H, r["img"], r["court"])) < 0.1  # the fit is right up to a mirror of the court


def test_naming_is_not_resolved_on_four_points_and_not_needed_with_one_pair():
    four = score.resolve_names(_clicks(1, -1, drop=("FT_circle_top", "Base_corner_B")))
    assert len(four["names"]) == 4 and not four["resolved"]  # both namings fit four points exactly
    one_pair = score.resolve_names(_clicks(drop=("Base_corner_A", "Base_corner_B")))
    assert one_pair["resolved"] and one_pair["relative"] == 0 and len(one_pair["court"]) == 4
    assert not score.resolve_names(_clicks(drop=("Base_corner_A", "Base_corner_B", "Arc_axis")))["resolved"]  # 3 points: no fit
    assert score.reprojection_rms_px(np.array(list(score.court_points().values())), court.apply_h(H_TRUE, np.array(list(score.court_points().values())))) < 1e-3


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
        r = score.resolve_names(_clicks(noise_px=noise_px, seed=3))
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
    r = score.resolve_names(_clicks())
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


def test_no_clicks_and_unknown_names_resolve_to_nothing():
    for clicks in ({}, {"Rim": (1.0, 2.0), "Logo": (3.0, 4.0)}):
        r = score.resolve_names(clicks)
        assert r["names"] == [] and r["img"].shape == (0, 2) and r["court"].shape == (0, 2) and not r["resolved"]
    extra = score.resolve_names({**_clicks(1, -1), "Rim": (640.0, 360.0)})
    assert extra["names"] == list(score.court_points()) and extra["resolved"] and extra["relative"] == -1  # an unknown name is ignored
    assert score.median_interval([]) is None and score.median_interval([np.array([])] * 9) is None


def test_five_noisy_points_with_a_weak_cue_stay_unresolved():
    """Five points leave two residuals: when the wrong naming does not fit RESOLVE_RATIO times worse the frame is left out,
    it is not guessed. Here the only corner click is noisy enough that both namings fit within the ratio."""
    clicks = _clicks(drop=("Base_corner_B",))
    exact = score.resolve_names(clicks)
    assert exact["resolved"] and exact["relative"] == 1
    other = court.apply_h(H_TRUE, np.array([score.court_points(1, -1)["Base_corner_A"]]))[0]
    clicks["Base_corner_A"] = tuple((np.array(clicks["Base_corner_A"]) + other) / 2)  # halfway between the two namings
    r = score.resolve_names(clicks)
    assert not r["resolved"] and r["rms_px"][1] < score.RESOLVE_RATIO * r["rms_px"][0]


def _tool():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("score_run", Path(__file__).resolve().parents[2] / "tools" / "vision" / "score_run.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_score_run_rows_and_lines_on_a_synthetic_anchor_folder(tmp_path):
    """The tool's frame rows and report lines on clean synthetic clicks with a known answer: own fit and leave-one-out
    0 m, the shift 0.5 m, an old fit saved 0.5 m off read as 0.5 m, a far-end old naming mirrored, counts and coverage."""
    tool = _tool()
    div = court.court_block()["division_line_centre_y_m"]
    mirror = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 2 * div], [0.0, 0.0, 1.0]])  # near basket <-> far basket
    assert np.allclose(tool.old_court_points(["Arc_axis", "FT_end_A"], "far", -1), [(0.0, 2 * div - score.court_points()["Arc_axis"][1]),
                                                                                   (score.court_points()["FT_end_B"][0], 2 * div - score.court_points()["FT_end_A"][1])])
    frames = {"points_1.json": {"Minnesota_1": _clicks(1, -1), "Minnesota_2": _clicks(drop=("Base_corner_B",)), "Minnesota_3": _clicks(1, -1, drop=("FT_circle_top", "Base_corner_B"))},
              "points_2.json": {"Nebraska_1": _clicks(-1, -1)}}
    old = {"out": {"Minnesota_2": ("near", 1, H_TRUE), "Minnesota_3": {"result": "no plausible fit"}}, "out2": {"Nebraska_1": ("far", -1, H_TRUE @ mirror)}}
    for (click_file, clicks), (fit_dir, fits) in zip(frames.items(), old.items()):
        (tmp_path / fit_dir).mkdir()
        (tmp_path / click_file).write_text(json.dumps({k: {n: list(p) for n, p in v.items()} for k, v in clicks.items()}))
        rows = {}
        for name, fit in fits.items():
            rows[name] = fit if isinstance(fit, dict) else {"end": fit[0], "side": fit[1]}
            if not isinstance(fit, dict):
                np.save(tmp_path / fit_dir / f"{name}_Hhand.npy", fit[2])
                np.save(tmp_path / fit_dir / f"{name}_Hrefined.npy", score.shift_h(fit[2], 0.3, -0.4 if fit[0] == "near" else 0.4))
        (tmp_path / fit_dir / "fit_rows.json").write_text(json.dumps(rows))
    rows = {r["frame"]: r for r in tool.frame_rows(tmp_path)}
    assert [(r["game"], r["n_points"], r["relative"], r["resolved"]) for r in rows.values()] == [("G32", 6, -1, True), ("G32", 5, 1, True), ("G32", 4, -1, False), ("G35", 6, 1, True)]
    assert "fit_m" not in rows["Minnesota_3"] and "loo_m" not in rows["Minnesota_2"] and "old_hand_px" not in rows["Minnesota_1"]
    for name in ("Minnesota_1", "Nebraska_1"):
        assert np.allclose(rows[name]["fit_m"], 0.0, atol=1e-6) and np.allclose(rows[name]["loo_m"], 0.0, atol=1e-4)
        assert np.allclose(rows[name]["fit_shift_m"], 0.5, atol=1e-6) and np.allclose(rows[name]["loo_shift_m"], 0.5, atol=1e-4)
    for name in ("Minnesota_2", "Nebraska_1"):
        assert rows[name]["old_hand_px"] < 1e-6 and rows[name]["old_hand_m"] < 1e-9 and abs(rows[name]["old_refined_m"] - 0.5) < 1e-9
    lines = {(ln["name"], ln["unit"], tuple(ln["games"])): ln for ln in tool.lines_for(list(rows.values()), {"G32": 2, "G35": 1})}
    both = lines[("court_error_leave_one_out_median", "m", ("G32", "G35"))]
    assert (both["n"], both["coverage"], both["read_count"], both["tier"], both["interval"]) == (12, 0.5, 2, "measured-dev", None) and abs(both["value"]) < 1e-4
    g32 = lines[("court_fit_error_in_sample_median", "m", ("G32",))]
    assert (g32["n"], g32["coverage"], g32["read_count"], g32["tier"]) == (11, round(2 / 3, 4), 2, "computable")
    refined = lines[("court_old_line_refined_click_error_median", "m", ("G32", "G35"))]
    assert (refined["value"], refined["n"], refined["coverage"], refined["tier"]) == (0.5, 2, 0.5, "computable") and "0 of these frames carry the naming bug" in refined["note"]
    assert ("court_error_leave_one_out_median", "m", ("G35",)) in lines and all(ln["tier"] in ("computable", "measured-dev") for ln in lines.values())
    assert not any("Minnesota" in json.dumps(ln) or "Nebraska" in json.dumps(ln) for ln in lines.values())  # no frame name leaves the private rows
