"""Item 3 of the data-platform pack (row lineage, R-EN-19, R-DQ-04, R-EN-09, R-RR-01): the reference prototype.

Usage:
  python tools/specgen/platform/lineage.py --run                 # every held game; private lakes + results/platform_test/lineage.json
  python tools/specgen/platform/lineage.py --run --codes P01,P02 # a part; prints, writes no result file
  python tools/specgen/platform/lineage.py --check               # run again and compare with the results file (timing left out)
  python tools/specgen/platform/lineage.py --made-up             # the two hand-built games only (no private data); prints the trace

What it proves (config/data_platform.yaml, block lineage):
  N-EN-33   the stage graph of the pack equals what the code declares; which code files and config keys a stage
            really reaches is measured (a static walk of the code, a recorder on the two harness configs);
  N-RR-11   one complete run record per stage execution (ok, skipped_cached, failed), with the code files and the
            config values behind its two version ids stored once under those ids;
  ALG-LN-1  the runner of items 2 and 4, wrapped: every input names the partition it was read from, the pointers of
            one game move together or not at all, a second run is planned from the run records without reading data;
  ALG-LN-2  the lineage of a row, resolved inside one snapshot down to the raw row and the bytes of the raw file;
  ALG-LN-3  the 1 % test on every table of the stage graph, and the cross-check of the range and rule classes
            against a brute-force list: every input row deleted once, the stage run again, the changed outputs noted;
  ALG-LN-4  the tamper test (a bit of a stored raw file, a bit of a received body, a bit of a partition);
  ALG-LN-5  "why is this number what it is" for a served metric value;
  ALG-LN-6  the storage cost of lineage per row, and of the rejected edge table.

The pipeline is the one of items 1, 2 and 4, unchanged: raw pull -> pbp_plays -> events -> state fold -> game gate ->
possessions and chances -> lineup stints -> box rows -> metric value (query_layer.py), with the corrections of
pbp_versions.py as second pulls. This file adds what lineage needs around it and nothing inside it:
  - the source files of the game row and of the official box are stored in the raw store like a pull, and the ingest
    manifests name them;
  - the stage functions are wrapped (lineage_stages): the `games` input names its partition, a failure leaves a record;
  - the lake is a subclass (Lake): complete run records, one document per version id, pointers of one game that move
    together, a snapshot log.
Changed in the files of items 2 and 4 for this (all small, all named in the pack, prototype.changes_in_other_prototypes):
query_layer.run_ingest takes `source`; a run record of pbp_versions.py holds its start and its end and the parse is
timed whole; the diff and the change sets write a run record; the declared code files and config keys of the stages
were completed after the two declaration checks of this file found what was missing.

Evidence code of the build freeze: nothing here is production code and nothing is imported by src/.
Row-level outputs go to the private scratch only; the repo gets counts, shares and game codes.
"""
from __future__ import annotations

import argparse
import ast
import gzip
import inspect
import json
import math
import random
import re
import shutil
import subprocess
import sys
import time
import zlib
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "state"))

import dplib as D  # noqa: E402
import fold_all as F  # noqa: E402  (item 1: the adapter around the K09 harness, the game gate)
import k09_fold as K  # noqa: E402  (evidence harness of K09; deleted when production starts)
import pbp_versions as PV  # noqa: E402  (item 4: the lake, the runner, the corrections)
import query_layer as Q  # noqa: E402  (item 2: the stages below the fold, the session, the entry point)

LABEL = "ev-lineage"
RESULT_NAME = "lineage"
PASS, SOURCE = PV.PASS, PV.SOURCE
SIDES = ("home", "away")
ME = "tools/specgen/platform/lineage.py"
DPLIB = "tools/specgen/platform/dplib.py"
LOCKFILE = "uv.lock"
CONSUMER = "lineage_prototype"

_C = {}
VERSION_ROOT = [D.REPO]                     # where stage versions are computed from (versions_from swaps it)


def params(pack=None) -> dict:
    """The params of the pack this prototype reads, by name (never a number written in this file)."""
    if "params" not in _C or pack is not None:
        allp = D.params(pack or D.load_pack())
        names = ("lineage_sample_share", "lineage_sample_min_rows", "lineage_sample_seed", "lineage_max_hops", "lineage_overhead_cap_share",
                 "skip_time_share", "tamper_trials", "run_time_tolerance_share")
        _C["params"] = {n: allp[n]["value"] for n in names if n in allp}
    return _C["params"]


def scratch() -> Path:
    """Private scratch of this prototype (dplib.scratch_dir refuses the hyphen of the label; same guard used)."""
    d = D.ensure_private(D.private_root() / "work" / D.SCRATCH_DATE / LABEL)
    d.mkdir(parents=True, exist_ok=True)
    return d


# =========================================================================================== the stage graph (N-EN-33)
# One table of every stage the runner knows: the stages of item 2, the parse, the diff and the change sets of item 4,
# and the registration of a raw file (this file and the raw store of item 4).
INGEST = {"games_ingest": "games", "team_box_ingest": "games_teams", "player_box_ingest": "games_players"}     # stage -> endpoint
INGEST_TABLES = ("games", "team_box", "player_box")
REGISTER = "raw_register"
STAGE_TABLE = {
    REGISTER: {"writes": ("raw_pulls",), "config": [], "code": (ME, PV.ME, "tools/specgen/platform/fold_all.py", DPLIB)},
    **{k: PV.STAGES[k] for k in ("pbp_parse", "pbp_diff", "change_sets")},
    **Q.STAGES,
}
# The functions a stage runs (for the static walk). Every stage writes through the one partition writer.
STAGE_FUNCS = {
    REGISTER: lambda: [PV.Lake.store_raw, register_source],
    "pbp_parse": lambda: [PV.parse_pull, PV.parse_key],
    "pbp_diff": lambda: [PV.diff_versions],
    "change_sets": lambda: [PV.propagate, PV.change_rows, PV.rescore],
    "games_ingest": lambda: [Q.run_ingest], "team_box_ingest": lambda: [Q.run_ingest], "player_box_ingest": lambda: [Q.run_ingest],
}
NOT_A_RUNNER_STAGE = ("metric_serving",)      # a query, not a stored output: its record is metric_value_log


def config_refs(texts) -> list:
    """The config entries of a pack stage -> sorted [(path, (keys...) or None)]. 'path: k1, k2' or 'path' (whole file)."""
    out = []
    for t in texts or []:
        path, _, keys = str(t).partition(":")
        out.append((path.strip(), tuple(sorted(k.strip() for k in keys.split(",") if k.strip())) or None))
    return sorted(out, key=lambda r: r[0])


def code_declares(sid: str, table=None) -> dict:
    st = (table or STAGE_TABLE)[sid]
    return {"writes": sorted(st["writes"]), "code": sorted(st["code"]),
            "config": sorted(((str(p), tuple(sorted(k)) if k else None) for p, k in st["config"]), key=lambda r: r[0])}


def graph_checks(pack=None, lake=None) -> dict:
    """ACC-DP-LN-3: the graph is sound (cycles, writers, sources) and it says what the code declares. With a lake:
    every input table a run record names is a declared read of its stage."""
    pack = pack or D.load_pack()
    g = pack["lineage"]["stage_graph"]
    stages = {s["id"]: s for s in g["stages"]}
    faults = D._check_stage_graph(pack)
    differ = {}
    for sid, s in stages.items():
        if sid in NOT_A_RUNNER_STAGE:
            continue
        if sid not in STAGE_TABLE:
            differ[sid] = ["not in the code"]
            continue
        c = code_declares(sid)
        d = [k for k, v in (("writes", sorted(s["writes"])), ("code", sorted(s["code"])), ("config", config_refs(s["config"]))) if v != c[k]]
        if d:
            differ[sid] = d
    only_code = sorted(set(STAGE_TABLE) - set(stages))
    out = {"stages": len(stages), "tables_written": sum(len(s["writes"]) for s in stages.values()),
           "cycles": sum("cycle" in f for f in faults), "tables_with_two_writers": sum("is written by" in f for f in faults),
           "reads_without_writer_or_source": sum("which no stage writes" in f for f in faults),
           "undefined_lineage_class": sum("lineage_class" in f for f in faults),
           "stages_that_differ_from_the_code": differ, "stages_only_in_the_code": only_code,
           "longest_chain_of_stages": longest_chain(pack)}
    if lake is not None:
        seen = defaultdict(set)
        for r in RunIndex(lake).docs:
            for i in r["inputs"]:
                t = (i.get("source") or {}).get("table")
                if t:
                    seen[r["stage"]].add(t)
        for p in lake.partitions(["pbp_diffs", "change_sets", "stat_corrections"]):
            table, key = _part_of(lake, p)[:2]
            for i in lake.manifest(table, key)["inputs"]:
                seen[PV.TABLES[table]["stage"]].add(i["source"]["table"])
        out["reads_seen_in_runs_but_not_declared"] = {s: sorted(t - set(stages[s]["reads"])) for s, t in sorted(seen.items())
                                                      if s in stages and t - set(stages[s]["reads"])}
        out["reads_declared_but_never_seen"] = {s: sorted(set(st["reads"]) - seen[s]) for s, st in sorted(stages.items())
                                                if s not in NOT_A_RUNNER_STAGE and s in seen and set(st["reads"]) - seen[s]}
    return out


def longest_chain(pack=None) -> dict:
    """The longest path of the stage graph, counted in stages from a source to the last stage (the depth of lineage)."""
    g = (pack or D.load_pack())["lineage"]["stage_graph"]
    writer = {t: s["id"] for s in g["stages"] for t in s["writes"]}
    by = {s["id"]: s for s in g["stages"]}
    memo = {}

    def depth(sid):
        if sid not in memo:
            ups = [depth(writer[t]) for t in by[sid]["reads"] if t in writer and writer[t] != sid]
            memo[sid] = max(ups, key=len, default=[]) + [sid]
        return memo[sid]

    best = max((depth(s) for s in by), key=len)
    return {"stages": len(best), "chain": best}


# ------------------------------------------------------------------- what a stage really reaches (DD-LN-5, DD-LN-4)
def _rel(path) -> str | None:
    try:
        return str(Path(path).resolve().relative_to(D.REPO.resolve()))
    except (ValueError, TypeError):
        return None


def _module_assigns(mod) -> dict:
    """{global name: the AST of the value it is assigned at module level} of one repo module."""
    ck = ("assign", mod.__name__)
    if ck not in _C:
        out = {}
        for node in ast.parse(Path(mod.__file__).read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    for n in ast.walk(t):
                        if isinstance(n, ast.Name):
                            out[n.id] = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
                out[node.target.id] = node.value
        _C[ck] = out
    return _C[ck]


def code_reach(funcs, why=None) -> set:
    """Repo files a set of functions can reach, by name: the globals a function names, the attributes it takes from a
    repo module it names, the classes it names (all their methods), and the module-level values those names are
    assigned from. Conservative: an attribute name counts for every repo module the function names. The stage tables
    are not entered (they name every stage function). why: a dict that receives, per file, the first chain of names
    that reached it."""
    files, seen = set(), set()
    stack = [(f, None, (getattr(f, "__qualname__", "?"),)) for f in funcs]
    tables = ("STAGES", "STAGE_TABLE", "STAGE_FUNCS", "PIPELINE")

    def codes(code):
        yield code
        for c in code.co_consts:
            if inspect.iscode(c):
                yield from codes(c)

    def follow_names(names, mod, chain):
        g = vars(mod)
        mods = [g[n] for n in names if inspect.ismodule(g.get(n)) and _rel(getattr(g[n], "__file__", None))]
        for n in sorted(names):
            if n in tables:
                continue
            if n in g and not inspect.ismodule(g[n]):
                stack.append((g[n], (mod, n), chain + (n,)))
            for m in mods:
                if hasattr(m, n) and not inspect.ismodule(getattr(m, n)):
                    stack.append((getattr(m, n), (m, n), chain + (f"{m.__name__}.{n}",)))

    def reached(f, chain):
        files.add(f)
        if why is not None:
            why.setdefault(f, " > ".join(chain))

    while stack:
        obj, owner, chain = stack.pop()
        obj = getattr(obj, "__func__", obj)
        obj = getattr(obj, "__wrapped__", obj)
        if inspect.isfunction(obj) or inspect.isclass(obj):
            mod = sys.modules.get(obj.__module__)
            f = _rel(getattr(mod, "__file__", None)) if mod else None
            if f is None or id(obj) in seen:
                continue
            seen.add(id(obj))
            reached(f, chain)
            if inspect.isclass(obj):
                for k, v in vars(obj).items():
                    v = v.fget if isinstance(v, property) else getattr(v, "__func__", v)
                    if inspect.isfunction(v):
                        stack.append((v, None, chain + (f"{obj.__name__}.{k}",)))
                continue
            follow_names({n for c in codes(obj.__code__) for n in c.co_names}, mod, chain)
        elif owner is not None:                                        # a module-level value: where it is defined
            mod, name = owner
            f = _rel(getattr(mod, "__file__", None))
            if f is None or (mod.__name__, name) in seen:
                continue
            seen.add((mod.__name__, name))
            reached(f, chain)
            node = _module_assigns(mod).get(name)
            if node is not None:
                follow_names({n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}, mod, chain)
    return files


def code_audit(table=None) -> dict:
    """Per stage: files reached but not declared (a change there would not re-key the stage), declared but not reached."""
    table = table or STAGE_TABLE
    out = {}
    for sid, st in table.items():
        funcs = STAGE_FUNCS[sid]() if sid in STAGE_FUNCS else [st["inputs"], st["run"]]
        why = {}
        reach = code_reach([getattr(f, "lineage_wraps", f) for f in funcs] + [PV.Lake.write_partition], why)
        out[sid] = {"declared": len(st["code"]), "reached": len(reach), "reached_not_declared": sorted(reach - set(st["code"])),
                    "declared_not_reached": sorted(set(st["code"]) - reach), "_why": {f: why[f] for f in sorted(reach - set(st["code"]))}}
    return out


class _Recorder(dict):
    """A config mapping that notes which of its keys are read ('*' = all of them, by iteration)."""

    def __init__(self, data, log, prefix):
        super().__init__(data)
        self._log, self._prefix = log, prefix

    def __getitem__(self, k):
        self._log.add(self._prefix + str(k))
        return super().__getitem__(k)

    def get(self, k, default=None):
        self._log.add(self._prefix + str(k))
        return super().get(k, default)

    def __contains__(self, k):
        self._log.add(self._prefix + str(k))
        return super().__contains__(k)

    def __iter__(self):
        self._log.add(self._prefix + "*")
        return super().__iter__()

    def keys(self):
        self._log.add(self._prefix + "*")
        return super().keys()

    def items(self):
        self._log.add(self._prefix + "*")
        return super().items()

    def values(self):
        self._log.add(self._prefix + "*")
        return super().values()


SM_FILE, INV_FILE = "config/state_machine.yaml", "config/invariants.yaml"


def config_audit(lake, game: dict) -> dict:
    """Per stage below the parse: the keys of the two harness configs it reads when it runs on one game, against the
    keys it declares. The harness reads its config through two mappings; both are wrapped by a recorder for the run."""
    sm, const = F.harness()
    log = set()
    saved = dict(F._H), PV._C.pop("len", None)
    F._H["sm"], F._H["const"] = _Recorder(sm, log, SM_FILE + ": "), _Recorder(const, log, INV_FILE + ": constants.")
    out = {}
    try:
        gid = game["game_id"]
        ctx = PV.Ctx(lake, game)
        ctx.keys["pbp_plays"] = lake.pointer_lines("pbp_plays", gid)[-1]["output_key"]
        ctx.rows["pbp_plays"] = lake.read_partition("pbp_plays", ctx.keys["pbp_plays"], gid)
        for sid in Q.PIPELINE:
            st = Q.STAGES[sid]
            log.clear()
            PV._C.pop("len", None)
            st["inputs"](ctx)
            rows, _ = st["run"](ctx)
            for t in st["writes"]:
                ctx.rows[t], ctx.keys[t] = rows[t], lake.pointer_lines(t, gid)[-1]["output_key"]
            declared = {str(p): (None if not keys else tuple(keys)) for p, keys in st["config"]}

            def covered(read: str) -> bool:
                path, _, key = read.partition(": ")
                if path not in declared:
                    return False
                return declared[path] is None or any(key == d or key.startswith(d + ".") for d in declared[path])

            out[sid] = {"keys_read": len(log), "read_not_declared": sorted(r for r in log if not covered(r))}
    finally:
        F._H.clear()
        F._H.update(saved[0])
        PV._C.pop("len", None)
        if saved[1] is not None:
            PV._C["len"] = saved[1]
    return out


# ============================================================================== versions of a stage, stored by their id
def code_doc(files, root=None) -> dict:
    """The parts dplib.code_version hashes: [repo path, sha256] per declared file, and the lockfile's sha256."""
    root = Path(root or VERSION_ROOT[0])
    lock = root / LOCKFILE
    return {"files": sorted([str(f), D.file_sha256(root / f)] for f in files), "lockfile_sha256": D.file_sha256(lock) if lock.exists() else None}


def _parsed(path: Path):
    """One config file parsed, once per content."""
    data = path.read_bytes()
    ck = ("yaml", D.sha256_hex(data))
    if ck not in _C:
        _C[ck] = yaml.load(data.decode("utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    return _C[ck]


def config_doc(refs, root=None) -> dict:
    """The parsed values dplib.config_hash hashes: {config path: the whole file, or {declared key: value}}."""
    root = Path(root or VERSION_ROOT[0])
    doc = {}
    for path, keys in sorted(refs, key=lambda r: str(r[0])):
        parsed = _parsed(root / path)
        doc[str(path)] = parsed if not keys else {k: D.dig(parsed, k) for k in sorted(keys)}
    return doc


def id_of_code_doc(doc: dict) -> str:
    return D.det_id("cv", doc["files"], doc["lockfile_sha256"])


def id_of_config_doc(doc: dict) -> str:
    return D.det_id("cf", doc)


def git_state(files) -> dict:
    """Commit of the repo and how many of the declared files are not at that commit (changed or untracked).
    Information only: never part of a key (DD-LN-5). One call of git per process."""
    if Path(VERSION_ROOT[0]).resolve() != D.REPO.resolve():
        return {"commit": None, "files_not_at_commit": None}
    if "git" not in _C:
        _C["git"] = (None, None)
        try:
            head = subprocess.run(["git", "-C", str(D.REPO), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20)
            st = subprocess.run(["git", "-C", str(D.REPO), "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True, timeout=20)
            if head.returncode == 0 and st.returncode == 0:
                _C["git"] = (head.stdout.strip(), {ln[3:].strip().strip('"') for ln in st.stdout.splitlines() if ln.strip()})
        except (OSError, subprocess.SubprocessError):
            pass
    commit, dirty = _C["git"]
    return {"commit": commit, "files_not_at_commit": None if dirty is None else sum(1 for f in files if str(f) in dirty)}


@contextmanager
def versions_from(root):
    """Stage versions are computed from, and the stages are handed the config of, another root (a private copy of the
    declared code and config files with one change in it). Used by the selective re-run test; nothing in the repo is
    touched. On exit everything is as before."""
    root = Path(root)
    saved = (D.code_version, D.config_hash, VERSION_ROOT[0], dict(F._H), {k: v for k, v in PV._C.items()}, {k: v for k, v in Q._C.items()}, K.PBP_DIMS)
    D.code_version = lambda files, repo=root, lockfile=LOCKFILE: saved[0](files, repo, lockfile)
    D.config_hash = lambda refs, repo=root: saved[1](refs, repo)
    VERSION_ROOT[0] = root
    try:
        for k in [k for k in PV._C if k == "len" or (isinstance(k, tuple) and k[0] == "ver")]:
            del PV._C[k]
        F._H["sm"], F._H["const"] = K.load_machine(root / SM_FILE), K.load_constants(root / INV_FILE)
        pack = D.load_pack(root / Q.PACK_PATH)
        Q._C["gate"] = (F.gate_params(pack), F.break_classes(pack))
        yield root
    finally:
        D.code_version, D.config_hash, VERSION_ROOT[0] = saved[0], saved[1], saved[2]
        F._H.clear()
        F._H.update(saved[3])
        PV._C.clear()
        PV._C.update(saved[4])
        Q._C.clear()
        Q._C.update(saved[5])
        K.PBP_DIMS = saved[6]


def shadow_root(name: str, where: Path) -> Path:
    """A private copy of every declared code and config file (and the lockfile) under `where`/<name>."""
    root = D.ensure_private(Path(where) / name)
    if root.exists():
        shutil.rmtree(root)
    files = {LOCKFILE, Q.PACK_PATH, SM_FILE, INV_FILE}
    for st in STAGE_TABLE.values():
        files |= set(st["code"]) | {str(p) for p, _ in st["config"]}
    for f in sorted(files):
        src = D.REPO / f
        if src.exists():
            D.atomic_write(root / f, src.read_bytes())
    return root


# ==================================================================================== the lake with complete run records
POINTER_KEYS = ("table_name", "game_id", "pass", "output_key", "supersedes_output_key", "set_at_utc", "known_from_utc", "reason", "set_by_run_id")
def run_fields() -> tuple:
    """(columns of a run record, fields of one input, fields of one output) as schema/platform_changes.yaml names
    them (new table stage_runs). The record this file writes is checked against the spec, not against itself."""
    if "run_fields" not in _C:
        cols = {c["column"]: c for c in D.load_changes()["new_tables"]["stage_runs"]["columns"]}
        _C["run_fields"] = (tuple(cols), tuple(D.struct_fields(cols["inputs"]["type"])), tuple(D.struct_fields(cols["outputs"]["type"])))
    return _C["run_fields"]


class Lake(PV.Lake):
    """The lake of item 4 with what lineage needs around the same files:
    - write_run completes every run record to the fields of N-RR-11 and stores the code files and the config values
      behind its two version ids once, under those ids (catalog/versions/);
    - store_raw and register_source write a run record for the registration of a raw file;
    - transaction(): the pointer moves of one game are appended together, or not at all when a stage fails;
    - snapshots are logged by id (catalog/snapshots.jsonl), so a lineage handle can be opened again."""

    def __init__(self, root, table=None, base_stages=None):
        super().__init__(root)
        self.table = table or STAGE_TABLE
        self.base_stages = base_stages or Q.STAGES          # the stage functions the runner is handed, before wrapping
        self._pending = None
        self._pulls = None
        self._stages = None
        self._parts = None

    # -- the stage table the runner is handed (lineage_stages) -----------------------------------------------------
    def stages(self) -> dict:
        if self._stages is None:
            self._stages = lineage_stages(self)
        return self._stages

    # -- the list of partitions, kept instead of walked -----------------------------------------------------------
    # The runner of item 4 counts the partitions of the lake before and after every pull by walking the folder tree.
    # That walk grows with the lake and sits in no run record; here the list is read once and kept up on every write.
    def partitions(self, tables=None) -> list:
        if self._parts is None:
            self._parts = {p: p.relative_to(self.root).parts[1] for p in super().partitions()}
        return sorted(p for p, t in self._parts.items() if tables is None or t in tables)

    def write_partition(self, table, key, game_id, rows, cv, cf, inputs, run_id, counts=None) -> list:
        out = super().write_partition(table, key, game_id, rows, cv, cf, inputs, run_id, counts)
        if self._parts is not None:
            self._parts[self.part_path(table, key, game_id)] = table
        return out

    # -- pointers of one run move together ---------------------------------------------------------------------------
    @contextmanager
    def transaction(self):
        if self._pending is not None:              # already inside one
            yield self
            return
        self._pending = []
        try:
            yield self
        except BaseException:
            self._pending = None                   # a failed run moves no pointer (ALG-LN-1 step 8)
            raise
        lines, self._pending = self._pending, None
        now = D.utc_now_iso()
        for table, gid, line in lines:
            p = self.root / "catalog" / "current_pointers" / table / f"game_id={gid}" / f"pass={PASS}.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(line, set_at_utc=now), sort_keys=True) + "\n")

    def pointer_lines(self, table, game_id) -> list:
        base = super().pointer_lines(table, game_id)
        return base + [ln for t, g, ln in (self._pending or ()) if t == table and g == game_id]

    def set_pointer(self, table, game_id, key, known_from_utc, reason, run_id) -> bool:
        if self._pending is None:
            return super().set_pointer(table, game_id, key, known_from_utc, reason, run_id)
        lines = self.pointer_lines(table, game_id)
        cur = lines[-1]["output_key"] if lines else None
        if cur == key:
            return False
        self._pending.append((table, game_id, {"table_name": table, "game_id": game_id, "pass": PASS, "output_key": key,
                                               "supersedes_output_key": cur, "set_at_utc": None, "known_from_utc": known_from_utc,
                                               "reason": reason, "set_by_run_id": run_id}))
        return True

    # -- versions, stored once under their id ------------------------------------------------------------------------
    def version_doc(self, vid: str):
        p = self.root / "catalog" / "versions" / f"{vid}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def note_versions(self, sid: str) -> tuple:
        st = self.table[sid]
        cv, cf = PV.stage_versions(sid, self.table)
        ck = ("noted", str(self.root), cv, cf)
        if ck not in _C:
            for vid, make, fn in ((cv, lambda: code_doc(st["code"]), id_of_code_doc), (cf, lambda: config_doc(st["config"]), id_of_config_doc)):
                p = self.root / "catalog" / "versions" / f"{vid}.json"
                if not p.exists():
                    doc = make()
                    assert fn(doc) == vid, f"{sid}: the stored parts of {vid} do not give its id"
                    D.atomic_write(p, (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
            _C[ck] = True
        return cv, cf

    # -- run records ---------------------------------------------------------------------------------------------------
    def write_run(self, doc: dict) -> None:
        super().write_run(self.complete(doc))

    def complete(self, doc: dict) -> dict:
        """A record as the runner of item 4 writes it -> the record of N-RR-11: every input with its kind, its source
        and the rows of the partition it was cut from; every output with rows, bytes and hashes; the game; the commit."""
        sid, key = doc["stage"], doc.get("output_key")
        self.note_versions(sid)
        mans = {o["table"]: self.manifest(o["table"], key) for o in doc["outputs"] if key and o["table"] in PV.TABLES}
        ins = []
        for i in doc["inputs"]:
            src = dict(i.get("source") or {})
            man = self.manifest(src["table"], src["output_key"]) if src.get("output_key") and src.get("table") in PV.TABLES else None
            raw = bool(src.get("pull_id")) or src.get("table") in ("raw_file", "raw_pulls") or "file" in src
            ins.append({"name": i["name"], "key": i["slice_hash"], "kind": "raw_file" if raw else "slice", "n_rows": man["n_rows"] if man else None,
                        "source": src})
        outs = []
        for o in doc["outputs"]:
            m = mans.get(o["table"]) or {}
            outs.append({**o, "output_key": key, "n_rows": o.get("n_rows"), "bytes": m.get("bytes"),
                         "content_hash": m.get("content_hash"), "file_sha256": m.get("file_sha256")})
        gid = doc.get("game_id") or next((m["game_id"] for m in mans.values() if m), None)
        git = git_state(self.table[sid]["code"])
        return {"run_id": doc["run_id"], "stage": sid, "dag_node": f"{sid}:{gid}" if gid else sid, "game_id": gid, "status": doc["status"],
                "started_utc": doc["started_utc"], "finished_utc": doc["finished_utc"], "duration_s": doc["duration_s"],
                "cpu_s": doc["cpu_s"], "gpu_s": doc["gpu_s"], "api_calls": doc["api_calls"], "cost_usd": doc["cost_usd"],
                "code_version": doc["code_version"], "config_hash": doc["config_hash"], "git_commit": git["commit"],
                "n_code_files_not_at_commit": git["files_not_at_commit"], "output_key": key, "inputs": ins, "outputs": outs,
                "counts": doc.get("counts") or {}, "error": doc.get("error"), "planned": bool(doc.get("planned"))}

    def fail(self, sid: str, game_id, error: BaseException, t0, c0, inputs=(), key=None) -> None:
        doc = PV.run_record(sid, "failed", key, list(inputs), [], t0, c0, stages=self.table)
        doc.update(error=f"{type(error).__name__}: {error}"[:500], game_id=game_id)
        self.write_run(doc)

    # -- raw files --------------------------------------------------------------------------------------------------------
    def pulls(self) -> dict:
        if self._pulls is None:
            self._pulls = {p["pull_id"]: p for p in self.cat("raw_pulls")}
        return self._pulls

    def store_raw(self, game_id, body, fetched_at_utc, headers, http_status, request_key, schedule_slot) -> dict:
        t0, c0 = time.perf_counter(), time.process_time()
        row = super().store_raw(game_id, body, fetched_at_utc, headers, http_status, request_key, schedule_slot)
        if self._pulls is not None:
            self._pulls[row["pull_id"]] = row
        self._registered(row, t0, c0, game_id)
        return row

    def _registered(self, row, t0, c0, game_id=None) -> None:
        doc = PV.run_record(REGISTER, "ok", None, [("response", row["sha256"], {"file": "the response as received", "bytes": row["bytes"]})],
                            [{"table": "raw_pulls", "n_rows": 1, "pull_id": row["pull_id"]}], t0, c0, stages=self.table)
        doc["game_id"] = game_id
        self.write_run(doc)

    def register_source(self, src: "Source") -> dict:
        return register_source(self, src)

    # -- snapshots ----------------------------------------------------------------------------------------------------------
    def log_snapshot(self, snapshot_id: str, bound: dict, as_of) -> None:
        """catalog/snapshots.jsonl: the outputs a snapshot id stands for. Without it the id is a hash nobody can open."""
        if snapshot_id in self.snapshots():
            return
        row = {"snapshot_id": snapshot_id, "as_of_known_utc": None if as_of == "latest" else as_of, "logged_utc": D.utc_now_iso(),
               "bound": sorted([t, g, PASS, k] for (t, g), k in bound.items())}
        self.cat_append("snapshots", row)
        _C.pop(("snapshots", str(self.root)), None)

    def snapshots(self) -> dict:
        ck = ("snapshots", str(self.root))
        if ck not in _C:
            _C[ck] = {r["snapshot_id"]: r for r in self.cat("snapshots")}
        return _C[ck]


def _part_of(lake, path) -> tuple:
    """A partition file -> (table, output key, game id)."""
    rel = Path(path).relative_to(lake.root).parts
    return rel[1], rel[3].split("=", 1)[1], rel[4].split("=", 1)[1]


# ------------------------------------------------------------------------------------------- source files (game row, box)
@dataclass
class Source:
    """One raw file other than a play-by-play pull, and where the rows of one game sit in it. Private; prints its endpoint."""
    endpoint: str
    request_key: str = field(repr=False)
    body: bytes = field(repr=False)
    fetched: str = field(repr=False)
    headers: dict | None = field(repr=False, default=None)
    address: list = field(repr=False, default_factory=list)       # positions in the file's top-level list


def register_source(lake: Lake, src: Source) -> dict:
    """Store a source file in the raw store and write its raw_pulls row, once per (endpoint, request, fetch time,
    bytes). -> the raw_pulls row. The layout is the one of the play-by-play pulls."""
    t0, c0 = time.perf_counter(), time.process_time()
    sha = D.sha256_hex(src.body)
    pull_id = D.det_id("pl", SOURCE, src.endpoint, src.request_key, src.fetched, sha)
    if pull_id in lake.pulls():
        return lake.pulls()[pull_id]
    day = src.fetched[:10].split("-")
    rel = Path("raw") / SOURCE / src.endpoint / day[0] / day[1] / day[2] / f"{re.sub(r'[-:.]', '', src.fetched)}_{sha[:12]}.json.gz"
    if not (lake.root / rel).exists():
        D.atomic_write(lake.root / rel, gzip.compress(src.body, mtime=0))
    row = {"pull_id": pull_id, "source": SOURCE, "endpoint": src.endpoint, "game_id": None, "request_key": src.request_key,
           "fetched_at_utc": src.fetched, "schedule_slot": "source_file", "http_status": 200, "sha256": sha, "body_path": str(rel),
           "bytes": len(src.body), "etag": (src.headers or {}).get("etag"), "headers": src.headers, "has_headers": src.headers is not None}
    lake.cat_append("raw_pulls", row)
    lake.pulls()[pull_id] = row
    lake._registered(row, t0, c0)
    return row


def derive(stage: str, file_rows: list, address: list, game_id: str) -> list:
    """The stored rows of one ingest stage, made again from the raw file and the address the manifest names."""
    if stage == "games_ingest":
        rec = file_rows[address[0]]
        return [Q.games_row(F.neutral_game(rec), rec)]
    if stage == "team_box_ingest":
        t = file_rows[address[0]]
        return [Q.team_box_row(game_id, t["teamId"], t["teamStats"], t.get("gameMinutes")),
                Q.team_box_row(game_id, t["opponentId"], t["opponentStats"], t.get("gameMinutes"))]
    if stage == "player_box_ingest":
        return [Q.player_box_row(game_id, file_rows[i]["teamId"], p) for i in address for p in file_rows[i].get("players") or []]
    raise KeyError(stage)


def _held_file(path) -> tuple:
    """(bytes, parsed rows, fetch time, headers) of one private file, read once."""
    ck = ("file", str(path))
    if ck not in _C:
        data = Path(path).read_bytes()
        hp = Path(path).with_suffix(".headers")
        headers, _ = PV.read_headers(hp if hp.exists() else None)
        _C[ck] = (data, json.loads(data.decode("utf-8")), PV.fetched_at(headers, path), headers)
    return _C[ck]


def held_sources(ref, gi) -> dict:
    """{ingest stage: Source} of one held game: the files item 2 read its game row and official box from, and where
    the game sits in each. The rows made again from the file must equal the rows item 2 built, or this raises."""
    cbbd = D.private_root() / "data" / "licensed" / "cbbd"
    gid = gi.game["game_id"]
    out = {}
    found = None
    for f in sorted(cbbd.glob("*/[0-9][0-9]_games_msu*.json")):                       # the rule of fold_all.game_record
        try:
            rows = _held_file(f)[1]
        except (OSError, ValueError):
            continue
        for i, g in enumerate(rows):
            if isinstance(g, dict) and g.get("id") == ref.cbbd_game_id and "homePoints" in g:
                found = (f, i)
    picks = {"games_ingest": (found[0], [found[1]]) if found else None}
    for stage, pattern, have in (("team_box_ingest", "*/[0-9][0-9]_games_teams*.json", gi.team_box),
                                 ("player_box_ingest", "*/[0-9][0-9]_games_players*.json", gi.player_box)):
        files = sorted(cbbd.glob(pattern))
        if not have or not files:
            continue
        idx = [i for i, r in enumerate(_held_file(files[-1])[1]) if isinstance(r, dict) and r.get("gameId") == ref.cbbd_game_id]
        picks[stage] = (files[-1], idx[-1:] if stage == "team_box_ingest" else idx) if idx else None
    want = {"games_ingest": [gi.games_row], "team_box_ingest": gi.team_box, "player_box_ingest": gi.player_box}
    for stage, pick in picks.items():
        if pick is None:
            continue
        data, rows, fetched, headers = _held_file(pick[0])
        src = Source(INGEST[stage], f"file={Path(pick[0]).parent.name}/{Path(pick[0]).name}", data, fetched, headers, pick[1])
        if D.canonical_json(derive(stage, rows, src.address, gid)) != D.canonical_json(want[stage]):
            raise ValueError(f"{ref.code}: the rows of {stage} made again from the source file differ from the rows item 2 built")
        out[stage] = src
    return out


# ------------------------------------------------------------------------------------------ the two hand-built games
def _nest(flat: dict) -> dict:
    """Flat made-up box numbers -> the nested shape of the source's box rows."""
    g = flat.get
    return {"points": {"total": g("points", 0), "largestLead": g("largest_lead", 0)}, "fieldGoals": {"made": g("fgm", 0), "attempted": g("fga", 0)},
            "threePointFieldGoals": {"made": g("fg3m", 0), "attempted": g("fg3a", 0)}, "freeThrows": {"made": g("ftm", 0), "attempted": g("fta", 0)},
            "rebounds": {"offensive": g("oreb", 0), "defensive": g("dreb", 0)}, "assists": g("ast", 0), "steals": g("stl", 0), "blocks": g("blk", 0),
            "turnovers": {"total": g("tov", 0), "teamTotal": 0}, "fouls": {"total": g("pf", 0), "technical": 0, "flagrant": 0},
            "possessions": g("possessions", 7)}


def made_up_inputs() -> tuple:
    """Two hand-built games with made-up teams, players and text, and their source files in the source's shape:
    the game of tests/platform/test_pbp_versions.py (with a made-up official box that says 3 assists where the
    play-by-play gives 2), and its mirror with one shot removed (no official box: served from the fold).
    -> ([GameInput, GameInput], {code: {ingest stage: Source}}). Needs no private data."""
    sys.path.insert(0, str(D.REPO / "tests" / "platform"))
    import test_pbp_versions as T                                                      # the hand-built play rows

    t0, t1 = "2030-01-02T03:04:05.000000Z", "2030-01-09T03:04:05.000000Z"
    gm, pm = F.mirror_input(T.GAME, T.clean_game())
    body1 = T.body(T.clean_game())
    body2 = PV.synthetic("T02", "remove_made_shot", 0, T.body(pm))[0]
    last = json.loads(body2)[-1]

    def rec(n, gid, home, away, hs, as_, tip):
        return {"id": n, "sourceId": gid, "season": 2030, "seasonType": "regular", "status": "final", "startDate": tip, "homeTeamId": home,
                "awayTeamId": away, "homePoints": hs, "awayPoints": as_, "neutralSite": False, "homePeriodPoints": [1, 1], "conferenceGame": None}

    recs = [rec(1, "G1", T.HOME_ID, T.AWAY_ID, 9, 4, "2030-01-01T00:00:00.000Z"),
            rec(2, "G2", gm["home_team_id"], gm["away_team_id"], last["homeScore"], last["awayScore"], "2030-01-08T00:00:00.000Z")]
    home = dict(points=9, fgm=4, fga=6, fg3m=1, fg3a=1, oreb=1, dreb=2, ast=3, tov=1, pf=1, largest_lead=5)
    away = dict(points=4, fgm=1, fga=3, ftm=2, fta=2, dreb=1, stl=1, tov=1, largest_lead=1)
    teams = [{"gameId": 1, "teamId": T.HOME_ID, "opponentId": T.AWAY_ID, "gameMinutes": 40, "pace": 70.0, "teamStats": _nest(home), "opponentStats": _nest(away)}]

    def player(pid, minutes, **kw):
        n = _nest(kw)
        return {"athleteId": pid, "minutes": minutes, "starter": pid != 6, "points": kw.get("points", 0), "fieldGoals": n["fieldGoals"],
                "threePointFieldGoals": n["threePointFieldGoals"], "freeThrows": n["freeThrows"], "rebounds": n["rebounds"], "assists": n["assists"],
                "steals": n["steals"], "blocks": n["blocks"], "turnovers": kw.get("tov", 0), "fouls": kw.get("pf", 0)}

    players = [{"gameId": 1, "teamId": T.HOME_ID, "players": [
        player(1, 2), player(2, 40, points=3, fgm=1, fga=2, fg3m=1, fg3a=1, tov=1, ast=2), player(3, 40, points=2, fgm=1, fga=1, dreb=2, pf=1),
        player(4, 40, fga=1, ast=1), player(5, 40, points=2, fgm=1, fga=1, oreb=1), player(6, 38, points=2, fgm=1, fga=1)]}]
    files = {"games_ingest": (recs, t0), "team_box_ingest": (teams, t0), "player_box_ingest": (players, t0)}
    raw = {s: json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8") for s, (rows, _) in files.items()}

    def src(stage, address):
        return Source(INGEST[stage], f"made-up {INGEST[stage]}", raw[stage], files[stage][1], {"etag": 'W/"made-up"'}, address)

    inputs, sources = [], {}
    for n, (code, body, fetched) in enumerate((("T01", body1, t0), ("T02", body2, t1))):
        game = F.neutral_game(recs[n])
        gi = Q.GameInput(code, game, Q.games_row(game, recs[n]), body, fetched, {"etag": f'W/"{n}-x"'}, 200, record_fetched=t0)
        sources[code] = {"games_ingest": src("games_ingest", [n])}
        if n == 0:
            gi.team_box, gi.player_box, gi.box_fetched = derive("team_box_ingest", teams, [0], "G1"), derive("player_box_ingest", players, [0], "G1"), t0
            sources[code].update(team_box_ingest=src("team_box_ingest", [0]), player_box_ingest=src("player_box_ingest", [0]))
        inputs.append(gi)
    return inputs, sources


# ============================================================================================ the runner, wrapped (ALG-LN-1)
def lineage_stages(lake: Lake, base=None) -> dict:
    """The stage table of item 2 as the runner is handed it here. Nothing a stage computes changes; around it:
    - the `games` input names the games partition it was read from (the runner hands the game row in memory, so the
      manifests of items 2 and 4 name the table without a key);
    - a stage that raises leaves a run record with status failed before the error goes on."""
    out = {}
    for sid, st in (base or lake.base_stages).items():
        if "run" not in st:
            out[sid] = st
            continue

        def inputs(ctx, _f=st["inputs"]):
            lines = lake.pointer_lines("games", ctx.game["game_id"])
            res = []
            for n, h, s in _f(ctx):
                if s.get("table") == "games" and "output_key" not in s and lines:
                    s = dict(s, output_key=lines[-1]["output_key"])
                res.append((n, h, s))
            return res

        def run(ctx, _f=st["run"], _sid=sid, _in=inputs):
            t0, c0 = time.perf_counter(), time.process_time()
            try:
                return _f(ctx)
            except Exception as e:
                ins = _in(ctx)
                cv, cf = PV.stage_versions(_sid, out)
                lake.fail(_sid, ctx.game["game_id"], e, t0, c0, ins, D.output_key(_sid, cv, cf, [(n, h) for n, h, _ in ins]))
                e.lineage_recorded = True
                raise

        inputs.lineage_wraps, run.lineage_wraps = st["inputs"], st["run"]
        out[sid] = dict(st, inputs=inputs, run=run)
    return out


def _ingest_rows(gi) -> list:
    return [(sid, rows, when) for sid, rows, when in (("games_ingest", [gi.games_row], gi.record_fetched or gi.fetched),
                                                     ("team_box_ingest", gi.team_box, gi.box_fetched or gi.fetched),
                                                     ("player_box_ingest", gi.player_box, gi.box_fetched or gi.fetched)) if rows]


def build_game(lake: Lake, gi, sources=None, body: bytes | None = None, fetched: str | None = None, slot="first") -> dict:
    """One game into the lake by ALG-LN-1: its source files registered, the game row and the official box ingested,
    then the pull through every stage. body, fetched: another pull of the same game (a correction). The pointers of
    the game move when the last stage has succeeded, or not at all."""
    gid = gi.game["game_id"]
    rep = {"ingest": {}}
    with lake.transaction():
        for sid, rows, when in _ingest_rows(gi):
            s = (sources or {}).get(sid)
            source = None
            if s is not None:
                source = {"table": "raw_pulls", "pull_id": lake.register_source(s)["pull_id"], "address": list(s.address)}
            rep["ingest"][sid] = Q.run_ingest(lake, sid, gid, rows, when, source=source)
        t0, c0 = time.perf_counter(), time.process_time()
        try:
            rep["pull"] = PV.register_pull(lake, gi.game, gi.body if body is None else body, fetched or gi.fetched, gi.headers, gi.http_status,
                                           slot, stages=lake.stages(), pipeline=Q.PIPELINE)
        except Exception as e:
            if not getattr(e, "lineage_recorded", False):              # before the first stage below the parse: the parse failed
                lake.fail("pbp_parse", gid, e, t0, c0)
            raise
    return rep


def build_lake(root, inputs: list, sources=None, fresh=True) -> Lake:
    root = D.ensure_private(root)
    if fresh and root.exists():
        shutil.rmtree(root)
    lake = Lake(root)
    for gi in inputs:
        build_game(lake, gi, (sources or {}).get(gi.code))
    return lake


def correct_game(lake: Lake, gi, sources=None, turn=0) -> dict | None:
    """One synthetic correction of item 4 (ALG-PV-6) as a second pull one day later; the kinds are taken in turn.
    -> {kind, t_before, report}, or None when no kind applies or the corrected file is the same version."""
    kinds = PV.KINDS
    for j in range(len(kinds)):
        kind = kinds[(turn + j) % len(kinds)]
        syn = PV.synthetic(gi.code, kind, 0, gi.body)
        if syn is None:
            continue
        t_before = PV.utc_plus(max(x for x in (gi.fetched, gi.record_fetched, gi.box_fetched) if x), seconds=3600)
        rep = build_game(lake, gi, sources, syn[0], PV.utc_plus(t_before, days=1), slot="t_plus_1d")["pull"]
        if rep["is_change"]:
            return {"kind": kind, "t_before": t_before, "report": rep}
    return None


def rerun(lake: Lake, inputs: list, reason="first_build") -> dict:
    """Every stage of every game run again over what the lake holds (no new pull): ALG-LN-1 as written, with every
    slice hash computed from the data. -> {game code: {stage: status}}."""
    out = {}
    for gi in inputs:
        gid = gi.game["game_id"]
        with lake.transaction():
            st = {}
            for sid, rows, when in _ingest_rows(gi):
                man = lake.manifest(Q.STAGES[sid]["writes"][0], (lake.pointer_lines(Q.STAGES[sid]["writes"][0], gid) or [{}])[-1].get("output_key"))
                st[sid] = Q.run_ingest(lake, sid, gid, rows, when, reason, source=man["inputs"][0]["source"] if man else None)
            known = lake.pointer_lines("pbp_plays", gid)[-1]["known_from_utc"]
            st.update(PV.run_pipeline(lake, gi.game, known, reason, lake.stages(), Q.PIPELINE)[1])
        out[gi.code] = st
    return out


class RunIndex:
    """Every run record of a lake, read once, in the order the runs ended: by run id, and by (stage, output key)."""

    def __init__(self, lake: Lake):
        self.docs = sorted((json.loads(p.read_text(encoding="utf-8")) for p in lake.root.glob("catalog/stage_runs/*/*.json")),
                           key=lambda r: (r["finished_utc"], r["run_id"]))
        self.by_id = {r["run_id"]: r for r in self.docs}
        self.by_output = defaultdict(list)
        for r in self.docs:
            if r["status"] in ("ok", "skipped_cached") and r.get("output_key"):
                self.by_output[(r["stage"], r["output_key"])].append(r)

    @staticmethod
    def upstream(run: dict) -> dict:
        """{input table: output key} of one run (the partitions it read)."""
        return {i["source"]["table"]: i["source"]["output_key"] for i in run["inputs"] if (i.get("source") or {}).get("output_key")}

    def confirms(self, stage: str, key: str, bound: dict) -> bool:
        """A run of the stage gave this output from exactly the partitions `bound` names ({table: key})."""
        return any(all(bound.get(t) == k for t, k in self.upstream(r).items()) for r in self.by_output.get((stage, key), ()))


def rerun_planned(lake: Lake, inputs: list) -> dict:
    """The second run of ALG-LN-1 step 1b: no data is read. A stage is up to date when a run record of the stage with
    today's code version and config hash names, as its inputs, exactly the partitions that are current now; a slice
    hash is a function of the partition it is cut from and of the code that cuts it, so the output key is the one
    that run gave. Anything else falls back to the full run. -> {game code: {stage: status}}; planned skips are
    logged as run records like any other."""
    idx = RunIndex(lake)
    by_stage = defaultdict(list)
    for r in idx.docs:
        if r["status"] in ("ok", "skipped_cached") and r.get("output_key"):
            by_stage[(r["stage"], r.get("game_id"))].append(r)
    out, todo = {}, []
    for gi in inputs:
        gid = gi.game["game_id"]
        cur = {t: (lake.pointer_lines(t, gid) or [{}])[-1].get("output_key") for t in BOUND_TABLES}
        plan = []
        for sid, rows, _ in _ingest_rows(gi):
            table = Q.STAGES[sid]["writes"][0]
            run = next((r for r in reversed(by_stage[(sid, gid)]) if r["output_key"] == cur[table]
                        and (r["code_version"], r["config_hash"]) == PV.stage_versions(sid, lake.table)
                        and r["inputs"][0]["key"] == D.content_hash(rows)), None)
            plan.append((sid, run))
        for sid in Q.PIPELINE:
            writes = Q.STAGES[sid]["writes"]
            run = next((r for r in reversed(by_stage[(sid, gid)]) if all(cur[t] == r["output_key"] for t in writes)
                        and (r["code_version"], r["config_hash"]) == PV.stage_versions(sid, lake.table)
                        and all(cur.get(t) == k for t, k in RunIndex.upstream(r).items())), None)
            plan.append((sid, run))
        if all(run is not None for _, run in plan):
            for sid, run in plan:
                t0, c0 = time.perf_counter(), time.process_time()
                doc = PV.run_record(sid, "skipped_cached", run["output_key"], [(i["name"], i["key"], i["source"]) for i in run["inputs"]],
                                    [{"table": o["table"], "n_rows": o["n_rows"]} for o in run["outputs"]], t0, c0, stages=lake.table)
                doc.update(game_id=gid, planned=True)
                lake.write_run(doc)
            out[gi.code] = {sid: "skipped_cached" for sid, _ in plan}
        else:
            todo.append(gi)
    out.update(rerun(lake, todo))
    return out


BOUND_TABLES = ("pbp_plays",) + Q.SESSION_TABLES


def bind(lake: Lake, as_of="latest", games=None) -> dict:
    """{(table, game id): output key} of one snapshot: the last pointer line known at or before `as_of` (rule X-7)."""
    out = {}
    for gid in games if games is not None else Q.lake_games(lake):
        for table in BOUND_TABLES:
            lines = lake.pointer_lines(table, gid)
            if as_of != "latest":
                lines = [ln for ln in lines if ln["known_from_utc"] <= as_of]
            if lines:
                out[(table, gid)] = lines[-1]["output_key"]
    return out


# ======================================================================================= the lineage of a row (ALG-LN-2)
ROW_ID = {
    "pbp_plays": lambda r: f"{r['source_play_id']}~{r['occurrence']}",
    "games": lambda r: str(r["game_id"]), "team_box": lambda r: str(r["team_id"]), "player_box": lambda r: f"{r['team_id']}:{r['player_id']}",
    "events": lambda r: r["event_id"], "state_transitions": lambda r: r["transition_id"], "state_segments": lambda r: r["segment_id"],
    "game_gate_results": lambda r: str(r["game_id"]), "possessions": lambda r: r["possession_key"], "chances": lambda r: r["chance_key"],
    "lineup_stints": lambda r: r["stint_key"], "team_game_pbp": lambda r: r["row_id"], "player_game_pbp": lambda r: r["row_id"],
}
INGEST_STAGE = {"games": "games_ingest", "team_box": "team_box_ingest", "player_box": "player_box_ingest"}
SUM_COLS = Q.BOX_STATS + ("team_tov",)
WHOLE_GAME_COLS = ("largest_lead", "game_seconds")           # an extreme and a length: every event of the game is an input
TEAM_COLS = SUM_COLS + ("points_by_period", "possessions") + WHOLE_GAME_COLS
PLAYER_COLS = Q.BOX_STATS + ("seconds_played",)
# Columns whose value is carried in from before the row (state at its start, or an ordinal). Their inputs are the
# earlier rows of the game, not the rows of the row's own range (lineage.lineage_classes, carried).
CARRIED = {"possessions": ("possession_id", "score_home_start", "score_away_start", "side"),
           "chances": ("chance_id", "possession_key", "side"),
           "lineup_stints": ("stint_num",)}
CLASS_OF = {"raw_pulls": "file", "pbp_plays": "key", "games": "key", "team_box": "key", "player_box": "key", "pbp_diffs": "key", "events": "key",
            "state_transitions": "key", "state_segments": "key", "game_gate_results": "partition", "possessions": "range", "chances": "range",
            "lineup_stints": "range", "team_game_pbp": "rule", "player_game_pbp": "rule", "change_sets": "key", "stat_corrections": "key",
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
        self.lake, self.runs = lake, RunIndex(lake)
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
            run = self.runs.by_id.get((man or {}).get("first_run_id"))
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
            self._conf[k] = self.s.runs.confirms(PV.TABLES[table]["stage"], self.bound[k], up)
        return self._conf[k]

    def game(self, gid) -> dict:
        """The lookups the range and rule classes need, built once per game from the bound partitions."""
        if gid not in self._game:
            g = {"gid": gid}
            sl = PV.poss_slice(self.rows("state_transitions", gid))
            g["slice"], g["pos"] = [r[0] for r in sl], {r[0]: i for i, r in enumerate(sl)}
            order = defaultdict(list)
            for s in self.rows("state_segments", gid):
                order[(s["dimension"], s["dim_key"])].append(s)
            g["next_seg"], g["lineup"], g["lineup_order"] = {}, {}, defaultdict(list)
            for (dim, _), segs in order.items():
                segs.sort(key=lambda s: (s["from_period"], -s["from_gc_ds"], s["from_order"]))
                for a, b in zip(segs, segs[1:]):
                    g["next_seg"][a["segment_id"]] = b
                if dim in PV.LINEUP_DIMS:
                    for s in segs:
                        g["lineup"][(PV.LINEUP_DIMS[dim], s["opened_by_transition_id"])] = s
                    g["lineup_order"][PV.LINEUP_DIMS[dim]] = [s["segment_id"] for s in segs]
            g["ev_stat"], g["ev_pstat"], g["ev_player"], g["ev_scoring"] = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
            for e in self.rows("events", gid):
                if e["side"] not in SIDES:
                    continue
                if e["scoring_play"]:
                    g["ev_scoring"][(e["side"], e["period"])].append(e["event_id"])
                for stat, _, player in Q.box_credits(e):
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


# -- rows that sit between two snapshots (the tables of a correction)
def resolve_diff_row(before: Resolver, after: Resolver, gid, row, part_rows) -> Res:
    """pbp_diffs (class key): the play row in the older version and in the newer one, by the source's play id."""
    lake = before.s.lake
    for res, vid in ((before, row["from_pbp_version_id"]), (after, row["to_pbp_version_id"])):
        key = res.bound.get(("pbp_plays", gid))
        if key is None or lake.manifest("pbp_plays", key)["counts"]["pbp_version_id"] != vid:
            return Res(False, "snapshot_is_not_the_version_the_row_names", "pbp_diffs")
    kind, key = row["change_kind"], (row["source_play_id"], row["occurrence"])
    old = next((json.loads(r["old_value"]) for r in part_rows if r["change_kind"] == "rekeyed" and (r["source_play_id"], r["occurrence"]) == key), key[0])
    parts = []
    if kind != "added":
        parts.append(before.resolve("pbp_plays", gid, f"{old}~{key[1]}"))
    if kind != "removed":
        parts.append(after.resolve("pbp_plays", gid, f"{key[0]}~{key[1]}"))
    return _join(parts)


def resolve_change_row(before: Resolver, after: Resolver, gid, row) -> Res:
    """change_sets (class key): the row of that identity in the older output and in the newer one."""
    t = row["table_name"]
    if before.bound.get((t, gid)) != row["from_output_key"] or after.bound.get((t, gid)) != row["to_output_key"]:
        return Res(False, "snapshot_is_not_the_output_the_row_names", "change_sets")
    parts = []
    if row["op"] != "insert":
        parts.append(before.resolve(t, gid, row["row_id"]))
    if row["op"] != "retract":
        parts.append(after.resolve(t, gid, row["row_id"]))
    return _join(parts)


def resolve_stat_row(before: Resolver, after: Resolver, gid, row, change_rows) -> Res:
    """stat_corrections (class key): the change-set rows of the box rows the value reads - the two team rows of the
    game and, for a player value, the player's row."""
    teams = list(after.game(gid)["side_of"])
    ids = {tg_id(gid, t) for t in teams} | ({pg_id(gid, row["team_id"], row["player_id"])} if row["player_id"] is not None else set())
    cs = [c for c in change_rows if c["table_name"] in ("team_game_pbp", "player_game_pbp") and c["row_id"] in ids]
    r = _join([resolve_change_row(before, after, gid, c) for c in cs])
    return r if r.ok or r.fail != "no_input_rows" else Res(False, "no_change_set_row_for_the_value", "stat_corrections")


# ----------------------------------------------------------------------- the lineage of a served value (ALG-LN-5)
BASE_TABLE = {"possession": ("possessions", "possession_key"), "chance": ("chances", "chance_key"),
              "lineup_stint": ("lineup_stints", "stint_key"), "event": ("events", "event_id")}
_COMPILED = re.compile(r"WITH c AS \(SELECT .*? FROM (?P<view>v_\w+) WHERE (?P<where>.*) GROUP BY [\w, ]+\) SELECT .*")
_PARAM = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
_FOLD_NAME = {"game_minutes": "game_seconds", "minutes": "seconds_played"}


def session_bound(session) -> dict:
    """The snapshot of a query-layer session as the resolver reads it: its bound outputs, and the play rows under them."""
    out = dict(session.bound)
    games = sorted({g for _, g in session.bound})
    out.update({k: v for k, v in bind(session.lake, session.as_of, games).items() if k[0] == "pbp_plays"})
    return out


class Values:
    """Served metric values of one session: found again from their log row, taken apart into the grain rows that
    were aggregated and the stored rows behind each column, and resolved from there by ALG-LN-2."""

    def __init__(self, store: Store, session, layer=None, resolver: Resolver | None = None):
        self.s, self.session = store, session
        self.layer = layer or Q.Layer(session)
        self.c = self.layer.c
        self.r = resolver or Resolver(store, session_bound(session))
        self._answers, self._official = {}, {}
        store.lake.log_snapshot(session.snapshot_id, session.bound, session.as_of)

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
            except (Q.CallError, Q.BindingError):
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
            raise Q.BindingError("the compiled text is not of the form the lineage of a value reads")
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
                if c in Q.BOX_STATS + ("minutes",):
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


# ================================================================ the brute-force edge list (ALG-LN-3 step 4, DD-LN-1)
# What "the inputs of a row" means without any rule: delete one input row, run the stage again, see which output
# rows differ. Done for every input row of a game, for the stages of class range and rule. A row that is gone counts
# as changed. A score is stored as a running total, so a deleted score step is taken out of the totals after it:
# without that, a deleted basket would show up as a change of the next basket.
class _Ctx:
    def __init__(self, game, **rows):
        self.game, self.rows = game, rows


def _effect(base: dict, new, carried) -> str | None:
    """What deleting one input row did to one output row: gone, own (a column of its own differs), carried (only
    columns of CARRIED differ) or None."""
    if new is None:
        return "gone"
    if any(new.get(k) != v for k, v in base.items() if k not in carried):
        return "own"
    return "carried" if any(new.get(k) != base[k] for k in carried) else None


def _deps(ids) -> dict:
    return {rid: {"gone": set(), "own": set(), "carried": set()} for rid in ids}


def brute_possessions(gid: str, transitions: list) -> dict:
    """{possessions | chances: {row id: {gone | own | carried: transition ids}}} by deleting every transition once
    (see _effect)."""
    T = PV._walk_order(transitions)
    steps, sh, sa = [], 0, 0
    for t in T:
        nh, na = t["changes"].get("score_home", sh), t["changes"].get("score_away", sa)
        steps.append((nh - sh, na - sa))
        sh, sa = nh, na

    def without(i):
        rows, h, a = [], 0, 0
        for j, t in enumerate(T):
            if j == i:
                continue
            h, a = h + steps[j][0], a + steps[j][1]
            ch = t["changes"]
            if "score_home" in ch or "score_away" in ch:
                t = dict(t, changes={**ch, **({"score_home": h} if "score_home" in ch else {}), **({"score_away": a} if "score_away" in ch else {})})
            rows.append(t)
        p, c = PV.derive_possessions(gid, PV.poss_slice(rows))
        return {"possessions": {r["possession_key"]: r for r in p}, "chances": {r["chance_key"]: r for r in c}}

    base = without(None)
    dep = {t: _deps(base[t]) for t in base}
    for i, t in enumerate(T):
        new = without(i)
        for table in base:
            for rid, r in base[table].items():
                e = _effect(r, new[table].get(rid), CARRIED[table])
                if e:
                    dep[table][rid][e].add(t["transition_id"])
    return {"dep": dep, "base": base, "order": {t["transition_id"]: i for i, t in enumerate(T)}}


def brute_stints(game: dict, segments: list, others=25) -> dict:
    """{row id: {gone | own | carried: segment ids}} of lineup_stints by deleting every lineup segment once, and
    `others` segments of other dimensions (which the stage does not read: no row may change)."""
    def run(segs):
        return {r["stint_key"]: r for r in PV.st_stints(_Ctx(game, state_segments=segs))[0]["lineup_stints"]}

    base = run(segments)
    dep = _deps(base)
    lineup = [s for s in segments if s["dimension"] in PV.LINEUP_DIMS]
    for s in lineup:
        new = run([x for x in segments if x is not s])
        for rid, r in base.items():
            e = _effect(r, new.get(rid), CARRIED["lineup_stints"])
            if e:
                dep[rid][e].add(s["segment_id"])
    unread = [s for s in segments if s["dimension"] not in PV.LINEUP_DIMS][:others]
    changed_by_unread = sum(1 for s in unread if run([x for x in segments if x is not s]) != base)
    return {"dep": dep, "base": base, "unread_deleted": len(unread), "changed_by_unread": changed_by_unread}


def brute_box(game: dict, events: list, stints: list, possessions: list) -> dict:
    """{team_game_pbp | player_game_pbp: {row id: {column: {(input table, input row id)}}}} by deleting every event,
    every lineup stint and every possession once. A row that is gone counts as a row of zeros."""
    def run(ev, st, po):
        out, _ = Q.st_box(_Ctx(game, events=ev, lineup_stints=st, possessions=po))
        return {t: {r["row_id"]: r for r in out[t]} for t in out}

    base = run(events, stints, possessions)
    cols = {"team_game_pbp": TEAM_COLS, "player_game_pbp": PLAYER_COLS}
    dep = {t: {rid: defaultdict(set) for rid in base[t]} for t in base}

    def note(new, who):
        for t in base:
            for rid, r in base[t].items():
                n = new[t].get(rid)
                for c in cols[t]:
                    zero = [0] * len(r[c]) if isinstance(r[c], list) else 0
                    if (n[c] if n is not None else zero) != r[c]:
                        dep[t][rid][c].add(who)

    for table, rows, idc in (("events", events, "event_id"), ("lineup_stints", stints, "stint_key"), ("possessions", possessions, "possession_key")):
        for x in rows:
            less = [y for y in rows if y is not x]
            note(run(less if table == "events" else events, less if table == "lineup_stints" else stints,
                     less if table == "possessions" else possessions), (table, x[idc]))
    return {"dep": dep, "base": base}


def brute_game(res: Resolver, gid: str, game: dict) -> dict:
    """The brute-force lists of one game (the slow part; independent of any lineage rule)."""
    return {"poss": brute_possessions(gid, res.rows("state_transitions", gid)), "stints": brute_stints(game, res.rows("state_segments", gid)),
            "box": brute_box(game, res.rows("events", gid), res.rows("lineup_stints", gid), res.rows("possessions", gid))}


def cross_check_game(res: Resolver, gid: str, game: dict, brute=None) -> dict:
    """ALG-LN-3 step 4 for every row of the range and rule tables of one game: the input rows the lineage rule gives
    against the brute-force list. -> {counts, row_ok: {(table, row id): bool}, bad: [private detail of each miss]}."""
    c, row_ok, bad = Counter(), {}, []
    brute = brute or brute_game(res, gid, game)

    def tally(table, rid, rule, d, pos, first, last):
        """One row of a range table. The inputs by brute force are split by where they sit: inside the row's range
        [first, last] they must be exactly the rule's rows; before it they may change the carried columns, or take
        the row away through the state carried in (a possession opens only while a side holds the ball), never a
        column of the row's own; after it there must be none."""
        every = d["gone"] | d["own"] | d["carried"]
        inside = {x for x in every if first <= pos(x) <= last}
        before = {x for x in every if pos(x) < first}
        equal = inside == rule
        own_before = len(d["own"] & before)
        after = sum(1 for x in every if pos(x) > last)
        c[f"{table}.n_rows"] += 1
        c[f"{table}.own_inputs_equal_the_rule"] += equal
        c[f"{table}.edges_by_the_rule"] += len(rule)
        c[f"{table}.edges_by_brute_force"] += len(inside)
        c[f"{table}.rows_with_a_carried_input"] += bool(before)
        c[f"{table}.carried_inputs"] += len(before)
        c[f"{table}.rows_that_exist_through_the_state_carried_in"] += bool(d["gone"] & before)
        c[f"{table}.earlier_inputs_that_change_a_column_of_the_rows_own"] += own_before
        c[f"{table}.inputs_after_the_row"] += after
        row_ok[(table, rid)] = equal and not own_before and not after
        if not row_ok[(table, rid)]:
            bad.append({"table": table, "row": rid, "only_rule": sorted(rule - inside), "only_brute": sorted(inside - rule),
                        "own_before": sorted(d["own"] & before), "after": after})

    bp = brute["poss"]
    order = bp["order"]
    opened = {r[0]: r[3] for r in PV.poss_slice(res.rows("state_transitions", gid))}
    c["possessions.side_not_set_by_the_opening_transition"] += sum(1 for r in res.rows("possessions", gid)
                                                                   if r["side"] in SIDES and "possession_team" not in opened[r["start_transition_id"]])
    for table in ("possessions", "chances"):
        stored = res.by(table, gid)
        c[f"{table}.stage_run_again_equals_the_stored_rows"] += int(stored == bp["base"][table])
        for rid, row in stored.items():
            rule = {n[2] for n in res.inputs(table, gid, row)}
            tally(table, rid, rule, bp["dep"][table].get(rid, _deps([0])[0]), order.get, order[row["start_transition_id"]], order[row["end_transition_id"]])
    bs = brute["stints"]
    g = res.game(gid)
    stored = res.by("lineup_stints", gid)
    c["lineup_stints.stage_run_again_equals_the_stored_rows"] += int(stored == bs["base"])
    c["lineup_stints.unread_segments_deleted"] += bs["unread_deleted"]
    c["lineup_stints.outputs_changed_by_an_unread_segment"] += bs["changed_by_unread"]
    for rid, row in stored.items():
        rule = {n[2] for n in res.inputs("lineup_stints", gid, row)}
        seq = {s_: i for i, s_ in enumerate(g["lineup_order"][row["side"]])}
        own_i = seq[g["lineup"][(row["side"], row["start_transition_id"])]["segment_id"]]
        # a segment of the other side has no place in this side's order: it counts as after the row (it must change nothing)
        tally("lineup_stints", rid, rule, bs["dep"].get(rid, _deps([0])[0]), lambda x: seq.get(x, len(seq) + 1), own_i, own_i + 1)
    bb = brute["box"]
    for table, cols in (("team_game_pbp", TEAM_COLS), ("player_game_pbp", PLAYER_COLS)):
        stored = res.by(table, gid)
        c[f"{table}.stage_run_again_equals_the_stored_rows"] += int(stored == bb["base"][table])
        for rid, row in stored.items():
            ok = True
            for col in cols:
                nodes = res.box_inputs(table, gid, row, col)
                d = bb["dep"][table].get(rid, {}).get(col, set())
                c[f"{table}.cells"] += 1
                if col in WHOLE_GAME_COLS:
                    c[f"{table}.whole_game_cells"] += 1
                    continue
                rule = {(n[1], n[2]) for n in nodes if n[0] == "row"}
                zero = not rule
                c[f"{table}.cells_of_a_count_of_zero"] += zero
                equal = d == rule
                c[f"{table}.cells_equal"] += equal
                c[f"{table}.edges_by_the_rule"] += len(rule)
                c[f"{table}.edges_by_brute_force"] += len(d)
                if not equal:
                    ok = False
                    bad.append({"table": table, "row": rid, "column": col, "only_rule": sorted(rule - d), "only_brute": sorted(d - rule)})
            c[f"{table}.n_rows"] += 1
            c[f"{table}.rows_with_every_cell_equal"] += ok
            row_ok[(table, rid)] = ok
    return {"counts": dict(c), "row_ok": row_ok, "bad": bad}


# ============================================================================================== the 1 % test (ALG-LN-3)
CROSS_TABLES = ("pbp_diffs", "change_sets", "stat_corrections")          # rows that sit between two snapshots
SERVED = ("ok", "below_min_n", "undefined")                               # answers behind which rows were aggregated


def draw(ids: list, table: str) -> list:
    """ALG-LN-3 step 2: max(lineage_sample_min_rows, ceil(share x rows)) ids without replacement, seeded by the table."""
    p = params()
    ids = sorted(ids, key=D.canonical_json)
    n = max(p["lineage_sample_min_rows"], math.ceil(p["lineage_sample_share"] * len(ids)))
    return ids if n >= len(ids) else random.Random(f"{p['lineage_sample_seed']}:{table}").sample(ids, n)


def _tally(table, n_rows, results) -> dict:
    ok = [r for r in results if r.ok]
    miss = Counter(f"{r.fail} at {r.at}" for r in results if not r.ok)
    return {"lineage_class": CLASS_OF[table], "n_rows": n_rows, "sampled": len(results), "resolved": len(ok),
            "largest_hops": max((r.hops for r in ok), default=0), "unresolved_by_hop": dict(sorted(miss.items())),
            "raw_files_reached": len(set().union(*(r.pulls for r in ok))) if ok else 0,
            "raw_row_addresses_reached": len(set().union(*(r.leaves for r in ok))) if ok else 0}


def sample_test(lake: Lake, store: Store, latest: Resolver, befores: dict, values: Values, cross=None) -> dict:
    """The test of R-EN-19 on every table of the stage graph: a seeded sample of the rows of the current snapshot,
    each resolved by ALG-LN-2. cross: {game id: cross_check_game(...)}; the sampled rows of the range and rule tables
    are looked up in it (ACC-DP-LN-2)."""
    out = {}
    for table in BOUND_TABLES:
        ids = [(g, rid) for (t, g) in sorted(latest.bound) if t == table for rid in latest.by(table, g)]
        picked = draw(ids, table)
        out[table] = _tally(table, len(ids), [latest.resolve(table, g, rid) for g, rid in picked])
        if cross is not None and CLASS_OF[table] in ("range", "rule"):
            known = [cross[g]["row_ok"].get((table, rid)) for g, rid in picked if g in cross]
            out[table].update(sampled_in_the_cross_check=len(known), sampled_whose_inputs_differ_from_brute_force=sum(1 for k in known if not k))
    pulls = sorted(lake.pulls())
    picked = draw(pulls, "raw_pulls")
    out["raw_pulls"] = _tally("raw_pulls", len(pulls), [Res(True, None, None, 0, frozenset([p])) if store.raw(p)[0] is None
                                                       else Res(False, store.raw(p)[0], "raw_pulls") for p in picked])
    for table in CROSS_TABLES:
        parts = [_part_of(lake, p) for p in lake.partitions([table])]
        ids = [(g, key, i) for _, key, g in parts for i in range(len(store.rows(table, key, g)))]
        res = []
        for g, key, i in draw(ids, table):
            row, before = store.rows(table, key, g)[i], befores.get(g)
            f = store.partition(table, key, g)
            if f or before is None:
                res.append(Res(False, f or "no_snapshot_before_the_correction", table))
            elif table == "pbp_diffs":
                res.append(resolve_diff_row(before, latest, g, row, store.rows(table, key, g)))
            elif table == "change_sets":
                res.append(resolve_change_row(before, latest, g, row))
            else:
                res.append(resolve_stat_row(before, latest, g, row, store.rows("change_sets", key, g)))
        out[table] = _tally(table, len(ids), res)
    log = [r for r in lake.cat("metric_value_log") if r["consumer"] == CONSUMER and r["snapshot_id"] == values.session.snapshot_id]
    served = {r["lineage_handle"]: r for r in log if r["status"] in SERVED}
    res = [values.resolve(served[h]) for h in draw(list(served), "metric_value_log")]
    out["metric_value_log"] = dict(_tally("metric_value_log", len(served), res), logged_answers=len(log),
                                   logged_answers_without_a_value=len(log) - len(served))
    tot = {k: sum(t[k] for t in out.values()) for k in ("n_rows", "sampled", "resolved")}
    return {"per_table": out, "tables": len(out), "tables_with_every_sampled_row_resolved": sum(1 for t in out.values() if t["sampled"] == t["resolved"] > 0),
            **tot, "largest_hops": max(t["largest_hops"] for t in out.values()),
            "largest_hops_by_table": {k: t["largest_hops"] for k, t in out.items()}, "checked": store.checked()}


def old_version_test(lake: Lake, latest: Resolver, befores: dict, corrected: dict) -> dict:
    """A correction keeps the old lineage readable (rule X-3): rows of the snapshot before the correction still
    resolve, and none reaches the new pull; rows of the current snapshot never reach the old pull. A partition both
    snapshots bind resolves to a different pull in each."""
    below = [t for t in BOUND_TABLES if t not in INGEST_TABLES]
    old = {"sampled": 0, "resolved": 0, "reach_the_old_pull": 0, "reach_the_new_pull": 0, "reach_no_play_by_play_pull": 0}
    new = {"sampled": 0, "resolved": 0, "reach_the_new_pull": 0, "reach_the_old_pull": 0, "reach_no_play_by_play_pull": 0}

    def note(d, r, pulls):
        d["sampled"] += 1
        d["resolved"] += r.ok
        d["reach_the_old_pull"] += int(r.ok and pulls[0] in r.pulls)
        d["reach_the_new_pull"] += int(r.ok and pulls[-1] in r.pulls)
        d["reach_no_play_by_play_pull"] += int(r.ok and not (r.pulls & set(pulls)))      # a transition the fold infers: the game row only
    shared = shared_rows = shared_two_pulls = 0
    for table in below:
        ids = [(g, rid) for g in sorted(befores) for rid in befores[g].by(table, g)]
        for g, rid in draw(ids, f"old:{table}"):
            note(old, befores[g].resolve(table, g, rid), corrected[g]["pulls"])
        ids = [(g, rid) for g in sorted(befores) for rid in latest.by(table, g)]
        for g, rid in draw(ids, f"new:{table}"):
            note(new, latest.resolve(table, g, rid), corrected[g]["pulls"])
        for g in sorted(befores):
            if table != "pbp_plays" and befores[g].bound.get((table, g)) == latest.bound.get((table, g)) is not None:
                shared += 1
                for rid in list(latest.by(table, g))[:5]:
                    a, b = befores[g].resolve(table, g, rid), latest.resolve(table, g, rid)
                    shared_rows += 1
                    shared_two_pulls += int(a.ok and b.ok and a.pulls & set(corrected[g]["pulls"]) != b.pulls & set(corrected[g]["pulls"]))
    return {"games_with_a_correction": len(befores), "rows_of_the_snapshot_before": old, "rows_of_the_current_snapshot": new,
            "partitions_bound_by_both_snapshots": shared, "rows_checked_in_them": shared_rows,
            "of_them_resolving_to_a_different_pull_in_each_snapshot": shared_two_pulls}


# ============================================================================================= the tamper test (ALG-LN-4)
def verify(lake: Lake) -> dict:
    """N-DQ-21: the hash of every file a raw manifest or a partition manifest names, computed again from the bytes."""
    bad, n = [], 0
    for pull in lake.cat("raw_pulls"):
        if not pull.get("body_path"):
            continue
        n += 1
        try:
            ok = D.sha256_hex(gzip.decompress((lake.root / pull["body_path"]).read_bytes())) == pull["sha256"]
        except (OSError, EOFError, ValueError, zlib.error):        # the file does not open: a mismatch
            ok = False
        if not ok and pull["body_path"] not in bad:
            bad.append(pull["body_path"])
    for p in lake.partitions():
        table, key, _ = _part_of(lake, p)
        man = lake.manifest(table, key)
        n += 1
        if man is None or D.file_sha256(p) != man["file_sha256"]:
            bad.append(str(p.relative_to(lake.root)))
    return {"files_checked": n, "mismatches": bad}


def lineage_edges(lake: Lake) -> dict:
    """{input node: {output partitions}} from every manifest and every run record. A node is ("pull", pull id) or
    ("part", table, output key). Run records are needed as well: a partition that two versions share has one
    manifest, which names the inputs of the run that wrote it first."""
    edges = defaultdict(set)

    def add(src, out):
        if src.get("pull_id"):
            edges[("pull", src["pull_id"])].add(out)
        for k in ("output_key", "from_output_key"):
            if src.get(k) and src.get("table"):
                edges[("part", src["table"], src[k])].add(out)

    for p in lake.partitions():
        table, key, _ = _part_of(lake, p)
        for i in (lake.manifest(table, key) or {}).get("inputs", []):
            add(i["source"], ("part", table, key))
    for r in RunIndex(lake).docs:
        if r["status"] in ("ok", "skipped_cached") and r.get("output_key"):
            for o in r["outputs"]:
                if o["table"] in PV.TABLES:
                    for i in r["inputs"]:
                        add(i.get("source") or {}, ("part", o["table"], r["output_key"]))
    return edges


def descendants(edges: dict, start) -> set:
    """Everything that can be reached from a node. Through a partition two versions share this reaches the outputs
    of both versions, so it is an upper bound, not the flagged set."""
    seen, stack = set(), [start]
    while stack:
        for n in edges.get(stack.pop(), ()):
            if n not in seen:
                seen.add(n)
                stack.append(n)
    return seen


def producers(lake: Lake) -> dict:
    """{partition node: [the input nodes of each run that gave it]} from every run record (ok or skipped_cached) and
    every manifest."""
    out = defaultdict(list)

    def nodes(inputs):
        ns = set()
        for i in inputs:
            src = i.get("source") or {}
            if src.get("pull_id"):
                ns.add(("pull", src["pull_id"]))
            ns |= {("part", src["table"], src[k]) for k in ("output_key", "from_output_key") if src.get(k) and src.get("table")}
        return ns

    for p in lake.partitions():
        table, key, _ = _part_of(lake, p)
        out[("part", table, key)].append(nodes((lake.manifest(table, key) or {}).get("inputs", [])))
    for r in RunIndex(lake).docs:
        if r["status"] in ("ok", "skipped_cached") and r.get("output_key"):
            for o in r["outputs"]:
                if o["table"] in PV.TABLES:
                    out[("part", o["table"], r["output_key"])].append(nodes(r["inputs"]))
    return out


def affected(prod: dict, start) -> set:
    """ALG-LN-4 step 3: the partitions that rest on a changed file. A partition is flagged when every run that gave it
    read a flagged input: a partition that a run of another version also gave, from inputs that are not flagged, is
    still what those inputs give (its key says so) and is not flagged."""
    flagged, grew = {start}, True
    while grew:
        grew = False
        for node, runs in prod.items():
            if node not in flagged and all(ins & flagged for ins in runs):
                flagged.add(node)
                grew = True
    return flagged - {start}


def graph_closure(table: str, pack=None) -> set:
    """Tables below `table` in the stage graph of the pack (every table a stage that reads it writes, and so on)."""
    stages = (pack or D.load_pack())["lineage"]["stage_graph"]["stages"]
    out, stack = set(), [table]
    while stack:
        t = stack.pop()
        for s in stages:
            if t in s["reads"]:
                for w in s["writes"]:
                    if w not in out:
                        out.add(w)
                        stack.append(w)
    return out


def _flip(data: bytes, offset: int, bit: int) -> bytes:
    return data[:offset] + bytes([data[offset] ^ (1 << bit)]) + data[offset + 1:]


def tamper_test(lake: Lake, work: Path, inputs: list, sources: dict, corrected: dict, trials=None) -> dict:
    """ALG-LN-4 on a copy of the lake, `tamper_trials` trials of each kind:
    stored_raw_file - one bit of a stored play-by-play file; received_body - one bit of the body as received (the
    file is written again around it), and, when the changed bytes still read as play rows, the pull registered
    again as a new one; partition_file - one bit of a Parquet partition."""
    n_trials = trials or params()["tamper_trials"]
    seed = params()["lineage_sample_seed"]
    work = D.ensure_private(work)
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(lake.root, work / "lake")
    copy = Lake(work / "lake")
    edges, prod = lineage_edges(copy), producers(copy)
    game_of = {}
    for p in copy.partitions():
        table, key, gid = _part_of(copy, p)
        game_of[("part", table, key)] = gid
    latest = bind(copy)
    before = {g: bind(copy, c["t_before"], [g]) for g, c in corrected.items()}
    pbp = sorted((p for p in copy.cat("raw_pulls") if p["endpoint"] == PV.ENDPOINT and p["body_path"]), key=lambda p: p["pull_id"])
    version_of = {p["pull_id"]: p["pbp_version_id"] for p in copy.cat("pbp_version_pulls")}
    sha_of = {v["pbp_version_id"]: v["plays_sha256"] for v in copy.cat("pbp_versions")}
    snap_keys = {sid: {(t, k) for t, _, _, k in sn["bound"]} for sid, sn in copy.snapshots().items()}
    logged = copy.cat("metric_value_log")
    by_gid = {gi.game["game_id"]: gi for gi in inputs}
    teams = {gi.game["game_id"]: {str(gi.game["home_team_id"]), str(gi.game["away_team_id"])} for gi in inputs}
    n_rows = {}
    for p in copy.partitions():
        table, key, _ = _part_of(copy, p)
        n_rows[("part", table, key)] = copy.manifest(table, key)["n_rows"]

    def values_flagged(keys, gid) -> int:
        """Logged values that rest on a flagged partition: their snapshot binds one, and they are a value of that game
        (or a season value of one of its two teams)."""
        return sum(1 for r in logged if snap_keys.get(r["snapshot_id"], set()) & keys
                   and (r["entity_keys"].get("game_id") == gid if "game_id" in r["entity_keys"] else r["entity_keys"].get("team_id") in teams.get(gid, ())))

    parts = [p for p in copy.partitions(BOUND_TABLES)]
    clean = verify(copy)
    out = {"files_checked_per_trial": clean["files_checked"], "mismatches_before_any_change": len(clean["mismatches"]), "trials": []}
    for mode in ("stored_raw_file", "received_body", "partition_file"):
        for k in range(n_trials):
            rng = random.Random(f"{seed}:tamper:{mode}:{k}")
            tr = {"mode": mode, "trial": k}
            if mode == "partition_file":
                path = parts[rng.randrange(len(parts))]
                table, key, gid = _part_of(copy, path)
                start, rel = ("part", table, key), str(path.relative_to(copy.root))
                closure, expected = graph_closure(table), None
            else:
                # expected, from the pointer logs alone: what a snapshot of this version binds and no snapshot of
                # another version of the game binds; and the diff and change sets between the two versions
                pull = pbp[rng.randrange(len(pbp))]
                gid, path, rel = pull["game_id"], copy.root / pull["body_path"], pull["body_path"]
                start = ("pull", pull["pull_id"])
                pkey = PV.parse_key(sha_of[version_of[pull["pull_id"]]])
                snaps = [b for b in (latest, before.get(gid, {})) if b]
                mine = [b for b in snaps if b.get(("pbp_plays", gid)) == pkey]
                others = [b for b in snaps if b.get(("pbp_plays", gid)) != pkey]
                below = [t for t in BOUND_TABLES if t not in INGEST_TABLES]
                expected = {("part", t, b[(t, gid)]) for b in mine for t in below if (t, gid) in b}
                expected -= {("part", t, b[(t, gid)]) for b in others for t in below if (t, gid) in b}
                expected |= {n for n, g in game_of.items() if g == gid and n[1] in CROSS_TABLES}
                closure = None
            original = path.read_bytes()
            body = None
            if mode == "received_body":
                body = gzip.decompress(original)
                body = _flip(body, rng.randrange(len(body)), rng.randrange(8))
                path.write_bytes(gzip.compress(body, mtime=0))
            else:
                path.write_bytes(_flip(original, rng.randrange(len(original)), rng.randrange(8)))
            v = verify(copy)
            flagged, reach = affected(prod, start), descendants(edges, start)
            keys = {(n[1], n[2]) for n in flagged} | ({(start[1], start[2])} if start[0] == "part" else set())
            tr.update(game=by_gid[gid].code if gid in by_gid else None, hash_mismatches=len(v["mismatches"]),
                      the_changed_file_is_the_mismatch=v["mismatches"] == [rel], partitions_flagged=len(flagged),
                      partitions_flagged_of_another_game=sum(1 for n in flagged if game_of.get(n) != gid),
                      flagged_equal_the_expected_set=None if expected is None else flagged == expected,
                      flagged_in_tables_below_in_the_stage_graph=None if closure is None else all(n[1] in closure for n in flagged),
                      n_rows_flagged=sum(n_rows[n] for n in flagged), partitions_reachable=len(reach),
                      partitions_reachable_of_another_game=sum(1 for n in reach if game_of.get(n) != gid),
                      logged_values_flagged=values_flagged(keys, gid), logged_values=len(logged))
            if mode == "received_body":                                          # ALG-LN-4 step 5
                tr.update(_register_again(copy, work / f"trial_{k}", by_gid.get(gid), sources, body, pull))
            path.write_bytes(original)
            out["trials"].append(tr)
    out["mismatches_after_every_file_is_put_back"] = len(verify(copy)["mismatches"])
    shutil.rmtree(work)
    return out


def _register_again(copy: Lake, where: Path, gi, sources, body: bytes, pull: dict) -> dict:
    """The changed body registered as a new pull of the game on a copy of the copy. -> what happened."""
    try:
        rows = json.loads(body.decode("utf-8"))
        reads = isinstance(rows, list) and all(isinstance(r, dict) for r in rows)
    except ValueError:
        reads = False
    if not reads or gi is None:
        return {"changed_bytes_read_as_json": False}
    shutil.copytree(copy.root, where)
    lake = Lake(where)
    files = lake.files()
    out = {"changed_bytes_read_as_json": True}
    try:
        rep = build_game(lake, gi, (sources or {}).get(gi.code), body, PV.utc_plus(pull["fetched_at_utc"], days=30), slot="changed_bytes")["pull"]
        out.update(registered_as_a_new_pull=rep["pull_id"] != pull["pull_id"], new_version=bool(rep["new_version"]), is_change=bool(rep["is_change"]),
                   stages_run=sum(1 for s in rep["stages"].values() if s == "ok"), stage_failed=False)
    except Exception:
        runs = RunIndex(lake).docs
        out.update(registered_as_a_new_pull=True, stage_failed=True, failed_run_record_written=any(r["status"] == "failed" for r in runs))
    after = lake.files()
    out["older_files_changed"] = sum(1 for f, h in files.items() if after.get(f) != h)
    shutil.rmtree(where)
    return out


# ======================================================================================== selective re-run (ACC-DP-LN-4)
def _edit(pattern: str, repl: str):
    def fn(data: bytes) -> bytes:
        text, n = re.subn(pattern, repl, data.decode("utf-8"), count=1, flags=re.M)
        if n != 1:
            raise ValueError(f"the edit {pattern!r} does not apply")
        return text.encode("utf-8")
    return fn


def _append(line: str):
    return lambda data: data + line.encode("utf-8")


SCENARIOS = (
    {"id": "comment_and_undeclared_key", "kind": "config", "changed": [],
     "what": "a comment added to the two harness configs and a key no stage declares changed (invariants: status)",
     "edits": [(SM_FILE, _append("\n# a comment\n")), (INV_FILE, _edit(r"^status: \w+", "status: changed_by_the_test"))]},
    {"id": "config_key_of_the_fold", "kind": "config", "changed": [("config", INV_FILE, "constants.bonus_team_foul")],
     "what": "one declared config value with an effect: the team-foul count of the bonus, one lower",
     "edits": [(INV_FILE, _edit(r"^(  bonus_team_foul: )(\d+)", lambda m: m.group(1) + str(int(m.group(2)) - 1)))]},
    {"id": "config_key_of_the_gate", "kind": "config", "changed": [("config", Q.PACK_PATH, "team_neutral.params.gate_max_source_gap_breaks.value")],
     "what": "one declared config value with an effect: the break cap of the game gate, a tenth of its value",
     "edits": [(Q.PACK_PATH, _edit(r"^(    gate_max_source_gap_breaks: \{value: )(\d+)", lambda m: m.group(1) + str(int(m.group(2)) // 10)))]},
    {"id": "code_file_of_item_2", "kind": "code", "changed": [("code", Q.ME)],
     "what": "one declared code file changed without effect (a comment at the end of query_layer.py)",
     "edits": [(Q.ME, _append("\n# a comment\n"))]},
    {"id": "code_file_of_the_harness", "kind": "code", "changed": [("code", "tools/state/k09_fold.py")],
     "what": "one declared code file changed without effect (a comment at the end of the K09 harness)",
     "edits": [("tools/state/k09_fold.py", _append("\n# a comment\n"))]},
)
RERUN_STAGES = tuple(INGEST) + Q.PIPELINE


def declaring(changed, table=None) -> set:
    """The stages of the re-run whose declaration covers a change: ("code", file) or ("config", file, dotted key)."""
    out = set()
    for sid in RERUN_STAGES:
        st = (table or STAGE_TABLE)[sid]
        for ch in changed:
            if ch[0] == "code" and ch[1] in st["code"]:
                out.add(sid)
            if ch[0] == "config":
                for path, keys in st["config"]:
                    if str(path) == ch[1] and (not keys or any(ch[2] == k or ch[2].startswith(k + ".") or k.startswith(ch[2] + ".") for k in keys)):
                        out.add(sid)
    return out


def shadow(name: str, where: Path, edits) -> Path:
    root = shadow_root(name, where)
    for f, fn in edits:
        D.atomic_write(root / f, fn((D.REPO / f).read_bytes()))
    return root


def _last_runs(idx: RunIndex, skip=frozenset()) -> dict:
    """{(stage, game id): the run of the stage for the game that ended last} among the records not in `skip`."""
    out = {}
    for r in idx.docs:
        if r["run_id"] not in skip and r["status"] in ("ok", "skipped_cached") and r.get("game_id"):
            out[(r["stage"], r["game_id"])] = r
    return out


def selective_rerun(lake: Lake, inputs: list, sources: dict, turns: dict, work: Path, scenarios=SCENARIOS, clean=True) -> dict:
    """ACC-DP-LN-4. For each scenario: a copy of the lake, a private copy of the declared code and config with one
    change, every stage of every game run again with the versions and the config of that copy. Counted: the stages
    that ran against the stages that declare the change and the stages below them whose input slices changed; and,
    with clean=True, the current outputs against a lake built from nothing under the same change."""
    work = D.ensure_private(work)
    if work.exists():
        shutil.rmtree(work)
    out = {}
    for sc in scenarios:
        shutil.copytree(lake.root, work / "lake")
        copy = Lake(work / "lake")
        before_ids = set(RunIndex(copy).by_id)
        prev = _last_runs(RunIndex(copy))
        bound0 = bind(copy)
        root = shadow(sc["id"], work / "roots", sc["edits"])
        t0 = time.perf_counter()
        with versions_from(root):
            status = rerun(copy, inputs, reason=f"{sc['kind']}_change")
            dt = time.perf_counter() - t0
            equal = total = None
            if clean:
                fresh = build_lake(work / "clean", inputs, sources)
                for gi in inputs:
                    if gi.code in turns:
                        correct_game(fresh, gi, sources.get(gi.code), turns[gi.code])
                a, b = bind(copy), bind(fresh)
                total = len(set(a) | set(b))
                equal = sum(1 for k in set(a) | set(b) if a.get(k) == b.get(k) is not None
                            and D.file_sha256(copy.part_path(k[0], a[k], k[1])) == D.file_sha256(fresh.part_path(k[0], b[k], k[1])))
                shutil.rmtree(fresh.root)
        new = _last_runs(RunIndex(copy), skip=before_ids)
        prev = {k: r for k, r in prev.items() if r["stage"] not in RERUN_STAGES
                or r["output_key"] == bound0.get((STAGE_TABLE[r["stage"]]["writes"][0], r["game_id"]))}      # the run that gave the output current before
        decl = declaring(sc["changed"])
        c = Counter()
        ran_by_stage, content = Counter(), Counter()
        code_of = {gi.game["game_id"]: gi.code for gi in inputs}
        for (sid, gid), r in sorted(new.items()):
            if sid not in RERUN_STAGES or gid not in code_of:
                continue
            ran = status[code_of[gid]].get(sid) == "ok"
            p = prev.get((sid, gid))
            changed_in = p is None or {i["name"]: i["key"] for i in p["inputs"]} != {i["name"]: i["key"] for i in r["inputs"]}
            c["stage_executions"] += 1
            c["stages_run"] += ran
            if ran:
                ran_by_stage[sid] += 1
                table = STAGE_TABLE[sid]["writes"][0]
                old_m, new_m = copy.manifest(table, bound0.get((table, gid))), copy.manifest(table, r["output_key"])
                content["same_content_under_a_new_key" if old_m and old_m["content_hash"] == new_m["content_hash"] else "content_changed"] += 1
            if sid in decl:
                c["declaring_stage_run" if ran else "declaring_stage_not_run"] += 1
            elif ran:
                c["stage_below_run_with_a_changed_input" if changed_in else "stage_run_without_a_reason"] += 1
            else:
                c["stage_skipped_with_equal_inputs" if not changed_in else "stage_skipped_with_a_changed_input"] += 1
        out[sc["id"]] = {"what": sc["what"], "stages_that_declare_the_change": sorted(decl), "stages_run_by_stage": dict(sorted(ran_by_stage.items())),
                         **{k: c[k] for k in ("stage_executions", "stages_run", "declaring_stage_run", "declaring_stage_not_run",
                                              "stage_below_run_with_a_changed_input", "stage_run_without_a_reason",
                                              "stage_skipped_with_equal_inputs", "stage_skipped_with_a_changed_input")},
                         "outputs_of_the_stages_run": dict(sorted(content.items())),
                         "current_partitions_equal_to_a_clean_build": equal, "current_partitions_compared": total, "_seconds": round(dt, 2)}
        shutil.rmtree(work / "lake")
    shutil.rmtree(work)
    return out


# ============================================================================================ run records (ACC-DP-LN-5)
def run_record_check(lake: Lake, pack=None) -> dict:
    """N-RR-11: every stage execution has one record with every field; the ids of its versions open to the files and
    the values behind them."""
    idx = RunIndex(lake)
    by_status, by_stage, incomplete = Counter(), Counter(), Counter()
    versions = set()
    fields, in_fields, out_fields = run_fields()
    n_incomplete = 0
    for r in idx.docs:
        by_status[r["status"]] += 1
        by_stage[r["stage"]] += 1
        versions |= {r["code_version"], r["config_hash"]}
        miss = [f for f in fields if f not in r]
        miss += [f"inputs.{k}" for i in r["inputs"] for k in in_fields if k not in i]          # the names of the spec, present on every input
        miss += [f"outputs.{k}" for o in r["outputs"] if o["table"] in PV.TABLES for k in out_fields if k not in o]
        if not isinstance(r.get("planned"), bool):
            miss.append("planned_is_not_a_bool")
        if r["status"] != "failed":
            miss += [f"outputs.{k}" for o in r["outputs"] if o["table"] in PV.TABLES for k in out_fields if o.get(k) is None]
            miss += [f"inputs.{k}" for i in r["inputs"] for k in ("name", "key", "kind") if i.get(k) is None]
            miss += ["inputs.source"] if any(not i.get("source") for i in r["inputs"]) else []
        elif not r.get("error"):
            miss.append("error")
        if not (r["started_utc"] <= r["finished_utc"] and r["duration_s"] >= 0 and r["code_version"] and r["config_hash"]):
            miss.append("times_or_versions")
        n_incomplete += bool(miss)
        for m in miss:
            incomplete[m] += 1
    store = Store(lake)
    graph = {s["id"] for s in (pack or D.load_pack())["lineage"]["stage_graph"]["stages"]}
    dirty = Counter("no_commit" if r["git_commit"] is None else "files_not_at_the_commit" if r["n_code_files_not_at_commit"] else "at_the_commit" for r in idx.docs)
    return {"stage_executions": len(idx.docs), "by_status": dict(sorted(by_status.items())), "by_stage": dict(sorted(by_stage.items())),
            "records_with_a_missing_field": n_incomplete, "missing_fields": dict(sorted(incomplete.items())),
            "fields_checked": {"record": len(fields), "of_an_input": len(in_fields), "of_an_output": len(out_fields),
                               "named_by": "schema/platform_changes.yaml, new table stage_runs"},
            "version_ids": len(versions), "version_ids_that_open_to_their_parts": sum(1 for v in versions if store.version(v)),
            "stages_of_the_graph_without_a_record": sorted(graph - set(by_stage)), "records_by_git_state": dict(sorted(dirty.items())),
            "_sum_of_durations_s": round(sum(r["duration_s"] for r in idx.docs), 3)}


def forced_failure(gi, sources, work: Path) -> dict:
    """A correction whose fold raises: the failed run leaves a record, no pointer of the game moves, the snapshot
    served before is still the one served. Then the same bytes are registered again with the fold repaired."""
    work = D.ensure_private(work)
    if work.exists():
        shutil.rmtree(work)
    lake = build_lake(work, [gi], {gi.code: sources} if sources else None)
    gid = gi.game["game_id"]
    bound0, runs0 = bind(lake), len(RunIndex(lake).docs)
    syn = next((s for s in (PV.synthetic(gi.code, k, 0, gi.body) for k in PV.KINDS) if s is not None), None)

    def boom(ctx):
        raise RuntimeError("forced failure of the test")

    lake.base_stages, lake._stages = {**Q.STAGES, "state_fold": dict(Q.STAGES["state_fold"], run=boom)}, None
    t1 = PV.utc_plus(gi.fetched, days=1)
    raised = False
    try:
        build_game(lake, gi, sources, syn[0], t1, slot="t_plus_1d")
    except RuntimeError:
        raised = True
    idx = RunIndex(lake)
    failed = [r for r in idx.docs if r["status"] == "failed"]
    out = {"the_stage_raised": raised, "failed_run_records": len(failed), "failed_stage": failed[0]["stage"] if failed else None,
           "failed_record_has_error_and_inputs": bool(failed and failed[0]["error"] and failed[0]["inputs"]),
           "run_records_written_by_the_failed_run": len(idx.docs) - runs0, "pointers_moved": sum(1 for k, v in bind(lake).items() if bound0.get(k) != v),
           "pointer_lines_added": sum(len(lake.pointer_lines(t, gid)) for t in BOUND_TABLES) - len(bound0),
           "raw_pull_kept": sum(1 for p in lake.cat("raw_pulls") if p["game_id"] == gid) == 2}
    lake.base_stages, lake._stages = Q.STAGES, None
    rep = build_game(lake, gi, sources, syn[0], PV.utc_plus(t1, seconds=60), slot="retry")["pull"]
    out.update(retry_with_the_same_bytes_is_a_change=bool(rep["is_change"]),
               retry_stages_run=sum(1 for s in rep["stages"].values() if s == "ok"),
               pointers_moved_by_the_retry=sum(1 for k, v in bind(lake).items() if bound0.get(k) != v))
    shutil.rmtree(work)
    return out


# ============================================================================= why is this number what it is (ALG-LN-5)
def trace(values: Values, a: dict) -> dict:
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
            if t in PV.TABLES and (t, gid) in res.bound:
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


def public_trace(t: dict, store: Store, made_up=False) -> dict:
    """The copy of a trace that may enter the repo: counts at every level. With made_up=True (the hand-built games
    only) also the binding text and the raw rows by position with their made-up line."""
    out = {"metric_id": t["metric_id"], "grain": t["grain"], "variant": t["variant"], "status": t["status"], "box_source": t["box_source"],
           "resolved": t["resolved"], "hops_from_the_value_to_the_raw_pull": t["hops"], "hops_with_the_rows_it_is_conditioned_on": t["hops_with_conditions"],
           "conditioned_on": t["conditions"], "grain_rows_aggregated": t["grain_rows"],
           "tables_of_the_snapshot_read": len(t["snapshot"]), "code_versions_and_config_hashes_named": len({(s["code_version"], s["config_hash"]) for s in t["snapshot"]}),
           "n_by_table": t["n_by_table"],
           "components": {f"c_{k}": {"columns": v["columns"], "n_by_table": v["n_by_table"],
                              "equals_the_value_added_up_again": same(v["value"], v["added_up_again_from_the_rows"])} for k, v in t["components"].items()}}
    if made_up:
        lines = []
        for _, (pull, addr) in t["raw"]:
            raw = store.raw(pull)[1]
            end = store.lake.pulls()[pull]["endpoint"]
            lines.append({"file": f"made-up {end} file", "position": addr if isinstance(addr, int) else list(addr),
                          "made_up_line": raw[addr].get("playText") if isinstance(addr, int) else f"box numbers of the made-up game ({end})"})
        out.update(value=t["value"], n=t["n"], unit=t["unit"], registry_formula=t["binding"]["formula"], compiled_sql=t["binding"]["sql"],
                   parameters=t["binding"]["parameters"], component_values={f"c_{k}": v["value"] for k, v in t["components"].items()},
                   raw_lines=sorted(lines, key=lambda x: (x["file"], x["position"] if isinstance(x["position"], int) else -1)))
    return out


def raw_count(raw_rows: list, home: bool, what: str, player=None) -> set:
    """Positions in a raw play-by-play file of the rows that count for a shooting stat of one side, written against
    the source's own fields (no event row, no box rule of this pack): fga, fgm or fg3m."""
    out = set()
    for i, r in enumerate(raw_rows):
        if r.get("playType") not in K.FG_TYPES or r.get("isHomeTeam") is not home:
            continue
        si = r.get("shotInfo") or {}
        shooter = (si.get("shooter") or {}).get("id")
        if shooter is None:
            shooter = (r.get("participants") or [{}])[0].get("id")
        if player is not None and shooter != player:
            continue
        made = bool(r.get("scoringPlay"))
        three = si.get("range") == "three_pointer" if si.get("range") else r.get("scoreValue") == 3
        if what == "fga" or (what == "fgm" and made) or (what == "fg3m" and made and three):
            out.add(i)
    return out


TRACE_IDS = {"count": "M-SHOOT-003", "ratio": "M-SHOOT-011", "player_count": "M-SHOOT-002"}       # FGA, eFG%, FGM


def trace_test(lake: Lake, store: Store, inputs: list, made_up=False) -> dict:
    """ACC-DP-LN-8: three values of one game served from the fold alone (a team count, a team ratio, a player count),
    each traced to raw play rows; the rows the trace reaches against rows counted straight from the raw file. And one
    value served from the official box, traced to its row of the box file."""
    fold = Q.Session(lake, box="fold_only")
    vf = Values(store, fold)
    ok_games = {r["game_id"] for r in fold.sql("SELECT game_id FROM v_game WHERE pbp_status IN ('ok', 'ok_with_gaps')")}
    gi = next((g for g in inputs if g.game["game_id"] in ok_games), None)
    if gi is None:
        return {"game": None, "traces": [], "traces_equal_to_the_independent_count": 0}
    gid, home = gi.game["game_id"], gi.game["home_team_id"]
    out, private = [], []

    def one(kind, a, sets):
        t = trace(vf, a)
        pulls = {p for _, (p, _) in t["raw"]}
        raw = store.raw(next(iter(pulls)))[1] if len(pulls) == 1 else None
        comp = {}
        for name, (what, player) in sets.items():
            reached = {addr for _, (_, addr) in t["components"][name]["raw"]}
            indep = raw_count(raw, True, what, player) if raw is not None else None
            comp[f"c_{name}"] = {"raw_rows_reached": len(reached), "raw_rows_counted_from_the_file": None if indep is None else len(indep),
                          "same_rows": indep is not None and reached == indep,
                          "value_equals_the_count": same(t["components"][name]["value"], len(indep) if indep is not None else None)}
        pub = public_trace(t, store, made_up)
        pub.update(kind=kind, raw_files=len(pulls), independent=comp,
                   equal=t["resolved"] and all(c["same_rows"] and c["value_equals_the_count"] for c in comp.values()))
        out.append(pub)
        private.append(t)

    layer = vf.layer
    keys = {"game_id": gid, "team_id": home}
    one("team-game count", layer.metric(TRACE_IDS["count"], "team_game", keys=keys)[0], {"fga": ("fga", None)})
    one("team-game ratio", layer.metric(TRACE_IDS["ratio"], "team_game", keys=keys)[0], {"fgm": ("fgm", None), "fg3m": ("fg3m", None), "fga": ("fga", None)})
    best = max(layer.metric(TRACE_IDS["player_count"], "player_game", keys=keys), key=lambda a: (a["value"] or 0, str(a["keys"]["player_id"])))
    one("player-game count", best, {"fgm": ("fgm", best["keys"]["player_id"])})
    res = {"game": gi.code, "served_from": "the fold alone (session box = fold_only)", "traces": out,
           "traces_equal_to_the_independent_count": sum(1 for t in out if t["equal"])}
    # one value from the official box: its chain ends at a row of the box file
    full = Q.Session(lake)
    vo = Values(store, full)
    off = next((g for g in inputs if g.team_box), None)
    if off is not None:
        a = vo.layer.metric(TRACE_IDS["count"], "team_game", keys={"game_id": off.game["game_id"], "team_id": off.team_box[0]["team_id"]})[0]
        t = trace(vo, a)
        pull, addr = t["raw"][0][1] if t["raw"] else (None, None)
        raw = store.raw(pull)[1] if pull else None
        direct = raw[addr[0]]["teamStats"]["fieldGoals"]["attempted"] if raw is not None else None
        pub = public_trace(t, store, made_up)
        pub.update(kind="team-game count from the official box", game=off.code, raw_files=len({p for _, (p, _) in t["raw"]}),
                   value_equals_the_number_in_the_raw_file=same(a["value"], direct), equal=t["resolved"] and same(a["value"], direct))
        res["official_box_trace"] = pub
        private.append(t)
    D.atomic_write(lake.root.parent / "traces_PRIVATE.json", (json.dumps(private, indent=1, sort_keys=True, default=str) + "\n").encode("utf-8"))
    return res


MADE_UP_CLOCK_GAP_S = 1200       # one whole half


@contextmanager
def sparse_clock_allowed():
    """The two hand-built games have 27 rows each, so their game clock has stretches of over a thousand seconds
    without a row and they would end as broken_coverage under the clock-gap cap of the gate (ALG-TN-4 step 3). For
    them, and only inside this block, the cap is lifted to one half; every other gate step runs as written. No held
    game is run inside this block, and the public example says that the cap was lifted."""
    saved = (dict(F.GATE_PARAM_OVERRIDES), Q._C.pop("gate", None), PV._C.pop("gate", None))
    F.GATE_PARAM_OVERRIDES["gate_max_clock_gap_s"] = MADE_UP_CLOCK_GAP_S
    try:
        yield
    finally:
        F.GATE_PARAM_OVERRIDES.clear()
        F.GATE_PARAM_OVERRIDES.update(saved[0])
        for mod, old in ((Q, saved[1]), (PV, saved[2])):
            mod._C.pop("gate", None)
            if old is not None:
                mod._C["gate"] = old


def made_up_trace() -> dict:
    """One trace with made-up text: effective field-goal percentage of the home side of the first hand-built game,
    served from the fold alone. Built from nothing; no private data is read."""
    inputs, sources = made_up_inputs()
    root = scratch() / "made_up"
    with sparse_clock_allowed():
        lake = build_lake(root / "lake", inputs, sources)
        store = Store(lake)
        v = Values(store, Q.Session(lake, box="fold_only"))
        a = v.layer.metric(TRACE_IDS["ratio"], "team_game", keys={"game_id": inputs[0].game["game_id"], "team_id": inputs[0].game["home_team_id"]})[0]
        out = public_trace(trace(v, a), store, made_up=True)
    out["gate_note"] = (f"hand-built game of 27 rows: the clock-gap cap of the game gate is lifted to {MADE_UP_CLOCK_GAP_S} s for it "
                        "(its clock has stretches of over a thousand seconds without a row); every other gate step ran as written")
    shutil.rmtree(root)
    return out


# ============================================================================ the storage cost of lineage (ALG-LN-6)
ONLY_FOR_LINEAGE = {"pbp_plays": ("row_sha256",)}          # every other key column is also a key or an address the table needs anyway
LINEAGE_COLUMNS = {"pbp_plays": ("file_index", "row_sha256"), "events": ("source_play_id", "occurrence"), "state_transitions": ("source_event_id",),
                   "state_segments": ("opened_by_transition_id",), "possessions": ("start_transition_id", "end_transition_id"),
                   "chances": ("start_transition_id", "end_transition_id", "possession_key"), "lineup_stints": ("start_transition_id", "end_transition_id"),
                   "game_gate_results": ("state_version",)}


def overhead(lake: Lake, res: Resolver, work: Path) -> dict:
    """ALG-LN-6 over the partitions of the current snapshot: bytes of the lineage key columns (compressed, from the
    Parquet footer), of the manifests and of the run records that wrote them, per row and as a share of the
    partition bytes. And the size of the rejected option: one stored row per (output row, input row)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    run_ok, run_all_ = Counter(), Counter()
    for p in lake.root.glob("catalog/stage_runs/*/*.json"):
        doc = json.loads(p.read_text(encoding="utf-8"))
        run_all_[doc["stage"]] += p.stat().st_size
        if doc["status"] == "ok":
            run_ok[(doc["stage"], doc.get("output_key"))] += p.stat().st_size
    per, by_col = defaultdict(Counter), Counter()
    for (table, gid), key in sorted(res.bound.items()):
        path = lake.part_path(table, key, gid)
        md = pq.ParquetFile(path).metadata
        cols = {}
        for g in range(md.num_row_groups):
            rg = md.row_group(g)
            for i in range(rg.num_columns):
                cols[rg.column(i).path_in_schema] = cols.get(rg.column(i).path_in_schema, 0) + rg.column(i).total_compressed_size
        d = per[table]
        d["partitions"] += 1
        d["n_rows"] += md.num_rows
        d["partition_bytes"] += path.stat().st_size
        d["key_column_bytes"] += sum(cols.get(c, 0) for c in LINEAGE_COLUMNS.get(table, ()))
        d["only_for_lineage_bytes"] += sum(cols.get(c, 0) for c in ONLY_FOR_LINEAGE.get(table, ()))
        for c in LINEAGE_COLUMNS.get(table, ()):
            by_col[(table, c)] += cols.get(c, 0)
        d["manifest_bytes"] += (lake.key_dir(table, key) / "_manifest.json").stat().st_size
        stage = PV.TABLES[table]["stage"]
        d["run_record_bytes"] += run_ok.get((stage, key), 0) // len(STAGE_TABLE[stage]["writes"])
    tables = {}
    for t, d in sorted(per.items()):
        fixed = d["key_column_bytes"] + d["manifest_bytes"]
        tables[t] = {"lineage_class": CLASS_OF[t], "partitions": d["partitions"], "n_rows": d["n_rows"], "partition_bytes": d["partition_bytes"],
                     "key_column_bytes_by_column": {c: by_col[(t, c)] for c in LINEAGE_COLUMNS.get(t, ())}, "key_column_bytes": d["key_column_bytes"],
                     "manifest_bytes": d["manifest_bytes"],
                     "bytes_per_row_without_run_records": round(fixed / max(1, d["n_rows"]), 2),
                     "share_of_partition_bytes_without_run_records": round(fixed / d["partition_bytes"], 4),
                     "_run_record_bytes": d["run_record_bytes"], "_bytes_per_row": round((fixed + d["run_record_bytes"]) / max(1, d["n_rows"]), 2)}
    tot = Counter()
    for d in per.values():
        tot.update(d)
    fixed = tot["key_column_bytes"] + tot["manifest_bytes"]
    # the rejected option of DD-LN-1: an edge table
    edges = []
    for (table, gid), _ in sorted(res.bound.items()):
        for rid, row in res.by(table, gid).items():
            for n in res.inputs(table, gid, row):
                if n[0] == "raw":
                    edges.append((table, rid, "raw_pulls", f"{n[1]}#{n[2]}"))
                elif n[0] == "row":
                    edges.append((table, rid, n[1], n[2]))
                else:
                    edges += [(table, rid, n[1], x) for x in res.by(n[1], gid)]
    ep = D.ensure_private(work) / "edges.parquet"
    ep.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"out_table": [e[0] for e in edges], "out_row": [e[1] for e in edges], "in_table": [e[2] for e in edges],
                             "in_row": [e[3] for e in edges]}), ep, compression="zstd")
    edge_bytes = ep.stat().st_size
    ep.unlink()
    cat = lambda pattern: sum(p.stat().st_size for p in lake.root.glob(pattern))        # noqa: E731
    return {"scope": "the partitions of the current snapshot", "per_table": tables,
            "total": {"n_rows": tot["n_rows"], "partitions": tot["partitions"], "partition_bytes": tot["partition_bytes"],
                      "key_column_bytes": tot["key_column_bytes"], "manifest_bytes": tot["manifest_bytes"],
                      "key_column_bytes_that_exist_only_for_lineage": tot["only_for_lineage_bytes"],
                      "share_of_partition_bytes_of_manifests_and_columns_only_for_lineage": round((tot["only_for_lineage_bytes"] + tot["manifest_bytes"]) / tot["partition_bytes"], 4),
                      "bytes_per_row_without_run_records": round(fixed / max(1, tot["n_rows"]), 2),
                      "share_of_partition_bytes_without_run_records": round(fixed / tot["partition_bytes"], 4),
                      "_run_record_bytes": tot["run_record_bytes"],
                      "_bytes_per_row": round((fixed + tot["run_record_bytes"]) / max(1, tot["n_rows"]), 2),
                      "_share_of_partition_bytes": round((fixed + tot["run_record_bytes"]) / tot["partition_bytes"], 4)},
            "edge_table_rejected_option": {"edges": len(edges), "bytes": edge_bytes, "bytes_per_output_row": round(edge_bytes / max(1, tot["n_rows"]), 2),
                                           "share_of_partition_bytes": round(edge_bytes / tot["partition_bytes"], 4),
                                           "times_the_key_columns_and_manifests": round(edge_bytes / max(1, fixed), 2)},
            "catalogue": {"version_documents": len(list(lake.root.glob("catalog/versions/*.json"))), "version_document_bytes": cat("catalog/versions/*.json"),
                          "snapshot_log_bytes": cat("catalog/snapshots.jsonl"), "_run_record_bytes_all_statuses": sum(run_all_.values()),
                          "_pointer_log_bytes": cat("catalog/current_pointers/*/*/*.jsonl")}}


def manifest_chain(lake: Lake, table: str, key: str, _memo=None) -> int:
    """Hops of the manifest chain from one partition to a raw pull (the count R-DQ-04 bounds): the longest way."""
    memo = _memo if _memo is not None else {}
    if (table, key) not in memo:
        best = 0
        for i in (lake.manifest(table, key) or {}).get("inputs", []):
            src = i["source"]
            if src.get("pull_id"):
                best = max(best, 1)
            elif src.get("output_key") and src.get("table") in PV.TABLES:
                best = max(best, 1 + manifest_chain(lake, src["table"], src["output_key"], memo))
        memo[(table, key)] = best
    return memo[(table, key)]


# =========================================================================================================== the run
HASHED_ID_TABLES = ("events", "state_transitions", "state_segments", "possessions", "chances", "lineup_stints", "team_game_pbp", "player_game_pbp")


def duplicate_ids(res: Resolver) -> int:
    """Row ids that occur twice: inside a partition, and across the games for the ids that hold the game."""
    dup = 0
    seen = defaultdict(set)
    for (table, gid), key in res.bound.items():
        rows = res.s.rows(table, key, gid)
        ids = [ROW_ID[table](r) for r in rows]
        dup += len(ids) - len(set(ids))
        if table in HASHED_ID_TABLES:
            dup += len(seen[table] & set(ids))
            seen[table] |= set(ids)
    return dup


def _paths(lake: Lake) -> set:
    return {str(p.relative_to(lake.root)) for p in lake.root.glob("raw/**/*.json.gz")} | {str(p.relative_to(lake.root)) for p in lake.root.glob("processed/**/*") if p.is_file()}


def _nest_counts(counts: dict) -> dict:
    out = defaultdict(dict)
    for k, v in sorted(counts.items()):
        t, _, m = k.partition(".")
        out[t][m] = v
    return dict(out)


def run_all(codes=None, write=True, made_up=False, clean_builds=True) -> dict:
    t_all = time.perf_counter()
    pack = D.load_pack()
    if made_up:
        inputs, sources = made_up_inputs()
        forbidden, root = set(), scratch() / "made_up_run"
    else:
        inputs = Q.load_inputs(codes)
        if not inputs:
            raise SystemExit("the private play-by-play is absent: nothing to run (try --made-up)")
        games = D.discover_games()
        refs, forbidden = {r.code: r for r in games}, games.forbidden_strings()
        sources = {gi.code: held_sources(refs[gi.code], gi) for gi in inputs}
        root = scratch() if codes is None else scratch() / "part"       # a part never touches the lake of the full run
    code_of = {gi.game["game_id"]: gi.code for gi in inputs}

    # -- the first build, a second run as written, a second run planned from the run records
    t0 = time.perf_counter()
    lake = build_lake(root / "lake", inputs, sources)
    build_s = time.perf_counter() - t0
    first = RunIndex(lake).docs
    paths0, keys0 = _paths(lake), bind(lake)
    t0 = time.perf_counter()
    st_again = rerun(lake, inputs)
    again_s = time.perf_counter() - t0
    paths1, keys1 = _paths(lake), bind(lake)
    t0 = time.perf_counter()
    st_plan = rerun_planned(lake, inputs)
    plan_s = time.perf_counter() - t0
    paths2, keys2 = _paths(lake), bind(lake)
    tr = trace_test(lake, Store(lake), inputs, made_up)

    # -- one synthetic correction per game (item 4), as a second pull
    turns, corrected = {}, {}
    for i, gi in enumerate(inputs):
        c = correct_game(lake, gi, sources.get(gi.code), i)
        if c:
            gid = gi.game["game_id"]
            pulls = [p["pull_id"] for p in lake.cat("pbp_version_pulls") if p["game_id"] == gid]
            turns[gi.code] = i
            corrected[gid] = {"kind": c["kind"], "t_before": c["t_before"], "pulls": [pulls[0], pulls[-1]], "stages": c["report"]["stages"]}

    # -- the same again into an empty folder
    lake_b = build_lake(root / "lake_b", inputs, sources)
    for gi in inputs:
        if gi.code in turns:
            correct_game(lake_b, gi, sources.get(gi.code), turns[gi.code])
    fa, fb = Q.content_files(lake), Q.content_files(lake_b)
    shutil.rmtree(lake_b.root)

    # -- served values (the named list of item 2), logged like a product would
    session = Q.Session(lake)
    layer = Q.Layer(session)
    for mid, grain in Q.first_binding_calls(pack):
        layer.metric(mid, grain, consumer=CONSUMER)
    store = Store(lake)
    latest = Resolver(store, bind(lake))
    befores = {gid: Resolver(store, bind(lake, c["t_before"], [gid])) for gid, c in corrected.items()}
    values = Values(store, session, layer, latest)

    # -- the brute-force lists of every game, and the lineage rules against them
    half = Resolver(store, bind(lake), closed=False)
    cross, totals, half_totals, misses = {}, Counter(), Counter(), []
    t0 = time.perf_counter()
    for gi in inputs:
        gid = gi.game["game_id"]
        brute = brute_game(latest, gid, gi.game)
        cross[gid] = cross_check_game(latest, gid, gi.game, brute)
        totals.update(cross[gid]["counts"])
        misses += [dict(m, game=gi.code) for m in cross[gid]["bad"]]
        half_totals.update(cross_check_game(half, gid, gi.game, brute)["counts"])
    cross_s = time.perf_counter() - t0
    D.atomic_write(root / "cross_check_misses_PRIVATE.json", (json.dumps(misses, indent=1, default=str) + "\n").encode("utf-8"))
    t0 = time.perf_counter()
    sample = sample_test(lake, store, latest, befores, values, cross)
    sample_s = time.perf_counter() - t0
    old = old_version_test(lake, latest, befores, corrected)
    by_table = _nest_counts(totals)
    half_by = _nest_counts(half_totals)
    range_tables = ("possessions", "chances", "lineup_stints")
    cross_res = {
        "games": len(cross), "method": "every input row of a game deleted once, the stage run again, the changed output rows noted",
        "by_table": by_table,
        "sampled_rows_checked": sum(t.get("sampled_in_the_cross_check", 0) for t in sample["per_table"].values()),
        "sampled_rows_whose_inputs_differ": sum(t.get("sampled_whose_inputs_differ_from_brute_force", 0) for t in sample["per_table"].values()),
        "all_rows_checked": sum(by_table[t]["n_rows"] for t in by_table), "all_rows_whose_inputs_differ": len({(m["game"], m["table"], m["row"]) for m in misses}),
        "inputs_after_the_row": sum(by_table[t]["inputs_after_the_row"] for t in range_tables),
        "earlier_inputs_that_change_a_column_of_the_rows_own": sum(by_table[t]["earlier_inputs_that_change_a_column_of_the_rows_own"] for t in range_tables),
        "rows_that_exist_through_the_state_carried_in": sum(by_table[t]["rows_that_exist_through_the_state_carried_in"] for t in range_tables),
        "range_read_as_first_written_half_open": {t: {"n_rows": half_by[t]["n_rows"], "rows_whose_inputs_differ": half_by[t]["n_rows"] - half_by[t]["own_inputs_equal_the_rule"]}
                                                  for t in range_tables},
    }

    # -- hops: the manifest chain (what R-DQ-04 bounds) and the row chain (what the resolver walked)
    memo = {}
    man_hops = defaultdict(int)
    for p in lake.partitions():
        table, key, _ = _part_of(lake, p)
        man_hops[table] = max(man_hops[table], manifest_chain(lake, table, key, memo))
    hops = {"bound": params()["lineage_max_hops"], "manifest_chain_by_table": dict(sorted(man_hops.items())),
            "row_chain_by_table": sample["largest_hops_by_table"], "largest_manifest_chain": max(man_hops.values()),
            "largest_manifest_chain_of_a_served_value": 1 + max(man_hops[t] for t in ("team_game_pbp", "player_game_pbp", "team_box", "player_box") if t in man_hops),
            "largest_row_chain": sample["largest_hops"],
            "tables_over_the_bound_by_manifest_chain": sorted(t for t, h in man_hops.items() if h > params()["lineage_max_hops"]),
            "tables_over_the_bound_by_row_chain": sorted(t for t, h in sample["largest_hops_by_table"].items() if h > params()["lineage_max_hops"])}

    # -- the graph, what the code reaches, the run records, a forced failure
    graph = graph_checks(pack, lake)
    audit = code_audit()
    graph["code_reach"] = {"method": "names followed from the functions of a stage through the repo modules they name",
                           "stages_reaching_a_file_they_do_not_declare": sum(1 for a in audit.values() if a["reached_not_declared"]), "per_stage": audit}
    cfg = config_audit(lake, inputs[0].game)
    graph["config_reads"] = {"method": "a recorder on the two harness configs while each stage runs on one game",
                             "stages_reading_a_key_they_do_not_declare": sum(1 for a in cfg.values() if a["read_not_declared"]), "per_stage": cfg}
    rr = run_record_check(lake, pack)
    rr["first_build"] = {"stage_executions": len(first), "by_status": dict(Counter(r["status"] for r in first))}
    rr["forced_failure"] = forced_failure(inputs[0], sources.get(inputs[0].code), root / "failure")

    # -- tamper, selective re-run, trace, storage cost
    t0 = time.perf_counter()
    tamper = tamper_test(lake, root / "tamper", inputs, sources, corrected)
    tamper_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    selective = selective_rerun(lake, inputs, sources, turns, root / "selective", clean=clean_builds)
    selective_s = time.perf_counter() - t0
    tr["made_up_example"] = made_up_trace()
    over = overhead(lake, latest, root / "edges")

    n_exec = sum(len(v) for v in st_again.values())
    dur = sum(r["duration_s"] for r in first)
    result = {
        "pack": {"pack": pack["pack"], "version": pack["version"], "item": "lineage"}, "tool": ME,
        "scope": {"games": len(inputs), "codes": [gi.code for gi in inputs], "made_up_games_only": made_up,
                  "games_with_official_team_box": sum(bool(gi.team_box) for gi in inputs), "source_files_registered": len({(s.endpoint, s.request_key) for d in sources.values() for s in d.values()}),
                  "n_rows_in_the_current_snapshot": sum(len(latest.by(t, g)) for (t, g) in latest.bound),
                  "games_with_a_synthetic_correction": len(corrected), "correction_kinds": dict(sorted(Counter(c["kind"] for c in corrected.values()).items())),
                  "pipeline": [REGISTER, "pbp_parse", *INGEST, *Q.PIPELINE, "pbp_diff", "change_sets", "metric_serving"],
                  "changes_in_other_prototypes": [
                      "query_layer.run_ingest takes `source`: the raw file an ingest manifest names",
                      "pbp_versions.run_record writes started_utc and finished_utc; the record of the parse starts before the parse",
                      "pbp_versions writes a run record for pbp_diff and for change_sets; the manifest of a change set names the older output too",
                      "stage declarations completed in pbp_versions.py and query_layer.py: fold_all.py for every stage, the harness file for "
                      "lineup_stints and box_from_pbp, pbp_versions.py for the ingest stages, the fold's config for game_gate"]},
        "graph": graph, "run_records": rr,
        "rebuild": {"content_partitions": len(fa), "second_build_partitions": len(fb), "equal_path_and_file_hash_in_two_builds": sum(1 for k, v in fa.items() if fb.get(k) == v),
                    "paths_only_in_one_build": len(set(fa) ^ set(fb)), "duplicate_row_ids": duplicate_ids(latest),
                    "second_run_as_written": {"stage_executions": n_exec, "skipped_cached": sum(1 for v in st_again.values() for s in v.values() if s == "skipped_cached"),
                                              "files_written": len(paths1 - paths0), "current_outputs_unchanged": keys1 == keys0},
                    "second_run_planned": {"stage_executions": sum(len(v) for v in st_plan.values()),
                                           "skipped_cached": sum(1 for v in st_plan.values() for s in v.values() if s == "skipped_cached"),
                                           "files_written": len(paths2 - paths1), "current_outputs_unchanged": keys2 == keys0}},
        "sample_test": sample, "old_version": old, "cross_check": cross_res, "hops": hops, "selective_rerun": selective, "tamper": tamper, "trace": tr,
        "overhead": over,
        "timing": {"first_build_s": round(build_s, 3), "sum_of_stage_durations_first_build_s": round(dur, 3),
                   "share_of_the_first_build_inside_run_records": round(dur / build_s, 4), "second_run_as_written_s": round(again_s, 3),
                   "second_run_as_written_share": round(again_s / build_s, 4), "second_run_planned_s": round(plan_s, 3),
                   "second_run_planned_share": round(plan_s / build_s, 4), "skip_time_share_bound": params()["skip_time_share"],
                   "brute_force_s": round(cross_s, 1), "sample_test_s": round(sample_s, 1), "tamper_s": round(tamper_s, 1),
                   "selective_rerun_s": round(selective_s, 1), "whole_run_s": round(time.perf_counter() - t_all, 1)},
    }
    result["acceptance"] = acceptance(result)
    D.assert_public_safe(result, forbidden)
    if write and codes is None and not made_up:
        D.write_public_result(RESULT_NAME, result, forbidden)
    return result


def acceptance(r: dict) -> dict:
    """Every acceptance row of the item: met or failed, with the number."""
    p = params()
    s, old, x, g, rr, rb, tm, sel, tr, ov, t, h = (r[k] for k in ("sample_test", "old_version", "cross_check", "graph", "run_records", "rebuild", "tamper",
                                                                "selective_rerun", "trace", "overhead", "timing", "hops"))
    o, n = old["rows_of_the_snapshot_before"], old["rows_of_the_current_snapshot"]
    ff = rr["forced_failure"]
    trials = tm["trials"]
    raw_trials = [x_ for x_ in trials if x_["mode"] != "partition_file"]
    out = {
        "ACC-DP-LN-1": (s["tables"] == s["tables_with_every_sampled_row_resolved"] and o["sampled"] == o["resolved"] and n["sampled"] == n["resolved"]
                        and o["reach_the_new_pull"] == 0 and n["reach_the_old_pull"] == 0,
                        f"{s['resolved']} of {s['sampled']} sampled rows resolve, on {s['tables_with_every_sampled_row_resolved']} of {s['tables']} tables "
                        f"({s['n_rows']} rows in all); {o['resolved']} of {o['sampled']} rows of the snapshots before a correction still resolve, "
                        f"{o['reach_the_new_pull']} reach the new pull; of {n['sampled']} current rows of those games {n['reach_the_old_pull']} reach the old pull"),
        "ACC-DP-LN-2": (x["sampled_rows_whose_inputs_differ"] == 0 and x["all_rows_whose_inputs_differ"] == 0 and x["inputs_after_the_row"] == 0
                        and x["earlier_inputs_that_change_a_column_of_the_rows_own"] == 0,
                        f"{x['sampled_rows_whose_inputs_differ']} of {x['sampled_rows_checked']} sampled rows differ from the brute-force list; over every row of "
                        f"{x['games']} games {x['all_rows_whose_inputs_differ']} of {x['all_rows_checked']}; {x['inputs_after_the_row']} inputs after a row, "
                        f"{x['earlier_inputs_that_change_a_column_of_the_rows_own']} earlier inputs that change a column of the row's own"),
        "ACC-DP-LN-3": (g["cycles"] == g["tables_with_two_writers"] == g["reads_without_writer_or_source"] == 0 and not g["stages_that_differ_from_the_code"]
                        and not g["stages_only_in_the_code"] and not g.get("reads_seen_in_runs_but_not_declared")
                        and g["code_reach"]["stages_reaching_a_file_they_do_not_declare"] == 0 and g["config_reads"]["stages_reading_a_key_they_do_not_declare"] == 0,
                        f"{g['stages']} stages: {g['cycles']} cycles, {g['tables_with_two_writers']} tables with two writers, {g['reads_without_writer_or_source']} reads "
                        f"without a writer; {len(g['stages_that_differ_from_the_code'])} stages differ from the code; "
                        f"{g['code_reach']['stages_reaching_a_file_they_do_not_declare']} reach a code file and "
                        f"{g['config_reads']['stages_reading_a_key_they_do_not_declare']} read a config key they do not declare"),
        "ACC-DP-LN-4": (all(sc["declaring_stage_not_run"] == 0 and sc["stage_run_without_a_reason"] == 0 and sc["stage_skipped_with_a_changed_input"] == 0
                            and sc["current_partitions_equal_to_a_clean_build"] == sc["current_partitions_compared"] for sc in sel.values()),
                        "; ".join(f"{k}: {sc['stages_run']} of {sc['stage_executions']} run ({sc['declaring_stage_run']} declaring, "
                                  f"{sc['stage_below_run_with_a_changed_input']} below with a changed input, {sc['stage_run_without_a_reason']} without a reason)"
                                  for k, sc in sel.items())),
        "ACC-DP-LN-5": (rr["records_with_a_missing_field"] == 0 and not rr["missing_fields"] and rr["version_ids"] == rr["version_ids_that_open_to_their_parts"]
                        and ff["failed_run_records"] == 1 and ff["failed_record_has_error_and_inputs"] and ff["pointers_moved"] == 0
                        and abs(1 - t["share_of_the_first_build_inside_run_records"]) <= p["run_time_tolerance_share"],
                        f"{rr['stage_executions']} stage executions, {rr['records_with_a_missing_field'] + len(rr['missing_fields'])} with a missing field; "
                        f"{rr['version_ids_that_open_to_their_parts']} of {rr['version_ids']} version ids open to their parts; a forced failure left "
                        f"{ff['failed_run_records']} failed record and moved {ff['pointers_moved']} pointers; run records hold "
                        f"{t['share_of_the_first_build_inside_run_records']:.0%} of the wall time of the first build"),
        "ACC-DP-LN-6": (rb["content_partitions"] == rb["equal_path_and_file_hash_in_two_builds"] and rb["paths_only_in_one_build"] == 0 and rb["duplicate_row_ids"] == 0
                        and rb["second_run_as_written"]["files_written"] == 0 and rb["second_run_planned"]["files_written"] == 0
                        and rb["second_run_planned"]["skipped_cached"] == rb["second_run_planned"]["stage_executions"]
                        and t["second_run_planned_share"] <= p["skip_time_share"],
                        f"{rb['equal_path_and_file_hash_in_two_builds']} of {rb['content_partitions']} partitions equal in two builds, {rb['duplicate_row_ids']} duplicate ids; "
                        f"a second run writes {rb['second_run_as_written']['files_written']} files and takes {t['second_run_as_written_share']:.1%} of the first as written, "
                        f"{t['second_run_planned_share']:.1%} planned from the run records"),
        "ACC-DP-LN-7": (tm["mismatches_before_any_change"] == 0 and all(x_["hash_mismatches"] == 1 and x_["the_changed_file_is_the_mismatch"]
                                                                       and x_["partitions_flagged_of_another_game"] == 0
                                                                       and x_["flagged_in_tables_below_in_the_stage_graph"] is not False for x_ in trials)
                        and all(x_["flagged_equal_the_expected_set"] for x_ in raw_trials),
                        f"{len(trials)} trials: {sum(1 for x_ in trials if x_['hash_mismatches'] == 1 and x_['the_changed_file_is_the_mismatch'])} with exactly one mismatch, "
                        f"the changed file; {sum(x_['partitions_flagged_of_another_game'] for x_ in trials)} partitions of another game flagged; "
                        f"{sum(1 for x_ in raw_trials if x_['flagged_equal_the_expected_set'])} of {len(raw_trials)} raw-file trials flag exactly the partitions of that pull"),
        "ACC-DP-LN-8": (tr["traces_equal_to_the_independent_count"] == len(tr["traces"]) == 3 and tr.get("official_box_trace", {}).get("equal", True),
                        f"{tr['traces_equal_to_the_independent_count']} of {len(tr['traces'])} traces reach the raw play rows an independent count gives"),
        "ACC-DP-LN-9": (ov["total"]["_share_of_partition_bytes"] <= p["lineage_overhead_cap_share"],
                        f"{ov['total']['_bytes_per_row']} bytes per row, {ov['total']['_share_of_partition_bytes']:.1%} of the partition bytes "
                        f"(cap {p['lineage_overhead_cap_share']:.0%}); an edge table would be {ov['edge_table_rejected_option']['share_of_partition_bytes']:.0%}"),
        "ACC-DP-LN-10": (not h["tables_over_the_bound_by_manifest_chain"] and not h["tables_over_the_bound_by_row_chain"],
                         f"bound {h['bound']}; manifest chain at most {h['largest_manifest_chain']} (over the bound: {h['tables_over_the_bound_by_manifest_chain'] or 'none'}); "
                         f"row chain at most {h['largest_row_chain']} (over the bound: {h['tables_over_the_bound_by_row_chain'] or 'none'})"),
    }
    return {k: {"status": "met" if ok else "failed", "number": text} for k, (ok, text) in out.items()}


VOLATILE = ("timing",)
VOLATILE_ROWS = ("ACC-DP-LN-5", "ACC-DP-LN-6", "ACC-DP-LN-9")        # their numbers hold times or the bytes of run records


def comparable(result: dict) -> dict:
    """The result without what differs between two runs on the same inputs: times, and keys that start with `_`."""
    def strip(o):
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items() if not str(k).startswith("_")}
        return [strip(v) for v in o] if isinstance(o, list) else o

    out = strip({k: v for k, v in result.items() if k not in VOLATILE})
    out["acceptance"] = {k: v for k, v in out["acceptance"].items() if k not in VOLATILE_ROWS}
    return json.loads(json.dumps(out, sort_keys=True))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--codes", default=None)
    ap.add_argument("--made-up", action="store_true")
    a = ap.parse_args(argv)
    if a.made_up:                                          # the hand-built games only: see sparse_clock_allowed
        with sparse_clock_allowed():
            r = run_all(made_up=True)
        for k, v in r["acceptance"].items():
            print(f"{k}: {v['status']} - {v['number']}")
        print(json.dumps(r["trace"]["made_up_example"], indent=1, ensure_ascii=False))
        print("whole run", r["timing"]["whole_run_s"], "s")
        return 0 if all(v["status"] == "met" for v in r["acceptance"].values()) else 1
    if a.check:
        stored = json.loads((D.RESULTS_DIR / f"{RESULT_NAME}.json").read_text(encoding="utf-8"))
        fresh = run_all(write=False)
        sa, sb = comparable(stored), comparable(fresh)
        print("lineage --check:", "the results file equals a fresh run (timing left out)" if sa == sb else "DIFFERENT from a fresh run")
        if sa != sb:
            print("  keys that differ:", [k for k in sorted(set(sa) | set(sb)) if sa.get(k) != sb.get(k)])
        return 0 if sa == sb else 1
    if a.run or a.made_up:
        r = run_all(a.codes.split(",") if a.codes else None, made_up=a.made_up)
        for k, v in r["acceptance"].items():
            print(f"{k}: {v['status']} - {v['number']}")
        if a.made_up:
            print(json.dumps(r["trace"]["made_up_example"], indent=1, ensure_ascii=False))
        print("whole run", r["timing"]["whole_run_s"], "s")
        return 0 if all(v["status"] == "met" for v in r["acceptance"].values()) else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
