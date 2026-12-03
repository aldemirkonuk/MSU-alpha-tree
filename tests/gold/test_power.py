"""Sample-size and interval math of the gold-v1 pack (tools/specgen/gold/power.py), checked against scipy."""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import pytest
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "gold"))

import power as P  # noqa: E402


# ------------------------------------------------------------------------------------------------------- intervals
@pytest.mark.parametrize("x,n", [(0, 50), (40, 50), (85, 100), (170, 200), (1990, 2000), (300, 300)])
def test_wilson_two_sided_equals_scipy(x, n):
    ci = stats.binomtest(x, n).proportion_ci(confidence_level=0.95, method="wilson")
    lo, hi = P.wilson_interval(x, n, 0.95, sided=2)
    assert lo == pytest.approx(ci.low, abs=1e-9) and hi == pytest.approx(ci.high, abs=1e-9)


@pytest.mark.parametrize("x,n", [(0, 59), (40, 50), (85, 100), (299, 299), (1990, 2000)])
def test_clopper_pearson_two_sided_equals_scipy(x, n):
    ci = stats.binomtest(x, n).proportion_ci(confidence_level=0.95, method="exact")
    lo, hi = P.clopper_pearson_interval(x, n, 0.95, sided=2)
    assert lo == pytest.approx(ci.low, abs=1e-9) and hi == pytest.approx(ci.high, abs=1e-9)


@pytest.mark.parametrize("x,n", [(45, 50), (190, 200), (598, 598)])
def test_one_sided_bounds_equal_scipy(x, n):
    exact = stats.binomtest(x, n, alternative="greater").proportion_ci(confidence_level=0.95, method="exact")
    wilson = stats.binomtest(x, n, alternative="greater").proportion_ci(confidence_level=0.95, method="wilson")
    assert P.lower_bound(x, n, 0.95, "exact") == pytest.approx(exact.low, abs=1e-9)
    assert P.lower_bound(x, n, 0.95, "wilson") == pytest.approx(wilson.low, abs=1e-9)
    up = stats.binomtest(x, n, alternative="less").proportion_ci(confidence_level=0.95, method="wilson")
    assert P.upper_bound(x, n, 0.95, "wilson") == pytest.approx(up.high, abs=1e-9)


def test_wilson_half_widths_of_the_research_table():
    # observed share, n -> half-width (research table C.3)
    for p, n, hw in [(0.80, 50, 0.11), (0.80, 100, 0.08), (0.85, 200, 0.05), (0.85, 300, 0.04), (0.90, 200, 0.04)]:
        assert P.wilson_half_width(p, n) == pytest.approx(hw, abs=0.006)
    lo, hi = P.wilson_interval(0.95 * 2000, 2000)
    assert (round(lo, 3), round(hi, 3)) == (0.940, 0.959)


def test_n_for_half_width_is_the_smallest_n():
    n = P.n_for_half_width(0.30, 0.06)
    assert P.wilson_half_width(0.30, n) <= 0.06 < P.wilson_half_width(0.30, n - 1)
    assert n == 221
    assert P.n_for_mean(0.10, 0.03) == math.ceil((stats.norm.ppf(0.975) * 0.10 / 0.03) ** 2) == 43


# ------------------------------------------------------------------------------------------------------- zero events
@pytest.mark.parametrize("target,n", [(0.999, 2995), (0.995, 598), (0.99, 299), (0.98, 149), (0.97, 99), (0.95, 59),
                                      (0.90, 29), (0.85, 19), (0.80, 14)])
def test_zero_failure_n_matches_the_exact_bound(target, n):
    assert P.n_zero_failures(target) == n
    assert P.lower_bound(n, n, 0.95, "exact") >= target > P.lower_bound(n - 1, n - 1, 0.95, "exact")


def test_rule_of_three_and_exposure():
    assert P.zero_event_upper(100) == pytest.approx(-math.log(0.05) / 100)
    assert P.zero_event_upper(100) == pytest.approx(P.rule_of_three(100), rel=0.002)
    assert P.zero_event_upper(100, conf=0.99) == pytest.approx(4.605 / 100, rel=1e-3)
    # exact Poisson: with rate r the chance of 0 events in the exposure is the 5 % that defines the bound
    e = P.zero_event_exposure(0.025)
    assert stats.poisson.pmf(0, 0.025 * e) == pytest.approx(0.05)
    assert e == pytest.approx(119.83, abs=0.01)


def test_zero_event_plan_rounds_up_to_whole_clusters():
    r = P.zero_event_plan(max_rate=1 / 40, units_per_exposure=1200, round_exposure_to=20)
    assert (r["clusters"], r["exposure"], r["labels"]) == (6, 120, 144000)
    assert r["upper_bound_at_exposure"] * 40 < 1.0          # fewer than one event per 40 live minutes
    assert P.zero_event_upper(100) * 40 == pytest.approx(1.198, abs=0.001)   # five games x 20 min do not get there


# ------------------------------------------------------------------------------------------------------- power
def _pass_chance_by_hand(n, threshold, p, conf=0.95):
    """Sum of the binomial over every x whose Wilson lower bound clears the threshold."""
    return sum(stats.binom.pmf(x, n, p) for x in range(n + 1) if P.lower_bound(x, n, conf, "wilson") >= threshold)


@pytest.mark.parametrize("n,thr,p", [(59, 0.90, 0.95), (188, 0.90, 0.95), (100, 0.70, 0.80), (300, 0.94, 0.97)])
def test_pass_probability_equals_the_direct_sum(n, thr, p):
    assert P.pass_probability(n, thr, p) == pytest.approx(_pass_chance_by_hand(n, thr, p), abs=1e-9)


def test_critical_successes_is_the_first_passing_count():
    for n, thr in [(50, 0.8), (188, 0.9), (1018, 0.98)]:
        xc = P.critical_successes(n, thr)
        assert P.lower_bound(xc, n) >= thr > P.lower_bound(xc - 1, n)
    assert P.critical_successes(10, 0.99) == 11            # no count of 10 can show 99 %


@pytest.mark.parametrize("target,tol,method", [(0.95, 0.05, "wilson"), (0.90, 0.10, "wilson"), (0.80, 0.10, "wilson"),
                                               (0.99, 0.01, "wilson"), (0.95, 0.05, "exact")])
def test_n_for_lower_bound_is_the_start_of_a_stable_run(target, tol, method):
    n = P.n_for_lower_bound(target, tol, method=method)
    thr = target - tol
    guard = math.ceil(1 / (1 - thr)) + 1
    assert all(P.pass_probability(k, thr, target, method=method) >= 0.8 for k in range(n, n + guard))
    assert P.pass_probability(n - 1, thr, target, method=method) < 0.8


def test_n_for_lower_bound_known_values_and_monotone_in_tolerance():
    assert P.n_for_lower_bound(0.95, 0.05) == 188
    assert P.n_for_lower_bound(0.99, 0.01) == 1018
    assert P.n_for_lower_bound(0.80, 0.10) == 125
    ns = [P.n_for_lower_bound(0.90, t) for t in (0.03, 0.05, 0.10, 0.15)]
    assert ns == sorted(ns, reverse=True)
    # the normal approximation is within 15 % of the exact search
    za, zb = stats.norm.ppf(0.95), stats.norm.ppf(0.8)
    approx = ((za * math.sqrt(0.9 * 0.1) + zb * math.sqrt(0.95 * 0.05)) / 0.05) ** 2
    assert P.n_for_lower_bound(0.95, 0.05) == pytest.approx(approx, rel=0.15)


def test_a_system_above_the_target_needs_fewer_labels():
    assert P.n_for_lower_bound(0.95, 0.0, true_rate=0.97) < P.n_for_lower_bound(0.95, 0.0, true_rate=0.96)
    with pytest.raises(ValueError):
        P.n_for_lower_bound(0.95, 0.0)                     # at the target itself no n gives 80 % power


def test_tolerance_supported_inverts_the_sample_size():
    for target, tol in [(0.95, 0.05), (0.80, 0.10), (0.90, 0.10)]:
        n = P.n_for_lower_bound(target, tol)
        assert P.tolerance_supported(n, target) <= tol + 1e-9
    assert P.tolerance_supported(50, 0.80) > 0.15           # "F1 >= 0.80 on 50 instances" cannot show a pass
    assert P.tolerance_supported(100, 0.80) > P.tolerance_supported(300, 0.80)


# ------------------------------------------------------------------------------------------------------- clustering
def test_design_effect_and_effective_n():
    assert P.design_effect(1, 0.9) == 1
    assert P.design_effect(5, 0.5) == pytest.approx(3.0)
    assert P.design_effect(667, 0.05) == pytest.approx(34.3)
    assert P.effective_n(2000, 667, 0.05) == pytest.approx(58.3, abs=0.05)     # 2,000 player-frames on 3 games
    assert P.effective_n(2000, 667, 0.01) == pytest.approx(261, abs=0.5)
    assert P.effective_n(2000, 5, 0.5) == pytest.approx(666.7, abs=0.1)        # 400 clips of 5 frames
    assert P.max_effective_n(3, 0.05) == pytest.approx(60)
    assert P.max_effective_n(3, 0) == math.inf
    for bad in [(0, 0.1), (5, -0.1), (5, 1.1)]:
        with pytest.raises(ValueError):
            P.design_effect(*bad)


def test_clusters_needed_reaches_the_effective_n():
    clusters, labels = P.clusters_needed(188, 5, 0.5)
    assert (clusters, labels) == (113, 564)
    assert P.effective_n(labels, 5, 0.5) >= 188 > P.effective_n(labels - 1, 5, 0.5)


def test_nested_design_effect_reduces_to_the_one_level_forms():
    assert P.design_effect_nested(5, 1, 0.5, 0.05) == pytest.approx(P.design_effect(5, 0.5))
    assert P.design_effect_nested(1, 100, 0.5, 0.05) == pytest.approx(P.design_effect(100, 0.05))
    assert P.design_effect_nested(5, 40, 0.5, 0.05) == pytest.approx(1 + 4 * 0.5 + 5 * 39 * 0.05)
    with pytest.raises(ValueError):
        P.design_effect_nested(5, 40, 0.05, 0.5)


def test_weighting_design_effect_is_one_for_a_proportional_sample():
    pop = {"a": 0.5, "b": 0.3, "c": 0.2}
    assert P.weighting_design_effect(pop, pop) == pytest.approx(1.0)
    over = P.weighting_design_effect(pop, {"a": 0.2, "b": 0.3, "c": 0.5})
    assert over == pytest.approx(0.25 / 0.2 + 0.09 / 0.3 + 0.04 / 0.5)
    # the same number from Kish's formula on the weights of single labels: n x sum(w^2) / (sum w)^2
    n = {"a": 200, "b": 300, "c": 500}
    w = {h: pop[h] / n[h] for h in pop}
    kish = 1000 * sum(n[h] * w[h] ** 2 for h in pop) / sum(n[h] * w[h] for h in pop) ** 2
    assert over == pytest.approx(kish)
    assert P.plan(0.95, 0.05, weight_deff=1.5)["labels"] == 282 == math.ceil(188 * 1.5)
    with pytest.raises(ValueError):
        P.weighting_design_effect(pop, {"a": 0.5, "b": 0.5})
    with pytest.raises(ValueError):
        P.plan(0.95, 0.05, weight_deff=0.9)


def test_point_rule_and_kappa_half_width():
    # a rule with no interval passes a system exactly at its target about every second run
    assert P.point_rule_pass_probability(300, 0.75, 0.75) == pytest.approx(stats.binom.sf(224, 300, 0.75))
    assert 0.45 < P.point_rule_pass_probability(300, 0.75, 0.75) < 0.56
    assert P.kappa_half_width(50, 0.85, 0.5) == pytest.approx(1.96 * math.sqrt(0.85 * 0.15 / 50) / 0.5, rel=1e-3)
    assert P.kappa_half_width(100, 0.85, 0.5) < 0.15 < P.kappa_half_width(50, 0.85, 0.5)


# ------------------------------------------------------------------------------------------------------- paired tests
def test_paired_difference_formula_and_its_inverse():
    za, zb = stats.norm.ppf(0.95), stats.norm.ppf(0.8)
    want = (za * math.sqrt(0.02) + zb * math.sqrt(0.02 - 0.005 ** 2)) ** 2 / 0.005 ** 2
    n = P.n_paired_difference(0.005, 0.02)
    assert n == math.ceil(want) == 4944                    # an "ablation gains 0.5 point" row needs about 5,000 pairs
    d = P.mdd_paired(2000, 0.02)
    assert P.n_paired_difference(d, 0.02) <= 2000 < P.n_paired_difference(d - 0.0001, 0.02)
    assert math.isnan(P.mdd_paired(5, 0.02))
    with pytest.raises(ValueError):
        P.n_paired_difference(0.05, 0.02)                   # the gain cannot exceed the discordant share


def test_paired_power_by_simulation_of_the_sign_test():
    # exact check of the formula's power: discordant pairs are binomial; A wins a discordant pair with (psi+delta)/(2 psi)
    delta, psi = 0.03, 0.10
    n = P.n_paired_difference(delta, psi)
    d = round(n * psi)
    p_win = (psi + delta) / (2 * psi)
    crit = stats.binom.isf(0.05, d, 0.5)                    # reject when wins > crit
    assert stats.binom.sf(crit, d, p_win) == pytest.approx(0.8, abs=0.06)


# ------------------------------------------------------------------------------------------------------- plans, CLI
def test_plan_functions_are_consistent():
    r = P.plan(0.95, 0.05, icc=0.5, cluster_size=5)
    assert (r["n_eff"], r["labels"], r["clusters"], r["threshold"]) == (188, 564, 113, 0.9)
    r7 = P.half_width_plan(0.30, 0.06, icc=0.2, cluster_size=2, strata=7)
    assert r7["labels"] == 7 * r7["labels_per_stratum"] == 1862
    z = P.zero_failure_plan(0.99, icc=0.5, cluster_size=5)
    assert z["n_eff"] == 299 and z["labels"] == 897
    assert P.census(60, 3) == {"labels": 180, "clusters": 3, "method": "census"}
    assert P.run_basis("plan", {"target": 0.95, "tolerance": 0.05})["labels"] == 188
    with pytest.raises(ValueError):
        P.run_basis("eval", {})


def test_shows_examines_a_round_number():
    s = P.shows(2000, 667, 0.05, 0.95)
    assert s["n_eff"] == pytest.approx(58.3) and s["tolerance_supported"] > 0.08
    k04 = P.shows(300, 60, 0.05, 0.75)                      # 300 screens from 5 games
    assert k04["n_eff"] == pytest.approx(75.9, abs=0.1) and k04["half_width_at_target"] == pytest.approx(0.096, abs=0.002)


def test_cli_prints_the_table():
    out = subprocess.run([sys.executable, str(ROOT / "tools/specgen/gold/power.py"), "--table", "0.95,0.05,0.5,5"],
                         capture_output=True, text=True, check=True).stdout
    assert "0.95 | 0.05 | 0.9 | 0.5 | 5 | 188 | 3.0 | 564 | 113 | 29" in out
    out = subprocess.run([sys.executable, str(ROOT / "tools/specgen/gold/power.py"), "--shows", "200,1,0,0.9"],
                         capture_output=True, text=True, check=True).stdout
    assert "tolerance_supported: 0.063" in out
