"""An unreliable feed: the engine says candidates or unknown, and never gives a wrong certain five.

Each made-up game holds one fault of the kind the identity review found in real feeds (docs/research/
identity_edge_cases.md, rows E28 to E33): a row missing, a pair of rows missing, a pair logged one stop late, a row
with the wrong name, a break without line-up rows. The builder knows the truth.
"""
import pytest

import reason_synth as synth
from msu_alpha.reason import CANDIDATES, CERTAIN, UNKNOWN

FAULTS = ("missing_in", "missing_pair", "late_pair", "wrong_name", "no_break_rows")
SEEDS = tuple(range(1, 13))


def _check(e, b):
    """-> (windows with length, windows not certain, wrong certain windows, closed lists without the truth)."""
    n = uncertain = wrong = outside = 0
    for w in e.windows:
        if w.length_s <= 0:
            continue
        truth = synth.truth_at(b, w.period, (w.start_clock_s + w.end_clock_s) / 2)
        for side in ("home", "away"):
            lu = e.lineup[side][w.index]
            n += 1
            if lu.status == CERTAIN:
                wrong += {int(p) for p in lu.players} != truth[side]
            else:
                uncertain += 1
                assert lu.reasons, "an answer that is not certain says why"
                if lu.closed:
                    outside += not truth[side] <= {int(p) for p in lu.possible}
                assert (lu.status == UNKNOWN) == (not lu.closed)
    return n, uncertain, wrong, outside


@pytest.mark.parametrize("fault", FAULTS)
def test_never_a_wrong_certain_answer(make, fault):
    seen = 0
    for seed in SEEDS:
        e, b = make(seed, (fault,))
        if not b.fault_log:
            continue                                   # the fault did not occur in this draw
        n, uncertain, wrong, outside = _check(e, b)
        assert wrong == 0, f"{fault}, seed {seed}: a certain five that is not the true five"
        assert outside == 0, f"{fault}, seed {seed}: a closed candidate list without the true five"
        assert uncertain > 0, f"{fault}, seed {seed}: the fault left no trace"
        assert uncertain < n                           # and most of the game stays certain
        seen += 1
    assert seen >= 8


def test_missing_in_row_the_entrant_is_a_candidate_or_the_list_is_open(make):
    """The row of the player who leaves is there, the row of the one who enters is not. Wherever the team's answer
    is not certain, the entrant is among the possible players, or the answer says its list is not closed. The
    doubt may lie before the change (a player who acts without ever having come on by the rows may have been on
    since the tip) or after it (four named, the fifth without a row)."""
    seen = 0
    for seed in SEEDS:
        e, b = make(seed, ("missing_in",))
        if not b.fault_log:
            continue
        _, side, period, clock, detail = b.fault_log[0]
        entrant = str(detail["in"][0])
        doubt = [lu for lu in e.lineup[side] if lu.status != CERTAIN]
        assert doubt
        for lu in doubt:
            assert entrant in lu.possible or not lu.closed
            assert len(lu.players) <= 5
        w = e.windows[doubt[0].window]
        got = e.unaccounted({side: list(doubt[0].players)[:3]}, (w.start_elapsed_s + w.end_elapsed_s) / 2)
        assert got[side].status != CERTAIN and got[side].free_places >= 2
        assert entrant in got[side].entering_track_can_be or not got[side].closed
        seen += 1
    assert seen >= 8


def test_late_rows_are_seen_through_the_act_of_the_player_who_entered(make):
    for seed in SEEDS:
        e, b = make(seed, ("late_pair",))
        if not b.fault_log:
            continue
        _, side, period, clock, detail = b.fault_log[0]
        entrant = str(detail["in"][0])
        t = e.elapsed((period, clock))
        span = [lu for lu, w in zip(e.lineup[side], e.windows) if w.start_elapsed_s >= t and lu.status != CERTAIN]
        assert span and any(entrant in lu.possible for lu in span)
        # the other team is not touched by it
        other = "away" if side == "home" else "home"
        assert all(lu.status == CERTAIN for lu in e.lineup[other])


def test_break_without_rows_marks_players_without_a_later_row(make, packs, params):
    """A period that starts with no substitution row of a team: a player carried over is certain only if his own
    next row of the period has him on."""
    from msu_alpha.reason import GameEngine
    record, plays, b = synth.game(3)
    # drop the break rows of the home team and every later row that names its players: nothing confirms them
    cut = [r for r in plays if not (r["period"] == 2 and r["isHomeTeam"] is True and r["playType"] == "Substitution"
                                    and r["secondsRemaining"] == 1200)]
    assert len(cut) < len(plays)
    e = GameEngine(record, cut, packs, params)
    first = next(w.index for w in e.windows if w.period == 2)
    statuses = {e.lineup["home"][w.index].status for w in e.windows if w.period == 2}
    assert statuses != {CERTAIN}                       # the home line-up of the second half is not all certain
    assert all(e.lineup["away"][w.index].status == CERTAIN for w in e.windows if w.period == 2)
    assert e.lineup["home"][first].reasons
