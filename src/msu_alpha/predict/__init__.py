"""In-game win probability of the play-by-play product (stream E, slice E4).

Plan: docs/build/STREAM_E.md, slice E4. Requirements: R-PR-03, R-PR-04, R-PR-05a, R-PR-08, R-PR-11, R-PR-16.

What other slices call:
  win_probability(session, game_id, model_version) -> rows (period, clock, probability, band, model version)
  score.by_game(predictions, outcomes)             -> Brier score and log loss per game

A row says `status`: "accepted" only when the card of the model says so. The report (slice E5) shows a
probability that is not accepted as unknown (open point 6 of the plan).
"""
from __future__ import annotations

from msu_alpha.predict import card as _card, features as _features, model as _model, score  # noqa: F401

LOOKUP = "lookup"
BAND_KIND = "parameter_95"


def _game_table(session, table: str, game_id: str, columns: str) -> list:
    key = session.bound.get((table, game_id))
    if key is None:
        raise LookupError(f"the session does not hold {table} of this game")
    path = str(session.lake.part_path(table, key, game_id))
    cur = session.con.execute(f"SELECT {columns} FROM read_parquet(?)", [path])
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def _line_of(game_id: str):
    """Expected home margin of a game from the held lines files; None when the game has no line."""
    from msu_alpha.lake import held
    from msu_alpha.predict import market

    for cbbd_id, rec in held.load_records().items():
        if str(rec.get("sourceId")) == str(game_id):
            ln = market.closing_lines().get(cbbd_id)
            return None if ln is None else market.spread_to_margin(ln["spread"])
    return None


def win_probability(session, game_id: str, model_version: str, expected_margin=LOOKUP, models_root=None) -> list:
    """The win probability of one game of a lake session on the 30 s grid.

    expected_margin: the pre-game expected home margin in points (minus the closing home spread), None for a game
    without a line, or LOOKUP to read the held lines files.
    -> rows in game order: game_id, period, clock_s, seconds_left, probability (home side), band_low, band_high,
       band_kind, terminal, model_version, family, status."""
    import numpy as np

    model, card = _card.load(model_version, models_root)
    segs = _game_table(session, "state_segments", game_id,
                       "dimension, dim_key, value, from_period, from_gc_ds, from_order")
    trans = _game_table(session, "state_transitions", game_id, "ttype, period, game_clock_ds, order_index, changes")
    trans.sort(key=lambda t: (t["period"], -t["game_clock_ds"], t["order_index"]))
    game = session.sql("SELECT neutral_site FROM b_games WHERE game_id = $g", {"g": game_id})
    if not game:
        raise LookupError("the session does not hold this game")
    if expected_margin == LOOKUP:
        expected_margin = _line_of(game_id)
    grid = _features.game_grid(segs, trans)
    n = len(grid)
    mu = np.full(n, np.nan if expected_margin is None else float(expected_margin))
    site = np.full(n, 0.0 if game[0]["neutral_site"] else 1.0)
    col = lambda name: _features.column(grid, name)                                    # noqa: E731
    X = _model.design(model.spec, col("margin"), col("seconds_left"), col("poss"), col("bonus"), col("timeouts"),
                      mu, site)
    p, lo, hi = _model.predict(model, X, col("terminal"), col("margin"))
    return [{"game_id": game_id, "period": int(r[0]), "clock_s": float(r[1]), "seconds_left": float(r[2]),
             "probability": float(p[i]), "band_low": float(lo[i]), "band_high": float(hi[i]),
             "band_kind": BAND_KIND, "terminal": bool(r[4]), "model_version": model.version,
             "family": model.family, "status": card.get("status", "not accepted")}
            for i, r in enumerate(grid)]
