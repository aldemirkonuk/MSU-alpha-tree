"""Walk-forward by date: a game is only ever predicted by a fit on games dated before it.

Used twice. Inside the development games it picks the spec of family WP-1 (the only model choice of slice E4).
On held-out games it gives the second number of the plan: each held-out game scored by the fit on the
development games dated before it.

Blocks. The games are put in date order and cut into blocks of about equal size; games of one date stay in one
block. Block 0 is only ever fitted on. Block j is predicted by the fit on blocks 0 .. j-1.
The plan of 4 Dec named 8 games for the first fit; that was written for 23 development games. With more games
the first block is one block of the ten, and never fewer than 8 games.
"""
from __future__ import annotations

import numpy as np

from msu_alpha.predict import model as M, score as S
from msu_alpha.predict.dataset import GameSet

BLOCKS = 10
MIN_FIRST_FIT = 8
TIE = 1e-5                      # two specs closer than this in mean Brier per game count as tied: fewer features win


def design_of(gs: GameSet, spec: M.Spec) -> np.ndarray:
    return M.design(spec, gs.col("margin"), gs.col("seconds_left"), gs.col("poss"), gs.col("bonus"),
                    gs.col("timeouts"), gs.per_row("expected_margin"), gs.per_row("home_site"))


def scored_rows(gs: GameSet) -> np.ndarray:
    """Rows a model is fitted on and scored on: every row but the terminal one (the game is over there)."""
    return gs.col("terminal") == 0


def fit_set(gs: GameSet, spec: M.Spec, games=None, note: dict | None = None) -> M.Model:
    """One fit of a spec on the given games (a boolean mask over games; all games when left out)."""
    rows = scored_rows(gs)
    if games is not None:
        rows &= np.asarray(games, dtype=bool)[gs.game]
    X = design_of(gs, spec)[rows]
    y = gs.per_row("y_home")[rows]
    beta, cov, it = M.fit_logistic(X, y, gs.game[rows])
    used = np.unique(gs.game[rows])
    fitted_on = {"set": gs.which, "n_games": int(len(used)), "n_rows": int(rows.sum()), "iterations": int(it),
                 "first_day": int(gs.day[used].min()), "last_day": int(gs.day[used].max()), **(note or {})}
    return M.Model(spec, beta, cov, fitted_on)


def apply(model: M.Model, gs: GameSet) -> tuple:
    """(probability, band low, band high) for every row of the set; a terminal row gets the result."""
    return M.predict(model, design_of(gs, model.spec), gs.col("terminal"), gs.col("margin"))


def date_blocks(day, k: int = BLOCKS, min_first: int = MIN_FIRST_FIT) -> np.ndarray:
    """Block number of each game. Games of one date share a block; block 0 holds at least min_first games."""
    day = np.asarray(day)
    n = len(day)
    order = np.argsort(day, kind="stable")
    block = np.zeros(n, dtype=int)
    if n == 0:
        return block
    k = max(1, min(k, n // max(min_first, 1))) if n >= 2 * min_first else 1
    size = n / k
    b, sorted_days = 0, day[order]
    for pos, i in enumerate(order):
        want = min(int(pos / size), k - 1)
        if want > b and sorted_days[pos] != sorted_days[pos - 1]:        # a new block starts only on a new date
            b = want
        block[i] = b
    return block


def out_of_fold(gs: GameSet, spec: M.Spec, block: np.ndarray) -> np.ndarray:
    """Probability of every row from the fit on the blocks before its game's block. NaN for block 0."""
    p = np.full(len(gs.rows), np.nan)
    X = design_of(gs, spec)
    for j in range(1, int(block.max()) + 1):
        m = fit_set(gs, spec, block < j)
        rows = (block[gs.game] == j)
        p[rows] = M.predict(m, X[rows], gs.col("terminal")[rows], gs.col("margin")[rows])[0]
    return p


def choose(gs: GameSet, candidates=M.CANDIDATES, k: int = BLOCKS) -> dict:
    """Walk-forward inside one set for every candidate spec. The spec with the lowest mean Brier score per game
    wins; within TIE the one with fewer features, then the one named first. -> table, chosen name, the blocks."""
    block = date_blocks(gs.day, k)
    rows = scored_rows(gs) & (block[gs.game] > 0)
    y = gs.per_row("y_home")
    table, oof = [], {}
    for spec in candidates:
        p = out_of_fold(gs, spec, block)
        per = S.by_game(p[rows], y[rows], gs.game[rows], gs.n_games)
        scored = per["rows"] > 0
        table.append({"spec": spec.name, "n_features": len(spec.features), "c": spec.c,
                      "n_games_scored": int(scored.sum()), "brier": float(np.nanmean(per["brier"][scored])),
                      "log_loss": float(np.nanmean(per["log_loss"][scored]))})
        oof[spec.name] = p
    best = min(r["brier"] for r in table)
    tied = [r for r in table if r["brier"] - best <= TIE]
    pick = min(tied, key=lambda r: (r["n_features"], [c.name for c in candidates].index(r["spec"])))
    return {"table": table, "chosen": pick["spec"], "blocks": block, "oof": oof[pick["spec"]],
            "n_blocks": int(block.max()) + 1, "criterion": "lowest mean Brier score per game, walk-forward by date"}


def forward_by_date(dev: GameSet, target: GameSet, spec: M.Spec, min_games: int = MIN_FIRST_FIT) -> np.ndarray:
    """Probability of every row of `target` from the fit on the games of `dev` dated before the row's game.
    NaN where fewer than min_games development games are dated before it. One fit per date of `target`."""
    p = np.full(len(target.rows), np.nan)
    X = design_of(target, spec)
    for d in np.unique(target.day):
        before = dev.day < d
        if before.sum() < min_games:
            continue
        m = fit_set(dev, spec, before)
        rows = target.day[target.game] == d
        p[rows] = M.predict(m, X[rows], target.col("terminal")[rows], target.col("margin")[rows])[0]
    return p
