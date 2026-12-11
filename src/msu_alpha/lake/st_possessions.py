"""Stage possessions_chances: state_transitions -> possessions and chances (lineage class range).

The stage reads a declared slice: the transitions that move the ball or the score, in order, with the ordinal
dimensions reduced to a mark, and the last transition (it closes what is open). Rule X-17: a possession is counted
from every rise of possession_seq, never from a change of side. Rule X-4: numbers are ordinals next to the keys."""
from __future__ import annotations

from msu_alpha.lake import keys
from msu_alpha.lake.paths import PASS

SIDES = ("home", "away")
POSS_DIMS = ("possession_team", "score_home", "score_away")
POSS_MARKS = ("possession_seq", "chance_seq")


def walk_order(transitions: list) -> list:
    return sorted(transitions, key=lambda t: (t["period"], -t["game_clock_ds"], t["order_index"]))


def poss_slice(transitions: list) -> list:
    T = walk_order(transitions)
    out = []
    for n, t in enumerate(T):
        ch = {d: v for d, v in t["changes"].items() if d in POSS_DIMS}
        ch.update({d: True for d in POSS_MARKS if d in t["changes"]})
        if ch or n == len(T) - 1:
            out.append([t["transition_id"], t["period"], t["game_clock_ds"], ch])
    return out


def derive_possessions(game_id: str, sl: list) -> tuple:
    """The slice -> (possessions, chances). A possession opens where possession_seq is raised with a side in
    possession and closes at the next opening or where possession falls to none; a chance opens where chance_seq is
    raised. The score change a transition carries belongs to what was open before it."""
    poss, chances = [], []
    cur = chn = None
    team, sh, sa = "none", 0, 0
    for tid, period, gc, ch in sl:
        nh, na = ch.get("score_home", sh), ch.get("score_away", sa)
        dh, da, sh, sa = nh - sh, na - sa, nh, na
        team = ch.get("possession_team", team)
        if cur is not None:
            cur["points_home"] += dh
            cur["points_away"] += da
        elif dh or da:
            poss.append({"game_id": game_id, "pass": PASS,
                         "possession_key": keys.det_id("po", game_id, PASS, tid, "no possession open"),
                         "possession_id": None, "side": "none", "start_transition_id": tid, "end_transition_id": tid,
                         "period": period, "from_gc_ds": gc, "to_gc_ds": gc, "score_home_start": sh - dh,
                         "score_away_start": sa - da, "points_home": dh, "points_away": da, "n_chances": 0})
        if chn is not None:
            chn["points_home"] += dh
            chn["points_away"] += da
        opens = "possession_seq" in ch and team in SIDES
        closes = cur is not None and (opens or team == "none")
        if chn is not None and ("chance_seq" in ch or closes):
            chn.update(end_transition_id=tid, to_gc_ds=gc if period == chn["period"] else 0)
            chn = None
        if closes:
            cur.update(end_transition_id=tid, to_gc_ds=gc if period == cur["period"] else 0)
            cur = None
        if opens:
            cur = {"game_id": game_id, "pass": PASS, "possession_key": keys.possession_key(game_id, PASS, tid),
                   "possession_id": 1 + sum(1 for p in poss if p["side"] in SIDES), "side": team,
                   "start_transition_id": tid, "end_transition_id": None, "period": period, "from_gc_ds": gc,
                   "to_gc_ds": gc, "score_home_start": sh, "score_away_start": sa, "points_home": 0, "points_away": 0,
                   "n_chances": 0}
            poss.append(cur)
        if "chance_seq" in ch:
            chn = {"game_id": game_id, "pass": PASS, "chance_key": keys.chance_key(game_id, PASS, tid),
                   "chance_id": len(chances) + 1, "possession_key": cur["possession_key"] if cur else None,
                   "side": team if cur else "none", "start_transition_id": tid, "end_transition_id": None,
                   "period": period, "from_gc_ds": gc, "to_gc_ds": gc, "points_home": 0, "points_away": 0}
            chances.append(chn)
            if cur is not None:
                cur["n_chances"] += 1
    if sl:
        tid, period, gc, _ = sl[-1]
        for open_ in (cur, chn):
            if open_ is not None:
                open_.update(end_transition_id=tid, to_gc_ds=gc if period == open_["period"] else 0)
    return poss, chances


def inputs(ctx):
    return [("state_transitions", keys.content_hash(poss_slice(ctx.rows["state_transitions"])), ctx.src("state_transitions")),
            ("games", keys.content_hash({"game_id": ctx.game["game_id"]}), ctx.src("games"))]


def run(ctx):
    poss, chances = derive_possessions(ctx.game["game_id"], poss_slice(ctx.rows["state_transitions"]))
    return {"possessions": poss, "chances": chances}, {"possessions": len(poss), "chances": len(chances)}
