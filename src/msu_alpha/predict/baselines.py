"""The two baselines of slice E4. Nothing in this file is fitted.

B0: the pre-game probability held all game. With a closing line it is Phi(expected margin / sigma); without a line
    it is 0.5.
B1: a random walk of the margin. The margin still to come is normal with mean (expected margin x share of
    regulation left) and variance (sigma^2 x share of regulation left); the closing line is the drift and sigma is
    the published number of predict.market. Without a line the drift is 0.
    P(home wins) = Phi((margin now + drift left) / (sigma x sqrt(share left))).
    In an extra period the drift left and the variance left are those of the seconds left in that period.
    At a reading with no time left the game goes on only when it is tied: the probability is then 0.5.
"""
from __future__ import annotations

import numpy as np
from scipy.special import ndtr

from msu_alpha.predict.features import REGULATION_S
from msu_alpha.predict.market import SIGMA_MARGIN


def b0(expected_margin, n_rows: int | None = None, sigma: float = SIGMA_MARGIN) -> np.ndarray:
    """expected_margin: one number per row, NaN where the game has no line."""
    mu = np.asarray(expected_margin, dtype=float)
    if n_rows is not None:
        mu = np.full(n_rows, float(mu))
    return np.where(np.isnan(mu), 0.5, ndtr(np.nan_to_num(mu) / sigma))


def b1(margin, seconds_left, expected_margin, sigma: float = SIGMA_MARGIN) -> np.ndarray:
    m = np.asarray(margin, dtype=float)
    tau = np.asarray(seconds_left, dtype=float) / REGULATION_S
    mu = np.nan_to_num(np.asarray(expected_margin, dtype=float))
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (m + mu * tau) / (sigma * np.sqrt(tau))
    p = ndtr(z)
    return np.where(tau > 0, p, np.where(m > 0, 1.0, np.where(m < 0, 0.0, 0.5)))
