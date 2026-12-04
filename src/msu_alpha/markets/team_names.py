"""Seed team crosswalk for the prediction-market sources (names as shown -> ESPN team ID).

Built from the project's game registry (ESPN display names of Michigan State's opponents), the names
Michigan State carries on each source and, when the collector has it, the CBBD team list (its `sourceId` is the
ESPN team ID; `school` and `displayName` are the names the exchanges use). A name that belongs to more than one
team is left out. It is a seed, not the reviewed crosswalk of design 5.1: a name it does not know stays
unmapped, and the market is stored unmatched with a review-queue line (never dropped).
"""
from __future__ import annotations

import csv
from pathlib import Path

from .game_registry import DEFAULT_PATH
from .matching import TeamCrosswalk, normalise_name
from .models import TeamXwalkEntry
from .schedule import MSU_TEAM_ID

MSU_NAMES = ("Michigan State", "Michigan St.", "Michigan State Spartans", "Michigan St. Spartans")
SOURCES = ("kalshi", "polymarket")


def build_crosswalk(registry_path: str | Path | None = None, teams: list[dict] | None = None) -> TeamCrosswalk:
    xw = TeamCrosswalk()
    names: dict[str, str] = {}
    owners: dict[str, set[str]] = {}
    listed: list[tuple[str, str]] = []
    for t in teams or []:
        if t.get("sourceId") in (None, ""):
            continue
        for field in ("school", "displayName"):
            if t.get(field):
                listed.append((str(t[field]), str(t["sourceId"])))
                owners.setdefault(normalise_name(str(t[field])), set()).add(str(t["sourceId"]))
    for name, team_id in listed:
        if len(owners[normalise_name(name)]) == 1:           # a name two teams share is never mapped
            names.setdefault(name, team_id)
    path = Path(registry_path) if registry_path else DEFAULT_PATH
    if path.is_file():
        with open(path, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if row.get("opponent") and (row.get("opponent_id") or "").isdigit():
                    names.setdefault(row["opponent"].strip(), row["opponent_id"])
    for source in SOURCES:
        for name in MSU_NAMES:
            xw.add(TeamXwalkEntry(MSU_TEAM_ID, source, name, name, "2026-12-04", method="seed"))
        for name, team_id in sorted(names.items()):
            xw.add(TeamXwalkEntry(team_id, source, name, name, "2026-12-04", method="seed:registry"))
    return xw
