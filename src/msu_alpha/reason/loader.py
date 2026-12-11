"""Every held game of the private folder: play rows, game record, box scores, and its set in the split by game.

Nothing here is a game: the folder is private and stays private. A HeldGame prints as its code only. The code of
a game is the rule of the reference loader (tools/specgen/platform/dplib.py, discover_games): pull folders by
date, in a folder the single-game files and then plays/*.json by name, a game numbered the first time it is seen.
So P01 to P568 name the same games as everywhere else in the project, and later pulls only add codes.

Game records are read from every games file of every pull folder (the reference loader of the product tools finds
them by a file-name pattern of one programme; docs/build/STREAM_E.md, lead note). The latest file that holds a
final record wins.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

PRIVATE_ENV = "MSU_ALPHA_PRIVATE"
SOURCE = "cbbd"
GAMES_FILE_GLOB = "*/[0-9][0-9]_games*.json"
SINGLE_GAME_GLOB = "[0-9][0-9]_plays_game*.json"
# box scores: one row per team and game. Both namings of the pulls are read.
PLAYER_BOX_GLOBS = ("*/[0-9][0-9]_games_players*.json", "*/[0-9][0-9]_box_players*.json")
TEAM_BOX_GLOBS = ("*/[0-9][0-9]_games_teams*.json", "*/[0-9][0-9]_box_teams*.json")
SETS = ("development", "held_out", "excluded", "unassigned")
_CODE_NUMBER = re.compile(r"(\d+)$")


def private_root(root=None) -> Path:
    return Path(root) if root else Path(os.environ.get(PRIVATE_ENV) or "~/MSU-Alpha-3-private").expanduser()


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@dataclass(frozen=True)
class HeldGame:
    """One held game. Prints as its code; paths and ids stay inside."""
    code: str
    game_id: int = field(repr=False)
    pulls: tuple = field(repr=False, default=())             # play files of this game, oldest pull first
    record: dict | None = field(repr=False, default=None)    # the game record (holds names: private)
    player_box: tuple = field(repr=False, default=())        # player box rows of this game, one per team held
    team_box: tuple = field(repr=False, default=())          # team box rows of this game
    split_set: str = "unassigned"                            # development, held_out, excluded, unassigned

    def __repr__(self):
        return f"HeldGame({self.code})"

    __str__ = __repr__

    @property
    def number(self) -> int:
        return int(_CODE_NUMBER.search(self.code).group(1))

    def load_plays(self, pull: int = -1) -> list:
        rows = json.loads(Path(self.pulls[pull]).read_text(encoding="utf-8"))
        if rows and rows[0].get("gameId") != self.game_id:
            raise ValueError(f"{self.code}: the play file holds another game")
        return rows

    @property
    def counts_as(self) -> str:
        """The set a number of this game is reported under. A game the register does not hold yet counts as
        development for now (docs/build/STREAM_F.md); an excluded game is reported in neither."""
        return {"held_out": "held_out", "excluded": "excluded"}.get(self.split_set, "development")


def _records(cbbd: Path) -> dict:
    """game id -> record. Every games file, in name order of the whole folder tree; a final record replaces any
    earlier one, a record that is not final only fills a gap."""
    out = {}
    for f in sorted(cbbd.glob(GAMES_FILE_GLOB)):
        rows = _read_json(f)
        for g in rows if isinstance(rows, list) else []:
            if not (isinstance(g, dict) and "id" in g and "homePoints" in g):
                continue                                    # a box file is a games file too
            old = out.get(g["id"])
            if old is None or g.get("status") == "final" or old.get("status") != "final":
                out[g["id"]] = g
    return out


def _boxes(cbbd: Path, patterns: tuple, need: str) -> dict:
    """game id -> {team id: row}; a later file replaces the row of the same game and team."""
    out = {}
    for f in sorted(f for pattern in patterns for f in cbbd.glob(pattern)):
        rows = _read_json(f)
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and "gameId" in r and need in r:
                out.setdefault(r["gameId"], {})[r.get("teamId")] = r
    return out


def _split_sets(root: Path) -> dict:
    """game id (text) -> set, from the private register of the split by game. Read only. Empty when absent."""
    reg = _read_json(root / "product" / "holdout_games.json")
    if not isinstance(reg, dict):
        return {}
    return {str(g["game_id"]): g["set"] for g in reg.get("games", []) if g.get("source", SOURCE) == SOURCE}


def discover(root=None) -> list:
    """All held games, in code order. An empty list when the private folder is absent."""
    base = private_root(root)
    cbbd = base / "data" / "licensed" / SOURCE
    if not cbbd.is_dir():
        return []
    order, pulls = [], {}
    for day in sorted(p for p in cbbd.iterdir() if p.is_dir()):
        files = sorted(day.glob(SINGLE_GAME_GLOB)) + sorted((day / "plays").glob("*.json"))
        for f in files:
            if f.parent.name == "plays" and f.stem.isdigit():
                gid = int(f.stem)                           # plays/<game id>.json; checked again on load
            else:
                rows = _read_json(f)
                try:
                    gid = rows[0]["gameId"]
                except (KeyError, IndexError, TypeError):
                    continue
            if gid not in pulls:
                order.append(gid)
                pulls[gid] = []
            pulls[gid].append(str(f))
    records = _records(cbbd)
    pbox = _boxes(cbbd, PLAYER_BOX_GLOBS, "players")
    tbox = _boxes(cbbd, TEAM_BOX_GLOBS, "teamStats")
    sets = _split_sets(base)
    out = []
    for i, gid in enumerate(order, 1):
        out.append(HeldGame(code=f"P{i:02d}", game_id=gid,
                            pulls=tuple(pulls[gid]), record=records.get(gid),
                            player_box=tuple(pbox.get(gid, {}).values()), team_box=tuple(tbox.get(gid, {}).values()),
                            split_set=sets.get(str(gid), "unassigned")))
    return out


def by_code(games: list, code: str) -> HeldGame:
    return next(g for g in games if g.code == code)
