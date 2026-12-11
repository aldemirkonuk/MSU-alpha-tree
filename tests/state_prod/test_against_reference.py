"""The production fold against the reference fold of the build freeze, on hand-built games.

The reference is tools/state/k09_fold.py with tools/specgen/platform/fold_all.py around it. It reads the rows in
the order given, so it is compared twice: with production in the order given, and with production in the canonical
order while the reference gets the same rows already in that order. Every stored row, id, break counter, break
position, possession and gate row must be equal. Skipped once the lead has removed the reference.
"""
from __future__ import annotations

import random

import pytest

import e1_measure as C
import toy
from msu_alpha import state as S
from msu_alpha.state import adapter, symmetry as Y


def both(oracle, machine, gate, plays, rec, order):
    F, oparams, oclasses = oracle
    game = adapter.neutral_game(rec)
    assert game == F.neutral_game(rec)
    src = plays if order == "as_given" else adapter.order_rows(plays, "canonical")[0]
    o = F.fold_game(game, src)
    p = S.fold_game(game, plays, machine, order)
    return o, F.game_gate(o, o.poss, oparams, oclasses), p, S.game_gate(p, gate)


@pytest.mark.parametrize("name", sorted(toy.variants()))
@pytest.mark.parametrize("order", ["as_given", "canonical"])
def test_every_hand_built_game_folds_as_the_reference_folds_it(oracle, machine, gate, name, order):
    plays, rec = toy.variants()[name]
    o, og, p, pg = both(oracle, machine, gate, plays, rec, order)
    assert C.compare(o, og, p, pg) == {}
    assert oracle[0].fold_signature(o) == S.fold_signature(p)
    assert og["pbp_status"] == pg["pbp_status"] and og["lineup_status"] == pg["lineup_status"]


@pytest.mark.parametrize("name", sorted(toy.variants()))
def test_shuffled_mirrored_and_recoded_games_fold_as_the_reference_folds_them(oracle, machine, gate, name):
    plays, rec = toy.variants()[name]
    for seed in range(5):
        mixed = toy.shuffle_inside_seconds(plays, seed)
        o, og, p, pg = both(oracle, machine, gate, mixed, rec, "as_given")
        assert C.compare(o, og, p, pg) == {}, seed
    gm, pm = Y.mirror_input(rec, plays)
    assert C.compare(*both(oracle, machine, gate, pm, gm, "as_given")) == {}
    rg, rp = Y.recode(rec, plays)
    assert C.compare(*both(oracle, machine, gate, rp, rg, "canonical")) == {}


def test_the_comparison_has_power(oracle, machine, gate):
    plays, rec = toy.clean_game(), toy.record()
    o, og, p, pg = both(oracle, machine, gate, plays, rec, "as_given")
    p.transitions[7]["flow_to"] = "S99"
    assert C.compare(o, og, p, pg)["rows"] == {"transitions.flow_to": 1}
    o, og, p, pg = both(oracle, machine, gate, plays, rec, "as_given")
    p.segments[3]["value"] = "x"
    p.breaks["made up"] += 1
    pg["pbp_status"] = "too_many_gaps"
    d = C.compare(o, og, p, pg)
    assert set(d) >= {"rows", "segments", "breaks", "gate_row"}
    other, _ = toy.variants()["gap"]
    o2, og2, _, _ = both(oracle, machine, gate, other, rec, "as_given")
    assert C.compare(o2, og2, *both(oracle, machine, gate, plays, rec, "as_given")[2:])


def test_random_made_up_games_fold_as_the_reference_folds_them(oracle, machine, gate):
    """Rows of the clean game dropped, doubled in clock and moved between sides at random: 60 broken games.
    The reference and production must still agree on every one, breaks and gate status included."""
    rng = random.Random(20261204)
    statuses = set()
    for _ in range(60):
        plays, rec = toy.clean_game(), toy.record()
        for _ in range(rng.randint(1, 4)):
            kind = rng.choice(("drop", "clock", "side", "swap"))
            i = rng.randrange(2, len(plays) - 2)
            if kind == "drop":
                del plays[i]
            elif kind == "clock":
                plays[i]["secondsRemaining"] = plays[i - 1]["secondsRemaining"]
            elif kind == "side" and plays[i]["isHomeTeam"] is not None:
                if plays[i]["isHomeTeam"]:
                    plays[i].update(isHomeTeam=False, team=toy.AWAY_NAME, teamId=toy.AWAY_ID)
                else:
                    toy.to_home(plays[i])
            elif kind == "swap" and (plays[i]["period"], plays[i]["secondsRemaining"]) == (
                    plays[i + 1]["period"], plays[i + 1]["secondsRemaining"]):
                plays[i], plays[i + 1] = plays[i + 1], plays[i]
        for order in ("as_given", "canonical"):
            o, og, p, pg = both(oracle, machine, gate, plays, rec, order)
            assert C.compare(o, og, p, pg) == {}
            statuses.add(pg["pbp_status"])
    assert len(statuses) >= 3, statuses


def test_the_check_of_a_public_result_sees_names_ids_and_licensed_keys():
    import e1_census as census
    forbidden = {"Alpha U", "401234567", "210513"}
    assert census.private_strings_in({"games": 37, "transitions": 4210513, "codes": ["P03"], "share": 0.25}, forbidden) == []
    assert census.private_strings_in({"note": "won by Alpha U"}, forbidden)                  # a name inside text
    assert census.private_strings_in({"games": {"210513": 1}}, forbidden)                    # an id as a key
    assert census.private_strings_in({"x": [{"y": "game 401234567"}]}, forbidden)            # an id inside text
    assert census.private_strings_in({"id": 401234567}, forbidden)                           # a number that is a long id
    assert census.private_strings_in({"view_cells": 401234568, "rows": 210513}, forbidden) == []     # counts, by chance near
    assert census.private_strings_in({"rows": [{"playText": "x"}]}, set())                   # a key of a licensed row
