"""The project's game registry (registry/games.csv) as Game records for matching.

The registry lists Michigan State games by ESPN event ID. A source event is checked against it with
matching.match_game; an event the registry does not hold is still stored (never dropped).
"""
from __future__ import annotations

import csv
from pathlib import Path

from .config import REPO
from .models import Game
from .schedule import MSU_TEAM_ID
from .timeutil import parse_utc

DEFAULT_PATH = REPO / "registry" / "games.csv"
_STATUS = {"STATUS_FINAL": "final", "STATUS_POSTPONED": "postponed", "STATUS_CANCELED": "canceled",
           "STATUS_SCHEDULED": "scheduled"}


def load_registry(path: str | Path | None = None) -> list[Game]:
    path = Path(path) if path else DEFAULT_PATH
    if not path.is_file():
        return []
    games: list[Game] = []
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                tip = parse_utc(row["date_utc"])
                opponent, season = str(int(row["opponent_id"])), int(row["season"])
            except (KeyError, TypeError, ValueError):
                continue                      # a row without a usable time or opponent cannot be matched
            away_game = (row.get("site") or "").strip().lower() == "away"
            games.append(Game(
                game_id=str(row["game_id"]), season=season,
                home_team_id=opponent if away_game else MSU_TEAM_ID,
                away_team_id=MSU_TEAM_ID if away_game else opponent,
                scheduled_tip_utc=tip, neutral_site=(row.get("site") or "").strip().lower() == "neutral",
                status=_STATUS.get((row.get("status") or "").strip(), "scheduled"),
                home_score=_int(row.get("opp_score") if away_game else row.get("msu_score")),
                away_score=_int(row.get("msu_score") if away_game else row.get("opp_score")),
            ))
    return games


def _int(x) -> int | None:
    try:
        return int(x)
    except (TypeError, ValueError):
        return None
