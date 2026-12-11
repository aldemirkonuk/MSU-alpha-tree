"""Row order. The source returns the rows of one clock reading in another order on every call, so the stored
state must not depend on the order received (lead note of 4 Dec 2026 in docs/build/STREAM_E.md)."""
from __future__ import annotations

import random

import toy
from msu_alpha import state as S
from msu_alpha.state import adapter


def sig(machine, plays, rec, order="canonical"):
    return S.fold_signature(S.fold_game(adapter.neutral_game(rec), plays, machine, order))


def test_a_shuffle_inside_one_clock_reading_changes_nothing(machine):
    for name, (plays, rec) in toy.variants().items():
        base = sig(machine, plays, rec)
        for seed in range(25):
            assert sig(machine, toy.shuffle_inside_seconds(plays, seed), rec) == base, (name, seed)


def test_a_shuffle_of_the_whole_file_changes_nothing(machine):
    for name, (plays, rec) in toy.variants().items():
        base = sig(machine, plays, rec)
        for seed in range(10):
            mixed = list(plays)
            random.Random(seed).shuffle(mixed)
            assert sig(machine, mixed, rec) == base, (name, seed)
        assert sig(machine, list(reversed(plays)), rec) == base, name


def test_the_shuffle_test_has_power(machine):
    """With the order received as the last sort key, a shuffle does move the result: the test above can fail."""
    plays, rec = toy.clean_game(), toy.record()
    base = sig(machine, plays, rec, "as_given")
    moved = sum(sig(machine, toy.shuffle_inside_seconds(plays, seed), rec, "as_given") != base for seed in range(25))
    assert moved > 0
    assert base == sig(machine, plays, rec, "canonical"), "the hand-built game is listed in play-id order"


def test_canonical_order_is_period_clock_then_the_play_id_by_value():
    rows = [{"period": 1, "secondsRemaining": 10, "sourceId": "10"}, {"period": 1, "secondsRemaining": 10, "sourceId": "9"},
            {"period": 2, "secondsRemaining": 1200, "sourceId": "1"}, {"period": 1, "secondsRemaining": 11, "sourceId": "99"},
            {"period": 1, "secondsRemaining": 10, "sourceId": "b7"}, {"period": 1, "secondsRemaining": 10, "sourceId": "a7"}]
    out, moved = adapter.order_rows(rows, "canonical")
    assert [r["sourceId"] for r in out] == ["99", "9", "10", "a7", "b7", "1"]        # numbers by value, then text
    assert moved == 4                                                                # rows that were on another reading
    same, moved = adapter.order_rows(rows, "as_given")
    assert same == rows and same is not rows and moved == 0


def test_two_rows_with_one_play_id_still_get_one_order(machine):
    plays = toy.clean_game()
    twin = dict(toy.by_n(plays, 5), playText="h3 Defensive Rebound. (again)")
    plays.insert(5, twin)
    a = adapter.order_rows(plays, "canonical")[0]
    b = adapter.order_rows(list(reversed(plays)), "canonical")[0]
    assert a == b
    rows, facts = adapter.adapt(plays, "G1")
    assert facts["duplicate_play_ids"] == 1
    assert sig(machine, plays, toy.record()) == sig(machine, list(reversed(plays)), toy.record())


def test_ord_03_puts_free_throws_in_their_number_order_whatever_the_listing(machine):
    plays = toy.clean_game()
    i = plays.index(toy.by_n(plays, 9))
    plays[i], plays[i + 1] = plays[i + 1], plays[i]             # 2 of 2 listed before 1 of 2, play ids swapped too
    plays[i]["sourceId"], plays[i + 1]["sourceId"] = "1009", "1010"
    f = S.fold_game(adapter.neutral_game(toy.record()), plays, machine)
    assert dict(f.breaks) == {} and f.notes["ORD-03 rows moved inside an instant"] == 2
    fts = [t for t in f.transitions if t["ttype"] == "T12"]
    assert [t["flow_to"] for t in fts] == ["S8", "S2"]


def test_the_adapter_reports_the_order_it_used():
    _, facts = adapter.adapt(toy.clean_game(), "G1")
    assert facts["row_order"] == "canonical" and facts["rows_moved_to_another_instant"] == 0
    _, facts = adapter.adapt(toy.clean_game(), "G1", "as_given")
    assert facts["row_order"] == "as_given"
