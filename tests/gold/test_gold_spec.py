"""Lint of the gold-v1 pack (config/gold_v1/*.yaml) and tests of the lint itself."""
from __future__ import annotations

import copy
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "gold"))

import gllib  # noqa: E402
import power  # noqa: E402

CORE = gllib.load_core()
SETS = gllib.load_sets()
RESEARCH = gllib.load_research()
WORKED = {"identity_player_frames": "GS-VIS-04", "game_clock_scorebug": "GS-STA-01", "screens": "GS-TAC-02"}
needs_research = pytest.mark.skipif(RESEARCH is None, reason="the private research inventory is not on this machine")


def _problems(core=None, sets=None, **kw):
    return gllib.validate(CORE if core is None else core, SETS if sets is None else sets, hygiene=False, **kw)


def _one(key):
    return {key: copy.deepcopy(SETS[key])}


# ------------------------------------------------------------------------------------------------------- the pack is valid
def test_core_alone_is_valid():
    assert gllib.validate(CORE, {}, require_all=False) == []


def test_core_is_valid_without_the_private_research_files():
    assert gllib.validate(CORE, {}, require_all=False, research=None) == []
    assert gllib.research_skipped(None) != []


@pytest.mark.parametrize("stem", gllib.SET_FILES)
def test_each_sets_file_passes_the_lint(stem):
    sets = gllib.load_sets([stem])
    if not sets:
        pytest.skip(f"{stem}.yaml is not written yet")
    assert gllib.validate(CORE, sets, require_all=False) == []


def test_the_three_worked_records_exist():
    for key, sid in WORKED.items():
        assert key in SETS and SETS[key]["id"] == sid


def test_whole_pack_when_every_index_entry_has_a_record():
    missing = [k for k in CORE["set_index"]["sets"] if k not in SETS]
    if missing:
        assert CORE["set_index"]["records_complete"] is False
        pytest.skip(f"{len(missing)} index entries have no record yet")
    assert gllib.validate(CORE, SETS, require_all=True) == []


def test_cli_check_runs_clean():
    out = subprocess.run([sys.executable, str(ROOT / "tools/specgen/gold/gllib.py"), "--check"],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout
    assert "0 problems" in out.stdout


# ------------------------------------------------------------------------------------------------------- the index
def test_index_ids_are_unique_and_gap_free_per_area():
    by_area = {}
    for e in CORE["set_index"]["sets"].values():
        area, num = e["id"].split("-")[1:]
        by_area.setdefault(area, []).append(int(num))
    assert {a: sorted(v) for a, v in by_area.items()} == {"VIS": list(range(1, 12)), "STA": list(range(1, 9)),
                                                            "TAC": list(range(1, 15))}


def test_counts_of_principle_one_are_the_counts_of_the_index():
    served = gllib.served_ids(CORE)
    text = CORE["principles"]["P1"]["exact"]
    assert len(CORE["set_index"]["sets"]) == 33 and "33 sets" in text
    assert len(CORE["traceability"]["merged_rows"]) == 9 and "9 merged rows" in text
    # three of the seven rows that were out of scope are served in part since 0.1.1 (film can label one part of each)
    assert len(CORE["out_of_scope"]) == 4 and "4 rows out of scope" in text
    assert set(CORE["traceability"]["partly_served"]) == {"R-DT-08", "R-PL-19", "R-PL-07"} and "3 rows served in part" in text
    assert set(CORE["traceability"]["partly_served"]) <= set(served)
    assert len(served) + 9 + 4 == 237 and "237 label-needing rows" in text


@needs_research
def test_every_label_needing_row_has_exactly_one_kind_of_place():
    served = set(gllib.served_ids(CORE))
    merged, out = set(CORE["traceability"]["merged_rows"]), set(CORE["out_of_scope"])
    rows = [t for t in RESEARCH["tests"] if t["kind"] == "label_test"]
    assert len(rows) == 237
    for t in rows:
        assert (t["id"] in served) + (t["id"] in merged) + (t["id"] in out) == 1, t["id"]
    assert served | merged | out == {t["id"] for t in rows}       # and no set serves a row that needs no label


@needs_research
def test_every_served_requirement_id_is_live():
    for i in gllib.served_ids(CORE):
        assert i in RESEARCH["ids"] or i in CORE["traceability"]["baseline_refs"], i


def test_every_gate_has_its_labels_in_the_minimum_schedule():
    idx = {e["id"]: e for e in CORE["set_index"]["sets"].values()}
    served = gllib.served_ids(CORE)
    keys = {e["id"]: k for k, e in CORE["set_index"]["sets"].items()}
    for g, row in CORE["gates"].items():
        assert row["rows"], g
        for sid in row["sets"]:
            assert idx[sid]["in_minimum"] is True, (g, sid)
        for r in row["rows"]:
            assert {keys[s] for s in row["sets"]} & set(served[r]), (g, r)
    # the three gold-v1 game counts of the definition
    assert CORE["game_pool"]["roles"]["core"]["games"] == 3 and CORE["game_pool"]["roles"]["hold"]["games"] == 1


def test_every_param_is_complete_and_tagged():
    n = 0
    for doc in [CORE] + list(SETS.values()):
        for path, p in gllib.walk_params(doc):
            n += 1
            for k in gllib.PARAM_KEYS:
                assert p.get(k) not in (None, ""), (path, k)
            assert gllib.evidence_ok(p["evidence"], CORE), path
    assert n > 60


def test_examined_round_numbers_rerun():
    rows = CORE["statistics"]["round_numbers_examined"]["rows"]
    assert len(rows) >= 7 and all(r.get("checks") for r in rows)
    # the K04 figures printed in the verdict are the ones power.py gives
    assert power.shows(300, 60, 0.05, 0.75)["n_eff"] == pytest.approx(75.9, abs=0.1)
    assert power.point_rule_pass_probability(300, 0.75, 0.75) == pytest.approx(0.531, abs=0.001)
    bad = copy.deepcopy(CORE)
    bad["statistics"]["round_numbers_examined"]["rows"][0]["checks"][0]["expect"]["n_eff"] = 80
    assert any("round_numbers_examined[0]" in p for p in _problems(bad, {}))


def test_policy_numbers_of_the_core_are_the_ones_power_gives():
    qc = CORE["quality_control"]
    assert qc["reshow"]["min_items"]["value"] >= power.n_zero_failures(qc["reshow"]["self_agreement_min"]["value"])
    assert gllib.tolerance_for("gate", 0.995, CORE) == 0.005
    assert gllib.tolerance_for("gate", 0.90, CORE) == 0.05
    assert gllib.tolerance_for("class", 0.80, CORE) == 0.10
    assert power.max_effective_n(CORE["statistics"]["params"]["min_games_across"]["value"],
                                 CORE["statistics"]["params"]["icc_game"]["value"]) >= power.plan(0.75, 0.10)["n_eff"]
    v0 = CORE["versioning"]["gold_v0"]["counts"]
    assert v0["owner_decided"]["value"] + v0["session_resolved"]["value"] == v0["items"]["value"] == 202


def test_enum_maps_point_at_real_grammar_items():
    m = CORE["enums"]["maps"]["screen_type_to_grammar"]["map"]
    assert len(m) == 35 and sum(v is None for v in m.values()) == 11
    cov = CORE["enums"]["maps"]["coverage_tool_to_coarse"]["map"]
    assert cov["under"] is None and cov["over"] is None and cov["drop"] == "contain_drop"


# ------------------------------------------------------------------------------------------------------- worked records
def test_worked_identity_record_reconciles_the_two_sample_definitions():
    n = SETS["identity_player_frames"]["n"]
    parts = {p["name"]: p for p in n["parts"]}
    dense = power.run_basis(**{"fn": parts["dense_truth"]["basis"]["fn"], "args": parts["dense_truth"]["basis"]["args"]})
    # 6 x 25 clock minutes: only the main-camera minutes that are not excluded count, and those must reach 119.8
    assert dense["clusters"] == 6 and dense["exposure"] == 150 and n["labels"] == dense["labels"] == 145350
    assert dense["exposure_counted"] >= power.zero_event_exposure(0.025) > 0.8075 * 120
    assert dense["upper_bound_at_exposure"] * 40 < 1.0 < power.zero_event_upper(0.85 * 120) * 40   # 6 x 20 clock min read 1.18
    assert power.zero_event_upper(120) * 40 < 1.0 < power.zero_event_upper(100) * 40     # 6 x 20 min, not 5 x 20
    assert parts["slice_sample"]["labels"] == 7 * 266 and parts["slice_sample"]["inside"] == "dense_truth"
    assert n["derived"][0]["needs"] == 188 > 6 * 20                                       # 20 crossings a game are too few
    assert n["derived"][0]["available_n"] == 198 >= gllib.needed_with_exclusions(188, CORE)


def test_worked_clock_record_weights_its_strata_back():
    rec = SETS["game_clock_scorebug"]
    w = rec["statistic"]["weighting"]
    # the design effect is the one the stored weights of the draw have, not the 1.184 the situation shares alone give
    assert w["kind"] == "measured_on_the_draw"
    assert power.weighting_design_effect(w["population"], rec["strata"]["clock_situation"]) < w["measured"]["value"] <= w["design_effect"]
    parts = {p["name"]: p for p in rec["n"]["parts"]}
    args = parts["visible_instants"]["basis"]["args"]
    assert args["tolerance"] == 0.0075 and args["weight_deff"] == w["design_effect"]
    # 2.348 is the largest design effect at which 2,416 instants still give the plan its effective n (to one label, as the lint reads it)
    assert parts["visible_instants"]["labels"] == 2416
    assert abs(power.plan(0.995, 0.0075, 0.5, 1, weight_deff=w["design_effect"])["labels"] - 2416) <= 1
    # what the draw is worth supports the tolerance the record claims and not the policy one
    n_eff = 2416 / w["measured"]["value"]
    assert power.n_for_lower_bound(0.995, 0.0075) <= n_eff < power.n_for_lower_bound(0.995, 0.005)
    assert rec["n"]["labels"] == 2416 + 188 + 507 + 423
    assert rec["pre_label"]["allowed"] is True


def test_worked_screens_record_keeps_k04_and_refuses_ai_prefill():
    rec = SETS["screens"]
    assert rec["pre_label"]["allowed"] is False and "17 of 41" in rec["pre_label"]["pilot"]
    parts = {p["name"]: p for p in rec["n"]["parts"]}
    assert parts["ball_screens"]["labels"] == 300 and parts["ball_screens"]["at_least"]["needs"] == 162
    # 500 tags are asked; the 50 that exist are kept, so 450 are new work
    assert rec["n"]["labels"] == 500 == rec["work"][0]["items"] + rec["existing_tags_kept"]["value"]
    assert rec["hours"] == pytest.approx(450 * 106 / 3600 + 200 * 30 / 3600, abs=0.01)
    fields = rec["schema"]["fields"]
    assert {"fam", "scr", "usr", "read", "action", "cov", "on_ball_route", "on_ball_pre", "combination"} <= set(fields)


@pytest.mark.parametrize("key", sorted(WORKED))
def test_hours_are_items_times_seconds(key):
    rec = SETS[key]
    total = sum(w["items"] * w["seconds"]["value"] for w in rec["work"]) / 3600
    assert rec["hours"] == pytest.approx(total, abs=0.05)
    assert rec["training_use"] == "never" and rec["labeller"] == "owner"


# ------------------------------------------------------------------------------------------------------- lint self-tests
def test_lint_catches_an_n_that_power_does_not_reproduce():
    bad = _one("game_clock_scorebug")
    bad["game_clock_scorebug"]["n"]["parts"][0]["labels"] = 2000
    out = _problems(sets=bad, require_all=False)
    want = power.run_basis(**SETS["game_clock_scorebug"]["n"]["parts"][0]["basis"])["labels"]
    assert abs(want - 2416) <= 1 and any(f"gives {want} labels, the record says 2000" in p for p in out)
    assert any("is not the sum of its parts" in p for p in out)


def test_lint_allows_one_label_of_rounding_but_not_two():
    ok = _one("game_clock_scorebug")
    ok["game_clock_scorebug"]["n"]["parts"][1]["labels"] = 189
    ok["game_clock_scorebug"]["n"]["labels"] += 1
    assert not any("n.parts[clock_starts]" in p for p in _problems(sets=ok, require_all=False))
    bad = _one("game_clock_scorebug")
    bad["game_clock_scorebug"]["n"]["parts"][1]["labels"] = 190
    assert any("n.parts[clock_starts]" in p for p in _problems(sets=bad, require_all=False))


def test_lint_catches_strata_that_do_not_sum_to_one():
    bad = _one("screens")
    bad["screens"]["strata"]["possession_start"]["live"] = 0.6
    assert any("strata.possession_start: shares sum to 0.9000" in p for p in _problems(sets=bad, require_all=False))


def test_lint_catches_a_set_serving_an_unknown_id():
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["screens"]["serves"].append("R-ZZ-99")
    out = _problems(core, {}, require_all=False)
    if RESEARCH is not None:   # the live requirement index is private; without it the id cannot be checked
        assert any("R-ZZ-99" in p for p in out)
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["screens"]["serves"].append("some_pack:ACC-1")
    assert any("neither a requirement id nor a baseline reference" in p for p in _problems(core, {}, require_all=False))
    bad = _one("screens")
    bad["screens"]["serves"].append("R-ZZ-99")
    assert any("serves differs from the index" in p for p in _problems(sets=bad, require_all=False))


@needs_research
def test_lint_catches_a_label_needing_row_nobody_serves():
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["screens"]["serves"].remove("R-PS-15")
    assert any("label-needing row R-PS-15 is served by no set" in p for p in _problems(core, {}, require_all=False))


@needs_research
def test_lint_catches_a_set_nobody_reads_and_a_served_row_that_needs_no_label():
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["bench_and_coach"]["serves"] = ["R-HR-07"]
    out = _problems(core, {}, require_all=False)
    assert any("served id R-HR-07 is not a label-needing row" in p for p in out)
    assert any("set bench_and_coach serves no label-needing row" in p for p in out)


def test_lint_catches_a_gate_row_without_a_minimum_set():
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["floor_points"]["in_minimum"] = False
    assert any("core gates.G8: set GS-VIS-09 is not in the minimum schedule" in p for p in _problems(core, {}))
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["floor_points"]["serves"].remove("R-CG-03")
    assert any("core gates.G8: row R-CG-03 is not served" in p for p in _problems(core, {}, research=None))


def test_lint_catches_index_gaps_duplicate_ids_and_bad_orders():
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["screens"]["id"] = "GS-TAC-20"
    assert any("area TAC are not gap-free" in p for p in _problems(core, {}))
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["screens"]["id"] = "GS-TAC-01"
    assert any("used twice" in p for p in _problems(core, {}))
    core = copy.deepcopy(CORE)
    core["set_index"]["sets"]["screens"]["order"] = 1
    assert any("order must be the whole numbers" in p for p in _problems(core, {}))


def test_lint_catches_an_enum_value_that_is_not_in_its_file():
    bad = _one("game_clock_scorebug")
    bad["game_clock_scorebug"]["schema"]["fields"]["game_clock_running"]["enum"]["values"].append("paused")
    assert any("enum values ['paused'] are not in config/state_machine.yaml" in p
               for p in _problems(sets=bad, require_all=False))
    bad = _one("screens")
    bad["screens"]["schema"]["fields"]["fam"]["enum"] = {"pack_enum": "no_such_enum"}
    assert any("pack enum 'no_such_enum' is not defined" in p for p in _problems(sets=bad, require_all=False))
    core = copy.deepcopy(CORE)
    core["enums"]["maps"]["screen_type_to_grammar"]["map"]["slot"] = "slot_screen_that_does_not_exist"
    assert any("is not an item of config/movement_grammar/screens.yaml" in p for p in _problems(core, {}))


def test_lint_catches_wrong_hours_and_a_wrong_design_effect():
    bad = _one("screens")
    bad["screens"]["hours"] = 12.0
    assert any("hours 12.0 is not the sum of items x seconds / 3600" in p for p in _problems(sets=bad, require_all=False))
    bad = _one("identity_player_frames")
    bad["identity_player_frames"]["statistic"]["design_effect"] = 2.0
    assert any("design_effect 2.0 is not 1 + (m - 1) x icc" in p for p in _problems(sets=bad, require_all=False))
    bad = _one("game_clock_scorebug")
    bad["game_clock_scorebug"]["strata"]["clock_situation"] = {"running_whole_seconds": 0.2, "stopped": 0.2,
                                                                "start_stop_window": 0.2, "last_minute_tenths": 0.2,
                                                                "after_bug_return": 0.2}
    # the clock weights are measured on the draw: a measured design effect above the one the plan carries is a problem
    assert not any("weight_deff" in p for p in _problems(sets=bad, require_all=False))
    bad = _one("game_clock_scorebug")
    bad["game_clock_scorebug"]["statistic"]["weighting"]["measured"]["value"] = 2.5
    assert any("is above the 2.348 the plan can carry" in p for p in _problems(sets=bad, require_all=False))
    # a weighting that is planned from its strata is still held to them
    bad = _one("game_clock_scorebug")
    del bad["game_clock_scorebug"]["statistic"]["weighting"]["kind"]
    assert any("weight_deff 2.348 is not the" in p for p in _problems(sets=bad, require_all=False))


def test_lint_catches_a_tolerance_off_the_policy():
    bad = _one("game_clock_scorebug")
    part = bad["game_clock_scorebug"]["n"]["parts"][0]
    part["basis"]["args"]["tolerance"] = 0.01
    del part["tolerance_why"]
    part["labels"] = power.plan(0.995, 0.01, 0.5, 1, weight_deff=2.348)["labels"]
    bad["game_clock_scorebug"]["n"]["labels"] += part["labels"] - 2416
    out = _problems(sets=bad, require_all=False)
    assert any("tolerance 0.01 is not the policy value 0.005 of tier gate" in p for p in out)
    part["tolerance_why"] = "owner answer to OQ-GL-11"
    assert not any("tolerance 0.01" in p for p in _problems(sets=bad, require_all=False))


def test_lint_catches_a_served_row_without_a_statistic():
    bad = _one("screens")
    bad["screens"]["statistic"]["tests"] = bad["screens"]["statistic"]["tests"][:-1]
    assert any("served rows without a statistic: ['R-CH-03', 'R-CH-04']" in p for p in _problems(sets=bad, require_all=False))


def test_lint_catches_prelabel_and_training_mistakes():
    bad = _one("screens")
    del bad["screens"]["pre_label"]["pilot"]
    assert any("a refusal names the pilot that measured it" in p for p in _problems(sets=bad, require_all=False))
    bad = _one("identity_player_frames")
    del bad["identity_player_frames"]["pre_label"]["condition"]
    assert any("allowed needs a measured pilot or a condition" in p for p in _problems(sets=bad, require_all=False))
    bad = _one("screens")
    bad["screens"]["training_use"] = "development"
    bad["screens"]["existing"]["reusable_for_training"] = True
    out = _problems(sets=bad, require_all=False)
    assert any("training_use must be never" in p for p in out) and any("reusable for training" in p for p in out)
    bad = _one("screens")
    bad["screens"]["labeller"] = "session"
    assert any("labeller must be owner" in p for p in _problems(sets=bad, require_all=False))


def test_lint_catches_an_agreement_threshold_below_the_policy_and_an_unknown_check():
    bad = _one("game_clock_scorebug")
    bad["game_clock_scorebug"]["agreement"]["threshold"] = 0.9
    bad["game_clock_scorebug"]["consistency_checks"].append("CC-99")
    out = _problems(sets=bad, require_all=False)
    assert any("threshold 0.9 is below the policy 0.995" in p for p in out)
    assert any("consistency check CC-99 is not in core" in p for p in out)


def test_lint_catches_a_param_without_evidence_and_a_bad_tag():
    core = copy.deepcopy(CORE)
    core["statistics"]["params"]["power"]["evidence"] = "guess: looks right"
    del core["budget"]["params"]["weekly_budget_h"]["why"]
    out = _problems(core, {})
    assert any("statistics.params.power: evidence does not start with a known tag" in p for p in out)
    assert any("budget.params.weekly_budget_h: param has no why" in p for p in out)


def test_lint_asks_for_every_record_once_the_index_is_complete():
    core = copy.deepcopy(CORE)
    core["set_index"]["records_complete"] = True
    out = _problems(core, SETS)
    assert sum("no record (set_index.records_complete is true)" in p for p in out) == len(core["set_index"]["sets"]) - len(SETS)


def test_loader_refuses_a_key_written_twice(tmp_path):
    f = tmp_path / "dup.yaml"
    f.write_text("a: 1\nb: 2\na: 3\n")
    with pytest.raises(ValueError, match="written twice"):
        gllib.load_yaml_strict(f)


def test_hygiene_patterns_catch_keys_paths_and_video_names():
    hits = {what for text in ["2031-01-15_Team_at_Other_123", "state/x/clips/a", "game.mp4", "items.js"]
            for rx, what in gllib.FORBIDDEN_TEXT if rx.search(text)}
    assert hits == {"a game key", "a clip or label path", "a video file name"}
    for stem in ["core"] + gllib.SET_FILES:
        p = gllib.PACK_DIR / f"{stem}.yaml"
        if p.exists():
            assert not any(rx.search(p.read_text()) for rx, _ in gllib.FORBIDDEN_TEXT), stem


@needs_research
def test_pack_holds_no_private_game_key_or_game_date():
    problems = []
    gllib._hygiene(problems, RESEARCH)
    assert problems == []
    assert len(RESEARCH["pool_keys"]) == CORE["game_pool"]["pool"]["recordings"]["value"]
