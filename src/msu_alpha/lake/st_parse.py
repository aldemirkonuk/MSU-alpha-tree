"""Stage pbp_parse: one pull of a game's play-by-play -> its version and its pbp_plays rows (ALG-PV-1).

A version is content: two pulls with the same rows in the same order are one version. Every play row keeps its
position in the file, its row hash and the hash of the fields a stage below the parse may read."""
from __future__ import annotations

import re
from collections import Counter

from msu_alpha.lake import keys
from msu_alpha.lake.paths import SOURCE

CLASS_ORDER = ("cosmetic", "timing", "attribution", "structural")
FIELD_CLASSES_KEY = "pbp_versions.params.field_classes.value"
PLATFORM_PATH = "config/data_platform.yaml"
CONFIG = [(PLATFORM_PATH, [FIELD_CLASSES_KEY])]


class FieldClasses:
    """Class of every leaf field of a play row. A path is written with [] for a list position. An empty or null
    container takes the highest class of the listed fields below it. An unknown field is `unclassified`: it is
    counted, and treated as structural so that nothing is silently skipped."""

    def __init__(self, value: dict):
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


def load_field_classes(repo) -> FieldClasses:
    import yaml
    from pathlib import Path

    pack = yaml.safe_load((Path(repo) / PLATFORM_PATH).read_text(encoding="utf-8"))
    return FieldClasses(keys.dig(pack, FIELD_CLASSES_KEY))


def leaves(obj, path=""):
    """(dotted path, value) of every leaf of a play row; a list is walked element by element in order."""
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


def version_fold_input(plays: list) -> str:
    """Hash of the list of the rows' fold_input_sha256 in file order: the input key of the stage below the parse."""
    return keys.content_hash([p["fold_input_sha256"] for p in sorted(plays, key=lambda p: p["file_index"])])


def parse_pull(game_id: str, rows: list, fc: FieldClasses) -> tuple:
    """Play rows of one pull, in file order -> (the pbp_versions row without its catalogue fields, pbp_plays rows)."""
    seen, inst, plays = Counter(), Counter(), []
    unclassified = set()
    for i, r in enumerate(rows):
        spid = str(r["sourceId"])
        k = (r["period"], r["secondsRemaining"])
        for p, _ in leaves(r):
            if fc.of(p) == "unclassified":
                unclassified.add(fc.norm(p))
        plays.append({"source": SOURCE, "game_id": game_id, "pbp_version_id": None, "file_index": i,
                      "source_play_id": spid, "occurrence": seen[spid], "period": r["period"],
                      "seconds_remaining": r["secondsRemaining"], "source_order_index": inst[k],
                      "row_sha256": keys.content_hash(r), "fold_input_sha256": keys.content_hash(fold_input(r, fc)),
                      "body": keys.canonical_json(r).decode("utf-8")})
        seen[spid] += 1
        inst[k] += 1
    plays_sha = keys.content_hash(rows)
    vid = keys.det_id("pv", SOURCE, game_id, plays_sha)
    for p in plays:
        p["pbp_version_id"] = vid
    pos = [(int(r["period"]), -int(r["secondsRemaining"])) for r in rows]
    version = {"source": SOURCE, "game_id": game_id, "pbp_version_id": vid, "plays_sha256": plays_sha,
               "fold_input_sha256": version_fold_input(plays), "n_plays": len(rows),
               "n_duplicate_source_ids": sum(1 for p in plays if p["occurrence"] > 0),
               "n_rows_out_of_clock_order": sum(1 for a, b in zip(pos, pos[1:]) if a > b),
               "unclassified_fields": sorted(unclassified),
               "canonical_rule": "sha256 of the canonical JSON (cross_item.hash) of the play rows in file order"}
    return version, plays
