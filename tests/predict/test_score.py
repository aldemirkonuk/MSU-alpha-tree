"""Scores with the game as the sampling unit (src/msu_alpha/predict/score.py)."""
from __future__ import annotations

import numpy as np
import pytest

from msu_alpha.predict import score as S


def test_brier_and_log_loss_of_single_rows():
    assert list(S.brier_rows([0.8, 0.8, 0.5], [1, 0, 1])) == pytest.approx([0.04, 0.64, 0.25])
    assert list(S.logloss_rows([0.8, 0.8], [1, 0])) == pytest.approx([-np.log(0.8), -np.log(0.2)])
    assert np.isfinite(S.logloss_rows([0.0, 1.0], [1, 0])).all()            # a sure and wrong row is large, not infinite


def test_a_score_is_a_mean_inside_each_game_first():
    p = [0.9, 0.9, 0.9, 0.2]
    y = [1, 1, 1, 0]
    game = [0, 0, 0, 1]
    out = S.by_game(p, y, game, 3)
    assert out["brier"][:2] == pytest.approx([0.01, 0.04]) and np.isnan(out["brier"][2])
    assert list(out["rows"]) == [3, 1, 0]
    one = S.by_game([0.5, 0.5], [1, 0])
    assert one["brier"] == pytest.approx([0.25]) and one["log_loss"] == pytest.approx([np.log(2)])


def test_the_t_interval_of_a_mean_over_games():
    x = [1.0, 2.0, 3.0, 4.0, 5.0, np.nan]
    out = S.mean_t(x)
    assert out["n"] == 5 and out["mean"] == 3.0 and out["sd"] == pytest.approx(np.sqrt(2.5))
    assert out["high"] - out["mean"] == pytest.approx(2.7764451 * np.sqrt(2.5) / np.sqrt(5), rel=1e-6)
    assert S.mean_t([])["mean"] is None and S.mean_t([2.0])["low"] is None


def test_the_game_bootstrap_is_seeded_and_brackets_the_mean():
    x = np.random.default_rng(0).normal(0.1, 1.0, 400)
    a, b = S.mean_boot(x), S.mean_boot(x)
    assert a == b and a["resamples"] == 10_000 and a["low"] < x.mean() < a["high"]
    t = S.mean_t(x)
    assert a["low"] == pytest.approx(t["low"], abs=0.02) and a["high"] == pytest.approx(t["high"], abs=0.02)
    assert S.BOOT_SEED == 20261203 and S.BOOT_N == 10_000
    assert S.mean_boot([1.0])["low"] is None


def test_summarise_gives_both_intervals():
    out = S.summarise([0.1, 0.2, 0.3, 0.4])
    assert set(out) == {"n_games", "mean", "sd_between_games", "t_low", "t_high", "boot_low", "boot_high"}
    assert out["n_games"] == 4 and out["mean"] == pytest.approx(0.25)


def test_games_needed_is_the_rule_of_section_3():
    assert S.games_needed(0.1, 0.01) == 385                                # (1.96 * 0.1 / 0.01)^2 = 384.1...
    assert S.games_needed(0.1, -0.01) == 385 and S.games_needed(None, 0.1) is None and S.games_needed(0.1, 0) is None


def test_exact_interval_of_a_share_of_games():
    lo, hi = S.clopper_pearson(13, 13)
    assert lo == pytest.approx(0.7529, abs=1e-4) and hi == 1.0             # the 75.3 % of slice E3
    lo, hi = S.clopper_pearson(0, 13)
    assert lo == 0.0 and hi == pytest.approx(0.2471, abs=1e-4)
    lo, hi = S.clopper_pearson(5, 10)
    assert lo == pytest.approx(0.1871, abs=1e-4) and hi == pytest.approx(0.8129, abs=1e-4)
    assert S.clopper_pearson(0, 0) == (None, None)


def test_zero_failures_in_n_games_bound():
    assert S.zero_failure_bound(13) == pytest.approx(0.2058, abs=1e-4)
    assert S.zero_failure_bound(59) == pytest.approx(0.05, abs=1e-3) and S.zero_failure_bound(299) == pytest.approx(0.01, abs=1e-4)
    assert S.zero_failure_bound(0) is None


def test_ece_is_zero_when_calibrated_and_the_gap_when_not():
    p = np.array([0.25] * 4 + [0.75] * 4)
    y = np.array([1, 0, 0, 0, 1, 1, 1, 0])
    assert S.ece(p, y) == pytest.approx(0.0)
    assert S.ece(np.full(10, 0.9), np.zeros(10)) == pytest.approx(0.9)
    # two bins, weights 0.5 each: |0.15 - 0| and |0.85 - 0.5|
    assert S.ece(np.array([0.15, 0.15, 0.85, 0.85]), np.array([0, 0, 1, 0])) == pytest.approx(0.5 * 0.15 + 0.5 * 0.35)
    assert S.ECE_BINS == 10
    assert S.ece(np.array([1.0, 0.0]), np.array([1, 0])) == 0.0            # p = 1 sits in the last bin


def test_the_ece_interval_draws_whole_games():
    rng = np.random.default_rng(4)
    G, R = 300, 40
    game = np.repeat(np.arange(G), R)
    y = np.repeat((rng.random(G) < 0.5).astype(float), R)                  # one result per game: rows of a game hang together
    lean = np.repeat(rng.normal(0, 0.15, G), R)                            # and so do its probabilities
    p = np.clip(0.5 + 0.25 * (2 * y - 1) + lean + rng.normal(0, 0.05, G * R), 0.01, 0.99)
    a = S.ece_boot(p, y, game, G, n_boot=2000)
    assert a == S.ece_boot(p, y, game, G, n_boot=2000)
    assert a["ece"] == pytest.approx(S.ece(p, y)) and a["low"] <= a["ece"] <= a["high"] and a["rows"] == G * R
    assert sum(b["rows"] for b in a["reliability"]) == G * R and len(a["reliability"]) == 10
    rows_as_units = S.ece_boot(p, y, np.arange(G * R), G * R, n_boot=500)
    assert a["high"] - a["low"] > 2 * (rows_as_units["high"] - rows_as_units["low"])     # games are fewer than rows
    one = S.ece_boot(p[:R], y[:R], game[:R], 1)
    assert one["low"] is None and one["resamples"] == 0


def test_a_swing_breaks_the_rule_only_without_an_event():
    #        game 0: quiet big step | game 1: big step with an event | game 2: big step onto the last row
    p = [0.50, 0.80, 0.82,          0.50, 0.80,                       0.40, 0.45, 0.0]
    game = [0, 0, 0,                1, 1,                             2, 2, 2]
    event = [0, 0, 0,               0, 1,                             0, 0, 0]
    terminal = [0, 0, 0,            0, 0,                             0, 0, 1]
    out = S.swings(p, game, event, terminal, 4)
    assert list(out["all_steps"]) == [1, 0, 1, 0] and list(out["before_the_last_step"]) == [1, 0, 0, 0]
    assert out["largest"] == pytest.approx(0.45)
    # the step from the last row of one game to the first row of the next is not a swing
    assert list(S.swings([0.1, 0.9], [0, 1], [0, 0], [0, 0], 2)["all_steps"]) == [0, 0]
    # exactly 0.25 is allowed
    assert list(S.swings([0.25, 0.5], [0, 0], [0, 0], [0, 0], 1)["all_steps"]) == [0]
    assert S.SWING_MAX == 0.25


def test_share_of_games_with_its_exact_interval():
    out = S.share_of_games([True, False, False, False])
    assert out["games"] == 1 and out["n_games"] == 4 and out["share"] == 0.25
    assert (out["exact_low"], out["exact_high"]) == S.clopper_pearson(1, 4)
