#!/usr/bin/env python3
"""Does one joint solve of a game's clicked keyframes beat fitting each alone? (amendment of 2026-12-26 to decision record 02)

  PYTHONPATH=src python tools/vision/ptz_joint.py selftest                                      # made-up games, known cameras, no footage
  PYTHONPATH=src python tools/vision/ptz_joint.py bridges --keyframes KEYFRAMES.json --rows-dir PRIVATE_ROWS --out-dir PRIVATE_OUT
  PYTHONPATH=src python tools/vision/ptz_joint.py matches --game G32 --keyframes KEYFRAMES.json --clips-dir DIR/G32 --out-dir PRIVATE_OUT   # then G35
  PYTHONPATH=src python tools/vision/ptz_joint.py decide --keyframes KEYFRAMES.json --out-dir PRIVATE_OUT --summary results/vision/ptz_joint_g32_g35.json

The order is the rule. `bridges` picks the unclicked midcourt frames from the stored per-frame rows and FREEZES them with
every setting (ptz_joint.SETTINGS) under one hash; `matches` takes those single pictures out of the clips (never a whole
clip) and stores the SIFT matches of still-still and bridge-still pairs; `decide` compares the current method with the
joint arms and runs ONCE: it refuses when its private record exists, or when the settings are not the frozen ones.

What `decide` measures, per fold (a game and the end of the court whose clicks are ALL removed, names and start values
included): the error in metres at the removed clicks, reached by kept keyframe -> bridge frame -> held-out still, with
identical matches in every arm. D is the geometric mean over the four folds of joint error / current error. Beside it, the
ordinary leave-one-out error (neither the still nor any frame of its clip enters). The two settings are never pooled:
"clicks_out_picture_in" and "clicks_out_picture_out".

Used knowledge that is not a click of the fold, all of it disclosed in the summary: the bridge frames were selected with
stored cameras; which end a still shows is a label frozen with them; the one still that record 02 found not to be the
main camera (NOT_MAIN) is left out by name. Private: matches, cameras, per-still errors with names. Public: aggregates.
"""
import argparse, hashlib, importlib.util, itertools, json, os, pickle, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from msu_alpha.vision import court, ptz, ptz_joint as pj

_spec = importlib.util.spec_from_file_location("ptz_sequence", Path(__file__).with_name("ptz_sequence.py"))
seq = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(seq)

GAMES = ("G32", "G35")
NOT_MAIN = {"G35": ("Nebraska_24",)}       # record 02: a floor-level replay camera, to be left out of every fit
BRIDGE = {"probe_px": [640, 400], "sources_within_m": 2.0, "per_pair": 4, "frames_apart": 15, "per_game": 40}
FROZEN, RECORD = "ptz_joint_frozen.json", "ptz_joint_decision_private.json"


def clicked(path: str, game: str) -> dict[str, dict]:
    return {k: v for k, v in seq.load_clicked_stills(path, game).items() if k not in NOT_MAIN.get(game, ())}


def digest(frozen: dict) -> str:
    return hashlib.sha256(json.dumps({k: v for k, v in frozen.items() if k != "sha256"}, sort_keys=True).encode()).hexdigest()


def truth_of(points: dict, c: dict) -> dict[str, dict]:
    """Court points of every still's clicks with the names the WHOLE game settles: for scoring only, and for the end labels."""
    return pj.current_solve(points, c)["clicks"]


def end_of(court_pts, c: dict) -> str:
    return "near" if float(np.mean(court_pts[:, 1])) < c["division_line_centre_y_m"] else "far"


# ------------------------------------------------------------------ bridge frames
def pick_bridges(recs: list[dict], ends: dict[str, str], S=BRIDGE) -> list[dict]:
    """[{clip, frame, fps}] from the stored rows: frames with a source from each end, all sources within sources_within_m at
    the probe pixel; per (near still, far still) pair at most per_pair, frames_apart in a clip, highest minimum inlier count first;
    the pairs take turns until per_game frames are chosen. A frame may serve several pairs."""
    cand = {}
    for r in recs:
        for row in r["rows"]:
            ks = [k for k in row["keyframes"] if k["keyframe"] in ends]
            if {ends[k["keyframe"]] for k in ks} != {"near", "far"}:
                continue
            X = np.vstack([ptz.to_floor(np.asarray(r["C"]), k["pan"], k["tilt"], k["f"], np.array([S["probe_px"]], float)) for k in ks])
            d = np.linalg.norm(X[:, None] - X[None], axis=2)
            if not (np.isfinite(d).all() and d.max() <= S["sources_within_m"]):
                continue
            for n, f in itertools.product((k for k in ks if ends[k["keyframe"]] == "near"), (k for k in ks if ends[k["keyframe"]] == "far")):
                cand.setdefault((n["keyframe"], f["keyframe"]), []).append((-min(n["inliers"], f["inliers"]), r["clip"], row["frame"], r["frames_per_second"]))
    turns = {}
    for pair, L in cand.items():
        got = []
        for q in sorted(L):
            if len(got) < S["per_pair"] and all(q[1] != p[1] or abs(q[2] - p[2]) >= S["frames_apart"] for p in got):
                got.append(q)
        turns[pair] = got
    out = {}
    for t in range(S["per_pair"]):
        for pair in sorted((p for p in turns if len(turns[p]) > t), key=lambda p: (turns[p][t], p)):
            q = turns[pair][t]
            if len(out) < S["per_game"]:
                out.setdefault((q[1], q[2]), {"clip": q[1], "frame": int(q[2]), "fps": float(q[3])})
    return [out[k] for k in sorted(out)]


def cmd_bridges(a) -> dict:
    seq._outside_repo(a.out_dir); path = os.path.join(a.out_dir, FROZEN)
    if os.path.exists(path):
        raise SystemExit("the bridge list and settings are frozen already")
    c = court.court_block(); recs = seq.read_loo_rows(a.rows_dir); fr = {"settings": pj.SETTINGS, "bridge_rule": BRIDGE, "games": {}}
    for g in GAMES:
        ends = {k: end_of(v["court"], c) for k, v in sorted(truth_of({k: v["points"] for k, v in clicked(a.keyframes, g).items()}, c).items())}
        b = pick_bridges([r for r in recs if r["game"] == g], ends)
        fr["games"][g] = {"ends": ends, "bridges": {f"bridge_{i:02d}": q for i, q in enumerate(b)}}
    fr["sha256"] = digest(fr); os.makedirs(a.out_dir, exist_ok=True); json.dump(fr, open(path, "w"), indent=1)
    return {"sha256": fr["sha256"], **{g: {"bridges": len(v["bridges"]), "clips": len({q["clip"] for q in v["bridges"].values()}),
                                           "stills": {e: list(v["ends"].values()).count(e) for e in ("near", "far")}} for g, v in fr["games"].items()}}


def load_frozen(out_dir: str) -> dict:
    fr = json.load(open(os.path.join(out_dir, FROZEN)))
    if digest(fr) != fr["sha256"]:
        raise SystemExit("the frozen file was changed after it was frozen")
    if fr["settings"] != json.loads(json.dumps(pj.SETTINGS)) or fr["bridge_rule"] != json.loads(json.dumps(BRIDGE)):
        raise SystemExit("the settings in the code are not the frozen ones")
    return fr


# ------------------------------------------------------------------ matches
def cmd_matches(a) -> dict:
    """Single pictures only: each still and each bridge frame is taken with one ffmpeg seek. No boxes of people exist for
    these pictures, so people are not masked; the score band is."""
    import cv2
    cv2.setNumThreads(2); seq._outside_repo(a.out_dir); g = seq.training_game(a.game); fr = load_frozen(a.out_dir)["games"][g]; st = clicked(a.keyframes, g)
    path = os.path.join(a.out_dir, f"matches_{g}.pkl"); M = ptz.make_matcher(); t0 = time.time(); F = {}
    pics = {**{k: (st[k]["clip"], st[k]["time_s"]) for k in fr["ends"]}, **{k: (b["clip"], b["frame"] / b["fps"]) for k, b in fr["bridges"].items()}}
    for n, (clip, t) in pics.items():
        im = seq.grab_still(os.path.join(a.clips_dir, clip), t)
        if im.shape != pj.SHAPE:
            raise SystemExit(f"{n} is {im.shape}")
        F[n] = M.features(im, seq.frame_mask(im.shape))
    stills = sorted(fr["ends"]); pairs = list(itertools.combinations(stills, 2)) + [(b, s) for b in sorted(fr["bridges"]) for s in stills]
    edges = [e for e in (pj.make_edge(x, y, *M.match(F[x], F[y])) for x, y in pairs) if e is not None]
    pickle.dump({"game": g, "edges": edges, "sha256": load_frozen(a.out_dir)["sha256"]}, open(path, "wb"))
    return {"game": g, "pictures": len(pics), "pairs_tried": len(pairs), "pairs_matched": len(edges), "still_still": sum(e["a"] in stills and e["b"] in stills for e in edges),
            "seconds": round(time.time() - t0, 1)}


# ------------------------------------------------------------------ the measurement, the same for a real and a made-up game
def solve_arms(points, edges, ends, c, arms=pj.ARMS):
    kept, rep = pj.loop_guard(edges, ends); cur = pj.current_solve(points, c)
    return {"current": cur, **{a: pj.joint_solve(cur, kept, c, a) for a in arms}}, kept, rep


def one_end_out(points, truth, edges, ends, bridges, end, c) -> dict:
    """One fold of D: setting clicks_out_picture_in."""
    held = [k for k in sorted(points) if ends[k] == end]
    try:
        sols, kept, rep = solve_arms(pj.fold_points(points, held), edges, ends, c)
    except ptz.NoCommonCentre:
        return {"end_removed": end, "held": held, "guard": None, "arms": {}, "solutions": {}, "why": "no common centre without this end's clicks"}
    out = {"end_removed": end, "held": held, "guard": rep, "arms": {}, "solutions": sols}
    for arm in pj.ARMS:
        ch = pj.chain_errors({"current": sols["current"], arm: sols[arm]}, held, bridges, kept, truth, c)
        e0, s0 = pj.fold_error(ch["errors"]["current"]); e1, s1 = pj.fold_error(ch["errors"][arm])
        signed = {n: [float(v) for v in np.mean(np.vstack([np.vstack(L) for L in E.values()]), axis=0)] if E else None for n, E in ch["errors"].items()}
        out["arms"][arm] = {"bridged": len(s0), "chains": ch["chains"], "chains_refused": ch["refused"], "current_m": e0, "joint_m": e1, "ratio": e1 / e0 if s0 else None, "fallback": sols[arm]["fallback"],
                            "per_still": {t: [s0[t], s1[t]] for t in s0}, "signed_mean_xy_m": signed}
    return out


def leave_one_out(points, truth, edges, ends, clip_of, own, c) -> dict:
    """Setting clicks_out_picture_out: the still, and every picture of its clip, is out of every solve; then it is registered
    from the clicked keyframes with the same matches in every arm."""
    gone = {n for n in clip_of if clip_of[n] == clip_of[own]}
    left = [e for e in edges if e["a"] not in gone and e["b"] not in gone]
    sols, _, rep = solve_arms(pj.fold_points(points, [own]), left, {k: v for k, v in ends.items() if k != own}, c)
    err, n = {}, {}
    for arm, s in sols.items():
        pj.assert_clean(s["clicks_from"], [own])
        src = pj.sources(s, own, edges, s["clicks"], c); cam = pj.register(s, src); n[arm] = len(src)
        err[arm] = None if cam is None else float(np.median(np.linalg.norm(pj.click_errors(s, cam, truth[own]), axis=1)))
    return {"still": own, "error_m": err, "sources": n, "fallback": {a: sols[a]["fallback"] for a in pj.ARMS}, "flagged": {a: len(sols[a]["flagged"]) for a in pj.ARMS}}


def paired(rows: list[dict], arm: str, n_boot: int = 2000, seed: int = 0) -> dict:
    """Before and after per still. The interval resamples stills as if they were independent; they are not (every still
    shares its game's other clicks), so it is narrower than the truth and decides nothing. stills_lost: stills the current method registers and
    this arm does not. They have no pair, so the medians do not see them."""
    lost = sum(r["error_m"]["current"] is not None and r["error_m"][arm] is None for r in rows)
    P = np.array([(r["error_m"]["current"], r["error_m"][arm]) for r in rows if r["error_m"]["current"] is not None and r["error_m"][arm] is not None]).reshape(-1, 2)
    if not len(P):
        return {"stills": 0, "stills_lost": lost}
    b = P[np.random.default_rng(seed).integers(0, len(P), (n_boot, len(P)))]; q = lambda v: [round(float(x), 3) for x in np.percentile(v, [2.5, 97.5])]
    return {"stills": len(P), "stills_lost": lost, "before_median_m": float(np.median(P[:, 0])), "after_median_m": float(np.median(P[:, 1])),
            "rise_of_the_median_m": float(np.median(P[:, 1]) - np.median(P[:, 0])), "rise_of_the_median_bootstrap_95": q(np.median(b[..., 1], 1) - np.median(b[..., 0], 1)),
            "median_paired_change_m": float(np.median(P[:, 1] - P[:, 0])), "median_paired_change_bootstrap_95": q(np.median(b[..., 1] - b[..., 0], 1)),
            "stills_better": int((P[:, 1] < P[:, 0]).sum()), "stills_worse": int((P[:, 1] > P[:, 0]).sum())}


def consistency(points, edges, ends, pictures, c) -> dict:
    """All clicks in. Everything here gets better by construction when keyframes are solved together: it is no accuracy."""
    sols, kept, rep = solve_arms(points, edges, ends, c); out = {"guard": rep, "arms": {}}
    cross = lambda a, b: ends[a] != ends[b]
    for arm, s in sols.items():
        src = {p: pj.sources(s, p, edges, s["clicks"], c) for p in pictures}
        every = [d for d in (pj.disagreement(s, v, c) for v in src.values()) if d is not None]; opp = [d for d in (pj.disagreement(s, v, c, cross) for v in src.values()) if d is not None]
        o = {"pictures_with_two_sources": len(every), "largest_disagreement_m_median": float(np.median(every)) if every else None,
             "share_within_accept_m": float(np.mean(np.array(every) <= pj.SETTINGS["accept_m"])) if every else None,
             "pictures_with_sources_from_both_ends": len(opp), "largest_disagreement_between_the_ends_m_median": float(np.median(opp)) if opp else None,
             "centre_m": s["C"], "click_rms_px_median": float(np.median(list(s["click_rms"].values())))}
        if arm != "current":
            o.update(match_residual_px_median=s["match_residual_px_median"], centre_move_m=s["centre_move_m"], centre_move_limit_m=s["centre_move_limit_m"], fallback=s["fallback"],
                     keyframes_flagged=len(s["flagged"]), lean_deg=np.degrees(s["lean"]), k1=s["k1"], pictures_unplaced=len(s["unplaced"]),
                     matches_dropped_as_changing_boards=s["matches_dropped_as_changing_boards"], pairs_used=s["pairs_used"])
        if arm in ("J", "JL") and s["fallback"] is None:
            jacks = pj.jackknife(points, kept, c, arm); v = [pj.jack_m(s, jacks, k, c) for k in sorted(points) if k in s["cams"]]; fin = [x for x in v if np.isfinite(x)]
            o["jack_m_over_stills"] = {"stills": len(v), "median": float(np.median(v)), "max": max(v), "not_finite": len(v) - len(fin), "within_limit": sum(x <= pj.SETTINGS["jack_m"] for x in v)}
        out["arms"][arm] = o
    return out


def measure_game(d: dict, c: dict) -> dict:
    truth = truth_of(d["points"], c); bridges = sorted(set(d["clip_of"]) - set(d["points"]))
    folds = [one_end_out(d["points"], truth, d["edges"], d["ends"], bridges, e, c) for e in ("near", "far")]
    centre = {f"clicks_of_{'far' if f['end_removed'] == 'near' else 'near'}_only": {a: {"C": s["C"], "fallback": s["fallback"], "rejected_C": s.get("rejected_C")} for a, s in f["solutions"].items()} for f in folds}
    for f in folds:
        f.pop("solutions")
    return {"folds": folds, "centre": centre, "loo": [leave_one_out(d["points"], truth, d["edges"], d["ends"], d["clip_of"], k, c) for k in sorted(truth)],
                       "consistency": consistency(d["points"], d["edges"], d["ends"], sorted(d["clip_of"]), c)}


def measure(games: dict[str, dict], c: dict, workers: int = 1) -> dict:
    """games: {game: {points, edges, ends, clip_of}}; the private record of one decision. The games share nothing, so they may run side by side."""
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            got = list(ex.map(measure_game, games.values(), [c] * len(games)))
    else:
        got = [measure_game(d, c) for d in games.values()]
    rec = {"games": dict(zip(games, got))}
    folds = [f for v in rec["games"].values() for f in v["folds"]]; loo = [r for v in rec["games"].values() for r in v["loo"]]; rec["verdict"] = {}
    for arm in pj.ARMS:
        p = paired(loo, arm); ar = [f["arms"].get(arm, {}) for f in folds]
        rec["verdict"][arm] = {**pj.adoption([x.get("ratio") for x in ar], [x.get("bridged", 0) for x in ar], None if p["stills_lost"] else p.get("rise_of_the_median_m")), "leave_one_out": p}
    ok = [a for a in ("J", "JL") if rec["verdict"][a]["adopt"]]
    rec["adopted_arm"] = ok[0] if ok else None
    return rec


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, np.ndarray)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.bool_, np.integer)):
        return o.item()
    if isinstance(o, (float, np.floating)):
        return round(float(o), 4) if np.isfinite(o) else ("nan" if np.isnan(o) else "inf")
    return o


def public(rec: dict, sha: str, source: str) -> dict:
    """Aggregates: per-still numbers without the stills' names, no picture names, no cameras but the centres."""
    games = {}
    for g, v in rec["games"].items():
        folds = [{"end_removed": f["end_removed"], "stills_held_out": len(f["held"]), "guard": None if f["guard"] is None else {k: x for k, x in f["guard"].items() if not k.endswith("_pairs")},
                  **({"why": f["why"]} if "why" in f else {}),
                  "arms": {a: {**{k: x for k, x in r.items() if k != "per_still"}, "per_still_current_and_joint_m": sorted(r["per_still"].values())} for a, r in f["arms"].items()}} for f in v["folds"]]
        k = v["consistency"]
        games[g] = {"folds_clicks_out_picture_in": folds, "centre_from_one_end": v["centre"],
                    "leave_one_out_clicks_out_picture_out": {"per_still_m": sorted(([r["error_m"][a] for a in ("current", *pj.ARMS)] for r in v["loo"]), key=lambda r: (r[0] is None, r[0] or 0)),
                                                             "columns": ["current", *pj.ARMS], "folds_that_fell_back": {a: sum(r["fallback"][a] is not None for r in v["loo"]) for a in pj.ARMS}},
                    "internal_consistency_not_accuracy": {"guard": {q: x for q, x in k["guard"].items() if not q.endswith("_pairs")}, "arms": k["arms"]}}
    vd = rec["verdict"]
    return _clean({"what": source, "frozen_sha256": sha, "adopted_arm": rec["adopted_arm"], "deciding_number": {a: {k: x for k, x in vd[a].items() if k != "leave_one_out"} for a in ("J", "JL")},
                   "rule": "adopt when D <= 0.80, no fold ratio above 1.10, and the median leave-one-out error at most 0.02 m above the current method; void when fewer than 10 "
                           "stills are bridged or a fold has fewer than 2. Two arms had a chance (J, JL); J is taken when both pass.",
                   "diagnostic_lens_term_can_not_be_adopted": {"K1": vd["K1"]},
                   "leave_one_out_paired": {a: vd[a]["leave_one_out"] for a in ("J", "JL")}, "games": games, "settings": pj.SETTINGS, "bridge_rule": BRIDGE,
                   "notes": ["Folds: four solves, two arenas; no interval is given for D. The bootstrap of the leave-one-out error treats stills of one game as independent, which they are not.",
                             "internal_consistency_not_accuracy: agreement of keyframes, share within the limit and match residual improve by construction when keyframes are solved together.",
                             "jack_m can not see an error common to all clicks.",
                             "Bridge frames were selected with stored cameras; the end of the court of each still is a label frozen with them; people are not masked in the pictures.",
                             "Every click lies inside a key. Nothing here is measured at the sidelines or at midcourt: the acceptance test of record 02 still stands.",
                             "These games also shaped the method, and an approximate value of the current method's error was seen before the bar was set."]})


def cmd_decide(a) -> dict:
    seq._outside_repo(a.out_dir); path = os.path.join(a.out_dir, RECORD)
    if os.path.exists(path):
        raise SystemExit("the decision was run already; it is run once")
    fr = load_frozen(a.out_dir); games = {}
    for g in GAMES:
        st, f = clicked(a.keyframes, g), fr["games"][g]; m = pickle.load(open(os.path.join(a.out_dir, f"matches_{g}.pkl"), "rb"))
        if m["sha256"] != fr["sha256"]:
            raise SystemExit(f"the matches of {g} were made for another frozen list")
        games[g] = {"points": {k: v["points"] for k, v in st.items()}, "edges": m["edges"], "ends": f["ends"],
                    "clip_of": {**{k: v["clip"] for k, v in st.items()}, **{k: b["clip"] for k, b in f["bridges"].items()}}}
    rec = measure(games, court.court_block(), workers=2); json.dump(_clean(rec), open(path, "w"), indent=1)
    out = public(rec, fr["sha256"], "joint adjustment of clicked keyframes against the current method, G32 and G35, 15 clicked main-camera stills")
    if a.summary:
        json.dump(out, open(a.summary, "w"), indent=1, allow_nan=False)
    return out


# ------------------------------------------------------------------ a made-up game: points only, no pictures
SYN_C = np.array([26.0, 13.5, -9.0])
SYN_VIEWS = {"near": ((0.3, 3.0, 2500.0), (1.0, 4.5, 2300.0), (-1.0, 3.5, 2700.0), (0.5, 5.0, 2400.0)),
             "far": ((0.2, 25.5, 2600.0), (-1.0, 24.5, 2400.0), (1.0, 26.0, 2500.0), (0.0, 23.8, 2300.0))}


def _seen(sol, cam, X):
    """Pixels as the camera of a solution sees world points: the lens term is undone by fixed-point steps."""
    q = ptz.project(np.zeros(3), *cam, pj.court_in_camera_axes(sol, X)); p = q.copy()
    for _ in range(40):
        p = ptz.PP + (q - ptz.PP) / (1 + sol["k1"] * ((p - ptz.PP) ** 2).sum(1, keepdims=True) / 640.0 ** 2)
    return p


def synthetic_game(seed=0, click_px=0.0, match_px=0.0, outliers=0.0, board_px=0.0, lean_deg=(0.0, 0.0), k1=0.0, n_bridges=8, far_click_px=None, click_shift_m=(0.0, 0.0),
                   raw=False, per_end=4, c=None) -> dict:
    """Clicked stills at both ends and bridge frames at midcourt, one known centre. Scene: points of the floor, of a wall
    behind the far sideline, and a strip of that wall as an LED board whose content moves by up to board_px between pictures.
    outliers: that share of every pair's matches is moved by 15 to 90 px (people). raw: matches go straight into edges
    instead of through make_edge. click_shift_m: every court point is clicked where a point that far away is seen (an error
    all clicks share). Returns points, edges, ends, clip_of, true (the solution the pictures were made with) and matches."""
    c = c or court.court_block(); rng = np.random.default_rng(seed)
    true = {"C": SYN_C.copy(), "lean": np.radians(lean_deg), "k1": k1, "cams": {}}
    floor = np.c_[rng.uniform(-9, 9, 900), rng.uniform(-3, 31.5, 900), np.zeros(900)]; wall = np.c_[np.full(900, -11.0), rng.uniform(-6, 34, 900), -rng.uniform(1.6, 9, 900)]
    board = np.c_[np.full(250, -11.0), rng.uniform(-6, 34, 250), -rng.uniform(0.1, 1.0, 250)]; X = np.vstack([floor, wall, board]); is_board = np.arange(len(X)) >= 1800
    points, ends, clip_of = {}, {}, {}; L = ptz.landmarks(c); mirror = {"near": 1, "far": -1}

    def aim(x, y, f):                                                                      # pan and tilt in the leaning world
        d = pj.court_in_camera_axes(true, np.array([[x, y]]))[0]
        return float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d))), f
    for e, views in SYN_VIEWS.items():
        for i, v in enumerate(views[:per_end]):
            n = f"{e}_{i}"; cam = true["cams"][n] = aim(*v); ends[n] = e; clip_of[n] = f"clip_{n}"
            P = np.array([[mirror[e] * x, y if e == "near" else 2 * c["division_line_centre_y_m"] - y] for x, y in L.values()])
            px = _seen(true, cam, P + click_shift_m); ok = (px > 5).all(1) & (px[:, 0] < 1275) & (px[:, 1] < 590)
            s = click_px if far_click_px is None or e == "near" else far_click_px; px = px + rng.normal(0, 1, px.shape) * s
            points[n] = {k: tuple(map(float, p)) for k, p, o in zip(L, px, ok) if o}
    for i in range(n_bridges):
        n = f"bridge_{i:02d}"; true["cams"][n] = aim(rng.uniform(-1, 1), rng.uniform(12.5, 16.0), rng.uniform(1500, 1750)); clip_of[n] = f"clip_far_{i % 4}"
    px = {}
    for n, cam in true["cams"].items():
        p = _seen(true, cam, X); p[is_board] += [rng.uniform(-board_px, board_px), 0.0] if board_px else 0.0
        px[n] = np.where((p > 2).all(1, keepdims=True) & (p[:, :1] < 1278) & (p[:, 1:] < 588), p, np.nan)
    stills = sorted(points); matches = {}
    for a, b in list(itertools.combinations(stills, 2)) + [(b, s) for b in sorted(set(clip_of) - set(stills)) for s in stills]:
        k = np.flatnonzero(np.isfinite(px[a][:, 0]) & np.isfinite(px[b][:, 0]))
        if len(k) < 25:
            continue
        k = rng.choice(k, min(len(k), 220), replace=False); pa = px[a][k] + rng.normal(0, 1, (len(k), 2)) * match_px; pb = px[b][k] + rng.normal(0, 1, (len(k), 2)) * match_px
        o = rng.random(len(k)) < outliers; th = rng.uniform(0, 2 * np.pi, len(k)); pb[o] += (rng.uniform(15, 90, len(k))[:, None] * np.c_[np.cos(th), np.sin(th)])[o]
        matches[(a, b)] = (pa, pb)
    edges = [{"a": a, "b": b, "pa": m[0], "pb": m[1], "inliers": len(m[0]), "spread": 0.5, **pj.pair_model(*m)} if raw else pj.make_edge(a, b, *m) for (a, b), m in matches.items()]
    return {"points": points, "edges": [e for e in edges if e is not None], "ends": ends, "clip_of": clip_of, "true": true, "matches": matches}


def true_floor_error(sol: dict, game: dict, c: dict, names=None) -> float:
    """Median over the clicked stills of the mean visible-floor distance between a solution's cameras and the true ones."""
    t = game["true"]
    return float(np.median([pj.floor_shift(t, t["cams"][n], sol, sol["cams"][n], pj.visible_floor(t, t["cams"][n], c)) for n in (names or sorted(sol["clicks"]))]))


def selftest(seeds: int = 4) -> dict:
    """Made-up games with 4 px click noise, 0.7 px match noise and 20% people outliers: true floor error of the keyframes with all
    clicks in, before and after, plain and with a lens term the arms J and JL do not have (k1 = -0.02: 13 px at the side edge of the picture)."""
    c = court.court_block(); out = {}
    for name, kw in (("pinhole", {}), ("lens_term", {"k1": -0.02})):
        E = {a: [] for a in ("current", *pj.ARMS)}; Cx = {a: [] for a in E}; fell = 0
        for s in range(seeds):
            g = synthetic_game(seed=100 + s, click_px=4.0, match_px=0.7, outliers=0.2, board_px=40.0, c=c, **kw); sols, _, _ = solve_arms(g["points"], g["edges"], g["ends"], c)
            for a, v in sols.items():
                E[a].append(true_floor_error(v, g, c)); Cx[a].append(float(np.linalg.norm(v["C"] - SYN_C))); fell += v["fallback"] is not None
        out[name] = {"games": seeds, "true_floor_error_m_mean_over_games": {a: float(np.mean(v)) for a, v in E.items()}, "centre_error_m_mean": {a: float(np.mean(v)) for a, v in Cx.items()}, "solves_that_fell_back": fell}
    return _clean(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0]); ap.add_argument("cmd", choices=("bridges", "matches", "decide", "selftest"))
    for k in ("--keyframes", "--rows-dir", "--out-dir", "--clips-dir", "--game", "--summary"):
        ap.add_argument(k)
    a = ap.parse_args(); need = {"bridges": ("keyframes", "rows_dir", "out_dir"), "matches": ("game", "keyframes", "clips_dir", "out_dir"), "decide": ("keyframes", "out_dir"), "selftest": ()}[a.cmd]
    if any(getattr(a, k) is None for k in need):
        ap.error(f"{a.cmd} needs " + ", ".join("--" + k.replace("_", "-") for k in need))
    print(json.dumps({"bridges": cmd_bridges, "matches": cmd_matches, "decide": cmd_decide, "selftest": lambda _: selftest()}[a.cmd](a), indent=1))


if __name__ == "__main__":
    main()
