"""Item 4 of the data-platform pack (play-by-play corrections, R-SY-20, R-SY-12, R-SY-15): the reference prototype.

Usage:
  python tools/specgen/platform/pbp_versions.py --run                 # every held game x 8 kinds x 3 trials (+ controls);
                                                                      # private lakes + results/platform_test/pbp_versions.json
  python tools/specgen/platform/pbp_versions.py --run --codes P01,P02 --kinds clock_move   # a part; prints, writes no result file
  python tools/specgen/platform/pbp_versions.py --check               # run again and compare with the results file (timing left out)

What it proves (config/data_platform.yaml, block pbp_versions):
  ALG-PV-1  a pull is stored before parsing; a version is the hash of the canonical rows in file order; the same
            file twice is two pulls, one version, no new partition;
  ALG-PV-2  the diff of two versions on the source's own play id: added, removed, changed field by field, moved,
            re-keyed; every changed field has a class; the earliest changed instant;
  ALG-PV-3  the dimensions a diff may touch (an upper bound), checked against what did change;
  ALG-PV-4  the game is folded again whole; each later stage runs only when a slice it declares changed; the change
            set lists insert, retract, change and renumber by row identity;
  ALG-PV-5  metric values are scored again only for the keys a change set names; the rest is proven untouched;
  ALG-PV-6  eight kinds of synthetic correction, repeatable by game code, kind and trial number;
  ALG-PV-7  the four checks: (a) incremental = clean full build, file for file; (b) reach; (c) the old version is
            unchanged and readable; (d) the changed rows resolve to the new pull;
  ALG-PV-8  reading as known at a time.

The pipeline here is the smallest one that makes those checks real: raw pull -> pbp_plays -> events -> state fold
(the K09 harness through the adapter of fold_all.py) -> possessions and chances -> lineup stints -> box rows -> metric
values. The runner is a small copy of ALG-LN-1 (slice hashes, output keys, manifests, pointer log, run records).
The stages possessions_chances, lineup_stints and box_from_pbp and the metric bindings are minimal derivations written
in this file, because the files of items 2 and 3 did not exist when this ran; they follow the stage graph of the pack
and are replaced by those items' code.

Evidence code of the build freeze: nothing here is production code and nothing is imported by src/.
Row-level outputs go to the private scratch only; the repo gets counts, shares and game codes.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import random
import re
import shutil
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "state"))

import dplib as D  # noqa: E402
import fold_all as F  # noqa: E402  (item 1: the adapter around the K09 harness)
import k09_fold as K  # noqa: E402  (evidence harness of K09; deleted when production starts)

LABEL = "ev-pbp_versions"
PASS, SOURCE, ENDPOINT = F.PASS, F.SOURCE, "plays_game"
RESULT_NAME = "pbp_versions"
SCHEMA_VERSION = "0.1.0"
SIDES = ("home", "away")
CLASS_ORDER = ("cosmetic", "timing", "attribution", "structural")
FOLD_CLASSES = ("attribution", "structural")          # the classes a stage below the parse reads
GATE_PASS = ("ok", "ok_with_gaps")
KINDS = ("two_to_three", "remove_made_shot", "insert_turnover", "recredit_rebound", "insert_substitution",
         "clock_move", "swap_in_second", "foul_changes_team")
CONTROL = "cosmetic_only"                              # one control trial per game: a change no stage reads
FG_TYPES = K.FG_TYPES
REBOUNDS = ("Offensive Rebound", "Defensive Rebound")
TIME_FMT = "%Y-%m-%dT%H:%M:%S.%fZ"
ME = "tools/specgen/platform/pbp_versions.py"
FOLD_CODE = (ME, "tools/specgen/platform/fold_all.py", "tools/state/k09_fold.py", "tools/specgen/platform/dplib.py")
# Every stage names fold_all.py: the pass name in every partition path is defined there. Found by the code-reach
# check of item 3 (lineage.code_audit), which follows the names a stage's functions use.
OWN_CODE = (ME, "tools/specgen/platform/fold_all.py", "tools/specgen/platform/dplib.py")
PACK_PATH = "config/data_platform.yaml"

_C = {}


# ------------------------------------------------------------------------------------------------- params, paths
def params(pack=None) -> dict:
    """The params of the pack this prototype reads, by name (never a number written in this file)."""
    if "params" not in _C or pack is not None:
        allp = D.params(pack or D.load_pack())
        names = ("field_classes", "predicted_dimensions", "ordinal_dimensions", "rekey_clock_tol_s", "clock_move_s",
                 "synthetic_trials_per_game_kind", "synthetic_seed", "repull_offsets_days", "control_trials_per_game")
        _C["params"] = {n: allp[n]["value"] for n in names if n in allp}
    return _C["params"]


def scratch() -> Path:
    """Private scratch of this prototype (dplib.scratch_dir refuses the hyphen of the label; same guard used)."""
    d = D.ensure_private(D.private_root() / "work" / D.SCRATCH_DATE / LABEL)
    d.mkdir(parents=True, exist_ok=True)
    return d


def utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(TIME_FMT)


def utc_plus(stamp: str, days: float = 0, seconds: float = 0) -> str:
    return utc(datetime.strptime(stamp, TIME_FMT).replace(tzinfo=timezone.utc) + timedelta(days=days, seconds=seconds))


# ------------------------------------------------------------------------------- field classes (params.field_classes)
class FieldClasses:
    """Class of every leaf field of a play row: cosmetic, timing, attribution or structural.

    A path is written with [] for a list position. A container that is empty or null (participants = [], shotInfo =
    null) takes the highest class of the listed fields below it. A field the list does not know is `unclassified`:
    it is counted, and treated as structural so that nothing is ever silently skipped."""

    def __init__(self, value=None):
        value = value or params()["field_classes"]
        self.map = {path: cls for cls, paths in value.items() for path in paths}
        self.cache = {}

    @staticmethod
    def norm(path: str) -> str:
        return re.sub(r"\[\d+\]", "[]", path)

    def of(self, path: str) -> str:
        c = self.cache.get(path)
        if c is None:
            n = self.norm(path)
            c = self.map.get(n)
            if c is None:
                kids = [v for k, v in self.map.items() if k.startswith(n + ".") or k.startswith(n + "[")]
                c = max(kids, key=CLASS_ORDER.index) if kids else "unclassified"
            self.cache[path] = c
        return c

    def in_fold(self, path: str) -> bool:
        return self.of(path) not in ("cosmetic", "timing")


def leaves(obj, path=""):
    """(dotted path, value) of every leaf of a play row; a list of objects is walked element by element in order."""
    if isinstance(obj, dict) and obj:
        for k, v in obj.items():
            yield from leaves(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list) and obj:
        for i, v in enumerate(obj):
            yield from leaves(v, f"{path}[{i}]")
    else:
        yield path, obj


def fold_input(row: dict, fc: FieldClasses) -> dict:
    """The part of a play row a stage below the parse may read: its structural and attribution leaves."""
    return {p: v for p, v in leaves(row) if fc.in_fold(p)}


def pos(period, seconds_remaining) -> tuple:
    """Position on the game-time axis, comparable: (period, -deciseconds remaining). Smaller is earlier."""
    return (int(period), -int(seconds_remaining) * 10)


# ------------------------------------------------------------------------------------- ALG-PV-1: version of a pull
def parse_pull(game_id: str, rows: list, fc: FieldClasses | None = None) -> tuple:
    """Play rows of one pull, in file order -> (the pbp_versions row without its catalogue fields, the pbp_plays rows)."""
    fc = fc or FieldClasses()
    seen, inst, plays = Counter(), Counter(), []
    unclassified = set()
    for i, r in enumerate(rows):
        spid = str(r["sourceId"])
        k = (r["period"], r["secondsRemaining"])
        for p, _ in leaves(r):
            if fc.of(p) == "unclassified":
                unclassified.add(fc.norm(p))
        plays.append({"source": SOURCE, "game_id": game_id, "pbp_version_id": None, "file_index": i, "source_play_id": spid,
                      "occurrence": seen[spid], "period": r["period"], "seconds_remaining": r["secondsRemaining"],
                      "source_order_index": inst[k], "row_sha256": D.content_hash(r),
                      "fold_input_sha256": D.content_hash(fold_input(r, fc)), "body": D.canonical_json(r).decode("utf-8")})
        seen[spid] += 1
        inst[k] += 1
    plays_sha = D.content_hash(rows)
    vid = D.det_id("pv", SOURCE, game_id, plays_sha)
    for p in plays:
        p["pbp_version_id"] = vid
    keys = [pos(r["period"], r["secondsRemaining"]) for r in rows]
    version = {"source": SOURCE, "game_id": game_id, "pbp_version_id": vid, "plays_sha256": plays_sha,
               "fold_input_sha256": version_fold_input(plays), "n_plays": len(rows),
               "n_duplicate_source_ids": sum(1 for p in plays if p["occurrence"] > 0),
               "n_rows_out_of_clock_order": sum(1 for a, b in zip(keys, keys[1:]) if a > b),
               "unclassified_fields": sorted(unclassified),
               "canonical_rule": "sha256 of the canonical JSON (cross_item.hash) of the play rows in file order"}
    return version, plays


def version_fold_input(plays: list) -> str:
    """fold_input_sha256 of a version: the hash of the list of its rows' fold_input_sha256, in file order.
    Computable from the stored pbp_plays columns alone, so it is the input key of the first stage below the parse."""
    return D.content_hash([p["fold_input_sha256"] for p in sorted(plays, key=lambda p: p["file_index"])])


# --------------------------------------------------------------------------------------- ALG-PV-2: diff of two versions
def _keyed(rows: list) -> dict:
    seen, out = Counter(), {}
    for i, r in enumerate(rows):
        spid = str(r["sourceId"])
        out[(spid, seen[spid])] = (i, r)
        seen[spid] += 1
    return out


def _signature(r: dict) -> tuple:
    return (r["period"], r["playType"], r.get("isHomeTeam"), tuple(sorted(str(p.get("id")) for p in r.get("participants") or [])),
            r.get("scoreValue"))


def diff_versions(old_rows: list, new_rows: list, fc: FieldClasses | None = None, rekey_tol_s=None) -> tuple:
    """-> (pbp_diffs rows without the ids of the catalogue, summary). Both inputs are play rows in file order."""
    fc = fc or FieldClasses()
    tol = params()["rekey_clock_tol_s"] if rekey_tol_s is None else rekey_tol_s
    A, B = _keyed(old_rows), _keyed(new_rows)
    added = [k for k in B if k not in A]
    removed = [k for k in A if k not in B]
    # second pass: a removed and an added row that are the same play under a new id
    rekeyed = []
    for ka in list(removed):
        ra = A[ka][1]
        cand = [kb for kb in added if _signature(B[kb][1]) == _signature(ra)
                and abs(B[kb][1]["secondsRemaining"] - ra["secondsRemaining"]) <= tol]
        if len(cand) != 1:
            continue
        rb = B[cand[0]][1]
        back = [k for k in removed if _signature(A[k][1]) == _signature(rb) and abs(A[k][1]["secondsRemaining"] - rb["secondsRemaining"]) <= tol]
        if len(back) == 1:
            rekeyed.append((ka, cand[0]))
    for ka, kb in rekeyed:
        removed.remove(ka)
        added.remove(kb)
    out, touched = [], []                       # touched: (kind, class, old pos, new pos)

    def emit(kind, key, field, cls, old, new, ra, rb):
        out.append({"source_play_id": key[0], "occurrence": key[1], "change_kind": kind, "field": field, "field_class": cls,
                    "old_value": None if old is _MISSING else D.canonical_json(old).decode("utf-8"),
                    "new_value": None if new is _MISSING else D.canonical_json(new).decode("utf-8"),
                    "period_old": ra["period"] if ra else None, "seconds_remaining_old": ra["secondsRemaining"] if ra else None,
                    "period_new": rb["period"] if rb else None, "seconds_remaining_new": rb["secondsRemaining"] if rb else None})
        touched.append((kind, cls, pos(ra["period"], ra["secondsRemaining"]) if ra else None,
                        pos(rb["period"], rb["secondsRemaining"]) if rb else None))

    for k in added:
        emit("added", k, None, "structural", _MISSING, _MISSING, None, B[k][1])
    for k in removed:
        emit("removed", k, None, "structural", _MISSING, _MISSING, A[k][1], None)
    pairs = [(k, k) for k in A if k in B] + rekeyed
    changed_fields = defaultdict(set)             # play key -> normalised paths that differ
    fields_by_class = defaultdict(set)
    for ka, kb in pairs:
        ra, rb = A[ka][1], B[kb][1]
        if ka != kb:
            emit("rekeyed", kb, "sourceId", "structural", ra["sourceId"], rb["sourceId"], ra, rb)
        if ra == rb:
            continue
        la, lb = dict(leaves(ra)), dict(leaves(rb))
        for path in sorted(set(la) | set(lb)):
            va, vb = la.get(path, _MISSING), lb.get(path, _MISSING)
            if path == "sourceId" and ka != kb:
                continue
            if va is _MISSING or vb is _MISSING or D.canonical_json(va) != D.canonical_json(vb):
                cls = fc.of(path)
                emit("changed", kb, path, cls, va, vb, ra, rb)
                changed_fields[kb].add(fc.norm(path))
                fields_by_class[cls].add(fc.norm(path))
    # moved: same second in both versions, another rank among the rows of that second that are in both versions
    def ranks(keyed, partner):
        groups = defaultdict(list)
        for k, (i, r) in sorted(keyed.items(), key=lambda kv: kv[1][0]):
            if k in partner and (partner[k][1]["period"], partner[k][1]["secondsRemaining"]) == (r["period"], r["secondsRemaining"]):
                groups[(r["period"], r["secondsRemaining"])].append(k)
        return {k: n for g in groups.values() for n, k in enumerate(g)}

    same_key = {k: A[k] for k in A if k in B}
    ra_rank, rb_rank = ranks({k: A[k] for k in same_key}, B), ranks({k: B[k] for k in same_key}, A)
    moved = [k for k in same_key if k in ra_rank and ra_rank[k] != rb_rank.get(k)]
    for k in moved:
        emit("moved", k, "source_order_index", "structural", ra_rank[k], rb_rank[k], A[k][1], B[k][1])
    fold_pos = [p for kind, cls, pa, pb in touched if cls not in ("cosmetic", "timing") for p in (pa, pb) if p is not None]
    classes = [cls if cls in CLASS_ORDER else "structural" for _, cls, _, _ in touched]
    summary = {"n_added": len(added), "n_removed": len(removed), "n_changed": len(changed_fields), "n_moved": len(moved),
               "n_rekeyed": len(rekeyed), "n_rows": len(out),
               "change_class": max(classes, key=CLASS_ORDER.index) if classes else None,
               "earliest": min(fold_pos) if fold_pos else None, "latest": max(fold_pos) if fold_pos else None,
               "fields": {c: sorted(v) for c, v in sorted(fields_by_class.items())},
               "added": sorted(k[0] for k in added), "removed": sorted(k[0] for k in removed), "moved": sorted(k[0] for k in moved),
               "changed": {k[0] + (f"~{k[1]}" if k[1] else ""): sorted(v) for k, v in sorted(changed_fields.items())}}
    return out, summary


_MISSING = object()


# ---------------------------------------------------------------------- ALG-PV-3: what a diff may touch (upper bound)
def predicted_dimensions(summary: dict, all_dims) -> set:
    """Upper bound on the state dimensions a diff can move (params.predicted_dimensions)."""
    groups = params()["predicted_dimensions"]
    if summary["n_added"] or summary["n_removed"] or summary["n_moved"] or summary["n_rekeyed"]:
        return set(all_dims)
    changed = {f for c, fs in summary["fields"].items() if c not in ("cosmetic", "timing") for f in fs}
    out = set()
    for g in groups.values():
        if changed & set(g["fields"]):
            if g["dimensions"] == "all":
                return set(all_dims)
            if g["dimensions"] != "none":
                out |= set(g["dimensions"])
    listed = {f for g in groups.values() for f in g["fields"]}
    return set(all_dims) if changed - listed else out


def all_dimensions() -> set:
    """Every dimension the play-by-play fold writes (the harness list, and flow_state which it always writes)."""
    F.harness()
    return set(K.PBP_DIMS) | {"flow_state"}


# ----------------------------------------------------------------------------------------------------------- lake
TABLES = {
    "pbp_plays": {"stage": "pbp_parse", "order": lambda r: r["file_index"], "json": ()},
    "pbp_diffs": {"stage": "pbp_diff", "order": None, "json": (),
                  "schema": [("diff_id", "s"), ("game_id", "s"), ("from_pbp_version_id", "s"), ("to_pbp_version_id", "s"),
                             ("source_play_id", "s"), ("occurrence", "i"), ("change_kind", "s"), ("field", "s"), ("field_class", "s"),
                             ("old_value", "s"), ("new_value", "s"), ("period_old", "i"), ("seconds_remaining_old", "i"),
                             ("period_new", "i"), ("seconds_remaining_new", "i")]},
    "events": {"stage": "events_from_pbp", "order": lambda r: (r["period"], -r["seconds_remaining"], r["source_order_index"]),
               "json": ("participant_ids", "shot", "floor_home", "floor_away"), "id": "event_id",
               "ordinals": ("order_index", "source_order_index")},
    "state_transitions": {"stage": "state_fold", "order": lambda r: (r["period"], -r["game_clock_ds"], r["order_index"]),
                          "json": ("changes", "player_ids"), "id": "transition_id", "ordinals": ("order_index",)},
    "state_segments": {"stage": "state_fold", "order": lambda r: r["segment_id"], "json": (), "id": "segment_id",
                       "ordinals": ("from_order", "to_order")},
    "possessions": {"stage": "possessions_chances", "order": lambda r: r["possession_key"], "json": (), "id": "possession_key",
                    "ordinals": ("possession_id",)},
    "chances": {"stage": "possessions_chances", "order": lambda r: r["chance_key"], "json": (), "id": "chance_key",
                "ordinals": ("chance_id",)},
    "lineup_stints": {"stage": "lineup_stints", "order": lambda r: r["stint_key"], "json": (), "id": "stint_key",
                      "ordinals": ("stint_num",)},
    "team_game_pbp": {"stage": "box_from_pbp", "order": lambda r: r["row_id"], "json": ("points_by_period",), "id": "row_id",
                      "ordinals": ()},
    "player_game_pbp": {"stage": "box_from_pbp", "order": lambda r: r["row_id"], "json": (), "id": "row_id", "ordinals": ()},
    "change_sets": {"stage": "change_sets", "order": None, "json": (),
                    "schema": [("change_set_id", "s"), ("table_name", "s"), ("game_id", "s"), ("pass", "s"), ("from_output_key", "s"),
                               ("to_output_key", "s"), ("row_id", "s"), ("op", "s"), ("old_row_hash", "s"), ("new_row_hash", "s"),
                               ("dimension", "s"), ("period", "i"), ("game_clock_ds", "i"), ("before_earliest_change", "b")]},
    "stat_corrections": {"stage": "change_sets", "order": None, "json": (),
                         "schema": [("stat_correction_id", "s"), ("metric_id", "s"), ("grain", "s"), ("game_id", "s"), ("team_id", "i"),
                                    ("player_id", "i"), ("old_value", "f"), ("new_value", "f"), ("old_n", "f"), ("new_n", "f"),
                                    ("from_snapshot_id", "s"), ("to_snapshot_id", "s"), ("cause_diff_id", "s")]},      # was_published: view v_stat_correction
}
DERIVED = ("events", "state_transitions", "state_segments", "possessions", "chances", "lineup_stints", "team_game_pbp", "player_game_pbp")
CONTENT = ("pbp_plays",) + DERIVED                    # the tables check (a) compares file for file
LONGEST_ROW_CHAIN = 6     # hops (rule X-18) of the longest row chain of this pipeline: player box row, stint, segment, transition, event, play row, pull


class Lake:
    """One lake in the layout of cross_item.layout. Content partitions hold nothing of a run (rule X-1); the
    catalogue (raw manifest, version tables, pointers, run records) holds every time and run id."""

    def __init__(self, root):
        self.root = D.ensure_private(root)

    # -- raw store and catalogue (append-only JSON lines) ---------------------------------------------------------
    def _jsonl(self, name) -> Path:
        return self.root / "catalog" / f"{name}.jsonl"

    def cat(self, name) -> list:
        p = self._jsonl(name)
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line] if p.exists() else []

    def cat_append(self, name, row) -> None:
        p = self._jsonl(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")

    def store_raw(self, game_id, body, fetched_at_utc, headers, http_status, request_key, schedule_slot) -> dict:
        """ALG-PV-1 step 1: the response is stored before it is parsed. -> the raw_pulls row.
        body = None is a "not modified" answer: the pull is stored without a body (R-SY-12, exceptions)."""
        sha = D.sha256_hex(body) if body is not None else None
        rel = None
        if body is not None:
            day = fetched_at_utc[:10].split("-")
            name = f"{re.sub(r'[-:.]', '', fetched_at_utc)}_{sha[:12]}.json.gz"
            rel = Path("raw") / SOURCE / ENDPOINT / day[0] / day[1] / day[2] / name
            if not (self.root / rel).exists():
                D.atomic_write(self.root / rel, gzip.compress(body, mtime=0))
        row = {"pull_id": D.det_id("pl", SOURCE, ENDPOINT, request_key, fetched_at_utc, sha), "source": SOURCE, "endpoint": ENDPOINT,
               "game_id": game_id, "request_key": request_key, "fetched_at_utc": fetched_at_utc, "schedule_slot": schedule_slot,
               "http_status": http_status, "sha256": sha, "body_path": str(rel) if rel else None, "bytes": len(body) if body is not None else 0,
               "etag": (headers or {}).get("etag"), "headers": headers, "has_headers": headers is not None}
        self.cat_append("raw_pulls", row)
        return row

    def raw_body(self, pull: dict) -> bytes:
        return gzip.decompress((self.root / pull["body_path"]).read_bytes())

    def raw_ok(self) -> bool:
        """Every stored body still hashes to the sha256 its pull row carries (the last hop of ALG-LN-2)."""
        return all(D.sha256_hex(self.raw_body(p)) == p["sha256"] for p in self.cat("raw_pulls") if p["body_path"])

    # -- content partitions -----------------------------------------------------------------------------------------
    def key_dir(self, table, key) -> Path:
        return self.root / "processed" / table / f"stage={TABLES[table]['stage']}" / f"key={key}"

    def part_path(self, table, key, game_id) -> Path:
        return self.key_dir(table, key) / f"game_id={game_id}" / f"pass={PASS}" / "part-0.parquet"

    def manifest(self, table, key):
        p = self.key_dir(table, key) / "_manifest.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def write_partition(self, table, key, game_id, rows, cv, cf, inputs, run_id, counts=None) -> list:
        """One file, one row group, rows in the table's order, nothing of the run inside. -> the rows as stored."""
        import pyarrow as pa
        import pyarrow.parquet as pq

        spec = TABLES[table]
        rows = sorted(rows, key=spec["order"]) if spec["order"] else list(rows)
        ids = [r[spec["id"]] for r in rows] if spec.get("id") else []
        assert len(ids) == len(set(ids)), f"{table}: row ids collide"
        flat = [{k: (D.canonical_json(v).decode("utf-8") if k in spec["json"] and v is not None else v) for k, v in r.items()} for r in rows]
        content = D.content_hash(flat)
        meta = {"schema_version": SCHEMA_VERSION, "output_key": key, "content_hash": content, "config_hash": cf, "code_version": cv}
        if spec.get("schema"):
            types = {"s": pa.string(), "i": pa.int64(), "f": pa.float64(), "b": pa.bool_()}
            tbl = pa.Table.from_pylist(flat, schema=pa.schema([(n, types[t]) for n, t in spec["schema"]]))
        else:
            tbl = pa.Table.from_pylist(flat)
        path = D.ensure_private(self.part_path(table, key, game_id))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(".part-0.parquet.tmp")
        pq.write_table(tbl.replace_schema_metadata(meta), tmp, row_group_size=max(1, len(flat)), compression="zstd")
        tmp.replace(path)
        back = pq.read_table(path).to_pylist()
        assert back == flat, f"{table}: the stored rows do not read back as written"
        man = {"table_name": table, "output_key": key, "stage": spec["stage"], "game_id": game_id, "pass": PASS, "code_version": cv,
               "config_hash": cf, "inputs": inputs, "n_rows": len(flat), "bytes": path.stat().st_size, "content_hash": content,
               "file_sha256": D.file_sha256(path), "schema_version": SCHEMA_VERSION, "first_run_id": run_id,
               "created_utc": D.utc_now_iso(), "counts": counts or {}}
        D.atomic_write(self.key_dir(table, key) / "_manifest.json", (json.dumps(man, indent=1, sort_keys=True) + "\n").encode("utf-8"))
        return self._decode(table, back)

    def _decode(self, table, flat) -> list:
        cols = TABLES[table]["json"]
        return [{k: (json.loads(v) if k in cols and v is not None else v) for k, v in r.items()} for r in flat] if cols else flat

    def read_partition(self, table, key, game_id) -> list:
        import pyarrow.parquet as pq

        return self._decode(table, pq.read_table(self.part_path(table, key, game_id)).to_pylist())

    def partitions(self, tables=None) -> list:
        return sorted(p for p in self.root.glob("processed/*/stage=*/key=*/game_id=*/pass=*/part-0.parquet")
                      if tables is None or p.relative_to(self.root).parts[1] in tables)

    # -- pointer log and run records ----------------------------------------------------------------------------------
    def pointer_lines(self, table, game_id) -> list:
        p = self.root / "catalog" / "current_pointers" / table / f"game_id={game_id}" / f"pass={PASS}.jsonl"
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line] if p.exists() else []

    def set_pointer(self, table, game_id, key, known_from_utc, reason, run_id) -> bool:
        """Append a pointer line when the key is not the current one. The log is never rewritten (rule X-3)."""
        lines = self.pointer_lines(table, game_id)
        cur = lines[-1]["output_key"] if lines else None
        if cur == key:
            return False
        p = self.root / "catalog" / "current_pointers" / table / f"game_id={game_id}" / f"pass={PASS}.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"table_name": table, "game_id": game_id, "pass": PASS, "output_key": key, "supersedes_output_key": cur,
                                 "set_at_utc": D.utc_now_iso(), "known_from_utc": known_from_utc, "reason": reason,
                                 "set_by_run_id": run_id}, sort_keys=True) + "\n")
        return True

    def write_run(self, doc: dict) -> None:
        day = doc["started_utc"][:10]
        D.atomic_write(self.root / "catalog" / "stage_runs" / day / f"{doc['run_id']}.json",
                       (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode("utf-8"))

    def files(self) -> dict:
        """{relative path: sha256} of every raw file and content partition (what must never change)."""
        out = {}
        for p in sorted(self.root.glob("raw/**/*.json.gz")) + self.partitions():
            out[str(p.relative_to(self.root))] = D.file_sha256(p)
        return out


# ------------------------------------------------------------------------------------------ stages (ALG-LN-1, small)
def stage_versions(stage_id: str, stages=None) -> tuple:
    """(code version, config hash) of a stage from its declared files and config keys. Read once per process.
    stages: another stage table than STAGES (hook for item 2, which runs the same runner over its own stages)."""
    st = (stages or STAGES)[stage_id]
    ck = ("ver", stage_id, tuple(st["code"]), repr(st["config"]))
    if ck not in _C:
        _C[ck] = (D.code_version(st["code"]), D.config_hash(st["config"]))
    return _C[ck]


class Ctx:
    """The partitions one pipeline run is bound to: rows and output key per table, for one game."""

    def __init__(self, lake: Lake, game: dict):
        self.lake, self.game, self.rows, self.keys = lake, game, {}, {}

    def src(self, table) -> dict:
        return {"table": table, "output_key": self.keys[table]}


def _ordered_hash(rows: list) -> str:
    """Hash of a slice whose order is content (a list of projected rows in their own order)."""
    return D.content_hash(rows)


def harness_row(e: dict) -> dict:
    """An events row as the play row the adapter of item 1 expects. Sides are the only labels (no team name)."""
    side = e["side"]
    return {"sourceId": e["source_play_id"] + (f"~{e['occurrence']}" if e["occurrence"] else ""), "period": e["period"],
            "secondsRemaining": e["seconds_remaining"], "playType": e["play_type"], "isHomeTeam": {"home": True, "away": False}.get(side),
            "team": side if side in SIDES else None, "homeScore": e["home_score"], "awayScore": e["away_score"],
            "scoringPlay": e["scoring_play"], "shootingPlay": e["shooting_play"], "scoreValue": e["score_value"], "playText": e["play_text"],
            "participants": [{"id": i} for i in e["participant_ids"]],
            "onFloor": [{"id": i, "team": "home"} for i in e["floor_home"]] + [{"id": i, "team": "away"} for i in e["floor_away"]]
            + [{"id": None, "team": "?"}] * e["floor_unknown"]}


def canonical_events(events: list) -> list:
    return sorted(events, key=lambda e: (e["period"], -e["seconds_remaining"], e["source_order_index"]))


# -- stage events_from_pbp
def in_events(ctx):
    return [("pbp_plays", version_fold_input(ctx.rows["pbp_plays"]), ctx.src("pbp_plays")),
            ("games", D.content_hash({"game_id": ctx.game["game_id"]}), {"table": "games"})]


def st_events(ctx):
    """pbp_plays -> events: one row per play, sides from the pull's own label map (ALG-TN-2), ORD-03 order inside the
    instant. Rows are put in (period, clock) order first, so the file order is content only inside one instant."""
    gid = ctx.game["game_id"]
    plays = sorted(ctx.rows["pbp_plays"], key=lambda p: p["file_index"])
    raw = [json.loads(p["body"]) for p in plays]
    lmap, _ = F.label_map(raw)
    order = sorted(range(len(raw)), key=lambda i: pos(raw[i]["period"], raw[i]["secondsRemaining"]))      # stable
    inst, events = Counter(), []
    for i in order:
        r, p = raw[i], plays[i]
        k = (r["period"], r["secondsRemaining"])
        floor = {"home": [], "away": []}
        unknown = 0
        for q in r.get("onFloor") or []:
            s = lmap.get(q.get("team"))
            if s in floor:
                floor[s].append(q["id"])
            else:
                unknown += 1
        si = r.get("shotInfo")
        shot = None if not si else {"made": si.get("made"), "range": si.get("range"), "assisted": si.get("assisted"),
                                    "shooter_id": (si.get("shooter") or {}).get("id"), "assisted_by_id": (si.get("assistedBy") or {}).get("id"),
                                    "x": (si.get("location") or {}).get("x"), "y": (si.get("location") or {}).get("y")}
        spid = p["source_play_id"] + (f"~{p['occurrence']}" if p["occurrence"] else "")
        events.append({"game_id": gid, "pass": PASS, "event_id": D.event_id(gid, SOURCE, spid), "source_play_id": p["source_play_id"],
                       "occurrence": p["occurrence"], "period": r["period"], "seconds_remaining": r["secondsRemaining"],
                       "source_order_index": inst[k], "order_index": None, "order_source": "canonical_rule", "play_type": r["playType"],
                       "side": F.row_side(r), "team_id": r.get("teamId"), "home_score": r.get("homeScore"), "away_score": r.get("awayScore"),
                       "scoring_play": bool(r.get("scoringPlay")), "shooting_play": bool(r.get("shootingPlay")),
                       "score_value": r.get("scoreValue"), "play_text": r.get("playText"),
                       "participant_ids": [q.get("id") for q in r.get("participants") or []], "shot": shot,
                       "floor_home": floor["home"], "floor_away": floor["away"], "floor_unknown": unknown})
        inst[k] += 1
    pseudo = [dict(harness_row(e), _i=n) for n, e in enumerate(events)]
    inst = Counter()
    for q in K.reorder(pseudo, Counter()):
        e = events[q["_i"]]
        k = (e["period"], e["seconds_remaining"])
        e["order_index"] = inst[k]
        inst[k] += 1
    return {"events": events}, {"n_events": len(events), "labels": len(lmap)}


# -- stage state_fold
FOLD_COLS = ("event_id", "source_play_id", "occurrence", "period", "seconds_remaining", "source_order_index", "play_type", "side",
             "home_score", "away_score", "scoring_play", "shooting_play", "score_value", "play_text", "participant_ids",
             "floor_home", "floor_away", "floor_unknown")


def in_fold(ctx):
    g = ctx.game
    return [("events", D.slice_hash(ctx.rows["events"], FOLD_COLS, ["event_id"]), ctx.src("events")),
            ("games", D.content_hash({k: g[k] for k in ("game_id", "home_score", "away_score")}), {"table": "games"})]


def st_fold(ctx):
    """events -> state_transitions, state_segments: the whole game, through the adapter of item 1 (DD-PV-3)."""
    f = F.fold_game(ctx.game, [harness_row(e) for e in canonical_events(ctx.rows["events"])])
    counts = {"breaks": sum(f.breaks.values()), "untyped_transitions": f.checks["untyped_transitions"],
              "segment_breaks": f.checks["segment_breaks"], "view_cells_differ": f.checks["view_cells_differ"],
              "final_score_equal": bool(f.checks["final_score_equal"])}
    return {"state_transitions": f.transitions, "state_segments": f.segments}, counts


# -- stage possessions_chances
POSS_DIMS = ("possession_team", "score_home", "score_away")
POSS_MARKS = ("possession_seq", "chance_seq")           # read as "a new one opens here", never as a number (rule X-4)


def _walk_order(transitions):
    return sorted(transitions, key=lambda t: (t["period"], -t["game_clock_ds"], t["order_index"]))


def poss_slice(transitions: list) -> list:
    """What the stage reads of state_transitions: the transitions that move the ball or the score, in order, with the
    ordinal dimensions reduced to a mark; and the last transition (it closes what is open)."""
    T = _walk_order(transitions)
    out = []
    for n, t in enumerate(T):
        ch = {d: v for d, v in t["changes"].items() if d in POSS_DIMS}
        ch.update({d: True for d in POSS_MARKS if d in t["changes"]})
        if ch or n == len(T) - 1:
            out.append([t["transition_id"], t["period"], t["game_clock_ds"], ch])
    return out


def in_poss(ctx):
    return [("state_transitions", _ordered_hash(poss_slice(ctx.rows["state_transitions"])), ctx.src("state_transitions")),
            ("games", D.content_hash({"game_id": ctx.game["game_id"]}), {"table": "games"})]


def derive_possessions(game_id: str, sl: list) -> tuple:
    """The slice of poss_slice -> (possessions, chances). A possession opens where possession_seq is raised with a
    side in possession and closes at the next opening or where possession falls to none; a chance opens where
    chance_seq is raised. The score change a transition carries belongs to what was open before it. Numbers are
    counted here: they are ordinals, stored next to the keys and never inside one."""
    poss, chances = [], []
    cur = chn = None
    team, sh, sa = "none", 0, 0
    for tid, period, gc, ch in sl:
        nh, na = ch.get("score_home", sh), ch.get("score_away", sa)
        dh, da, sh, sa = nh - sh, na - sa, nh, na
        team = ch.get("possession_team", team)
        if cur is not None:
            cur["points_home"] += dh
            cur["points_away"] += da
        elif dh or da:
            poss.append({"game_id": game_id, "pass": PASS, "possession_key": D.det_id("po", game_id, PASS, tid, "no possession open"),
                         "possession_id": None, "side": "none", "start_transition_id": tid, "end_transition_id": tid, "period": period,
                         "from_gc_ds": gc, "to_gc_ds": gc, "score_home_start": sh - dh, "score_away_start": sa - da,
                         "points_home": dh, "points_away": da, "n_chances": 0})
        if chn is not None:
            chn["points_home"] += dh
            chn["points_away"] += da
        opens = "possession_seq" in ch and team in SIDES
        closes = cur is not None and (opens or team == "none")
        if chn is not None and ("chance_seq" in ch or closes):
            chn.update(end_transition_id=tid, to_gc_ds=gc if period == chn["period"] else 0)
            chn = None
        if closes:
            cur.update(end_transition_id=tid, to_gc_ds=gc if period == cur["period"] else 0)
            cur = None
        if opens:
            cur = {"game_id": game_id, "pass": PASS, "possession_key": D.det_id("po", game_id, PASS, tid),
                   "possession_id": 1 + sum(1 for p in poss if p["side"] in SIDES), "side": team, "start_transition_id": tid,
                   "end_transition_id": None, "period": period, "from_gc_ds": gc, "to_gc_ds": gc, "score_home_start": sh,
                   "score_away_start": sa, "points_home": 0, "points_away": 0, "n_chances": 0}
            poss.append(cur)
        if "chance_seq" in ch:
            chn = {"game_id": game_id, "pass": PASS, "chance_key": D.det_id("ch", game_id, PASS, tid), "chance_id": len(chances) + 1,
                   "possession_key": cur["possession_key"] if cur else None, "side": team if cur else "none",
                   "start_transition_id": tid, "end_transition_id": None, "period": period, "from_gc_ds": gc, "to_gc_ds": gc,
                   "points_home": 0, "points_away": 0}
            chances.append(chn)
            if cur is not None:
                cur["n_chances"] += 1
    if sl:
        tid, period, gc, _ = sl[-1]
        for open_ in (cur, chn):
            if open_ is not None:
                open_.update(end_transition_id=tid, to_gc_ds=gc if period == open_["period"] else 0)
    return poss, chances


def st_poss(ctx):
    poss, chances = derive_possessions(ctx.game["game_id"], poss_slice(ctx.rows["state_transitions"]))
    return {"possessions": poss, "chances": chances}, {"possessions": len(poss), "chances": len(chances)}


# -- stage lineup_stints
LINEUP_DIMS = {"lineup_home": "home", "lineup_away": "away"}
CLOCK_CONFIG = [("config/invariants.yaml", ["constants.half_length_s", "constants.extra_period_length_s"])]


def period_len_ds(period: int) -> int:
    if "len" not in _C:
        c = F.harness()[1]
        _C["len"] = (c["half_length_s"] * 10, c["extra_period_length_s"] * 10)
    return _C["len"][0] if period <= 2 else _C["len"][1]


def elapsed_ds(period: int, gc_ds: int) -> int:
    return sum(period_len_ds(p) for p in range(1, period)) + period_len_ds(period) - gc_ds


def stint_slice(segments: list) -> list:
    rows = sorted((s for s in segments if s["dimension"] in LINEUP_DIMS),
                  key=lambda s: (s["dimension"], s["from_period"], -s["from_gc_ds"], s["from_order"]))
    return [[s["dimension"], s["value"], s["from_period"], s["from_gc_ds"], s["to_period"], s["to_gc_ds"], s["opened_by_transition_id"]] for s in rows]


def in_stints(ctx):
    return [("state_segments", _ordered_hash(stint_slice(ctx.rows["state_segments"])), ctx.src("state_segments")),
            ("games", D.content_hash({"game_id": ctx.game["game_id"]}), {"table": "games"})]


def st_stints(ctx):
    gid, out, num = ctx.game["game_id"], [], Counter()
    sl = stint_slice(ctx.rows["state_segments"])
    for n, (dim, value, fp, fg, tp, tg, tid) in enumerate(sl):
        side = LINEUP_DIMS[dim]
        nxt = sl[n + 1] if n + 1 < len(sl) and sl[n + 1][0] == dim else None
        num[side] += 1
        out.append({"game_id": gid, "pass": PASS, "stint_key": D.det_id("st", gid, PASS, side, tid), "stint_num": num[side], "side": side,
                    "lineup": value, "n_players": len([p for p in value.split("|") if p]), "start_transition_id": tid,
                    "end_transition_id": nxt[6] if nxt else None, "from_period": fp, "from_gc_ds": fg, "to_period": tp, "to_gc_ds": tg,
                    "duration_ds": elapsed_ds(tp, tg) - elapsed_ds(fp, fg)})
    return {"lineup_stints": out}, {"stints": len(out)}


# -- stage box_from_pbp
BOX_EVENT_COLS = ("event_id", "period", "play_type", "side", "scoring_play", "score_value", "participant_ids", "shot", "home_score", "away_score")
BOX_STATS = ("points", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf")


def in_box(ctx):
    g = ctx.game
    return [("events", D.slice_hash(ctx.rows["events"], BOX_EVENT_COLS, ["event_id"]), ctx.src("events")),
            ("lineup_stints", D.slice_hash(ctx.rows["lineup_stints"], ["stint_key", "side", "lineup", "duration_ds"], ["stint_key"]), ctx.src("lineup_stints")),
            ("possessions", D.slice_hash(ctx.rows["possessions"], ["possession_key", "side"], ["possession_key"]), ctx.src("possessions")),
            ("games", D.content_hash({k: g[k] for k in ("game_id", "home_team_id", "away_team_id")}), {"table": "games"})]


def st_box(ctx):
    """events, lineup stints, possessions -> team_game_pbp (two rows) and player_game_pbp. Counting rules of a box
    score on the play rows; a minimal derivation (item 2 owns the table and its reconciliation with the official box)."""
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
        side, pt = e["side"], e["play_type"]
        if side not in SIDES:
            continue
        shot = e["shot"] or {}
        first = e["participant_ids"][0] if e["participant_ids"] else None
        credit = []                                                    # (stat, amount, player or None)
        if pt in FG_TYPES or pt == "MadeFreeThrow":
            shooter = shot.get("shooter_id") if shot.get("shooter_id") is not None else first
            made, value = e["scoring_play"], e["score_value"] or 0
            if pt == "MadeFreeThrow":
                credit += [("fta", 1, shooter)] + ([("ftm", 1, shooter), ("points", value, shooter)] if made else [])
            else:
                three = shot.get("range") == "three_pointer" if shot.get("range") else value == 3
                credit += [("fga", 1, shooter)] + ([("fg3a", 1, shooter)] if three else [])
                if made:
                    credit += [("fgm", 1, shooter), ("points", value, shooter)] + ([("fg3m", 1, shooter)] if three else [])
                    if shot.get("assisted") and shot.get("assisted_by_id") is not None:
                        credit.append(("ast", 1, shot["assisted_by_id"]))
            if made:
                by_period[side][e["period"]] += value
        elif pt in REBOUNDS:
            credit.append(("oreb" if pt == "Offensive Rebound" else "dreb", 1, first))
        elif pt in ("Steal", "Block Shot", "PersonalFoul", "Lost Ball Turnover"):
            credit.append(({"Steal": "stl", "Block Shot": "blk", "PersonalFoul": "pf", "Lost Ball Turnover": "tov"}[pt], 1, first))
            if pt == "Lost Ball Turnover" and first is None:
                team[side]["team_tov"] += 1
        for stat, amount, player in credit:
            team[side][stat] += amount
            if player is not None:
                players[(side, player)][stat] += amount
    seconds = defaultdict(int)
    for s in ctx.rows["lineup_stints"]:
        for p in (q for q in s["lineup"].split("|") if q):
            seconds[(s["side"], p)] += s["duration_ds"] // 10
    known = {(side, str(p)): p for side, p in players}
    for side, p in seconds:
        known.setdefault((side, p), int(p) if p.lstrip("-").isdigit() else p)
    n_poss = Counter(p["side"] for p in ctx.rows["possessions"])
    game_seconds = sum(period_len_ds(p) for p in range(1, max_period + 1)) // 10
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


FOLD_CONFIG = [(p, list(k) if k else None) for p, k in F.CONFIG_REFS]
STAGES = {
    "pbp_parse": {"writes": ("pbp_plays",), "config": [(PACK_PATH, ["pbp_versions.params.field_classes.value"])], "code": OWN_CODE},
    "pbp_diff": {"writes": ("pbp_diffs",), "code": OWN_CODE,
                 "config": [(PACK_PATH, ["pbp_versions.params.field_classes.value", "pbp_versions.params.rekey_clock_tol_s.value"])]},
    "events_from_pbp": {"writes": ("events",), "config": [("config/state_machine.yaml", ["pbp_mapping"])], "code": FOLD_CODE,
                        "inputs": in_events, "run": st_events},
    "state_fold": {"writes": ("state_transitions", "state_segments"), "config": FOLD_CONFIG, "code": FOLD_CODE, "inputs": in_fold, "run": st_fold},
    "possessions_chances": {"writes": ("possessions", "chances"), "config": [], "code": OWN_CODE, "inputs": in_poss, "run": st_poss},
    # the period lengths are read through the harness, so the two stages below name its file as well (item 3)
    "lineup_stints": {"writes": ("lineup_stints",), "config": CLOCK_CONFIG, "code": FOLD_CODE, "inputs": in_stints, "run": st_stints},
    "box_from_pbp": {"writes": ("team_game_pbp", "player_game_pbp"), "config": CLOCK_CONFIG, "code": FOLD_CODE, "inputs": in_box, "run": st_box},
    "change_sets": {"writes": ("change_sets", "stat_corrections"), "code": OWN_CODE,
                    "config": [(PACK_PATH, ["pbp_versions.params.ordinal_dimensions.value"])]},
}
PIPELINE = ("events_from_pbp", "state_fold", "possessions_chances", "lineup_stints", "box_from_pbp")     # below the parse


def run_record(stage, status, key, inputs, outputs, t0, c0, counts=None, run_id=None, stages=None) -> dict:
    """The record is made when the stage ends: finished_utc is now, started_utc is now less the duration (item 3)."""
    cv, cf = stage_versions(stage, stages)
    now, dur = D.utc_now_iso(), round(time.perf_counter() - t0, 6)
    return {"run_id": run_id or D.new_run_id(), "stage": stage, "dag_node": stage, "status": status, "started_utc": utc_plus(now, seconds=-dur),
            "finished_utc": now, "duration_s": dur, "cpu_s": round(time.process_time() - c0, 6), "gpu_s": 0.0, "api_calls": 0,
            "cost_usd": 0.0, "code_version": cv, "config_hash": cf, "output_key": key,
            "inputs": [{"name": n, "slice_hash": h, "source": s} for n, h, s in inputs], "outputs": outputs, "counts": counts or {}}


def run_pipeline(lake: Lake, game: dict, known_from_utc: str, reason: str, stages=None, pipeline=None) -> tuple:
    """ALG-LN-1 for every stage below the parse, for one game. A stage whose output key exists is skipped; its pointer
    still moves when that key is not the current one (a reverted correction returns to outputs that exist).
    stages, pipeline: another stage table and order than STAGES and PIPELINE (hook for item 2)."""
    stages, pipeline = stages or STAGES, pipeline or PIPELINE
    gid = game["game_id"]
    ctx = Ctx(lake, game)
    ctx.keys["pbp_plays"] = lake.pointer_lines("pbp_plays", gid)[-1]["output_key"]
    ctx.rows["pbp_plays"] = lake.read_partition("pbp_plays", ctx.keys["pbp_plays"], gid)
    report = {}
    for sid in pipeline:
        st = stages[sid]
        t0, c0 = time.perf_counter(), time.process_time()
        inputs = st["inputs"](ctx)
        cv, cf = stage_versions(sid, stages)
        key = D.output_key(sid, cv, cf, [(n, h) for n, h, _ in inputs])
        run_id = D.new_run_id()
        man = [{"name": n, "slice_hash": h, "source": s} for n, h, s in inputs]
        counts = {}
        if all(lake.manifest(t, key) for t in st["writes"]):
            status = "skipped_cached"
            for t in st["writes"]:
                ctx.rows[t] = lake.read_partition(t, key, gid)
        else:
            status = "ok"
            out, counts = st["run"](ctx)
            for t in st["writes"]:
                ctx.rows[t] = lake.write_partition(t, key, gid, out[t], cv, cf, man, run_id, counts)
        for t in st["writes"]:
            ctx.keys[t] = key
            lake.set_pointer(t, gid, key, known_from_utc, reason, run_id)
        lake.write_run(run_record(sid, status, key, inputs, [{"table": t, "n_rows": len(ctx.rows[t])} for t in st["writes"]], t0, c0, counts, run_id, stages))
        report[sid] = status
    return ctx, report


# ------------------------------------------------------------------------------------ sessions (ALG-PV-8, ALG-QL-1)
class Session:
    """One output per table for one game, chosen once from the pointer log (rule X-7)."""

    def __init__(self, lake: Lake, game_id: str, as_of_known="latest"):
        self.lake, self.game_id, self.as_of, self.keys, self._rows = lake, game_id, as_of_known, {}, {}
        for table in CONTENT:
            lines = lake.pointer_lines(table, game_id)
            if as_of_known != "latest":
                lines = [ln for ln in lines if ln["known_from_utc"] <= as_of_known]
            if lines:
                self.keys[table] = lines[-1]["output_key"]
        self.snapshot_id = D.det_id("sn", sorted([t, game_id, PASS, k] for t, k in self.keys.items())) if self.keys else None

    def rows(self, table) -> list:
        if table not in self._rows:
            if table not in self.keys:
                raise LookupError(f"E-NOT-BUILT: {table} has no output known at {self.as_of}")
            self._rows[table] = self.lake.read_partition(table, self.keys[table], self.game_id)
        return self._rows[table]

    def by_id(self, table) -> dict:
        if ("id", table) not in self._rows:
            self._rows[("id", table)] = {r[TABLES[table]["id"]]: r for r in self.rows(table)}
        return self._rows[("id", table)]

    def version_id(self):
        man = self.lake.manifest("pbp_plays", self.keys["pbp_plays"])
        return man["counts"]["pbp_version_id"]

    @property
    def state_version(self):
        """The state version of the game in this session: the output key of its fold (cross_item.ids)."""
        return D.state_version(self.keys["state_transitions"])


def version_timeline(lake: Lake, game_id: str) -> list:
    """View v_version_timeline: which version was current from when to when (one row per stretch, oldest first)."""
    versions = {v["pbp_version_id"]: v for v in lake.cat("pbp_versions") if v["game_id"] == game_id}
    out = []
    for p in (p for p in lake.cat("pbp_version_pulls") if p["game_id"] == game_id):
        if out and out[-1]["pbp_version_id"] == p["pbp_version_id"]:
            continue
        if out:
            out[-1]["current_to_utc"] = p["fetched_at_utc"]
        v = versions[p["pbp_version_id"]]
        out.append({"source": SOURCE, "game_id": game_id, "pbp_version_id": p["pbp_version_id"], "current_from_utc": p["fetched_at_utc"],
                    "current_to_utc": None, "first_pull_id": v["first_pull_id"], "n_plays": v["n_plays"]})
    return out


# ----------------------------------------------------------------------- metric values (proxy of first_bindings)
def _div(a, b, scale=1.0):
    return None if not b else scale * a / b


K_FT = 0.475            # free-throw coefficient of the registry formulas of M-TEFF-002 and M-SHOOT-012 (college default)
K_USAGE = 0.44          # free-throw coefficient of the registry's box form of M-PROF-013


def _poss_est(r):
    return r["fga"] - r["oreb"] + r["tov"] + K_FT * r["fta"]


# metric id -> (reads the other team's row, fn(row, other row) -> (value, n))
TEAM_BINDINGS = {
    "M-SHOOT-002": (False, lambda r, o: (r["fgm"], r["fga"])),
    "M-SHOOT-003": (False, lambda r, o: (r["fga"], r["fga"])),
    "M-SHOOT-004": (False, lambda r, o: (_div(r["fgm"], r["fga"], 100), r["fga"])),
    "M-SHOOT-005": (False, lambda r, o: (r["fgm"] - r["fg3m"], r["fga"] - r["fg3a"])),
    "M-SHOOT-006": (False, lambda r, o: (r["fga"] - r["fg3a"], r["fga"] - r["fg3a"])),
    "M-SHOOT-007": (False, lambda r, o: (_div(r["fgm"] - r["fg3m"], r["fga"] - r["fg3a"], 100), r["fga"] - r["fg3a"])),
    "M-SHOOT-008": (False, lambda r, o: (r["fg3m"], r["fg3a"])),
    "M-SHOOT-009": (False, lambda r, o: (r["fg3a"], r["fg3a"])),
    "M-SHOOT-010": (False, lambda r, o: (_div(r["fg3m"], r["fg3a"], 100), r["fg3a"])),
    "M-SHOOT-011": (False, lambda r, o: (_div(r["fgm"] + 0.5 * r["fg3m"], r["fga"], 100), r["fga"])),
    "M-SHOOT-012": (False, lambda r, o: (_div(r["points"], 2 * (r["fga"] + K_FT * r["fta"]), 100), r["fga"] + r["fta"])),
    "M-SHOOT-016": (False, lambda r, o: (r["points"], r["game_seconds"])),
    "M-SQ-010": (False, lambda r, o: (_div(r["fg3a"], r["fga"], 100), r["fga"])),
    "M-TEFF-002": (False, lambda r, o: (_poss_est(r), r["game_seconds"])),
    "M-TEFF-003": (True, lambda r, o: (0.5 * (_poss_est(r) + _poss_est(o)), r["game_seconds"])),
    "M-TEFF-010": (True, lambda r, o: (_div(2400 * 0.5 * (r["possessions"] + o["possessions"]), r["game_seconds"]), r["game_seconds"])),
    "M-TEFF-018": (False, lambda r, o: (_div(r["points"], r["possessions"], 100), r["possessions"])),
    "M-TEFF-019": (True, lambda r, o: (_div(o["points"], o["possessions"], 100), o["possessions"])),
    "M-TEFF-020": (True, lambda r, o: (None if not r["possessions"] or not o["possessions"] else
                                       100 * r["points"] / r["possessions"] - 100 * o["points"] / o["possessions"], r["possessions"] + o["possessions"])),
    "M-TEFF-031": (False, lambda r, o: (_div(r["ftm"], r["fga"], 100), r["fga"])),
    "M-TOV-001": (False, lambda r, o: (r["tov"], r["possessions"])),
    "M-TOV-002": (False, lambda r, o: (r["team_tov"], r["possessions"])),
    "M-TOV-003": (False, lambda r, o: (r["stl"], r["game_seconds"])),
    "M-TOV-006": (False, lambda r, o: (_div(r["tov"], r["possessions"], 100), r["possessions"])),
    "M-TOV-011": (True, lambda r, o: (o["tov"] - r["tov"], 1)),
    "M-REB-001": (False, lambda r, o: (r["oreb"], r["game_seconds"])),
    "M-REB-002": (False, lambda r, o: (r["dreb"], r["game_seconds"])),
    "M-REB-007": (True, lambda r, o: (_div(r["oreb"], r["oreb"] + o["dreb"], 100), r["oreb"] + o["dreb"])),
    "M-REB-013": (True, lambda r, o: (r["oreb"] + r["dreb"] - o["oreb"] - o["dreb"], 1)),
    "M-FOUL-001": (False, lambda r, o: (r["pf"], r["game_seconds"])),
    "M-FOUL-063": (False, lambda r, o: (r["ftm"], r["fta"])),
    "M-FOUL-064": (False, lambda r, o: (r["fta"], r["fta"])),
    "M-FOUL-065": (False, lambda r, o: (_div(r["ftm"], r["fta"], 100), r["fta"])),
    "M-FOUL-068": (False, lambda r, o: (_div(r["fta"], r["fga"]), r["fga"])),
    "M-PASS-001": (False, lambda r, o: (r["ast"], r["fgm"])),
    "M-PASS-005": (False, lambda r, o: (_div(r["ast"], r["tov"]), r["tov"])),
    "M-DEF-003": (True, lambda r, o: (_div(o["fgm"], o["fga"], 100), o["fga"])),
    "M-DEF-006": (True, lambda r, o: (_div(o["fgm"] + 0.5 * o["fg3m"], o["fga"], 100), o["fga"])),
    "M-DEF-019": (False, lambda r, o: (r["blk"], r["game_seconds"])),
    "M-SIT-015": (False, lambda r, o: (r["largest_lead"], r["game_seconds"])),
}
# metric id -> (reads the team row, reads the other team's row, fn(player row, team row, other team row) -> (value, n))
PLAYER_BINDINGS = {
    "M-PROF-004": (False, False, lambda p, r, o: (p["seconds_played"], 1)),
    "M-PROF-013": (True, False, lambda p, r, o: (_div((p["fga"] + K_USAGE * p["fta"] + p["tov"]) * r["game_seconds"],
                                                      p["seconds_played"] * (r["fga"] + K_USAGE * r["fta"] + r["tov"]), 100), p["seconds_played"])),
    "M-IMP-044": (False, False, lambda p, r, o: (p["points"] + 0.4 * p["fgm"] - 0.7 * p["fga"] - 0.4 * (p["fta"] - p["ftm"]) + 0.7 * p["oreb"]
                                                 + 0.3 * p["dreb"] + p["stl"] + 0.7 * p["ast"] + 0.7 * p["blk"] - 0.4 * p["pf"] - p["tov"], p["seconds_played"])),
    "M-REB-010": (True, True, lambda p, r, o: (_div(p["oreb"] * r["game_seconds"], p["seconds_played"] * (r["oreb"] + o["dreb"]), 100), p["seconds_played"])),
}
BINDING_HASH = {m: D.det_id("qs", f"{m}: expression over the fold-derived box rows in {ME} (stand-in for the SQL binding of item 2)")
                for m in list(TEAM_BINDINGS) + list(PLAYER_BINDINGS)}


class _Reads(dict):
    """A row that answers 1 to every column and writes down which columns were asked for."""

    def __init__(self, role, seen):
        super().__init__()
        self.role, self.seen = role, seen

    def __getitem__(self, col):
        self.seen.add((self.role, col))
        return 1


def binding_reads() -> dict:
    """{metric id: set of (role, column)}: what each binding reads of its own row (self), of the team row of a player
    (team) and of the other team's row (other). Found by running the binding once on rows that record their reads."""
    if "reads" not in _C:
        out = {}
        for m, (_, fn) in TEAM_BINDINGS.items():
            seen = set()
            fn(_Reads("self", seen), _Reads("other", seen))
            out[m] = seen
        for m, (_, _, fn) in PLAYER_BINDINGS.items():
            seen = set()
            fn(_Reads("self", seen), _Reads("team", seen), _Reads("other", seen))
            out[m] = seen
        _C["reads"] = out
    return _C["reads"]


def metric_values(team_rows: list, player_rows: list, only=None) -> dict:
    """{(metric id, grain, team id, player id): (value, n)}. only = the set of such keys to compute (all when None)."""
    out = {}
    teams = {r["team_id"]: r for r in team_rows}
    other = {a: b for a in teams for b in teams if a != b}
    for tid, r in teams.items():
        o = teams.get(other.get(tid))
        for m, (_, fn) in TEAM_BINDINGS.items():
            k = (m, "team_game", tid, None)
            if only is None or k in only:
                out[k] = _clean(fn(r, o)) if o is not None else (None, None)
    for p in player_rows:
        r, o = teams.get(p["team_id"]), teams.get(other.get(p["team_id"]))
        for m, (_, _, fn) in PLAYER_BINDINGS.items():
            k = (m, "player_game", p["team_id"], p["player_id"])
            if only is None or k in only:
                out[k] = _clean(fn(p, r, o)) if r is not None and o is not None else (None, None)
    return out


def _clean(vn):
    v, n = vn
    return (None if v is None else float(v), None if n is None else float(n))


def session_values(sess: Session, only=None) -> dict:
    return metric_values(sess.rows("team_game_pbp"), sess.rows("player_game_pbp"), only)


def lineage_handle(key, snapshot_id) -> str:
    m, grain, tid, pid = key
    return D.det_id("mv", m, BINDING_HASH[m], grain, [tid, pid], {}, {}, None, snapshot_id)


def serve(lake: Lake, sess: Session, keys, consumer: str) -> int:
    """A product shows values: each is appended to metric_value_log with its lineage handle (ALG-QL-3 step 6)."""
    vals = session_values(sess)
    n = 0
    for key in keys:
        if key in vals:
            lake.cat_append("metric_value_log", {"lineage_handle": lineage_handle(key, sess.snapshot_id), "metric_id": key[0], "grain": key[1],
                                                 "entity_keys": [key[2], key[3]], "snapshot_id": sess.snapshot_id, "value": vals[key][0],
                                                 "n": vals[key][1], "consumer": consumer, "served_utc": D.utc_now_iso()})
            n += 1
    return n


# ------------------------------------------------------------------------------------- ALG-PV-4: the change set
def _core(table: str, row: dict, ordinal_dims) -> dict:
    """A row without its ordinals: the ordinal columns of the table, and the values of the ordinal dimensions."""
    out = {k: v for k, v in row.items() if k not in TABLES[table]["ordinals"]}
    if table == "state_transitions":
        out["changes"] = {d: (True if d in ordinal_dims else v) for d, v in row["changes"].items()}
    elif table == "state_segments" and row["dimension"] in ordinal_dims:
        out["value"] = None
    return out


def _span(table: str, r: dict):
    """(start, end) of a row on the game-time axis; None for a row that covers the whole game."""
    if table == "events":
        p = pos(r["period"], r["seconds_remaining"])
        return p, p
    if table == "state_transitions":
        return (r["period"], -r["game_clock_ds"]), (r["period"], -r["game_clock_ds"])
    if table in ("state_segments", "lineup_stints"):
        return (r["from_period"], -r["from_gc_ds"]), (r["to_period"], -r["to_gc_ds"])
    if table in ("possessions", "chances"):
        return (r["period"], -r["from_gc_ds"]), (r["period"], -r["to_gc_ds"])
    return None


def change_rows(table, old_rows, new_rows, from_key, to_key, game_id, earliest, latest, ordinal_dims) -> list:
    """Join old and new on row identity (ALG-PV-4 steps 3-5)."""
    idc = TABLES[table]["id"]
    A, Bn = {r[idc]: r for r in old_rows}, {r[idc]: r for r in new_rows}
    csid = D.det_id("cs", table, game_id, PASS, from_key, to_key)
    out = []
    for rid in sorted(set(A) | set(Bn)):
        a, b = A.get(rid), Bn.get(rid)
        if a == b:
            continue
        op = "insert" if a is None else "retract" if b is None else \
            "change" if _core(table, a, ordinal_dims) != _core(table, b, ordinal_dims) else "renumber"
        spans = [s for s in (_span(table, x) for x in (a, b) if x is not None) if s is not None]
        ref = b if b is not None else a
        out.append({"change_set_id": csid, "table_name": table, "game_id": game_id, "pass": PASS, "from_output_key": from_key,
                    "to_output_key": to_key, "row_id": rid, "op": op, "old_row_hash": D.row_hash(a) if a else None,
                    "new_row_hash": D.row_hash(b) if b else None, "dimension": ref.get("dimension"),
                    "period": spans[-1][0][0] if spans else None, "game_clock_ds": -spans[-1][0][1] if spans else None,
                    "before_earliest_change": bool(spans) and earliest is not None and all(e < tuple(earliest) for _, e in spans),
                    "_after": bool(spans) and latest is not None and all(s > tuple(latest) for s, _ in spans),
                    "_end": max(e for _, e in spans) if spans else None})
    return out


def apply_change_set(table, old_rows, new_rows, rows) -> int:
    """ALG-PV-4 step 8: the old output with the change set applied equals the new output. -> rows that differ.
    insert, change and renumber take the row of that id from the new partition; a row no change-set row names must
    be equal in both, column for column."""
    idc = TABLES[table]["id"]
    A, Bn = {r[idc]: r for r in old_rows}, {r[idc]: r for r in new_rows}
    ops = {r["row_id"]: r["op"] for r in rows}
    out = dict(A)
    for rid, op in ops.items():
        if op == "retract":
            out.pop(rid, None)
        else:
            out[rid] = Bn.get(rid)
    return sum(1 for rid in set(out) | set(Bn) if out.get(rid) != Bn.get(rid))


# ----------------------------------------------------------------------------------- ALG-PV-5: scoring values again
def stat_correction_handle(row: dict) -> str:
    """The lineage handle of the OLD value of a stat_corrections row: what a product logged when it showed it."""
    return lineage_handle((row["metric_id"], row["grain"], row["team_id"], row["player_id"]), row["from_snapshot_id"])


def v_stat_correction(lake, rows: list) -> list:
    """View v_stat_correction: the stored rows with was_published joined from the log of served values at read
    time (catalogue, rule X-6). The stored partition holds no such column: its key does not name the log, so a value
    shown after the partition was written would stay unmarked (rule X-2, rule X-14)."""
    shown = {r["lineage_handle"] for r in lake.cat("metric_value_log")}
    return [dict(r, was_published=stat_correction_handle(r) in shown) for r in rows]


def rescore(before: Session, after: Session, cs_rows: list, diff_id) -> tuple:
    """-> (stat_corrections rows, check). Values are computed again only for the keys the change sets name; the check
    computes every value in both snapshots and compares the two sets (the proof of "untouched")."""
    box_changed = [r for r in cs_rows if r["table_name"] in ("team_game_pbp", "player_game_pbp") and r["op"] != "renumber"]
    keys = set()
    if box_changed:
        # which columns of which box row moved: every column for an inserted or retracted row
        moved = {}
        for r in box_changed:
            a, b = before.by_id(r["table_name"]).get(r["row_id"]), after.by_id(r["table_name"]).get(r["row_id"])
            ref = b or a
            grain = "team_game" if r["table_name"] == "team_game_pbp" else "player_game"
            moved[(grain, ref["team_id"], ref.get("player_id"))] = None if a is None or b is None else {c for c in a if a[c] != b.get(c)}
        teams = sorted({r["team_id"] for sess in (before, after) for r in sess.rows("team_game_pbp")}, key=str)
        other = {a: b for a in teams for b in teams if a != b}
        players = {(r["team_id"], r["player_id"]) for sess in (before, after) for r in sess.rows("player_game_pbp")}
        reads = binding_reads()

        def touched(m, row_of_role) -> bool:
            for role, col in reads[m]:
                rk = row_of_role.get(role)
                if rk in moved and (moved[rk] is None or col in moved[rk]):
                    return True
            return False

        for t in teams:
            roles = {"self": ("team_game", t, None), "other": ("team_game", other.get(t), None)}
            keys |= {(m, "team_game", t, None) for m in TEAM_BINDINGS if touched(m, roles)}
        for t, pl in players:
            roles = {"self": ("player_game", t, pl), "team": ("team_game", t, None), "other": ("team_game", other.get(t), None)}
            keys |= {(m, "player_game", t, pl) for m in PLAYER_BINDINGS if touched(m, roles)}
    old = session_values(before, keys) if keys else {}
    new = session_values(after, keys) if keys else {}
    gid = after.game_id
    rows = []
    for k in sorted(set(old) | set(new), key=lambda k: (k[0], k[1], str(k[2]), str(k[3]))):
        vo, vn = old.get(k, (None, None)), new.get(k, (None, None))
        if vo != vn:
            rows.append({"stat_correction_id": D.det_id("sc", k[0], k[1], [k[2], k[3]], before.snapshot_id, after.snapshot_id),
                         "metric_id": k[0], "grain": k[1], "game_id": gid, "team_id": k[2], "player_id": k[3], "old_value": vo[0],
                         "new_value": vn[0], "old_n": vo[1], "new_n": vn[1], "from_snapshot_id": before.snapshot_id,
                         "to_snapshot_id": after.snapshot_id, "cause_diff_id": diff_id})
    full_old, full_new = session_values(before), session_values(after)
    truth = {k for k in set(full_old) | set(full_new) if full_old.get(k, (None, None)) != full_new.get(k, (None, None))}
    got = {(r["metric_id"], r["grain"], r["team_id"], r["player_id"]) for r in rows}
    return rows, {"n_values": len(set(full_old) | set(full_new)), "n_recomputed": len(keys), "n_differ": len(truth),
                  "n_rows": len(rows), "sets_equal": truth == got}


# --------------------------------------------------------------------------------------- lineage of a row (ALG-LN-2)
class Resolver:
    """Resolves a row of a bound session down to play rows of the bound version and to the pulls that carry it."""

    def __init__(self, sess: Session):
        self.s, self.lake = sess, sess.lake
        self._ids, self._ev_side, self._ev_player, self._part, self._seg = {}, None, None, {}, None
        self.plays = {(p["source_play_id"], p["occurrence"]) for p in sess.rows("pbp_plays")}

    def ids(self, table):
        if table not in self._ids:
            self._ids[table] = self.s.by_id(table)
        return self._ids[table]

    def version_pulls(self, key=None) -> set:
        vid = self.lake.manifest("pbp_plays", key or self.s.keys["pbp_plays"])["counts"]["pbp_version_id"]
        return {p["pull_id"] for p in self.lake.cat("pbp_version_pulls") if p["pbp_version_id"] == vid}

    def partition_pulls(self, table, key=None) -> set:
        """Hop 1 and 2 through the manifests: every pull a partition descends from."""
        key = key or self.s.keys[table]
        if (table, key) not in self._part:
            if table == "pbp_plays":
                out = self.version_pulls(key)
            else:
                out = set()
                for i in (self.lake.manifest(table, key) or {}).get("inputs", []):
                    src = i["source"]
                    if src.get("output_key"):
                        out |= self.partition_pulls(src["table"], src["output_key"])
            self._part[(table, key)] = out
        return self._part[(table, key)]

    def resolve(self, table, rid) -> int:
        """Hop 3 and 4: the number of table-to-table steps down to play rows; 0 when a step finds nothing. The chain
        is the one of ALG-LN-2: a possession or chance rests on its transitions, a lineup stint on the lineup segment
        its opening transition opened and on its closing transition. One more step leads from the play row to the
        raw pull (hops_to_the_pull), which is the unit of cross_item.vocabulary: hop."""
        r = self.ids(table).get(rid)
        if r is None:
            return 0
        if table == "events":
            return 1 if (r["source_play_id"], r["occurrence"]) in self.plays else 0
        if table == "state_transitions":
            return 1 if r["source_event_id"] is None else self._down("events", [r["source_event_id"]])     # opening: the game record
        if table == "state_segments":
            return self._down("state_transitions", [r["opened_by_transition_id"]])
        if table in ("possessions", "chances"):
            return self._down("state_transitions", [t for t in (r["start_transition_id"], r["end_transition_id"]) if t])
        if table == "lineup_stints":
            if self._seg is None:
                self._seg = {(s["dimension"], s["opened_by_transition_id"]): s["segment_id"] for s in self.s.rows("state_segments") if s["dimension"] in LINEUP_DIMS}
            seg = self._seg.get((f"lineup_{r['side']}", r["start_transition_id"]))
            hops = [self._down("state_segments", [seg])] if seg else [0]
            hops += [self._down("state_transitions", [r["end_transition_id"]])] if r["end_transition_id"] else []
            return 0 if 0 in hops else max(hops)
        if self._ev_side is None:
            self._ev_side, self._ev_player = defaultdict(list), defaultdict(list)
            for e in self.s.rows("events"):
                self._ev_side[e["side"]].append(e["event_id"])
                ids = set(e["participant_ids"]) | ({e["shot"]["shooter_id"], e["shot"]["assisted_by_id"]} if e["shot"] else set())
                for p in ids - {None}:
                    self._ev_player[(e["side"], p)].append(e["event_id"])
        if table == "team_game_pbp":
            evs = self._ev_side[r["side"]]
            return self._down("events", evs) if evs else 1                    # a side without a row: the game record
        evs = self._ev_player[(r["side"], r["player_id"])]
        stints = [s["stint_key"] for s in self.s.rows("lineup_stints") if s["side"] == r["side"] and str(r["player_id"]) in s["lineup"].split("|")]
        hops = [self._down("events", evs)] if evs else []
        hops += [self._down("lineup_stints", stints)] if stints else []
        return 0 if not hops or 0 in hops else max(hops)

    def _down(self, table, ids) -> int:
        hops = [self.resolve(table, i) for i in ids]
        return 0 if not hops or 0 in hops else 1 + max(hops)

    @staticmethod
    def hops_to_the_pull(steps_to_play_rows: int) -> int:
        """Hops in the unit of the pack: every table-to-table step from the row down to the raw pull row."""
        return steps_to_play_rows + 1 if steps_to_play_rows else 0


# ---------------------------------------------------------------------------------- ALG-PV-1 whole: register a pull
def parse_key(plays_sha256: str) -> str:
    cv, cf = stage_versions("pbp_parse")
    return D.output_key("pbp_parse", cv, cf, [("raw_pulls", plays_sha256)])


def register_pull(lake: Lake, game: dict, body: bytes, fetched_at_utc: str, headers=None, http_status=200,
                  schedule_slot="first", request_key=None, stages=None, pipeline=None) -> dict:
    """Store, version, diff, re-fold, change set, re-score (ALG-PV-1, 2, 4, 5). -> a report of what happened.
    stages, pipeline: passed to run_pipeline (hook for item 2); the parse, the diff and the change sets stay this file's."""
    gid = game["game_id"]
    n_parts = len(lake.partitions())
    pull = lake.store_raw(gid, body, fetched_at_utc, headers, http_status, request_key or f"game={gid}", schedule_slot)
    if body is None:                                    # "not modified": the pull is kept, the version stays
        cur = [p for p in lake.cat("pbp_version_pulls") if p["game_id"] == gid]
        if not cur:
            raise ValueError("a not-modified answer needs an earlier pull of the game")
        lake.cat_append("pbp_version_pulls", {"pull_id": pull["pull_id"], "source": SOURCE, "game_id": gid, "fetched_at_utc": fetched_at_utc,
                                              "schedule_slot": schedule_slot, "http_status": http_status, "body_sha256": None, "etag": pull["etag"],
                                              "pbp_version_id": cur[-1]["pbp_version_id"], "prev_pbp_version_id": cur[-1]["pbp_version_id"],
                                              "is_change": False, "diff_id": None, "n_added": None, "n_removed": None, "n_changed": None,
                                              "n_moved": None, "change_class": None})
        return {"pull_id": pull["pull_id"], "pbp_version_id": cur[-1]["pbp_version_id"], "new_version": False, "is_change": False,
                "diff": None, "stages": {}, "change_set": [], "stat": None, "before": None, "after": None, "new_partitions": 0}
    t0, c0 = time.perf_counter(), time.process_time()          # the parse starts here: its run record holds its whole time (item 3)
    rows = json.loads(body.decode("utf-8"))
    fc = FieldClasses()
    version, plays = parse_pull(gid, rows, fc)
    vid = version["pbp_version_id"]
    known = {v["pbp_version_id"]: v for v in lake.cat("pbp_versions") if v["game_id"] == gid}
    pulls = [p for p in lake.cat("pbp_version_pulls") if p["game_id"] == gid]
    prev = pulls[-1]["pbp_version_id"] if pulls else None
    is_change = prev is not None and prev != vid
    pkey = parse_key(version["plays_sha256"])
    cv, cf = stage_versions("pbp_parse")
    run_id = D.new_run_id()
    if vid not in known:
        src = [{"name": "raw_pulls", "slice_hash": version["plays_sha256"], "source": {"table": "raw_pulls", "pull_id": pull["pull_id"]}}]
        lake.write_partition("pbp_plays", pkey, gid, plays, cv, cf, src, run_id, {"pbp_version_id": vid})
        lake.cat_append("pbp_versions", dict(version, first_pull_id=pull["pull_id"], known_at_utc=fetched_at_utc))
        lake.write_run(run_record("pbp_parse", "ok", pkey, [("raw_pulls", version["plays_sha256"], {"pull_id": pull["pull_id"]})],
                                  [{"table": "pbp_plays", "n_rows": len(plays)}], t0, c0, run_id=run_id))
    rep = {"pull_id": pull["pull_id"], "pbp_version_id": vid, "new_version": vid not in known, "is_change": is_change, "version": version,
           "diff": None, "stages": {}, "change_set": [], "stat": None, "before": None, "after": None}
    diff_id = None
    if is_change:
        td, cd = time.perf_counter(), time.process_time()
        old_rows = [json.loads(p["body"]) for p in lake.read_partition("pbp_plays", parse_key(known[prev]["plays_sha256"]), gid)]
        drows, dsum = diff_versions(old_rows, rows, fc)
        diff_id = D.det_id("df", prev, vid)
        dcv, dcf = stage_versions("pbp_diff")
        dkey = D.output_key("pbp_diff", dcv, dcf, [("from", prev), ("to", vid)])
        dins = [(n, v, {"table": "pbp_plays", "output_key": parse_key(known.get(v, version)["plays_sha256"])}) for n, v in (("from", prev), ("to", vid))]
        drun, dstatus = D.new_run_id(), "skipped_cached"
        if not lake.manifest("pbp_diffs", dkey):
            dstatus = "ok"
            lake.write_partition("pbp_diffs", dkey, gid, [dict(r, diff_id=diff_id, game_id=gid, from_pbp_version_id=prev, to_pbp_version_id=vid) for r in drows],
                                 dcv, dcf, [{"name": n, "slice_hash": h, "source": s} for n, h, s in dins], drun)
        # every execution of a stage writes one run record (N-RR-11; added for item 3, which reads them)
        lake.write_run(run_record("pbp_diff", dstatus, dkey, dins, [{"table": "pbp_diffs", "n_rows": len(drows)}], td, cd, run_id=drun))
        rep["diff"] = dict(dsum, diff_id=diff_id)
    d = rep["diff"] or {}
    lake.cat_append("pbp_version_pulls", {"pull_id": pull["pull_id"], "source": SOURCE, "game_id": gid, "fetched_at_utc": fetched_at_utc,
                                          "schedule_slot": schedule_slot, "http_status": http_status, "body_sha256": pull["sha256"],
                                          "etag": pull["etag"], "pbp_version_id": vid, "prev_pbp_version_id": prev, "is_change": is_change,
                                          "diff_id": diff_id, "n_added": d.get("n_added"), "n_removed": d.get("n_removed"),
                                          "n_changed": d.get("n_changed"), "n_moved": d.get("n_moved"), "change_class": d.get("change_class")})
    if prev is None or is_change:
        reason = "pbp_correction" if is_change else "first_build"
        before = Session(lake, gid) if is_change else None
        lake.set_pointer("pbp_plays", gid, pkey, fetched_at_utc, reason, run_id)
        if is_change and known[prev]["fold_input_sha256"] == version["fold_input_sha256"]:
            rep["stages"] = {s: "not_needed" for s in (pipeline or PIPELINE)}   # ALG-PV-4 step 1
        else:
            _, rep["stages"] = run_pipeline(lake, game, fetched_at_utc, reason, stages, pipeline)
        if is_change:
            after = Session(lake, gid)
            rep["before"], rep["after"] = before, after
            rep["change_set"], rep["stat"] = propagate(lake, game, before, after, rep["diff"], run_id)
    rep["new_partitions"] = len(lake.partitions()) - n_parts
    return rep


def propagate(lake: Lake, game: dict, before: Session, after: Session, diff: dict, run_id: str) -> tuple:
    """Change sets of every table whose output moved, then the stat corrections (stage change_sets)."""
    gid = game["game_id"]
    t0, c0 = time.perf_counter(), time.process_time()
    od = set(params()["ordinal_dimensions"])
    moved = [t for t in DERIVED if before.keys.get(t) != after.keys.get(t)]
    cs = []
    for t in moved:
        cs += change_rows(t, before.rows(t), after.rows(t), before.keys[t], after.keys[t], gid, diff["earliest"], diff["latest"], od)
    stat_rows, stat = rescore(before, after, cs, diff["diff_id"])
    if moved:
        cv, cf = stage_versions("change_sets")
        key = D.output_key("change_sets", cv, cf, [(t, f"{before.keys[t]}>{after.keys[t]}") for t in moved])
        ins = [(t, f"{before.keys[t]}>{after.keys[t]}", {"table": t, "output_key": after.keys[t], "from_output_key": before.keys[t]}) for t in moved]
        own_run, status = D.new_run_id(), "skipped_cached"
        if not lake.manifest("change_sets", key):
            status = "ok"
            man = [{"name": n, "slice_hash": h, "source": s} for n, h, s in ins]
            lake.write_partition("change_sets", key, gid, [{k: v for k, v in r.items() if not k.startswith("_")} for r in cs], cv, cf, man, own_run)
            lake.write_partition("stat_corrections", key, gid, stat_rows, cv, cf, man, own_run)
        # every execution of a stage writes one run record (N-RR-11; added for item 3, which reads them)
        lake.write_run(run_record("change_sets", status, key, ins, [{"table": "change_sets", "n_rows": len(cs)},
                                                                    {"table": "stat_corrections", "n_rows": len(stat_rows)}], t0, c0, run_id=own_run))
    # read through the view, after the stage: the log is catalogue, never an input of the partition
    stat["n_published"] = sum(r["was_published"] for r in v_stat_correction(lake, stat_rows))
    stat["keys"] = sorted(([r["metric_id"], r["grain"], r["team_id"], r["player_id"]] for r in stat_rows), key=lambda k: json.dumps(k, default=str))
    return cs, stat


# ------------------------------------------------------------------------- ALG-PV-6: the eight synthetic corrections
class Edit:
    """A corrected copy of the rows and the list of what was edited (what the diff must report, nothing else)."""

    def __init__(self, rows):
        self.rows = rows
        self.added, self.removed, self.moved, self.changed = set(), set(), set(), defaultdict(set)

    def set(self, r, key, value):
        if r.get(key) != value:
            r[key] = value
            self.changed[str(r["sourceId"])].add(key)

    def set_player(self, r, new: dict):
        old = r["participants"][0]
        for k in ("id", "name"):
            if old.get(k) != new.get(k):
                self.changed[str(r["sourceId"])].add(f"participants[].{k}")
        r["participants"] = [{"id": new.get("id"), "name": new.get("name")}]

    def expected(self) -> dict:
        return {"added": sorted(self.added), "removed": sorted(self.removed), "moved": sorted(self.moved),
                "changed": {k: sorted(v) for k, v in sorted(self.changed.items()) if v}}


def _side(r):
    return F.row_side(r)


def _floor(r, lmap, side) -> list:
    return sorted((p for p in r.get("onFloor") or [] if lmap.get(p.get("team")) == side), key=lambda p: (str(type(p["id"])), p["id"]))


def _score_key(r):
    return "homeScore" if r["isHomeTeam"] else "awayScore"


def _shift_scores(ed: Edit, tgt: dict, delta: int, key: str, post: int):
    """Add delta to one side's score on every row after the target: a later instant, or the same instant with that
    side's score at or above the target's score after the play (source scores are the score after the row)."""
    tp = pos(tgt["period"], tgt["secondsRemaining"])
    for r in ed.rows:
        if r is tgt or r.get(key) is None:
            continue
        rp = pos(r["period"], r["secondsRemaining"])
        if rp > tp or (rp == tp and r[key] >= post):
            ed.set(r, key, r[key] + delta)


def _new_ids(rows, n):
    """Play ids above the largest of the file (and surrogate ids above the largest surrogate)."""
    sids = [str(r["sourceId"]) for r in rows]
    if all(s.isdigit() for s in sids):
        top, width = max(int(s) for s in sids), max(len(s) for s in sids)
        new = [str(top + k).zfill(width) for k in range(1, n + 1)]
    else:
        new = [f"{max(sids)}~{k}" for k in range(1, n + 1)]
    ints = [r["id"] for r in rows if isinstance(r.get("id"), int)]
    return list(zip(new, [(max(ints) + k) if ints else None for k in range(1, n + 1)]))


def _blank(tgt: dict, play_type: str, text: str, ids, participants) -> dict:
    r = json.loads(json.dumps(tgt))
    r.update({"sourceId": ids[0], "id": ids[1], "playType": play_type, "playText": text, "participants": participants,
              "scoringPlay": False, "shootingPlay": False, "scoreValue": 0, "shotInfo": None})
    if "homeWinProbability" in r:
        r["homeWinProbability"] = None
    return r


def _clock_text(rows, sec):
    return next((r["clock"] for r in rows if r.get("secondsRemaining") == sec and r.get("clock")), f"{sec // 60}:{sec % 60:02d}")


def eligible(kind: str, rows: list, lmap: dict) -> list:
    """Indexes of the rows a correction of this kind can be made on, in file order (ALG-PV-6)."""
    p = params()
    out = []
    seen = {s: set() for s in SIDES}
    if kind == "insert_substitution":
        for r in rows:
            for q in r.get("onFloor") or []:
                if lmap.get(q.get("team")) in seen:
                    seen[lmap[q["team"]]].add(q["id"])
    three = any(r["playType"] in FG_TYPES and r.get("scoringPlay") and r.get("scoreValue") == 3 for r in rows)
    for i, r in enumerate(rows):
        pt, side = r["playType"], _side(r)
        made_fg = pt in FG_TYPES and bool(r.get("scoringPlay")) and side in SIDES
        if kind == "two_to_three":
            ok = made_fg and r.get("scoreValue") == 2 and three
        elif kind == "remove_made_shot":
            ok = made_fg
        elif kind == "insert_turnover":
            ok = pt == "Defensive Rebound" and side in SIDES and bool(_floor(r, lmap, side))
        elif kind == "recredit_rebound":
            ok = pt in REBOUNDS and side in SIDES and len(r.get("participants") or []) == 1 and \
                any(q["id"] != r["participants"][0]["id"] for q in _floor(r, lmap, side))
        elif kind == "insert_substitution":
            now = {q["id"] for q in _floor(r, lmap, side)} if side in SIDES else set()
            ok = (pt == "PersonalFoul" or pt in F.TIMEOUT_TYPES) and side in SIDES and bool(now) and bool(seen[side] - now)
        elif kind == "clock_move":
            ok = i > 0 and (pt in REBOUNDS or pt == "Lost Ball Turnover") and rows[i - 1]["period"] == r["period"] and \
                rows[i - 1]["secondsRemaining"] - r["secondsRemaining"] >= p["clock_move_s"]
        elif kind == "swap_in_second":
            ok = i + 1 < len(rows) and (rows[i + 1]["period"], rows[i + 1]["secondsRemaining"]) == (r["period"], r["secondsRemaining"])
        elif kind == "foul_changes_team":
            ok = pt == "PersonalFoul" and side in SIDES and bool(_floor(r, lmap, K.other(side))) and \
                any(_side(q) == K.other(side) for q in rows)
        elif kind == CONTROL:
            ok = "homeWinProbability" in r
        else:
            raise ValueError(f"unknown correction kind {kind!r}")
        if ok:
            out.append(i)
    return out


def correct(kind: str, rows: list, i: int, lmap: dict) -> Edit:
    """Apply one correction of `kind` at row i to `rows` (a private copy; it is edited in place)."""
    ed = Edit(rows)
    r = rows[i]
    side = _side(r)
    sid = str(r["sourceId"])
    if kind == "two_to_three":
        key, post = _score_key(r), r[_score_key(r)]
        three = next(q for q in rows if q["playType"] in FG_TYPES and q.get("scoringPlay") and q.get("scoreValue") == 3)
        ed.set(r, "scoreValue", 3)
        if r.get("shotInfo") and three.get("shotInfo") and r["shotInfo"].get("range") != three["shotInfo"].get("range"):
            r["shotInfo"]["range"] = three["shotInfo"]["range"]
            ed.changed[sid].add("shotInfo.range")
        ed.set(r, key, post + 1)
        _shift_scores(ed, r, 1, key, post)
    elif kind == "remove_made_shot":
        key, post = _score_key(r), r[_score_key(r)]
        _shift_scores(ed, r, -int(r["scoreValue"]), key, post)
        del rows[i]
        ed.removed.add(sid)
    elif kind == "insert_turnover":
        types = Counter(q["playType"] for q in rows if "Turnover" in q["playType"])
        pt = types.most_common(1)[0][0] if types else "Lost Ball Turnover"
        who = _floor(r, lmap, side)[0]
        new = _blank(r, pt, "Synthetic turnover (made-up row)", _new_ids(rows, 1)[0], [{"id": who["id"], "name": who.get("name")}])
        rows.insert(i + 1, new)
        ed.added.add(new["sourceId"])
    elif kind == "recredit_rebound":
        who = next(q for q in _floor(r, lmap, side) if q["id"] != r["participants"][0]["id"])
        ed.set_player(r, who)
    elif kind == "insert_substitution":
        floor = _floor(r, lmap, side)
        now = {q["id"] for q in floor}
        bench = {}
        for q in rows:
            for e in q.get("onFloor") or []:
                if lmap.get(e.get("team")) == side and e["id"] not in now:
                    bench.setdefault(e["id"], e)
        out_p, in_p = floor[0], bench[sorted(bench, key=lambda v: (str(type(v)), v))[0]]
        ids = _new_ids(rows, 2)
        label = r.get("team")
        subs = [_blank(r, "Substitution", f"{out_p.get('name')} subbing out for {label}", ids[0], [{"id": out_p["id"], "name": out_p.get("name")}]),
                _blank(r, "Substitution", f"{in_p.get('name')} subbing in for {label}", ids[1], [{"id": in_p["id"], "name": in_p.get("name")}])]
        rows[i + 1:i + 1] = subs
        ed.added.update(s["sourceId"] for s in subs)
        # onFloor is the lineup at the start of an instant: rows of later instants carry the swap, up to and with the
        # instant of the next substitution row that names either player
        here, stop = (r["period"], r["secondsRemaining"]), None
        for q in rows[i + 3:]:
            inst = (q["period"], q["secondsRemaining"])
            if inst == here:
                continue
            if stop is not None and inst != stop:
                break
            if stop is None and q["playType"] == "Substitution" and {p.get("id") for p in q.get("participants") or []} & {out_p["id"], in_p["id"]}:
                stop = inst
            for n, e in enumerate(q.get("onFloor") or []):
                if e["id"] == out_p["id"] and lmap.get(e.get("team")) == side:
                    q["onFloor"][n] = dict(e, id=in_p["id"], name=in_p.get("name"))
                    ed.changed[str(q["sourceId"])].add("onFloor[].id")
                    if e.get("name") != in_p.get("name"):
                        ed.changed[str(q["sourceId"])].add("onFloor[].name")
    elif kind == "clock_move":
        sec = r["secondsRemaining"] + params()["clock_move_s"]
        if "clock" in r:
            ed.set(r, "clock", _clock_text(rows, sec))
        ed.set(r, "secondsRemaining", sec)
    elif kind == "swap_in_second":
        rows[i], rows[i + 1] = rows[i + 1], rows[i]
        ed.moved.update((sid, str(rows[i]["sourceId"])))
    elif kind == "foul_changes_team":
        o = K.other(side)
        ref = next(q for q in rows if _side(q) == o)
        ed.set(r, "isHomeTeam", not r["isHomeTeam"])
        for k in ("teamId", "team", "conference", "teamSeed", "opponentId", "opponent", "opponentConference", "opponentSeed"):
            if k in r:
                ed.set(r, k, ref.get(k))
        who = _floor(r, lmap, o)[0]
        if r.get("participants"):
            ed.set_player(r, who)
        else:
            r["participants"] = [{"id": who["id"], "name": who.get("name")}]
            ed.changed[sid].update({"participants", "participants[].id", "participants[].name"})
    elif kind == CONTROL:
        ed.set(r, "homeWinProbability", 0.25 if r.get("homeWinProbability") == 0.5 else 0.5)
    return ed


def synthetic(code: str, kind: str, trial: int, body: bytes):
    """ALG-PV-6 step 1. -> (corrected body, Edit, picked index) or None when no row is eligible."""
    rows = json.loads(body.decode("utf-8"))
    lmap, _ = F.label_map(rows)
    el = eligible(kind, rows, lmap)
    if not el:
        return None
    rng = random.Random(f"{params()['synthetic_seed']}:{code}:{kind}:{trial}")
    i = el[rng.randrange(len(el))]
    ed = correct(kind, rows, i, lmap)
    return json.dumps(ed.rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), ed, i, len(el)


def _gate_tables() -> tuple:
    if "gate" not in _C:
        pack = D.load_pack()
        _C["gate"] = (F.gate_params(pack), F.break_classes(pack))
    return _C["gate"]


def gate_status(game: dict, events: list) -> str:
    """pbp_status of the game gate of item 1 (ALG-TN-4) on stored events and a game row."""
    f = F.fold_game(game, [harness_row(e) for e in canonical_events(events)])
    return F.game_gate(f, f.poss, *_gate_tables())["pbp_status"]


# --------------------------------------------------------------------------------- ALG-PV-7: the four checks of a trial
def trial(code: str, kind: str, t: int, game: dict, lake_a: Path, body_a: bytes, fetched_a: str, work: Path, keep=False, revert=False) -> dict:
    """One synthetic correction on one game: build B (incremental, in a copy of the game's lake) and C (clean, in an
    empty lake), then the four checks. The return value holds counts only (public-safe)."""
    t_start = time.perf_counter()
    syn = synthetic(code, kind, t, body_a)
    out = {"code": code, "kind": kind, "trial": t, "status": "not_applicable"}
    if syn is None:
        return out
    body_b, ed, _, n_eligible = syn
    gid = game["game_id"]
    for d in (work / "B", work / "C"):
        if d.exists():
            shutil.rmtree(d)
    shutil.copytree(lake_a, work / "B")
    B, C = Lake(work / "B"), Lake(work / "C")
    # the state before the correction: files, the session, and what a product showed
    files_before = B.files()
    sess_a = Session(B, gid)
    vals_a = session_values(sess_a)
    home = game["home_team_id"]
    shown = [k for k in vals_a if k[1] == "team_game" and k[2] == home]
    serve(B, sess_a, shown, "trial_dashboard")
    fetched_b = utc_plus(fetched_a, days=params()["repull_offsets_days"][0])
    t0 = time.perf_counter()
    rep = register_pull(B, game, body_b, fetched_b, {"x-synthetic-correction": kind}, schedule_slot="t_plus_1d")
    t1 = time.perf_counter()
    rep_c = register_pull(C, game, body_b, fetched_b, {"x-synthetic-correction": kind}, schedule_slot="t_plus_1d")
    out["incremental_s"], out["clean_build_s"] = round(t1 - t0, 4), round(time.perf_counter() - t1, 4)
    if not rep["is_change"]:
        return dict(out, status="error", error="the corrected file is the same version as the original")
    before, after = rep["before"], rep["after"]
    diff, cs = rep["diff"], rep["change_set"]
    out.update(status="ok", n_eligible=n_eligible, new_version=rep["new_version"], is_change=rep["is_change"])
    # the diff reports exactly the edit
    got = {k: diff[k] for k in ("added", "removed", "moved", "changed")}
    out["diff_equals_edit"] = got == ed.expected() and diff["n_rekeyed"] == 0
    out["diff"] = {k: diff[k] for k in ("n_added", "n_removed", "n_changed", "n_moved", "n_rekeyed", "n_rows", "change_class")}
    out["diff_fields"] = sorted({f for fs in diff["fields"].values() for f in fs})
    out["stages"] = rep["stages"]
    # (a) incremental = clean full build
    sess_c = Session(C, gid)
    unequal = []
    for table in CONTENT:
        pb, pc = B.part_path(table, after.keys[table], gid), C.part_path(table, sess_c.keys[table], gid)
        mb, mc = B.manifest(table, after.keys[table]), C.manifest(table, sess_c.keys[table])
        if not (after.keys[table] == sess_c.keys[table] and D.file_sha256(pb) == D.file_sha256(pc) and mb["content_hash"] == mc["content_hash"]):
            unequal.append(table)
    out["tables_compared"], out["tables_unequal"] = len(CONTENT), unequal
    out["tables_not_rebuilt"] = sum(1 for t in DERIVED if before.keys[t] == after.keys[t])       # proven untouched: equal to C's fresh file
    out["state_version_new"] = before.state_version != after.state_version
    out["values_equal_clean"] = session_values(after) == session_values(sess_c)
    out["snapshot_equal_clean"] = after.snapshot_id == sess_c.snapshot_id
    # the game gate of item 1 on the corrected version, with the game row as it is and with the game row a pull of
    # the game record in the same slot would give (OQ-DP-PV-5): a version that fails the gate is withdrawn, not served
    out["gate_before"], out["gate_after"] = gate_status(game, sess_a.rows("events")), gate_status(game, after.rows("events"))
    out["gate_after_with_the_record_pulled_again"] = out["gate_after"]
    if out["gate_after"] != out["gate_before"]:
        ev = after.rows("events")
        fixed = dict(game, home_score=max((e["home_score"] or 0) for e in ev), away_score=max((e["away_score"] or 0) for e in ev))
        out["gate_after_with_the_record_pulled_again"] = gate_status(fixed, ev)
    # old + change set = new, and (b) reach
    by_table = defaultdict(list)
    for r in cs:
        by_table[r["table_name"]].append(r)
    reach, apply_differ = {}, 0
    last = None
    for table in DERIVED:
        old_rows, new_rows = before.rows(table), after.rows(table)
        rows = by_table.get(table, [])
        apply_differ += apply_change_set(table, old_rows, new_rows, rows)
        ops = Counter(r["op"] for r in rows)
        idc = TABLES[table]["id"]
        real = [r for r in rows if r["op"] != "renumber"]
        reach[table] = {"n_old": len(old_rows), "n_new": len(new_rows), "n_union": len({r[idc] for r in old_rows} | {r[idc] for r in new_rows}),
                        "insert": ops["insert"], "retract": ops["retract"], "change": ops["change"], "renumber": ops["renumber"],
                        "before": sum(r["before_earliest_change"] for r in rows), "after_range": sum(r["_after"] for r in real),
                        "output_moved": before.keys[table] != after.keys[table]}
        if table == "state_transitions":
            last = max((t["period"], -t["game_clock_ds"]) for t in new_rows)
    out["reach"], out["apply_rows_differ"] = reach, apply_differ
    # transitions that came back under another id with the same content (the trigger row of a group moved)
    strip = ("transition_id", "source_event_id", "order_index")
    ta, tb = before.by_id("state_transitions"), after.by_id("state_transitions")
    gone = Counter(D.row_hash(ta[r["row_id"]], strip) for r in by_table.get("state_transitions", []) if r["op"] == "retract")
    came = Counter(D.row_hash(tb[r["row_id"]], strip) for r in by_table.get("state_transitions", []) if r["op"] == "insert")
    out["transitions_reidentified"] = sum((gone & came).values())
    state_rows = [r for r in cs if r["table_name"] in ("state_transitions", "state_segments")]
    out["reaches_end"] = any(r["_end"] is not None and r["_end"] >= last for r in state_rows if r["op"] != "renumber")
    out["reaches_end_with_renumber"] = any(r["_end"] is not None and r["_end"] >= last for r in state_rows)
    dims = sorted({r["dimension"] for r in cs if r["table_name"] == "state_segments" and r["op"] != "renumber"})
    dims_all = sorted({r["dimension"] for r in cs if r["table_name"] == "state_segments"})
    pred = predicted_dimensions(diff, all_dimensions())
    out["dimensions"], out["dimensions_renumbered_only"] = dims, sorted(set(dims_all) - set(dims))
    out["dimensions_unpredicted"] = sorted(set(dims_all) - pred)
    out["earliest_known"] = diff["earliest"] is not None
    # (c) the past
    files_after = B.files()
    out["old_files"], out["old_files_changed"] = len(files_before), sum(1 for k, v in files_before.items() if files_after.get(k) != v)
    past = [Session(B, gid, fetched_a), Session(B, gid, utc_plus(fetched_b, seconds=-1))]
    out["as_of_differs"] = sum(1 for s in past if s.snapshot_id != sess_a.snapshot_id or session_values(s) != vals_a)
    out["as_of_sessions"] = len(past)
    out["as_of_after_is_new"] = Session(B, gid, fetched_b).snapshot_id == after.snapshot_id
    # (d) lineage of the changed rows
    res = Resolver(after)
    new_pull = rep["pull_id"]
    unresolved = hops_max = n_lin = 0
    for r in cs:
        if r["op"] == "retract":
            continue
        n_lin += 1
        hops = res.resolve(r["table_name"], r["row_id"])
        hops_max = max(hops_max, hops)
        if not hops or new_pull not in res.partition_pulls(r["table_name"]):
            unresolved += 1
    out["lineage_rows"], out["lineage_unresolved"], out["lineage_max_hops"] = n_lin, unresolved, Resolver.hops_to_the_pull(hops_max)
    out["bound_version_is_new"] = res.version_pulls() == {new_pull}
    out["raw_hash_ok"] = B.raw_ok()
    out["retracted_still_current"] = sum(1 for r in cs if r["op"] == "retract" and r["row_id"] in res.ids(r["table_name"]))
    # stat corrections: the rows written by the incremental run against two full computations, the newer one taken
    # from the CLEAN lake C (a stage of B that served a stale row would agree with itself, not with C)
    out["stat"] = rep["stat"]
    vals_c = session_values(sess_c)
    truth_c = sorted(([k[0], k[1], k[2], k[3]] for k in set(vals_a) | set(vals_c) if vals_a.get(k, (None, None)) != vals_c.get(k, (None, None))),
                     key=lambda k: json.dumps(k, default=str))
    out["stat"]["sets_equal_to_clean"] = json.dumps(truth_c, default=str) == json.dumps(out["stat"].pop("keys", []), default=str)
    out["published_expected"] = sum(1 for k in shown if vals_a.get(k) != session_values(after).get(k))
    # breaks the correction caused in the fold
    ca, cb = (B.manifest("state_transitions", s.keys["state_transitions"])["counts"] for s in (before, after))
    out["breaks_old"], out["breaks_new"] = ca["breaks"], cb["breaks"]
    out["machine_gate_new"] = cb["untyped_transitions"] + cb["segment_breaks"] + cb["view_cells_differ"]
    out["clean_build_stages"] = Counter(rep_c["stages"].values())["ok"]
    # a reverted correction returns to the old version and to outputs that exist (DD-PV-1)
    if revert:
        n_before = len(B.partitions(CONTENT))
        rv = register_pull(B, game, body_a, utc_plus(fetched_b, days=1), {"x-synthetic-correction": "revert"}, schedule_slot="t_plus_2d")
        back = Session(B, gid)
        out["revert"] = {"same_version": rv["pbp_version_id"] == sess_a.version_id(), "new_content_partitions": len(B.partitions(CONTENT)) - n_before,
                         "snapshot_is_old": back.snapshot_id == sess_a.snapshot_id, "stages_run": Counter(rv["stages"].values())["ok"]}
    if not keep:
        shutil.rmtree(work)
    out["seconds"] = round(time.perf_counter() - t_start, 3)
    return out


# ----------------------------------------------------------------------------------------------- one game, all trials
def read_headers(path):
    """A saved header file -> (headers as a dict, http status). None when the pull was saved without headers."""
    if path is None:
        return None, 200
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    status = int(m.group(1)) if lines and (m := re.match(r"HTTP/\S+\s+(\d+)", lines[0])) else 200
    return {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:]) if k.strip() and v}, status


def etag_from_body(body: bytes) -> str:
    """The ETag the source sends for a body: W/"<length in hex>-<base64 of sha1, no padding>" (measured on the held pulls)."""
    import base64
    import hashlib

    return f'W/"{len(body):x}-{base64.b64encode(hashlib.sha1(body).digest()).decode().rstrip("=")}"'


def fetched_at(headers, pull_path) -> str:
    """Fetch time of a held pull: the Date header; without headers, midnight of the pull-date folder."""
    if headers and headers.get("date"):
        return utc(parsedate_to_datetime(headers["date"]))
    m = re.search(r"(\d{4}-\d{2}-\d{2})", str(pull_path))
    return f"{m.group(1)}T00:00:00.000000Z" if m else "1970-01-01T00:00:00.000000Z"


def build_game(code: str, game: dict, body: bytes, headers, http_status, fetched: str, root: Path) -> tuple:
    """Lake A of one game: the held pull registered, then registered again (R-SY-12: two pulls, one version)."""
    lake_dir = root / "lakes" / code
    if lake_dir.exists():
        shutil.rmtree(lake_dir)
    lake = Lake(lake_dir)
    t0 = time.perf_counter()
    first = register_pull(lake, game, body, fetched, headers, http_status, "first")
    build_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    again = register_pull(lake, game, body, utc_plus(fetched, seconds=60), headers, http_status, "same_file_again")
    again_s = time.perf_counter() - t0
    sess = Session(lake, game["game_id"])
    man = lake.manifest("state_transitions", sess.keys["state_transitions"])
    v = first["version"]
    rows = json.loads(body.decode("utf-8"))
    # the fold through the stored events equals the fold of item 1 on the raw rows
    f = F.fold_game(game, rows)
    same_fold = (sorted(f.transitions, key=lambda r: r["transition_id"]) == sorted(sess.rows("state_transitions"), key=lambda r: r["transition_id"])
                 and sorted(f.segments, key=lambda r: r["segment_id"]) == sorted(sess.rows("state_segments"), key=lambda r: r["segment_id"]))
    ref = [p for p in f.poss if p["side"] in SIDES]
    mine = sorted((p for p in sess.rows("possessions") if p["side"] in SIDES), key=lambda p: p["possession_id"])
    same_poss = [(p["possession_key"], p["side"], p["points_home"], p["points_away"], p["from_gc_ds"], p["to_gc_ds"]) for p in ref] == \
                [(p["possession_key"], p["side"], p["points_home"], p["points_away"], p["from_gc_ds"], p["to_gc_ds"]) for p in mine]
    teams = sess.rows("team_game_pbp")
    surrogate = [r.get("id") for r in rows]
    by_play_id = sorted(rows, key=lambda r: str(r["sourceId"]))
    info = {"code": code, "surrogate_ids_duplicated": len(surrogate) - len(set(surrogate)),
            "surrogate_order_is_play_id_order": [r.get("id") for r in by_play_id] == sorted(surrogate, key=lambda v: (v is None, v)),
            "play_id_starts_with_game_id": all(str(r["sourceId"]).startswith(str(r.get("gameSourceId"))) for r in rows), "n_plays": v["n_plays"], "duplicate_source_ids": v["n_duplicate_source_ids"],
            "rows_out_of_clock_order": v["n_rows_out_of_clock_order"], "unclassified_fields": len(v["unclassified_fields"]),
            "headers_stored": headers is not None, "etag_stored": bool((headers or {}).get("etag")),
            "etag_is_a_function_of_the_body": (headers or {}).get("etag") == etag_from_body(body),
            "twice": {"pulls": len(lake.cat("pbp_version_pulls")), "versions": len(lake.cat("pbp_versions")),
                      "new_partitions": again["new_partitions"], "is_change": again["is_change"]},
            "partitions": len(lake.partitions()), "row_counts": {t: len(sess.rows(t)) for t in CONTENT},
            "fold_equals_item_1": same_fold, "possessions_equal_item_1": same_poss,
            "box_points_equal_final": {t["side"]: t["points"] for t in teams} == {"home": game["home_score"], "away": game["away_score"]},
            "possession_points_equal_final": [sum(p[f"points_{s}"] for p in sess.rows("possessions")) for s in SIDES] == [game["home_score"], game["away_score"]],
            "breaks": man["counts"]["breaks"], "build_s": round(build_s, 3), "same_file_again_s": round(again_s, 3),
            "stage_s": {r["stage"]: r["duration_s"] for r in (json.loads(q.read_text(encoding="utf-8")) for q in sorted(lake_dir.glob("catalog/stage_runs/*/*.json")))
                        if r["status"] == "ok"}}
    return lake_dir, info


def run_one_game(args) -> tuple:
    """Everything for one game (a worker process calls this): lake A, the trials, the control trial."""
    code, kinds, n_trials, keep = args
    games = D.discover_games()
    ref = games.by_code(code)
    if F.game_record(ref) is None:                         # no games file names it: listed, nothing to version or fold
        return None, []
    game = F.neutral_game(F.game_record(ref))
    path = ref.plays_path
    body = path.read_bytes()
    headers, status = read_headers(ref.headers_path())
    fetched = fetched_at(headers, path)
    root = scratch()
    lake_dir, info = build_game(code, game, body, headers, status, fetched, root)
    trials = []
    for kind in kinds:
        for t in range(n_trials if kind != CONTROL else params().get("control_trials_per_game", 1)):
            work = root / "trials" / code / f"{kind}_{t}"
            try:
                trials.append(trial(code, kind, t, game, lake_dir, body, fetched, work, keep=keep, revert=(kind == KINDS[0] and t == 0)))
            except Exception as e:                       # a trial that cannot run is a result, never a silent skip
                trials.append({"code": code, "kind": kind, "trial": t, "status": "error", "error": f"{type(e).__name__}: {str(e)[:200]}"})
    return info, trials


# ------------------------------------------------------------------------------------------------------- aggregate
def dist(values) -> dict:
    v = sorted(values)
    if not v:
        return {"n": 0}
    q = statistics.quantiles(v, n=4, method="inclusive") if len(v) > 1 else [v[0]] * 3
    return {"n": len(v), "min": round(v[0], 6), "q1": round(q[0], 6), "median": round(q[1], 6), "q3": round(q[2], 6), "max": round(v[-1], 6),
            "mean": round(sum(v) / len(v), 6)}


def _share(r: dict) -> float:
    return (r["insert"] + r["retract"] + r["change"]) / r["n_union"] if r["n_union"] else 0.0


def game_share(tr: dict, tables=DERIVED) -> float:
    """Share of the game's derived rows that CHANGED: the size of the change set (inserts, retracts, changes) over the
    rows in the union of old and new ids. It is not the share computed again: see rewritten_share."""
    num = sum(tr["reach"][t]["insert"] + tr["reach"][t]["retract"] + tr["reach"][t]["change"] for t in tables)
    den = sum(tr["reach"][t]["n_union"] for t in tables)
    return num / den if den else 0.0


def rewritten_share(tr: dict, tables=DERIVED) -> float:
    """Share of the game's derived rows the incremental run computed again and wrote: every row of every table
    whose stage ran (a stage runs on the whole game and writes a whole partition, DD-PV-3)."""
    num = sum(tr["reach"][t]["n_new"] for t in tables if tr["reach"][t]["output_moved"])
    den = sum(tr["reach"][t]["n_new"] for t in tables)
    return num / den if den else 0.0


def aggregate(infos: list, trials: list, pack_version: str) -> dict:
    p = params()
    ok = [t for t in trials if t["status"] == "ok"]
    main = [t for t in ok if t["kind"] != CONTROL]
    ctl = [t for t in ok if t["kind"] == CONTROL]
    per_kind = {}
    for kind in list(KINDS) + [CONTROL]:
        ts = [t for t in ok if t["kind"] == kind]
        allk = [t for t in trials if t["kind"] == kind]
        if not allk:
            continue
        stages = Counter()
        for t in ts:
            for s, st in t["stages"].items():
                stages[f"{s}:{st}"] += 1
        per_kind[kind] = {
            "trials": len(ts), "not_applicable": sum(1 for t in allk if t["status"] == "not_applicable"),
            "errors": sum(1 for t in allk if t["status"] == "error"),
            "games_with_a_trial": len({t["code"] for t in ts}), "eligible_rows_per_game": dist([t["n_eligible"] for t in ts if t["trial"] == 0]),
            "check_a_equal_to_clean_build": sum(1 for t in ts if not t["tables_unequal"] and t["values_equal_clean"] and t["snapshot_equal_clean"]),
            "check_a_old_plus_change_set_is_new": sum(1 for t in ts if t["apply_rows_differ"] == 0),
            "check_a_tables_not_rebuilt_and_equal_to_clean": sum(t["tables_not_rebuilt"] for t in ts),
            "trials_with_a_new_state_version": sum(1 for t in ts if t["state_version_new"]),
            "trials_with_a_transition_under_a_new_id_with_the_same_content": sum(1 for t in ts if t["transitions_reidentified"]),
            "check_b_trials_with_rows_before_the_change": sum(1 for t in ts if any(r["before"] for r in t["reach"].values())),
            "check_b_trials_with_rows_after_the_changed_range": sum(1 for t in ts if any(r["after_range"] for r in t["reach"].values())),
            "check_c_old_files_changed": sum(t["old_files_changed"] for t in ts),
            "check_c_as_of_sessions_that_differ": sum(t["as_of_differs"] for t in ts),
            "check_d_rows_resolved": sum(t["lineage_rows"] - t["lineage_unresolved"] for t in ts), "check_d_rows": sum(t["lineage_rows"] for t in ts),
            "check_d_retracted_still_current": sum(t["retracted_still_current"] for t in ts),
            "diff_equals_edit": sum(1 for t in ts if t["diff_equals_edit"]),
            "change_class": dict(Counter(t["diff"]["change_class"] for t in ts)),
            "diff_plays_changed": dist([t["diff"]["n_changed"] + t["diff"]["n_added"] + t["diff"]["n_removed"] + t["diff"]["n_moved"] for t in ts]),
            "share_of_derived_rows_changed": dist([game_share(t) for t in ts]),
            "share_of_derived_rows_rewritten": dist([rewritten_share(t) for t in ts]),
            "share_of_state_rows_changed": dist([game_share(t, ("state_transitions", "state_segments")) for t in ts]),
            "share_of_rows_changed_below_events": dist([game_share(t, DERIVED[1:]) for t in ts]),
            "share_of_rows_changed_by_table": {tb: dist([_share(t["reach"][tb]) for t in ts]) for tb in DERIVED},
            "gate_status_of_the_corrected_version": dict(sorted(Counter(t["gate_after"] for t in ts).items())),
            "gate_status_with_the_game_record_pulled_again": dict(sorted(Counter(t["gate_after_with_the_record_pulled_again"] for t in ts).items())),
            "trials_whose_corrected_version_fails_the_gate": sum(1 for t in ts if t["gate_after"] not in GATE_PASS and t["gate_before"] in GATE_PASS),
            "stat_corrections_equal_to_the_clean_build": sum(1 for t in ts if t["stat"]["sets_equal_to_clean"]),
            "rows_changed_by_table": {tb: dist([t["reach"][tb]["insert"] + t["reach"][tb]["retract"] + t["reach"][tb]["change"] for t in ts]) for tb in DERIVED},
            "rows_renumbered_by_table": {tb: dist([t["reach"][tb]["renumber"] for t in ts]) for tb in DERIVED if TABLES[tb]["ordinals"]},
            "stages": dict(sorted(stages.items())),
            "stages_run": dist([Counter(t["stages"].values())["ok"] for t in ts]),
            "stages_skipped": dist([len(t["stages"]) - Counter(t["stages"].values())["ok"] for t in ts]),
            "tables_whose_output_moved": dist([sum(1 for r in t["reach"].values() if r["output_moved"]) for t in ts]),
            "trials_with_no_row_changed_below_events": sum(1 for t in ts if game_share(t, DERIVED[1:]) == 0),
            "reaches_the_last_transition": sum(1 for t in ts if t["reaches_end"]),
            "reaches_the_last_transition_counting_renumbers": sum(1 for t in ts if t["reaches_end_with_renumber"]),
            "dimensions_touched": dict(sorted(Counter(d for t in ts for d in t["dimensions"]).items())),
            "dimensions_renumbered_only": dict(sorted(Counter(d for t in ts for d in t["dimensions_renumbered_only"]).items())),
            "trials_with_a_dimension_outside_the_prediction": sum(1 for t in ts if t["dimensions_unpredicted"]),
            "metric_values_changed": dist([t["stat"]["n_differ"] for t in ts]),
            "metric_values_recomputed_share": dist([t["stat"]["n_recomputed"] / t["stat"]["n_values"] for t in ts if t["stat"]["n_values"]]),
            "stat_corrections_equal_full_recompute": sum(1 for t in ts if t["stat"]["sets_equal"]),
            "new_breaks": dist([t["breaks_new"] - t["breaks_old"] for t in ts]),
            "trials_that_break_the_machine_gate": sum(1 for t in ts if t["machine_gate_new"]),
        }
    n = len(main)
    twice = [i["twice"] for i in infos]
    reverts = [t["revert"] for t in ok if t.get("revert")]
    res = {
        "pack": "data_platform", "pack_version": pack_version, "item": "pbp_versions",
        "tool": ME, "pass": PASS,
        "scope": {"games": len(infos), "kinds": [k for k in KINDS if k in per_kind], "trials_per_game_and_kind": p["synthetic_trials_per_game_kind"],
                  "trials_run": n, "trials_not_applicable": sum(1 for t in trials if t["status"] == "not_applicable" and t["kind"] != CONTROL),
                  "trials_in_error": sum(1 for t in trials if t["status"] == "error"), "control_trials": len(ctl),
                  "seed": p["synthetic_seed"], "clock_move_s": p["clock_move_s"],
                  "content_tables": list(CONTENT), "derived_tables": list(DERIVED), "stages_below_the_parse": list(PIPELINE),
                  "metric_ids_bound": len(TEAM_BINDINGS) + len(PLAYER_BINDINGS),
                  "note": "The stages after the fold and the metric bindings are minimal derivations of this prototype (stand-ins for items 2 and 3)."},
        "versions": {"games": len(infos), "games_two_pulls_one_version": sum(1 for t in twice if t["pulls"] == 2 and t["versions"] == 1),
                     "new_partitions_on_the_second_pull": sum(t["new_partitions"] for t in twice),
                     "second_pull_seen_as_change": sum(1 for t in twice if t["is_change"]),
                     "pulls_with_headers_stored": sum(1 for i in infos if i["headers_stored"]),
                     "pulls_without_headers": sum(1 for i in infos if not i["headers_stored"]),
                     "pulls_with_etag": sum(1 for i in infos if i["etag_stored"]),
                     "pulls_whose_etag_equals_length_and_sha1_of_the_body": sum(1 for i in infos if i["etag_is_a_function_of_the_body"]),
                     "surrogate_ids_duplicated": sum(i["surrogate_ids_duplicated"] for i in infos),
                     "pulls_where_surrogate_order_is_play_id_order": sum(1 for i in infos if i["surrogate_order_is_play_id_order"]),
                     "pulls_where_every_play_id_starts_with_the_game_id": sum(1 for i in infos if i["play_id_starts_with_game_id"]),
                     "play_rows": sum(i["n_plays"] for i in infos), "rows_out_of_clock_order": sum(i["rows_out_of_clock_order"] for i in infos),
                     "fields_without_a_class": sum(i["unclassified_fields"] for i in infos),
                     "synthetic_pulls_that_made_a_new_version": sum(1 for t in ok if t["new_version"]), "synthetic_pulls": len(ok),
                     "reverts": len(reverts), "reverts_back_to_the_old_version": sum(1 for r in reverts if r["same_version"] and r["snapshot_is_old"]),
                     "reverts_new_content_partitions": sum(r["new_content_partitions"] for r in reverts),
                     "reverts_stages_run": sum(r["stages_run"] for r in reverts)},
        "diff": {"trials": len(ok), "diff_equals_edit": sum(1 for t in ok if t["diff_equals_edit"]),
                 "duplicate_source_play_ids": sum(i["duplicate_source_ids"] for i in infos), "pulls_checked": len(infos),
                 "rows_rekeyed_in_synthetic_trials": sum(t["diff"]["n_rekeyed"] for t in ok),
                 "fields_changed_by_kind": {k: sorted({f for t in ok if t["kind"] == k for f in t["diff_fields"]}) for k in per_kind}},
        "equality": {"trials": n, "equal_to_clean_build": sum(1 for t in main if not t["tables_unequal"] and t["values_equal_clean"] and t["snapshot_equal_clean"]),
                     "old_plus_change_set_is_new": sum(1 for t in main if t["apply_rows_differ"] == 0),
                     "tables_compared_per_trial": len(CONTENT), "files_compared": sum(t["tables_compared"] for t in main),
                     "files_unequal": sum(len(t["tables_unequal"]) for t in main),
                     "unequal_tables": dict(Counter(tb for t in main for tb in t["tables_unequal"])),
                     "stages_run_incremental": sum(Counter(t["stages"].values())["ok"] for t in main),
                     "stages_run_clean_build": sum(t["clean_build_stages"] for t in main),
                     "stages_skipped_incremental": sum(len(t["stages"]) - Counter(t["stages"].values())["ok"] for t in main),
                     "derived_tables_not_rebuilt_and_equal_to_clean": sum(t["tables_not_rebuilt"] for t in main),
                     "derived_tables_compared": len(DERIVED) * n},
        "reach": {"trials": n, "change_set_rows_before_the_earliest_change": sum(r["before"] for t in main for r in t["reach"].values()),
                  "trials_with_rows_before_the_earliest_change": sum(1 for t in main if any(r["before"] for r in t["reach"].values())),
                  "trials_with_a_dimension_outside_the_prediction": sum(1 for t in main if t["dimensions_unpredicted"]),
                  "dimensions_outside_the_prediction": dict(Counter(d for t in main for d in t["dimensions_unpredicted"])),
                  "trials_with_changed_rows_after_the_changed_clock_range": sum(1 for t in main if any(r["after_range"] for r in t["reach"].values())),
                  "trials_that_reach_the_last_transition": sum(1 for t in main if t["reaches_end"]),
                  "measure": "share_of_derived_rows_changed = (inserts + retracts + changes) / rows in the union of old and new ids: the size of the "
                             "change set. share_of_derived_rows_rewritten = rows of the tables whose stage ran / all derived rows: what was computed again.",
                  "share_of_derived_rows_changed": dist([game_share(t) for t in main]),
                  "share_of_derived_rows_rewritten": dist([rewritten_share(t) for t in main]),
                  "share_of_rows_changed_below_events": dist([game_share(t, DERIVED[1:]) for t in main]),
                  "share_of_rows_changed_below_events_by_kind": {k: v["share_of_rows_changed_below_events"] for k, v in per_kind.items() if k != CONTROL},
                  "trials_with_a_transition_under_a_new_id_with_the_same_content": sum(1 for t in main if t["transitions_reidentified"]),
                  "share_of_derived_rows_changed_by_kind": {k: v["share_of_derived_rows_changed"] for k, v in per_kind.items() if k != CONTROL},
                  "share_of_derived_rows_rewritten_by_kind": {k: v["share_of_derived_rows_rewritten"] for k, v in per_kind.items() if k != CONTROL},
                  "share_of_rows_changed_by_table": {tb: dist([_share(t["reach"][tb]) for t in main]) for tb in DERIVED}},
        "gate": {"trials": n, "note": "The game gate of item 1 (ALG-TN-4) on the corrected version. The synthetic score kinds change the running score and "
                                      "leave the game row as it was, so the final score no longer equals the record: the version is withdrawn from every "
                                      "product until the game record is pulled again (OQ-DP-PV-5). The four checks hold for those trials too; what does "
                                      "not hold is that their values are served.",
                 "by_status_before": dict(sorted(Counter(t["gate_before"] for t in main).items())),
                 "by_status_after": dict(sorted(Counter(t["gate_after"] for t in main).items())),
                 "by_status_after_with_the_game_record_pulled_again": dict(sorted(Counter(t["gate_after_with_the_record_pulled_again"] for t in main).items())),
                 "trials_whose_corrected_version_fails_the_gate": sum(1 for t in main if t["gate_after"] not in GATE_PASS and t["gate_before"] in GATE_PASS),
                 "trials_whose_corrected_version_stays_served": sum(1 for t in main if t["gate_after"] in GATE_PASS),
                 "trials_on_a_game_that_failed_the_gate_before": sum(1 for t in main if t["gate_before"] not in GATE_PASS),
                 "by_kind": {k: v["gate_status_of_the_corrected_version"] for k, v in per_kind.items() if k != CONTROL},
                 "share_of_derived_rows_changed_where_the_version_stays_served": dist([game_share(t) for t in main if t["gate_after"] in GATE_PASS]),
                 "share_of_derived_rows_changed_where_the_version_is_withdrawn": dist([game_share(t) for t in main if t["gate_after"] not in GATE_PASS])},
        "old_version": {"trials": n, "old_files_checked": sum(t["old_files"] for t in main), "old_files_changed": sum(t["old_files_changed"] for t in main),
                        "raw_files_whose_hash_differs": sum(1 for t in main if not t["raw_hash_ok"])},
        "as_of_known": {"trials": n, "sessions_before_the_correction": sum(t["as_of_sessions"] for t in main),
                        "sessions_that_differ": sum(t["as_of_differs"] for t in main),
                        "sessions_at_the_correction_that_see_the_new_version": sum(1 for t in main if t["as_of_after_is_new"])},
        "lineage": {"trials": n, "rows_checked": sum(t["lineage_rows"] for t in main), "rows_unresolved": sum(t["lineage_unresolved"] for t in main),
                    "retracted_rows_still_current": sum(t["retracted_still_current"] for t in main),
                    "trials_bound_to_the_new_pull_only": sum(1 for t in main if t["bound_version_is_new"]),
                    "hop_unit": "table-to-table steps from the changed row down to the raw pull row (cross_item.vocabulary: hop)",
                    "largest_hop_count_to_the_raw_pull": max((t["lineage_max_hops"] for t in main), default=0)},
        "stat_corrections": {"trials": n, "sets_equal": sum(1 for t in main if t["stat"]["sets_equal"]),
                             "sets_equal_to_the_clean_build": sum(1 for t in main if t["stat"]["sets_equal_to_clean"]),
                             "scored_with": "stand-in expressions over the fold's box rows; not the values the query layer serves (ACC-DP-PV-9)",
                             "correction_rows_in_trials_whose_version_is_withdrawn": sum(t["stat"]["n_rows"] for t in main if t["gate_after"] not in GATE_PASS),
                             "correction_rows": sum(t["stat"]["n_rows"] for t in main), "values_per_trial": dist([t["stat"]["n_values"] for t in main]),
                             "values_recomputed": sum(t["stat"]["n_recomputed"] for t in main), "values_in_all": sum(t["stat"]["n_values"] for t in main),
                             "rows_marked_published": sum(t["stat"]["n_published"] for t in main),
                             "rows_expected_published": sum(t["published_expected"] for t in main),
                             "control_trials": len(ctl), "rows_for_a_cosmetic_change": sum(t["stat"]["n_rows"] for t in ctl),
                             "stages_run_for_a_cosmetic_change": sum(Counter(t["stages"].values())["ok"] for t in ctl),
                             "control_trials_with_a_new_version": sum(1 for t in ctl if t["new_version"])},
        "pipeline": {"games_fold_equals_item_1": sum(1 for i in infos if i["fold_equals_item_1"]),
                     "games_possessions_equal_item_1": sum(1 for i in infos if i["possessions_equal_item_1"]),
                     "games_box_points_equal_final_score": sum(1 for i in infos if i["box_points_equal_final"]),
                     "games_possession_points_equal_final_score": sum(1 for i in infos if i["possession_points_equal_final"]),
                     "row_counts": {t: sum(i["row_counts"][t] for i in infos) for t in CONTENT},
                     "partitions_per_game": dist([i["partitions"] for i in infos])},
        "per_kind": per_kind,
        "per_game": {i["code"]: {"n_plays": i["n_plays"], "headers_stored": i["headers_stored"], "breaks": i["breaks"],
                                 "trials": sum(1 for t in main if t["code"] == i["code"]),
                                 "not_applicable": sum(1 for t in trials if t["code"] == i["code"] and t["status"] == "not_applicable"),
                                 "equal_to_clean_build": sum(1 for t in main if t["code"] == i["code"] and not t["tables_unequal"]),
                                 "share_of_derived_rows_changed_median": dist([game_share(t) for t in main if t["code"] == i["code"]]).get("median")}
                     for i in sorted(infos, key=lambda i: i["code"])},
        "errors": [{"code": t["code"], "kind": t["kind"], "trial": t["trial"], "error": re.sub(r"\d{6,}", "<id>", t["error"])} for t in trials if t["status"] == "error"],
        "timing": {"build_s": dist([i["build_s"] for i in infos]), "same_file_again_s": dist([i["same_file_again_s"] for i in infos]),
                   "trial_s": dist([t["seconds"] for t in ok]), "incremental_s": dist([t["incremental_s"] for t in main]),
                   "clean_build_s": dist([t["clean_build_s"] for t in main]),
                   "stage_s": {s: dist([i["stage_s"][s] for i in infos]) for s in PIPELINE}},
    }
    return res


VOLATILE = ("timing",)


def comparable(result: dict) -> dict:
    return {k: v for k, v in result.items() if k not in VOLATILE}


def run_all(codes=None, kinds=None, n_trials=None, workers=1, keep=False) -> tuple:
    games = D.discover_games()
    if not games:
        raise SystemExit("no private play-by-play found")
    codes = codes or [g.code for g in games]
    kinds = list(kinds or KINDS) + ([CONTROL] if not kinds else [])
    n_trials = n_trials or params()["synthetic_trials_per_game_kind"]
    jobs = [(c, kinds, n_trials, keep) for c in codes]
    if workers > 1:
        import multiprocessing as mp

        with mp.get_context("spawn").Pool(min(workers, 2)) as pool:
            done = pool.map(run_one_game, jobs, chunksize=1)
    else:
        done = [run_one_game(j) for j in jobs]
    no_record = [j[0] for j, d in zip(jobs, done) if d[0] is None]
    infos = [d[0] for d in done if d[0] is not None]
    trials = [t for d in done for t in d[1]]
    out = scratch() / "runs"
    out.mkdir(parents=True, exist_ok=True)
    D.atomic_write(out / "trials.jsonl", ("\n".join(json.dumps(t, sort_keys=True, default=str) for t in trials) + "\n").encode("utf-8"))
    D.atomic_write(out / "games.jsonl", ("\n".join(json.dumps(i, sort_keys=True) for i in infos) + "\n").encode("utf-8"))
    res = aggregate(infos, trials, D.load_pack()["version"])
    res["scope"]["games_without_a_game_record"] = sorted(no_record)
    return res, games


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--codes", default="")
    ap.add_argument("--kinds", default="")
    ap.add_argument("--trials", type=int, default=0)
    ap.add_argument("--workers", type=int, default=1, help="worker processes (at most 2)")
    ap.add_argument("--keep", action="store_true", help="keep the trial lakes B and C (private scratch)")
    a = ap.parse_args(argv)
    if not (a.run or a.check):
        ap.print_help()
        return 2
    codes = [c for c in a.codes.split(",") if c] or None
    kinds = [k for k in a.kinds.split(",") if k] or None
    res, games = run_all(codes, kinds, a.trials or None, a.workers, a.keep)
    part = bool(codes or kinds or a.trials)
    path = D.RESULTS_DIR / f"{RESULT_NAME}.json"
    if a.check and not part:
        old = json.loads(path.read_text(encoding="utf-8"))
        same = comparable(old) == json.loads(json.dumps(comparable(res)))
        print("results file equals a fresh run" if same else "results file DIFFERS from a fresh run")
        return 0 if same else 1
    if not part:
        D.write_public_result(RESULT_NAME, res, forbidden=games.forbidden_strings())
        print(f"wrote {path}")
    s = res
    print(json.dumps({"scope": {k: s["scope"][k] for k in ("games", "trials_run", "trials_not_applicable", "trials_in_error", "control_trials")},
                      "versions": s["versions"], "diff": {k: v for k, v in s["diff"].items() if k != "fields_changed_by_kind"},
                      "equality": s["equality"], "reach": {k: v for k, v in s["reach"].items() if not k.startswith("share_recomputed_by")},
                      "old_version": s["old_version"], "as_of_known": s["as_of_known"], "lineage": s["lineage"],
                      "stat_corrections": s["stat_corrections"], "pipeline": s["pipeline"], "errors": s["errors"][:10], "timing": s["timing"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
