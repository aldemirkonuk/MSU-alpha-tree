"""Made-up players and games for the stream G tests. Nothing here comes from the private data."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

FOCUS = 900          # made-up team ids
OTHER = 901
THIRD = 902


def shot(game, row_id, team, shooter, name, play_type, text, made, value, rng, x=None, y=None, assisted=False,
         season=2031, clock=600):
    return {
        "gameId": game, "id": row_id, "season": season, "teamId": team, "period": 1, "secondsRemaining": clock,
        "playType": play_type, "playText": text, "scoreValue": value, "scoringPlay": made, "shootingPlay": True,
        "participants": [{"id": shooter, "name": name}],
        "shotInfo": {"shooter": {"id": shooter, "name": name}, "made": made, "range": rng, "assisted": assisted,
                     "assistedBy": None, "location": None if x is None else {"x": x, "y": y}},
        "onFloor": [],
    }


def game_one():
    """Long text form. Player 1 (focus team) takes one of each; player 2 is the opponent."""
    g, n = 5001, "Ada Example"
    return [
        shot(g, 1, FOCUS, 1, n, "JumpShot", f"{n} makes 24-foot three point jumper (Bo Sample assists)", True, 3, "three_pointer", 52, 250 - 235, True),
        shot(g, 2, FOCUS, 1, n, "JumpShot", f"{n} misses 15-foot pullup jump shot", False, 2, "jumper", 202, 250),
        shot(g, 3, FOCUS, 1, n, "JumpShot", f"{n} makes 9-foot floating jump shot", True, 2, "jumper", 140, 250),
        shot(g, 4, FOCUS, 1, n, "LayUpShot", f"{n} makes driving layup", True, 2, "rim", 60, 255),
        shot(g, 5, FOCUS, 1, n, "DunkShot", f"{n} makes 1-foot alley oop dunk (Bo Sample assists)", True, 2, "rim", 55, 250, True),
        shot(g, 6, FOCUS, 1, n, "TipShot", f"{n} misses 2-foot tip in layup", False, 2, "rim", 58, 245),
        shot(g, 7, FOCUS, 1, n, "MadeFreeThrow", f"{n} makes free throw 1 of 2", True, 1, "free_throw"),
        shot(g, 8, FOCUS, 1, n, "MadeFreeThrow", f"{n} misses free throw 2 of 2", False, 1, "free_throw"),
        shot(g, 9, OTHER, 2, "Cy Madeup", "JumpShot", "Cy Madeup misses 26-foot three point step back jumpshot", False, 3, "three_pointer", 940 - 310, 250),
        shot(g, 10, OTHER, 2, "Cy Madeup", "JumpShot", "Cy Madeup makes 8-foot hook shot", True, 2, "jumper", 940 - 130, 250),
        {"gameId": g, "id": 11, "season": 2031, "teamId": OTHER, "playType": "Defensive Rebound", "playText": "Cy Madeup defensive rebound"},
    ]


def game_two():
    """Short text form; one shot without a location and one without a shooter id."""
    g, n = 5002, "Ada Example"
    return [
        shot(g, 1, FOCUS, 1, n, "JumpShot", f"{n} made Three Point Jumper. Assisted by Bo Sample.", True, 3, "three_pointer", 300, 250, True),
        shot(g, 2, FOCUS, 1, n, "JumpShot", f"{n} missed Jumper.", False, 2, "jumper"),
        shot(g, 3, FOCUS, 1, n, "LayUpShot", f"{n} made Layup.", True, 2, "rim", 60, 250),
        shot(g, 4, THIRD, 3, "Di Invented", "DunkShot", "Di Invented made Dunk.", True, 2, "rim", 940 - 55, 250),
        shot(g, 5, THIRD, None, "Él Ünknown", "TipShot", "Él Ünknown missed Two Point Tip Shot.", False, 2, "rim", 940 - 60, 250),
    ]


def game_one_sided():
    """A game whose feed puts every row on one team: its rows count as shots, but name no team."""
    g = 5003
    return [
        shot(g, 1, OTHER, 1, "Ada Example", "LayUpShot", "Ada Example makes layup", True, 2, "rim", 60, 250),
        shot(g, 2, OTHER, 4, "Fi Fictional", "LayUpShot", "Fi Fictional misses layup", False, 2, "rim", 940 - 60, 250),
    ]


ROSTER = [{"teamId": FOCUS, "teamSourceId": "9", "team": "Michigan State", "conference": "Made Up", "season": 2031, "players": [
    {"id": 1, "sourceId": "7000001", "name": "Ada Example", "firstName": "Ada", "lastName": "Example", "jersey": "0",
     "position": "Guard", "height": 74, "weight": 190, "hometown": {"city": "Nowhere"}, "dateOfBirth": "2010-01-01",
     "startSeason": 2030, "endSeason": 2031},
    {"id": 5, "sourceId": "7000005", "name": "Gil Benchman", "jersey": "00", "position": "Center", "height": 84, "weight": 250,
     "hometown": {"city": "Elsewhere"}, "dateOfBirth": None, "startSeason": 2031, "endSeason": 2031},
]}]


@pytest.fixture()
def private_root(tmp_path, monkeypatch):
    """A made-up private folder: three games in two pull folders, a roster file, an official page and two facts."""
    root = tmp_path / "private"
    cbbd = root / "data" / "licensed" / "cbbd"
    (cbbd / "2031-01-01" / "plays").mkdir(parents=True)
    (cbbd / "2031-02-01" / "plays").mkdir(parents=True)
    (cbbd / "2031-01-01" / "plays" / "5001.json").write_text(json.dumps(game_one()))
    (cbbd / "2031-01-01" / "09_roster_2031.json").write_text(json.dumps(ROSTER))
    (cbbd / "2031-02-01" / "plays" / "5002.json").write_text(json.dumps(game_two()))
    (cbbd / "2031-02-01" / "plays" / "5003.json").write_text(json.dumps(game_one_sided()))
    prof = root / "data" / "profiles"
    prof.mkdir(parents=True)
    (prof / "official_rosters.json").write_text(json.dumps({"rosters": [{
        "season": 2031, "url": "https://example.test/roster/2030-31", "read_date": "2031-03-01", "page_date": None,
        "players": [{"jersey": "0", "name": "Ada Example", "position": "G", "class": "R-So.", "height": "6' 2''", "weight": "190 lbs"},
                    {"jersey": "00", "name": "Gil Benchman", "position": "C", "class": "Fr.", "height": "7' 2''", "weight": "250 lbs"}]}]}))
    (prof / "published_facts.json").write_text(json.dumps({"facts": [
        {"player": "Ada Example", "field": "wingspan_cm", "value": 193.0, "stated_as": "6-4", "source_class": "official_measurement",
         "url": "https://example.test/combine", "source_date": "2031-02-10", "read_date": "2031-03-01",
         "wording": "Example measured a 6-4 wingspan.", "grade": "official"},
        {"player": "Ada Example", "field": "shooting_hand", "value": "left", "source_class": "school_release",
         "url": "https://example.test/bio", "source_date": "2030-11-01", "read_date": "2031-03-01",
         "wording": "The left-handed guard led the team.", "grade": "school_stated"}]}))
    monkeypatch.setenv("MSU_ALPHA_PRIVATE", str(root))
    return root
