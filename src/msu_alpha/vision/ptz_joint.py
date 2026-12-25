"""Joint adjustment of a game's clicked keyframes (amendment of 2026-12-26 to results/vision/decisions/02-court-registration.md).

The method of ptz.py fits every keyframe's pan, tilt and focal length to its own 4 to 6 clicks. Here one least-squares
solve per game holds all of them together: one free centre C; pan, tilt and focal length per clicked still AND per
unclicked midcourt BRIDGE frame; clicks at CLICK_PX, picture-to-picture point matches at MATCH_PX with a capped weight per
pair. NOT ADOPTED: ptz.py is unchanged and nothing at run time uses this module (tools/vision/ptz_joint.py measures it).

Conventions. All pixels are 1280 x 720 with ptz.PP as principal point. A solution carries C, a lean of the pan axis
(two small angles; the world is first turned by lean_matrix) and k1, a radial term that maps a pixel as seen to the pixel an
ideal lens would have given (undistort). Arms: "J" plain, "JL" with the lean (still a homography, so everything that
consumes H keeps working), "K1" with the radial term: a diagnostic only, it can not be adopted here because a lens term is
no homography. "current" is the method of ptz.solve_game.

What a solution was made from is part of it: `clicks_from` names every still whose clicks touched it, and assert_clean
raises HeldOutLeak when a held-out still is among them.

What this module can not see: an error all clicks share. Agreement of the keyframes, the accepted share, the match
residual and jack_m all stay small under it (tests/vision/test_ptz_joint.py asserts that blindness).
"""
from __future__ import annotations

import copy
import functools
import itertools

import numpy as np
from scipy import sparse
from scipy.optimize import least_squares

from msu_alpha.vision import ptz

O = np.zeros(3)
SETTINGS = {
    "click_px": 2.5, "match_px": 1.5,                    # one-sigma of a clicked coordinate, scale of a match's symmetric transfer error
    "pair_grid": [8, 5], "pair_weight_cap": 8.0,          # a pair never weighs more than this many matches
    "lean_prior_deg": 0.3,
    "board_bin_deg": 2.0, "board_px": 3.0, "board_pairs": 2,   # world directions whose matches disagree in this many pairs are changing boards
    "loop_deg": 1.0,                                      # a loop of three pictures closes within this rotation
    "focal_low": 0.6, "focal_high": 1.6, "central_ray_m": 5.0, "click_rms_px": 6.0, "click_rms_rise_px": 1.0,
    "centre_move_m": 1.0, "centre_move_sigma": 3.0,
    "min_inliers": ptz.MIN_INLIERS, "max_rms_px": ptz.MAX_MATCH_RMS_PX, "min_spread": ptz.MIN_SPREAD_SHARE, "static_px": ptz.STATIC_PX,
    "accept_m": 0.30, "jack_m": 0.30,
    "adopt_d": 0.80, "adopt_worst_fold": 1.10, "adopt_loo_rise_m": 0.02, "void_bridged": 10, "void_fold": 2,
}
ARMS = ("J", "JL", "K1")
SHAPE = (720, 1280)


class HeldOutLeak(RuntimeError):
    """A camera that should not know a still's clicks was made with them."""


def assert_clean(clicks_from, held_out) -> None:
    bad = sorted(set(clicks_from) & set(held_out))
    if bad:
        raise HeldOutLeak(f"held-out clicks entered this camera: {bad}")


def wrap(a):
    """An angle difference brought to [-pi, pi)."""
    return (np.asarray(a) + np.pi) % (2 * np.pi) - np.pi


def lean_matrix(lean) -> np.ndarray:
    """World -> leaning world: turned by lean[0] about the court's x axis, then lean[1] about its y axis (radians)."""
    a, b = float(lean[0]), float(lean[1])
    Rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    Ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    return Ry @ Rx


def undistort(px, k1: float) -> np.ndarray:
    """Seen pixels -> pixels of the ideal lens: the offset from the picture centre times 1 + k1 (offset / 640)^2."""
    d = np.asarray(px, float) - ptz.PP
    return ptz.PP + d * (1.0 + k1 * (d ** 2).sum(-1, keepdims=True) / 640.0 ** 2)


def _h3(X) -> np.ndarray:
    X = np.asarray(X, float)
    return np.hstack([X, np.zeros((len(X), 1))]) if X.shape[1] == 2 else X


# ------------------------------------------------------------------ one pair of pictures, from the pictures alone
def _kabsch(ra, rb, w=None) -> np.ndarray:
    """Rotation R with rb ~ ra @ R.T (unit rays of the two cameras' own axes)."""
    w = np.ones(len(ra)) if w is None else w
    U, _, Vt = np.linalg.svd((rb * w[:, None]).T @ ra)
    return U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt


def _cam_rays(px, f) -> np.ndarray:
    d = np.c_[(np.asarray(px, float) - ptz.PP) / f, np.ones(len(px))]
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def _pix(r, f) -> np.ndarray:
    z = np.where(r[:, 2] > 1e-9, r[:, 2], np.nan)
    return ptz.PP + f * r[:, :2] / z[:, None]


def cell_weights(px, S=SETTINGS, shape=SHAPE) -> np.ndarray:
    """min(1, cap / occupied cells) / matches in the cell, on a grid over the first picture: the weights of a pair sum to at
    most the cap, and a dense patch of matches weighs as one cell."""
    nx, ny = S["pair_grid"]; px = np.asarray(px, float)
    cell = np.clip((px[:, 0] * nx / shape[1]).astype(int), 0, nx - 1) + nx * np.clip((px[:, 1] * ny / shape[0]).astype(int), 0, ny - 1)
    _, inv, n = np.unique(cell, return_inverse=True, return_counts=True)
    return min(1.0, S["pair_weight_cap"] / len(n)) / n[inv]


def pair_model(pa, pb, S=SETTINGS):
    """The best rotation and two focal lengths for matched pixels of one rotating, zooming camera (five numbers, no click
    enters). Returns {logf (2), info (2 x 2: what the pair says about the two log focal lengths once the rotation is
    fitted), rms_px (per coordinate, in the second picture)}. A small rotation leaves the common focal length nearly free: info says so."""
    pa, pb = np.asarray(pa, float), np.asarray(pb, float); w = np.sqrt(cell_weights(pa, S)) / S["match_px"]

    def rot(x):
        return _kabsch(_cam_rays(pa, np.exp(x[0])), _cam_rays(pb, np.exp(x[1])))

    def res(x, R=None):
        R = rot(x) if R is None else R
        return np.nan_to_num(_pix(_cam_rays(pa, np.exp(x[0])) @ R.T, np.exp(x[1])) - pb, nan=1e4)
    lo, hi = np.log(600.0), np.log(12000.0); best = None
    s = np.log(max(np.linalg.norm(pb - pb.mean(0)), 1e-6) / max(np.linalg.norm(pa - pa.mean(0)), 1e-6))
    for f0 in (2000.0, 3500.0):
        x0 = np.clip([np.log(f0) - s / 2, np.log(f0) + s / 2], lo + 0.01, hi - 0.01)
        sol = least_squares(lambda x: (res(x) * w[:, None]).ravel(), x0, bounds=(lo, hi), x_scale=0.05)
        if best is None or sol.cost < best.cost:
            best = sol
    return {"logf": best.x.copy(), "info": best.jac.T @ best.jac, "rms_px": float(np.sqrt(np.mean(res(best.x) ** 2)))}


def make_edge(a: str, b: str, pa, pb, S=SETTINGS, shape=SHAPE) -> dict | None:
    """One pair of pictures as an EDGE, or None: the matched rule of ptz.keyframe_source (static matches removed, RANSAC
    homography at 3 px, at least 15 inliers, spread, 3 px rms) with one difference: the rms is that of pair_model, so
    whether a pair counts never depends on anybody's clicks."""
    import cv2
    pa, pb = np.asarray(pa, float).reshape(-1, 2), np.asarray(pb, float).reshape(-1, 2)
    tries = []
    moved = np.linalg.norm(pa - pb, axis=1) > S["static_px"] if len(pa) else np.zeros(0, bool)
    if S["min_inliers"] <= int(moved.sum()) < len(pa):
        tries.append((pa[moved], pb[moved]))
    tries.append((pa, pb))
    for a_, b_ in tries:
        if len(a_) < S["min_inliers"]:
            continue
        _, m = cv2.findHomography(b_, a_, cv2.RANSAC, 3.0)
        if m is None or int(m.sum()) < S["min_inliers"]:
            continue
        k = m.ravel().astype(bool); ia, ib = a_[k], b_[k]
        spread = min(ptz.spread_share(ia, shape), ptz.spread_share(ib, shape))
        if spread < S["min_spread"]:
            continue
        pm = pair_model(ia, ib, S)
        if pm["rms_px"] > S["max_rms_px"]:
            continue
        return {"a": a, "b": b, "pa": ia, "pb": ib, "inliers": int(k.sum()), "spread": spread, **pm}
    return None


# ------------------------------------------------------------------ the wrong-end guard, from the pictures alone
def picture_focals(edges: list[dict]) -> dict[str, float]:
    """log focal length per picture from the pairs alone: every pair is a quadratic in its two log focal lengths
    (pair_model), added up with Cauchy weights against pairs that contradict the rest, and a weak prior (2600 px, 50%)."""
    names = sorted({e[k] for e in edges for k in ("a", "b")}); ix = {n: i for i, n in enumerate(names)}
    prior, pw = np.log(2600.0), 1 / 0.5 ** 2
    w = np.ones(len(edges)); x = np.full(len(names), prior)
    for _ in range(30):
        A = pw * np.eye(len(names)); y = np.full(len(names), pw * prior)
        for e, we in zip(edges, w):
            i = [ix[e["a"]], ix[e["b"]]]; A[np.ix_(i, i)] += we * e["info"]; y[i] += we * e["info"] @ e["logf"]
        new = np.linalg.solve(A, y); done = np.abs(new - x).max() < 1e-9; x = new
        d = [x[[ix[e["a"]], ix[e["b"]]]] - e["logf"] for e in edges]
        w = np.array([1 / (1 + float(v @ e["info"] @ v) / 4.0) for v, e in zip(d, edges)])
        if done:
            break
    return {n: float(x[ix[n]]) for n in names}


class _Union:
    def __init__(self, names):
        self.p = {n: n for n in names}

    def find(self, a):
        while self.p[a] != a:
            a = self.p[a]
        return a

    def join(self, a, b):
        self.p[self.find(a)] = self.find(b)


def loop_guard(edges: list[dict], ends: dict[str, str], S=SETTINGS) -> tuple[list[dict], dict]:
    """Which pairs may enter a solve. (1) For every loop of three pictures the three relative rotations are composed; the
    loop closes when the product is within loop_deg of no rotation. The pair with the largest share of loops that fail, if
    that is more than half, is dropped (fewest inliers first among equals) and the shares are taken again, until none is
    left: one wrong pair makes the sound pairs of its loops look bad too, so they are not all dropped at once. (2) A pair in
    no loop of three is checked on the loops of four it makes with three pairs that passed (1), and dropped when more than
    half of those fail. (3) A pair in no loop of either kind is unchecked: it may not join the two ends, that is, it is
    refused when the group it makes, or already lies in, holds a "near" and a "far" still (ends) and it is not the only
    pair that ties a picture without an end to that group. No click enters; ends labels the stills only."""
    f = picture_focals(edges) if edges else {}
    R = [_kabsch(_cam_rays(e["pa"], np.exp(f[e["a"]])), _cam_rays(e["pb"], np.exp(f[e["b"]])), cell_weights(e["pa"], S)) for e in edges]
    at = {}
    for i, e in enumerate(edges):
        at[(e["a"], e["b"])] = (i, R[i]); at[(e["b"], e["a"])] = (i, R[i].T)
    names = sorted(f); loops = []

    def angle(P):
        return float(np.degrees(np.arctan2(np.linalg.norm([P[2, 1] - P[1, 2], P[0, 2] - P[2, 0], P[1, 0] - P[0, 1]]) / 2, (np.trace(P) - 1) / 2)))
    for a, b, c in itertools.combinations(names, 3):
        if (a, b) in at and (b, c) in at and (c, a) in at:
            P = at[(c, a)][1] @ at[(b, c)][1] @ at[(a, b)][1]
            loops.append(({at[(a, b)][0], at[(b, c)][0], at[(c, a)][0]}, angle(P)))
    alive = set(range(len(edges))); failed = []
    while True:
        n = {i: [0, 0] for i in alive}
        for ids, ang in loops:
            if ids <= alive:
                for i in ids:
                    n[i][0] += 1; n[i][1] += ang > S["loop_deg"]
        bad = [i for i in alive if n[i][0] and n[i][1] > n[i][0] / 2]
        if not bad:
            break
        worst = min(bad, key=lambda i: (-n[i][1] / n[i][0], edges[i]["inliers"], edges[i]["a"], edges[i]["b"]))
        alive.discard(worst); failed.append(worst)
    looped = [i for i in sorted(alive) if n[i][0]]; alone = sorted((i for i in alive if not n[i][0]), key=lambda i: (-edges[i]["inliers"], edges[i]["a"], edges[i]["b"]))
    nb = {p: set() for p in names}; failed4, four = [], []
    for i in looped:
        nb[edges[i]["a"]].add(edges[i]["b"]); nb[edges[i]["b"]].add(edges[i]["a"])
    for i in alone:
        a, b = edges[i]["a"], edges[i]["b"]
        v = [angle(at[(x, a)][1] @ at[(y, x)][1] @ at[(b, y)][1] @ R[i]) for x in sorted(nb[a] - {b}) for y in sorted((nb[b] & nb[x]) - {a})]
        if v:
            (failed4 if np.mean(np.array(v) > S["loop_deg"]) > 0.5 else four).append(i)
    free = [i for i in alone if i not in four and i not in failed4]; looped += four
    u = _Union(set(names) | set(ends))
    for i in looped:
        u.join(edges[i]["a"], edges[i]["b"])

    def kinds(root):
        return {ends[n_] for n_ in ends if u.find(n_) == root}
    refused = []; kept = set(looped)
    for i in free:
        a, b = u.find(edges[i]["a"]), u.find(edges[i]["b"])
        if (a == b or (kinds(a) and kinds(b))) and len(kinds(a) | kinds(b)) > 1:
            refused.append(i); continue
        u.join(a, b); kept.add(i)
    linked = any(ends[p] != ends[q] and u.find(p) == u.find(q) for p, q in itertools.combinations(sorted(ends), 2))
    rep = {"pairs": len(edges), "loops": len(loops), "loops_failing": sum(a > S["loop_deg"] for _, a in loops), "dropped_by_loops": len(failed) + len(failed4),
           "in_no_loop": len(alone), "of_these_passed_on_loops_of_four": len(four), "of_these_unchecked": len(free), "refused_because_unchecked_and_joining_the_ends": len(refused), "kept": len(kept), "ends_linked": bool(linked),
           "loop_angle_deg_median": round(float(np.median([a for _, a in loops])), 3) if loops else None,
           "dropped_pairs": [(edges[i]["a"], edges[i]["b"]) for i in failed + failed4], "refused_pairs": [(edges[i]["a"], edges[i]["b"]) for i in refused]}
    return [edges[i] for i in sorted(kept)], rep


# ------------------------------------------------------------------ the least-squares problem
def _project(p, t, lf, X):
    """Per-point cameras at the origin (arrays of pan, tilt, log f) and points X (N x 3) -> pixels."""
    cp, sp, ct, st, f = np.cos(p), np.sin(p), np.cos(t), np.sin(t), np.exp(lf)
    z = ct * cp * X[:, 0] + ct * sp * X[:, 1] + st * X[:, 2]
    z = np.where(z > 1e-9, z, np.nan)
    return np.stack([ptz.PP[0] + f * (-sp * X[:, 0] + cp * X[:, 1]) / z, ptz.PP[1] + f * (-st * cp * X[:, 0] - st * sp * X[:, 1] + ct * X[:, 2]) / z], 1)


def _world(p, t, lf, px):
    """Per-point cameras and pixels -> directions in the (leaning) world, not normalised."""
    cp, sp, ct, st, f = np.cos(p), np.sin(p), np.cos(t), np.sin(t), np.exp(lf)
    a, b = (px[:, 0] - ptz.PP[0]) / f, (px[:, 1] - ptz.PP[1]) / f
    return np.stack([-sp * a - st * cp * b + ct * cp, cp * a - st * sp * b + ct * sp, ct * b + st], 1)


class _Problem:
    """x = centre (3), lean (2), k1 (1), then pan, tilt, log f per picture. Lean and k1 are held at 0 unless the arm frees them."""

    def __init__(self, names, clicks, edges, arm, S):
        self.names = list(names); ix = {n: i for i, n in enumerate(self.names)}; self.S = S; self.arm = arm
        self.free = np.ones(6 + 3 * len(self.names), bool); self.free[3:5] = arm == "JL"; self.free[5] = arm == "K1"
        self.X = np.vstack([_h3(clicks[n]["court"]) for n in clicks]); self.img = np.vstack([clicks[n]["img"] for n in clicks])
        self.ci = np.concatenate([[ix[n]] * len(clicks[n]["img"]) for n in clicks]).astype(int)
        z = np.zeros((0, 2))
        self.pa = np.vstack([e["pa"] for e in edges] + [z]); self.pb = np.vstack([e["pb"] for e in edges] + [z])
        self.ia = np.concatenate([[ix[e["a"]]] * len(e["pa"]) for e in edges] + [[]]).astype(int)
        self.ib = np.concatenate([[ix[e["b"]]] * len(e["pa"]) for e in edges] + [[]]).astype(int)
        self.e = np.concatenate([[i] * len(e["pa"]) for i, e in enumerate(edges)] + [[]]).astype(int)
        self.w = np.concatenate([cell_weights(e["pa"], S) for e in edges] + [[]])

    def clicks_res(self, g, cam):
        C, lean, k1 = g[:3], g[3:5], g[5]
        px = _project(*cam[self.ci].T, (self.X - C) @ lean_matrix(lean).T)
        return np.nan_to_num((px - undistort(self.img, k1)) / self.S["click_px"], nan=1e4)

    def match_px(self, ca, cb, k1):
        """Transfer errors both ways: N x 4 pixels, for per-match cameras ca, cb."""
        ua, ub = undistort(self.pa, k1), undistort(self.pb, k1)
        return np.nan_to_num(np.hstack([_project(*cb.T, _world(*ca.T, ua)) - ub, _project(*ca.T, _world(*cb.T, ub)) - ua]), nan=1e4)

    def match_res(self, ca, cb, k1):
        """The four transfer errors scaled so that their sum of squares is the match's weighted soft-L1 cost."""
        v = self.match_px(ca, cb, k1) / (self.S["match_px"] * np.sqrt(2.0)); r2 = (v ** 2).sum(1)
        return v * np.sqrt(self.w * 2.0 / (np.sqrt(1.0 + r2) + 1.0))[:, None]                 # 2(sqrt(1+r2)-1)/r2 written without the 0/0

    def split(self, x):
        return x[:6], x[6:].reshape(-1, 3)

    def residual(self, x):
        g, cam = self.split(x)
        return np.concatenate([self.clicks_res(g, cam).ravel(), self.match_res(cam[self.ia], cam[self.ib], g[5]).ravel(), g[3:5] / np.radians(self.S["lean_prior_deg"])])

    def jacobian(self, x, h=1e-6):
        g, cam = self.split(x); nc, nm = len(self.X), len(self.pa); r, c, v = [], [], []
        rc, rm = np.arange(2 * nc), 2 * nc + np.arange(4 * nm)

        def put(rows, cols, val):
            r.append(rows); c.append(cols); v.append(val.ravel())
        for j in range(6):
            if not self.free[j]:
                continue
            d = np.zeros(6); d[j] = h
            put(rc, np.full(2 * nc, j), (self.clicks_res(g + d, cam) - self.clicks_res(g - d, cam)) / (2 * h))
            if j == 5 and nm:
                ca, cb = cam[self.ia], cam[self.ib]
                put(rm, np.full(4 * nm, 5), (self.match_res(ca, cb, g[5] + h) - self.match_res(ca, cb, g[5] - h)) / (2 * h))
        for j in range(3):
            d = np.zeros(3); d[j] = h
            put(rc, np.repeat(6 + 3 * self.ci + j, 2), (self.clicks_res(g, cam + d) - self.clicks_res(g, cam - d)) / (2 * h))
            if nm:
                ca, cb = cam[self.ia], cam[self.ib]
                put(rm, np.repeat(6 + 3 * self.ia + j, 4), (self.match_res(ca + d, cb, g[5]) - self.match_res(ca - d, cb, g[5])) / (2 * h))
                put(rm, np.repeat(6 + 3 * self.ib + j, 4), (self.match_res(ca, cb + d, g[5]) - self.match_res(ca, cb - d, g[5])) / (2 * h))
        n = 2 * nc + 4 * nm
        put(np.array([n, n + 1]), np.array([3, 4]), np.full(2, 1 / np.radians(self.S["lean_prior_deg"])))
        J = sparse.csr_matrix((np.concatenate(v), (np.concatenate(r), np.concatenate(c))), shape=(n + 2, len(x)))
        return J[:, np.flatnonzero(self.free)]

    def solve(self, x, max_iter=200):
        """Levenberg-Marquardt on the normal equations (the same minimum scipy's least_squares finds; the Jacobian is sparse
        and has far more rows than columns). Returns (x, cost, converged)."""
        x = np.array(x, float); k = np.flatnonzero(self.free); lam = 1e-4; f = self.residual(x); cost = float(f @ f)
        for _ in range(max_iter):
            J = self.jacobian(x); A = (J.T @ J).toarray(); y = -(J.T @ f); D = np.maximum(np.diag(A), 1e-12)
            while True:
                dx = np.linalg.solve(A + lam * np.diag(D), y); xn = x.copy(); xn[k] += dx
                fn = self.residual(xn); cn = float(fn @ fn)
                if cn <= cost:
                    break
                lam *= 5.0
                if lam > 1e12:
                    return x, cost, True                                                  # no step lowers the cost any more
            small = np.abs(dx).max() < 1e-9 or cost - cn <= 1e-14 * max(cost, 1e-12)
            x, f, cost, lam = xn, fn, cn, max(lam / 5.0, 1e-12)
            if small:
                return x, cost, True
        return x, cost, False


# ------------------------------------------------------------------ solutions
@functools.lru_cache(maxsize=128)
def _solve_game(key, court_key):
    return ptz.solve_game({n: {k: (u, v) for k, u, v in p} for n, p in key}, dict(court_key))


def solve_game(points: dict[str, dict], c: dict) -> dict:
    """ptz.solve_game, remembered per exact set of clicks and court numbers (the same fold is asked for by several arms): a pure function
    of its arguments, so remembering it can carry nothing from one fold into another. Always called in the same still order."""
    court_key = tuple(sorted((k, v) for k, v in c.items() if isinstance(v, (int, float))))
    return copy.deepcopy(_solve_game(tuple((n, tuple((k, float(u), float(v)) for k, (u, v) in points[n].items())) for n in sorted(points)), court_key))


def current_solve(points: dict[str, dict], c: dict, S=SETTINGS) -> dict:
    """The method in use (ptz.solve_game: names, kept stills, centre, every still fitted alone to its clicks), from exactly
    the clicks given: {still: {point name: (u, v)}}. Everything a fold needs is made here from the fold's own clicks,
    including the names, which stills are kept, and the start of the centre."""
    s = solve_game(points, c); al = {**s["frames"], **s["few"]}
    clicks = {k: {"court": al[k]["court"], "img": al[k]["img"]} for k in sorted(al)}
    cams = {k: (al[k]["pan"], al[k]["tilt"], al[k]["f"]) for k in sorted(al)}
    full = {k: clicks[k] for k in clicks if k in s["frames"]}
    P = _Problem(sorted(full), full, [], "J", S); x = np.concatenate([s["C"], O, np.concatenate([[*cams[k][:2], np.log(cams[k][2])] for k in sorted(full)])])
    J = P.jacobian(x); cov = np.linalg.pinv((J.T @ J).toarray())[:3, :3]
    return {"arm": "current", "C": np.asarray(s["C"], float), "lean": np.zeros(2), "k1": 0.0, "cams": cams, "clicks": clicks, "cov_C": cov,
            "click_rms": {k: al[k]["rms_px"] for k in al}, "clicks_from": frozenset(points), "stills_dropped": [d[0] for d in s["dropped"]],
            "f_range": [S["focal_low"] * min(v[2] for v in cams.values()), S["focal_high"] * max(v[2] for v in cams.values())], "fallback": None, "flagged": {}}


def court_in_camera_axes(sol: dict, X) -> np.ndarray:
    """Court points relative to the centre, in the leaning world the pans and tilts are counted in."""
    return (_h3(X) - sol["C"]) @ lean_matrix(sol["lean"]).T


def click_fit(sol: dict, court, img):
    """(pan, tilt, f, rms px) of one picture from its own clicks under a solution's centre, lean and lens."""
    return ptz.fit_points(O, court_in_camera_axes(sol, court), undistort(img, sol["k1"]))


def click_rms(sol: dict, cam, court, img) -> float:
    d = ptz.project(O, *cam, court_in_camera_axes(sol, court)) - undistort(img, sol["k1"])
    return float(np.sqrt(np.mean(np.nan_to_num(d, nan=1e4) ** 2)))


def floor(sol: dict, cam, px) -> np.ndarray:
    """Floor points (metres) a solution's camera sees at pixels; NaN where the ray does not come down."""
    d = ptz.rays(*cam, undistort(px, sol["k1"])) @ lean_matrix(sol["lean"])
    t = -sol["C"][2] / np.where(d[:, 2] > 1e-9, d[:, 2], np.nan)
    return sol["C"][:2] + d[:, :2] * t[:, None]


def homography(sol: dict, cam) -> np.ndarray:
    """Court -> picture, for the arms that are homographies (not K1)."""
    if sol["k1"]:
        raise ValueError("a lens term is not a homography")
    K = np.array([[cam[2], 0, ptz.PP[0]], [0, cam[2], ptz.PP[1]], [0, 0, 1.0]]); R = ptz.rotation(cam[0], cam[1]) @ lean_matrix(sol["lean"])
    H = K @ np.stack([R[:, 0], R[:, 1], -R @ sol["C"]], 1)
    return H / H[2, 2]


def camera_gate(sol: dict, cam, c: dict, S=SETTINGS) -> str | None:
    """Why a camera is refused, or None: focal length outside the range of the clicked ones (f_range, set from the clicks-only
    solve of the same clicks), or a central ray that does not meet the floor near the court. Refused, never clamped."""
    if not np.isfinite(cam).all() or not sol["f_range"][0] <= cam[2] <= sol["f_range"][1]:
        return "focal"
    x, y = floor(sol, cam, np.array([ptz.PP]))[0]; m = S["central_ray_m"]
    ok = np.isfinite([x, y]).all() and abs(x) <= c["sideline_x_m"] + m and c["end_line_y_m"] - m <= y <= c["far_end_line_y_m"] + m
    return None if ok else "central_ray"


def _start_cameras(cur: dict, edges: list[dict]) -> dict[str, tuple]:
    """A start for every picture that is connected to a clicked one: strongest pair first, outwards from the clicked stills."""
    cams = dict(cur["cams"])
    while True:
        best = max((e for e in edges if (e["a"] in cams) != (e["b"] in cams)), key=lambda e: (e["inliers"], e["a"], e["b"]), default=None)
        if best is None:
            return cams
        known, new, pk, pn = ("a", "b", "pa", "pb") if best["a"] in cams else ("b", "a", "pb", "pa")
        cams[best[new]] = ptz.fit_points(O, ptz.rays(*cams[best[known]], best[pk]), best[pn])[:3]


def _changing_boards(P: _Problem, x, edges, S) -> np.ndarray:
    """Matches (True = drop) in world directions whose median residual is above board_px in board_pairs pairs or more."""
    g, cam = P.split(x)
    r = np.sqrt((P.match_px(cam[P.ia], cam[P.ib], g[5]) ** 2).sum(1) / 2)
    d = _world(*cam[P.ia].T, undistort(P.pa, g[5])); b = S["board_bin_deg"]
    key = np.stack([np.floor((np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 360) / b), np.floor(np.degrees(np.arctan2(d[:, 2], np.hypot(d[:, 0], d[:, 1]))) / b)], 1).astype(int)
    _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel(); bad = {}
    for k in np.unique(np.stack([inv, P.e], 1), axis=0):
        m = (inv == k[0]) & (P.e == k[1])
        bad[k[0]] = bad.get(k[0], 0) + (np.median(r[m]) > S["board_px"])
    drop = {k for k, n in bad.items() if n >= S["board_pairs"]}
    return np.isin(inv, sorted(drop)) if drop else np.zeros(len(inv), bool)


def joint_solve(cur: dict, edges: list[dict], c: dict, arm: str = "J", S=SETTINGS) -> dict:
    """The joint solve from a clicks-only solution of the SAME clicks (cur) and the pairs that passed loop_guard. Pictures no
    chain of pairs connects to a clicked still are left out and named (unplaced), also when the dropping of changing boards is
    what cut the chain (a pair left with one match places nothing: it leaves the focal length free). Gates: the whole game falls back to cur
    (fallback says why) when the centre moved too far, came down to the floor, or the solve did not converge; a clicked still whose
    camera fails a gate gets the fit to its own clicks under the joint centre instead and is flagged. Nothing is clamped."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}")
    edges = [e for e in edges if e["a"] not in cur["stills_dropped"] and e["b"] not in cur["stills_dropped"]]
    start = _start_cameras(cur, edges); names = sorted(start)
    used = [e for e in edges if e["a"] in start and e["b"] in start]
    unplaced = sorted({e[k] for e in edges for k in ("a", "b")} - set(start))
    x = np.concatenate([cur["C"], O, np.concatenate([[start[n][0], start[n][1], np.log(start[n][2])] for n in names])])
    P = _Problem(names, cur["clicks"], used, arm, S); x, cost, ok = P.solve(x); dropped = 0
    if used:
        bad = _changing_boards(P, x, used, S); dropped = int(bad.sum())
        if dropped:
            used = [{**e, "pa": e["pa"][~bad[P.e == i]], "pb": e["pb"][~bad[P.e == i]]} for i, e in enumerate(used)]
            used = [e for e in used if len(e["pa"])]; u = _Union(names)
            for e in used:
                if len(e["pa"]) >= 2:
                    u.join(e["a"], e["b"])
            tied = {u.find(n) for n in cur["clicks"]}; cut = [n for n in names if u.find(n) not in tied]
            if cut:                                                          # a picture nothing holds any more has no camera, not a stale one
                keep = np.array([n not in cut for n in names]); unplaced = sorted(set(unplaced) | set(cut))
                x = np.concatenate([x[:6], x[6:].reshape(-1, 3)[keep].ravel()]); names = [n for n in names if n not in cut]
                used = [e for e in used if e["a"] in names and e["b"] in names]
            P = _Problem(names, cur["clicks"], used, arm, S); x, cost, ok = P.solve(x)
    g, cam = P.split(x); r = np.sqrt((P.match_px(cam[P.ia], cam[P.ib], g[5]) ** 2).sum(1) / 2)
    sol = {**cur, "arm": arm, "C": g[:3].copy(), "lean": g[3:5].copy(), "k1": float(g[5]), "flagged": {}, "unplaced": unplaced, "cost": cost,
           "cams": {n: (float(wrap(cam[i, 0])), float(cam[i, 1]), float(np.exp(cam[i, 2]))) for i, n in enumerate(names)},
           "matches_dropped_as_changing_boards": dropped, "match_residual_px_median": float(np.median(r)) if len(r) else None, "pairs_used": len(used)}
    move = sol["C"] - cur["C"]; dist = float(np.linalg.norm(move)); u = move / max(dist, 1e-12)
    limit = max(S["centre_move_m"], S["centre_move_sigma"] * float(np.sqrt(max(u @ cur["cov_C"] @ u, 0.0))))
    sol["centre_move_m"], sol["centre_move_limit_m"] = dist, limit
    why = "not_converged" if not ok else "centre_not_above_floor" if not sol["C"][2] <= -1.0 else "centre_moved" if not dist <= limit else None
    if why:
        return {**cur, "arm": arm, "fallback": why, "unplaced": unplaced, "centre_move_m": dist, "centre_move_limit_m": limit, "rejected_C": sol["C"],
                "matches_dropped_as_changing_boards": dropped, "match_residual_px_median": sol["match_residual_px_median"], "pairs_used": len(used)}
    sol["click_rms"] = {}
    for n, k in cur["clicks"].items():
        rms = click_rms(sol, sol["cams"][n], k["court"], k["img"])
        why = camera_gate(sol, sol["cams"][n], c, S) or ("click_rms" if rms > S["click_rms_px"] or rms > cur["click_rms"][n] + S["click_rms_rise_px"] else None)
        if why:
            sol["flagged"][n] = why; *cam_, rms = click_fit(sol, k["court"], k["img"]); sol["cams"][n] = tuple(cam_)
        sol["click_rms"][n] = rms
    return sol


# ------------------------------------------------------------------ using a solution
def _side(e: dict, name: str):
    """(other picture, its pixels, this picture's pixels) of an edge."""
    return (e["b"], e["pb"], e["pa"]) if e["a"] == name else (e["a"], e["pa"], e["pb"])


def carry(sol: dict, cam, px_known, px_new, c: dict, S=SETTINGS):
    """The camera of a new picture from matches to one whose camera is known, as at run time: (camera, None) or (None, why)."""
    k1 = sol["k1"]
    pan, tilt, f, rms = ptz.fit_points(O, ptz.rays(*cam, undistort(px_known, k1)), undistort(px_new, k1))
    why = "rms" if not rms <= S["max_rms_px"] else camera_gate(sol, (pan, tilt, f), c, S)
    return ((pan, tilt, f), None) if why is None else (None, why)


def sources(sol: dict, picture: str, edges: list[dict], keyframes, c: dict, S=SETTINGS) -> dict[str, dict]:
    """What each clicked keyframe says about a picture: {keyframe: {cam, rays, px}}, runtime gates applied."""
    out = {}
    for e in edges:
        if picture in (e["a"], e["b"]):
            k, pk, pn = _side(e, picture)
            if k in keyframes and k != picture:
                cam, _ = carry(sol, sol["cams"][k], pk, pn, c, S)
                if cam is not None:
                    out[k] = {"cam": cam, "rays": ptz.rays(*sol["cams"][k], undistort(pk, sol["k1"])), "px": undistort(pn, sol["k1"])}
    return out


def register(sol: dict, src: dict[str, dict]):
    """One camera from all sources together (the fit of ptz.SequenceRegistrar), started at the source with the most matches."""
    if not src:
        return None
    best = max(sorted(src), key=lambda k: len(src[k]["px"]))
    return ptz.fit_points(O, np.vstack([s["rays"] for s in src.values()]), np.vstack([s["px"] for s in src.values()]), x0=src[best]["cam"], loss="soft_l1", f_scale=2.0)[:3]


def click_errors(sol: dict, cam, truth: dict) -> np.ndarray:
    """N x 2 metres: where the camera puts the clicked pixels minus the court points they were clicked on (inf: no floor)."""
    d = floor(sol, cam, truth["img"]) - truth["court"]
    return np.where(np.isfinite(d), d, np.inf)


def visible_floor(sol: dict, cam, c: dict, n=(16, 9), margin: float = 1.0) -> np.ndarray:
    """Pixels of a lattice that show the court (plus margin) for this camera; ptz.floor_pixels with lean and lens."""
    u, v = np.meshgrid((np.arange(n[0]) + 0.5) * SHAPE[1] / n[0], (np.arange(n[1]) + 0.5) * SHAPE[0] / n[1]); px = np.c_[u.ravel(), v.ravel()]
    X = floor(sol, cam, px)
    with np.errstate(invalid="ignore"):
        on = np.isfinite(X).all(1) & (np.abs(X[:, 0]) <= c["sideline_x_m"] + margin) & (X[:, 1] >= c["end_line_y_m"] - margin) & (X[:, 1] <= c["far_end_line_y_m"] + margin)
    return px[on]


def floor_shift(sa: dict, ca, sb: dict, cb, px) -> float:
    """Mean distance in metres between the floor points two cameras (each with its own solution) give the same pixels."""
    if len(px) == 0:
        return float("nan")
    d = np.linalg.norm(floor(sa, ca, px) - floor(sb, cb, px), axis=1)
    return float(d.mean()) if np.isfinite(d).all() else float("inf")


def jackknife(points: dict[str, dict], edges: list[dict], c: dict, arm: str = "J", S=SETTINGS) -> list[dict]:
    """The game solved once per still with that still's clicks deleted (its picture stays)."""
    out = []
    for k in sorted(points):
        try:
            out.append(joint_solve(current_solve({n: v for n, v in points.items() if n != k}, c, S), edges, c, arm, S))
        except ptz.NoCommonCentre:
            out.append(None)
    return out


def jack_m(full: dict, jacks: list[dict], picture: str, c: dict) -> float:
    """Largest visible-floor shift of a picture's camera over the jackknife solves (inf when one of them has no camera for
    it). It can NOT see an error common to all clicks: every one of the solves shares it."""
    px = visible_floor(full, full["cams"][picture], c)
    return max((floor_shift(full, full["cams"][picture], j, j["cams"][picture], px) if j is not None and picture in j["cams"] else float("inf")) for j in jacks)


def disagreement(sol: dict, src: dict[str, dict], c: dict, only=None) -> float | None:
    """Largest visible-floor distance over pairs of a picture's sources (only: a test on the pair's names); None without a pair."""
    cam = register(sol, src); pairs = [(a, b) for a, b in itertools.combinations(sorted(src), 2) if only is None or only(a, b)]
    if cam is None or not pairs:
        return None
    px = visible_floor(sol, cam, c); v = [floor_shift(sol, src[a]["cam"], sol, src[b]["cam"], px) for a, b in pairs]
    return None if np.isnan(v).any() else max(v)


# ------------------------------------------------------------------ the deciding number
def fold_points(points: dict[str, dict], held_out) -> dict[str, dict]:
    return {k: v for k, v in points.items() if k not in set(held_out)}


def chain_errors(sols: dict[str, dict], held: list[str], bridges: list[str], edges: list[dict], truth: dict, c: dict, S=SETTINGS) -> dict:
    """Section 6, step 3 and 4, for two solutions of one fold ({name: solution}): every chain kept keyframe -> bridge frame ->
    held-out still that passes the runtime gates in BOTH of them, with the same matches. Returns per solution
    {still: [error arrays n x 2]} and how many chains each refused."""
    for s in sols.values():
        assert_clean(s["clicks_from"], held)
    near = {b: [e for e in edges if b in (e["a"], e["b"])] for b in bridges}; keep = sorted(set.intersection(*(set(s["clicks"]) for s in sols.values())))
    err = {n: {} for n in sols}; refused = {n: 0 for n in sols}; chains = 0
    for b in bridges:
        into = [(k, pk, pb) for k, pk, pb in (_side(e, b) for e in near[b]) if k in keep]; out = [(t, pt, pb) for t, pt, pb in (_side(e, b) for e in near[b]) if t in held]
        for k, pk, pb in into:
            cb = {n: carry(s, s["cams"][k], pk, pb, c, S)[0] for n, s in sols.items()}
            for t, pt, pb2 in out:
                chains += 1
                ct = {n: carry(s, cb[n], pb2, pt, c, S)[0] if cb[n] is not None else None for n, s in sols.items()}
                for n in sols:
                    refused[n] += ct[n] is None
                if all(v is not None for v in ct.values()):
                    for n, s in sols.items():
                        err[n].setdefault(t, []).append(click_errors(s, ct[n], truth[t]))
    return {"errors": err, "chains": chains, "refused": refused}


def fold_error(per_still: dict[str, list[np.ndarray]]) -> tuple[float, dict[str, float]]:
    """Median over a still's clicks, then over its chains, then over the stills."""
    s = {t: float(np.median([np.median(np.linalg.norm(e, axis=1)) for e in v])) for t, v in per_still.items()}
    return (float(np.median(list(s.values()))) if s else float("nan")), s


def adoption(ratios: list[float | None], bridged: list[int], loo_rise_m: float | None, S=SETTINGS) -> dict:
    """The frozen rule. ratios: joint error / current error per fold; bridged: held-out stills reached per fold; loo_rise_m:
    median leave-one-out error minus the current method's. A void is not a miss and not a pass: nothing is adopted on it."""
    void = [w for w, b in (("too_few_stills_bridged", sum(bridged) < S["void_bridged"]), ("a_fold_with_too_few_stills", min(bridged) < S["void_fold"]),
                           ("a_fold_without_an_error", any(r is None or not np.isfinite(r) or r <= 0 for r in ratios))) if b]
    ok = [r for r in ratios if r is not None and np.isfinite(r) and r > 0]
    D = float(np.exp(np.mean(np.log(ok)))) if len(ok) == len(ratios) else None
    lines = {"D_at_most_0.80": None if D is None else D <= S["adopt_d"], "no_fold_above_1.10": None if D is None else max(ratios) <= S["adopt_worst_fold"],
             "loo_at_most_0.02_m_worse": None if loo_rise_m is None else loo_rise_m <= S["adopt_loo_rise_m"]}
    return {"D": D, "void": void, "lines": lines, "adopt": not void and all(v is True for v in lines.values())}
