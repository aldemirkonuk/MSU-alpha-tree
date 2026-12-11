"""Slice E3 on the held private games. Skipped when the private folder, the lake or the results are absent.

Development games are measured again on every run and must give the numbers of results/product/metrics.json.
Held-out games are NOT read here: their numbers were computed in the one logged read of the release, and this
test only checks the ledger and the stored aggregates. Run: MSU_ALPHA_E3_PRIVATE=0 skips the slow part.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import metrics_report as M
from msu_alpha.lake import held, paths
from msu_alpha.lake.catalog import Lake
from msu_alpha.metrics import registry, stages

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "product"


def _need():
    if not held.source_dir().is_dir() or not paths.lake_root().is_dir():
        pytest.skip("the private play-by-play or the lake is absent")
    if not (RESULTS / "metrics.json").exists() or not (RESULTS / "E3.json").exists():
        pytest.skip("results/product/metrics.json is absent: run tools/product/metrics_report.py --write")


@pytest.fixture(scope="module")
def doc():
    _need()
    return json.loads((RESULTS / "metrics.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def e3():
    _need()
    return json.loads((RESULTS / "E3.json").read_text(encoding="utf-8"))


def test_the_results_belong_to_the_binding_files_of_the_repo(doc, e3):
    assert doc["release"] == e3["release"] == registry.release()
    assert doc["games_of_the_split"] == {"development": 23, "held_out": 13, "excluded": 1}


def test_the_exit_test_of_the_slice_as_the_results_state_it(e3):
    assert e3["coverage"]["entries"] == 329 and e3["coverage"]["every_entry_in_exactly_one_class"]
    assert e3["coverage"]["not_served_without_a_named_table_or_source"] == 0
    assert e3["coverage"]["served"] >= 145 and e3["coverage"]["pass_mark_met"]
    for name in ("development", "held_out"):
        b = e3[name]
        assert b["second_computation"]["mismatch"] == 0 and b["second_computation"]["match"] == b["second_computation"]["n_rows"] > 0
        assert b["counting_stats_official_box"]["all_equal"] and b["counting_stats_official_box"]["rows"] > 0
        assert b["differences_by_cause"]["binding_fault"] == 0 and b["differences_by_cause"]["unknown"] == 0
        assert b["published"]["games_fully_equal"] == b["published"]["games_compared"] == b["games"]
        assert b["fold_vs_official"]["equal"] + b["fold_vs_official"]["differ"] == b["fold_vs_official"]["rows_with_a_fold_value"]
    assert e3["development"]["games"] == 23 and e3["held_out"]["games"] == 13
    assert e3["private_l4"]["l4_values_without_a_partner"] == 0 and e3["private_l4"]["checks"] >= 17
    assert e3["exit_met"] is True and all(v is True for v in e3["exit_parts"].values())


def test_the_held_out_games_were_read_once_for_this_release_and_the_read_is_in_the_ledger(doc, e3):
    reads = [r for r in M.ledger() if r.get("release") == doc["release"]]      # other slices log their reads here too
    assert len(reads) == e3["held_out_reads_of_this_release"] == 1, "a second look at the held-out games must be reported"
    assert reads[0]["held_out_games"] == 13 and reads[0]["look"] == 1
    assert doc["held_out"]["read"]["read_utc"] == reads[0]["read_utc"] and e3["holdout_touched"] is True


def test_the_held_out_share_of_games_fully_equal_carries_its_exact_interval(doc):
    for name in ("second_computation", "published"):
        b = doc["held_out"][name]
        assert b["games_compared"] == 13 and b["games_fully_equal"] == 13 and b["games_not_equal"] == []
        assert b["share_interval_95_exact"] == pytest.approx(M.exact_interval(13, 13))


def test_the_tables_of_the_slice_are_built_for_every_game_of_the_split_and_a_second_run_writes_nothing():
    _need()
    sets = M.inputs_by_set()
    lake = Lake()
    r = stages.MetricRunner(lake)
    games = [g for gs in sets.values() for g in gs]
    assert len(games) == 37
    rep = r.build_all_x(games[:6])
    assert all(set(v.values()) == {"skipped_cached"} for v in rep.values()) and r.files_written == 0
    for gi in games:
        for t in stages.EVENT_TABLES + ("games_x", "team_box_x", "player_box_x"):
            assert lake.current(t, gi.game_id) is not None, t


@pytest.mark.skipif(os.environ.get("MSU_ALPHA_E3_PRIVATE") == "0", reason="MSU_ALPHA_E3_PRIVATE=0")
def test_the_development_games_give_the_numbers_of_the_results_file_again(doc):
    sets = M.inputs_by_set()
    assert len(sets["development"]) == 23
    r = M.checks(Lake(), sets["development"])
    want = doc["development"]
    assert r["serving"]["by_status"] == want["serving"]["by_status"] and r["serving"]["answers"] == want["serving"]["answers"]
    for k in ("n_rows", "match", "mismatch", "games_fully_equal"):
        assert r["second_computation"][k] == want["second_computation"][k], k
    assert r["second_computation"]["mismatch"] == 0 and r["second_computation"]["calls_without_a_second_formula"] == []
    assert r["counting_stats_official_box"] == want["counting_stats_official_box"] and r["counting_stats_official_box"]["all_equal"]
    assert r["published"]["mismatches_by_cause"] == want["published"]["mismatches_by_cause"] and "unknown" not in r["published"]["mismatches_by_cause"]
    assert {k: v for k, v in r["fold_vs_official"].items() if k != "per_binding"} == {k: v for k, v in want["fold_vs_official"].items() if k != "per_binding"}
    d = r["published"]["per_binding"]["M-DEF-120 (player)"]
    assert d["publisher_call"]["mismatch"] == 0 and d["publisher_call"]["match"] == 331 and d["default_mismatch_cause"] == "formula_variant"


def test_no_real_id_or_name_of_a_held_game_is_in_the_results():
    _need()
    games = held.discover()[:37]
    forbidden = held.forbidden_strings(games, held.load_records())
    for f in ("metrics.json", "E3.json"):
        text = (RESULTS / f).read_text(encoding="utf-8")
        assert [s for s in forbidden if s in text] == [], f
