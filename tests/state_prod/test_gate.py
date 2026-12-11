"""The game-quality gate (config/data_platform.yaml, ALG-TN-4) and the break classes (ALG-TN-6)."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import toy
from msu_alpha import state as S
from msu_alpha.state import adapter, gate as G, possessions as PO

ROOT = Path(__file__).resolve().parents[2]


def fold(machine, plays=None, rec=None):
    return S.fold_game(adapter.neutral_game(rec or toy.record()), plays if plays is not None else toy.clean_game(), machine)


def status(machine, gate, name):
    plays, rec = toy.variants()[name]
    f = fold(machine, plays, rec)
    return f, S.game_gate(f, gate)


def test_the_gate_params_are_those_of_the_pack_and_nothing_else(pack_gate):
    pack = yaml.safe_load((ROOT / "config" / "data_platform.yaml").read_text(encoding="utf-8"))
    params = pack["team_neutral"]["params"]
    assert pack_gate.values == {n: params[n]["value"] for n in G.PARAM_NAMES}
    assert pack_gate.pack_version == str(pack["version"])
    assert set(pack_gate.classes) == {b["kind"] for b in pack["team_neutral"]["break_classes"]}
    with pytest.raises(G.GateError):
        pack_gate.with_values(gate_max_everything=1)
    with pytest.raises(G.GateError):
        G.gate_params_from_pack({"team_neutral": {"params": {}}})
    lifted = pack_gate.with_values(gate_max_clock_gap_s=1200)
    assert lifted["gate_max_clock_gap_s"] == 1200 and pack_gate["gate_max_clock_gap_s"] == params["gate_max_clock_gap_s"]["value"]


def test_the_clean_game_is_ok_and_has_every_column_of_the_gate_row(machine, gate):
    f, g = status(machine, gate, "clean")
    assert g["pbp_status"] == "ok" and g["lineup_status"] == "ok" and S.passes_gate(g)
    assert set(g) == {"game_id", "pass", "untyped_transitions", "segment_breaks", "view_cells_differ",
                      "minority_side_share", "periods_missing", "clock_gap_max_s", "final_score_equal",
                      "points_credited_equal", "possession_diff_max", "breaks_spec_fault", "breaks_source_gap",
                      "breaks_label_fault", "breaks_lineup", "breaks_unclassified", "unknown_floor_labels",
                      "pbp_status", "lineup_status"}


# ---- made-up games that must fail the gate, each with its status ----
def test_one_side_on_every_row_is_broken_attribution(machine, gate):
    f, g = status(machine, gate, "one_sided")
    assert g["minority_side_share"] == 0 and g["pbp_status"] == "broken_attribution" and not S.passes_gate(g)
    assert f.checks["untyped_transitions"] == 0 and f.checks["segment_breaks"] == 0     # the machine gate does not see it


def test_a_label_on_both_sides_is_broken_attribution(machine, gate):
    plays = toy.clean_game()
    toy.by_n(plays, 4)["team"] = toy.HOME_NAME                 # the away row carries the home label
    f = fold(machine, plays)
    assert not f.adapter["label_map_valid"] and f.adapter["ambiguous_labels"] == 1
    assert f.adapter["floor_placed_by_map"] == 0 and f.adapter["floor_placed_by_default"] == 0
    assert S.game_gate(f, gate)["pbp_status"] == "broken_attribution"


def test_a_record_that_is_not_final_is_broken_score(machine, gate):
    assert status(machine, gate, "not_final")[1]["pbp_status"] == "broken_score"


def test_a_game_with_a_period_removed_is_broken_coverage(machine, gate):
    f, g = status(machine, gate, "second_half_only")
    assert f.checks["final_score_equal"] and f.checks["periods_missing"] == 1 and g["pbp_status"] == "broken_coverage"
    f, g = status(machine, gate, "first_half_only")
    assert f.checks["final_score_equal"] and g["pbp_status"] == "broken_coverage"


def test_a_basket_credited_to_the_other_side_is_broken_attribution(machine, gate):
    f, g = status(machine, gate, "wrong_credit")
    c = f.checks
    assert c["final_score_equal"] and not c["points_credited_equal"] and f.adapter["label_map_valid"]
    assert (c["points_credited_home"], c["points_credited_away"], c["periods_credit_differs"]) == (11, 2, 1)
    assert g["pbp_status"] == "broken_attribution" and g["points_credited_equal"] is False


def test_an_untyped_play_type_fails_the_machine_gate(machine, gate):
    f, g = status(machine, gate, "untyped_play_type")
    assert g["untyped_transitions"] == 1 and g["pbp_status"] == "too_many_gaps" and not S.passes_gate(g)
    assert G.class_of("TRN-01 untyped playType Mystery Event", gate.classes) == ("spec_fault", G.MACHINE_GATE)


def test_a_segment_break_fails_the_machine_gate(machine, gate):
    f = fold(machine)
    f.breaks["SEG-02 gap"] += 1
    f.checks["segment_breaks"] = 1
    g = S.game_gate(f, gate)
    assert g["pbp_status"] == "too_many_gaps" and g["breaks_spec_fault"] == 1


def test_a_view_cell_that_differs_fails_the_machine_gate(machine, gate):
    f = fold(machine)
    f.checks["view_cells_differ"] = 1
    assert S.game_gate(f, gate)["pbp_status"] == "too_many_gaps"


def test_the_clock_gap_cap_of_the_pack(machine, pack_gate):
    cap = pack_gate["gate_max_clock_gap_s"]
    f = fold(machine)
    assert f.checks["periods_missing"] == 0 and f.checks["clock_gap_max_s"] > cap      # the hand-built game is sparse
    assert S.game_gate(f, pack_gate)["pbp_status"] == "broken_coverage"                # the pack's cap does fire
    f.checks["clock_gap_max_s"] = cap
    assert S.game_gate(f, pack_gate)["pbp_status"] == "ok"                             # at the cap: passes
    f.checks["clock_gap_max_s"] = cap + 1
    g = S.game_gate(f, pack_gate)
    assert g["pbp_status"] == "broken_coverage" and g["clock_gap_max_s"] == cap + 1 and not S.passes_gate(g)


def test_a_game_no_games_file_names_has_a_status_and_is_not_folded():
    assert S.without_record_status() == {"pbp_status": "missing_record", "lineup_status": "missing"}
    assert not S.passes_gate(S.without_record_status())


# ---- counted breaks and their caps ----
def test_counted_breaks_make_ok_with_gaps_and_the_cap_stops_them(machine, gate):
    f, g = status(machine, gate, "gap")
    assert f.checks["final_score_equal"] and sum(f.breaks.values()) > 0
    assert g["breaks_unclassified"] == 0 and g["pbp_status"] == "ok_with_gaps" and S.passes_gate(g)
    assert S.game_gate(f, gate.with_values(gate_max_source_gap_breaks=0))["pbp_status"] == "too_many_gaps"
    g2 = S.game_gate(f, gate.with_classes({}))               # no class table: every break is unclassified, and counted
    assert g2["breaks_unclassified"] == sum(f.breaks.values()) and g2["pbp_status"] == "ok_with_gaps"
    assert S.game_gate(f, gate.with_classes({}).with_values(gate_max_source_gap_breaks=0))["pbp_status"] == "too_many_gaps"


def test_a_missed_possession_rule_is_one_more_counted_break(machine, gate):
    f = fold(machine)
    f.poss = f.poss + [dict(f.poss[0]), dict(f.poss[0])]      # two more possessions of one side in the first half
    g = S.game_gate(f, gate)
    assert g["possession_diff_max"] == 2 and g["pbp_status"] == "ok_with_gaps"
    assert S.game_gate(f, gate.with_values(gate_max_source_gap_breaks=0))["pbp_status"] == "too_many_gaps"
    assert S.game_gate(f, gate.with_values(gate_possession_diff_max=2))["pbp_status"] == "ok"


def test_lineup_statuses(machine, gate):
    assert status(machine, gate, "no_floor")[1]["lineup_status"] == "missing"
    f, g = status(machine, gate, "unknown_floor_label")
    assert g["unknown_floor_labels"] == 135 and g["lineup_status"] == "unreliable" and g["pbp_status"] == "ok"
    assert f.breaks[G.LIN01] == 135 and f.adapter["floor_placed_by_default"] == 0
    f = fold(machine)
    f.breaks[G.LINEUP_KINDS[0]] = gate["gate_max_lineup_breaks"] + 1
    g = S.game_gate(f, gate)
    assert g["lineup_status"] == "unreliable" and g["breaks_lineup"] == gate["gate_max_lineup_breaks"] + 1
    assert g["pbp_status"] == "ok"                           # lineup breaks are counted apart
    f.breaks[G.LINEUP_KINDS[0]] = gate["gate_max_lineup_breaks"]
    assert S.game_gate(f, gate)["lineup_status"] == "ok"


# ---- coverage and credit ----
def clock_rows(machine, *periods, step=30):
    out = []
    for p in periods:
        out += [{"period": p, "clock_s": sec} for sec in range(machine.period_length_s(p), -1, -step)]
    return out


def test_coverage_measures_the_longest_stretch_of_clock_without_a_row(machine):
    cov = lambda rows: adapter.coverage(rows, machine.half_length_s, machine.extra_period_length_s)  # noqa: E731
    assert cov(clock_rows(machine, 1, 2)) == {"periods_missing": 0, "clock_gap_max_s": 30}
    assert cov(clock_rows(machine, 1, 2, 3)) == {"periods_missing": 0, "clock_gap_max_s": 30}
    assert cov(clock_rows(machine, 2)) == {"periods_missing": 1, "clock_gap_max_s": 1200}
    assert cov(clock_rows(machine, 1)) == {"periods_missing": 1, "clock_gap_max_s": 1200}     # a game has two halves
    assert cov(clock_rows(machine, 1, 3))["periods_missing"] == 1
    assert cov([]) == {"periods_missing": 2, "clock_gap_max_s": 1200}
    rows = clock_rows(machine, 1, 2)
    middle = [r for r in rows if not (r["period"] == 2 and 300 < r["clock_s"] < 900)]
    assert cov(middle) == {"periods_missing": 0, "clock_gap_max_s": 600}
    tail = [r for r in rows if not (r["period"] == 2 and r["clock_s"] < 400)]
    assert cov(tail)["clock_gap_max_s"] == 420
    late = [r for r in rows if not (r["period"] == 1 and r["clock_s"] > 1000)]
    assert cov(late)["clock_gap_max_s"] == 210
    assert cov(list(reversed(rows))) == {"periods_missing": 0, "clock_gap_max_s": 30}       # row order is not the clock


def test_the_credit_check_is_per_period_and_side_and_says_what_it_cannot_see():
    rows = lambda plays: adapter.adapt(plays, "G1")[0]  # noqa: E731
    base = adapter.credited_points(rows(toy.clean_game()))
    assert base == {"points_credited_home": 9, "points_credited_away": 4, "periods_credit_differs": 0}
    p2 = toy.clean_game()
    toy.by_n(p2, 21).update(isHomeTeam=None)                 # a scoring row without a side: credited to nobody
    assert adapter.credited_points(rows(p2)) == {"points_credited_home": 7, "points_credited_away": 4,
                                                 "periods_credit_differs": 1}
    p3 = toy.clean_game()                                    # the stated limit: two baskets of equal value exchanged
    toy.to_home(toy.by_n(p3, 13))
    toy.by_n(p3, 17).update(isHomeTeam=False, team=toy.AWAY_NAME, teamId=toy.AWAY_ID)
    assert adapter.credited_points(rows(p3)) == base


def test_every_row_of_a_side_credited_play_type_carries_a_side(machine):
    plays = toy.clean_game()
    toy.by_n(plays, 5).update(isHomeTeam=None)               # a rebound credited to nobody
    assert fold(machine, plays).adapter["side_credited_rows_without_a_side"] == 1
    assert set(adapter.NO_SIDE_TYPES) == {"OfficialTVTimeOut", "End Period", "End Game", "Jumpball"}


# ---- break classes and context rules ----
def test_context_rules_split_a_break_kind_and_each_part_has_a_class(machine, gate):
    cases = {"opening": (G.OPENING, "opening_possession"), "split_trip": (G.TRIP_SPLIT, "free_throw_trip"),
             "no_number": (G.NO_FT_NUMBER, "free_throw_text"), "timeout_after_subs": (G.TIMEOUT_AFTER_SUBS, None),
             "extra_period": (G.OPENING, "opening_possession"), "nine_on_the_first_row": (G.LINEUP_SEED, "lineup_seed"),
             "gap": (G.AT_FT_TRIP, None)}
    for name, (suffix, gap) in cases.items():
        f, g = status(machine, gate, name)
        hit = [k for k in f.breaks if k.endswith(suffix)]
        assert hit, (name, dict(f.breaks))
        assert g["breaks_unclassified"] == 0, name
        if gap:
            assert all(G.class_of(k, gate.classes)[1] == gap for k in hit), name
        assert all(len(f.where[k]) == f.breaks[k] for k in f.breaks if k != G.LIN01), name
    f, _ = status(machine, gate, "split_trip")
    assert f.breaks["TRN-03 T12 from S2" + G.TRIP_SPLIT] == 1
    f, _ = status(machine, gate, "extra_period")
    assert f.breaks[PO.POS01 + G.OPENING] == 1 and G.class_of(PO.POS01 + G.OPENING, gate.classes)[0] == "spec_fault"


def test_the_trip_rule_reads_its_width_from_the_pack(machine):
    plays = toy.clean_game()
    for n in (9, 10):
        toy.by_n(plays, n)["secondsRemaining"] = 1100 - machine.trip_clock_max_s - 1       # one second too far
    f = fold(machine, plays)
    assert not any(k.endswith(G.TRIP_SPLIT) for k in f.breaks) and f.breaks["TRN-03 T12 from S2"] >= 1


def test_every_class_of_the_pack_is_one_the_gate_counts(pack_gate):
    classes = {b["class"] for b in pack_gate.classes.values()}
    assert classes <= {"spec_fault", "source_gap", "label_fault"}
    assert G.class_of("a kind nobody has read", pack_gate.classes) == ("unclassified", "unclassified")
    by = G.breaks_by_class({G.LIN01: 7, G.LINEUP_KINDS[0]: 2, "SEG-01 overlap": 1, "a kind nobody has read": 3},
                           pack_gate.classes)
    assert dict(by) == {"lineup": 2, "machine": 1, "unclassified": 3}
    assert len(G.CONTEXT_RULES) == 6
