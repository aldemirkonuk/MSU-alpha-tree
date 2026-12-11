"""The checks that the stored state has no preferred side and reads no name (config/data_platform.yaml, ALG-TN-3).

  mirror(input)   swap home and away in the game row and in every play row
  mirror(output)  swap home and away in the stored transitions and segments
  recode          replace every team label and every team id by a code

fold(mirror(x)) must equal mirror(fold(x)) on every column, ids included, and a recoded game must fold to the same
rows. These are checks, run by the tests and by the census tool; the fold itself never calls them.
"""
from __future__ import annotations

from collections import Counter

from msu_alpha.lake import keys

_SWAP = {"home": "away", "away": "home"}


def swap_side(v):
    return _SWAP.get(v, v) if isinstance(v, str) else v


def swap_dim(name: str) -> str:
    """score_home -> score_away, lineup_away -> lineup_home; a dimension without a side suffix stays as it is."""
    base, sep, dim_key = name.partition(":")
    if base.endswith("_home"):
        base = base[:-5] + "_away"
    elif base.endswith("_away"):
        base = base[:-5] + "_home"
    return base + sep + dim_key


def mirror_input(record_or_game: dict, plays: list) -> tuple:
    """Swap home and away in the input: the game's home and away fields and points, every home flag, every score
    pair. Team labels, team ids and player ids are not touched. Works on a source record and on a neutral row."""
    g = dict(record_or_game)
    for a, b in (("homeTeam", "awayTeam"), ("homeTeamId", "awayTeamId"), ("homePoints", "awayPoints"),
                 ("home_team_id", "away_team_id"), ("home_score", "away_score")):
        if a in g or b in g:
            g[a], g[b] = record_or_game.get(b), record_or_game.get(a)
    out = []
    for r in plays:
        r2 = dict(r)
        if r.get("isHomeTeam") is not None:
            r2["isHomeTeam"] = not r["isHomeTeam"]
        r2["homeScore"], r2["awayScore"] = r.get("awayScore"), r.get("homeScore")
        out.append(r2)
    return g, out


def mirror_rows(transitions: list, segments: list) -> tuple:
    """Swap home and away in the output. A transition keeps its id (no side is inside it); a segment id holds the
    dimension name, so it is computed again from the mirrored dimension."""
    tr = []
    for t in transitions:
        t2 = dict(t)
        t2["team"] = swap_side(t["team"])
        t2["changes"] = {swap_dim(k): swap_side(v) for k, v in t["changes"].items()}
        tr.append(t2)
    sg = []
    for s in segments:
        s2 = dict(s)
        s2["dimension"], s2["value"] = swap_dim(s["dimension"]), swap_side(s["value"])
        s2["segment_id"] = keys.segment_id(s["game_id"], s["pass"], s2["dimension"], s["dim_key"],
                                           s["opened_by_transition_id"])
        sg.append(s2)
    return tr, sg


def recode(record: dict, plays: list) -> tuple:
    """Every team label replaced by a code and every team id by another number. The stored state must not move."""
    labels = sorted({str(x) for r in plays
                     for x in [r.get("team"), r.get("opponent")] + [p.get("team") for p in r.get("onFloor") or []]
                     if x is not None} | {str(record.get("homeTeam")), str(record.get("awayTeam"))})
    lab = {x: f"LABEL_{i}" for i, x in enumerate(labels)}
    team_ids = sorted({x for r in plays for x in (r.get("teamId"), r.get("opponentId")) if x is not None}
                      | {x for x in (record.get("homeTeamId"), record.get("awayTeamId")) if x is not None})
    tid = {x: 900001 + i for i, x in enumerate(team_ids)}
    g = dict(record)
    for k in ("homeTeam", "awayTeam"):
        g[k] = lab.get(str(record.get(k)), record.get(k))
    for k in ("homeTeamId", "awayTeamId"):
        g[k] = tid.get(record.get(k), record.get(k))
    out = []
    for r in plays:
        r2 = dict(r)
        for k in ("team", "opponent"):
            if r.get(k) is not None:
                r2[k] = lab[str(r[k])]
        for k in ("teamId", "opponentId"):
            if r.get(k) is not None:
                r2[k] = tid[r[k]]
        r2["onFloor"] = [dict(p, team=lab.get(str(p.get("team")), p.get("team"))) for p in r.get("onFloor") or []]
        out.append(r2)
    return g, out


def diff_rows(tr_a: list, sg_a: list, tr_b: list, sg_b: list) -> Counter:
    """Cells that differ between two stored states, by table and column (changes: by dimension). Empty = equal."""
    out = Counter()
    if [t["transition_id"] for t in tr_a] != [t["transition_id"] for t in tr_b]:
        out["transitions.<id sequence>"] += 1
    a, b = {t["transition_id"]: t for t in tr_a}, {t["transition_id"]: t for t in tr_b}
    for _ in set(a) ^ set(b):
        out["transitions.<row in one fold only>"] += 1
    for i in set(a) & set(b):
        for col in set(a[i]) | set(b[i]):
            if col == "changes":
                ca, cb = a[i].get("changes") or {}, b[i].get("changes") or {}
                for k in set(ca) | set(cb):
                    if k not in ca or k not in cb or ca[k] != cb[k]:
                        out["transitions.changes." + k.partition(":")[0]] += 1
            elif col not in a[i] or col not in b[i] or a[i][col] != b[i][col]:
                out["transitions." + col] += 1
    a, b = {s["segment_id"]: s for s in sg_a}, {s["segment_id"]: s for s in sg_b}
    for i in set(a) ^ set(b):
        out["segments.<row in one fold only>." + (a.get(i) or b.get(i))["dimension"]] += 1
    for i in set(a) & set(b):
        for col in set(a[i]) | set(b[i]):
            if col not in a[i] or col not in b[i] or a[i][col] != b[i][col]:
                out[f"segments.{col}." + a[i]["dimension"]] += 1
    return out


def cells_differ(a: list, b: list, skip=()) -> tuple:
    """-> (cells that differ, cells compared) of two row lists read in order."""
    n = sum(len(r) - sum(k in r for k in skip) for r in a)
    if len(a) != len(b):
        return abs(len(a) - len(b)) * max(1, len(a[0]) if a else 1) + 1, n
    return sum(1 for x, y in zip(a, b) for k in x if k not in skip and x[k] != y.get(k, "\0")), n
