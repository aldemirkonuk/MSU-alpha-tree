"""Slice E4: fit the win-probability model of family WP-1 on the development games, then freeze it.

Usage (python of ~/MSU-Alpha-3-private/venv-product, from the repo root, PYTHONPATH=src, OMP_NUM_THREADS=1):
  python tools/product/fit_wp.py --workers 2            # fold the development games (cached), choose, fit, freeze
  python tools/product/fit_wp.py --workers 2 --rebuild  # fold again even when a cache of the same code exists

What it reads, all private and read-only: the play-by-play, game records and lines of the games the split register
lists as development games. It never reads a held-out game: predict.dataset refuses a game of another set.
It makes no network call.

What it does, in this order, all of it fixed before any fit (docs/build/STREAM_E.md, slice E4):
  1. the grid of every development game (30 s of game clock);
  2. walk-forward by date inside the development games for each candidate spec of predict.model.CANDIDATES;
     the spec with the lowest mean Brier score per game is chosen (the only model choice);
  3. the pass marks PM-1 to PM-3 on the walk-forward predictions of the chosen spec (development numbers);
  4. one fit of the chosen spec on all development games (the model that is scored on held-out games), and one
     fit on the development games of season 2025-26 only (the forward cut of open point 1);
  5. the model cards, and the freeze file that tools/product/score_heldout.py checks.

What it writes: <private root>/product/wp/ (grid cache, models with their cards, the freeze, the development
report) and the development part of results/product/E4.json (aggregates only).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import e4_lib as L  # noqa: E402
from msu_alpha.lake import paths, split  # noqa: E402
from msu_alpha.predict import card as C, dataset as D, evaluate as E, model as M, walkforward as W  # noqa: E402

FIRST_SEASON = 2026                       # the source's number of season 2025-26


def get_set(which: str, workers: int, rebuild: bool, register_sha: str):
    got = None if rebuild else D.load(which, register_sha)
    if got is None:
        t0 = time.time()
        gs, left = D.build(which, workers)
        D.save(gs, left, register_sha)
        print(f"{which}: folded {gs.n_games} games in {time.time() - t0:.0f} s; left out {left}", flush=True)
        return gs, left
    return got


def line_sign_check(gs) -> dict:
    """The expected margin must point at the side that wins more often. Development games only."""
    has = ~np.isnan(gs.expected_margin) & (gs.expected_margin != 0)
    won = np.where(gs.expected_margin[has] > 0, gs.y_home[has], 1 - gs.y_home[has])
    share = float(won.mean()) if has.any() else None
    if share is not None and share < 0.5:
        raise SystemExit("the favourite of the line wins less than half of the development games: sign of the spread?")
    return {"games": int(has.sum()), "favourite_won_share": share}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--rebuild", action="store_true")
    a = ap.parse_args(argv)
    register = split.load()
    sha = split.sha256(register)
    dev, left = get_set("development", min(a.workers, 2), a.rebuild, sha)
    sign = line_sign_check(dev)

    t0 = time.time()
    wf = W.choose(dev)
    spec = next(s for s in M.CANDIDATES if s.name == wf["chosen"])
    print(f"walk-forward: chose {spec.name} in {time.time() - t0:.0f} s", flush=True)
    wf_eval = E.evaluate(dev, wf["oof"], label="development games, walk-forward by date (blocks 1 to 9)")
    block_sizes = np.bincount(wf["blocks"]).tolist()

    model = W.fit_set(dev, spec, note={"register_sha256": sha})
    in_eval = E.evaluate(dev, W.apply(model, dev)[0], label="development games, in sample (the frozen fit)")
    cut = W.fit_set(dev, spec, dev.season == FIRST_SEASON,
                    note={"register_sha256": sha, "cut": "development games of season 2025-26 only"})

    walk = {"criterion": wf["criterion"], "n_blocks": wf["n_blocks"], "games_per_block": block_sizes,
            "candidates": wf["table"], "chosen": wf["chosen"], "evaluation": wf_eval}
    card = C.model_card(model, walk_forward=walk, development=in_eval)
    try:                                   # the same model fitted again keeps the held-out part of its card
        _, old = C.load(model.version)
        if old.get("held_out") is not None:
            card.update(held_out=old["held_out"], held_out_log=old.get("held_out_log"), status=old["status"])
    except LookupError:
        pass
    C.save(cut, C.model_card(cut, walk_forward=None, development=None))
    C.save(model, card)                    # last: one file when both fits are equal
    frozen = {"family": M.FAMILY, "model_version": model.version, "cut_model_version": cut.version,
              "spec": spec.name, "code_sha": L.code_sha(), "register_sha256": sha,
              "dataset_code_version": D.code_version(), "frozen_utc": paths.utc_now_iso(),
              "n_development_games": dev.n_games}
    if L.frozen_path().exists():           # the same freeze made again keeps the time it was first made
        import json
        was = json.loads(L.frozen_path().read_text(encoding="utf-8"))
        if all(was.get(k) == frozen[k] for k in ("model_version", "cut_model_version", "code_sha", "register_sha256")):
            frozen["frozen_utc"] = was["frozen_utc"]
    L.write_private("frozen.json", frozen)
    L.write_private(f"development_{model.version}.json", {"walk_forward": walk, "in_sample": in_eval,
                                                          "model": model.to_json(), "cut_model": cut.to_json()})
    public = L.read_public()
    if public.get("model", {}).get("version") != model.version:
        public.pop("held_out", None)                       # a held-out part belongs to the model it was scored with
        public.pop("pass_marks", None)
    public.update({
        "what": "Slice E4 of stream E: in-game win probability (family WP-1), its baselines, calibration and the "
                "market comparison. Aggregates and counts only; the games are private.",
        "slice": "E4", "commands": L.COMMANDS,
        "method": "docs/build/STREAM_E.md, slice E4. Fit on development games only; one model choice (the spec) by "
                  "walk-forward by date inside the development games; pass marks written on 4 Dec 2026 before any fit.",
        "split": {k: split.summary(register)[k] for k in ("n_games_listed", "n_development", "n_held_out",
                                                          "n_excluded", "held_out_share", "register_sha256")},
        "sets": {**public.get("sets", {}), "development": L.set_summary(dev, left)},
        "line_sign_check_on_development_games": sign,
        "model": {"version": model.version, "family": model.family, "spec": spec.name, "c": spec.c,
                  "coefficients": {f: float(b) for f, b in zip(spec.features, model.coef)},
                  "standard_errors_games_as_clusters": {f: float(np.sqrt(v)) for f, v in
                                                        zip(spec.features, np.diag(model.cov))},
                  "fitted_on": model.fitted_on, "features_read": {f: C.FEATURE_SOURCES[f] for f in spec.features},
                  "known_failures": list(C.KNOWN_FAILURES)},
        "forward_cut_model": {"version": cut.version, "fitted_on": cut.fitted_on,
                              "coefficients": {f: float(b) for f, b in zip(spec.features, cut.coef)}},
        "walk_forward_development": walk, "development_in_sample": in_eval,
        "frozen": {k: frozen[k] for k in ("model_version", "cut_model_version", "code_sha", "frozen_utc")},
    })
    L.write_public(public)
    pm1 = wf_eval["pm1_brier_wp1_minus_b1"]["all_games"]
    print(f"frozen {model.version}; development walk-forward: Brier WP-1 minus B1 {pm1['mean']:.5f} "
          f"(upper {pm1['upper']:.5f}), ECE {wf_eval['pm2_ece']['overall']['ece']:.4f} / "
          f"{wf_eval['pm2_ece']['last_240_s']['ece']:.4f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
