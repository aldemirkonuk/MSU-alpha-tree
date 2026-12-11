"""Identity anchors: every row of the play-by-play that names a player doing something at a clock reading.

An anchor says: this player, this act, about this moment, at this place if the row gives one. A vision track at
that place and moment is that player with a high prior; it is never a lock by itself (config/identity_pack.yaml:
the feed is a prior and a veto, never a creator).

Strength
  strong  the place is known: a try with a feed location, a free throw (the line of the attacked basket), the
          opening tip (centre circle), a block of a located try (within reach of it)
  medium  the player is on the court and the moment is known, the place is not: rebound, steal, turnover, foul,
          assist, a try without a location
  weak    the player may not be on the court, or the moment is loose: a substitution row (he is at the sideline
          some time during the stop), a technical foul (may be a player on the bench)

Moment. A row carries a whole clock second keyed by the scorer. For an act of live play the anchor gives the span
of video time around the moment the game clock shows that reading: `before_s` earlier to `after_s` later (95 %,
measured on made field goals; params.py). For an act during a stop (free throw, substitution) the anchor names the
stop: the act lies in the video time during which the clock stands at that reading.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from msu_alpha.reason import court as court_mod
from msu_alpha.reason.windows import FG_TYPES, elapsed_s

SIDES = ("home", "away")
KINDS = ("field_goal_made", "field_goal_missed", "assist", "rebound_offensive", "rebound_defensive", "steal",
         "block", "turnover", "foul", "technical_foul", "free_throw_made", "free_throw_missed", "sub_in", "sub_out",
         "jump_ball")
ON_COURT_KINDS = frozenset(KINDS) - {"technical_foul", "sub_in", "sub_out"}
BLOCK_REACH_M = 2.0              # assumed: the blocker is within this distance of the place of the blocked try


@dataclass(frozen=True)
class Anchor:
    row: int                     # index into the engine's rows
    event_id: str                # the lake's id of the row
    player: str
    side: str
    kind: str
    period: int
    clock_s: int
    elapsed_s: float             # game-clock seconds played at the row's reading
    t_lo: float                  # the act lies between these two, in elapsed seconds (95 %; see module text)
    t_hi: float
    window: int | None           # the live window it lies in (an act that stops play: the window it ended)
    stop: int | None             # the stop it lies in (free throws, substitutions, the act that stopped play)
    strength: str
    place: court_mod.Place | None = None
    points: int = 0              # points it scored
    detail: dict = field(default_factory=dict)

    @property
    def during_stop(self) -> bool:
        return self.kind in ("free_throw_made", "free_throw_missed", "sub_in", "sub_out", "technical_foul")


def _attempt_value(row: dict, info: dict) -> int:
    """2 or 3: what the try was worth."""
    if info.get("range") == "three_pointer" or "three point" in (row.get("text") or "").lower():
        return 3
    return 3 if row.get("scoring") and int(row.get("score_value") or 0) == 3 else 2


def build(rows: list, place: list, dead: list, source_by_id: dict, sides: dict, params, half_s: int = 1200,
          extra_s: int = 300) -> list:
    """Fold rows (walk order) -> anchors in game order. source_by_id: play id -> source row (for the try's
    location and the assist). sides: player id -> side (for rows without a side: the opening tip)."""
    ends = court_mod.attacked_ends(list(source_by_id.values()))
    before, after = params["act_before_row_s"], params["act_after_row_s"]
    ft_y = params["free_throw_line_y_m"]
    out = []
    last_try = {}                                  # (period, clock, side) -> place of the last try at that reading

    def add(i, r, player, side, kind, strength, where=None, points=0, **detail):
        kind_stop = kind in ("free_throw_made", "free_throw_missed", "sub_in", "sub_out", "technical_foul")
        e = elapsed_s(r["period"], r["clock_s"], half_s, extra_s)
        wh, k = place[i]
        if wh == "stop":
            window, stop = (k - 1 if k > 0 else None), k
        else:
            window, stop = k, None
        if kind_stop and stop is not None:
            lo = hi = dead[stop].elapsed_s
        else:
            lo, hi = e - before, e + after
        out.append(Anchor(i, r["id"], str(player), side, kind, r["period"], r["clock_s"], e, lo, hi, window, stop,
                          strength, where, points, detail))

    for i, r in enumerate(rows):
        pt, side = r["ptype"], r["side"]
        ids = [str(p["id"]) for p in r["participants"] if "id" in p]
        if not ids:
            continue
        src = source_by_id.get(r["play_id"]) or {}
        info = src.get("shotInfo") or {}
        if pt == "Jumpball":
            if r["period"] == 1 and sides.get(ids[0]) in SIDES:
                add(i, r, ids[0], sides[ids[0]], "jump_ball", "strong", court_mod.centre_place())
            continue
        if side not in SIDES:
            continue
        if pt in FG_TYPES:
            shooter = str((info.get("shooter") or {}).get("id") or ids[0])
            where = court_mod.shot_place(info.get("location"))
            made = bool(r["scoring"])
            value = _attempt_value(r, info)
            last_try[(r["period"], r["clock_s"], side)] = where
            add(i, r, shooter, side, "field_goal_made" if made else "field_goal_missed",
                "strong" if where else "medium", where, int(r["score_value"] or value) if made else 0,
                value=value, shot_type=pt, range=info.get("range"))
            helper = (info.get("assistedBy") or {}).get("id")
            if helper is None and made and len(ids) > 1:
                helper = ids[1]
            if helper is not None and made:
                add(i, r, helper, side, "assist", "medium")
        elif pt == "MadeFreeThrow":
            end = (ends.get((side, r["period"])) or {}).get("end")
            where = court_mod.free_throw_place(end, ft_y) if end else None
            made = bool(r["scoring"])
            add(i, r, ids[0], side, "free_throw_made" if made else "free_throw_missed", "strong" if where else "medium",
                where, 1 if made else 0)
        elif pt in ("Offensive Rebound", "Defensive Rebound"):
            add(i, r, ids[0], side, "rebound_offensive" if pt.startswith("Off") else "rebound_defensive", "medium")
        elif pt == "Steal":
            add(i, r, ids[0], side, "steal", "medium")
        elif pt == "Block Shot":
            other = "away" if side == "home" else "home"
            near = last_try.get((r["period"], r["clock_s"], other))
            where = None
            if near is not None:
                where = court_mod.Place(near.x_m, near.y_m, near.rim_x_m, near.rim_y_m, near.end, "near_blocked_try",
                                        BLOCK_REACH_M)
            add(i, r, ids[0], side, "block", "strong" if where else "medium", where)
        elif pt == "Lost Ball Turnover":
            add(i, r, ids[0], side, "turnover", "medium")
        elif pt == "PersonalFoul":
            add(i, r, ids[0], side, "foul", "medium")
        elif pt == "Technical Foul":
            add(i, r, ids[0], side, "technical_foul", "weak")
        elif pt == "Substitution":
            kind = "sub_in" if "subbing in" in r["text"] else "sub_out" if "subbing out" in r["text"] else None
            if kind:
                add(i, r, ids[0], side, kind, "weak")
    return out


def tally(anchors: list, rows: list) -> dict:
    """Counts per player and per team from the anchors, plus the team-only rows (a rebound or turnover credited to
    the team). -> {"players": {(side, player): counts}, "teams": {side: counts}}."""
    keys = ("points", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "reb", "ast", "stl", "blk", "tov",
            "pf", "tf")
    players, teams = {}, {s: dict.fromkeys(keys + ("team_reb", "team_tov", "dead_ball_reb"), 0) for s in SIDES}

    def bump(side, player, **kv):
        c = players.setdefault((side, player), dict.fromkeys(keys, 0))
        for k, v in kv.items():
            c[k] += v
            teams[side][k] += v

    for a in anchors:
        k = a.kind
        if k in ("field_goal_made", "field_goal_missed"):
            made, three = int(k.endswith("made")), int(a.detail.get("value") == 3)
            bump(a.side, a.player, points=a.points, fgm=made, fga=1, fg3m=made * three, fg3a=three)
        elif k in ("free_throw_made", "free_throw_missed"):
            bump(a.side, a.player, points=a.points, ftm=int(k.endswith("made")), fta=1)
        elif k == "rebound_offensive":
            bump(a.side, a.player, oreb=1, reb=1)
        elif k == "rebound_defensive":
            bump(a.side, a.player, dreb=1, reb=1)
        elif k == "assist":
            bump(a.side, a.player, ast=1)
        elif k == "steal":
            bump(a.side, a.player, stl=1)
        elif k == "block":
            bump(a.side, a.player, blk=1)
        elif k == "turnover":
            bump(a.side, a.player, tov=1)
        elif k == "foul":
            bump(a.side, a.player, pf=1)
        elif k == "technical_foul":
            bump(a.side, a.player, tf=1)
    for r in rows:
        if r["side"] not in SIDES or r["participants"]:
            continue
        if r["ptype"] in ("Offensive Rebound", "Defensive Rebound"):
            teams[r["side"]]["team_reb"] += 1
            teams[r["side"]]["oreb" if r["ptype"].startswith("Off") else "dreb"] += 1
            teams[r["side"]]["reb"] += 1
        elif r["ptype"] == "Dead Ball Rebound":
            teams[r["side"]]["dead_ball_reb"] += 1
        elif r["ptype"] == "Lost Ball Turnover":
            teams[r["side"]]["team_tov"] += 1
            teams[r["side"]]["tov"] += 1
        elif r["ptype"] == "Technical Foul":
            teams[r["side"]]["tf"] += 1
    return {"players": players, "teams": teams}
