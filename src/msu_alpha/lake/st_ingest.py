"""Ingest stages: the game row and the official box of one game, made from a registered source file and the
positions of the game's rows in it (lineage class key: the row is made again from the file and the address)."""
from __future__ import annotations

from msu_alpha.lake.paths import SOURCE
from msu_alpha.state.adapter import neutral_game

ENDPOINT = {"games_ingest": "games", "team_box_ingest": "games_teams", "player_box_ingest": "games_players"}
TABLE = {"games_ingest": "games", "team_box_ingest": "team_box", "player_box_ingest": "player_box"}


def games_row(record: dict) -> dict:
    """The stored games row: neutral ids and scores, the season and the tip time. No team name is taken over."""
    game = neutral_game(record)
    hp = record.get("homePeriodPoints")
    return {"game_id": game["game_id"], "season": record.get("season"), "season_type": record.get("seasonType"),
            "status": record.get("status"), "home_team_id": game["home_team_id"], "away_team_id": game["away_team_id"],
            "neutral_site": game["neutral_site"], "home_away_source": game["home_away_source"],
            "home_score": game["home_score"], "away_score": game["away_score"],
            "overtime_periods": max(0, len(hp) - 2) if isinstance(hp, list) and hp else None,
            "conference_game": record.get("conferenceGame"), "tip_scheduled_utc": record.get("startDate")}


def _dig(o, dotted):
    for k in dotted.split("."):
        o = None if o is None else o.get(k)
    return o


def team_box_row(game_id: str, team_id, stats: dict, game_minutes) -> dict:
    g = lambda p: _dig(stats, p)                                                         # noqa: E731
    return {"game_id": game_id, "team_id": team_id, "source": SOURCE, "points": g("points.total"),
            "fgm": g("fieldGoals.made"), "fga": g("fieldGoals.attempted"), "fg3m": g("threePointFieldGoals.made"),
            "fg3a": g("threePointFieldGoals.attempted"), "ftm": g("freeThrows.made"), "fta": g("freeThrows.attempted"),
            "oreb": g("rebounds.offensive"), "dreb": g("rebounds.defensive"), "ast": g("assists"), "stl": g("steals"),
            "blk": g("blocks"), "tov": g("turnovers.total"), "team_tov": g("turnovers.teamTotal"), "pf": g("fouls.total"),
            "tech_fouls": g("fouls.technical"), "flagrant_fouls": g("fouls.flagrant"),
            "largest_lead": g("points.largestLead"), "game_minutes": game_minutes, "possessions_source": g("possessions")}


def player_box_row(game_id: str, team_id, p: dict) -> dict:
    g = lambda k: _dig(p, k)                                                             # noqa: E731
    return {"game_id": game_id, "team_id": team_id, "player_id": p.get("athleteId"), "source": SOURCE,
            "minutes": g("minutes"), "points": g("points"), "fgm": g("fieldGoals.made"), "fga": g("fieldGoals.attempted"),
            "fg3m": g("threePointFieldGoals.made"), "fg3a": g("threePointFieldGoals.attempted"), "ftm": g("freeThrows.made"),
            "fta": g("freeThrows.attempted"), "oreb": g("rebounds.offensive"), "dreb": g("rebounds.defensive"),
            "ast": g("assists"), "stl": g("steals"), "blk": g("blocks"), "tov": g("turnovers"), "pf": g("fouls"),
            "starter": g("starter")}


def derive(stage: str, file_rows: list, address: list, game_id: str) -> list:
    """The stored rows of one ingest stage from the parsed source file and the positions the manifest names."""
    if stage == "games_ingest":
        return [games_row(file_rows[address[0]])]
    if stage == "team_box_ingest":
        t = file_rows[address[0]]
        return [team_box_row(game_id, t["teamId"], t["teamStats"], t.get("gameMinutes")),
                team_box_row(game_id, t["opponentId"], t["opponentStats"], t.get("gameMinutes"))]
    if stage == "player_box_ingest":
        return [player_box_row(game_id, file_rows[i]["teamId"], p) for i in address for p in file_rows[i].get("players") or []]
    raise KeyError(stage)
