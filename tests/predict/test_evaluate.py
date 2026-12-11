"""The pass marks PM-1 to PM-3 and the comparisons (src/msu_alpha/predict/evaluate.py)."""
from __future__ import annotations

import json

import numpy as np
import pytest

from msu_alpha.predict import baselines as B, dataset as D, evaluate as E, features as F, model as M, walkforward as W
from test_walkforward import made_set

IX = F.COLUMNS.index


def test_the_marks_are_those_written_on_4_dec():
    assert E.ECE_MAX_ALL == 0.03 and E.ECE_MAX_LAST == 0.05 and F.LAST_S == 240
    from msu_alpha.predict import score as S
    assert S.SWING_MAX == 0.25 and S.LEVEL == 0.95 and S.ECE_BINS == 10


def test_the_parts_of_an_evaluation(sets):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[0])
    e = E.evaluate(dev, W.apply(m, dev)[0], label="made-up")
    assert e["n_games"] == dev.n_games and e["n_rows"] == dev.n_games * 80 and e["label"] == "made-up"
    assert e["n_games_with_line"] == int((~np.isnan(dev.expected_margin)).sum())
    for name in ("wp1", "b0", "b1"):
        assert e[name]["brier"]["n_games"] == dev.n_games and 0 <= e[name]["brier"]["mean"] <= 1
        assert e[name]["brier"]["t_low"] <= e[name]["brier"]["mean"] <= e[name]["brier"]["t_high"]
    assert set(e["pm1_brier_wp1_minus_b1"]) == {"all_games", "games_with_line", "games_without_line", "met"}
    assert set(e["pm2_ece"]) >= {"overall", "last_240_s", "met"} and e["pm2_ece"]["overall"]["limit"] == 0.03
    assert e["pm2_ece"]["last_240_s"]["limit"] == 0.05 and e["pm2_ece"]["last_240_s"]["rows"] == dev.n_games * 8
    assert e["pm3_swings"]["games_failing"]["n_games"] == dev.n_games
    assert e["market"]["edge_claim"] == "none" and e["source_win_probability"] == {"n_games": 0, "n_rows": 0}
    json.dumps(e)                                               # plain values only


def test_the_brier_difference_is_paired_by_game_and_scored_on_the_same_rows(sets):
    dev, _ = sets
    live = dev.col("terminal") == 0
    b1 = B.b1(dev.col("margin"), dev.col("seconds_left"), dev.per_row("expected_margin"))
    p = np.where(live, b1, dev.per_row("y_home"))               # the model is B1 itself
    e = E.evaluate(dev, p)
    d = e["pm1_brier_wp1_minus_b1"]["all_games"]
    assert d["mean"] == pytest.approx(0.0, abs=1e-15) and not d["below_zero_at_95"] and not e["pm1_brier_wp1_minus_b1"]["met"]
    assert e["wp1"]["brier"]["mean"] == pytest.approx(e["b1"]["brier"]["mean"])
    truth = dev.per_row("y_home").copy()                        # the model knows the result
    e2 = E.evaluate(dev, truth)
    assert e2["wp1"]["brier"]["mean"] == 0.0 and e2["pm1_brier_wp1_minus_b1"]["all_games"]["below_zero_at_95"]


def test_pm1_needs_the_games_with_a_line_too():
    gs = made_set(200, seed=3)
    live = gs.col("terminal") == 0
    b1 = B.b1(gs.col("margin"), gs.col("seconds_left"), gs.per_row("expected_margin"))
    y = gs.per_row("y_home")
    no_line = np.isnan(gs.per_row("expected_margin"))
    better = np.where(no_line & live, y, b1)                    # better than B1 only where there is no line
    better = np.where(live, better, y)
    e = E.evaluate(gs, better)["pm1_brier_wp1_minus_b1"]
    assert e["all_games"]["below_zero_at_95"] and not e["games_with_line"]["below_zero_at_95"] and not e["met"]


def test_rows_that_were_not_predicted_and_games_that_were_not_asked_for_are_left_out(sets):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[0])
    p = W.apply(m, dev)[0]
    half = np.arange(dev.n_games) < 10
    e = E.evaluate(dev, p, half)
    assert e["n_games"] == 10 and e["n_rows"] == 800 and e["pm3_swings"]["games_failing"]["n_games"] == 10
    q = p.copy()
    q[dev.game >= 10] = np.nan
    e2 = E.evaluate(dev, q)
    assert e2["n_games"] == 10 and e2["wp1"]["brier"]["mean"] == pytest.approx(e["wp1"]["brier"]["mean"])


def hand_set(steps, events, last_p=None, y=1.0):
    """One game of len(steps) live rows plus a terminal row. steps: p of each live row; events: flag per live row."""
    n = len(steps)
    grid = np.zeros((n + 1, len(F.COLUMNS)))
    grid[:n, IX("period")], grid[:n, IX("clock_s")] = 2, np.arange(n, 0, -1) * 30
    grid[:n, IX("seconds_left")] = np.arange(n, 0, -1) * 30
    grid[:n, IX("ev_score")] = events
    grid[n, IX("period")], grid[n, IX("terminal")], grid[n, IX("margin")] = 2, 1, (3 if y else -3)
    grid[:, IX("source_wp")] = np.nan
    facts = {"y_home": y, "expected_margin": 2.0, "home_site": 1.0, "day": 739000.0, "season": 2026.0,
             "p_moneyline": float("nan"), "spread_open": float("nan"), "n_periods": 2.0}
    gs = D.assemble("development", [grid, grid], [facts, facts], ["T1", "T2"])
    p = np.array(list(steps) + [y if last_p is None else last_p] + [0.9] * n + [y])
    return gs, p


def test_pm3_counts_a_quiet_swing_a_swing_onto_the_last_row_and_a_wrong_last_row():
    gs, p = hand_set([0.5, 0.55, 0.9, 0.95], [0, 0, 1, 0])      # the big step has a score: allowed
    e = E.evaluate(gs, p)["pm3_swings"]
    assert e["met"] and e["games_failing"]["games"] == 0 and e["upper_bound_if_zero"] == pytest.approx(1 - 0.05 ** 0.5)

    gs, p = hand_set([0.5, 0.55, 0.9, 0.95], [0, 0, 0, 0])      # the same step without an event
    e = E.evaluate(gs, p)["pm3_swings"]
    assert not e["met"] and e["games_with_a_swing"]["games"] == 1 and e["games_with_a_swing_before_the_last_step"]["games"] == 1

    gs, p = hand_set([0.5, 0.55, 0.6, 0.7], [0, 0, 0, 0])       # 0.7 to 1.0 on the last row, no event
    e = E.evaluate(gs, p)["pm3_swings"]
    assert not e["met"] and e["games_with_a_swing"]["games"] == 1 and e["games_with_a_swing_before_the_last_step"]["games"] == 0
    assert e["swings"] == 1 and e["swings_before_the_last_step"] == 0 and e["upper_bound_if_zero"] is None

    gs, p = hand_set([0.8, 0.85, 0.9, 0.95], [0, 0, 0, 0], last_p=0.97)    # the last row is not the result
    e = E.evaluate(gs, p)["pm3_swings"]
    assert not e["met"] and e["games_whose_last_row_is_not_the_result"] == 1 and e["games_with_a_swing"]["games"] == 0


def test_pm2_is_judged_at_the_upper_end_of_the_interval():
    gs = made_set(300, seed=8)
    live = gs.col("terminal") == 0
    y = gs.per_row("y_home")
    e = E.evaluate(gs, np.where(live, 0.5, y))["pm2_ece"]       # says 0.5 always: off by |share - 0.5|
    share = float(gs.y_home.mean())
    assert e["overall"]["ece"] == pytest.approx(abs(share - 0.5), abs=1e-9)
    assert e["overall"]["met_at_upper_end"] == (e["overall"]["high"] <= 0.03)
    assert e["met"] == (e["overall"]["met_at_upper_end"] and e["last_240_s"]["met_at_upper_end"])
    bad = E.evaluate(gs, np.where(live, 0.9, y))["pm2_ece"]
    assert not bad["met"] and bad["overall"]["ece"] > 0.03


def test_the_source_probability_is_scored_on_the_rows_that_carry_it():
    gs = made_set(40, seed=2)
    gs.rows[:, IX("source_wp")] = np.where(gs.game < 20, 0.5, np.nan)
    live = gs.col("terminal") == 0
    e = E.evaluate(gs, np.where(live, 0.5, gs.per_row("y_home")))["source_win_probability"]
    assert e["n_games"] == 20 and e["brier"]["mean"] == pytest.approx(0.25)
    assert e["brier_wp1_minus_source"]["mean"] == pytest.approx(0.0)


def test_the_market_part_counts_priced_games_and_claims_no_edge(sets):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[0])
    out = E.evaluate(dev, W.apply(m, dev)[0])["market"]
    n = int((~np.isnan(dev.expected_margin)).sum())
    assert out["priced_games_closing_line"] == n and out["priced_games_moneyline"] == n and out["edge_claim"] == "none"
    assert out["min_priced_events_for_an_edge_claim"] == 200 and out["closing_line_brier"]["n_games"] == n
    assert out["games_with_opening_spread"] == n and out["mean_abs_line_move_points"] == pytest.approx(0.5)
    assert out["sigma_margin"] == 10.9
