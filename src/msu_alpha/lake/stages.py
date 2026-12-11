"""The stage graph of the lake (config/data_platform.yaml, lineage.stage_graph, without pbp_diff and change_sets).

A stage is what it declares (rule X-14): the tables it reads and writes, the config keys and the code files behind
its config hash and code version. Each stage has its own module; all write through the one partition writer.
"""
from __future__ import annotations

from msu_alpha.lake import parquet, st_box, st_events, st_ingest, st_parse, st_possessions, st_state, st_stints

_L, _S = "src/msu_alpha/lake/", "src/msu_alpha/state/"
COMMON = (_L + "keys.py", _L + "paths.py", _L + "parquet.py")
STATE_CODE = tuple(_S + f for f in ("adapter.py", "fold.py", "gate.py", "machine.py", "possessions.py", "typer.py"))
INGEST_CODE = COMMON + (_L + "st_ingest.py", _S + "adapter.py")
FOLD_CODE = COMMON + (_L + "st_events.py", _L + "st_parse.py", _L + "st_state.py") + STATE_CODE
REGISTER = "raw_register"

STAGES = {
    REGISTER: {"reads": ("raw_file",), "writes": ("raw_pulls",), "lineage_class": "file", "config": [],
               "code": COMMON + (_L + "catalog.py",)},
    "pbp_parse": {"reads": ("raw_pulls",), "writes": ("pbp_plays",), "lineage_class": "key", "config": st_parse.CONFIG,
                  "code": COMMON + (_L + "st_parse.py",)},
    "games_ingest": {"reads": ("raw_pulls",), "writes": ("games",), "lineage_class": "key", "config": [], "code": INGEST_CODE},
    "team_box_ingest": {"reads": ("raw_pulls",), "writes": ("team_box",), "lineage_class": "key", "config": [],
                        "code": INGEST_CODE},
    "player_box_ingest": {"reads": ("raw_pulls",), "writes": ("player_box",), "lineage_class": "key", "config": [],
                          "code": INGEST_CODE},
    "events_from_pbp": {"reads": ("pbp_plays", "games"), "writes": ("events",), "lineage_class": "key",
                        "config": st_events.CONFIG,
                        "code": COMMON + (_L + "st_events.py", _L + "st_parse.py", _S + "adapter.py", _S + "typer.py"),
                        "inputs": st_events.inputs, "run": st_events.run},
    "state_fold": {"reads": ("events", "games"), "writes": ("state_transitions", "state_segments"),
                   "lineage_class": "key", "config": st_state.FOLD_CONFIG, "code": FOLD_CODE,
                   "inputs": st_state.fold_inputs, "run": st_state.fold_run},
    "game_gate": {"reads": ("events", "state_transitions", "games"), "writes": ("game_gate_results",),
                  "lineage_class": "partition", "config": st_state.GATE_CONFIG, "code": FOLD_CODE,
                  "inputs": st_state.gate_inputs, "run": st_state.gate_run},
    "possessions_chances": {"reads": ("state_transitions", "games"), "writes": ("possessions", "chances"),
                            "lineage_class": "range", "config": [], "code": COMMON + (_L + "st_possessions.py",),
                            "dimensions": st_possessions.POSS_DIMS[:1] + st_possessions.POSS_MARKS + st_possessions.POSS_DIMS[1:],
                            "inputs": st_possessions.inputs, "run": st_possessions.run},
    "lineup_stints": {"reads": ("state_segments", "games"), "writes": ("lineup_stints",), "lineage_class": "range",
                      "config": st_stints.CONFIG, "code": COMMON + (_L + "st_stints.py",),
                      "dimensions": tuple(st_stints.LINEUP_DIMS), "inputs": st_stints.inputs, "run": st_stints.run},
    "box_from_pbp": {"reads": ("events", "lineup_stints", "possessions", "games"),
                     "writes": ("team_game_pbp", "player_game_pbp"), "lineage_class": "rule", "config": st_stints.CONFIG,
                     "code": COMMON + (_L + "st_box.py", _L + "st_stints.py"), "inputs": st_box.inputs, "run": st_box.run},
}
INGEST = ("games_ingest", "team_box_ingest", "player_box_ingest")
PIPELINE = ("events_from_pbp", "state_fold", "game_gate", "possessions_chances", "lineup_stints", "box_from_pbp")
LAKE_TABLES = ("pbp_plays", "games", "team_box", "player_box", "events", "state_transitions", "state_segments",
               "game_gate_results", "possessions", "chances", "lineup_stints", "team_game_pbp", "player_game_pbp")
SOURCES = ("raw_file",)


def stage_of(table: str) -> str:
    return parquet.TABLES[table]["stage"]


def graph_problems(stages=None) -> dict:
    """Cycles, tables with two writers, reads without a writer or source, tables whose writer differs from the
    partition writer's table list. All must be 0."""
    stages = stages or STAGES
    writers = {}
    two = 0
    for sid, st in stages.items():
        for t in st["writes"]:
            two += t in writers
            writers[t] = sid
    orphan = sum(1 for st in stages.values() for t in st["reads"] if t not in writers and t not in SOURCES)
    edges = {sid: {writers[t] for t in st["reads"] if t in writers} for sid, st in stages.items()}
    seen, done, cycles = set(), set(), 0

    def visit(s):
        nonlocal cycles
        if s in done:
            return
        if s in seen:
            cycles += 1
            return
        seen.add(s)
        for u in edges[s]:
            visit(u)
        done.add(s)

    for s in stages:
        visit(s)
    wrong = sum(1 for t, sid in writers.items() if t in parquet.TABLES and parquet.TABLES[t]["stage"] != sid)
    return {"stages": len(stages), "tables_written": len(writers), "cycles": cycles, "tables_with_two_writers": two,
            "reads_without_writer_or_source": orphan, "tables_whose_writer_differs_from_the_writer_table": wrong}
