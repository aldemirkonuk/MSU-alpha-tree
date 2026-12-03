"""Item 1 of the data-platform pack (team-neutral storage, R-MD-35): the reference prototype.

Usage:
  python tools/specgen/platform/fold_all.py --run             # every held game: fold, gate, mirror test, focus views;
                                                              # private Parquet + results/platform_test/team_neutral.json
  python tools/specgen/platform/fold_all.py --check           # run again and compare with the results file (timing left out)
  python tools/specgen/platform/fold_all.py --review-breaks   # private text file: instances of every break kind with the
                                                              # rows around them (ALG-TN-6 step 5; read by a person)

What it proves (config/data_platform.yaml, block team_neutral):
  ALG-TN-2  an on-floor entry gets its side from the pull's own rows, never from a team name, never by default;
  ALG-TN-3  fold(mirror(x)) = mirror(fold(x)): the stored state has no preferred side;
  ALG-TN-4  the game gate (machine gate, both sides present, final score, break caps, possession rule);
  ALG-TN-5  team-keyed and focus views built from the neutral rows through the game row only;
  ALG-TN-6  every break kind has a class.

The pbp_only fold itself is the K09 harness (tools/state/k09_fold.py), imported and not copied. This file is the adapter
around it: it hands the harness rows whose on-floor labels are already sides, and it replaces the harness ids by the
ids of cross_item.ids. The fold path reads no team name and holds no team id. One function (harness_rule_fold) runs
the rule this pack replaces, which does join on a name, only to show what that rule breaks.

Evidence code of the build freeze: nothing here is production code and nothing is imported by src/.
Row-level outputs go to the private scratch only; the repo gets counts and game codes.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "state"))

import dplib as D  # noqa: E402
import k09_fold as K  # noqa: E402  (evidence harness of K09; deleted when production starts)

LABEL = "ev-team_neutral"
PASS = "pbp_only"
SOURCE = "cbbd"
STAGE = "state_fold"
RESULT_NAME = "team_neutral"
HOME, AWAY = "@home", "@away"                    # the only on-floor labels the harness is given (never a team name)
SIDES = ("home", "away")
LIN01 = "LIN-01 on-floor label that maps to neither side (player left out)"
POS01 = "POS-01 points scored while no possession is open"
POS02 = "POS-02 two possessions in a row for one side inside a period"
REGULATION_PERIODS = 2                           # two halves (config/invariants.yaml: half_length_s); every later period is an extra period
GATE_FAIL = ("missing", "missing_record", "broken_attribution", "broken_coverage", "broken_score")     # stopped before the break caps
CODE_FILES = ("tools/state/k09_fold.py", "tools/specgen/platform/fold_all.py", "tools/specgen/platform/dplib.py")
CONFIG_REFS = (("config/state_machine.yaml", None), ("config/invariants.yaml", ["constants"]))
TIMEOUT_TYPES = ("OfficialTVTimeOut", "ShortTimeOut", "RegularTimeOut")
NO_SIDE_TYPES = ("OfficialTVTimeOut", "End Period", "End Game", "Jumpball")      # every other play type is credited to a team (N-MD-36)

_H = {}


def harness():
    """(machine, constants) of the K09 harness. load_machine sets a module global, so it is called exactly once."""
    if "sm" not in _H:
        _H["sm"], _H["const"] = K.load_machine(), K.load_constants()
    return _H["sm"], _H["const"]


def scratch() -> Path:
    """Private scratch of this prototype. dplib.scratch_dir refuses the hyphen of the label, so the path is built here
    and passed through the same guard (dplib.ensure_private)."""
    d = D.ensure_private(D.private_root() / "work" / D.SCRATCH_DATE / LABEL)
    d.mkdir(parents=True, exist_ok=True)
    return d


def swap_side(v):
    return {"home": "away", "away": "home"}.get(v, v) if isinstance(v, str) else v


def swap_dim(name: str) -> str:
    """score_home -> score_away, lineup_away -> lineup_home; a dimension without a side suffix is returned as it is."""
    base, sep, dk = name.partition(":")
    if base.endswith("_home"):
        base = base[:-5] + "_away"
    elif base.endswith("_away"):
        base = base[:-5] + "_home"
    return base + sep + dk


# --------------------------------------------------------------------------------------------------- the game row
def neutral_game(record: dict, home_away_source: str = "cbbd_listing") -> dict:
    """The stored game row the fold may read: ids, the two scores, the site flag. No team name is taken over."""
    return {"game_id": str(record["sourceId"]), "home_team_id": record.get("homeTeamId"), "away_team_id": record.get("awayTeamId"),
            "home_score": record["homePoints"], "away_score": record["awayPoints"],
            "neutral_site": bool(record.get("neutralSite")), "home_away_source": home_away_source}


def game_record(ref):
    """The game record of a held game from the LATEST pull that holds it (dplib.GameRef.load_record).

    For the two games of the second season the first file that names the game is a schedule pull made before the game
    (status scheduled, 0-0); the latest file holds the final score. None when no games file holds the game: the
    caller reports pbp_status missing_record and folds nothing (a missing record is a status, never a crash)."""
    return ref.load_record(missing_ok=True)


def without_record_status() -> dict:
    """The gate statuses of a game no games file names (ALG-TN-4 step 7). Nothing of it is folded or served."""
    return {"pbp_status": "missing_record", "lineup_status": "missing"}


# ----------------------------------------------------------------------------------- ALG-TN-2: sides without names
def row_side(row) -> str:
    v = row.get("isHomeTeam")
    return "home" if v is True else "away" if v is False else "none"


def label_map(plays):
    """{team label -> side} from the rows of this pull that carry a label and a home flag. -> (map, ambiguous labels).

    A label seen with both flags makes the whole map invalid: the map is returned empty and the labels are listed."""
    seen = defaultdict(set)
    for r in plays:
        if r.get("isHomeTeam") is not None and r.get("team") is not None:
            seen[r["team"]].add(row_side(r))
    ambiguous = sorted(str(k) for k, v in seen.items() if len(v) > 1)
    return ({} if ambiguous else {k: next(iter(v)) for k, v in seen.items()}), ambiguous


FG_TYPES = K.FG_TYPES
FOULS = ("PersonalFoul", "Technical Foul")
TRIED = {"SP-5": "trip_clock", "HP-5": "ft_numbers", "SP-7": "timeout_first"}    # proposal id -> switch of apply_proposals
PROPOSALS = tuple(TRIED.values())                              # measured only; the stored state is folded without them


def trip_clock_max_s() -> int:
    """Param trip_clock_max_s of the pack, read once."""
    if "trip" not in _H:
        _H["trip"] = D.P("trip_clock_max_s")
    return _H["trip"]


def has_ft_numbers(plays) -> bool:
    """True when at least one free-throw row of the pull says 'k of n'. Nine held pulls use a wording without it."""
    return any(K.ft_k_of_n(r.get("playText")) for r in plays if r["playType"] == "MadeFreeThrow")


def _instants(plays):
    """Runs of consecutive rows with one (period, clock): [(start, end)] in file order."""
    out, i = [], 0
    while i < len(plays):
        j = i
        while j < len(plays) and (plays[j]["period"], plays[j]["secondsRemaining"]) == (plays[i]["period"], plays[i]["secondsRemaining"]):
            j += 1
        out.append((i, j))
        i = j
    return out


def apply_proposals(plays: list, proposals=()) -> list:
    """The three typing proposals of this pack that can be tried on the input rows, so that their effect is a number.

    trip_clock     free throws whose foul (or earlier free throw of the trip) sits on the instant just before, at most
                   trip_clock_max_s earlier, are moved to that instant with the substitutions and timeouts between;
                   so are the foul and the single free throw of an and-one whose made basket sits on that instant.
    ft_numbers     in a pull without 'k of n', the free throws of one side in one instant are numbered: by the score
                   after the row, a made one before a missed one at the same score.
    timeout_first  inside one instant a timeout row is put before the substitution rows.
    Returns copies; the input is not changed. Used for measurement only (never for the stored state)."""
    rows = [dict(r) for r in plays]
    if "trip_clock" in proposals:
        spans = _instants(rows)
        for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
            prev, cur = rows[a0:a1], rows[b0:b1]
            if prev[0]["period"] != cur[0]["period"] or not 0 < prev[0]["secondsRemaining"] - cur[0]["secondsRemaining"] <= trip_clock_max_s():
                continue
            for side in SIDES:
                fts = [r for r in cur if r["playType"] == "MadeFreeThrow" and row_side(r) == side]
                if not fts:
                    continue
                foul_here = [r for r in cur if r["playType"] in FOULS and row_side(r) == K.other(side)]
                if foul_here:
                    # and-one: one free throw, its foul in this instant, the made basket of the same side just before
                    basket = any(r["playType"] in FG_TYPES and r["scoringPlay"] and row_side(r) == side for r in prev)
                    if not (basket and len(fts) == 1 and len(foul_here) == 1):
                        continue
                    move = lambda r: r in fts or r in foul_here or r["playType"] in ("Substitution",) + TIMEOUT_TYPES  # noqa: E731
                elif any((r["playType"] in FOULS and row_side(r) == K.other(side)) or (r["playType"] == "MadeFreeThrow" and row_side(r) == side) for r in prev):
                    move = lambda r: r in fts or r["playType"] in ("Substitution",) + TIMEOUT_TYPES  # noqa: E731
                else:
                    continue
                for r in cur:
                    if move(r):
                        r["secondsRemaining"] = prev[0]["secondsRemaining"]
        rows.sort(key=lambda r: (r["period"], -r["secondsRemaining"]))             # stable: file order kept inside an instant
    if "ft_numbers" in proposals and not has_ft_numbers(rows):
        for a, b in _instants(rows):
            for side in SIDES:
                fts = [r for r in rows[a:b] if r["playType"] == "MadeFreeThrow" and row_side(r) == side]
                fts.sort(key=lambda r: (int(r.get("homeScore") or 0) + int(r.get("awayScore") or 0), not r["scoringPlay"]))
                for k, r in enumerate(fts, 1):
                    r["playText"] = f"{r.get('playText') or ''} (free throw {k} of {len(fts)})"
    if "timeout_first" in proposals:
        for a, b in _instants(rows):
            grp = rows[a:b]
            if any(r["playType"] in TIMEOUT_TYPES for r in grp) and any(r["playType"] == "Substitution" for r in grp):
                first_sub = next(i for i, r in enumerate(grp) if r["playType"] == "Substitution")
                late = [r for r in grp[first_sub:] if r["playType"] in TIMEOUT_TYPES]
                rest = [r for r in grp[first_sub:] if r["playType"] not in TIMEOUT_TYPES]
                rows[a:b] = grp[:first_sub] + late + rest
    return rows


def adapt(plays, game_id: str, proposals=()):
    """Rows for the harness (copies): `id` is the event id built from the source's own play id, every on-floor entry
    carries HOME or AWAY, an entry whose label is outside the map is left out and counted (LIN-01).

    -> (rows, facts). No default side exists in this function: an entry is placed by a map hit or not at all."""
    lmap, ambiguous = label_map(plays)
    if proposals:
        plays = apply_proposals(plays, proposals)
    out, placed, unknown, unknown_rows, no_side = [], 0, 0, 0, 0
    sides = Counter()
    for r in plays:
        r2 = dict(r)
        r2["id"] = D.event_id(game_id, SOURCE, r["sourceId"])
        floor, miss = [], 0
        for p in r.get("onFloor") or []:
            side = lmap.get(p.get("team"))
            if side is None:
                miss += 1
                continue
            floor.append({"id": p["id"], "team": HOME if side == "home" else AWAY})
        r2["onFloor"] = floor
        placed += len(floor)
        unknown += miss
        unknown_rows += bool(miss)
        sides[row_side(r)] += 1
        no_side += row_side(r) == "none" and r["playType"] not in NO_SIDE_TYPES
        out.append(r2)
    with_side = sides["home"] + sides["away"]
    facts = {"label_map_valid": not ambiguous, "labels": len(lmap), "ambiguous_labels": len(ambiguous),
             "floor_entries": placed + unknown, "floor_placed_by_map": placed, "floor_placed_by_default": 0,
             "unknown_floor_labels": unknown, "rows_with_unknown_floor_label": unknown_rows,
             "side_rows_home": sides["home"], "side_rows_away": sides["away"], "side_rows_none": sides["none"],
             "side_credited_rows": sum(1 for r in plays if r["playType"] not in NO_SIDE_TYPES), "side_credited_rows_without_a_side": no_side,
             "minority_side_share": (min(sides["home"], sides["away"]) / with_side) if with_side else 0.0}
    return out, facts


# ------------------------------------------------------------------- ALG-TN-4 steps 3 and 5: coverage and credit
def coverage(plays: list, const: dict) -> dict:
    """The stretches of game clock that hold no row (ALG-TN-4 step 3). Every period from 1 to the last one seen, and
    at least the two halves, must be there. In each the clock runs from the full period length down to 0: the gap
    before the first row, between two rows next to each other on the clock, and after the last row are measured.
    A period without a row is one gap of its whole length. -> {periods_missing, clock_gap_max_s}."""
    by = defaultdict(list)
    for r in plays:
        by[r["period"]].append(r["secondsRemaining"])
    last = max(max(by, default=0), REGULATION_PERIODS)
    missing, gap = 0, 0
    for p in range(1, last + 1):
        full = const["half_length_s"] if p <= REGULATION_PERIODS else const["extra_period_length_s"]
        if p not in by:
            missing, gap = missing + 1, max(gap, full)
            continue
        s = sorted(by[p], reverse=True)
        gap = max(gap, full - s[0], s[-1], *(a - b for a, b in zip(s, s[1:])))
    return {"periods_missing": missing, "clock_gap_max_s": gap}


def credited_points(plays: list) -> dict:
    """Points by the side of the row that scored them (ALG-TN-4 step 5): per period the score values of the scoring
    rows of each side, against the rise of that side's running score over the period (the largest score a row of
    the period shows). The running score lags a row behind in the pull, so the check is made per period, not per row.
    -> {points_credited_home, points_credited_away, periods_credit_differs}."""
    cred, top = defaultdict(lambda: {"home": 0, "away": 0}), {}
    for r in plays:
        p = r["period"]
        if r.get("scoringPlay") and row_side(r) in SIDES:
            cred[p][row_side(r)] += int(r.get("scoreValue") or 0)
        elif r.get("scoringPlay"):
            cred.setdefault(p, {"home": 0, "away": 0})      # a scoring row without a side: its points are credited to nobody
        if r.get("homeScore") is not None and r.get("awayScore") is not None:
            t = top.get(p, (0, 0))
            top[p] = (max(t[0], int(r["homeScore"])), max(t[1], int(r["awayScore"])))
    prev, differ = (0, 0), 0
    for p in sorted(set(cred) | set(top)):
        t = top.get(p, prev)
        t = (max(t[0], prev[0]), max(t[1], prev[1]))
        differ += (cred[p]["home"], cred[p]["away"]) != (t[0] - prev[0], t[1] - prev[1])
        prev = t
    return {"points_credited_home": sum(c["home"] for c in cred.values()), "points_credited_away": sum(c["away"] for c in cred.values()),
            "periods_credit_differs": differ}


# ------------------------------------------------------------------------------------------------------- the fold
@dataclass
class Fold:
    game: dict
    transitions: list                    # stored rows (dicts); `changes` is a dict here, canonical JSON on disk
    segments: list
    breaks: Counter
    notes: Counter
    where: dict = field(repr=False, default_factory=dict)       # break kind -> row indexes in `plays`
    plays: list = field(repr=False, default_factory=list)       # the adapted rows in ORD-03 order (private)
    snapshots: list = field(repr=False, default_factory=list)   # the walk's full state after each transition
    adapter: dict = field(default_factory=dict)
    checks: dict = field(default_factory=dict)
    poss: list = field(repr=False, default_factory=list)        # neutral possession rows (possessions())


def fold_game(game: dict, plays: list, proposals=()) -> Fold:
    """One game row and one play-by-play version in, the stored state out. Reads nothing else (N-MD-36).
    proposals: typing proposals to try on the input (apply_proposals); empty for everything that is stored."""
    sm, const = harness()
    gid = game["game_id"]
    rows, facts = adapt(plays, gid, proposals)
    facts["ft_numbers_in_text"] = has_ft_numbers(plays)
    ty = K.Typer(sm, const, HOME)
    T = ty.run(rows, (game["home_score"], game["away_score"]))
    K.finalise_ids(T, gid, PASS)                        # sets order_index; the harness ids are replaced just below
    seen = Counter()
    for t in T:                                         # cross_item.ids.transition_id: no clock, no ordinal, no side
        trigger = t.source_event_id or "game"
        t.transition_id = D.det_id("tr", gid, PASS, trigger, t.ttype, seen[(trigger, t.ttype)])
        seen[(trigger, t.ttype)] += 1
    ids = [t.transition_id for t in T]
    assert len(ids) == len(set(ids)), "transition ids collide"
    segs = K.fold(T)
    seg_breaks = K.check_segments(segs, T)
    differ, cells = K.view_equals_reference(segs, T)
    tr = [{"game_id": gid, "pass": PASS, "transition_id": t.transition_id, "ttype": t.ttype, "subtype": t.subtype,
           "period": t.period, "game_clock_ds": t.gc_ds, "order_index": t.order_index, "team": t.team,
           "flow_from": t.flow_from, "flow_to": t.flow_to, "changes": dict(t.changes),
           "player_ids": [str(p) for p in t.player_ids], "source_event_id": t.source_event_id,
           "dq": "inferred" if t.inferred else "observed"} for t in T]
    sg = [{"game_id": gid, "pass": PASS,
           "segment_id": D.det_id("sg", gid, PASS, s["dimension"], s["dim_key"], s["opened_by_transition_id"]), **s} for s in segs]
    sids = [s["segment_id"] for s in sg]
    assert len(sids) == len(set(sids)), "segment ids collide"
    breaks = Counter(dict(ty.breaks)) + Counter(dict(seg_breaks))
    if facts["unknown_floor_labels"]:
        breaks[LIN01] = facts["unknown_floor_labels"]
    last = ty.state
    checks = {
        "pbp_rows": len(plays), "transitions": len(T), "transitions_inferred": sum(t.inferred for t in T), "segments": len(sg),
        "untyped_transitions": sum(v for k, v in breaks.items() if k.startswith("TRN-01")),
        "transitions_outside_listed_dimensions": sum(v for k, v in breaks.items() if k.startswith("TRN-02")),
        "segment_breaks": sum(v for k, v in breaks.items() if k.startswith("SEG-")),
        "view_cells": cells, "view_cells_differ": differ,
        "final_score_equal": (last.get("score_home"), last.get("score_away")) == (game["home_score"], game["away_score"]),
        "ended_in_final": ty.flow == "final",
        "periods": max(r["period"] for r in plays),
        **coverage(plays, const), **credited_points(plays),
    }
    checks["points_credited_equal"] = (checks["periods_credit_differs"] == 0 and (checks["points_credited_home"], checks["points_credited_away"])
                                       == (game["home_score"], game["away_score"]))
    f = Fold(game, tr, sg, breaks, Counter(dict(ty.notes)), {k: list(v) for k, v in ty.breaks.where.items()}, ty.plays,
             [t.snapshot for t in T], facts, checks)
    f.poss = possessions(f)
    row_of = {r["id"]: i for i, r in enumerate(ty.plays)}
    opener = {t["transition_id"]: row_of.get(t["source_event_id"]) for t in tr}
    prev = None
    for p in f.poss:                                    # the two possession checks the harness does not make
        if p["side"] not in SIDES:
            f.breaks[POS01] += 1
            f.where.setdefault(POS01, []).append(opener.get(p["opened_by_transition_id"]))
            continue
        if prev is not None and prev["period"] == p["period"] and prev["side"] == p["side"]:
            f.breaks[POS02] += 1
            f.where.setdefault(POS02, []).append(opener.get(p["opened_by_transition_id"]))
        prev = p
    first_floor = Counter(p["team"] for p in ty.plays[0]["onFloor"])
    f.adapter["first_row_has_five_and_five"] = (first_floor[HOME], first_floor[AWAY]) == (const["players_per_team_on_court"],) * 2
    refine_breaks(f)
    return f


OPENING = " | in the opening possession of a period"
NO_FT_NUMBER = " | pull without free-throw numbers"
TRIP_SPLIT = " | foul and free throws on two clock readings"
TIMEOUT_AFTER_SUBS = " | timeout row of the same instant listed after the substitutions"
LINEUP_SEED = " | lineup seeded from a first row without five and five"
LINEUP_KINDS = ("IV onFloor at an instant start differs from the substitution-row lineup", "IV lineup not 5 players after a substitution group")
AT_FT_TRIP = " | at a free-throw trip"
FT_TRIP_KINDS = ("IV defensive rebound by the team with the ball", "IV offensive rebound by the team without the ball", POS02)
OPENING_KINDS = ("IV shot by the team without the ball", "IV offensive rebound by the team without the ball",
                 "IV defensive rebound by the team with the ball", "IV turnover by the team without the ball",
                 "TRN-03 T04 from S1", "TRN-03 T22 from S1", POS01, POS02)
_SKIP_BACK = ("Substitution", "Dead Ball Rebound") + TIMEOUT_TYPES


def break_context(kind: str, f: Fold, i, first_change: dict) -> str:
    """The context rule that splits a mixed break kind (ALG-TN-6 step 5). -> a suffix, or '' when no rule applies.
    Each rule reads only the rows around the break, in ORD-03 order."""
    if kind in LINEUP_KINDS and not f.adapter["first_row_has_five_and_five"]:
        return LINEUP_SEED
    if i is None:
        return ""
    P, r = f.plays, f.plays[i]
    if kind in OPENING_KINDS and r["period"] >= 2 and i <= first_change.get(r["period"], len(P)):
        return OPENING
    if kind.startswith("IV single free throw before the bonus") and not f.adapter["ft_numbers_in_text"]:
        return NO_FT_NUMBER
    if kind.startswith("TRN-03 T12 from"):
        j = i - 1
        while j >= 0 and P[j]["period"] == r["period"] and (P[j]["playType"] in _SKIP_BACK or (
                P[j]["playType"] in ("Offensive Rebound", "Defensive Rebound") and not P[j].get("participants"))):
            j -= 1
        if j >= 0 and P[j]["period"] == r["period"] and 0 < P[j]["secondsRemaining"] - r["secondsRemaining"] <= trip_clock_max_s() and (
                (P[j]["playType"] in FOULS and row_side(P[j]) == K.other(row_side(r)))
                or (P[j]["playType"] == "MadeFreeThrow" and row_side(P[j]) == row_side(r))):
            return TRIP_SPLIT
    if kind in FT_TRIP_KINDS or kind.startswith(("TRN-03 T06 from", "TRN-03 T08 from")):
        j = i - 1
        while j >= 0 and P[j]["period"] == r["period"] and (P[j]["playType"] in _SKIP_BACK or (
                P[j]["playType"] in ("Offensive Rebound", "Defensive Rebound") and not P[j].get("participants"))):
            j -= 1
        if r["playType"] == "MadeFreeThrow" or (j >= 0 and P[j]["period"] == r["period"] and P[j]["playType"] == "MadeFreeThrow"):
            return AT_FT_TRIP
    if kind.startswith("TRN-03 T22 during live play"):
        j = i + 1
        while j < len(P) and (P[j]["period"], P[j]["secondsRemaining"]) == (r["period"], r["secondsRemaining"]):
            if P[j]["playType"] in TIMEOUT_TYPES:
                return TIMEOUT_AFTER_SUBS
            j += 1
    return ""


def refine_breaks(f: Fold) -> None:
    """Move every break instance a context rule explains from its kind to `<kind><suffix>` (counts and positions)."""
    row_of = {r["id"]: i for i, r in enumerate(f.plays)}
    start_seq, first_change = {}, {}
    for t, snap in zip(f.transitions, f.snapshots):
        per = t["period"]
        if t["ttype"] == "T01":
            start_seq[per] = snap.get("possession_seq")
        elif per in start_seq and per not in first_change and snap.get("possession_seq") != start_seq[per] and t["source_event_id"]:
            first_change[per] = row_of[t["source_event_id"]]
    for kind in list(f.where):
        keep = []
        for i in f.where[kind]:
            suffix = break_context(kind, f, i, first_change)
            if suffix:
                f.breaks[kind] -= 1
                f.breaks[kind + suffix] += 1
                f.where.setdefault(kind + suffix, []).append(i)
            else:
                keep.append(i)
        f.where[kind] = keep
    for kind in [k for k, v in f.breaks.items() if v <= 0]:
        del f.breaks[kind]
        f.where.pop(kind, None)


def fold_signature(f: Fold) -> str:
    """Hash of everything stored (transitions and segments, ids included) plus the break counters."""
    return D.content_hash({"transitions": f.transitions, "segments": sorted(f.segments, key=lambda s: s["segment_id"]),
                           "breaks": dict(sorted(f.breaks.items()))})


# --------------------------------------------------------------------------------- ALG-TN-3: the mirror operator
def mirror_input(record_or_game: dict, plays: list):
    """Swap home and away in the INPUT: the game's home / away fields and points, every home flag, every score pair.
    Team labels, team ids and player ids are not touched. Works on a source game record and on a neutral game row."""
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


def mirror_rows(transitions: list, segments: list):
    """Swap home and away in the OUTPUT. A transition keeps its id (no side is inside it); a segment id holds the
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
        s2["segment_id"] = D.det_id("sg", s["game_id"], s["pass"], s2["dimension"], s["dim_key"], s["opened_by_transition_id"])
        sg.append(s2)
    return tr, sg


def diff_rows(tr_a, sg_a, tr_b, sg_b) -> Counter:
    """Cells that differ between two stored states, by table and column (changes: by dimension). Empty = equal."""
    out = Counter()
    if [t["transition_id"] for t in tr_a] != [t["transition_id"] for t in tr_b]:
        out["transitions.<id sequence>"] += 1
    a, b = {t["transition_id"]: t for t in tr_a}, {t["transition_id"]: t for t in tr_b}
    for i in set(a) ^ set(b):
        out["transitions.<row in one fold only>"] += 1
    for i in set(a) & set(b):
        for col in a[i]:
            if col == "changes":
                ca, cb = a[i]["changes"], b[i]["changes"]
                for k in set(ca) | set(cb):
                    if k not in ca or k not in cb or ca[k] != cb[k]:
                        out["transitions.changes." + k.partition(":")[0]] += 1
            elif a[i][col] != b[i].get(col):
                out["transitions." + col] += 1
    a, b = {s["segment_id"]: s for s in sg_a}, {s["segment_id"]: s for s in sg_b}
    for i in set(a) ^ set(b):
        out["segments.<row in one fold only>." + (a.get(i) or b.get(i))["dimension"]] += 1
    for i in set(a) & set(b):
        for col in a[i]:
            if a[i][col] != b[i].get(col):
                out[f"segments.{col}." + a[i]["dimension"]] += 1
    return out


def harness_rule_fold(record: dict, plays: list):
    """The rule this pack replaces (DD-TN-5 option name_equals_home): the unchanged harness, which joins the on-floor
    label to the home team's NAME and puts every other label on the away side. Private use, for the comparison only."""
    sm, const = harness()
    ty = K.Typer(sm, const, record["homeTeam"])
    T = ty.run([dict(r) for r in plays], (record["homePoints"], record["awayPoints"]))
    K.finalise_ids(T, str(record["sourceId"]), PASS)
    names = (record["homeTeam"], record["awayTeam"])
    by_default = sum(1 for r in plays for p in (r.get("onFloor") or []) if p.get("team") not in names)
    return T, by_default


def harness_rule_mirror_cells(record: dict, plays: list):
    """Cells that differ under the mirror when the harness rule places the players. -> (cells, entries placed by default)."""
    Ta, by_default = harness_rule_fold(record, plays)
    gm, pm = mirror_input(record, plays)
    Tb, _ = harness_rule_fold(gm, pm)
    cells = abs(len(Ta) - len(Tb))
    for x, y in zip(Ta, Tb):
        cy = {swap_dim(k): swap_side(v) for k, v in y.changes.items()}
        cells += (x.team != swap_side(y.team)) + sum(1 for k in set(x.changes) | set(cy) if x.changes.get(k, "\0") != cy.get(k, "\0"))
    return cells, by_default


# --------------------------------------------------------------------------------------- names and ids as codes
def recode(record: dict, plays: list):
    """Every team label replaced by a code and every team id by another number. The stored state must not move."""
    labels = sorted({str(x) for r in plays for x in [r.get("team"), r.get("opponent")] + [p.get("team") for p in r.get("onFloor") or []]
                     if x is not None} | {str(record.get("homeTeam")), str(record.get("awayTeam"))})
    lab = {x: f"LABEL_{i}" for i, x in enumerate(labels)}
    tids = sorted({x for r in plays for x in (r.get("teamId"), r.get("opponentId")) if x is not None}
                  | {x for x in (record.get("homeTeamId"), record.get("awayTeamId")) if x is not None})
    tid = {x: 900001 + i for i, x in enumerate(tids)}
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


# ------------------------------------------------------------------------------------------- possessions (neutral)
def period_group(period: int) -> int:
    return 1 if period == 1 else 2


def possessions(f: Fold) -> list:
    """One neutral row per possession of the fold: the side with the ball, the points of each SIDE while it was open.

    A possession opens at the transition that raises possession_seq with a side in possession and closes at the next
    such transition or where possession_team falls to none (period end). The score change a transition carries belongs
    to the possession that was open before it (a made basket closes its own possession)."""
    out, cur = [], None
    sh = sa = 0
    for t, snap in zip(f.transitions, f.snapshots):
        ch = t["changes"]
        dh, da = snap.get("score_home", 0) - sh, snap.get("score_away", 0) - sa
        sh, sa = snap.get("score_home", 0), snap.get("score_away", 0)
        if cur is not None:
            cur["points_home"] += dh
            cur["points_away"] += da
        elif dh or da:
            out.append({"game_id": f.game["game_id"], "pass": PASS, "possession_key": None, "possession_id": None, "side": "none",
                        "opened_by_transition_id": t["transition_id"], "period": t["period"], "from_gc_ds": t["game_clock_ds"], "to_gc_ds": t["game_clock_ds"],
                        "score_home_start": sh - dh, "score_away_start": sa - da, "points_home": dh, "points_away": da})
        opens = "possession_seq" in ch and snap.get("possession_team") in SIDES
        if cur is not None and (opens or snap.get("possession_team") == "none"):
            cur["to_gc_ds"] = t["game_clock_ds"] if t["period"] == cur["period"] else 0
            cur = None
        if opens:
            cur = {"game_id": f.game["game_id"], "pass": PASS, "possession_key": D.det_id("po", f.game["game_id"], PASS, t["transition_id"]),
                   "possession_id": snap["possession_seq"], "side": snap["possession_team"],
                   "opened_by_transition_id": t["transition_id"], "period": t["period"],
                   "from_gc_ds": t["game_clock_ds"], "to_gc_ds": t["game_clock_ds"], "score_home_start": sh, "score_away_start": sa,
                   "points_home": 0, "points_away": 0}
            out.append(cur)
    if cur is not None:
        cur["to_gc_ds"] = f.transitions[-1]["game_clock_ds"] if f.transitions[-1]["period"] == cur["period"] else 0
    return out


def possession_balance(poss: list) -> dict:
    """Possessions of each side per period and per period group (first half; second half with every extra period)."""
    per, grp = defaultdict(Counter), defaultdict(Counter)
    for p in poss:
        if p["side"] in SIDES:
            per[p["period"]][p["side"]] += 1
            grp[period_group(p["period"])][p["side"]] += 1
    return {"per_period": {k: abs(c["home"] - c["away"]) for k, c in sorted(per.items())},
            "per_group": {k: abs(c["home"] - c["away"]) for k, c in sorted(grp.items())},
            "count": {k: (c["home"], c["away"]) for k, c in sorted(per.items())}}


def instants(f: Fold) -> list:
    """The neutral state at every instant of the game clock that holds a transition (the sparse form of the second
    grain): the walk's state after the last transition of the instant."""
    out = []
    for t, snap in zip(f.transitions, f.snapshots):
        k = (t["period"], t["game_clock_ds"])
        row = {"game_id": f.game["game_id"], "period": t["period"], "game_clock_s": t["game_clock_ds"] / 10,
               "score_home": snap.get("score_home", 0), "score_away": snap.get("score_away", 0),
               "possession_team": snap.get("possession_team", "none"),
               "team_fouls_home": snap.get("team_fouls_home", 0), "team_fouls_away": snap.get("team_fouls_away", 0),
               "timeouts_left_home": snap.get("timeouts_left_home"), "timeouts_left_away": snap.get("timeouts_left_away")}
        if out and (out[-1]["period"], int(round(out[-1]["game_clock_s"] * 10))) == k:
            out[-1] = row
        else:
            out.append(row)
    return out


# ------------------------------------------------------------------------- ALG-TN-5: team-keyed and focus views
def v_team_game(game: dict) -> list:
    """Two rows per game. The only place in this file where a side meets a team id is the game row."""
    rows = []
    for side in SIDES:
        o = K.other(side)
        rows.append({"game_id": game["game_id"], "team_id": game[f"{side}_team_id"], "side": side,
                     "site": "neutral" if game["neutral_site"] else side, "opp_team_id": game[f"{o}_team_id"],
                     "points": game[f"{side}_score"], "opp_points": game[f"{o}_score"]})
    return rows


def focus_game(game: dict, focus_team_id) -> list:
    """No default: a caller that passes no team gets an error, a team that does not play gets no rows."""
    if focus_team_id is None:
        raise ValueError("focus_team_id is required (DD-TN-2: no default focus anywhere)")
    return [{"game_id": r["game_id"], "focus_team_id": r["team_id"], "other_team_id": r["opp_team_id"], "side_focus": r["side"],
             "site_focus": r["site"], "score_focus": r["points"], "score_other": r["opp_points"],
             "margin_focus": r["points"] - r["opp_points"], "win_focus": r["points"] > r["opp_points"]}
            for r in v_team_game(game) if r["team_id"] == focus_team_id]


def _ball(side, side_focus):
    return "none" if side not in SIDES else "focus" if side == side_focus else "other"


def focus_possession(game: dict, poss: list, focus_team_id, gate_row: dict | None = None) -> list:
    """gate_row: the game's gate result. With it, a game that failed the gate gives no rows (ALG-TN-5 step 4,
    DD-QL-8); without it the view is built on any fold (the mirror test builds it on every held game)."""
    fg = focus_game(game, focus_team_id)
    if not fg or (gate_row is not None and not passes_gate(gate_row)):
        return []
    sf = fg[0]["side_focus"]
    so = K.other(sf)
    return [{"game_id": p["game_id"], "possession_key": p["possession_key"], "possession_id": p["possession_id"],
             "ball_focus": _ball(p["side"], sf), "points": p[f"points_{p['side']}"] if p["side"] in SIDES else p["points_home"] + p["points_away"],
             "margin_start_focus": p[f"score_{sf}_start"] - p[f"score_{so}_start"],
             "duration_s": (p["from_gc_ds"] - p["to_gc_ds"]) / 10} for p in poss]


def focus_second(game: dict, inst: list, focus_team_id, gate_row: dict | None = None) -> list:
    fg = focus_game(game, focus_team_id)
    if not fg or (gate_row is not None and not passes_gate(gate_row)):
        return []
    sf = fg[0]["side_focus"]
    so = K.other(sf)
    return [{"game_id": r["game_id"], "period": r["period"], "game_clock_s": r["game_clock_s"],
             "score_focus": r[f"score_{sf}"], "score_other": r[f"score_{so}"], "margin_focus": r[f"score_{sf}"] - r[f"score_{so}"],
             "ball_focus": _ball(r["possession_team"], sf),
             "team_fouls_focus": r[f"team_fouls_{sf}"], "team_fouls_other": r[f"team_fouls_{so}"],
             "timeouts_left_focus": r[f"timeouts_left_{sf}"], "timeouts_left_other": r[f"timeouts_left_{so}"]} for r in inst]


MIRRORED_FOCUS_COLUMNS = ("side_focus", "site_focus")       # listing facts: they follow the listing, all else does not


def swap_focus_other(rows: list) -> list:
    """The same view seen from the other team: every *_focus / *_other pair exchanged, margins negated, ball swapped."""
    out = []
    for r in rows:
        r2 = {}
        for k, v in r.items():
            if k in ("focus_team_id", "other_team_id"):
                r2[{"focus_team_id": "other_team_id", "other_team_id": "focus_team_id"}[k]] = v
            elif k.endswith("_focus") and k[:-6] + "_other" in r:
                r2[k[:-6] + "_other"] = v
            elif k.endswith("_other") and k[:-6] + "_focus" in r:
                r2[k[:-6] + "_focus"] = v
            elif k in ("margin_focus", "margin_start_focus"):
                r2[k] = -v
            elif k == "ball_focus":
                r2[k] = {"focus": "other", "other": "focus"}.get(v, v)
            elif k == "side_focus":
                r2[k] = swap_side(v)
            elif k == "site_focus":
                r2[k] = swap_side(v)
            elif k == "win_focus":
                r2[k] = (not v) if r.get("margin_focus") else v
            else:
                r2[k] = v
        out.append(r2)
    return out


def cells_differ(a: list, b: list, skip=()) -> tuple:
    """-> (cells that differ, cells compared) of two row lists read in order."""
    n = sum(len(r) - sum(k in r for k in skip) for r in a)
    if len(a) != len(b):
        return abs(len(a) - len(b)) * max(1, len(a[0]) if a else 1) + 1, n
    return sum(1 for x, y in zip(a, b) for k in x if k not in skip and x[k] != y.get(k, "\0")), n


# ---------------------------------------------------------------------------------------- ALG-TN-6: break classes
MACHINE_GATE = "machine_gate"


def break_classes(pack=None) -> dict:
    """{break kind: {class, gap, method, read, seen, proposal}} of the pack (team_neutral.break_classes). One source: the pack."""
    pack = pack or D.load_pack()
    return {b["kind"]: b for b in (pack.get("team_neutral") or {}).get("break_classes") or []}


def class_of(kind: str, classes: dict) -> tuple:
    """-> (class, gap). A machine-gate break is a spec fault whatever the table says; a kind outside the table is
    unclassified, and unclassified fails the test."""
    if kind.startswith(("TRN-01", "TRN-02", "SEG-")):
        return "spec_fault", MACHINE_GATE
    b = classes.get(kind)
    if b is None:
        return "unclassified", "unclassified"
    return b["class"], b.get("gap") or b["class"]


def is_lineup(gap: str) -> bool:
    return gap.startswith("lineup")


# --------------------------------------------------------------------------------------- ALG-TN-4: the game gate
# Empty in every run of a prototype. The tests of tests/platform put one entry here (conftest.py): the clock-gap
# cap, lifted for their 27-row hand-built games, whose clock has stretches of over a thousand seconds without a row.
# A results file shows the gate params its run used (gate.params), so a lifted cap cannot hide in a number.
GATE_PARAM_OVERRIDES = {}


def gate_params(pack=None) -> dict:
    pack = pack or D.load_pack()
    names = ("gate_min_minority_side_share", "gate_possession_diff_max", "gate_max_spec_fault_breaks",
             "gate_max_source_gap_breaks", "gate_max_lineup_breaks", "gate_max_clock_gap_s")
    return {n: GATE_PARAM_OVERRIDES.get(n, D.P(n, pack)) for n in names}


def game_gate(f: Fold, poss: list, params: dict, classes: dict) -> dict:
    """One game_gate_results row (without state_version, which the writer adds)."""
    c, a = f.checks, f.adapter
    by = Counter()
    for kind, n in f.breaks.items():
        if kind == LIN01:
            continue                                        # counted apart: unknown_floor_labels
        cls, gap = class_of(kind, classes)
        by["lineup" if is_lineup(gap) else "machine" if gap == MACHINE_GATE else cls] += n
    bal = possession_balance(poss)
    diff_max = max(bal["per_group"].values(), default=0)
    machine = c["untyped_transitions"] + c["transitions_outside_listed_dimensions"] + c["segment_breaks"] + c["view_cells_differ"]
    row = {"game_id": f.game["game_id"], "pass": PASS,
           "untyped_transitions": c["untyped_transitions"], "segment_breaks": c["segment_breaks"], "view_cells_differ": c["view_cells_differ"],
           "minority_side_share": round(a["minority_side_share"], 6), "periods_missing": c["periods_missing"],
           "clock_gap_max_s": c["clock_gap_max_s"], "final_score_equal": c["final_score_equal"],
           "points_credited_equal": c["points_credited_equal"], "possession_diff_max": diff_max, "breaks_spec_fault": by["spec_fault"] + by["machine"], "breaks_source_gap": by["source_gap"],
           "breaks_label_fault": by["label_fault"], "breaks_lineup": by["lineup"], "breaks_unclassified": by["unclassified"],
           "unknown_floor_labels": a["unknown_floor_labels"]}
    counted = by["spec_fault"] + by["source_gap"] + by["label_fault"] + by["unclassified"]
    poss_ok = diff_max <= params["gate_possession_diff_max"]
    if c["pbp_rows"] == 0:
        status = "missing"
    elif a["minority_side_share"] < params["gate_min_minority_side_share"] or not a["label_map_valid"]:
        status = "broken_attribution"                       # step 2: one side on (nearly) every row, or a label on both sides
    elif c["periods_missing"] or c["clock_gap_max_s"] > params["gate_max_clock_gap_s"]:
        status = "broken_coverage"                          # step 3: a period or a stretch of the clock has no row
    elif not c["final_score_equal"]:
        status = "broken_score"                             # step 4
    elif not c["points_credited_equal"]:
        status = "broken_attribution"                       # step 5: points sit on rows of the side that did not score them
    elif machine > params["gate_max_spec_fault_breaks"]:
        status = "too_many_gaps"                            # the machine gate failed: nothing of this game is used
    elif counted == 0 and poss_ok:
        status = "ok"
    elif counted + (0 if poss_ok else 1) <= params["gate_max_source_gap_breaks"]:
        status = "ok_with_gaps"
    else:
        status = "too_many_gaps"
    row["pbp_status"] = status
    if a["floor_entries"] == 0:
        row["lineup_status"] = "missing"
    elif by["lineup"] <= params["gate_max_lineup_breaks"] and a["unknown_floor_labels"] == 0:
        row["lineup_status"] = "ok"
    else:
        row["lineup_status"] = "unreliable"
    return row


def passes_gate(gate_row: dict) -> bool:
    return gate_row["pbp_status"] in ("ok", "ok_with_gaps")


# ------------------------------------------------------------------------------------- private row-level output
def versions() -> tuple:
    """(code version, config hash) of the fold stage. Read once per process."""
    if "versions" not in _H:
        _H["versions"] = (D.code_version(CODE_FILES), D.config_hash(CONFIG_REFS))
    return _H["versions"]


def fold_output_key(game: dict, plays: list) -> str:
    """Output key of the fold of one game (rule X-2): stage, code, config, and the content of its two inputs."""
    cv, cf = versions()
    return D.output_key(STAGE, cv, cf, [("games", D.content_hash(game)), ("pbp_plays", D.content_hash(plays))])


def write_partition(lake: Path, table: str, key: str, game_id: str, rows: list, order) -> dict:
    """<lake>/processed/<table>/stage=<stage>/key=<output key>/game_id=<id>/pass=<pass>/part-0.parquet (cross_item.layout).
    One file, one row group, rows sorted by the primary key, nothing of the run inside (rule X-1)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = sorted(rows, key=order)
    flat = [{k: (D.canonical_json(v).decode("utf-8") if isinstance(v, (dict, list)) else v) for k, v in r.items()} for r in rows]
    content = D.content_hash(rows)
    table_pa = pa.Table.from_pylist(flat).replace_schema_metadata(
        {"schema_version": "0.1.0", "output_key": key, "content_hash": content, "config_hash": versions()[1],
         "code_version": versions()[0]})
    d = D.ensure_private(lake / "processed" / table / f"stage={STAGE}" / f"key={key}" / f"game_id={game_id}" / f"pass={PASS}")
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / ".part-0.parquet.tmp"
    pq.write_table(table_pa, tmp, row_group_size=max(1, len(flat)), compression="zstd")
    path = d / "part-0.parquet"
    tmp.replace(path)
    return {"table": table, "rows": len(rows), "content_hash": content, "bytes": path.stat().st_size, "file_sha256": D.file_sha256(path)}


def write_game(lake: Path, game: dict, plays: list, f: Fold, gate_row: dict) -> list:
    key = fold_output_key(game, plays)
    sv = D.state_version(key)
    gid = game["game_id"]
    return [dict(o, output_key=key) for o in (
        write_partition(lake, "state_transitions", key, gid, f.transitions, lambda r: (r["period"], -r["game_clock_ds"], r["order_index"])),
        write_partition(lake, "state_segments", key, gid, f.segments, lambda r: r["segment_id"]),
        write_partition(lake, "game_gate_results", key, gid,
                        [dict(gate_row, state_version=sv)], lambda r: r["state_version"]),
    )]


# ------------------------------------------------------------------------------------------------ one game, all
def run_game(code: str, record: dict, plays: list, params: dict, classes: dict, lake: Path | None = None) -> dict:
    """Everything this prototype measures on one game. The return value holds counts only (public-safe)."""
    game = neutral_game(record)
    t0 = time.perf_counter()
    f = fold_game(game, plays)
    fold_s = time.perf_counter() - t0
    poss = f.poss
    gate_row = game_gate(f, poss, params, classes)
    sig = fold_signature(f)

    # repeatable: a second run, and a run with every team label and team id replaced
    again = fold_signature(fold_game(game, plays))
    rg, rp = recode(record, plays)
    recoded = fold_signature(fold_game(neutral_game(rg), rp))

    # mirror test
    gm, pm = mirror_input(game, plays)
    fm = fold_game(gm, pm)
    exp_tr, exp_sg = mirror_rows(f.transitions, f.segments)
    mdiff = diff_rows(exp_tr, exp_sg, fm.transitions, fm.segments)
    if dict(fm.breaks) != dict(f.breaks):
        mdiff["breaks.<counter>"] += 1
    harness_cells, harness_default = harness_rule_mirror_cells(record, plays)

    # proposals tried on the input rows: breaks before and after (the stored state above is folded without them)
    tried = {}
    for pid, switches in list((k, (v,)) for k, v in TRIED.items()) + [("all_tried", PROPOSALS)]:
        fp = fold_game(game, plays, switches)
        tried[pid] = {"breaks": {k: v for k, v in sorted(fp.breaks.items()) if k != LIN01},
                      "machine_gate_holds": fp.checks["untyped_transitions"] + fp.checks["segment_breaks"] + fp.checks["view_cells_differ"] == 0,
                      "final_score_equal": fp.checks["final_score_equal"]}
    opening = {k: v for k, v in f.breaks.items() if k.endswith(OPENING)}
    opening_periods = sorted({f.plays[i]["period"] for k in opening for i in f.where[k] if i is not None})

    # views: both teams as focus, on the game and on its mirror
    inst, inst_m, poss_m = instants(f), instants(fm), fm.poss
    views = {"views": 0, "cells": 0, "mirror_cells_differ": 0, "swap_cells_differ": 0, "sum_rule_rows": 0, "sum_rule_broken": 0,
             "no_focus_refused": 0, "absent_team_rows": 0}
    total = game["home_score"] + game["away_score"]
    inst_total = {(r["period"], r["game_clock_s"]): r["score_home"] + r["score_away"] for r in inst}
    built = {}
    for team in (game["home_team_id"], game["away_team_id"]):
        fg, fp, fs = focus_game(game, team), focus_possession(game, poss, team), focus_second(game, inst, team)
        built[team] = (fg, fp, fs)
        views["views"] += 1
        for a, b, skip in ((fg, focus_game(gm, team), MIRRORED_FOCUS_COLUMNS), (fp, focus_possession(gm, poss_m, team), ()),
                           (fs, focus_second(gm, inst_m, team), ())):
            d, n = cells_differ(a, b, skip)
            views["mirror_cells_differ"] += d
            views["cells"] += n
        mirrored_listing = sum(1 for a, b in zip(fg, focus_game(gm, team)) for k in MIRRORED_FOCUS_COLUMNS
                               if b[k] != (a[k] if a[k] == "neutral" else swap_side(a[k])))
        views["mirror_cells_differ"] += mirrored_listing
        views["sum_rule_rows"] += len(fg) + len(fs)
        views["sum_rule_broken"] += sum(1 for r in fg if r["score_focus"] + r["score_other"] != total)
        views["sum_rule_broken"] += sum(1 for r in fs if r["score_focus"] + r["score_other"] != inst_total[(r["period"], r["game_clock_s"])])
    if game["home_team_id"] != game["away_team_id"] and len(built) == 2:
        (ag, ap, as_), (bg, bp, bs) = built[game["home_team_id"]], built[game["away_team_id"]]
        for a, b in ((ag, bg), (ap, bp), (as_, bs)):
            views["swap_cells_differ"] += cells_differ(swap_focus_other(a), b)[0]
    try:
        focus_game(game, None)
    except ValueError:
        views["no_focus_refused"] = 1
    views["absent_team_rows"] = len(focus_game(game, -1)) + len(focus_possession(game, poss, -1)) + len(focus_second(game, inst, -1))

    # sides against team ids: the home flag of a row and the team id of the same row, through the game row only
    id_rows = [r for r in plays if r.get("isHomeTeam") is not None and r.get("teamId") is not None]
    id_mismatch = sum(1 for r in id_rows if (r["teamId"] == game["home_team_id"]) != r["isHomeTeam"])
    vtg = v_team_game(game)
    site_ok = ([r["site"] for r in vtg] == ["neutral", "neutral"]) if game["neutral_site"] else ([r["site"] for r in vtg] == ["home", "away"])

    # lineups
    lineup_instants = sum(1 for i, r in enumerate(f.plays)
                          if (i == 0 or (f.plays[i - 1]["period"], f.plays[i - 1]["secondsRemaining"]) != (r["period"], r["secondsRemaining"]))
                          and r["playType"] != "Substitution" and len({p["team"] for p in r["onFloor"]}) == 2)
    floor_sizes = Counter(len(r.get("onFloor") or []) for r in plays)
    by_class, by_gap = Counter(), Counter()
    for kind, n in f.breaks.items():
        cls, gap = class_of(kind, classes)
        by_class[cls] += n
        by_gap[gap] += n
    bal = possession_balance(poss)
    out = {
        "code": code, **f.checks, "home_score_record": game["home_score"], "away_score_record": game["away_score"],
        "breaks_total": sum(f.breaks.values()), "breaks_by_class": dict(sorted(by_class.items())), "breaks_by_gap": dict(sorted(by_gap.items())),
        "break_kinds": dict(sorted(f.breaks.items())),
        "adapter": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in f.adapter.items()},
        "gate": {k: v for k, v in gate_row.items() if k not in ("game_id", "pass")},
        "possessions": sum(1 for p in poss if p["side"] in SIDES),
        "possession_diff_max_per_period": max(bal["per_period"].values(), default=0),
        "possession_diff_per_group": {str(k): v for k, v in bal["per_group"].items()},
        "points_outside_a_possession": sum(p["points_home"] + p["points_away"] for p in poss if p["side"] not in SIDES),
        "points_in_possessions_equal_final": (sum(p["points_home"] for p in poss), sum(p["points_away"] for p in poss)) == (game["home_score"], game["away_score"]),
        "second_run_equal": again == sig, "recoded_equal": recoded == sig,
        "mirror_cells_differ": sum(mdiff.values()), "mirror_differ_by_column": dict(sorted(mdiff.items())),
        "mirror_harness_rule_cells_differ": harness_cells, "floor_placed_by_default_harness_rule": harness_default,
        "focus": views,
        "side_rows_with_team_id": len(id_rows), "side_rows_team_id_disagrees": id_mismatch,
        "team_rows": len(vtg), "site_rule_holds": site_ok, "neutral_site": game["neutral_site"],
        "lineup_instants_checked": lineup_instants,
        "floor_rows_not_ten": sum(v for k, v in floor_sizes.items() if k != 10),
        "notes": dict(sorted(f.notes.items())),
        "tried": tried, "opening_possession_breaks": sum(opening.values()), "opening_possession_periods": opening_periods,
        "fold_s": round(fold_s, 4),
    }
    if lake is not None:
        out["outputs"] = write_game(lake, game, plays, f, gate_row)
    return out


# ------------------------------------------------------------------------------------------------ all games, public
def dist(values) -> dict:
    v = sorted(values)
    if not v:
        return {"n": 0}
    q = lambda p: v[min(len(v) - 1, int(round(p * (len(v) - 1))))]  # noqa: E731
    return {"n": len(v), "min": v[0], "median": statistics.median(v), "p90": q(0.9), "max": v[-1]}


def aggregate(per: list, classes: dict, params: dict, pack_version: str, no_record=()) -> dict:
    """Public result: counts, shares and game codes. No row, no id, no name.
    no_record: codes of games no games file names (pbp_status missing_record; nothing of them is folded)."""
    n = len(per)
    gate_pass = [g for g in per if passes_gate(g["gate"])]
    kinds = defaultdict(lambda: {"count": 0, "games": 0})
    for g in per:
        for kind, c in g["break_kinds"].items():
            kinds[kind]["count"] += c
            kinds[kind]["games"] += 1
    unclassified, without_proposal = 0, 0
    for kind, k in kinds.items():
        cls, gap = class_of(kind, classes)
        b = classes.get(kind, {})
        k.update({"class": cls, "gap": gap, "method": b.get("method"), "instances_read": b.get("read", 0), "seen": b.get("seen", ""),
                  "proposal": b.get("proposal"), "confidence": b.get("confidence", "normal")})
        unclassified += cls == "unclassified"
        without_proposal += cls == "spec_fault" and not b.get("proposal")
    by_class, by_gap = Counter(), Counter()
    for k in kinds.values():
        by_class[k["class"]] += k["count"]
        by_gap[k["gap"]] += k["count"]
    mirror_cols = Counter()
    for g in per:
        mirror_cols.update(g["mirror_differ_by_column"])
    notes = Counter()
    for g in per:
        notes.update(g["notes"])
    statuses = {g["code"]: {"pbp_status": g["gate"]["pbp_status"], "lineup_status": g["gate"]["lineup_status"]} for g in per}
    statuses.update({code: without_record_status() for code in no_record})
    good = [g for g in per if g["gate"]["pbp_status"] not in GATE_FAIL]
    neutral = [g for g in per if g["neutral_site"]]
    fx = Counter()
    for g in per:
        fx.update(g["focus"])
    counted = lambda g: g["gate"]["breaks_spec_fault"] + g["gate"]["breaks_source_gap"] + g["gate"]["breaks_label_fault"]  # noqa: E731
    # per game the public file holds counts only; which codes are neutral-site or extra-period games stays out (it would help to name them)
    public_game = lambda g: {k: v for k, v in g.items()  # noqa: E731
                             if k not in ("neutral_site", "outputs", "fold_s", "periods", "notes", "tried", "opening_possession_periods",
                                          "home_score_record", "away_score_record")}
    usable = [g for g in per if g["gate"]["pbp_status"] != "broken_attribution"]
    base_kinds = Counter()
    for g in usable:
        base_kinds.update({k: v for k, v in g["break_kinds"].items() if k != LIN01})
    proposals = {}
    for pid in list(TRIED) + ["all_tried"]:
        after = Counter()
        for g in usable:
            after.update(g["tried"][pid]["breaks"])
        moved = {k: [base_kinds[k], after[k]] for k in sorted(set(base_kinds) | set(after)) if base_kinds[k] != after[k]}
        nl = lambda c: sum(v for k, v in c.items() if not is_lineup(class_of(k, classes)[1]))  # noqa: E731
        proposals[pid] = {"tried_on": "the input rows of every game that passes step 2 of the gate", "games": len(usable),
                          "breaks_before": sum(base_kinds.values()), "breaks_after": sum(after.values()),
                          "breaks_before_without_lineup": nl(base_kinds), "breaks_after_without_lineup": nl(after),
                          "kinds_that_moved": moved,
                          "games_machine_gate_holds": sum(g["tried"][pid]["machine_gate_holds"] for g in usable),
                          "games_final_score_equal": sum(g["tried"][pid]["final_score_equal"] for g in usable)}
    proposals["SP-4"] = {"tried_on": "not tried: needs a change of the typing itself", "games": len(usable),
                         "breaks_in_an_opening_possession": sum(g["opening_possession_breaks"] for g in usable),
                         "games_with_such_a_break": sum(bool(g["opening_possession_breaks"]) for g in usable),
                         "games_second_half": sum(2 in g["opening_possession_periods"] for g in usable),
                         "games_extra_period": sum(any(p > 2 for p in g["opening_possession_periods"]) for g in usable),
                         "games_with_an_extra_period": sum(g["periods"] > 2 for g in usable)}
    return {
        "pack": "data_platform", "pack_version": pack_version, "item": "team_neutral", "tool": "tools/specgen/platform/fold_all.py",
        "pass": PASS, "games_held": n + len(no_record), "games_folded": n, "games_without_a_game_record": sorted(no_record),
        "note": "Aggregates and game codes only. The code -> game rule is dplib.discover_games; no row, id or name of the licensed files is here.",
        "totals": {
            "inputs": {"games": n, "pbp_rows": sum(g["pbp_rows"] for g in per), "transitions": sum(g["transitions"] for g in per),
                       "transitions_inferred": sum(g["transitions_inferred"] for g in per), "segments": sum(g["segments"] for g in per),
                       "games_with_extra_periods": sum(g["periods"] > 2 for g in per), "games_at_a_neutral_site": len(neutral)},
            "machine_gate": {"games": n, "untyped_transitions": sum(g["untyped_transitions"] for g in per),
                             "transitions_outside_listed_dimensions": sum(g["transitions_outside_listed_dimensions"] for g in per),
                             "segment_breaks": sum(g["segment_breaks"] for g in per), "view_cells": sum(g["view_cells"] for g in per),
                             "side_credited_rows": sum(g["adapter"]["side_credited_rows"] for g in per),
                             "side_credited_rows_without_a_side": sum(g["adapter"]["side_credited_rows_without_a_side"] for g in per),
                             "view_cells_differ": sum(g["view_cells_differ"] for g in per),
                             "games_passing": sum(g["untyped_transitions"] == 0 and g["segment_breaks"] == 0 and g["view_cells_differ"] == 0 for g in per)},
            "repeatable": {"games": n, "second_run_equal": sum(g["second_run_equal"] for g in per),
                           "names_and_team_ids_recoded_equal": sum(g["recoded_equal"] for g in per)},
            "game_facts": {"games_checked": len(good), "final_score_equal": sum(g["final_score_equal"] for g in good),
                           "final_score_equal_all_games": sum(g["final_score_equal"] for g in per),
                           "ended_in_final": sum(g["ended_in_final"] for g in per),
                           "possession_diff_max_per_period": max((g["possession_diff_max_per_period"] for g in good), default=0),
                           "games_over_possession_cap": sum(g["gate"]["possession_diff_max"] > params["gate_possession_diff_max"] for g in good),
                           "possession_diff_max_per_group": max((max(g["possession_diff_per_group"].values(), default=0) for g in good), default=0),
                           "games_over_cap_per_group": sum(max(g["possession_diff_per_group"].values(), default=0) > params["gate_possession_diff_max"] for g in good),
                           "possessions": sum(g["possessions"] for g in good),
                           "points_outside_a_possession": sum(g["points_outside_a_possession"] for g in good),
                           "games_points_in_possessions_equal_final": sum(g["points_in_possessions_equal_final"] for g in good)},
        },
        "mirror": {
            "games_tested": len(gate_pass), "games_equal": sum(g["mirror_cells_differ"] == 0 for g in gate_pass),
            "cells_differ": sum(g["mirror_cells_differ"] for g in gate_pass),
            "floor_placed_by_default": sum(g["adapter"]["floor_placed_by_default"] for g in per),
            "all_games": {"games": n, "games_equal": sum(g["mirror_cells_differ"] == 0 for g in per),
                          "cells_differ": sum(g["mirror_cells_differ"] for g in per), "differ_by_column": dict(sorted(mirror_cols.items())),
                          "games_not_equal": [g["code"] for g in per if g["mirror_cells_differ"]]},
            "replaced_rule_name_equals_home": {"games_equal": sum(g["mirror_harness_rule_cells_differ"] == 0 for g in per),
                                               "games_not_equal": [g["code"] for g in per if g["mirror_harness_rule_cells_differ"]],
                                               "cells_differ": sum(g["mirror_harness_rule_cells_differ"] for g in per),
                                               "floor_placed_by_default": sum(g["floor_placed_by_default_harness_rule"] for g in per)},
        },
        "focus_views": {"games": n, "views": fx["views"], "cells_compared": fx["cells"], "cells_differ": fx["mirror_cells_differ"],
                        "cells_differ_team_a_vs_team_b_swapped": fx["swap_cells_differ"],
                        "sum_rule_rows": fx["sum_rule_rows"], "sum_rule_broken": fx["sum_rule_broken"],
                        "calls_without_focus_refused": fx["no_focus_refused"], "rows_for_a_team_that_does_not_play": fx["absent_team_rows"],
                        "columns_that_follow_the_listing": list(MIRRORED_FOCUS_COLUMNS),
                        "second_grain": "sparse: one row per game-clock instant that holds a transition"},
        "gate": {
            "games": n + len(no_record), "games_with_both_statuses": sum(bool(s["pbp_status"]) and bool(s["lineup_status"]) for s in statuses.values()),
            "by_pbp_status": dict(sorted(Counter(s["pbp_status"] for s in statuses.values()).items())),
            "by_lineup_status": dict(sorted(Counter(s["lineup_status"] for s in statuses.values()).items())),
            "status": statuses, "P03": statuses.get("P03", {}).get("pbp_status"),
            "params": params,
            "measured": {
                "minority_side_share": dist([g["adapter"]["minority_side_share"] for g in per]),
                "minority_side_share_smallest_of_gate_passing_games": min((g["adapter"]["minority_side_share"] for g in gate_pass), default=None),
                "note": "per-game numbers below are over the games that pass steps 2 to 5 of the gate, unless a key says all games",
                "clock_gap_max_s": dist([g["gate"]["clock_gap_max_s"] for g in per]),
                "clock_gap_max_s_sorted_all_games": sorted(g["gate"]["clock_gap_max_s"] for g in per),
                "games_with_a_period_without_rows": [g["code"] for g in per if g["gate"]["periods_missing"]],
                "games_over_the_clock_gap_cap": [g["code"] for g in per if g["gate"]["clock_gap_max_s"] > params["gate_max_clock_gap_s"]],
                "games_points_credited_equal": sum(g["gate"]["points_credited_equal"] for g in per),
                "games_points_credited_differ": [g["code"] for g in per if not g["gate"]["points_credited_equal"]],
                "points_credited_minus_record": {g["code"]: [g["points_credited_home"] - g["home_score_record"], g["points_credited_away"] - g["away_score_record"]]
                                                 for g in per if not g["gate"]["points_credited_equal"]},
                "counted_breaks_per_game": dist([counted(g) for g in good]),
                "counted_breaks_sorted_all_games": sorted(counted(g) for g in per),
                "typing_faults_per_game": dist([g["gate"]["breaks_spec_fault"] for g in good]),
                "games_with_a_typing_fault": sum(g["gate"]["breaks_spec_fault"] > 0 for g in good),
                "games_passing_if_typing_faults_were_capped_at_0": sum(g["gate"]["breaks_spec_fault"] == 0 for g in gate_pass),
                "gap_breaks_per_game": dist([g["gate"]["breaks_source_gap"] + g["gate"]["breaks_label_fault"] for g in good]),
                "lineup_breaks_per_game": dist([g["gate"]["breaks_lineup"] for g in good]),
                "lineup_breaks_sorted": sorted(g["gate"]["breaks_lineup"] for g in per),
                "gap_breaks_sorted": sorted(g["gate"]["breaks_source_gap"] + g["gate"]["breaks_label_fault"] for g in per),
                "unknown_floor_labels": sum(g["adapter"]["unknown_floor_labels"] for g in per),
                "games_with_unknown_floor_labels": [g["code"] for g in per if g["adapter"]["unknown_floor_labels"]],
                "side_rows_team_id_disagrees": sum(g["side_rows_team_id_disagrees"] for g in per),
                "games_side_rows_team_id_disagrees": [g["code"] for g in per if g["side_rows_team_id_disagrees"]],
                "lineup_instants_checked": sum(g["lineup_instants_checked"] for g in per),
                "floor_rows_not_ten": sum(g["floor_rows_not_ten"] for g in per),
            },
        },
        "breaks": {"total": sum(k["count"] for k in kinds.values()), "kinds_seen": len(kinds), "unclassified_kinds": unclassified,
                   "spec_fault_kinds_without_proposal": without_proposal, "by_class": dict(sorted(by_class.items())),
                   "kinds_by_class": dict(sorted(Counter(k["class"] for k in kinds.values()).items())),
                   "kinds_by_method": dict(sorted(Counter(classes.get(name, {}).get("method", "none") for name in kinds).items())),
                   "instances_read": sum(classes.get(name, {}).get("read", 0) for name in kinds if classes.get(name, {}).get("method") == "read"),
                   "instances_counted": sum(classes.get(name, {}).get("read", 0) for name in kinds if classes.get(name, {}).get("method") == "measured"),
                   "context_rules": [x.strip(" |") for x in (OPENING, NO_FT_NUMBER, TRIP_SPLIT, AT_FT_TRIP, TIMEOUT_AFTER_SUBS, LINEUP_SEED)],
                   "by_gap": dict(sorted(by_gap.items())), "games_with_no_break": sum(g["breaks_total"] == 0 for g in per),
                   "per_game": dist([g["breaks_total"] for g in per]),
                   "kinds": {k: v for k, v in sorted(kinds.items(), key=lambda kv: (-kv[1]["count"], kv[0]))}},
        "proposals": proposals,
        "neutral_site": {"games": n, "neutral_site_games": len(neutral), "team_rows": sum(g["team_rows"] for g in per),
                         "games_site_rule_holds": sum(g["site_rule_holds"] for g in per),
                         "neutral_rows": 2 * len(neutral), "home_rows": n - len(neutral), "away_rows": n - len(neutral)},
        "harness_notes": dict(sorted(notes.items(), key=lambda kv: -kv[1])),
        "games": {g["code"]: public_game(g) for g in per},
    }


def timing_block(per: list) -> dict:
    t = [g["fold_s"] for g in per]
    return {"note": "wall time of one fold on this machine; not compared by --check", "fold_s_per_game": dist(t), "fold_s_total": round(sum(t), 3)}


def _fold_games(games, codes, params, classes, lake, run) -> tuple:
    per, outputs, no_record = [], [], []
    for g in games:
        if codes and g.code not in codes:
            continue
        record, plays = game_record(g), g.load_plays()
        if record is None:                                  # ALG-TN-4 step 7: listed with its status, not folded, not a crash
            no_record.append(g.code)
            if run is not None:
                run.count("games_without_a_game_record")
            continue
        res = run_game(g.code, record, plays, params, classes, lake)
        if run is not None:
            run.add_input(f"pbp_plays/{g.code}", D.content_hash(plays), rows=len(plays), kind="body")
            for o in res["outputs"]:
                run.add_output(f"{o['table']}/{g.code}", o["output_key"], o["rows"], o["content_hash"], o["bytes"], o["file_sha256"])
            outputs.extend(res["outputs"])
            run.count("games")
        per.append(res)
    return per, outputs, no_record


def run_all(write: bool = True, codes=None) -> tuple:
    """Every held game (or the codes given). write=True also writes the private partitions and one run record.
    -> (games, public result)."""
    games = D.discover_games()
    if not games:
        raise SystemExit("private play-by-play not present")
    pack = D.load_pack()
    params, classes = gate_params(pack), break_classes(pack)
    if write:
        with D.stage_run(STAGE, LABEL, CONFIG_REFS, CODE_FILES, scratch=scratch()) as run:
            per, outputs, no_record = _fold_games(games, codes, params, classes, scratch() / "lake", run)
    else:
        per, outputs, no_record = _fold_games(games, codes, params, classes, None, None)
    result = aggregate(per, classes, params, str(pack["version"]), no_record)
    if outputs:
        result["private_outputs"] = {"partitions": len(outputs), "row_count": sum(o["rows"] for o in outputs), "bytes": sum(o["bytes"] for o in outputs),
                                     "layout": "processed/<table>/stage=state_fold/key=<output key>/game_id=<id>/pass=pbp_only/part-0.parquet",
                                     "tables": sorted({o["table"] for o in outputs})}
    result["timing"] = timing_block(per)
    return games, result


VOLATILE = ("timing", "private_outputs")


def comparable(result: dict) -> dict:
    return json.loads(json.dumps({k: v for k, v in result.items() if k not in VOLATILE}, sort_keys=True))


# ------------------------------------------------------------------------------------- reading breaks (private)
ABBR = {"JumpShot": "J", "LayUpShot": "L", "DunkShot": "D", "TipShot": "Tip", "MadeFreeThrow": "FT", "Offensive Rebound": "OR",
        "Defensive Rebound": "DR", "Dead Ball Rebound": "DBR", "Lost Ball Turnover": "TO", "Steal": "STL", "Block Shot": "BLK",
        "PersonalFoul": "PF", "Technical Foul": "TF", "Substitution": "SUB", "OfficialTVTimeOut": "TVTO", "ShortTimeOut": "TO30",
        "RegularTimeOut": "TO60", "Jumpball": "JB", "End Period": "ENDP", "End Game": "ENDG"}


def _ctx(r, mark=False) -> str:
    text = r.get("playText") or ""
    for p in r.get("participants") or []:
        if p.get("name"):
            text = text.replace(p["name"], "X")
    for label in (r.get("team"), r.get("opponent")):
        if label:
            text = text.replace(str(label), "TEAM")
    made = "+" if r.get("scoringPlay") else ""
    who = "t" if not r.get("participants") else ""
    floor = Counter(p["team"] for p in r.get("onFloor") or [])
    s = (f"{ABBR.get(r['playType'], r['playType'])}{made}/{row_side(r)[0]}{who} p{r['period']} {r['secondsRemaining']}s "
         f"{r.get('homeScore')}-{r.get('awayScore')} fl{floor.get(HOME, 0)}/{floor.get(AWAY, 0)} [{text[:48]}]")
    return (">>> " if mark else "    ") + s


def review_breaks(n: int, around: int = 4) -> Path:
    """Private text file: up to n instances of every break kind, spread over the games, each with the rows around it
    in ORD-03 order. Player names are replaced by X and team labels by TEAM. A person reads it and fills team_neutral.break_classes."""
    games = D.discover_games()
    inst = defaultdict(list)
    floor = D.P("gate_min_minority_side_share")
    for g in games:
        if game_record(g) is None:
            continue
        f = fold_game(neutral_game(game_record(g)), g.load_plays())
        if f.adapter["minority_side_share"] < floor:
            continue                    # a game with one side on every row stops at step 2 of the gate; its breaks follow from that
        for kind, idxs in f.where.items():
            for i in idxs:
                inst[kind].append((g.code, i, f))
    lines = []
    for kind in sorted(inst, key=lambda k: -len(inst[k])):
        rows = inst[kind]
        step = max(1, len(rows) // n)
        pick = rows[::step][:n]
        lines.append(f"\n=== {kind} | {len(rows)} instances in {len({c for c, _, _ in rows})} games | {len(pick)} shown")
        for code, i, f in pick:
            lines.append(f"--- {code} row {i}")
            if i is None:
                continue
            for j in range(max(0, i - around), min(len(f.plays), i + around + 1)):
                lines.append(_ctx(f.plays[j], j == i))
    path = scratch() / "breaks_review.txt"
    D.atomic_write(path, ("\n".join(lines) + "\n").encode("utf-8"))
    return path


# --------------------------------------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--review-breaks", action="store_true")
    ap.add_argument("--n", type=int, default=None, help="instances per break kind for --review-breaks (default: the pack's break_review_sample_n)")
    a = ap.parse_args(argv)
    if a.review_breaks:
        harness()
        p = review_breaks(a.n or D.P("break_review_sample_n"))
        print(f"written (private): {str(p).replace(str(Path.home()), '~')}")
        return 0
    if a.run:
        games, result = run_all(write=True)
        path = D.write_public_result(RESULT_NAME, result, forbidden=games.forbidden_strings())
        t = result["totals"]
        print(f"games {result['games_held']}  pbp rows {t['inputs']['pbp_rows']}  transitions {t['inputs']['transitions']}  segments {t['inputs']['segments']}")
        print("machine gate", t["machine_gate"])
        print("repeatable", t["repeatable"])
        print("game facts", t["game_facts"])
        print("mirror", {k: v for k, v in result["mirror"].items() if k != "all_games"})
        print("focus views", result["focus_views"])
        print("gate", result["gate"]["by_pbp_status"], result["gate"]["by_lineup_status"])
        print("breaks", result["breaks"]["total"], result["breaks"]["by_class"], "unclassified kinds", result["breaks"]["unclassified_kinds"])
        print("neutral site", result["neutral_site"])
        print(f"written: {path.relative_to(D.REPO)}")
        return 0
    if a.check:
        path = D.RESULTS_DIR / f"{RESULT_NAME}.json"
        if not path.exists():
            print(f"{path.relative_to(D.REPO)} does not exist; run --run first")
            return 1
        games, result = run_all(write=False)
        D.assert_public_safe(result, games.forbidden_strings())
        old = comparable(json.loads(path.read_text(encoding="utf-8")))
        new = comparable(result)
        if old != new:
            keys = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
            print(f"results differ from a fresh run in: {', '.join(keys)}")
            return 1
        print(f"{path.relative_to(D.REPO)} equals a fresh run ({result['games_held']} games)")
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
