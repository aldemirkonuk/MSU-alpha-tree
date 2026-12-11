"""Court places of the play-by-play, in metres.

The feed gives a location for most field-goal tries: x 0 to 940 along the court and y 0 to 500 across it, in tenths
of a foot, one frame for the whole court. The two ends are real: a team's tries lie at one end in a half and at the
other after the break. Checked against video on one game (tools/specgen/named_spots/cbbd_check.py, 20 Oct 2026):
the attacked basket is the nearer one, and the feed's y runs toward the attacker's left at the low-x end.

Two frames come out of it:

  court frame   X along the court from the low end line (0 to 28.65 m), Y across it (0 to 15.24 m). Which end of
                the arena is "low" on video is not in the feed: the vision layer settles it once per game (two
                choices, half a turn apart), and a team's attacked end per period comes from here.
  rim frame     the frame of src/msu_alpha/geometry.py: origin under the attacked rim, x to the attacker's right,
                y toward half court. No choice of end is needed for it.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

TENTH_FOOT_M = 0.03048
SOURCE_LENGTH = 940.0            # tenths of a foot
SOURCE_WIDTH = 500.0
SOURCE_RIM = 52.5                # rim centre from the end line, tenths of a foot
ENDS = ("low", "high")


@dataclass(frozen=True)
class Place:
    """A point on the floor with what it rests on."""
    x_m: float                   # court frame
    y_m: float
    rim_x_m: float               # rim frame of the attacked basket
    rim_y_m: float
    end: str                     # low or high: the end of the court frame the point belongs to
    kind: str                    # feed_location (the row gives it), rule (a place the rules fix)
    error_m: float | None = None  # None: not measured


def end_of(source_x: float) -> str:
    return "low" if source_x < SOURCE_LENGTH / 2 else "high"


def to_rim_frame(source_x: float, source_y: float) -> tuple:
    """Feed location -> (x, y) in the rim frame of the nearer basket."""
    if source_x < SOURCE_LENGTH / 2:
        return (SOURCE_WIDTH / 2 - source_y) * TENTH_FOOT_M, (source_x - SOURCE_RIM) * TENTH_FOOT_M
    return (source_y - SOURCE_WIDTH / 2) * TENTH_FOOT_M, (SOURCE_LENGTH - SOURCE_RIM - source_x) * TENTH_FOOT_M


def from_rim_frame(rim_x_m: float, rim_y_m: float, end: str) -> tuple:
    """Rim frame of the basket at `end` -> (X, Y) in the court frame."""
    rim = SOURCE_RIM * TENTH_FOOT_M
    length, half_w = SOURCE_LENGTH * TENTH_FOOT_M, SOURCE_WIDTH / 2 * TENTH_FOOT_M
    if end == "low":
        return rim + rim_y_m, half_w - rim_x_m
    return length - rim - rim_y_m, half_w + rim_x_m


def shot_place(location: dict | None) -> Place | None:
    """The location of a try as the feed gives it, or None."""
    if not location or location.get("x") is None or location.get("y") is None:
        return None
    sx, sy = float(location["x"]), float(location["y"])
    rx, ry = to_rim_frame(sx, sy)
    return Place(sx * TENTH_FOOT_M, sy * TENTH_FOOT_M, rx, ry, end_of(sx), "feed_location")


def free_throw_place(end: str, free_throw_line_y_m: float) -> Place:
    """Where the shooter of a free throw stands: the middle of the free-throw line of the basket at `end`."""
    x, y = from_rim_frame(0.0, free_throw_line_y_m, end)
    return Place(x, y, 0.0, free_throw_line_y_m, end, "rule", 0.5)


def centre_place() -> Place:
    """The centre circle (the opening tip)."""
    length, width = SOURCE_LENGTH * TENTH_FOOT_M, SOURCE_WIDTH * TENTH_FOOT_M
    return Place(length / 2, width / 2, 0.0, length / 2 - SOURCE_RIM * TENTH_FOOT_M, "low", "rule", 1.0)


def attacked_ends(source_rows: list, min_share: float = 0.8, min_n: int = 3) -> dict:
    """(side, period) -> {"end": low | high | None, "n": located tries, "share": share at that end}.
    A team attacks one basket in a period; the end is named only when at least `min_n` located tries exist and
    `min_share` of them lie at one end."""
    seen = Counter()
    for r in source_rows:
        info = r.get("shotInfo") or {}
        loc = info.get("location") or {}
        if loc.get("x") is None or info.get("range") == "free_throw" or r.get("isHomeTeam") is None:
            continue
        seen[("home" if r["isHomeTeam"] else "away", r["period"], end_of(float(loc["x"])))] += 1
    out = {}
    for side, period in {(s, p) for s, p, _ in seen}:
        lo, hi = seen[(side, period, "low")], seen[(side, period, "high")]
        n = lo + hi
        end, share = ("low", lo / n) if lo >= hi else ("high", hi / n)
        out[(side, period)] = {"end": end if n >= min_n and share >= min_share else None, "n": n,
                               "share": round(share, 4)}
    return out
