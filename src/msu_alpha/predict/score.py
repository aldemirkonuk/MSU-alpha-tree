"""Scores of a probability with the game as the sampling unit (docs/build/STREAM_E.md, section 3).

A score is computed per game first (the mean over the rows of the game), then summarised over games:
a mean over games gets a t interval and a game bootstrap (10,000 resamples, seed 20261203); a share of games gets
the exact (Clopper-Pearson) interval; a count of 0 failures in n games gets the bound 1 - 0.05^(1/n).
The 10-bin ECE is not a mean over games: it is computed on the pooled rows and its interval is a game bootstrap
(whole games are drawn, with all their rows).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

BOOT_N = 10_000
BOOT_SEED = 20261203
LEVEL = 0.95
ECE_BINS = 10
SWING_MAX = 0.25                 # R-PR-11: no swing above this without a score, a turnover or a foul
EPS = 1e-12


# ------------------------------------------------------------------------------------------------ per game
def by_game_mean(values, game, n_games: int) -> np.ndarray:
    """Mean of a per-row value inside each game. NaN for a game without a row."""
    values, game = np.asarray(values, dtype=float), np.asarray(game, dtype=int)
    s = np.bincount(game, weights=values, minlength=n_games)
    n = np.bincount(game, minlength=n_games)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, s / n, np.nan)


def brier_rows(p, y) -> np.ndarray:
    return (np.asarray(p, dtype=float) - np.asarray(y, dtype=float)) ** 2


def logloss_rows(p, y) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    y = np.asarray(y, dtype=float)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def by_game(predictions, outcomes, game=None, n_games=None) -> dict:
    """Brier score and log loss per game. predictions, outcomes: one value per row; game: the game of each row
    (all rows are one game when left out). -> {"brier": (G,), "log_loss": (G,), "rows": (G,)}"""
    p = np.asarray(predictions, dtype=float)
    game = np.zeros(len(p), dtype=int) if game is None else np.asarray(game, dtype=int)
    n_games = int(game.max()) + 1 if n_games is None and len(game) else (n_games or 0)
    return {"brier": by_game_mean(brier_rows(p, outcomes), game, n_games),
            "log_loss": by_game_mean(logloss_rows(p, outcomes), game, n_games),
            "rows": np.bincount(game, minlength=n_games)}


# ------------------------------------------------------------------------------------------------ intervals
def mean_t(x, level: float = LEVEL) -> dict:
    """Mean over games with its t interval. NaN games are left out and counted."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "low": None, "high": None}
    m = float(x.mean())
    if n == 1:
        return {"n": 1, "mean": m, "sd": None, "low": None, "high": None}
    sd = float(x.std(ddof=1))
    h = float(stats.t.ppf(0.5 + level / 2, n - 1)) * sd / math.sqrt(n)
    return {"n": n, "mean": m, "sd": sd, "low": m - h, "high": m + h}


def boot_weights(n_games: int, n_boot: int = BOOT_N, seed: int = BOOT_SEED, chunk: int = 500):
    """Yields (chunk, n_games) arrays: how often each game is drawn in each resample of n_games games."""
    rng = np.random.default_rng(seed)
    left = n_boot
    while left > 0:
        b = min(chunk, left)
        yield rng.multinomial(n_games, np.full(n_games, 1.0 / n_games), size=b).astype(float)
        left -= b


def mean_boot(x, level: float = LEVEL, n_boot: int = BOOT_N, seed: int = BOOT_SEED) -> dict:
    """Percentile interval of the mean over games from the game bootstrap."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 2:
        return {"n": n, "low": None, "high": None, "resamples": 0}
    means = np.concatenate([w @ x / n for w in boot_weights(n, n_boot, seed)])
    a = (1 - level) / 2
    return {"n": n, "low": float(np.quantile(means, a)), "high": float(np.quantile(means, 1 - a)),
            "resamples": n_boot}


def summarise(x) -> dict:
    """Mean over games with both intervals of section 3."""
    t, b = mean_t(x), mean_boot(x)
    return {"n_games": t["n"], "mean": t["mean"], "sd_between_games": t["sd"], "t_low": t["low"], "t_high": t["high"],
            "boot_low": b["low"], "boot_high": b["high"]}


def games_needed(sd: float | None, distance: float | None) -> int | None:
    """n = (1.96 s / d)^2: games needed for a mean whose spread between games is s to sit d away from a limit."""
    if sd is None or distance is None or distance == 0:
        return None
    return int(math.ceil((1.959963984540054 * sd / abs(distance)) ** 2))


def clopper_pearson(k: int, n: int, level: float = LEVEL) -> tuple:
    """Exact two-sided interval of a share of games."""
    if n == 0:
        return (None, None)
    a = 1 - level
    lo = 0.0 if k == 0 else float(stats.beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1 - a / 2, k + 1, n - k))
    return lo, hi


def zero_failure_bound(n: int, level: float = LEVEL) -> float | None:
    """Upper bound of the failure rate per game after 0 failures in n games: 1 - (1 - level)^(1/n)."""
    return None if n <= 0 else 1 - (1 - level) ** (1 / n)


# ------------------------------------------------------------------------------------------------------ ECE
def ece_tables(p, y, game, n_games: int, bins: int = ECE_BINS) -> np.ndarray:
    """Per game and bin: rows, sum of p, sum of y. Shape (G, bins, 3). Bins have equal width on [0, 1]."""
    p = np.asarray(p, dtype=float)
    b = np.minimum((p * bins).astype(int), bins - 1)
    flat = np.asarray(game, dtype=int) * bins + b
    out = np.zeros((n_games * bins, 3))
    out[:, 0] = np.bincount(flat, minlength=n_games * bins)
    out[:, 1] = np.bincount(flat, weights=p, minlength=n_games * bins)
    out[:, 2] = np.bincount(flat, weights=np.asarray(y, dtype=float), minlength=n_games * bins)
    return out.reshape(n_games, bins, 3)


def _ece_from_sums(sums: np.ndarray) -> np.ndarray:
    """sums: (..., bins, 3) -> ECE = sum over bins of (rows / all rows) x |mean p - mean y|."""
    n = sums[..., 0]
    total = n.sum(axis=-1)
    gap = np.abs(sums[..., 1] - sums[..., 2])            # n_b x |mean p - mean y| = |sum p - sum y|
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(total > 0, gap.sum(axis=-1) / total, np.nan)


def ece(p, y, bins: int = ECE_BINS) -> float:
    t = ece_tables(p, y, np.zeros(len(np.asarray(p)), dtype=int), 1, bins)
    return float(_ece_from_sums(t[0]))


def ece_boot(p, y, game, n_games: int, bins: int = ECE_BINS, level: float = LEVEL, n_boot: int = BOOT_N,
             seed: int = BOOT_SEED) -> dict:
    """ECE of the pooled rows with the percentile interval of a game bootstrap, and the reliability table."""
    t = ece_tables(p, y, game, n_games, bins)
    pooled = t.sum(axis=0)
    out = {"ece": float(_ece_from_sums(pooled)), "rows": int(pooled[:, 0].sum()), "n_games": int(n_games),
           "bins": bins, "low": None, "high": None, "resamples": 0}
    with np.errstate(invalid="ignore", divide="ignore"):
        out["reliability"] = [{"bin": i, "rows": int(r[0]), "mean_p": None if r[0] == 0 else float(r[1] / r[0]),
                               "share_home_won": None if r[0] == 0 else float(r[2] / r[0])}
                              for i, r in enumerate(pooled)]
    if n_games >= 2:
        flat = t.reshape(n_games, bins * 3)
        vals = np.concatenate([_ece_from_sums((w @ flat).reshape(-1, bins, 3)) for w in boot_weights(n_games, n_boot, seed)])
        a = (1 - level) / 2
        out.update(low=float(np.nanquantile(vals, a)), high=float(np.nanquantile(vals, 1 - a)), resamples=n_boot)
    return out


# --------------------------------------------------------------------------------------------- the swing rule
def swings(p, game, event, terminal, n_games: int, limit: float = SWING_MAX) -> dict:
    """R-PR-11 / PM-3 on the rows of each game, in game order.

    A swing is |p of a row - p of the row before it| in the same game. It breaks the rule when it is above `limit`
    and the later row saw no score, no turnover and no foul since the row before (`event` of the later row is 0).
    -> per game: breaks in all steps, and breaks in the steps that do not end on the terminal row."""
    p, game = np.asarray(p, dtype=float), np.asarray(game, dtype=int)
    same = game[1:] == game[:-1]
    big = (np.abs(np.diff(p)) > limit) & same & (np.asarray(event)[1:] == 0)
    last = np.asarray(terminal)[1:] > 0
    return {"all_steps": np.bincount(game[1:][big], minlength=n_games),
            "before_the_last_step": np.bincount(game[1:][big & ~last], minlength=n_games),
            "largest": float(np.max(np.abs(np.diff(p))[same], initial=0.0))}


def share_of_games(flags) -> dict:
    """A share of games with its exact interval. flags: one boolean per game."""
    flags = np.asarray(flags, dtype=bool)
    k, n = int(flags.sum()), int(len(flags))
    lo, hi = clopper_pearson(k, n)
    return {"games": k, "n_games": n, "share": None if n == 0 else k / n, "exact_low": lo, "exact_high": hi}
