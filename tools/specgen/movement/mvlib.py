"""Reference core for the movement grammar (spec tooling, not the production labeller).

Implements the measurement rules of config/movement_grammar/measurement.yaml (MP-01 .. MP-19):
segmenting, a 2-D constant-acceleration Kalman filter with RTS smoothing per segment,
derived features with validity gates, calibrated sigmas, hysteresis intervals and
probability helpers. Detectors in tools/specgen/movement/detectors/ build on it.

Every number in this module is read from that file at import (MEAS); the module holds no
numeric constant of its own. The old names (K_CAL, Q_DEFAULT, EDGE_FRAMES, K_EDGE, HOLD_R ...)
are kept as module attributes derived from it.

Frame: the named-spot attacked-rim frame (metres; rim at the origin). Time base (MP-02): one
frame interval DT per process, the reference rate 29.97 fps (DT_REF = 1001/30000 s) unless the
environment variable MOVEMENT_FPS names another input rate before import. Durations are seconds;
frame counts are derived with frames(). Elapsed durations are (n_frames - 1) * DT.
"""
from __future__ import annotations

import dataclasses
import math
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

# --------------------------------------------------------------------------------------
# Measurement rules file (MP-01 .. MP-19) and the time base (MP-02)
# --------------------------------------------------------------------------------------
MEASUREMENT_PATH = Path(__file__).resolve().parents[3] / "config" / "movement_grammar" / "measurement.yaml"
MEAS = yaml.safe_load(MEASUREMENT_PATH.read_text())


def P(name: str):
    """Value of one measurement parameter (config/movement_grammar/measurement.yaml params)."""
    return MEAS["params"][name]["value"]


_P = P  # ca_rts uses P for the covariance


def dt_for(fps=None) -> float:
    """Frame interval of an input rate (MP-02). None = the reference rate. A rate within the tolerance of a known
    rate (29.97, 59.94, 25, 30, 50, 60) gives its exact rational; any other positive rate gives 1 / rate."""
    tb = MEAS["time_base"]
    if fps is None:
        return tb["reference_rate"]["den"] / tb["reference_rate"]["num"]
    fps = float(fps)
    if not fps > 0:
        raise ValueError(f"frame rate must be positive, got {fps!r}")
    near = min(tb["known_rates"], key=lambda r: abs(r["fps"] - fps))
    if abs(near["fps"] - fps) < tb["known_rate_tolerance_fps"]:
        return near["den"] / near["num"]
    return 1.0 / fps


DT_REF = dt_for()
DT = dt_for(os.environ.get("MOVEMENT_FPS") or None)  # one time base per process, fixed at import
FPS = 1 / DT


def frames(seconds: float) -> int:
    """Number of intervals covering an elapsed time (rounded to the nearest frame of the process time base)."""
    return int(round(seconds / DT))


def _k_edge_table() -> dict:
    """MP-06 sigma inflation by frames from the nearest edge. The YAML table is given at multiples of the reference
    interval; at another rate the factor is read at the frame time by linear interpolation (1.0 from the warm-up on)."""
    tab = [float(v) for v in P("k_edge")]
    if DT == DT_REF:
        return dict(enumerate(tab))
    xp = [i * DT_REF for i in range(len(tab))] + [P("edge_warmup_s")]
    fp = tab + [1.0]
    n = frames(P("edge_warmup_s"))
    return {e: float(np.interp(e * DT, xp, fp)) for e in range(n)}


K_CAL = P("k_cal")  # MP-09 sigma inflation until measured on our footage
Q_DEFAULT = P("q_default")  # MP-04 white-jerk intensity m^2/s^5
Q_HIGH_NOISE = P("q_high_noise")  # MP-04 when median sigma_p >= TIER_SIGMA_P
TIER_SIGMA_P = P("tier_sigma_p_m")
Q_BALL = P("q_ball")  # ball: passes and catches change velocity within a frame or two (proposal; tune on data)
GATE_CHI2 = P("gate_chi2")  # MP-03 per-axis squared-innovation gate
REINIT_AFTER = max(1, frames(P("reinit_after_s")))  # MP-03: rejected frames in a row that end the run (3 at 29.97 fps)
INIT_FRAMES = max(1, frames(P("init_window_s")))  # MP-03: observed frames averaged for the first position
MIN_SEGMENT_FRAMES = frames(P("min_segment_s"))  # MP-01: minimum intervals of a segment
GAP_SHORT_S = P("gap_short_s")  # MP-05
GAP_LONG_S = P("gap_long_s")
EDGE_FRAMES = frames(P("edge_warmup_s"))  # MP-06 (15 at 29.97 fps)
EDGE_ZERO_FRAMES = frames(P("edge_zero_s"))  # MP-06: c_edge is 0 closer than this to an edge (5 at 29.97 fps)
K_EDGE = _k_edge_table()


def phi(z):
    """Standard normal CDF (vectorised)."""
    z = np.asarray(z, dtype=float)
    return 0.5 * (1.0 + np.vectorize(math.erf)(z / math.sqrt(2.0)))


# --------------------------------------------------------------------------------------
# Tracks and segments (MP-01, MP-05)
# --------------------------------------------------------------------------------------
@dataclass
class Track:
    """Raw floor observations of one object: NaN where unobserved."""
    oid: str
    x: np.ndarray
    y: np.ndarray
    sigma_p: np.ndarray  # per-frame measurement sigma (m)
    cut: np.ndarray | None = None  # True at frames that start a new camera segment
    team: str = ""
    role: str = ""  # 'player' or 'ball'
    z: np.ndarray | None = None  # optional height (m), ball only; None when the source has none

    def __post_init__(self):
        n = len(self.x)
        if self.cut is None:
            self.cut = np.zeros(n, dtype=bool)


def segments(tr: Track, max_gap_s: float = GAP_LONG_S) -> list[tuple[int, int]]:
    """Inclusive frame ranges [a, b] with no camera cut and no gap longer than max_gap_s."""
    obs = ~np.isnan(tr.x)
    out, a, last = [], None, None
    max_gap = frames(max_gap_s)
    for i in range(len(obs)):
        if tr.cut[i] and a is not None:
            out.append((a, last))
            a, last = None, None
        if obs[i]:
            if a is None:
                a = i
            elif i - last > max_gap:
                out.append((a, last))
                a = i
            last = i
    if a is not None:
        out.append((a, last))
    return [(a, b) for a, b in out if b - a >= MIN_SEGMENT_FRAMES]


# --------------------------------------------------------------------------------------
# CA Kalman + RTS (MP-03, MP-04)
# --------------------------------------------------------------------------------------
def _ca_mats(q: float, dt: float = DT):
    F1 = np.array([[1, dt, dt * dt / 2], [0, 1, dt], [0, 0, 1]])
    Q1 = q * np.array([[dt**5 / 20, dt**4 / 8, dt**3 / 6], [dt**4 / 8, dt**3 / 3, dt**2 / 2], [dt**3 / 6, dt**2 / 2, dt]])
    return F1, Q1


def ca_rts(z: np.ndarray, r: np.ndarray, q: float = Q_DEFAULT, gate: float = GATE_CHI2):
    """Smooth one axis. z: observations (NaN = missing); r: measurement variance per frame.

    Returns state means (n, 3) [p, v, a], covariances (n, 3, 3) and a rejected-outlier mask.
    MP-03 gate: a frame whose squared innovation / innovation variance exceeds `gate` is rejected. The test runs on
    this one axis (1 degree of freedom); smooth() calls it for x and for y with the same gate and joins the masks. No
    caller forms a joint 2-dof statistic. REINIT_AFTER rejected frames in a row re-initialise the state.
    """
    n = len(z)
    F, Q = _ca_mats(q)
    H = np.array([1.0, 0.0, 0.0])
    xs_f = np.zeros((n, 3)); Ps_f = np.zeros((n, 3, 3)); xs_p = np.zeros((n, 3)); Ps_p = np.zeros((n, 3, 3))
    rejected = np.zeros(n, dtype=bool)
    first = np.flatnonzero(~np.isnan(z))
    if len(first) == 0:
        return np.full((n, 3), np.nan), np.full((n, 3, 3), np.nan), rejected
    k0 = first[: min(INIT_FRAMES, len(first))]
    x = np.array([np.nanmean(z[k0]), 0.0, 0.0])
    v0, a0 = _P("init_vel_var"), _P("init_acc_var")
    P = np.diag([_P("init_pos_var_factor") * np.nanmean(r[k0]), v0, a0])
    run = 0
    for k in range(n):
        if k > 0:
            x = F @ x
            P = F @ P @ F.T + Q
        xs_p[k], Ps_p[k] = x, P
        if not np.isnan(z[k]):
            S = H @ P @ H + r[k]
            y = z[k] - H @ x
            if y * y / S > gate and run < REINIT_AFTER - 1:
                rejected[k] = True
                run += 1
            elif y * y / S > gate:
                # the run of rejections reached REINIT_AFTER: the model lost the object (identity jump or real
                # impulse). Re-initialise at the measurement with wide velocity/acceleration uncertainty.
                x = np.array([z[k], 0.0, 0.0])
                P = np.diag([r[k], v0, a0])
                rejected[k] = True
                run = 0
            else:
                run = 0
                K = P @ H / S
                x = x + K * y
                P = P - np.outer(K, H @ P)
        xs_f[k], Ps_f[k] = x, P
    xs, Ps = xs_f.copy(), Ps_f.copy()
    # DEF-T22 (minor-items pass 25 Oct): one batched inverse of the predicted covariances instead of one LAPACK call
    # per frame (each 3x3 call paid the BLAS thread start-up; batched results are bitwise identical)
    Pp_inv = np.linalg.inv(Ps_p[1:]) if n > 1 else Ps_p[:0]
    for k in range(n - 2, -1, -1):
        C = Ps_f[k] @ F.T @ Pp_inv[k]
        xs[k] = xs_f[k] + C @ (xs[k + 1] - xs_p[k + 1])
        Ps[k] = Ps_f[k] + C @ (Ps[k + 1] - Ps_p[k + 1]) @ C.T
    return xs, Ps, rejected


# --------------------------------------------------------------------------------------
# Features (MP-07, MP-09)
# --------------------------------------------------------------------------------------
@dataclass
class Kin:
    """Smoothed kinematics of one object over the whole clip (NaN outside segments)."""
    oid: str
    x: np.ndarray
    y: np.ndarray
    vx: np.ndarray
    vy: np.ndarray
    ax: np.ndarray
    ay: np.ndarray
    var_v: np.ndarray  # per-axis velocity variance (isotropic approximation)
    var_a: np.ndarray
    var_p: np.ndarray
    state: np.ndarray  # 'observed' | 'interp_short' | 'interp_long' | 'none'
    edge: np.ndarray  # frames to the nearest segment edge
    rejected: np.ndarray
    team: str = ""
    role: str = ""
    extra: dict = field(default_factory=dict)

    # ---- derived features with validity gates (MP-07) ----
    @property
    def speed(self):
        s = np.hypot(self.vx, self.vy)
        s[self.state == "interp_long"] = np.nan
        return s

    @property
    def sigma_speed(self):
        return K_CAL * np.sqrt(self.var_v) * self.k_edge

    @property
    def k_edge(self):
        return np.array([K_EDGE.get(int(e), 1.0) if e >= 0 else np.nan for e in self.edge])

    @property
    def heading(self):
        h = np.degrees(np.arctan2(self.vy, self.vx))
        h[~(self.speed >= P("heading_min_speed_mps"))] = np.nan
        return h

    @property
    def accel_along(self):
        s = self.speed
        a = (self.vx * self.ax + self.vy * self.ay) / np.where(s > 0, s, np.nan)
        a[~(s >= P("accel_min_speed_mps"))] = np.nan
        return a

    @property
    def turn_rate(self):
        s2 = self.vx**2 + self.vy**2
        tr = np.degrees((self.vx * self.ay - self.vy * self.ax) / np.where(s2 > 0, s2, np.nan))
        tr[~(np.sqrt(s2) >= P("turn_min_speed_mps"))] = np.nan
        return tr

    @property
    def curvature(self):
        return np.abs(np.radians(self.turn_rate)) / self.speed

    @property
    def r(self):
        return np.hypot(self.x, self.y)

    @property
    def v_r(self):
        """Velocity toward the rim (positive = toward)."""
        rr = self.r
        return -(self.vx * self.x + self.vy * self.y) / np.where(rr > 0, rr, np.nan)

    @property
    def stationary_s2(self):
        """MP-09 significance statistic s2 = v^T P_v^-1 v (chi-square 2 dof under v = 0)."""
        return (self.vx**2 + self.vy**2) / ((K_CAL**2) * self.var_v)


def smooth(tr: Track, q: float | None = None) -> Kin:
    """Run CA-RTS on every segment of a track and return per-frame kinematics."""
    n = len(tr.x)
    if q is None:
        med = np.nanmedian(tr.sigma_p) if np.any(~np.isnan(tr.sigma_p)) else P("default_sigma_p_m")
        q = Q_BALL if tr.role == "ball" else (Q_HIGH_NOISE if med >= TIER_SIGMA_P else Q_DEFAULT)
    out = {k: np.full(n, np.nan) for k in ("x", "y", "vx", "vy", "ax", "ay", "var_v", "var_a", "var_p")}
    state = np.array(["none"] * n, dtype=object)
    edge = np.full(n, -1)
    rejected = np.zeros(n, dtype=bool)
    obs = ~np.isnan(tr.x)
    for a, b in segments(tr):
        sl = slice(a, b + 1)
        rvar = np.where(np.isnan(tr.sigma_p[sl]), P("default_sigma_p_m") ** 2, tr.sigma_p[sl] ** 2)
        xs, Px, rx = ca_rts(tr.x[sl], rvar, q)
        ys, Py, ry = ca_rts(tr.y[sl], rvar, q)
        out["x"][sl], out["vx"][sl], out["ax"][sl] = xs[:, 0], xs[:, 1], xs[:, 2]
        out["y"][sl], out["vy"][sl], out["ay"][sl] = ys[:, 0], ys[:, 1], ys[:, 2]
        out["var_p"][sl] = (Px[:, 0, 0] + Py[:, 0, 0]) / 2
        out["var_v"][sl] = (Px[:, 1, 1] + Py[:, 1, 1]) / 2
        out["var_a"][sl] = (Px[:, 2, 2] + Py[:, 2, 2]) / 2
        rejected[sl] = rx | ry
        idx = np.arange(a, b + 1)
        edge[sl] = np.minimum(idx - a, b - idx)
        # gap classification (MP-05)
        seg_obs = obs[sl]
        st = np.where(seg_obs, "observed", "interp_short").astype(object)
        run_start = None
        for k, o in enumerate(list(seg_obs) + [True]):
            if not o and run_start is None:
                run_start = k
            elif o and run_start is not None:
                if (k - run_start) * DT > GAP_SHORT_S:
                    st[run_start:k] = "interp_long"
                    for j in range(run_start, k):  # gap edges count as segment edges for warm-up
                        edge[a + j] = 0
                run_start = None
        state[sl] = st
    return Kin(tr.oid, out["x"], out["y"], out["vx"], out["vy"], out["ax"], out["ay"], out["var_v"], out["var_a"],
               out["var_p"], state, edge, rejected, tr.team, tr.role)


# --------------------------------------------------------------------------------------
# Intervals and probabilities (MP-10, MP-11, MP-16)
# --------------------------------------------------------------------------------------
@dataclass
class Event:
    """One detected instance of a primitive, action or set component."""
    kind: str
    actors: dict
    t0: int  # reference frame
    start: int
    end: int  # inclusive
    conf: float
    attrs: dict = field(default_factory=dict)
    # emitting family (set by family_event; "" for an event built outside a detector module, e.g. a test fixture).
    # Not part of equality: two events with the same content are equal whoever built them.
    family: str = field(default="", compare=False)

    @property
    def duration_s(self):
        return (self.end - self.start) * DT


# --------------------------------------------------------------------------------------
# One owner per event kind (config/movement_grammar/ownership.yaml)
# --------------------------------------------------------------------------------------
OWNERSHIP_PATH = Path(__file__).resolve().parents[3] / "config" / "movement_grammar" / "ownership.yaml"
FAMILIES = ("kinematics", "screens", "cuts", "ball_actions", "bigs", "defense", "transition", "composition")
UNREGISTERED: set = set()  # (family, kind) emitted by a detector module without an ownership entry for that family
_OWNERSHIP: dict = {}


class _UniqueKeyLoader(yaml.SafeLoader):
    """YAML loader that refuses a mapping with a repeated key (a kind or id listed twice would silently lose one owner)."""


def _unique_mapping(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def load_ownership(path=None, refresh: bool = False) -> dict:
    """The cross-family ownership table: {'doc': the YAML, 'kinds': {kind: owner family}, 'patterns': [(prefix, owner)]}."""
    key = str(path or OWNERSHIP_PATH)
    if refresh or key not in _OWNERSHIP:
        doc = yaml.load(Path(key).read_text(), Loader=_UniqueKeyLoader)
        _OWNERSHIP[key] = {
            "doc": doc,
            "kinds": {k: v["owner"] for k, v in doc["kinds"].items()},
            "patterns": [(p["prefix"], p["owner"]) for p in doc.get("kind_patterns", [])],
        }
    return _OWNERSHIP[key]


def kind_owner(kind: str, table: dict | None = None):
    """Owning family of an event kind, or None when the table has no entry for it."""
    t = table or load_ownership()
    if kind in t["kinds"]:
        return t["kinds"][kind]
    for prefix, owner in t["patterns"]:
        if kind.startswith(prefix):
            return owner
    return None


def family_event(family: str):
    """Event constructor of one family. Every detector module builds its events through it:
    `Event = mvlib.family_event("<family>")`. It stamps Event.family and, when the ownership table does not give the
    kind to this family, records (family, kind) in UNREGISTERED (tests/movement/conftest.py fails the test that did
    it). It never raises unless MOVEMENT_OWNERSHIP_STRICT=1, so a run on real data is not lost to a missing entry."""
    assert family in FAMILIES, family

    def make(*args, **kwargs) -> Event:
        ev = Event(*args, **kwargs)
        ev.family = family
        if kind_owner(ev.kind) != family:
            UNREGISTERED.add((family, ev.kind))
            if os.environ.get("MOVEMENT_OWNERSHIP_STRICT") == "1":
                raise ValueError(f"{family} emitted kind {ev.kind!r}; ownership.yaml gives it to {kind_owner(ev.kind)!r}")
        return ev

    make.family = family
    return make


def copy_event(ev: Event, **changes) -> Event:
    """A copy of an event with some fields replaced, for a detector that needs an input event (another family's
    screen or cut) with a changed frame offset or confidence. The copy keeps the kind and the family of the original:
    it is not a new emission of the copying family, so the ownership check does not see it."""
    return dataclasses.replace(ev, **changes)


def hysteresis(enter: np.ndarray, stay: np.ndarray, min_s: float, max_gap_frames: int = 0) -> list[tuple[int, int]]:
    """Intervals that start where `enter` is true and continue while `stay` is true.

    NaN-safe: pass boolean arrays (False where invalid). Intervals shorter than min_s elapsed
    are dropped; gaps of <= max_gap_frames inside an interval are bridged.
    """
    n = len(enter)
    out, k = [], 0
    while k < n:
        if enter[k]:
            a = k
            gap = 0
            j = k + 1
            last = k
            while j < n:
                if stay[j]:
                    last, gap = j, 0
                elif gap < max_gap_frames:
                    gap += 1
                else:
                    break
                j += 1
            if (last - a) * DT >= min_s - 1e-9:
                out.append((a, last))
            k = max(j, last + 1)
        else:
            k += 1
    return out


def p_below(value, thr, sigma):
    """P(true value < thr) given estimate and sigma (MP-10)."""
    return phi((thr - np.asarray(value)) / np.maximum(np.asarray(sigma), 1e-6))


def p_above(value, thr, sigma):
    return phi((np.asarray(value) - thr) / np.maximum(np.asarray(sigma), 1e-6))


def window_conf(p: np.ndarray, a: int, b: int) -> float:
    """Confidence that a per-frame condition held over [a, b] (MP-16 P_cond): the window mean of the per-frame
    probability over the valid frames, clipped to [0, 1]. No effective-sample correction is applied here (MP-12: a
    family that needs the sigma of a window mean divides by sqrt(max(1, T / corr_time)) itself)."""
    seg = np.asarray(p[a:b + 1], dtype=float)
    seg = seg[~np.isnan(seg)]
    if len(seg) == 0:
        return 0.0
    return float(np.clip(np.mean(seg), 0.0, 1.0))


def edge_factor(k: Kin, t: int) -> float:
    e = k.edge[t]
    return 0.0 if e < 0 or e < EDGE_ZERO_FRAMES else 1.0 / K_EDGE.get(int(e), 1.0)


def gap_factor(k: Kin, a: int, b: int) -> float:
    st = set(k.state[a:b + 1])
    if "interp_long" in st or "none" in st:
        return 0.0
    if "interp_short" in st:
        return P("gap_factor_short")
    return 1.0


def dist(ka: Kin, kb: Kin) -> np.ndarray:
    return np.hypot(ka.x - kb.x, ka.y - kb.y)


def sigma_dist(ka: Kin, kb: Kin, common: float = 0.0) -> np.ndarray:
    """MP-19 pair-distance sigma; `common` is the shared calibration variance to subtract."""
    v = ka.var_p + kb.var_p - 2 * common
    return K_CAL * np.sqrt(np.maximum(v, 1e-6))


def closing_speed(ka: Kin, kb: Kin) -> np.ndarray:
    """Rate at which the distance a-b shrinks (positive = closing)."""
    dx, dy = kb.x - ka.x, kb.y - ka.y
    d = np.hypot(dx, dy)
    ex, ey = dx / np.where(d > 0, d, np.nan), dy / np.where(d > 0, d, np.nan)
    return -((kb.vx - ka.vx) * ex + (kb.vy - ka.vy) * ey)


# --------------------------------------------------------------------------------------
# Scene: everything a detector may read for one clip
# --------------------------------------------------------------------------------------
@dataclass
class Scene:
    """Smoothed kinematics of all players and the ball for one clip, in the attacked-rim frame.

    offense / defense: lists of object ids. holder[t]: id of the offensive player in control of
    the ball at frame t, or None (flight, loose, unknown). Built by build_scene().
    """
    kins: dict
    offense: list
    defense: list
    ball: Kin | None
    holder: np.ndarray
    n: int
    ball_raw: tuple | None = None  # (x, y) raw ball observations; holder logic uses these (MP-15)
    ball_z: np.ndarray | None = None  # raw ball height (m) when the source provides it, else None

    def k(self, oid):
        return self.kins[oid]

    def players(self):
        return self.offense + self.defense


HOLD_R = P("hold_r_m")  # MP-15: ball within this distance of a player's reference point = in that player's control


def build_scene(tracks, offense_team="O", q=None):
    """Smooth every track and infer the ball holder per frame (nearest offensive player within HOLD_R)."""
    kins = {tr.oid: smooth(tr, q) for tr in tracks}
    ball = kins.pop("ball", None)
    braw = next(((t.x, t.y) for t in tracks if t.oid == "ball"), None)
    bz = next((t.z for t in tracks if t.oid == "ball"), None)
    off = [t.oid for t in tracks if t.role != "ball" and t.team == offense_team]
    dfn = [t.oid for t in tracks if t.role != "ball" and t.team != offense_team]
    n = len(tracks[0].x)
    holder = np.array([None] * n, dtype=object)
    if braw is not None:
        bxr, byr = braw
        for t in range(n):
            if np.isnan(bxr[t]):
                continue
            best, bd = None, HOLD_R
            for o in off:
                kk = kins[o]
                d = math.hypot(bxr[t] - kk.x[t], byr[t] - kk.y[t]) if not np.isnan(kk.x[t]) else 9e9
                if d <= bd:
                    best, bd = o, d
            holder[t] = best
    return Scene(kins, off, dfn, ball, holder, n, braw, bz)
