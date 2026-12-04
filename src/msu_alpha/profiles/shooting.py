"""The counted shooting profile of one player in one season (config/player_profiles.yaml, group shooting_counted).

Every count comes from one shot row by itself. A field-goal attempt is a row whose core type is not free_throw.
"""
from __future__ import annotations

import math
from collections import defaultdict

from .shot_types import classify_row
from .zones import court_regions, feed_to_rim_frame

FOOT_M = 0.3048


def _am():
    return {"attempts": 0, "makes": 0}


def _add(cell, made):
    cell["attempts"] += 1
    cell["makes"] += int(bool(made))


class ShootingCounter:
    """Counts for one (player, season). add(row) takes a dict of pbp.shot_rows()."""

    def __init__(self, regions=None, doc=None):
        self._regions = regions or court_regions()
        self._doc = doc
        self.games = set()
        self.fg = _am()
        self.ft = _am()
        self.by_value = defaultdict(_am)
        self.by_zone = defaultdict(_am)
        self.by_core = defaultdict(_am)
        self.by_detail = defaultdict(_am)
        self.long_text_fga = 0
        self.assisted = defaultdict(lambda: {"assisted": 0, "unassisted": 0})
        self.feed_ft = defaultdict(list)       # value -> stated distances in feet (long text, jump shots)
        self.team_rows = defaultdict(int)       # rows per team id, two-sided games only
        self.team_games = defaultdict(set)      # team id -> games in which most of his rows name it
        self._game_team = defaultdict(lambda: defaultdict(int))
        self.names = defaultdict(int)
        self.problems = defaultdict(int)

    def add(self, row, team_vote=True):
        """Count one shot row. team_vote=False for a game whose feed puts every row on one team: its rows count
        as shots, but they say nothing about which team he plays for."""
        c = classify_row(row["play_type"], row["text"], self._doc)
        if c["core"] is None:
            self.problems["not_a_shot_play_type"] += 1
            return c
        if not c["mapped"]:
            self.problems["unmapped_description"] += 1
        self.games.add(row["game_id"])
        if team_vote:
            self.team_rows[row["team_id"]] += 1
            self._game_team[row["game_id"]][row["team_id"]] += 1
        if row.get("shooter_name"):
            self.names[row["shooter_name"]] += 1
        if c["core"] == "free_throw":
            _add(self.ft, row["made"])
            return c
        value = row["value"] if row["value"] in (2, 3) else (3 if row["range"] == "three_pointer" else 2)
        _add(self.fg, row["made"])
        _add(self.by_value[value], row["made"])
        _add(self.by_core[c["core"]], row["made"])
        zone = self._regions.label_feed(row["x"], row["y"])
        _add(self.by_zone[zone], row["made"])
        if c["form"] == "long":
            self.long_text_fga += 1
            _add(self.by_detail[c["detail"]], row["made"])
            if c["core"] == "jump_shot" and c["distance_ft"] is not None:
                self.feed_ft[value].append(c["distance_ft"])
        if row["made"]:
            self.assisted[value]["assisted" if row["assisted"] else "unassisted"] += 1
        return c

    @property
    def team_id(self):
        """The team of most of his games (each two-sided game votes once, with the team of most of his rows in it).
        None when he is seen only in games whose feed puts every row on one team."""
        votes = defaultdict(int)
        for teams in self._game_team.values():
            votes[max(sorted(teams, key=str), key=lambda t: teams[t])] += 1
        return max(sorted(votes, key=str), key=lambda t: votes[t]) if votes else None

    @property
    def team_row_share(self):
        t, n = self.team_id, sum(self.team_rows.values())
        return round(self.team_rows[t] / n, 4) if n and t is not None else None

    @property
    def name(self):
        return max(sorted(self.names), key=lambda n: self.names[n]) if self.names else None

    def as_block(self) -> dict:
        def quart(v):
            v = sorted(v)
            if not v:
                return None
            q = lambda p: v[min(len(v) - 1, max(0, math.ceil(p * len(v)) - 1))] * FOOT_M  # noqa: E731
            return {"n": len(v), "q25": round(q(0.25), 2), "median": round(q(0.5), 2), "q75": round(q(0.75), 2)}

        return {
            "games": len(self.games),
            "fga_fgm": dict(self.fg),
            "by_value": {str(k): dict(v) for k, v in sorted(self.by_value.items())},
            "by_zone": {k: dict(v) for k, v in sorted(self.by_zone.items())},
            "by_l1_type": {k: dict(v) for k, v in sorted(self.by_core.items())},
            "by_l1_detail": {"attempts_in_long_text_games": self.long_text_fga,
                             "detail": {k: dict(v) for k, v in sorted(self.by_detail.items())}},
            "assisted": {str(k): dict(v) for k, v in sorted(self.assisted.items())},
            "free_throws": dict(self.ft),
            "feed_distance": {str(k): quart(v) for k, v in sorted(self.feed_ft.items()) if v},
        }


def rim_distance_m(x_feed, y_feed):
    p = feed_to_rim_frame(x_feed, y_feed)
    return None if p is None else math.hypot(*p)
