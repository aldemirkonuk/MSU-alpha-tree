"""The split by game of stream E: draw it once, then only check it (rule E-SPLIT-1, src/msu_alpha/lake/split.py).

Usage (python of ~/MSU-Alpha-3-private/venv-product, from the repo root):
  python tools/product/split_games.py --draw --batch 2026-12-04   # once. Refuses when the private register exists
  python tools/product/split_games.py --check                     # the register against its rule and the data
  python tools/product/split_games.py --add --batch 2026-12-05    # games stored since: assigned, never re-drawn
  python tools/product/split_games.py --add --batch 2026-12-05 --dry-run   # counts of what --add would enter

What it reads, all private and read-only: the held play-by-play and game records (loader of the platform prototype,
tools/specgen/platform/dplib.py), the game gate of data platform 0.1.1, and the gold-v1 game list (decision D19:
its registered games are held out here too).
The gate. The draw of 4 Dec 2026 used the gate as the prototype runs it (tools/specgen/platform/fold_all.py, rows in
file order). Since slice E4 `--add` uses the production gate (src/msu_alpha/state, rows in the canonical order,
which is what the lake stores): slice E1 showed both give the same status on every game of the draw, and that 8
later games pass only in the canonical order. `--gate prototype` keeps the old behaviour.
What it reads of a game: its key, its season, its site, its gate status, whether gold-v1 registered it. No score, no
play and no model output decides a set.
What it writes: the private register <private root>/product/holdout_games.json, and results/product/split.json with
counts, strata, seed and the SHA-256 of the register. No game id, no team name and no game code leaves the private
folder.

This is a tool, not production code: it imports the prototypes. src/ never imports it.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import secrets
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools" / "specgen" / "platform"))

import dplib as D  # noqa: E402
import fold_all as F  # noqa: E402
from msu_alpha import state as PS  # noqa: E402
from msu_alpha.lake import split as S  # noqa: E402

SEED = 20261203                       # the day the build freeze was lifted; fixed before any model was fitted
SOURCE = "cbbd"
PUBLIC = REPO / "results" / "product" / "split.json"
GOLD_LIST = ("work", "gold_2026-11-11", "evidence", "manifests", "games.json")
GOLD_REGISTERED_ROLES = ("core", "hold", "extra", "source_tier")      # config/gold_v1/core.yaml split_rules.d19
GOLD_DATE_SLACK_DAYS = 1              # the gold list holds local dates, the game record holds a UTC start


def season_label(year) -> str:
    return f"{int(year) - 1}-{int(year) % 100:02d}"


def all_records() -> dict:
    """game id -> game record, from every games file of the pull folders, read once. The latest file that holds
    a record with a score wins: the rule of dplib.GameRef.load_record."""
    out = {}
    for f in sorted((D.private_root() / "data" / "licensed" / "cbbd").glob(D.GAMES_FILE_GLOB)):
        try:
            rows = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for g in rows if isinstance(rows, list) else []:
            if isinstance(g, dict) and "id" in g and "homePoints" in g:
                out[g["id"]] = g
    return out


def focus_team(records) -> int:
    """The team that plays most of the given games. Used only for the site stratum; never written anywhere.
    At the draw: all held games. Later: the games of the first batch, so that more games cannot move it."""
    seen = Counter()
    for r in records:
        seen[r["homeTeamId"]] += 1
        seen[r["awayTeamId"]] += 1
    return seen.most_common(1)[0][0]


def site_of(record, focus) -> str:
    if focus not in (record["homeTeamId"], record["awayTeamId"]):
        return "other"
    if record.get("neutralSite"):
        return "neutral"
    return "home" if record["homeTeamId"] == focus else "away"


def gold_registered_dates() -> list:
    """Dates of the games the gold-v1 register holds (core, hold, extra, source tier)."""
    path = D.private_root().joinpath(*GOLD_LIST)
    if not path.exists():
        raise SystemExit("the gold-v1 game list is not on this machine: the split cannot honour decision D19")
    m = json.loads(path.read_text(encoding="utf-8"))
    keys = [k for role in GOLD_REGISTERED_ROLES for k in m["roles"].get(role, [])]
    keys += list(m.get("held_out_unlabelled") or [])
    return [dt.date.fromisoformat(m["strata"][k]["date"]) for k in keys]


def game_rows(register=None, fold=True, gate="prototype") -> tuple:
    """-> (rows for split.assign, strings that must never reach a public file).

    register: the stored register, if one exists. Then the focus team comes from its first batch, and only games
    that are not yet in a set are folded for their gate status (a game already in a set keeps its stored status).
    fold=False folds nothing: every status is the stored one, or None for a game the register does not hold.
    gate: prototype (reference fold, file order) or production (src/msu_alpha/state, canonical order)."""
    games = D.discover_games()
    if not games:
        raise SystemExit("private play-by-play not present")
    records = all_records()
    stored = {S.game_key(r): r for r in register["games"]} if register else {}
    first = min((r["batch"] for r in stored.values()), default=None)
    basis = [g for g in games if not stored or stored.get((SOURCE, str(g.cbbd_game_id)), {}).get("batch") == first]
    focus = focus_team([records[g.cbbd_game_id] for g in basis if g.cbbd_game_id in records])
    params = classes = None
    rows, dates = [], {}
    for g in games:
        rec, old = records.get(g.cbbd_game_id), stored.get((SOURCE, str(g.cbbd_game_id)))
        season, site = ("unknown", "other") if rec is None else (season_label(rec["season"]), site_of(rec, focus))
        if rec is not None and site != "other":
            dates[g.code] = dt.date.fromisoformat(str(rec["startDate"])[:10])
        if old is not None and old["set"] != "excluded":
            status = old["pbp_status"]
        elif not fold:
            status = old["pbp_status"] if old else None
        elif rec is None:
            status = F.without_record_status()["pbp_status"]
        elif gate == "production":
            if params is None:
                params, classes = PS.load_gate_params(REPO), PS.load_machine(REPO)
            try:
                status = PS.game_gate(PS.fold_game(PS.neutral_game(rec), g.load_plays(), classes), params)["pbp_status"]
            except Exception as e:                      # a game the production fold cannot read is not usable yet
                status = "fold_error_" + type(e).__name__
        else:
            if params is None:
                pack = D.load_pack()
                params, classes = F.gate_params(pack), F.break_classes(pack)
            try:
                f = F.fold_game(F.neutral_game(rec), g.load_plays())
                status = F.game_gate(f, f.poss, params, classes)["pbp_status"]
            except Exception as e:                      # a game the reference fold cannot read is not usable yet
                status = "fold_error_" + type(e).__name__
        rows.append({"source": SOURCE, "game_id": g.cbbd_game_id, "code": g.code, "season": season, "site": site,
                     "pbp_status": status, "gold_registered": False})
    by_code = {r["code"]: r for r in rows}
    for d in gold_registered_dates():                   # gold-v1 games are games of the focus programme
        near = [c for c, x in dates.items() if abs((x - d).days) <= GOLD_DATE_SLACK_DAYS]
        if len(near) != 1:
            raise SystemExit(f"a gold-v1 registered game matches {len(near)} held games by date: fix the list first")
        by_code[near[0]]["gold_registered"] = True
    return rows, forbidden_strings(games, records)


def forbidden_strings(games, records) -> set:
    """Real ids and names of the held games, for the check of the public record. Never printed.
    The same strings as dplib.GameSet.forbidden_strings, from the records read once: that method reads every
    games file again for every game, which does not end in reasonable time on the 8,063 games held since 4 Dec."""
    out = set()
    for g in games:
        out.add(str(g.cbbd_game_id))
        rec = records.get(g.cbbd_game_id) or {}
        for k in ("sourceId", "homeTeam", "awayTeam", "venue"):
            if rec.get(k):
                out.add(str(rec[k]))
    return {s for s in out if len(s) >= 4}


def public_record(register, batch, forbidden) -> dict:
    out = {"what": "The split by game of stream E (docs/build/STREAM_E.md, rule E-SPLIT-1). Counts only: the list "
                   "of games is private (<private root>/product/holdout_games.json).",
           "drawn_on": batch, "source": SOURCE,
           "gate": "game gate of config/data_platform.yaml 0.1.1 (ALG-TN-4): the batch of the draw by the reference "
                   "prototype (file order), later batches by the production gate of slice E1 (canonical order)",
           "gold_register": "config/gold_v1/core.yaml split_rules.d19: core, hold, extra and source-tier games",
           **S.summary(register)}
    text = json.dumps(out)
    bad = [s for s in set(forbidden) | {register["salt"]} if s in text]
    bad += [r["code"] for r in register["games"] if f'"{r["code"]}"' in text]
    if bad:
        raise SystemExit(f"{len(bad)} private strings would reach the public record: nothing written")
    return out


def draw(batch: str) -> int:
    path = S.register_path(D.private_root())
    if path.exists():
        raise SystemExit(f"the register exists and is frozen: {path.name}. Use --check or --add.")
    rows, forbidden = game_rows()
    register = S.assign(S.new_register(SEED, secrets.token_hex(16)), rows, batch)
    record = public_record(register, batch, forbidden)
    write(register, record)
    print(json.dumps({k: record[k] for k in ("n_development", "n_held_out", "n_excluded", "held_out_share")}))
    return 0


def write(register, record) -> None:
    path = D.ensure_private(S.register_path(D.private_root()))
    path.parent.mkdir(parents=True, exist_ok=True)
    D.atomic_write(path, S.dumps(register))
    path.chmod(0o444)
    PUBLIC.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")


def add(batch: str, dry_run: bool, gate: str = "production") -> int:
    """Games stored since the last batch get their set by the same rule. Nothing already assigned moves."""
    register = S.load(S.register_path(D.private_root()))
    if batch <= max(r["batch"] for r in register["games"]):
        raise SystemExit("a new batch must sort after every stored batch")
    before = S.dumps(register)
    known = {S.game_key(r): dict(r) for r in register["games"] if r["set"] != "excluded"}
    rows, forbidden = game_rows(register, gate=gate)
    S.assign(register, rows, batch)
    if any(r != known[S.game_key(r)] for r in register["games"] if S.game_key(r) in known):
        raise SystemExit("an old assignment would move: nothing written")
    new = [r for r in register["games"] if r["batch"] == batch]
    out = {"n_added": len(new), "n_usable": sum(r["set"] != "excluded" for r in new),
           "by_gate_status": dict(sorted(Counter(r["pbp_status"] for r in new).items())),
           "by_stratum": dict(sorted(Counter(r["stratum"] for r in new if r["set"] != "excluded").items())),
           "written": False}
    if not dry_run and S.dumps(register) != before:
        record = public_record(register, json.loads(PUBLIC.read_text(encoding="utf-8"))["drawn_on"], forbidden)
        write(register, record)
        out["written"] = True
    print(json.dumps(out))
    return 0


def check() -> int:
    """The register against its own rule, the public record and the facts of the games. Writes nothing."""
    path = S.register_path(D.private_root())
    register, record = S.load(path), json.loads(PUBLIC.read_text(encoding="utf-8"))
    again = S.new_register(register["seed"], register["salt"])
    for batch in sorted({r["batch"] for r in register["games"]}):       # the rule, on the stored facts of each game
        S.assign(again, [dict(r) for r in register["games"] if r["batch"] == batch], batch)
    rows, forbidden = game_rows(register, fold=False)
    now = {S.game_key(g): g for g in rows}
    problems = []
    if path.read_bytes() != S.dumps(register):
        problems.append("the register is not in its stored form")
    if S.dumps(again) != S.dumps(register):
        problems.append("the rule applied to the stored facts gives another register")
    if record != public_record(register, record["drawn_on"], forbidden):
        problems.append("results/product/split.json does not describe the register")
    moved = [r["code"] for r in register["games"] if S.game_key(r) in now and any(
        now[S.game_key(r)][f] != r[f] for f in ("code", "season", "site"))]
    if moved:
        problems.append(f"{len(moved)} games have another code, season or site than stored")
    # the gold list can change after an assignment. A stored assignment never moves, so this is reported, not repaired
    gold_conflicts = sum(1 for r in register["games"] if S.game_key(r) in now
                         and now[S.game_key(r)]["gold_registered"] and r["set"] == "development")
    gone = sum(S.game_key(r) not in now for r in register["games"])
    if gone:
        problems.append(f"{gone} registered games are no longer in the private data")
    unassigned = sum(S.set_of(register, g["source"], g["game_id"]) is None for g in rows)
    print(json.dumps({"ok": not problems, "problems": problems, "n_games": len(register["games"]),
                      "n_held_games_not_assigned_yet": unassigned,
                      "n_development_games_the_gold_register_now_holds": gold_conflicts}))
    return 1 if problems else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--draw", action="store_true", help="draw the split once and freeze it")
    ap.add_argument("--check", action="store_true", help="check the register; writes nothing")
    ap.add_argument("--add", action="store_true", help="assign the games stored since the last batch")
    ap.add_argument("--dry-run", action="store_true", help="with --add: print counts, write nothing")
    ap.add_argument("--gate", choices=("production", "prototype"), default="production",
                    help="with --add: the gate that says whether a new game is usable (default production)")
    ap.add_argument("--batch", help="label of a batch: the date it is assigned, YYYY-MM-DD, or YYYY-MM-DD.N")
    a = ap.parse_args(argv)
    if a.draw + a.check + a.add != 1:
        ap.error("give exactly one of --draw, --check and --add")
    if a.check:
        return check()
    if not a.batch:
        ap.error("--draw and --add need --batch")
    dt.date.fromisoformat(a.batch.split(".")[0])
    return draw(a.batch) if a.draw else add(a.batch, a.dry_run, a.gate)


if __name__ == "__main__":
    sys.exit(main())
