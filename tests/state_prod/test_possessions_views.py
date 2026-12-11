"""Possessions, chances and the team-keyed and focus views (config/data_platform.yaml, ALG-TN-5)."""
from __future__ import annotations

import pytest

import toy
from msu_alpha import state as S
from msu_alpha.state import adapter, possessions as PO, symmetry as Y, views as V


def fold(machine, plays=None, rec=None):
    return S.fold_game(adapter.neutral_game(rec or toy.record()), plays if plays is not None else toy.clean_game(), machine)


def test_possessions_alternate_and_their_points_add_up_to_the_final_score(machine):
    f = fold(machine)
    poss = [p for p in f.poss if p["side"] in PO.SIDES]
    assert (sum(p["points_home"] for p in f.poss), sum(p["points_away"] for p in f.poss)) == (9, 4)
    assert all(a["side"] != b["side"] for a, b in zip(poss, poss[1:]) if a["period"] == b["period"])
    assert len({p["possession_key"] for p in poss}) == len(poss) and all(p["possession_key"].startswith("po-") for p in poss)
    assert [p["possession_id"] for p in poss] == list(range(1, len(poss) + 1))
    assert all(p["from_gc_ds"] >= p["to_gc_ds"] for p in poss)
    bal = PO.possession_balance(f.poss)
    assert max(bal["per_period"].values()) <= 1 and max(bal["per_group"].values()) <= 1
    assert PO.period_group(1) == 1 and PO.period_group(2) == 2 and PO.period_group(3) == 2


def test_points_add_up_in_every_hand_built_game_that_ends(machine):
    for name, (plays, rec) in toy.variants().items():
        f = fold(machine, plays, rec)
        if f.checks["final_score_equal"]:
            assert (sum(p["points_home"] for p in f.poss), sum(p["points_away"] for p in f.poss)) == (
                rec["homePoints"], rec["awayPoints"]), name


def test_pos_02_two_possessions_in_a_row_are_counted(machine):
    f = fold(machine, toy.gap_game())
    assert sum(v for k, v in f.breaks.items() if k.startswith(PO.POS02)) >= 1
    assert PO.possession_breaks([{"side": "home", "period": 1, "opened_by_transition_id": "a"},
                                 {"side": "home", "period": 1, "opened_by_transition_id": "b"},
                                 {"side": "home", "period": 2, "opened_by_transition_id": "c"},
                                 {"side": "none", "period": 2, "opened_by_transition_id": "d"}]) == [(PO.POS02, "b"), (PO.POS01, "d")]


def test_pos_01_points_without_an_open_possession_in_an_extra_period(machine):
    plays, rec = toy.extra_period_game()
    f = fold(machine, plays, rec)
    orphan = [p for p in f.poss if p["side"] == "none"]
    assert len(orphan) == 1 and orphan[0]["possession_key"] is None and orphan[0]["points_home"] == 2
    assert (sum(p["points_home"] for p in f.poss), sum(p["points_away"] for p in f.poss)) == (11, 4)     # still every point


def test_chances_split_a_possession_at_an_offensive_rebound(machine):
    f = fold(machine)
    ch = PO.chances("G1", S.PASS, f.transitions, f.snapshots)
    poss = [p for p in f.poss if p["side"] in PO.SIDES]
    assert len(ch) == len(poss) + 1                       # one offensive rebound in the clean game
    assert len({c["chance_key"] for c in ch}) == len(ch) and all(c["chance_key"].startswith("ch-") for c in ch)
    assert [c["chance_id"] for c in ch] == list(range(1, len(ch) + 1))
    twice = [c for c in ch if sum(d["possession_id"] == c["possession_id"] for d in ch) == 2]
    assert [c["side"] for c in twice] == ["home", "home"] and twice[0]["to_gc_ds"] == twice[1]["from_gc_ds"] == 11280
    assert all(c["from_gc_ds"] >= c["to_gc_ds"] for c in ch)
    assert PO.chances("G1", S.PASS, [], []) == [] and PO.possessions("G1", S.PASS, [], []) == []


def test_team_rows_and_the_site_rule():
    rows = V.v_team_game(adapter.neutral_game(toy.record()))
    assert [(r["team_id"], r["side"], r["site"], r["points"], r["opp_points"]) for r in rows] == [
        (toy.HOME_ID, "home", "home", 9, 4), (toy.AWAY_ID, "away", "away", 4, 9)]
    rows = V.v_team_game(adapter.neutral_game(toy.record(neutral=True)))
    assert [r["site"] for r in rows] == ["neutral", "neutral"] and [r["side"] for r in rows] == ["home", "away"]


def test_focus_views_need_a_team_and_give_no_rows_for_a_team_that_does_not_play(machine):
    f = fold(machine)
    g = f.game
    with pytest.raises(ValueError):
        S.focus_game(g, None)
    with pytest.raises(ValueError):
        S.focus_possession(g, f.poss, None)
    assert S.focus_game(g, 999) == [] and S.focus_possession(g, f.poss, 999) == [] and S.focus_second(g, S.instants(f), 999) == []
    fg = S.focus_game(g, toy.AWAY_ID)
    assert fg == [{"game_id": "G1", "focus_team_id": toy.AWAY_ID, "other_team_id": toy.HOME_ID, "side_focus": "away",
                   "site_focus": "away", "score_focus": 4, "score_other": 9, "margin_focus": -5, "win_focus": False}]


def test_focus_views_of_the_two_teams_are_each_other_with_focus_and_other_swapped(machine):
    for name, (plays, rec) in toy.variants().items():
        f = fold(machine, plays, rec)
        g, inst = f.game, S.instants(f)
        for build in (lambda t: S.focus_game(g, t), lambda t: S.focus_possession(g, f.poss, t),
                      lambda t: S.focus_second(g, inst, t)):
            a, b = build(toy.HOME_ID), build(toy.AWAY_ID)
            assert V.swap_focus_other(a) == b and V.swap_focus_other(b) == a, name
        for r in S.focus_second(g, inst, toy.HOME_ID):
            assert r["margin_focus"] == r["score_focus"] - r["score_other"]


def test_a_focus_view_is_the_same_on_the_game_and_on_its_mirror_except_the_listing(machine):
    f = fold(machine)
    gm, pm = Y.mirror_input(f.game, toy.clean_game())
    fm = S.fold_game(gm, pm, machine)
    for team in (toy.HOME_ID, toy.AWAY_ID):
        a, b = S.focus_game(f.game, team), S.focus_game(gm, team)
        assert Y.cells_differ(a, b, V.MIRRORED_FOCUS_COLUMNS)[0] == 0
        assert a[0]["side_focus"] != b[0]["side_focus"] and a[0]["site_focus"] != b[0]["site_focus"]
        assert S.focus_possession(f.game, f.poss, team) == S.focus_possession(gm, fm.poss, team)
        assert S.focus_second(f.game, S.instants(f), team) == S.focus_second(gm, S.instants(fm), team)


def test_a_focus_view_gives_no_row_of_a_game_that_failed_the_gate(machine):
    f = fold(machine)
    ok, bad = {"pbp_status": "ok_with_gaps"}, {"pbp_status": "broken_attribution"}
    assert len(S.focus_possession(f.game, f.poss, toy.HOME_ID, gate_row=ok)) == len(S.focus_possession(f.game, f.poss, toy.HOME_ID)) > 0
    assert S.focus_possession(f.game, f.poss, toy.HOME_ID, gate_row=bad) == []
    assert S.focus_second(f.game, S.instants(f), toy.HOME_ID, gate_row=bad) == []
    assert len(S.focus_game(f.game, toy.HOME_ID)) == 1          # the game row itself is not the fold's
