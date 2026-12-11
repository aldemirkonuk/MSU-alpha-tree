"""Slice E2: the acceptance rows of the lake and the query layer, measured on production code.

  OMP_NUM_THREADS=1 PYTHONPATH=src ~/MSU-Alpha-3-private/venv-product/bin/python tools/product/e2_measure.py --write

The games are the first 37 held games (the games of the platform pack), read as a census: nothing is fitted or
chosen here. Scratch lakes go to ~/MSU-Alpha-3-private/work/stream_e/build-E2/measure/. The result
(results/product/E2.json) holds counts and game codes only.

This is a tool, not production code. It imports the reference prototypes of the build freeze as the oracle and
lets their check functions drive the production classes: the second computation in pandas, the focus views of item
1, the brute-force lineage lists, the synthetic corrections and the SQLite shim (the second engine of ACC-DP-QL-11)
are the prototype's; the lake, the runner, the session, the compiler, the entry point and the resolver are
src/msu_alpha/lake. src/ never imports this file.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (REPO / "src", REPO / "tools" / "specgen" / "platform", REPO / "tools" / "state"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import dplib as D  # noqa: E402  (oracle)
import lineage as L  # noqa: E402  (oracle)
import pbp_versions as PV  # noqa: E402  (oracle)
import query_layer as Q  # noqa: E402  (oracle)

from msu_alpha import state as S  # noqa: E402
from msu_alpha.lake import bindings as B  # noqa: E402
from msu_alpha.lake import catalog, held, keys, parquet, paths, query, runner, split, st_ingest, st_parse, stages  # noqa: E402
from msu_alpha.lake import lineage as PL  # noqa: E402
from msu_alpha.lake.catalog import Lake  # noqa: E402

FIRST_BATCH = 37
RESULT = REPO / "results" / "product" / "E2.json"
COMMAND = "OMP_NUM_THREADS=1 PYTHONPATH=src ~/MSU-Alpha-3-private/venv-product/bin/python tools/product/e2_measure.py --write"
NOT_IN_THIS_SLICE = ("pbp_diff", "change_sets", "metric_serving")
KEEP = {}


def work_root() -> Path:
    return held.private_root() / "work" / "stream_e" / "build-E2" / "measure"


# ------------------------------------------------------------------------------- production under the oracle's checks
class _Proxy:
    """A module with some names replaced; every other name is the module's."""

    def __init__(self, real, **over):
        self.__dict__.update(_real=real, _over=over)

    def __getattr__(self, name):
        over = self.__dict__["_over"]
        return over[name] if name in over else getattr(self.__dict__["_real"], name)


def build_lake(root, inputs, fresh=True, repo=None) -> Lake:
    root = paths.ensure_private(root)
    if fresh and root.exists():
        shutil.rmtree(root)
    lake = Lake(root)
    rep = runner.Runner(lake, repo).build(inputs, planned=False)
    bad = {c: r["error"] for c, r in rep.items() if "error" in r}
    if bad:
        raise RuntimeError(f"{len(bad)} games failed to build: {sorted(bad)[:5]}")
    return lake


def build_game(lake, gi, body=None, fetched=None, slot="first") -> dict:
    return {"pull": runner.Runner(lake).build_game(gi, body, fetched, slot)}


def patch() -> None:
    """The prototype's check functions now build, open and ask production code."""
    if KEEP:
        return
    KEEP.update(Session=Q.Session, Layer=Q.Layer, Compiler=Q.Compiler)
    Q.Session, Q.Layer, Q.Compiler = query.Session, query.Layer, B.Compiler
    Q.NotBuilt, Q.CallError, Q.BindingError = query.NotBuilt, B.CallError, B.BindingError
    Q.build_lake, Q.build_game, Q.lake_games = build_lake, build_game, lambda lake: lake.games()
    Q.sql_views, Q.sql_macros, Q.BINDINGS_FILE = B.sql_views, B.sql_macros, B.BINDINGS_FILE
    Q.PV = _Proxy(PV, Lake=Lake)
    L.Values, L.Store, L.Resolver, L.Res, L.trace, L._join = PL.Values, PL.Store, PL.Resolver, PL.Res, PL.trace_answer, PL._join
    L.CROSS_TABLES, L.BOUND_TABLES = (), query.BOUND_TABLES


def load_inputs(first=FIRST_BATCH, codes=None) -> tuple:
    games = held.discover()
    records = held.load_records()
    games = games[:first] if first else games
    forbidden = held.forbidden_strings(games, records)      # ids and names of the games measured (a name of another
    #                                                         game can be an everyday word; long digit strings are refused anyway)
    inputs = runner.load_inputs(codes, games=games)
    for gi in inputs:                                   # what the publisher shows, for the reference check (tool only)
        pub = {}
        s = gi.sources.get("team_box_ingest")
        if s:
            t = s.file.rows[s.address[0]]
            pub[("team", t["teamId"])] = dict(t["teamStats"], pace=t.get("pace"))
            pub[("team", t["opponentId"])] = dict(t["opponentStats"], pace=t.get("pace"))
        s = gi.sources.get("player_box_ingest")
        for i in (s.address if s else []):
            for p in s.file.rows[i].get("players") or []:
                pub[("player", p.get("athleteId"))] = p
        gi.published = pub
    return inputs, forbidden


def sets_of(inputs) -> dict:
    """How many of the games are in each set of the frozen split (codes are not listed by set)."""
    try:
        reg = split.load()
    except (OSError, ValueError):
        return {"register": "absent"}
    c = Counter(split.set_of(reg, held.SOURCE, gi.source_game_id) or "not_assigned" for gi in inputs)
    return dict(sorted(c.items()))


# ---------------------------------------------------------------------------------------------------- the lake
def lake_checks(lake: Lake) -> dict:
    """N-EN-27: a manifest on every partition, a pointer for every (table, game), the file equal to its manifest."""
    parts = lake.partitions()
    with_manifest = equal = missing = 0
    by_table, bytes_ = Counter(), 0
    for p in parts:
        table, key, gid = paths.part_of(lake.root, p)
        man = lake.manifest(table, key)
        by_table[table] += 1
        bytes_ += p.stat().st_size
        if man and man["game_id"] == gid:
            with_manifest += 1
            equal += int(parquet.n_rows(p) == man["n_rows"] and keys.file_sha256(p) == man["file_sha256"])
        missing += int(not lake.pointer_lines(table, gid))
    return {"partitions": len(parts), "partitions_with_manifest": with_manifest, "partitions_file_equals_manifest": equal,
            "partitions_without_a_pointer": missing, "partitions_by_table": dict(sorted(by_table.items())), "bytes": bytes_,
            "games": len(lake.games()), "raw_files": len(lake.raw_files())}


def duplicate_ids(lake: Lake) -> int:
    n = 0
    for (table, gid), key in query.bind(lake)[0].items():
        idc = parquet.TABLES[table].get("id")
        if idc:
            ids = [r[idc] for r in lake.read_partition(table, key, gid)]
            n += len(ids) - len(set(ids))
    return n


def check_build(root: Path, inputs: list) -> tuple:
    warm = runner.Runner(Lake(root / "lake_warm"))                  # what a process pays once is paid before the clock starts:
    for sid in stages.STAGES:                                       # the packs are parsed, the code files hashed, git asked
        warm.versions(sid)
    catalog.git_state(())
    st_parse.load_field_classes(REPO)
    S.load_machine(REPO)
    t0 = time.perf_counter()
    lake = build_lake(root / "lake", inputs)
    build_s = time.perf_counter() - t0
    runs = lake.runs()
    in_records = sum(r["duration_s"] for r in runs)
    lake_b = build_lake(root / "lake_b", inputs)
    fa, fb = lake.content_files(), lake_b.content_files()
    ra, rb = lake.raw_files(), lake_b.raw_files()
    shutil.rmtree(lake_b.root)
    out = lake_checks(lake)
    out.update({"second_clean_build_partitions": len(fb),
                "partitions_with_equal_path_and_bytes_in_two_clean_builds": sum(1 for k, v in fa.items() if fb.get(k) == v),
                "paths_only_in_one_build": len(set(fa) ^ set(fb)),
                "raw_files_with_equal_path_and_bytes_in_two_clean_builds": sum(1 for k, v in ra.items() if rb.get(k) == v),
                "duplicate_row_ids": duplicate_ids(lake)})
    rerun = {}
    for name, planned in (("planned_from_pointers_and_manifests", True), ("every_slice_hashed_again", False)):
        l2 = Lake(lake.root)                                         # a new process would start like this: no cache
        r2 = runner.Runner(l2)
        n_runs = len(list(l2.root.glob("catalog/stage_runs/*/*.json")))
        t1 = time.perf_counter()
        rep = r2.build(inputs, planned=planned)
        dt = time.perf_counter() - t1
        st = Counter(s for r in rep.values() for s in r.get("stages", {}).values())
        rerun[name] = {"stage_executions": sum(st.values()), "skipped_cached": st["skipped_cached"], "ran": st["ok"],
                       "games_with_an_error": sum(1 for r in rep.values() if "error" in r),
                       "partitions_written": r2.files_written, "pointer_lines_added": getattr(l2, "pointer_lines_added", 0),
                       "run_records_added": len(list(l2.root.glob("catalog/stage_runs/*/*.json"))) - n_runs,
                       "seconds": round(dt, 3), "share_of_the_first_build": round(dt / build_s, 4)}
    after = Lake(lake.root)
    rerun["content_files_unchanged_after_both_reruns"] = after.content_files() == fa and after.raw_files() == ra
    rerun["skip_time_share_cap"] = L.params()["skip_time_share"]
    timing = {"first_build_s": round(build_s, 3), "per_game_s": round(build_s / len(inputs), 4),
              "sum_of_run_record_durations_s": round(in_records, 3), "share_of_the_wall_time_inside_run_records": round(in_records / build_s, 4),
              "tolerance_share": L.params()["run_time_tolerance_share"]}
    return Lake(lake.root), out, rerun, timing


def check_direct_fold(lake: Lake, inputs: list) -> dict:
    """The lake path (events, then the fold) against the fold of the raw rows (slice E1), game by game."""
    m, gp = S.load_machine(), S.load_gate_params()
    c, status, lineup = Counter(), Counter(), Counter()
    try:
        reg = split.load()
    except (OSError, ValueError):
        reg = None
    for gi in inputs:
        gid = gi.game_id
        f = S.fold_game(gi.game, json.loads(gi.body), m)
        row = S.game_gate(f, gp)
        tr = lake.read_partition("state_transitions", lake.current("state_transitions", gid), gid)
        sg = lake.read_partition("state_segments", lake.current("state_segments", gid), gid)
        gt = lake.read_partition("game_gate_results", lake.current("game_gate_results", gid), gid)[0]
        want_tr = sorted(f.transitions, key=lambda t: (t["period"], -t["game_clock_ds"], t["order_index"]))
        c["games"] += 1
        c["transitions_equal"] += keys.content_hash(want_tr) == keys.content_hash(tr)
        c["segments_equal"] += keys.content_hash(sorted(f.segments, key=lambda s: s["segment_id"])) == keys.content_hash(sg)
        c["gate_rows_equal"] += {k: v for k, v in gt.items() if k != "state_version"} == row
        c["transitions"] += len(tr)
        c["segments"] += len(sg)
        status[gt["pbp_status"]] += 1
        lineup[gt["lineup_status"]] += 1
        if reg is not None:
            r = next((x for x in reg["games"] if split.game_key(x) == (held.SOURCE, str(gi.source_game_id))), None)
            c["games_in_the_split_register"] += r is not None
            c["gate_status_equals_the_split_register"] += bool(r and r["pbp_status"] == gt["pbp_status"])
    return {**dict(c), "pbp_status": dict(sorted(status.items())), "lineup_status": dict(sorted(lineup.items()))}


# ------------------------------------------------------------------------------------------------ the query layer
def answers_equal(a: dict, b: dict, tol: float) -> bool:
    def same(x, y):
        if x is None or y is None:
            return x is None and y is None
        return abs(x - y) <= tol * max(1.0, abs(x), abs(y))
    return (a["status"] == b["status"] and same(a["value"], b["value"]) and same(a["n"], b["n"])
            and a["binding_hash"] == b["binding_hash"] and a["lineage_handle"] == b["lineage_handle"]
            and set(a["components"]) == set(b["components"]) and all(same(v, b["components"][k]) for k, v in a["components"].items()))


def check_two_engines(lake: Lake, session, layer) -> dict:
    """ACC-DP-QL-11: DuckDB (production) and SQLite through the prototype's shim run the same SQL text over the same
    files. Every view row and every answer of every binding, grain and variant is compared."""
    shim = KEEP["Session"](lake)
    shim_layer = KEEP["Layer"](shim, KEEP["Compiler"]())
    tol = Q.params()["value_abs_tolerance"]
    c = Counter()
    for sub, names in (("views", sorted(p.name for p in (B.SQL_DIR / "views").glob("*.sql"))),
                       ("macros", sorted(p.name for p in (B.SQL_DIR / "macros").glob("*.sql")))):
        for n in names:
            c["sql_files"] += 1
            c["sql_files_equal_to_the_prototype_text"] += Q._read_sql(B.SQL_DIR / sub / n)["sql"] == Q._read_sql(Q.SQL_DIR / sub / n)["sql"]
    for v in B.sql_views():
        if not v["key"]:
            continue
        cols = B.view_columns(v["sql"])
        order = ", ".join(v["key"])
        a = session.sql(f"SELECT {', '.join(cols)} FROM {v['name']} ORDER BY {order}")
        b = shim.sql(f"SELECT {', '.join(cols)} FROM {v['name']} ORDER BY {order}")
        c["views"] += 1
        c["view_rows_duckdb"] += len(a)
        c["view_rows_shim"] += len(b)
        for x, y in zip(a, b):
            for k in cols:
                c["view_cells"] += 1
                p, q = x[k], y[k]
                if isinstance(p, bool) or isinstance(q, bool):
                    p, q = (None if p is None else int(p)), (None if q is None else int(q))
                if isinstance(p, float) or isinstance(q, float):
                    same = p is not None and q is not None and abs(p - q) <= tol * max(1.0, abs(p), abs(q))
                else:
                    same = p == q
                c["view_cells_differ"] += not same
    calls = Q.all_calls(layer.c)
    for mid, g, v in calls:
        a, b = layer.metric(mid, g, variant=v), shim_layer.metric(mid, g, variant=v)
        key = lambda r: keys.canonical_json(r["keys"])                                  # noqa: E731
        a, b = sorted(a, key=key), sorted(b, key=key)
        c["calls"] += 1
        c["answers_duckdb"] += len(a)
        c["answers_shim"] += len(b)
        c["answers_equal"] += sum(1 for x, y in zip(a, b) if answers_equal(x, y, tol))
    return {"engine": session.engine_name, "second_engine": shim.engine.version, **dict(c),
            "same_snapshot_id": shim.snapshot_id == session.snapshot_id, "tolerance": tol}


def check_cases(root: Path) -> dict:
    """The three states of an answer that hold no value, on the made-up lake of the tests: counted here so that the
    results file says they were run."""
    return {"where": "tests/lake/test_query.py (made-up games: not bound, stale binding, no data, zero denominator, below the minimum n)"}


def check_query(root: Path, lake: Lake, inputs: list, forbidden) -> dict:
    pack = D.load_pack()
    t0 = time.perf_counter()
    session = query.Session(lake)
    compiler = B.Compiler()
    layer = query.Layer(session, compiler)
    views = Q.check_views(session)
    focus = {**Q.check_focus(session, inputs), **Q.check_focus_possession(session, lake, inputs)}
    bindings = Q.check_bindings(compiler, session, layer)
    texts = bindings.pop("_texts")
    reference = Q.check_reference(session, layer, inputs, Q.load_l4())
    reference.pop("_served", None)
    pub = reference["published"]
    counts = {k: v for k, v in pub.items() if compiler.bindings[k.split()[0]]["kind"] == "count"}
    reference["published_summary"] = {
        "checks": len(pub), "published_cells": sum(v["default"]["n_rows"] for v in pub.values()),
        "counting_checks": len(counts), "counting_ids": len({k.split()[0] for k in counts}),
        "counting_checks_equal_on_every_official_row": sum(1 for v in counts.values() if v["default"]["mismatch"] == 0),
        "counting_rows": sum(v["default"]["n_rows"] for v in counts.values()),
        "counting_rows_equal": sum(v["default"]["match"] for v in counts.values()),
        "checks_reproduced_by_the_default_call": sum(1 for v in pub.values() if v["default"]["mismatch"] == 0),
        "checks_reproduced_by_a_named_call": sum(1 for v in pub.values() if v["default"]["mismatch"] and v.get("reproduced_by") != "default call"
                                                 and all(x.get("mismatch", 0) == 0 for k2, x in v.items() if isinstance(x, dict) and k2 != "default")),
        "checks_not_reproduced": sum(1 for v in pub.values() if v["default"]["mismatch"] and
                                     not any(isinstance(x, dict) and k2 != "default" and x.get("mismatch", 1) == 0 for k2, x in v.items()))}
    served = Q.check_served(layer, pack)
    answers = Q.check_answers(layer, compiler)
    same = Q.check_same_text(lake, layer)
    cuts = Q.check_as_of_event(layer, session)
    recon = Q.check_fold_vs_official(lake, compiler)
    cov = {"computable_now_yes": Q.coverage(compiler, "yes"), "computable_now_after_pbp": Q.coverage(compiler, "after_pbp")}
    texts = list(texts) + [v["sql"] for v in B.sql_views()] + [m["sql"] for m in B.sql_macros().values()]
    neutral = Q.check_neutrality(texts, forbidden)
    engines = check_two_engines(lake, session, layer)
    timing = Q.check_timing(lake, layer)
    timing["common_queries_two_games"] = Q.check_common_queries(inputs, root, pack)
    timing.update({"rows_loaded_into_the_engine": session.rows_loaded, "calls_timed": len(layer.timings),
                   "all_calls_s": Q.dist(layer.timings), "this_part_s": round(time.perf_counter() - t0, 1)})
    gates = {}
    by_gid = {gi.game_id: gi for gi in inputs}
    for r in session.sql("SELECT game_id, pbp_status, lineup_status FROM v_game"):
        gi = by_gid[r["game_id"]]
        gates[gi.code] = {"pbp_status": r["pbp_status"], "lineup_status": r["lineup_status"],
                          "official_team_box": bool(gi.team_box), "official_player_box": bool(gi.player_box)}
    return {"engine": {"used": session.engine_name, "threads": 1},
            "games": {"ingested": len(inputs), "with_official_team_box": sum(bool(gi.team_box) for gi in inputs),
                      "with_official_player_box": sum(bool(gi.player_box) for gi in inputs),
                      "official_player_box_rows": session.rows_loaded["player_box"], "per_game": dict(sorted(gates.items()))},
            "views": {**views, "focus_macros": focus}, "bindings": bindings, "served": served, "answers": answers,
            "same_text": same, "reference_check": reference, "as_of_event": cuts, "fold_vs_official": recon,
            "coverage": cov, "neutrality": neutral, "two_engines": engines, "timing": timing}


def check_sessions(root: Path, inputs: list) -> dict:
    out = Q.check_sessions(inputs, root, None)
    out.pop("stat_corrections_against_served_values", None)            # item 4 of the pack: slice E6
    return out


# --------------------------------------------------------------------------------------------------- the graph
class _Rec(dict):
    """A parsed config value that notes which keys are read. A read of a whole mapping is noted as its own path."""

    def __init__(self, value, path, seen):
        super().__init__(value)
        self._path, self._seen = path, seen

    def _wrap(self, k, v):
        p = f"{self._path}.{k}" if self._path else str(k)
        self._seen.add(p)
        return _Rec(v, p, self._seen) if isinstance(v, dict) else v

    def __getitem__(self, k):
        return self._wrap(k, super().__getitem__(k))

    def get(self, k, default=None):
        return self._wrap(k, super().__getitem__(k)) if k in self else default

    def items(self):
        self._seen.add(self._path)
        return super().items()

    def values(self):
        self._seen.add(self._path)
        return super().values()

    def __iter__(self):
        self._seen.add(self._path)
        return super().__iter__()


def _config_file(doc: dict) -> str:
    if "transitions" in doc and "dimensions" in doc:
        return "config/state_machine.yaml"
    if doc.get("pack") == "data_platform":
        return "config/data_platform.yaml"
    return "config/invariants.yaml" if "constants" in doc else "?"


def audit(root: Path, inputs: list) -> dict:
    """Rule X-14 on the code as it runs: the repo files a stage executes and the config keys it reads, against what
    it declares. Dynamic: every stage is run on real games under a profiler and a config recorder."""
    import yaml

    alias = root / "repo_alias"                                   # the same repo under another path: nothing is cached
    if alias.is_symlink():
        alias.unlink()
    alias.symlink_to(REPO, target_is_directory=True)
    reached, read = defaultdict(set), defaultdict(set)
    cur = []

    def prof(frame, event, arg):
        if event == "call" and cur:
            fn = frame.f_code.co_filename
            if "/src/msu_alpha/" in fn:
                reached[cur[-1]].add("src/msu_alpha/" + fn.split("/src/msu_alpha/", 1)[1])

    def traced(sid, f):
        def g(*a, **k):
            cur.append(sid)
            sys.setprofile(prof)
            try:
                return f(*a, **k)
            finally:
                sys.setprofile(None)
                cur.pop()
        return g

    real_safe_load, real_parsed = yaml.safe_load, keys.parsed_yaml

    def noting(doc):
        if isinstance(doc, dict) and cur:
            seen = set()
            read[cur[-1]].add((_config_file(doc), id(seen)))
            _SEEN[id(seen)] = seen
            return _Rec(doc, "", seen)
        return doc

    _SEEN = {}
    table = {sid: (dict(st, inputs=traced(sid, st["inputs"]), run=traced(sid, st["run"])) if "run" in st else st)
             for sid, st in stages.STAGES.items()}
    real = (st_ingest.derive, st_parse.parse_pull, st_parse.load_field_classes, parquet.write)
    st_ingest.derive = lambda stage, *a, **k: traced(stage, real[0])(stage, *a, **k)
    st_parse.parse_pull = traced("pbp_parse", real[1])
    st_parse.load_field_classes = traced("pbp_parse", real[2])
    yaml.safe_load = lambda *a, **k: noting(real_safe_load(*a, **k))
    keys.parsed_yaml = lambda *a, **k: noting(real_parsed(*a, **k))
    try:
        lake = Lake(root / "lake_audit") if not (root / "lake_audit").exists() else (shutil.rmtree(root / "lake_audit"), Lake(root / "lake_audit"))[1]
        r = runner.Runner(lake, repo=alias, stages=table)
        r._write_real = r._write
        r._write = lambda t, key, gid, rows, sid, *a, **k: traced(sid, r._write_real)(t, key, gid, rows, sid, *a, **k)
        rep = r.build(inputs, planned=False)
    finally:
        st_ingest.derive, st_parse.parse_pull, st_parse.load_field_classes, parquet.write = real
        yaml.safe_load, keys.parsed_yaml = real_safe_load, real_parsed
        alias.unlink()
    shutil.rmtree(root / "lake_audit", ignore_errors=True)
    code_bad, cfg_bad, detail = 0, 0, {}
    for sid, st in stages.STAGES.items():
        if sid == stages.REGISTER:
            continue
        extra = sorted(reached[sid] - set(st["code"]) - {"src/msu_alpha/lake/catalog.py", "src/msu_alpha/lake/runner.py"})
        declared = {p: (None if not ks else list(ks)) for p, ks in st["config"]}
        undeclared = set()
        for f, sid_seen in read[sid]:
            for path in _SEEN[sid_seen]:
                if f not in declared:
                    undeclared.add(f"{f}: {path or '(whole file)'}")
                elif declared[f] is not None and not any(path == k or path.startswith(k + ".") or (k.startswith(path + ".") and path)
                                                         for k in declared[f]):
                    undeclared.add(f"{f}: {path or '(whole file)'}")
        code_bad += bool(extra)
        cfg_bad += bool(undeclared)
        detail[sid] = {"repo_files_executed": len(reached[sid]), "declared_code_files": len(st["code"]),
                       "executed_and_not_declared": extra, "config_keys_read_and_not_declared": sorted(undeclared)}
    return {"games_run": len(inputs), "games_with_an_error": sum(1 for x in rep.values() if "error" in x),
            "stages_that_execute_an_undeclared_code_file": code_bad, "stages_that_read_an_undeclared_config_key": cfg_bad,
            "per_stage": detail, "method": "profiler and config recorder around every stage function and the partition writer; "
                                           "the runner and the catalogue around a stage are not part of a stage"}


def pack_graph() -> dict:
    """The stage table of the code against lineage.stage_graph of the pack. Code files differ by design (the pack
    names the prototype's files); reads, writes, lineage class and config keys are compared."""
    pack = D.load_pack()["lineage"]["stage_graph"]["stages"]
    out = {"stages_of_the_pack": len(pack), "stages_of_the_code": len(stages.STAGES), "not_in_this_slice": list(NOT_IN_THIS_SLICE)}
    differ, cfg_differ = [], {}
    for st in pack:
        sid = st["id"]
        if sid in NOT_IN_THIS_SLICE:
            continue
        code = stages.STAGES.get(sid)
        if code is None or (set(st["reads"]), set(st["writes"]), st["lineage_class"]) != (set(code["reads"]), set(code["writes"]), code["lineage_class"]):
            differ.append(sid)
            continue
        want = {(p, k.strip()) for text in st["config"] for p, _, ks in [text.partition(":")] for k in (ks.split(",") if ks.strip() else [""])}
        have = {(p, k) for p, ks in code["config"] for k in (ks or [""])}
        if want != have:
            cfg_differ[sid] = {"only_in_the_pack": sorted(f"{p}: {k}" for p, k in want - have), "only_in_the_code": sorted(f"{p}: {k}" for p, k in have - want)}
    out.update({"stages_whose_reads_writes_or_class_differ": differ, "stages_whose_config_declaration_differs": cfg_differ})
    return out


# ------------------------------------------------------------------------------------------------ run records
def check_run_records(lake: Lake) -> dict:
    fields, in_fields, out_fields = L.run_fields()                    # the names of schema/platform_changes.yaml
    by_status, by_stage, miss_c = Counter(), Counter(), Counter()
    versions, bad = set(), 0
    runs = lake.runs()
    for r in runs:
        by_status[r["status"]] += 1
        by_stage[r["stage"]] += 1
        versions |= {r["code_version"], r["config_hash"]}
        miss = [f for f in fields if f not in r]
        miss += [f"inputs.{k}" for i in r["inputs"] for k in in_fields if k not in i]
        miss += [f"outputs.{k}" for o in r["outputs"] if o["table"] in parquet.TABLES for k in out_fields if k not in o]
        if not isinstance(r.get("planned"), bool):
            miss.append("planned_is_not_a_bool")
        if r["status"] != "failed":
            miss += [f"outputs.{k}" for o in r["outputs"] if o["table"] in parquet.TABLES for k in out_fields if o.get(k) is None]
            miss += [f"inputs.{k}" for i in r["inputs"] for k in ("name", "key", "kind") if i.get(k) is None]
            miss += ["inputs.source"] if any(not i.get("source") for i in r["inputs"]) else []
        elif not r.get("error"):
            miss.append("error")
        if not (r["started_utc"] <= r["finished_utc"] and r["duration_s"] >= 0 and r["code_version"] and r["config_hash"]):
            miss.append("times_or_versions")
        bad += bool(miss)
        miss_c.update(miss)
    store = PL.Store(lake)
    return {"stage_executions": len(runs), "by_status": dict(sorted(by_status.items())), "by_stage": dict(sorted(by_stage.items())),
            "records_with_a_missing_field": bad, "missing_fields": dict(sorted(miss_c.items())),
            "fields_checked": {"record": len(fields), "of_an_input": len(in_fields), "of_an_output": len(out_fields),
                               "named_by": "schema/platform_changes.yaml, new table stage_runs"},
            "fields_of_the_code_equal_the_change_set": (tuple(fields), tuple(in_fields), tuple(out_fields)) ==
            (catalog.RUN_FIELDS, catalog.INPUT_FIELDS, catalog.OUTPUT_FIELDS) or
            (set(fields), set(in_fields), set(out_fields)) == (set(catalog.RUN_FIELDS), set(catalog.INPUT_FIELDS), set(catalog.OUTPUT_FIELDS)),
            "version_ids": len(versions), "version_ids_that_open_to_their_parts": sum(1 for v in versions if store.version(v)),
            "stages_of_the_code_without_a_record": sorted(set(stages.STAGES) - set(by_stage)),
            "run_index_lines": sum(len(lake.run_index(g)) for g in lake.games())}


def forced_failure(root: Path, gi) -> dict:
    """A stage that raises: one failed record, no pointer of the game moves, the next game is still built."""
    def boom(ctx):
        raise RuntimeError("forced failure of the test")

    table = dict(stages.STAGES, lineup_stints=dict(stages.STAGES["lineup_stints"], run=boom))
    work = root / "lake_fail"
    if work.exists():
        shutil.rmtree(work)
    lake = Lake(work)
    rep = runner.Runner(lake, stages=table).build([gi], planned=False)
    runs = lake.runs()
    pointers = len(list(work.glob("catalog/current_pointers/*/*/*.jsonl")))
    out = {"reported_as_an_error": "error" in rep[gi.code], "run_records": len(runs),
           "failed_records": sum(1 for r in runs if r["status"] == "failed"),
           "failed_record_names_the_error": any(r["status"] == "failed" and r.get("error") for r in runs),
           "pointers_moved": pointers, "games_in_the_lake": len(lake.games())}
    ok = runner.Runner(Lake(work)).build([gi], planned=False)       # the same game, the stage mended
    out["built_after_the_stage_is_mended"] = "error" not in ok[gi.code] and len(Lake(work).games()) == 1
    shutil.rmtree(work)
    return out


# ------------------------------------------------------------------------------------------------- corrections
def correct_all(root: Path, inputs: list) -> tuple:
    """A lake with one synthetic correction per game (the eight kinds of the prototype in turn), as a second pull
    one day later. -> (lake, {game id: {pulls: [old, new], t_before, kind}})."""
    lake = build_lake(root / "lake_c", inputs)
    r = runner.Runner(lake)
    corrected, kinds = {}, PV.KINDS
    for i, gi in enumerate(inputs):
        for j in range(len(kinds)):
            kind = kinds[(i + j) % len(kinds)]
            syn = PV.synthetic(gi.code, kind, 0, gi.body)
            if syn is None:
                continue
            t_before = paths.utc_plus(max(x for x in (gi.fetched, gi.record_fetched, gi.box_fetched) if x), seconds=3600)
            old = lake.manifest("pbp_plays", lake.current("pbp_plays", gi.game_id))["inputs"][0]["source"]["pull_id"]
            rep = r.build_game(gi, syn[0], paths.utc_plus(t_before, days=1), "t_plus_1d")
            if rep["is_change"]:
                corrected[gi.game_id] = {"pulls": [old, rep["pull_id"]], "t_before": t_before, "kind": kind}
                break
    return lake, corrected


def check_lineage(root: Path, inputs: list) -> dict:
    lake, corrected = correct_all(root, inputs)
    store = PL.Store(lake)
    latest = PL.Resolver(store, query.bind(lake)[0])
    befores = {g: PL.Resolver(store, query.bind(lake, c["t_before"], [g])[0]) for g, c in corrected.items()}
    session = query.Session(lake)
    values = PL.Values(store, session)
    for mid, grain in Q.first_binding_calls():
        session.metric(mid, grain, consumer=L.CONSUMER)
    t0 = time.perf_counter()
    cross = {gi.game_id: L.cross_check_game(latest, gi.game_id, gi.game) for gi in inputs}
    cross_s = time.perf_counter() - t0
    cc = Counter()
    for x in cross.values():
        cc.update(x["counts"])
        cc["rows"] += len(x["row_ok"])
        cc["rows_whose_inputs_differ_from_brute_force"] += sum(1 for ok in x["row_ok"].values() if not ok)
        cc["misses_listed"] += len(x["bad"])
    half = PL.Resolver(store, latest.bound, closed=False)             # the range read half-open, as the pack first said
    hc = Counter()
    for gi in inputs[:5]:
        x = L.cross_check_game(half, gi.game_id, gi.game)
        hc["range_rows"] += sum(1 for (t, _) in x["row_ok"] if PL.CLASS_OF[t] == "range")
        hc["range_rows_that_differ"] += sum(1 for (t, _), ok in x["row_ok"].items() if PL.CLASS_OF[t] == "range" and not ok)
    sample = L.sample_test(lake, store, latest, befores, values, cross)
    old = L.old_version_test(lake, latest, befores, corrected)
    # the production entry point: a handle of the log, opened again from its snapshot row
    logged = [r for r in lake.cat("metric_value_log") if r["status"] == "ok"]
    rnd = random.Random(L.params()["lineage_sample_seed"])
    picked = rnd.sample(logged, min(10, len(logged)))
    traced = [PL.trace(r["lineage_handle"], lake) for r in picked]
    by_kind = Counter(c["kind"] for c in corrected.values())
    chain = {}
    for (table, gid), key in latest.bound.items():
        chain[table] = max(chain.get(table, 0), L.manifest_chain(lake, table, key))
    out = {"games": len(inputs), "games_with_a_correction": len(corrected), "corrections_by_kind": dict(sorted(by_kind.items())),
           "partitions": len(lake.partitions()), "sample_test": sample, "old_version_test": old,
           "cross_check": {**{k: v for k, v in sorted(cc.items()) if "." not in k}, "by_table": {k: v for k, v in sorted(cc.items()) if "." in k},
                           "seconds": round(cross_s, 1), "read_half_open_on_five_games": dict(hc)},
           "trace_by_handle": {"handles": len(traced), "resolved": sum(1 for t in traced if t["resolved"]),
                               "largest_hops": max((t["hops"] or 0 for t in traced), default=0)},
           "hops": {"manifest_chain_largest_by_table": dict(sorted(chain.items())), "manifest_chain_largest": max(chain.values()),
                    "row_chain_largest_by_table": sample["largest_hops_by_table"], "row_chain_largest": sample["largest_hops"],
                    "bound": L.params()["lineage_max_hops"]}}
    try:
        out["overhead"] = L.overhead(lake, latest, root)
    except Exception as e:                                             # reported, not hidden: the row stays failed either way
        out["overhead"] = {"measured": False, "why": f"the prototype's measure does not run on this lake ({type(e).__name__})"}
    return out


def check_trace(lake: Lake, inputs: list) -> dict:
    return L.trace_test(lake, PL.Store(lake), inputs)


# ----------------------------------------------------------------------------------------------- selective re-run
SHADOW_FILES = ("config/state_machine.yaml", "config/invariants.yaml", "config/data_platform.yaml", "config/metrics.yaml", "uv.lock")


def shadow(root: Path, name: str, edit) -> Path:
    """A copy of the files the stages hash, with one edit. Code still runs from the repo: only keys change, which is
    what a re-run plan reads."""
    dst = root / f"shadow_{name}"
    if dst.exists():
        shutil.rmtree(dst)
    for f in SHADOW_FILES + tuple(sorted({c for st in stages.STAGES.values() for c in st["code"]})):
        if (REPO / f).exists():
            (dst / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / f, dst / f)
    path, old, new = edit
    text = (dst / path).read_text(encoding="utf-8")
    if old is None:
        text += new
    else:
        if old not in text:
            raise ValueError(f"scenario {name}: the text to change is not in {path}")
        text = text.replace(old, new, 1)
    (dst / path).write_text(text, encoding="utf-8")
    return dst


SCENARIOS = (
    ("comment_in_a_config_file", ("config/state_machine.yaml", None, "\n# a comment added by the test\n")),
    ("key_no_stage_declares", ("config/invariants.yaml", None, "\nzz_key_added_by_the_test: 1\n")),
    ("config_value_of_the_fold", ("config/invariants.yaml", "  bonus_team_foul: 7 ", "  bonus_team_foul: 6 ")),
    ("config_value_of_the_gate", ("config/data_platform.yaml", "gate_max_source_gap_breaks: {value: 50,", "gate_max_source_gap_breaks: {value: 49,")),
    ("code_file_of_two_stages", ("src/msu_alpha/lake/st_stints.py", None, "\n# a comment added by the test\n")),
)


def check_selective_rerun(root: Path, lake: Lake, inputs: list) -> dict:
    out = {}
    base = runner.Runner(Lake(lake.root))
    all_stages = stages.INGEST + ("pbp_parse",) + stages.PIPELINE
    for name, edit in SCENARIOS:
        repo = shadow(root, name, edit)
        work = root / "lake_s"
        if work.exists():
            shutil.rmtree(work)
        shutil.copytree(lake.root, work)
        l2 = Lake(work)
        r2 = runner.Runner(l2, repo=repo)
        declaring = {sid for sid in all_stages if r2.versions(sid) != base.versions(sid)}
        before = {gi.game_id: {t: l2.current(t, gi.game_id) for t in stages.LAKE_TABLES} for gi in inputs}
        rep = r2.build(inputs, planned=True)
        c = Counter()
        for gi in inputs:
            st = rep[gi.code].get("stages", {})
            after = {t: l2.current(t, gi.game_id) for t in stages.LAKE_TABLES}
            for sid, status in st.items():
                c["stage_executions"] += 1
                c["ran"] += status == "ok"
                c[f"ran.{sid}"] += status == "ok"
                c["declaring_and_not_run"] += sid in declaring and status != "ok"
                changed_input = any(before[gi.game_id][t] != after[t] for t in stages.STAGES[sid]["reads"] if t in after)
                c["ran_without_a_declared_change_or_a_changed_input"] += status == "ok" and sid not in declaring and not changed_input
            c["games_with_an_error"] += "error" in rep[gi.code]
        clean = build_lake(root / "lake_s_clean", inputs, repo=repo)
        cur = {str(l2.part_path(t, k, g).relative_to(l2.root)): keys.file_sha256(l2.part_path(t, k, g)) for (t, g), k in query.bind(l2)[0].items()}
        ref = {str(clean.part_path(t, k, g).relative_to(clean.root)): keys.file_sha256(clean.part_path(t, k, g)) for (t, g), k in query.bind(clean)[0].items()}
        out[name] = {"stages_that_declare_the_change": sorted(declaring), **{k: v for k, v in sorted(c.items()) if not k.startswith("ran.")},
                     "ran_by_stage": {k[4:]: v for k, v in sorted(c.items()) if k.startswith("ran.") and v},
                     "current_partitions": len(cur), "current_partitions_equal_to_a_build_from_nothing": sum(1 for k, v in cur.items() if ref.get(k) == v),
                     "partitions_written": r2.files_written}
        shutil.rmtree(work)
        shutil.rmtree(clean.root)
        shutil.rmtree(repo)
    return out


# ------------------------------------------------------------------------------------------------------- tamper
def check_tamper(root: Path, lake: Lake, inputs: list) -> dict:
    """ALG-LN-4: one bit of one file is changed. verify() must name exactly that file; what is flagged below a raw
    file must be exactly the partitions that rest on it."""
    trials = L.params()["tamper_trials"]
    work = root / "lake_t"
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(lake.root, work)
    l2 = Lake(work)
    rnd = random.Random(L.params()["lineage_sample_seed"])
    bound = query.bind(l2)[0]
    plays_pull = {l2.manifest("pbp_plays", bound[("pbp_plays", gi.game_id)])["inputs"][0]["source"]["pull_id"]: gi.game_id for gi in inputs}
    by_source = defaultdict(set)                                    # source pull -> the (table, game) rows made from it
    for (t, g), k in bound.items():
        if t in ("games", "team_box", "player_box"):
            by_source[l2.manifest(t, k)["inputs"][0]["source"]["pull_id"]].add((t, g))
    files = sorted(str(p.relative_to(work)) for p in l2.partitions()) + sorted(l2.raw_files())
    pulls = {p["body_path"]: p for p in l2.cat("raw_pulls")}
    kinds = {"content_partition": sorted(str(p.relative_to(work)) for p in l2.partitions()),
             "raw_play_by_play_file": sorted(p["body_path"] for p in l2.cat("raw_pulls") if p["pull_id"] in plays_pull),
             "raw_source_file": sorted(p["body_path"] for p in l2.cat("raw_pulls") if p["pull_id"] in by_source)}
    c = Counter()
    sizes = []
    for kind, pool in kinds.items():
        for rel in rnd.sample(pool, min(trials, len(pool))):
            path = work / rel
            data = path.read_bytes()
            i = rnd.randrange(len(data))
            path.write_bytes(data[:i] + bytes([data[i] ^ (1 << rnd.randrange(8))]) + data[i + 1:])
            try:
                v = PL.verify(Lake(work))
                c["trials"] += 1
                c["trials_with_exactly_one_mismatch_the_changed_file"] += v["mismatches"] == [rel]
                c["files_verified_per_trial"] = v["files"]
                if kind != "content_partition":
                    pull = pulls[rel]["pull_id"]
                    flagged = PL.affected(Lake(work), pull)
                    if pull in plays_pull:
                        g = plays_pull[pull]
                        expected = {(t, bound[(t, g)], g) for t in stages.LAKE_TABLES if t not in ("games", "team_box", "player_box") and (t, g) in bound}
                        c["partitions_flagged_of_another_game"] += sum(1 for _, _, gg in flagged if gg != g)
                    else:
                        expected = set()
                        for t, g in by_source[pull]:
                            expected.add((t, bound[(t, g)], g))
                            if t == "games":                           # every stage below the parse reads the game row
                                expected |= {(x, bound[(x, g)], g) for x in stages.LAKE_TABLES
                                             if x not in ("games", "team_box", "player_box", "pbp_plays") and (x, g) in bound}
                        c["partitions_flagged_of_another_game"] += sum(1 for _, _, gg in flagged if gg not in {g for _, g in by_source[pull]})
                    c["raw_file_trials"] += 1
                    c["raw_file_trials_whose_flagged_set_is_the_expected_set"] += flagged == expected
                    sizes.append(len(flagged))
            finally:
                path.write_bytes(data)
    after = PL.verify(Lake(work))
    shutil.rmtree(work)
    return {**dict(c), "files_in_the_lake": len(files), "partitions_flagged_per_raw_trial": [min(sizes), max(sizes)] if sizes else None,
            "mismatches_after_the_files_were_put_back": len(after["mismatches"]), "trials_per_kind": trials, "kinds": list(kinds)}


# -------------------------------------------------------------------------------------------------- acceptance
def acceptance(r: dict) -> dict:
    """Each row of the pack this slice claims: met or not, from the numbers above. Nothing is tuned to pass."""
    a = {}
    q, lk, ln = r.get("query"), r.get("lake"), r.get("lineage")
    if q:
        sv, ref, vw, fo = q["served"], q["reference_check"], q["views"], q["views"]["focus_macros"]
        sec, pub = ref["second_computation"], ref["published_summary"]
        a["ACC-DP-QL-1"] = (sv["by_status"]["not_bound"] == 0 and sv["by_status"]["stale_binding"] == 0 and not sv["ids_not_bound_or_stale"]
                            and sv["ids"] >= sv["ids_min"])
        a["ACC-DP-QL-2"] = (sec["mismatch"] == 0 and sec["match"] == sec["n_rows"] and ref["binding_fault_or_unknown"] == 0
                            and pub["counting_checks_equal_on_every_official_row"] == pub["counting_checks"] and pub["checks_not_reproduced"] == 0)
        served_views = [v for v in vw.values() if isinstance(v, dict) and v.get("served")]
        a["ACC-DP-QL-4"] = (all(v["duplicate_keys"] == 0 and v["null_keys"] == 0 and v.get("rows_minus_table_rows", 0) == 0
                                and v.get("rows_minus_expected", 0) == 0 for v in served_views) and len(served_views) == 9
                            and fo["cells_differ"] == 0 and fo["focus_possession_rows_of_games_that_failed_the_gate"] == 0)
        b = q["bindings"]
        a["ACC-DP-QL-5"] = (b["texts_compiled"] == b["texts"] and b["texts_failed"] == 0 and not b["stale_bindings"]
                            and b["formula_hash_equal"] == b["bindings"] and b["dialect"]["texts_outside_the_shared_dialect"] == 0
                            and b["season_components_equal_summed_game_components"] == b["season_rows_checked"]
                            and b["game_answers_with_some_components_and_not_others"] == 0)
        an = q["answers"]
        a["ACC-DP-QL-6"] = (an["answers_with_a_null_required_field"] == 0 and an["zero_denominator_cases_not_answered_undefined"] == 0
                            and an["null_value_with_status_ok"] == 0)
        a["ACC-DP-QL-8"] = bool(q["coverage"]["computable_now_yes"]["every_entry_in_exactly_one_class"]
                                and q["coverage"]["computable_now_after_pbp"]["every_entry_in_exactly_one_class"])
        a["ACC-DP-QL-9"] = q["neutrality"]["team_literals_or_names"] == 0
        a["ACC-DP-QL-10"] = bool(q["timing"]["within_budget"])
        te = q["two_engines"]
        a["ACC-DP-QL-11"] = (te["answers_equal"] == te["answers_duckdb"] == te["answers_shim"] and te["view_cells_differ"] == 0
                             and te["view_rows_duckdb"] == te["view_rows_shim"] and te["sql_files_equal_to_the_prototype_text"] == te["sql_files"])
        st = q["same_text"]
        a["ACC-DP-QL-12"] = (st["same_binding_hash"] == st["same_value"] == st["same_lineage_handle"] == st["answers"]
                             and st["logged_values_equal_to_a_new_query"] == st["rows_logged"] == st["answers"])
        ae = q["as_of_event"]
        a["ACC-DP-QL-13"] = (ae["halftime_margin_equals_first_half_points"] == ae["games_with_a_halftime_margin"] > 0
                             and ae["final_margin_equals_the_game_row"] == ae["games_with_a_final_margin"]
                             and ae["cut_over_games"]["season_rows_equal_to_the_games_before_the_cut"] == ae["cut_over_games"]["season_rows"]
                             and ae["cuts_refused_where_the_view_cannot_cut"] == ae["cuts_that_must_be_refused"])
        a["ACC-DP-QL-14"] = q["fold_vs_official"]["answers_without_a_box_source"] == 0
        cq = q["timing"]["common_queries_two_games"]
        a["ACC-DP-QL-15"] = cq["queries"] == 10 and cq["queries_over_budget"] == 0 and not cq["queries_that_return_no_row"]
    if lk:
        a["ACC-DP-QL-3"] = (lk["partitions_with_manifest"] == lk["partitions_file_equals_manifest"] == lk["partitions"]
                            and lk["partitions_without_a_pointer"] == 0
                            and lk["partitions_with_equal_path_and_bytes_in_two_clean_builds"] == lk["partitions"] and lk["paths_only_in_one_build"] == 0)
        rr = r["rerun"]
        a["rerun_writes_0_files_and_0_pointer_lines"] = all(rr[k]["partitions_written"] == 0 and rr[k]["pointer_lines_added"] == 0 and rr[k]["ran"] == 0
                                                             for k in ("planned_from_pointers_and_manifests", "every_slice_hashed_again")) \
            and rr["content_files_unchanged_after_both_reruns"]
        a["ACC-DP-LN-6"] = (a["ACC-DP-QL-3"] and lk["duplicate_row_ids"] == 0 and a["rerun_writes_0_files_and_0_pointer_lines"]
                            and rr["planned_from_pointers_and_manifests"]["share_of_the_first_build"] <= rr["skip_time_share_cap"])
    if r.get("sessions"):
        s = r["sessions"]
        a["ACC-DP-QL-7"] = all(s.get(k, 0) == s["games"] for k in (
            "as_of_before_equals_served_before", "latest_equals_clean_build_of_the_corrected_file", "latest_files_equal_clean_build",
            "snapshot_before_differs_from_latest", "pin_to_the_old_state_version_equals_as_of_before", "pin_to_a_version_not_built_raises",
            "pin_with_a_missing_downstream_output_raises")) and s["games"] > 0
    if ln:
        sm, old, cc = ln["sample_test"], ln["old_version_test"], ln["cross_check"]
        a["ACC-DP-LN-1"] = (sm["sampled"] == sm["resolved"] and sm["tables"] == sm["tables_with_every_sampled_row_resolved"]
                            and old["rows_of_the_snapshot_before"]["sampled"] == old["rows_of_the_snapshot_before"]["resolved"]
                            and old["rows_of_the_snapshot_before"]["reach_the_new_pull"] == 0
                            and old["rows_of_the_current_snapshot"]["reach_the_old_pull"] == 0
                            and ln["trace_by_handle"]["handles"] == ln["trace_by_handle"]["resolved"])
        sampled_bad = sum(t.get("sampled_whose_inputs_differ_from_brute_force", 0) for t in sm["per_table"].values())
        a["ACC-DP-LN-2"] = sampled_bad == 0 and cc["rows_whose_inputs_differ_from_brute_force"] == 0
        a["ACC-DP-LN-10"] = ln["hops"]["manifest_chain_largest"] <= ln["hops"]["bound"] and ln["hops"]["row_chain_largest"] <= ln["hops"]["bound"]
        ov = ln["overhead"]
        a["ACC-DP-LN-9"] = None if not ov.get("measured", True) else bool(ov.get("within_cap"))
    if r.get("graph"):
        g, au, pg = r["graph"]["table"], r["graph"]["audit"], r["graph"]["pack"]
        a["ACC-DP-LN-3"] = (g["cycles"] == 0 and g["tables_with_two_writers"] == 0 and g["reads_without_writer_or_source"] == 0
                            and not pg["stages_whose_reads_writes_or_class_differ"] and au["stages_that_execute_an_undeclared_code_file"] == 0
                            and au["stages_that_read_an_undeclared_config_key"] == 0)
    if r.get("selective_rerun"):
        a["ACC-DP-LN-4"] = all(s["declaring_and_not_run"] == 0 and s["ran_without_a_declared_change_or_a_changed_input"] == 0
                               and s["current_partitions"] == s["current_partitions_equal_to_a_build_from_nothing"] and s["games_with_an_error"] == 0
                               for s in r["selective_rerun"].values())
    if r.get("run_records"):
        rc, ff, tm = r["run_records"], r["forced_failure"], r["build_timing"]
        a["ACC-DP-LN-5"] = (rc["records_with_a_missing_field"] == 0 and rc["version_ids"] == rc["version_ids_that_open_to_their_parts"]
                            and ff["failed_records"] == 1 and ff["pointers_moved"] == 0
                            and abs(1 - tm["share_of_the_wall_time_inside_run_records"]) <= tm["tolerance_share"])
    if r.get("tamper"):
        t = r["tamper"]
        a["ACC-DP-LN-7"] = (t["trials"] == t["trials_with_exactly_one_mismatch_the_changed_file"] and t.get("partitions_flagged_of_another_game", 0) == 0
                            and t["raw_file_trials"] == t["raw_file_trials_whose_flagged_set_is_the_expected_set"])
    if r.get("trace"):
        a["ACC-DP-LN-8"] = r["trace"]["traces_equal_to_the_independent_count"] == 3 == len(r["trace"]["traces"])
    return dict(sorted(a.items()))


PARTS = ("build", "query", "sessions", "graph", "records", "lineage", "trace", "rerun", "tamper")


def run(parts=PARTS, first=FIRST_BATCH, codes=None) -> dict:
    t_all = time.perf_counter()
    patch()
    inputs, forbidden = load_inputs(first, codes)
    if not inputs:
        raise SystemExit("the private play-by-play is absent: nothing to measure")
    root = work_root() if codes is None else work_root() / "part"
    root.mkdir(parents=True, exist_ok=True)
    pack = D.load_pack()
    sets = sets_of(inputs)
    r = {"slice": "E2", "pack": {"pack": pack["pack"], "version": pack["version"]}, "command": COMMAND,
         "games": {"n": len(inputs), "codes": [gi.code for gi in inputs], "by_set_of_the_split": sets,
                   "what": "the first 37 held games (the games of the platform pack), read as a census"},
         "holdout": {"holdout_touched": bool(sets.get("held_out")), "held_out_games_read": sets.get("held_out", 0),
                     "note": "Equality and structure rows: a census on every game. Nothing is fitted, no threshold is chosen."},
         "parts_run": list(parts)}
    lake, r["lake"], r["rerun"], r["build_timing"] = check_build(root, inputs)
    r["lake_against_the_direct_fold"] = check_direct_fold(lake, inputs)
    if "query" in parts:
        r["query"] = check_query(root, lake, inputs, forbidden)
    if "sessions" in parts:
        r["sessions"] = check_sessions(root, inputs)
    if "graph" in parts:
        r["graph"] = {"table": stages.graph_problems(), "pack": pack_graph(), "audit": audit(root, inputs)}
    if "records" in parts:
        r["run_records"] = check_run_records(lake)
        r["forced_failure"] = forced_failure(root, inputs[0])
    if "lineage" in parts:
        r["lineage"] = check_lineage(root, inputs)
    if "trace" in parts:
        r["trace"] = check_trace(lake, inputs)
    if "rerun" in parts:
        r["selective_rerun"] = check_selective_rerun(root, lake, inputs)
    if "tamper" in parts:
        r["tamper"] = check_tamper(root, lake, inputs)
    try:
        r["acceptance"] = acceptance(r)
    except KeyError as e:                       # a row whose numbers are missing is reported, never passed
        r["acceptance"] = {"error": f"a number the acceptance reads is missing: {e}"}
    r["whole_run_s"] = round(time.perf_counter() - t_all, 1)
    D.assert_public_safe(r, forbidden)
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parts", nargs="+", default=list(PARTS), choices=PARTS)
    ap.add_argument("--codes", nargs="+", help="a part of the games (never written to the results file)")
    ap.add_argument("--write", action="store_true", help=f"write {RESULT.relative_to(REPO)} (all parts, all 37 games only)")
    a = ap.parse_args(argv)
    r = run(tuple(a.parts), codes=a.codes)
    text = json.dumps(r, indent=1, sort_keys=True, default=str) + "\n"
    if a.write and a.codes is None and set(a.parts) == set(PARTS):
        RESULT.write_text(text, encoding="utf-8")
    out = work_root() / "last_run.json"
    out.write_text(text, encoding="utf-8")
    print(json.dumps({"acceptance": r["acceptance"], "whole_run_s": r["whole_run_s"], "written": str(out)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
