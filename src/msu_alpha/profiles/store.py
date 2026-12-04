"""Read the private profiles (written by build.write_private). Every profile read passes the privacy check."""
from __future__ import annotations

import json
from pathlib import Path

from .pack import assert_profile_allowed, profiles_dir


class ProfileStore:
    def __init__(self, profiles):
        self.profiles = [assert_profile_allowed(p) for p in profiles]
        self._by_key = {(p["identity"]["cbbd_player_id"], p["identity"]["season"]): p for p in self.profiles}
        self._by_espn = {(p["identity"]["player_id"], p["identity"]["season"]): p for p in self.profiles
                         if p["identity"]["player_id"]}

    def __len__(self):
        return len(self.profiles)

    def get(self, cbbd_player_id, season):
        return self._by_key.get((cbbd_player_id, season))

    def by_player_id(self, player_id, season):
        """By the project's player id (the ESPN athlete id)."""
        return self._by_espn.get((str(player_id), season))

    def focus_team(self, season=None):
        return [p for p in self.profiles if p["identity"]["is_focus_team"] and (season is None or p["identity"]["season"] == season)]

    def shot_mix(self, cbbd_player_id, season, by="by_l1_type", prior_strength=20.0):
        """A player's shot mix as shares, shrunk toward the mix of all profiles of that season: the prior a
        vision model may use for "which type is this shot" before it has looked. by: by_l1_type, by_zone or by_value."""
        pool = {}
        for p in self.profiles:
            if p["identity"]["season"] != season or not p["shooting_counted"]:
                continue
            for k, v in p["shooting_counted"][by].items():
                pool[k] = pool.get(k, 0) + v["attempts"]
        total = sum(pool.values())
        if not total:
            return {}
        me = self.get(cbbd_player_id, season)
        mine = {k: v["attempts"] for k, v in (me["shooting_counted"][by].items() if me and me["shooting_counted"] else [])}
        n = sum(mine.values())
        return {k: (mine.get(k, 0) + prior_strength * pool[k] / total) / (n + prior_strength) for k in sorted(pool)}


def load_profiles(root=None, path=None) -> ProfileStore:
    path = Path(path) if path else profiles_dir(root) / "player_profiles.json"
    return ProfileStore(json.loads(path.read_text(encoding="utf-8"))["profiles"])
