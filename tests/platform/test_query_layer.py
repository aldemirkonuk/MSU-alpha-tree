"""Item 2 of the data-platform pack (one SQL query layer by metric id): tools/specgen/platform/query_layer.py.

Everything above the last section runs without private data. The lake holds two hand-built games with made-up
teams, players and text (the game of test_pbp_versions.py, and its mirror with one shot removed). The first game
has a made-up official box; the second is served from the fold alone. The last section is a smoke test on held
games and is skipped when the private play-by-play is absent.
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "platform"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import dplib  # noqa: E402
import fold_all as F  # noqa: E402
import pbp_versions as V  # noqa: E402
import query_layer as Q  # noqa: E402
import test_pbp_versions as T  # noqa: E402  (the hand-built game: row shape, 27 rows, 9-4)

RESULT = ROOT / "results" / "platform_test" / "query_layer.json"
PACK = dplib.load_pack()
QL = PACK["query_layer"]
ACC = QL["acceptance"]
HOME, AWAY = T.HOME_ID, T.AWAY_ID
T0, T1 = "2030-01-02T03:04:05.000000Z", "2030-01-09T03:04:05.000000Z"
BOX0 = dict.fromkeys(Q.BOX_STATS, 0)


def _official_team(game_id):
    """A made-up official box of game G1. It differs from the play-by-play in one number: 3 assists, not 2."""
    home = dict(BOX0, game_id=game_id, team_id=HOME, source="made up", points=9, fgm=4, fga=6, fg3m=1, fg3a=1, oreb=1, dreb=2, ast=3, tov=1, pf=1,
                team_tov=0, tech_fouls=0, flagrant_fouls=0, largest_lead=5, game_minutes=40, possessions_source=7)
    away = dict(BOX0, game_id=game_id, team_id=AWAY, source="made up", points=4, fgm=1, fga=3, ftm=2, fta=2, dreb=1, stl=1, tov=1,
                team_tov=0, tech_fouls=0, flagrant_fouls=0, largest_lead=1, game_minutes=40, possessions_source=7)
    return [home, away]


def _official_players(game_id):
    def p(pid, minutes, **kw):
        return dict(BOX0, game_id=game_id, team_id=HOME, player_id=pid, source="made up", minutes=minutes, starter=pid != 6, **kw)
    return [p(1, 2), p(2, 40, points=3, fgm=1, fga=2, fg3m=1, fg3a=1, tov=1, ast=2), p(3, 40, points=2, fgm=1, fga=1, dreb=2, pf=1),
            p(4, 40, fga=1, ast=1), p(5, 40, points=2, fgm=1, fga=1, oreb=1), p(6, 38, points=2, fgm=1, fga=1)]


def make_inputs():
    g1 = dict(T.GAME)
    body1 = T.body(T.clean_game())
    gm, pm = F.mirror_input(T.GAME, T.clean_game())
    g2 = dict(gm, game_id="G2")
    body2 = V.synthetic("T02", "remove_made_shot", 0, T.body(pm))[0]
    rows2 = json.loads(body2)
    g2["home_score"], g2["away_score"] = rows2[-1]["homeScore"], rows2[-1]["awayScore"]
    rec = lambda tip: {"season": 2030, "seasonType": "regular", "status": "final", "startDate": tip, "homePeriodPoints": [1, 1]}     # noqa: E731
    a = Q.GameInput("T01", g1, Q.games_row(g1, rec("2030-01-01T00:00:00.000Z")), body1, T0, {"etag": 'W/"1-x"'}, 200, record_fetched=T0,
                    team_box=_official_team("G1"), player_box=_official_players("G1"), box_fetched=T0)
    b = Q.GameInput("T02", g2, Q.games_row(g2, rec("2030-01-08T00:00:00.000Z")), body2, T1, {"etag": 'W/"2-x"'}, 200, record_fetched=T1)
    return [a, b]


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    d = tmp_path_factory.mktemp("private")
    mp.setenv(dplib.PRIVATE_ENV, str(d))
    yield d
    mp.undo()


@pytest.fixture(scope="module")
def inputs(root):
    return make_inputs()


@pytest.fixture(scope="module")
def lake(root, inputs):
    return Q.build_lake(root / "lake", inputs)


@pytest.fixture(scope="module")
def session(lake):
    return Q.Session(lake)


@pytest.fixture(scope="module")
def compiler():
    return Q.Compiler()


@pytest.fixture(scope="module")
def layer(session, compiler):
    return Q.Layer(session, compiler)


def one(layer, mid, grain, **kw):
    rows = layer.metric(mid, grain, **kw)
    assert len(rows) == 1, rows
    return rows[0]


# --------------------------------------------------------------------------------------------- the value expression
def test_a_value_expression_is_read_with_the_usual_precedence():
    assert Q.parse_value("a + b * c") == ("+", ("comp", "a"), ("*", ("comp", "b"), ("comp", "c")))
    assert Q.parse_value("(a + b) / c") == ("/", ("+", ("comp", "a"), ("comp", "b")), ("comp", "c"))
    assert Q.parse_value('m("M-TEFF-018") - 0.5 * $k') == ("-", ("ref", "M-TEFF-018"), ("*", ("num", "0.5"), ("param", "k")))
    assert Q.parse_value("-a") == ("neg", ("comp", "a"))


@pytest.mark.parametrize("text", ["a +", "(a + b", "a ? b", "a b"])
def test_a_broken_value_expression_is_refused(text):
    with pytest.raises(Q.BindingError):
        Q.parse_value(text)


# ------------------------------------------------------------------------------------------------- the compiler
def test_every_division_is_compiled_with_a_cast_and_a_zero_guard(compiler):
    q = compiler.compile("M-SHOOT-011", "team_game")
    assert "(CAST((c_fgm + (0.5 * c_fg3m)) AS DOUBLE) / NULLIF(c_fga, 0))" in q["sql"]
    assert not Q.dialect_problems(q["sql"])


def test_one_text_per_metric_grain_and_variant_whatever_the_call(compiler, layer):
    a = layer.metric("M-SHOOT-011", "team_game")
    b = layer.metric("M-SHOOT-011", "team_game", keys={"game_id": "G1", "team_id": HOME}, filters={"site": "home"})
    assert {r["binding_hash"] for r in a} == {r["binding_hash"] for r in b} == {compiler.compile("M-SHOOT-011", "team_game")["binding_hash"]}
    assert compiler.compile("M-SHOOT-011", "team_season")["binding_hash"] != compiler.compile("M-SHOOT-011", "team_game")["binding_hash"]
    assert compiler.compile("M-TEFF-018", "team_game", "counted")["binding_hash"] != compiler.compile("M-TEFF-018", "team_game", "source_possessions")["binding_hash"]


def test_a_binding_on_two_grain_views_reads_the_view_of_the_grain_asked(compiler):
    assert compiler.compile("M-SHOOT-011", "team_season")["view"] == "v_team_game"
    assert compiler.compile("M-SHOOT-011", "player_season")["view"] == "v_player_game"
    with pytest.raises(Q.CallError):
        compiler.compile("M-PROF-013", "team_game")


def test_a_reference_to_another_metric_takes_its_components_and_its_scale(compiler):
    q = compiler.compile("M-TEFF-020", "team_game")
    assert {"points", "poss", "opp_points", "opp_poss", "poss_both"} == set(q["components"])
    assert q["sql"].count("100 *") == 2


def _bad(compiler, **change):
    b = copy.deepcopy(compiler.bindings)
    b["M-SHOOT-011"].update(change)
    return Q.Compiler(b, compiler.reg)


def test_bindings_that_cannot_be_compiled_are_refused(compiler):
    with pytest.raises(Q.BindingError):                 # a division inside a component is not guarded
        _bad(compiler, components={"fgm": ["sum", "fgm / fga"], "fg3m": ["sum", "fg3m"], "fga": ["sum", "fga"]}).compile("M-SHOOT-011", "team_game")
    with pytest.raises(Q.BindingError):                 # a column the grain view does not have
        _bad(compiler, components={"fgm": ["sum", "made_shots"], "fg3m": ["sum", "fg3m"], "fga": ["sum", "fga"]}).compile("M-SHOOT-011", "team_game")
    with pytest.raises(Q.BindingError):                 # the value names something that is no component
        _bad(compiler, value="fgm / attempts").compile("M-SHOOT-011", "team_game")
    with pytest.raises(Q.BindingError):                 # a reference across grain views
        _bad(compiler, value='m("M-PROF-013")').compile("M-SHOOT-011", "team_game")
    with pytest.raises(Q.BindingError):                 # a metric that refers to itself
        _bad(compiler, value='m("M-SHOOT-011")').compile("M-SHOOT-011", "team_game")
    with pytest.raises(Q.BindingError):                 # an aggregation outside the list
        _bad(compiler, components={"fgm": ["median", "fgm"], "fg3m": ["sum", "fg3m"], "fga": ["sum", "fga"]}).compile("M-SHOOT-011", "team_game")


# ------------------------------------------------------------------------------------- the SQL text and the dialect
@pytest.mark.parametrize("sql,what", [
    ("SELECT a::INT FROM t", "cast"), ("SELECT GREATEST(a, b) FROM t", "GREATEST"), ("SELECT a / b FROM t", "division"),
    ("SELECT * FROM t", "SELECT *"), ("SELECT a FROM t QUALIFY x = 1", "QUALIFY"), ("SELECT l[1] FROM t", "list"),
    ("SELECT a // b FROM t", "integer division"), ('SELECT "a" FROM t', "double-quoted"),
])
def test_the_dialect_check_finds_what_the_two_engines_do_not_share(sql, what):
    assert Q.dialect_problems(sql), what


def test_every_sql_text_of_the_repo_and_every_compiled_text_is_inside_the_shared_dialect(compiler):
    texts = [v["sql"] for v in Q.sql_views()] + [m["sql"] for m in Q.sql_macros().values()]
    texts += [compiler.compile(m, g, v)["sql"] for m, g, v in Q.all_calls(compiler)]
    assert len(texts) > 200
    assert [t[:60] for t in texts if Q.dialect_problems(t)] == []


@pytest.mark.parametrize("sql", ["SELECT 1 FROM v_team_game WHERE team_id = 127", "SELECT 1 FROM v_game WHERE home_team_id IN (1, 2)",
                                 "SELECT 1 AS msu_points FROM t", "SELECT 1 FROM t WHERE opp_team_id <> 'x'"])
def test_a_hard_wired_team_is_found(sql):
    assert Q.neutrality_problems(sql)


def test_no_sql_text_names_a_team(compiler):
    texts = [v["sql"] for v in Q.sql_views()] + [m["sql"] for m in Q.sql_macros().values()]
    texts += [compiler.compile(m, g, v)["sql"] for m, g, v in Q.all_calls(compiler)]
    assert Q.check_neutrality(texts)["team_literals_or_names"] == 0


def test_every_view_file_has_its_header_and_one_view_per_grain():
    views = Q.sql_views()
    assert {v["grain"] for v in views} == set(PACK["conventions"]["grains"])
    for v in views:
        assert v["name"] and v["layer"] in ("grain", "team_keyed") and v["key"] and v["sql"].startswith(("SELECT", "WITH")), v["file"]
        assert set(v["key"]) <= set(Q.view_columns(v["sql"])), v["name"]
        assert set(v["filters"]) <= set(Q.view_columns(v["sql"])), v["name"]
    assert sorted(v["name"] for v in views if not v["served"]) == ["v_frame", "v_second"]


def test_the_views_serve_the_columns_the_pack_lists_and_nothing_the_change_set_does_not_define():
    """After the integration the columns the prototype added (proposals PP-QL-1 to PP-QL-4) are in the change set."""
    changes = dplib.proposed(dplib.load_changes())["views"]
    added = {v: set(r["columns"]) for r in QL["proposals"]["rows"] for v in r.get("views", [])}
    for v in Q.sql_views():
        cols = set(Q.view_columns(v["sql"]))
        assert set(QL["schemas"]["views"][v["name"]]["columns"]) <= cols, v["name"] if v["served"] else None
        assert cols <= changes[v["name"]]["columns"], v["name"]
        assert added.get(v["name"], set()) <= cols & changes[v["name"]]["columns"], v["name"]
        assert added.get(v["name"], set()) <= set(QL["schemas"]["views"][v["name"]]["columns"]), v["name"]
    for r in QL["proposals"]["rows"]:
        if r.get("views"):
            assert r["disposition"].startswith("applied"), r["id"]


def test_the_focus_macros_take_the_team_as_a_parameter_and_have_no_default(session):
    assert all(m["parameters"] == ["focus_team_id"] and m["layer"] == "focus" for m in Q.sql_macros().values())
    with pytest.raises(Q.CallError):
        session.macro("focus_game")
    with pytest.raises(Q.CallError):
        session.macro("focus_game", focus_team_id=None)


# ------------------------------------------------------------------------------------------------ the binding file
def test_every_binding_names_a_registry_metric_with_the_formula_it_was_written_against(compiler):
    b = compiler.bindings
    assert len(b) >= QL["params"]["first_bindings_min"]["value"]
    for mid, x in b.items():
        assert mid in compiler.reg.by_id, mid
        assert not compiler.stale(mid), mid
        assert x["kind"] in ("count", "ratio", "derived", "custom") and x["regrain"] in ("additive", "ratio_of_sums", "extreme", "none"), mid
        for g in compiler.bases(mid):
            assert g in Q.REACH, mid
        for v in compiler.variants(mid):
            s = compiler.spec(mid, v)
            assert s["n"] in x["components"] or 'm("' in s["value"], (mid, v)


def test_first_bindings_of_the_pack_are_all_bound(compiler):
    ids = [m for m, _ in Q.first_binding_calls(PACK)]
    assert len(ids) == len(set(ids)) >= QL["params"]["first_bindings_min"]["value"]
    assert [m for m in ids if m not in compiler.bindings] == []


def test_a_parameter_default_equals_the_registry_where_the_registry_declares_it(compiler):
    for mid, x in compiler.bindings.items():
        declared = {p["key"]: p["default"] for p in compiler.reg.by_id[mid].get("parameters") or []}
        for k, v in (x.get("parameters") or {}).items():
            if k in declared:
                assert declared[k] == v, (mid, k)


def test_a_binding_whose_registry_formula_changed_answers_stale_and_gives_no_value(session, compiler):
    b = copy.deepcopy(compiler.bindings)
    b["M-SHOOT-011"]["formula_sha256"] = "0" * 64
    a = one(Q.Layer(session, Q.Compiler(b, compiler.reg)), "M-SHOOT-011", "team_game", keys={"game_id": "G1", "team_id": HOME})
    assert a["status"] == "stale_binding" and a["value"] is None and a["lineage_handle"].startswith("mv-")


def test_a_metric_without_a_binding_answers_not_bound(layer):
    a = one(layer, "M-MKT-001", "team_game")
    assert a["status"] == "not_bound" and a["value"] is None and a["snapshot_id"].startswith("sn-")


# -------------------------------------------------------------------------------------------------------- the lake
def test_the_lake_has_a_manifest_on_every_partition_and_a_pointer_for_every_table_and_game(lake):
    c = Q.lake_checks(lake)
    assert c["partitions"] == c["partitions_with_manifest"] == c["partitions_file_equals_manifest"] > 0
    assert c["partitions_without_a_pointer"] == 0 and c["games"] == 2
    assert c["partitions_by_table"]["team_box"] == 1 and c["partitions_by_table"]["team_game_pbp"] == 2


def test_two_builds_into_two_empty_folders_give_the_same_files(root, inputs, lake):
    other = Q.build_lake(root / "lake_again", inputs)
    a, b = Q.content_files(lake), Q.content_files(other)
    assert a == b and len(a) > 20


def test_a_second_pass_over_a_built_lake_writes_nothing(root, inputs):
    lk = Q.build_lake(root / "lake_twice", inputs)
    before = Q.content_files(lk)
    reps = [Q.build_game(lk, gi, fetched=V.utc_plus(gi.fetched, seconds=60), slot="same_file_again") for gi in inputs]
    assert Q.content_files(lk) == before
    assert all(set(r["ingest"].values()) == {"skipped_cached"} and not r["pull"]["is_change"] for r in reps)


# ----------------------------------------------------------------------------------------------------- the session
def test_a_session_names_what_it_is_bound_to(lake, session):
    again = Q.Session(lake)
    assert session.snapshot_id == again.snapshot_id and session.snapshot_id.startswith("sn-")
    assert ("team_box", "G1") in session.bound and ("team_box", "G2") not in session.bound
    fold_only = Q.Session(lake, box="fold_only")
    assert fold_only.snapshot_id != session.snapshot_id and not any(t == "team_box" for t, _ in fold_only.bound)


def test_a_session_as_of_a_time_sees_only_what_was_known_then(lake, compiler):
    between = Q.Session(lake, as_of_known="2030-01-05T00:00:00.000000Z")
    assert {g for _, g in between.bound} == {"G1"}
    nothing = Q.Session(lake, as_of_known="2029-01-01T00:00:00.000000Z")
    assert nothing.bound == {}
    a = one(Q.Layer(nothing, compiler), "M-SHOOT-011", "team_game")
    assert a["status"] == "no_data" and a["value"] is None


def test_a_pin_to_a_version_that_is_not_built_raises(lake):
    with pytest.raises(Q.NotBuilt):
        Q.Session(lake, pins={"G1": "sv-" + "0" * 16})
    with pytest.raises(Q.NotBuilt):
        Q.Session(lake, pins={"no such game": "sv-" + "0" * 16})
    with pytest.raises(Q.CallError):
        Q.Session(lake, pins={"G1": "latest"})


def test_a_pin_to_the_current_version_binds_what_latest_binds(lake, session):
    pinned = Q.Session(lake, pins={"G1": dplib.state_version(session.bound[("state_transitions", "G1")])})
    assert pinned.snapshot_id == session.snapshot_id


def test_a_partition_that_no_longer_matches_its_manifest_stops_the_session(root, inputs):
    lk = Q.build_lake(root / "lake_broken", inputs[:1])
    key = Q.Session(lk).bound[("team_game_pbp", "G1")]
    mp = lk.key_dir("team_game_pbp", key) / "_manifest.json"
    man = json.loads(mp.read_text())
    mp.write_text(json.dumps(dict(man, n_rows=man["n_rows"] + 1)))
    with pytest.raises(Q.NotBuilt, match="E-MANIFEST"):
        Q.Session(lk)
    mp.unlink()
    with pytest.raises(Q.NotBuilt, match="E-NOT-BUILT"):
        Q.Session(lk)


def test_require_current_passes_on_a_lake_built_by_this_code(lake):
    assert Q.Session(lake, require_current=True).snapshot_id.startswith("sn-")


def test_the_session_script_for_duckdb_is_written_and_marked_as_never_run(session):
    text = session.duckdb_script()
    assert "read_parquet([" in text and "CREATE MACRO focus_game(focus_team_id) AS TABLE" in text and "CREATE VIEW v_team_game AS" in text
    assert "b_state_second AS SELECT NULL AS game_id" in text
    assert ACC["ACC-DP-QL-11"]["status"] == "not_yet_testable"


# ------------------------------------------------------------------------------------------------------- the views
def test_no_served_view_has_a_duplicate_key_and_grain_views_keep_every_stored_row(session):
    v = Q.check_views(session)
    for name, r in v.items():
        if r.get("served"):
            assert r["duplicate_keys"] == 0 and r["null_keys"] == 0, name
            assert r.get("rows_minus_table_rows", 0) == 0 and r.get("rows_minus_expected", 0) == 0, name
    assert v["v_team_game"]["rows_by_box_source"] == {"official": 2, "pbp_fold": 2}
    assert v["v_team_game"]["points_differ_from_the_game_row"] == 0 and v["v_possession"]["points_differ_from_the_game_row"] == 0
    assert v["v_second"] == {"served": False, "n_rows": 0}


def test_a_row_shows_the_official_box_when_there_is_one_and_says_so(lake, session):
    r = session.sql("SELECT box_source, ast, points, possessions, possessions_source FROM v_team_game WHERE game_id = 'G1' AND team_id = $t", {"t": HOME})[0]
    assert r == {"box_source": "official", "ast": 3, "points": 9, "possessions": 6, "possessions_source": 7}
    fold = Q.Session(lake, box="fold_only").sql("SELECT box_source, ast, possessions_source FROM v_team_game WHERE game_id = 'G1' AND team_id = $t", {"t": HOME})[0]
    assert fold == {"box_source": "pbp_fold", "ast": 2, "possessions_source": None}


def test_the_team_keyed_view_holds_the_other_team_beside_the_row(session):
    r = session.sql("SELECT side, site, opp_team_id, win, points, opp_points, fga, opp_fga, points_h1, points_h2 FROM v_team_game "
                    "WHERE game_id = 'G1' AND team_id = $t", {"t": AWAY})[0]
    assert r == {"side": "away", "site": "away", "opp_team_id": HOME, "win": 0, "points": 4, "opp_points": 9, "fga": 3, "opp_fga": 6,
                 "points_h1": 4, "points_h2": 0}


def test_the_focus_macros_equal_the_focus_views_of_item_one(lake, session, inputs):
    a = Q.check_focus(session, inputs)
    b = Q.check_focus_possession(session, lake, inputs)
    assert a["focus_game_views"] == 4 and a["cells"] > 0 and a["cells_differ"] == 0
    assert b["cells"] > 0 and b["cells_differ"] == 0
    assert session.macro("focus_game", focus_team_id=999) == []


def test_a_game_that_failed_the_gate_gives_no_fold_row(lake, compiler):
    s = Q.Session(lake)
    s.engine.con.execute("UPDATE b_game_gate_results SET pbp_status = 'broken_attribution' WHERE game_id = 'G2'")
    assert s.sql("SELECT COUNT(*) AS n FROM v_team_game WHERE game_id = 'G2'")[0]["n"] == 0
    assert s.sql("SELECT COUNT(*) AS n FROM v_event WHERE game_id = 'G2'")[0]["n"] > 0          # the grain view keeps the rows
    lay = Q.Layer(s, compiler)
    assert one(lay, "M-SHOOT-011", "team_game", keys={"game_id": "G2", "team_id": HOME})["status"] == "no_data"
    assert one(lay, "M-SIT-002", "game", keys={"game_id": "G2"})["status"] == "no_data"         # the entry point does not read them
    assert one(lay, "M-SHOOT-011", "team_game", keys={"game_id": "G1", "team_id": HOME})["status"] == "below_min_n"


# ------------------------------------------------------------------------------------------------ the entry point
def test_a_value_by_id_equals_the_hand_count(layer):
    a = one(layer, "M-SHOOT-011", "team_game", keys={"game_id": "G1", "team_id": HOME})
    assert a["value"] == pytest.approx(75.0) and a["n"] == 6 and a["n_unit"] == "attempts" and a["unit"] == "percent"
    assert a["components"] == {"fga": 6, "fg3m": 1, "fgm": 4} and a["box_source"] == "official"
    assert one(layer, "M-SHOOT-016", "team_game", keys={"game_id": "G1", "team_id": AWAY})["value"] == 4
    assert one(layer, "M-PASS-001", "team_game", keys={"game_id": "G1", "team_id": HOME})["value"] == 3
    assert one(layer, "M-TEFF-018", "team_game", keys={"game_id": "G1", "team_id": HOME})["value"] == pytest.approx(150.0)
    assert one(layer, "M-TEFF-018", "team_game", keys={"game_id": "G1", "team_id": HOME}, variant="source_possessions")["value"] == pytest.approx(900 / 7)
    assert one(layer, "M-PROF-013", "player_game", keys={"game_id": "G1", "team_id": HOME, "player_id": 2})["value"] == pytest.approx(100 * 3 * 40 / (40 * 7))
    assert one(layer, "M-TEFF-001", "team_game", keys={"game_id": "G1", "team_id": AWAY})["value"] == 7


def test_every_answer_carries_the_fields_of_the_contract(layer):
    for a in layer.metric("M-TEFF-018", "team_game") + layer.metric("M-NOPE-001", "team_game"):
        assert all(a.get(f) is not None for f in Q.REQUIRED_FIELDS), a
        assert a["status"] in Q.STATUSES and set(a["interval"]) >= {"lo", "hi", "method", "level"}
        assert a["registry_version"] == "0.7.0"


def test_three_made_up_cases_zero_denominator_empty_and_below_the_minimum(layer):
    zero = one(layer, "M-SHOOT-010", "team_game", keys={"game_id": "G1", "team_id": AWAY})            # no three-point try
    assert zero["value"] is None and zero["status"] == "undefined" and zero["n"] == 0
    ratio = one(layer, "M-PASS-005", "player_game", keys={"game_id": "G1", "team_id": HOME, "player_id": 3})   # no turnover
    assert ratio["value"] is None and ratio["status"] == "undefined"
    empty = one(layer, "M-SHOOT-011", "player_game", keys={"game_id": "G1", "team_id": HOME, "player_id": 404})  # no such row
    assert empty["value"] is None and empty["n"] is None and empty["status"] == "no_data" and empty["keys"]["player_id"] == 404
    small = one(layer, "M-SHOOT-004", "team_game", keys={"game_id": "G1", "team_id": HOME})
    assert small["status"] == "below_min_n" and small["min_n"] == 30 and small["min_n_met"] is False and small["value"] == pytest.approx(400 / 6)
    count = one(layer, "M-SHOOT-002", "team_game", keys={"game_id": "G1", "team_id": HOME})
    assert count["status"] == "ok" and count["interval"]["method"] == "none" and count["value"] == 4


def test_a_variant_with_no_input_answers_no_data_not_undefined(layer):
    a = one(layer, "M-TEFF-018", "team_game", keys={"game_id": "G2", "team_id": HOME}, variant="source_possessions")
    assert a["status"] == "no_data" and a["value"] is None            # the game has no official box, so no publisher's possessions


def test_a_view_that_is_defined_but_not_served_answers_no_data(session, compiler):
    b = {"M-SIT-001": {"kind": "count", "grain_base": "second", "components": {"rows": ["count_rows", None]}, "value": "rows", "n": "rows",
                       "n_unit": "seconds", "unit": "seconds", "regrain": "none", "formula_sha256": compiler.reg.formula_sha256("M-SIT-001")}}
    a = one(Q.Layer(session, Q.Compiler(b, compiler.reg)), "M-SIT-001", "second")
    assert a["status"] == "no_data" and a["value"] is None


def test_the_wilson_interval():
    lo, hi = Q.wilson(5, 10, 0.95)
    assert lo == pytest.approx(0.2366, abs=1e-4) and hi == pytest.approx(0.7634, abs=1e-4)
    assert Q.wilson(0, 0, 0.95) == (None, None)
    lo, hi = Q.wilson(0, 4, 0.95)
    assert lo == 0.0 and 0.4 < hi < 0.6


def test_a_proportion_carries_a_wilson_interval_in_its_own_unit(layer):
    a = one(layer, "M-SHOOT-004", "team_game", keys={"game_id": "G1", "team_id": HOME})
    lo, hi = Q.wilson(4, 6, QL["params"]["interval_level"]["value"])
    assert a["interval"] == {"lo": pytest.approx(100 * lo), "hi": pytest.approx(100 * hi), "method": "wilson", "level": 0.95}


def test_the_interval_by_game_needs_enough_games_and_is_centred_on_the_served_value(layer, compiler):
    spec = compiler.spec("M-TEFF-018")
    games = [(100.0, 70), (110.0, 65), (90.0, 72), (105.0, 68), (95.0, 75)]
    iv = layer._interval(spec, {"value": 99.7}, games)
    w = sum(n for _, n in games)
    mean = sum(v * n for v, n in games) / w
    se = math.sqrt(sum(n * (v - mean) ** 2 for v, n in games) / (w * 4))
    assert iv["method"] == "normal_by_game" and iv["games"] == 5
    assert iv["lo"] == pytest.approx(99.7 - 1.959964 * se, abs=1e-5) and iv["hi"] == pytest.approx(99.7 + 1.959964 * se, abs=1e-5)
    assert layer._interval(spec, {"value": 99.7}, games[:4])["method"] == "none"
    assert one(layer, "M-TEFF-018", "team_season", keys={"season": 2030, "team_id": HOME})["interval"]["method"] == "none"      # two games


def test_parameters_take_the_registry_default_and_can_be_set(layer):
    k = {"game_id": "G1", "team_id": AWAY}
    a = one(layer, "M-SHOOT-012", "team_game", keys=k)
    b = one(layer, "M-SHOOT-012", "team_game", keys=k, parameters={"ts_fta_coefficient": 0.44})
    assert a["parameters"] == {"ts_fta_coefficient": 0.475} and a["value"] == pytest.approx(100 * 4 / (2 * (3 + 0.475 * 2)))
    assert b["value"] == pytest.approx(100 * 4 / (2 * (3 + 0.44 * 2))) and a["binding_hash"] == b["binding_hash"]
    assert a["lineage_handle"] != b["lineage_handle"]


@pytest.mark.parametrize("kw", [
    {"parameters": {"no_such": 1}}, {"filters": {"colour": "green"}}, {"variant": "no_such"}, {"as_of_event": {"minute": 3}},
    {"as_of_event": {"period": 1}}, {"as_of_event": {"period": 1, "seconds_remaining": 0}}, {"keys": {"site": "home"}, "filters": {"site": "home"}},
])
def test_a_call_the_entry_point_cannot_answer_is_refused(layer, kw):
    with pytest.raises(Q.CallError):
        layer.metric("M-TEFF-018", "team_game", **kw)


def test_an_unknown_grain_and_an_unreachable_grain_are_refused(layer):
    with pytest.raises(Q.CallError):
        layer.metric("M-TEFF-018", "team_week")
    with pytest.raises(Q.CallError):
        layer.metric("M-TEFF-018", "player_game")


def test_one_id_can_hold_several_values_and_the_caller_names_the_one(layer):
    k = {"season": 2030, "team_id": HOME}
    assert one(layer, "M-TRAT-043", "team_season", keys=k)["value"] == pytest.approx(100.0)
    assert one(layer, "M-TRAT-043", "team_season", keys=k, variant="wins")["value"] == 2
    lost = one(layer, "M-TRAT-043", "team_season", keys={"season": 2030, "team_id": AWAY}, variant="losses")
    assert lost["value"] == 2 and lost["unit"] == "count" and lost["variant"] == "losses"
    assert one(layer, "M-TRAT-043", "team_season", keys=k)["variant"] == "pct"


def test_a_filter_cuts_the_rows_before_they_are_summed(layer):
    k = {"season": 2030, "team_id": HOME}
    assert one(layer, "M-SIT-079", "team_season", keys=k, variant="wins")["value"] == 2
    assert one(layer, "M-SIT-079", "team_season", keys=k, variant="wins", filters={"site": "home"})["value"] == 1
    assert one(layer, "M-SIT-079", "team_season", keys=k, variant="wins", filters={"site": "neutral"})["status"] == "no_data"


def test_a_cut_inside_a_game_and_a_cut_over_games(layer):
    half = one(layer, "M-SIT-002", "game", keys={"game_id": "G1"}, as_of_event={"period": 1, "seconds_remaining": 0})
    final = one(layer, "M-SIT-002", "game", keys={"game_id": "G1"})
    early = one(layer, "M-SIT-002", "game", keys={"game_id": "G1"}, as_of_event={"period": 1, "seconds_remaining": 1100})
    assert (half["value"], final["value"], early["value"]) == (1, 5, 1)
    assert one(layer, "M-SIT-002", "game", keys={"game_id": "G1"}, as_of_event={"period": 1, "seconds_remaining": 1100}, variant="score_away")["value"] == 2
    assert half["lineage_handle"] != final["lineage_handle"] and half["binding_hash"] == final["binding_hash"]
    before = one(layer, "M-TEFF-043", "team_season", keys={"season": 2030, "team_id": HOME}, as_of_event={"before_tip_utc": "2030-01-05T00:00:00.000Z"})
    assert before["n"] == 1 and before["value"] == 9
    assert one(layer, "M-TEFF-043", "team_season", keys={"season": 2030, "team_id": HOME})["n"] == 2


def test_a_season_rate_is_the_ratio_of_the_sums_not_the_mean_of_the_games(layer):
    games = layer.metric("M-SHOOT-011", "team_game", keys={"team_id": AWAY})          # the team that lost a made shot in G2
    season = one(layer, "M-SHOOT-011", "team_season", keys={"season": 2030, "team_id": AWAY})
    assert len(games) == 2 and games[0]["value"] != games[1]["value"]
    fgm, fg3m, fga = (sum(g["components"][c] for g in games) for c in ("fgm", "fg3m", "fga"))
    assert season["value"] == pytest.approx(100 * (fgm + 0.5 * fg3m) / fga)
    assert season["value"] != pytest.approx(sum(g["value"] for g in games) / 2)
    assert season["components"] == {"fgm": fgm, "fg3m": fg3m, "fga": fga} and season["box_source"] == "mixed"       # one official game, one from the fold


def test_the_season_view_holds_the_sums_of_the_game_view(session):
    r = session.sql("SELECT games, wins, points, opp_points, fga FROM v_team_season WHERE team_id = $t", {"t": HOME})[0]
    g = session.sql("SELECT COUNT(*) AS games, SUM(win) AS wins, SUM(points) AS points, SUM(opp_points) AS opp_points, SUM(fga) AS fga "
                    "FROM v_team_game WHERE team_id = $t", {"t": HOME})[0]
    assert r == g and r["games"] == 2


def test_the_lineage_handle_names_the_request_and_the_snapshot(lake, layer, compiler):
    k = {"game_id": "G1", "team_id": HOME}
    a = one(layer, "M-SHOOT-011", "team_game", keys=k)
    again = one(Q.Layer(Q.Session(lake), compiler), "M-SHOOT-011", "team_game", keys=k)
    other = one(Q.Layer(Q.Session(lake, box="fold_only"), compiler), "M-SHOOT-011", "team_game", keys=k)
    assert a["lineage_handle"] == again["lineage_handle"] and a["value"] == again["value"]
    assert a["lineage_handle"] != other["lineage_handle"] and a["binding_hash"] == other["binding_hash"] and a["value"] == other["value"]
    assert a["lineage_handle"] != one(layer, "M-SHOOT-011", "team_game", keys={"game_id": "G1", "team_id": AWAY})["lineage_handle"]


def test_a_value_a_product_shows_is_logged_with_its_handle(root, inputs, compiler):
    lk = Q.build_lake(root / "lake_log", inputs[:1])
    lay = Q.Layer(Q.Session(lk), compiler)
    shown = lay.metric("M-SHOOT-011", "team_game", consumer="made_up_view")
    lay.metric("M-SHOOT-011", "team_game")                              # not a product: not logged
    log = lk.cat("metric_value_log")
    assert [r["lineage_handle"] for r in log] == [a["lineage_handle"] for a in shown]
    assert set(log[0]) == set(QL["schemas"]["tables"]["metric_value_log"]["columns"])
    assert log[0]["consumer"] == "made_up_view" and log[0]["value"] == shown[0]["value"]


def test_a_second_consumer_gets_the_same_text_and_the_same_value(root, inputs, compiler):
    lk = Q.build_lake(root / "lake_same", inputs)
    r = Q.check_same_text(lk, Q.Layer(Q.Session(lk), compiler))
    assert r["answers"] == r["same_binding_hash"] == r["same_value"] == r["same_lineage_handle"] == r["logged_values_equal_to_a_new_query"] > 0
    assert r["same_snapshot_id"]


# ------------------------------------------------------------------------- the second computation and the coverage
def test_every_served_value_equals_the_second_computation(session, layer, inputs):
    r = Q.check_reference(session, layer, inputs)
    sec = r["second_computation"]
    assert sec["metrics"] == len(layer.c.bindings) and sec["n_rows"] > 500
    assert {m: p for m, p in sec["per_metric"].items() if p["mismatch"]} == {}
    assert sec["largest_abs_diff"] <= QL["params"]["value_abs_tolerance"]["value"]
    assert r["binding_fault_or_unknown"] == 0


def test_the_second_computation_shares_no_code_with_the_compiler():
    src = (ROOT / "tools" / "specgen" / "platform" / "query_layer.py").read_text(encoding="utf-8")
    start, end = src.index("# ============================================================ the second computation"), src.index("# ======================================================================================= coverage")
    section = src[start:end]
    for name in ("session.sql", "layer.metric", ".compile(", "parse_value", "_expr_sql", "v_team_game", "v_player_game", "load_bindings"):
        assert name not in section, name


def test_a_wrong_binding_is_caught_by_the_second_computation(session, compiler, inputs):
    b = copy.deepcopy(compiler.bindings)
    b["M-SHOOT-011"]["value"] = "(fgm + 0.4 * fg3m) / fga"
    b["M-SHOOT-011"]["formula_sha256"] = compiler.reg.formula_sha256("M-SHOOT-011")
    r = Q.check_reference(session, Q.Layer(session, Q.Compiler(b, compiler.reg)), inputs)
    bad = {m for m, p in r["second_computation"]["per_metric"].items() if p["mismatch"]}
    assert "M-SHOOT-011" in bad and "M-TEFF-028" in bad and "M-SHOOT-004" not in bad
    assert r["binding_fault_or_unknown"] > 0


def test_the_published_tolerance_is_half_a_unit_of_the_last_digit_shown():
    assert Q.published_tolerance(41.7, 1) == pytest.approx(0.05, abs=1e-6)
    assert Q.published_tolerance(41, 1) == pytest.approx(0.5, abs=1e-6) and Q.published_tolerance(41.0, 1) == pytest.approx(0.5, abs=1e-6)
    assert Q.published_tolerance(7, 0) == 0.0
    assert Q._common([1.0, 2.0005, 3.0], [1.0004, 2.0, 5.0], Q.l4_rounding()) == 2
    assert Q._common([41.4, 57.018], [41.0, 57.018], Q.l4_rounding()) == 1 and Q._common([41.4, 57.018], [41.0, 57.018], Q.l4_rounding(), 0.5) == 2


def test_the_fold_alone_serves_the_same_counts_as_the_official_box_but_for_the_one_made_up_difference(lake, compiler):
    r = Q.check_fold_vs_official(lake, compiler)
    differ = {m: p["differ"] for m, p in r["team_rows"]["per_metric"].items() if p["differ"]}
    assert differ == {"M-PASS-001": 1}
    assert r["fold_only_session"]["team_game_rows"] == 4 and r["fold_only_session"]["snapshot_differs_from_the_default_session"]
    assert r["answers_without_a_box_source"] == 0


def test_every_registry_entry_is_in_exactly_one_coverage_class(compiler):
    for status in ("yes", "after_pbp"):
        c = Q.coverage(compiler, status)
        assert c["every_entry_in_exactly_one_class"] and sum(c["total"].values()) == c["entries"]
        assert sum(sum(t.values()) for t in c["by_tier"].values()) == c["entries"]
    yes = Q.coverage(compiler, "yes")
    assert yes["entries"] == 402 and yes["total"]["served"] == sum(1 for m in compiler.bindings if compiler.reg.by_id[m]["computable_now"] == "yes")
    assert yes["by_tier"]["market"]["needs_source_not_held"] == sum(yes["by_tier"]["market"].values())


# ------------------------------------------------------------------------------ sessions over a correction (item 4)
def test_sessions_before_and_after_a_synthetic_correction(root, inputs):
    r = Q.check_sessions(inputs[:1], root / "corr")
    assert r["games"] == 1 and r["games_where_latest_differs_from_before"] == 1 and r["values_changed_by_the_correction"] > 0
    for k in ("as_of_before_equals_served_before", "latest_equals_clean_build_of_the_corrected_file", "latest_files_equal_clean_build",
              "snapshot_before_differs_from_latest", "pin_to_the_old_state_version_equals_as_of_before", "pin_to_a_version_not_built_raises",
              "pin_with_a_missing_downstream_output_raises"):
        assert r[k] == 1, k


def test_a_pin_to_the_newer_version_finds_the_partitions_it_shares_with_the_older_one(root, inputs):
    """A cosmetic-free change that leaves the possession rows as they were: both state versions share one possession
    partition. The pin reads the pointer logs, so it finds it; a manifest names only the first version."""
    gi = inputs[0]
    lk = V.Lake(root / "pin_shared")
    Q.build_game(lk, gi)
    old = Q.Session(lk)
    body_b = V.synthetic(gi.code, "recredit_rebound", 0, gi.body)[0]
    rep = Q.build_game(lk, gi, body_b, V.utc_plus(gi.fetched, days=1), slot="t_plus_1d")["pull"]
    new = Q.Session(lk)
    assert rep["is_change"] and new.bound[("state_transitions", "G1")] != old.bound[("state_transitions", "G1")]
    assert new.bound[("possessions", "G1")] == old.bound[("possessions", "G1")]
    for s in (old, new):
        pinned = Q.Session(lk, pins={"G1": dplib.state_version(s.bound[("state_transitions", "G1")])})
        assert pinned.snapshot_id == s.snapshot_id


# ------------------------------------------------------------------------------------ review loop 1 (2 Dec 2026)
def test_a_season_rate_reads_numerator_and_denominator_from_the_same_games(layer):
    """PA-04. G1 has an official box (and so the publisher's possessions), G2 is served from the fold and has none.
    Before the complete-row rule the season value took the points of both games over the possessions of one."""
    games = {g["keys"]["game_id"]: g for g in layer.metric("M-TEFF-018", "team_game", keys={"team_id": HOME}, variant="source_possessions")}
    assert games["G1"]["status"] != "no_data" and games["G1"]["n_rows_left_out"] == 0
    assert games["G2"]["status"] == "no_data" and games["G2"]["n_rows_left_out"] == 1
    assert games["G2"]["components"]["points"] is None                         # all of its components or none: no half row
    season = one(layer, "M-TEFF-018", "team_season", keys={"season": 2030, "team_id": HOME}, variant="source_possessions")
    assert (season["n_rows"], season["n_rows_left_out"]) == (2, 1)
    assert season["components"] == games["G1"]["components"]
    assert season["value"] == pytest.approx(games["G1"]["value"]) == pytest.approx(100 * 9 / 7)
    whole = one(layer, "M-TEFF-018", "team_season", keys={"season": 2030, "team_id": HOME})          # the fold counts possessions in both games
    assert (whole["n_rows"], whole["n_rows_left_out"]) == (2, 0)


def test_the_complete_row_rule_is_one_condition_of_the_compiled_text(compiler):
    q = compiler.compile("M-TEFF-018", "team_season", "source_possessions")
    assert "(points) IS NOT NULL AND (possessions_source) IS NOT NULL" in q["sql"] and "AS n_rows_left_out" in q["sql"]
    assert "SUM(CASE WHEN (points) IS NOT NULL AND (possessions_source) IS NOT NULL THEN points END) AS c_points" in q["sql"]
    assert not Q.dialect_problems(q["sql"])


def test_no_game_answer_holds_some_of_its_components_and_a_season_says_what_it_left_out(compiler, session, layer):
    b = Q.check_bindings(compiler, session, layer)
    assert b["texts_failed"] == 0 and b["season_rows_checked"] == b["season_components_equal_summed_game_components"] > 0
    assert b["game_answers_with_some_components_and_not_others"] == 0
    assert b["season_rows_that_leave_a_game_row_out"] > 0 and b["game_answers_that_leave_their_row_out"] > 0


def test_the_second_computation_learns_which_columns_a_formula_reads():
    X = Q._second_formulas()
    assert Q.formula_columns(X[("team", "M-TEFF-018", "source_possessions")], {}) == ["points", "poss_src"]
    assert Q.formula_columns(X[("team", "M-SHOOT-002", None)], {}) == ["fgm"]
    assert Q.formula_columns(X[("team", "M-SIT-015", None)], {}) == ["largest_lead"]


def test_the_focus_possession_macro_serves_no_row_of_a_game_that_failed_the_gate(lake, inputs):
    """PA-05. The entry point answered no_data for such a game while the macro served its possessions."""
    s = Q.Session(lake)
    assert [r for r in s.macro("focus_possession", focus_team_id=HOME) if r["game_id"] == "G2"]
    s.engine.con.execute("UPDATE b_game_gate_results SET pbp_status = 'broken_attribution' WHERE game_id = 'G2'")
    rows = s.macro("focus_possession", focus_team_id=HOME)
    assert [r for r in rows if r["game_id"] == "G2"] == [] and [r for r in rows if r["game_id"] == "G1"]
    assert s.sql("SELECT COUNT(*) AS n FROM v_possession WHERE game_id = 'G2'")[0]["n"] > 0     # the grain view keeps the rows
    b = Q.check_focus_possession(s, lake, inputs)
    assert b["cells"] > 0 and b["cells_differ"] == 0
    assert b["games_that_failed_the_gate"] == 1 and b["focus_possession_rows_of_games_that_failed_the_gate"] == 0


def test_a_partition_file_changed_by_hand_with_its_row_count_kept_stops_the_session(root, inputs):
    """PA-06. The row count alone let a changed file be served under the old snapshot id and lineage handle."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    lk = Q.build_lake(root / "lake_tampered", inputs[1:])                      # G2: served from the fold
    s0 = Q.Session(lk)
    before = one(Q.Layer(s0), "M-SHOOT-002", "team_game", keys={"game_id": "G2", "team_id": HOME})
    key = s0.bound[("team_game_pbp", "G2")]
    path = lk.part_path("team_game_pbp", key, "G2")
    t = pq.read_table(path)
    rows = t.to_pylist()
    rows[0]["fgm"] += 5
    pq.write_table(pa.Table.from_pylist(rows, schema=t.schema).replace_schema_metadata(t.schema.metadata), path, row_group_size=len(rows),
                   compression="zstd")
    assert pq.ParquetFile(path).metadata.num_rows == lk.manifest("team_game_pbp", key)["n_rows"] and before["status"] != "no_data"
    with pytest.raises(Q.NotBuilt, match="E-MANIFEST"):
        Q.Session(lk)


def test_served_corrections_list_every_answer_that_is_not_the_same_before_and_after():
    k = lambda m, team: (m, "team_game", "default", (("game_id", "G1"), ("team_id", str(team))))        # noqa: E731
    before = {k("M-A", 1): (1.0, 2, "ok"), k("M-B", 1): (3.0, 1, "ok"), k("M-C", 1): (5.0, 1, "ok"), k("M-D", 1): (None, None, "no_data"),
              k("M-E", 1): (7.0, 9, "below_min_n")}
    after = {k("M-A", 1): (1.0, 2, "ok"), k("M-B", 1): (4.0, 1, "ok"), k("M-D", 1): (2.0, 1, "ok"), k("M-E", 1): (7.0, 9, "ok")}
    rows = {r["metric_id"]: r for r in Q.served_corrections(before, after)}
    assert set(rows) == {"M-B", "M-C", "M-D", "M-E"}                           # the value that did not move has no row
    assert rows["M-B"]["change"] == "moved" and (rows["M-B"]["old_value"], rows["M-B"]["new_value"]) == (3.0, 4.0)
    assert rows["M-C"]["change"] == "withdrawn" and rows["M-C"]["new_status"] == "no_row"      # the row is gone: a correction too
    assert rows["M-D"]["change"] == "appeared" and rows["M-E"]["change"] == "status"
    cmp_ = Q.compare_corrections(list(rows.values()), [{"metric_id": "M-B", "grain": "team_game", "team_id": 1, "player_id": None},
                                                       {"metric_id": "M-Z", "grain": "team_game", "team_id": 1, "player_id": None}])
    assert cmp_["served_keys_with_a_stored_row"] == 1 and cmp_["served_keys_without_a_stored_row"] == 3
    assert cmp_["stored_keys_whose_served_value_did_not_change"] == 1 and cmp_["ids_false"] == ["M-Z"]


def test_the_stored_stat_corrections_are_set_beside_what_is_served(root, inputs):
    """PA-03, measured and not hidden: the stage of item 4 scores stand-in expressions over the fold's box rows.
    On the game with an official box its rows are not the served values that changed (ACC-DP-PV-9, failed)."""
    r = Q.check_sessions(inputs[:1], root / "corr_served")["stat_corrections_against_served_values"]
    assert r["games"] == 1 and r["served_values_changed"] > 0 and r["stored_rows"] > 0
    assert r["served_keys_changed"] == r["served_keys_with_a_stored_row"] + r["served_keys_without_a_stored_row"]
    assert sum(sum(v.values()) for v in r["gate_status_after_the_correction_by_kind"].values()) == 1
    assert r["served_keys_without_a_stored_row"] + r["stored_keys_whose_served_value_did_not_change"] > 0
    assert r["games_where_the_stored_rows_are_exactly_the_served_keys"] == 0


def test_the_ten_common_queries_of_the_shall_timing_test(root, inputs):
    qs = Q.common_queries(PACK)
    assert len(qs) == 10 and all(bool(q.get("metric")) != bool(q.get("sql")) for q in qs)
    r = Q.check_common_queries(inputs, root / "common", PACK)
    assert r["games"] == 2 and r["queries"] == 10 and r["queries_over_budget"] == 0 and r["largest_s"] <= r["budget_s"]
    assert r["queries_that_return_no_row"] == [] and r["sql_texts_outside_the_shared_dialect"] == 0


def test_a_game_without_a_record_is_listed_and_not_ingested(tmp_path, monkeypatch):
    day = tmp_path / "data" / "licensed" / "cbbd" / "2030-01-02"
    day.mkdir(parents=True)
    rows = T.clean_game()
    for r in rows:
        r["gameId"] = 77
    (day / "03_plays_game.json").write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setenv(dplib.PRIVATE_ENV, str(tmp_path))
    missing = []
    assert Q.load_inputs(no_record=missing) == [] and missing == ["P01"]


def test_the_views_serve_the_ordinals_under_the_names_of_the_schema(session):
    cols = {v["name"]: Q.view_columns(v["sql"]) for v in Q.sql_views()}
    assert "possession_id" in cols["v_possession"] and "chance_id" in cols["v_chance"]
    assert "chance_number" not in cols["v_chance"]                             # the number inside the possession is not served yet
    assert "chance_number" in QL["schemas"]["not_served_yet"]["v_chance"]["columns"]
    n = session.sql("SELECT COUNT(*) AS n, MAX(chance_id) AS top FROM v_chance WHERE game_id = 'G1'")[0]
    assert n["top"] == n["n"] > 1                                               # a number inside the game, 1..n



# ------------------------------------------------------------------------------------------- the pack and the results
def test_the_pack_block_names_what_the_prototype_implements():
    assert QL["prototype"]["tool"].startswith("tools/specgen/platform/query_layer.py")
    assert set(Q.GRAIN_KEYS) == set(PACK["conventions"]["grains"])
    assert set(ACC) == {f"ACC-DP-QL-{i}" for i in range(1, 16)}            # 15: the Shall timing test of R-EN-18 (review loop 1)
    for name in ("value_abs_tolerance", "interval_level", "normal_by_game_min_games", "query_time_budget_s", "first_bindings_min", "published_half_unit", "l4_stored_decimals"):
        assert name in Q.params(PACK), name
    assert set(QL["schemas"]["answer_statuses"]) == set(Q.STATUSES)


def test_the_results_file_holds_every_acceptance_row_and_the_pack_says_the_same():
    if not RESULT.exists():
        pytest.skip("results/platform_test/query_layer.json is not written yet")
    r = json.loads(RESULT.read_text(encoding="utf-8"))
    dplib.assert_public_safe(r)
    assert r["engine"]["used"] == "sqlite_shim" and r["engine"]["duckdb_script_executed"] is False
    for aid, row in r["acceptance"].items():
        assert ACC[aid]["status"] == row["status"], aid
        assert ACC[aid]["results"].startswith("results/platform_test/query_layer.json#"), aid
    assert all(c.startswith("P") and len(c) == 3 for c in r["games"]["codes"])
    assert r["reference_check"]["binding_fault_or_unknown"] == 0
    assert r["served"]["ids"] >= QL["params"]["first_bindings_min"]["value"]


def test_the_results_file_holds_no_row_level_value():
    if not RESULT.exists():
        pytest.skip("results/platform_test/query_layer.json is not written yet")
    text = RESULT.read_text(encoding="utf-8")
    for token in ("sn-", "qs-", "mv-", "ok-", "sv-", "game_id="):
        assert token not in text, token


# ---------------------------------------------------------------------------------- real data (skipped when absent)
HELD = dplib.discover_games()
needs_private = pytest.mark.skipif(len(HELD) == 0, reason="the private play-by-play is absent")


@needs_private
def test_smoke_two_held_games_through_every_check(monkeypatch):
    monkeypatch.delenv(dplib.PRIVATE_ENV, raising=False)            # the held games, not the made-up root of this module
    codes = [HELD[0].code, HELD[-1].code]
    r = Q.run_all(codes, write=False)
    assert r["games"]["held"] == 2 and r["engine"]["used"] == "sqlite_shim"
    for aid, row in r["acceptance"].items():
        assert row["status"] == "met", (aid, row["number"])
    assert r["reference_check"]["second_computation"]["mismatch"] == 0
    assert r["lake"]["paths_only_in_one_build"] == 0


@needs_private
def test_smoke_the_results_file_names_the_held_games_by_code_only():
    if not RESULT.exists():
        pytest.skip("results/platform_test/query_layer.json is not written yet")
    r = json.loads(RESULT.read_text(encoding="utf-8"))
    dplib.assert_public_safe(r, HELD.forbidden_strings())
    assert r["games"]["held"] == len(HELD) and r["games"]["codes"] == [g.code for g in HELD]
