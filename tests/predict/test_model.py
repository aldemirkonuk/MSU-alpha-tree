"""Model family WP-1 (src/msu_alpha/predict/model.py)."""
from __future__ import annotations

import ast
import inspect

import numpy as np
import pytest
from scipy.special import expit

from msu_alpha.predict import model as M

NAN = float("nan")
SPEC = M.Spec("t", ("margin_r", "line_r", "poss_r", "home_noline_r"), 0.0125)
FULL = M.Spec("full", M.FEATURES, 0.0125)


def rows(n=4000, seed=3):
    rng = np.random.default_rng(seed)
    return {"margin": rng.integers(-20, 21, n).astype(float), "seconds_left": rng.choice(np.arange(30, 2401, 30), n).astype(float),
            "poss": rng.choice([-1.0, 0.0, 1.0], n), "bonus": rng.choice([-2.0, -1.0, 0.0, 1.0, 2.0], n),
            "timeouts": rng.integers(-3, 4, n).astype(float),
            "expected_margin": np.where(rng.random(n) < 0.15, NAN, rng.normal(0, 8, n)),
            "home_site": (rng.random(n) < 0.85).astype(float)}


def X_of(spec, r):
    return M.design(spec, r["margin"], r["seconds_left"], r["poss"], r["bonus"], r["timeouts"], r["expected_margin"], r["home_site"])


def test_the_features_are_what_the_module_says():
    r = {"margin": [6.0], "seconds_left": [600.0], "poss": [-1.0], "bonus": [2.0], "timeouts": [1.0], "expected_margin": [4.0], "home_site": [1.0]}
    t, c = 0.25, 0.0125
    root = (t + c) ** 0.5
    x = dict(zip(M.FEATURES, X_of(FULL, r)[0]))
    assert x["margin_r"] == pytest.approx(6 / root) and x["line_r"] == pytest.approx(4 * t / root)
    assert x["poss_r"] == pytest.approx(-1 / root) and x["bonus_r"] == pytest.approx(2 / root)
    assert x["timeouts_r"] == pytest.approx(1 / root) and x["margin"] == pytest.approx(0.6) and x["line"] == pytest.approx(0.4)
    assert x["home_noline_r"] == 0 and x["home_noline"] == 0             # the game has a line
    r2 = dict(r, expected_margin=[NAN])
    x2 = dict(zip(M.FEATURES, X_of(FULL, r2)[0]))
    assert x2["line_r"] == 0 and x2["line"] == 0 and x2["home_noline"] == 1 and x2["home_noline_r"] == pytest.approx(t / root)
    x3 = dict(zip(M.FEATURES, X_of(FULL, dict(r2, home_site=[0.0]))[0]))
    assert x3["home_noline"] == 0 and x3["home_noline_r"] == 0           # a neutral site has no home term


def test_a_spec_names_known_features_and_a_positive_c():
    with pytest.raises(ValueError):
        M.Spec("x", ("margin_r", "team_name"), 0.01)
    with pytest.raises(ValueError):
        M.Spec("x", ("margin_r",), 0.0)


def test_no_feature_reads_an_identity_or_a_result():
    args = inspect.signature(M.design).parameters
    assert list(args) == ["spec", "margin", "seconds_left", "poss", "bonus", "timeouts", "expected_margin", "home_site"]
    src = inspect.getsource(M)
    for word in ("team_id", "player", "source_wp", "homeWinProbability", "y_home"):
        assert word not in src


def test_the_fit_finds_the_coefficients_that_made_the_data():
    r = rows(60000, 11)
    X = X_of(SPEC, r)
    beta = np.array([0.28, 0.21, 0.35, 0.9])
    y = (np.random.default_rng(5).random(len(X)) < expit(X @ beta)).astype(float)
    games = np.arange(len(X)) // 80
    got, cov, it = M.fit_logistic(X, y, games)
    se = np.sqrt(np.diag(cov))
    assert it < 30 and np.all(np.abs(got - beta) < 4 * se) and np.all(se < 0.1)
    assert np.allclose(cov, cov.T) and np.all(np.linalg.eigvalsh(cov) > 0)
    # the fit is the top of the log likelihood: its gradient is zero
    p = expit(X @ got)
    assert np.max(np.abs(X.T @ (y - p) - M.RIDGE * len(X) * got)) < 1e-6


def test_rows_of_one_game_count_once_in_the_covariance():
    r = rows(3000, 2)
    X = np.repeat(X_of(SPEC, r), 20, axis=0)               # every row twenty times: no new information
    y = np.repeat((np.random.default_rng(1).random(3000) < 0.5).astype(float), 20)
    _, cov_rows, _ = M.fit_logistic(X, y, np.arange(len(X)))
    _, cov_games, _ = M.fit_logistic(X, y, np.repeat(np.arange(3000), 20))
    assert np.all(np.diag(cov_games) > 5 * np.diag(cov_rows))


def test_a_fit_without_rows_is_an_error():
    with pytest.raises(ValueError):
        M.fit_logistic(np.zeros((0, 2)), np.zeros(0), np.zeros(0))


def model_of(spec=SPEC, coef=(0.3, 0.2, 0.4, 1.0)):
    k = len(spec.features)
    return M.Model(spec, np.array(coef[:k], dtype=float), np.eye(k) * 1e-4, {"n_games": 10})


def test_a_game_and_its_mirror_give_p_and_one_minus_p_when_there_is_a_line():
    r = rows(500, 9)
    r["expected_margin"] = np.nan_to_num(r["expected_margin"], nan=3.0)
    m = model_of(M.Spec("sym", ("margin_r", "line_r", "poss_r", "bonus_r", "timeouts_r", "margin", "line", "home_noline_r", "home_noline"), 0.005),
                 (0.3, 0.2, 0.4, 0.1, 0.05, 0.2, 0.1, 1.0, 0.5))
    p = M.predict(m, X_of(m.spec, r))[0]
    swapped = dict(r, margin=-r["margin"], poss=-r["poss"], bonus=-r["bonus"], timeouts=-r["timeouts"], expected_margin=-r["expected_margin"])
    q = M.predict(m, X_of(m.spec, swapped))[0]
    assert np.allclose(p + q, 1.0)


def test_a_terminal_row_is_the_result_and_never_a_model_output():
    m = model_of()
    r = {"margin": [5.0, -2.0, 0.0, 5.0], "seconds_left": [0.0, 0.0, 0.0, 0.0], "poss": [0.0] * 4, "bonus": [0.0] * 4,
         "timeouts": [0.0] * 4, "expected_margin": [1.0] * 4, "home_site": [1.0] * 4}
    p, lo, hi = M.predict(m, X_of(m.spec, r), terminal=[1, 1, 1, 0], margin=r["margin"])
    assert list(p[:3]) == [1.0, 0.0, 0.5] and list(lo[:3]) == [1.0, 0.0, 0.5] and list(hi[:3]) == [1.0, 0.0, 0.5]
    assert 0.5 < p[3] < 1.0                                  # a row that is not terminal stays a model output


def test_the_band_holds_the_probability_and_grows_with_the_covariance():
    r = rows(200, 4)
    m = model_of()
    p, lo, hi = M.predict(m, X_of(m.spec, r))
    assert np.all(lo <= p) and np.all(p <= hi) and np.all((0 <= lo) & (hi <= 1))
    wide = M.Model(m.spec, m.coef, m.cov * 100)
    _, lo2, hi2 = M.predict(wide, X_of(m.spec, r))
    assert np.all(hi2 - lo2 >= hi - lo)


def test_a_bigger_lead_and_less_time_mean_a_higher_probability():
    m = model_of()
    def p(margin, s, mu=0.0, poss=0.0):
        r = {"margin": [margin], "seconds_left": [s], "poss": [poss], "bonus": [0.0], "timeouts": [0.0], "expected_margin": [mu], "home_site": [1.0]}
        return M.predict(m, X_of(m.spec, r))[0][0]
    assert p(0, 1200) == 0.5 and p(5, 1200) > 0.5 > p(-5, 1200)
    assert p(5, 60) > p(5, 1200) > p(5, 2400)
    assert p(0, 1200, mu=6) > 0.5 and p(0, 2400, mu=6) > p(0, 300, mu=6)
    assert p(0, 60, poss=1) > 0.5 > p(0, 60, poss=-1)


def test_the_version_names_the_spec_and_the_coefficients_and_round_trips():
    m = model_of()
    again = M.Model.from_json(m.to_json())
    assert again.version == m.version and np.allclose(again.coef, m.coef) and again.spec == m.spec and again.fitted_on == m.fitted_on
    assert m.version.startswith("wp1-") and len(m.version) == 16
    other = model_of(coef=(0.3, 0.2, 0.4, 1.01))
    assert other.version != m.version
    assert M.Model(M.Spec("t", SPEC.features, 0.02), m.coef, m.cov).version != m.version
    bad = m.to_json()
    bad["coef"]["margin_r"] += 0.5
    with pytest.raises(ValueError):
        M.Model.from_json(bad)


def test_the_candidates_were_written_down_and_all_carry_the_no_line_term():
    assert len(M.CANDIDATES) == 9 and len({s.name for s in M.CANDIDATES}) == 9
    assert {s.c for s in M.CANDIDATES} == {0.005, 0.0125, 0.025}
    assert all("home_noline_r" in s.features and "margin_r" in s.features and "line_r" in s.features for s in M.CANDIDATES)
    assert {len(s.features) for s in M.CANDIDATES} == {4, 6, 9}


def test_the_model_needs_numpy_and_scipy_only():
    tree = ast.parse(inspect.getsource(M))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module.split(".")[0])
    assert mods <= {"__future__", "hashlib", "json", "dataclasses", "numpy", "scipy", "msu_alpha"}
