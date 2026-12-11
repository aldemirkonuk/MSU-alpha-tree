"""Metrics served by id on a lake of made-up games, against the generator's own box and the second computation."""
from __future__ import annotations

import copy
import math
from collections import Counter

import pytest

from msu_alpha.lake.bindings import Compiler
from msu_alpha.metrics import reference, registry, stages

from metrics_synth import ONE_SIDED


def one(session, mid, grain, keys, **kw):
    rows = session.metric(mid, grain, keys=keys, **kw)
    assert len(rows) == 1
    return rows[0]


def test_every_call_answers_with_a_status_and_a_null_value_is_never_ok(session):
    c = session.layer.c
    stat = Counter()
    for mid, grain, v in reference.all_calls(c):
        for a in session.metric(mid, grain, variant=v):
            stat[a["status"]] += 1
            assert a["status"] in ("ok", "below_min_n", "undefined", "no_data")
            assert (a["value"] is None) == (a["status"] in ("undefined", "no_data"))
            assert a["metric_id"] == mid and a["binding_hash"].startswith("qs-") and a["lineage_handle"].startswith("mv-")
    assert stat["ok"] > 5000 and sum(stat.values()) > 10000


def test_counting_and_simple_values_equal_the_generators_box(world, session):
    for gi in world.inputs:
        g = world.made[gi.source_game_id]
        for side, other in (("home", "away"), ("away", "home")):
            t, o, tid = g.team[side], g.team[other], g.team_id[side]
            k = {"game_id": gi.game_id, "team_id": tid}
            assert one(session, "M-DEF-025", "team_game", k)["value"] == t["stl"] + t["blk"]
            assert one(session, "M-FOUL-075", "team_game", k)["value"] == t["fta"] - o["fta"]
            assert one(session, "M-FOUL-007", "team_game", k)["value"] == t["pf"] - o["pf"]
            assert one(session, "M-SQ-024", "team_game", k)["value"] == t["in_paint"]
            assert one(session, "M-DEF-014", "team_game", k)["value"] == o["in_paint"]
            assert one(session, "M-DEF-015", "team_game", k, variant="fga")["value"] == o["fga"]
            assert one(session, "M-MKT-113", "team_game", k)["status"] == ("ok" if side == "home" and not g.neutral else "no_data")
            assert one(session, "M-PASS-003", "team_game", k)["value"] == pytest.approx(100 * t["ast"] / t["fgm"])
            assert one(session, "M-SHOOT-013", "team_game", k, parameters={"ts_fta_coefficient": 0.44})["value"] == pytest.approx(t["fga"] + 0.44 * t["fta"])
            assert one(session, "M-REB-009", "team_game", k)["value"] == pytest.approx(100 * (t["oreb"] + t["dreb"]) / (t["oreb"] + t["dreb"] + o["oreb"] + o["dreb"]))
            sc = t["fgm"] + (1 - (1 - t["ftm"] / t["fta"]) ** 2) * t["fta"] * 0.4
            assert one(session, "M-TEFF-040", "team_game", k)["value"] == pytest.approx(sc)
            assert one(session, "M-TRAT-047", "team_game", k)["value"] == t["points"] - o["points"]
            close = one(session, "M-SIT-012", "team_game", k, variant="wins", parameters={"k": 3})["value"]
            assert close == int(t["points"] > o["points"] and abs(t["points"] - o["points"]) <= 3)


def test_roster_values_follow_their_definitions(world, session):
    gi = world.inputs[0]
    g = world.made[gi.source_game_id]
    tid, k = g.team_id["home"], {"game_id": gi.game_id, "team_id": g.team_id["home"]}
    mins = [round(g.seconds["home"][p] / 60) for p in g.roster["home"]]
    assert one(session, "M-COACH-043", "team_game", k)["value"] == sum(1 for m in mins if m > 0)
    assert one(session, "M-COACH-044", "team_game", k)["value"] == pytest.approx(sum((m / 200) ** 2 for m in mins))
    assert one(session, "M-COACH-044", "team_game", k, variant="entropy")["value"] == pytest.approx(-sum((m / 200) * math.log2(m / 200) for m in mins if m > 0))
    tot = sum(mins)
    assert one(session, "M-PROF-048", "team_game", k)["value"] == pytest.approx(sum((m / tot) ** 2 for m in mins))
    pts = [g.player["home"][p]["points"] for p in g.roster["home"]]
    h = lambda xs: -sum((x / sum(xs)) * math.log2(x / sum(xs)) for x in xs if x > 0)                 # noqa: E731
    assert one(session, "M-PASS-083", "team_game", k, variant="point_balance")["value"] == pytest.approx(h(pts) / h(mins))
    bench = sum(g.player["home"][p]["points"] for p in g.roster["home"][5:])
    assert one(session, "M-COACH-042", "team_game", k)["value"] == bench
    p = g.roster["home"][0]
    assert one(session, "M-PROF-002", "player_game", {"game_id": gi.game_id, "team_id": tid, "player_id": p})["value"] == 1
    assert one(session, "M-FOUL-048", "player_game", {"game_id": gi.game_id, "team_id": tid, "player_id": p})["value"] == 0


def test_a_season_value_is_the_formula_of_the_season_sums(world, session):
    c = session.layer.c
    for mid in ("M-PASS-004", "M-TOV-007", "M-DEF-016", "M-FOUL-088", "M-TEFF-034"):
        for a in session.metric(mid, "team_season"):
            games = session.metric(mid, "team_game", keys={"team_id": a["keys"]["team_id"]})
            assert a["n_rows"] == len(games) and a["components"] == {k: sum(x["components"][k] for x in games) for k in a["components"]}
    assert c.spec("M-TEFF-053")["regrain"] == "none"
    with pytest.raises(Exception):
        session.metric("M-TEFF-053", "team_season")


def test_the_second_computation_agrees_on_every_served_row(session):
    r = reference.second(session)
    assert r["calls_without_a_second_formula"] == []
    assert r["metrics"] == 156 and r["n_rows"] > 10000
    assert r["mismatch"] == 0 and r["match"] == r["n_rows"] and r["largest_abs_diff"] < 1e-9
    assert r["games_compared"] == 4 and r["games_fully_equal"] == 4


def test_a_wrong_binding_is_caught_by_the_second_computation(world):
    b = copy.deepcopy(registry.load_bindings())
    b["M-DEF-120"]["variants"]["box_estimate"]["value"] = b["M-DEF-120"]["variants"]["box_estimate"]["value"].replace("0.2 *", "0.25 *")
    b["M-FOUL-089"]["value"] = b["M-FOUL-089"]["value"].replace("0.4", "0.44")
    b["M-PASS-004"]["value"] = b["M-PASS-004"]["value"].replace("0.44", "0.475")
    c = Compiler(b, registry.load(), views=stages.views())
    s = stages.open_session(world.lake, compiler=c)
    wrong = ("M-DEF-120", "M-FOUL-089", "M-PASS-004")
    r = reference.second(s, c, [x for x in reference.all_calls(c) if x[0] in wrong + ("M-DEF-025",)])
    s.close()
    assert all(r["per_metric"][m]["mismatch"] > 0 for m in wrong) and r["per_metric"]["M-DEF-025"]["mismatch"] == 0
    assert r["games_fully_equal"] == 0


def test_served_counts_equal_the_published_box_and_a_changed_published_value_is_caught(world, session):
    pub = reference.published(session, world.inputs)
    assert pub["counting_stats"]["rows"] > 500 and pub["counting_stats"]["equal"] == pub["counting_stats"]["rows"]
    assert pub["mismatches_by_cause"] == {} and pub["games_fully_equal"] == pub["games_compared"] == 4
    gi = world.inputs[1]
    src = gi.sources["team_box_ingest"]
    stats = src.file.rows[src.address[0]]["teamStats"]
    stats["assists"] += 1                                             # the held file now shows another number
    try:
        bad = reference.published(session, world.inputs)
        assert bad["per_binding"]["M-PASS-001 (team)"]["default"]["mismatch"] == 1 and bad["mismatches_by_cause"] == {"unknown": 1}
        assert bad["games_fully_equal"] == 3 and bad["_games_not_equal"] == [gi.game_id]
    finally:
        stats["assists"] -= 1


def test_the_fold_gives_the_box_of_a_made_up_game_and_differences_are_counted_per_binding(session, fold_session):
    r = reference.fold_vs_official(session, fold_session)
    assert r["cause"] == "box_vs_pbp" and r["equal"] + r["differ"] == r["rows_with_a_fold_value"] <= r["official_rows"]
    for mid in ("M-SHOOT-002", "M-SHOOT-016", "M-REB-001", "M-TOV-001", "M-PASS-001", "M-FOUL-001", "M-DEF-025", "M-FOUL-075"):
        row = r["per_binding"][f"{mid} (team)"]
        assert row["differ"] == 0 and row["equal"] == row["official_rows"] == 8, mid
    assert r["per_binding"]["M-PROF-004 (player)"]["differ"] > 0          # official minutes are whole, the fold's are not
    assert "M-SQ-024 (team)" not in r["per_binding"] or r["per_binding"]["M-SQ-024 (team)"]["rows_with_a_fold_value"] == 0


def test_a_fold_only_session_serves_no_official_column(world, fold_session):
    gi = world.inputs[0]
    k = {"game_id": gi.game_id, "team_id": world.made[gi.source_game_id].team_id["home"]}
    assert one(fold_session, "M-SQ-024", "team_game", k)["status"] == "no_data"
    assert one(fold_session, "M-COACH-042", "team_game", k)["status"] == "no_data"
    a = one(fold_session, "M-DEF-025", "team_game", k)
    assert a["status"] == "ok" and a["box_source"] == "pbp_fold"


def test_a_team_without_an_official_player_box_is_served_from_the_fold(world, session):
    gi = world.by_source[ONE_SIDED]
    g = world.made[ONE_SIDED]
    src = Counter()
    for a in session.metric("M-DEF-025", "player_game", keys={"game_id": gi.game_id}):
        src[(a["keys"]["team_id"], a["box_source"])] += 1
    assert src == Counter({(g.team_id["home"], "official"): 8, (g.team_id["away"], "pbp_fold"): len([p for p in g.roster["away"] if g.seconds["away"][p] or any(g.player["away"][p].values())])})
    away = {"game_id": gi.game_id, "team_id": g.team_id["away"]}
    assert one(session, "M-COACH-042", "team_game", away)["status"] == "no_data"      # no starter flag without the official player box
    assert one(session, "M-COACH-043", "team_game", away)["status"] == "ok"


def test_stored_reference_values_without_keys_are_compared_as_multisets(session):
    served = sorted(a["value"] for a in session.metric("M-SHOOT-011", "team_game") if a["value"] is not None)
    name = registry.load_bindings()["M-SHOOT-011"]["reference"]["l4"]
    checks = {name: [[round(v, 3), round(v, 1), True] for v in served]}
    r = reference.l4(session, checks)
    assert r["checks"] == 1 and r["l4_values"] == len(served) == 8 and r["l4_values_without_a_partner"] == 0
    checks[name][0][0] += 0.25                                        # a stored value no served value gives
    assert reference.l4(session, checks)["l4_values_without_a_partner"] == 1
    assert reference.l4(session, {})["checks"] == 0
