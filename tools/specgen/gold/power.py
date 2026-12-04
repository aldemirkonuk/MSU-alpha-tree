"""Gold-v1 pack: sample-size and interval math.

Pure functions, no file access. Every n of config/gold_v1/sets_*.yaml names one of the plan functions below as its
basis; the lint (gllib.validate) calls it again and compares.

Usage:
  python tools/specgen/gold/power.py                               # the standard table
  python tools/specgen/gold/power.py --table 0.95,0.05,0.5,5 0.99,0.01,0.05,20
        one row per "target,tolerance,icc,cluster_size"
  python tools/specgen/gold/power.py --shows 2000,667,0.05,0.95    # what "n,cluster_size,icc,target" can show

Words used here:
  target     the share a requirement asks for (0.95 = 95 % correct).
  tolerance  how far below the target the one-sided lower bound may sit and the test still passes.
  threshold  target - tolerance. A test PASSES when the lower bound of the observed share is at or above it.
  power      the chance that a system whose true share equals the target passes.
  icc        intra-cluster correlation of the error indicator inside one cluster (clip, possession, game).
  deff       design effect 1 + (m - 1) x icc for m labels per cluster. Effective n = n / deff.
"""
from __future__ import annotations

import argparse
import functools
import math

from scipy import stats

METHODS = ("wilson", "exact")


def _check_share(name, p, open_low=False, open_high=False):
    lo_ok = p > 0 if open_low else p >= 0
    hi_ok = p < 1 if open_high else p <= 1
    if not (lo_ok and hi_ok):
        raise ValueError(f"{name} = {p} is outside its range")


def z_value(conf=0.95, sided=1):
    """Normal quantile for a confidence level. sided=1: one bound; sided=2: an interval."""
    _check_share("conf", conf, open_low=True, open_high=True)
    if sided not in (1, 2):
        raise ValueError("sided is 1 or 2")
    return float(stats.norm.ppf(conf if sided == 1 else 1 - (1 - conf) / 2))


# ---------------------------------------------------------------------------------------------------------- intervals
def wilson_interval(x, n, conf=0.95, sided=2):
    """Wilson score interval for x successes of n. x may be a real number (an effective count).

    sided=2 -> the usual interval. sided=1 -> (lower, upper) where each is a one-sided bound at `conf`.
    """
    if n <= 0 or x < 0 or x > n:
        raise ValueError("need 0 <= x <= n and n > 0")
    z = z_value(conf, sided)
    p = x / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def clopper_pearson_interval(x, n, conf=0.95, sided=2):
    """Clopper-Pearson (exact) interval from beta quantiles. x and n are whole numbers."""
    if n <= 0 or x < 0 or x > n:
        raise ValueError("need 0 <= x <= n and n > 0")
    a = (1 - conf) / 2 if sided == 2 else (1 - conf)
    lo = 0.0 if x == 0 else float(stats.beta.ppf(a, x, n - x + 1))
    hi = 1.0 if x == n else float(stats.beta.ppf(1 - a, x + 1, n - x))
    return lo, hi


def lower_bound(x, n, conf=0.95, method="wilson"):
    """One-sided lower bound of the true share after x successes of n."""
    if method == "wilson":
        return wilson_interval(x, n, conf, sided=1)[0]
    if method == "exact":
        return clopper_pearson_interval(x, n, conf, sided=1)[0]
    raise ValueError(f"method is one of {METHODS}")


def upper_bound(x, n, conf=0.95, method="wilson"):
    """One-sided upper bound of the true share after x successes of n."""
    if method == "wilson":
        return wilson_interval(x, n, conf, sided=1)[1]
    if method == "exact":
        return clopper_pearson_interval(x, n, conf, sided=1)[1]
    raise ValueError(f"method is one of {METHODS}")


def wilson_half_width(p, n, conf=0.95):
    """Half-width of the two-sided Wilson interval at an observed share p."""
    lo, hi = wilson_interval(p * n, n, conf, sided=2)
    return (hi - lo) / 2


def n_for_half_width(p, half_width, conf=0.95):
    """Smallest n whose two-sided Wilson interval at an observed share p is at most +-half_width."""
    _check_share("p", p)
    if half_width <= 0:
        raise ValueError("half_width must be positive")
    lo, hi = 1, 2
    while wilson_half_width(p, hi, conf) > half_width:
        hi *= 2
        if hi > 10 ** 9:
            raise ValueError("half_width is too small")
    while hi - lo > 1:  # the half-width falls as n grows
        mid = (lo + hi) // 2
        if wilson_half_width(p, mid, conf) <= half_width:
            hi = mid
        else:
            lo = mid
    return hi if wilson_half_width(p, lo, conf) > half_width else lo


def n_for_mean(sd, half_width, conf=0.95):
    """n for a mean known to +-half_width when single values scatter with standard deviation sd (normal theory).

    Used for scores that are a mean over clips (HOTA per clip): the interval itself is a bootstrap over clusters.
    """
    if sd <= 0 or half_width <= 0:
        raise ValueError("sd and half_width must be positive")
    return math.ceil((z_value(conf, 2) * sd / half_width) ** 2)


# ---------------------------------------------------------------------------------------------------------- zero events
def n_zero_failures(target, conf=0.95):
    """Smallest n at which 0 failures give an exact one-sided lower bound >= target (target ** n <= 1 - conf)."""
    _check_share("target", target, open_low=True, open_high=True)
    return math.ceil(math.log(1 - conf) / math.log(target) - 1e-12)


def zero_event_upper(exposure, conf=0.95):
    """Upper bound on an event rate after 0 events in `exposure` (exact Poisson: -ln(1 - conf) / exposure).

    At 95 % this is the rule of three: 2.996 / exposure.
    """
    if exposure <= 0:
        raise ValueError("exposure must be positive")
    return -math.log(1 - conf) / exposure


def rule_of_three(n):
    """The textbook 3 / n (95 %, one-sided) for 0 events in n trials. Good above n = 30."""
    if n <= 0:
        raise ValueError("n must be positive")
    return 3.0 / n


def zero_event_exposure(max_rate, conf=0.95):
    """Exposure in which 0 events must be seen for the upper bound on the rate to be max_rate."""
    if max_rate <= 0:
        raise ValueError("max_rate must be positive")
    return -math.log(1 - conf) / max_rate


# ---------------------------------------------------------------------------------------------------------- power
@functools.lru_cache(maxsize=None)
def critical_successes(n, threshold, conf=0.95, method="wilson"):
    """Smallest x of n whose one-sided lower bound is >= threshold; n + 1 when even x = n fails."""
    if lower_bound(n, n, conf, method) < threshold:
        return n + 1
    lo, hi = 0, n  # the bound rises with x
    while lo < hi:
        mid = (lo + hi) // 2
        if lower_bound(mid, n, conf, method) >= threshold:
            hi = mid
        else:
            lo = mid + 1
    return lo


def pass_probability(n, threshold, true_rate, conf=0.95, method="wilson"):
    """Chance that n independent labels of a system with `true_rate` give a lower bound >= threshold (exact binomial)."""
    xc = critical_successes(n, threshold, conf, method)
    if xc > n:
        return 0.0
    return float(stats.binom.sf(xc - 1, n, true_rate))


@functools.lru_cache(maxsize=None)
def n_for_lower_bound(target, tolerance, power=0.8, conf=0.95, method="wilson", true_rate=None, n_max=500000):
    """Smallest n at which a system whose true share is `true_rate` (default: the target) passes with `power`.

    Pass = one-sided lower bound >= target - tolerance. The pass chance is a saw-tooth in n, so the answer is the
    first n from which it stays at or above `power` for one whole tooth (about 1 / (1 - threshold) further values).
    """
    _check_share("target", target, open_low=True)
    threshold = target - tolerance
    p = target if true_rate is None else true_rate
    _check_share("threshold", threshold, open_low=True, open_high=True)
    if not threshold < p <= 1:
        raise ValueError("the true rate must be above target - tolerance (tolerance > 0 when true_rate is the target)")
    _check_share("power", power, open_low=True, open_high=True)
    guard = math.ceil(1 / (1 - threshold)) + 1
    start, run = None, 0
    n = max(1, n_zero_failures(threshold, conf) - 1)  # no n below this one can pass at all
    while n <= n_max:
        if pass_probability(n, threshold, p, conf, method) >= power:
            if run == 0:
                start = n
            run += 1
            if run >= guard:
                return start
        else:
            run = 0
        n += 1
    raise ValueError(f"no n up to {n_max} reaches the power")


@functools.lru_cache(maxsize=None)
def tolerance_supported(n, target, power=0.8, conf=0.95, method="wilson"):
    """Smallest tolerance (to 0.001) at which n labels let a system exactly at the target pass with `power`.

    This is the minimum detectable difference of a one-sample test: an n that supports a tolerance of 0.08 can show
    "above target - 0.08", nothing finer.
    """
    n = int(n)
    if n < 1:
        raise ValueError("n must be at least 1")
    for step in range(1, int(round(target * 1000))):
        tol = step / 1000
        if pass_probability(n, target - tol, target, conf, method) >= power:
            return tol
    return float("nan")


def n_paired_difference(delta, discordant, power=0.8, conf=0.95, sided=1):
    """Pairs needed to show that system A beats system B by `delta` (in share) on the SAME items (McNemar, Connor 1987).

    discordant = share of items on which the two systems differ (one right, one wrong). delta <= discordant.
    """
    if not 0 < delta <= discordant <= 1:
        raise ValueError("need 0 < delta <= discordant <= 1")
    za, zb = z_value(conf, sided), z_value(power, 1)
    return math.ceil((za * math.sqrt(discordant) + zb * math.sqrt(discordant - delta * delta)) ** 2 / (delta * delta)
                     - 1e-9)


def mdd_paired(n, discordant, power=0.8, conf=0.95, sided=1):
    """Smallest difference (to 0.0001) that n pairs can show with `power`; nan when even delta = discordant fails."""
    if n < 1:
        raise ValueError("n must be at least 1")
    top = int(round(discordant * 10000))
    lo, hi = 1, top
    if n_paired_difference(hi / 10000, discordant, power, conf, sided) > n:
        return float("nan")
    while lo < hi:  # the pairs needed fall as delta grows
        mid = (lo + hi) // 2
        if n_paired_difference(mid / 10000, discordant, power, conf, sided) <= n:
            hi = mid
        else:
            lo = mid + 1
    return lo / 10000


def point_rule_pass_probability(n, target, true_rate):
    """Chance that the OBSERVED share of n labels is at or above the target (a rule with no interval).

    At true_rate = target this is about one half: such a rule fails a system that meets its target every second run.
    """
    need = math.ceil(target * n - 1e-9)
    return float(stats.binom.sf(need - 1, n, true_rate))


def kappa_half_width(n, observed_agreement, chance_agreement, conf=0.95):
    """Half-width of the interval of Cohen's kappa on n shared items (large-sample approximation)."""
    if n < 1 or not 0 <= chance_agreement < 1:
        raise ValueError("need n >= 1 and chance agreement below 1")
    return z_value(conf, 2) * math.sqrt(observed_agreement * (1 - observed_agreement) / n) / (1 - chance_agreement)


# ---------------------------------------------------------------------------------------------------------- clustering
def design_effect(cluster_size, icc):
    """Kish design effect 1 + (m - 1) x icc for m labels per cluster."""
    if cluster_size < 1:
        raise ValueError("cluster_size must be at least 1")
    _check_share("icc", icc)
    return 1 + (cluster_size - 1) * icc


def design_effect_nested(inner_size, inners_per_outer, icc_inner, icc_outer):
    """Two nested levels (labels in clips, clips in games): 1 + (m - 1) x icc_inner + m x (c - 1) x icc_outer.

    icc_inner is the correlation of two labels of one clip, icc_outer of two labels of one game but different clips
    (icc_outer <= icc_inner).
    """
    if inner_size < 1 or inners_per_outer < 1:
        raise ValueError("sizes must be at least 1")
    _check_share("icc_inner", icc_inner)
    _check_share("icc_outer", icc_outer)
    if icc_outer > icc_inner:
        raise ValueError("icc_outer cannot be above icc_inner")
    return 1 + (inner_size - 1) * icc_inner + inner_size * (inners_per_outer - 1) * icc_outer


def weighting_design_effect(population, sample):
    """Kish design effect of weighting an unequal allocation back to the population: sum of W_h ** 2 / a_h.

    population = share of each stratum in the population, sample = its share of the labels. Equal shares give 1.
    An oversampled hard stratum is weighted down in the pooled number, and that costs effective labels.
    """
    if set(population) != set(sample):
        raise ValueError("population and sample must name the same strata")
    if abs(sum(population.values()) - 1) > 1e-6 or abs(sum(sample.values()) - 1) > 1e-6:
        raise ValueError("shares must sum to 1")
    return sum(population[h] ** 2 / sample[h] for h in population)


def effective_n(n, cluster_size, icc):
    """n / design effect."""
    return n / design_effect(cluster_size, icc)


def max_effective_n(clusters, icc):
    """Ceiling of the effective n however many labels each cluster gets: clusters / icc."""
    _check_share("icc", icc)
    return math.inf if icc == 0 else clusters / icc


def games_needed(n_eff, icc):
    """Fewest games whose ceiling of effective labels (games / icc) reaches n_eff, however many labels each game gets."""
    _check_share("icc", icc)
    if n_eff <= 0:
        raise ValueError("n_eff must be positive")
    return 1 if icc == 0 else max(1, math.ceil(n_eff * icc - 1e-9))


def kish_design_effect(weights):
    """Design effect of unequal weights: n x sum(w ** 2) / sum(w) ** 2. Equal weights give 1."""
    w = [float(x) for x in weights]
    if not w or any(x <= 0 for x in w):
        raise ValueError("weights must be positive")
    return len(w) * sum(x * x for x in w) / sum(w) ** 2


def effective_n_weighted(weights, clusters, icc):
    """Effective n of a weighted share whose labels sit in clusters that share errors.

    sum(w) ** 2 / (sum(w ** 2) + icc x sum over clusters of (sum(w) ** 2 - sum(w ** 2))). With equal weights and one
    label per cluster it is n; with equal weights and m labels per cluster it is n / (1 + (m - 1) x icc).
    """
    w = [float(x) for x in weights]
    if not w or any(x <= 0 for x in w) or len(w) != len(clusters):
        raise ValueError("need one positive weight and one cluster per label")
    _check_share("icc", icc)
    tot, sq = {}, {}
    for x, c in zip(w, clusters):
        tot[c] = tot.get(c, 0.0) + x
        sq[c] = sq.get(c, 0.0) + x * x
    within = sum(tot[c] ** 2 - sq[c] for c in tot)
    return sum(w) ** 2 / (sum(x * x for x in w) + icc * within)


def acceptance_rows(target, icc_game, tolerance, power=0.8, conf=0.95, games_in_gold=3):
    """The two readings of one share target, with the games each needs when the game is the sampling unit.

    strict  = the build rule: the one-sided lower bound itself is at or above the target. No finite sample lets a
              system exactly at its target pass, so the size given is the least that lets a PERFECT system pass
              (zero failures): n_zero_failures(target).
    policy  = the within-gold rule of this pack: lower bound at or above target - tolerance, passed with `power`.
    ceiling = the effective labels `games_in_gold` games can give at most.
    """
    strict = n_zero_failures(target, conf)
    policy = n_for_lower_bound(target, tolerance, power, conf)
    return {"target": target, "tolerance": tolerance, "icc_game": icc_game,
            "strict_n_eff": strict, "strict_games": games_needed(strict, icc_game),
            "policy_n_eff": policy, "policy_games": games_needed(policy, icc_game),
            "ceiling_n_eff": round(max_effective_n(games_in_gold, icc_game), 1), "games_in_gold": games_in_gold}


def clusters_needed(n_eff, cluster_size, icc):
    """(clusters, labels) that give an effective n of n_eff with `cluster_size` labels per cluster."""
    labels = math.ceil(n_eff * design_effect(cluster_size, icc) - 1e-9)
    return math.ceil(labels / cluster_size - 1e-9), labels


# ---------------------------------------------------------------------------------------------------------- plans
def _spread(n_eff, icc, cluster_size, strata, weight_deff=1.0):
    if weight_deff < 1:
        raise ValueError("weight_deff cannot be below 1")
    deff = design_effect(cluster_size, icc)
    clusters, labels = clusters_needed(n_eff * weight_deff, cluster_size, icc)
    return {"n_eff": n_eff, "deff": round(deff, 4), "weight_deff": weight_deff, "labels_per_stratum": labels,
            "clusters_per_stratum": clusters, "strata": strata, "labels": labels * strata,
            "clusters": clusters * strata}


def plan(target, tolerance, icc=0.0, cluster_size=1, power=0.8, conf=0.95, method="wilson", true_rate=None, strata=1,
         weight_deff=1.0):
    """Labels and clusters for a share test: lower bound >= target - tolerance, passed with `power` at the target.

    strata = number of strata that each need their own verdict (seven orientation slices -> 7).
    weight_deff = design effect of weighting an unequal allocation back (weighting_design_effect), for a pooled number.
    """
    n_eff = n_for_lower_bound(target, tolerance, power, conf, method, true_rate)
    out = _spread(n_eff, icc, cluster_size, strata, weight_deff)
    out.update(threshold=round(target - tolerance, 6), power=power, conf=conf, method=method)
    return out


def zero_failure_plan(target, icc=0.0, cluster_size=1, conf=0.95, strata=1):
    """Labels and clusters at which 0 failures show a share >= target (for "100 %" and "0 of them" rows)."""
    out = _spread(n_zero_failures(target, conf), icc, cluster_size, strata)
    out.update(threshold=target, conf=conf, method="exact, zero failures")
    return out


def half_width_plan(p, half_width, icc=0.0, cluster_size=1, conf=0.95, strata=1, weight_deff=1.0):
    """Labels and clusters for a share that is REPORTED to +-half_width (no gate), at an expected share p."""
    out = _spread(n_for_half_width(p, half_width, conf), icc, cluster_size, strata, weight_deff)
    out.update(half_width=half_width, conf=conf, method="wilson")
    return out


def mean_plan(sd, half_width, cluster_size=1, icc=0.0, conf=0.95):
    """Clusters for a mean score (HOTA per clip) reported to +-half_width; the interval is a cluster bootstrap."""
    out = _spread(n_for_mean(sd, half_width, conf), icc, cluster_size, 1)
    out.update(half_width=half_width, conf=conf, method="normal theory for the size, cluster bootstrap for the interval")
    return out


def paired_plan(delta, discordant, icc=0.0, cluster_size=1, power=0.8, conf=0.95):
    """Labels and clusters for an ablation row: system A beats B by delta on the same labels."""
    out = _spread(n_paired_difference(delta, discordant, power, conf), icc, cluster_size, 1)
    out.update(delta=delta, discordant=discordant, power=power, conf=conf, method="mcnemar")
    return out


def zero_event_plan(max_rate, units_per_exposure=1.0, round_exposure_to=None, conf=0.95, exposure_share=1.0):
    """Exposure in which 0 events must be seen so that the rate is below max_rate, and the labels that exposure holds.

    max_rate is per unit of exposure (events per live minute). round_exposure_to = exposure per cluster (live minutes
    labelled per game): the exposure is rounded up to whole clusters. units_per_exposure = labels per unit of exposure.
    exposure_share = the share of the sampled exposure that counts (main-camera frames that are not excluded): only
    that part carries truth, so the sampled exposure is the needed exposure divided by it, and the bound and the
    labels are those of the part that counts.
    """
    if not 0 < exposure_share <= 1:
        raise ValueError("exposure_share must be above 0 and at most 1")
    need = zero_event_exposure(max_rate, conf)
    sampled_need = need / exposure_share
    if round_exposure_to:
        clusters = math.ceil(sampled_need / round_exposure_to - 1e-9)
        exposure = clusters * round_exposure_to
    else:
        clusters, exposure = 1, sampled_need
    counted = exposure * exposure_share
    return {"exposure_needed": round(need, 3), "exposure": round(exposure, 3), "exposure_share": exposure_share,
            "exposure_counted": round(counted, 3), "clusters": clusters,
            "labels": math.ceil(counted * units_per_exposure - 1e-9),
            "upper_bound_at_exposure": round(zero_event_upper(counted, conf), 6), "conf": conf,
            "method": "exact Poisson, zero events"}


def census(count_per_cluster, clusters):
    """Every unit of the chosen clusters is labelled (all makes of three games). No sampling error inside them."""
    if count_per_cluster <= 0 or clusters < 1:
        raise ValueError("counts must be positive")
    return {"labels": math.ceil(count_per_cluster * clusters - 1e-9), "clusters": clusters, "method": "census"}


def shows(n, cluster_size=1, icc=0.0, target=0.95, power=0.8, conf=0.95, method="wilson"):
    """What n labels in clusters of `cluster_size` can show against a target. Used to examine round numbers."""
    deff = design_effect(cluster_size, icc)
    n_eff = n / deff
    whole = max(1, int(n_eff))
    return {"n": n, "deff": round(deff, 3), "n_eff": round(n_eff, 1),
            "bound_if_zero_failures": round(1 - (1 - conf) ** (1 / n_eff), 4),
            "lower_bound_at_target": round(lower_bound(target * n_eff, n_eff, conf, "wilson"), 4),
            "half_width_at_target": round(wilson_half_width(target, n_eff, conf), 4),
            "tolerance_supported": tolerance_supported(whole, target, power, conf, method),
            "pass_chance_at_zero_tolerance": 0.0 if target >= 1 else round(
                pass_probability(whole, target, target, conf, method), 3)}


# The functions a label set may name as the basis of an n (gllib.validate calls them with the stored arguments).
BASIS_FUNCTIONS = {f.__name__: f for f in (plan, zero_failure_plan, half_width_plan, mean_plan, paired_plan,
                                            zero_event_plan, census)}


def run_basis(fn, args):
    """Call a basis function by name. -> its result dict."""
    if fn not in BASIS_FUNCTIONS:
        raise ValueError(f"unknown basis function {fn!r}; one of {sorted(BASIS_FUNCTIONS)}")
    return BASIS_FUNCTIONS[fn](**(args or {}))


# ---------------------------------------------------------------------------------------------------------- CLI
STANDARD_ROWS = [(0.995, 0.005, 0.0, 1), (0.99, 0.01, 0.0, 1), (0.97, 0.03, 0.0, 1), (0.95, 0.05, 0.0, 1),
                 (0.90, 0.05, 0.0, 1), (0.90, 0.10, 0.0, 1), (0.85, 0.10, 0.0, 1), (0.80, 0.10, 0.0, 1),
                 (0.75, 0.10, 0.0, 1), (0.95, 0.05, 0.5, 5), (0.95, 0.05, 0.05, 100), (0.99, 0.01, 0.5, 5)]


def table(rows, power=0.8, conf=0.95, method="wilson"):
    """-> list of dict rows for (target, tolerance, icc, cluster_size)."""
    out = []
    for target, tol, icc, m in rows:
        r = plan(target, tol, icc, int(m), power, conf, method)
        out.append({"target": target, "tolerance": tol, "threshold": r["threshold"], "icc": icc, "cluster_size": int(m),
                    "n_eff": r["n_eff"], "deff": r["deff"], "labels": r["labels"], "clusters": r["clusters"],
                    "zero_failure_n": n_zero_failures(r["threshold"], conf)})
    return out


def _print_table(rows):
    cols = ["target", "tolerance", "threshold", "icc", "cluster_size", "n_eff", "deff", "labels", "clusters",
            "zero_failure_n"]
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join(str(r[c]) for c in cols))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--table", nargs="*", metavar="target,tolerance,icc,cluster_size")
    ap.add_argument("--shows", metavar="n,cluster_size,icc,target")
    ap.add_argument("--power", type=float, default=0.8)
    ap.add_argument("--conf", type=float, default=0.95)
    ap.add_argument("--method", choices=METHODS, default="wilson")
    a = ap.parse_args(argv)
    if a.shows:
        n, m, icc, target = a.shows.split(",")
        for k, v in shows(int(n), int(m), float(icc), float(target), a.power, a.conf, a.method).items():
            print(f"{k}: {v}")
        return 0
    rows = STANDARD_ROWS
    if a.table:
        rows = []
        for cell in a.table:
            t, tol, icc, m = cell.split(",")
            rows.append((float(t), float(tol), float(icc), int(m)))
    print(f"pass rule: one-sided {a.conf:.0%} lower bound ({a.method}) >= target - tolerance; power {a.power:.0%} at "
          "the target; labels = n_eff x deff")
    _print_table(table(rows, a.power, a.conf, a.method))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
