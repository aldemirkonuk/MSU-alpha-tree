"""Item 3 of the data-platform pack (row lineage): tools/specgen/platform/lineage.py.

Everything above the last section runs without private data, on two hand-built games with made-up teams, players
and text (lineage.made_up_inputs: the game of test_pbp_versions.py with a made-up official box, and its mirror with
one shot removed), their source files in the source's shape. The last section is a smoke test on held games and is
skipped when the private play-by-play is absent.
"""
from __future__ import annotations

import gzip
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "platform"))

import dplib  # noqa: E402
import fold_all as F  # noqa: E402
import lineage as L  # noqa: E402
import pbp_versions as V  # noqa: E402
import query_layer as Q  # noqa: E402

RESULT = ROOT / "results" / "platform_test" / "lineage.json"
PACK = dplib.load_pack()
LN = PACK["lineage"]
ACC = LN["acceptance"]
G1, G2 = "G1", "G2"
HOPS = {"pbp_plays": 1, "games": 1, "team_box": 1, "player_box": 1, "events": 2, "state_transitions": 3, "state_segments": 4,
        "game_gate_results": 4, "possessions": 4, "chances": 4, "lineup_stints": 5, "team_game_pbp": 5, "player_game_pbp": 6}


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    d = tmp_path_factory.mktemp("private")
    mp.setenv(dplib.PRIVATE_ENV, str(d))
    yield d
    mp.undo()


@pytest.fixture(scope="module")
def made(root):
    return L.made_up_inputs()


@pytest.fixture(scope="module")
def lake(root, made):
    """The two games, built once. Tests that change a lake work on a copy."""
    return L.build_lake(root / "lake", *made)


@pytest.fixture(scope="module")
def fixed(root, made):
    """The two games with one correction of the first (a rebound credited to another player: the score stays, so the
    game still passes the gate, and the possessions and the stints are shared by both versions).
    -> (lake, {game id: {t_before, pulls}}, store, resolver of the current snapshot, resolver of the snapshot before)."""
    inputs, sources = made
    lake = L.build_lake(root / "fixed", inputs, sources)
    c = L.correct_game(lake, inputs[0], sources["T01"], turn=V.KINDS.index("recredit_rebound"))
    assert c and c["kind"] == "recredit_rebound"
    pulls = [p["pull_id"] for p in lake.cat("pbp_version_pulls") if p["game_id"] == G1]
    corrected = {G1: {"kind": c["kind"], "t_before": c["t_before"], "pulls": [pulls[0], pulls[-1]]}}
    store = L.Store(lake)
    return lake, corrected, store, L.Resolver(store, L.bind(lake)), L.Resolver(store, L.bind(lake, c["t_before"], [G1]))


def copy_of(lake, root, name):
    dst = root / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(lake.root, dst)
    return L.Lake(dst)


# ----------------------------------------------------------------------------------------------- the stage graph
def test_the_stage_graph_of_the_pack_is_what_the_code_declares():
    g = L.graph_checks(PACK)
    assert g["cycles"] == g["tables_with_two_writers"] == g["reads_without_writer_or_source"] == g["undefined_lineage_class"] == 0
    assert g["stages_that_differ_from_the_code"] == {} and g["stages_only_in_the_code"] == []
    assert g["stages"] == len(L.STAGE_TABLE) + len(L.NOT_A_RUNNER_STAGE)
    assert g["longest_chain_of_stages"]["stages"] == 7 and g["longest_chain_of_stages"]["chain"][0] == L.REGISTER


def test_a_config_entry_of_the_graph_is_a_file_or_a_file_with_dotted_keys():
    assert L.config_refs(["config/b.yaml: x.y, a", "config/a.yaml"]) == [("config/a.yaml", None), ("config/b.yaml", ("a", "x.y"))]
    assert L.code_declares("state_fold")["config"] == L.config_refs(next(s for s in LN["stage_graph"]["stages"] if s["id"] == "state_fold")["config"])


def test_no_stage_reaches_a_code_file_it_does_not_declare():
    audit = L.code_audit()
    assert set(audit) == set(L.STAGE_TABLE)
    assert {s: a["reached_not_declared"] for s, a in audit.items() if a["reached_not_declared"]} == {}


def test_the_code_walk_finds_a_file_a_stage_left_out():
    table = dict(L.STAGE_TABLE, box_from_pbp=dict(L.STAGE_TABLE["box_from_pbp"], code=(Q.ME,)))
    a = L.code_audit(table)["box_from_pbp"]
    assert {"tools/state/k09_fold.py", "tools/specgen/platform/fold_all.py", "tools/specgen/platform/pbp_versions.py"} <= set(a["reached_not_declared"])
    assert "period_len_ds" in a["_why"]["tools/state/k09_fold.py"] or "FG_TYPES" in a["_why"]["tools/state/k09_fold.py"]


def test_no_stage_reads_a_harness_config_key_it_does_not_declare(lake, made):
    cfg = L.config_audit(lake, made[0][0].game)
    assert set(cfg) == set(Q.PIPELINE)
    assert all(a["read_not_declared"] == [] for a in cfg.values()), cfg
    assert cfg["state_fold"]["keys_read"] > 0 and cfg["lineup_stints"]["keys_read"] == 2       # the two period lengths
    assert F.harness()[1].__class__ is dict                                                    # the recorder is taken off again


def test_every_input_table_of_a_run_is_a_declared_read(fixed):
    g = L.graph_checks(PACK, fixed[0])
    assert g["reads_seen_in_runs_but_not_declared"] == {}


# ------------------------------------------------------------------------------------------- the runner, wrapped
def test_the_lake_holds_the_same_partitions_as_the_lake_of_item_2(root, lake, made):
    q = Q.build_lake(root / "item2", made[0])
    assert Q.content_files(lake) == Q.content_files(q)
    shutil.rmtree(q.root)


def test_an_ingest_manifest_names_its_raw_file_and_a_stage_names_its_games_partition(lake):
    bound = L.bind(lake)
    src = lake.manifest("team_box", bound[("team_box", G1)])["inputs"][0]["source"]
    assert src["table"] == "raw_pulls" and src["address"] == [0] and lake.pulls()[src["pull_id"]]["endpoint"] == "games_teams"
    for table in ("events", "state_transitions", "possessions", "lineup_stints", "team_game_pbp", "game_gate_results"):
        games = [i["source"] for i in lake.manifest(table, bound[(table, G1)])["inputs"] if i["name"] == "games"]
        assert games == [{"table": "games", "output_key": bound[("games", G1)]}], table


def test_every_stage_execution_has_one_complete_record(lake, fixed):
    rr = L.run_record_check(fixed[0], PACK)                                              # the lake with a correction: every stage ran
    assert rr["records_with_a_missing_field"] == 0 and rr["missing_fields"] == {}
    assert rr["stages_of_the_graph_without_a_record"] == list(L.NOT_A_RUNNER_STAGE)       # a served value is logged, not run
    assert rr["by_stage"]["pbp_diff"] == rr["by_stage"]["change_sets"] == 1
    rr = L.run_record_check(lake, PACK)
    assert rr["records_with_a_missing_field"] == 0 and rr["missing_fields"] == {}
    assert rr["version_ids"] == rr["version_ids_that_open_to_their_parts"] > 0
    assert rr["by_stage"][L.REGISTER] >= 5                                              # two pulls and three source files
    one = next(r for r in L.RunIndex(lake).docs if r["stage"] == "state_fold" and r["status"] == "ok")
    assert set(L.run_fields()[0]) <= set(one) and one["dag_node"] == f"state_fold:{one['game_id']}"
    assert one["started_utc"] < one["finished_utc"] and one["cost_usd"] == 0.0 and one["counts"]["untyped_transitions"] == 0
    assert {o["table"] for o in one["outputs"]} == {"state_transitions", "state_segments"} and all(o["bytes"] and o["file_sha256"] for o in one["outputs"])
    assert {i["name"]: i["kind"] for i in one["inputs"]} == {"events": "slice", "games": "slice"} and all(i["n_rows"] for i in one["inputs"])


def test_a_version_id_opens_to_the_files_and_the_values_behind_it(lake):
    m = lake.manifest("state_transitions", L.bind(lake)[("state_transitions", G1)])
    code, cfg = lake.version_doc(m["code_version"]), lake.version_doc(m["config_hash"])
    assert L.id_of_code_doc(code) == m["code_version"] and L.id_of_config_doc(cfg) == m["config_hash"]
    assert ["tools/state/k09_fold.py", dplib.file_sha256(ROOT / "tools/state/k09_fold.py")] in code["files"]
    assert set(cfg) == {"config/state_machine.yaml", "config/invariants.yaml"} and set(cfg["config/invariants.yaml"]) == {"constants"}
    code["files"][0][1] = "0" * 64
    assert L.id_of_code_doc(code) != m["code_version"]


def test_the_pointers_of_one_game_move_together(root, made):
    inputs, sources = made
    lake = L.Lake(root / "together")
    with lake.transaction():
        Q.run_ingest(lake, "games_ingest", G1, [inputs[0].games_row], inputs[0].fetched)
        assert len(lake.pointer_lines("games", G1)) == 1                              # read back inside the run
        assert not (lake.root / "catalog" / "current_pointers").exists()             # nothing on disk yet
    L.build_game(lake, inputs[0], sources["T01"])
    stamps = {lake.pointer_lines(t, G1)[-1]["set_at_utc"] for t in L.BOUND_TABLES if t != "games"}
    assert len(stamps) == 1
    shutil.rmtree(lake.root)


def test_a_second_run_writes_no_file_and_skips_every_stage(root, lake, made):
    work = copy_of(lake, root, "again")
    before, keys = L._paths(work), L.bind(work)
    st = L.rerun(work, made[0])
    assert {s for v in st.values() for s in v.values()} == {"skipped_cached"}
    assert L._paths(work) == before and L.bind(work) == keys


def test_a_planned_second_run_reads_no_partition(root, lake, made, monkeypatch):
    work = copy_of(lake, root, "planned")
    n = len(L.RunIndex(work).docs)

    def no_read(*a, **k):
        raise AssertionError("a planned run read a partition")

    monkeypatch.setattr(work, "read_partition", no_read)
    st = L.rerun_planned(work, made[0])
    assert {s for v in st.values() for s in v.values()} == {"skipped_cached"}
    new = L.RunIndex(work).docs
    assert len(new) - n == sum(len(v) for v in st.values()) and all(r.get("planned") for r in new if r["run_id"] not in {x["run_id"] for x in L.RunIndex(lake).docs})
    assert L.run_record_check(work, PACK)["records_with_a_missing_field"] == 0


def test_a_planned_run_falls_back_to_the_full_run_when_a_version_changed(root, lake, made):
    work = copy_of(lake, root, "planned_changed")
    shadow = L.shadow("code", root / "roots", [(Q.ME, L._append("\n# a comment\n"))])
    with L.versions_from(shadow):
        st = L.rerun_planned(work, made[0])
    assert st["T01"]["box_from_pbp"] == "ok" and st["T01"]["state_fold"] == "skipped_cached"


def test_versions_from_puts_everything_back(root):
    before = (dplib.code_version, dplib.config_hash, L.VERSION_ROOT[0], F.harness()[0], V.stage_versions("state_fold", Q.STAGES))
    shadow = L.shadow("back", root / "roots", [(L.INV_FILE, L._edit(r"^(  bonus_team_foul: )(\d+)", lambda m: m.group(1) + "3"))])
    with L.versions_from(shadow):
        assert F.harness()[1]["bonus_team_foul"] == 3 and L.VERSION_ROOT[0] == shadow
        assert V.stage_versions("state_fold", Q.STAGES)[1] != before[4][1] and V.stage_versions("state_fold", Q.STAGES)[0] == before[4][0]
    assert (dplib.code_version, dplib.config_hash, L.VERSION_ROOT[0], F.harness()[0], V.stage_versions("state_fold", Q.STAGES)) == before
    assert not (ROOT / "roots").exists()


def test_a_failed_stage_leaves_a_record_and_moves_no_pointer(root, made):
    inputs, sources = made
    f = L.forced_failure(inputs[0], sources["T01"], root / "failure")
    assert f["the_stage_raised"] and f["failed_run_records"] == 1 and f["failed_stage"] == "state_fold" and f["failed_record_has_error_and_inputs"]
    assert f["pointers_moved"] == 0 and f["pointer_lines_added"] == 0 and f["raw_pull_kept"]
    assert f["run_records_written_by_the_failed_run"] >= 3                           # the registration, the parse, the stages up to the failure


# ----------------------------------------------------------------------------------------- the lineage of a row
def test_every_row_of_both_snapshots_resolves_to_the_bytes_of_a_raw_file(fixed):
    lake, corrected, store, latest, before = fixed
    for res in (latest, before):
        hops = {}
        for (table, gid) in sorted(res.bound):
            for rid in res.by(table, gid):
                r = res.resolve(table, gid, rid)
                assert r.ok and r.pulls and r.leaves, (table, rid, r.fail, r.at)
                hops[table] = max(hops.get(table, 0), r.hops)
        assert hops == HOPS
    c = store.checked()
    assert c["partitions_hashed"] >= 13 and c["raw_files_hashed"] >= 5 and c["version_ids_recomputed"] > 0


def test_a_row_names_its_input_rows_by_the_class_of_its_table(fixed):
    lake, _, _, res, _ = fixed
    home = next(r for r in res.rows("team_game_pbp", G1) if r["side"] == "home")
    n = lambda col: len([x for x in res.inputs("team_game_pbp", G1, home, col) if x[0] == "row"])     # noqa: E731
    assert (n("fga"), n("fgm"), n("fg3m"), n("oreb"), n("possessions")) == (6, 4, 1, 1, home["possessions"])
    assert res.inputs("team_game_pbp", G1, home, "ftm") == [("part", "events")]                     # a count of 0: the partition
    assert res.inputs("team_game_pbp", G1, home, "largest_lead") == [("part", "events")]            # an extreme: every event
    tr = res.rows("state_transitions", G1)
    assert [t["ttype"] for t in tr if t["source_event_id"] is None][0] == "T00"
    assert all(res.inputs("state_transitions", G1, t) == [("row", "games", G1)] for t in tr if t["source_event_id"] is None)
    for p in res.rows("possessions", G1):
        ids = [x[2] for x in res.inputs("possessions", G1, p)]
        assert ids[0] == p["start_transition_id"] and ids[-1] == p["end_transition_id"]            # the range is closed
    p6 = next(r for r in res.rows("player_game_pbp", G1) if r["player_id"] == 6)
    assert [x[1] for x in res.inputs("player_game_pbp", G1, p6, "seconds_played")] == ["lineup_stints"]
    assert res.resolve("team_game_pbp", G1, home["row_id"], "fga").hops == 3 and len(res.resolve("team_game_pbp", G1, home["row_id"], "fga").leaves) == 6


def test_a_partition_two_versions_share_resolves_to_the_pull_of_the_snapshot(fixed):
    _, corrected, _, latest, before = fixed
    old, new = corrected[G1]["pulls"]
    assert latest.bound[("lineup_stints", G1)] == before.bound[("lineup_stints", G1)]             # the correction did not touch it
    assert latest.bound[("events", G1)] != before.bound[("events", G1)]
    rid = next(iter(latest.by("lineup_stints", G1)))
    assert before.resolve("lineup_stints", G1, rid).pulls & {old, new} == {old}
    assert latest.resolve("lineup_stints", G1, rid).pulls & {old, new} == {new}
    o = L.old_version_test(fixed[0], latest, {G1: before}, corrected)
    assert o["rows_of_the_snapshot_before"]["sampled"] == o["rows_of_the_snapshot_before"]["resolved"] > 0
    assert o["rows_of_the_snapshot_before"]["reach_the_new_pull"] == 0 and o["rows_of_the_current_snapshot"]["reach_the_old_pull"] == 0
    assert o["partitions_bound_by_both_snapshots"] >= 3 and o["of_them_resolving_to_a_different_pull_in_each_snapshot"] > 0


def test_a_snapshot_that_mixes_two_versions_does_not_resolve(fixed):
    _, _, store, latest, before = fixed
    mixed = dict(latest.bound)
    mixed[("events", G1)] = before.bound[("events", G1)]                                           # old events under the new fold
    res = L.Resolver(store, mixed)
    rid = next(iter(res.by("state_transitions", G1)))
    r = res.resolve("state_transitions", G1, rid)
    assert not r.ok and r.fail == "no_run_gave_this_output_from_these_inputs"


def _break(lake, what):
    bound = L.bind(lake)
    if what == "partition_hash":
        p = lake.part_path("events", bound[("events", G1)], G1)
        p.write_bytes(L._flip(p.read_bytes(), 40, 1))
    elif what == "run_record":
        run = lake.manifest("events", bound[("events", G1)])["first_run_id"]
        next(lake.root.glob(f"catalog/stage_runs/*/{run}.json")).unlink()
    elif what == "code_version":
        p = lake.root / "catalog" / "versions" / f"{lake.manifest('events', bound[('events', G1)])['code_version']}.json"
        doc = json.loads(p.read_text())
        doc["files"][0][1] = "0" * 64
        p.write_text(json.dumps(doc))
    elif what == "config_hash":
        (lake.root / "catalog" / "versions" / f"{lake.manifest('events', bound[('events', G1)])['config_hash']}.json").unlink()
    elif what in ("raw_hash", "raw_row"):
        pull = next(p for p in lake.cat("raw_pulls") if p["game_id"] == G1)
        rows = json.loads(gzip.decompress((lake.root / pull["body_path"]).read_bytes()))
        rows[3]["playText"] = "another made-up line"
        body = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        (lake.root / pull["body_path"]).write_bytes(gzip.compress(body, mtime=0))
        if what == "raw_row":                                                                      # the pull row is forged to match the new bytes
            p = lake.root / "catalog" / "raw_pulls.jsonl"
            p.write_text(p.read_text().replace(pull["sha256"], dplib.sha256_hex(body)))


@pytest.mark.parametrize("what, at", [("partition_hash", "events"), ("run_record", "events"), ("code_version", "events"), ("config_hash", "events"),
                                      ("raw_hash", "pbp_plays"), ("raw_row", "pbp_plays")])
def test_a_broken_hop_is_found_and_named(root, lake, what, at):
    work = copy_of(lake, root, f"broken_{what}")
    events = L.Resolver(L.Store(work), L.bind(work)).by("events", G1)                              # read before the break
    _break(work, what)
    res = L.Resolver(L.Store(work), L.bind(work))
    rid = next(k for k, e in events.items() if e["source_play_id"].endswith("0004")) if what.startswith("raw") else next(iter(events))
    r = res.resolve("events", G1, rid)
    assert not r.ok and (r.fail, r.at) == (what, at)
    if what == "partition_hash":                                                                   # a row above the broken partition names it
        above = res.resolve("state_transitions", G1, next(k for k, t in res.by("state_transitions", G1).items() if t["source_event_id"]))
        box = res.resolve("team_game_pbp", G1, next(iter(res.by("team_game_pbp", G1))))
        assert (above.fail, above.at, box.fail, box.at) == ("partition_hash", "events", "partition_hash", "events")
    other = res.resolve("events", G2, next(iter(res.by("events", G2))))
    assert other.ok or what in ("code_version", "config_hash")               # a version is shared by the games; a file, a run and a raw row are not
    if what == "raw_row":                                                                          # one row of the file was changed, not the others
        fine = next(k for k, e in events.items() if e["source_play_id"].endswith("0002"))
        assert res.resolve("events", G1, fine).ok


def test_an_ingest_row_is_made_again_from_the_raw_file(root, lake):
    res = L.Resolver(L.Store(lake), L.bind(lake))
    assert all(res.resolve(t, G1, rid).ok for t in L.INGEST_TABLES for rid in res.by(t, G1))
    work = copy_of(lake, root, "broken_ingest")
    man = work.key_dir("team_box", L.bind(work)[("team_box", G1)]) / "_manifest.json"
    doc = json.loads(man.read_text())
    doc["inputs"][0]["source"] = {"table": "raw_file"}                                             # as item 2 wrote it before the hook
    man.write_text(json.dumps(doc))
    r = L.Resolver(L.Store(work), L.bind(work)).resolve("team_box", G1, next(iter(res.by("team_box", G1))))
    assert not r.ok and r.fail == "raw_file_not_registered"


# ------------------------------------------------------------------------------------------- the 1 % test
def test_the_sample_is_seeded_by_the_table_and_never_smaller_than_the_minimum():
    ids = [("g", i) for i in range(10_000)]
    a, b = L.draw(ids, "events"), L.draw(list(reversed(ids)), "events")
    assert a == b and len(a) == 100 and len(set(a)) == 100
    assert L.draw(ids, "possessions") != a
    assert len(L.draw(ids[:500], "events")) == dplib.P("lineage_sample_min_rows", PACK) and L.draw(ids[:7], "events") == sorted(ids[:7], key=dplib.canonical_json)


def _served(lake, session=None):
    session = session or Q.Session(lake)
    layer = Q.Layer(session)
    for mid, grain in Q.first_binding_calls(PACK):
        layer.metric(mid, grain, consumer=L.CONSUMER)
    return session, layer


def test_the_sample_test_resolves_every_table_of_the_stage_graph(root, fixed, made):
    lake, corrected, store, latest, before = fixed
    session, layer = _served(lake)
    values = L.Values(store, session, layer, latest)
    cross = {gi.game["game_id"]: L.cross_check_game(latest, gi.game["game_id"], gi.game) for gi in made[0]}
    s = L.sample_test(lake, store, latest, {G1: before}, values, cross)
    written = {t for st in LN["stage_graph"]["stages"] for t in st["writes"]}
    assert set(s["per_table"]) == written and s["tables"] == s["tables_with_every_sampled_row_resolved"] == len(written)
    assert s["sampled"] == s["resolved"] and all(t["unresolved_by_hop"] == {} for t in s["per_table"].values())
    assert {t for t, v in s["per_table"].items() if "sampled_in_the_cross_check" in v} == {"possessions", "chances", "lineup_stints", "team_game_pbp", "player_game_pbp"}
    assert all(v.get("sampled_whose_inputs_differ_from_brute_force", 0) == 0 for v in s["per_table"].values())
    assert s["per_table"]["metric_value_log"]["n_rows"] > 50 and s["per_table"]["change_sets"]["n_rows"] > 0 and s["per_table"]["pbp_diffs"]["n_rows"] > 0
    assert {t: v["lineage_class"] for t, v in s["per_table"].items()} == {t: L.CLASS_OF[t] for t in written}
    assert set(L.CLASS_OF.values()) == set(LN["lineage_classes"]) - {"carried"}


# ---------------------------------------------------------------------------- the brute-force list (cross-check)
def test_the_lineage_rules_equal_the_brute_force_lists_for_every_row(fixed, made):
    _, _, _, res, _ = fixed
    for gi in made[0]:
        x = L.cross_check_game(res, gi.game["game_id"], gi.game)
        assert x["bad"] == [] and all(x["row_ok"].values())
        c = x["counts"]
        for t in ("possessions", "chances", "lineup_stints"):
            assert c[f"{t}.n_rows"] == c[f"{t}.own_inputs_equal_the_rule"] > 0 and c[f"{t}.edges_by_the_rule"] == c[f"{t}.edges_by_brute_force"]
            assert c[f"{t}.inputs_after_the_row"] == 0 and c[f"{t}.earlier_inputs_that_change_a_column_of_the_rows_own"] == 0
            assert c[f"{t}.stage_run_again_equals_the_stored_rows"] == 1
        for t in ("team_game_pbp", "player_game_pbp"):
            assert c[f"{t}.n_rows"] == c[f"{t}.rows_with_every_cell_equal"] > 0 and c[f"{t}.stage_run_again_equals_the_stored_rows"] == 1
        assert c["lineup_stints.outputs_changed_by_an_unread_segment"] == 0 and c["possessions.rows_with_a_carried_input"] > 0


def test_a_range_read_half_open_is_found_by_the_cross_check(fixed, made):
    _, _, store, res, _ = fixed
    half = L.Resolver(store, res.bound, closed=False)
    x = L.cross_check_game(half, G1, made[0][0].game)
    c = x["counts"]
    assert c["possessions.own_inputs_equal_the_rule"] < c["possessions.n_rows"] and c["chances.own_inputs_equal_the_rule"] < c["chances.n_rows"]
    assert all(b["only_brute"] and not b["only_rule"] for b in x["bad"] if b["table"] == "possessions")     # the closing transition is missing


def test_a_side_carried_in_from_an_earlier_transition_is_a_carried_input(fixed, made):
    _, _, _, res, _ = fixed
    game = made[0][1].game                                                    # the second game holds two possessions in a row for one side
    opened = {r[0]: r[3] for r in V.poss_slice(res.rows("state_transitions", G2))}
    late = [p for p in res.rows("possessions", G2) if p["side"] in ("home", "away") and "possession_team" not in opened[p["start_transition_id"]]]
    assert len(late) == 1 and "side" in L.CARRIED["possessions"]
    dep = L.brute_possessions(G2, res.rows("state_transitions", G2))
    d = dep["dep"]["possessions"][late[0]["possession_key"]]
    order, start = dep["order"], late[0]["start_transition_id"]
    earlier = {t for t in d["gone"] | d["carried"] if order[t] < order[start]}
    assert any("possession_team" in opened.get(t, {}) for t in earlier) and not {t for t in d["own"] if order[t] < order[start]}
    c = L.cross_check_game(res, G2, game)["counts"]
    assert c["possessions.side_not_set_by_the_opening_transition"] == 1 and c["possessions.own_inputs_equal_the_rule"] == c["possessions.n_rows"]


# ------------------------------------------------------------------------------------------ served values
def test_a_logged_value_is_found_again_and_resolves(root, lake):
    work = copy_of(lake, root, "values")
    session, layer = _served(work)
    store = L.Store(work)
    values = L.Values(store, session, layer)
    log = [r for r in work.cat("metric_value_log") if r["status"] in L.SERVED]
    assert len(log) > 50 and session.snapshot_id in work.snapshots()
    assert sorted(work.snapshots()[session.snapshot_id]["bound"]) == sorted([t, g, V.PASS, k] for (t, g), k in session.bound.items())
    res = [values.resolve(r) for r in log]
    assert all(r.ok for r in res), Counter((r.fail, r.at) for r in res if not r.ok)
    assert max(r.hops for r in res) == 7                                                   # value, box row, stint, segment, transition, event, play row, pull
    one = next(r for r in log if r["metric_id"] == "M-SHOOT-003" and r["entity_keys"] == {"game_id": G1, "team_id": "11"})
    assert values.resolve(one).hops == 5 and values.find(one)[0]["box_source"] == "official"
    for change, why in (({"value": 99.0}, "value_differs_from_the_log"), ({"binding_hash": "qs-0000000000000000"}, "binding_text_changed"),
                        ({"snapshot_id": "sn-0000000000000000"}, "snapshot_not_open"), ({"lineage_handle": "mv-0000000000000000"}, "handle_not_reproduced")):
        r = values.resolve(dict(one, **change))
        assert not r.ok and r.fail == why


def test_the_trace_of_a_value_reaches_the_raw_rows_a_direct_count_gives(root, lake, made):
    work = copy_of(lake, root, "trace")
    store = L.Store(work)
    t = L.trace_test(work, store, made[0], made_up=True)
    assert t["game"] == "T01" and t["traces_equal_to_the_independent_count"] == len(t["traces"]) == 3
    count, ratio, player = t["traces"]
    assert count["value"] == 6 and count["n_by_table"] == {"events": 6, "pbp_plays": 6, "raw_pulls": 6, "team_game_pbp": 1}
    assert [x["position"] for x in count["raw_lines"]] == [2, 5, 16, 20, 22, 24] and count["raw_lines"][0]["made_up_line"] == "h2 makes three point jumper"
    assert ratio["value"] == 75.0 and ratio["component_values"] == {"c_fg3m": 1, "c_fga": 6, "c_fgm": 4}
    assert {k: v["raw_rows_reached"] for k, v in ratio["independent"].items()} == {"c_fg3m": 1, "c_fga": 6, "c_fgm": 4}
    assert all(v["same_rows"] and v["value_equals_the_count"] for tr in t["traces"] for v in tr["independent"].values())
    assert player["grain"] == "player_game" and player["n_by_table"]["player_game_pbp"] == 1
    assert count["hops_from_the_value_to_the_raw_pull"] == 4 and count["conditioned_on"] == ["game_gate_results", "games"]
    off = t["official_box_trace"]
    assert off["box_source"] == "official" and off["n_by_table"] == {"raw_pulls": 1, "team_box": 1} and off["equal"]
    assert off["hops_from_the_value_to_the_raw_pull"] == 2 and off["raw_lines"][0]["file"] == "made-up games_teams file"
    dplib.assert_public_safe(t)
    assert (work.root.parent / "traces_PRIVATE.json").exists()


def test_the_made_up_trace_is_built_from_nothing_and_is_safe_to_publish(root):
    t = L.made_up_trace()
    dplib.assert_public_safe(t)
    assert t["value"] == 75.0 and t["status"] == "below_min_n" and "NULLIF(c_fga, 0)" in t["compiled_sql"] and len(t["raw_lines"]) == 6
    assert not (L.scratch() / "made_up").exists()


# ------------------------------------------------------------------------------------------------ the tamper test
def test_verify_names_exactly_the_changed_file(root, lake):
    work = copy_of(lake, root, "verify")
    assert L.verify(work)["mismatches"] == [] and L.verify(work)["files_checked"] == len(work.partitions()) + len(work.cat("raw_pulls"))
    pull = next(p for p in work.cat("raw_pulls") if p["game_id"] == G2)
    path = work.root / pull["body_path"]
    path.write_bytes(L._flip(path.read_bytes(), 30, 0))
    assert L.verify(work)["mismatches"] == [pull["body_path"]]


def test_a_partition_another_version_also_gave_is_not_flagged(fixed):
    lake, corrected, _, latest, before = fixed
    old, new = corrected[G1]["pulls"]
    prod, edges = L.producers(lake), L.lineage_edges(lake)
    shared = ("part", "lineup_stints", latest.bound[("lineup_stints", G1)])
    for pull, mine, other in ((old, before, latest), (new, latest, before)):
        flagged, reach = L.affected(prod, ("pull", pull)), L.descendants(edges, ("pull", pull))
        assert shared not in flagged and shared in reach and flagged < reach
        assert ("part", "events", mine.bound[("events", G1)]) in flagged and ("part", "events", other.bound[("events", G1)]) not in flagged
        assert ("part", "player_game_pbp", other.bound[("player_game_pbp", G1)]) in reach - flagged       # reached through the shared stints only
        assert all(lake.manifest(n[1], n[2])["game_id"] == G1 for n in reach)


def test_the_tamper_trials_find_one_file_and_flag_one_pull(root, fixed, made):
    lake, corrected, _, _, _ = fixed
    t = L.tamper_test(lake, root / "tamper", made[0], made[1], corrected, trials=3)
    assert t["mismatches_before_any_change"] == t["mismatches_after_every_file_is_put_back"] == 0 and len(t["trials"]) == 9
    for tr in t["trials"]:
        assert tr["hash_mismatches"] == 1 and tr["the_changed_file_is_the_mismatch"] and tr["partitions_flagged_of_another_game"] == 0
        assert tr["partitions_reachable_of_another_game"] == 0 and tr["partitions_flagged"] <= tr["partitions_reachable"]
        if tr["mode"] == "partition_file":
            assert tr["flagged_in_tables_below_in_the_stage_graph"] is True
        else:
            assert tr["flagged_equal_the_expected_set"] is True
        if tr.get("changed_bytes_read_as_json"):
            assert tr["registered_as_a_new_pull"] and tr["older_files_changed"] == 0
    assert not (root / "tamper").exists()


# -------------------------------------------------------------------------------------------- selective re-run
def test_a_change_runs_the_stages_that_declare_it_and_nothing_else(root, fixed, made):
    lake, corrected, _, _, _ = fixed
    turns = {"T01": V.KINDS.index("recredit_rebound")}
    s = L.selective_rerun(lake, made[0], made[1], turns, root / "selective")
    assert set(s) == {sc["id"] for sc in L.SCENARIOS}
    for sc in s.values():
        assert sc["declaring_stage_not_run"] == sc["stage_run_without_a_reason"] == sc["stage_skipped_with_a_changed_input"] == 0, sc
        assert sc["current_partitions_equal_to_a_clean_build"] == sc["current_partitions_compared"] > 0, sc
    assert s["comment_and_undeclared_key"]["stages_run"] == 0
    assert s["config_key_of_the_gate"]["stages_run_by_stage"] == {"game_gate": 2}
    fold = s["config_key_of_the_fold"]
    assert set(fold["stages_run_by_stage"]) == {"state_fold", "game_gate"} and fold["stages_that_declare_the_change"] == ["game_gate", "state_fold"]
    assert set(s["code_file_of_item_2"]["stages_run_by_stage"]) == {"games_ingest", "team_box_ingest", "player_box_ingest", "game_gate", "box_from_pbp"}
    assert set(s["code_file_of_the_harness"]["stages_run_by_stage"]) == {"events_from_pbp", "state_fold", "game_gate", "lineup_stints", "box_from_pbp"}
    # the gate row carries the state version, which is the key of the fold: a new key above is new content here
    assert s["code_file_of_the_harness"]["outputs_of_the_stages_run"] == {"content_changed": 2, "same_content_under_a_new_key": 8}
    assert L.declaring([("config", L.INV_FILE, "constants.half_length_s")]) == {"state_fold", "game_gate", "lineup_stints", "box_from_pbp"}


# ----------------------------------------------------------------------------------------------- the storage cost
def test_the_storage_cost_is_counted_per_table_and_the_edge_table_beside_it(root, fixed):
    lake, _, _, res, _ = fixed
    o = L.overhead(lake, res, root / "edges")
    assert set(o["per_table"]) == set(L.BOUND_TABLES)
    ev = o["per_table"]["events"]
    assert ev["key_column_bytes"] == sum(ev["key_column_bytes_by_column"].values()) > 0 and ev["manifest_bytes"] > 0
    assert o["per_table"]["team_game_pbp"]["key_column_bytes"] == 0                             # class rule: grain keys only
    n = sum(len(res.by(t, g)) for (t, g) in res.bound)
    assert o["total"]["n_rows"] == n and o["edge_table_rejected_option"]["edges"] > n
    assert o["total"]["key_column_bytes_that_exist_only_for_lineage"] == o["per_table"]["pbp_plays"]["key_column_bytes_by_column"]["row_sha256"]
    assert L.manifest_chain(lake, "player_game_pbp", res.bound[("player_game_pbp", G1)]) == 5 and L.manifest_chain(lake, "pbp_plays", res.bound[("pbp_plays", G1)]) == 1


# ------------------------------------------------------------------------------------------- the pack and the results
# ------------------------------------------------------------------------------------ review loop 1 (2 Dec 2026)
def test_a_run_record_carries_the_field_names_of_the_change_set(lake):
    """PT-12. The record named three things otherwise than the spec, and the check read the prototype's own names."""
    fields, in_fields, out_fields = L.run_fields()
    spec = {c["column"]: c for c in dplib.load_changes()["new_tables"]["stage_runs"]["columns"]}
    assert fields == tuple(spec) and "output_key" in fields and "n_code_files_not_at_commit" in fields
    assert in_fields == ("name", "key", "n_rows", "kind", "source") and out_fields == ("table", "output_key", "n_rows", "bytes", "content_hash", "file_sha256")
    docs = L.RunIndex(lake).docs
    assert docs
    for r in docs:
        assert set(fields) <= set(r) and isinstance(r["planned"], bool), r["stage"]
        assert "git_files_not_at_commit" not in r
        assert all(set(in_fields) <= set(i) and "rows" not in i for i in r["inputs"]), r["stage"]
        assert all(set(out_fields) <= set(o) and "rows" not in o for o in r["outputs"] if o["table"] in V.TABLES), r["stage"]
    assert set(PACK["lineage"]["schemas"]["tables"]["stage_runs"]["columns"]) == set(fields)


def test_the_run_record_check_counts_a_name_the_spec_does_not_have(root, lake):
    work = copy_of(lake, root, "record_names")
    assert L.run_record_check(work, PACK)["records_with_a_missing_field"] == 0
    path = next(p for p in sorted(work.root.glob("catalog/stage_runs/*/*.json")) if json.loads(p.read_text())["stage"] == "state_fold")
    doc = json.loads(path.read_text())
    doc["inputs"] = [{("rows" if k == "n_rows" else k): v for k, v in i.items()} for i in doc["inputs"]]      # the old name of the prototype
    del doc["planned"]
    path.write_text(json.dumps(doc))
    rr = L.run_record_check(work, PACK)
    assert rr["records_with_a_missing_field"] == 1
    assert rr["missing_fields"] == {"inputs.n_rows": len(doc["inputs"]), "planned": 1, "planned_is_not_a_bool": 1}
    assert rr["fields_checked"] == {"record": 22, "of_an_input": 5, "of_an_output": 6, "named_by": "schema/platform_changes.yaml, new table stage_runs"}


def test_a_value_that_left_a_row_out_resolves_from_the_rows_it_read(root, lake):
    """PA-04, read back by lineage: the game without the publisher's possessions was not aggregated, so it is no
    input of the season value; the components add up again from the one row that was read."""
    work = copy_of(lake, root, "left_out")
    session = Q.Session(work)
    layer = Q.Layer(session)
    a = next(x for x in layer.metric("M-TEFF-018", "team_season", variant="source_possessions", consumer=L.CONSUMER) if x["keys"]["team_id"] == 11)
    assert a["n_rows"] == 2 and a["n_rows_left_out"] == 1 and a["value"] is not None
    values = L.Values(L.Store(work), session, layer)
    log = next(r for r in work.cat("metric_value_log") if r["lineage_handle"] == a["lineage_handle"])
    assert values.resolve(log).ok
    rows, again = values.grain_rows(*values.find(log))
    assert [r["game_id"] for r in rows] == [G1] and again["points"] == a["components"]["points"]



def test_the_pack_block_names_what_the_prototype_implements():
    assert LN["prototype"]["tool"].startswith("tools/specgen/platform/lineage.py")
    assert set(ACC) == {f"ACC-DP-LN-{i}" for i in range(1, 11)}
    for name in ("lineage_sample_share", "lineage_sample_min_rows", "lineage_sample_seed", "lineage_max_hops", "lineage_overhead_cap_share",
                 "skip_time_share", "tamper_trials", "run_time_tolerance_share"):
        assert name in L.params(PACK), name
    assert set(L.CARRIED) == {"possessions", "chances", "lineup_stints"}
    assert {s["id"] for s in LN["stage_graph"]["stages"]} == set(L.STAGE_TABLE) | set(L.NOT_A_RUNNER_STAGE)


def test_the_results_file_holds_every_acceptance_row_and_the_pack_says_the_same():
    if not RESULT.exists():
        pytest.skip("results/platform_test/lineage.json is not written yet")
    r = json.loads(RESULT.read_text(encoding="utf-8"))
    dplib.assert_public_safe(r)
    assert set(r["acceptance"]) == set(ACC)
    for aid, row in r["acceptance"].items():
        assert ACC[aid]["status"] == row["status"], aid
        assert ACC[aid]["results"].startswith("results/platform_test/lineage.json#"), aid
    assert all(c.startswith("P") and len(c) == 3 for c in r["scope"]["codes"])
    s = r["sample_test"]
    assert s["tables"] == s["tables_with_every_sampled_row_resolved"] == 18 and s["sampled"] == s["resolved"]
    assert r["cross_check"]["all_rows_whose_inputs_differ"] == 0 and r["rebuild"]["paths_only_in_one_build"] == 0


def test_the_results_file_holds_no_row_level_value():
    if not RESULT.exists():
        pytest.skip("results/platform_test/lineage.json is not written yet")
    text = RESULT.read_text(encoding="utf-8")
    for token in ("sn-", "qs-", "mv-", "ok-", "sv-", "pl-", "tr-", "run-2", "game_id="):
        assert token not in text, token


# ---------------------------------------------------------------------------------- real data (skipped when absent)
HELD = dplib.discover_games()
needs_private = pytest.mark.skipif(len(HELD) == 0, reason="the private play-by-play is absent")


@needs_private
def test_smoke_two_held_games_through_every_check(monkeypatch):
    monkeypatch.delenv(dplib.PRIVATE_ENV, raising=False)            # the held games, not the made-up root of this module
    r = L.run_all([HELD[0].code, HELD[1].code], write=False, clean_builds=False)
    assert r["scope"]["games"] == 2 and r["scope"]["source_files_registered"] == 3
    a = r["acceptance"]
    for aid in ("ACC-DP-LN-1", "ACC-DP-LN-2", "ACC-DP-LN-3", "ACC-DP-LN-4", "ACC-DP-LN-7", "ACC-DP-LN-8"):
        assert a[aid]["status"] == "met", (aid, a[aid]["number"])
    assert r["sample_test"]["sampled"] == r["sample_test"]["resolved"] and r["cross_check"]["all_rows_whose_inputs_differ"] == 0
    assert r["rebuild"]["paths_only_in_one_build"] == 0 and r["rebuild"]["second_run_as_written"]["files_written"] == 0


@needs_private
def test_smoke_the_results_file_names_the_held_games_by_code_only():
    if not RESULT.exists():
        pytest.skip("results/platform_test/lineage.json is not written yet")
    r = json.loads(RESULT.read_text(encoding="utf-8"))
    dplib.assert_public_safe(r, HELD.forbidden_strings())
    assert r["scope"]["games"] == len(HELD) and r["scope"]["codes"] == [g.code for g in HELD]
