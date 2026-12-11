"""Walk-forward by date (src/msu_alpha/predict/walkforward.py): a game is predicted only by earlier games."""
from __future__ import annotations

import numpy as np
import pytest

from msu_alpha.predict import dataset as D, features as F, model as M, walkforward as W

SPEC = M.CANDIDATES[0]


def made_set(n_games=60, seed=1, rows_per_game=20, days=None) -> D.GameSet:
    """A made-up set: a random walk of the margin per game, one game per day unless `days` is given."""
    rng = np.random.default_rng(seed)
    grids, facts, codes = [], [], []
    for g in range(n_games):
        mu = float(rng.normal(0, 6))
        secs = np.linspace(2400, 2400 / rows_per_game, rows_per_game)
        steps = rng.normal(mu / rows_per_game, 11 / np.sqrt(rows_per_game), rows_per_game)
        margin = np.round(np.concatenate([[0], np.cumsum(steps)[:-1]]))
        final = round(float(np.cumsum(steps)[-1])) or 1
        grid = np.zeros((rows_per_game + 1, len(F.COLUMNS)))
        ix = F.COLUMNS.index
        grid[:-1, ix("period")], grid[:-1, ix("clock_s")], grid[:-1, ix("seconds_left")] = 1, secs, secs
        grid[:-1, ix("margin")] = margin
        grid[:-1, ix("poss")] = rng.choice([-1.0, 1.0], rows_per_game)
        grid[:, ix("source_wp")] = np.nan
        grid[-1, ix("period")], grid[-1, ix("terminal")], grid[-1, ix("margin")] = 2, 1, final
        grids.append(grid)
        facts.append({"y_home": float(final > 0), "expected_margin": mu if g % 7 else float("nan"), "home_site": 1.0,
                      "day": float(days[g] if days is not None else 739000 + g), "season": 2026.0, "p_moneyline": float("nan"),
                      "spread_open": float("nan"), "n_periods": 2.0})
        codes.append(f"T{g:03d}")
    return D.assemble("development", grids, facts, codes)


def test_blocks_follow_the_date_and_a_date_is_never_split():
    days = np.array([5, 1, 1, 1, 2, 2, 3, 3, 3, 3, 4, 4, 5, 5, 6, 7, 7, 8, 9, 9] * 5)
    b = W.date_blocks(days, k=4, min_first=8)
    assert b.min() == 0 and b.max() >= 1
    for d in np.unique(days):
        assert len(set(b[days == d])) == 1
    order = np.argsort(days, kind="stable")
    assert np.all(np.diff(b[order]) >= 0)                       # a later date is never in an earlier block
    assert (b == 0).sum() >= 8


def test_the_first_fit_never_has_fewer_than_eight_games():
    assert W.MIN_FIRST_FIT == 8 and W.BLOCKS == 10
    for n in (16, 23, 40, 81, 500):
        b = W.date_blocks(np.arange(n))
        assert (b == 0).sum() >= 8 and b.max() >= 1
    assert W.date_blocks(np.arange(15)).max() == 0              # too few games for a walk-forward: one block
    assert W.date_blocks(np.arange(500)).max() == 9
    assert len(W.date_blocks(np.array([]))) == 0


def test_block_zero_is_never_predicted():
    gs = made_set()
    b = W.date_blocks(gs.day)
    p = W.out_of_fold(gs, SPEC, b)
    assert np.isnan(p[b[gs.game] == 0]).all() and not np.isnan(p[b[gs.game] > 0]).any()


def test_a_prediction_does_not_change_when_later_games_change():
    gs = made_set()
    b = W.date_blocks(gs.day)
    p = W.out_of_fold(gs, SPEC, b)
    later = gs.take(np.arange(gs.n_games))                      # a copy
    j = 3
    flip = b >= j                                               # turn round every result from block j on
    later.y_home[flip] = 1 - later.y_home[flip]
    q = W.out_of_fold(later, SPEC, b)
    upto = b[gs.game] <= j                                      # block j itself is predicted from blocks before it
    assert np.array_equal(p[upto], q[upto], equal_nan=True)
    assert not np.allclose(p[~upto], q[~upto])                  # and the test has power: later blocks do change


def test_the_terminal_row_is_not_fitted_and_not_scored():
    gs = made_set()
    rows = W.scored_rows(gs)
    assert rows.sum() == len(gs.rows) - gs.n_games
    m = W.fit_set(gs, SPEC)
    assert m.fitted_on["n_rows"] == rows.sum() and m.fitted_on["n_games"] == gs.n_games and m.fitted_on["set"] == "development"
    p, lo, hi = W.apply(m, gs)
    term = gs.col("terminal") > 0
    assert np.array_equal(p[term], gs.per_row("y_home")[term])


def test_a_fit_on_some_games_reads_only_those_games():
    gs = made_set()
    half = np.arange(gs.n_games) < 30
    a = W.fit_set(gs, SPEC, half)
    changed = gs.take(np.arange(gs.n_games))
    changed.y_home[~half] = 1 - changed.y_home[~half]
    b = W.fit_set(changed, SPEC, half)
    assert np.array_equal(a.coef, b.coef) and a.fitted_on["n_games"] == 30


def test_choose_takes_the_lowest_brier_and_fewer_features_on_a_tie():
    gs = made_set(80, seed=5)
    out = W.choose(gs)
    table = {r["spec"]: r for r in out["table"]}
    assert len(table) == len(M.CANDIDATES) and out["chosen"] in table
    best = min(r["brier"] for r in out["table"])
    assert table[out["chosen"]]["brier"] - best <= W.TIE
    near = [r for r in out["table"] if r["brier"] - best <= W.TIE]
    assert table[out["chosen"]]["n_features"] == min(r["n_features"] for r in near)
    assert np.isnan(out["oof"][out["blocks"][gs.game] == 0]).all()
    assert "Brier" in out["criterion"]
    twin = (M.Spec("b", M.CANDIDATES[0].features, 0.005), M.Spec("a", M.CANDIDATES[0].features, 0.005))
    assert W.choose(gs, twin)["chosen"] == "b"                  # an exact tie: the one named first


def test_forward_by_date_fits_only_on_games_dated_before():
    dev = made_set(60, seed=1)
    target = made_set(12, seed=2, days=[739000 + d for d in (3, 3, 9, 9, 20, 20, 30, 30, 45, 45, 59, 59)])
    p = W.forward_by_date(dev, target, SPEC)
    early = target.day[target.game] < 739008                    # fewer than 8 development games are dated before
    assert np.isnan(p[early]).all() and not np.isnan(p[~early]).any()
    changed = dev.take(np.arange(dev.n_games))
    late = changed.day >= 739030
    changed.y_home[late] = 1 - changed.y_home[late]
    q = W.forward_by_date(changed, target, SPEC)
    before = target.day[target.game] <= 739030
    assert np.array_equal(p[before], q[before], equal_nan=True)
    assert not np.allclose(p[~before], q[~before])
    # a development game of the same date is not read either
    same_day = dev.take(np.arange(dev.n_games))
    hit = same_day.day == 739045
    same_day.y_home[hit] = 1 - same_day.y_home[hit]
    r = W.forward_by_date(same_day, target, SPEC)
    rows45 = target.day[target.game] == 739045
    assert np.array_equal(p[rows45], r[rows45])
