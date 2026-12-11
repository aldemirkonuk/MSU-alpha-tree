"""The production fold on hand-built games: transitions, ids, segments, the as-of read and the segment checks."""
from __future__ import annotations

import copy
from collections import Counter

import pytest

import toy
from msu_alpha import state as S
from msu_alpha.lake import keys
from msu_alpha.state import adapter, fold as FO


def fold(machine, plays=None, rec=None, order="canonical"):
    return S.fold_game(adapter.neutral_game(rec or toy.record()), plays if plays is not None else toy.clean_game(),
                       machine, order)


def test_clean_game_folds_without_a_break(machine):
    f = fold(machine)
    c = f.checks
    assert dict(f.breaks) == {} and c["pbp_rows"] == 27 and c["transitions"] == len(f.transitions) == 41
    assert c["segments"] == len(f.segments) == 197 and c["view_cells_differ"] == 0 and c["view_cells"] > 0
    assert c["final_score_equal"] and c["ended_in_final"] and c["periods"] == 2
    assert (c["untyped_transitions"], c["transitions_outside_listed_dimensions"], c["segment_breaks"]) == (0, 0, 0)
    assert f.transitions[0]["ttype"] == "T00" and f.transitions[-1]["ttype"] == "T24"
    assert Counter(t["dq"] for t in f.transitions)["inferred"] == c["transitions_inferred"] > 0
    assert f.pass_ == S.PASS == "pbp_only"


def test_the_game_row_takes_over_no_name():
    g = adapter.neutral_game(toy.record())
    assert g == {"game_id": "G1", "home_team_id": toy.HOME_ID, "away_team_id": toy.AWAY_ID, "home_score": 9,
                 "away_score": 4, "neutral_site": False, "home_away_source": "cbbd_listing"}
    assert toy.HOME_NAME not in str(g) and toy.AWAY_NAME not in str(g)


def test_rows_reach_the_fold_as_neutral_rows_without_a_name_or_a_team_id(machine):
    rows, facts = adapter.adapt(toy.clean_game(), "G1")
    assert rows[2]["id"] == "G1:cbbd:1003" and rows[2]["side"] == "home"
    assert set(rows[0]) == {"id", "play_id", "period", "clock_s", "ptype", "side", "text", "home_score", "away_score",
                            "scoring", "score_value", "participants", "floor"}
    assert all(set(p) == {"id", "side"} for r in rows for p in r["floor"])
    assert all(set(p) <= {"id"} for r in rows for p in r["participants"])
    assert facts["floor_placed_by_default"] == 0 and facts["unknown_floor_labels"] == 0 and facts["label_map_valid"]
    assert facts["side_credited_rows"] == 27 - 5 and facts["side_credited_rows_without_a_side"] == 0
    f = fold(machine)
    text = str(f.transitions) + str(f.segments)
    assert toy.HOME_NAME not in text and toy.AWAY_NAME not in text


def test_a_transition_id_holds_no_clock_and_no_order(machine):
    f = fold(machine)
    plays = toy.clean_game()
    toy.by_n(plays, 13)["secondsRemaining"] = 1069           # a clock fix of one row
    g = fold(machine, plays)
    a = {t["source_event_id"]: t["transition_id"] for t in f.transitions if t["source_event_id"]}
    b = {t["source_event_id"]: t["transition_id"] for t in g.transitions if t["source_event_id"]}
    assert a == b
    ids = [t["transition_id"] for t in f.transitions]
    assert len(set(ids)) == len(ids) and all(i.startswith("tr-") for i in ids)
    t = next(t for t in f.transitions if t["ttype"] == "T05")
    assert t["transition_id"] == keys.det_id("tr", "G1", "pbp_only", t["source_event_id"], "T05", 0)
    assert len({s["segment_id"] for s in f.segments}) == len(f.segments)


def test_order_index_counts_inside_one_clock_reading(machine):
    f = fold(machine)
    seen = Counter()
    for t in f.transitions:
        k = (t["period"], t["game_clock_ds"])
        assert t["order_index"] == seen[k]
        seen[k] += 1
    keys_ = [FO.sort_key(t["period"], t["game_clock_ds"], t["order_index"]) for t in f.transitions]
    assert keys_ == sorted(keys_)


def test_segments_are_half_open_and_cover_each_dimension_once(machine):
    f = fold(machine)
    by = {}
    for s in f.segments:
        by.setdefault(FO.dimension_name(s), []).append(s)
    end = f.transitions[-1]
    for rows in by.values():
        rows.sort(key=FO._from_key)
        for a, b in zip(rows, rows[1:]):
            assert FO._to_key(a) == FO._from_key(b) and a["value"] != b["value"]
        assert FO._to_key(rows[-1]) == FO.sort_key(end["period"], end["game_clock_ds"], end["order_index"])
    assert {"score_home", "possession_team", "flow_state", "lineup_home", "player_fouls:3"} <= set(by)
    assert all(s["src"] == "pbp" and s["dq"] in ("observed", "inferred") for s in f.segments)


def test_as_of_reads_the_state_at_a_clock_reading(machine):
    f = fold(machine)
    index = S.SegmentIndex(f.segments)
    assert S.as_of(index, 1, 1181)["score_home"] == "0"          # before the three
    assert S.as_of(f.segments, 1, 1180)["score_home"] == "3"     # after every transition of that reading
    assert S.as_of(index, 1, 1180, order_index=0)["score_home"] == "0"
    after_ft = S.as_of(index, 1, 1100)
    assert (after_ft["score_home"], after_ft["score_away"], after_ft["team_fouls_home"]) == ("3", "2", "1")
    assert after_ft["player_fouls:3"] == "1" and after_ft["possession_team"] == "home"
    assert S.as_of(index, 1, 1050)["lineup_home"] == "2|3|4|5|6"
    half = S.as_of(index, 1, 0)
    assert (half["score_home"], half["score_away"], half["possession_team"]) == ("5", "4", "none")
    final = S.as_of(index, 2, 0)
    assert (final["score_home"], final["score_away"], final["period_phase"]) == ("9", "4", "final")
    assert S.as_of(index, 1, 1200.4, order_index=-1) == {}       # before the first transition: nothing is known
    assert S.as_of(index, 2, 1150)["team_fouls_home"] == "0"     # team fouls start again in the second half


def test_as_of_equals_the_walk_at_every_transition(machine):
    for name, (plays, rec) in toy.variants().items():
        f = fold(machine, plays, rec)
        index = S.SegmentIndex(f.segments)
        for t, snap in zip(f.transitions, f.snapshots):
            view = S.as_of(index, t["period"], t["game_clock_ds"] / 10, t["order_index"])
            for dim, val in snap.items():
                if dim != "flow_state":
                    assert view[dim] == str(val), (name, dim)


def test_the_segment_checks_have_power(machine):
    f = fold(machine)
    walked = [type("T", (), {"transition_id": t["transition_id"]})() for t in f.transitions]
    assert FO.check_segments(copy.deepcopy(f.segments), walked) == Counter()
    score = sorted((s for s in f.segments if s["dimension"] == "score_home"), key=FO._from_key)
    gap = copy.deepcopy(f.segments)
    next(s for s in gap if s["segment_id"] == score[0]["segment_id"])["to_gc_ds"] += 50
    assert FO.check_segments(gap, walked)["SEG-02 gap"] == 1
    overlap = copy.deepcopy(f.segments)
    next(s for s in overlap if s["segment_id"] == score[0]["segment_id"])["to_gc_ds"] -= 50
    assert FO.check_segments(overlap, walked)["SEG-01 overlap"] == 1
    zero = copy.deepcopy(f.segments)
    z = next(s for s in zero if s["segment_id"] == score[0]["segment_id"])
    z.update(to_period=z["from_period"], to_gc_ds=z["from_gc_ds"], to_order=z["from_order"])
    assert FO.check_segments(zero, walked)["SEG-03 zero-length"] == 1
    orphan = copy.deepcopy(f.segments)
    orphan[5]["opened_by_transition_id"] = "tr-0000000000000000"
    assert FO.check_segments(orphan, walked)["SEG-04 boundary without exactly one transition"] == 1


def test_the_view_check_has_power(machine):
    f = fold(machine)
    typer_like = [type("T", (), {"period": t["period"], "gc_ds": t["game_clock_ds"], "order_index": t["order_index"],
                                 "snapshot": snap})() for t, snap in zip(f.transitions, f.snapshots)]
    assert FO.view_equals_walk(f.segments, typer_like, machine.pbp_dims) == (0, f.checks["view_cells"])
    wrong = copy.deepcopy(f.segments)
    next(s for s in wrong if s["dimension"] == "score_away" and s["value"] == "2")["value"] = "3"
    differ, _ = FO.view_equals_walk(wrong, typer_like, machine.pbp_dims)
    assert differ > 0


def test_an_untyped_play_type_is_counted_and_the_walk_goes_on(machine):
    plays, rec = toy.variants()["untyped_play_type"]
    f = fold(machine, plays, rec)
    assert f.breaks["TRN-01 untyped playType Mystery Event"] == 1 and f.checks["untyped_transitions"] == 1
    assert f.checks["final_score_equal"] and f.checks["ended_in_final"]
    assert f.where["TRN-01 untyped playType Mystery Event"] == [21]


def test_a_pull_without_rows_folds_to_nothing_and_does_not_crash(machine, gate):
    f = fold(machine, [])
    assert (f.transitions, f.segments, f.poss) == ([], [], []) and f.checks["pbp_rows"] == 0
    g = S.game_gate(f, gate)
    assert g["pbp_status"] == "missing" and g["lineup_status"] == "missing" and not S.passes_gate(g)
    assert S.instants(f) == [] and S.as_of(f.segments, 1, 600) == {}


def test_the_same_input_gives_the_same_rows_and_ids(machine):
    for name, (plays, rec) in toy.variants().items():
        a, b = fold(machine, plays, rec), fold(machine, copy.deepcopy(plays), rec)
        assert S.fold_signature(a) == S.fold_signature(b), name
    assert S.fold_signature(fold(machine)) != S.fold_signature(fold(machine, toy.gap_game()))
    assert S.fold_signature(S.fold_game(adapter.neutral_game(toy.record()), toy.clean_game())) == S.fold_signature(
        fold(machine)), "without a machine the packs are read again and give the same fold"


def test_the_fold_does_not_change_its_input(machine):
    plays = toy.clean_game()
    before = copy.deepcopy(plays)
    fold(machine, plays)
    assert plays == before


def test_a_player_without_an_id_does_not_stop_the_fold(machine):
    plays = toy.clean_game()
    toy.by_n(plays, 3)["participants"] = [{"name": "nobody"}]
    toy.by_n(plays, 15)["participants"] = [{"name": "nobody"}]
    f = fold(machine, plays)
    assert f.checks["final_score_equal"] and f.breaks["IV substitution row without team or player"] == 1


def test_instants_hold_the_last_state_of_each_clock_reading(machine):
    f = fold(machine)
    inst = S.instants(f)
    assert len({(r["period"], r["game_clock_s"]) for r in inst}) == len(inst)
    at = {(r["period"], r["game_clock_s"]): r for r in inst}
    assert (at[(1, 1100.0)]["score_home"], at[(1, 1100.0)]["score_away"]) == (3, 2)
    assert at[(2, 0.0)]["score_home"] == 9 and at[(1, 1100.0)]["team_fouls_home"] == 1


def test_fold_game_refuses_an_unknown_row_order(machine):
    with pytest.raises(ValueError):
        fold(machine, order="by_wall_time")
