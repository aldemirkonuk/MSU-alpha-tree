"""Item 2 of the data-platform pack (one SQL query layer by metric id, R-EN-18): the reference prototype.

Usage:
  python tools/specgen/platform/query_layer.py --run                # every held game; private lake + results/platform_test/query_layer.json
  python tools/specgen/platform/query_layer.py --run --codes P01,P02    # a part; prints, writes no result file
  python tools/specgen/platform/query_layer.py --check              # run again and compare with the results file (timing left out)
  python tools/specgen/platform/query_layer.py --emit-duckdb        # write the session script DuckDB would run (private; never run here)

What it proves (config/data_platform.yaml, block query_layer):
  N-EN-27   the lake is plain Parquet in the layout of cross_item.layout, with a manifest per partition and an
            append-only pointer; two builds into two empty folders give equal files;
  ALG-QL-1  a session binds one output per (table, game, pass) once, from the pointer log, and names it (snapshot_id);
  N-EN-28   one SQL view per grain, text in sql/views/; team-keyed and focus forms are views and table macros;
  ALG-QL-2  a metric binding (sql/metric_bindings.yaml) is compiled to one SQL text per (grain view, grain, variant);
  ALG-QL-3  the one entry point metric(metric_id, grain, keys, filters, parameters, as_of_event, variant);
  ALG-QL-4  n, interval and status of every answer row;
  ALG-QL-5  every served value against a reference: a second computation in pandas that shares no code with the
            compiler or the views, the values the publisher shows, and the stored L4 reproduction;
  ALG-QL-6  how much of the registry can be bound now.

The SQL engine. R-EN-18 names DuckDB. DuckDB is not installed in the test environment (OQ-DP-QL-1), so the SQL text
is run by SQLite (Python standard library) through a thin shim, and it is written in the part of the dialect both
engines share (dialect_problems() checks it). The shim does three things and nothing else: (1) a base view is loaded
from its Parquet files with pyarrow in place of read_parquet(); (2) a named parameter $name is written :name;
(3) a table macro is run as its body with the parameter bound. duckdb_script() writes the text DuckDB itself would
run; that text has never been executed (ACC-DP-QL-11 stays not yet testable).

Stages. This file owns box_from_pbp (team_game_pbp, player_game_pbp), the ingest of the game row and of the official
box, and it runs the game gate of item 1 as a stage. It reuses events_from_pbp, state_fold, possessions_chances and
lineup_stints of pbp_versions.py through that file's runner (hook: the stages and pipeline arguments).

Evidence code of the build freeze: nothing here is production code and nothing is imported by src/.
Row-level outputs go to the private scratch only; the repo gets counts, shares and game codes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import sqlite3
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "state"))

import dplib as D  # noqa: E402
import fold_all as F  # noqa: E402  (item 1: the adapter around the K09 harness, the game gate, the focus views)
import pbp_versions as PV  # noqa: E402  (item 4: the lake, the runner, the stages below the parse)

LABEL = "ev-query_layer"
RESULT_NAME = "query_layer"
PASS, SOURCE = PV.PASS, PV.SOURCE
SIDES = ("home", "away")
ME = "tools/specgen/platform/query_layer.py"
SQL_DIR = Path(__file__).resolve().parent / "sql"
BINDINGS_FILE = SQL_DIR / "metric_bindings.yaml"
PACK_PATH = "config/data_platform.yaml"
GATE_PASS = ("ok", "ok_with_gaps")
STATUSES = ("ok", "below_min_n", "undefined", "no_data", "not_bound", "stale_binding")

_C = {}


class NotBuilt(LookupError):
    """E-NOT-BUILT: a session asked for an output that does not exist. There is never a fall back (ALG-QL-1)."""


class CallError(ValueError):
    """A call the entry point refuses: unknown grain, filter, parameter, variant or cut (ALG-QL-3 step 2)."""


class BindingError(ValueError):
    """A binding that cannot be compiled."""


def params(pack=None) -> dict:
    """The params of the pack this prototype reads, by name (never a number written in this file)."""
    if "params" not in _C or pack is not None:
        allp = D.params(pack or D.load_pack())
        names = ("first_bindings_min", "value_abs_tolerance", "interval_level", "normal_by_game_min_games", "query_time_budget_s",
                 "parquet_compression", "published_half_unit", "l4_stored_decimals")
        _C["params"] = {n: allp[n]["value"] for n in names if n in allp}
    return _C["params"]


def scratch() -> Path:
    """Private scratch of this prototype (dplib.scratch_dir refuses the hyphen of the label; same guard used)."""
    d = D.ensure_private(D.private_root() / "work" / D.SCRATCH_DATE / LABEL)
    d.mkdir(parents=True, exist_ok=True)
    return d


# ================================================================================================ the lake (N-EN-27)
# Tables this prototype adds to the lake of pbp_versions.py (hook: its table list is extended, nothing is replaced).
EXTRA_TABLES = {
    "games": {"stage": "games_ingest", "order": lambda r: r["game_id"], "json": (), "id": "game_id"},
    "team_box": {"stage": "team_box_ingest", "order": lambda r: str(r["team_id"]), "json": ()},
    "player_box": {"stage": "player_box_ingest", "order": lambda r: (str(r["team_id"]), str(r["player_id"])), "json": ()},
    "game_gate_results": {"stage": "game_gate", "order": None, "json": (), "id": "game_id"},
}
for _t, _spec in EXTRA_TABLES.items():
    PV.TABLES.setdefault(_t, _spec)

BOX_STATS = ("points", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf")
FOULS = ("PersonalFoul", "Technical Foul")


@dataclass
class GameInput:
    """Everything one game brings into the lake. Row-level and private; prints as its code only."""
    code: str
    game: dict = field(repr=False)                    # the neutral game row the fold reads (fold_all.neutral_game)
    games_row: dict = field(repr=False)               # the stored games row
    body: bytes = field(repr=False)                   # the play-by-play pull as received
    fetched: str = field(repr=False)
    headers: dict | None = field(repr=False, default=None)
    http_status: int = field(repr=False, default=200)
    record_fetched: str = field(repr=False, default="")
    team_box: list = field(repr=False, default_factory=list)       # official rows (two) or empty
    player_box: list = field(repr=False, default_factory=list)     # official rows of the teams we hold a player box for
    box_fetched: str = field(repr=False, default="")
    published: dict = field(repr=False, default_factory=dict)      # {("team", team id) | ("player", player id): the publisher's own block}


def games_row(game: dict, record: dict) -> dict:
    """The stored games row: neutral ids and scores, the season and the tip time. No team name is taken over."""
    hp = record.get("homePeriodPoints")
    return {"game_id": game["game_id"], "season": record.get("season"), "season_type": record.get("seasonType"), "status": record.get("status"),
            "home_team_id": game["home_team_id"], "away_team_id": game["away_team_id"], "neutral_site": game["neutral_site"],
            "home_away_source": game["home_away_source"], "home_score": game["home_score"], "away_score": game["away_score"],
            "overtime_periods": max(0, len(hp) - 2) if isinstance(hp, list) and hp else None,
            "conference_game": record.get("conferenceGame"), "tip_scheduled_utc": record.get("startDate")}


def _dig(o, dotted):
    for k in dotted.split("."):
        o = None if o is None else o.get(k)
    return o


def team_box_row(game_id: str, team_id, stats: dict, game_minutes) -> dict:
    """One official team-box row in the columns of schema/tables/team_box.yaml (the columns this prototype reads)."""
    g = lambda p: _dig(stats, p)                                                         # noqa: E731
    return {"game_id": game_id, "team_id": team_id, "source": SOURCE, "points": g("points.total"), "fgm": g("fieldGoals.made"),
            "fga": g("fieldGoals.attempted"), "fg3m": g("threePointFieldGoals.made"), "fg3a": g("threePointFieldGoals.attempted"),
            "ftm": g("freeThrows.made"), "fta": g("freeThrows.attempted"), "oreb": g("rebounds.offensive"), "dreb": g("rebounds.defensive"),
            "ast": g("assists"), "stl": g("steals"), "blk": g("blocks"), "tov": g("turnovers.total"), "team_tov": g("turnovers.teamTotal"),
            "pf": g("fouls.total"), "tech_fouls": g("fouls.technical"), "flagrant_fouls": g("fouls.flagrant"),
            "largest_lead": g("points.largestLead"), "game_minutes": game_minutes, "possessions_source": g("possessions")}


def player_box_row(game_id: str, team_id, p: dict) -> dict:
    g = lambda k: _dig(p, k)                                                             # noqa: E731
    return {"game_id": game_id, "team_id": team_id, "player_id": p.get("athleteId"), "source": SOURCE, "minutes": g("minutes"),
            "points": g("points"), "fgm": g("fieldGoals.made"), "fga": g("fieldGoals.attempted"), "fg3m": g("threePointFieldGoals.made"),
            "fg3a": g("threePointFieldGoals.attempted"), "ftm": g("freeThrows.made"), "fta": g("freeThrows.attempted"),
            "oreb": g("rebounds.offensive"), "dreb": g("rebounds.defensive"), "ast": g("assists"), "stl": g("steals"), "blk": g("blocks"),
            "tov": g("turnovers"), "pf": g("fouls"), "starter": g("starter")}


def _latest_private(pattern: str):
    """(rows, path) of the newest private file that matches, or ([], None)."""
    files = sorted((D.private_root() / "data" / "licensed" / "cbbd").glob(pattern))
    for f in reversed(files):
        try:
            return json.loads(f.read_text(encoding="utf-8")), f
        except (OSError, ValueError):
            continue
    return [], None


def _file_fetched(path) -> str:
    hp = Path(path).with_suffix(".headers")
    headers, _ = PV.read_headers(hp if hp.exists() else None)
    return PV.fetched_at(headers, path)


def load_inputs(codes=None, no_record: list | None = None) -> list:
    """The held games as GameInput (private). Empty when the private data is absent.
    no_record: a list that takes the codes of games no games file names. Such a game has no games row, so it is not
    ingested (pbp_status missing_record in item 1); it is listed, never a crash."""
    refs = D.discover_games()
    if codes:
        refs = [r for r in refs if r.code in set(codes)]
    tb_rows, tb_path = _latest_private("*/[0-9][0-9]_games_teams*.json")
    pb_rows, pb_path = _latest_private("*/[0-9][0-9]_games_players*.json")
    tb = {r["gameId"]: r for r in tb_rows if isinstance(r, dict)}
    pb = defaultdict(list)
    for r in pb_rows:
        if isinstance(r, dict):
            pb[r["gameId"]].append(r)
    out = []
    for ref in refs:
        record = F.game_record(ref)
        if record is None:
            if no_record is not None:
                no_record.append(ref.code)
            continue
        game = F.neutral_game(record)
        gid = game["game_id"]
        path = ref.plays_path
        headers, status = PV.read_headers(ref.headers_path())
        gi = GameInput(ref.code, game, games_row(game, record), path.read_bytes(), PV.fetched_at(headers, path), headers, status,
                       record_fetched=_file_fetched(ref.record_file))
        t = tb.get(ref.cbbd_game_id)
        if t:
            gi.box_fetched = _file_fetched(tb_path)
            gi.team_box = [team_box_row(gid, t["teamId"], t["teamStats"], t.get("gameMinutes")),
                           team_box_row(gid, t["opponentId"], t["opponentStats"], t.get("gameMinutes"))]
            gi.published[("team", t["teamId"])] = dict(t["teamStats"], pace=t.get("pace"))
            gi.published[("team", t["opponentId"])] = dict(t["opponentStats"], pace=t.get("pace"))
        for row in pb.get(ref.cbbd_game_id, []):
            gi.box_fetched = gi.box_fetched or _file_fetched(pb_path)
            for p in row.get("players") or []:
                gi.player_box.append(player_box_row(gid, row["teamId"], p))
                gi.published[("player", p.get("athleteId"))] = p
        out.append(gi)
    return out


# ------------------------------------------------------------------------------------------------ stages of this file
def _gate_tables():
    if "gate" not in _C:
        pack = D.load_pack()
        _C["gate"] = (F.gate_params(pack), F.break_classes(pack))
    return _C["gate"]


def in_gate(ctx):
    g = ctx.game
    return [("events", D.slice_hash(ctx.rows["events"], PV.FOLD_COLS, ["event_id"]), ctx.src("events")),
            ("state_transitions", ctx.keys["state_transitions"], ctx.src("state_transitions")),
            ("games", D.content_hash({k: g[k] for k in ("game_id", "home_score", "away_score")}), {"table": "games"})]


def st_gate(ctx):
    """events -> game_gate_results: the game gate of item 1 (ALG-TN-4), run on the stored events."""
    f = F.fold_game(ctx.game, [PV.harness_row(e) for e in PV.canonical_events(ctx.rows["events"])])
    gp, classes = _gate_tables()
    row = F.game_gate(f, f.poss, gp, classes)
    row["state_version"] = D.state_version(ctx.keys["state_transitions"])
    return {"game_gate_results": [row]}, {"pbp_status": row["pbp_status"], "lineup_status": row["lineup_status"]}


BOX_EVENT_COLS = ("event_id", "period", "play_type", "side", "scoring_play", "score_value", "participant_ids", "shot", "home_score", "away_score")


def in_box(ctx):
    g = ctx.game
    return [("events", D.slice_hash(ctx.rows["events"], BOX_EVENT_COLS, ["event_id"]), ctx.src("events")),
            ("lineup_stints", D.slice_hash(ctx.rows["lineup_stints"], ["stint_key", "side", "lineup", "duration_ds"], ["stint_key"]), ctx.src("lineup_stints")),
            ("possessions", D.slice_hash(ctx.rows["possessions"], ["possession_key", "side"], ["possession_key"]), ctx.src("possessions")),
            ("games", D.content_hash({k: g[k] for k in ("game_id", "home_team_id", "away_team_id")}), {"table": "games"})]


def box_credits(e: dict) -> list:
    """The box-score credits of one event: [(stat, amount, player id or None)]. The counting rules of a box score:
    a field-goal try is an attempt whatever its result; a three is a try of value 3; a made shot gives its value in
    points and an assist to the passer the row names; a free-throw row is an attempt and, when it scores, a make;
    offensive and defensive rebound rows count, a dead-ball rebound row does not; personal and technical foul rows
    both count as fouls (the official box total includes technicals); a turnover row without a player is a team
    turnover and still a turnover."""
    pt, shot = e["play_type"], e["shot"] or {}
    first = e["participant_ids"][0] if e["participant_ids"] else None
    out = []
    if pt in PV.FG_TYPES or pt == "MadeFreeThrow":
        shooter = shot.get("shooter_id") if shot.get("shooter_id") is not None else first
        made, value = bool(e["scoring_play"]), e["score_value"] or 0
        if pt == "MadeFreeThrow":
            out.append(("fta", 1, shooter))
            if made:
                out += [("ftm", 1, shooter), ("points", value, shooter)]
        else:
            three = shot.get("range") == "three_pointer" if shot.get("range") else value == 3
            out.append(("fga", 1, shooter))
            if three:
                out.append(("fg3a", 1, shooter))
            if made:
                out += [("fgm", 1, shooter), ("points", value, shooter)]
                if three:
                    out.append(("fg3m", 1, shooter))
                if shot.get("assisted") and shot.get("assisted_by_id") is not None:
                    out.append(("ast", 1, shot["assisted_by_id"]))
    elif pt == "Offensive Rebound":
        out.append(("oreb", 1, first))
    elif pt == "Defensive Rebound":
        out.append(("dreb", 1, first))
    elif pt == "Steal":
        out.append(("stl", 1, first))
    elif pt == "Block Shot":
        out.append(("blk", 1, first))
    elif pt in FOULS:
        out.append(("pf", 1, first))
    elif pt == "Lost Ball Turnover":
        out.append(("tov", 1, first))
        if first is None:
            out.append(("team_tov", 1, None))
    return out


def st_box(ctx):
    """events, lineup stints, possessions -> team_game_pbp (two rows) and player_game_pbp (one row per player seen)."""
    g, gid = ctx.game, ctx.game["game_id"]
    team = {s: dict.fromkeys(BOX_STATS + ("team_tov",), 0) for s in SIDES}
    by_period = {s: Counter() for s in SIDES}
    lead = {s: 0 for s in SIDES}
    players = defaultdict(lambda: dict.fromkeys(BOX_STATS, 0))
    max_period = 1
    for e in ctx.rows["events"]:
        max_period = max(max_period, e["period"])
        if e["home_score"] is not None and e["away_score"] is not None:
            lead["home"] = max(lead["home"], e["home_score"] - e["away_score"])
            lead["away"] = max(lead["away"], e["away_score"] - e["home_score"])
        side = e["side"]
        if side not in SIDES:
            continue
        for stat, amount, player in box_credits(e):
            team[side][stat] += amount
            if player is not None and stat != "team_tov":
                players[(side, player)][stat] += amount
            if stat == "points":
                by_period[side][e["period"]] += amount
    seconds = defaultdict(int)
    for s in ctx.rows["lineup_stints"]:
        for p in (q for q in s["lineup"].split("|") if q):
            seconds[(s["side"], p)] += s["duration_ds"] // 10
    known = {(side, str(p)): p for side, p in players}
    for side, p in seconds:
        known.setdefault((side, p), int(p) if p.lstrip("-").isdigit() else p)
    n_poss = Counter(p["side"] for p in ctx.rows["possessions"])
    game_seconds = sum(PV.period_len_ds(p) for p in range(1, max_period + 1)) // 10
    teams, plrs = [], []
    for side in SIDES:
        tid = g[f"{side}_team_id"]
        teams.append({"row_id": D.det_id("tg", gid, PASS, tid), "game_id": gid, "pass": PASS, "team_id": tid, "side": side,
                      **{k: team[side][k] for k in BOX_STATS},
                      "points_by_period": [by_period[side][p] for p in range(1, max_period + 1)], "team_tov": team[side]["team_tov"],
                      "possessions": n_poss[side], "largest_lead": lead[side], "game_seconds": game_seconds})
    for (side, ps), p in sorted(known.items(), key=lambda kv: kv[0]):
        tid = g[f"{side}_team_id"]
        plrs.append({"row_id": D.det_id("pg", gid, PASS, tid, p), "game_id": gid, "pass": PASS, "team_id": tid, "player_id": p, "side": side,
                     "seconds_played": seconds.get((side, ps), 0), **players.get((side, p), dict.fromkeys(BOX_STATS, 0))})
    return {"team_game_pbp": teams, "player_game_pbp": plrs}, {"team_rows": len(teams), "player_rows": len(plrs)}


# Declarations completed after the checks of item 3 (lineage.code_audit, lineage.config_audit): every stage writes
# through the partition writer of pbp_versions.py, whose paths hold the pass name defined in fold_all.py; the box
# stage reads the period lengths and the shot types through the harness; the gate folds the game again, so it reads
# the fold's config.
INGEST_CODE = (ME, "tools/specgen/platform/pbp_versions.py", "tools/specgen/platform/fold_all.py", "tools/specgen/platform/dplib.py")
OWN_CODE = PV.FOLD_CODE + (ME,)
STAGES = {
    "games_ingest": {"writes": ("games",), "config": [], "code": INGEST_CODE},
    "team_box_ingest": {"writes": ("team_box",), "config": [], "code": INGEST_CODE},
    "player_box_ingest": {"writes": ("player_box",), "config": [], "code": INGEST_CODE},
    "events_from_pbp": PV.STAGES["events_from_pbp"],
    "state_fold": PV.STAGES["state_fold"],
    "game_gate": {"writes": ("game_gate_results",), "config": PV.FOLD_CONFIG + [(PACK_PATH, ["team_neutral.break_classes", "team_neutral.params"])],
                  "code": PV.FOLD_CODE + (ME,), "inputs": in_gate, "run": st_gate},
    "possessions_chances": PV.STAGES["possessions_chances"],
    "lineup_stints": PV.STAGES["lineup_stints"],
    "box_from_pbp": {"writes": ("team_game_pbp", "player_game_pbp"), "config": PV.CLOCK_CONFIG, "code": OWN_CODE, "inputs": in_box, "run": st_box},
}
PIPELINE = ("events_from_pbp", "state_fold", "game_gate", "possessions_chances", "lineup_stints", "box_from_pbp")     # below the parse
INGEST = ("games_ingest", "team_box_ingest", "player_box_ingest")
LAKE_TABLES = ("pbp_plays", "games", "team_box", "player_box", "events", "state_transitions", "state_segments", "game_gate_results",
               "possessions", "chances", "lineup_stints", "team_game_pbp", "player_game_pbp")


def run_ingest(lake: PV.Lake, sid: str, game_id: str, rows: list, known_from_utc: str, reason="first_build", source=None) -> str:
    """One ingest stage for one game: a source table written as a content partition under its output key. -> status.
    source: the raw file the rows were read from, as the manifest names it (hook for item 3, which registers the
    source files in the raw store; without it the manifest says raw_file and names no file)."""
    st = STAGES[sid]
    table = st["writes"][0]
    t0, c0 = time.perf_counter(), time.process_time()
    inputs = [("source_rows", D.content_hash(rows), source or {"table": "raw_file"})]
    cv, cf = PV.stage_versions(sid, STAGES)
    key = D.output_key(sid, cv, cf, [(n, h) for n, h, _ in inputs])
    run_id = D.new_run_id()
    if lake.manifest(table, key):
        status = "skipped_cached"
    else:
        status = "ok"
        lake.write_partition(table, key, game_id, rows, cv, cf, [{"name": n, "slice_hash": h, "source": s} for n, h, s in inputs], run_id)
    lake.set_pointer(table, game_id, key, known_from_utc, reason, run_id)
    lake.write_run(PV.run_record(sid, status, key, inputs, [{"table": table, "n_rows": len(rows)}], t0, c0, run_id=run_id, stages=STAGES))
    return status


def build_game(lake: PV.Lake, gi: GameInput, body: bytes | None = None, fetched: str | None = None, slot="first") -> dict:
    """One game into the lake: the game row, the official box when held, then the pull through every stage.
    body, fetched: another pull of the same game (a correction); the ingest stages are then skipped as cached."""
    gid = gi.game["game_id"]
    rep = {"ingest": {"games_ingest": run_ingest(lake, "games_ingest", gid, [gi.games_row], gi.record_fetched or gi.fetched)}}
    if gi.team_box:
        rep["ingest"]["team_box_ingest"] = run_ingest(lake, "team_box_ingest", gid, gi.team_box, gi.box_fetched or gi.fetched)
    if gi.player_box:
        rep["ingest"]["player_box_ingest"] = run_ingest(lake, "player_box_ingest", gid, gi.player_box, gi.box_fetched or gi.fetched)
    rep["pull"] = PV.register_pull(lake, gi.game, gi.body if body is None else body, fetched or gi.fetched, gi.headers, gi.http_status, slot,
                                   stages=STAGES, pipeline=PIPELINE)
    return rep


def build_lake(root, inputs: list, fresh=True) -> PV.Lake:
    root = D.ensure_private(root)
    if fresh and root.exists():
        shutil.rmtree(root)
    lake = PV.Lake(root)
    for gi in inputs:
        build_game(lake, gi)
    return lake


def lake_games(lake: PV.Lake) -> list:
    return sorted(p.name.split("=", 1)[1] for p in (lake.root / "catalog" / "current_pointers" / "games").glob("game_id=*"))


def lake_checks(lake: PV.Lake) -> dict:
    """N-EN-27: a manifest on every partition, a pointer for every (table, game), rows of the file = rows of the manifest."""
    import pyarrow.parquet as pq

    parts = lake.partitions()
    with_manifest = rows_equal = 0
    by_table, bytes_ = Counter(), 0
    for p in parts:
        rel = p.relative_to(lake.root).parts
        table, key, gid = rel[1], rel[3].split("=", 1)[1], rel[4].split("=", 1)[1]
        man = lake.manifest(table, key)
        by_table[table] += 1
        bytes_ += p.stat().st_size
        if man and man["game_id"] == gid:
            with_manifest += 1
            rows_equal += int(pq.ParquetFile(p).metadata.num_rows == man["n_rows"] and D.file_sha256(p) == man["file_sha256"])
    pointers = missing = 0
    for p in parts:
        rel = p.relative_to(lake.root).parts
        table, gid = rel[1], rel[4].split("=", 1)[1]
        if table in ("pbp_diffs", "change_sets", "stat_corrections"):
            continue
        pointers += 1
        missing += int(not lake.pointer_lines(table, gid))
    return {"partitions": len(parts), "partitions_with_manifest": with_manifest, "partitions_file_equals_manifest": rows_equal,
            "partitions_needing_a_pointer": pointers, "partitions_without_a_pointer": missing, "partitions_by_table": dict(sorted(by_table.items())),
            "bytes": bytes_, "games": len(lake_games(lake))}


def content_files(lake: PV.Lake) -> dict:
    """{path below the lake root: sha256} of every content partition (ids and keys are in the path)."""
    return {str(p.relative_to(lake.root)): D.file_sha256(p) for p in lake.partitions()}


# ============================================================================================== the SQL text of the repo
_HEADER = re.compile(r"^--\s*([a-z_]+):\s*(.*)$")


def _read_sql(path: Path) -> dict:
    """A view or macro file: header lines `-- key: value`, free comment lines, then one SELECT."""
    meta, body = {}, []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = _HEADER.match(line)
        if m and not body:
            meta[m.group(1)] = m.group(2).strip()
        elif not line.startswith("--"):
            body.append(line)
    lst = lambda k: [x.strip() for x in meta.get(k, "").split(",") if x.strip()]         # noqa: E731
    return {"name": meta.get("view") or meta.get("macro"), "file": path.name, "layer": meta.get("layer"), "grain": meta.get("grain"),
            "key": lst("key"), "reads": lst("reads"), "filters": lst("filters"), "clock": lst("clock"), "cut": meta.get("cut"),
            "gate": meta.get("gate"), "served": meta.get("served", "yes") == "yes", "parameters": lst("parameters"),
            "sql": "\n".join(body).strip(), "is_macro": "macro" in meta}


def sql_views() -> list:
    if "views" not in _C:
        _C["views"] = [_read_sql(p) for p in sorted((SQL_DIR / "views").glob("*.sql"))]
    return _C["views"]


def sql_macros() -> dict:
    if "macros" not in _C:
        _C["macros"] = {m["name"]: m for m in (_read_sql(p) for p in sorted((SQL_DIR / "macros").glob("*.sql")))}
    return _C["macros"]


def view_of_grain() -> dict:
    return {v["grain"]: v for v in sql_views()}


def view_columns(sql: str) -> list:
    """Output column names of a view text: the last name of each item of its final select list."""
    depth, start, last_select = 0, None, None
    for m in re.finditer(r"\(|\)|\bSELECT\b|\bFROM\b", sql):
        t = m.group(0)
        if t == "(":
            depth += 1
        elif t == ")":
            depth -= 1
        elif t == "SELECT" and depth == 0:
            last_select, start = m.end(), None
        elif t == "FROM" and depth == 0 and last_select is not None and start is None:
            start = (last_select, m.start())
    items, depth, cur = [], 0, ""
    for ch in sql[start[0]:start[1]]:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            items.append(cur)
            cur = ""
        else:
            cur += ch
    items.append(cur)
    return [re.split(r"\s|\.", it.strip())[-1] for it in items if it.strip()]


_NOT_SHARED = (
    (r"::", "the :: cast"), (r"\bILIKE\b", "ILIKE"), (r"\bQUALIFY\b", "QUALIFY"), (r"\b(GREATEST|LEAST)\s*\(", "GREATEST / LEAST"),
    (r"\bIFNULL\s*\(", "IFNULL"), (r"\b(STRFTIME|DATE_TRUNC|EPOCH|JULIANDAY)\s*\(", "a date function"), (r"//", "integer division //"),
    (r"\b(UNNEST|LIST|STRUCT|JSON_EXTRACT|LIST_VALUE)\s*\(", "a list, struct or JSON function"), (r"\[", "list indexing"),
    (r"`", "a back-quoted name"), (r'"', "a double-quoted name"), (r"\b(PRAGMA|ATTACH|GLOB|ROWID)\b", "an engine-only keyword"),
    (r"\bGROUP BY ALL\b|\bEXCLUDE\b|\bREPLACE\s*\(", "a DuckDB-only shorthand"), (r"\bSELECT\s+\*", "SELECT * (columns are named)"),
)


def dialect_problems(sql: str) -> list:
    """Why a SQL text is outside the part of the dialect DuckDB and the shim's engine share. Empty = inside.
    A division is always CAST(a AS DOUBLE) / b: an integer divided by an integer is a different number in the two."""
    text = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    out = [what for rx, what in _NOT_SHARED if re.search(rx, text, re.I)]
    for m in re.finditer(r"/", text):
        before = text[:m.start()].rstrip()
        if not before.endswith("AS DOUBLE)"):
            out.append("a division whose left side is not CAST(... AS DOUBLE)")
            break
    return out


TEAM_ID_COLUMNS = ("team_id", "opp_team_id", "home_team_id", "away_team_id", "defense_team_id", "focus_team_id", "other_team_id")
_TEAM_LITERAL = re.compile(r"\b(" + "|".join(TEAM_ID_COLUMNS) + r")\s*(=|<>|!=|\bIN\b)\s*[\d'(]", re.I)
_PROGRAMME = re.compile(r"(?<![a-z0-9])(msu|spartan|spartans|michigan)(?![a-z0-9])", re.I)


def neutrality_problems(sql: str, forbidden=()) -> list:
    """Hard-wired teams in a SQL text: a team-id column compared with a literal, a programme word, a held team name."""
    text = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    out = [f"team id compared with a literal: {m.group(0)}" for m in _TEAM_LITERAL.finditer(text)]
    out += [f"programme word: {m.group(0)}" for m in _PROGRAMME.finditer(sql)]
    low = sql.lower()
    out += ["a held team name or game id" for f in forbidden if f and str(f).lower() in low]
    return out


# =============================================================================================== the engine (the shim)
class Shim:
    """SQLite in memory. Parquet is read by pyarrow; the SQL text is the repo's, unchanged but for the parameter mark."""
    name = "sqlite_shim"

    def __init__(self):
        self.con = sqlite3.connect(":memory:")
        self.version = f"sqlite {sqlite3.sqlite_version} (pyarrow reads the Parquet files)"

    def base(self, name: str, columns: list, files: list) -> int:
        import pyarrow.parquet as pq

        self.con.execute(f"CREATE TABLE {name} ({', '.join(columns)})")
        n = 0
        for f in files:
            have = set(pq.ParquetFile(f).schema_arrow.names)
            t = pq.read_table(f, columns=[c for c in columns if c in have]).to_pydict()
            cols = [t.get(c) for c in columns]
            m = len(next(c for c in cols if c is not None)) if any(c is not None for c in cols) else 0
            self.con.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(columns))})",
                                 zip(*[c if c is not None else [None] * m for c in cols]))
            n += m
        return n

    def table(self, name: str, columns: list, rows: list) -> None:
        self.con.execute(f"CREATE TABLE {name} ({', '.join(columns)})")
        self.con.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(columns))})", rows)

    def view(self, name: str, sql: str) -> None:
        self.con.execute(f"CREATE VIEW {name} AS {sql}")

    def query(self, sql: str, args: dict | None = None) -> list:
        cur = self.con.execute(re.sub(r"\$([a-z_][a-z0-9_]*)", r":\1", sql, flags=re.I), args or {})
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]


# Columns of each base view. A base view names its columns: a file written before a column existed gives null there.
BASE = {
    "games": ["game_id", "season", "season_type", "status", "home_team_id", "away_team_id", "neutral_site", "home_away_source", "home_score",
              "away_score", "overtime_periods", "conference_game", "tip_scheduled_utc"],
    "game_gate_results": ["game_id", "pass", "state_version", "pbp_status", "lineup_status", "untyped_transitions", "segment_breaks",
                          "view_cells_differ", "final_score_equal", "possession_diff_max"],
    "events": ["game_id", "pass", "event_id", "period", "seconds_remaining", "order_index", "play_type", "side", "home_score", "away_score",
               "scoring_play", "score_value"],
    "possessions": ["game_id", "pass", "possession_key", "possession_id", "side", "period", "from_gc_ds", "to_gc_ds", "score_home_start",
                    "score_away_start", "points_home", "points_away", "n_chances"],
    "chances": ["game_id", "pass", "chance_key", "chance_id", "possession_key", "side", "period", "from_gc_ds", "to_gc_ds", "points_home", "points_away"],
    "lineup_stints": ["game_id", "pass", "stint_key", "stint_num", "side", "lineup", "n_players", "from_period", "from_gc_ds", "to_period",
                      "to_gc_ds", "duration_ds"],
    "team_game_pbp": ["game_id", "pass", "team_id", "side", *BOX_STATS, "team_tov", "possessions", "largest_lead", "game_seconds"],
    "player_game_pbp": ["game_id", "pass", "team_id", "player_id", "side", "seconds_played", *BOX_STATS],
    "team_box": ["game_id", "team_id", *BOX_STATS, "team_tov", "largest_lead", "game_minutes", "possessions_source"],
    "player_box": ["game_id", "team_id", "player_id", "minutes", *BOX_STATS],
    "state_second": ["game_id", "pass", "period", "game_clock_s", "score_home", "score_away", "team_in_possession", "team_fouls_home",
                     "team_fouls_away", "bonus_home", "bonus_away", "timeouts_left_home", "timeouts_left_away"],
    "state_frame": ["game_id", "pass", "video_id", "frame_index", "period", "game_clock_s", "score_home", "score_away", "team_in_possession",
                    "lineup_home", "lineup_away"],
}
FOLD_DOWNSTREAM = ("game_gate_results", "possessions", "chances", "lineup_stints", "team_game_pbp", "player_game_pbp")
SESSION_TABLES = ("games", "team_box", "player_box", "events", "state_transitions", "state_segments") + FOLD_DOWNSTREAM
OFFICIAL_TABLES = ("team_box", "player_box")
NOT_BUILT_TABLES = ("state_second", "state_frame")
BOX_MODES = ("official_then_fold", "fold_only")


# ============================================================================================ the session (ALG-QL-1)
class Session:
    """One output per (table, game, pass), chosen once from the pointer log; then the views over exactly those files.

    as_of_known: 'latest' or a UTC time (the last pointer line known at or before it is taken).
    pins: {game_id: state_version}: that game's fold and everything below it are taken from that state version.
    box: 'official_then_fold' (DD-QL-4) or 'fold_only' (no official box is bound: any game from play-by-play alone).
    require_current: the bound outputs of this file's stages must carry today's code version and config hash."""

    def __init__(self, lake: PV.Lake, as_of_known="latest", pins=None, box="official_then_fold", require_current=False):
        if box not in BOX_MODES:
            raise CallError(f"box is one of {BOX_MODES}")
        t0 = time.perf_counter()
        self.lake, self.as_of, self.box, self.pins = lake, as_of_known, box, dict(pins or {})
        self.bound, self.known_from = {}, {}
        games = lake_games(lake)
        for gid in set(self.pins) - set(games):
            raise NotBuilt(f"E-NOT-BUILT: a pin names a game the lake does not hold ({len(self.pins)} pins)")
        for gid in games:                                                        # step 2
            for table in SESSION_TABLES:
                if box == "fold_only" and table in OFFICIAL_TABLES:
                    continue
                lines = lake.pointer_lines(table, gid)
                if as_of_known != "latest":
                    lines = [ln for ln in lines if ln["known_from_utc"] <= as_of_known]
                if lines:
                    self.bound[(table, gid)] = lines[-1]["output_key"]
                    self.known_from[(table, gid)] = lines[-1]["known_from_utc"]
            if gid in self.pins:
                self._pin(gid, self.pins[gid])
        if require_current:                                                      # step 4
            self._require_current()
        self._verify()                                                           # step 5
        self.snapshot_id = D.det_id("sn", sorted([t, g, PASS, k] for (t, g), k in self.bound.items()) or ["empty"])     # step 6
        self.engine = Shim()                                                     # step 7
        self.rows_loaded = self._load()
        self.open_s = time.perf_counter() - t0

    # -- step 3, a pin
    def _pin(self, gid, state_version) -> None:
        """The outputs that belonged to one state version of a game, read from the pointer logs alone: the fold's
        output is the pinned one; every table below it takes the last output set while that fold output was current;
        the events take the output that was current when it was set. An output key is content, so two state versions
        may share a partition below the fold; a manifest names only the first of them and cannot answer this."""
        if not str(state_version).startswith("sv-"):
            raise CallError("a pin is {game_id: state_version (sv-...)}")
        fold_key = "ok-" + state_version[3:]
        lines = self.lake.pointer_lines("state_transitions", gid)
        at = [i for i, ln in enumerate(lines) if ln["output_key"] == fold_key]
        if not at:
            raise NotBuilt(f"E-NOT-BUILT: the pinned game has no state version {state_version}")
        start = lines[at[-1]]["set_at_utc"]
        end = lines[at[-1] + 1]["set_at_utc"] if at[-1] + 1 < len(lines) else None
        chain = {"state_transitions": (fold_key, lines[at[-1]]["known_from_utc"]), "state_segments": (fold_key, lines[at[-1]]["known_from_utc"])}
        for table in ("events",) + FOLD_DOWNSTREAM:
            ls = self.lake.pointer_lines(table, gid)
            ls = [ln for ln in ls if ln["set_at_utc"] <= start] if table == "events" else [ln for ln in ls if end is None or ln["set_at_utc"] < end]
            if not ls:
                raise NotBuilt(f"E-NOT-BUILT: {table} of the pinned game is not built for state version {state_version}")
            chain[table] = (ls[-1]["output_key"], ls[-1]["known_from_utc"])
        for table, (key, known) in chain.items():
            self.bound[(table, gid)] = key
            self.known_from[(table, gid)] = known

    # -- step 4
    def _require_current(self) -> None:
        for (table, gid), key in sorted(self.bound.items()):
            man = self.lake.manifest(table, key)
            sid = PV.TABLES[table]["stage"]
            if sid in STAGES and man and (man["code_version"], man["config_hash"]) != PV.stage_versions(sid, STAGES):
                raise NotBuilt(f"E-NOT-BUILT: {table} of a game is bound to an output of an older code version or config hash ({key}); "
                               "the output under today's versions is not built")

    # -- step 5
    def _verify(self) -> None:
        import pyarrow.parquet as pq

        for (table, gid), key in self.bound.items():
            man, path = self.lake.manifest(table, key), self.lake.part_path(table, key, gid)
            if not man or not path.exists():
                raise NotBuilt(f"E-NOT-BUILT: {table} output {key} has no manifest or no file")
            if pq.ParquetFile(path).metadata.num_rows != man["n_rows"]:
                raise NotBuilt(f"E-MANIFEST: {table} output {key}: the file holds another number of rows than its manifest says")
            if D.file_sha256(path) != man["file_sha256"]:       # the snapshot id names content: a file that changed is not that content
                raise NotBuilt(f"E-MANIFEST: {table} output {key}: the file does not hash to what its manifest says")

    # -- step 7
    def files(self, table) -> list:
        return [str(self.lake.part_path(table, key, gid)) for (t, gid), key in sorted(self.bound.items()) if t == table]

    def _load(self) -> dict:
        n = {}
        for table, cols in BASE.items():
            n[table] = self.engine.base(f"b_{table}", cols, self.files(table) if table not in NOT_BUILT_TABLES else [])
        self.engine.table("c_bound", ["table_name", "game_id", "pass", "output_key", "known_from_utc"],
                          [(t, g, PASS, k, self.known_from.get((t, g))) for (t, g), k in sorted(self.bound.items())])
        for v in sql_views():
            self.engine.view(v["name"], v["sql"])
        return n

    def sql(self, text: str, args: dict | None = None) -> list:
        return self.engine.query(text, args)

    def macro(self, name: str, **kw) -> list:
        """A table macro of sql/macros/, run as its body with the parameters bound (the shim has no macros)."""
        m = sql_macros()[name]
        if set(kw) != set(m["parameters"]) or any(v is None for v in kw.values()):
            raise CallError(f"{name} takes exactly {m['parameters']}; there is no default (DD-TN-2)")
        text = m["sql"]
        for p in m["parameters"]:
            text = re.sub(rf"(?<!AS )\b{p}\b", f"${p}", text)
        return self.sql(text, kw)

    def duckdb_script(self) -> str:
        """The statements DuckDB would run for this session (base views over read_parquet, the catalogue rows, the
        views, the macros). Written for ACC-DP-QL-11; never executed in this environment. Holds private paths."""
        out = []
        for table, cols in BASE.items():
            files = self.files(table) if table not in NOT_BUILT_TABLES else []
            if files:
                lst = ", ".join("'" + f.replace("'", "''") + "'" for f in files)
                out.append(f"CREATE VIEW b_{table} AS SELECT {', '.join(cols)} FROM read_parquet([{lst}], union_by_name = true);")
            else:
                out.append(f"CREATE VIEW b_{table} AS SELECT {', '.join(f'NULL AS {c}' for c in cols)} WHERE FALSE;")
        vals = ", ".join("(" + ", ".join("NULL" if x is None else "'" + str(x) + "'" for x in (t, g, PASS, k, self.known_from.get((t, g)))) + ")"
                         for (t, g), k in sorted(self.bound.items()))
        out.append(f"CREATE VIEW c_bound AS SELECT * FROM (VALUES {vals}) AS t(table_name, game_id, pass, output_key, known_from_utc);")
        out += [f"CREATE VIEW {v['name']} AS\n{v['sql']};" for v in sql_views()]
        out += [f"CREATE MACRO {m['name']}({', '.join(m['parameters'])}) AS TABLE\n{m['sql']};" for m in sql_macros().values()]
        return "\n\n".join(out) + "\n"


# ================================================================================= registry and bindings (ALG-QL-2)
class Registry:
    """config/metrics.yaml as the query layer reads it: id -> the entry; the formula text is hashed as written."""

    def __init__(self, path=D.METRICS):
        doc = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        self.version = str(doc["version"])
        self.by_id = {m["id"]: m for c in doc["categories"] for m in c["metrics"]}
        self.count_block = doc.get("counts") or {}

    def formula_sha256(self, metric_id: str) -> str:
        return hashlib.sha256(self.by_id[metric_id]["formula"].encode("utf-8")).hexdigest()


def registry() -> Registry:
    if "registry" not in _C:
        _C["registry"] = Registry()
    return _C["registry"]


def load_bindings(path=BINDINGS_FILE) -> dict:
    doc = D.load_yaml_strict(path)
    return doc["bindings"]


GRAIN_KEYS = {"event": ["game_id", "event_id"], "possession": ["game_id", "possession_key"], "chance": ["game_id", "chance_key"],
              "lineup_stint": ["game_id", "stint_key"], "team_game": ["game_id", "team_id"], "player_game": ["game_id", "team_id", "player_id"],
              "game": ["game_id"], "team_season": ["season", "team_id"], "player_season": ["season", "team_id", "player_id"],
              "second": ["game_id", "period", "game_clock_s"], "frame": ["game_id", "video_id", "frame_index"]}
REACH = {"event": ("event", "game"), "possession": ("possession", "team_game", "game"), "chance": ("chance", "team_game", "game"),
         "lineup_stint": ("lineup_stint", "team_game"), "team_game": ("team_game", "team_season"),
         "player_game": ("player_game", "player_season"), "second": ("second",), "frame": ("frame",)}
AGGS = {"sum": "SUM({})", "max": "MAX({})", "min": "MIN({})", "count": "COUNT({})", "count_rows": "COUNT(*)"}
_TOKEN = re.compile(r'\s*(?:(\d+\.\d+|\d+)|m\("(M-[A-Z]+-\d{3})"\)|\$([a-z_][A-Za-z0-9_]*)|([A-Za-z_][A-Za-z0-9_]*)|([-+*/()]))')
_SQL_WORDS = {"CASE", "WHEN", "THEN", "ELSE", "END", "AND", "OR", "NOT", "IS", "NULL", "IN"}


def parse_value(text: str):
    """A value expression -> a tree: ('num', text) | ('ref', metric id) | ('param', name) | ('comp', name) |
    ('neg', x) | (op, left, right) with op in + - * /."""
    toks, pos = [], 0
    text = text.strip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise BindingError(f"cannot read the value expression at: {text[pos:pos + 20]!r}")
        num, ref, par, name, op = m.groups()
        toks.append(("num", num) if num else ("ref", ref) if ref else ("param", par) if par else ("comp", name) if name else ("op", op))
        pos = m.end()
    i = 0

    def peek():
        return toks[i] if i < len(toks) else (None, None)

    def atom():
        nonlocal i
        kind, v = peek()
        i += 1
        if kind == "op" and v == "(":
            e = expr()
            if peek() != ("op", ")"):
                raise BindingError("a bracket is not closed")
            i += 1
            return e
        if kind == "op" and v == "-":
            return ("neg", atom())
        if kind in ("num", "ref", "param", "comp"):
            return (kind, v)
        raise BindingError(f"unexpected {v!r} in a value expression")

    def term():
        nonlocal i
        e = atom()
        while peek() in (("op", "*"), ("op", "/")):
            op = peek()[1]
            i += 1
            e = (op, e, atom())
        return e

    def expr():
        nonlocal i
        e = term()
        while peek() in (("op", "+"), ("op", "-")):
            op = peek()[1]
            i += 1
            e = (op, e, term())
        return e

    tree = expr()
    if i != len(toks):
        raise BindingError("text is left over after the value expression")
    return tree


def _walk(tree):
    yield tree
    for sub in tree[1:]:
        if isinstance(sub, tuple):
            yield from _walk(sub)


class Compiler:
    """A binding -> the SQL text of one (grain view, grain, variant) and its binding_hash (ALG-QL-2)."""

    def __init__(self, bindings: dict | None = None, reg: Registry | None = None):
        self.bindings = bindings if bindings is not None else load_bindings()
        self.reg = reg or registry()
        self.views = view_of_grain()
        self.columns = {v["grain"]: view_columns(v["sql"]) for v in sql_views()}
        self._cache = {}

    # -- the binding as written
    def bases(self, metric_id) -> list:
        gb = self.bindings[metric_id]["grain_base"]
        return list(gb) if isinstance(gb, list) else [gb]

    def base_for(self, metric_id, grain) -> str:
        for base in self.bases(metric_id):
            if grain in REACH.get(base, ()):
                return base
        raise CallError(f"{metric_id} is bound on {self.bases(metric_id)}; grain {grain} cannot be reached from there")

    def variants(self, metric_id) -> dict:
        b = self.bindings[metric_id]
        return b.get("variants") or {"default": {"value": b["value"]}}

    def default_variant(self, metric_id) -> str:
        return next(iter(self.variants(metric_id)))

    def stale(self, metric_id) -> bool:
        """Step 1: the registry's formula text changed after the binding was written."""
        return metric_id not in self.reg.by_id or self.reg.formula_sha256(metric_id) != self.bindings[metric_id].get("formula_sha256")

    def spec(self, metric_id, variant=None) -> dict:
        """The fields of one variant: the binding's, overridden by the variant's own."""
        b = self.bindings[metric_id]
        vs = self.variants(metric_id)
        variant = variant or self.default_variant(metric_id)
        if variant not in vs:
            raise CallError(f"{metric_id} has no variant {variant!r}; it has {list(vs)}")
        v = vs[variant]
        return {"variant": variant, "value": v["value"], "scale": v.get("scale", b.get("scale", 1)), "n": v.get("n", b["n"]),
                "unit": v.get("unit", b["unit"]), "n_unit": b["n_unit"], "components": b["components"], "parameters": b.get("parameters") or {},
                "min_n": b.get("min_n"), "interval": b.get("interval") or {"method": "none"}, "regrain": b["regrain"],
                "row_filter": b.get("row_filter"), "kind": b["kind"]}

    # -- step 3: the variant and its references to other metrics
    def _resolve(self, metric_id, variant, base, seen=()) -> tuple:
        """-> (value tree with every reference replaced, {component: [agg, expr]}, {parameter: default})."""
        if metric_id in seen:
            raise BindingError(f"{metric_id} refers to itself through {seen}")
        if metric_id not in self.bindings:
            raise BindingError(f"a value refers to {metric_id}, which has no binding")
        if base not in self.bases(metric_id):
            raise BindingError(f"a reference across grain views: {metric_id} is not bound on {base}")
        s = self.spec(metric_id, variant)
        comps, pars = {}, dict(s["parameters"])

        def sub(t):
            if t[0] == "ref":
                rt, rc, rp = self._resolve(t[1], None, base, seen + (metric_id,))
                rs = self.spec(t[1])
                self._merge(comps, rc, t[1])
                for k, v in rp.items():
                    if pars.setdefault(k, v) != v:
                        raise BindingError(f"parameter {k} has two defaults through a reference to {t[1]}")
                return rt if rs["scale"] == 1 else ("*", ("num", str(rs["scale"])), rt)
            return t if t[0] in ("num", "param", "comp") else (t[0],) + tuple(sub(x) for x in t[1:])

        tree = sub(parse_value(s["value"]))
        used = {t[1] for t in _walk(tree) if t[0] == "comp"} | {s["n"]}
        own = {k: v for k, v in s["components"].items() if k in used}
        self._merge(comps, own, metric_id)
        missing = used - set(comps)
        if missing:
            raise BindingError(f"{metric_id}: the value or n names {sorted(missing)}, which is no component")
        for t in _walk(tree):
            if t[0] == "param" and t[1] not in pars:
                raise BindingError(f"{metric_id}: the value names ${t[1]}, which is no parameter of the binding")
        return tree, comps, pars

    @staticmethod
    def _merge(into, more, who):
        for k, v in more.items():
            if into.setdefault(k, v) != v:
                raise BindingError(f"component {k} is defined twice with different text (through {who})")

    # -- steps 4 to 8
    def _expr_sql(self, t) -> str:
        if t[0] == "num":
            return t[1]
        if t[0] == "comp":
            return f"c_{t[1]}"
        if t[0] == "param":
            return f"$p_{t[1]}"
        if t[0] == "neg":
            return f"(-{self._expr_sql(t[1])})"
        a, b = self._expr_sql(t[1]), self._expr_sql(t[2])
        return f"(CAST({a} AS DOUBLE) / NULLIF({b}, 0))" if t[0] == "/" else f"({a} {t[0]} {b})"

    def _component_sql(self, name, agg, expr, columns, pars, complete="") -> str:
        """complete: the SQL condition "every component of this text is there on the row" (ALG-QL-2 step 5). A row
        that fails it enters no component, the row count included, so numerator and denominator read the same rows."""
        if agg not in AGGS:
            raise BindingError(f"component {name}: aggregation {agg} is not one of {sorted(AGGS)}")
        if agg == "count_rows":
            return f"SUM(CASE WHEN {complete} THEN 1 ELSE 0 END)" if complete else "COUNT(*)"
        if "/" in expr:
            raise BindingError(f"component {name}: a division belongs in the value expression, where it is guarded")
        for word in re.findall(r"\$?[A-Za-z_][A-Za-z0-9_]*", expr):
            if word.startswith("$"):
                if word[1:] not in pars:
                    raise BindingError(f"component {name}: {word} is no parameter of the binding")
            elif word.upper() not in _SQL_WORDS and word not in columns:
                raise BindingError(f"component {name}: {word} is no column of the grain view")
        text = re.sub(r"\$([A-Za-z_][A-Za-z0-9_]*)", r"$p_\1", expr)
        return AGGS[agg].format(f"CASE WHEN {complete} THEN {text} END" if complete else text)

    def filterable(self, base, grain) -> list:
        v = self.views[base]
        return sorted(set(v["key"]) | set(GRAIN_KEYS[grain]) | set(v["filters"]))

    def compile(self, metric_id, grain, variant=None) -> dict:
        """-> {sql, binding_hash, keys, components, parameters, spec, base}. One text per (metric, grain, variant):
        every filter, key and cut is in the text as an optional predicate, so the text does not depend on the call."""
        variant = variant or self.default_variant(metric_id)
        ck = (metric_id, grain, variant)
        if ck in self._cache:
            return self._cache[ck]
        base = self.base_for(metric_id, grain)
        s = self.spec(metric_id, variant)
        if grain != base and s["regrain"] == "none":
            raise CallError(f"{metric_id} says regrain: none; it is served at grain {base} only")
        view, cols = self.views[base], self.columns[base]
        tree, comps, pars = self._resolve(metric_id, variant, base)
        keys = GRAIN_KEYS[grain]
        for k in keys:
            if k not in cols:
                raise BindingError(f"grain {grain} needs column {k}, which view {view['name']} does not have")
        where = []
        if s["row_filter"]:
            where.append(f"({s['row_filter']})")
        if view["gate"]:
            where.append(f"{view['gate']} IN ({', '.join(repr(x) for x in GATE_PASS)})")
        where += [f"($f_{c} IS NULL OR {c} = $f_{c})" for c in self.filterable(base, grain)]
        if view["clock"]:
            pc, cc = view["clock"]
            where.append(f"($a_period IS NULL OR {pc} < $a_period OR ({pc} = $a_period AND {cc} >= $a_seconds_remaining))")
        if view["cut"]:
            where.append(f"($a_before_tip_utc IS NULL OR {view['cut']} < $a_before_tip_utc)")
        has_box = "box_source" in cols
        official = ["SUM(CASE WHEN box_source = 'official' THEN 1 ELSE 0 END) AS n_official"] if has_box else []
        # the complete-row rule: one condition for the whole text, over every component expression the value or n names
        exprs = sorted({re.sub(r"\$([A-Za-z_][A-Za-z0-9_]*)", r"$p_\1", e) for a, e in comps.values() if a != "count_rows"})
        complete = " AND ".join(f"({e}) IS NOT NULL" for e in exprs)
        left_out = f"SUM(CASE WHEN {complete} THEN 0 ELSE 1 END) AS n_rows_left_out" if complete else "0 AS n_rows_left_out"
        inner = ", ".join([*keys, "COUNT(*) AS n_rows", left_out, *official]
                          + [f"{self._component_sql(k, a, e, cols, pars, complete)} AS c_{k}" for k, (a, e) in sorted(comps.items())])
        value = self._expr_sql(tree)
        outer = ", ".join([*keys, f"{s['scale']} * {value} AS value" if s["scale"] != 1 else f"{value} AS value", f"c_{s['n']} AS n", "n_rows",
                           "n_rows_left_out"] + (["n_official"] if has_box else []) + [f"c_{k}" for k in sorted(comps)])
        sql = (f"WITH c AS (SELECT {inner} FROM {view['name']} WHERE {' AND '.join(where)} GROUP BY {', '.join(keys)}) "
               f"SELECT {outer} FROM c ORDER BY {', '.join(keys)}")
        sql = re.sub(r"\s+", " ", sql).strip()
        used = {t[1] for t in _walk(tree) if t[0] == "comp"}
        out = {"sql": sql, "binding_hash": D.det_id("qs", sql), "keys": keys, "components": sorted(comps), "value_components": sorted(used),
               "parameters": pars, "spec": s, "base": base, "view": view["name"], "filterable": self.filterable(base, grain), "has_box": has_box,
               "clock": bool(view["clock"]), "cut": bool(view["cut"])}
        self._cache[ck] = out
        return out


# ====================================================================================== the entry point (ALG-QL-3, 4)
def wilson(successes, trials, level) -> tuple:
    """Wilson score interval of a proportion, as a share 0-1."""
    if not trials:
        return None, None
    z = statistics.NormalDist().inv_cdf(0.5 + level / 2)
    p = successes / trials
    den = 1 + z * z / trials
    mid = (p + z * z / (2 * trials)) / den
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


class Layer:
    """The one entry point. A consumer holds a session and a metric id, never a formula."""

    def __init__(self, session: Session, compiler: Compiler | None = None):
        self.s, self.c = session, compiler or Compiler()
        self.timings = []

    def metric(self, metric_id, grain, keys=None, filters=None, parameters=None, as_of_event=None, variant=None, consumer=None) -> list:
        t0 = time.perf_counter()
        keys, filters, parameters, as_of_event = dict(keys or {}), dict(filters or {}), dict(parameters or {}), dict(as_of_event or {})
        head = {"metric_id": metric_id, "variant": variant, "grain": grain, "keys": dict(keys), "value": None, "n": None, "n_unit": None,
                "interval": {"lo": None, "hi": None, "method": "none", "level": None}, "min_n": None, "min_n_met": None, "unit": None,
                "binding_hash": "qs-none", "registry_version": self.c.reg.version, "snapshot_id": self.s.snapshot_id,
                "filters": filters, "parameters": parameters, "as_of_event": as_of_event or None, "components": {}, "box_source": None}
        if grain not in GRAIN_KEYS:                                              # step 2
            raise CallError(f"grain {grain!r} is not in the fixed list")
        if metric_id not in self.c.bindings:                                     # step 1
            return self._done([dict(head, status="not_bound")], t0, consumer)
        if self.c.stale(metric_id):
            return self._done([dict(head, status="stale_binding")], t0, consumer)
        q = self.c.compile(metric_id, grain, variant)                            # step 3
        spec = q["spec"]
        unknown = [k for k in list(keys) + list(filters) if k not in q["filterable"]]
        if unknown:
            raise CallError(f"{metric_id} at grain {grain} cannot be filtered by {unknown}; it can by {q['filterable']}")
        if set(keys) & set(filters):
            raise CallError("a column is given both as a key and as a filter")
        pars = dict(q["parameters"])
        for k, v in parameters.items():
            if k not in pars:
                raise CallError(f"{metric_id} has no parameter {k!r}; it has {sorted(pars)}")
            pars[k] = v
        cut = {"period": None, "seconds_remaining": None, "before_tip_utc": None}
        for k, v in as_of_event.items():
            if k not in cut:
                raise CallError(f"as_of_event holds {sorted(cut)}; {k!r} is none of them")
            cut[k] = v
        if (cut["period"] is None) != (cut["seconds_remaining"] is None):
            raise CallError("a cut inside a game is (period, seconds_remaining), both")
        if cut["period"] is not None and not q["clock"]:
            raise CallError(f"E-AS-OF: {metric_id} is bound on {q['view']}, which holds whole games; it cannot be cut inside a game")
        if cut["before_tip_utc"] is not None and not q["cut"]:
            raise CallError(f"E-AS-OF: {metric_id} is bound on {q['view']}, which has no tip time to cut by")
        args = {f"f_{c}": None for c in q["filterable"]}
        args.update({f"f_{k}": v for k, v in {**keys, **filters}.items()})
        args.update({f"p_{k}": v for k, v in pars.items()})
        args.update({f"a_{k}": v for k, v in cut.items()})
        rows = self.s.sql(q["sql"], args)
        head.update(variant=spec["variant"], n_unit=spec["n_unit"], unit=spec["unit"], binding_hash=q["binding_hash"], parameters=pars)
        min_n = spec["min_n"][q["base"]] if isinstance(spec["min_n"], dict) else spec["min_n"]
        head["min_n"] = min_n
        if not rows:                                                             # ALG-QL-4 step 1
            return self._done([dict(head, status="no_data")], t0, consumer)
        by_game = self._by_game(metric_id, grain, variant, q, args) if spec["interval"]["method"] == "normal_by_game" else {}
        out = []
        for r in rows:
            a = dict(head, keys={k: r[k] for k in q["keys"]}, value=r["value"], n=r["n"],
                     components={k: r[f"c_{k}"] for k in q["components"]}, n_rows=r["n_rows"], n_rows_left_out=r["n_rows_left_out"])
            if q["has_box"]:                                                     # DD-QL-4: the source is on the answer
                a["box_source"] = "official" if r["n_official"] == r["n_rows"] else "pbp_fold" if r["n_official"] == 0 else "mixed"
            if any(r[f"c_{k}"] is None for k in q["value_components"]):         # no row read has every component
                a.update(value=None, status="no_data")
            elif r["value"] is None:                                             # step 2: a zero denominator
                a["status"] = "undefined"
            else:
                a["min_n_met"] = None if min_n is None else (r["n"] is not None and r["n"] >= min_n)
                a["status"] = "below_min_n" if a["min_n_met"] is False else "ok"     # step 3
                a["interval"] = self._interval(spec, r, by_game.get(tuple(r[k] for k in q["keys"])))     # step 4
            out.append(a)
        return self._done(out, t0, consumer)

    def _by_game(self, metric_id, grain, variant, q, args) -> dict:
        """The game values under one coarser key (for the interval normal_by_game): {coarser key: [(value, n)]}."""
        if grain == q["base"]:
            return {}
        qb = self.c.compile(metric_id, q["base"], variant)
        a = {f"f_{c}": None for c in qb["filterable"]}
        a.update({k: v for k, v in args.items() if k in a or k.startswith(("p_", "a_"))})
        col = self.c.columns[q["base"]]
        if not all(k in col for k in q["keys"]):
            return {}
        look = {tuple(r[k] for k in qb["keys"]): r for r in self.s.sql(f"SELECT {', '.join(sorted(set(qb['keys']) | set(q['keys'])))} FROM {qb['view']}")}
        out = defaultdict(list)
        for r in self.s.sql(qb["sql"], a):
            src = look.get(tuple(r[k] for k in qb["keys"]))
            if src is not None and r["value"] is not None and r["n"]:
                out[tuple(src[k] for k in q["keys"])].append((r["value"], r["n"]))
        return out

    def _interval(self, spec, r, games) -> dict:
        level = params()["interval_level"]
        iv = spec["interval"]
        if iv["method"] == "wilson":
            lo, hi = wilson(r[f"c_{iv['successes']}"] or 0, r[f"c_{iv['trials']}"], level)
            if lo is not None:
                return {"lo": spec["scale"] * lo, "hi": spec["scale"] * hi, "method": "wilson", "level": level}
        if iv["method"] == "normal_by_game" and games and len(games) >= params()["normal_by_game_min_games"]:
            w = sum(n for _, n in games)
            mean = sum(v * n for v, n in games) / w
            se = math.sqrt(sum(n * (v - mean) ** 2 for v, n in games) / (w * (len(games) - 1)))
            z = statistics.NormalDist().inv_cdf(0.5 + level / 2)
            return {"lo": r["value"] - z * se, "hi": r["value"] + z * se, "method": "normal_by_game", "level": level, "games": len(games)}
        return {"lo": None, "hi": None, "method": "none", "level": None}

    def _done(self, rows, t0, consumer) -> list:
        for a in rows:                                                           # step 5
            a["lineage_handle"] = D.det_id("mv", a["metric_id"], a["binding_hash"], a["grain"], a["keys"], a["filters"], a["parameters"],
                                           a["as_of_event"], a["snapshot_id"])
        self.timings.append(time.perf_counter() - t0)
        if consumer:                                                             # step 6: a product shows the value
            for a in rows:
                self.s.lake.cat_append("metric_value_log", {
                    "lineage_handle": a["lineage_handle"], "metric_id": a["metric_id"], "registry_version": a["registry_version"],
                    "binding_hash": a["binding_hash"], "variant": a["variant"], "grain": a["grain"],
                    "entity_keys": {k: str(v) for k, v in a["keys"].items()},
                    "filters": D.canonical_json(a["filters"]).decode("utf-8"), "parameters": D.canonical_json(a["parameters"]).decode("utf-8"),
                    "as_of_known_utc": None if self.s.as_of == "latest" else self.s.as_of,
                    "as_of_event": D.canonical_json(a["as_of_event"]).decode("utf-8") if a["as_of_event"] else None,
                    "snapshot_id": a["snapshot_id"], "value": a["value"], "n": a["n"], "status": a["status"], "consumer": consumer,
                    "served_utc": D.utc_now_iso()})
        return rows


REQUIRED_FIELDS = ("metric_id", "grain", "status", "binding_hash", "snapshot_id", "lineage_handle")


# ============================================================ the second computation (ALG-QL-5; shares nothing above)
# Everything in this section reads the Parquet files of the session with pandas and holds its own formulas. It calls
# no view, no binding and no function of the compiler. It is the reference a served value is compared with.
def _frames(session: Session) -> dict:
    import pandas as pd

    def read(table):
        fs = session.files(table)
        return pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True) if fs else pd.DataFrame()

    return {t: read(t) for t in ("games", "game_gate_results", "events", "possessions", "team_game_pbp", "player_game_pbp", "team_box", "player_box")}


STAT_COLS = list(BOX_STATS) + ["team_tov", "largest_lead"]
_SECOND_TEXT = {"game_id", "team_id", "opp_team_id", "player_id", "season", "side", "site", "tip", "box_source", "opp_box_source", "source", "pass",
                "row_id", "starter"}


def second_team_frame(fr: dict):
    """One row per team and game, built in pandas: the official row when there is one, else the fold's row of a game
    that passed the gate; the other team's numbers beside it."""
    import pandas as pd

    g, gate = fr["games"], fr["game_gate_results"]
    if g.empty:
        return pd.DataFrame()
    passed = set(gate.loc[gate.pbp_status.isin(GATE_PASS), "game_id"]) if not gate.empty else set()
    fold = fr["team_game_pbp"]
    fold = fold[fold.game_id.isin(passed)] if not fold.empty else fold
    rows = []
    ev = fr["events"]
    ev = ev[ev.game_id.isin(passed) & ev.scoring_play.astype(bool)] if not ev.empty else ev
    for _, gm in g.iterrows():
        for side, other in (("home", "away"), ("away", "home")):
            rec = {"game_id": gm.game_id, "team_id": gm[f"{side}_team_id"], "opp_team_id": gm[f"{other}_team_id"], "season": gm.season,
                   "side": side, "site": "neutral" if gm.neutral_site else side, "tip": gm.tip_scheduled_utc,
                   "win": int(gm[f"{side}_score"] > gm[f"{other}_score"])}
            for who, tid in (("", rec["team_id"]), ("opp_", rec["opp_team_id"])):
                o = fr["team_box"]
                o = o[(o.game_id == gm.game_id) & (o.team_id == tid)] if not o.empty else o
                f = fold[(fold.game_id == gm.game_id) & (fold.team_id == tid)] if not fold.empty else fold
                if len(o):
                    src, x = "official", o.iloc[0]
                    rec[who + "game_minutes"], rec[who + "poss_src"] = float(x.game_minutes), x.possessions_source
                elif len(f):
                    src, x = "pbp_fold", f.iloc[0]
                    rec[who + "game_minutes"], rec[who + "poss_src"] = x.game_seconds / 60.0, None
                else:
                    src, x = None, None
                rec[who + "box_source"] = src
                for c in STAT_COLS:
                    rec[who + c] = None if x is None else x[c]
                rec[who + "poss"] = f.iloc[0].possessions if len(f) else None
            if rec["box_source"] is None or rec["opp_box_source"] is None:
                continue
            e = ev[(ev.game_id == gm.game_id) & (ev.side == side)] if not ev.empty else ev
            rec["points_h1"] = int(e[e.period == 1].score_value.sum()) if len(e) else None
            rec["points_h2"] = int(e[e.period == 2].score_value.sum()) if len(e) else None
            rows.append(rec)
    return pd.DataFrame(rows)


def second_player_frame(fr: dict, team):
    import pandas as pd

    gate = fr["game_gate_results"]
    passed = set(gate.loc[gate.pbp_status.isin(GATE_PASS), "game_id"]) if not gate.empty else set()
    lineup_ok = set(gate.loc[gate.lineup_status == "ok", "game_id"]) if not gate.empty else set()
    off, fold = fr["player_box"], fr["player_game_pbp"]
    parts = []
    if not off.empty:
        o = off.copy()
        o["box_source"] = "official"
        o["minutes"] = o["minutes"].astype(float)
        parts.append(o)
    if not fold.empty:
        have = set(zip(off.game_id, off.team_id)) if not off.empty else set()
        f = fold[fold.game_id.isin(passed) & ~pd.Series(list(zip(fold.game_id, fold.team_id)), index=fold.index).isin(have)].copy()
        f["box_source"] = "pbp_fold"
        f["minutes"] = [s / 60.0 if gid in lineup_ok else None for s, gid in zip(f.seconds_played, f.game_id)]
        parts.append(f)
    if not parts or team.empty:
        return pd.DataFrame()
    p = pd.concat(parts, ignore_index=True)
    ctx = team[["game_id", "team_id", "season", "site", "side", "tip", "game_minutes", "fga", "fta", "tov", "oreb", "opp_dreb"]].rename(
        columns={"fga": "team_fga", "fta": "team_fta", "tov": "team_tov", "oreb": "team_oreb"})
    return p.merge(ctx, on=["game_id", "team_id"], how="inner")


class _Spy:
    """Stands in for the frame of summed columns: answers 1 to every column and writes down which were asked for.
    The second computation uses it to learn which columns one of its own formulas reads."""

    def __init__(self):
        self.seen = set()

    def _one(self, name):
        import pandas as pd

        self.seen.add(name)
        return pd.Series([1.0])

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return self._one(name)

    def __getitem__(self, name):
        return self._one(name)


def formula_columns(fn, pars) -> list:
    """The columns of the row frame a formula of the second computation reads (rows, the row count, left out)."""
    spy = _Spy()
    fn(spy, pars or {})
    return sorted({"largest_lead" if c == "largest_lead_max" else c for c in spy.seen} - {"rows"})


def _dv(a, b):
    """a / b, undefined (NaN) where b is 0 or missing."""
    import numpy as np

    b = b.astype(float)
    return a.astype(float) / b.where(b != 0, np.nan)


# (metric id, variant) -> fn(frame of summed columns, parameters) -> (value, n). variant None = the default variant.
def _second_formulas() -> dict:
    X = {}
    both = {
        "M-SHOOT-002": lambda d, p: (d.fgm, d.rows), "M-SHOOT-003": lambda d, p: (d.fga, d.rows), "M-SHOOT-008": lambda d, p: (d.fg3m, d.rows),
        "M-SHOOT-009": lambda d, p: (d.fg3a, d.rows), "M-SHOOT-016": lambda d, p: (d.points, d.rows), "M-FOUL-063": lambda d, p: (d.ftm, d.rows),
        "M-FOUL-064": lambda d, p: (d.fta, d.rows), "M-PASS-001": lambda d, p: (d.ast, d.rows), "M-TOV-001": lambda d, p: (d.tov, d.rows),
        "M-TOV-003": lambda d, p: (d.stl, d.rows), "M-DEF-019": lambda d, p: (d.blk, d.rows), "M-REB-001": lambda d, p: (d.oreb, d.rows),
        "M-REB-002": lambda d, p: (d.dreb, d.rows), "M-FOUL-001": lambda d, p: (d.pf, d.rows),
        "M-SHOOT-005": lambda d, p: (d.fgm - d.fg3m, d.rows), "M-SHOOT-006": lambda d, p: (d.fga - d.fg3a, d.rows),
        "M-REB-003": lambda d, p: (d.oreb + d.dreb, d.rows),
        "M-SHOOT-004": lambda d, p: (100 * _dv(d.fgm, d.fga), d.fga),
        "M-SHOOT-007": lambda d, p: (100 * _dv(d.fgm - d.fg3m, d.fga - d.fg3a), d.fga - d.fg3a),
        "M-SHOOT-010": lambda d, p: (100 * _dv(d.fg3m, d.fg3a), d.fg3a),
        "M-SHOOT-011": lambda d, p: (100 * _dv(d.fgm + d.fg3m / 2.0, d.fga), d.fga),
        "M-SHOOT-012": lambda d, p: (50 * _dv(d.points, d.fga + p.get("ts_fta_coefficient", 0.475) * d.fta), d.fga),
        "M-SQ-010": lambda d, p: (100 * _dv(d.fg3a, d.fga), d.fga), "M-FOUL-065": lambda d, p: (100 * _dv(d.ftm, d.fta), d.fta),
        "M-FOUL-068": lambda d, p: (_dv(d.fta, d.fga), d.fga), "M-PASS-005": lambda d, p: (_dv(d.ast, d.tov), d.tov),
        "M-REB-015": lambda d, p: (100 * _dv(d.oreb, d.oreb + d.dreb), d.oreb + d.dreb),
        "M-IMP-044": lambda d, p: (d.points + 0.4 * d.fgm - 0.7 * d.fga - 0.4 * (d.fta - d.ftm) + 0.7 * d.oreb + 0.3 * d.dreb + d.stl
                                   + 0.7 * d.ast + 0.7 * d.blk - 0.4 * d.pf - d.tov, d.rows),
    }
    for k, fn in both.items():
        X[("team", k, None)] = X[("player", k, None)] = fn
    est = lambda d, k, pre="": d[pre + "fga"] - d[pre + "oreb"] + d[pre + "tov"] + k * d[pre + "fta"]       # noqa: E731
    team = {
        ("M-TOV-002", None): lambda d, p: (d.team_tov, d.rows),
        ("M-TEFF-002", None): lambda d, p: (est(d, p.get("c_FT", 0.475)), d.rows),
        ("M-TEFF-003", None): lambda d, p: ((est(d, 0.475) + est(d, 0.475, "opp_")) / 2.0, d.rows),
        ("M-TEFF-010", None): lambda d, p: (40 * _dv(d.poss, d.game_minutes), d.poss),
        ("M-TEFF-010", "two_team"): lambda d, p: (20 * _dv(d.poss + d.opp_poss, d.game_minutes), d.poss),
        ("M-TEFF-010", "source_possessions"): lambda d, p: (20 * _dv(d.poss_src + d.opp_poss_src, d.game_minutes), d.poss_src),
        ("M-TEFF-018", None): lambda d, p: (100 * _dv(d.points, d.poss), d.poss),
        ("M-TEFF-018", "source_possessions"): lambda d, p: (100 * _dv(d.points, d.poss_src), d.poss_src),
        ("M-TEFF-019", None): lambda d, p: (100 * _dv(d.opp_points, d.opp_poss), d.opp_poss),
        ("M-TEFF-019", "source_possessions"): lambda d, p: (100 * _dv(d.opp_points, d.opp_poss_src), d.opp_poss_src),
        ("M-TEFF-020", None): lambda d, p: (100 * _dv(d.points, d.poss) - 100 * _dv(d.opp_points, d.opp_poss), d.poss + d.opp_poss),
        ("M-TEFF-028", None): lambda d, p: (100 * _dv(d.fgm + d.fg3m / 2.0, d.fga), d.fga),
        ("M-TEFF-028", "defense"): lambda d, p: (100 * _dv(d.opp_fgm + d.opp_fg3m / 2.0, d.opp_fga), d.opp_fga),
        ("M-TEFF-029", None): lambda d, p: (100 * _dv(d.tov, d.poss), d.poss),
        ("M-TEFF-029", "defense"): lambda d, p: (100 * _dv(d.opp_tov, d.opp_poss), d.opp_poss),
        ("M-TEFF-031", None): lambda d, p: (100 * _dv(d.ftm, d.fga), d.fga),
        ("M-TEFF-031", "fta_rate"): lambda d, p: (100 * _dv(d.fta, d.fga), d.fga),
        ("M-TEFF-043", None): lambda d, p: (_dv(d.points, d.rows), d.rows),
        ("M-TEFF-043", "allowed"): lambda d, p: (_dv(d.opp_points, d.rows), d.rows),
        ("M-TEFF-044", None): lambda d, p: (_dv(d.points - d.opp_points, d.rows), d.rows),
        ("M-TRAT-043", None): lambda d, p: (100 * _dv(d.win, d.rows), d.rows),
        ("M-TRAT-043", "wins"): lambda d, p: (d.win, d.rows), ("M-TRAT-043", "losses"): lambda d, p: (d.rows - d.win, d.rows),
        ("M-SIT-079", None): lambda d, p: (100 * _dv(d.win, d.rows), d.rows),
        ("M-SIT-079", "wins"): lambda d, p: (d.win, d.rows), ("M-SIT-079", "losses"): lambda d, p: (d.rows - d.win, d.rows),
        ("M-TOV-004", None): lambda d, p: (d.opp_tov, d.rows), ("M-TOV-005", None): lambda d, p: (d.opp_stl, d.rows),
        ("M-TOV-006", None): lambda d, p: (100 * _dv(d.tov, d.poss), d.poss),
        ("M-TOV-006", "source_possessions"): lambda d, p: (100 * _dv(d.tov, d.poss_src), d.poss_src),
        ("M-TOV-010", None): lambda d, p: (100 * _dv(d.opp_tov, d.opp_poss), d.opp_poss),
        ("M-TOV-010", "source_possessions"): lambda d, p: (100 * _dv(d.opp_tov, d.opp_poss_src), d.opp_poss_src),
        ("M-TOV-011", None): lambda d, p: (_dv(d.opp_tov - d.tov, d.rows), d.rows),
        ("M-REB-007", None): lambda d, p: (100 * _dv(d.oreb, d.oreb + d.opp_dreb), d.oreb + d.opp_dreb),
        ("M-REB-008", None): lambda d, p: (100 * _dv(d.dreb, d.dreb + d.opp_oreb), d.dreb + d.opp_oreb),
        ("M-REB-013", None): lambda d, p: (d.oreb + d.dreb - d.opp_oreb - d.opp_dreb, d.rows),
        ("M-DEF-001", None): lambda d, p: (_dv(d.opp_points, d.rows), d.rows),
        ("M-DEF-003", None): lambda d, p: (100 * _dv(d.opp_fgm, d.opp_fga), d.opp_fga),
        ("M-DEF-004", None): lambda d, p: (100 * _dv(d.opp_fg3m, d.opp_fg3a), d.opp_fg3a),
        ("M-DEF-005", None): lambda d, p: (100 * _dv(d.opp_fgm - d.opp_fg3m, d.opp_fga - d.opp_fg3a), d.opp_fga - d.opp_fg3a),
        ("M-DEF-006", None): lambda d, p: (100 * _dv(d.opp_fgm + d.opp_fg3m / 2.0, d.opp_fga), d.opp_fga),
        ("M-DEF-007", None): lambda d, p: (50 * _dv(d.opp_points, d.opp_fga + p.get("c_FT", 0.44) * d.opp_fta), d.opp_fga),
        ("M-FOUL-070", None): lambda d, p: (_dv(d.opp_fta, d.opp_fga), d.opp_fga),
        ("M-FOUL-071", None): lambda d, p: (d.opp_fta, d.rows), ("M-FOUL-072", None): lambda d, p: (d.opp_ftm, d.rows),
        ("M-FOUL-073", None): lambda d, p: (100 * _dv(d.opp_ftm, d.opp_fta), d.opp_fta),
        ("M-SQ-026", None): lambda d, p: (100 * _dv(d.opp_blk, d.fga), d.fga),
        ("M-SIT-015", None): lambda d, p: (d.largest_lead_max, d.rows),
    }
    for (m, v), fn in team.items():
        X[("team", m, v)] = fn
    player = {
        ("M-PROF-013", None): lambda d, p: (100 * _dv(d.used * d.game_minutes, d.minutes * d.team_used), d.minutes),
        ("M-REB-010", None): lambda d, p: (100 * _dv(d.oreb * d.game_minutes, d.minutes * d.avail), d.minutes),
        ("M-PROF-004", None): lambda d, p: (d.minutes, d.rows), ("M-PROF-004", "per_game"): lambda d, p: (_dv(d.minutes, d.rows), d.rows),
        ("M-PROF-001", None): lambda d, p: (d.gp, d.rows), ("M-FOUL-002", None): lambda d, p: (40 * _dv(d.pf, d.minutes), d.minutes),
        **{("M-PROF-010", v): (lambda col: lambda d, p: (d[col], d.rows))(v) for v in ("points", "ast", "stl", "blk", "dreb", "fga", "fg3a")},
    }
    player[("M-PROF-010", None)] = player[("M-PROF-010", "points")]
    for (m, v), fn in player.items():
        X[("player", m, v)] = fn
    return X


def second_values(session: Session, compiler: Compiler, calls: list) -> dict:
    """{call index: {key tuple: (value, n)}} for calls [(metric id, grain, variant, parameters, filters)], computed in pandas."""
    import numpy as np
    import pandas as pd

    fr = _frames(session)
    team = second_team_frame(fr)
    player = second_player_frame(fr, team)
    if not player.empty:
        player["used"] = player.fga + 0.44 * player.fta + player.tov
        player["team_used"] = player.team_fga + 0.44 * player.team_fta + player.team_tov
        player["avail"] = player.team_oreb + player.opp_dreb
        player["gp"] = (player.minutes > 0).astype(int)
    X = _second_formulas()
    out = {}
    for i, (mid, grain, variant, pars, filters) in enumerate(calls):
        res = {}
        base = compiler.base_for(mid, grain)
        v = None if variant in (None, compiler.default_variant(mid)) else variant
        if base in ("team_game", "player_game"):
            who = "team" if base == "team_game" else "player"
            d = (team if who == "team" else player)
            if not d.empty:
                d = d.copy()
                for k, val in (filters or {}).items():
                    d = d[d[k] == val]
                d["rows"] = 1
                keys = GRAIN_KEYS[grain]
                for col in d.columns:
                    if col not in _SECOND_TEXT and d[col].dtype == object:
                        d[col] = pd.to_numeric(d[col], errors="coerce")
                num = [col for col in d.columns if col not in keys and col not in _SECOND_TEXT and pd.api.types.is_numeric_dtype(d[col])]
                # a row that lacks a column the formula reads enters nothing, the row count included (ALG-QL-4 step 1)
                read = [col for col in formula_columns(X[(who, mid, v)], pars) if col in d.columns]
                lacking = d[read].isna().any(axis=1) if read else pd.Series(False, index=d.index)
                d.loc[lacking, num] = np.nan
                d.loc[lacking, "rows"] = 0
                gsum = d.groupby(keys, dropna=False)[num].sum(min_count=1)
                if "largest_lead" in d:
                    gsum["largest_lead_max"] = d.groupby(keys, dropna=False)["largest_lead"].max()
                val, n = X[(who, mid, v)](gsum, pars or {})
                val = val.astype(float).replace([np.inf, -np.inf], np.nan)
                for key, a, b in zip(gsum.index, val, pd.Series(n, index=gsum.index).astype(float)):
                    key = key if isinstance(key, tuple) else (key,)
                    res[tuple(k.item() if hasattr(k, "item") else k for k in key)] = (None if pd.isna(a) else float(a), None if pd.isna(b) else float(b))
        elif mid == "M-SIT-002":
            gate = fr["game_gate_results"]
            passed = set(gate.loc[gate.pbp_status.isin(GATE_PASS), "game_id"])
            e = fr["events"]
            e = e[e.game_id.isin(passed)]
            for gid, ge in e.groupby("game_id"):
                h, a = ge.home_score.max(), ge.away_score.max()
                res[(gid,)] = ({None: h - a, "score_home": h, "score_away": a}[v] * 1.0, float(len(ge)))
        elif mid == "M-TEFF-001":
            gate, games = fr["game_gate_results"], fr["games"].set_index("game_id")
            passed = set(gate.loc[gate.pbp_status.isin(GATE_PASS), "game_id"])
            ps = fr["possessions"]
            ps = ps[ps.game_id.isin(passed) & ps.side.isin(SIDES)]
            if grain == "game":
                for gid, gp in ps.groupby("game_id"):
                    res[(gid,)] = (float(len(gp)), float(len(gp)))
            else:
                for (gid, side), gp in ps.groupby(["game_id", "side"]):
                    tid = games.loc[gid, f"{side}_team_id"]
                    res[(gid, tid.item() if hasattr(tid, "item") else tid)] = (float(len(gp)), float(len(gp)))
        out[i] = res
    return out


# ======================================================================================= coverage of the registry (ALG-QL-6)
REGISTRY_TABLE_VIEW = {"team_box": "team_game", "player_box": "player_game", "games": "game", "possessions": "possession", "chances": "chance",
                       "lineup_stints": "lineup_stint", "events": "event"}
NOT_HELD_TIERS = ("market", "external_only")
_INPUT = re.compile(r"^([a-z][a-z0-9_]*)\.([a-z_][a-z0-9_]*)")


def coverage(compiler: Compiler, status="yes") -> dict:
    """Every registry entry with computable_now = status in exactly one of four counts, by data tier.
    The registry lists the inputs of every variant of a metric, so 'every listed input is served' is a strict test:
    an entry may be bindable in its box form while a listed input of another variant is missing."""
    cols = dict(compiler.columns)
    cols["game"] = cols.get("game", [])
    served_views = {g for g, v in compiler.views.items() if v["served"]}
    out = defaultdict(Counter)
    missing_tables, box_form = Counter(), Counter()
    strict_on_served = Counter()
    for mid, m in sorted(compiler.reg.by_id.items()):
        if m.get("computable_now") != status:
            continue
        tier = m.get("data_tier")
        internal = [(mm.group(1), mm.group(2)) for mm in (_INPUT.match(str(i)) for i in m.get("inputs") or []) if mm]
        internal = [(t, c) for t, c in internal if t != "external"]
        need = sorted({t for t, c in internal if REGISTRY_TABLE_VIEW.get(t) not in served_views
                       or c not in cols.get(REGISTRY_TABLE_VIEW[t], [])})
        need_tables = sorted({t for t, c in internal if REGISTRY_TABLE_VIEW.get(t) not in served_views})
        strict = bool(internal) and not need
        if mid in compiler.bindings and not compiler.stale(mid):
            cls = "served"
            strict_on_served[strict] += 1
        elif tier in NOT_HELD_TIERS or not internal:
            cls = "needs_source_not_held"
        elif strict:
            cls = "bindable_now"
        else:
            cls = "needs_missing_table_or_column"
            for t in need_tables:
                missing_tables[t] += 1
            box_cols = [(t, c) for t, c in internal if t in ("team_box", "player_box", "games")]
            if box_cols and all(c in cols.get(REGISTRY_TABLE_VIEW[t], []) for t, c in box_cols):
                box_form[tier] += 1
        out[tier][cls] += 1
    classes = ("served", "bindable_now", "needs_missing_table_or_column", "needs_source_not_held")
    total = Counter()
    for c in out.values():
        total.update(c)
    return {"computable_now": status, "entries": sum(total.values()), "classes": list(classes),
            "by_tier": {t: {k: c[k] for k in classes} for t, c in sorted(out.items())}, "total": {k: total[k] for k in classes},
            "every_entry_in_exactly_one_class": sum(total.values()) == sum(1 for m in compiler.reg.by_id.values() if m.get("computable_now") == status),
            "most_needed_missing_tables": [{"table": t, "entries": n} for t, n in missing_tables.most_common(10)],
            "needs_missing_with_every_box_input_served": dict(sorted(box_form.items())),
            "strict_rule_on_the_served_ids": {"passes": strict_on_served[True], "fails": strict_on_served[False]}}


# ====================================================================================================== the checks
def dist(values) -> dict:
    v = sorted(values)
    if not v:
        return {"n": 0}
    return {"n": len(v), "min": round(v[0], 6), "median": round(statistics.median(v), 6), "max": round(v[-1], 6)}


def first_binding_calls(pack=None) -> list:
    """[(metric id, grain)] of the named list first_bindings of the pack."""
    fb = (pack or D.load_pack())["query_layer"]["schemas"]["first_bindings"]
    return [(m, g) for g in ("team_game", "player_game", "team_season") for m in fb.get(g, [])]


def all_calls(compiler: Compiler) -> list:
    """Every (metric id, grain, variant) the prototype serves: each binding at each grain view it is written on, at
    the season grain above it, and in each of its variants."""
    out = []
    for mid in compiler.bindings:
        for base in compiler.bases(mid):
            grains = [g for g in REACH[base] if g in ("team_game", "player_game", "team_season", "player_season", "game")]
            if compiler.bindings[mid]["regrain"] == "none":
                grains = [g for g in grains if g == base] or grains[:1]
            for g in grains:
                for v in compiler.variants(mid):
                    out.append((mid, g, v))
    return out


def check_views(session: Session) -> dict:
    """ACC-DP-QL-4: per served view: rows, duplicate keys, rows of the view minus rows of the stored table."""
    stored = {"v_game": "b_games", "v_event": "b_events", "v_possession": "b_possessions", "v_chance": "b_chances", "v_lineup_stint": "b_lineup_stints"}
    out = {}
    for v in sql_views():
        if not v["served"]:
            out[v["name"]] = {"served": False, "n_rows": session.sql(f"SELECT COUNT(*) AS n FROM {v['name']}")[0]["n"]}
            continue
        key = ", ".join(v["key"])
        rows = session.sql(f"SELECT COUNT(*) AS n FROM {v['name']}")[0]["n"]
        dup = session.sql(f"SELECT COUNT(*) AS n FROM (SELECT {key} FROM {v['name']} GROUP BY {key} HAVING COUNT(*) > 1) d")[0]["n"]
        r = {"served": True, "n_rows": rows, "duplicate_keys": dup, "null_keys": session.sql(
            f"SELECT COUNT(*) AS n FROM {v['name']} WHERE " + " OR ".join(f"{k} IS NULL" for k in v["key"]))[0]["n"]}
        if v["name"] in stored:
            r["rows_minus_table_rows"] = rows - session.sql(f"SELECT COUNT(*) AS n FROM {stored[v['name']]}")[0]["n"]
        out[v["name"]] = r
    q = lambda t: session.sql(t)[0]["n"]                                                   # noqa: E731
    # the team-keyed and season views against what they are made of
    out["v_team_game"]["rows_minus_expected"] = out["v_team_game"]["n_rows"] - q(
        "SELECT COUNT(*) AS n FROM (SELECT game_id, team_id FROM b_team_box UNION SELECT f.game_id, f.team_id FROM b_team_game_pbp f "
        "JOIN v_game g ON g.game_id = f.game_id WHERE g.pbp_status IN ('ok', 'ok_with_gaps')) u")
    out["v_team_game"]["points_differ_from_the_game_row"] = q(
        "SELECT COUNT(*) AS n FROM v_team_game t JOIN v_game g ON g.game_id = t.game_id "
        "WHERE t.points <> CASE t.side WHEN 'home' THEN g.home_score ELSE g.away_score END")
    out["v_team_game"]["rows_by_box_source"] = {r["box_source"]: r["n"] for r in session.sql(
        "SELECT box_source, COUNT(*) AS n FROM v_team_game GROUP BY box_source ORDER BY box_source")}
    out["v_player_game"]["rows_by_box_source"] = {r["box_source"]: r["n"] for r in session.sql(
        "SELECT box_source, COUNT(*) AS n FROM v_player_game GROUP BY box_source ORDER BY box_source")}
    out["v_player_game"]["rows_with_null_minutes"] = q("SELECT COUNT(*) AS n FROM v_player_game WHERE minutes IS NULL")
    out["v_team_season"]["rows_minus_expected"] = out["v_team_season"]["n_rows"] - q(
        "SELECT COUNT(*) AS n FROM (SELECT DISTINCT season, team_id FROM v_team_game) d")
    out["v_team_season"]["games_minus_team_game_rows"] = q("SELECT SUM(games) AS n FROM v_team_season") - out["v_team_game"]["n_rows"]
    out["v_player_season"]["games_minus_player_game_rows"] = (q("SELECT SUM(games) AS n FROM v_player_season") or 0) - out["v_player_game"]["n_rows"]
    out["v_possession"]["points_differ_from_the_game_row"] = q(
        "SELECT COUNT(*) AS n FROM (SELECT p.game_id FROM b_possessions p JOIN v_game g ON g.game_id = p.game_id GROUP BY p.game_id, g.home_score, "
        "g.away_score HAVING SUM(p.points_home) <> g.home_score OR SUM(p.points_away) <> g.away_score) d")
    out["v_game"]["by_pbp_status"] = {str(r["pbp_status"]): r["n"] for r in session.sql(
        "SELECT pbp_status, COUNT(*) AS n FROM v_game GROUP BY pbp_status ORDER BY pbp_status")}
    out["v_game"]["by_lineup_status"] = {str(r["lineup_status"]): r["n"] for r in session.sql(
        "SELECT lineup_status, COUNT(*) AS n FROM v_game GROUP BY lineup_status ORDER BY lineup_status")}
    out["v_game"]["rows_without_state_version"] = q("SELECT COUNT(*) AS n FROM v_game WHERE state_version IS NULL")
    return out


def check_focus(session: Session, inputs: list) -> dict:
    """The focus table macros (SQL) against the focus views of item 1 (fold_all.py, Python): cells that differ."""
    cells = differ = views = 0
    for gi in inputs:
        g = gi.game
        for tid in (g["home_team_id"], g["away_team_id"]):
            ref = F.focus_game(g, tid)
            got = [r for r in session.macro("focus_game", focus_team_id=tid) if r["game_id"] == g["game_id"]]
            views += 1
            for a, b in zip(ref, got):
                for k in a:
                    cells += 1
                    differ += int((bool(b[k]) if k == "win_focus" else b[k]) != a[k])
            differ += abs(len(ref) - len(got))
    return {"focus_game_views": views, "cells": cells, "cells_differ": differ}


def check_focus_possession(session: Session, lake: PV.Lake, inputs: list) -> dict:
    """The focus_possession macro against the focus view of item 1, cell for cell. A game that failed the gate gives
    no row in either (DD-QL-8): the reference is built with the game's gate status, so the test sees a served row."""
    cells = differ = views = failed_games = failed_rows = 0
    status = {r["game_id"]: r["pbp_status"] for r in session.sql("SELECT game_id, pbp_status FROM v_game")}
    for gi in inputs:
        g, gid = gi.game, gi.game["game_id"]
        poss = lake.read_partition("possessions", session.bound[("possessions", gid)], gid)
        failed_games += int(status.get(gid) not in GATE_PASS)
        for tid in (g["home_team_id"], g["away_team_id"]):
            ref = {r["possession_key"]: r for r in F.focus_possession(g, poss, tid, gate_row={"pbp_status": status.get(gid)})}
            got = {r["possession_key"]: r for r in session.macro("focus_possession", focus_team_id=tid) if r["game_id"] == gid}
            failed_rows += len(got) if status.get(gid) not in GATE_PASS else 0
            views += 1
            differ += len(set(ref) ^ set(got))
            for k in set(ref) & set(got):
                for c in ("ball_focus", "points", "margin_start_focus", "duration_s", "possession_id"):
                    cells += 1
                    differ += int(ref[k][c] != got[k][c])
    return {"focus_possession_views": views, "cells": cells, "cells_differ": differ, "games_that_failed_the_gate": failed_games,
            "focus_possession_rows_of_games_that_failed_the_gate": failed_rows}


def check_bindings(compiler: Compiler, session: Session, layer: Layer) -> dict:
    """ACC-DP-QL-5: every binding compiles with the registry's formula hash; the dialect and neutrality of every text;
    for every ratio binding the season value is the ratio of the summed game components, not the mean of the game values."""
    calls = all_calls(compiler)
    compiled = failed = 0
    texts, hashes = [], set()
    for mid, g, v in calls:
        try:
            q = compiler.compile(mid, g, v)
            compiled += 1
            texts.append(q["sql"])
            hashes.add(q["binding_hash"])
        except (BindingError, CallError):
            failed += 1
    stale = sorted(m for m in compiler.bindings if compiler.stale(m))
    par_differs = []
    for mid, b in compiler.bindings.items():
        declared = {p.get("key"): p.get("default") for p in compiler.reg.by_id.get(mid, {}).get("parameters") or []}
        for k, v in (b.get("parameters") or {}).items():
            if k in declared and declared[k] != v:
                par_differs.append(mid)
    par_only_in_text = sorted(mid for mid, b in compiler.bindings.items() for k in (b.get("parameters") or {})
                              if k not in {p.get("key") for p in compiler.reg.by_id.get(mid, {}).get("parameters") or []})
    # ratio of sums at the season grain
    ratio_checked = ratio_ok = mean_differs = part_rows = left_out = season_left = 0
    tol = params()["value_abs_tolerance"]
    for mid in compiler.bindings:
        for base, season in (("team_game", "team_season"), ("player_game", "player_season")):
            if base not in compiler.bases(mid) or compiler.bindings[mid]["regrain"] != "ratio_of_sums":
                continue
            for v in compiler.variants(mid):
                qg, qs = compiler.compile(mid, base, v), compiler.compile(mid, season, v)
                games = layer.metric(mid, base, variant=v)
                seasons = layer.metric(mid, season, variant=v)
                if games[0]["status"] == "no_data" and len(games) == 1 and not games[0].get("components"):
                    continue
                look = {tuple(r[k] for k in qg["keys"]): r for r in session.sql(f"SELECT {', '.join(sorted(set(qg['keys']) | set(qs['keys'])))} FROM {qg['view']}")}
                sums, vals = defaultdict(Counter), defaultdict(list)
                nulls = defaultdict(set)
                for a in games:
                    src = look[tuple(a["keys"][k] for k in qg["keys"])]
                    sk = tuple(src[k] for k in qs["keys"])
                    there = [a["components"][c] is not None for c in qg["value_components"]]
                    part_rows += int(any(there) and not all(there))
                    left_out += int(bool(a.get("n_rows_left_out")))
                    for c, x in a["components"].items():
                        if x is None:
                            nulls[sk].add(c)
                        else:
                            sums[sk][c] += x
                    if a["value"] is not None:
                        vals[sk].append(a["value"])
                for a in seasons:
                    sk = tuple(a["keys"][k] for k in qs["keys"])
                    ratio_checked += 1
                    same = all((a["components"][c] is None and sums[sk].get(c) is None) or
                               (a["components"][c] is not None and abs(a["components"][c] - sums[sk].get(c, 0)) <= 1e-6)
                               for c in qs["components"])
                    ratio_ok += int(same)
                    season_left += int(bool(a.get("n_rows_left_out")))
                    if a["value"] is not None and len(vals[sk]) > 1 and abs(a["value"] - statistics.fmean(vals[sk])) > tol:
                        mean_differs += 1
    sql_texts = [v["sql"] for v in sql_views()] + [m["sql"] for m in sql_macros().values()] + texts
    return {"bindings": len(compiler.bindings), "texts": len(calls), "texts_compiled": compiled, "texts_failed": failed, "distinct_binding_hashes": len(hashes),
            "stale_bindings": stale, "formula_hash_equal": len(compiler.bindings) - len(stale),
            "parameter_default_differs_from_registry": sorted(set(par_differs)), "parameter_named_only_in_the_formula_text": par_only_in_text,
            "season_rows_checked": ratio_checked, "season_components_equal_summed_game_components": ratio_ok,
            "season_rows_where_the_mean_of_game_values_would_differ": mean_differs,
            "game_answers_with_some_components_and_not_others": part_rows, "game_answers_that_leave_their_row_out": left_out,
            "season_rows_that_leave_a_game_row_out": season_left,
            "dialect": {"texts": len(sql_texts), "texts_outside_the_shared_dialect": sum(1 for t in sql_texts if dialect_problems(t))},
            "_texts": sql_texts}


def published_tolerance(pub, dp: int) -> float:
    """Half a unit of the last digit the publisher shows. A value shown as a whole number is read as rounded to one."""
    if dp == 0:
        return 0.0
    half = params().get("published_half_unit", 0.5)
    whole = float(pub).is_integer()
    return half * (1.0 if whole else 10.0 ** -dp) + 1e-9


def check_reference(session: Session, layer: Layer, inputs: list, l4: dict | None = None) -> dict:
    """ALG-QL-5: every served value against the second computation; the values the publisher shows; the stored L4 values."""
    c = layer.c
    tol = params()["value_abs_tolerance"]
    calls = all_calls(c)
    second = second_values(session, c, [(m, g, v, None, None) for m, g, v in calls])
    per_metric = defaultdict(lambda: {"n_rows": 0, "match": 0, "mismatch": 0, "max_abs_diff": 0.0, "no_second_formula": 0})
    causes = Counter()
    served = {}
    for i, (mid, g, v) in enumerate(calls):
        ans = layer.metric(mid, g, variant=v)
        q = c.compile(mid, g, v)
        got = {tuple(a["keys"][k] for k in q["keys"]): a for a in ans if a.get("components")}
        served[(mid, g, v)] = got
        ref = second[i]
        pm = per_metric[mid]
        for key in sorted(set(got) | set(ref), key=str):
            a, b = got.get(key), ref.get(key)
            pm["n_rows"] += 1
            va = None if a is None else a["value"]
            vb = None if b is None else b[0]
            na = None if a is None else a["n"]
            nb = None if b is None else b[1]
            if a is None or b is None:
                ok = False
            else:
                ok = ((va is None and vb is None) or (va is not None and vb is not None and abs(va - vb) <= tol)) and \
                     ((na is None and nb is None) or (na is not None and nb is not None and abs(na - nb) <= 1e-6))
                if va is not None and vb is not None:
                    pm["max_abs_diff"] = max(pm["max_abs_diff"], abs(va - vb))
            pm["match" if ok else "mismatch"] += 1
            if not ok:
                causes["binding_fault_or_unknown"] += 1
    # the publisher's own numbers (the official box of the held games)
    pub = {}
    for gi in inputs:
        for (who, ident), block in gi.published.items():
            pub[(who, gi.game["game_id"], ident)] = block
    published = {}
    for mid, b in c.bindings.items():
        ref = (b.get("reference") or {}).get("published")
        if not ref:
            continue
        for who, base in (("team", "team_game"), ("player", "player_game")):
            path = ref.get(who) or (ref.get("team_row") if who == "team" else None)
            if not path or base not in c.bases(mid):
                continue
            call = ref.get("call") or {}
            rows = {"default": layer.metric(mid, base)}
            if call:
                rows["publisher_call"] = layer.metric(mid, base, variant=call.get("variant"), parameters=call.get("parameters"))
            res = {}
            for name, ans in rows.items():
                m = mm = skipped = 0
                worst = 0.0
                for a in ans:
                    if not a.get("components") or session_box_source(session, base, a["keys"]) != "official":
                        continue
                    block = pub.get((who, a["keys"]["game_id"], a["keys"]["team_id"] if who == "team" else a["keys"]["player_id"]))
                    pv = _dig(block, path) if block else None
                    if pv is None or a["value"] is None:
                        skipped += 1
                        continue
                    d = abs(a["value"] * ref.get("scale", 1) - float(pv))
                    worst = max(worst, d)
                    if d <= published_tolerance(pv, ref.get("dp", 1)):
                        m += 1
                    else:
                        mm += 1
                res[name] = {"n_rows": m + mm, "match": m, "mismatch": mm, "not_published_or_undefined": skipped, "max_abs_diff": round(worst, 6)}
            cause = None
            if call and res["default"]["mismatch"]:
                cause = ref.get("default_cause", "source_definition").split(":")[0]
                causes[cause] += res["default"]["mismatch"]
            final = res.get("publisher_call") or res["default"]
            if final["mismatch"]:
                causes["published_unexplained"] += final["mismatch"]
            published[f"{mid} ({who})"] = dict(res, default_mismatch_cause=cause, dp=ref.get("dp", 1), reproduced_by=call or "default call")
    # the stored L4 values, as multisets (the L4 files keep the values without their keys)
    l4_out = {}
    if l4:
        for mid, b in c.bindings.items():
            name = (b.get("reference") or {}).get("l4")
            if not name or name not in l4:
                continue
            call = (b.get("reference") or {}).get("l4_call") or {}
            player = "(player" in name or "player," in name or name.startswith(("M-PROF-013", "M-PASS-005", "M-REB-010"))
            base = "player_game" if player else c.bases(mid)[0]
            if base not in c.bases(mid) or base not in ("team_game", "player_game"):
                continue
            ans = layer.metric(mid, base, variant=call.get("variant"), parameters=call.get("parameters"))
            mine = sorted(a["value"] for a in ans if a.get("components") and a["value"] is not None
                          and session_box_source(session, base, a["keys"]) == "official")
            theirs = sorted(float(x[0]) for x in l4[name] if x and x[0] is not None)
            l4_out[f"{mid}: {name}"] = {"l4_values": len(theirs), "served_values": len(mine), "common": _common(mine, theirs, l4_rounding()),
                                         "common_reading_a_whole_l4_value_as_rounded": _common(mine, theirs, l4_rounding(), 0.5 + l4_rounding())}
    rows = sum(p["n_rows"] for p in per_metric.values())
    return {"second_computation": {"metrics": len(per_metric), "calls": len(calls), "n_rows": rows, "match": sum(p["match"] for p in per_metric.values()),
                                   "mismatch": sum(p["mismatch"] for p in per_metric.values()),
                                   "largest_abs_diff": max((p["max_abs_diff"] for p in per_metric.values()), default=0.0),
                                   "per_metric": {m: {k: (round(v, 12) if isinstance(v, float) else v) for k, v in p.items()} for m, p in sorted(per_metric.items())}},
            "published": published, "l4_stored_values": l4_out,
            "mismatches_by_cause": dict(sorted(causes.items())),
            "binding_fault_or_unknown": causes["binding_fault_or_unknown"] + causes["published_unexplained"], "_served": served}


def l4_rounding() -> float:
    """Half a unit of the last decimal the stored L4 values keep, with a hair for the float."""
    return 0.5 * 10.0 ** -params().get("l4_stored_decimals", 3) + 1e-5


def _common(a: list, b: list, tol: float, whole_tol: float | None = None) -> int:
    """Pairs of two sorted lists of numbers that match within tol, walked in order. whole_tol: after that walk, a
    value of b that is a whole number and found no partner is paired with a left-over value of a within whole_tol
    (two L4 checks store the value already rounded to the whole number the publisher shows)."""
    i = j = n = 0
    left_a, left_b = [], []
    while i < len(a) and j < len(b):
        if abs(a[i] - b[j]) <= tol:
            n, i, j = n + 1, i + 1, j + 1
        elif a[i] < b[j]:
            left_a.append(a[i])
            i += 1
        else:
            left_b.append(b[j])
            j += 1
    if whole_tol is None:
        return n
    left_a, left_b = left_a + a[i:], [x for x in left_b + b[j:] if float(x).is_integer()]
    i = j = 0
    while i < len(left_a) and j < len(left_b):
        if abs(left_a[i] - left_b[j]) <= whole_tol:
            n, i, j = n + 1, i + 1, j + 1
        elif left_a[i] < left_b[j]:
            i += 1
        else:
            j += 1
    return n


def session_box_source(session: Session, base: str, keys: dict):
    if ("src", base) not in _C or _C[("src", base)][0] is not session:
        view = "v_team_game" if base == "team_game" else "v_player_game"
        kc = GRAIN_KEYS[base]
        _C[("src", base)] = (session, {tuple(r[k] for k in kc): r["box_source"] for r in session.sql(f"SELECT {', '.join(kc)}, box_source FROM {view}")})
    return _C[("src", base)][1].get(tuple(keys[k] for k in GRAIN_KEYS[base]))


def check_served(layer: Layer, pack=None) -> dict:
    """ACC-DP-QL-1 and ACC-DP-QL-6: the named list first_bindings through the entry point; the required fields."""
    calls = first_binding_calls(pack)
    status, null_fields, answers = Counter(), 0, 0
    games_answered = {}
    per = {}
    for mid, grain in calls:
        ans = layer.metric(mid, grain)
        st = Counter(a["status"] for a in ans)
        status.update(st)
        answers += len(ans)
        null_fields += sum(1 for a in ans for f in REQUIRED_FIELDS if a.get(f) is None)
        if grain in ("team_game", "player_game"):
            games_answered[mid] = len({a["keys"].get("game_id") for a in ans if a["status"] in ("ok", "below_min_n", "undefined")})
        per[mid] = {"grain": grain, "answers": len(ans), **{k: st[k] for k in STATUSES if st[k]}}
    return {"ids": len(calls), "ids_min": params()["first_bindings_min"], "answers": answers, "by_status": {k: status[k] for k in STATUSES},
            "ids_not_bound_or_stale": sorted(m for m, p in per.items() if p.get("not_bound") or p.get("stale_binding")),
            "answers_with_a_null_required_field": null_fields,
            "games_answered": dist(list(games_answered.values())), "per_metric": per}


def check_answers(layer: Layer, compiler: Compiler) -> dict:
    """ACC-DP-QL-6 over every answer of the prototype: required fields; a null value always carries a stated status."""
    n = null_fields = null_value_ok_status = zero_den = zero_den_undefined = left = left_value = 0
    status = Counter()
    for mid, g, v in all_calls(compiler):
        q = compiler.compile(mid, g, v)
        for a in layer.metric(mid, g, variant=v):
            n += 1
            left += int(bool(a.get("n_rows_left_out")))
            left_value += int(bool(a.get("n_rows_left_out")) and a["value"] is not None)
            status[a["status"]] += 1
            null_fields += sum(1 for f in REQUIRED_FIELDS if a.get(f) is None)
            if a["value"] is None and a["status"] in ("ok", "below_min_n"):
                null_value_ok_status += 1
            if a.get("components") and all(a["components"][k] is not None for k in q["value_components"]) and a["value"] is None:
                zero_den += 1
                zero_den_undefined += int(a["status"] == "undefined")
    return {"answers": n, "by_status": {k: status[k] for k in STATUSES}, "answers_with_a_null_required_field": null_fields,
            "answers_that_leave_a_row_out": left, "answers_with_a_value_that_leave_a_row_out": left_value,
            "null_value_with_status_ok": null_value_ok_status, "zero_denominator_cases": zero_den,
            "zero_denominator_cases_not_answered_undefined": zero_den - zero_den_undefined}


def check_same_text(lake: PV.Lake, layer: Layer) -> dict:
    """R-EN-18: a second consumer that asks the same id gets the same binding_hash and the same value; a number a
    product shows equals the same query's value (the product's rows are appended to metric_value_log)."""
    s2 = Session(lake)
    other = Layer(s2, Compiler())
    before = len(lake.cat("metric_value_log"))
    same_hash = same_value = same_handle = n = 0
    for mid, grain in first_binding_calls():
        a = layer.metric(mid, grain, consumer="prototype_dashboard")
        b = other.metric(mid, grain)
        for x, y in zip(a, b):
            n += 1
            same_hash += int(x["binding_hash"] == y["binding_hash"])
            same_value += int(x["value"] == y["value"] and x["n"] == y["n"])
            same_handle += int(x["lineage_handle"] == y["lineage_handle"])
    log = lake.cat("metric_value_log")[before:]
    shown = {r["lineage_handle"]: r["value"] for r in log}
    again = {a["lineage_handle"]: a["value"] for mid, grain in first_binding_calls() for a in other.metric(mid, grain)}
    return {"answers": n, "same_binding_hash": same_hash, "same_value": same_value, "same_lineage_handle": same_handle,
            "same_snapshot_id": s2.snapshot_id == layer.s.snapshot_id, "rows_logged": len(log),
            "logged_values_equal_to_a_new_query": sum(1 for h, v in shown.items() if h in again and again[h] == v)}


def check_as_of_event(layer: Layer, session: Session) -> dict:
    """A cut inside a game and a cut over games: the halftime margin against the first-half points of the score
    track; a season value as of a tip time against the games before it; a refusal where a cut cannot be made."""
    half = layer.metric("M-SIT-002", "game", as_of_event={"period": 1, "seconds_remaining": 0})
    full = layer.metric("M-SIT-002", "game")
    h1 = {r["game_id"]: r["d"] for r in session.sql(
        "SELECT game_id, SUM(CASE WHEN side = 'home' THEN points_h1 ELSE -points_h1 END) AS d FROM v_team_game WHERE points_h1 IS NOT NULL GROUP BY game_id")}
    fin = {r["game_id"]: r["home_score"] - r["away_score"] for r in session.sql("SELECT game_id, home_score, away_score FROM v_game")}
    half_ok = sum(1 for a in half if a["value"] is not None and h1.get(a["keys"]["game_id"]) == a["value"])
    full_ok = sum(1 for a in full if a["value"] is not None and fin.get(a["keys"]["game_id"]) == a["value"])
    tips = sorted(r["tip_scheduled_utc"] for r in session.sql("SELECT tip_scheduled_utc FROM v_game WHERE tip_scheduled_utc IS NOT NULL"))
    over = {"cut_games": 0}
    if len(tips) >= 3:
        cut = tips[len(tips) // 2]
        cut_rows = layer.metric("M-TEFF-043", "team_season", as_of_event={"before_tip_utc": cut})
        expect = {(r["season"], r["team_id"]): (r["n"], r["pts"]) for r in session.sql(
            "SELECT season, team_id, COUNT(*) AS n, SUM(points) AS pts FROM v_team_game WHERE tip_scheduled_utc < $cut GROUP BY season, team_id", {"cut": cut})}
        ok = sum(1 for a in cut_rows if a.get("components") and expect.get((a["keys"]["season"], a["keys"]["team_id"])) == (a["n"], a["components"]["points"]))
        over = {"cut_games": sum(1 for t in tips if t < cut), "season_rows": len(cut_rows), "season_rows_equal_to_the_games_before_the_cut": ok,
                "season_rows_expected": len(expect)}
    refused = 0
    for bad in ({"period": 1, "seconds_remaining": 0},):
        try:
            layer.metric("M-SHOOT-011", "team_game", as_of_event=bad)
        except CallError:
            refused += 1
    try:
        layer.metric("M-SIT-002", "game", as_of_event={"before_tip_utc": "2000-01-01"})
    except CallError:
        refused += 1
    return {"games_with_a_halftime_margin": sum(1 for a in half if a["value"] is not None), "halftime_margin_equals_first_half_points": half_ok,
            "games_with_a_final_margin": sum(1 for a in full if a["value"] is not None), "final_margin_equals_the_game_row": full_ok,
            "cut_over_games": over, "cuts_refused_where_the_view_cannot_cut": refused, "cuts_that_must_be_refused": 2}


def check_fold_vs_official(lake: PV.Lake, compiler: Compiler) -> dict:
    """DD-QL-4, the reconciliation: the same counting metrics served from the fold alone (a session without the
    official box) against the official box, per team row and per player row. A difference here is box_vs_pbp."""
    official, fold = Layer(Session(lake), compiler), Layer(Session(lake, box="fold_only"), compiler)
    counts = [m for m, b in compiler.bindings.items() if b["kind"] == "count" and "team_game" in compiler.bases(m)
              and all(not k.startswith("opp") for k in b["components"])]
    out = {}
    for who, base in (("team", "team_game"), ("player", "player_game")):
        per = {}
        for mid in counts:
            if base not in compiler.bases(mid):
                continue
            a = {tuple(x["keys"].values()): x for x in official.metric(mid, base) if x.get("components")}
            b = {tuple(x["keys"].values()): x for x in fold.metric(mid, base) if x.get("components")}
            both = [k for k in a if k in b and session_box_source(official.s, base, a[k]["keys"]) == "official"]
            eq = sum(1 for k in both if a[k]["value"] == b[k]["value"])
            per[mid] = {"n_rows": len(both), "equal": eq, "differ": len(both) - eq,
                        "largest_abs_diff": max((abs(a[k]["value"] - b[k]["value"]) for k in both), default=0),
                        "official_rows_without_a_fold_row": sum(1 for k in a if k not in b and session_box_source(official.s, base, a[k]["keys"]) == "official")}
        out[who + "_rows"] = {"metrics": len(per), "n_rows": sum(p["n_rows"] for p in per.values()), "equal": sum(p["equal"] for p in per.values()),
                    "differ": sum(p["differ"] for p in per.values()), "per_metric": per}
    missing = 0
    for lay, want in ((official, ("official", "pbp_fold", "mixed")), (fold, ("pbp_fold",))):
        for mid in counts:
            for base in compiler.bases(mid):
                for grain in REACH[base]:
                    missing += sum(1 for x in lay.metric(mid, grain) if x.get("components") and x["box_source"] not in want)
    out["answers_without_a_box_source"] = missing
    fo = Session(lake, box="fold_only")
    out["fold_only_session"] = {"team_game_rows": fo.sql("SELECT COUNT(*) AS n FROM v_team_game")[0]["n"],
                                "player_game_rows": fo.sql("SELECT COUNT(*) AS n FROM v_player_game")[0]["n"],
                                "player_game_rows_with_minutes": fo.sql("SELECT COUNT(*) AS n FROM v_player_game WHERE minutes IS NOT NULL")[0]["n"],
                                "snapshot_differs_from_the_default_session": fo.snapshot_id != official.s.snapshot_id}
    return out


def check_sessions(inputs: list, root: Path, n_games: int | None = None) -> dict:
    """ACC-DP-QL-7 (and the query-layer half of ACC-DP-PV-6): one synthetic correction per game (ALG-PV-6), kinds in
    turn. A session opened as of a time before the correction serves the values served before it; a session opened
    as latest serves the values of a clean lake built from the corrected file alone; a pin to the old state version
    binds the outputs of the as-of session; a pin to a version that is not built raises E-NOT-BUILT."""
    kinds = PV.KINDS
    out = Counter()
    by_kind = Counter()
    corr, corr_change, corr_missed, corr_false, corr_kind = Counter(), Counter(), Counter(), Counter(), defaultdict(Counter)
    todo = inputs if n_games is None else inputs[:n_games]
    compiler = Compiler()
    for i, gi in enumerate(todo):
        gid = gi.game["game_id"]
        syn = kind = None
        for j in range(len(kinds)):
            kind = kinds[(i + j) % len(kinds)]
            syn = PV.synthetic(gi.code, kind, 0, gi.body)
            if syn is not None:
                break
        if syn is None:
            out["games_without_an_applicable_correction"] += 1
            continue
        body_b = syn[0]
        work = root / "sessions" / gi.code
        if work.exists():
            shutil.rmtree(work)
        inc, clean = PV.Lake(work / "inc"), PV.Lake(work / "clean")
        build_game(inc, gi)
        calls = [(m, g, v) for m, g, v in all_calls(compiler) if g in ("team_game", "player_game", "game")]
        s0 = Session(inc)
        v0 = _values(Layer(s0, compiler), calls)
        t_before = PV.utc_plus(max(x for x in (gi.fetched, gi.record_fetched, gi.box_fetched) if x), seconds=3600)
        fetched_b = PV.utc_plus(t_before, days=1)
        rep = build_game(inc, gi, body_b, fetched_b, slot="t_plus_1d")["pull"]
        if not rep["is_change"]:
            out["games_where_the_corrected_file_is_the_same_version"] += 1
            continue
        build_game(clean, gi, body_b, fetched_b, slot="t_plus_1d")
        s_before = Session(inc, as_of_known=t_before)
        s_latest = Session(inc)
        s_pin = Session(inc, pins={gid: D.state_version(s0.bound[("state_transitions", gid)])})
        s_clean = Session(clean)
        v_before, v_latest, v_pin, v_clean = (_values(Layer(s, compiler), calls) for s in (s_before, s_latest, s_pin, s_clean))
        out["games"] += 1
        by_kind[kind] += 1
        out["as_of_before_equals_served_before"] += int(v_before == v0 and s_before.snapshot_id == s0.snapshot_id)
        out["latest_equals_clean_build_of_the_corrected_file"] += int(v_latest == v_clean)
        out["latest_files_equal_clean_build"] += int(
            all(D.file_sha256(inc.part_path(t, s_latest.bound[(t, gid)], gid)) == D.file_sha256(clean.part_path(t, s_clean.bound[(t, gid)], gid))
                and s_latest.bound[(t, gid)] == s_clean.bound[(t, gid)] for t in SESSION_TABLES if (t, gid) in s_latest.bound))
        out["snapshot_before_differs_from_latest"] += int(s_before.snapshot_id != s_latest.snapshot_id)
        out["pin_to_the_old_state_version_equals_as_of_before"] += int(v_pin == v_before and s_pin.snapshot_id == s_before.snapshot_id)
        out["values_changed_by_the_correction"] += sum(1 for k in set(v0) | set(v_latest) if v0.get(k) != v_latest.get(k))
        out["values_compared"] += len(set(v0) | set(v_latest))
        # N-DQ-22 against what is served: the stored stat_corrections of the correction and the answers that changed
        cmp_ = compare_corrections(served_corrections(v0, v_latest), stored_stat_corrections(inc, gid))
        gate_after = s_latest.sql("SELECT pbp_status FROM v_game WHERE game_id = $g", {"g": gid})[0]["pbp_status"]
        corr["games"] += 1
        corr["games_where_the_stored_rows_are_exactly_the_served_keys"] += int(
            cmp_["served_keys_without_a_stored_row"] == 0 and cmp_["stored_keys_whose_served_value_did_not_change"] == 0)
        corr["games_whose_corrected_version_fails_the_gate"] += int(gate_after not in GATE_PASS)
        for k in ("served_values_changed", "served_keys_changed", "stored_rows", "stored_keys", "served_keys_with_a_stored_row",
                  "served_keys_without_a_stored_row", "stored_keys_whose_served_value_did_not_change"):
            corr[k] += cmp_[k]
        for k, n_ in cmp_["by_change"].items():
            corr_change[k] += n_
        corr_missed.update(cmp_["ids_missed"])
        corr_false.update(cmp_["ids_false"])
        corr_kind[kind][gate_after] += 1
        out["games_where_latest_differs_from_before"] += int(v_latest != v0)
        try:
            Session(inc, pins={gid: "sv-" + "0" * D.ID_HEX_LEN})
        except NotBuilt:
            out["pin_to_a_version_not_built_raises"] += 1
        # a pinned state version whose box rows were removed: the error, never another version's rows
        gone = inc.key_dir("team_game_pbp", s0.bound[("team_game_pbp", gid)])
        hidden = gone.with_name(gone.name + ".hidden")
        gone.rename(hidden)
        try:
            Session(inc, pins={gid: D.state_version(s0.bound[("state_transitions", gid)])})
        except NotBuilt:
            out["pin_with_a_missing_downstream_output_raises"] += 1
        finally:
            hidden.rename(gone)
        shutil.rmtree(work)
    served = {**{k: corr[k] for k in sorted(corr)}, "served_values_by_change": dict(sorted(corr_change.items())),
              "ids_with_a_served_change_and_no_stored_row": dict(sorted(corr_missed.items())),
              "ids_with_a_stored_row_and_no_served_change": dict(sorted(corr_false.items())),
              "gate_status_after_the_correction_by_kind": {k: dict(sorted(v.items())) for k, v in sorted(corr_kind.items())},
              "note": "The stored rows are those of the change-set stage of item 4 (stand-in expressions over the fold's box rows). The served "
                      "side is every bound id and variant at the game grains, asked through the entry point before and after."}
    return {**{k: out[k] for k in sorted(out)}, "kinds": dict(sorted(by_kind.items())), "stat_corrections_against_served_values": served}


def _values(layer: Layer, calls: list, game_id=None) -> dict:
    """{(metric id, grain, variant, keys): (value, n, status)} of every answer row behind which rows were read.
    game_id: only the rows of one game (the grains of a game hold game_id as a key)."""
    out = {}
    for mid, g, v in calls:
        for a in layer.metric(mid, g, variant=v, keys=None if game_id is None else {"game_id": game_id}):
            if a.get("components"):
                out[(mid, g, v, tuple(sorted((k, str(x)) for k, x in a["keys"].items())))] = (a["value"], a["n"], a["status"])
    return out


GAME_GRAINS = ("team_game", "player_game", "game")


def served_corrections(before: dict, after: dict) -> list:
    """N-DQ-22 as the query layer defines it: one row for every served value of the game grains that is not the
    same answer in the snapshot before and in the snapshot after. before, after: _values() of the two sessions.
    change: moved (both have a value and value or n differ), withdrawn (a value before, none after: the row is gone
    or answers no_data, as when the corrected game fails the gate), appeared (the reverse), status (only the status
    differs). The official box is served first, so a value that reads it does not move when the play-by-play does."""
    rows = []
    for k in sorted(set(before) | set(after), key=repr):
        a, b = before.get(k), after.get(k)
        if a == b:
            continue
        va, vb = (a or (None, None, "no_row")), (b or (None, None, "no_row"))
        change = ("withdrawn" if va[0] is not None and vb[0] is None else "appeared" if va[0] is None and vb[0] is not None
                  else "moved" if va[:2] != vb[:2] else "status")
        keys = dict(k[3])
        rows.append({"metric_id": k[0], "grain": k[1], "variant": k[2], "game_id": keys.get("game_id"), "team_id": keys.get("team_id"),
                     "player_id": keys.get("player_id"), "old_value": va[0], "new_value": vb[0], "old_n": va[1], "new_n": vb[1],
                     "old_status": va[2], "new_status": vb[2], "change": change})
    return rows


def stored_stat_corrections(lake: PV.Lake, game_id) -> list:
    """The stat_corrections rows the change-set stage of item 4 wrote for a game (every partition of the lake)."""
    out = []
    for p in lake.partitions(["stat_corrections"]):
        rel = p.relative_to(lake.root).parts
        key, gid = rel[3].split("=", 1)[1], rel[4].split("=", 1)[1]
        if gid == str(game_id):
            out += lake.read_partition("stat_corrections", key, gid)
    return out


def compare_corrections(served: list, stored: list) -> dict:
    """What the stored table holds against what the query layer served, by (metric id, grain, team, player): the
    served keys with a stored row, the served keys without one (missed), the stored keys whose served value did not
    change (false rows)."""
    sk = lambda r: (r["metric_id"], r["grain"], str(r.get("team_id")), str(r.get("player_id")))          # noqa: E731
    a, b = {sk(r) for r in served}, {sk(r) for r in stored}
    return {"served_values_changed": len(served), "by_change": dict(sorted(Counter(r["change"] for r in served).items())),
            "served_keys_changed": len(a), "stored_rows": len(stored), "stored_keys": len(b), "served_keys_with_a_stored_row": len(a & b),
            "served_keys_without_a_stored_row": len(a - b), "stored_keys_whose_served_value_did_not_change": len(b - a),
            "ids_missed": sorted({k[0] for k in a - b}), "ids_false": sorted({k[0] for k in b - a})}


def check_neutrality(texts: list, forbidden=()) -> dict:
    """ACC-DP-QL-9: no hard-wired team in any SQL text of the repo or any compiled text, nor in the binding file."""
    problems = [p for t in texts for p in neutrality_problems(t, forbidden)]
    problems += neutrality_problems(BINDINGS_FILE.read_text(encoding="utf-8"), forbidden)
    return {"texts": len(texts) + 1, "team_literals_or_names": len(problems)}


def check_timing(lake: PV.Lake, layer: Layer) -> dict:
    """ACC-DP-QL-10: time of opening a session over every held game and of the calls of first_bindings."""
    opens = []
    for _ in range(3):
        opens.append(Session(lake).open_s)
    team = layer.s.sql("SELECT team_id, COUNT(*) AS n FROM v_team_game GROUP BY team_id ORDER BY n DESC, team_id LIMIT 1")
    calls, season_calls = [], []
    for mid, grain in first_binding_calls():
        t0 = time.perf_counter()
        layer.metric(mid, grain)
        calls.append(time.perf_counter() - t0)
        if team and grain.startswith("team"):
            t0 = time.perf_counter()
            layer.metric(mid, "team_season", keys={"team_id": team[0]["team_id"]})
            season_calls.append(time.perf_counter() - t0)
    budget = params()["query_time_budget_s"]
    return {"budget_s": budget, "open_session_s": dist(opens), "call_all_rows_s": dist(calls), "call_one_team_one_season_s": dist(season_calls),
            "within_budget": max(opens + calls + season_calls) <= budget}


def common_queries(pack=None) -> list:
    """The ten queries of the Shall timing test of R-EN-18 (query_layer.schemas.common_queries of the pack)."""
    return (pack or D.load_pack())["query_layer"]["schemas"]["common_queries"]["queries"]


def check_common_queries(inputs: list, root: Path, pack=None) -> dict:
    """ACC-DP-QL-15: each of the ten common queries over two games, on a lake that holds two games only."""
    two = inputs[:2]
    if len(two) < 2:
        return {"games": len(two), "queries": 0, "note": "fewer than two games: not timed"}
    lake = build_lake(root / "two_games", two)
    session = Session(lake)
    layer = Layer(session, Compiler())
    budget, times, n_rows, problems = params()["query_time_budget_s"], {}, {}, []
    for q in common_queries(pack):
        t0 = time.perf_counter()
        rows = layer.metric(q["metric"], q["grain"]) if q.get("metric") else session.sql(q["sql"])
        times[q["name"]] = round(time.perf_counter() - t0, 6)
        n_rows[q["name"]] = len(rows)
        if q.get("sql"):
            problems += dialect_problems(q["sql"])
    shutil.rmtree(lake.root)
    return {"games": len(two), "queries": len(times), "open_session_s": round(session.open_s, 6), "per_query_s": times, "n_rows_per_query": n_rows,
            "largest_s": max(times.values()), "budget_s": budget, "queries_over_budget": sum(1 for t in times.values() if t > budget),
            "queries_that_return_no_row": sorted(k for k, n_ in n_rows.items() if not n_), "sql_texts_outside_the_shared_dialect": len(problems)}


# =========================================================================================================== the run
def load_l4() -> dict:
    """{check name: [[our value, published value, match], ...]} of the private L4 reproduction, when held."""
    out = {}
    for f in sorted((D.private_root() / "processed" / "stats_l4").glob("l4*_results.json")):
        try:
            out.update(json.loads(f.read_text(encoding="utf-8")).get("checks") or {})
        except (OSError, ValueError):
            continue
    return out


def run_all(codes=None, write=True) -> dict:
    t_all = time.perf_counter()
    pack = D.load_pack()
    no_record = []
    inputs = load_inputs(codes, no_record)
    if not inputs:
        raise SystemExit("the private play-by-play is absent: nothing to run")
    root = scratch() if codes is None else scratch() / "part"       # a part never touches the lake of the full run
    forbidden = D.discover_games().forbidden_strings()
    t0 = time.perf_counter()
    lake = build_lake(root / "lake", inputs)
    build_s = time.perf_counter() - t0
    lake_b = build_lake(root / "lake_b", inputs)
    fa, fb = content_files(lake), content_files(lake_b)
    lk = lake_checks(lake)
    lk.update({"second_build_partitions": len(fb), "partitions_with_equal_path_and_file_hash_in_two_builds": sum(1 for k, v in fa.items() if fb.get(k) == v),
               "paths_only_in_one_build": len(set(fa) ^ set(fb))})
    shutil.rmtree(lake_b.root)
    session = Session(lake)
    compiler = Compiler()
    layer = Layer(session, compiler)
    views = check_views(session)
    focus = {**check_focus(session, inputs), **check_focus_possession(session, lake, inputs)}
    bindings = check_bindings(compiler, session, layer)
    texts = bindings.pop("_texts")
    reference = check_reference(session, layer, inputs, load_l4())
    reference.pop("_served")
    served = check_served(layer, pack)
    answers = check_answers(layer, compiler)
    answers["synthetic_empty_and_zero_cases"] = "tests/platform/test_query_layer.py (three made-up cases)"
    same = check_same_text(lake, layer)
    cuts = check_as_of_event(layer, session)
    recon = check_fold_vs_official(lake, compiler)
    sessions = check_sessions(inputs, root, None if codes is None else min(len(inputs), 3))
    cov = {"computable_now_yes": coverage(compiler, "yes"), "computable_now_after_pbp": coverage(compiler, "after_pbp"),
           "registry_count_block_says_yes": (compiler.reg.count_block.get("by_computable_now") or {}).get("yes")}
    neutral = check_neutrality(texts, forbidden)
    timing = check_timing(lake, layer)
    timing["common_queries_two_games"] = check_common_queries(inputs, root, pack)
    timing.update({"build_lake_s": round(build_s, 3), "whole_run_s": round(time.perf_counter() - t_all, 1), "rows_loaded_into_the_engine": session.rows_loaded,
                   "calls_timed": len(layer.timings), "all_calls_s": dist(layer.timings)})
    gates = {gi.code: None for gi in inputs}
    for r in session.sql("SELECT game_id, pbp_status, lineup_status FROM v_game"):
        code = next(gi.code for gi in inputs if gi.game["game_id"] == r["game_id"])
        gates[code] = {"pbp_status": r["pbp_status"], "lineup_status": r["lineup_status"],
                       "official_team_box": bool(next(gi for gi in inputs if gi.code == code).team_box),
                       "official_player_box": bool(next(gi for gi in inputs if gi.code == code).player_box)}
    result = {
        "pack": {"pack": pack["pack"], "version": pack["version"], "item": "query_layer"},
        "engine": {"used": session.engine.name, "version": session.engine.version, "duckdb_installed": _duckdb_installed(),
                   "what_the_shim_does": ["a base view is loaded from its Parquet files with pyarrow in place of read_parquet()",
                                          "a named parameter $name is written :name",
                                          "a table macro is run as its body with the parameter bound"],
                   "duckdb_script_statements": session.duckdb_script().count(";\n"), "duckdb_script_executed": False},
        "games": {"held": len(inputs) + len(no_record), "ingested": len(inputs), "without_a_game_record": sorted(no_record),
                  "codes": [gi.code for gi in inputs], "with_official_team_box": sum(bool(gi.team_box) for gi in inputs),
                  "with_official_player_box": sum(bool(gi.player_box) for gi in inputs), "per_game": gates},
        "lake": lk, "views": {**views, "focus_macros": focus}, "bindings": bindings, "served": served, "answers": answers, "same_text": same,
        "reference_check": reference, "as_of_event": cuts, "fold_vs_official": recon, "sessions": sessions, "coverage": cov,
        "neutrality": neutral, "timing": timing,
    }
    result["acceptance"] = acceptance(result)
    D.assert_public_safe(result, forbidden)
    if write and codes is None:
        D.write_public_result(RESULT_NAME, result, forbidden)
    return result


def _duckdb_installed() -> bool:
    try:
        import duckdb  # noqa: F401

        return True
    except ImportError:
        return False


def acceptance(r: dict) -> dict:
    """Every acceptance row of the item: met or failed, with the number."""
    lk, v, b, s, a, ref, se, cov, t = (r[k] for k in ("lake", "views", "bindings", "served", "answers", "reference_check", "sessions", "coverage", "timing"))
    served_views = [x for x in v.values() if isinstance(x, dict) and x.get("served")]
    sec = ref["second_computation"]
    out = {
        "ACC-DP-QL-1": (s["ids"] >= s["ids_min"] and not s["ids_not_bound_or_stale"] and s["by_status"]["not_bound"] == 0 and s["by_status"]["stale_binding"] == 0,
                        f"{s['ids']} ids, {s['answers']} answers, 0 not bound, 0 stale"),
        "ACC-DP-QL-2": (ref["binding_fault_or_unknown"] == 0, f"{sec['match']} of {sec['n_rows']} rows equal the second computation; "
                        f"{ref['binding_fault_or_unknown']} mismatches of cause binding fault or unknown; by cause {ref['mismatches_by_cause']}"),
        "ACC-DP-QL-3": (lk["partitions"] == lk["partitions_with_manifest"] == lk["partitions_file_equals_manifest"] and lk["partitions_without_a_pointer"] == 0
                        and lk["partitions_with_equal_path_and_file_hash_in_two_builds"] == lk["partitions"] and lk["paths_only_in_one_build"] == 0,
                        f"{lk['partitions']} partitions: {lk['partitions_with_manifest']} with a manifest, {lk['partitions_without_a_pointer']} without a pointer, "
                        f"{lk['partitions_with_equal_path_and_file_hash_in_two_builds']} equal in two builds"),
        "ACC-DP-QL-4": (all(x["duplicate_keys"] == 0 and x.get("rows_minus_table_rows", 0) == 0 and x.get("rows_minus_expected", 0) == 0 for x in served_views)
                        and v["focus_macros"]["cells_differ"] == 0 and v["focus_macros"]["focus_possession_rows_of_games_that_failed_the_gate"] == 0,
                        f"{len(served_views)} served views, {sum(x['duplicate_keys'] for x in served_views)} duplicate keys, "
                        f"{sum(abs(x.get('rows_minus_table_rows', 0)) + abs(x.get('rows_minus_expected', 0)) for x in served_views)} rows off"),
        "ACC-DP-QL-5": (b["texts_failed"] == 0 and not b["stale_bindings"] and b["season_rows_checked"] == b["season_components_equal_summed_game_components"]
                        and b["game_answers_with_some_components_and_not_others"] == 0,
                        f"{b['bindings']} bindings, {b['texts_compiled']} texts compiled, {len(b['stale_bindings'])} stale; "
                        f"{b['season_components_equal_summed_game_components']} of {b['season_rows_checked']} season rows equal the summed game components; "
                        f"{b['game_answers_with_some_components_and_not_others']} game answers hold some components and not others; "
                        f"{b['season_rows_that_leave_a_game_row_out']} season rows leave a game row out and say so"),
        "ACC-DP-QL-6": (a["answers_with_a_null_required_field"] == 0 and a["zero_denominator_cases_not_answered_undefined"] == 0 and a["null_value_with_status_ok"] == 0,
                        f"{a['answers']} answers: {a['answers_with_a_null_required_field']} null required fields, {a['zero_denominator_cases']} zero denominators "
                        f"all undefined, {a['by_status']['no_data']} no_data"),
        "ACC-DP-QL-7": (se.get("games", 0) > 0 and all(se.get(k, 0) == se["games"] for k in (
                        "as_of_before_equals_served_before", "latest_equals_clean_build_of_the_corrected_file", "snapshot_before_differs_from_latest",
                        "pin_to_the_old_state_version_equals_as_of_before", "pin_to_a_version_not_built_raises", "pin_with_a_missing_downstream_output_raises")),
                        f"{se.get('games', 0)} games with one synthetic correction each; all six session checks hold in "
                        f"{min(se.get(k, 0) for k in ('as_of_before_equals_served_before', 'latest_equals_clean_build_of_the_corrected_file', 'snapshot_before_differs_from_latest', 'pin_to_the_old_state_version_equals_as_of_before', 'pin_to_a_version_not_built_raises', 'pin_with_a_missing_downstream_output_raises'))}"),
        "ACC-DP-QL-8": (cov["computable_now_yes"]["every_entry_in_exactly_one_class"] and cov["computable_now_after_pbp"]["every_entry_in_exactly_one_class"],
                        f"{cov['computable_now_yes']['entries']} entries: {cov['computable_now_yes']['total']}"),
        "ACC-DP-QL-9": (r["neutrality"]["team_literals_or_names"] == 0, f"{r['neutrality']['texts']} texts, {r['neutrality']['team_literals_or_names']} hard-wired teams"),
        "ACC-DP-QL-10": (t["within_budget"], f"opening a session: {t['open_session_s'].get('median')} s median, {t['open_session_s'].get('max')} s largest; "
                         f"a call: {t['call_all_rows_s'].get('median')} s median, {t['call_all_rows_s'].get('max')} s largest; budget {t['budget_s']} s"),
    }
    st, cu, fo = r["same_text"], r["as_of_event"], r["fold_vs_official"]
    over = cu["cut_over_games"]
    out["ACC-DP-QL-12"] = (st["answers"] == st["same_binding_hash"] == st["same_value"] == st["same_lineage_handle"] and st["same_snapshot_id"]
                           and st["rows_logged"] == st["logged_values_equal_to_a_new_query"] > 0,
                           f"{st['answers']} answers asked twice: {st['same_binding_hash']} same text, {st['same_value']} same value; "
                           f"{st['logged_values_equal_to_a_new_query']} of {st['rows_logged']} logged values equal a new query")
    out["ACC-DP-QL-13"] = (cu["games_with_a_halftime_margin"] == cu["halftime_margin_equals_first_half_points"] > 0
                           and cu["games_with_a_final_margin"] == cu["final_margin_equals_the_game_row"]
                           and over.get("season_rows", 0) == over.get("season_rows_equal_to_the_games_before_the_cut", 0)
                           and cu["cuts_refused_where_the_view_cannot_cut"] == cu["cuts_that_must_be_refused"],
                           f"halftime margin equal in {cu['halftime_margin_equals_first_half_points']} of {cu['games_with_a_halftime_margin']} games; "
                           f"{over.get('season_rows_equal_to_the_games_before_the_cut', 0)} of {over.get('season_rows', 0)} season rows equal the games before the cut; "
                           f"{cu['cuts_refused_where_the_view_cannot_cut']} of {cu['cuts_that_must_be_refused']} impossible cuts refused")
    cq = t.get("common_queries_two_games") or {}
    out["ACC-DP-QL-15"] = (cq.get("queries", 0) == len(common_queries()) and cq.get("queries_over_budget") == 0 and not cq.get("queries_that_return_no_row")
                           and cq.get("sql_texts_outside_the_shared_dialect") == 0,
                           f"{cq.get('queries', 0)} common queries over {cq.get('games', 0)} games: largest {cq.get('largest_s')} s, "
                           f"{cq.get('queries_over_budget')} over the budget of {t['budget_s']} s")
    tr, pr = fo["team_rows"], fo["player_rows"]
    differ = {m: p["differ"] for m, p in tr["per_metric"].items() if p["differ"]}
    pdiffer = {m: p["differ"] for m, p in pr["per_metric"].items() if p["differ"]}
    out["ACC-DP-QL-14"] = (fo["answers_without_a_box_source"] == 0 and tr["n_rows"] > 0,
                           f"team cells {tr['equal']} of {tr['n_rows']} equal, differing by metric {differ}; player cells {pr['equal']} of {pr['n_rows']} equal, "
                           f"differing {pdiffer}; {fo['answers_without_a_box_source']} answers without a box source")
    return {k: {"status": "met" if ok else "failed", "number": text} for k, (ok, text) in out.items()}


VOLATILE = ("timing",)


def comparable(result: dict) -> dict:
    out = {k: v for k, v in result.items() if k not in VOLATILE}
    out["acceptance"] = {k: v for k, v in result["acceptance"].items() if k not in ("ACC-DP-QL-10", "ACC-DP-QL-15")}     # their numbers are times
    return json.loads(json.dumps(out, sort_keys=True))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--codes", default=None)
    ap.add_argument("--emit-duckdb", action="store_true")
    a = ap.parse_args(argv)
    codes = a.codes.split(",") if a.codes else None
    if a.emit_duckdb:
        lake = PV.Lake(scratch() / "lake")
        p = D.atomic_write(scratch() / "duckdb_session.sql", Session(lake).duckdb_script().encode("utf-8"))
        print(f"written (private): {p}")
        return 0
    if a.check:
        stored = json.loads((D.RESULTS_DIR / f"{RESULT_NAME}.json").read_text(encoding="utf-8"))
        fresh = run_all(write=False)
        same = comparable(stored) == comparable(fresh)
        print("query_layer --check:", "the results file equals a fresh run (timing left out)" if same else "DIFFERENT from a fresh run")
        if not same:
            sa, sb = comparable(stored), comparable(fresh)
            print("  keys that differ:", [k for k in sorted(set(sa) | set(sb)) if sa.get(k) != sb.get(k)])
        return 0 if same else 1
    if a.run:
        r = run_all(codes)
        for k, v in r["acceptance"].items():
            print(f"{k}: {v['status']} - {v['number']}")
        print("engine:", r["engine"]["used"], "| whole run", r["timing"]["whole_run_s"], "s")
        return 0 if all(v["status"] == "met" for v in r["acceptance"].values()) else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
