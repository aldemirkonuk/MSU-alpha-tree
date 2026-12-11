"""tools/product/metrics_report.py: the interval of a share of games, the held-out ledger, what leaves the tool."""
from __future__ import annotations

import json

import pytest

import metrics_report as M


def test_the_exact_interval_of_a_share_of_games():
    lo, hi = M.exact_interval(13, 13)
    assert hi == 1.0 and lo == pytest.approx(0.05 ** (1 / 13) if False else 0.7529, abs=1e-4)      # 0 failures in 13: lower end 75.3 %
    lo, hi = M.exact_interval(0, 13)
    assert lo == 0.0 and hi == pytest.approx(0.2471, abs=1e-4)
    lo, hi = M.exact_interval(23, 23)
    assert lo == pytest.approx(0.8518, abs=1e-4)
    assert M.exact_interval(0, 0) == [None, None]
    lo, hi = M.exact_interval(5, 10)
    assert lo == pytest.approx(0.1871, abs=1e-4) and hi == pytest.approx(0.8129, abs=1e-4)


def test_a_private_key_never_leaves_the_tool():
    assert M._public({"a": 1, "_games": ["x"], "b": [{"_k": 1, "c": 2}]}) == {"a": 1, "b": [{"c": 2}]}


def test_the_held_out_read_is_logged_before_it_is_made_and_counted_per_release(tmp_path, monkeypatch):
    monkeypatch.setattr(M.paths, "product_root", lambda: tmp_path / "product")
    monkeypatch.setattr(M.paths, "ensure_private", lambda p, repo=None: p)
    assert M.ledger() == []
    a = M.log_read("release-a", 13, "first")
    b = M.log_read("release-a", 13, "again")
    c = M.log_read("release-b", 13, "first of another release")
    assert (a["look"], b["look"], c["look"]) == (1, 2, 1)
    rows = M.ledger()
    assert [r["release"] for r in rows] == ["release-a", "release-a", "release-b"] and all(r["held_out_games"] == 13 for r in rows)
    assert json.loads((tmp_path / "product" / M.LEDGER).read_text().splitlines()[0])["what"] == "first"


def test_the_checks_of_a_set_of_games_run_on_a_made_up_lake(world):
    r = M.checks(world.lake, world.inputs)
    assert r["games"] == 4 and r["second_computation"]["mismatch"] == 0 and r["counting_stats_official_box"]["all_equal"]
    assert r["differences_by_cause"]["binding_fault"] == 0 and r["differences_by_cause"]["unknown"] == 0
    assert r["second_computation"]["games_not_equal"] == [] and r["second_computation"]["share_interval_95_exact"][1] == 1.0
    assert r["serving"]["null_value_with_status_ok"] == 0 and r["serving"]["call_s_max"] < 5.0
    text = json.dumps(r)
    assert not any(gi.game_id in text for gi in world.inputs)             # game ids stay inside
    cov = M.coverage_block()
    doc = {"release": "r", "registry_version": "0.7.0", "coverage": cov, "development": r}
    s = M.e3_summary(doc)
    assert s["exit_met"] is False and s["exit_parts"]["held_out_checks"] is None and s["exit_parts"]["development_checks"] is True
    s = M.e3_summary(dict(doc, held_out=r, l4={"checks": 1, "l4_values": 5, "l4_values_without_a_partner": 0, "games": 4}))
    assert s["exit_met"] is True and s["holdout_touched"] is True
    s = M.e3_summary(dict(doc, held_out=r, l4={"checks": 1, "l4_values": 5, "l4_values_without_a_partner": 2, "games": 4}))
    assert s["exit_met"] is False
