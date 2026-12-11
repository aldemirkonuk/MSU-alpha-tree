"""Source rows to neutral rows (config/data_platform.yaml, ALG-TN-2 and the input side of ALG-TN-4).

The fold reads neutral rows only. A neutral row holds no team name and no team id: its side comes from the home
flag of the source row, and an on-floor entry gets its side from the label map of the same pull, never from a
name in the game record and never by default.

Row order. The source returns the rows of one clock reading in another order on every call. `canonical` puts the
rows in one order that does not depend on the order received: period, game clock, then the source's own play id.
The ordering rule of the state machine (ORD-03, src/msu_alpha/state/typer.py) runs after it, so its last key,
"source order", is the play id. `as_given` keeps the rows as received; it exists to compare with the reference
fold of the build freeze, which reads the file order.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from msu_alpha.lake import keys

SOURCE = "cbbd"
SIDES = ("home", "away")
ROW_ORDERS = ("canonical", "as_given")
# Every other play type is credited to a team (N-MD-36).
NO_SIDE_TYPES = ("OfficialTVTimeOut", "End Period", "End Game", "Jumpball")
REGULATION_PERIODS = 2


def other(side: str) -> str:
    return {"home": "away", "away": "home"}.get(side, "none")


def source_side(row) -> str:
    """Side of a source row: home when its home flag is true, away when false, none when null (ALG-TN-2 step 1)."""
    v = row.get("isHomeTeam")
    return "home" if v is True else "away" if v is False else "none"


def neutral_game(record: dict, home_away_source: str = "cbbd_listing") -> dict:
    """The stored game row the fold may read: ids, the two scores, the site flag. No team name is taken over."""
    return {"game_id": str(record["sourceId"]), "home_team_id": record.get("homeTeamId"),
            "away_team_id": record.get("awayTeamId"), "home_score": record["homePoints"],
            "away_score": record["awayPoints"], "neutral_site": bool(record.get("neutralSite")),
            "home_away_source": home_away_source}


def label_map(plays):
    """{team label -> side} from the rows of this pull that carry a label and a home flag. -> (map, ambiguous).
    A label seen with both flags makes the whole map invalid: the map is returned empty."""
    seen = defaultdict(set)
    for r in plays:
        if r.get("isHomeTeam") is not None and r.get("team") is not None:
            seen[r["team"]].add(source_side(r))
    ambiguous = sorted(str(k) for k, v in seen.items() if len(v) > 1)
    return ({} if ambiguous else {k: next(iter(v)) for k, v in seen.items()}), ambiguous


def play_id_key(play_id) -> tuple:
    """Sort key of a source play id: numbers by value, anything else after them by its text."""
    s = str(play_id)
    return (0, int(s), "") if s.isdigit() else (1, 0, s)


def canonical_key(row) -> tuple:
    """Period, game clock running down, then the source's own play id."""
    return (row["period"], -row["secondsRemaining"], play_id_key(row["sourceId"]))


def order_rows(plays: list, row_order: str = "canonical") -> tuple:
    """-> (rows in the order the fold reads them, rows the canonical sort moved to another clock reading)."""
    if row_order not in ROW_ORDERS:
        raise ValueError(f"row_order must be one of {ROW_ORDERS}: {row_order!r}")
    if row_order == "as_given":
        return list(plays), 0
    ids = [str(r["sourceId"]) for r in plays]
    if len(set(ids)) == len(ids):
        out = sorted(plays, key=canonical_key)
    else:                                   # two rows with one play id: their content decides, so the order still
        out = sorted(plays, key=lambda r: (canonical_key(r), keys.canonical_json(r)))    # does not depend on the input
    instants_in = [(r["period"], r["secondsRemaining"]) for r in plays]
    instants_out = [(r["period"], r["secondsRemaining"]) for r in out]
    return out, sum(1 for a, b in zip(instants_in, instants_out) if a != b)


def neutral_row(row: dict, game_id: str, lmap: dict) -> tuple:
    """One source row as the fold reads it. -> (neutral row, on-floor entries left out)."""
    floor, miss = [], 0
    for p in row.get("onFloor") or []:
        side = lmap.get(p.get("team"))
        if side is None:
            miss += 1                       # LIN-01: no default side exists; the player is left out of both lineups
            continue
        floor.append({"id": p["id"], "side": side})
    out = {
        "id": keys.event_id(game_id, SOURCE, row["sourceId"]),
        "play_id": row["sourceId"],
        "period": row["period"],
        "clock_s": row["secondsRemaining"],
        "ptype": row["playType"],
        "side": source_side(row),
        "text": row.get("playText") or "",
        "home_score": row.get("homeScore"),
        "away_score": row.get("awayScore"),
        "scoring": row["scoringPlay"],
        "score_value": row.get("scoreValue"),
        "participants": [({"id": p["id"]} if "id" in p else {}) for p in row.get("participants") or []],
        "floor": floor,
    }
    return out, miss


def adapt(plays: list, game_id: str, row_order: str = "canonical") -> tuple:
    """Source rows -> (neutral rows, facts). No default side exists here: an on-floor entry is placed by a map
    hit or not at all. The facts are the adapter's part of the game gate (sides, labels, unknown entries)."""
    lmap, ambiguous = label_map(plays)
    ordered, moved = order_rows(plays, row_order)
    out, placed, unknown, unknown_rows, no_side = [], 0, 0, 0, 0
    sides = Counter()
    for r in ordered:
        row, miss = neutral_row(r, game_id, lmap)
        placed += len(row["floor"])
        unknown += miss
        unknown_rows += bool(miss)
        sides[row["side"]] += 1
        no_side += row["side"] == "none" and row["ptype"] not in NO_SIDE_TYPES
        out.append(row)
    with_side = sides["home"] + sides["away"]
    facts = {"label_map_valid": not ambiguous, "labels": len(lmap), "ambiguous_labels": len(ambiguous),
             "floor_entries": placed + unknown, "floor_placed_by_map": placed, "floor_placed_by_default": 0,
             "unknown_floor_labels": unknown, "rows_with_unknown_floor_label": unknown_rows,
             "side_rows_home": sides["home"], "side_rows_away": sides["away"], "side_rows_none": sides["none"],
             "side_credited_rows": sum(1 for r in out if r["ptype"] not in NO_SIDE_TYPES),
             "side_credited_rows_without_a_side": no_side,
             "minority_side_share": (min(sides["home"], sides["away"]) / with_side) if with_side else 0.0,
             "row_order": row_order, "rows_moved_to_another_instant": moved,
             "duplicate_play_ids": len(out) - len({r["id"] for r in out})}
    return out, facts


def has_ft_numbers(rows) -> bool:
    """True when at least one free-throw row of the pull says 'k of n'."""
    from msu_alpha.state.typer import ft_k_of_n
    return any(ft_k_of_n(r["text"]) for r in rows if r["ptype"] == "MadeFreeThrow")


def coverage(rows: list, half_length_s: int, extra_period_length_s: int) -> dict:
    """The stretches of game clock that hold no row (ALG-TN-4 step 3). Every period from 1 to the last one seen,
    and at least the two halves, must be there. In each the clock runs from the full period length down to 0: the
    gap before the first row, between two rows next to each other on the clock, and after the last row are
    measured. A period without a row is one gap of its whole length."""
    by = defaultdict(list)
    for r in rows:
        by[r["period"]].append(r["clock_s"])
    last = max(max(by, default=0), REGULATION_PERIODS)
    missing, gap = 0, 0
    for p in range(1, last + 1):
        full = half_length_s if p <= REGULATION_PERIODS else extra_period_length_s
        if p not in by:
            missing, gap = missing + 1, max(gap, full)
            continue
        s = sorted(by[p], reverse=True)
        gap = max(gap, full - s[0], s[-1], *(a - b for a, b in zip(s, s[1:])))
    return {"periods_missing": missing, "clock_gap_max_s": gap}


def credited_points(rows: list) -> dict:
    """Points by the side of the row that scored them (ALG-TN-4 step 5): per period the score values of the scoring
    rows of each side, against the rise of that side's running score over the period (the largest score a row of
    the period shows). The running score lags a row behind in the pull, so the check is per period, not per row."""
    cred, top = defaultdict(lambda: {"home": 0, "away": 0}), {}
    for r in rows:
        p = r["period"]
        if r["scoring"] and r["side"] in SIDES:
            cred[p][r["side"]] += int(r["score_value"] or 0)
        elif r["scoring"]:
            cred.setdefault(p, {"home": 0, "away": 0})      # a scoring row without a side: credited to nobody
        if r["home_score"] is not None and r["away_score"] is not None:
            t = top.get(p, (0, 0))
            top[p] = (max(t[0], int(r["home_score"])), max(t[1], int(r["away_score"])))
    prev, differ = (0, 0), 0
    for p in sorted(set(cred) | set(top)):
        t = top.get(p, prev)
        t = (max(t[0], prev[0]), max(t[1], prev[1]))
        differ += (cred[p]["home"], cred[p]["away"]) != (t[0] - prev[0], t[1] - prev[1])
        prev = t
    return {"points_credited_home": sum(c["home"] for c in cred.values()),
            "points_credited_away": sum(c["away"] for c in cred.values()), "periods_credit_differs": differ}
