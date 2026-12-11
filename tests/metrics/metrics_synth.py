"""Made-up games for the tests of slice E3: play-by-play rows in the source's shape and the official box that
belongs to them, counted by the generator itself (never by the fold). Teams, players and ids are invented.

write_private(root, n_games) lays the files out the way the held private folder does, so the production loader,
the lake and the tables of this slice can be built from them in a temp folder.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

STATS = ("points", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf")
DAY = "2026-01-01"
ONE_SIDED = 504            # the made-up game whose official player box lists the home team only (tests)


def _zero():
    return dict.fromkeys(STATS, 0)


class Game:
    """One made-up game of two halves. Every event is written as a row and counted into the box at the same time."""

    def __init__(self, gid: int, seed: int, home_id: int, away_id: int, neutral=False):
        self.gid, self.rng = gid, random.Random(seed)
        self.team_id = {"home": home_id, "away": away_id}
        self.name = {"home": f"Home {home_id}", "away": f"Away {away_id}"}
        self.roster = {"home": [home_id * 100 + i for i in range(1, 9)], "away": [away_id * 100 + i for i in range(1, 9)]}
        self.on = {s: list(self.roster[s][:5]) for s in ("home", "away")}
        self.neutral = neutral
        self.rows, self.n = [], 0
        self.score = {"home": 0, "away": 0}
        self.team = {s: dict(_zero(), team_tov=0, largest_lead=0, by_period=[0, 0], fast_break=0, in_paint=0, off_tov=0) for s in ("home", "away")}
        self.player = {s: {p: _zero() for p in self.roster[s]} for s in ("home", "away")}
        self.seconds = {s: {p: 0 for p in self.roster[s]} for s in ("home", "away")}
        self.period, self.clock = 1, 1200
        self._since = {"home": 1200, "away": 1200}        # clock at which the five on the floor were last booked

    # -- rows
    def _floor(self):
        return [{"id": p, "name": f"p{p}", "team": self.name[s]} for s in ("home", "away") for p in self.on[s]]

    def row(self, pt, side, text, scoring=False, value=0, players=(), shot=None):
        self.n += 1
        r = {"id": self.gid * 10000 + self.n, "sourceId": str(self.gid * 10000 + self.n), "gameId": self.gid, "period": self.period,
             "secondsRemaining": self.clock, "clock": f"{self.clock // 60}:{self.clock % 60:02d}", "playType": pt,
             "isHomeTeam": {"home": True, "away": False}.get(side), "team": self.name.get(side), "teamId": self.team_id.get(side),
             "opponent": self.name.get({"home": "away", "away": "home"}.get(side)),
             "opponentId": self.team_id.get({"home": "away", "away": "home"}.get(side)), "playText": text,
             "homeScore": self.score["home"], "awayScore": self.score["away"], "scoringPlay": scoring, "scoreValue": value,
             "participants": [{"id": p, "name": f"p{p}"} for p in players], "onFloor": self._floor(), "wallclock": None}
        if shot is not None:
            r["shotInfo"] = shot
            r["shootingPlay"] = True
        self.rows.append(r)

    def credit(self, side, stat, player=None, n=1):
        self.team[side][stat] += n
        if player is not None:
            self.player[side][player][stat] += n

    def points(self, side, n, player):
        self.score[side] += n
        self.credit(side, "points", player, n)
        self.team[side]["by_period"][self.period - 1] += n
        for s, o in (("home", "away"), ("away", "home")):
            self.team[s]["largest_lead"] = max(self.team[s]["largest_lead"], self.score[s] - self.score[o])

    def book(self):
        for s in ("home", "away"):
            for p in self.on[s]:
                self.seconds[s][p] += self._since[s] - self.clock
            self._since[s] = self.clock

    # -- events
    def shot(self, side):
        rng, other = self.rng, "away" if side == "home" else "home"
        shooter = rng.choice(self.on[side])
        three = rng.random() < 0.35
        made = rng.random() < (0.36 if three else 0.5)
        value = 3 if three else 2
        kind = "JumpShot" if three or rng.random() < 0.5 else "LayUpShot"
        assist = rng.choice([p for p in self.on[side] if p != shooter]) if made and rng.random() < 0.55 else None
        info = {"made": made, "range": "three_pointer" if three else "rim" if kind == "LayUpShot" else "jumper", "assisted": assist is not None,
                "shooter": {"id": shooter, "name": f"p{shooter}"}, "assistedBy": {"id": assist, "name": f"p{assist}"} if assist else None,
                "location": {"x": rng.randint(50, 800), "y": rng.randint(50, 450)}}
        self.credit(side, "fga", shooter)
        if three:
            self.credit(side, "fg3a", shooter)
        if made:
            self.credit(side, "fgm", shooter)
            if three:
                self.credit(side, "fg3m", shooter)
            if assist:
                self.credit(side, "ast", assist)
            self.points(side, value, shooter)
            if kind == "LayUpShot":
                self.team[side]["in_paint"] += 2
            self.row(kind, side, f"p{shooter} makes {'three point ' if three else ''}{'jumper' if kind == 'JumpShot' else 'layup'}", True, value,
                     [shooter] + ([assist] if assist else []), info)
            return other
        self.row(kind, side, f"p{shooter} misses {'three point ' if three else ''}{'jumper' if kind == 'JumpShot' else 'layup'}", False, value, [shooter], info)
        self.clock -= 2
        if rng.random() < 0.28:
            reb = rng.choice(self.on[side])
            self.credit(side, "oreb", reb)
            self.row("Offensive Rebound", side, f"p{reb} Offensive Rebound.", players=[reb])
            return side
        reb = rng.choice(self.on[other])
        self.credit(other, "dreb", reb)
        self.row("Defensive Rebound", other, f"p{reb} Defensive Rebound.", players=[reb])
        return other

    def turnover(self, side):
        rng, other = self.rng, "away" if side == "home" else "home"
        p = rng.choice(self.on[side])
        self.credit(side, "tov", p)
        self.row("Lost Ball Turnover", side, f"p{p} bad pass turnover", players=[p])
        if rng.random() < 0.5:
            st = rng.choice(self.on[other])
            self.credit(other, "stl", st)
            self.row("Steal", other, f"p{st} Steal.", players=[st])
        return other

    def foul_trip(self, side):
        """A foul by the defence and two free throws by the offence, the second always made."""
        rng, other = self.rng, "away" if side == "home" else "home"
        f, sh = rng.choice(self.on[other]), rng.choice(self.on[side])
        self.credit(other, "pf", f)
        self.row("PersonalFoul", other, f"Foul on p{f}.", players=[f])
        for k in (1, 2):
            made = k == 2 or rng.random() < 0.7
            self.credit(side, "fta", sh)
            if made:
                self.credit(side, "ftm", sh)
                self.points(side, 1, sh)
            self.row("MadeFreeThrow", side, f"p{sh} {'makes' if made else 'misses'} free throw {k} of 2", made, 1, [sh],
                     {"made": made, "range": "free_throw", "assisted": False, "shooter": {"id": sh, "name": f"p{sh}"}, "assistedBy": None, "location": None})
        return other

    def substitute(self, side):
        out = self.rng.choice(self.on[side])
        inn = self.rng.choice([p for p in self.roster[side] if p not in self.on[side]])
        self.book()
        self.row("ShortTimeOut", side, f"{self.name[side]} Timeout")
        self.row("Substitution", side, f"p{out} subbing out for {self.name[side]}", players=[out])
        self.on[side][self.on[side].index(out)] = inn
        self.row("Substitution", side, f"p{inn} subbing in for {self.name[side]}", players=[inn])

    def play(self):
        rng = self.rng
        for period in (1, 2):
            self.period, self.clock = period, 1200
            self._since = {"home": 1200, "away": 1200}
            if period == 1:
                self.row("Jumpball", None, "Start game")
                self.clock -= 1
                self.row("Jumpball", "home", f"Jump Ball won by {self.name['home']}")
            side = "home" if period == 1 else "away"
            n = 0
            while True:
                step = rng.randint(12, 26)
                if self.clock - step <= 4:
                    break
                self.clock -= step
                n += 1
                if n % 9 == 0:
                    self.substitute(rng.choice(("home", "away")))
                u = rng.random()
                side = self.turnover(side) if u < 0.16 else self.foul_trip(side) if u < 0.30 else self.shot(side)
            self.clock = 0
            self.book()
            self.row("End Period", None, f"End of {'1st' if period == 1 else '2nd'} half")
        self.row("End Game", None, "End of Game")
        return self

    # -- the files
    def record(self):
        return {"id": self.gid, "sourceId": f"S{self.gid}", "homeTeam": self.name["home"], "awayTeam": self.name["away"],
                "homeTeamId": self.team_id["home"], "awayTeamId": self.team_id["away"], "homePoints": self.score["home"],
                "awayPoints": self.score["away"], "neutralSite": self.neutral, "season": 2026, "seasonType": "regular", "status": "final",
                "homePeriodPoints": self.team["home"]["by_period"], "awayPeriodPoints": self.team["away"]["by_period"], "conferenceGame": True,
                "startDate": f"2026-01-{1 + self.gid % 27:02d}T00:00:00.000Z", "attendance": 4000 + self.gid, "gameType": "STD",
                "homeSeed": None, "awaySeed": None, "venueId": 7}

    def _stats(self, side, possessions):
        t = self.team[side]
        return {"possessions": possessions, "assists": t["ast"], "steals": t["stl"], "blocks": t["blk"],
                "points": {"total": t["points"], "byPeriod": t["by_period"], "largestLead": t["largest_lead"], "fastBreak": t["fast_break"],
                           "inPaint": t["in_paint"], "offTurnovers": t["off_tov"]},
                "fieldGoals": {"made": t["fgm"], "attempted": t["fga"]}, "threePointFieldGoals": {"made": t["fg3m"], "attempted": t["fg3a"]},
                "freeThrows": {"made": t["ftm"], "attempted": t["fta"]}, "turnovers": {"total": t["tov"], "teamTotal": t["team_tov"]},
                "rebounds": {"offensive": t["oreb"], "defensive": t["dreb"]}, "fouls": {"total": t["pf"], "technical": 0, "flagrant": 0}}

    def team_box(self):
        poss = {s: self.team[s]["fga"] - self.team[s]["oreb"] + self.team[s]["tov"] + round(0.475 * self.team[s]["fta"]) for s in ("home", "away")}
        return {"gameId": self.gid, "teamId": self.team_id["home"], "opponentId": self.team_id["away"], "gameMinutes": 40,
                "teamStats": self._stats("home", poss["home"]), "opponentStats": self._stats("away", poss["away"])}

    def player_box(self, sides=("home", "away")):
        out = []
        for s in sides:
            players = []
            for p in self.roster[s]:
                x = self.player[s][p]
                players.append({"athleteId": p, "starter": p in self.roster[s][:5], "ejected": False, "minutes": round(self.seconds[s][p] / 60),
                                "points": x["points"], "turnovers": x["tov"], "fouls": x["pf"], "assists": x["ast"], "steals": x["stl"],
                                "blocks": x["blk"], "fieldGoals": {"made": x["fgm"], "attempted": x["fga"]},
                                "threePointFieldGoals": {"made": x["fg3m"], "attempted": x["fg3a"]},
                                "freeThrows": {"made": x["ftm"], "attempted": x["fta"]},
                                "rebounds": {"offensive": x["oreb"], "defensive": x["dreb"]}, "offensiveRating": None, "defensiveRating": None,
                                "usage": None, "gameScore": None})
            out.append({"gameId": self.gid, "teamId": self.team_id[s], "players": players})
        return out


def games(n=3, seed=20261204) -> list:
    """n made-up games between four made-up teams; the last one on a neutral floor."""
    pairs = [(11, 22), (33, 11), (22, 44), (44, 33), (11, 44)]
    return [Game(501 + i, seed + i, *pairs[i % len(pairs)], neutral=(i == n - 1)).play() for i in range(n)]


def write_private(root, made: list, player_box_sides=None) -> Path:
    """The made-up games as the files of a private folder: plays per game, one games file, the two box files.
    player_box_sides: {game id: sides whose players the official player box lists}; both sides when not given."""
    base = Path(root) / "data" / "licensed" / "cbbd" / DAY

    def write(path, obj):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj), encoding="utf-8")

    for g in made:
        write(base / "plays" / f"{g.gid}.json", g.rows)
    write(base / "02_games_all.json", [g.record() for g in made])
    write(base / "07_games_teams.json", [g.team_box() for g in made])
    sides = player_box_sides or {}
    write(base / "08_games_players.json", [r for g in made for r in g.player_box(sides.get(g.gid, ("home", "away")))])
    return Path(root)
