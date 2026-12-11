"""Where the lake lives and how its files are named (config/data_platform.yaml, cross_item.layout, rule X-10).

Everything built from licensed rows sits under the private root. `ensure_private` refuses a path inside the repo.
A file is written under a temporary name and renamed (R-EN-10), so a stopped job leaves no half-written file.
"""
from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from msu_alpha.lake.held import private_root

REPO = Path(__file__).resolve().parents[3]
PASS = "pbp_only"                     # the only pass of this slice; every partition path holds it
SOURCE = "cbbd"
PLAYS_ENDPOINT = "plays_game"
TIME_FMT = "%Y-%m-%dT%H:%M:%S.%fZ"


class PrivatePathError(PermissionError):
    """A lake path points into the public repo."""


def lake_root() -> Path:
    return private_root() / "lake"


def product_root() -> Path:
    return private_root() / "product"


def ensure_private(path, repo=REPO) -> Path:
    p = Path(path).expanduser().resolve()
    repo = Path(repo).resolve()
    if p == repo or repo in p.parents:
        raise PrivatePathError("a lake path must not be inside the repo (rule X-10)")
    return p


def atomic_write(path, data: bytes) -> Path:
    path = ensure_private(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return path


# ------------------------------------------------------------------------------------------------------- time
def utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(TIME_FMT)


def utc_now_iso() -> str:
    return utc(datetime.now(timezone.utc))


def utc_plus(stamp: str, days: float = 0, seconds: float = 0) -> str:
    return utc(datetime.strptime(stamp, TIME_FMT).replace(tzinfo=timezone.utc) + timedelta(days=days, seconds=seconds))


def new_run_id(now: str | None = None) -> str:
    """run-<UTC start, digits>-<8 random hex>. A run is an event: the one id that is not derived from content."""
    stamp = "".join(c for c in (now or utc_now_iso()) if c.isdigit())
    return f"run-{stamp}-{secrets.token_hex(4)}"


# ------------------------------------------------------------------------------------------------------ layout
def key_dir(root, table: str, stage: str, key: str) -> Path:
    return Path(root) / "processed" / table / f"stage={stage}" / f"key={key}"


def part_path(root, table: str, stage: str, key: str, game_id, pass_: str = PASS) -> Path:
    return key_dir(root, table, stage, key) / f"game_id={game_id}" / f"pass={pass_}" / "part-0.parquet"


def manifest_path(root, table: str, stage: str, key: str) -> Path:
    return key_dir(root, table, stage, key) / "_manifest.json"


def pointer_path(root, table: str, game_id, pass_: str = PASS) -> Path:
    return Path(root) / "catalog" / "current_pointers" / table / f"game_id={game_id}" / f"pass={pass_}.jsonl"


def run_path(root, run_id: str) -> Path:
    """One file per run under the day the run id was made (run-<YYYYMMDD...>-<hex>), so a run is found by its id."""
    d = run_id.split("-")[1]
    return Path(root) / "catalog" / "stage_runs" / f"{d[:4]}-{d[4:6]}-{d[6:8]}" / f"{run_id}.json"


def run_index_path(root, game_id) -> Path:
    """An index, not a source: the run ids of one game with stage, output key and upstream keys. It can be made
    again from the run records."""
    return Path(root) / "catalog" / "index" / "stage_runs" / f"game_id={game_id}.jsonl"


def version_path(root, version_id: str) -> Path:
    return Path(root) / "catalog" / "versions" / f"{version_id}.json"


def log_path(root, name: str) -> Path:
    return Path(root) / "catalog" / f"{name}.jsonl"


def raw_path(endpoint: str, fetched_at_utc: str, sha256: str, source: str = SOURCE) -> Path:
    """Path below the lake root of one stored response."""
    y, m, d = fetched_at_utc[:10].split("-")
    stamp = "".join(c for c in fetched_at_utc if c not in "-:.")
    return Path("raw") / source / endpoint / y / m / d / f"{stamp}_{sha256[:12]}.json.gz"


def part_of(root, path) -> tuple:
    """A partition file -> (table, output key, game id)."""
    rel = Path(path).relative_to(root).parts
    return rel[1], rel[3].split("=", 1)[1], rel[4].split("=", 1)[1]
