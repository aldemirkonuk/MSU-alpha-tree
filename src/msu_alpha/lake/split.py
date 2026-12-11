"""The split by game: development set and held-out set (rule E-SPLIT-1 of docs/build/STREAM_E.md).

Why: the owner's finish line asks every number to be accepted on games that were never used to choose a model, a
threshold or a feature (docs/build/MISSION.md). Decision D19 and R-VA-11 ask the same of a register kept by game.

The rule, one game at a time, in the order games are first stored:

1. A game the game-quality gate does not pass (pbp_status other than ok / ok_with_gaps) is in neither set. It is
   listed as excluded. It may be entered again when a later version of it passes the gate.
2. The stratum of a game is its season and its site (home, away, neutral: the site of the focus programme; other for
   a game the focus programme does not play).
3. Inside one batch and one stratum the games are ordered: games of the gold-v1 register first, then the rest; each
   group by rank, where rank = sha256(seed | salt | source | game id). The seed is public. The salt is private, so
   the public repo cannot rebuild the list.
4. The k-th usable game of a stratum is held out when it is in the gold-v1 register (D19: nothing is tuned on a
   registered game), or when the stratum holds fewer held-out games than round(k * share). Otherwise it is a
   development game.
5. An assignment never changes. A new game only adds a row.

Nothing here reads a result, a score or a model output: a game is assigned from its key, its season and its site.
This module holds no path of a real game and no game id; the register itself is private.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from pathlib import Path

RULE_ID = "E-SPLIT-1"
SHARE = (1, 3)                               # held-out share of each stratum: numerator, denominator
USABLE_STATUS = ("ok", "ok_with_gaps")       # game gate of config/data_platform.yaml (ALG-TN-4)
SETS = ("development", "held_out", "excluded")
SITES = ("home", "away", "neutral", "other")
PRIVATE_ENV = "MSU_ALPHA_PRIVATE"
REGISTER_NAME = "holdout_games.json"
REQUIRED = ("source", "game_id", "code", "season", "site", "pbp_status", "gold_registered")


class SplitError(ValueError):
    """The register or a game row breaks the rule."""


def register_path(root=None) -> Path:
    base = Path(root) if root else Path(os.environ.get(PRIVATE_ENV) or "~/MSU-Alpha-3-private").expanduser()
    return base / "product" / REGISTER_NAME


def rank(seed: int, salt: str, source: str, game_id) -> str:
    return hashlib.sha256(f"{seed}|{salt}|{source}|{game_id}".encode("utf-8")).hexdigest()


def quota(k: int, share=SHARE) -> int:
    """round(k * share), halves up, in whole numbers: the held-out games a stratum of k usable games should hold."""
    num, den = share
    return (2 * k * num + den) // (2 * den)


def stratum(season, site: str) -> str:
    if site not in SITES:
        raise SplitError(f"site must be one of {SITES}: {site!r}")
    return f"{season}|{site}"


def game_key(row) -> tuple:
    return (str(row["source"]), str(row["game_id"]))


def new_register(seed: int, salt: str) -> dict:
    if not salt:
        raise SplitError("a private salt is required")
    return {"rule": RULE_ID, "seed": int(seed), "salt": str(salt), "share": list(SHARE), "games": []}


def assign(register: dict, games: list, batch: str) -> dict:
    """Add the games of one batch to the register and return it. Rows already assigned are never touched.

    games: dicts with source, game_id, code, season, site, pbp_status, gold_registered. batch: a label of when the
    games were first stored (a date). A game already in a set is skipped. A game listed as excluded is entered again
    only if its status now passes the gate.
    """
    if register.get("rule") != RULE_ID:
        raise SplitError(f"register of another rule: {register.get('rule')!r}")
    seed, salt, share = register["seed"], register["salt"], tuple(register["share"])
    rows = register["games"]
    by_key = {game_key(r): r for r in rows}
    if len(by_key) != len(rows):
        raise SplitError("the register holds a game twice")
    fresh, seen = [], set()
    for g in games:
        missing = [f for f in REQUIRED if f not in g]
        if missing:
            raise SplitError(f"game row without {missing}")
        key = game_key(g)
        if key in seen:
            raise SplitError("a batch holds a game twice")
        seen.add(key)
        old = by_key.get(key)
        usable = g["pbp_status"] in USABLE_STATUS
        if old is not None and (old["set"] != "excluded" or not usable):
            continue                                                    # frozen, or still not usable
        row = {"source": key[0], "game_id": key[1], "code": g["code"], "season": g["season"], "site": g["site"],
               "stratum": stratum(g["season"], g["site"]), "batch": batch, "pbp_status": g["pbp_status"],
               "gold_registered": bool(g["gold_registered"]), "rank": rank(seed, salt, key[0], key[1]),
               "position": None, "set": "excluded"}
        if old is not None:
            rows.remove(old)
        fresh.append((row, usable))
    held, size = Counter(), Counter()
    for r in rows:
        if r["set"] != "excluded":
            size[r["stratum"]] += 1
            held[r["stratum"]] += r["set"] == "held_out"
    for row, usable in sorted(fresh, key=lambda x: (x[0]["stratum"], not x[0]["gold_registered"], x[0]["rank"])):
        if usable:
            s = row["stratum"]
            size[s] += 1
            row["position"] = size[s]
            if row["gold_registered"] or held[s] < quota(size[s], share):
                row["set"] = "held_out"
                held[s] += 1
            else:
                row["set"] = "development"
        rows.append(row)
    rows.sort(key=lambda r: (r["batch"], r["stratum"], r["position"] is None, r["position"] or 0, r["rank"]))
    return register


def dumps(register: dict) -> bytes:
    """The one stored form of the register. The SHA-256 of these bytes is what the public repo holds."""
    return (json.dumps(register, sort_keys=True, indent=1, ensure_ascii=True) + "\n").encode("utf-8")


def sha256(register: dict) -> str:
    return hashlib.sha256(dumps(register)).hexdigest()


def load(path=None) -> dict:
    reg = json.loads(Path(path or register_path()).read_text(encoding="utf-8"))
    if reg.get("rule") != RULE_ID:
        raise SplitError(f"register of another rule: {reg.get('rule')!r}")
    return reg


def games_of(register: dict, which: str) -> list:
    """The (source, game_id) keys of one set, in register order."""
    if which not in SETS:
        raise SplitError(f"set must be one of {SETS}: {which!r}")
    return [game_key(r) for r in register["games"] if r["set"] == which]


def set_of(register: dict, source: str, game_id):
    """development, held_out or excluded; None for a game the register does not hold (it must be assigned first)."""
    key = (str(source), str(game_id))
    return next((r["set"] for r in register["games"] if game_key(r) == key), None)


def summary(register: dict) -> dict:
    """What the public repo may hold: counts, strata, seed and the hash. No game id, no code, no salt, no rank."""
    rows = register["games"]
    by_set = Counter(r["set"] for r in rows)
    strata, seasons = {}, {}
    for r in rows:
        if r["set"] == "excluded":
            continue
        s = strata.setdefault(r["stratum"], {"season": r["season"], "site": r["site"], "n_games": 0,
                                             "n_development": 0, "n_held_out": 0, "n_gold_registered": 0})
        s["n_games"] += 1
        s["n_" + r["set"]] += 1
        s["n_gold_registered"] += r["gold_registered"]
        y = seasons.setdefault(str(r["season"]), {"n_games": 0, "n_held_out": 0})
        y["n_games"] += 1
        y["n_held_out"] += r["set"] == "held_out"
    for y in seasons.values():
        y["held_out_share"] = round(y["n_held_out"] / y["n_games"], 4)
    usable = by_set["development"] + by_set["held_out"]
    return {"rule": register["rule"], "seed": register["seed"], "share": register["share"],
            "n_games_listed": len(rows), "n_development": by_set["development"], "n_held_out": by_set["held_out"],
            "n_excluded": by_set["excluded"],
            "held_out_share": round(by_set["held_out"] / usable, 4) if usable else None,
            "n_gold_registered_held_out": sum(r["gold_registered"] and r["set"] == "held_out" for r in rows),
            "n_gold_registered_not_held_out": sum(r["gold_registered"] and r["set"] == "development" for r in rows),
            "excluded_by_gate_status": dict(sorted(Counter(r["pbp_status"] for r in rows if r["set"] == "excluded").items())),
            "batches": dict(sorted(Counter(r["batch"] for r in rows).items())),
            "strata": dict(sorted(strata.items())), "seasons": dict(sorted(seasons.items())),
            "register_sha256": sha256(register)}
