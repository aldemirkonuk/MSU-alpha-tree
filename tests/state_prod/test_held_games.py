"""The production fold on the held games. Reads the private folder; skipped when it is absent.

What is tested here, each number against the acceptance of slice E1 (docs/build/STREAM_E.md) and against
results/product/E1.json:

  the first 37 games (codes P01 to P37)   a fresh run of every measurement, in both row orders, with the numbers
                                          of the reference prototype (config/data_platform.yaml, ACC-DP-TN-2 to 10)
  later games                             a seeded sample is measured again and compared with the census
  the whole census                        results/product/E1.json equals the private per-game file
  the loader                              codes and records equal the reference loader

The census of every held game takes most of an hour, so it is a tool run (tools/product/e1_census.py --run), not
a test. The sample below guards it; MSU_ALPHA_E1_SAMPLE sets the sample size.

Held-out games are read here to score equality with the reference, never to choose anything.
"""
from __future__ import annotations

import json
import os
import random
import statistics
import sys
from pathlib import Path

import pytest

from msu_alpha import state as S
from msu_alpha.lake import held, split
from msu_alpha.state import adapter

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "results" / "product" / "E1.json"
OLD_PULLS_BEFORE = "2026-12-05"          # pull folders before this date are complete: their codes never move
SAMPLE_N = int(os.environ.get("MSU_ALPHA_E1_SAMPLE", "24"))
VOLATILE = ("fold_s",)                   # wall time: reported, never compared

pytestmark = pytest.mark.skipif(not held.source_dir().is_dir(), reason="private play-by-play not present")


@pytest.fixture(scope="session")
def census(oracle):
    import e1_census as C
    return C


@pytest.fixture(scope="session")
def old_root(tmp_path_factory):
    """A private root that holds only the complete pull folders (links, nothing is copied)."""
    root = tmp_path_factory.mktemp("held")
    base = root / "data" / "licensed" / held.SOURCE
    base.mkdir(parents=True)
    for day in sorted(p for p in held.source_dir().iterdir() if p.is_dir() and p.name < OLD_PULLS_BEFORE):
        (base / day.name).symlink_to(day, target_is_directory=True)
    return root


@pytest.fixture(scope="session")
def games(old_root):
    return held.discover(old_root)


@pytest.fixture(scope="session")
def records():
    return held.load_records()


@pytest.fixture(scope="session")
def first(census, games, records):
    """Every measurement of the first 37 games, fresh. About a minute."""
    import e1_measure as M
    out = {}
    for g in games[:M.FIRST_BATCH]:
        out[g.code] = M.measure(g.code, records[g.source_game_id], g.load_plays(), both_orders_in_full=True)
    return out


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in VOLATILE and not k.endswith("_s")}
    return [strip(v) for v in o] if isinstance(o, list) else o


# ------------------------------------------------------------------------------------------- the first 37 games
def test_the_first_37_are_the_games_of_the_plan(games):
    assert len(games) == 568 and [g.code for g in games[:3]] == ["P01", "P02", "P03"]
    assert sum(g.pull_folder < "2026-12-04" for g in games) == 37


def test_exit_test_on_the_first_37_in_the_order_of_the_file(first, census, pack_gate):
    b = census.block(list(first.values()), "as_given", pack_gate.classes, True)
    assert b["reference"] == {"games_compared": 37, "games_equal": 37, "cells_differ": 0, "games_not_equal": [],
                              "games_the_reference_cannot_fold": 0, "games_production_cannot_fold": 0}
    assert all(r["as_given"]["signature_equal"] for r in first.values())
    assert (b["transitions"], b["segments"]) == (19226, 74137)
    assert b["gate"]["by_pbp_status"] == {"broken_attribution": 1, "ok_with_gaps": 36}
    assert b["gate"]["by_lineup_status"] == {"ok": 34, "unreliable": 3}
    assert b["gate"]["games_not_passing"] == {"P03": "broken_attribution"}
    assert sorted(c for c, r in first.items() if r["as_given"]["gate"]["lineup_status"] != "ok") == ["P03", "P28", "P30"]


def test_exit_test_on_the_first_37_in_the_canonical_order(first, census, pack_gate):
    b = census.block(list(first.values()), "canonical", pack_gate.classes, True)
    assert b["reference"]["games_equal"] == 37 and b["reference"]["cells_differ"] == 0
    assert all(r["canonical"]["signature_equal"] for r in first.values())
    assert b["machine_gate"]["games_failing"] == 0
    assert b["gate"]["by_pbp_status"] == {"broken_attribution": 1, "ok_with_gaps": 36}
    assert b["gate"]["by_lineup_status"] == {"ok": 34, "unreliable": 3}
    assert b["breaks"]["unclassified_kinds"] == 0
    w = census.whole(list(first.values()))
    assert w["shuffled_rows_equal"] == 37 and w["gate_status_canonical_equals_file_order"] == 37


def test_acc_dp_tn_2_machine_gate(first, census, pack_gate):
    for order in ("as_given", "canonical"):
        m = census.block(list(first.values()), order, pack_gate.classes, True)["machine_gate"]
        assert (m["untyped_transitions"], m["transitions_outside_listed_dimensions"], m["segment_breaks"],
                m["view_cells_differ"], m["side_credited_rows_without_a_side"]) == (0, 0, 0, 0, 0), order
        assert m["side_credited_rows"] == 17251 and m["games_passing"] == 37
    assert census.block(list(first.values()), "as_given", pack_gate.classes, True)["machine_gate"]["view_cells"] == 601863


def test_acc_dp_tn_3_repeatable(first, census, pack_gate):
    for order in ("as_given", "canonical"):
        r = census.block(list(first.values()), order, pack_gate.classes, True)["repeatable"]
        assert r == {"games": 37, "second_run_equal": 37, "names_and_team_ids_recoded_equal": 37}, order


def test_acc_dp_tn_4_stays_failed_as_in_the_pack(first, census, pack_gate):
    f = census.block(list(first.values()), "as_given", pack_gate.classes, True)["game_facts"]
    assert (f["games_checked"], f["final_score_equal"], f["final_score_equal_all_games"]) == (36, 36, 37)
    assert f["points_in_possessions_equal_final"] == 36
    assert (f["games_over_possession_cap"], f["possession_diff_max"]) == (12, 3)      # the row the pack marks failed


def test_acc_dp_tn_5_mirror(first, census, pack_gate):
    for order in ("as_given", "canonical"):
        b = census.block(list(first.values()), order, pack_gate.classes, True)
        assert b["mirror"] == {"games_tested": 36, "games_equal": 36, "cells_differ": 0,
                               "all_games": {"games": 37, "games_equal": 37, "cells_differ": 0}}, order
        assert b["breaks"]["floor_placed_by_default"] == 0


def test_acc_dp_tn_6_focus_views(first, census, pack_gate):
    v = census.block(list(first.values()), "as_given", pack_gate.classes, True)["focus_views"]
    assert v == {"views": 74, "cells_compared": 263072, "cells_differ": 0, "cells_differ_team_a_vs_team_b_swapped": 0,
                 "sum_rule_rows": 17500, "sum_rule_broken": 0, "calls_without_focus_refused": 37,
                 "rows_for_a_team_that_does_not_play": 0}
    c = census.block(list(first.values()), "canonical", pack_gate.classes, True)["focus_views"]
    assert (c["views"], c["cells_differ"], c["cells_differ_team_a_vs_team_b_swapped"], c["sum_rule_broken"]) == (74, 0, 0, 0)


def test_acc_dp_tn_8_every_break_has_a_class(first, census, pack_gate):
    br = census.block(list(first.values()), "as_given", pack_gate.classes, True)["breaks"]
    assert (br["total"], br["kinds_seen"], br["unclassified_kinds"], br["spec_fault_kinds_without_proposal"]) == (5224, 42, 0, 0)
    assert br["by_class"] == {"label_fault": 4040, "source_gap": 348, "spec_fault": 836}
    assert br["kinds_by_class"] == {"label_fault": 1, "source_gap": 17, "spec_fault": 24}


def test_acc_dp_tn_10_site_values(first, census):
    n = census.whole(list(first.values()))["neutral_site"]
    assert n == {"games": 37, "neutral_site_games": 8, "neutral_rows": 16, "home_rows": 29, "away_rows": 29,
                 "team_rows": 74, "games_site_rule_holds": 37}
    assert census.whole(list(first.values()))["side_rows_team_id_disagrees"] == 0


def test_fold_time(first, machine, games, records):
    """Median wall time of one fold, packs loaded, on the first 37 games: at most 0.2 s."""
    import time
    times = []
    for g in games[:37]:
        game, plays = adapter.neutral_game(records[g.source_game_id]), g.load_plays()
        t0 = time.perf_counter()
        S.fold_game(game, plays, machine)
        times.append(time.perf_counter() - t0)
    assert statistics.median(times) <= 0.2, sorted(times)


def test_the_gate_statuses_are_those_the_split_was_drawn_on(first, games):
    """docs/build/STREAM_E.md, section 7: the production gate must give the statuses of the register."""
    register = split.load()
    stored = {(r["source"], r["game_id"]): r["pbp_status"] for r in register["games"]}
    n = 0
    for g in games[:37]:
        key = (g.source, str(g.source_game_id))
        if key in stored:
            n += 1
            for order in ("as_given", "canonical"):
                assert first[g.code][order]["gate"]["pbp_status"] == stored[key], (g.code, order)
    assert n == 37


# ---------------------------------------------------------------------------------- results/product/E1.json
@pytest.fixture(scope="session")
def public():
    if not PUBLIC.exists():
        pytest.skip("results/product/E1.json is not written yet")
    return json.loads(PUBLIC.read_text(encoding="utf-8"))


def test_the_public_result_of_the_first_37_equals_a_fresh_run(first, census, pack_gate, public):
    rows = list(first.values())
    fresh = {"file_order": census.block(rows, "as_given", pack_gate.classes, True),
             "canonical_order": census.block(rows, "canonical", pack_gate.classes, True), **census.whole(rows)}
    assert strip(json.loads(json.dumps(fresh, sort_keys=True))) == strip(public["first_37"])


def test_the_public_result_equals_the_private_census_file(census, public):
    if not (census.census_dir() / "index.json").exists():
        pytest.skip("the private census file is not on this machine")
    index = json.loads((census.census_dir() / "index.json").read_text(encoding="utf-8"))
    fresh = census.aggregate(census.listed_lines())
    assert strip(json.loads(json.dumps(fresh, sort_keys=True))) == strip({k: v for k, v in public.items() if k != "census"})
    assert public["census"]["games_listed"] == index["games_held"] == public["games_held"]


def test_the_public_result_states_the_exit_test_and_holds_nothing_private(census, public, games, records):
    e = public["exit_test"]
    for order in ("file_order", "canonical_order"):
        assert e[order]["games_compared"] == public["games_measured"]
        assert e[order]["games_equal"] + len(e[order]["games_not_equal"]) == e[order]["games_compared"]
    assert public["holdout"]["holdout_touched"] is True
    all_games = held.discover()
    assert census.private_strings_in(public, held.forbidden_strings(all_games, records)) == []
    assert "development" in public["by_set"] and all(set(v) <= {"games", "as_given", "canonical"} for v in public["by_set"].values())
    register = split.load()
    code_of = {str(g.source_game_id): g.code for g in all_games}
    held_out = {code_of[r["game_id"]] for r in register["games"] if r["set"] == "held_out" and r["game_id"] in code_of}
    listed = set(public["exit_test"]["file_order"]["games_not_equal"]) | set(public["first_37"]["file_order"]["gate"]["games_not_passing"])
    # slice E4 assigned the later games on 4 Dec 2026 (batch 2026-12-05): the draw of the first 37 still holds 13
    first_batch = min(r["batch"] for r in register["games"])
    assert sum(r["set"] == "held_out" and r["batch"] == first_batch for r in register["games"]) == 13
    assert len(held_out) >= 13 and not held_out & listed, "no code of a held-out game is named in the public result"


# ------------------------------------------------------------------------------------------------ later games
def test_a_sample_of_later_games_folds_as_the_reference_and_as_the_census_says(census, games, records):
    """A seeded sample of the complete pull of 4 Dec (codes P38 to P568, which never move)."""
    import e1_measure as M
    later = [g for g in games if M.code_number(g.code) > M.FIRST_BATCH and g.source_game_id in records]
    sample = random.Random(20261204).sample(later, min(SAMPLE_N, len(later)))
    lines = census.read_lines(census.census_dir() / "games.jsonl") if (census.census_dir() / "games.jsonl").exists() else {}
    cv = census.code_version()
    compared = 0
    for g in sample:
        rec = records[g.source_game_id]
        m = M.measure(g.code, rec, g.load_plays())
        for order in ("as_given", "canonical"):
            assert m[order]["equal"] and m[order]["signature_equal"] and m[order]["cells_differ"] == 0, (g.code, order)
        assert m["shuffled_equal"] and m["canonical"]["second_run_equal"] and m["canonical"]["recoded_equal"], g.code
        assert m["canonical"]["mirror_cells_differ"] == 0, g.code
        line = lines.get(census.game_key(g, rec))
        if line is not None and line.get("code_version") == cv:
            compared += 1
            keep = lambda r: strip({k: v for k, v in r.items() if k in m})  # noqa: E731
            assert keep(line) == strip(json.loads(json.dumps(m))), g.code
    if lines and any(r.get("code_version") == cv for r in lines.values()):
        assert compared == len(sample)


# ---------------------------------------------------------------------------------------------------- the loader
def test_the_production_loader_lists_the_games_the_reference_loader_lists(oracle, old_root, games, records, monkeypatch):
    monkeypatch.setenv(held.PRIVATE_ENV, str(old_root))
    for d in (ROOT / "tools" / "specgen" / "platform",):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    import dplib as D
    ref = D.discover_games()
    assert [(g.code, g.cbbd_game_id, g.pulls) for g in ref] == [(g.code, g.source_game_id, g.pulls) for g in games]
    old_records = held.load_records(old_root)
    sample = ref[:37] + random.Random(7).sample(list(ref[37:]), 40)
    for g in sample:
        assert g.load_record(missing_ok=True) == old_records.get(g.cbbd_game_id), g.code
    # the newest folder adds records, and for a game held before it must not change what the fold reads
    for g in games:
        a, b = old_records.get(g.source_game_id), records.get(g.source_game_id)
        if a is not None:
            assert adapter.neutral_game(a) == adapter.neutral_game(b), g.code


# ------------------------------------------------------------------------------------------ every held game
@pytest.mark.skipif(os.environ.get("MSU_ALPHA_E1_ALL") != "1",
                    reason="every held game takes about half an hour: set MSU_ALPHA_E1_ALL=1, or run "
                           "tools/product/e1_census.py --run (the same comparison, resumable, two workers)")
def test_every_held_game_folds_as_the_reference_folds_it(oracle, machine, pack_gate, records):
    """The census as a test, in one process: both row orders, every stored row, break and gate row."""
    import e1_measure as M
    F, oparams, oclasses = M.oracle()
    not_equal, n = [], 0
    for g in held.discover():
        rec = records.get(g.source_game_id)
        if rec is None:
            continue
        plays, game = g.load_plays(), adapter.neutral_game(rec)
        for order in ("as_given", "canonical"):
            src = plays if order == "as_given" else adapter.order_rows(plays, "canonical")[0]
            o = F.fold_game(game, src)
            p = S.fold_game(game, plays, machine, order)
            if M.compare(o, F.game_gate(o, o.poss, oparams, oclasses), p, S.game_gate(p, pack_gate)):
                not_equal.append((g.code, order))
        n += 1
    assert n >= 568 and not_equal == []
