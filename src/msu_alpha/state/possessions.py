"""Possessions and chances of a fold, and the possession balance (config/data_platform.yaml, ALG-TN-5 step 6).

Neutral rows only: a possession belongs to a side (home, away), never to a team. Points are kept per side, so the
points of all possessions of a game add up to the final score.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from msu_alpha.lake import keys

SIDES = ("home", "away")
POS01 = "POS-01 points scored while no possession is open"
POS02 = "POS-02 two possessions in a row for one side inside a period"


def period_group(period: int) -> int:
    """1 = the first half. 2 = the second half with every extra period (the possession rule of the gate)."""
    return 1 if period == 1 else 2


def possessions(game_id: str, pass_: str, transitions: list, snapshots: list) -> list:
    """One neutral row per possession: the side with the ball and the points of each side while it was open.

    A possession opens at the transition that raises possession_seq with a side in possession. It closes at the
    next such transition, or where possession_team falls to none (period end). The score change a transition
    carries belongs to the possession that was open before it: a made basket closes its own possession. Points
    scored while no possession is open get a row of their own with side none (break POS-01)."""
    out, cur = [], None
    sh = sa = 0
    for t, snap in zip(transitions, snapshots):
        ch = t["changes"]
        dh, da = snap.get("score_home", 0) - sh, snap.get("score_away", 0) - sa
        sh, sa = snap.get("score_home", 0), snap.get("score_away", 0)
        if cur is not None:
            cur["points_home"] += dh
            cur["points_away"] += da
        elif dh or da:
            out.append({"game_id": game_id, "pass": pass_, "possession_key": None, "possession_id": None,
                        "side": "none", "opened_by_transition_id": t["transition_id"], "period": t["period"],
                        "from_gc_ds": t["game_clock_ds"], "to_gc_ds": t["game_clock_ds"],
                        "score_home_start": sh - dh, "score_away_start": sa - da, "points_home": dh, "points_away": da})
        opens = "possession_seq" in ch and snap.get("possession_team") in SIDES
        if cur is not None and (opens or snap.get("possession_team") == "none"):
            cur["to_gc_ds"] = t["game_clock_ds"] if t["period"] == cur["period"] else 0
            cur = None
        if opens:
            cur = {"game_id": game_id, "pass": pass_,
                   "possession_key": keys.possession_key(game_id, pass_, t["transition_id"]),
                   "possession_id": snap["possession_seq"], "side": snap["possession_team"],
                   "opened_by_transition_id": t["transition_id"], "period": t["period"],
                   "from_gc_ds": t["game_clock_ds"], "to_gc_ds": t["game_clock_ds"],
                   "score_home_start": sh, "score_away_start": sa, "points_home": 0, "points_away": 0}
            out.append(cur)
    if cur is not None:
        cur["to_gc_ds"] = transitions[-1]["game_clock_ds"] if transitions[-1]["period"] == cur["period"] else 0
    return out


def chances(game_id: str, pass_: str, transitions: list, snapshots: list) -> list:
    """One neutral row per chance: a stretch of one possession between two rises of chance_seq (a new possession,
    an offensive rebound, a defensive foul without free throws, a ball out of bounds off the defence after a try).
    A chance closes where the next one opens or where possession_team falls to none."""
    out, cur = [], None
    for t, snap in zip(transitions, snapshots):
        opens = "chance_seq" in t["changes"] and snap.get("possession_team") in SIDES
        if cur is not None and (opens or snap.get("possession_team") == "none"):
            cur["to_gc_ds"] = t["game_clock_ds"] if t["period"] == cur["period"] else 0
            cur = None
        if opens:
            cur = {"game_id": game_id, "pass": pass_, "chance_key": keys.chance_key(game_id, pass_, t["transition_id"]),
                   "chance_id": snap["chance_seq"], "possession_id": snap.get("possession_seq"),
                   "side": snap["possession_team"], "opened_by_transition_id": t["transition_id"],
                   "period": t["period"], "from_gc_ds": t["game_clock_ds"], "to_gc_ds": t["game_clock_ds"]}
            out.append(cur)
    if cur is not None:
        cur["to_gc_ds"] = transitions[-1]["game_clock_ds"] if transitions[-1]["period"] == cur["period"] else 0
    return out


def possession_balance(poss: list) -> dict:
    """Possessions of each side per period and per period group, as the absolute difference between the sides."""
    per, grp = defaultdict(Counter), defaultdict(Counter)
    for p in poss:
        if p["side"] in SIDES:
            per[p["period"]][p["side"]] += 1
            grp[period_group(p["period"])][p["side"]] += 1
    return {"per_period": {k: abs(c["home"] - c["away"]) for k, c in sorted(per.items())},
            "per_group": {k: abs(c["home"] - c["away"]) for k, c in sorted(grp.items())},
            "count": {k: (c["home"], c["away"]) for k, c in sorted(per.items())}}


def possession_breaks(poss: list) -> list:
    """The two possession checks the walk does not make. -> [(break kind, opened_by_transition_id)]."""
    out, prev = [], None
    for p in poss:
        if p["side"] not in SIDES:
            out.append((POS01, p["opened_by_transition_id"]))
            continue
        if prev is not None and prev["period"] == p["period"] and prev["side"] == p["side"]:
            out.append((POS02, p["opened_by_transition_id"]))
        prev = p
    return out
