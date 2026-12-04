"""When the collector polls, which label a pull carries, and when a stretch of polling was missed.

Pure decisions for the `run` loop (config/markets.yaml `schedule`): nothing here calls a source or reads a
clock. Rules:
Request-saving rules (owner, 4 Dec 2026: "minimize traffic and only get what we need"):
- Tier A, Michigan State games: one labelled snapshot at t-24h, t-1h and close (`schedule.offsets_s`), a poll
  every 60 s only while the game is in play, and the final. The loop wakes at the due time; a label taken
  more than `label_tolerance_s` late is not used, so a label never claims a time it was not taken at.
- Tier B, the rest of Division I: at most three sweeps of the whole slate on a game day (the first of the
  slate day, about one hour before the first tip, and shortly before the largest batch of tips), none
  after the first on a day without games. Each game keeps ONE pre-game snapshot: the one from the last
  sweep before its tip (tier_b_now).
- a gap is reported when a poll is later than its due time by more than max(interval, gap_floor_s).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .timeutil import EASTERN, eastern_date, iso_utc, parse_utc


@dataclass(frozen=True)
class Wake:
    seconds: float
    reason: str                 # msu_inplay | sweep:<source> | label:<label>:<source> | idle


@dataclass(frozen=True)
class Gap:
    last_poll_utc: str
    due_utc: str
    detected_utc: str
    missed_s: float             # seconds between the last poll and now
    late_s: float               # seconds past the time the next poll was due


def in_play(tip_utc: datetime, state: str, now: datetime, max_game_length_s: float) -> bool:
    """A Michigan State game is polled from its tip until a source reports the final (state `post`), and
    never longer than `max_game_length_s` after the tip."""
    return state != "post" and tip_utc <= now <= tip_utc + timedelta(seconds=max_game_length_s)


def due_label(tip_utc: datetime, now: datetime, captured: set[str], offsets_s: dict[str, int],
              tolerance_s: float) -> tuple[str | None, list[str]]:
    """(label this pull may carry, labels now missed). Only before tip; one label per pull, the latest due."""
    if now >= tip_utc:
        return None, []
    due = sorted(((tip_utc + timedelta(seconds=off), label) for label, off in offsets_s.items()
                  if label not in captured and tip_utc + timedelta(seconds=off) <= now), reverse=True)
    if not due:
        return None, []
    when, label = due[0]
    missed = [lab for _, lab in due[1:]]
    if (now - when).total_seconds() > tolerance_s:
        return None, [label] + missed
    return label, missed


def detect_gap(last_beat: dict | None, now: datetime, floor_s: float = 120.0) -> Gap | None:
    """Compare the last heartbeat (`at_utc`, `next_due_utc`, `interval_s`) with the wall clock."""
    if not last_beat or not last_beat.get("next_due_utc"):
        return None
    due, at = parse_utc(last_beat["next_due_utc"]), parse_utc(last_beat["at_utc"])
    late = (now - due).total_seconds()
    if late <= max(float(floor_s), float(last_beat.get("interval_s") or 0.0)):
        return None
    return Gap(iso_utc(at), iso_utc(due), iso_utc(now), (now - at).total_seconds(), late)


# ---------------------------------------------------------------------------------- slate sweeps (tier B)

def slate_day(now: datetime, morning_hour_et: int = 9) -> date:
    """The slate day runs from the morning sweep hour (US-Eastern) to the same hour of the next day, so
    games that end after midnight still belong to the day they tipped on."""
    return (parse_utc(now).astimezone(EASTERN) - timedelta(hours=morning_hour_et)).date()


def next_slate_start(now: datetime, morning_hour_et: int = 9) -> datetime:
    """When the next slate day begins (the next first sweep). Games tipping after it belong to that day's
    sweeps and are not snapshotted by today's."""
    et = parse_utc(now).astimezone(EASTERN)
    start = et.replace(hour=morning_hour_et, minute=0, second=0, microsecond=0)
    if start <= et:
        start += timedelta(days=1)
    return parse_utc(start)


def plan_sweeps(first: datetime, tips: list[datetime], sweep_cfg: dict) -> list[datetime]:
    """Times of the sweeps that follow the first sweep of a slate day (at most `max_per_day` - 1).

    No tips after the first sweep: no further sweep. Otherwise one sweep `first_tip_lead_s` before the first
    tip and one `batch_lead_s` before the start of the `batch_window_s` window holding the most tips, each at
    least `min_gap_s` after the sweep before it.
    """
    gap = timedelta(seconds=float(sweep_cfg["min_gap_s"]))
    window = timedelta(seconds=float(sweep_cfg["batch_window_s"]))
    lead = timedelta(seconds=float(sweep_cfg["batch_lead_s"]))
    future = sorted(t for t in tips if t > first)
    out: list[datetime] = []
    if not future or int(sweep_cfg["max_per_day"]) < 2:
        return out
    second = future[0] - timedelta(seconds=float(sweep_cfg["first_tip_lead_s"]))
    if second >= first + gap:
        out.append(second)
    last = out[-1] if out else first
    cand = [t for t in future if t - lead >= last + gap]
    if cand and len(out) + 2 <= int(sweep_cfg["max_per_day"]):
        best = max(cand, key=lambda t: (sum(1 for u in cand if t <= u < t + window), -t.timestamp()))
        out.append(best - lead)
    return out


def tier_b_now(tip_utc: datetime, sweep_time: datetime, later_sweeps: list[datetime]) -> bool:
    """True when this sweep is the last one before the game's tip: its one pre-game snapshot is taken now."""
    return tip_utc > sweep_time and not any(sweep_time < s < tip_utc for s in later_sweeps)
