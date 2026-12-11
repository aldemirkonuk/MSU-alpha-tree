"""The lake and its catalogue: raw store, partitions with a manifest, pointer logs, run records, version files,
snapshots (config/data_platform.yaml: cross_item.layout, rules X-1 to X-3, X-12, X-13; lineage.schemas).

Content partitions hold nothing of a run. Every time and every run id lives here, in append-only logs.
"""
from __future__ import annotations

import gzip
import json
import subprocess
from contextlib import contextmanager
from pathlib import Path

from msu_alpha.lake import keys, parquet, paths
from msu_alpha.lake.paths import PASS, SOURCE

LOCKFILE = "uv.lock"
RUN_FIELDS = ("run_id", "stage", "dag_node", "game_id", "status", "planned", "started_utc", "finished_utc",
              "duration_s", "cpu_s", "gpu_s", "api_calls", "cost_usd", "code_version", "git_commit",
              "n_code_files_not_at_commit", "config_hash", "output_key", "inputs", "outputs", "counts", "error")
INPUT_FIELDS = ("name", "key", "n_rows", "kind", "source")
OUTPUT_FIELDS = ("table", "output_key", "n_rows", "bytes", "content_hash", "file_sha256")
POINTER_FIELDS = ("table_name", "game_id", "pass", "output_key", "supersedes_output_key", "set_at_utc",
                  "known_from_utc", "reason", "set_by_run_id")
_GIT = {}


def _dumps(doc) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def git_state(files, repo=paths.REPO) -> dict:
    """Commit of the repo and how many of the declared files are not at it. Information only, never part of a key.
    Two read-only git calls per process."""
    repo = Path(repo)
    if repo not in _GIT:
        _GIT[repo] = (None, None)
        try:
            head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20)
            st = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=all"],
                                capture_output=True, text=True, timeout=20)
            if head.returncode == 0 and st.returncode == 0:
                _GIT[repo] = (head.stdout.strip(), {ln[3:].strip().strip('"') for ln in st.stdout.splitlines() if ln.strip()})
        except (OSError, subprocess.SubprocessError):
            pass
    commit, dirty = _GIT[repo]
    return {"commit": commit, "files_not_at_commit": None if dirty is None else sum(1 for f in files if str(f) in dirty)}


def code_doc(files, repo=paths.REPO) -> dict:
    """The parts keys.code_version hashes: [repo path, sha256] per declared file, and the lockfile's sha256."""
    repo = Path(repo)
    lock = repo / LOCKFILE
    return {"files": sorted([str(f), keys.file_sha256(repo / f)] for f in files),
            "lockfile_sha256": keys.file_sha256(lock) if lock.exists() else None}


def config_doc(refs, repo=paths.REPO) -> dict:
    """The parsed values keys.config_hash hashes: {config path: the whole file, or {declared key: value}}."""
    doc = {}
    for path, ks in sorted(refs, key=lambda r: str(r[0])):
        parsed = keys.parsed_yaml(Path(repo) / path)
        doc[str(path)] = parsed if not ks else {k: keys.dig(parsed, k) for k in sorted(ks)}
    return doc


def id_of_code_doc(doc: dict) -> str:
    return keys.det_id("cv", doc["files"], doc["lockfile_sha256"])


def id_of_config_doc(doc: dict) -> str:
    return keys.det_id("cf", doc)


class Lake:
    """One lake under a private root."""

    def __init__(self, root=None):
        self.root = paths.ensure_private(root or paths.lake_root())
        self._logs = {}                 # log name -> rows, read once and kept up on every append
        self._pending = None            # pointer lines of an open transaction
        self._manifests = {}
        self._noted = set()

    # -- append-only logs -------------------------------------------------------------------------------------
    def cat(self, name: str) -> list:
        if name not in self._logs:
            p = paths.log_path(self.root, name)
            self._logs[name] = ([json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line]
                                if p.exists() else [])
        return self._logs[name]

    def cat_append(self, name: str, row: dict) -> None:
        rows = self.cat(name)
        p = paths.log_path(self.root, name)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
        rows.append(row)

    def by(self, name: str, column: str) -> dict:
        """{value of column: [rows]} of a log, built once per call (callers keep it for a run)."""
        out = {}
        for r in self.cat(name):
            out.setdefault(r.get(column), []).append(r)
        return out

    # -- raw store ----------------------------------------------------------------------------------------------
    def store_raw(self, endpoint: str, request_key: str, body: bytes, fetched_at_utc: str, headers=None,
                  http_status=200, game_id=None, schedule_slot="first") -> tuple:
        """The response is stored before it is parsed (ALG-PV-1 step 1). -> (raw_pulls row, True when it is new).
        A pull is an event, so the same bytes fetched at another time are another row; the same event is one row."""
        sha = keys.sha256_hex(body)
        pull_id = keys.det_id("pl", SOURCE, endpoint, request_key, fetched_at_utc, sha)
        have = self.pulls().get(pull_id)
        if have is not None:
            return have, False
        rel = paths.raw_path(endpoint, fetched_at_utc, sha)
        if not (self.root / rel).exists():
            paths.atomic_write(self.root / rel, gzip.compress(body, mtime=0))
        row = {"pull_id": pull_id, "source": SOURCE, "endpoint": endpoint, "game_id": game_id, "request_key": request_key,
               "fetched_at_utc": fetched_at_utc, "schedule_slot": schedule_slot, "http_status": http_status, "sha256": sha,
               "sha256_received": sha, "body_path": str(rel), "bytes": len(body), "etag": (headers or {}).get("etag"),
               "headers": headers, "has_headers": headers is not None}
        self.cat_append("raw_pulls", row)
        self._pulls[pull_id] = row
        return row, True

    def pulls(self) -> dict:
        if not hasattr(self, "_pulls"):
            self._pulls = {p["pull_id"]: p for p in self.cat("raw_pulls")}
        return self._pulls

    def raw_body(self, pull: dict) -> bytes:
        return gzip.decompress((self.root / pull["body_path"]).read_bytes())

    # -- content partitions -------------------------------------------------------------------------------------
    def part_path(self, table: str, key: str, game_id) -> Path:
        return paths.part_path(self.root, table, parquet.TABLES[table]["stage"], key, game_id)

    def key_dir(self, table: str, key: str) -> Path:
        return paths.key_dir(self.root, table, parquet.TABLES[table]["stage"], key)

    def manifest(self, table: str, key):
        if key is None:
            return None
        ck = (table, key)
        if ck not in self._manifests:
            p = paths.manifest_path(self.root, table, parquet.TABLES[table]["stage"], key)
            if not p.exists():
                return None
            self._manifests[ck] = json.loads(p.read_text(encoding="utf-8"))
        return self._manifests[ck]

    def write_partition(self, table, key, game_id, rows, cv, cf, inputs, run_id, counts=None) -> list:
        """One partition and its manifest (the stage_outputs row). -> the rows as stored."""
        w = parquet.write(self.part_path(table, key, game_id), table, rows, key, cv, cf)
        man = {"table_name": table, "output_key": key, "stage": parquet.TABLES[table]["stage"], "game_id": game_id,
               "pass": PASS, "code_version": cv, "config_hash": cf, "inputs": inputs, "n_rows": w["n_rows"],
               "bytes": w["bytes"], "content_hash": w["content_hash"], "file_sha256": w["file_sha256"],
               "schema_version": parquet.SCHEMA_VERSION, "first_run_id": run_id, "created_utc": paths.utc_now_iso(),
               "counts": counts or {}}
        paths.atomic_write(paths.manifest_path(self.root, table, man["stage"], key), _dumps(man))
        self._manifests[(table, key)] = man
        return w["rows"]

    def read_partition(self, table, key, game_id) -> list:
        return parquet.read(self.part_path(table, key, game_id), table)

    def partitions(self, tables=None) -> list:
        return sorted(p for p in self.root.glob("processed/*/stage=*/key=*/game_id=*/pass=*/part-0.parquet")
                      if tables is None or p.relative_to(self.root).parts[1] in tables)

    def games(self) -> list:
        base = self.root / "catalog" / "current_pointers" / "games"
        return sorted(p.name.split("=", 1)[1] for p in base.glob("game_id=*")) if base.is_dir() else []

    # -- pointers: the lines of one game move together, after the last stage, or not at all (rule X-13) -----------
    def _stored_pointer_lines(self, table, game_id) -> list:
        p = paths.pointer_path(self.root, table, game_id)
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line] if p.exists() else []

    def pointer_lines(self, table, game_id) -> list:
        base = self._stored_pointer_lines(table, game_id)
        return base + [ln for t, g, ln in (self._pending or ()) if t == table and g == game_id]

    def current(self, table, game_id):
        lines = self.pointer_lines(table, game_id)
        return lines[-1]["output_key"] if lines else None

    def set_pointer(self, table, game_id, key, known_from_utc, reason, run_id) -> bool:
        """Append a pointer line when the key is not the current one. The log is never rewritten (rule X-3)."""
        cur = self.current(table, game_id)
        if cur == key:
            return False
        line = {"table_name": table, "game_id": game_id, "pass": PASS, "output_key": key, "supersedes_output_key": cur,
                "set_at_utc": None, "known_from_utc": known_from_utc, "reason": reason, "set_by_run_id": run_id}
        if self._pending is None:
            self._append_pointers([(table, game_id, line)])
        else:
            self._pending.append((table, game_id, line))
        return True

    def _append_pointers(self, lines) -> int:
        now = paths.utc_now_iso()
        for table, gid, line in lines:
            p = paths.pointer_path(self.root, table, gid)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(line, set_at_utc=now), sort_keys=True) + "\n")
        return len(lines)

    @contextmanager
    def transaction(self):
        """Pointer moves inside are held back and appended together at the end. An error appends none."""
        if self._pending is not None:
            yield self
            return
        self._pending = []
        try:
            yield self
        except BaseException:
            self._pending = None
            raise
        lines, self._pending = self._pending, None
        self.pointer_lines_added = getattr(self, "pointer_lines_added", 0) + self._append_pointers(lines)

    # -- versions, stored once under their id ---------------------------------------------------------------------
    def version_doc(self, vid: str):
        p = paths.version_path(self.root, vid)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def note_versions(self, stage: dict, cv: str, cf: str, repo=paths.REPO) -> None:
        for vid, make, fn in ((cv, lambda: code_doc(stage["code"], repo), id_of_code_doc),
                              (cf, lambda: config_doc(stage["config"], repo), id_of_config_doc)):
            if vid in self._noted:
                continue
            p = paths.version_path(self.root, vid)
            if not p.exists():
                doc = make()
                if fn(doc) != vid:
                    raise ValueError(f"the parts of {vid} do not give its id")
                paths.atomic_write(p, _dumps(doc))
            self._noted.add(vid)

    # -- run records (N-RR-11): one file per execution of a stage, skipped ones included --------------------------
    def write_run(self, doc: dict, stage: dict, repo=paths.REPO) -> dict:
        """Completes the record to RUN_FIELDS: every input with its kind, source and the rows of the partition it was
        cut from; every output with rows, bytes and hashes."""
        sid, key = doc["stage"], doc.get("output_key")
        self.note_versions(stage, doc["code_version"], doc["config_hash"], repo)
        ins = []
        for i in doc["inputs"]:
            src = dict(i.get("source") or {})
            man = self.manifest(src["table"], src["output_key"]) if src.get("output_key") and src.get("table") in parquet.TABLES else None
            raw = bool(src.get("pull_id")) or src.get("table") in ("raw_file", "raw_pulls") or "file" in src
            ins.append({"name": i["name"], "key": i["slice_hash"], "kind": "raw_file" if raw else "slice",
                        "n_rows": man["n_rows"] if man else None, "source": src})
        outs = []
        for o in doc["outputs"]:
            m = (self.manifest(o["table"], key) if key and o["table"] in parquet.TABLES else None) or {}
            outs.append({**o, "output_key": key, "n_rows": o.get("n_rows"), "bytes": m.get("bytes"),
                         "content_hash": m.get("content_hash"), "file_sha256": m.get("file_sha256")})
        gid = doc.get("game_id")
        git = git_state(stage["code"], repo)
        rec = {"run_id": doc["run_id"], "stage": sid, "dag_node": f"{sid}:{gid}" if gid else sid, "game_id": gid,
               "status": doc["status"], "planned": bool(doc.get("planned")), "started_utc": doc["started_utc"],
               "finished_utc": doc["finished_utc"], "duration_s": doc["duration_s"], "cpu_s": doc["cpu_s"], "gpu_s": 0.0,
               "api_calls": 0, "cost_usd": 0.0, "code_version": doc["code_version"], "git_commit": git["commit"],
               "n_code_files_not_at_commit": git["files_not_at_commit"], "config_hash": doc["config_hash"],
               "output_key": key, "inputs": ins, "outputs": outs, "counts": doc.get("counts") or {},
               "error": doc.get("error")}
        paths.atomic_write(paths.run_path(self.root, rec["run_id"]), _dumps(rec))
        if gid:                             # the index of the runs of a game: one line per run, read by lineage
            up = {i["source"]["table"]: i["source"]["output_key"] for i in ins if (i.get("source") or {}).get("output_key")}
            p = paths.run_index_path(self.root, gid)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"run_id": rec["run_id"], "stage": sid, "status": rec["status"], "output_key": key,
                                     "code_version": rec["code_version"], "config_hash": rec["config_hash"],
                                     "upstream": up}, sort_keys=True) + "\n")
        self.runs_written = getattr(self, "runs_written", 0) + 1
        return rec

    def run(self, run_id: str):
        p = paths.run_path(self.root, run_id)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def run_index(self, game_id) -> list:
        p = paths.run_index_path(self.root, game_id)
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line] if p.exists() else []

    def runs(self) -> list:
        """Every run record, in the order the runs ended."""
        docs = [json.loads(p.read_text(encoding="utf-8")) for p in self.root.glob("catalog/stage_runs/*/*.json")]
        return sorted(docs, key=lambda r: (r["finished_utc"], r["run_id"]))

    # -- snapshots ------------------------------------------------------------------------------------------------
    def snapshots(self) -> dict:
        return {r["snapshot_id"]: r for r in self.cat("snapshots")}

    def log_snapshot(self, snapshot_id: str, bound: dict, as_of) -> None:
        """The outputs a snapshot id stands for. Without the row the id is a hash nobody can open (rule X-12)."""
        if any(r["snapshot_id"] == snapshot_id for r in self.cat("snapshots")):
            return
        self.cat_append("snapshots", {"snapshot_id": snapshot_id, "as_of_known_utc": None if as_of == "latest" else as_of,
                                      "logged_utc": paths.utc_now_iso(), "n_partitions": len(bound),
                                      "bound": sorted([t, g, PASS, k] for (t, g), k in bound.items())})

    # -- what must never change -------------------------------------------------------------------------------------
    def content_files(self) -> dict:
        """{path below the root: sha256} of every content partition."""
        return {str(p.relative_to(self.root)): keys.file_sha256(p) for p in self.partitions()}

    def raw_files(self) -> dict:
        return {str(p.relative_to(self.root)): keys.file_sha256(p) for p in sorted(self.root.glob("raw/**/*.json.gz"))}
