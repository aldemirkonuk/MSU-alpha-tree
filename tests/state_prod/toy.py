"""Hand-built games for the tests: made-up teams and players, in the row shape of the source's play-by-play."""
from __future__ import annotations

import copy
import random

HOME_NAME, AWAY_NAME, HOME_ID, AWAY_ID = "Alpha U", "Beta St", 11, 22
H = [{"id": i, "name": f"h{i}", "team": HOME_NAME} for i in range(1, 7)]
A = [{"id": i, "name": f"a{i}", "team": AWAY_NAME} for i in range(11, 17)]
START = H[:5] + A[:5]
AFTER_SUB = H[1:6] + A[:5]                  # h1 out, h6 in


def row(n, period, sec, pt, side, text, hs, as_, scoring=False, value=0, players=(), on=None):
    """One play row in the source's shape. n is the source's own play id inside the made-up game."""
    return {"id": 5000 + n, "sourceId": str(1000 + n), "gameId": 1, "period": period, "secondsRemaining": sec,
            "clock": f"{sec // 60}:{sec % 60:02d}", "playType": pt, "isHomeTeam": {"home": True, "away": False}.get(side),
            "team": {"home": HOME_NAME, "away": AWAY_NAME}.get(side), "teamId": {"home": HOME_ID, "away": AWAY_ID}.get(side),
            "opponent": {"home": AWAY_NAME, "away": HOME_NAME}.get(side),
            "opponentId": {"home": AWAY_ID, "away": HOME_ID}.get(side),
            "playText": text, "homeScore": hs, "awayScore": as_, "scoringPlay": scoring, "scoreValue": value,
            "participants": [{"id": p, "name": f"player {p}"} for p in players],
            "onFloor": copy.deepcopy(on if on is not None else START), "wallclock": None}


def record(home=9, away=4, neutral=False):
    return {"id": 1, "sourceId": "G1", "homeTeam": HOME_NAME, "awayTeam": AWAY_NAME, "homeTeamId": HOME_ID,
            "awayTeamId": AWAY_ID, "homePoints": home, "awayPoints": away, "neutralSite": neutral}


def clean_game():
    """Two halves, 9-4, no break of any kind: tip, shots, rebounds, a two-shot foul, a steal, a timeout with a
    substitution, a dead-ball turnover, a tip-in."""
    s = AFTER_SUB
    return [
        row(1, 1, 1200, "Jumpball", None, "Start game", 0, 0),
        row(2, 1, 1199, "Jumpball", "home", "Jump Ball won by Alpha U", 0, 0),
        row(3, 1, 1180, "JumpShot", "home", "h2 makes three point jumper", 3, 0, True, 3, [2]),
        row(4, 1, 1160, "LayUpShot", "away", "a11 misses layup", 3, 0, False, 2, [11]),
        row(5, 1, 1158, "Defensive Rebound", "home", "h3 Defensive Rebound.", 3, 0, players=[3]),
        row(6, 1, 1140, "JumpShot", "home", "h2 misses jumper", 3, 0, False, 2, [2]),
        row(7, 1, 1138, "Defensive Rebound", "away", "a13 Defensive Rebound.", 3, 0, players=[13]),
        row(8, 1, 1100, "PersonalFoul", "home", "Foul on h3.", 3, 0, players=[3]),
        row(9, 1, 1100, "MadeFreeThrow", "away", "a12 makes free throw 1 of 2", 3, 1, True, 1, [12]),
        row(10, 1, 1100, "MadeFreeThrow", "away", "a12 makes free throw 2 of 2", 3, 2, True, 1, [12]),
        row(11, 1, 1080, "Lost Ball Turnover", "home", "h2 bad pass turnover", 3, 2, players=[2]),
        row(12, 1, 1080, "Steal", "away", "a14 Steal.", 3, 2, players=[14]),
        row(13, 1, 1070, "DunkShot", "away", "a14 makes dunk", 3, 4, True, 2, [14]),
        row(14, 1, 1060, "ShortTimeOut", "home", "Alpha U Timeout", 3, 4),
        row(15, 1, 1060, "Substitution", "home", "h1 subbing out for Alpha U", 3, 4, players=[1]),
        row(16, 1, 1060, "Substitution", "home", "h6 subbing in for Alpha U", 3, 4, players=[6]),
        row(17, 1, 1040, "JumpShot", "home", "h6 makes jumper", 5, 4, True, 2, [6], on=s),
        row(18, 1, 0, "End Period", None, "End of 1st half", 5, 4, on=s),
        row(19, 2, 1180, "JumpShot", "away", "a11 misses jumper", 5, 4, False, 2, [11], on=s),
        row(20, 2, 1178, "Defensive Rebound", "home", "h3 Defensive Rebound.", 5, 4, players=[3], on=s),
        row(21, 2, 1170, "LayUpShot", "home", "h3 makes layup", 7, 4, True, 2, [3], on=s),
        row(22, 2, 1150, "Lost Ball Turnover", "away", "a12 traveling turnover", 7, 4, players=[12], on=s),
        row(23, 2, 1130, "JumpShot", "home", "h4 misses jumper", 7, 4, False, 2, [4], on=s),
        row(24, 2, 1128, "Offensive Rebound", "home", "h5 Offensive Rebound.", 7, 4, players=[5], on=s),
        row(25, 2, 1127, "TipShot", "home", "h5 makes tip in", 9, 4, True, 2, [5], on=s),
        row(26, 2, 0, "End Period", None, "End of 2nd half", 9, 4, on=s),
        row(27, 2, 0, "End Game", None, "End of Game", 9, 4, on=s),
    ]


def by_n(plays, n):
    return next(r for r in plays if r["sourceId"] == str(1000 + n))


def gap_game():
    """The clean game without the rebound row 7: the away side shoots free throws and scores without the ball."""
    return [r for r in clean_game() if r["sourceId"] != "1007"]


def split_trip_game():
    """The two free throws one second after their foul."""
    plays = clean_game()
    for n in (9, 10):
        by_n(plays, n)["secondsRemaining"] = 1099
    return plays


def no_number_game():
    """A pull that words a free throw without 'k of n'."""
    plays = clean_game()
    for n in (9, 10):
        by_n(plays, n)["playText"] = "a12 made Free Throw."
    return plays


def timeout_after_subs_game():
    """Live ball when the instant starts, and the timeout listed after the substitutions it allowed.
    -> (plays, record)"""
    plays = clean_game()
    by_n(plays, 11)["secondsRemaining"] = by_n(plays, 12)["secondsRemaining"] = 1065
    by_n(plays, 13).update(playType="Steal", scoringPlay=False, scoreValue=0, homeScore=3, awayScore=2,
                           playText="a14 Steal.")
    for r in plays[plays.index(by_n(plays, 13)) + 1:]:
        r["awayScore"] -= 2
    i = plays.index(by_n(plays, 14))
    plays[i:i + 3] = [row(14, 1, 1060, "Substitution", "home", "h1 subbing out for Alpha U", 3, 2, players=[1]),
                      row(15, 1, 1060, "Substitution", "home", "h6 subbing in for Alpha U", 3, 2, players=[6]),
                      row(16, 1, 1060, "ShortTimeOut", "home", "Alpha U Timeout", 3, 2)]
    plays.sort(key=lambda r: (r["period"], -r["secondsRemaining"]))        # stable: the listing order inside a second stays
    return plays, record(9, 2)


def extra_period_game():
    """The clean game with an extra period in which a basket falls before any possession is open. -> (plays, record)"""
    s = AFTER_SUB
    plays = [r for r in clean_game() if r["sourceId"] != "1027"]
    plays += [row(28, 3, 280, "LayUpShot", "home", "h3 makes layup", 11, 4, True, 2, [3], on=s),
              row(29, 3, 0, "End Period", None, "End of 1st overtime", 11, 4, on=s),
              row(30, 3, 0, "End Game", None, "End of Game", 11, 4, on=s)]
    return plays, record(11, 4)


def opening_game():
    """The first shot of the second half by the side the arrow does not give the ball to."""
    plays = clean_game()
    by_n(plays, 19).update(isHomeTeam=True, team=HOME_NAME, teamId=HOME_ID, playText="h4 misses jumper",
                           participants=[{"id": 4, "name": "player 4"}])
    by_n(plays, 20).update(isHomeTeam=False, team=AWAY_NAME, teamId=AWAY_ID, playText="a13 Defensive Rebound.",
                           participants=[{"id": 13, "name": "player 13"}])
    return plays


def one_sided_game():
    """Every row that has a side is credited to the away side."""
    plays = clean_game()
    for r in plays:
        if r["isHomeTeam"] is not None:
            r["isHomeTeam"], r["team"], r["teamId"] = False, AWAY_NAME, AWAY_ID
    return plays


def to_home(r):
    r.update(isHomeTeam=True, team=HOME_NAME, teamId=HOME_ID, opponent=AWAY_NAME, opponentId=AWAY_ID)


def shuffle_inside_seconds(plays, seed):
    """The same rows, in another order inside every clock reading. The clock readings keep their order."""
    rng = random.Random(seed)
    out, i = [], 0
    while i < len(plays):
        j = i
        while j < len(plays) and (plays[j]["period"], plays[j]["secondsRemaining"]) == (
                plays[i]["period"], plays[i]["secondsRemaining"]):
            j += 1
        grp = plays[i:j]
        rng.shuffle(grp)
        out.extend(grp)
        i = j
    return out


def variants():
    """name -> (plays, record): every hand-built game of the tests."""
    out = {"clean": (clean_game(), record()), "gap": (gap_game(), record()), "split_trip": (split_trip_game(), record()),
           "no_number": (no_number_game(), record()), "opening": (opening_game(), record()),
           "one_sided": (one_sided_game(), record()), "not_final": (clean_game(), record(0, 0)),
           "neutral_site": (clean_game(), record(neutral=True)),
           "first_half_only": ([r for r in clean_game() if r["period"] == 1], record(5, 4)),
           "second_half_only": ([r for r in clean_game() if r["period"] != 1], record())}
    out["timeout_after_subs"] = timeout_after_subs_game()
    out["extra_period"] = extra_period_game()
    wrong_credit = clean_game()
    to_home(by_n(wrong_credit, 13))
    out["wrong_credit"] = (wrong_credit, record())
    no_floor = clean_game()
    for r in no_floor:
        r["onFloor"] = []
    out["no_floor"] = (no_floor, record())
    nine = clean_game()
    nine[0]["onFloor"] = nine[0]["onFloor"][1:]
    out["nine_on_the_first_row"] = (nine, record())
    unknown = clean_game()
    for r in unknown:
        for p in r["onFloor"]:
            if p["team"] == AWAY_NAME:
                p["team"] = "Beta State University"         # a label no row of the pull carries
    out["unknown_floor_label"] = (unknown, record())
    mystery = clean_game()
    by_n(mystery, 22)["playType"] = "Mystery Event"
    out["untyped_play_type"] = (mystery, record())
    return out
