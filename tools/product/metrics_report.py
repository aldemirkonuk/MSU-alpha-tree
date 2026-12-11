"""Slice E3: the box-tier and play-by-play-tier metrics served by registry id, and their checks. No network call.

  P=~/MSU-Alpha-3-private/venv-product/bin/python
  OMP_NUM_THREADS=1 PYTHONPATH=src $P tools/product/metrics_report.py --build            the tables of the slice
  OMP_NUM_THREADS=1 PYTHONPATH=src $P tools/product/metrics_report.py --write            development games
  OMP_NUM_THREADS=1 PYTHONPATH=src $P tools/product/metrics_report.py --held-out --write the one held-out read

The lake of slice E2 must hold the games first (tools/product/build_lake.py --first 37).

Without --held-out only development games are read: coverage of the registry, every served value against the second
computation, the official box, the fold, and timings. This is the run to repeat while a binding is written.

--held-out reads the held-out games once per release (registry version and binding files together). The read is
written to a private ledger before any number is computed; a second read of the same release is refused unless
--again is given, and then it is logged as a second look and reported as one. The private L4 values are compared in
the same run over every game of the split (they are stored without keys, for the games held on 19 Oct 2026).

Writes results/product/metrics.json and results/product/E3.json (aggregates and game codes only) with --write.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from msu_alpha.lake import held, paths, runner, split  # noqa: E402
from msu_alpha.lake.catalog import Lake  # noqa: E402
from msu_alpha.metrics import coverage, reference, registry, stages  # noqa: E402

RESULTS = REPO / "results" / "product"
LEDGER = "heldout_reads.jsonl"
PASS_MARK_SERVED = 145
COMMAND = "OMP_NUM_THREADS=1 PYTHONPATH=src ~/MSU-Alpha-3-private/venv-product/bin/python tools/product/metrics_report.py"


def exact_interval(k: int, n: int, level=0.95) -> list:
    """Clopper-Pearson interval of a share of games, k of n."""
    from scipy.stats import beta

    if n == 0:
        return [None, None]
    a = (1 - level) / 2
    return [0.0 if k == 0 else float(beta.ppf(a, k, n - k + 1)), 1.0 if k == n else float(beta.ppf(1 - a, k + 1, n - k))]


def inputs_by_set(first: int | None = 37) -> dict:
    """{set of the split: [game inputs]} for the held games the register lists. A game the register does not hold is
    left out: it is read by no check."""
    games = held.discover()
    if first:
        games = games[:first]
    reg = split.load()
    out = {"development": [], "held_out": [], "excluded": []}
    for gi in runner.load_inputs(None, games=games):
        s = split.set_of(reg, held.SOURCE, gi.source_game_id)
        if s in out:
            out[s].append(gi)
    return out


def _public(d):
    """A result without its private keys (a key that starts with _ holds game ids)."""
    if isinstance(d, dict):
        return {k: _public(v) for k, v in d.items() if not str(k).startswith("_")}
    if isinstance(d, list):
        return [_public(x) for x in d]
    return d


def serving(session) -> dict:
    """Every call of every binding at the team and player grains: answers by status, null rules, time per call."""
    c = session.layer.c
    stat, null_ok, zero = {}, 0, 0
    times = []
    calls = reference.all_calls(c)
    for mid, grain, v in calls:
        t0 = time.perf_counter()
        ans = session.metric(mid, grain, variant=v)
        times.append(time.perf_counter() - t0)
        for a in ans:
            stat[a["status"]] = stat.get(a["status"], 0) + 1
            null_ok += a["value"] is None and a["status"] == "ok"
            zero += a["status"] == "undefined"
    return {"calls": len(calls), "answers": sum(stat.values()), "by_status": dict(sorted(stat.items())),
            "null_value_with_status_ok": null_ok, "zero_denominator_answers_all_undefined": zero,
            "call_s_median": round(statistics.median(times), 5), "call_s_max": round(max(times), 5)}


def checks(lake: Lake, games: list, with_l4=None) -> dict:
    """The checks of one set of games: second computation, published values, fold against the box."""
    ids = [g.game_id for g in games]
    code = {g.game_id: g.code for g in games}
    t0 = time.perf_counter()
    s = stages.open_session(lake, games=ids)
    out = {"games": len(ids), "session_open_s": round(s.open_s, 3), "rows_loaded": {k: v for k, v in s.rows_loaded.items() if v}}
    out["serving"] = serving(s)
    sec = reference.second(s)
    pub = reference.published(s, games)
    f = stages.open_session(lake, games=ids, box="fold_only")
    out["fold_vs_official"] = reference.fold_vs_official(s, f)
    f.close()
    for name, r in (("second_computation", sec), ("published", pub)):
        r["games_not_equal"] = sorted(code[g] for g in r["_games_not_equal"])
        k, n = r["games_fully_equal"], r["games_compared"]
        r["share_of_games_fully_equal"] = None if not n else k / n
        r["share_interval_95_exact"] = exact_interval(k, n)
        out[name] = _public(r)
    cs = pub["counting_stats"]
    out["counting_stats_official_box"] = {"rows": cs["rows"], "equal": cs["equal"], "bindings": cs["metrics"], "all_equal": cs["rows"] == cs["equal"]}
    out["differences_by_cause"] = {"binding_fault": sec["mismatch"], "unknown": pub["mismatches_by_cause"].get("unknown", 0),
                                   "formula_variant": pub["mismatches_by_cause"].get("formula_variant", 0),
                                   "box_vs_pbp": out["fold_vs_official"].get("differ", 0)}
    if with_l4 is not None:
        out["l4"] = reference.l4(s, with_l4)
    s.close()
    out["wall_s"] = round(time.perf_counter() - t0, 1)
    return out


def ledger_path() -> Path:
    return paths.product_root() / LEDGER


def ledger() -> list:
    """Every line of the private ledger of held-out reads. Other slices write to it too (slice E4 logs the reads
    of a model family, without a release): a reader filters by its own key and tolerates lines without it."""
    p = ledger_path()
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.exists() else []


def log_read(release: str, n_games: int, what: str) -> dict:
    """Append the held-out read to the private ledger, before any number is computed."""
    prior = [r for r in ledger() if r.get("release") == release]
    row = {"release": release, "registry_version": registry.load().version, "read_utc": paths.utc_now_iso(), "what": what,
           "held_out_games": n_games, "look": len(prior) + 1}
    p = ledger_path()
    paths.ensure_private(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def build(lake: Lake, sets: dict) -> dict:
    r = stages.MetricRunner(lake)
    t0 = time.perf_counter()
    rep = r.build_all_x([g for gs in sets.values() for g in gs])
    stat = {}
    for v in rep.values():
        for st in ([v["error"].split(":")[0]] if "error" in v else v.values()):
            stat[st] = stat.get(st, 0) + 1
    return {"games": len(rep), "stage_status": dict(sorted(stat.items())), "partitions_written": r.files_written, "build_s": round(time.perf_counter() - t0, 1)}


def coverage_block() -> dict:
    rows = coverage.classify()
    s = coverage.summary(rows)
    c = registry.compiler()
    s["bindings"] = len(c.bindings)
    s["bindings_stale"] = sum(1 for m in c.bindings if c.stale(m))
    s["texts_compiled"] = len(reference.all_calls(c))
    s["pass_mark_served_by_id"] = PASS_MARK_SERVED
    s["pass_mark_met"] = s["served"] >= PASS_MARK_SERVED
    s["per_entry"] = {m: {k: r[k] for k in ("class", "in_part", "tier", "missing", "why")} for m, r in sorted(rows.items())}
    return s


def e3_summary(doc: dict) -> dict:
    """The exit test of the slice in one block, from the full result."""
    cov, dev, ho = doc["coverage"], doc["development"], doc.get("held_out")
    out = {"slice": "E3", "what": "Box-tier and play-by-play-tier metrics served by registry id (docs/build/STREAM_E.md).",
           "command": [COMMAND + " --build", COMMAND + " --write", COMMAND + " --held-out --write"],
           "release": doc["release"], "registry_version": doc["registry_version"],
           "exit_test": "329 entries classified, each unserved one with its missing table or source; at least 145 served by id; "
                        "counting stats of the official box 100 % equal; 0 differences of cause binding_fault or unknown; "
                        "fold against box counted per metric; held-out games read once and reported apart.",
           "coverage": {k: cov[k] for k in ("entries", "by_class", "every_entry_in_exactly_one_class", "served", "served_in_full", "served_in_part",
                                           "not_served_without_a_named_table_or_source", "pass_mark_served_by_id", "pass_mark_met", "bindings",
                                           "bindings_stale", "texts_compiled")},
           "seen_before_the_split": "The 70 bindings of the prototype were written while looking at all 37 games. The 87 bindings of this "
                                    "slice were written and debugged on the 23 development games only.",
           "holdout_touched": bool(ho), "held_out_reads_of_this_release": doc.get("held_out_reads_of_this_release", 0)}
    for name, blk in (("development", dev), ("held_out", ho)):
        if not blk:
            continue
        out[name] = {"games": blk["games"], "answers": blk["serving"]["answers"], "by_status": blk["serving"]["by_status"],
                     "second_computation": {k: blk["second_computation"][k] for k in ("n_rows", "match", "mismatch", "largest_abs_diff", "games_compared",
                                                                                       "games_fully_equal", "share_interval_95_exact")},
                     "counting_stats_official_box": blk["counting_stats_official_box"],
                     "published": {k: blk["published"][k] for k in ("bindings_compared", "mismatches_by_cause", "games_compared", "games_fully_equal",
                                                                    "share_interval_95_exact")},
                     "fold_vs_official": {k: blk["fold_vs_official"].get(k) for k in ("bindings", "official_rows", "rows_with_a_fold_value", "equal", "differ")},
                     "differences_by_cause": blk["differences_by_cause"]}
    if doc.get("l4"):
        out["private_l4"] = {k: doc["l4"][k] for k in ("checks", "l4_values", "l4_values_without_a_partner", "games")}
    dev_ok = (dev["second_computation"]["mismatch"] == 0 and dev["counting_stats_official_box"]["all_equal"]
              and dev["differences_by_cause"]["unknown"] == 0 and not dev["second_computation"]["calls_without_a_second_formula"])
    ho_ok = bool(ho) and ho["second_computation"]["mismatch"] == 0 and ho["counting_stats_official_box"]["all_equal"] and ho["differences_by_cause"]["unknown"] == 0
    l4_ok = bool(doc.get("l4")) and doc["l4"]["l4_values_without_a_partner"] == 0
    out["exit_met"] = bool(cov["every_entry_in_exactly_one_class"] and cov["not_served_without_a_named_table_or_source"] == 0 and cov["pass_mark_met"]
                           and dev_ok and ho_ok and l4_ok)
    out["exit_parts"] = {"classified": cov["every_entry_in_exactly_one_class"] and cov["not_served_without_a_named_table_or_source"] == 0,
                         "pass_mark_served": cov["pass_mark_met"], "development_checks": dev_ok, "held_out_checks": ho_ok if ho else None,
                         "private_l4": l4_ok if doc.get("l4") else None}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build", action="store_true", help="build the tables of this slice for the games of the split")
    ap.add_argument("--held-out", action="store_true", help="the one logged read of the held-out games of this release")
    ap.add_argument("--again", action="store_true", help="read the held-out games of a release once more; logged as a further look")
    ap.add_argument("--write", action="store_true", help="write results/product/metrics.json and E3.json")
    ap.add_argument("--stamp", action="store_true", help="write the formula hash into binding entries that lack one, then stop")
    ap.add_argument("--first", type=int, default=37, help="the first N held games (the games of the split); 0 = every held game")
    ap.add_argument("--lake", default=None)
    a = ap.parse_args(argv)
    if a.stamp:
        print(json.dumps(registry.stamp(), indent=1))
        return 0
    sets = inputs_by_set(a.first)
    if not any(sets.values()):
        print("the private play-by-play or the split register is absent: nothing to do")
        return 1
    lake = Lake(a.lake or paths.lake_root())
    if a.build:
        print(json.dumps(build(lake, sets), indent=1))
        return 0
    release = registry.release()
    out_path = RESULTS / "metrics.json"
    prior = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    doc = {"what": "Slice E3: metrics served by registry id. Aggregates and game codes only.", "release": release,
           "registry_version": registry.load().version, "games_of_the_split": {k: len(v) for k, v in sets.items()},
           "coverage": coverage_block(), "development": checks(lake, sets["development"])}
    reads = [r for r in ledger() if r.get("release") == release]
    if a.held_out:
        if reads and not a.again:
            print(f"the held-out games were already read for release {release} ({len(reads)} time(s)); --again reads them once more and logs it")
            return 2
        row = log_read(release, len(sets["held_out"]), "slice E3 checks: second computation, official box, fold; L4 over every game of the split")
        doc["held_out"] = checks(lake, sets["held_out"])
        doc["held_out"]["read"] = {k: row[k] for k in ("read_utc", "look", "held_out_games")}
        every = sets["development"] + sets["held_out"] + sets["excluded"]
        s = stages.open_session(lake, games=[g.game_id for g in every])
        doc["l4"] = dict(reference.l4(s, reference.load_l4()), games=len(every),
                         note="development, held-out and excluded games together: the L4 values are stored without keys")
        s.close()
        reads = [r for r in ledger() if r.get("release") == release]
    elif prior.get("release") == release:
        for k in ("held_out", "l4"):                     # the one read of this release stays in the file
            if k in prior:
                doc[k] = prior[k]
    doc["held_out_reads_of_this_release"] = len(reads)
    summ = e3_summary(doc)
    print(json.dumps(summ, indent=1))
    if a.write:
        RESULTS.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        (RESULTS / "E3.json").write_text(json.dumps(summ, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
