"""Dead balls and the live windows between them ("the same ten").

Rule of the game (Rule 3-6): a substitute enters only when the ball is dead and the game clock is stopped. So
between two such stops nobody enters and nobody leaves: the ten on the floor are the same ten.

The play-by-play does not hold whistles. It holds rows that imply one: a foul, a violation or dead-ball turnover,
a ball out of bounds after a try, a timeout, a challenge, a free throw, a period end, and a substitution row itself
(a substitution without another row at its clock reading is a stop the feed did not log: `logged_whistle` False).
A made field goal is not a stop: the clock runs on (and in the last minute, where it stops, no substitute may
enter), so it does not end a window.

What the feed cannot give: a stop without a row and without a substitution (ball out of bounds with possession
kept, a held ball, an injury stop). A window is therefore the longest stretch the feed allows; a caller that sees
the game clock stopped inside it has found a stop the feed did not log, and still knows from the substitution rows
that the feed claims no change there.

Game time. `elapsed_s` counts game-clock seconds played since the tip: the first half runs 0 to 1200, the second
1200 to 2400, each extra period 300 more. Rows carry whole seconds.
"""
from __future__ import annotations

from dataclasses import dataclass, field

FG_TYPES = frozenset({"JumpShot", "LayUpShot", "DunkShot", "TipShot", "HookShot"})
REBOUND_TYPES = ("Offensive Rebound", "Defensive Rebound")
TIMEOUT_TYPES = ("OfficialTVTimeOut", "ShortTimeOut", "RegularTimeOut")
# transition types of config/state_machine.yaml that stop play or happen while it is stopped
STOP_TTYPES = {"T09": "foul", "T10": "foul", "T11": "foul", "T12": "free_throw", "T13": "violation",
               "T14": "held_ball", "T16": "timeout", "T17": "challenge", "T20": "period_end", "T23": "injury",
               "T24": "game_end"}
CAUSES = ("game_start", "period_start", "foul", "free_throw", "violation", "out_of_bounds", "held_ball", "timeout",
          "challenge", "injury", "substitution", "period_end", "game_end")
WHISTLE_CAUSES = frozenset(CAUSES) - {"substitution"}


def period_length_s(period: int, half_s: int = 1200, extra_s: int = 300) -> int:
    return half_s if period <= 2 else extra_s


def elapsed_s(period: int, clock_s: float, half_s: int = 1200, extra_s: int = 300) -> float:
    """Game-clock seconds played when the clock of `period` shows `clock_s`."""
    before = sum(period_length_s(p, half_s, extra_s) for p in range(1, period))
    return before + period_length_s(period, half_s, extra_s) - clock_s


def clock_of(elapsed: float, half_s: int = 1200, extra_s: int = 300) -> tuple:
    """(period, clock) of an elapsed time. A period boundary belongs to the period that ends there."""
    period, start = 1, 0.0
    while elapsed > start + period_length_s(period, half_s, extra_s):
        start += period_length_s(period, half_s, extra_s)
        period += 1
    return period, start + period_length_s(period, half_s, extra_s) - elapsed


@dataclass
class DeadBall:
    """One stop: the rows of one clock reading while play is stopped (an intermission holds the end of one period
    and the start of the next)."""
    index: int
    period: int                          # period of the play that follows (the last one for the final stop)
    clock_s: int                         # clock reading of the stop, in `period` (the full length after a break)
    elapsed_s: float
    rows: list = field(default_factory=list)       # indexes into the fold's rows
    causes: list = field(default_factory=list)     # CAUSES, in row order, without repeats

    @property
    def logged_whistle(self) -> bool:
        """False when only substitution rows say that play stopped here."""
        return any(c in WHISTLE_CAUSES for c in self.causes)

    @property
    def is_period_break(self) -> bool:
        return any(c in ("game_start", "period_start", "period_end", "game_end") for c in self.causes)


@dataclass
class Window:
    """The live stretch between stop `index` and stop `index + 1`: the same ten throughout."""
    index: int
    period: int
    start_clock_s: int
    end_clock_s: int
    start_elapsed_s: float
    end_elapsed_s: float
    rows: list = field(default_factory=list)       # live rows inside, indexes into the fold's rows

    @property
    def length_s(self) -> float:
        return self.end_elapsed_s - self.start_elapsed_s


def row_class(row: dict, ttypes: set, stolen: bool) -> tuple:
    """-> (class, cause). class: stop (the row stops play or lies inside a stop), live (it happens in live
    play), note (it says nothing about either)."""
    pt = row["ptype"]
    if pt == "Substitution":
        return "stop", "substitution"
    if pt == "Jumpball":
        return ("stop", "game_start") if "T01" in ttypes else ("note", None)
    for tt in ("T20", "T24", "T16", "T17", "T12", "T09", "T14", "T23"):
        if tt in ttypes:
            return "stop", STOP_TTYPES[tt]
    if "T13" in ttypes:
        return "stop", "violation" if pt == "Lost Ball Turnover" else "out_of_bounds"
    if pt in ("PersonalFoul", "Technical Foul"):
        return "stop", "foul"
    if pt in TIMEOUT_TYPES:
        return "stop", "timeout"
    if pt.startswith("Coach's Challenge"):
        return "stop", "challenge"
    if pt == "MadeFreeThrow":
        return "stop", "free_throw"
    if pt in ("End Period", "End Game"):
        return "stop", "period_end" if pt == "End Period" else "game_end"
    if pt in FG_TYPES or pt in ("Block Shot", "Steal"):
        return "live", None
    if pt in REBOUND_TYPES and row["participants"]:
        return "live", None
    if pt == "Lost Ball Turnover":
        return ("live", None) if stolen else ("stop", "violation")
    return "note", None                  # team rebound credits, dead-ball rebounds between free throws


def build(rows: list, transitions: list, half_s: int = 1200, extra_s: int = 300) -> tuple:
    """Fold rows (walk order) and transitions -> (dead balls, windows, class of each row, stop or window index of
    each row). There is exactly one window between two stops next to each other, with or without a row in it."""
    by_row = {}
    for t in transitions:
        if t["source_event_id"] is not None:
            by_row.setdefault(t["source_event_id"], set()).add(t["ttype"])
    steals = {(r["period"], r["clock_s"], r["side"]) for r in rows if r["ptype"] == "Steal"}

    def el(period, clock):
        return elapsed_s(period, clock, half_s, extra_s)

    dead, wins, classes, place = [], [], [], []
    first = rows[0]
    cur = DeadBall(0, first["period"], period_length_s(first["period"], half_s, extra_s),
                   el(first["period"], period_length_s(first["period"], half_s, extra_s)), [], ["game_start"])
    dead.append(cur)
    win = None                           # the open window, if play is live

    def add_cause(d, cause):
        if cause and cause not in d.causes:
            d.causes.append(cause)

    def open_window(period, clock):
        nonlocal win
        win = Window(len(wins), period, clock, clock, el(period, clock), el(period, clock))
        wins.append(win)

    def close_window(clock):
        nonlocal win
        win.end_clock_s = clock
        win.end_elapsed_s = el(win.period, clock)
        win = None

    def new_stop(period, clock, cause):
        nonlocal cur
        cur = DeadBall(len(dead), period, clock, el(period, clock), [], [cause] if cause else [])
        dead.append(cur)

    period = first["period"]
    for i, r in enumerate(rows):
        other_side = {"home": "away", "away": "home"}.get(r["side"])
        cls, cause = row_class(r, by_row.get(r["id"], set()), (r["period"], r["clock_s"], other_side) in steals)
        if r["period"] != period:        # a period break: the stop runs from the end of one period into the next
            full = period_length_s(r["period"], half_s, extra_s)
            if win is not None:
                close_window(0)
                new_stop(r["period"], full, "period_end")
            elif cur.clock_s != 0 and not cur.is_period_break:
                open_window(period, cur.clock_s)       # play ran from the last stop to the horn without a row
                close_window(0)
                new_stop(r["period"], full, "period_end")
            cur.period, cur.clock_s, cur.elapsed_s = r["period"], full, el(r["period"], full)
            add_cause(cur, "period_start")
            period = r["period"]
        if cls == "stop":
            if win is not None:
                close_window(r["clock_s"])
                new_stop(r["period"], r["clock_s"], cause)
            elif r["clock_s"] != cur.clock_s:
                open_window(r["period"], cur.clock_s)  # two stops at two clock readings: play ran between them
                close_window(r["clock_s"])
                new_stop(r["period"], r["clock_s"], cause)
            add_cause(cur, cause)
            cur.rows.append(i)
            place.append(("stop", cur.index))
        elif cls == "live":
            if win is None:
                open_window(r["period"], cur.clock_s)
            win.rows.append(i)
            win.end_clock_s, win.end_elapsed_s = r["clock_s"], el(r["period"], r["clock_s"])
            place.append(("window", win.index))
        else:
            place.append(("window", win.index) if win is not None else ("stop", cur.index))
        classes.append(cls)
    if win is not None:                  # rows end in live play (no End Game row): the horn closes the window
        close_window(0)
        new_stop(period, 0, "game_end")
    return dead, wins, classes, place
