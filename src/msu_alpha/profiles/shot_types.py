"""The shot-type list (config/movement_grammar/shot_types.yaml) and the level-1 reader.

Level 1 is read from one play-by-play shot row by itself: the play type gives the core type (five values), the text
after the shooter's name gives the detail (thirteen values, long text form only). Nothing here looks at the row
before or after, because the feed does not keep the order of rows inside one clock second.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
SHOT_TYPES = REPO / "config" / "movement_grammar" / "shot_types.yaml"

_SHORT = re.compile(r"\b(made|missed)\b\s+(.*)", re.S)
_LONG = re.compile(r"\b(makes|misses)\b\s+(.*)", re.S)
_FEET = re.compile(r"\b(\d{1,2})-foot\b\s*")
_TRIP = re.compile(r"\b(\d) of (\d)\b")


@lru_cache(maxsize=4)
def _load(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_shot_types(path=SHOT_TYPES) -> dict:
    return _load(str(path))


def parse_feed_text(text):
    """Text of one shot row -> {form, description, distance_ft, trip}. The shooter's and the assister's names are
    cut away: the description starts after the verb. form is 'short', 'long' or None when no verb is found."""
    t = (text or "").strip()
    m = _SHORT.search(t)
    if m:
        d = re.sub(r"\.?\s*Assisted by .*", "", m.group(2), flags=re.S)
        d = re.sub(r"\.?\s*Block(ed)? by .*", "", d, flags=re.S)
        return {"form": "short", "description": d.strip().rstrip(".").strip().lower(), "distance_ft": None, "trip": None}
    m = _LONG.search(t)
    if m:
        d = re.sub(r"\s*\(.*?\)", "", m.group(2), flags=re.S)
        ft = _FEET.search(d)
        d = _FEET.sub("", d).strip().rstrip(".").strip().lower()
        trip = _TRIP.search(d)
        return {"form": "long", "description": d, "distance_ft": int(ft.group(1)) if ft else None,
                "trip": (int(trip.group(1)), int(trip.group(2))) if trip else None}
    return {"form": None, "description": "", "distance_ft": None, "trip": None}


class Level1Reader:
    """The level-1 tables of one shot-type document, built once."""

    def __init__(self, doc):
        l1 = doc["level_1"]
        self.core_of = {t["feed_play_type"]: tid for tid, t in l1["core"]["types"].items()}
        self.rules = {c: [(r["keyword"], r["detail"]) for r in rules] for c, rules in l1["detail"]["rules"].items()}
        self.known = {(e["form"], e["play_type"], e["text"]) for e in l1["feed_descriptions"]}

    def core(self, play_type):
        return self.core_of.get(play_type)

    def detail(self, core, description, form):
        if core is None or form != "long":
            return None
        for keyword, detail in self.rules[core]:
            if keyword == "" or keyword in description:
                return detail
        return None

    def classify(self, play_type, text) -> dict:
        p = parse_feed_text(text)
        core = self.core(play_type)
        p["core"] = core
        p["detail"] = self.detail(core, p["description"], p["form"])
        p["mapped"] = (p["form"], play_type, p["description"]) in self.known
        return p


_READERS: dict = {}


def reader(doc=None) -> Level1Reader:
    """The reader of a document (the repo's list when doc is None); one per document object."""
    key = "default" if doc is None else id(doc)
    if key not in _READERS:
        _READERS[key] = Level1Reader(doc or load_shot_types())
    return _READERS[key]


def core_type(play_type, doc=None):
    """Level-1 core type of a feed play type, or None when the play type is not a shot."""
    return reader(doc).core(play_type)


def detail_type(core, description, form, doc=None):
    """Level-1 detail of a row: the first keyword of the core type's rules found in the description. None for the
    short text form (it carries no detail) and for a row without a core type."""
    return reader(doc).detail(core, description, form)


def classify_row(play_type, text, doc=None) -> dict:
    """One shot row -> {core, detail, form, description, distance_ft, trip, mapped}. mapped is False when the
    pack does not list this description for this play type and text form (level_1.feed_descriptions)."""
    return reader(doc).classify(play_type, text)


def level_2_ids(doc=None) -> list:
    return [t["id"] for t in (doc or load_shot_types())["level_2"]["types"]]


def validate(doc=None) -> list:
    """Problems of the list itself (empty when it is sound): one decision order over exactly the types, every
    neighbour a known type or footwork value, every parent a core type, every detail a detail value."""
    d = doc or load_shot_types()
    out = []
    l1, l2 = d["level_1"], d["level_2"]
    core_ids, detail_ids = list(l1["core"]["types"]), set(l1["detail"]["order"])
    if l1["core"]["order"] != core_ids:
        out.append("level_1.core.order differs from the types")
    used = {r["detail"] for rules in l1["detail"]["rules"].values() for r in rules}
    if used != detail_ids:
        out.append(f"level_1.detail.order and the rules disagree: {sorted(used ^ detail_ids)}")
    for core, rules in l1["detail"]["rules"].items():
        if core not in core_ids:
            out.append(f"detail rules for unknown core type {core}")
        if rules[-1]["keyword"] != "":
            out.append(f"detail rules of {core} have no catch-all last row")
    for e in l1["feed_descriptions"]:
        if e["core"] != core_type(e["play_type"], d):
            out.append(f"feed description {e['text']!r}: core {e['core']} does not follow its play type")
        want = detail_type(e["core"], e["text"], e["form"], d)
        if e["detail"] != want:
            out.append(f"feed description {e['text']!r}: detail {e['detail']} but the rules give {want}")
    ids = level_2_ids(d)
    if len(set(ids)) != len(ids):
        out.append("a level-2 type id repeats")
    if sorted(l2["decision_order"]) != sorted(ids):
        out.append(f"decision_order and types disagree: {sorted(set(l2['decision_order']) ^ set(ids))}")
    if l2["decision_order"][-1] != "unknown":
        out.append("unknown must be the last row of the decision order")
    foot = set(l2["footwork"]["values"])
    if set(l2["footwork"]["order"]) != foot:
        out.append("footwork.order and footwork.values disagree")
    need = {"id", "name", "level_1_parents", "schema", "definition", "differs_from", "needs", "fingerprint_features",
            "feed_weak_label"}
    for t in l2["types"]:
        miss = need - set(t)
        if miss:
            out.append(f"{t.get('id')}: missing {sorted(miss)}")
            continue
        for p in t["level_1_parents"]:
            if p not in core_ids:
                out.append(f"{t['id']}: parent {p} is not a core type")
        for n in t["differs_from"]:
            if n not in ids and n.replace("_footwork", "") not in foot:
                out.append(f"{t['id']}: neighbour {n} is neither a type nor a footwork value")
        if t["needs"]["video"] not in (*d["video_classes"], "none"):
            out.append(f"{t['id']}: unknown video class {t['needs']['video']}")
        det = t["feed_weak_label"].get("detail")
        for x in ([det] if isinstance(det, str) else det or []):
            if x not in detail_ids:
                out.append(f"{t['id']}: weak label {x} is not a detail value")
        if t["id"] not in ("unknown",) and len(t["definition"]) < 60:
            out.append(f"{t['id']}: the definition is too short to be checked by a camera")
    return out
