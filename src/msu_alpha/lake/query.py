"""The query layer (config/data_platform.yaml, item 2): sessions and the one entry point.

A session is bound to exactly one output per (table, game, pass) before the first query (rule X-7); its snapshot
id names what it read. A consumer holds a session and a metric id, never a formula. DuckDB runs the SQL text of
sql/ over exactly the bound Parquet files. Every answer carries value, n, status, interval, box source, binding
hash, snapshot id and lineage handle. A value that cannot be computed is null with a status, never 0.
"""
from __future__ import annotations

import math
import re
import statistics
import time
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from msu_alpha.lake import keys as K
from msu_alpha.lake import parquet, paths
from msu_alpha.lake.bindings import (GRAIN_KEYS, CallError, Compiler, sql_macros, sql_views)
from msu_alpha.lake.catalog import Lake
from msu_alpha.lake.paths import PASS
from msu_alpha.lake.stages import STAGES

D = K                                  # det_id and canonical_json of the ids of cross_item.ids
STATUSES = ("ok", "below_min_n", "undefined", "no_data", "not_bound", "stale_binding")
PLATFORM_PATH = "config/data_platform.yaml"
_S = parquet.STATS
# Columns of each base table. A base table names its columns, so a column a view does not read is not loaded.
BASE = {
    "games": ["game_id", "season", "season_type", "status", "home_team_id", "away_team_id", "neutral_site",
              "home_away_source", "home_score", "away_score", "overtime_periods", "conference_game", "tip_scheduled_utc"],
    "game_gate_results": ["game_id", "pass", "state_version", "pbp_status", "lineup_status", "untyped_transitions",
                          "segment_breaks", "view_cells_differ", "final_score_equal", "possession_diff_max"],
    "events": ["game_id", "pass", "event_id", "period", "seconds_remaining", "order_index", "play_type", "side",
               "home_score", "away_score", "scoring_play", "score_value"],
    "possessions": ["game_id", "pass", "possession_key", "possession_id", "side", "period", "from_gc_ds", "to_gc_ds",
                    "score_home_start", "score_away_start", "points_home", "points_away", "n_chances"],
    "chances": ["game_id", "pass", "chance_key", "chance_id", "possession_key", "side", "period", "from_gc_ds",
                "to_gc_ds", "points_home", "points_away"],
    "lineup_stints": ["game_id", "pass", "stint_key", "stint_num", "side", "lineup", "n_players", "from_period",
                      "from_gc_ds", "to_period", "to_gc_ds", "duration_ds"],
    "team_game_pbp": ["game_id", "pass", "team_id", "side", *_S, "team_tov", "possessions", "largest_lead", "game_seconds"],
    "player_game_pbp": ["game_id", "pass", "team_id", "player_id", "side", "seconds_played", *_S],
    "team_box": ["game_id", "team_id", *_S, "team_tov", "largest_lead", "game_minutes", "possessions_source"],
    "player_box": ["game_id", "team_id", "player_id", "minutes", *_S],
    "state_second": ["game_id", "pass", "period", "game_clock_s", "score_home", "score_away", "team_in_possession",
                     "team_fouls_home", "team_fouls_away", "bonus_home", "bonus_away", "timeouts_left_home",
                     "timeouts_left_away"],
    "state_frame": ["game_id", "pass", "video_id", "frame_index", "period", "game_clock_s", "score_home", "score_away",
                    "team_in_possession", "lineup_home", "lineup_away"],
}
NOT_BUILT = {      # tables of later slices: defined so that their views exist, empty until a stage writes them
    "state_second": "VARCHAR, VARCHAR, BIGINT, BIGINT, BIGINT, BIGINT, VARCHAR, BIGINT, BIGINT, VARCHAR, VARCHAR, BIGINT, BIGINT",
    "state_frame": "VARCHAR, VARCHAR, VARCHAR, BIGINT, BIGINT, BIGINT, BIGINT, BIGINT, VARCHAR, VARCHAR, VARCHAR",
}
_SQL_TYPE = {"s": "VARCHAR", "i": "BIGINT", "f": "DOUBLE", "b": "BOOLEAN", "j": "VARCHAR"}
FOLD_DOWNSTREAM = ("game_gate_results", "possessions", "chances", "lineup_stints", "team_game_pbp", "player_game_pbp")
SESSION_TABLES = ("games", "team_box", "player_box", "events", "state_transitions", "state_segments") + FOLD_DOWNSTREAM
BOUND_TABLES = ("pbp_plays",) + SESSION_TABLES           # what lineage is resolved in (rule X-12)
OFFICIAL_TABLES = ("team_box", "player_box")
BOX_MODES = ("official_then_fold", "fold_only")
_PARAM = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
_C = {}


class NotBuilt(LookupError):
    """E-NOT-BUILT or E-MANIFEST: a bound output is missing, is not the one asked for, or does not hash to its manifest."""


def params(repo=paths.REPO) -> dict:
    ck = ("params", str(repo))
    if ck not in _C:
        p = K.parsed_yaml(Path(repo) / PLATFORM_PATH)["query_layer"]["params"]
        _C[ck] = {k: v["value"] for k, v in p.items()}
    return _C[ck]


def bind(lake: Lake, as_of="latest", games=None, tables=BOUND_TABLES) -> tuple:
    """({(table, game id): output key}, {(table, game id): known_from_utc}) of one snapshot: the last pointer line
    known at or before `as_of` (ALG-QL-1 step 2)."""
    bound, known = {}, {}
    for gid in games if games is not None else lake.games():
        for table in tables:
            lines = lake.pointer_lines(table, gid)
            if as_of != "latest":
                lines = [ln for ln in lines if ln["known_from_utc"] <= as_of]
            if lines:
                bound[(table, gid)] = lines[-1]["output_key"]
                known[(table, gid)] = lines[-1]["known_from_utc"]
    return bound, known


def snapshot_id_of(bound: dict) -> str:
    return K.det_id("sn", sorted([t, g, PASS, k] for (t, g), k in bound.items()) or ["empty"])


class Session:
    """One output per (table, game, pass), chosen once from the pointer logs; then the views over exactly those files.

    as_of_known: 'latest' or a UTC time (the last pointer line known at or before it is taken).
    pins: {game_id: state_version}: that game's fold and everything below it are taken from that state version.
    box: 'official_then_fold' (DD-QL-4) or 'fold_only' (no official box is bound: any game from play-by-play alone).
    require_current: the bound outputs must carry today's code version and config hash, else E-NOT-BUILT.
    games: bind these game ids only (a development-set session never binds a held-out game)."""

    # Slice E3 (src/msu_alpha/metrics) binds more tables and defines more views through these three; the query
    # layer of slice E2 leaves them empty. EXTRA_BASE: {table of parquet.TABLES: [columns]}, bound where a pointer
    # exists and loaded as b_<table>; EXTRA_OFFICIAL: those of them an official box brings (not bound when box is
    # fold_only); EXTRA_VIEWS: view records in the shape of bindings.read_sql, created after the grain views.
    EXTRA_BASE: dict = {}
    EXTRA_OFFICIAL: tuple = ()
    EXTRA_VIEWS: tuple = ()

    def __init__(self, lake: Lake, as_of_known="latest", pins=None, box="official_then_fold", require_current=False,
                 games=None, compiler: Compiler | None = None, repo=None, _bound=None):
        if box not in BOX_MODES:
            raise CallError(f"box is one of {BOX_MODES}")
        t0 = time.perf_counter()
        self.lake, self.as_of, self.box, self.pins = lake, as_of_known or "latest", box, dict(pins or {})
        self.repo = repo or paths.REPO
        held = set(lake.games())
        if set(self.pins) - held or (games is not None and set(games) - held):
            raise NotBuilt("E-NOT-BUILT: a pin or a game list names a game the lake does not hold")
        tables = tuple(t for t in SESSION_TABLES + tuple(self.EXTRA_BASE)
                       if not (box == "fold_only" and t in OFFICIAL_TABLES + tuple(self.EXTRA_OFFICIAL)))
        self.bound, self.known_from = _bound or bind(lake, self.as_of, games, tables)             # step 2
        for gid, sv in self.pins.items():                                                        # step 3
            self._pin(gid, sv)
        if require_current:                                                                      # step 4
            self._require_current()
        self._verify()                                                                           # step 5
        self.snapshot_id = snapshot_id_of(self.bound)                                            # step 6
        self.rows_loaded = self._load()                                                          # step 7
        self._layer = None
        self._compiler = compiler
        self.open_s = time.perf_counter() - t0

    # -- step 3, a pin
    def _pin(self, gid, state_version) -> None:
        """The outputs that belonged to one state version of a game, from the pointer logs alone (DD-QL-9): the
        fold's output is the pinned one; every table below it takes the last output set while that fold output was
        current; the events take the output that was current when it was set."""
        if not str(state_version).startswith("sv-"):
            raise CallError("a pin is {game_id: state_version (sv-...)}")
        fold_key = "ok-" + state_version[3:]
        lines = self.lake.pointer_lines("state_transitions", gid)
        at = [i for i, ln in enumerate(lines) if ln["output_key"] == fold_key]
        if not at:
            raise NotBuilt(f"E-NOT-BUILT: the pinned game has no state version {state_version}")
        start = lines[at[-1]]["set_at_utc"]
        end = lines[at[-1] + 1]["set_at_utc"] if at[-1] + 1 < len(lines) else None
        chain = {t: (fold_key, lines[at[-1]]["known_from_utc"]) for t in ("state_transitions", "state_segments")}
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
        today = {}
        for (table, gid), key in sorted(self.bound.items()):
            sid = parquet.TABLES[table]["stage"]
            if sid not in today:
                st = self.stage_spec(sid)
                today[sid] = (K.code_version(st["code"], self.repo), K.config_hash(st["config"], self.repo))
            man = self.lake.manifest(table, key)
            if man and (man["code_version"], man["config_hash"]) != today[sid]:
                raise NotBuilt(f"E-NOT-BUILT: {table} of a game is bound to an output of an older code version or "
                               f"config hash ({key}); the output under today's versions is not built")

    def stage_spec(self, sid) -> dict:
        return STAGES[sid]

    # -- step 5
    def _verify(self) -> None:
        for (table, gid), key in self.bound.items():
            man, path = self.lake.manifest(table, key), self.lake.part_path(table, key, gid)
            if not man or not path.exists():
                raise NotBuilt(f"E-NOT-BUILT: {table} output {key} has no manifest or no file")
            if K.file_sha256(path) != man["file_sha256"]:     # the snapshot id names content
                raise NotBuilt(f"E-MANIFEST: {table} output {key}: the file does not hash to what its manifest says")
            if parquet.n_rows(path) != man["n_rows"]:
                raise NotBuilt(f"E-MANIFEST: {table} output {key}: the file holds another number of rows than its manifest says")

    # -- step 7
    def files(self, table) -> list:
        return [str(self.lake.part_path(table, key, gid)) for (t, gid), key in sorted(self.bound.items()) if t == table]

    def _load(self) -> dict:
        import duckdb

        self.con = duckdb.connect(":memory:", config={"threads": 1})      # one thread: sums come out the same every time
        self.engine_name = f"duckdb {duckdb.__version__}"
        n = {}
        for table, cols in {**BASE, **self.EXTRA_BASE}.items():
            files = self.files(table) if table not in NOT_BUILT else []
            if table in NOT_BUILT:
                types = NOT_BUILT[table].split(", ")
            else:
                kind = dict(parquet.TABLES[table]["columns"])
                types = [_SQL_TYPE[kind[c]] for c in cols]
            self.con.execute(f"CREATE TABLE b_{table} ({', '.join(f'{c} {t}' for c, t in zip(cols, types))})")
            for i in range(0, len(files), 2000):
                lst = ", ".join("'" + f.replace("'", "''") + "'" for f in files[i:i + 2000])
                self.con.execute(f"INSERT INTO b_{table} SELECT {', '.join(cols)} FROM read_parquet([{lst}])")
            n[table] = self.con.execute(f"SELECT COUNT(*) FROM b_{table}").fetchone()[0]
        self.con.execute("CREATE TABLE c_bound (table_name VARCHAR, game_id VARCHAR, pass VARCHAR, output_key VARCHAR, known_from_utc VARCHAR)")
        rows = [(t, g, PASS, k, self.known_from.get((t, g))) for (t, g), k in sorted(self.bound.items())]
        if rows:
            self.con.executemany("INSERT INTO c_bound VALUES (?, ?, ?, ?, ?)", rows)
        for v in list(sql_views()) + list(self.EXTRA_VIEWS):
            self.con.execute(f"CREATE VIEW {v['name']} AS {v['sql']}")
        for m in sql_macros().values():
            self.con.execute(f"CREATE MACRO {m['name']}({', '.join(m['parameters'])}) AS TABLE {m['sql']}")
        return n

    @classmethod
    def from_snapshot(cls, lake: Lake, snapshot_id: str) -> "Session":
        """The session of a logged snapshot, bound to exactly the outputs its row lists (rule X-12)."""
        row = lake.snapshots().get(snapshot_id)
        if row is None:
            raise NotBuilt("E-NOT-BUILT: no snapshot row carries this id")
        bound = {(t, g): k for t, g, _, k in row["bound"] if t in SESSION_TABLES + tuple(cls.EXTRA_BASE)}
        known = {}
        for (t, g), k in bound.items():
            known[(t, g)] = next((ln["known_from_utc"] for ln in reversed(lake.pointer_lines(t, g)) if ln["output_key"] == k), None)
        box = "official_then_fold" if any(t in OFFICIAL_TABLES for t, _ in bound) else "fold_only"
        s = cls(lake, row["as_of_known_utc"] or "latest", box=box, _bound=(bound, known))
        if s.snapshot_id != snapshot_id:
            raise NotBuilt("E-NOT-BUILT: the outputs of the snapshot row do not give its id")
        return s

    def sql(self, text: str, args: dict | None = None) -> list:
        """One SQL text over the views of the session. $name marks a bound value."""
        used = set(_PARAM.findall(text))
        cur = self.con.execute(text, {k: v for k, v in (args or {}).items() if k in used}) if used else self.con.execute(text)
        names = [d[0] for d in cur.description]
        # a number written with a decimal point is a DECIMAL in DuckDB: every such value leaves as a double
        return [{k: (float(v) if isinstance(v, Decimal) else v) for k, v in zip(names, r)} for r in cur.fetchall()]

    def macro(self, name: str, **kw) -> list:
        """A focus table macro of sql/macros. Every parameter is named: there is no default focus (DD-TN-2)."""
        m = sql_macros()[name]
        if set(kw) != set(m["parameters"]) or any(v is None for v in kw.values()):
            raise CallError(f"{name} takes exactly {m['parameters']}; there is no default (DD-TN-2)")
        return self.sql(f"SELECT * FROM {name}({', '.join('$' + p for p in m['parameters'])})", kw)

    # -- the entry point
    @property
    def layer(self) -> "Layer":
        if self._layer is None:
            self._layer = Layer(self, self._compiler)
        return self._layer

    def metric(self, metric_id, grain, keys=None, filters=None, parameters=None, as_of_event=None, variant=None,
               consumer=None) -> list:
        return self.layer.metric(metric_id, grain, keys, filters, parameters, as_of_event, variant, consumer)

    def log(self) -> None:
        """Write the snapshot row, so that a lineage handle of this session can be opened later (rule X-12)."""
        bound, _ = bind(self.lake, self.as_of, sorted({g for _, g in self.bound}), ("pbp_plays",))
        self.lake.log_snapshot(self.snapshot_id, {**bound, **self.bound}, self.as_of)

    def close(self) -> None:
        self.con.close()


def open_session(lake: Lake | None = None, as_of=None, **kw) -> Session:
    """open_session(lake, as_of=None) -> a session bound to one snapshot (the latest, or as known at a UTC time)."""
    return Session(lake if lake is not None else Lake(), as_of or "latest", **kw)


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
        col = self.c.cols_by_view[qb["view"]]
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
        level = params(self.s.repo)["interval_level"]
        iv = spec["interval"]
        if iv["method"] == "wilson":
            lo, hi = wilson(r[f"c_{iv['successes']}"] or 0, r[f"c_{iv['trials']}"], level)
            if lo is not None:
                return {"lo": spec["scale"] * lo, "hi": spec["scale"] * hi, "method": "wilson", "level": level}
        if iv["method"] == "normal_by_game" and games and len(games) >= params(self.s.repo)["normal_by_game_min_games"]:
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
                    "served_utc": paths.utc_now_iso()})
        return rows

