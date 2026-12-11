"""Team-keyed and focus views of the neutral state (config/data_platform.yaml, ALG-TN-5).

The stored state knows two sides, home and away. A team id meets a side in one place only: the game row. "Focus"
is a parameter of a view, never a stored value and never a default: a call without a team is refused, and a team
that does not play gets no rows.
"""
from __future__ import annotations

from msu_alpha.state.adapter import SIDES, other
from msu_alpha.state.gate import passes_gate

MIRRORED_FOCUS_COLUMNS = ("side_focus", "site_focus")       # facts of the listing: they follow it, all else does not


def v_team_game(game: dict) -> list:
    """Two rows per game: each team with its side, its site and the other team."""
    rows = []
    for side in SIDES:
        o = other(side)
        rows.append({"game_id": game["game_id"], "team_id": game[f"{side}_team_id"], "side": side,
                     "site": "neutral" if game["neutral_site"] else side, "opp_team_id": game[f"{o}_team_id"],
                     "points": game[f"{side}_score"], "opp_points": game[f"{o}_score"]})
    return rows


def focus_game(game: dict, focus_team_id) -> list:
    """The game seen from one team: one row, or none when the team does not play. No default focus exists."""
    if focus_team_id is None:
        raise ValueError("focus_team_id is required (DD-TN-2: no default focus anywhere)")
    return [{"game_id": r["game_id"], "focus_team_id": r["team_id"], "other_team_id": r["opp_team_id"],
             "side_focus": r["side"], "site_focus": r["site"], "score_focus": r["points"],
             "score_other": r["opp_points"], "margin_focus": r["points"] - r["opp_points"],
             "win_focus": r["points"] > r["opp_points"]}
            for r in v_team_game(game) if r["team_id"] == focus_team_id]


def _ball(side, side_focus) -> str:
    return "none" if side not in SIDES else "focus" if side == side_focus else "other"


def _side_focus(game: dict, focus_team_id, gate_row):
    fg = focus_game(game, focus_team_id)
    if not fg or (gate_row is not None and not passes_gate(gate_row)):
        return None
    return fg[0]["side_focus"]


def focus_possession(game: dict, poss: list, focus_team_id, gate_row: dict | None = None) -> list:
    """Possessions seen from one team. gate_row: the game's gate result. With it, a game that failed the gate
    gives no rows (a focus view is a product); without it the view is built on any fold (the mirror test)."""
    sf = _side_focus(game, focus_team_id, gate_row)
    if sf is None:
        return []
    so = other(sf)
    return [{"game_id": p["game_id"], "possession_key": p["possession_key"], "possession_id": p["possession_id"],
             "ball_focus": _ball(p["side"], sf),
             "points": p[f"points_{p['side']}"] if p["side"] in SIDES else p["points_home"] + p["points_away"],
             "margin_start_focus": p[f"score_{sf}_start"] - p[f"score_{so}_start"],
             "duration_s": (p["from_gc_ds"] - p["to_gc_ds"]) / 10} for p in poss]


def focus_second(game: dict, inst: list, focus_team_id, gate_row: dict | None = None) -> list:
    """The state by clock reading (fold.instants) seen from one team."""
    sf = _side_focus(game, focus_team_id, gate_row)
    if sf is None:
        return []
    so = other(sf)
    return [{"game_id": r["game_id"], "period": r["period"], "game_clock_s": r["game_clock_s"],
             "score_focus": r[f"score_{sf}"], "score_other": r[f"score_{so}"],
             "margin_focus": r[f"score_{sf}"] - r[f"score_{so}"], "ball_focus": _ball(r["possession_team"], sf),
             "team_fouls_focus": r[f"team_fouls_{sf}"], "team_fouls_other": r[f"team_fouls_{so}"],
             "timeouts_left_focus": r[f"timeouts_left_{sf}"], "timeouts_left_other": r[f"timeouts_left_{so}"]}
            for r in inst]


def swap_focus_other(rows: list) -> list:
    """The same view seen from the other team: every *_focus / *_other pair exchanged, margins negated, the ball
    and the listing facts swapped."""
    swap = {"home": "away", "away": "home"}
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
            elif k in MIRRORED_FOCUS_COLUMNS:
                r2[k] = swap.get(v, v)
            elif k == "win_focus":
                r2[k] = (not v) if r.get("margin_focus") else v
            else:
                r2[k] = v
        out.append(r2)
    return out
