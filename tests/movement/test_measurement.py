"""Measurement rules MP-01 .. MP-19 and the time base (config/movement_grammar/measurement.yaml) against mvlib.

Foundation audit of 11 Nov 2026:
  MB-05  the MP rules every family cites were written nowhere and the smoother's numbers lived only in mvlib.py;
         there was no direct test of ca_rts, segments or hysteresis.
  MB-02  the grammar was fixed at 29.97 fps with frame-count parameters while the recording standard for player-level
         numbers is 59.94 fps (identity pack OD-9).

Every test here fails on the tree before the audit fix (no measurement.yaml, constants in mvlib, unit: frames params,
no MOVEMENT_FPS). The 59.94 fps checks run the detectors in a subprocess, because the time base is fixed at import.
"""
from __future__ import annotations

import ast
import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "movement"))

import mvlib  # noqa: E402
import sim  # noqa: E402
from mvlib import DT, Track  # noqa: E402

GRAMMAR = ROOT / "config" / "movement_grammar"
MEAS = yaml.safe_load((GRAMMAR / "measurement.yaml").read_text())
FAMILIES = list(mvlib.FAMILIES)
CONVERTED = ("kinematics", "ball_actions", "transition")  # families with no frame-count parameter left (MB-02)
AT_REF = pytest.mark.skipif(mvlib.DT != mvlib.DT_REF, reason="numbers quoted at the reference rate (29.97 fps)")


def P(name):
    return MEAS["params"][name]["value"]


# --------------------------------------------------------------------------------------
# MB-05: the file, and mvlib reading it
# --------------------------------------------------------------------------------------
def test_measurement_file_is_well_formed():
    ids = [r["id"] for r in MEAS["rules"]]
    assert ids == [f"MP-{i:02d}" for i in range(1, 20)], ids
    for r in MEAS["rules"]:
        assert {"id", "name", "code", "params", "rule", "source_text"} <= set(r), r["id"]
        assert len(r["rule"]) > 40, r["id"]
        for name in r["params"]:
            assert name in MEAS["params"], (r["id"], name)
    for name, p in MEAS["params"].items():
        assert {"value", "unit", "rule", "status", "note", "evidence"} <= set(p), name
        assert p["rule"] in ids, name
        assert name in next(r for r in MEAS["rules"] if r["id"] == p["rule"])["params"], (name, "not listed by its rule")
    for name, p in MEAS["synthetic_noise"]["params"].items():
        assert {"value", "unit", "note"} <= set(p), name


def test_mvlib_numbers_are_the_file_numbers():
    assert mvlib.MEAS == MEAS
    assert mvlib.K_CAL == P("k_cal") and mvlib.Q_DEFAULT == P("q_default") and mvlib.Q_HIGH_NOISE == P("q_high_noise")
    assert mvlib.Q_BALL == P("q_ball") and mvlib.TIER_SIGMA_P == P("tier_sigma_p_m") and mvlib.GATE_CHI2 == P("gate_chi2")
    assert mvlib.GAP_SHORT_S == P("gap_short_s") and mvlib.GAP_LONG_S == P("gap_long_s") and mvlib.HOLD_R == P("hold_r_m")
    assert mvlib.REINIT_AFTER == mvlib.frames(P("reinit_after_s")) and mvlib.EDGE_FRAMES == mvlib.frames(P("edge_warmup_s"))
    assert mvlib.EDGE_ZERO_FRAMES == mvlib.frames(P("edge_zero_s")) and mvlib.INIT_FRAMES == mvlib.frames(P("init_window_s"))
    assert mvlib.MIN_SEGMENT_FRAMES == mvlib.frames(P("min_segment_s"))
    assert sim.NOISE == {k: v["value"] for k, v in MEAS["synthetic_noise"]["params"].items()}


@AT_REF
def test_reference_rate_counts_are_the_old_constants():
    """At 29.97 fps the derived counts are the constants mvlib held before 11 Nov (nothing moved)."""
    assert DT == 1001 / 30000
    assert (mvlib.REINIT_AFTER, mvlib.EDGE_FRAMES, mvlib.EDGE_ZERO_FRAMES, mvlib.INIT_FRAMES,
            mvlib.MIN_SEGMENT_FRAMES) == (3, 15, 5, 5, 4)
    assert mvlib.K_EDGE == {0: 2.9, 1: 2.65, 2: 2.4, 3: 2.2, 4: 2.0, 5: 1.83, 6: 1.67, 7: 1.5, 8: 1.38, 9: 1.27,
                            10: 1.15, 11: 1.12, 12: 1.09, 13: 1.06, 14: 1.03}
    assert (mvlib.K_CAL, mvlib.Q_DEFAULT, mvlib.Q_HIGH_NOISE, mvlib.Q_BALL, mvlib.GATE_CHI2, mvlib.HOLD_R,
            mvlib.GAP_SHORT_S, mvlib.GAP_LONG_S, mvlib.TIER_SIGMA_P) == (1.8, 30.0, 10.0, 5000.0, 13.8, 1.0, 1.0, 2.0, 0.45)


def _numeric_literals(path, skip_functions=()):
    """(line, value) of every numeric literal of a module outside the named functions."""
    tree = ast.parse(Path(path).read_text())
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in skip_functions:
            skip |= {id(n) for n in ast.walk(node)}
    return [(n.lineno, n.value) for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)
            and id(n) not in skip]


def test_mvlib_and_sim_hold_no_number_of_their_own():
    """mvlib.py: only 0 / 1 / 2, numeric guards, the state dimension 3 and the constant-acceleration matrices
    (_ca_mats, mathematics). sim.py: the same plus the minimum-jerk polynomial. Everything else comes from the file."""
    guards = {0, 1, 2, 0.5, 1e-6, 1e-9, 9e9}  # 0.5: the normal CDF; 1e-6 / 1e-9 / 9e9: numeric guards and a sentinel
    bad = [(ln, v) for ln, v in _numeric_literals(ROOT / "tools/specgen/movement/mvlib.py", ("_ca_mats",))
           if v not in guards | {3}]
    assert not bad, bad
    bad = [(ln, v) for ln, v in _numeric_literals(ROOT / "tools/specgen/movement/sim.py", ("min_jerk",))
           if v not in guards]
    assert not bad, bad


def test_every_cited_mp_rule_is_defined():
    """179 citations in the family files pointed at a file that never existed."""
    defined = {r["id"] for r in MEAS["rules"]}
    cited = collections.Counter()
    files = [GRAMMAR / f"{f}.yaml" for f in FAMILIES] + sorted((ROOT / "tools/specgen/movement").rglob("*.py"))
    for f in files:
        for m in re.findall(r"MP-\d+", f.read_text()):
            cited[m] += 1
    assert sum(cited.values()) > 150
    assert set(cited) <= defined, sorted(set(cited) - defined)
    assert "config/movement_grammar.yaml" not in (ROOT / "tools/specgen/movement/mvlib.py").read_text()


def _walk(node, path=""):
    if isinstance(node, dict):
        yield path, node
        for k, v in node.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")


def test_locks_to_and_from_the_measurement_file_hold():
    """A family number that repeats a measurement number carries same_as and equals it (kinematics.common is not
    covered by the ownership lint, so every same_as that names this file is checked here)."""
    seen = []
    for fam in FAMILIES:
        doc = yaml.safe_load((GRAMMAR / f"{fam}.yaml").read_text())
        for where, node in _walk(doc):
            ref = node.get("same_as")
            if isinstance(ref, str) and ref.startswith("config/movement_grammar/measurement.yaml#"):
                want = MEAS
                for part in ref.split("#", 1)[1].split("."):
                    want = want[part]
                assert node["value"] == want, (fam, where, node["value"], want)
                seen.append(f"{fam}.{where}")
    assert any("edge_min_s" in s for s in seen) and any("tier_sigma_p" in s for s in seen) and any("k_cal" in s for s in seen)
    rs = MEAS["time_base"]["recording_standard"]
    path, key = rs["same_as"].split("#")
    want = yaml.safe_load((ROOT / path).read_text())
    for part in key.split("."):
        want = want[part]
    assert rs["value"] == want == 59.94  # owner decision OD-9


# --------------------------------------------------------------------------------------
# MB-05: direct tests of the smoother, segments, gaps, edges, hysteresis
# --------------------------------------------------------------------------------------
def _still(n, sigma=0.3):
    return np.zeros(n), np.full(n, sigma**2)


def test_gate_rejects_an_outlier_and_keeps_a_two_sigma_frame():
    n = mvlib.frames(4.0)
    z, r = _still(n)
    k = n // 2
    z1 = z.copy()
    z1[k] = 5.0  # a teleport of 5 m for one frame
    xs, _, rej = mvlib.ca_rts(z1, r)
    assert list(np.flatnonzero(rej)) == [k] and np.abs(xs[:, 0]).max() < 1e-9
    z2 = z.copy()
    z2[k] = 2 * 0.3
    assert not mvlib.ca_rts(z2, r)[2].any()
    xs, _, rej = mvlib.ca_rts(z1, r, gate=1e9)  # without the gate the teleport drags the estimate
    assert not rej.any() and np.abs(xs[:, 0]).max() > 0.1
    # the threshold is gate_chi2 on the squared innovation over its variance, per axis
    assert mvlib.ca_rts.__defaults__[-1] == P("gate_chi2")


def test_gate_is_applied_per_axis_and_joined():
    n = mvlib.frames(4.0)
    x = np.zeros(n)
    y = np.zeros(n)
    y[n // 2] = 5.0
    k = mvlib.smooth(Track("p", x, y, np.full(n, 0.3)))
    assert list(np.flatnonzero(k.rejected)) == [n // 2]


def test_run_of_rejections_reinitialises_at_the_measurement():
    n = mvlib.frames(4.0)
    z, r = _still(n)
    k = n // 2
    z[k:] = 6.0  # identity jump: the object is 6 m away from frame k on
    xs, Ps, rej = mvlib.ca_rts(z, r)
    assert list(np.flatnonzero(rej)) == list(range(k, k + mvlib.REINIT_AFTER))
    t = k + mvlib.REINIT_AFTER - 1  # the frame of the re-initialisation
    assert abs(xs[t, 0] - 6.0) < 0.2 and np.all(np.abs(xs[t + 1:, 0] - 6.0) < 0.2)
    # Known limit, pinned (measurement.yaml MP-03 and open_questions): the backward pass is not cut at the
    # re-initialisation, so the smoothed track bends toward the new position before the jump (a 6 m jump reads as a
    # dash of up to 11 m/s over the last 1.3 s). The frames stay flagged in `rejected`; kinematics drops frames above
    # its artefact speed cap and lowers c_id around a rejection.
    lead = (k - int(np.flatnonzero(np.abs(xs[:k, 0]) > 0.2)[0])) * DT
    assert 0.8 <= lead <= 1.8 and np.abs(xs[:k, 1]).max() > 9.0, (lead, np.abs(xs[:k, 1]).max())
    assert np.all(np.abs(xs[: k - mvlib.frames(2.0) + 1, 0]) < 0.2)  # two seconds before the jump the track is clean
    # a shorter burst is smoothed over, the state is not moved
    z, r = _still(n)
    z[k:k + mvlib.REINIT_AFTER - 1] = 6.0
    xs, _, rej = mvlib.ca_rts(z, r)
    assert rej.sum() == mvlib.REINIT_AFTER - 1 and np.abs(xs[:, 0]).max() < 1e-9


def test_smoother_recovers_a_constant_velocity_and_its_sigma():
    n = mvlib.frames(4.0) + 1
    t = np.arange(n) * DT
    xs, Ps, _ = mvlib.ca_rts(3.0 * t, np.full(n, 0.09))
    m = n // 2
    assert abs(xs[m, 1] - 3.0) < 1e-3 and abs(xs[m, 2]) < 0.02  # the start prior (v = 0) decays slowly in a
    assert 0.05 < np.sqrt(Ps[m, 1, 1]) < 1.0  # m/s, the filter's own velocity sigma at sigma_p 0.3


def test_noise_tier_and_ball_q():
    n = mvlib.frames(3.0)
    z = np.zeros(n)
    lo = mvlib.smooth(Track("p", z, z, np.full(n, P("tier_sigma_p_m") - 0.01)))
    hi = mvlib.smooth(Track("p", z, z, np.full(n, P("tier_sigma_p_m"))))
    ref_lo = mvlib.ca_rts(z, np.full(n, (P("tier_sigma_p_m") - 0.01) ** 2), mvlib.Q_DEFAULT)[1][n // 2, 1, 1]
    ref_hi = mvlib.ca_rts(z, np.full(n, P("tier_sigma_p_m") ** 2), mvlib.Q_HIGH_NOISE)[1][n // 2, 1, 1]
    assert lo.var_v[n // 2] == pytest.approx(ref_lo) and hi.var_v[n // 2] == pytest.approx(ref_hi)
    ball = mvlib.smooth(Track("ball", z, z, np.full(n, 0.2), role="ball"))
    assert ball.var_v[n // 2] == pytest.approx(mvlib.ca_rts(z, np.full(n, 0.04), mvlib.Q_BALL)[1][n // 2, 1, 1])


def test_segments_split_at_cuts_and_long_gaps():
    n = mvlib.frames(8.0)
    x = np.zeros(n)
    tr = Track("p", x.copy(), x.copy(), np.full(n, 0.3))
    assert mvlib.segments(tr) == [(0, n - 1)]
    c = n // 2
    tr.cut[c] = True
    assert mvlib.segments(tr) == [(0, c - 1), (c, n - 1)]
    # an unobserved run longer than gap_long_s ends the segment; one of exactly gap_long_s does not
    for extra, parts in ((0, 1), (1, 2)):
        tr = Track("p", x.copy(), x.copy(), np.full(n, 0.3))
        a = mvlib.frames(2.0)
        L = mvlib.frames(P("gap_long_s")) - 1 + extra  # missing frames; the step between observations is L + 1
        tr.x[a:a + L] = np.nan
        tr.y[a:a + L] = np.nan
        assert len(mvlib.segments(tr)) == parts, (extra, mvlib.segments(tr))
    # a segment shorter than min_segment_s is dropped
    tr = Track("p", np.full(n, np.nan), np.full(n, np.nan), np.full(n, 0.3))
    tr.x[10:10 + mvlib.MIN_SEGMENT_FRAMES] = 0.0
    assert mvlib.segments(tr) == []
    tr.x[10:10 + mvlib.MIN_SEGMENT_FRAMES + 1] = 0.0
    assert mvlib.segments(tr) == [(10, 10 + mvlib.MIN_SEGMENT_FRAMES)]


def test_gap_classes_and_gap_factor():
    n = mvlib.frames(8.0)
    x = np.linspace(0.0, 16.0, n)
    tr = Track("p", x.copy(), np.zeros(n), np.full(n, 0.3))
    a, b = mvlib.frames(2.0), mvlib.frames(5.0)
    short, long_ = mvlib.frames(P("gap_short_s") / 2), mvlib.frames((P("gap_short_s") + P("gap_long_s")) / 2)
    tr.x[a:a + short] = np.nan
    tr.x[b:b + long_] = np.nan
    k = mvlib.smooth(tr)
    assert set(k.state[a:a + short]) == {"interp_short"} and set(k.state[b:b + long_]) == {"interp_long"}
    assert k.state[a - 1] == "observed" and np.all(np.isnan(k.speed[b:b + long_])) and np.all(np.isfinite(k.speed[a:a + short]))
    assert mvlib.gap_factor(k, 0, a - 1) == 1.0
    assert mvlib.gap_factor(k, a - 5, a + short + 5) == P("gap_factor_short")
    assert mvlib.gap_factor(k, b - 5, b + long_ + 5) == 0.0
    assert np.all(k.edge[b:b + long_] == 0)  # the ends of a long gap are segment edges for the warm-up


def test_edge_factor_and_warm_up():
    n = mvlib.frames(4.0)
    z = np.zeros(n)
    k = mvlib.smooth(Track("p", z, z, np.full(n, 0.3)))
    e0 = mvlib.EDGE_ZERO_FRAMES
    assert all(mvlib.edge_factor(k, t) == 0.0 for t in range(e0)) and mvlib.edge_factor(k, e0) == 1.0 / mvlib.K_EDGE[e0]
    assert mvlib.edge_factor(k, n // 2) == 1.0 and mvlib.edge_factor(k, n - 1) == 0.0
    assert mvlib.edge_factor(k, mvlib.EDGE_FRAMES) == 1.0 and mvlib.edge_factor(k, mvlib.EDGE_FRAMES - 1) < 1.0
    assert k.k_edge[0] == P("k_edge")[0] and k.k_edge[n // 2] == 1.0
    assert np.all(np.diff(k.k_edge[: mvlib.EDGE_FRAMES + 1]) <= 0)  # the inflation only falls away from the edge


@AT_REF
def test_calibrated_sigma_covers_the_velocity_error():
    """MP-09 / MP-06 on the synthetic noise at 29.97 fps, 200 still tracks at sigma_p 0.3: the calibrated sigma
    (k_cal x sqrt(var_v) x k_edge) is at least the rms velocity error at the edge-zero frame, through the warm-up and
    in the interior (measured 11 Nov: ratio 0.33 at 5 frames, 0.62 at 10, 0.85 interior)."""
    rng = np.random.default_rng(1)
    n = 150
    err, sig = [], []
    for _ in range(200):
        k = mvlib.smooth(sim.observe(np.zeros(n), np.zeros(n), 0.3, rng, oid="p"))
        err.append(k.vx)
        sig.append(k.sigma_speed)
    err, sig = np.array(err), np.array(sig)
    for e in (mvlib.EDGE_ZERO_FRAMES, 10, 14, n // 2):
        ratio = float(np.sqrt(np.mean(err[:, e] ** 2)) / np.mean(sig[:, e]))
        assert 0.2 <= ratio <= 1.0, (e, ratio)


def test_feature_validity_gates():
    n = mvlib.frames(3.0) + 1
    t = np.arange(n) * DT

    def kin(v):
        return mvlib.smooth(Track("p", v * t, np.zeros(n), np.full(n, 0.05)))

    m = n // 2
    for name, attr in (("heading_min_speed_mps", "heading"), ("accel_min_speed_mps", "accel_along"),
                       ("turn_min_speed_mps", "turn_rate")):
        assert np.isnan(getattr(kin(P(name) - 0.2), attr)[m]), name
        assert np.isfinite(getattr(kin(P(name) + 0.2), attr)[m]), name


def test_hysteresis_enter_stay_minimum_and_bridge():
    n = 60
    enter = np.zeros(n, dtype=bool)
    stay = np.zeros(n, dtype=bool)
    enter[10] = True
    stay[10:20] = True
    assert mvlib.hysteresis(enter, stay, 0.0) == [(10, 19)]
    # the minimum is an elapsed duration: (last - first) x DT
    assert mvlib.hysteresis(enter, stay, 9 * DT) == [(10, 19)] and mvlib.hysteresis(enter, stay, 9 * DT + 1e-3) == []
    stay[20:23] = False
    stay[23:30] = True
    assert mvlib.hysteresis(enter, stay, 0.0) == [(10, 19)]
    assert mvlib.hysteresis(enter, stay, 0.0, max_gap_frames=3) == [(10, 29)]
    assert mvlib.hysteresis(enter, stay, 0.0, max_gap_frames=2) == [(10, 19)]
    # a run needs an enter frame; stay alone never starts one
    assert mvlib.hysteresis(np.zeros(n, dtype=bool), stay, 0.0) == []


def test_window_conf_and_probabilities():
    p = np.array([0.2, np.nan, 0.6, 1.4])
    assert mvlib.window_conf(p, 0, 2) == pytest.approx(0.4) and mvlib.window_conf(p, 1, 1) == 0.0
    assert mvlib.window_conf(p, 3, 3) == 1.0
    assert float(mvlib.p_below(1.0, 1.0, 0.3)) == pytest.approx(0.5)
    assert float(mvlib.p_below(0.4, 1.0, 0.3)) == pytest.approx(float(mvlib.phi(2.0)))
    assert float(mvlib.p_above(0.4, 1.0, 0.3)) == pytest.approx(1 - float(mvlib.phi(2.0)))


def test_holder_uses_the_raw_ball_and_hold_r():
    n = mvlib.frames(2.0)
    z = np.zeros(n)
    r = P("hold_r_m")
    tracks = [Track("A", z, z, np.full(n, 0.1), team="O", role="player"),
              Track("D", z + 0.2, z, np.full(n, 0.1), team="D", role="player"),
              Track("ball", np.where(np.arange(n) < n // 2, r - 0.1, r + 0.1), z, np.full(n, 0.1), role="ball")]
    sc = mvlib.build_scene(tracks)
    assert set(sc.holder[: n // 2]) == {"A"} and set(sc.holder[n // 2:]) == {None}


# --------------------------------------------------------------------------------------
# MB-02: time base
# --------------------------------------------------------------------------------------
def test_dt_for_known_and_other_rates():
    assert mvlib.dt_for() == 1001 / 30000 == mvlib.DT_REF
    assert mvlib.dt_for(29.97) == 1001 / 30000 and mvlib.dt_for("59.94") == 1001 / 60000
    assert mvlib.dt_for(25) == 1 / 25 and mvlib.dt_for(60) == 1 / 60 and mvlib.dt_for(48) == 1 / 48
    with pytest.raises(ValueError):
        mvlib.dt_for(0)


def _frame_unit_params(family):
    return re.findall(r"^\s+(\w+): \{value: [^,]+, unit: ['\"]?frames", (GRAMMAR / f"{family}.yaml").read_text(), re.M)


def test_no_frame_count_parameter_in_the_converted_families():
    """A duration is stated in seconds; a frame count is derived from the input rate (MP-02)."""
    for fam in CONVERTED:
        assert _frame_unit_params(fam) == [], fam
    for name, p in MEAS["params"].items():
        assert not str(p["unit"]).startswith("frames"), name


def test_frame_count_parameters_of_the_other_families_only_go_down():
    """Tracked, not converted in the batch of 11 Nov: the count per family may not rise above the recorded one."""
    cap = MEAS["time_base"]["frame_unit_params_open"]["max_count"]
    assert set(cap) == set(FAMILIES) - set(CONVERTED)
    for fam, n in cap.items():
        assert len(_frame_unit_params(fam)) <= n, (fam, len(_frame_unit_params(fam)), n)


def _run(code_or_script, fps, timeout=1500):
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    env.pop("MOVEMENT_FPS", None)
    if fps is not None:
        env["MOVEMENT_FPS"] = str(fps)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "tools/specgen/movement"), env.get("PYTHONPATH", "")])
    out = subprocess.run([sys.executable] + code_or_script, capture_output=True, text=True, env=env, timeout=timeout,
                         cwd=str(ROOT))
    assert out.returncode == 0, out.stderr[-2000:]
    return out.stdout


def test_rate_59_94_counts_double_and_seconds_stay():
    code = ("import json, mvlib; print(json.dumps(dict(dt=mvlib.DT, re=mvlib.REINIT_AFTER, ef=mvlib.EDGE_FRAMES, "
            "ez=mvlib.EDGE_ZERO_FRAMES, ms=mvlib.MIN_SEGMENT_FRAMES, f03=mvlib.frames(0.3), f01=mvlib.frames(0.1), "
            "ke=mvlib.K_EDGE)))")
    hi = json.loads(_run(["-c", code], 59.94))
    lo = json.loads(_run(["-c", code], None))
    assert hi["dt"] == 1001 / 60000 and lo["dt"] == 1001 / 30000
    for key in ("re", "ef", "ez", "ms", "f03", "f01"):
        assert hi[key] == 2 * lo[key], key
    # the edge inflation is read by time from the edge: the same factor at the same time
    for e, v in lo["ke"].items():
        assert hi["ke"][str(2 * int(e))] == pytest.approx(v)
    assert all(hi["ke"][str(e)] >= hi["ke"][str(e + 1)] for e in range(hi["ef"] - 1))


def _match(a_rows, b_rows, tol):
    """Rows of a matched in b by (family, scene, kind, actors) and |t0| within tol seconds."""
    idx = collections.defaultdict(list)
    for r in b_rows:
        idx[tuple(r[:4])].append(r[4])
    hit = collections.Counter()
    tot = collections.Counter()
    for r in a_rows:
        tot[r[0]] += 1
        cand = idx[tuple(r[:4])]
        j = min(range(len(cand)), key=lambda j: abs(cand[j] - r[4]), default=None)
        if j is not None and abs(cand[j] - r[4]) <= tol:
            cand.pop(j)
            hit[r[0]] += 1
    return {f: (hit[f], tot[f]) for f in tot}


def test_rate_59_94_same_events_at_the_same_times_without_noise():
    """The seconds conversion, isolated from the noise model: on the families' own test scenes with the synthetic
    noise switched off, the kinematics, ball_actions and transition detectors give the same events at 59.94 fps as
    at 29.97 fps, t0 within 0.1 s. Measured 11 Nov: ball_actions 785 of 785, transition 578 of 579 (580 at 59.94),
    kinematics 125 of 127 (131 at 59.94; the differences sit at conf 0.4-0.5: the filter covariance is smaller at
    59.94, and a peak_speed anchor on a plateau moves).
    This proves that windows keep their seconds; it says nothing about thresholds under 59.94 fps noise."""
    script = [str(ROOT / "tests" / "movement" / "_rate_dump.py")]
    lo = json.loads(_run(script, None))
    hi = json.loads(_run(script, 59.94))
    assert lo["dt"] == 1001 / 30000 and hi["dt"] == 1001 / 60000
    fwd = _match(lo["rows"], hi["rows"], 0.1)
    back = _match(hi["rows"], lo["rows"], 0.1)
    need = {"ball_actions": 0.99, "transition": 0.99, "kinematics": 0.95}
    for fam, share in need.items():
        assert fwd[fam][1] > 100, (fam, fwd[fam])
        assert fwd[fam][0] / fwd[fam][1] >= share, ("29.97 events missing at 59.94", fam, fwd[fam])
        assert back[fam][0] / back[fam][1] >= share, ("59.94 events missing at 29.97", fam, back[fam])


def test_time_base_statement_is_complete():
    tb = MEAS["time_base"]
    for key in ("rule", "reference_rate", "recording_standard", "resampling", "what_changes_at_59_94",
                "evidence_covers", "evidence_does_not_cover", "frame_unit_params_open"):
        assert tb.get(key), key
    assert tb["reference_rate"]["den"] / tb["reference_rate"]["num"] == mvlib.DT_REF
    assert any("59.94" in s for s in tb["evidence_does_not_cover"])
    for fam in CONVERTED:
        head = (GRAMMAR / f"{fam}.yaml").read_text().split("\nitems:")[0]
        assert "MP-02" in head and "measurement.yaml" in head, fam


# --------------------------------------------------------------------------------------
# MB-07 lint: a number written next to a parameter name in a rule text must be the parameter's value
# --------------------------------------------------------------------------------------
def _text_param_mismatches(family):
    doc = yaml.safe_load((GRAMMAR / f"{family}.yaml").read_text())
    common = (doc.get("common") or {}).get("params") or {}
    out = []
    for it in doc["items"]:
        params = dict(common)
        params.update(it.get("params") or {})
        for field in ("rule", "t0", "noise_notes", "noise", "confidence"):
            text = it.get(field)
            if not isinstance(text, str):
                continue
            for name, pv in params.items():
                if not isinstance(pv, dict) or isinstance(pv.get("value"), (bool, str, list, type(None))):
                    continue
                pat = r"(?<![\w.])" + re.escape(name) + r"(?![\w])\s*(?:\(|=|of)?\s*(-?\d+(?:\.\d+)?)(?!\d)(?!\.\d)(?!\s*->)"
                for m in re.finditer(pat, text):
                    if abs(float(m.group(1)) - float(pv["value"])) > 1e-9:
                        out.append((it["id"], field, name, pv["value"], m.group(0)))
    return out


@pytest.mark.parametrize("family", CONVERTED)
def test_rule_text_numbers_agree_with_named_params(family):
    assert _text_param_mismatches(family) == []


def test_rule_text_lint_catches_a_drifted_number(tmp_path, monkeypatch):
    text = (GRAMMAR / "kinematics.yaml").read_text()
    assert "while P >= p_backdate (0.2, KIN2-CURVE)" in text
    (tmp_path / "kinematics.yaml").write_text(text.replace("while P >= p_backdate (0.2, KIN2-CURVE)",
                                                           "while P >= p_backdate (0.5, KIN2-CURVE)"))
    monkeypatch.setattr(sys.modules[__name__], "GRAMMAR", tmp_path)
    assert [m[:3] for m in _text_param_mismatches("kinematics")] == [("curved_run", "rule", "p_backdate")]
