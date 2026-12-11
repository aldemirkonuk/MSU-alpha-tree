"""Slice E1 census: the production state fold against the reference fold, on every held game.

Usage (python of ~/MSU-Alpha-3-private/venv-product, from the repo root, PYTHONPATH=src, OMP_NUM_THREADS=1):
  python tools/product/e1_census.py --run --workers 2    # every held game not yet measured; resumable
  python tools/product/e1_census.py --aggregate          # private per-game file -> results/product/E1.json
  python tools/product/e1_census.py --check              # E1.json against the private per-game file

What is measured on one game: tools/product/e1_measure.py.

What it reads, all private and read-only: the held play-by-play and game records (src/msu_alpha/lake/held.py),
the register of the split (to count by set; held-out games are read to score, never to choose). It makes no
network call. What it writes: one line per game in <private root>/work/stream_e/build-E1/census/games.jsonl
(counts and the game code), and results/product/E1.json (aggregates and game codes only).

This is a tool, not production code: it imports the reference prototypes (the oracle). src/ never imports it.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (REPO / "src", Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from e1_measure import FIRST_BATCH, code_number, measure, production  # noqa: E402
from msu_alpha.lake import held, keys, split  # noqa: E402
from msu_alpha.state import gate as G, possessions as PO  # noqa: E402,F401

LABEL = "build-E1"
PUBLIC = REPO / "results" / "product" / "E1.json"
# The code a measurement depends on. A line of the private census file made by other code is measured again.
CODE_FILES = tuple(f"src/msu_alpha/state/{n}.py" for n in
                   ("adapter", "machine", "typer", "fold", "possessions", "gate", "views", "symmetry")) + (
    "src/msu_alpha/lake/keys.py", "src/msu_alpha/lake/held.py", "tools/product/e1_measure.py",
    "tools/state/k09_fold.py", "tools/specgen/platform/fold_all.py", "tools/specgen/platform/dplib.py")
CONFIG_FILES = ("config/state_machine.yaml", "config/invariants.yaml", "config/data_platform.yaml")
COMMAND = ("OMP_NUM_THREADS=1 PYTHONPATH=src ~/MSU-Alpha-3-private/venv-product/bin/python "
           "tools/product/e1_census.py --run --workers 2 && OMP_NUM_THREADS=1 PYTHONPATH=src "
           "~/MSU-Alpha-3-private/venv-product/bin/python tools/product/e1_census.py --aggregate")


def census_dir() -> Path:
    d = held.private_root() / "work" / "stream_e" / LABEL / "census"
    if REPO.resolve() in d.resolve().parents:
        raise SystemExit("the census folder must be outside the repo")
    return d


def code_version() -> str:
    """Code and packs of a measurement in one id: the files above, the lockfile and the three packs."""
    return keys.det_id("cv", keys.code_version(CODE_FILES, REPO),
                       sorted([f, keys.file_sha256(REPO / f)] for f in CONFIG_FILES))


# ------------------------------------------------------------------------------------------------- the run
def _work(job):
    key, code, path, record, extra = job
    try:
        plays = json.loads(Path(path).read_text(encoding="utf-8"))
        res = measure(code, record, plays, both_orders_in_full=code_number(code) <= FIRST_BATCH)
    except Exception as e:                                  # reported, never hidden
        res = {"code": code, "census_error": f"{type(e).__name__}"}
    res.update(extra, key=key)
    return res


def game_key(g, record) -> str:
    """Opaque key of one measurement: the game, the bytes of its pull and its game record. A code is not a key:
    while a pull folder is still being filled, a new file can take the code of a later game."""
    return keys.content_hash([g.source, g.source_game_id, keys.file_sha256(g.pulls[-1]), record])[:24]


def focus_programme(games, records) -> int:
    """The team in most games of the first batch (the rule of tools/product/split_games.py). Private, never written."""
    seen = Counter()
    for g in games[:FIRST_BATCH]:
        r = records.get(g.source_game_id)
        if r:
            seen[r["homeTeamId"]] += 1
            seen[r["awayTeamId"]] += 1
    return seen.most_common(1)[0][0]


def read_lines(path: Path) -> dict:
    """{key: line} of the private census file. A later line of the same key replaces an earlier one."""
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                out[r["key"]] = r
    return out


def listed_lines() -> dict:
    """The lines of the games the last run listed, each under the code that run gave it. {code: line}."""
    d = census_dir()
    lines = read_lines(d / "games.jsonl")
    index = json.loads((d / "index.json").read_text(encoding="utf-8"))
    out = {}
    for key, code in index["codes"].items():
        if key in lines and lines[key].get("code_version") == index["code_version"]:
            out[code] = dict(lines[key], code=code)
    return out


def run(workers: int, limit: int | None, codes=None) -> int:
    games = held.discover()
    if not games:
        raise SystemExit("private play-by-play not present")
    listed = time.time()
    records = held.load_records()
    register = split.load()
    focus = focus_programme(games, records)
    cv = code_version()
    d = census_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / "games.jsonl"
    done = {k: r for k, r in read_lines(path).items() if r.get("code_version") == cv}
    jobs, index, fresh = [], {}, []
    for g in games:
        rec = records.get(g.source_game_id)
        key = game_key(g, rec)
        index[key] = g.code
        if codes and g.code not in codes:
            continue
        extra = {"pull": g.pull_folder, "set": split.set_of(register, g.source, g.source_game_id) or "not_assigned",
                 "code_version": cv}
        if key in done:
            continue
        if rec is None:
            fresh.append({"code": g.code, "key": key, "no_record": True, **extra})
            continue
        extra["focus_programme_plays"] = focus in (rec.get("homeTeamId"), rec.get("awayTeamId"))
        jobs.append((key, g.code, g.pulls[-1], rec, extra))
    jobs = jobs[:limit] if limit else jobs
    print(f"games held {len(games)}  measured before {sum(k in done for k in index)}  to measure {len(jobs)}  "
          f"without a record {len(fresh)}", flush=True)
    t0 = time.time()
    with path.open("a", encoding="utf-8") as fh:
        for r in fresh:
            fh.write(json.dumps(r, sort_keys=True) + "\n")
        if workers > 1 and len(jobs) > 1:
            import multiprocessing as mp
            with mp.get_context("spawn").Pool(min(workers, 2)) as pool:        # the rule of the stream: at most 2
                for n, res in enumerate(pool.imap_unordered(_work, jobs, chunksize=4), 1):
                    fh.write(json.dumps(res, sort_keys=True) + "\n")
                    fh.flush()
                    if n % 200 == 0:
                        print(f"  {n} of {len(jobs)}  {time.time() - t0:.0f} s", flush=True)
        else:
            for res in map(_work, jobs):
                fh.write(json.dumps(res, sort_keys=True) + "\n")
                fh.flush()
    pulls = Counter(g.pull_folder for g in games)
    (d / "index.json").write_text(json.dumps({
        "what": "the games the last run of the E1 census listed: opaque key -> code at that moment",
        "code_version": cv, "games_held": len(games), "games_by_pull_folder": dict(sorted(pulls.items())),
        "listed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(listed)),
        "holdout_touched": True, "holdout_games_read": sum(1 for g in games if split.set_of(
            register, g.source, g.source_game_id) == "held_out"),
        "holdout_use": "read to score equality with the reference and the gate; nothing was chosen on them",
        "codes": index}, indent=0), encoding="utf-8")
    (d / "forbidden.json").write_text(json.dumps(sorted(held.forbidden_strings(games, records))), encoding="utf-8")
    print(f"done in {time.time() - t0:.0f} s; private file {path.name}", flush=True)
    return 0


# ------------------------------------------------------------------------------------------- the public result
def upper_bound_zero_failures(n: int, level: float = 0.95):
    """Upper bound of the failure rate per game after 0 failures in n games: 1 - (1 - level)^(1/n)."""
    return None if n <= 0 else round(1 - (1 - level) ** (1 / n), 5)


def clopper_pearson(k: int, n: int, level: float = 0.95):
    """Exact interval of a share of games."""
    if n <= 0:
        return None
    from scipy.stats import beta
    a = 1 - level
    lo = 0.0 if k == 0 else float(beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a / 2, k + 1, n - k))
    return [round(lo, 5), round(hi, 5)]


def dist(values) -> dict:
    v = sorted(values)
    if not v:
        return {"n": 0}
    q = lambda p: v[min(len(v) - 1, int(round(p * (len(v) - 1))))]  # noqa: E731
    return {"n": len(v), "min": v[0], "median": statistics.median(v), "p90": q(0.9), "p99": q(0.99), "max": v[-1]}


def machine_fail(part) -> bool:
    return (part["untyped_transitions"] + part["transitions_outside_listed_dimensions"] + part["segment_breaks"]
            + part["view_cells_differ"]) > 0


def block(rows: list, order: str, classes: dict, in_full: bool) -> dict:
    """Aggregates of one group of games under one row order."""
    parts = [r[order] for r in rows if r.get(order) and "transitions" in r[order]]
    n = len(parts)
    kinds = {}
    for p in parts:
        for kind, c in p["break_kinds"].items():
            k = kinds.setdefault(kind, {"count": 0, "games": 0})
            k["count"] += c
            k["games"] += 1
    by_class = Counter()
    for kind, k in kinds.items():
        cls, gap = G.class_of(kind, classes)
        k.update({"class": cls, "gap": gap, "proposal": classes.get(kind, {}).get("proposal")})
        by_class[cls] += k["count"]
    status = Counter(p["gate"]["pbp_status"] for p in parts)
    lineup = Counter(p["gate"]["lineup_status"] for p in parts)
    step2 = [p for p in parts if p["gate"]["pbp_status"] not in G.GATE_FAIL]
    passing = [p for p in parts if G.passes_gate(p["gate"])]
    fails = sum(machine_fail(p) for p in parts)
    out = {
        "games": n,
        "reference": {"games_compared": sum(1 for r in rows if r.get(order)),
                      "games_equal": sum(bool(r[order]["equal"]) for r in rows if r.get(order)),
                      "cells_differ": sum(r[order]["cells_differ"] or 0 for r in rows if r.get(order)),
                      "games_not_equal": sorted((r["code"] for r in rows if r.get(order) and not r[order]["equal"]),
                                                key=code_number),
                      "games_the_reference_cannot_fold": sum(bool(r[order]["reference_error"]) for r in rows if r.get(order)),
                      "games_production_cannot_fold": sum(bool(r[order]["production_error"]) for r in rows if r.get(order))},
        "pbp_rows": sum(r["pbp_rows"] for r in rows if r.get(order) and "transitions" in r[order]),
        "transitions": sum(p["transitions"] for p in parts), "segments": sum(p["segments"] for p in parts),
        "machine_gate": {"untyped_transitions": sum(p["untyped_transitions"] for p in parts),
                         "transitions_outside_listed_dimensions": sum(p["transitions_outside_listed_dimensions"] for p in parts),
                         "segment_breaks": sum(p["segment_breaks"] for p in parts),
                         "view_cells": sum(p["view_cells"] for p in parts),
                         "view_cells_differ": sum(p["view_cells_differ"] for p in parts),
                         "side_credited_rows": sum(p["side_credited_rows"] for p in parts),
                         "side_credited_rows_without_a_side": sum(p["side_credited_rows_without_a_side"] for p in parts),
                         "games_failing": fails, "games_passing": n - fails,
                         "failure_rate_interval_95_exact": clopper_pearson(fails, n),
                         "failure_rate_upper_95_if_0_failures": upper_bound_zero_failures(n) if fails == 0 else None,
                         "games_failing_codes": sorted((r["code"] for r in rows if r.get(order) and "transitions" in r[order]
                                                        and machine_fail(r[order])), key=code_number)},
        "gate": {"by_pbp_status": dict(sorted(status.items())), "by_lineup_status": dict(sorted(lineup.items())),
                 "games_passing": len(passing),
                 "games_not_passing": {r["code"]: r[order]["gate"]["pbp_status"] for r in sorted(rows, key=lambda r: code_number(r["code"]))
                                       if r.get(order) and "transitions" in r[order] and not G.passes_gate(r[order]["gate"])},
                 "lineup_unreliable_or_missing": sum(v for k, v in lineup.items() if k != "ok"),
                 "counted_breaks_per_game": dist([p["gate"]["breaks_spec_fault"] + p["gate"]["breaks_source_gap"]
                                                  + p["gate"]["breaks_label_fault"] + p["gate"]["breaks_unclassified"] for p in step2]),
                 "lineup_breaks_per_game": dist([p["gate"]["breaks_lineup"] for p in step2]),
                 "clock_gap_max_s": dist([p["gate"]["clock_gap_max_s"] for p in parts]),
                 "minority_side_share_smallest_of_passing_games": min((p["minority_side_share"] for p in passing), default=None)},
        "game_facts": {"games_checked": len(step2), "final_score_equal": sum(p["final_score_equal"] for p in step2),
                       "final_score_equal_all_games": sum(p["final_score_equal"] for p in parts),
                       "points_in_possessions_equal_final": sum(p["points_in_possessions_equal_final"] for p in step2),
                       "possessions": sum(p["possessions"] for p in step2),
                       "games_over_possession_cap": sum(p["gate"]["possession_diff_max"] > 1 for p in step2),
                       "possession_diff_max": max((p["gate"]["possession_diff_max"] for p in step2), default=0)},
        "breaks": {"total": sum(k["count"] for k in kinds.values()), "kinds_seen": len(kinds),
                   "by_class": dict(sorted(by_class.items())),
                   "kinds_by_class": dict(sorted(Counter(k["class"] for k in kinds.values()).items())),
                   "unclassified_kinds": sum(k["class"] == "unclassified" for k in kinds.values()),
                   "spec_fault_kinds_without_proposal": sum(k["class"] == "spec_fault" and not k["proposal"]
                                                            and k["gap"] != G.MACHINE_GATE for k in kinds.values()),
                   "floor_placed_by_default": sum(p["floor_placed_by_default"] for p in parts),
                   "ord03_rows_moved": sum(p["ord03_rows_moved"] for p in parts),
                   "kinds": {k: v for k, v in sorted(kinds.items(), key=lambda kv: (-kv[1]["count"], kv[0]))}},
    }
    sym = [p for p in parts if "focus" in p]
    if sym and (in_full or order == "canonical"):
        fx = Counter()
        for p in sym:
            fx.update(p["focus"])
        sym_pass = [p for p in sym if G.passes_gate(p["gate"])]
        out["repeatable"] = {"games": len(sym), "second_run_equal": sum(p["second_run_equal"] for p in sym),
                             "names_and_team_ids_recoded_equal": sum(p["recoded_equal"] for p in sym)}
        out["mirror"] = {"games_tested": len(sym_pass), "games_equal": sum(p["mirror_cells_differ"] == 0 for p in sym_pass),
                         "cells_differ": sum(p["mirror_cells_differ"] for p in sym_pass),
                         "all_games": {"games": len(sym), "games_equal": sum(p["mirror_cells_differ"] == 0 for p in sym),
                                       "cells_differ": sum(p["mirror_cells_differ"] for p in sym)}}
        out["focus_views"] = {"views": fx["views"], "cells_compared": fx["cells"], "cells_differ": fx["mirror_cells_differ"],
                              "cells_differ_team_a_vs_team_b_swapped": fx["swap_cells_differ"],
                              "sum_rule_rows": fx["sum_rule_rows"], "sum_rule_broken": fx["sum_rule_broken"],
                              "calls_without_focus_refused": fx["no_focus_refused"],
                              "rows_for_a_team_that_does_not_play": fx["absent_team_rows"]}
    return out


def whole(rows: list) -> dict:
    """Aggregates that do not depend on the comparison order (they are measured on the canonical order)."""
    ok = [r for r in rows if "fold_s" in r]
    neutral = [r for r in ok if r["neutral_site"]]
    return {"games": len(ok),
            "shuffled_rows_equal": sum(r["shuffled_equal"] for r in ok),
            "canonical_equals_file_order": sum(r["canonical_equals_as_given"] for r in ok),
            "gate_status_canonical_equals_file_order": sum(r["status_canonical_equals_as_given"] for r in ok),
            "fold_s": dist([r["fold_s"] for r in ok]),
            "games_with_extra_periods": sum(r["periods"] > 2 for r in ok),
            "neutral_site": {"games": len(ok), "neutral_site_games": len(neutral), "neutral_rows": 2 * len(neutral),
                             "home_rows": len(ok) - len(neutral), "away_rows": len(ok) - len(neutral),
                             "team_rows": sum(r["team_rows"] for r in ok),
                             "games_site_rule_holds": sum(r["site_rule_holds"] for r in ok)},
            "side_rows_with_team_id": sum(r["side_rows_with_team_id"] for r in ok),
            "side_rows_team_id_disagrees": sum(r["side_rows_team_id_disagrees"] for r in ok),
            "games_side_rows_team_id_disagrees": sum(r["side_rows_team_id_disagrees"] > 0 for r in ok)}


def aggregate(lines: dict) -> dict:
    """The public result: counts, shares and game codes. No row, no id, no name, and no code by set."""
    _, gp = production()
    rows = sorted(lines.values(), key=lambda r: code_number(r["code"]))
    measured = [r for r in rows if "canonical" in r]
    first = [r for r in measured if code_number(r["code"]) <= FIRST_BATCH]
    later = [r for r in measured if code_number(r["code"]) > FIRST_BATCH]
    other_teams = [r for r in measured if r.get("focus_programme_plays") is False]
    by_set = {}
    for name in ("development", "held_out", "excluded", "not_assigned"):
        grp = [r for r in measured if r["set"] == name]
        by_set[name] = {"games": len(grp)}
        for order in ("as_given", "canonical"):
            b = block(grp, order, gp.classes, False)
            by_set[name][order] = {"reference_games_equal": b["reference"]["games_equal"],
                                   "reference_cells_differ": b["reference"]["cells_differ"],
                                   "machine_gate_games_failing": b["machine_gate"]["games_failing"],
                                   "by_pbp_status": b["gate"]["by_pbp_status"]}
    by_pull = {}
    for pull in sorted({r["pull"] for r in rows}):
        grp = [r for r in measured if r["pull"] == pull]
        by_pull[pull] = {"games": sum(r["pull"] == pull for r in rows),
                         "reference_games_equal_file_order": sum(bool(r["as_given"]["equal"]) for r in grp),
                         "reference_games_equal_canonical_order": sum(bool(r["canonical"]["equal"]) for r in grp)}
    pack_caps = dict(gp.values)
    out = {
        "slice": "E1", "what": "The production state fold (src/msu_alpha/state/) against the reference fold of the build "
                               "freeze (tools/state/k09_fold.py, tools/specgen/platform/fold_all.py), on every held game.",
        "tool": "tools/product/e1_census.py", "command": COMMAND,
        "note": "Aggregates and game codes only. The code -> game rule is src/msu_alpha/lake/held.py (the rule of the "
                "reference loader). No row, id or name of the licensed files is here, and no code is listed by set.",
        "row_orders": {"as_given": "the rows in the order the file holds them: the order the reference fold reads, "
                                   "and the order of results/platform_test/team_neutral.json",
                       "canonical": "period, game clock, then the source's own play id: the order production stores. "
                                    "The reference is given the same rows in that order."},
        "pack": {"data_platform": gp.pack_version, "gate_params": pack_caps},
        "games_held": len(rows), "games_without_a_game_record": sum(bool(r.get("no_record")) for r in rows),
        "games_the_census_could_not_measure": sorted((r["code"] for r in rows if r.get("census_error")), key=code_number),
        "games_measured": len(measured),
        "holdout": {"holdout_touched": True, "held_out_games_read": by_set["held_out"]["games"],
                    "use": "read once to score: equality with the reference, the machine gate, the game gate. "
                           "No rule, cap or order was chosen on them.",
                    "seen_before_the_split": "the typing rules, the gate caps and the break classes were made on the "
                                             "first 37 games; for those the census is not evidence about unseen games"},
        "exit_test": {
            "statement": "every held game: transitions, segments, break counters, possessions and the gate row of "
                         "the production fold equal the reference fold, 0 cells differ, in both row orders",
            "file_order": {k: v for k, v in block(measured, "as_given", gp.classes, False)["reference"].items()},
            "canonical_order": {k: v for k, v in block(measured, "canonical", gp.classes, False)["reference"].items()},
        },
        "first_37": {"file_order": block(first, "as_given", gp.classes, True),
                     "canonical_order": block(first, "canonical", gp.classes, True), **whole(first)},
        "later_games": {"file_order": {k: v for k, v in block(later, "as_given", gp.classes, False).items() if k != "breaks"},
                        "canonical_order": block(later, "canonical", gp.classes, False), **whole(later)},
        "all_games": {"canonical_order": {k: v for k, v in block(measured, "canonical", gp.classes, False).items()
                                          if k in ("games", "pbp_rows", "transitions", "segments", "machine_gate", "gate",
                                                   "game_facts", "repeatable", "mirror", "focus_views")},
                      **whole(measured)},
        "games_of_two_other_teams": {
            "acceptance_row": "ACC-DP-TN-9 (at least 10 games the focus programme does not play)",
            "canonical_order": {k: v for k, v in block(other_teams, "canonical", gp.classes, False).items()
                                if k in ("games", "machine_gate", "gate", "repeatable", "mirror", "focus_views")}},
        "by_set": by_set, "by_pull_folder": by_pull,
    }
    e, f37, lat = out["exit_test"], out["first_37"], out["later_games"]["canonical_order"]
    mg, unclassified = lat["machine_gate"], lat["breaks"]["unclassified_kinds"]
    out["acceptance"] = {
        "exit_test_equal_to_the_reference_on_every_held_game": {
            "met": all(e[o]["games_equal"] == e[o]["games_compared"] == len(measured) and e[o]["cells_differ"] == 0
                       for o in ("file_order", "canonical_order")) and len(measured) == len(rows),
            "kind": "census: it proves 'same as the reference', nothing about unseen games"},
        "first_37_numbers_of_the_prototype_in_file_order": {
            "met": (f37["file_order"]["transitions"], f37["file_order"]["segments"]) == (19226, 74137)
            and f37["file_order"]["gate"]["by_pbp_status"] == {"broken_attribution": 1, "ok_with_gaps": 36}
            and f37["file_order"]["gate"]["by_lineup_status"] == {"ok": 34, "unreliable": 3},
            "kind": "census, seen before the split"},
        "machine_gate_on_games_stored_after_the_rules_were_written": {
            "games": mg["games_passing"] + mg["games_failing"], "games_failing": mg["games_failing"],
            "failure_rate_interval_95_exact": mg["failure_rate_interval_95_exact"],
            "met": mg["games_failing"] == 0,
            "kind": "these games were not seen when the typing rules were written; they are not assigned to a set yet"},
        "every_break_kind_has_a_class_on_later_games": {
            "unclassified_kinds": unclassified, "unclassified_breaks": lat["breaks"]["by_class"].get("unclassified", 0),
            "met": unclassified == 0, "kind": "the class table of the pack was written on the first 37 games"},
        "fold_time_median_s_at_most_0.2": {"first_37": f37["fold_s"]["median"], "all_games": out["all_games"]["fold_s"]["median"],
                                            "met": f37["fold_s"]["median"] <= 0.2 and out["all_games"]["fold_s"]["median"] <= 0.2},
    }
    return out


LICENSED_KEYS = ("playText", "participants", "onFloor", "shotInfo", "sourceId", "gameSourceId", "gameId", "wallclock")
ID_DIGITS = 9                           # the source's own game ids are this long


def private_strings_in(result, forbidden) -> list:
    """Places where a result meant for the repo holds something private. [] = safe.

    Text (every key and every string value): no name and no id of a held game inside it, no key of a licensed
    row. Numbers: every number of the result is a count, a share or a time. A large count can by chance hold or
    equal the six digits of a game id of the pull, so a number is refused only when it equals a long id of the
    source (nine digits or more: no count meets one of those by chance)."""
    forbidden = sorted(set(forbidden))
    long_ids = {int(s) for s in forbidden if s.isdigit() and len(s) >= ID_DIGITS}
    bad = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                check_text(str(k), path)
                walk(v, f"{path}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
        elif isinstance(o, str):
            check_text(o, path)
        elif isinstance(o, int) and not isinstance(o, bool) and o in long_ids:
            bad.append(f"{path}: a number that is an id of a held game")

    def check_text(text, path):
        if text in LICENSED_KEYS:
            bad.append(f"{path}: a key of a licensed row")
        if any(s in text for s in forbidden):
            bad.append(f"{path}: a name or an id of a held game")

    walk(result, "")
    return bad


def assert_public_safe(result: dict) -> None:
    """No real game id and no name of the held games may reach the repo. The list is private; the run wrote it."""
    forbidden = json.loads((census_dir() / "forbidden.json").read_text(encoding="utf-8"))
    bad = private_strings_in(result, forbidden)
    if bad:
        raise SystemExit(f"{len(bad)} private values would reach the public result: nothing written ({bad[0].split(':')[0]})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--aggregate", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--limit", type=int, default=None, help="measure at most this many games in this call")
    ap.add_argument("--codes", nargs="*", help="only these game codes")
    a = ap.parse_args(argv)
    if a.run:
        return run(a.workers, a.limit, set(a.codes) if a.codes else None)
    if a.aggregate or a.check:
        if not (census_dir() / "index.json").exists():
            raise SystemExit("no private census file: run --run first")
        index = json.loads((census_dir() / "index.json").read_text(encoding="utf-8"))
        result = aggregate(listed_lines())
        result["census"] = {"games_listed": index["games_held"], "listed_utc": index["listed_utc"],
                            "games_by_pull_folder": index["games_by_pull_folder"], "code_version": index["code_version"],
                            "codes": "P01 to P568 are fixed. A code above P568 is the one of this listing: it moves "
                                     "if a file is added to the newest pull folder (codes follow the file names)."}
        if a.check:
            old = json.loads(PUBLIC.read_text(encoding="utf-8"))
            same = json.loads(json.dumps(result, sort_keys=True)) == old
            print("results/product/E1.json equals the private census file" if same else "E1.json differs from the census file")
            return 0 if same else 1
        assert_public_safe(result)
        PUBLIC.parent.mkdir(parents=True, exist_ok=True)
        PUBLIC.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        e = result["exit_test"]
        print(json.dumps({"games_held": result["games_held"], "file_order": e["file_order"],
                          "canonical_order": e["canonical_order"]}, indent=1)[:3000])
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
