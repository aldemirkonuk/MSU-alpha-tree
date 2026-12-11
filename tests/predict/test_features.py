"""The 30 s grid of the game state (src/msu_alpha/predict/features.py)."""
from __future__ import annotations

import copy

import numpy as np
import pytest

from msu_alpha import state as S
from msu_alpha.predict import features as F


def seg(dim, value, period, clock_s, order=0):
    return {"dimension": dim, "dim_key": "", "value": str(value), "from_period": period,
            "from_gc_ds": int(round(clock_s * 10)), "from_order": order}


def tr(ttype, period, clock_s, order=0, **changes):
    return {"ttype": ttype, "period": period, "game_clock_ds": int(round(clock_s * 10)), "order_index": order, "changes": changes}


def col(grid, name):
    return F.column(grid, name)


def at(grid, period, clock):
    row = grid[(col(grid, "period") == period) & (col(grid, "clock_s") == clock) & (col(grid, "terminal") == 0)]
    assert len(row) == 1
    return dict(zip(F.COLUMNS, row[0]))


def test_readings_of_a_game_of_two_three_and_four_periods():
    two = F.grid_readings(2)
    assert len(two) == 81 and two[0] == (1, 1200, 0) and two[39] == (1, 30, 0) and two[40] == (2, 1200, 0)
    assert two[-2] == (2, 30, 0) and two[-1] == (2, 0, 1)
    assert sum(t for _, _, t in two) == 1                       # one terminal row, the last
    assert len(F.grid_readings(3)) == 91 and F.grid_readings(3)[80] == (3, 300, 0)
    assert len(F.grid_readings(4)) == 101 and F.grid_readings(4)[-1] == (4, 0, 1)
    assert all(c % F.GRID_S == 0 for _, c, _ in F.grid_readings(4))


def test_seconds_left_counts_regulation_and_restarts_in_an_extra_period():
    assert F.seconds_left(1, 1200) == 2400 and F.seconds_left(1, 30) == 1230
    assert F.seconds_left(2, 1200) == 1200 and F.seconds_left(2, 0) == 0
    assert F.seconds_left(3, 300) == 300 and F.seconds_left(4, 60) == 60


def test_bonus_level():
    assert [F.bonus_level(n, 7, 10) for n in (0, 6, 7, 9, 10, 14)] == [0, 0, 1, 1, 2, 2]


def hand_game():
    """Home scores 2 at 1170.0 of period 1 and 3 at 1169.9; away fouls seven times by 600; a turnover at 100 of period 2."""
    t = [tr("T00", 1, 1200, 0, score_home=0, score_away=0), tr("T05", 1, 1170, 0, score_home=2),
         tr("T05", 1, 1169.9, 0, score_home=5), tr("T09", 1, 600, 0, team_fouls_away=7),
         tr("T16", 1, 500, 0, timeouts_left_home=3), tr("T21", 1, 0, 0, team_fouls_away=0),
         tr("T13", 2, 100, 0, possession_team="away"), tr("T24", 2, 0, 0)]
    s = [seg("score_home", 0, 1, 1200), seg("score_away", 0, 1, 1200), seg("possession_team", "home", 1, 1200, 1),
         seg("timeouts_left_home", 4, 1, 1200), seg("timeouts_left_away", 4, 1, 1200),
         seg("team_fouls_home", 0, 1, 1200), seg("team_fouls_away", 0, 1, 1200),
         seg("score_home", 2, 1, 1170), seg("score_home", 5, 1, 1169.9), seg("team_fouls_away", 7, 1, 600),
         seg("timeouts_left_home", 3, 1, 500), seg("team_fouls_away", 0, 1, 0), seg("possession_team", "away", 2, 100)]
    return s, t


def test_a_row_holds_the_state_after_its_clock_reading_and_nothing_later():
    g = F.game_grid(*hand_game())
    assert g.shape == (81, len(F.COLUMNS))
    assert at(g, 1, 1200)["margin"] == 0
    assert at(g, 1, 1170)["margin"] == 2                      # the basket at 1170.0 is in; the one at 1169.9 is not
    assert at(g, 1, 1140)["margin"] == 5 and at(g, 1, 1140)["total"] == 5
    assert at(g, 1, 630)["bonus"] == 0 and at(g, 1, 600)["bonus"] == 1      # home is in the bonus once away has 7 fouls
    assert at(g, 2, 1200)["bonus"] == 0                       # team fouls start again in the second half
    assert at(g, 1, 510)["timeouts"] == 0 and at(g, 1, 480)["timeouts"] == -1
    assert at(g, 1, 1170)["poss"] == 1 and at(g, 2, 90)["poss"] == -1


def test_event_flags_cover_the_stretch_since_the_row_before():
    g = F.game_grid(*hand_game())
    assert at(g, 1, 1170)["ev_score"] == 1 and at(g, 1, 1140)["ev_score"] == 1 and at(g, 1, 1110)["ev_score"] == 0
    assert at(g, 1, 600)["ev_foul"] == 1 and at(g, 1, 570)["ev_foul"] == 0
    assert at(g, 2, 90)["ev_turnover"] == 1 and at(g, 2, 60)["ev_turnover"] == 0
    assert at(g, 1, 480)["ev_score"] + at(g, 1, 480)["ev_foul"] + at(g, 1, 480)["ev_turnover"] == 0   # a timeout is no event


def test_the_changes_of_a_stored_transition_may_be_json_text():
    s, t = hand_game()
    import json
    as_text = [dict(x, changes=json.dumps(x["changes"])) for x in t]
    assert np.array_equal(F.game_grid(s, as_text), F.game_grid(s, t), equal_nan=True)


def test_a_game_without_transitions_has_no_rows():
    assert F.game_grid([], []).shape == (0, len(F.COLUMNS))


def test_mirror_changes_the_sign_of_every_signed_column_and_nothing_else():
    g = F.game_grid(*hand_game(), source_wp=[(1, 1200, 0, 0.7)])
    m = F.mirror(g)
    for name in ("margin", "poss", "bonus", "timeouts"):
        assert np.array_equal(col(m, name), -col(g, name))
    for name in ("period", "clock_s", "seconds_left", "terminal", "total", "ev_score", "ev_turnover", "ev_foul"):
        assert np.array_equal(col(m, name), col(g, name))
    assert np.allclose(col(m, "source_wp"), 1 - col(g, "source_wp"))
    assert np.array_equal(F.mirror(m), g)


# ---------------------------------------------------------------------------------- on folds of made-up games
def test_the_grid_of_a_folded_game_ends_on_its_final_score(world, machine):
    for g in world.made[:6]:
        f = S.fold_game(S.neutral_game(g.record()), g.rows, machine)
        grid = F.grid_of_fold(f, machine, g.rows)
        assert len(grid) == 81 and col(grid, "terminal")[-1] == 1 and col(grid, "terminal")[:-1].sum() == 0
        assert col(grid, "margin")[-1] == g.score["home"] - g.score["away"]
        assert col(grid, "total")[-1] == g.score["home"] + g.score["away"]
        assert np.all(np.diff(col(grid, "total")) >= 0)        # points never go down
        assert set(np.unique(col(grid, "poss"))) <= {-1.0, 0.0, 1.0}
        assert np.all(np.abs(col(grid, "bonus")) <= 2)


def test_rows_before_a_clock_reading_do_not_depend_on_what_happens_after_it(world, machine):
    """No look-ahead: the grid of the first part of a game equals the first part of the grid of the whole game."""
    g = world.made[0]
    rec = S.neutral_game(g.record())
    whole = F.grid_of_fold(S.fold_game(rec, g.rows, machine), machine)
    cut_clock = 600                                             # keep period 1 down to 600 s
    first_part = [r for r in g.rows if r["period"] == 1 and r["secondsRemaining"] >= cut_clock]
    part = F.grid_of_fold(S.fold_game(rec, first_part, machine), machine)
    keep = lambda a: a[(col(a, "period") == 1) & (col(a, "clock_s") >= cut_clock + F.GRID_S) & (col(a, "terminal") == 0)]   # noqa: E731
    assert len(keep(whole)) == 20 and np.array_equal(keep(part), keep(whole), equal_nan=True)


def test_the_result_is_not_a_column_and_the_source_probability_is_only_carried(world, machine):
    assert "y_home" not in F.COLUMNS and "result" not in F.COLUMNS
    g = world.made[1]
    rows = copy.deepcopy(g.rows)
    for i, r in enumerate(rows):
        r["homeWinProbability"] = 0.25 if r["period"] == 1 else 0.75
    f = S.fold_game(S.neutral_game(g.record()), rows, machine)
    with_wp, without = F.grid_of_fold(f, machine, rows), F.grid_of_fold(f, machine)
    i = F.COLUMNS.index("source_wp")
    assert np.array_equal(np.delete(with_wp, i, axis=1), np.delete(without, i, axis=1))
    assert np.isnan(without[:, i]).all()
    assert at(with_wp, 1, 600)["source_wp"] == 0.25 and at(with_wp, 2, 600)["source_wp"] == 0.75


def test_the_fold_of_a_game_with_another_row_order_gives_the_same_grid(world, machine):
    import random
    g = world.made[2]
    rows = list(g.rows)
    random.Random(7).shuffle(rows)
    rec = S.neutral_game(g.record())
    a = F.grid_of_fold(S.fold_game(rec, g.rows, machine), machine)
    b = F.grid_of_fold(S.fold_game(rec, rows, machine), machine)
    assert np.array_equal(a, b, equal_nan=True)


@pytest.mark.parametrize("bad", ["seconds", "Margin", ""])
def test_an_unknown_column_is_an_error(bad):
    with pytest.raises(ValueError):
        F.column(np.zeros((1, len(F.COLUMNS))), bad)
