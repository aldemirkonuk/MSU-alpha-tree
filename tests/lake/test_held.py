"""The loader of held games (src/msu_alpha/lake/held.py), on a made-up private folder."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from msu_alpha.lake import held

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "tools" / "specgen" / "platform"


def plays(game_id, n=3):
    return [{"gameId": game_id, "sourceId": str(i), "period": 1, "secondsRemaining": 1200 - i} for i in range(n)]


def rec(game_id, home=70, away=60, **more):
    return {"id": game_id, "sourceId": f"4{game_id}", "homeTeam": "Alpha U", "awayTeam": "Beta St", "homeTeamId": 11,
            "awayTeamId": 22, "homePoints": home, "awayPoints": away, "season": 2026, **more}


def write(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")


@pytest.fixture
def root(tmp_path, monkeypatch):
    base = tmp_path / "data" / "licensed" / "cbbd"
    write(base / "2026-01-01" / "02_games_first.json", [rec(500), rec(700, None, None)])
    write(base / "2026-01-01" / "03_plays_game.json", plays(500))
    write(base / "2026-01-01" / "07_games_teams.json", [{"gameId": 500, "teamId": 11}])        # a box file: no record
    write(base / "2026-01-02" / "plays" / "700.json", plays(700))
    write(base / "2026-01-02" / "plays" / "600.json", plays(600))
    write(base / "2026-01-02" / "plays" / "500.json", plays(500, 4))                           # one more pull of 500
    write(base / "2026-01-02" / "plays" / "broken.json", [])                                   # no row: no game
    (base / "2026-01-02" / "plays" / "half.json").write_text('[{"gameId": 9', encoding="utf-8")  # still being written
    write(base / "2026-01-03" / "01_games_of_two_other_teams.json", [rec(700, 81, 79), rec(600, 55, 54)])
    monkeypatch.setenv(held.PRIVATE_ENV, str(tmp_path))
    return tmp_path


def test_codes_follow_the_order_of_the_files_and_a_later_file_is_one_more_pull(root):
    games = held.discover()
    assert [g.code for g in games] == ["P01", "P02", "P03"]
    assert [g.source_game_id for g in games] == [500, 600, 700]
    assert [len(g.pulls) for g in games] == [2, 1, 1]
    assert len(games[0].load_plays()) == 4 and len(games[0].load_plays(0)) == 3            # the latest pull by default
    assert [g.pull_folder for g in games] == ["2026-01-01", "2026-01-02", "2026-01-02"]
    assert held.discover(root) == games and held.discover(root / "nowhere") == []


def test_a_held_game_prints_as_its_code_only(root):
    g = held.discover()[0]
    assert repr(g) == str(g) == "HeldGame(P01)" and "500" not in repr(g) and "plays" not in repr(g)


def test_a_record_is_found_by_game_id_in_any_games_file_and_the_latest_wins(root):
    records = held.load_records()
    assert set(records) == {500, 600, 700}                       # the box file gives no record
    assert (records[700]["homePoints"], records[700]["awayPoints"]) == (81, 79)      # not the schedule row of the first pull
    assert held.is_final(records[700]) and not held.is_final(rec(1, None, None)) and not held.is_final(None)
    assert held.load_records(root / "nowhere") == {}


def test_forbidden_strings_are_the_ids_and_names_of_the_held_games(root):
    games, records = held.discover(), held.load_records()
    assert held.forbidden_strings(games, records) == {"Alpha U", "Beta St", "4500", "4600", "4700"}


def test_the_loader_names_no_programme():
    text = (ROOT / "src" / "msu_alpha" / "lake" / "held.py").read_text(encoding="utf-8").lower()
    assert "msu" not in text.replace("msu-alpha-3", "").replace("msu_alpha", "") and "michigan" not in text
    assert "games*" in held.GAMES_FILE_GLOB and "urllib" not in text and "requests" not in text


@pytest.mark.skipif(not (REFERENCE / "dplib.py").exists(), reason="the reference loader is no longer in the repo")
def test_codes_and_records_equal_the_reference_loader(root):
    sys.path.insert(0, str(REFERENCE))
    import dplib as D
    ref = D.discover_games()
    mine = held.discover()
    assert [(g.code, g.cbbd_game_id, g.pulls) for g in ref] == [(g.code, g.source_game_id, g.pulls) for g in mine]
    records = held.load_records()
    for g in ref:
        assert g.load_record(missing_ok=True) == records.get(g.cbbd_game_id)
