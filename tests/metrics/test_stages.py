"""The tables of slice E3 (src/msu_alpha/metrics/stages.py): rows from events, rows from the official files, the run."""
from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

from msu_alpha.lake import parquet
from msu_alpha.metrics import stages

ROOT = Path(__file__).resolve().parents[2]


def ev(n, period, sec, pt, side, hs, as_, scoring=False, value=0, players=(), shot=None, order=0):
    return {"event_id": f"ev-{n}", "period": period, "seconds_remaining": sec, "order_index": order, "play_type": pt, "side": side,
            "scoring_play": scoring, "score_value": value, "home_score": hs, "away_score": as_, "participant_ids": list(players), "shot": shot}


def test_event_rows_types_each_event_once_and_keeps_the_canonical_order():
    events = [
        ev(1, 1, 1180, "JumpShot", "home", 3, 0, True, 3, [2, 5], {"made": True, "range": "three_pointer", "assisted": True, "shooter_id": 2, "assisted_by_id": 5, "x": 10, "y": 20}),
        ev(2, 1, 1160, "LayUpShot", "away", 3, 0, False, 2, [11], None),
        ev(3, 1, 1158, "Defensive Rebound", "home", 3, 0, players=[3]),
        ev(4, 1, 1100, "PersonalFoul", "home", 3, 0, players=[3]),
        ev(5, 1, 1100, "MadeFreeThrow", "away", 3, 1, True, 1, [12], order=1),
        ev(6, 1, 1100, "MadeFreeThrow", "away", 3, 1, False, 1, [12], order=2),
        ev(7, 1, 1099, "Dead Ball Rebound", "away", 3, 1),
        ev(8, 1, 1080, "Lost Ball Turnover", "home", 3, 1, players=[2]),
        ev(9, 1, 1080, "Steal", "away", 3, 1, players=[14], order=1),
        ev(10, 1, 1060, "Lost Ball Turnover", "away", 3, 1),
        ev(11, 1, 1050, "OfficialTVTimeOut", None, 3, 1),
        ev(12, 1, 1040, "Technical Foul", "away", 3, 1),
        ev(13, 1, 1030, "Offensive Rebound", "home", 3, 1),
        ev(14, 1, 0, "End Period", None, 3, 1),
    ]
    out = stages.event_rows("G", list(reversed(events)))            # the order received does not matter
    assert {t: len(r) for t, r in out.items()} == {"score_events": 2, "shots": 2, "free_throws": 2, "rebounds": 3, "fouls": 2,
                                                   "turnovers": 2, "timeouts": 1}
    s3, s2 = out["shots"]
    assert (s3["shooter_id"], s3["made"], s3["value_attempted"], s3["assisted_official"], s3["assister_id"], s3["loc_x"]) == (2, True, 3, True, 5, 10.0)
    assert (s2["shooter_id"], s2["made"], s2["value_attempted"], s2["assisted_official"], s2["shot_range"]) == (11, False, 2, False, None)
    assert [(r["side"], r["delta_points"], r["score_home_after"], r["score_away_after"], r["event_kind"], r["scorer_player_id"]) for r in out["score_events"]] == [
        ("home", 3, 3, 0, "field_goal", 2), ("away", 1, 3, 1, "free_throw", 12)]
    assert [r["made"] for r in out["free_throws"]] == [True, False]
    assert [(r["off_def"], r["is_team_rebound"], r["is_dead_ball_rebound"]) for r in out["rebounds"]] == [("def", False, False), (None, True, True), ("off", True, False)]
    assert [(r["fouler_id"], r["foul_type"]) for r in out["fouls"]] == [(3, "personal"), (None, "technical")]
    live, team = out["turnovers"]
    assert (live["live_ball"], live["stealer_id"], live["is_team_turnover"]) == (True, 14, False)
    assert (team["live_ball"], team["stealer_id"], team["is_team_turnover"]) == (False, None, True)
    assert out["timeouts"][0]["side"] is None
    for rows in out.values():
        assert [r["seq"] for r in rows] == sorted(r["seq"] for r in rows) and len({r["event_id"] for r in rows}) == len(rows)


def test_the_official_rows_keep_numbers_and_take_over_no_name():
    t = {"teamId": 11, "opponentId": 22, "teamStats": {"points": {"fastBreak": 8, "inPaint": 30, "offTurnovers": 12, "byPeriod": [30, 31]}},
         "opponentStats": {"points": {"fastBreak": 2, "inPaint": 22, "offTurnovers": 9, "byPeriod": [25, 20]}}}
    rows = stages.derive_x("team_box_x_ingest", [t], [0], "G")
    assert [(r["team_id"], r["fast_break_points"], r["points_in_paint"], r["points_off_turnovers"]) for r in rows] == [(11, 8, 30, 12), (22, 2, 22, 9)]
    p = {"teamId": 11, "players": [{"athleteId": 5, "name": "A Name", "ejected": True, "offensiveRating": 101, "defensiveRating": 95.5, "usage": 21.0, "gameScore": 9.9}]}
    row = stages.derive_x("player_box_x_ingest", [p], [0], "G")[0]
    assert row == {"game_id": "G", "team_id": 11, "player_id": 5, "source": "cbbd", "ejected": True, "ortg_source": 101.0, "drtg_source": 95.5,
                   "usage_source": 21.0, "game_score_source": 9.9}
    g = stages.derive_x("games_x_ingest", [{"attendance": 9000, "gameType": "STD", "homeSeed": 1, "awaySeed": None, "venueId": 3, "venue": "A Hall", "homeTeam": "A U"}], [0], "G")[0]
    assert g == {"game_id": "G", "attendance": 9000, "game_type": "STD", "home_seed": 1, "away_seed": None, "venue_id": 3}


def test_the_tables_are_in_the_writers_list_and_the_stage_graph_has_one_writer_per_table():
    from msu_alpha.lake import stages as lake_stages

    for name, spec in stages.TABLES_X.items():
        assert parquet.TABLES[name] is spec and spec["stage"] in stages.STAGES_X
    assert lake_stages.graph_problems(stages.ALL_STAGES) == {"stages": 15, "tables_written": 24, "cycles": 0, "tables_with_two_writers": 0,
                                                              "reads_without_writer_or_source": 0,
                                                              "tables_whose_writer_differs_from_the_writer_table": 0}


def test_a_built_game_holds_every_table_and_a_second_run_writes_nothing(world):
    assert all("error" not in v for v in world.built.values()) and all("error" not in v for v in world.built_x.values())
    assert all(set(v.values()) == {"ok"} for v in world.built_x.values())
    for gi in world.inputs:
        for t in stages.TABLES_X:
            key = world.lake.current(t, gi.game_id)
            assert key and world.lake.manifest(t, key)["n_rows"] == len(world.lake.read_partition(t, key, gi.game_id))
    before, pointers = world.runner.files_written, {gi.code: {t: world.lake.pointer_lines(t, gi.game_id) for t in stages.TABLES_X} for gi in world.inputs}
    again = world.runner.build_all_x(world.inputs)
    assert all(set(v.values()) == {"skipped_cached"} for v in again.values())
    assert world.runner.files_written == before
    assert pointers == {gi.code: {t: world.lake.pointer_lines(t, gi.game_id) for t in stages.TABLES_X} for gi in world.inputs}


def test_the_event_tables_of_a_built_game_agree_with_the_generators_own_count(world):
    for gi in world.inputs:
        g = world.made[gi.source_game_id]
        rows = {t: world.lake.read_partition(t, world.lake.current(t, gi.game_id), gi.game_id) for t in stages.EVENT_TABLES}
        for side in ("home", "away"):
            t = g.team[side]
            shots = [r for r in rows["shots"] if r["side"] == side]
            assert (len(shots), sum(r["made"] for r in shots), sum(r["value_attempted"] == 3 for r in shots)) == (t["fga"], t["fgm"], t["fg3a"])
            assert sum(r["assisted_official"] for r in shots) == t["ast"]
            ft = [r for r in rows["free_throws"] if r["side"] == side]
            assert (len(ft), sum(r["made"] for r in ft)) == (t["fta"], t["ftm"])
            assert Counter(r["off_def"] for r in rows["rebounds"] if r["side"] == side) == Counter({k: v for k, v in (("off", t["oreb"]), ("def", t["dreb"])) if v})
            assert len([r for r in rows["fouls"] if r["side"] == side]) == t["pf"]
            other = "away" if side == "home" else "home"
            tov = [r for r in rows["turnovers"] if r["side"] == side]
            assert (len(tov), sum(r["live_ball"] for r in tov)) == (t["tov"], g.team[other]["stl"])
            assert sum(r["delta_points"] for r in rows["score_events"] if r["side"] == side) == t["points"]
        last = rows["score_events"][-1]
        assert (last["score_home_after"], last["score_away_after"]) == (g.score["home"], g.score["away"])


def test_src_never_imports_from_tools_or_tests():
    for f in (ROOT / "src" / "msu_alpha" / "metrics").glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not any(n.split(".")[0] in ("tools", "tests", "specgen", "synth") for n in names), f.name
