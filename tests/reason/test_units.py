"""The small parts: game time, reach, court frames, the states of one player."""
import math

import pytest

from msu_alpha.reason import court, oncourt, windows
from msu_alpha.reason.oncourt import OFF, ON, OPEN, Fact
from msu_alpha.reason.params import reach_m


def test_elapsed_and_clock_are_inverse():
    assert windows.elapsed_s(1, 1200) == 0
    assert windows.elapsed_s(1, 0) == 1200 == windows.elapsed_s(2, 1200)
    assert windows.elapsed_s(2, 431) == 1200 + 769
    assert windows.elapsed_s(3, 300) == 2400 and windows.elapsed_s(4, 0) == 3000
    for period, clock in ((1, 1199.5), (1, 3), (2, 600), (3, 12), (5, 299)):
        assert windows.clock_of(windows.elapsed_s(period, clock)) == (period, clock)
    assert windows.clock_of(1200) == (1, 0)          # a boundary belongs to the period that ends there


def test_reach_grows_with_time_and_never_beats_full_speed():
    v, a = 10.0, 12.0
    assert reach_m(0, v, a) == 0
    assert reach_m(2, v, a) == 20                     # speed at the start unknown: full speed all the way
    from_rest = reach_m(2, v, a, speed_mps=0)
    t_a = v / a
    assert from_rest == pytest.approx(0.5 * a * t_a ** 2 + v * (2 - t_a))
    assert reach_m(0.5, v, a, speed_mps=0) == pytest.approx(0.5 * a * 0.25)
    assert from_rest < reach_m(2, v, a, speed_mps=5) < reach_m(2, v, a)
    assert all(reach_m(t + 0.1, v, a, 0) > reach_m(t, v, a, 0) for t in (0, 0.3, 1, 5))


def test_court_frames_agree():
    for sx, sy in ((52.5, 250), (300, 100), (887.5, 250), (700, 420), (10, 10)):
        p = court.shot_place({"x": sx, "y": sy})
        assert (p.x_m, p.y_m) == pytest.approx((sx * 0.03048, sy * 0.03048))
        assert court.from_rim_frame(p.rim_x_m, p.rim_y_m, p.end) == pytest.approx((p.x_m, p.y_m))
    under_low, under_high = court.shot_place({"x": 52.5, "y": 250}), court.shot_place({"x": 887.5, "y": 250})
    assert (under_low.rim_x_m, under_low.rim_y_m) == pytest.approx((0, 0))
    assert (under_high.rim_x_m, under_high.rim_y_m) == pytest.approx((0, 0)) and under_high.end == "high"
    # the attacker's right is +x in the rim frame: at the low end he faces the end line, the feed's y runs to his left
    assert court.shot_place({"x": 200, "y": 100}).rim_x_m > 0 > court.shot_place({"x": 740, "y": 100}).rim_x_m
    assert court.shot_place(None) is None and court.shot_place({"x": None, "y": 3}) is None
    ft = court.free_throw_place("high", 4.191)
    assert ft.rim_y_m == 4.191 and ft.x_m == pytest.approx(28.6512 - 1.6002 - 4.191)
    assert math.isclose(court.centre_place().x_m, 28.6512 / 2)


def test_attacked_end_needs_enough_tries_at_one_end():
    def row(home, period, x):
        return {"isHomeTeam": home, "period": period, "shotInfo": {"range": "jumper", "location": {"x": x, "y": 250}}}
    rows = [row(True, 1, 800)] * 9 + [row(True, 1, 100)] + [row(False, 1, 100)] * 2 + [row(True, 2, 100)] * 4
    ends = court.attacked_ends(rows)
    assert ends[("home", 1)]["end"] == "high" and ends[("home", 1)]["n"] == 10
    assert ends[("home", 2)]["end"] == "low"
    assert ends[("away", 1)]["end"] is None            # two tries are too few to name an end


def _f(pos, kind, row=0):
    return Fact(pos, kind, row, kind != "in", kind != "out")


def test_player_states_follow_his_own_rows():
    # on from the tip, out at stop 2, in at stop 4, an act in window 5
    st, opens = oncourt.player_states([_f(4, "out"), _f(8, "in"), _f(11, "on")], 7)
    assert st == [ON, ON, OFF, OFF, ON, ON, ON] and opens == []
    # first row brings him on: off before it
    st, _ = oncourt.player_states([_f(6, "in")], 5)
    assert st == [OFF, OFF, OFF, ON, ON]
    # out ... out: somewhere between he came back without a row
    st, opens = oncourt.player_states([_f(2, "out", 10), _f(8, "out", 20)], 6)
    assert st == [ON, OPEN, OPEN, OPEN, OFF, OFF] and opens == [(1, 3, 10, 20)]
    # in ... in: somewhere between he left without a row
    st, opens = oncourt.player_states([_f(2, "in", 10), _f(6, "in", 20)], 4)
    assert st == [OFF, OPEN, OPEN, ON]
    # an act while the rows have him on the bench: open back to his exit, on in the window of the act
    st, opens = oncourt.player_states([_f(2, "out", 10), _f(7, "on", 20)], 5)
    assert st == [ON, OPEN, OPEN, ON, ON]
    assert oncourt.player_states([], 3)[0] == [OFF, OFF, OFF]
