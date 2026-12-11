"""Ids and hashes of the lake (config/data_platform.yaml, cross_item.hash and cross_item.ids).

One byte form (canonical JSON) under every hash, and one id table. An id is made from the content that makes a
thing what it is: never a run number, a wall time, a row position or a host name. The reference implementation of
the build freeze is tools/specgen/platform/dplib.py; tests/state_prod/test_keys.py holds this module to it.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import yaml

ID_HEX_LEN = 16                      # cross_item.params.id_hex_len

# prefix -> what it names (cross_item.ids). A prefix is never used for another thing.
ID_PREFIXES = {
    "pl": "pull_id", "pv": "pbp_version_id", "cf": "config_hash", "cv": "code_version", "ok": "output_key",
    "sv": "state_version", "sn": "snapshot_id", "run": "run_id", "tr": "transition_id", "sg": "segment_id",
    "po": "possession_key", "ch": "chance_key", "st": "stint_key", "pg": "player_game_id", "tg": "team_game_id",
    "df": "diff_id", "cs": "change_set_id", "qs": "binding_hash", "mv": "lineage_handle", "sc": "stat_correction_id",
}


def _canon(o):
    if isinstance(o, dict):
        for k in o:
            if not isinstance(k, str):
                raise TypeError(f"canonical JSON needs string keys, got {type(k).__name__}")
        return {k: _canon(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_canon(v) for v in o]
    if isinstance(o, bool) or o is None or isinstance(o, (int, str)):
        return o
    if isinstance(o, float):
        if math.isnan(o) or math.isinf(o):
            raise ValueError("canonical JSON has no NaN or infinity; write null and say why")
        return 0.0 if o == 0.0 else o          # -0.0 and 0.0 are one value
    raise TypeError(f"canonical JSON cannot hold {type(o).__name__}")


def canonical_json(obj) -> bytes:
    """UTF-8, keys sorted by code point, no white space, strings as they are, integers as integers, floats in the
    shortest form that reads back, no NaN or infinity, tuples as lists. Lists keep their order."""
    return json.dumps(_canon(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def content_hash(obj) -> str:
    """Full 64-character sha256 of the canonical form."""
    return sha256_hex(canonical_json(obj))


def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def det_id(prefix: str, *parts) -> str:
    """`<prefix>-<first 16 hex of sha256(canonical JSON of the list of parts)>`."""
    if prefix not in ID_PREFIXES or prefix == "run":
        raise ValueError(f"unknown id prefix {prefix!r}; the id table is cross_item.ids of config/data_platform.yaml")
    if not parts:
        raise ValueError("an id needs at least one part")
    return f"{prefix}-{content_hash(list(parts))[:ID_HEX_LEN]}"


def event_id(game_id, source: str, source_play_id) -> str:
    """Play-by-play event id (R-EN-11): readable, from the source's own play id, stable under a clock fix."""
    for part in (game_id, source, source_play_id):
        if part is None or str(part) == "" or ":" in str(part):
            raise ValueError("event id parts must be non-empty and hold no colon")
    return f"{game_id}:{source}:{source_play_id}"


def transition_id(game_id, pass_: str, trigger_event_id, ttype: str, k: int) -> str:
    """cross_item.ids.transition_id: no clock and no order index inside. trigger = the event id of the row that
    caused the transition, or the word game. k = 0-based count of earlier transitions of that type and trigger."""
    return det_id("tr", game_id, pass_, trigger_event_id or "game", ttype, k)


def segment_id(game_id, pass_: str, dimension: str, dim_key: str, opened_by_transition_id: str) -> str:
    return det_id("sg", game_id, pass_, dimension, dim_key, opened_by_transition_id)


def possession_key(game_id, pass_: str, opened_by_transition_id: str) -> str:
    return det_id("po", game_id, pass_, opened_by_transition_id)


def chance_key(game_id, pass_: str, opened_by_transition_id: str) -> str:
    return det_id("ch", game_id, pass_, opened_by_transition_id)


def row_hash(row: dict, exclude=("row_hash",)) -> str:
    return content_hash({k: v for k, v in row.items() if k not in exclude})[:ID_HEX_LEN]



def slice_hash(rows, columns, key) -> str:
    """Hash of a declared slice of a table: the rows projected to `columns`, sorted by the `key` columns.
    A stage's input key is built from slice hashes, so a change outside the columns a stage reads does not re-run it."""
    columns, key = list(columns), list(key)
    missing = [k for k in key if k not in columns]
    if missing:
        raise ValueError(f"slice key columns {missing} are not in the slice")
    proj = [[r.get(c) for c in columns] for r in rows]
    idx = [columns.index(k) for k in key]
    proj.sort(key=lambda r: canonical_json([r[i] for i in idx]))
    return content_hash({"columns": columns, "rows": proj})


def dig(obj, dotted):
    """Walk a dotted key. In a list a number is an index and a name picks the item whose id matches."""
    for seg in str(dotted).split("."):
        if isinstance(obj, list):
            obj = obj[int(seg)] if seg.isdigit() else next(
                x for x in obj if isinstance(x, dict) and str(x.get("id")) == seg)
        else:
            obj = obj[seg]
    return obj


def config_hash(refs, repo) -> str:
    """`cf-` id of the config a stage declares. refs = [(repo path, [dotted keys] or None for the whole file)].
    Taken over the parsed content: a comment or a key the stage does not read changes nothing."""
    doc = {}
    for path, keys in sorted(refs, key=lambda r: str(r[0])):
        parsed = parsed_yaml(Path(repo) / path)
        doc[str(path)] = parsed if not keys else {k: dig(parsed, k) for k in sorted(keys)}
    return det_id("cf", doc)


_YAML = {}


def parsed_yaml(path):
    """One config file parsed, once per content (a pack is large and a stage table asks for it many times).
    The value is shared: callers read it and never change it."""
    data = Path(path).read_bytes()
    ck = sha256_hex(data)
    if ck not in _YAML:
        _YAML[ck] = yaml.load(data.decode("utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    return _YAML[ck]


def code_version(files, repo, lockfile="uv.lock") -> str:
    """`cv-` id of the code a stage declares: (repo path, sha256 of the bytes) per file, plus the lockfile's hash."""
    repo = Path(repo)
    parts = sorted([str(Path(f).resolve().relative_to(repo.resolve())) if Path(f).is_absolute() else str(f),
                    file_sha256(repo / f)] for f in files)
    lock = repo / lockfile
    return det_id("cv", parts, file_sha256(lock) if lock.exists() else None)


def output_key(stage: str, code_ver: str, cfg_hash: str, input_keys) -> str:
    """`ok-` id of one stage output (R-EN-09, rule X-2). input_keys = [(input name, slice hash or body sha256)]."""
    return det_id("ok", stage, code_ver, cfg_hash, sorted([str(n), str(h)] for n, h in input_keys))


def state_version(fold_output_key: str) -> str:
    """The state version of a game is the output key of its fold stage, written with the `sv-` prefix."""
    if not fold_output_key.startswith("ok-"):
        raise ValueError("state_version is derived from the fold stage's output key (ok-...)")
    return "sv-" + fold_output_key[3:]
