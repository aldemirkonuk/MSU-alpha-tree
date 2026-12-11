"""Model family WP-1: in-game win probability as a logistic model on a few features of the game state.

P(home wins) = expit(x . beta). numpy and scipy only. No intercept and every state feature changes sign when the
two sides are swapped, so a game and its mirror give p and 1 - p. The one term that is not symmetric is the
home-site term of a game without a line: there the line cannot carry the home advantage.

With t = share of regulation left (seconds left / 2400; in an extra period: seconds left in it / 2400) and
r = sqrt(t + c), the features a spec may name are:

  margin_r        margin / r                       the lead, worth more as time runs out
  line_r          expected margin x t / r          the part of the closing line still to come
  poss_r          side with the ball / r           +1 home, -1 away, 0 nobody
  bonus_r         bonus level difference / r       0, 1 (one-and-one), 2 (double bonus), home minus away
  timeouts_r      timeouts left, home minus away / r
  margin          margin / 10                      lets the time shape of the lead differ from 1 / r
  line            expected margin / 10             lets the weight of the line differ from t / r
  home_noline_r   home site and no line x t / r    the home advantage a missing line cannot carry
  home_noline     home site and no line

c is a constant of the spec; it keeps 1 / r finite near the end. The expected margin of a game without a line is 0.

A terminal row (the game is over) is never a model output: its probability is the result (PM-3, last row).

Fit: Newton steps on the log likelihood with a very small ridge (numerical only, not tuned). The covariance of
beta is the sandwich form with games as clusters, so the band of a probability counts a game once, not its rows.
The band is the 95 % interval of the parameter uncertainty only: it is not a prediction interval.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field

import numpy as np
from scipy.special import expit

from msu_alpha.predict.features import REGULATION_S

FAMILY = "WP-1"
RIDGE = 1e-8                                   # per row; keeps the Newton step defined, far too small to shrink
Z95 = 1.959963984540054
FEATURES = ("margin_r", "line_r", "poss_r", "bonus_r", "timeouts_r", "margin", "line", "home_noline_r",
            "home_noline")


@dataclass(frozen=True)
class Spec:
    name: str
    features: tuple
    c: float

    def __post_init__(self):
        unknown = [f for f in self.features if f not in FEATURES]
        if unknown:
            raise ValueError(f"unknown features: {unknown}")
        if not self.c > 0:
            raise ValueError("c must be above 0")


@dataclass
class Model:
    spec: Spec
    coef: np.ndarray
    cov: np.ndarray
    fitted_on: dict = field(default_factory=dict)
    family: str = FAMILY

    @property
    def version(self) -> str:
        body = json.dumps({"family": self.family, "spec": asdict(self.spec),
                           "coef": [round(float(b), 10) for b in self.coef]}, sort_keys=True)
        return "wp1-" + hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]

    def to_json(self) -> dict:
        return {"family": self.family, "version": self.version, "spec": asdict(self.spec),
                "coef": {f: float(b) for f, b in zip(self.spec.features, self.coef)},
                "cov": [[float(v) for v in row] for row in self.cov], "fitted_on": self.fitted_on}

    @classmethod
    def from_json(cls, d: dict) -> "Model":
        spec = Spec(d["spec"]["name"], tuple(d["spec"]["features"]), float(d["spec"]["c"]))
        m = cls(spec, np.array([d["coef"][f] for f in spec.features], dtype=float),
                np.array(d["cov"], dtype=float), dict(d.get("fitted_on") or {}), d.get("family", FAMILY))
        if d.get("version") and d["version"] != m.version:
            raise ValueError("the stored version does not belong to the stored coefficients")
        return m


def design(spec: Spec, margin, seconds_left, poss, bonus, timeouts, expected_margin, home_site) -> np.ndarray:
    """The feature matrix of a spec. expected_margin: NaN where the game has no line. All inputs one value per row."""
    m = np.asarray(margin, dtype=float)
    t = np.asarray(seconds_left, dtype=float) / REGULATION_S
    r = np.sqrt(t + spec.c)
    mu = np.asarray(expected_margin, dtype=float)
    no_line = np.isnan(mu).astype(float)
    mu = np.nan_to_num(mu)
    site = np.asarray(home_site, dtype=float)
    cols = {"margin_r": lambda: m / r, "line_r": lambda: mu * t / r,
            "poss_r": lambda: np.asarray(poss, dtype=float) / r,
            "bonus_r": lambda: np.asarray(bonus, dtype=float) / r,
            "timeouts_r": lambda: np.asarray(timeouts, dtype=float) / r,
            "margin": lambda: m / 10.0, "line": lambda: mu / 10.0,
            "home_noline_r": lambda: no_line * site * t / r, "home_noline": lambda: no_line * site}
    return np.column_stack([cols[f]() for f in spec.features])


def fit_logistic(X: np.ndarray, y: np.ndarray, groups: np.ndarray, ridge: float = RIDGE, max_iter: int = 60,
                 tol: float = 1e-10) -> tuple:
    """-> (beta, covariance with `groups` as clusters, iterations). y in {0, 1}; one row of X per y."""
    n, k = X.shape
    if n == 0:
        raise ValueError("no rows to fit")
    beta = np.zeros(k)
    lam = ridge * n
    for it in range(1, max_iter + 1):
        p = expit(X @ beta)
        w = np.maximum(p * (1 - p), 1e-12)
        grad = X.T @ (y - p) - lam * beta
        H = (X * w[:, None]).T @ X + lam * np.eye(k)
        step = np.linalg.solve(H, grad)
        # halve the step until the penalised log likelihood does not fall (it never needs more than a few halvings)
        ll0 = _loglik(X, y, beta, lam)
        scale = 1.0
        while scale > 1e-6 and _loglik(X, y, beta + scale * step, lam) < ll0 - 1e-12:
            scale /= 2
        beta = beta + scale * step
        if np.max(np.abs(scale * step)) < tol:
            break
    p = expit(X @ beta)
    w = np.maximum(p * (1 - p), 1e-12)
    H = (X * w[:, None]).T @ X + lam * np.eye(k)
    Hi = np.linalg.inv(H)
    _, inv = np.unique(np.asarray(groups), return_inverse=True)
    S = np.zeros((inv.max() + 1, k))
    np.add.at(S, inv, X * (y - p)[:, None])
    return beta, Hi @ (S.T @ S) @ Hi, it


def _loglik(X, y, beta, lam) -> float:
    eta = X @ beta
    return float(np.sum(y * eta - np.logaddexp(0.0, eta)) - 0.5 * lam * beta @ beta)


def predict(model: Model, X: np.ndarray, terminal=None, margin=None) -> tuple:
    """-> (probability, band low, band high). A terminal row gets the result itself: 1, 0, or 0.5 on a tie."""
    eta = X @ model.coef
    se = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", X, model.cov, X), 0.0))
    p, lo, hi = expit(eta), expit(eta - Z95 * se), expit(eta + Z95 * se)
    if terminal is not None:
        over = np.asarray(terminal, dtype=float) > 0
        m = np.asarray(margin, dtype=float)
        res = np.where(m > 0, 1.0, np.where(m < 0, 0.0, 0.5))
        p, lo, hi = np.where(over, res, p), np.where(over, res, lo), np.where(over, res, hi)
    return p, lo, hi


# The candidate specs of family WP-1, written before any fit (4 Dec 2026). The walk-forward inside the
# development games picks one of them (predict.walkforward.choose); nothing else about the model is chosen.
_F1 = ("margin_r", "line_r", "poss_r", "home_noline_r")
_F2 = _F1 + ("bonus_r", "timeouts_r")
_F3 = _F2 + ("margin", "line", "home_noline")
_C = (0.005, 0.0125, 0.025)
CANDIDATES = tuple(Spec(f"{name}-c{c}", feats, c) for name, feats in (("F1", _F1), ("F2", _F2), ("F3", _F3))
                   for c in _C)
