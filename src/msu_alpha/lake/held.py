"""The play-by-play pulls and game records held in the private folder, as game codes.

Layout read (never written): <private root>/data/licensed/cbbd/<pull date>/ with single-game files
NN_plays_game*.json, one file per game under plays/, and games files NN_games*.json.

The code -> game rule is the one of the build freeze (tools/specgen/platform/dplib.py, discover_games), so P01..
name the same games here: pull folders by date; in a folder the single-game files by name, then plays/*.json by
name; a game gets its code the first time it is seen; a later file of the same game is one more pull of it.

A game record is found by its game id in ANY games file of any pull folder, never by a team in a file name. The
latest file that holds it wins: a game listed before it was played is 0-0 in the older file.

Nothing here makes a network call. A real game id never leaves this module in a printed form: a HeldGame prints
as its code.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

SOURCE = "cbbd"
PRIVATE_ENV = "MSU_ALPHA_PRIVATE"            # overrides the private root (tests point it at a temp folder)
GAMES_FILE_GLOB = "*/[0-9][0-9]_games*.json"
SINGLE_GAME_GLOB = "[0-9][0-9]_plays_game*.json"


def private_root() -> Path:
    return Path(os.environ.get(PRIVATE_ENV) or "~/MSU-Alpha-3-private").expanduser()


def source_dir(root=None) -> Path:
    return (Path(root) if root else private_root()) / "data" / "licensed" / SOURCE


@dataclass(frozen=True)
class HeldGame:
    """One held game. Prints as its code only; paths and ids stay private."""
    code: str
    pulls: tuple = field(repr=False, default=())      # play-by-play files of this game, oldest pull first
    source_game_id: int = field(repr=False, default=0)   # the id the pull's rows and the games files share
    source: str = SOURCE

    def __repr__(self):
        return f"HeldGame({self.code})"

    __str__ = __repr__

    @property
    def pull_folder(self) -> str:
        """Name of the folder of the first pull (its date)."""
        return _pull_folder(self.pulls[0])

    def load_plays(self, pull: int = -1) -> list:
        return json.loads(Path(self.pulls[pull]).read_text(encoding="utf-8"))


def _pull_folder(path) -> str:
    p = Path(path)
    return (p.parent.parent if p.parent.name == "plays" else p.parent).name


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):                    # unreadable, or a file another job is still writing
        return None


def discover(root=None) -> list:
    """Every held game, in code order. An empty list when the private data is absent."""
    base = source_dir(root)
    if not base.is_dir():
        return []
    order, pulls = [], {}
    for day in sorted(p for p in base.iterdir() if p.is_dir()):
        for f in sorted(day.glob(SINGLE_GAME_GLOB)) + sorted((day / "plays").glob("*.json")):
            rows = _read_json(f)
            try:
                gid = rows[0]["gameId"]
            except (KeyError, IndexError, TypeError):
                continue
            if gid not in pulls:
                order.append(gid)
                pulls[gid] = []
            pulls[gid].append(str(f))
    return [HeldGame(code=f"P{i:02d}", pulls=tuple(pulls[gid]), source_game_id=gid)
            for i, gid in enumerate(order, 1)]


def load_records(root=None) -> dict:
    """{game id of the source: game record} from every games file of every pull folder, read once.

    Only a row with an id and a points field is a game record (a box file is a games file too). The files are
    read in name order, pull folders by date, and a later file replaces an earlier one."""
    out = {}
    for f in sorted(source_dir(root).glob(GAMES_FILE_GLOB)):
        rows = _read_json(f)
        for g in rows if isinstance(rows, list) else []:
            if isinstance(g, dict) and "id" in g and "homePoints" in g:
                out[g["id"]] = g
    return out


def is_final(record) -> bool:
    """A record the fold can check a final score against: both scores are there."""
    return record is not None and record.get("homePoints") is not None and record.get("awayPoints") is not None


def forbidden_strings(games: list, records: dict) -> set:
    """Real ids and names of the held games, for the check of anything meant for the public repo. Never printed."""
    out = set()
    for g in games:
        out.add(str(g.source_game_id))
        rec = records.get(g.source_game_id) or {}
        for k in ("sourceId", "homeTeam", "awayTeam", "venue"):
            if rec.get(k):
                out.add(str(rec[k]))
    return {s for s in out if len(s) >= 4}
