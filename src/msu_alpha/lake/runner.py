"""The runner (ALG-LN-1): held files in, the lake out.

For one game: its source files are registered in the raw store, the game row and the official box are ingested,
the pull is parsed into a play-by-play version, then every stage below the parse runs. A stage whose output key
exists is skipped. The pointers of a game move together after the last stage, or not at all. Every execution of a
stage leaves one run record, a skipped or failed one included. Nothing here makes a network call.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from pathlib import Path

from msu_alpha.lake import held, keys, paths, st_ingest, st_parse
from msu_alpha.lake.catalog import Lake
from msu_alpha.lake.paths import PLAYS_ENDPOINT, SOURCE
from msu_alpha.lake.stages import INGEST, PIPELINE, REGISTER, STAGES
from msu_alpha.state.adapter import neutral_game

BOX_GLOBS = {"team_box_ingest": ("*/[0-9][0-9]_games_teams*.json", "*/[0-9][0-9]_box_teams*.json"),
             "player_box_ingest": ("*/[0-9][0-9]_games_players*.json", "*/[0-9][0-9]_box_players*.json")}


# ------------------------------------------------------------------------------------------------ held files
def read_headers(path):
    """A saved header file -> (headers as a dict, http status). (None, 200) when the pull was saved without one."""
    if path is None or not Path(path).exists():
        return None, 200
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    status = int(m.group(1)) if lines and (m := re.match(r"HTTP/\S+\s+(\d+)", lines[0])) else 200
    return {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:]) if k.strip() and v}, status


def fetched_at(headers, path) -> str:
    """Fetch time of a held file: the Date header; without headers, midnight of the pull-date folder."""
    if headers and headers.get("date"):
        return paths.utc(parsedate_to_datetime(headers["date"]))
    m = re.search(r"(\d{4}-\d{2}-\d{2})", str(path))
    return f"{m.group(1)}T00:00:00.000000Z" if m else "1970-01-01T00:00:00.000000Z"


@dataclass
class SourceFile:
    """One held file other than a play-by-play pull. Read once; private; prints its endpoint only."""
    endpoint: str
    request_key: str = field(repr=False)
    body: bytes = field(repr=False)
    rows: list = field(repr=False)
    fetched: str = field(repr=False)
    headers: dict | None = field(repr=False, default=None)
    sha256: str = field(repr=False, default="")

    @classmethod
    def load(cls, path, endpoint: str) -> "SourceFile":
        path = Path(path)
        body = path.read_bytes()
        headers, _ = read_headers(path.with_suffix(".headers"))
        return cls(endpoint, f"file={path.parent.name}/{path.name}", body, json.loads(body.decode("utf-8")),
                   fetched_at(headers, path), headers, keys.sha256_hex(body))

    @property
    def pull_id(self) -> str:
        return keys.det_id("pl", SOURCE, self.endpoint, self.request_key, self.fetched, self.sha256)


@dataclass
class Source:
    """Where the rows of one game sit in a source file: positions in its top-level list."""
    file: SourceFile
    address: list = field(repr=False, default_factory=list)


@dataclass
class GameInput:
    """Everything one game brings into the lake. Row-level and private; prints as its code only."""
    code: str
    game_id: str = field(repr=False)                               # the id the lake stores (the source's own game id)
    plays_path: str = field(repr=False, default="")
    source_game_id: int = field(repr=False, default=0)             # the id the pull's rows carry: the key of the split register
    sources: dict = field(repr=False, default_factory=dict)        # {ingest stage: Source}
    _body: bytes | None = field(repr=False, default=None)
    _fetched: str | None = field(repr=False, default=None)
    headers: dict | None = field(repr=False, default=None)
    http_status: int = field(repr=False, default=200)

    @property
    def body(self) -> bytes:
        return self._body if self._body is not None else Path(self.plays_path).read_bytes()

    @property
    def fetched(self) -> str:
        return self._fetched or fetched_at(self.headers, self.plays_path)

    def rows_of(self, stage: str) -> list:
        s = self.sources.get(stage)
        return st_ingest.derive(stage, s.file.rows, s.address, self.game_id) if s else []

    games_row = property(lambda self: (self.rows_of("games_ingest") or [None])[0])
    team_box = property(lambda self: self.rows_of("team_box_ingest"))
    player_box = property(lambda self: self.rows_of("player_box_ingest"))

    @property
    def game(self):
        s = self.sources.get("games_ingest")
        return neutral_game(s.file.rows[s.address[0]]) if s else None

    @property
    def record_fetched(self) -> str:
        s = self.sources.get("games_ingest")
        return s.file.fetched if s else ""

    @property
    def box_fetched(self) -> str:
        s = self.sources.get("team_box_ingest") or self.sources.get("player_box_ingest")
        return s.file.fetched if s else ""


def index_sources(root=None) -> dict:
    """{ingest stage: {game id of the source: Source}} over every held games and box file, read once.

    Game record: the latest file that holds the game wins (a game listed before it was played is 0-0 in an older
    file). Team box: one row holds both teams; the last row of the latest file that holds the game. Player box: one
    row per team; the file that holds the most teams of the game, the latest among equals."""
    base = held.source_dir(root)
    out = {s: {} for s in INGEST}
    for f in sorted(base.glob(held.GAMES_FILE_GLOB)):
        try:
            sf = SourceFile.load(f, st_ingest.ENDPOINT["games_ingest"])
        except (OSError, ValueError):
            continue
        for i, g in enumerate(sf.rows if isinstance(sf.rows, list) else []):
            if isinstance(g, dict) and "id" in g and "homePoints" in g:
                out["games_ingest"][g["id"]] = Source(sf, [i])
    for stage, globs in BOX_GLOBS.items():
        for f in sorted(p for g in globs for p in base.glob(g)):
            try:
                sf = SourceFile.load(f, st_ingest.ENDPOINT[stage])
            except (OSError, ValueError):
                continue
            by_game = {}
            for i, r in enumerate(sf.rows if isinstance(sf.rows, list) else []):
                if isinstance(r, dict) and "gameId" in r and ("teamStats" in r or "players" in r):
                    by_game.setdefault(r["gameId"], {})[r.get("teamId")] = i      # a later row of a team replaces it
            for gid, rows in by_game.items():
                idx = sorted(rows.values())
                if stage == "team_box_ingest":
                    out[stage][gid] = Source(sf, idx[-1:])
                elif gid not in out[stage] or len(idx) >= len(out[stage][gid].address):
                    out[stage][gid] = Source(sf, idx)
    return out


def load_inputs(codes=None, root=None, games=None, sources=None, no_record: list | None = None) -> list:
    """The held games as GameInput, in code order. Empty when the private data is absent.
    no_record: takes the codes of games no games file names; such a game is listed, never ingested."""
    games = games if games is not None else held.discover(root)
    if codes is not None:
        want = set(codes)
        games = [g for g in games if g.code in want]
    if not games:
        return []
    sources = sources if sources is not None else index_sources(root)
    out = []
    for g in games:
        rec = sources["games_ingest"].get(g.source_game_id)
        if rec is None or not held.is_final(rec.file.rows[rec.address[0]]):
            if no_record is not None:
                no_record.append(g.code)
            continue
        path = Path(g.pulls[-1])
        headers, status = read_headers(path.with_suffix(".headers"))
        gi = GameInput(g.code, str(rec.file.rows[rec.address[0]]["sourceId"]), str(path), g.source_game_id,
                       {"games_ingest": rec}, headers=headers, http_status=status)
        for stage in ("team_box_ingest", "player_box_ingest"):
            if g.source_game_id in sources[stage]:
                gi.sources[stage] = sources[stage][g.source_game_id]
        out.append(gi)
    return out


# ----------------------------------------------------------------------------------------------------- the run
class Rows(dict):
    """The rows of the partitions a pipeline run is bound to, read when first asked for."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

    def __missing__(self, table):
        self[table] = self.ctx.lake.read_partition(table, self.ctx.keys[table], self.ctx.game["game_id"])
        return self[table]


class Ctx:
    """What one pipeline run of one game is bound to: output key and rows per table, the game row, the repo the
    config is read from."""

    def __init__(self, lake: Lake, game: dict, repo):
        self.lake, self.game, self.repo = lake, game, repo
        self.keys, self.cache = {}, {}
        self.rows = Rows(self)

    def src(self, table) -> dict:
        return {"table": table, "output_key": self.keys[table]}


class Runner:
    """Runs the stage graph over one lake. repo: where config and code are hashed and read from (the repo; a test
    may hand a copy with one value changed)."""

    def __init__(self, lake: Lake | None = None, repo=None, stages=None):
        self.lake = lake if lake is not None else Lake()
        self.repo = Path(repo) if repo else paths.REPO
        self.stages = stages or STAGES
        self._versions, self._fc = {}, None
        self.files_written = 0

    # -- versions and records
    def versions(self, sid: str) -> tuple:
        if sid not in self._versions:
            st = self.stages[sid]
            self._versions[sid] = (keys.code_version(st["code"], self.repo), keys.config_hash(st["config"], self.repo))
        return self._versions[sid]

    def key_of(self, sid: str, inputs) -> str:
        cv, cf = self.versions(sid)
        return keys.output_key(sid, cv, cf, [(n, h) for n, h, _ in inputs])

    def record(self, sid, status, key, inputs, outputs, t0, c0, game_id=None, counts=None, run_id=None, error=None,
               planned=False) -> dict:
        cv, cf = self.versions(sid)
        now, dur = paths.utc_now_iso(), round(time.perf_counter() - t0, 6)
        doc = {"run_id": run_id or paths.new_run_id(), "stage": sid, "status": status, "game_id": game_id,
               "started_utc": paths.utc_plus(now, seconds=-dur), "finished_utc": now, "duration_s": dur,
               "cpu_s": round(time.process_time() - c0, 6), "code_version": cv, "config_hash": cf, "output_key": key,
               "inputs": [{"name": n, "slice_hash": h, "source": s} for n, h, s in inputs], "outputs": outputs,
               "counts": counts or {}, "error": error, "planned": planned}
        return self.lake.write_run(doc, self.stages[sid], self.repo)

    def _write(self, table, key, gid, rows, sid, inputs, run_id, counts=None) -> list:
        cv, cf = self.versions(sid)
        man = [{"name": n, "slice_hash": h, "source": s} for n, h, s in inputs]
        self.files_written += 1
        return self.lake.write_partition(table, key, gid, rows, cv, cf, man, run_id, counts)

    # -- raw files
    def register(self, endpoint, request_key, body, fetched, headers=None, http_status=200, game_id=None, slot="first") -> dict:
        t0, c0 = time.perf_counter(), time.process_time()
        row, new = self.lake.store_raw(endpoint, request_key, body, fetched, headers, http_status, game_id, slot)
        if new:
            self.record(REGISTER, "ok", None, [("response", row["sha256"], {"file": "the response as received", "bytes": row["bytes"]})],
                        [{"table": "raw_pulls", "n_rows": 1, "pull_id": row["pull_id"]}], t0, c0, game_id)
        return dict(row, _new=new)

    def register_source(self, sf: SourceFile) -> dict:
        have = self.lake.pulls().get(sf.pull_id)
        return dict(have, _new=False) if have else self.register(sf.endpoint, sf.request_key, sf.body, sf.fetched, sf.headers, slot="source_file")

    # -- ingest
    def ingest(self, sid: str, gid: str, src: Source, reason="first_build") -> str:
        table = self.stages[sid]["writes"][0]
        pull = self.register_source(src.file)                       # its own run record; the ingest is timed from here
        t0, c0 = time.perf_counter(), time.process_time()
        rows = st_ingest.derive(sid, src.file.rows, src.address, gid)
        inputs = [("source_rows", keys.content_hash(rows), {"table": "raw_pulls", "pull_id": pull["pull_id"], "address": list(src.address)})]
        key, run_id = self.key_of(sid, inputs), paths.new_run_id()
        status = "skipped_cached"
        if not self.lake.manifest(table, key):
            status = "ok"
            self._write(table, key, gid, rows, sid, inputs, run_id)
        self.lake.set_pointer(table, gid, key, src.file.fetched, reason, run_id)
        self.record(sid, status, key, inputs, [{"table": table, "n_rows": len(rows)}], t0, c0, gid, run_id=run_id)
        return status

    # -- the pull: store, version
    def field_classes(self):
        if self._fc is None:
            self._fc = st_parse.load_field_classes(self.repo)
        return self._fc

    def _of_game(self, log: str, gid: str) -> list:
        ck = f"_idx_{log}"
        if not hasattr(self, ck):
            setattr(self, ck, self.lake.by(log, "game_id"))
        return getattr(self, ck).setdefault(gid, [])

    def _log(self, log: str, row: dict) -> None:
        self._of_game(log, row["game_id"])        # the index exists before the append
        self.lake.cat_append(log, row)
        getattr(self, f"_idx_{log}")[row["game_id"]].append(row)

    def parse(self, gid: str, body: bytes, fetched: str, headers=None, http_status=200, slot="first") -> dict:
        """ALG-PV-1 without the diff. -> {pull_id, pbp_version_id, new_pull, new_version, is_change, reason}."""
        pull = self.register(PLAYS_ENDPOINT, f"game={gid}", body, fetched, headers, http_status, gid, slot)
        t0, c0 = time.perf_counter(), time.process_time()
        try:
            version, plays = st_parse.parse_pull(gid, json.loads(body.decode("utf-8")), self.field_classes())
        except Exception as e:
            self.record("pbp_parse", "failed", None, [("raw_pulls", pull["sha256"], {"table": "raw_pulls", "pull_id": pull["pull_id"]})],
                        [], t0, c0, gid, error=f"{type(e).__name__}: {e}"[:500])
            raise
        vid = version["pbp_version_id"]
        known = {v["pbp_version_id"] for v in self._of_game("pbp_versions", gid)}
        pulls = self._of_game("pbp_version_pulls", gid)
        prev = pulls[-1]["pbp_version_id"] if pulls else None
        is_change = prev is not None and prev != vid
        inputs = [("raw_pulls", version["plays_sha256"], {"table": "raw_pulls", "pull_id": pull["pull_id"]})]
        key, run_id = self.key_of("pbp_parse", inputs), paths.new_run_id()
        if vid not in known:
            self._write("pbp_plays", key, gid, plays, "pbp_parse", inputs, run_id, {"pbp_version_id": vid})
            self._log("pbp_versions", dict(version, first_pull_id=pull["pull_id"], known_at_utc=fetched))
            self.record("pbp_parse", "ok", key, inputs, [{"table": "pbp_plays", "n_rows": len(plays)}], t0, c0, gid, run_id=run_id)
        else:
            self.record("pbp_parse", "skipped_cached", key, inputs, [{"table": "pbp_plays", "n_rows": len(plays)}], t0, c0, gid,
                        run_id=run_id)
        if pull["_new"]:
            self._log("pbp_version_pulls", {
                "pull_id": pull["pull_id"], "source": SOURCE, "game_id": gid, "fetched_at_utc": fetched,
                "schedule_slot": slot, "http_status": http_status, "body_sha256": pull["sha256"], "etag": pull["etag"],
                "pbp_version_id": vid, "prev_pbp_version_id": prev, "is_change": is_change, "diff_id": None})
        reason = "pbp_correction" if is_change else "first_build"
        if pull["_new"] or self.lake.current("pbp_plays", gid) is None:
            self.lake.set_pointer("pbp_plays", gid, key, fetched, reason, run_id)
        return {"pull_id": pull["pull_id"], "pbp_version_id": vid, "new_pull": pull["_new"], "new_version": vid not in known,
                "is_change": is_change, "reason": reason, "version": version}

    # -- the stages below the parse
    def pipeline(self, gid: str, known_from_utc: str, reason: str) -> tuple:
        lake = self.lake
        gkey = lake.current("games", gid)
        if gkey is None:
            raise LookupError("a game without a games row cannot be folded (pbp_status missing_record)")
        ctx = Ctx(lake, lake.read_partition("games", gkey, gid)[0], self.repo)
        ctx.keys["games"] = gkey
        ctx.keys["pbp_plays"] = lake.current("pbp_plays", gid)
        report = {}
        for sid in PIPELINE:
            st = self.stages[sid]
            t0, c0 = time.perf_counter(), time.process_time()
            inputs, key = [], None
            try:
                inputs = st["inputs"](ctx)
                key, run_id = self.key_of(sid, inputs), paths.new_run_id()
                counts = {}
                if all(lake.manifest(t, key) for t in st["writes"]):
                    status = "skipped_cached"
                else:
                    status = "ok"
                    out, counts = st["run"](ctx)
                    for t in st["writes"]:
                        ctx.rows[t] = self._write(t, key, gid, out[t], sid, inputs, run_id, counts)
            except Exception as e:
                self.record(sid, "failed", key, inputs, [], t0, c0, gid, error=f"{type(e).__name__}: {e}"[:500])
                raise
            for t in st["writes"]:
                ctx.keys[t] = key
                lake.set_pointer(t, gid, key, known_from_utc, reason, run_id)
            self.record(sid, status, key, inputs,
                        [{"table": t, "n_rows": (lake.manifest(t, key) or {}).get("n_rows")} for t in st["writes"]],
                        t0, c0, gid, counts, run_id)
            report[sid] = status
        return ctx, report

    # -- one game, all games
    def up_to_date(self, gi: GameInput) -> bool:
        """The plan of a second run (ALG-LN-1 step 1b), from pointers and manifests alone: no partition is read.
        True when the held pull is the one registered, and the current output of every stage was made by today's
        code version and config hash from exactly the partitions that are current now. A slice hash is a function of
        the partition it is cut from and of the code that cuts it, so the output key would be the same."""
        lake, gid = self.lake, gi.game_id
        body = gi.body
        pid = keys.det_id("pl", SOURCE, PLAYS_ENDPOINT, f"game={gid}", gi.fetched, keys.sha256_hex(body))
        pulls = self._of_game("pbp_version_pulls", gid)
        if not pulls or pulls[-1]["pull_id"] != pid:
            return False
        for sid in ("pbp_parse",) + INGEST + PIPELINE:
            st = self.stages[sid]
            if sid in INGEST and sid not in gi.sources:
                if lake.current(st["writes"][0], gid) is not None:
                    return False
                continue
            for t in st["writes"]:
                man = lake.manifest(t, lake.current(t, gid))
                if not man or (man["code_version"], man["config_hash"]) != self.versions(sid):
                    return False
                for i in man["inputs"]:
                    s = i.get("source") or {}
                    if sid in INGEST:
                        src = gi.sources[sid]
                        if s.get("pull_id") != src.file.pull_id or s.get("address") != list(src.address):
                            return False
                    elif sid == "pbp_parse":
                        if s.get("pull_id") not in {p["pull_id"] for p in pulls if p["pbp_version_id"] == pulls[-1]["pbp_version_id"]}:
                            return False
                    elif s.get("output_key") != lake.current(s.get("table"), gid):
                        return False
        return True

    def _planned_skips(self, gi: GameInput) -> dict:
        lake, gid, out = self.lake, gi.game_id, {}
        for sid in INGEST + ("pbp_parse",) + PIPELINE:
            if sid in INGEST and sid not in gi.sources:
                continue
            t0, c0 = time.perf_counter(), time.process_time()
            writes = self.stages[sid]["writes"]
            key = lake.current(writes[0], gid)
            man = lake.manifest(writes[0], key)
            self.record(sid, "skipped_cached", key, [(i["name"], i["slice_hash"], i["source"]) for i in man["inputs"]],
                        [{"table": t, "n_rows": lake.manifest(t, key)["n_rows"]} for t in writes], t0, c0, gid, planned=True)
            out[sid] = "skipped_cached"
        return out

    def build_game(self, gi: GameInput, body: bytes | None = None, fetched: str | None = None, slot="first",
                   planned=True) -> dict:
        """One game into the lake. body, fetched: another pull of the same game (a correction).
        planned: when nothing changed, skip every stage from pointers and manifests, reading no partition."""
        gid = gi.game_id
        if body is None and planned and self.up_to_date(gi):
            return {"stages": self._planned_skips(gi), "planned": True, "new_pull": False}
        rep = {"stages": {}, "planned": False}
        with self.lake.transaction():
            for sid in INGEST:
                if sid in gi.sources:
                    rep["stages"][sid] = self.ingest(sid, gid, gi.sources[sid])
            p = self.parse(gid, gi.body if body is None else body, fetched or gi.fetched, gi.headers, gi.http_status, slot)
            rep.update({k: p[k] for k in ("pull_id", "pbp_version_id", "new_pull", "new_version", "is_change")})
            known = fetched or gi.fetched
            if not p["new_pull"]:
                lines = self.lake.pointer_lines("pbp_plays", gid)
                known = lines[-1]["known_from_utc"] if lines else known
            rep["stages"].update(self.pipeline(gid, known, p["reason"])[1])
        return rep

    def build(self, games: list, planned=True, on_game=None) -> dict:
        """Every game in turn. A game that fails leaves its failed run record, moves no pointer and is reported;
        the others go on. -> {code: report or {"error": text}}."""
        out = {}
        for gi in games:
            try:
                out[gi.code] = self.build_game(gi, planned=planned)
            except Exception as e:                                   # the record is written; the run goes on
                out[gi.code] = {"error": f"{type(e).__name__}: {e}"[:300]}
            if on_game:
                on_game(gi, out[gi.code])
        return out


def build(games: list, lake: Lake | None = None, planned=True) -> dict:
    """runner.build(games): the entry point other slices call."""
    return Runner(lake).build(games, planned=planned)
