"""One evaluation of a win probability on a set of games: the pass marks PM-1 to PM-3 and the comparisons.

The same function scores the walk-forward inside the development games and the one read of the held-out games, so
the two are side by side and a gap between them is visible. Everything is computed with the game as the unit
(predict.score). Nothing here chooses anything: the marks were written on 4 Dec 2026 before any fit.

PM-1  mean over games of (Brier of WP-1 minus Brier of B1) below 0, the upper end of its 95 % interval below 0
      (both intervals: t and game bootstrap). Reported on all games and on the games with a line; it counts as
      met only when it holds on both, because B1 has no drift in a game without a line.
PM-2  10-bin ECE at most 0.03 overall and 0.05 in the last 240 s, judged at the upper end of the bootstrap interval.
PM-3  0 swings above 0.25 between two rows without a score, turnover or foul, and the last row equals the result,
      on every game.
"""
from __future__ import annotations

import numpy as np

from msu_alpha.predict import baselines as B, market, score as S
from msu_alpha.predict.dataset import GameSet
from msu_alpha.predict.features import LAST_S

ECE_MAX_ALL = 0.03
ECE_MAX_LAST = 0.05


def _diff(a, b) -> dict:
    """Mean over games of a - b with its intervals; `upper` is the larger of the two upper ends."""
    d = np.asarray(a) - np.asarray(b)
    out = S.summarise(d)
    ups = [u for u in (out["t_high"], out["boot_high"]) if u is not None]
    out["upper"] = max(ups) if ups else None
    out["below_zero_at_95"] = bool(ups) and max(ups) < 0
    out["games_needed_for_upper_below_zero"] = S.games_needed(out["sd_between_games"], out["mean"]) \
        if out["mean"] is not None and out["mean"] < 0 else None
    return out


def _ece_mark(p, y, game, n_games, limit) -> dict:
    e = S.ece_boot(p, y, game, n_games)
    e["limit"] = limit
    e["met_at_upper_end"] = e["high"] is not None and e["high"] <= limit
    return e


def evaluate(gs: GameSet, p, games=None, label: str = "") -> dict:
    """gs: the games; p: the probability of WP-1 for every row of gs (NaN = not predicted; terminal rows hold the
    result); games: optional boolean mask over games. -> the numbers of the pass marks and the comparisons."""
    p = np.asarray(p, dtype=float)
    G = gs.n_games
    y = gs.per_row("y_home")
    mu = gs.per_row("expected_margin")
    live = (gs.col("terminal") == 0) & ~np.isnan(p)
    if games is not None:
        live &= np.asarray(games, dtype=bool)[gs.game]
    in_set = np.bincount(gs.game[live], minlength=G) > 0
    g = gs.game[live]
    b0 = B.b0(mu)[live]
    b1 = B.b1(gs.col("margin"), gs.col("seconds_left"), mu)[live]
    pw, yw = p[live], y[live]
    per = {"wp1": S.by_game(pw, yw, g, G), "b0": S.by_game(b0, yw, g, G), "b1": S.by_game(b1, yw, g, G)}
    has_line = ~np.isnan(gs.expected_margin)
    out = {"label": label, "n_games": int(in_set.sum()), "n_rows": int(live.sum()),
           "n_games_with_line": int((in_set & has_line).sum()),
           "n_games_with_extra_period": int((in_set & (gs.n_periods > 2)).sum()),
           "home_win_share": float(gs.y_home[in_set].mean()) if in_set.any() else None}
    for name, d in per.items():
        out[name] = {"brier": S.summarise(d["brier"][in_set]), "log_loss": S.summarise(d["log_loss"][in_set])}

    # PM-1
    pm1 = {"all_games": _diff(per["wp1"]["brier"][in_set], per["b1"]["brier"][in_set]),
           "games_with_line": _diff(per["wp1"]["brier"][in_set & has_line], per["b1"]["brier"][in_set & has_line]),
           "games_without_line": _diff(per["wp1"]["brier"][in_set & ~has_line], per["b1"]["brier"][in_set & ~has_line])}
    pm1["met"] = bool(pm1["all_games"]["below_zero_at_95"] and pm1["games_with_line"]["below_zero_at_95"])
    out["pm1_brier_wp1_minus_b1"] = pm1
    out["brier_wp1_minus_b0"] = {"all_games": _diff(per["wp1"]["brier"][in_set], per["b0"]["brier"][in_set]),
                                 "games_with_line": _diff(per["wp1"]["brier"][in_set & has_line],
                                                          per["b0"]["brier"][in_set & has_line])}
    out["log_loss_wp1_minus_b1"] = _diff(per["wp1"]["log_loss"][in_set], per["b1"]["log_loss"][in_set])

    # PM-2
    last = gs.col("seconds_left")[live] <= LAST_S
    pm2 = {"overall": _ece_mark(pw, yw, g, G, ECE_MAX_ALL),
           "last_240_s": _ece_mark(pw[last], yw[last], g[last], G, ECE_MAX_LAST),
           "b1_overall": S.ece_boot(b1, yw, g, G, n_boot=2000), "b1_last_240_s": S.ece_boot(b1[last], yw[last], g[last], G, n_boot=2000)}
    for k in ("b1_overall", "b1_last_240_s"):
        pm2[k].pop("reliability", None)
    pm2["met"] = bool(pm2["overall"]["met_at_upper_end"] and pm2["last_240_s"]["met_at_upper_end"])
    out["pm2_ece"] = pm2

    # PM-3: every row of the scored games, the terminal row included
    rows = in_set[gs.game] & ~np.isnan(p)
    event = (gs.col("ev_score") + gs.col("ev_turnover") + gs.col("ev_foul"))[rows]
    sw = S.swings(p[rows], gs.game[rows], event, gs.col("terminal")[rows], G)
    term = rows & (gs.col("terminal") > 0)
    wrong_last = np.zeros(G, dtype=bool)
    wrong_last[gs.game[term]] = p[term] != y[term]
    no_last = in_set & (np.bincount(gs.game[term], minlength=G) == 0)
    broke = (sw["all_steps"] > 0)[in_set]
    broke_before = (sw["before_the_last_step"] > 0)[in_set]
    bad = ((sw["all_steps"] > 0) | wrong_last | no_last)[in_set]
    pm3 = {"limit": S.SWING_MAX, "largest_step": sw["largest"],
           "games_with_a_swing": S.share_of_games(broke),
           "games_with_a_swing_before_the_last_step": S.share_of_games(broke_before),
           "swings": int(sw["all_steps"][in_set].sum()),
           "swings_before_the_last_step": int(sw["before_the_last_step"][in_set].sum()),
           "games_whose_last_row_is_not_the_result": int((wrong_last | no_last)[in_set].sum()),
           "games_failing": S.share_of_games(bad),
           "upper_bound_if_zero": S.zero_failure_bound(int(in_set.sum())) if not bad.any() else None}
    pm3["met"] = bool(in_set.any() and not bad.any())
    out["pm3_swings"] = pm3

    # comparator: the source's own win probability on the same rows (never a feature)
    src = gs.col("source_wp")[live]
    ok = ~np.isnan(src)
    if ok.any():
        ps = S.by_game(src[ok], yw[ok], g[ok], G)
        pm = S.by_game(pw[ok], yw[ok], g[ok], G)
        both = ps["rows"] > 0
        e = S.ece_boot(src[ok], yw[ok], g[ok], G, n_boot=2000)
        e.pop("reliability", None)
        out["source_win_probability"] = {"n_games": int(both.sum()), "n_rows": int(ok.sum()),
                                         "brier": S.summarise(ps["brier"][both]),
                                         "brier_wp1_minus_source": _diff(pm["brier"][both], ps["brier"][both]),
                                         "ece": e}
    else:
        out["source_win_probability"] = {"n_games": 0, "n_rows": 0}

    out["market"] = market_part(gs, p, in_set)
    return out


def market_part(gs: GameSet, p, in_set) -> dict:
    """The closing line against results and against the model at the first row. No edge is claimed here: the
    model reads the closing line, so the two are not independent, and R-PR-08 asks 200 priced events first."""
    G = gs.n_games
    has_line = ~np.isnan(gs.expected_margin) & in_set
    first = np.zeros(G, dtype=int)
    seen = np.zeros(G, dtype=bool)
    for i, gi in enumerate(gs.game):                       # rows are in game order: the first row is the tip
        if not seen[gi]:
            seen[gi], first[gi] = True, i
    p_line = B.b0(gs.expected_margin)
    p_tip = np.asarray(p, dtype=float)[first]
    n = int(has_line.sum())
    out = {"priced_games_closing_line": n, "min_priced_events_for_an_edge_claim": market.MIN_PRICED_EVENTS,
           "edge_claim": "none", "sigma_margin": market.SIGMA_MARGIN, "sigma_source": market.SIGMA_SOURCE}
    if n:
        y = gs.y_home
        out["closing_line_brier"] = S.summarise(S.brier_rows(p_line[has_line], y[has_line]))
        out["closing_line_log_loss"] = S.summarise(S.logloss_rows(p_line[has_line], y[has_line]))
        e = S.ece_boot(p_line[has_line], y[has_line], np.arange(n), n, n_boot=2000)
        out["closing_line_ece"] = {k: e[k] for k in ("ece", "low", "high", "rows")}
        fav = np.abs(gs.expected_margin[has_line])
        won = np.where(gs.expected_margin[has_line] > 0, y[has_line], 1 - y[has_line])[fav > 0]
        out["favourite_won"] = S.share_of_games(won > 0)
        ok = has_line & ~np.isnan(p_tip)
        out["model_at_tip_minus_closing_line"] = S.summarise((p_tip - p_line)[ok])
        out["mean_abs_model_at_tip_minus_closing_line"] = float(np.mean(np.abs(p_tip - p_line)[ok])) if ok.any() else None
    ml = has_line & ~np.isnan(gs.p_moneyline)
    out["priced_games_moneyline"] = int(ml.sum())
    if ml.any():
        out["moneyline_minus_spread_probability"] = S.summarise((gs.p_moneyline - p_line)[ml])
        out["mean_abs_moneyline_minus_spread_probability"] = float(np.mean(np.abs(gs.p_moneyline - p_line)[ml]))
        out["moneyline_brier"] = S.summarise(S.brier_rows(gs.p_moneyline[ml], gs.y_home[ml]))
    opened = has_line & ~np.isnan(gs.spread_open)
    out["games_with_opening_spread"] = int(opened.sum())
    if opened.any():
        move = -(gs.expected_margin + gs.spread_open)[opened]         # closing spread minus opening spread
        out["mean_abs_line_move_points"] = float(np.mean(np.abs(move)))
    return out
