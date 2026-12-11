"""Served values against what they can be checked with (slice E3).

1. second(session)        every served value against a second computation: pandas and plain Python over the bound
                          Parquet files, written from the registry's formula text, never through the SQL views.
2. published(session, inputs)   values the publisher shows in the held official files (the official box).
3. fold_vs_official(lake, games) the same call on the official box and on the fold alone; cause box_vs_pbp.
4. l4(session, l4)        the stored private L4 values, as multisets (they are kept without their keys).

A difference has one cause of CAUSES. binding_fault and unknown must be 0 (acceptance of the slice).
Nothing here chooses or fits anything: a caller hands the games (development or held out) and gets counts back.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from fractions import Fraction

from msu_alpha.lake import held
from msu_alpha.lake.bindings import GATE_PASS, GRAIN_KEYS, REACH, Compiler
from msu_alpha.lake.query import params

CAUSES = ("binding_fault", "unknown", "published_rounding", "formula_variant", "source_error", "box_vs_pbp")
SERVED_GRAINS = ("team_game", "player_game", "team_season", "player_season")
STATS = ("points", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf")
TEAM_EXTRA = ("fast_break_points", "points_in_paint", "points_off_turnovers", "tech_fouls", "flagrant_fouls")
_TEXT = {"game_id", "team_id", "opp_team_id", "player_id", "season", "side", "site", "tip", "box_source", "opp_box_source"}


# ------------------------------------------------------------------------------------------------ the frames
def frames(session) -> dict:
    """The bound partitions as pandas frames, read file by file (not through DuckDB)."""
    import pandas as pd

    def read(table):
        fs = session.files(table)
        return pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True) if fs else pd.DataFrame()

    return {t: read(t) for t in ("games", "game_gate_results", "events", "possessions", "team_game_pbp", "player_game_pbp",
                                 "team_box", "player_box", "team_box_x", "player_box_x", "games_x")}


def _entropy(xs, total=None):
    """-sum q log2 q over the positive shares q = x / total (total: the sum of xs when not given)."""
    xs = [float(x) for x in xs if x is not None and x > 0]
    tot = float(sum(xs)) if total is None else float(total)
    if tot <= 0 or not xs:
        return None
    return -sum((x / tot) * math.log2(x / tot) for x in xs)


def _won(a_num, a_den, b_num, b_den, lower_is_better=False):
    """1 / 0 / 0.5 for a factor compared as exact fractions; None when a denominator is 0 or missing."""
    try:
        if not a_den or not b_den:
            return None
        a, b = Fraction(a_num) / Fraction(a_den), Fraction(b_num) / Fraction(b_den)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if a == b:
        return 0.5
    return 1.0 if ((a < b) if lower_is_better else (a > b)) else 0.0


def player_rows(fr: dict):
    """One row per player and game: the official row when the box holds the player's team in that game, else the
    fold's row of a game that passed the gate (minutes only when the lineups passed too)."""
    import pandas as pd

    gate = fr["game_gate_results"]
    passed = set(gate.loc[gate.pbp_status.isin(GATE_PASS), "game_id"]) if not gate.empty else set()
    lineup_ok = set(gate.loc[gate.lineup_status == "ok", "game_id"]) if not gate.empty else set()
    off, fold = fr["player_box"], fr["player_game_pbp"]
    parts = []
    if not off.empty:
        o = off.copy()
        o["box_source"] = "official"
        o["minutes"] = o["minutes"].astype(float)
        if not fr["player_box_x"].empty:
            o = o.merge(fr["player_box_x"].drop(columns=["source"]), on=["game_id", "team_id", "player_id"], how="left")
        parts.append(o)
    if not fold.empty:
        have = set(zip(off.game_id, off.team_id)) if not off.empty else set()
        keep = [g in passed and (g, t) not in have for g, t in zip(fold.game_id, fold.team_id)]
        f = fold[keep].copy()
        f["box_source"] = "pbp_fold"
        f["minutes"] = [s / 60.0 if g in lineup_ok else None for s, g in zip(f.seconds_played, f.game_id)]
        parts.append(f)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def team_frame(fr: dict, players=None):
    """One row per team and game, built in Python: the official row when there is one, else the fold's row of a
    game that passed the gate; the other team's numbers beside it; the roster columns from the player rows."""
    import pandas as pd

    g, gate = fr["games"], fr["game_gate_results"]
    if g.empty:
        return pd.DataFrame()
    passed = set(gate.loc[gate.pbp_status.isin(GATE_PASS), "game_id"]) if not gate.empty else set()
    off = {(r.game_id, r.team_id): r for r in fr["team_box"].itertuples()} if not fr["team_box"].empty else {}
    offx = {(r.game_id, r.team_id): r for r in fr["team_box_x"].itertuples()} if not fr["team_box_x"].empty else {}
    fold = {(r.game_id, r.team_id): r for r in fr["team_game_pbp"].itertuples() if r.game_id in passed} if not fr["team_game_pbp"].empty else {}
    gx = {r.game_id: r for r in fr["games_x"].itertuples()} if not fr["games_x"].empty else {}
    ev = fr["events"]
    halves = Counter()
    if not ev.empty:
        for r in ev[ev.scoring_play.astype(bool) & ev.game_id.isin(passed)].itertuples():
            halves[(r.game_id, r.side, r.period)] += r.score_value
    scored = Counter()
    if not fr["possessions"].empty:
        for r in fr["possessions"].itertuples():
            if r.side in ("home", "away") and (r.points_home if r.side == "home" else r.points_away) > 0:
                scored[(r.game_id, r.side)] += 1
    roster = defaultdict(list)
    if players is not None and not players.empty:
        for r in players.itertuples():
            roster[(r.game_id, r.team_id)].append(r)
    rows = []
    for gm in g.itertuples():
        ot = gm.overtime_periods
        nominal = None if ot is None or pd.isna(ot) else 200 + 25 * int(ot)
        for side, other in (("home", "away"), ("away", "home")):
            tid, oid = getattr(gm, f"{side}_team_id"), getattr(gm, f"{other}_team_id")
            sc, osc = getattr(gm, f"{side}_score"), getattr(gm, f"{other}_score")
            rec = {"game_id": gm.game_id, "team_id": tid, "opp_team_id": oid, "season": gm.season, "side": side,
                   "site": "neutral" if gm.neutral_site else side, "tip": gm.tip_scheduled_utc, "win": int(sc > osc),
                   "loss": 1 - int(sc > osc), "overtime_periods": ot, "overtime_game": None if nominal is None else int(ot > 0),
                   "nominal_minutes": nominal, "attendance": getattr(gx.get(gm.game_id), "attendance", None)}
            for who, t in (("", tid), ("opp_", oid)):
                o, f = off.get((gm.game_id, t)), fold.get((gm.game_id, t))
                x = o if o is not None else f
                rec[who + "box_source"] = "official" if o is not None else "pbp_fold" if f is not None else None
                for c in STATS + ("team_tov", "largest_lead"):
                    rec[who + c] = None if x is None else getattr(x, c)
                rec[who + "game_minutes"] = None if x is None else float(o.game_minutes) if o is not None else f.game_seconds / 60.0
                rec[who + "poss_src"] = o.possessions_source if o is not None else None
                rec[who + "poss"] = f.possessions if f is not None else None
                ox = offx.get((gm.game_id, t))
                for c in TEAM_EXTRA[:3]:
                    rec[who + c] = getattr(ox, c) if ox is not None else None
                for c in TEAM_EXTRA[3:]:
                    rec[who + c] = getattr(o, c) if o is not None else None
            if rec["box_source"] is None or rec["opp_box_source"] is None:
                continue
            if rec["box_source"] != "official":            # the official columns of the other team are read only from an official row
                for c in TEAM_EXTRA:
                    rec[c] = rec["opp_" + c] = None
            rec["abs_margin"] = abs(rec["points"] - rec["opp_points"])
            ok = gm.game_id in passed
            rec["points_h1"] = halves[(gm.game_id, side, 1)] if ok else None
            rec["points_h2"] = halves[(gm.game_id, side, 2)] if ok else None
            rec["scoring_possessions"] = scored[(gm.game_id, side)] if rec["poss"] is not None else None
            rs = roster.get((gm.game_id, tid), [])
            mins = [r.minutes for r in rs]
            full = bool(rs) and all(m is not None and not pd.isna(m) for m in mins)
            if full:
                tot = sum(mins)
                rec["players_used"] = sum(1 for m in mins if m > 0)
                rec["rotation_n"] = sum(1 for r in rs if r.minutes * 10 >= rec["game_minutes"])
                rec["hhi_min"] = sum((m / tot) ** 2 for m in mins) if tot > 0 else None
                rec["h_min"] = _entropy(mins)
                if nominal:
                    rec["hhi_nominal"] = sum((m / nominal) ** 2 for m in mins)
                    rec["n_eff_nominal"] = 1.0 / rec["hhi_nominal"] if rec["hhi_nominal"] > 0 else None
                    rec["h_min_nominal"] = -sum((m / nominal) * math.log2(m / nominal) for m in mins if m > 0)
            if rs:
                rec["h_pts"] = _entropy([r.points for r in rs])
                rec["h_ast"] = _entropy([r.ast for r in rs])
                rec["h_dreb"] = _entropy([r.dreb for r in rs])
                rec["h_oreb"] = _entropy([r.oreb for r in rs])
                rec["h_treb"] = _entropy([r.oreb + r.dreb for r in rs])
                st = [getattr(r, "starter", None) for r in rs]
                st = [None if s is None or (isinstance(s, float) and math.isnan(s)) else bool(s) for s in st]
                if any(s is not None for s in st) and rs[0].box_source == "official":
                    rec["bench_points"] = sum(r.points for r, s in zip(rs, st) if not s)
                    rec["bench_minutes"] = sum(r.minutes for r, s in zip(rs, st) if not s) if full else None
            i = lambda k: int(rec[k])                                                        # noqa: E731
            rec["won_efg"] = _won(2 * i("fgm") + i("fg3m"), 2 * i("fga"), 2 * i("opp_fgm") + i("opp_fg3m"), 2 * i("opp_fga"))
            rec["won_to"] = None if rec["poss"] is None or rec["opp_poss"] is None else _won(i("tov"), i("poss"), i("opp_tov"), i("opp_poss"), True)
            rec["won_orb"] = _won(i("oreb"), i("oreb") + i("opp_dreb"), i("opp_oreb"), i("opp_oreb") + i("dreb"))
            rec["won_ftr"] = _won(i("ftm"), i("fga"), i("opp_ftm"), i("opp_fga"))
            w = [rec[k] for k in ("won_efg", "won_to", "won_orb", "won_ftr")]
            rec["k_half"] = None if any(x is None for x in w) else sum(w)
            rec["k_strict"] = None if any(x is None for x in w) else sum(1 for x in w if x == 1.0)
            rows.append(rec)
    return pd.DataFrame(rows)


def player_frame(players, team):
    """The player rows with the totals of the player's team (team_) and of the other team (opp_) beside them."""
    if players is None or players.empty or team.empty:
        return players
    own = {c: "team_" + c for c in STATS}
    ctx = team[["game_id", "team_id", "season", "site", "side", "tip", "game_minutes", "poss", "opp_poss", "poss_src", "opp_poss_src",
                *STATS, *["opp_" + c for c in STATS]]].rename(columns={**own, "poss": "team_poss", "poss_src": "team_poss_src"})
    p = players.merge(ctx, on=["game_id", "team_id"], how="inner")
    p["played"] = [None if m is None or m != m else int(m > 0) for m in p.minutes]
    p["game_score"] = (p.points + 0.4 * p.fgm - 0.7 * p.fga - 0.4 * (p.fta - p.ftm) + 0.7 * p.oreb + 0.3 * p.dreb + p.stl + 0.7 * p.ast
                       + 0.7 * p.blk - 0.4 * p.pf - p.tov)
    p["cats"] = ((p.points >= 10).astype(int) + ((p.oreb + p.dreb) >= 10).astype(int) + (p.ast >= 10).astype(int)
                 + (p.stl >= 10).astype(int) + (p.blk >= 10).astype(int))
    official = p.box_source == "official"
    for c in ("starter", "ejected"):
        if c in p:
            p[c] = [None if (v is None or v != v or not o) else int(bool(v)) for v, o in zip(p[c], official)]
    return p


# ------------------------------------------------------------------------------------- the second formulas
def _dv(a, b):
    """a / b, undefined (NaN) where b is 0 or missing."""
    import numpy as np

    b = b.astype(float)
    return a.astype(float) / b.where(b != 0, np.nan)


def _d0(a, b):
    """a / b, and 0 where b is 0 (a term without attempts)."""
    import numpy as np

    b = b.astype(float)
    return (a.astype(float) / b.where(b != 0, np.nan)).where(b != 0, 0.0)


def _sq(x):
    return x ** 2


def _sqrt(x):
    import numpy as np

    return np.sqrt(x.where(x >= 0))


def _pw(x, k):
    return x.where(x > 0).astype(float) ** k


def _t(d, pre=""):
    """Oliver's team terms on a team row (pre = '' own side) or on a player row (pre = 'team_')."""
    o = "opp_"
    sc = d[pre + "fgm"] + (1 - _sq(1 - _d0(d[pre + "ftm"], d[pre + "fta"]))) * d[pre + "fta"] * 0.4
    play = _dv(sc, d[pre + "fga"] + 0.4 * d[pre + "fta"] + d[pre + "tov"])
    orbp = _dv(d[pre + "oreb"], d[pre + "oreb"] + d[o + "dreb"])
    orbw = _dv((1 - orbp) * play, (1 - orbp) * play + orbp * (1 - play))
    dor = _dv(d[o + "oreb"], d[o + "oreb"] + d[pre + "dreb"])
    dfg = _dv(d[o + "fgm"], d[o + "fga"])
    fmwt = _dv(dfg * (1 - dor), dfg * (1 - dor) + (1 - dfg) * dor)
    dsc = d[o + "fgm"] + (1 - _sq(1 - _d0(d[o + "ftm"], d[o + "fta"]))) * d[o + "fta"] * 0.4
    return {"scposs": sc, "play": play, "orbp": orbp, "orbw": orbw, "dor": dor, "dfg": dfg, "fmwt": fmwt, "dscposs": dsc}


def _oliver(d, qast_coef=1.14, dposs=None):
    """Oliver's individual offence and defence on a player row of summed columns (registry M-IMP-048, M-IMP-049)."""
    T = _t(d, "team_")
    share = _dv(d.minutes, d.game_minutes)
    tm_mp = 5 * d.game_minutes
    qast = share * (qast_coef * _dv(d.team_ast - d.ast, d.team_fgm)) + _dv(d.team_ast / tm_mp * d.minutes * 5 - d.ast,
                                                                          d.team_fgm / tm_mp * d.minutes * 5 - d.fgm) * (1 - share)
    fgs = _d0(d.points - d.ftm, 2 * d.fga)
    fg_part = d.fgm * (1 - 0.5 * fgs * qast)
    ast_part = 0.5 * _dv((d.team_points - d.team_ftm) - (d.points - d.ftm), 2 * (d.team_fga - d.fga)) * d.ast
    ft_part = (1 - _sq(1 - _d0(d.ftm, d.fta))) * 0.4 * d.fta
    orb_part = d.oreb * T["orbw"] * T["play"]
    disc = 1 - _dv(d.team_oreb, T["scposs"]) * T["orbw"] * T["play"]
    scposs = (fg_part + ast_part + ft_part) * disc + orb_part
    fgx = (d.fga - d.fgm) * (1 - 1.07 * T["orbp"])
    ftx = _sq(1 - _d0(d.ftm, d.fta)) * 0.4 * d.fta
    tot = scposs + fgx + ftx + d.tov
    pp_fg = 2 * (d.fgm + 0.5 * d.fg3m) * (1 - 0.5 * fgs * qast)
    pp_ast = 2 * _dv(d.team_fgm - d.fgm + 0.5 * (d.team_fg3m - d.fg3m), d.team_fgm - d.fgm) * 0.5 * _dv(
        (d.team_points - d.team_ftm) - (d.points - d.ftm), 2 * (d.team_fga - d.fga)) * d.ast
    pp_orb = d.oreb * T["orbw"] * T["play"] * _dv(d.team_points, T["scposs"])
    pprod = (pp_fg + pp_ast + d.ftm) * disc + pp_orb
    oft = _d0(d.opp_ftm, d.opp_fta)
    stops1 = d.stl + d.blk * T["fmwt"] * (1 - 1.07 * T["dor"]) + d.dreb * (1 - T["fmwt"])
    stops2 = (_dv(d.opp_fga - d.opp_fgm - d.team_blk, tm_mp) * T["fmwt"] * (1 - 1.07 * T["dor"]) + _dv(d.opp_tov - d.team_stl, tm_mp)) * d.minutes \
        + _dv(d.pf, d.team_pf) * 0.4 * d.opp_fta * _sq(1 - oft)
    stops = stops1 + stops2
    dposs = d.opp_fga - d.opp_oreb + d.opp_tov + 0.475 * d.opp_fta if dposs is None else d[dposs]
    stopfrac = _dv(stops * tm_mp, dposs * d.minutes)
    team_drtg = 100 * _dv(d.opp_points, dposs)
    drtg = team_drtg + 0.2 * (100 * _dv(d.opp_points, T["dscposs"]) * (1 - stopfrac) - team_drtg)
    return {"qast": qast, "fg_part": fg_part, "ast_part": ast_part, "ft_part": ft_part, "orb_part": orb_part, "scposs": scposs,
            "totposs": tot, "pp_fg": pp_fg, "pp_ast": pp_ast, "pp_orb": pp_orb, "pprod": pprod, "stops1": stops1, "stops2": stops2,
            "stops": stops, "stopfrac": stopfrac, "drtg": drtg, "T": T, "tm_mp": tm_mp, "share": share, "fgs": fgs}


def _creation(d):
    import numpy as np

    on = d.team_poss_src * d.minutes / d.game_minutes
    a, pt, tpa = 100 * _dv(d.ast, on), 100 * _dv(d.points + d.tov, on), 100 * _dv(d.fg3a, on)
    prof = (2 / (1 + np.exp(-tpa.astype(float))) - 1) * _d0(d.fg3m, d.fg3a)
    return 0.1843 * a + 0.0969 * pt - 2.3021 * prof + 0.0582 * (a * pt * prof) - 1.1942, on, a


def _sd(s1, s2, n):
    return _sqrt(_dv(s2 - _dv(s1 * s1, n), n - 1))


def _pie(d, pre):
    g = lambda c: d[pre + c]                                                                 # noqa: E731
    return (g("points") + g("fgm") + g("ftm") - g("fga") - g("fta") + g("dreb") + 0.5 * g("oreb") + g("ast") + g("stl")
            + 0.5 * g("blk") - g("pf") - g("tov"))


def _est(d, k, pre=""):
    return d[pre + "fga"] - d[pre + "oreb"] + d[pre + "tov"] + k * d[pre + "fta"]


def second_formulas() -> dict:
    """(who, metric id, variant) -> fn(frame of summed columns, parameters) -> (value, n). who is team or player;
    variant None is the default variant. A formula may come with row rules: ROW_RULES."""
    X = {}
    both = {
        "M-SHOOT-002": lambda d, p: (d.fgm, d.rows), "M-SHOOT-003": lambda d, p: (d.fga, d.rows), "M-SHOOT-008": lambda d, p: (d.fg3m, d.rows),
        "M-SHOOT-009": lambda d, p: (d.fg3a, d.rows), "M-SHOOT-016": lambda d, p: (d.points, d.rows), "M-FOUL-063": lambda d, p: (d.ftm, d.rows),
        "M-FOUL-064": lambda d, p: (d.fta, d.rows), "M-PASS-001": lambda d, p: (d.ast, d.rows), "M-TOV-001": lambda d, p: (d.tov, d.rows),
        "M-TOV-003": lambda d, p: (d.stl, d.rows), "M-DEF-019": lambda d, p: (d.blk, d.rows), "M-REB-001": lambda d, p: (d.oreb, d.rows),
        "M-REB-002": lambda d, p: (d.dreb, d.rows), "M-FOUL-001": lambda d, p: (d.pf, d.rows),
        "M-SHOOT-005": lambda d, p: (d.fgm - d.fg3m, d.rows), "M-SHOOT-006": lambda d, p: (d.fga - d.fg3a, d.rows),
        "M-REB-003": lambda d, p: (d.oreb + d.dreb, d.rows),
        "M-SHOOT-004": lambda d, p: (100 * _dv(d.fgm, d.fga), d.fga),
        "M-SHOOT-007": lambda d, p: (100 * _dv(d.fgm - d.fg3m, d.fga - d.fg3a), d.fga - d.fg3a),
        "M-SHOOT-010": lambda d, p: (100 * _dv(d.fg3m, d.fg3a), d.fg3a),
        "M-SHOOT-011": lambda d, p: (100 * _dv(d.fgm + d.fg3m / 2.0, d.fga), d.fga),
        "M-SHOOT-012": lambda d, p: (50 * _dv(d.points, d.fga + p.get("ts_fta_coefficient", 0.475) * d.fta), d.fga),
        "M-SQ-010": lambda d, p: (100 * _dv(d.fg3a, d.fga), d.fga), "M-FOUL-065": lambda d, p: (100 * _dv(d.ftm, d.fta), d.fta),
        "M-FOUL-068": lambda d, p: (_dv(d.fta, d.fga), d.fga), "M-PASS-005": lambda d, p: (_dv(d.ast, d.tov), d.tov),
        "M-REB-015": lambda d, p: (100 * _dv(d.oreb, d.oreb + d.dreb), d.oreb + d.dreb),
        "M-IMP-044": lambda d, p: (d.points + 0.4 * d.fgm - 0.7 * d.fga - 0.4 * (d.fta - d.ftm) + 0.7 * d.oreb + 0.3 * d.dreb + d.stl
                                   + 0.7 * d.ast + 0.7 * d.blk - 0.4 * d.pf - d.tov, d.rows),
        # slice E3
        "M-DEF-024": lambda d, p: (_dv(d.blk, d.pf), d.pf), "M-DEF-025": lambda d, p: (d.stl + d.blk, d.rows),
        "M-DEF-026": lambda d, p: (_dv(d.stl, d.pf), d.pf), "M-FOUL-069": lambda d, p: (_dv(d.ftm, d.fga), d.fga),
        "M-FOUL-077": lambda d, p: (100 * _dv(d.ftm, d.points), d.points),
        "M-FOUL-088": lambda d, p: ((1 - _sq(1 - _d0(d.ftm, d.fta))) * 0.4 * d.fta, d.rows),
        "M-FOUL-089": lambda d, p: (_sq(1 - _d0(d.ftm, d.fta)) * 0.4 * d.fta, d.rows),
        "M-IMP-046": lambda d, p: (d.points + 1.2 * (d.oreb + d.dreb) + 1.5 * d.ast + 3 * d.stl + 3 * d.blk - d.tov, d.rows),
        "M-PASS-004": lambda d, p: (100 * _dv(d.ast, d.fga + 0.44 * d.fta + d.ast + d.tov), d.rows),
        "M-SHOOT-013": lambda d, p: (d.fga + p.get("ts_fta_coefficient", 0.475) * d.fta, d.rows),
        "M-SHOOT-015": lambda d, p: (_dv(d.points, d.fga), d.fga),
        "M-TOV-007": lambda d, p: (100 * _dv(d.tov, d.fga + p.get("k", 0.475) * d.fta + d.tov), d.rows),
        "M-TOV-008": lambda d, p: (100 * _dv(d.tov, d.fga + 0.44 * d.fta + d.ast + d.tov), d.rows),
        "M-TOV-035": lambda d, p: (_dv(d.stl, d.tov), d.tov),
    }
    for k, fn in both.items():
        X[("team", k, None)] = X[("player", k, None)] = fn
    for who in ("team", "player"):
        X[(who, "M-SHOOT-020", None)] = lambda d, p: (100 * _dv(d.fg3a, d.fga), d.fga)
        X[(who, "M-SHOOT-020", "two_share")] = lambda d, p: (100 * _dv(d.fga - d.fg3a, d.fga), d.fga)
    T = _t
    team = {
        ("M-TOV-002", None): lambda d, p: (d.team_tov, d.rows),
        ("M-TEFF-002", None): lambda d, p: (_est(d, p.get("c_FT", 0.475)), d.rows),
        ("M-TEFF-003", None): lambda d, p: ((_est(d, 0.475) + _est(d, 0.475, "opp_")) / 2.0, d.rows),
        ("M-TEFF-010", None): lambda d, p: (40 * _dv(d.poss, d.game_minutes), d.poss),
        ("M-TEFF-010", "two_team"): lambda d, p: (20 * _dv(d.poss + d.opp_poss, d.game_minutes), d.poss),
        ("M-TEFF-010", "source_possessions"): lambda d, p: (20 * _dv(d.poss_src + d.opp_poss_src, d.game_minutes), d.poss_src),
        ("M-TEFF-018", None): lambda d, p: (100 * _dv(d.points, d.poss), d.poss),
        ("M-TEFF-018", "source_possessions"): lambda d, p: (100 * _dv(d.points, d.poss_src), d.poss_src),
        ("M-TEFF-019", None): lambda d, p: (100 * _dv(d.opp_points, d.opp_poss), d.opp_poss),
        ("M-TEFF-019", "source_possessions"): lambda d, p: (100 * _dv(d.opp_points, d.opp_poss_src), d.opp_poss_src),
        ("M-TEFF-020", None): lambda d, p: (100 * _dv(d.points, d.poss) - 100 * _dv(d.opp_points, d.opp_poss), d.poss + d.opp_poss),
        ("M-TEFF-028", None): lambda d, p: (100 * _dv(d.fgm + d.fg3m / 2.0, d.fga), d.fga),
        ("M-TEFF-028", "defense"): lambda d, p: (100 * _dv(d.opp_fgm + d.opp_fg3m / 2.0, d.opp_fga), d.opp_fga),
        ("M-TEFF-029", None): lambda d, p: (100 * _dv(d.tov, d.poss), d.poss),
        ("M-TEFF-029", "defense"): lambda d, p: (100 * _dv(d.opp_tov, d.opp_poss), d.opp_poss),
        ("M-TEFF-031", None): lambda d, p: (100 * _dv(d.ftm, d.fga), d.fga),
        ("M-TEFF-031", "fta_rate"): lambda d, p: (100 * _dv(d.fta, d.fga), d.fga),
        ("M-TEFF-043", None): lambda d, p: (_dv(d.points, d.rows), d.rows),
        ("M-TEFF-043", "allowed"): lambda d, p: (_dv(d.opp_points, d.rows), d.rows),
        ("M-TEFF-044", None): lambda d, p: (_dv(d.points - d.opp_points, d.rows), d.rows),
        ("M-TRAT-043", None): lambda d, p: (100 * _dv(d.win, d.rows), d.rows),
        ("M-TRAT-043", "wins"): lambda d, p: (d.win, d.rows), ("M-TRAT-043", "losses"): lambda d, p: (d.rows - d.win, d.rows),
        ("M-SIT-079", None): lambda d, p: (100 * _dv(d.win, d.rows), d.rows),
        ("M-SIT-079", "wins"): lambda d, p: (d.win, d.rows), ("M-SIT-079", "losses"): lambda d, p: (d.rows - d.win, d.rows),
        ("M-TOV-004", None): lambda d, p: (d.opp_tov, d.rows), ("M-TOV-005", None): lambda d, p: (d.opp_stl, d.rows),
        ("M-TOV-006", None): lambda d, p: (100 * _dv(d.tov, d.poss), d.poss),
        ("M-TOV-006", "source_possessions"): lambda d, p: (100 * _dv(d.tov, d.poss_src), d.poss_src),
        ("M-TOV-010", None): lambda d, p: (100 * _dv(d.opp_tov, d.opp_poss), d.opp_poss),
        ("M-TOV-010", "source_possessions"): lambda d, p: (100 * _dv(d.opp_tov, d.opp_poss_src), d.opp_poss_src),
        ("M-TOV-011", None): lambda d, p: (_dv(d.opp_tov - d.tov, d.rows), d.rows),
        ("M-REB-007", None): lambda d, p: (100 * _dv(d.oreb, d.oreb + d.opp_dreb), d.oreb + d.opp_dreb),
        ("M-REB-008", None): lambda d, p: (100 * _dv(d.dreb, d.dreb + d.opp_oreb), d.dreb + d.opp_oreb),
        ("M-REB-013", None): lambda d, p: (d.oreb + d.dreb - d.opp_oreb - d.opp_dreb, d.rows),
        ("M-DEF-001", None): lambda d, p: (_dv(d.opp_points, d.rows), d.rows),
        ("M-DEF-003", None): lambda d, p: (100 * _dv(d.opp_fgm, d.opp_fga), d.opp_fga),
        ("M-DEF-004", None): lambda d, p: (100 * _dv(d.opp_fg3m, d.opp_fg3a), d.opp_fg3a),
        ("M-DEF-005", None): lambda d, p: (100 * _dv(d.opp_fgm - d.opp_fg3m, d.opp_fga - d.opp_fg3a), d.opp_fga - d.opp_fg3a),
        ("M-DEF-006", None): lambda d, p: (100 * _dv(d.opp_fgm + d.opp_fg3m / 2.0, d.opp_fga), d.opp_fga),
        ("M-DEF-007", None): lambda d, p: (50 * _dv(d.opp_points, d.opp_fga + p.get("c_FT", 0.44) * d.opp_fta), d.opp_fga),
        ("M-FOUL-070", None): lambda d, p: (_dv(d.opp_fta, d.opp_fga), d.opp_fga),
        ("M-FOUL-071", None): lambda d, p: (d.opp_fta, d.rows), ("M-FOUL-072", None): lambda d, p: (d.opp_ftm, d.rows),
        ("M-FOUL-073", None): lambda d, p: (100 * _dv(d.opp_ftm, d.opp_fta), d.opp_fta),
        ("M-SQ-026", None): lambda d, p: (100 * _dv(d.opp_blk, d.fga), d.fga),
        ("M-SIT-015", None): lambda d, p: (d.largest_lead_max, d.rows),
        # slice E3
        ("M-DEF-008", None): lambda d, p: (100 * _dv(d.opp_fg3a, d.opp_fga), d.opp_fga),
        ("M-DEF-013", None): lambda d, p: (100 * _dv(d.opp_ast, d.opp_fgm), d.opp_fgm),
        ("M-DEF-014", None): lambda d, p: (d.opp_points_in_paint, d.rows),
        ("M-DEF-016", None): lambda d, p: (_dv(d.opp_points, T(d)["dscposs"]), d.rows),
        ("M-DEF-118", None): lambda d, p: (T(d)["fmwt"], d.rows),
        ("M-FOUL-007", None): lambda d, p: (d.pf - d.opp_pf, d.rows),
        ("M-FOUL-037", None): lambda d, p: (d.flagrant_fouls, d.rows), ("M-FOUL-038", None): lambda d, p: (d.tech_fouls, d.rows),
        ("M-FOUL-075", None): lambda d, p: (d.fta - d.opp_fta, d.rows), ("M-FOUL-076", None): lambda d, p: (d.ftm - d.opp_ftm, d.rows),
        ("M-PASS-003", None): lambda d, p: (100 * _dv(d.ast, d.fgm), d.fgm),
        ("M-PASS-083", None): lambda d, p: (_dv(d.h_ast, d.h_min), d.rows),
        ("M-PASS-083", "point_balance"): lambda d, p: (_dv(d.h_pts, d.h_min), d.rows),
        ("M-PROF-047", None): lambda d, p: (100 * _dv(d.bench_minutes, 5 * d.game_minutes), d.rows),
        ("M-PROF-047", "bench_points"): lambda d, p: (d.bench_points, d.rows),
        ("M-PROF-048", None): lambda d, p: (d.hhi_min, d.rows),
        ("M-PROF-048", "effective_rotation"): lambda d, p: (_dv(d.rows * 0 + 1, d.hhi_min), d.rows),
        ("M-PROF-048", "rotation_n"): lambda d, p: (d.rotation_n, d.rows),
        ("M-REB-009", None): lambda d, p: (100 * _dv(d.oreb + d.dreb, d.oreb + d.dreb + d.opp_oreb + d.opp_dreb), d.rows),
        ("M-REB-020", None): lambda d, p: (_dv(d.h_dreb, d.h_min), d.rows),
        ("M-REB-020", "rb_trb"): lambda d, p: (_dv(d.h_treb, d.h_min), d.rows),
        ("M-REB-020", "rb_orb"): lambda d, p: (_dv(d.h_oreb, d.h_min), d.rows),
        ("M-SQ-024", None): lambda d, p: (d.points_in_paint, d.rows),
        ("M-SIT-012", None): lambda d, p: (100 * _dv(d.close_w, d.close_w + d.close_l), d.rows),
        ("M-SIT-012", "wins"): lambda d, p: (d.close_w, d.rows), ("M-SIT-012", "losses"): lambda d, p: (d.close_l, d.rows),
        ("M-SIT-012", "overtime_wins"): lambda d, p: (d.ot_w, d.rows), ("M-SIT-012", "overtime_losses"): lambda d, p: (d.ot_l, d.rows),
        ("M-TEFF-023", None): lambda d, p: (100 * _dv(d.scoring_possessions, d.poss), d.poss),
        ("M-TEFF-023", "play_pct"): lambda d, p: (100 * T(d)["play"], d.rows),
        ("M-TEFF-030", None): lambda d, p: (100 * _dv(d.oreb, d.oreb + d.opp_dreb), d.rows),
        ("M-TEFF-030", "drb"): lambda d, p: (100 * _dv(d.dreb, d.opp_oreb + d.dreb), d.rows),
        ("M-TEFF-034", None): lambda d, p: (_identity(d, p.get("mu", 0.475), ""), d.rows),
        ("M-TEFF-034", "defense"): lambda d, p: (_identity(d, p.get("mu", 0.475), "opp_"), d.rows),
        ("M-TEFF-040", None): lambda d, p: (T(d)["scposs"], d.rows),
        ("M-TEFF-040", "team_play_pct"): lambda d, p: (100 * T(d)["play"], d.rows),
        ("M-TEFF-040", "team_orb_pct"): lambda d, p: (100 * T(d)["orbp"], d.rows),
        ("M-TEFF-040", "team_orb_weight"): lambda d, p: (T(d)["orbw"], d.rows),
        ("M-TEFF-053", None): lambda d, p: (d.k_half, d.rows), ("M-TEFF-053", "k_strict"): lambda d, p: (d.k_strict, d.rows),
        ("M-TRAT-047", None): lambda d, p: (_dv(d.points - d.opp_points, d.rows), d.rows),
        ("M-TRAT-048", None): lambda d, p: (_dv(_pw(d.points, p.get("x", 9)), _pw(d.points, p.get("x", 9)) + _pw(d.opp_points, p.get("x", 9))), d.rows),
        ("M-TRAT-048", "pyth_wins"): lambda d, p: (d.rows * _dv(_pw(d.points, p.get("x", 9)), _pw(d.points, p.get("x", 9)) + _pw(d.opp_points, p.get("x", 9))), d.rows),
        ("M-TOV-015", None): lambda d, p: (100 * _dv(d.tov - d.opp_stl, _est(d, 0.475)), d.rows),
        ("M-TOV-015", "defense_box"): lambda d, p: (100 * _dv(d.opp_tov - d.stl, _est(d, 0.475, "opp_")), d.rows),
        ("M-TOV-015", "offense_counted"): lambda d, p: (100 * _dv(d.tov - d.opp_stl, d.poss), d.rows),
        ("M-TOV-015", "defense_counted"): lambda d, p: (100 * _dv(d.opp_tov - d.stl, d.opp_poss), d.rows),
        ("M-TOV-021", None): lambda d, p: (d.opp_points_off_turnovers, d.rows),
        ("M-TRN-013", None): lambda d, p: (d.fast_break_points, d.rows),
        ("M-TRN-013", "per_game"): lambda d, p: (_dv(d.fast_break_points, d.rows), d.rows),
        ("M-TRN-013", "per_100"): lambda d, p: (100 * _dv(d.fast_break_points, d.poss), d.rows),
        ("M-TRN-014", None): lambda d, p: (100 * _dv(d.fast_break_points, d.points), d.rows),
        ("M-TRN-016", None): lambda d, p: (d.points_off_turnovers, d.rows),
        ("M-TRN-017", None): lambda d, p: (100 * _dv(d.points_off_turnovers, d.points), d.rows),
        ("M-COACH-041", None): lambda d, p: (100 * _dv(d.bench_minutes, d.nominal_minutes), d.rows),
        ("M-COACH-042", None): lambda d, p: (d.bench_points, d.rows),
        ("M-COACH-042", "bench_pts_pg"): lambda d, p: (_dv(d.bench_points, d.rows), d.rows),
        ("M-COACH-042", "bench_pts_pct"): lambda d, p: (100 * _dv(d.bench_points, d.points), d.rows),
        ("M-COACH-043", None): lambda d, p: (d.players_used, d.rows),
        ("M-COACH-044", None): lambda d, p: (_dv(d.hhi_nominal, d.rows), d.rows),
        ("M-COACH-044", "n_eff"): lambda d, p: (_dv(d.n_eff_nominal, d.rows), d.rows),
        ("M-COACH-044", "entropy"): lambda d, p: (_dv(d.h_min_nominal, d.rows), d.rows),
        ("M-MKT-113", None): lambda d, p: (_dv(d.attendance, d.rows), d.rows),
    }
    for stat in STATS + TEAM_EXTRA:
        team[("M-DEF-015", None if stat == "points" else stat)] = (lambda c: lambda d, p: (d["opp_" + c], d.rows))(stat)
    e = lambda d: 100 * (_dv(d.fgm + 0.5 * d.fg3m, d.fga) - _dv(d.opp_fgm + 0.5 * d.opp_fg3m, d.opp_fga))      # noqa: E731
    to = lambda d: 100 * (_dv(d.tov, d.poss) - _dv(d.opp_tov, d.opp_poss))                                    # noqa: E731
    orb = lambda d: 100 * (_dv(d.oreb, d.oreb + d.opp_dreb) - _dv(d.opp_oreb, d.opp_oreb + d.dreb))            # noqa: E731
    ftr = lambda d: 100 * (_dv(d.ftm, d.fga) - _dv(d.opp_ftm, d.opp_fga))                                      # noqa: E731
    team.update({
        ("M-TEFF-052", None): lambda d, p: (e(d), d.rows), ("M-TEFF-052", "d_to"): lambda d, p: (to(d), d.rows),
        ("M-TEFF-052", "edge_to"): lambda d, p: (-to(d), d.rows),
        ("M-TEFF-052", "d_to_box"): lambda d, p: (100 * (_dv(d.tov, d.fga + 0.44 * d.fta + d.tov) - _dv(d.opp_tov, d.opp_fga + 0.44 * d.opp_fta + d.opp_tov)), d.rows),
        ("M-TEFF-052", "d_oreb"): lambda d, p: (orb(d), d.rows), ("M-TEFF-052", "d_ftr"): lambda d, p: (ftr(d), d.rows),
        ("M-TEFF-052", "d_ftr_fta"): lambda d, p: (100 * (_dv(d.fta, d.fga) - _dv(d.opp_fta, d.opp_fga)), d.rows),
        ("M-TEFF-052", "net4f"): lambda d, p: (0.40 * e(d) - 0.25 * to(d) + 0.20 * orb(d) + 0.15 * ftr(d), d.rows),
    })
    for (m, v), fn in team.items():
        X[("team", m, v)] = fn
    O = _oliver
    astp = lambda d: 100 * _dv(d.ast, _dv(d.minutes, d.game_minutes) * d.team_fgm - d.fgm)                    # noqa: E731
    usg = lambda d: 100 * _dv((d.fga + 0.44 * d.fta + d.tov) * d.game_minutes, d.minutes * (d.team_fga + 0.44 * d.team_fta + d.team_tov))  # noqa: E731
    player = {
        ("M-PROF-013", None): lambda d, p: (usg(d), d.minutes),
        ("M-REB-010", None): lambda d, p: (100 * _dv(d.oreb * d.game_minutes, d.minutes * (d.team_oreb + d.opp_dreb)), d.minutes),
        ("M-PROF-004", None): lambda d, p: (d.minutes, d.rows), ("M-PROF-004", "per_game"): lambda d, p: (_dv(d.minutes, d.rows), d.rows),
        ("M-PROF-001", None): lambda d, p: (d.played, d.rows), ("M-FOUL-002", None): lambda d, p: (40 * _dv(d.pf, d.minutes), d.minutes),
        **{("M-PROF-010", v): (lambda col: lambda d, p: (d[col], d.rows))(v) for v in ("points", "ast", "stl", "blk", "dreb", "fga", "fg3a")},
        # slice E3
        ("M-DEF-020", None): lambda d, p: (100 * _dv(d.blk * d.game_minutes, d.minutes * (d.opp_fga - d.opp_fg3a)), d.minutes),
        ("M-DEF-117", None): lambda d, p: (O(d)["stops"], d.minutes), ("M-DEF-117", "stops1"): lambda d, p: (O(d)["stops1"], d.minutes),
        ("M-DEF-117", "stops2"): lambda d, p: (O(d)["stops2"], d.minutes),
        ("M-DEF-117", "per_40"): lambda d, p: (40 * _dv(O(d)["stops"], d.minutes), d.minutes),
        ("M-DEF-119", None): lambda d, p: (100 * O(d)["stopfrac"], d.minutes),
        ("M-DEF-119", "source_possessions"): lambda d, p: (100 * O(d, dposs="team_poss_src")["stopfrac"], d.minutes),
        ("M-DEF-120", "source_possessions"): lambda d, p: (O(d, dposs="team_poss_src")["drtg"], d.minutes),
        ("M-DEF-119", "counted_possessions"): lambda d, p: (100 * _dv(O(d)["stops"] * 5 * d.game_minutes, d.opp_poss * d.minutes), d.minutes),
        ("M-DEF-120", None): lambda d, p: (O(d)["drtg"], d.minutes), ("M-TEFF-041", None): lambda d, p: (O(d)["drtg"], d.minutes),
        ("M-FOUL-048", None): lambda d, p: (d.ejected, d.rows),
        ("M-IMP-045", None): lambda d, p: (100 * _dv(_pie(d, ""), _pie(d, "team_") + _pie(d, "opp_")), d.rows),
        ("M-IMP-048", None): lambda d, p: (O(d)["pprod"], d.minutes), ("M-IMP-048", "scoring_possessions"): lambda d, p: (O(d)["scposs"], d.minutes),
        ("M-IMP-048", "total_possessions"): lambda d, p: (O(d)["totposs"], d.minutes),
        ("M-IMP-048", "floor_pct"): lambda d, p: (100 * _dv(O(d)["scposs"], O(d)["totposs"]), d.minutes),
        ("M-IMP-049", None): lambda d, p: (100 * _dv(O(d)["pprod"], O(d)["totposs"]), d.minutes),
        ("M-IMP-049", "drtg"): lambda d, p: (O(d)["drtg"], d.minutes),
        ("M-IMP-049", "net"): lambda d, p: (100 * _dv(O(d)["pprod"], O(d)["totposs"]) - O(d)["drtg"], d.minutes),
        ("M-IMP-054", None): lambda d, p: (2.0 * d.fgm * (1 - _dv(d.team_ast, d.team_fgm)) + 1.5 * d.fgm * _dv(d.team_ast, d.team_fgm) + d.fg3m + d.ftm + 0.5 * d.ast, d.rows),
        ("M-IMP-054", "mod_sa"): lambda d, p: (d.fgm * (1 - _dv(d.team_ast, d.team_fgm)) + 0.5 * d.fgm * _dv(d.team_ast, d.team_fgm) + (d.fga - d.fgm) + 0.475 * d.fta + 0.5 * d.ast, d.rows),
        ("M-PASS-002", None): lambda d, p: (astp(d), d.minutes),
        ("M-PASS-010", None): lambda d, p: (O(d)["qast"], d.minutes),
        ("M-PASS-011", None): lambda d, p: (O(d)["ast_part"], d.rows), ("M-PASS-011", "pprod_ast_part"): lambda d, p: (O(d)["pp_ast"], d.rows),
        ("M-PASS-012", None): lambda d, p: (_dv(astp(d), usg(d)), d.minutes),
        ("M-PASS-018", None): lambda d, p: (_creation(d)[0], d.minutes),
        ("M-PASS-019", None): lambda d, p: ((_creation(d)[2] - 0.38 * _creation(d)[0]) * 0.75 + 100 * _dv(d.fga + 0.44 * d.fta + d.tov, _creation(d)[1]) + _creation(d)[0], d.minutes),
        ("M-PROF-002", None): lambda d, p: (d.starter, d.rows), ("M-PROF-002", "start_rate"): lambda d, p: (_dv(d.starter, d.played), d.rows),
        ("M-PROF-005", None): lambda d, p: (100 * _dv(d.minutes, d.game_minutes), d.rows),
        ("M-PROF-011", None): lambda d, p: (d.dd, d.rows), ("M-PROF-012", None): lambda d, p: (d.td, d.rows),
        ("M-PROF-054", None): lambda d, p: (_sd(d.minutes, d.min_sq, d.rows), d.rows),
        ("M-PROF-054", "cv_min"): lambda d, p: (_dv(_sd(d.minutes, d.min_sq, d.rows), _dv(d.minutes, d.rows)), d.rows),
        ("M-PROF-055", None): lambda d, p: (_sd(d.game_score, d.gs_sq, d.rows), d.rows),
        ("M-PHYS-006", None): lambda d, p: (d.minutes, d.rows), ("M-PHYS-006", "min_pg"): lambda d, p: (_dv(d.minutes, d.played), d.rows),
        ("M-PHYS-006", "minutes_share"): lambda d, p: (_dv(d.minutes, d.game_minutes), d.rows),
        ("M-PHYS-006", "team_minutes_share"): lambda d, p: (_dv(d.minutes, 5 * d.game_minutes), d.rows),
        ("M-REB-011", None): lambda d, p: (100 * _dv(d.dreb * d.game_minutes, d.minutes * (d.team_dreb + d.opp_oreb)), d.minutes),
        ("M-REB-012", None): lambda d, p: (100 * _dv((d.oreb + d.dreb) * d.game_minutes, d.minutes * (d.team_oreb + d.team_dreb + d.opp_oreb + d.opp_dreb)), d.minutes),
        ("M-REB-022", None): lambda d, p: (O(d)["orb_part"], d.rows), ("M-REB-022", "pprod_orb_part"): lambda d, p: (O(d)["pp_orb"], d.rows),
        ("M-REB-022", "orb_weight"): lambda d, p: (O(d)["T"]["orbw"], d.rows),
        ("M-REB-022", "fgx_discount"): lambda d, p: (1 - 1.07 * O(d)["T"]["orbp"], d.rows),
        ("M-REB-023", None): lambda d, p: (d.dreb * (1 - O(d)["T"]["fmwt"]), d.rows),
        ("M-SHOOT-055", None): lambda d, p: (d.points - (_dv(d.team_points, d.team_fga + p.get("ts_fta_coefficient", 0.475) * d.team_fta)
                                                         - p.get("threshold_offset_pts_per_tsa", 0.33)) * (d.fga + p.get("ts_fta_coefficient", 0.475) * d.fta), d.rows),
        ("M-SHOOT-056", None): lambda d, p: (O(d, p.get("qast_coef", 1.14))["pp_fg"], d.rows),
        ("M-SHOOT-056", "fg_part"): lambda d, p: (O(d, p.get("qast_coef", 1.14))["fg_part"], d.rows),
        ("M-SHOOT-057", None): lambda d, p: ((d.fga - d.fgm) * (1 - p.get("orb_weight", 1.07) * O(d)["T"]["orbp"]), d.rows),
        ("M-TOV-009", None): lambda d, p: (100 * _dv(d.tov, d.fga + p.get("k", 0.475) * d.fta + d.tov), d.rows),
        ("M-TOV-012", None): lambda d, p: (100 * _dv(d.stl * d.game_minutes, d.minutes * _est(d, p.get("k", 0.475), "opp_")), d.minutes),
    }
    player[("M-PROF-010", None)] = player[("M-PROF-010", "points")]
    for name, num in (("points", lambda d: d.points), ("rebounds", lambda d: d.oreb + d.dreb), ("ast", lambda d: d.ast), ("stl", lambda d: d.stl),
                      ("blk", lambda d: d.blk), ("tov", lambda d: d.tov), ("pf", lambda d: d.pf), ("minutes", lambda d: d.minutes)):
        player[("M-PROF-007", None if name == "points" else name)] = (lambda f: lambda d, p: (_dv(f(d), d.played), d.played))(num)
        if name != "minutes":
            player[("M-PROF-008", None if name == "points" else name)] = (lambda f: lambda d, p: (40 * _dv(f(d), d.minutes), d.minutes))(num)
    player[("M-PROF-008", "points_per30")] = lambda d, p: (30 * _dv(d.points, d.minutes), d.minutes)
    player[("M-PROF-008", "points_per36")] = lambda d, p: (36 * _dv(d.points, d.minutes), d.minutes)
    for (m, v), fn in player.items():
        X[("player", m, v)] = fn
    return X


def _identity(d, mu, pre):
    """The four-factor identity of M-TEFF-034 as the registry writes it (FTr / FT% where a free throw was made)."""
    g = lambda c: d[pre + c]                                                                 # noqa: E731
    poss = g("fga") - g("oreb") + g("tov") + mu * g("fta")
    tovp, orbid = _dv(g("tov"), poss), _dv(g("oreb"), g("fga") - g("fgm"))
    efg, ftr, fgp = _dv(g("fgm") + 0.5 * g("fg3m"), g("fga")), _dv(g("ftm"), g("fga")), _dv(g("fgm"), g("fga"))
    ft_term = (mu * _dv(ftr, _dv(g("ftm"), g("fta")))).where(g("ftm") != 0, mu * _dv(g("fta"), g("fga")))
    return 100 * _dv((1 - tovp) * (ftr + 2 * efg), 1 - orbid * (1 - fgp) + ft_term)


# Row rules of a formula: the rows it reads at all (the binding's row_filter) and the row-level columns it sums.
def _pre_close(d, p):
    k = p.get("k", 5)
    d["close_w"] = ((d.abs_margin <= k) & (d.win == 1)).astype(int)
    d["close_l"] = ((d.abs_margin <= k) & (d.loss == 1)).astype(int)
    d["ot_w"] = ((d.overtime_game == 1) & (d.win == 1)).astype(int)
    d["ot_l"] = ((d.overtime_game == 1) & (d.loss == 1)).astype(int)
    return d


def _pre_player(d, p):
    d["dd"] = (d.cats >= 2).astype(int)
    d["td"] = (d.cats >= 3).astype(int)
    d["min_sq"] = d.minutes * d.minutes
    d["gs_sq"] = d.game_score * d.game_score
    return d


ROW_RULES = {
    ("team", "M-SIT-012"): {"pre": _pre_close},
    ("team", "M-MKT-113"): {"keep": lambda d: d.site == "home"},
    ("player", "M-PROF-011"): {"pre": _pre_player}, ("player", "M-PROF-012"): {"pre": _pre_player},
    ("player", "M-PROF-054"): {"pre": _pre_player, "keep": lambda d: (d.pf < 5) & ~(d.ejected == 1)},
    ("player", "M-PROF-055"): {"pre": _pre_player, "keep": lambda d: d.minutes > 0},
}


class _Spy:
    """Stands in for the frame of summed columns: answers 1 to every column and writes down which were asked for."""

    def __init__(self):
        self.seen = set()

    def _one(self, name):
        import pandas as pd

        self.seen.add(name)
        return pd.Series([1.0])

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return self._one(name)

    def __getitem__(self, name):
        return self._one(name)


def formula_columns(fn, pars) -> list:
    spy = _Spy()
    fn(spy, pars or {})
    return sorted({"largest_lead" if c == "largest_lead_max" else c for c in spy.seen} - {"rows"})


def all_calls(compiler: Compiler, grains=SERVED_GRAINS) -> list:
    """Every (metric id, grain, variant) the bindings serve at the team and player grains."""
    out = []
    for mid in sorted(compiler.bindings):
        for base in compiler.bases(mid):
            for v in compiler.variants(mid):
                for grain in REACH.get(base, ()):
                    if grain in grains and not (grain != base and compiler.spec(mid, v)["regrain"] == "none"):
                        out.append((mid, grain, v))
    return out


def second_values(session, compiler: Compiler, calls: list, fr=None) -> list:
    """[{key tuple: (value, n)}] for calls [(metric id, grain, variant, parameters)], computed outside the SQL."""
    import numpy as np
    import pandas as pd

    fr = fr or frames(session)
    players = player_rows(fr)
    team = team_frame(fr, players)
    player = player_frame(players, team)
    X = second_formulas()
    out = []
    for mid, grain, variant, pars in calls:
        res = {}
        base = compiler.base_for(mid, grain)
        v = None if variant in (None, compiler.default_variant(mid)) else variant
        if mid == "M-TEFF-001" and grain == "team_game" and v is None:      # counted possessions: rows of the possession table
            gate, games, ps = fr["game_gate_results"], fr["games"].set_index("game_id"), fr["possessions"]
            passed = set(gate.loc[gate.pbp_status.isin(GATE_PASS), "game_id"])
            for (gid, side), gp in ps[ps.game_id.isin(passed) & ps.side.isin(("home", "away"))].groupby(["game_id", "side"]):
                tid = games.loc[gid, f"{side}_team_id"]
                res[(gid, tid.item() if hasattr(tid, "item") else tid)] = (float(len(gp)), float(len(gp)))
            out.append(res)
            continue
        who = "team" if base == "team_game" else "player"
        fn = X.get((who, mid, v))
        d = team if who == "team" else player
        if fn is None or base not in ("team_game", "player_game") or d is None or d.empty:
            out.append(None if fn is None else res)
            continue
        pars = {**compiler.compile(mid, grain, variant)["parameters"], **(pars or {})}
        d = d.copy()
        rule = ROW_RULES.get((who, mid), {})
        if "pre" in rule:
            d = rule["pre"](d, pars)
        if "keep" in rule:
            d = d[rule["keep"](d).fillna(False).astype(bool)].copy()
        d["rows"] = 1
        keys = GRAIN_KEYS[grain]
        for col in d.columns:
            if col not in _TEXT and d[col].dtype == object:
                d[col] = pd.to_numeric(d[col], errors="coerce")
        num = [c for c in d.columns if c not in keys and c not in _TEXT and pd.api.types.is_numeric_dtype(d[c])]
        read = [c for c in formula_columns(fn, pars) if c in d.columns]
        lacking = d[read].isna().any(axis=1) if read else pd.Series(False, index=d.index)
        d.loc[lacking, num] = np.nan                    # a row that lacks a column the formula reads enters nothing
        d.loc[lacking, "rows"] = 0
        if d.empty:
            out.append(res)
            continue
        gsum = d.groupby(keys, dropna=False)[num].sum(min_count=1)
        if "largest_lead" in d:
            gsum["largest_lead_max"] = d.groupby(keys, dropna=False)["largest_lead"].max()
        val, n = fn(gsum, pars)
        val = pd.Series(val, index=gsum.index).astype(float).replace([np.inf, -np.inf], np.nan)
        for key, a, b in zip(gsum.index, val, pd.Series(n, index=gsum.index).astype(float)):
            key = key if isinstance(key, tuple) else (key,)
            res[tuple(k.item() if hasattr(k, "item") else k for k in key)] = (None if pd.isna(a) else float(a), None if pd.isna(b) else float(b))
        out.append(res)
    return out


def _same(a, b, tol) -> bool:
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= tol)


def second(session, compiler: Compiler | None = None, calls=None) -> dict:
    """Every served value against the second computation. A value or an n that differs is a binding fault.
    Equal means within the pack's absolute value tolerance (query_layer.params.value_abs_tolerance)."""
    c = compiler or session.layer.c
    tol = params(session.repo)["value_abs_tolerance"]
    calls = calls or all_calls(c)
    sec = second_values(session, c, [(m, g, v, None) for m, g, v in calls])
    per = defaultdict(lambda: {"n_rows": 0, "match": 0, "mismatch": 0, "max_abs_diff": 0.0})
    no_formula = []
    seen_games, bad_games = set(), set()
    for (mid, grain, variant), ref in zip(calls, sec):
        if ref is None:
            no_formula.append([mid, variant])
            continue
        got = {tuple(a["keys"][k] for k in GRAIN_KEYS[grain]): a for a in session.metric(mid, grain, variant=variant) if a.get("components")}
        pm = per[mid]
        for key in set(got) | set(ref):
            a, b = got.get(key), ref.get(key)
            pm["n_rows"] += 1
            if a is None or b is None:
                ok = a is None and b[0] is None and not b[1]         # no served row and nothing to compute: the same
            else:
                ok = _same(a["value"], b[0], tol) and _same(None if a["n"] is None else float(a["n"]), b[1], 1e-6)
                if a["value"] is not None and b[0] is not None:
                    pm["max_abs_diff"] = max(pm["max_abs_diff"], abs(a["value"] - b[0]))
            pm["match" if ok else "mismatch"] += 1
            if GRAIN_KEYS[grain][0] == "game_id":
                seen_games.add(key[0])
                if not ok:
                    bad_games.add(key[0])
    rows = sum(p["n_rows"] for p in per.values())
    return {"metrics": len(per), "calls": len(calls), "n_rows": rows, "match": sum(p["match"] for p in per.values()),
            "mismatch": sum(p["mismatch"] for p in per.values()), "calls_without_a_second_formula": sorted(map(list, {tuple(x) for x in no_formula})),
            "largest_abs_diff": max((p["max_abs_diff"] for p in per.values()), default=0.0),
            "games_compared": len(seen_games), "games_fully_equal": len(seen_games - bad_games), "_games_not_equal": sorted(bad_games),
            "per_metric": {m: dict(p, max_abs_diff=round(p["max_abs_diff"], 12)) for m, p in sorted(per.items())}}


# ------------------------------------------------------------------------------------ the publisher's values
def _dig(o, dotted):
    for k in dotted.split("."):
        o = None if o is None else o.get(k)
    return o


def published_blocks(inputs: list) -> dict:
    """{(team | player, lake game id, team id | player id): the block of the held official file}."""
    out = {}
    for gi in inputs:
        s = gi.sources.get("team_box_ingest")
        if s is not None:
            t = s.file.rows[s.address[0]]
            out[("team", gi.game_id, t["teamId"])] = t["teamStats"]
            out[("team", gi.game_id, t["opponentId"])] = t["opponentStats"]
        s = gi.sources.get("player_box_ingest")
        if s is not None:
            for i in s.address:
                for p in s.file.rows[i].get("players") or []:
                    out[("player", gi.game_id, p.get("athleteId"))] = p
    return out


def published_tolerance(pub, dp: int, half=0.5) -> float:
    """Half a unit of the last digit the publisher shows. A value shown as a whole number is read as rounded to one."""
    if dp == 0:
        return 0.0
    return half * (1.0 if float(pub).is_integer() else 10.0 ** -dp) + 1e-9


def published(session, inputs: list, compiler: Compiler | None = None) -> dict:
    """Served values on official rows against the field the publisher shows, per binding with a `reference.published`.
    -> per metric and side: rows, matches, mismatches, the worst difference, the share of games fully equal.
    A mismatch of the default call that the publisher's own call (reference.published.call) removes has the cause
    the binding names (formula_variant unless it says otherwise); one that stays is unknown."""
    c = compiler or session.layer.c
    half = params(session.repo).get("published_half_unit", 0.5)
    pub = published_blocks(inputs)
    out, causes = {}, Counter()
    bad_games, seen_games = set(), set()
    counting = {"rows": 0, "equal": 0, "metrics": 0}
    for mid, b in sorted(c.bindings.items()):
        ref = (b.get("reference") or {}).get("published")
        if not ref:
            continue
        for who, base in (("team", "team_game"), ("player", "player_game")):
            path = ref.get(who)
            if not path or base not in c.bases(mid):
                continue
            call = ref.get("call") or {}
            rows = {"default": session.metric(mid, base)}
            if call:
                rows["publisher_call"] = session.metric(mid, base, variant=call.get("variant"), parameters=call.get("parameters"))
            res, miss_games = {}, {}
            for name, ans in rows.items():
                m = mm = skipped = 0
                worst, bad = 0.0, set()
                for a in ans:
                    if not a.get("components") or a.get("box_source") != "official":
                        continue
                    block = pub.get((who, a["keys"]["game_id"], a["keys"]["team_id"] if who == "team" else a["keys"]["player_id"]))
                    pv = _dig(block, path) if block else None
                    if pv is None or a["value"] is None:
                        skipped += 1
                        continue
                    seen_games.add(a["keys"]["game_id"])
                    diff = abs(a["value"] * ref.get("scale", 1) - float(pv))
                    worst = max(worst, diff)
                    if diff <= published_tolerance(pv, ref.get("dp", 1), half):
                        m += 1
                    else:
                        mm += 1
                        bad.add(a["keys"]["game_id"])
                res[name] = {"n_rows": m + mm, "match": m, "mismatch": mm, "not_published_or_undefined": skipped, "max_abs_diff": round(worst, 6)}
                miss_games[name] = bad
            cause = None
            if call and res["default"]["mismatch"]:
                cause = str(ref.get("default_cause", "formula_variant")).split(":")[0]
                cause = {"source_definition": "formula_variant"}.get(cause, cause)
                causes[cause] += res["default"]["mismatch"]
            final_name = "publisher_call" if call else "default"
            if res[final_name]["mismatch"]:
                causes["unknown"] += res[final_name]["mismatch"]
            bad_games |= miss_games[final_name]
            if b.get("kind") == "count" and ref.get("dp", 1) == 0:
                counting["metrics"] += 1
                counting["rows"] += res["default"]["n_rows"]
                counting["equal"] += res["default"]["match"]
            out[f"{mid} ({who})"] = dict(res, default_mismatch_cause=cause, dp=ref.get("dp", 1), kind=b.get("kind"),
                                         reproduced_by=call or "default call")
    return {"per_binding": out, "bindings_compared": len(out), "mismatches_by_cause": dict(sorted(causes.items())),
            "counting_stats": dict(counting, share_equal=None if not counting["rows"] else counting["equal"] / counting["rows"]),
            "games_compared": len(seen_games), "games_fully_equal": len(seen_games - bad_games),
            "_games_not_equal": sorted(bad_games)}


# -------------------------------------------------------------------------------------- fold against the box
def fold_vs_official(official_session, fold_session, compiler: Compiler | None = None) -> dict:
    """The default call of every binding at the game grains on the official box and on the fold alone. A row both
    answer with a value is equal or differs; a difference has the cause box_vs_pbp and is counted per metric."""
    c = compiler or official_session.layer.c
    tol = params(official_session.repo)["value_abs_tolerance"]
    per, total = {}, Counter()
    for mid in sorted(c.bindings):
        for base in c.bases(mid):
            if base not in ("team_game", "player_game"):
                continue
            keys = GRAIN_KEYS[base]
            off = {tuple(a["keys"][k] for k in keys): a for a in official_session.metric(mid, base)
                   if a.get("components") and a.get("box_source") == "official" and a["value"] is not None}
            fold = {tuple(a["keys"][k] for k in keys): a for a in fold_session.metric(mid, base) if a.get("components") and a["value"] is not None}
            common = set(off) & set(fold)
            if not off:
                continue
            differ = [k for k in common if not _same(off[k]["value"], fold[k]["value"], tol)]
            row = {"official_rows": len(off), "rows_with_a_fold_value": len(common), "equal": len(common) - len(differ), "differ": len(differ),
                   "largest_abs_diff": round(max((abs(off[k]["value"] - fold[k]["value"]) for k in differ), default=0.0), 6)}
            per[f"{mid} ({'team' if base == 'team_game' else 'player'})"] = row
            total.update({"official_rows": row["official_rows"], "rows_with_a_fold_value": len(common), "equal": row["equal"], "differ": row["differ"]})
    return {"cause": "box_vs_pbp", "bindings": len(per), **dict(total), "per_binding": per}


# ------------------------------------------------------------------------------------------- the L4 values
def load_l4(root=None) -> dict:
    """{check name: [[our value, published value, match], ...]} of the private L4 reproduction, when held."""
    out = {}
    for f in sorted((held.private_root() if root is None else root).joinpath("processed", "stats_l4").glob("l4*_results.json")):
        try:
            out.update(json.loads(f.read_text(encoding="utf-8")).get("checks") or {})
        except (OSError, ValueError):
            continue
    return out


def _common(a: list, b: list, tol: float, whole_tol: float | None = None) -> int:
    """Pairs of two sorted lists of numbers that match within tol, walked in order. whole_tol: after that walk, a
    value of b that is a whole number and found no partner is paired with a left-over value of a within whole_tol
    (some L4 checks store the value already rounded to the whole number the publisher shows)."""
    i = j = n = 0
    left_a, left_b = [], []
    while i < len(a) and j < len(b):
        if abs(a[i] - b[j]) <= tol:
            n, i, j = n + 1, i + 1, j + 1
        elif a[i] < b[j]:
            left_a.append(a[i])
            i += 1
        else:
            left_b.append(b[j])
            j += 1
    if whole_tol is None:
        return n
    left_a, left_b = left_a + a[i:], [x for x in left_b + b[j:] if float(x).is_integer()]
    i = j = 0
    while i < len(left_a) and j < len(left_b):
        if abs(left_a[i] - left_b[j]) <= whole_tol:
            n, i, j = n + 1, i + 1, j + 1
        elif left_a[i] < left_b[j]:
            i += 1
        else:
            j += 1
    return n


def l4(session, l4_checks: dict, compiler: Compiler | None = None) -> dict:
    """The stored L4 values of a check (reference.l4 of a binding) against the served values on official rows.
    The L4 files keep values without their keys, so the two are compared as multisets: how many L4 values have a
    partner among the served values, to the decimals the L4 run kept (a whole L4 value is read as rounded).
    The L4 run covered the games held on 19 Oct 2026; the count is complete only for a session over those games.
    An L4 value without a partner is a difference of cause unknown until a cause is shown."""
    c = compiler or session.layer.c
    p = params(session.repo)
    tol = 0.5 * 10.0 ** -p.get("l4_stored_decimals", 3) + 1e-5
    out, lone = {}, 0
    for mid, b in sorted(c.bindings.items()):
        ref = b.get("reference") or {}
        name = ref.get("l4")
        if not name or name not in l4_checks:
            continue
        call = ref.get("l4_call") or {}
        player = "(player" in name or "player," in name or name.startswith(("M-PROF-013", "M-PASS-005", "M-REB-010", "M-DEF-120"))
        base = "player_game" if player else c.bases(mid)[0]
        if base not in c.bases(mid) or base not in ("team_game", "player_game"):
            continue
        ans = session.metric(mid, base, variant=call.get("variant"), parameters=call.get("parameters"))
        mine = sorted(a["value"] for a in ans if a.get("components") and a["value"] is not None and a.get("box_source") == "official")
        theirs = sorted(float(x[0]) for x in l4_checks[name] if x and x[0] is not None)
        n = _common(mine, theirs, tol, 0.5 + tol)
        out[f"{mid}: {name}"] = {"l4_values": len(theirs), "served_values": len(mine), "l4_with_a_partner": n}
        lone += len(theirs) - n
    return {"checks": len(out), "l4_values": sum(v["l4_values"] for v in out.values()), "l4_values_without_a_partner": lone, "per_check": out}
