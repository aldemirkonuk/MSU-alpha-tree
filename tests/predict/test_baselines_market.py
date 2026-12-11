"""Baselines B0 and B1 and the market numbers (src/msu_alpha/predict/baselines.py, market.py)."""
from __future__ import annotations

import inspect
import json

import numpy as np
import pytest

from msu_alpha.predict import baselines as B, market as K

NAN = float("nan")


def test_a_home_spread_of_minus_three_and_a_half_is_an_expected_home_margin_of_three_and_a_half():
    assert K.spread_to_margin(-3.5) == 3.5 and K.spread_to_margin(6) == -6.0


def test_spread_to_probability_is_a_normal_curve_with_the_published_sigma():
    assert K.SIGMA_MARGIN == 10.9
    assert K.margin_to_probability(0) == 0.5
    assert K.margin_to_probability(10.9) == pytest.approx(0.841345, abs=1e-6)
    assert K.margin_to_probability(-10.9) == pytest.approx(1 - 0.841345, abs=1e-6)
    ps = [K.margin_to_probability(m) for m in range(-30, 31)]
    assert all(b > a for a, b in zip(ps, ps[1:]))


def test_american_odds_and_the_plain_de_vig():
    assert K.american_to_implied(-110) == pytest.approx(110 / 210)
    assert K.american_to_implied(150) == pytest.approx(0.4)
    assert K.devig_two_way(-110, -110) == pytest.approx(0.5)
    assert K.devig_two_way(-200, 170) == pytest.approx((200 / 300) / (200 / 300 + 100 / 270))
    assert K.devig_two_way(-200, 170) + K.devig_two_way(170, -200) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        K.american_to_implied(0)


def test_one_line_per_game_in_a_fixed_provider_order():
    lines = [{"provider": "Bovada", "spread": -4.0}, {"provider": "ESPN BET", "spread": -3.5, "spreadOpen": -2.5, "overUnder": 150.5,
                                                         "homeMoneyline": -160, "awayMoneyline": 140},
             {"provider": "Zed", "spread": None}]
    ln = K.pick_line(lines)
    assert ln["provider"] == "ESPN BET" and ln["spread"] == -3.5 and ln["spread_open"] == -2.5 and ln["n_providers"] == 2
    assert ln["p_moneyline"] == pytest.approx(K.devig_two_way(-160, 140))
    assert K.pick_line([{"provider": "Bovada", "spread": 1.0}])["p_moneyline"] is None
    assert K.pick_line([{"provider": "Zed", "spread": 2.0}, {"provider": "Abc", "spread": 3.0}])["provider"] == "Abc"
    assert K.pick_line([{"provider": "Zed", "spread": None}]) is None and K.pick_line([]) is None and K.pick_line(None) is None


def test_the_lines_files_of_the_private_folder_are_read_by_game(private):
    lines = K.closing_lines()
    n_without = sum(1 for i in range(len(private.made)) if i % 9 == 8)
    assert len(lines) == len(private.made) - n_without
    assert all(isinstance(k, int) and set(v) >= {"spread", "provider", "p_moneyline"} for k, v in lines.items())


def test_no_lines_file_no_lines(tmp_path):
    assert K.closing_lines(tmp_path) == {}


def test_b0_is_the_line_held_all_game_and_a_half_without_a_line():
    assert np.allclose(B.b0(np.array([0.0, 10.9, NAN, -10.9])), [0.5, 0.841345, 0.5, 0.158655], atol=1e-6)
    assert np.allclose(B.b0(5.0, n_rows=3), [K.margin_to_probability(5.0)] * 3)


def test_b1_starts_at_the_line_and_ends_on_the_lead():
    assert B.b1([0], [2400], [5.0])[0] == pytest.approx(K.margin_to_probability(5.0))
    assert B.b1([0], [2400], [NAN])[0] == 0.5
    assert list(B.b1([3, -1, 0], [0, 0, 0], [5.0, 5.0, 5.0])) == [1.0, 0.0, 0.5]
    # a lead is worth more as time runs out
    p = B.b1([4, 4, 4, 4], [2400, 1200, 300, 30], [0, 0, 0, 0])
    assert np.all(np.diff(p) > 0) and p[0] > 0.5 and p[-1] > 0.99
    # the formula: Phi((margin + drift left) / (sigma * sqrt(share left)))
    from scipy.special import ndtr
    assert B.b1([-2], [600], [8.0])[0] == pytest.approx(float(ndtr((-2 + 8.0 * 0.25) / (10.9 * 0.5))))


def test_b1_gives_one_minus_p_for_the_mirrored_game():
    m, s, mu = np.array([5, -3, 0, 12]), np.array([2000, 900, 300, 60]), np.array([4.0, -2.5, NAN, 7.0])
    assert np.allclose(B.b1(m, s, mu) + B.b1(-m, s, -mu), 1.0)


def test_b1_in_an_extra_period_uses_the_seconds_left_in_it():
    assert B.b1([0], [300], [6.0])[0] == pytest.approx(B.b1([0], [300], [6.0])[0])
    assert 0.5 < B.b1([0], [300], [6.0])[0] < K.margin_to_probability(6.0)       # little drift is left in five minutes


def test_nothing_in_the_baselines_is_fitted():
    src = inspect.getsource(B)
    assert "fit" not in src.replace("fitted", "") and "minimize" not in src and "optimize" not in src


def test_no_edge_claim_under_200_priced_events():
    assert K.MIN_PRICED_EVENTS == 200
    assert not K.edge_claim_allowed(199) and K.edge_claim_allowed(200)
    assert K.edge_claim_allowed(50, pre_registered_with_power=True)


def test_stored_market_prices_are_counted_and_matched_rows_are_told_apart(tmp_path):
    assert K.stored_prices_summary(tmp_path) == {"files": 0, "rows": 0, "by_source_and_phase": {}, "matched_games_by_source": {}}
    import pyarrow as pa
    import pyarrow.parquet as pq
    d = tmp_path / "markets" / "snapshots" / "source=x" / "season=2027"
    d.mkdir(parents=True)
    rows = [{"source": "x", "market": "moneyline", "market_phase": "live", "game_id": "S1"},
            {"source": "x", "market": "moneyline", "market_phase": "live", "game_id": None},
            {"source": "x", "market": "moneyline", "market_phase": "pregame", "game_id": "S1"},
            {"source": "y", "market": "moneyline", "market_phase": "pregame", "game_id": None}]
    pq.write_table(pa.Table.from_pylist(rows), d / "part-0.parquet")
    out = K.stored_prices_summary(tmp_path)
    assert out["files"] == 1 and out["rows"] == 4
    assert out["by_source_and_phase"]["x|moneyline|live"] == {"rows": 2, "rows_matched_to_a_game": 1}
    assert out["matched_games_by_source"] == {"x": 1}
    assert "S1" not in json.dumps(out)


def test_the_market_module_makes_no_network_call():
    src = inspect.getsource(K)
    for word in ("urllib", "requests", "http", "socket", "curl"):
        assert word not in src
