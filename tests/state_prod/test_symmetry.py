"""No preferred side and no name read: the mirror test and the recoded game (config/data_platform.yaml, ALG-TN-3)."""
from __future__ import annotations

import toy
from msu_alpha import state as S
from msu_alpha.state import adapter, symmetry as Y


def mirror_diff(machine, plays, rec):
    game = adapter.neutral_game(rec)
    f = S.fold_game(game, plays, machine)
    gm, pm = Y.mirror_input(game, plays)
    fm = S.fold_game(gm, pm, machine)
    d = Y.diff_rows(*Y.mirror_rows(f.transitions, f.segments), fm.transitions, fm.segments)
    if dict(fm.breaks) != dict(f.breaks):
        d["breaks.<counter>"] += 1
    return d, f, fm


def test_mirror_of_the_input_is_its_own_inverse_and_touches_no_label():
    rec, plays = toy.record(), toy.clean_game()
    g1, p1 = Y.mirror_input(rec, plays)
    g2, p2 = Y.mirror_input(g1, p1)
    assert (g2, p2) == (rec, plays)
    assert (g1["homePoints"], g1["awayPoints"], g1["homeTeamId"]) == (4, 9, toy.AWAY_ID)
    assert [r["team"] for r in p1] == [r["team"] for r in plays] and [r["onFloor"] for r in p1] == [r["onFloor"] for r in plays]
    assert p1[2]["isHomeTeam"] is False and (p1[2]["homeScore"], p1[2]["awayScore"]) == (0, 3) and p1[0]["isHomeTeam"] is None


def test_fold_of_the_mirror_is_the_mirror_of_the_fold(machine):
    for name, (plays, rec) in toy.variants().items():
        d, f, fm = mirror_diff(machine, plays, rec)
        assert dict(d) == {}, (name, dict(d))
        assert [t["transition_id"] for t in f.transitions] == [t["transition_id"] for t in fm.transitions], name


def test_a_segment_id_follows_the_mirrored_dimension(machine):
    _, f, fm = mirror_diff(machine, toy.clean_game(), toy.record())
    plain = {s["segment_id"] for s in f.segments if s["dimension"] == "score_home"}
    mirrored = {s["segment_id"] for s in Y.mirror_rows(f.transitions, f.segments)[1] if s["dimension"] == "score_away"}
    folded = {s["segment_id"] for s in fm.segments if s["dimension"] == "score_away"}
    assert folded and mirrored == folded and not plain & folded      # the id holds the dimension name
    assert Y.swap_dim("player_fouls:3") == "player_fouls:3" and Y.swap_dim("lineup_away") == "lineup_home"
    assert Y.swap_side("home") == "away" and Y.swap_side("none") == "none" and Y.swap_side(3) == 3


def test_the_mirror_test_has_power(machine):
    """A fold that prefers a side must fail: here one transition of the mirrored fold is given back its old team."""
    game = adapter.neutral_game(toy.record())
    f = S.fold_game(game, toy.clean_game(), machine)
    gm, pm = Y.mirror_input(game, toy.clean_game())
    fm = S.fold_game(gm, pm, machine)
    t = next(t for t in fm.transitions if t["team"] in ("home", "away"))
    t["team"] = Y.swap_side(t["team"])
    d = Y.diff_rows(*Y.mirror_rows(f.transitions, f.segments), fm.transitions, fm.segments)
    assert d["transitions.team"] == 1
    assert Y.diff_rows(f.transitions, f.segments, f.transitions[:-1], f.segments[:-1])       # a missing row is seen too


def test_the_fold_does_not_move_when_names_and_team_ids_are_replaced(machine):
    for name, (plays, rec) in toy.variants().items():
        rg, rp = Y.recode(rec, plays)
        assert rg["homeTeam"].startswith("LABEL_") and rg["homeTeamId"] >= 900001
        labels = {x for r in rp for x in [r["team"], r["opponent"]] + [q["team"] for q in r["onFloor"]] if x is not None}
        assert labels and all(x.startswith("LABEL_") for x in labels)
        assert {r["teamId"] for r in rp if r["teamId"] is not None} <= {900001, 900002}
        a = S.fold_game(adapter.neutral_game(rec), plays, machine)
        b = S.fold_game(adapter.neutral_game(rg), rp, machine)
        assert S.fold_signature(a) == S.fold_signature(b), name
        assert a.adapter == b.adapter and dict(a.breaks) == dict(b.breaks), name
