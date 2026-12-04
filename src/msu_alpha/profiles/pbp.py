"""Held play-by-play, read for the shot rows only.

Folder rule (as tools/specgen/platform/dplib.discover_games): every folder <private root>/data/licensed/cbbd/<pull
date>/ in date order; in a folder the single-game files NN_plays_game*.json, then plays/*.json. A game held in several
pulls is read from its newest pull inside the chosen date range. Row order inside a file is never used.
"""
from __future__ import annotations

import json
from pathlib import Path

from .pack import private_root


def held_games(root=None, since=None, through=None) -> dict:
    """{game id: path of the newest held pull} for pull folders with since <= date <= through (ISO dates)."""
    base = (Path(root) if root else private_root()) / "data" / "licensed" / "cbbd"
    out = {}
    if not base.is_dir():
        return out
    for day in sorted(p for p in base.iterdir() if p.is_dir()):
        if (since and day.name < since) or (through and day.name > through):
            continue
        for f in sorted(day.glob("[0-9][0-9]_plays_game*.json")) + sorted((day / "plays").glob("*.json")):
            try:
                with open(f, encoding="utf-8") as fh:
                    rows = json.load(fh)
                gid = rows[0]["gameId"]
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                continue
            out[gid] = f
    return out


def load_rows(path) -> list:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def shot_rows(rows):
    """The shot rows of one game as plain dicts (one per row that carries shot information)."""
    for r in rows:
        s = r.get("shotInfo")
        if not s:
            continue
        shooter = s.get("shooter") or {}
        loc = s.get("location") or {}
        yield {
            "game_id": r.get("gameId"), "season": r.get("season"), "row_id": r.get("id"),
            "team_id": r.get("teamId"), "period": r.get("period"), "seconds_remaining": r.get("secondsRemaining"),
            "play_type": r.get("playType"), "text": r.get("playText") or "",
            "shooter_id": shooter.get("id"), "shooter_name": shooter.get("name"),
            "made": bool(s.get("made")), "range": s.get("range"), "value": r.get("scoreValue"),
            "assisted": bool(s.get("assisted")), "x": loc.get("x"), "y": loc.get("y"),
        }
