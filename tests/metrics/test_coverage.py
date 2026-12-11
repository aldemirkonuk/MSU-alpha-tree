"""Coverage of the registry (src/msu_alpha/metrics/coverage.py): every entry of the slice in exactly one class."""
from __future__ import annotations

import json
from pathlib import Path

from msu_alpha.metrics import coverage, registry

ROOT = Path(__file__).resolve().parents[2]
E3 = ROOT / "results" / "product" / "E3.json"


def test_all_329_entries_are_in_exactly_one_class_and_an_unserved_entry_names_what_it_waits_on():
    rows = coverage.classify()
    s = coverage.summary(rows)
    assert set(rows) == set(registry.scope()) and s["entries"] == 329
    assert all(r["class"] in coverage.CLASSES for r in rows.values())
    assert s["every_entry_in_exactly_one_class"] and sum(s["by_class"].values()) == 329
    assert s["not_served_without_a_named_table_or_source"] == 0 and s["by_class"]["inputs_held"] == 0
    for mid, r in rows.items():
        if r["class"] != "served":
            assert r["why"] and (r["missing"] or mid in coverage.WAITS), mid
            assert mid not in registry.load_bindings()


def test_the_pass_mark_of_145_served_ids_is_met_and_served_in_part_is_counted_apart():
    s = coverage.summary(coverage.classify())
    assert s["served"] == 156 >= 145
    assert s["served_in_full"] + s["served_in_part"] == s["served"] and s["served_in_part"] > 0
    assert s["by_class"] == {"served": 156, "waits_on_table": 167, "waits_on_source": 6, "inputs_held": 0}
    assert s["by_tier"]["box"]["served"] == 154 and s["by_tier"]["pbp"]["served"] == 2


def test_a_hand_written_note_is_used_only_for_an_entry_of_the_slice_that_is_not_served():
    rows = coverage.classify()
    for mid, (cls, why) in coverage.WAITS.items():
        assert mid in rows and rows[mid]["class"] == cls and cls in ("waits_on_table", "waits_on_source") and why


def test_a_table_named_as_missing_is_one_no_stage_builds():
    from msu_alpha.lake import parquet
    from msu_alpha.metrics import stages  # noqa: F401  (registers the tables of the slice)

    assert not set(coverage.NOT_BUILT) & set(parquet.TABLES)
    held = coverage.held_columns(registry.compiler())
    assert {"fast_break_points", "points_in_paint", "tech_fouls"} <= held["team_box"] and {"starter", "ejected"} <= held["player_box"]
    assert "attendance" in held["games"] and "delta_points" in held["score_events"]


def test_the_results_file_states_the_same_coverage():
    if not E3.exists():
        return
    doc = json.loads(E3.read_text(encoding="utf-8"))
    s = coverage.summary(coverage.classify())
    assert doc["coverage"]["by_class"] == s["by_class"] and doc["coverage"]["served"] == s["served"]
    assert doc["release"] == registry.release(), "the binding files changed after the results were written: run the report again"
