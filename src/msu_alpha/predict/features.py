"""The state of a game on a 30 s grid of the game clock: the rows the win-probability models read.

One row per grid reading: seconds left, margin, side with the ball, bonus, timeouts. One fact per game: the
pre-game line. No team and no player identity is read: a side is `home` or `away`, never a name or an id.

A row is the stored state after every transition of its clock reading (state.fold.as_of), so it holds nothing
that happens later in the game. The result of the game is kept apart from the features (the column `y_home`).
The source's own win probability is carried as a comparator only; no model reads it.

Rows of one game, in game order:
  period 1 at 1200, 1170 ... 30 s; period 2 at 1200 ... 30 s; each extra period at 300 ... 30 s;
  then one terminal row at the end of the last period (terminal = 1): the game is over, nothing is predicted.
The end of a period that is followed by another period is the first row of the next period, not a row of its own.
"""
from __future__ import annotations

import json
from collections import defaultdict

import numpy as np

from msu_alpha.state.fold import SegmentIndex, as_of

GRID_S = 30
REGULATION_PERIODS = 2
HALF_S = 1200
EXTRA_S = 300
REGULATION_S = REGULATION_PERIODS * HALF_S
LAST_S = 240                                   # "the last 240 s" of R-PR-11
# Transition types of config/state_machine.yaml that count as an event for the swing rule of R-PR-11.
# A score is any transition that changes a score (and any change of the total between two rows).
TURNOVER_TYPES = ("T03", "T13")                # live change of control; violation or dead-ball turnover
FOUL_TYPES = ("T09",)

# One row of the grid. All numbers; no id inside.
COLUMNS = ("period", "clock_s", "seconds_left", "extra_period", "terminal", "margin", "total", "poss", "bonus",
           "timeouts", "ev_score", "ev_turnover", "ev_foul", "source_wp")


def period_length_s(period: int) -> int:
    return HALF_S if period <= REGULATION_PERIODS else EXTRA_S


def seconds_left(period: int, clock_s: float) -> float:
    """Seconds of regulation left; in an extra period the seconds left in that period."""
    if period <= REGULATION_PERIODS:
        return (REGULATION_PERIODS - period) * HALF_S + clock_s
    return clock_s


def grid_readings(n_periods: int, grid_s: int = GRID_S) -> list:
    """[(period, clock_s, terminal)] of a game of n_periods periods."""
    out = []
    for p in range(1, n_periods + 1):
        length = period_length_s(p)
        out += [(p, c, 0) for c in range(length, 0, -grid_s)]
    out.append((n_periods, 0, 1))
    return out


def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _side(v) -> float:
    return 1.0 if v == "home" else -1.0 if v == "away" else 0.0


def bonus_level(fouls_of_opponent: float, bonus_at: int, double_at: int) -> float:
    """0 before the bonus, 1 in the one-and-one, 2 in the double bonus: what the opponent's team fouls give a side."""
    return float(fouls_of_opponent >= bonus_at) + float(fouls_of_opponent >= double_at)


def _changes(t) -> dict:
    ch = t.get("changes")
    if isinstance(ch, str):                     # the lake stores the changes as canonical JSON
        try:
            ch = json.loads(ch)
        except ValueError:
            ch = {}
    return ch if isinstance(ch, dict) else {}


def _events_between(transitions: list) -> dict:
    """{(period, clock in tenths): [score change?, turnover?, foul?]} from the stored transitions."""
    out = defaultdict(lambda: [0, 0, 0])
    for t in transitions:
        k = (int(t["period"]), int(t["game_clock_ds"]))
        ch = _changes(t)
        if t["ttype"] != "T00" and ("score_home" in ch or "score_away" in ch):
            out[k][0] = 1
        if t["ttype"] in TURNOVER_TYPES:
            out[k][1] = 1
        if t["ttype"] in FOUL_TYPES:
            out[k][2] = 1
    return out


def game_grid(segments: list, transitions: list, bonus_at: int = 7, double_at: int = 10, source_wp=None,
              grid_s: int = GRID_S) -> np.ndarray:
    """The grid of one game as an array of shape (rows, len(COLUMNS)).

    segments, transitions: the stored rows of the state fold (a Fold's lists, or the lake's two tables; `changes`
    may be a dict or left out). source_wp: optional [(period, clock_s, order, home win probability)] of the play
    rows, in game order; the last value at or before a reading is carried (comparator only)."""
    if not transitions:
        return np.zeros((0, len(COLUMNS)))
    n_periods = max(1, max(int(t["period"]) for t in transitions))
    index = SegmentIndex(segments)
    events = _events_between(transitions)
    ev_keys = sorted(events, key=lambda k: (k[0], -k[1]))
    wp_rows = sorted(source_wp or [], key=lambda r: (r[0], -r[1], r[2]))
    rows, ei, wi, wp_last, total_before = [], 0, 0, np.nan, 0.0
    for period, clock, terminal in grid_readings(n_periods, grid_s):
        st = as_of(index, period, clock)
        key = (period, -clock * 10)
        ev = [0, 0, 0]
        while ei < len(ev_keys) and (ev_keys[ei][0], -ev_keys[ei][1]) <= key:      # events since the last row
            ev = [max(a, b) for a, b in zip(ev, events[ev_keys[ei]])]
            ei += 1
        while wi < len(wp_rows) and (wp_rows[wi][0], -wp_rows[wi][1] * 10) <= key:
            if wp_rows[wi][3] is not None:
                wp_last = float(wp_rows[wi][3])
            wi += 1
        sh, sa = _num(st.get("score_home")), _num(st.get("score_away"))
        fh, fa = _num(st.get("team_fouls_home")), _num(st.get("team_fouls_away"))
        if sh + sa != total_before:
            ev[0] = 1
        total_before = sh + sa
        rows.append((period, clock, seconds_left(period, clock), float(period > REGULATION_PERIODS), terminal,
                     sh - sa, sh + sa, _side(st.get("possession_team")),
                     bonus_level(fa, bonus_at, double_at) - bonus_level(fh, bonus_at, double_at),
                     _num(st.get("timeouts_left_home")) - _num(st.get("timeouts_left_away")),
                     ev[0], ev[1], ev[2], wp_last))
    return np.array(rows, dtype=float)


def grid_of_fold(fold, machine=None, plays=None) -> np.ndarray:
    """The grid of one production Fold. plays: the source rows, to carry the source's own win probability."""
    bonus_at = machine.bonus_team_foul if machine else 7
    double_at = machine.double_bonus_team_foul if machine else 10
    wp = None
    if plays is not None:
        wp = [(r["period"], r["secondsRemaining"], i, r.get("homeWinProbability")) for i, r in enumerate(plays)]
    return game_grid(fold.segments, fold.transitions, bonus_at, double_at, wp)


def column(grid: np.ndarray, name: str) -> np.ndarray:
    return grid[:, COLUMNS.index(name)]


def mirror(grid: np.ndarray) -> np.ndarray:
    """The same game with the two sides swapped: every signed column changes sign, the comparator becomes 1 - p."""
    out = grid.copy()
    for name in ("margin", "poss", "bonus", "timeouts"):
        out[:, COLUMNS.index(name)] *= -1
    out[:, COLUMNS.index("source_wp")] = 1 - out[:, COLUMNS.index("source_wp")]
    return out
