"""Row lineage (config/data_platform.yaml, item 3: ALG-LN-2 and ALG-LN-5).

From any stored row back to the input rows, the files, the config hash and the code version it came from, inside
one snapshot (rule X-12). From a served value back to the grain rows that were aggregated, the stored rows behind
each component, and from there down to raw row addresses. Nothing here is stored per row beyond the key columns the
tables already carry: the lineage of a row is resolved by the lineage class of its table.
"""
from __future__ import annotations

import gzip
import json
import re
import zlib
from collections import defaultdict
from dataclasses import dataclass

from msu_alpha.lake import bindings as B
from msu_alpha.lake import keys as D
from msu_alpha.lake import parquet, paths, query, st_box, st_possessions, st_stints
from msu_alpha.lake.catalog import Lake, id_of_code_doc, id_of_config_doc
from msu_alpha.lake.paths import PASS
from msu_alpha.lake.st_ingest import derive

SIDES = ("home", "away")
INGEST_TABLES = ("games", "team_box", "player_box")
STATS = parquet.STATS


class Runs:
    """Run records of a lake, read when asked for: one by its id, or those of one game (catalog/index/stage_runs)."""

    def __init__(self, lake: Lake):
        self.lake, self._by_id, self._game = lake, {}, {}

    def get(self, run_id):
        if run_id and run_id not in self._by_id:
            self._by_id[run_id] = self.lake.run(run_id)
        return self._by_id.get(run_id)

    def of_game(self, gid) -> dict:
        """{(stage, output key): [run records]} of the ok and skipped runs of one game."""
        if gid not in self._game:
            out = defaultdict(list)
            for line in self.lake.run_index(gid):
                if line["status"] in ("ok", "skipped_cached") and line.get("output_key"):
                    out[(line["stage"], line["output_key"])].append(line)
            self._game[gid] = out
        return self._game[gid]

    def confirms(self, stage: str, key: str, bound: dict, gid) -> bool:
        """A run of the stage gave this output from exactly the partitions `bound` names ({table: key})."""
        return any(all(bound.get(t) == k for t, k in line["upstream"].items()) for line in self.of_game(gid).get((stage, key), ()))


ROW_ID = {
    "pbp_plays": lambda r: f"{r['source_play_id']}~{r['occurrence']}",
    "games": lambda r: str(r["game_id"]), "team_box": lambda r: str(r["team_id"]), "player_box": lambda r: f"{r['team_id']}:{r['player_id']}",
    "events": lambda r: r["event_id"], "state_transitions": lambda r: r["transition_id"], "state_segments": lambda r: r["segment_id"],
    "game_gate_results": lambda r: str(r["game_id"]), "possessions": lambda r: r["possession_key"], "chances": lambda r: r["chance_key"],
    "lineup_stints": lambda r: r["stint_key"], "team_game_pbp": lambda r: r["row_id"], "player_game_pbp": lambda r: r["row_id"],
}
INGEST_STAGE = {"games": "games_ingest", "team_box": "team_box_ingest", "player_box": "player_box_ingest"}
SUM_COLS = STATS + ("team_tov",)
WHOLE_GAME_COLS = ("largest_lead", "game_seconds")           # an extreme and a length: every event of the game is an input
TEAM_COLS = SUM_COLS + ("points_by_period", "possessions") + WHOLE_GAME_COLS
PLAYER_COLS = STATS + ("seconds_played",)
# Columns whose value is carried in from before the row (state at its start, or an ordinal). Their inputs are the
# earlier rows of the game, not the rows of the row's own range (lineage.lineage_classes, carried).
CARRIED = {"possessions": ("possession_id", "score_home_start", "score_away_start", "side"),
           "chances": ("chance_id", "possession_key", "side"),
           "lineup_stints": ("stint_num",)}
CLASS_OF = {"raw_pulls": "file", "pbp_plays": "key", "games": "key", "team_box": "key", "player_box": "key", "events": "key",
            "state_transitions": "key", "state_segments": "key", "game_gate_results": "partition", "possessions": "range", "chances": "range",
            "lineup_stints": "range", "team_game_pbp": "rule", "player_game_pbp": "rule",
            "metric_value_log": "rule"}


def tg_id(gid, team_id) -> str:
    return D.det_id("tg", gid, PASS, team_id)


def pg_id(gid, team_id, player_id) -> str:
    return D.det_id("pg", gid, PASS, team_id, player_id)


@dataclass(frozen=True)
class Res:
    """The lineage of one row: resolved or the hop that failed; the longest chain of table-to-table hops down to the
    raw pull; the pulls and the raw row addresses it rests on."""
    ok: bool
    fail: str | None = None
    at: str | None = None
    hops: int = 0
    pulls: frozenset = frozenset()
    leaves: frozenset = frozenset()


def _join(parts) -> Res:
    hops, pulls, leaves = 0, set(), set()
    for r in parts:
        if not r.ok:
            return r
        hops, pulls, leaves = max(hops, r.hops), pulls | r.pulls, leaves | r.leaves
    return Res(True, None, None, 1 + hops, frozenset(pulls), frozenset(leaves)) if parts else Res(False, "no_input_rows")


class Unreadable(Exception):
    """A partition whose file is not the file its manifest names. It is never opened."""

    def __init__(self, fail, at):
        super().__init__(f"{fail} at {at}")
        self.fail, self.at = fail, at


class Store:
    """Everything read from one lake, each thing once: partitions, manifests, raw bodies, run records, and the checks
    that do not depend on a row (hop 1, hop 2 and the last hop of ALG-LN-2)."""

    def __init__(self, lake: Lake):
        self.lake, self.runs = lake, Runs(lake)
        self._rows, self._by, self._raw, self._part, self._ver = {}, {}, {}, {}, {}

    def rows(self, table, key, gid) -> list:
        k = (table, key, gid)
        if k not in self._rows:
            f = self.partition(table, key, gid)
            if f in ("no_manifest", "partition_hash"):
                raise Unreadable(f, table)
            self._rows[k] = self.lake.read_partition(table, key, gid)
        return self._rows[k]

    def by(self, table, key, gid) -> dict:
        k = (table, key, gid)
        if k not in self._by:
            self._by[k] = {ROW_ID[table](r): r for r in self.rows(table, key, gid)}
        return self._by[k]

    def raw(self, pull_id) -> tuple:
        """The last hop: (failure or None, parsed rows) of a raw file whose bytes hash to what its pull row says."""
        if pull_id not in self._raw:
            pull = self.lake.pulls().get(pull_id)
            if pull is None or not pull.get("body_path"):
                self._raw[pull_id] = ("raw_file_not_registered", None)
            else:
                try:
                    body = gzip.decompress((self.lake.root / pull["body_path"]).read_bytes())
                    self._raw[pull_id] = (None, json.loads(body.decode("utf-8"))) if D.sha256_hex(body) == pull["sha256"] else ("raw_hash", None)
                except (OSError, EOFError, ValueError, zlib.error):        # the file does not open: a mismatch
                    self._raw[pull_id] = ("raw_hash", None)
        return self._raw[pull_id]

    def version(self, vid: str) -> bool:
        """The stored parts of a code version or config hash give that id again."""
        if vid not in self._ver:
            doc = self.lake.version_doc(vid)
            self._ver[vid] = doc is not None and (id_of_code_doc(doc) if vid.startswith("cv-") else id_of_config_doc(doc)) == vid
        return self._ver[vid]

    def partition(self, table, key, gid):
        """Hop 1 and hop 2 for one partition -> None, or the name of what failed."""
        k = (table, key, gid)
        if k not in self._part:
            man, path = self.lake.manifest(table, key), self.lake.part_path(table, key, gid)
            run = self.runs.get((man or {}).get("first_run_id"))
            if man is None or not path.exists() or man["game_id"] != gid:
                f = "no_manifest"
            elif D.file_sha256(path) != man["file_sha256"]:
                f = "partition_hash"
            elif run is None or run["status"] != "ok" or (run["code_version"], run["config_hash"]) != (man["code_version"], man["config_hash"]):
                f = "run_record"
            elif not self.version(man["code_version"]):
                f = "code_version"
            elif not self.version(man["config_hash"]):
                f = "config_hash"
            else:
                f = None
            self._part[k] = f
        return self._part[k]

    def checked(self) -> dict:
        return {"partitions_hashed": len(self._part), "raw_files_hashed": len(self._raw), "version_ids_recomputed": len(self._ver)}


class Resolver:
    """ALG-LN-2 inside one snapshot (`bound`: {(table, game id): output key}). A partition is content, so two
    snapshots can hold the same partition above different inputs; the input rows of a row are read from the
    partitions this snapshot binds, and a run record must say that the stage gave this output from them.
    closed=False reads a range as [from, to), as the pack first said (kept so that the cross-check can show the fault)."""

    def __init__(self, store: Store, bound: dict, closed=True):
        self.s, self.bound, self.closed = store, bound, closed
        self._memo, self._game, self._conf = {}, {}, {}

    # -- reading inside the snapshot
    def rows(self, table, gid) -> list:
        return self.s.rows(table, self.bound[(table, gid)], gid) if (table, gid) in self.bound else []

    def by(self, table, gid) -> dict:
        return self.s.by(table, self.bound[(table, gid)], gid) if (table, gid) in self.bound else {}

    def confirmed(self, table, gid) -> bool:
        k = (table, gid)
        if k not in self._conf:
            up = {t: key for (t, g), key in self.bound.items() if g == gid}
            self._conf[k] = self.s.runs.confirms(parquet.TABLES[table]["stage"], self.bound[k], up, gid)
        return self._conf[k]

    def game(self, gid) -> dict:
        """The lookups the range and rule classes need, built once per game from the bound partitions."""
        if gid not in self._game:
            g = {"gid": gid}
            sl = st_possessions.poss_slice(self.rows("state_transitions", gid))
            g["slice"], g["pos"] = [r[0] for r in sl], {r[0]: i for i, r in enumerate(sl)}
            order = defaultdict(list)
            for s in self.rows("state_segments", gid):
                order[(s["dimension"], s["dim_key"])].append(s)
            g["next_seg"], g["lineup"], g["lineup_order"] = {}, {}, defaultdict(list)
            for (dim, _), segs in order.items():
                segs.sort(key=lambda s: (s["from_period"], -s["from_gc_ds"], s["from_order"]))
                for a, b in zip(segs, segs[1:]):
                    g["next_seg"][a["segment_id"]] = b
                if dim in st_stints.LINEUP_DIMS:
                    for s in segs:
                        g["lineup"][(st_stints.LINEUP_DIMS[dim], s["opened_by_transition_id"])] = s
                    g["lineup_order"][st_stints.LINEUP_DIMS[dim]] = [s["segment_id"] for s in segs]
            g["ev_stat"], g["ev_pstat"], g["ev_player"], g["ev_scoring"] = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
            for e in self.rows("events", gid):
                if e["side"] not in SIDES:
                    continue
                if e["scoring_play"]:
                    g["ev_scoring"][(e["side"], e["period"])].append(e["event_id"])
                for stat, _, player in st_box.box_credits(e):
                    g["ev_stat"][(e["side"], stat)].append(e["event_id"])
                    if player is not None and stat != "team_tov":
                        g["ev_pstat"][(e["side"], str(player), stat)].append(e["event_id"])
                        if e["event_id"] not in g["ev_player"][(e["side"], str(player))]:
                            g["ev_player"][(e["side"], str(player))].append(e["event_id"])
            g["stints"] = defaultdict(list)
            for s in self.rows("lineup_stints", gid):
                for p in (q for q in s["lineup"].split("|") if q):
                    g["stints"][(s["side"], p)].append(s)
            g["poss_side"] = defaultdict(list)
            for p in self.rows("possessions", gid):
                g["poss_side"][p["side"]].append(p["possession_key"])
            games = self.rows("games", gid)
            g["side_of"] = {games[0]["home_team_id"]: "home", games[0]["away_team_id"]: "away"} if games else {}
            self._game[gid] = g
        return self._game[gid]

    # -- hop 3: the input rows of one row, by the lineage class of its table
    def inputs(self, table, gid, row, column=None) -> list:
        """-> [("raw", pull id, address) | ("row", table, row id[, column]) | ("part", table)]."""
        if table == "pbp_plays" or table in INGEST_TABLES:
            src = self.s.lake.manifest(table, self.bound[(table, gid)])["inputs"][0]["source"]
            addr = row["file_index"] if table == "pbp_plays" else tuple(src.get("address") or ())
            return [("raw", src.get("pull_id"), addr)]
        if table == "events":
            return [("row", "pbp_plays", f"{row['source_play_id']}~{row['occurrence']}")]
        if table == "state_transitions":                       # no row behind an inferred transition: the game row
            return [("row", "events", row["source_event_id"])] if row["source_event_id"] else [("row", "games", gid)]
        if table == "state_segments":
            nxt = self.game(gid)["next_seg"].get(row["segment_id"]) if self.closed else None
            return [("row", "state_transitions", row["opened_by_transition_id"])] + \
                ([("row", "state_transitions", nxt["opened_by_transition_id"])] if nxt else [])
        if table == "game_gate_results":
            return [("part", "events"), ("part", "state_transitions"), ("row", "games", gid)]
        if table in ("possessions", "chances"):
            g = self.game(gid)
            i0, i1 = g["pos"].get(row["start_transition_id"]), g["pos"].get(row["end_transition_id"])
            if i0 is None or i1 is None:
                return []
            return [("row", "state_transitions", t) for t in g["slice"][i0:(i1 + 1 if self.closed else max(i1, i0 + 1))]]
        if table == "lineup_stints":
            g = self.game(gid)
            own = g["lineup"].get((row["side"], row["start_transition_id"]))
            nxt = g["lineup"].get((row["side"], row["end_transition_id"])) if row["end_transition_id"] and self.closed else None
            return [("row", "state_segments", s["segment_id"]) for s in (own, nxt) if s]
        if table in ("team_game_pbp", "player_game_pbp"):
            cols = (column,) if column else (TEAM_COLS if table == "team_game_pbp" else PLAYER_COLS)
            out = []
            for c in cols:
                out += [n for n in self.box_inputs(table, gid, row, c, exists=column is None) if n not in out]
            return out
        raise KeyError(table)

    def box_inputs(self, table, gid, row, column, exists=False) -> list:
        """The rule of the box rows, per column: the events that credit the stat to the row's side (and player), the
        possessions of the side, the stints that hold the player. A count of 0 has no input row: it resolves to the
        partition it was counted over. exists: also the rows that make the row exist (a player with no credit and no
        full second on the floor still has a row)."""
        g, side = self.game(gid), row["side"]
        if table == "team_game_pbp":
            if column in WHOLE_GAME_COLS:
                return [("part", "events")]
            if column == "possessions":
                return [("row", "possessions", k) for k in g["poss_side"].get(side, [])] or [("part", "possessions")]
            evs = g["ev_stat"].get((side, "points" if column == "points_by_period" else column), [])
            return [("row", "events", e) for e in evs] or [("part", "events")]
        p = str(row["player_id"])
        if column == "seconds_played":
            st = [s for s in g["stints"].get((side, p), []) if exists or s["duration_ds"] >= 10]
            return [("row", "lineup_stints", s["stint_key"]) for s in st] or [("part", "lineup_stints")]
        return [("row", "events", e) for e in g["ev_pstat"].get((side, p, column), [])] or [("part", "events")]

    # -- the walk
    def resolve(self, table, gid, rid, column=None) -> Res:
        k = (table, gid, rid, column)
        if k not in self._memo:
            try:
                self._memo[k] = self._resolve(table, gid, rid, column)
            except Unreadable as e:                                              # an input partition is not the file its manifest names
                self._memo[k] = Res(False, e.fail, e.at)
        return self._memo[k]

    def _resolve(self, table, gid, rid, column) -> Res:
        key = self.bound.get((table, gid))
        if key is None:
            return Res(False, "not_bound", table)
        f = self.s.partition(table, key, gid)                                  # hop 1 and hop 2
        if f:
            return Res(False, f, table)
        if not self.confirmed(table, gid):
            return Res(False, "no_run_gave_this_output_from_these_inputs", table)
        row = self.by(table, gid).get(rid)
        if row is None:
            return Res(False, "row_missing", table)
        nodes = self.inputs(table, gid, row, column)                           # hop 3
        if not nodes:
            return Res(False, "no_input_rows", table)
        return self.join(table, gid, row, nodes)

    def join(self, table, gid, row, nodes) -> Res:
        parts = []
        for n in nodes:
            if n[0] == "raw":
                f = self.leaf(table, gid, row, n)
                parts.append(Res(False, f, table) if f else Res(True, None, None, 0, frozenset([n[1]]), frozenset([(n[1], n[2])])))
            elif n[0] == "row":
                parts.append(self.resolve(n[1], gid, n[2], n[3] if len(n) > 3 else None))
            else:
                parts.append(self.partition(n[1], gid))
            if not parts[-1].ok:
                return parts[-1]
        return _join(parts)

    def partition(self, table, gid) -> Res:
        """A partition as an input (class partition, a whole-game column, a count of 0): every row of it. The hop to
        it counts like the hop to one of its rows."""
        k = ("part", table, gid)
        if k not in self._memo:
            parts = [self.resolve(table, gid, rid) for rid in self.by(table, gid)]
            bad = next((r for r in parts if not r.ok), None)
            if bad or not parts:
                self._memo[k] = bad or Res(False, "empty_partition", table)
            else:
                self._memo[k] = Res(True, None, None, max(r.hops for r in parts), frozenset().union(*(r.pulls for r in parts)),
                                    frozenset().union(*(r.leaves for r in parts)))
        return self._memo[k]

    def leaf(self, table, gid, row, node):
        """The last hop: the raw file's bytes hash to its pull row, and the raw row at the address is this row."""
        _, pull_id, addr = node
        f, raw = self.s.raw(pull_id)
        if f:
            return f
        try:
            if table == "pbp_plays":
                r = raw[addr]
                return None if D.content_hash(r) == row["row_sha256"] and str(r["sourceId"]) == row["source_play_id"] else "raw_row"
            return None if any(d == row for d in derive(INGEST_STAGE[table], raw, list(addr), gid)) else "raw_row"
        except (IndexError, KeyError, TypeError):
            return "raw_row"

    def closure(self, nodes, gid, open_partitions=True) -> dict:
        """{table: set of row ids} of everything below a list of input nodes (raw rows under raw_pulls). A partition
        named as a whole is opened row by row, or with open_partitions=False noted as one entry '<table>, whole'."""
        seen, stack = defaultdict(set), list(nodes)
        while stack:
            n = stack.pop()
            if n[0] == "raw":
                seen["raw_pulls"].add((n[1], n[2]))
            elif n[0] == "part" and not open_partitions:
                seen[f"{n[1]}, whole"].add((gid, None))
            elif n[0] == "part":
                stack.extend(("row", n[1], rid) for rid in self.by(n[1], gid) if rid not in seen[n[1]])
            elif (n[2], n[3] if len(n) > 3 else None) not in seen[n[1]]:
                col = n[3] if len(n) > 3 else None
                seen[n[1]].add((n[2], col))
                row = self.by(n[1], gid).get(n[2])
                if row is not None:
                    stack.extend(self.inputs(n[1], gid, row, col))
        return {t: ({rid for rid, _ in ids} if t != "raw_pulls" else ids) for t, ids in seen.items()}




BASE_TABLE = {"possession": ("possessions", "possession_key"), "chance": ("chances", "chance_key"),
              "lineup_stint": ("lineup_stints", "stint_key"), "event": ("events", "event_id")}
_COMPILED = re.compile(r"WITH c AS \(SELECT .*? FROM (?P<view>v_\w+) WHERE (?P<where>.*) GROUP BY [\w, ]+\) SELECT .*")
_PARAM = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
_FOLD_NAME = {"game_minutes": "game_seconds", "minutes": "seconds_played"}


def session_bound(session) -> dict:
    """The snapshot of a query-layer session as the resolver reads it: its bound outputs, and the play rows under them."""
    out = dict(session.bound)
    games = sorted({g for _, g in session.bound})
    out.update(query.bind(session.lake, session.as_of, games, ("pbp_plays",))[0])
    return out


class Values:
    """Served metric values of one session: found again from their log row, taken apart into the grain rows that
    were aggregated and the stored rows behind each column, and resolved from there by ALG-LN-2."""

    def __init__(self, store: Store, session, layer=None, resolver: Resolver | None = None):
        self.s, self.session = store, session
        self.layer = layer or session.layer
        self.c = self.layer.c
        self.r = resolver or Resolver(store, session_bound(session))
        self._answers, self._official = {}, {}
        session.log()

    # -- from a log row back to the answer
    def find(self, log: dict):
        """-> (answer, compiled binding) of a metric_value_log row, or (None, why). The row holds no variant, so the
        variant is the one whose compiled text has the logged binding_hash."""
        if log["snapshot_id"] != self.session.snapshot_id or log["snapshot_id"] not in self.s.lake.snapshots():
            return None, "snapshot_not_open"
        mid, grain = log["metric_id"], log["grain"]
        if mid not in self.c.bindings:
            return None, "not_bound"
        for v in self.c.variants(mid):
            try:
                q = self.c.compile(mid, grain, v)
            except (B.CallError, B.BindingError):
                continue
            if q["binding_hash"] != log["binding_hash"]:
                continue
            ck = (mid, grain, v, log["filters"], log["parameters"], log["as_of_event"])
            if ck not in self._answers:
                ans = self.layer.metric(mid, grain, filters=json.loads(log["filters"]), parameters=json.loads(log["parameters"]),
                                        as_of_event=json.loads(log["as_of_event"]) if log["as_of_event"] else None, variant=v)
                self._answers[ck] = {a["lineage_handle"]: a for a in ans}
            a = self._answers[ck].get(log["lineage_handle"])
            return (a, q) if a is not None else (None, "handle_not_reproduced")
        return None, "binding_text_changed"

    # -- the rows that were aggregated
    def grain_rows(self, a: dict, q: dict) -> tuple:
        """ALG-LN-5 step 4: the binding's inner query without the aggregation. -> (rows of the grain view, the
        components added up again from those rows)."""
        m = _COMPILED.fullmatch(q["sql"])
        if m is None:
            raise B.BindingError("the compiled text is not of the form the lineage of a value reads")
        tree, comps, _ = self.c._resolve(a["metric_id"], a["variant"], q["base"])
        args = {f"f_{c}": None for c in q["filterable"]}
        args.update({f"f_{k}": v for k, v in {**a["keys"], **a["filters"]}.items()})
        args.update({f"p_{k}": v for k, v in a["parameters"].items()})
        cut = {"period": None, "seconds_remaining": None, "before_tip_utc": None, **(a["as_of_event"] or {})}
        args.update({f"a_{k}": v for k, v in cut.items()})
        exprs = "".join(", (" + _PARAM.sub(r"$p_\1", e) + f") AS x_{k}" for k, (agg, e) in sorted(comps.items()) if agg != "count_rows")
        rows = self.session.sql(f"SELECT *{exprs} FROM {m['view']} WHERE {m['where']}", args)
        # a row that lacks a component enters no component (ALG-QL-2 step 5): it was not aggregated
        rows = [r for r in rows if all(r[f"x_{k}"] is not None for k, (agg, _) in comps.items() if agg != "count_rows")]
        again = {}
        for k, (agg, _) in comps.items():
            vals = [r[f"x_{k}"] for r in rows if r.get(f"x_{k}") is not None] if agg != "count_rows" else rows
            again[k] = len(vals) if agg in ("count", "count_rows") else None if not vals else sum(vals) if agg == "sum" else max(vals) if agg == "max" else min(vals)
        return rows, again

    def columns(self, a: dict, q: dict) -> dict:
        """{component: the columns of the grain view its expression names} for the components the value uses."""
        _, comps, _ = self.c._resolve(a["metric_id"], a["variant"], q["base"])
        cols = set(self.c.columns[q["base"]])
        return {k: sorted({w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", e or "") if w in cols}) for k, (agg, e) in comps.items()
                if k in q["value_components"] or k == q["spec"]["n"]}

    # -- one row of a grain view -> the stored rows behind some of its columns (the column lineage of the views)
    def official(self, table, gid, team) -> bool:
        k = (table, gid, team)
        if k not in self._official:
            self._official[k] = any(r["team_id"] == team for r in self.r.rows(table, gid))
        return self._official[k]

    def team_nodes(self, gid, team, opp, col) -> list:
        who, c = (opp, col[4:]) if col.startswith("opp_") and col != "opp_team_id" else (team, col)
        if c == "possessions":
            return [("row", "team_game_pbp", tg_id(gid, who), "possessions")]
        if c in ("points_h1", "points_h2"):
            g = self.r.game(gid)
            evs = g["ev_scoring"].get((g["side_of"].get(who), 1 if c == "points_h1" else 2), [])
            return [("row", "events", e) for e in evs] or [("part", "events")]
        if c in SUM_COLS + ("largest_lead", "game_minutes", "possessions_source"):
            if self.official("team_box", gid, who):
                return [("row", "team_box", str(who))]
            return [("row", "team_game_pbp", tg_id(gid, who), _FOLD_NAME.get(c, c))]
        return [("row", "games", str(gid))]

    def conditions(self, v: dict) -> list:
        """What a grain row rests on besides the rows that give its numbers: the game row (which team is which side)
        and the gate row (the fold's numbers are served only for a game that passed the gate)."""
        gid = v["game_id"]
        return [("row", t, str(gid)) for t in ("games", "game_gate_results") if (t, gid) in self.r.bound]

    def nodes(self, base, v: dict, cols) -> list:
        gid, out = v["game_id"], []
        for c in cols:
            if base == "team_game":
                new = self.team_nodes(gid, v["team_id"], v["opp_team_id"], c)
            elif base == "player_game":
                team = v["team_id"]
                if c in STATS + ("minutes",):
                    if self.official("player_box", gid, team):
                        new = [("row", "player_box", f"{team}:{v['player_id']}")]
                    else:
                        new = [("row", "player_game_pbp", pg_id(gid, team, v["player_id"]), _FOLD_NAME.get(c, c))]
                else:
                    opp = next((t for t in self.r.game(gid)["side_of"] if t != team), None)
                    new = self.team_nodes(gid, team, opp, c[5:] if c.startswith("team_") and c != "team_id" else c)
            elif base == "game":
                new = [("row", "games", str(gid))]
            else:
                table, key = BASE_TABLE[base]
                new = [("row", table, v[key])]
            out += [n for n in new if n not in out]
        return out

    def value_nodes(self, a: dict, q: dict) -> tuple:
        """-> (grain rows, components added up again, [(game id, nodes)] behind the value: the rows that give its
        numbers and the rows it is conditioned on)."""
        rows, again = self.grain_rows(a, q)
        cols = sorted({c for cs in self.columns(a, q).values() for c in cs})
        return rows, again, [(v["game_id"], self.nodes(q["base"], v, cols) + self.conditions(v)) for v in rows]

    def resolve(self, log: dict) -> Res:
        """metric_value_log (class rule): the value is found again, its components add up from the selected grain
        rows, and every stored row behind those rows resolves."""
        a, q = self.find(log)
        if a is None:
            return Res(False, q, "metric_value_log")
        if a["value"] != log["value"] and not (a["value"] is None and log["value"] is None):
            return Res(False, "value_differs_from_the_log", "metric_value_log")
        if not a.get("components"):                                             # no_data, not_bound: nothing was aggregated
            return Res(False, "no_input_rows", "metric_value_log")
        rows, again, per_game = self.value_nodes(a, q)
        if any(not same(again.get(k), v) for k, v in a["components"].items()):
            return Res(False, "components_do_not_add_up_from_the_rows", "metric_value_log")
        parts = []
        for gid, nodes in per_game:
            for n in nodes:
                parts.append(self.r.resolve(n[1], gid, n[2], n[3] if len(n) > 3 else None) if n[0] == "row" else self.r.partition(n[1], gid))
                if not parts[-1].ok:
                    return parts[-1]
        return _join(parts)


def same(a, b, tol=1e-9) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def trace_answer(values: Values, a: dict) -> dict:
    """The tree behind one answer of the entry point: binding, snapshot, components, the grain rows that were
    aggregated, the stored rows behind each component, the rows below those down to raw row addresses. Private: it
    holds ids. public_trace() makes the copy for the repo."""
    c, res = values.c, values.r
    q = c.compile(a["metric_id"], a["grain"], a["variant"])
    rows, again, _ = values.value_nodes(a, q)
    cols = values.columns(a, q)
    per, total = {}, defaultdict(set)
    for name, cs in sorted(cols.items()):
        seen = defaultdict(set)
        for v in rows:
            for t, ids in res.closure(values.nodes(q["base"], v, cs), v["game_id"], open_partitions=False).items():
                seen[t] |= {(v["game_id"], i) for i in ids}
        for t, ids in seen.items():
            total[t] |= ids
        per[name] = {"columns": cs, "value": a["components"].get(name), "added_up_again_from_the_rows": again.get(name),
                     "n_by_table": {t: len(i) for t, i in sorted(seen.items())}, "raw": sorted(seen.get("raw_pulls", ()), key=str)}
    def walk(nodes_of):
        return _join([res.resolve(n[1], v["game_id"], n[2], n[3] if len(n) > 3 else None) if n[0] == "row" else res.partition(n[1], v["game_id"])
                      for v in rows for n in nodes_of(v)])

    all_cols = sorted({c for cs in cols.values() for c in cs})
    numbers, joined = walk(lambda v: values.nodes(q["base"], v, all_cols)), walk(lambda v: values.nodes(q["base"], v, all_cols) + values.conditions(v))
    lake = values.s.lake
    snap = []
    for t in sorted(total):
        for gid in sorted({g for g, _ in total[t]}):
            if t in parquet.TABLES and (t, gid) in res.bound:
                man = lake.manifest(t, res.bound[(t, gid)])
                snap.append({"table": t, "game_id": gid, "output_key": res.bound[(t, gid)], "code_version": man["code_version"],
                             "config_hash": man["config_hash"], "known_from_utc": lake.pointer_lines(t, gid)[-1]["known_from_utc"]})
    return {"metric_id": a["metric_id"], "grain": a["grain"], "variant": a["variant"], "keys": a["keys"], "value": a["value"], "n": a["n"],
            "unit": a["unit"], "status": a["status"], "box_source": a.get("box_source"), "lineage_handle": a["lineage_handle"],
            "binding": {"registry_name": c.bindings[a["metric_id"]]["name"], "formula": c.reg.by_id[a["metric_id"]]["formula"], "sql": q["sql"],
                        "binding_hash": q["binding_hash"], "parameters": a["parameters"], "view": q["view"]},
            "snapshot_id": a["snapshot_id"], "snapshot": snap, "grain_rows": len(rows), "components": per,
            "n_by_table": {t: len(i) for t, i in sorted(total.items())}, "raw": sorted(total.get("raw_pulls", ()), key=str),
            "resolved": joined.ok, "failed_hop": joined.fail, "hops": numbers.hops if numbers.ok else None,
            "hops_with_conditions": joined.hops if joined.ok else None, "conditions": sorted({n[1] for v in rows for n in values.conditions(v)})}


def trace(handle: str, lake: Lake | None = None) -> dict:
    """lineage.trace(handle): the tree behind one served value, found by its lineage handle in metric_value_log.
    The session of the value is opened again from the snapshot row, so the trace reads exactly what the value read,
    whatever the pointers say today. Private: the result holds ids."""
    lake = lake if lake is not None else Lake()
    log = next((r for r in reversed(lake.cat("metric_value_log")) if r["lineage_handle"] == handle), None)
    if log is None:
        raise LookupError("no served value carries this lineage handle")
    session = query.Session.from_snapshot(lake, log["snapshot_id"])
    values = Values(Store(lake), session)
    a, q = values.find(log)
    if a is None:
        raise LookupError(f"the value behind the handle cannot be found again: {q}")
    return trace_answer(values, a)


# ============================================================================== verify and flag (ALG-LN-4)
def verify(lake: Lake) -> dict:
    """Every stored file against the hash its catalogue row names: a partition against its manifest, a raw body
    against its pull row. -> {files, mismatches: [path below the root]}. A file that does not open is a mismatch."""
    bad, n = [], 0
    for p in lake.partitions():
        table, key, gid = paths.part_of(lake.root, p)
        man = lake.manifest(table, key)
        n += 1
        if man is None or man["game_id"] != gid or D.file_sha256(p) != man["file_sha256"]:
            bad.append(str(p.relative_to(lake.root)))
    for pull in lake.cat("raw_pulls"):
        n += 1
        try:
            ok = D.sha256_hex(gzip.decompress((lake.root / pull["body_path"]).read_bytes())) == pull["sha256"]
        except (OSError, EOFError, ValueError, zlib.error):
            ok = False
        if not ok:
            bad.append(pull["body_path"])
    return {"files": n, "mismatches": sorted(bad)}


def affected(lake: Lake, start) -> set:
    """{(table, output key, game id)} of every partition that rests on a raw pull (start = its pull id) or on a
    partition (start = (table, output key)), through the inputs the manifests name. What to flag when a file is bad."""
    edges = defaultdict(set)
    parts = {}
    for p in lake.partitions():
        table, key, gid = paths.part_of(lake.root, p)
        man = lake.manifest(table, key)
        if man is None:
            continue
        parts[(table, key)] = (table, key, gid)
        for i in man["inputs"]:
            src = i.get("source") or {}
            if src.get("pull_id"):
                edges[src["pull_id"]].add((table, key))
            elif src.get("output_key"):
                edges[(src["table"], src["output_key"])].add((table, key))
    seen, stack = set(), [start if isinstance(start, str) else tuple(start)]
    while stack:
        for nxt in edges.get(stack.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return {parts[k] for k in seen}
