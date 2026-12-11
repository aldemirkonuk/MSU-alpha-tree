"""Slice E4: the one logged score of the frozen win-probability model on the held-out games (R-PR-04).

Usage (python of ~/MSU-Alpha-3-private/venv-product, from the repo root, PYTHONPATH=src, OMP_NUM_THREADS=1):
  python tools/product/score_heldout.py --rehearsal      # the same path on development games; reads no held-out game
  python tools/product/score_heldout.py --workers 2      # the real read: once per model family, logged with its date
  python tools/product/score_heldout.py --again "why"    # a further read; the reason and the look number are logged
  python tools/product/score_heldout.py --publish        # the public part again from the private report; reads no game

What the real run does:
  1. checks the freeze of tools/product/fit_wp.py: the model version, the code that predicts and scores, and the
     split register must be the ones that were frozen. Anything else: it stops before a held-out game is read;
  2. refuses when the ledger <private root>/product/heldout_reads.jsonl already holds a read of this family
     (unless --again gives a reason);
  3. writes the ledger line, then folds the held-out games and cuts their grid;
  4. scores, with nothing fitted or chosen on a held-out game:
       primary            the frozen fit on all development games, every held-out game;
       forward by date    each held-out game by a fit on the development games dated before it;
       forward cut        the fit on the development games of 2025-26, the held-out games of 2026-27;
       by season, and the 13 held-out games of the first 37 (the focus programme's games) apart;
  5. adds the scores to the model card and writes the held-out part of results/product/E4.json.

The rehearsal runs steps 4 and 5 with development games standing in: the earliest eight walk-forward blocks are the
"development" games and the last two the "held-out" games (four fifths and one fifth when there are fewer blocks). It writes to the scratch folder only.

It makes no network call. It reads the stored market snapshot files for counts only.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import e4_lib as L  # noqa: E402
from fit_wp import FIRST_SEASON, get_set  # noqa: E402
from msu_alpha.lake import paths, split  # noqa: E402
from msu_alpha.predict import card as C, evaluate as E, market, model as M, walkforward as W  # noqa: E402

FIRST_BATCH = 37                          # the games of the plan (codes P01 to P37)


def check_freeze(register) -> dict:
    p = L.frozen_path()
    if not p.exists():
        raise SystemExit("no freeze: run tools/product/fit_wp.py first")
    frozen = json.loads(p.read_text(encoding="utf-8"))
    if frozen["code_sha"] != L.code_sha():
        raise SystemExit("the code that predicts and scores changed after the freeze: fit and freeze again")
    if frozen["register_sha256"] != split.sha256(register):
        raise SystemExit("the split register changed after the freeze: fit and freeze again")
    return frozen


def scores(dev, target, model, cut, spec, label: str) -> dict:
    """Every number of the held-out part. dev: the games the fits may read. target: the games that are scored."""
    out = {}
    p, lo, hi = W.apply(model, target)
    out["primary"] = E.evaluate(target, p, label=f"{label}: the frozen fit on all development games")
    live = target.col("terminal") == 0
    out["primary"]["mean_band_width"] = float(np.mean((hi - lo)[live]))
    pf = W.forward_by_date(dev, target, spec)
    out["forward_by_date"] = E.evaluate(target, pf, label=f"{label}: each game by a fit on the development games "
                                                           "dated before it")
    out["forward_by_date"]["games_not_predicted"] = int(target.n_games - out["forward_by_date"]["n_games"])
    later = target.season > FIRST_SEASON
    if later.any():
        out["forward_cut"] = E.evaluate(target, W.apply(cut, target)[0], later,
                                        label=f"{label}: fit on development games of 2025-26, scored on 2026-27")
    else:
        out["forward_cut"] = {"n_games": 0}
    out["by_season"] = {}
    for s in np.unique(target.season):
        e = E.evaluate(target, p, target.season == s, label=f"{label}: season {int(s) - 1}-{int(s) % 100:02d}")
        out["by_season"][str(int(s))] = {k: e[k] for k in ("label", "n_games", "n_rows", "wp1", "b1",
                                                           "pm1_brier_wp1_minus_b1", "pm2_ece", "pm3_swings")}
    first = np.array([int(c[1:]) <= FIRST_BATCH for c in target.codes])
    if first.any():
        e = E.evaluate(target, p, first, label=f"{label}: the games of the first 37")
        out["first_37"] = {k: e[k] for k in ("label", "n_games", "n_rows", "wp1", "b1", "pm1_brier_wp1_minus_b1",
                                             "pm2_ece", "pm3_swings")}
    return out


def pass_marks(primary: dict) -> dict:
    pm1, pm2, pm3 = primary["pm1_brier_wp1_minus_b1"], primary["pm2_ece"], primary["pm3_swings"]
    marks = {
        "PM-1": {"met": pm1["met"], "n_games": pm1["all_games"]["n_games"],
                 "mean_all_games": pm1["all_games"]["mean"], "upper_all_games": pm1["all_games"]["upper"],
                 "mean_games_with_line": pm1["games_with_line"]["mean"],
                 "upper_games_with_line": pm1["games_with_line"]["upper"],
                 "games_needed_with_line": pm1["games_with_line"]["games_needed_for_upper_below_zero"]},
        "PM-2": {"met": pm2["met"], "ece_overall": pm2["overall"]["ece"], "upper_overall": pm2["overall"]["high"],
                 "limit_overall": pm2["overall"]["limit"], "ece_last_240_s": pm2["last_240_s"]["ece"],
                 "upper_last_240_s": pm2["last_240_s"]["high"], "limit_last_240_s": pm2["last_240_s"]["limit"]},
        "PM-3": {"met": pm3["met"], "games_failing": pm3["games_failing"]["games"],
                 "n_games": pm3["games_failing"]["n_games"],
                 "games_with_a_swing_before_the_last_step": pm3["games_with_a_swing_before_the_last_step"]["games"],
                 "games_whose_last_row_is_not_the_result": pm3["games_whose_last_row_is_not_the_result"]},
    }
    marks["all_met"] = bool(all(marks[k]["met"] for k in ("PM-1", "PM-2", "PM-3")))
    return marks


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--rehearsal", action="store_true")
    ap.add_argument("--again", metavar="REASON", help="a further read of the held-out games, with its reason")
    ap.add_argument("--publish", action="store_true",
                    help="write the public part again from the private report of the logged read; reads no game")
    a = ap.parse_args(argv)
    register = split.load()
    sha = split.sha256(register)
    frozen = check_freeze(register)
    if a.publish:
        return publish_from_private(frozen, sha)
    model, card = C.load(frozen["model_version"])
    cut, _ = C.load(frozen["cut_model_version"])
    spec = model.spec
    dev, _ = get_set("development", min(a.workers, 2), False, sha)
    t0 = time.time()

    if a.rehearsal:
        block = W.date_blocks(dev.day)
        cut_at = max(1, round(0.8 * (int(block.max()) + 1)))            # 8 of the 10 blocks
        fit_games, target = dev.take(block < cut_at), dev.take(block >= cut_at)
        m = W.fit_set(fit_games, spec)
        c = W.fit_set(fit_games, spec, fit_games.season == FIRST_SEASON)
        out = scores(fit_games, target, m, c, spec, "rehearsal on development games")
        body = {"rehearsal": True, "n_fit_games": fit_games.n_games, "n_scored_games": target.n_games,
                "scores": out, "pass_marks": pass_marks(out["primary"])}
        path = L.scratch() / "rehearsal.json"
        path.write_text(json.dumps(L.rounded(L.plain(body)), indent=1) + "\n", encoding="utf-8")
        print(f"rehearsal done in {time.time() - t0:.0f} s: {target.n_games} development games scored; "
              f"written to the scratch folder", flush=True)
        return 0

    ledger = L.read_ledger()
    looks = max((ln.get("look", 1) for ln in ledger if ln.get("family") == M.FAMILY), default=0)
    if looks and not a.again:
        raise SystemExit(f"family {M.FAMILY} was already scored on the held-out games ({looks} read(s)); "
                         "a further read needs --again with its reason")
    line = {"what": "slice E4: win probability scored on the held-out games", "family": M.FAMILY,
            "release": f"{M.FAMILY}/{model.version}", "model_version": model.version, "look": looks + 1, "read_utc": paths.utc_now_iso(),
            "register_sha256": sha, "code_sha": frozen["code_sha"], "reason": a.again or "the one planned read"}
    with open(paths.ensure_private(L.ledger_path()), "a", encoding="utf-8") as fh:      # logged before the read
        fh.write(json.dumps(line, sort_keys=True) + "\n")

    held_out, left = get_set("held_out", min(a.workers, 2), False, sha)
    out = scores(dev, held_out, model, cut, spec, "held-out games")
    marks = pass_marks(out["primary"])
    log = dict(line, held_out_games=held_out.n_games)
    with open(L.ledger_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(log, what=line["what"] + " (finished)"), sort_keys=True) + "\n")
    card.update(held_out=L.plain(out["primary"]), held_out_log=log,
                status="accepted" if marks["all_met"] else "not accepted")
    C.save(model, card)
    L.write_private(f"held_out_{model.version}.json", {"scores": out, "pass_marks": marks, "log": log,
                                                       "set": L.set_summary(held_out, left)})
    publish(model, card, out, marks, L.set_summary(held_out, left))
    print(f"held-out: {held_out.n_games} games scored in {time.time() - t0:.0f} s; "
          f"PM-1 {marks['PM-1']['met']}, PM-2 {marks['PM-2']['met']}, PM-3 {marks['PM-3']['met']}", flush=True)
    return 0


def publish(model, card, out, marks, set_summary, note: str | None = None) -> None:
    """The held-out part of results/product/E4.json from the scores of a logged read."""
    public = L.read_public()
    if public.get("model", {}).get("version") != model.version:
        raise SystemExit("results/product/E4.json describes another model: run fit_wp.py first")
    reads = [ln for ln in L.read_ledger() if ln.get("family") == M.FAMILY and "(finished)" in ln.get("what", "")]
    public["sets"]["held_out"] = set_summary
    public["held_out"] = out
    public["pass_marks"] = marks
    public["exit_test"] = {"text": "Held-out numbers with intervals and pass marks",
                           "met": True, "all_pass_marks_met": marks["all_met"],
                           "model_status": card["status"]}
    public["stored_market_prices"] = market.stored_prices_summary()
    public["held_out_use"] = {"holdout_touched": True, "held_out_games_read": set_summary["n_games"],
                              "finished_reads_of_family_WP-1": len(reads),
                              "reads": [{k: ln.get(k) for k in ("look", "read_utc", "model_version", "reason")}
                                        for ln in reads]}
    if note:
        public["held_out_use"]["note"] = note
    public["notes"] = notes(public, out, marks)
    L.write_public(public)


def notes(public: dict, out: dict, marks: dict) -> list:
    """What a reader must know before using the numbers, in plain sentences, with the counts taken from the file."""
    dev3 = public["development_in_sample"]["pm3_swings"]
    ho3 = out["primary"]["pm3_swings"]
    cut = out.get("forward_cut") or {}
    lines = [
        "Fit on development games only. The one model choice (the spec) was made by walk-forward by date inside the "
        "development games. The pass marks were written on 4 Dec 2026 before any fit.",
        f"The held-out games were scored once for family WP-1 ({ho3['games_failing']['n_games']} games); the read is in "
        "the private ledger with its date. Nothing was fitted or chosen after it, and no file that fits, predicts "
        "or scores was changed after it (the hash of the freeze holds). The tool that writes this file was changed "
        "after it: see held_out_use.",
        "The games stored after the plan was written were assigned to the sets by rule E-SPLIT-1 before any fit "
        "(batch 2026-12-05, production gate, canonical row order). No game result decides a set.",
        f"PM-3 is a count of 0 in n games, so it is a bound on a rate, not a promise: held-out {ho3['games_failing']['games']} "
        f"of {ho3['games_failing']['n_games']} games (upper 95 % bound {100 * (ho3['upper_bound_if_zero'] or 0):.2f} % of games "
        f"when the count is 0); development games, in sample, {dev3['games_failing']['games']} of "
        f"{dev3['games_failing']['n_games']}. The same check must run on every new game.",
        "PM-1 is judged on all games and on the games with a line; both must hold. B1 has no drift in a game without "
        "a line, so those games alone would flatter the model.",
        "No edge is claimed against the market: the model reads the closing line, and the exchange prices in the "
        "market store are not matched to games yet.",
        "The standard deviation of the margin around the closing line (10.9 points) is a published number quoted from "
        "memory; this job made no network call. The lead checks the citation. Nothing was fitted to it.",
        "Seen before the split: no parameter of this slice. The typing rules and gate caps of the state fold below it "
        "were made on the first 37 games, 13 of which are held-out games here.",
    ]
    if cut.get("n_games"):
        c = cut["pm1_brier_wp1_minus_b1"]["games_with_line"]
        lines.append(f"Forward cut (fit on 2025-26, scored on the {cut['n_games']} held-out games of 2026-27): PM-1 on the "
                     f"games with a line has its upper end at {c['upper']:+.5f} with {c['n_games']} games; about "
                     f"{c['games_needed_for_upper_below_zero']} games are needed. Not shown yet on that cut alone.")
    return lines


def publish_from_private(frozen, sha) -> int:
    """--publish: the public part again from the private report of the logged read. No play of a held-out game is
    read and nothing is scored. When the report holds no counts of the set (the read of 4 Dec 2026), the cached
    held-out grid is opened for those counts only."""
    from msu_alpha.predict import dataset as D

    model, card = C.load(frozen["model_version"])
    path = L.wp_dir() / f"held_out_{model.version}.json"
    if not path.exists():
        raise SystemExit("no private report of a held-out read for the frozen model")
    private = json.loads(path.read_text(encoding="utf-8"))
    summary = private.get("set")
    if summary is None:
        got = D.load("held_out", sha)
        if got is None:
            raise SystemExit("the report holds no counts of the set and the held-out grid cache is absent")
        summary = L.set_summary(*got)
    publish(model, card, private["scores"], private["pass_marks"], summary,
            note="The read of 4 Dec 2026 scored the games and wrote its private report, but its write of this "
                 "file was stopped by a false alarm of the private-string check: two row counts equal 6-digit game "
                 "ids of the source. The check was corrected and this part was written by --publish from the private "
                 "report. No game was read again and nothing was scored again; the cached held-out grid was opened "
                 "once for the counts of the set.")
    print("public part written from the private report; no held-out game was read", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
