"""Slice E1: what the census measures on one game (the production fold against the reference fold).

One game costs: the reference fold twice (rows as the file gives them; rows in the canonical order), the production
fold on the same two inputs, then on the canonical order a second run, a run with every team label and team id
replaced, a run on shuffled rows, the mirror test and the focus views.

The result holds counts and the game code only. tools/product/e1_census.py runs this over every held game; the
tests of tests/state_prod/ use `compare` and `measure`.

This is a tool, not production code: it imports the reference prototypes (the oracle). src/ never imports it.
"""
from __future__ import annotations

import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (REPO / "src", REPO / "tools" / "specgen" / "platform", REPO / "tools" / "state"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from msu_alpha import state as S  # noqa: E402
from msu_alpha.lake import held  # noqa: E402
from msu_alpha.state import adapter, possessions as PO, symmetry as Y, views as V  # noqa: E402

FIRST_BATCH = 37                       # the games of the plan (codes P01 to P37), split on 4 Dec 2026
SHUFFLE_SEED = 20261203
_CTX = {}


def code_number(code: str) -> int:
    return int(code[1:])


# ------------------------------------------------------------------------------------------- the oracle (tools)
def oracle():
    """The reference prototype, loaded once per process."""
    if "oracle" not in _CTX:
        import dplib as D
        import fold_all as F
        pack = D.load_pack()
        _CTX["oracle"] = (F, F.gate_params(pack), F.break_classes(pack))
    return _CTX["oracle"]


def production():
    if "prod" not in _CTX:
        _CTX["prod"] = (S.load_machine(), S.load_gate_params())
    return _CTX["prod"]


def _norm(o):
    return json.loads(json.dumps(o, sort_keys=True, default=list))


def compare(o, og, p, pg) -> dict:
    """Parts of a reference fold (o, gate row og) and a production fold (p, gate row pg) that differ.
    {} = equal in every part. rows: cells of transitions and segments that differ, by table and column."""
    out = {}
    cells = Y.diff_rows(o.transitions, o.segments, p.transitions, p.segments)
    if cells:
        out["rows"] = dict(sorted(cells.items()))
    for name, a, b in (("transitions", o.transitions, p.transitions), ("segments", o.segments, p.segments),
                       ("breaks", dict(o.breaks), dict(p.breaks)), ("notes", dict(o.notes), dict(p.notes)),
                       ("where", o.where, p.where), ("checks", o.checks, p.checks),
                       ("adapter", o.adapter, {k: p.adapter.get(k) for k in o.adapter}),
                       ("possessions", o.poss, p.poss), ("snapshots", o.snapshots, p.snapshots),
                       ("gate_row", og, pg)):
        if _norm(a) != _norm(b):
            out[name] = True
    return out


def _fold_part(f, gate_row) -> dict:
    """Public-safe counts of one production fold."""
    c = f.checks
    return {"transitions": c["transitions"], "transitions_inferred": c["transitions_inferred"],
            "segments": c["segments"], "view_cells": c["view_cells"], "view_cells_differ": c["view_cells_differ"],
            "untyped_transitions": c["untyped_transitions"],
            "transitions_outside_listed_dimensions": c["transitions_outside_listed_dimensions"],
            "segment_breaks": c["segment_breaks"], "final_score_equal": c["final_score_equal"],
            "ended_in_final": c["ended_in_final"],
            "side_credited_rows": f.adapter["side_credited_rows"],
            "side_credited_rows_without_a_side": f.adapter["side_credited_rows_without_a_side"],
            "floor_placed_by_default": f.adapter["floor_placed_by_default"],
            "minority_side_share": round(f.adapter["minority_side_share"], 6),
            "gate": {k: v for k, v in gate_row.items() if k not in ("game_id", "pass")},
            "break_kinds": dict(sorted(f.breaks.items())),
            "possessions": sum(1 for q in f.poss if q["side"] in PO.SIDES),
            "possession_diff_per_group": {str(k): v for k, v in PO.possession_balance(f.poss)["per_group"].items()},
            "points_outside_a_possession": sum(q["points_home"] + q["points_away"] for q in f.poss
                                               if q["side"] not in PO.SIDES),
            "points_in_possessions_equal_final": (sum(q["points_home"] for q in f.poss),
                                                  sum(q["points_away"] for q in f.poss))
            == (f.game["home_score"], f.game["away_score"]),
            "ord03_rows_moved": f.notes.get("ORD-03 rows moved inside an instant", 0)}


def _symmetry_part(game, record, plays, f, machine, row_order) -> dict:
    """Second run, recoded run, mirror test and focus views of one production fold (ALG-TN-3, ALG-TN-5)."""
    sig = S.fold_signature(f)
    again = S.fold_signature(S.fold_game(game, plays, machine, row_order))
    rg, rp = Y.recode(record, plays)
    recoded = S.fold_signature(S.fold_game(adapter.neutral_game(rg), rp, machine, row_order))
    gm, pm = Y.mirror_input(game, plays)
    fm = S.fold_game(gm, pm, machine, row_order)
    exp_tr, exp_sg = Y.mirror_rows(f.transitions, f.segments)
    mdiff = Y.diff_rows(exp_tr, exp_sg, fm.transitions, fm.segments)
    if dict(fm.breaks) != dict(f.breaks):
        mdiff["breaks.<counter>"] += 1
    inst, inst_m = S.instants(f), S.instants(fm)
    views = Counter()
    total = game["home_score"] + game["away_score"]
    inst_total = {(r["period"], r["game_clock_s"]): r["score_home"] + r["score_away"] for r in inst}
    built = {}
    for team in (game["home_team_id"], game["away_team_id"]):
        fg, fp, fs = V.focus_game(game, team), V.focus_possession(game, f.poss, team), V.focus_second(game, inst, team)
        built[team] = (fg, fp, fs)
        views["views"] += 1
        for a, b, skip in ((fg, V.focus_game(gm, team), V.MIRRORED_FOCUS_COLUMNS),
                           (fp, V.focus_possession(gm, fm.poss, team), ()), (fs, V.focus_second(gm, inst_m, team), ())):
            d, n = Y.cells_differ(a, b, skip)
            views["mirror_cells_differ"] += d
            views["cells"] += n
        views["mirror_cells_differ"] += sum(
            1 for a, b in zip(fg, V.focus_game(gm, team)) for k in V.MIRRORED_FOCUS_COLUMNS
            if b[k] != (a[k] if a[k] == "neutral" else Y.swap_side(a[k])))
        views["sum_rule_rows"] += len(fg) + len(fs)
        views["sum_rule_broken"] += sum(1 for r in fg if r["score_focus"] + r["score_other"] != total)
        views["sum_rule_broken"] += sum(1 for r in fs if r["score_focus"] + r["score_other"]
                                        != inst_total[(r["period"], r["game_clock_s"])])
    if game["home_team_id"] != game["away_team_id"] and len(built) == 2:
        for a, b in zip(built[game["home_team_id"]], built[game["away_team_id"]]):
            views["swap_cells_differ"] += Y.cells_differ(V.swap_focus_other(a), b)[0]
    try:
        V.focus_game(game, None)
    except ValueError:
        views["no_focus_refused"] = 1
    views["absent_team_rows"] = (len(V.focus_game(game, -1)) + len(V.focus_possession(game, f.poss, -1))
                                 + len(V.focus_second(game, inst, -1)))
    names = ("views", "cells", "mirror_cells_differ", "swap_cells_differ", "sum_rule_rows", "sum_rule_broken",
             "no_focus_refused", "absent_team_rows")
    return {"second_run_equal": again == sig, "recoded_equal": recoded == sig,
            "mirror_cells_differ": sum(mdiff.values()), "mirror_differ_by_column": dict(sorted(mdiff.items())),
            "focus": {k: views[k] for k in names}}


def measure(code: str, record: dict, plays: list, both_orders_in_full: bool = False) -> dict:
    """Everything the census measures on one game. Counts and the code only: nothing private in the result."""
    F, oparams, oclasses = oracle()
    machine, gp = production()
    game = adapter.neutral_game(record)
    final = held.is_final(record)           # without a final score no view and no mirror can be built
    out = {"code": code, "pbp_rows": len(plays), "neutral_site": game["neutral_site"], "record_is_final": final}
    folds = {}
    for order in ("as_given", "canonical"):
        src = plays if order == "as_given" else adapter.order_rows(plays, "canonical")[0]
        o_err = p_err = o = p = og = pg = None
        t0 = time.perf_counter()
        try:
            o = F.fold_game(game, src)
            og = F.game_gate(o, o.poss, oparams, oclasses)
        except Exception as e:                              # a game the reference cannot read
            o_err = type(e).__name__
        t1 = time.perf_counter()
        try:
            p = S.fold_game(game, plays, machine, row_order=order)
            pg = S.game_gate(p, gp)
        except Exception as e:
            p_err = type(e).__name__
        t2 = time.perf_counter()
        part = {"reference_error": o_err, "production_error": p_err, "reference_s": round(t1 - t0, 4),
                "production_s": round(t2 - t1, 4)}
        if o is not None and p is not None:
            diff = compare(o, og, p, pg)
            part.update(equal=not diff, differs_in=diff, signature_equal=F.fold_signature(o) == S.fold_signature(p),
                        cells_differ=sum((diff.get("rows") or {}).values()))
        else:
            part.update(equal=(o_err is not None and o_err == p_err), differs_in={}, signature_equal=None,
                        cells_differ=None)
        if p is not None:
            part.update(_fold_part(p, pg))
            folds[order] = (p, pg)
        out[order] = part
    if "canonical" in folds:
        f, pg = folds["canonical"]
        t0 = time.perf_counter()
        S.fold_game(game, plays, machine)                   # timed alone: the fold of one game, packs loaded
        out["fold_s"] = round(time.perf_counter() - t0, 4)
        out["periods"] = f.checks["periods"]
        if final:
            out["canonical"].update(_symmetry_part(game, record, plays, f, machine, "canonical"))
        shuffled = list(plays)
        random.Random(f"{SHUFFLE_SEED}|{code}").shuffle(shuffled)      # the whole file, not only inside a second
        out["shuffled_equal"] = S.fold_signature(S.fold_game(game, shuffled, machine)) == S.fold_signature(f)
        out["canonical_equals_as_given"] = ("as_given" in folds and
                                            S.fold_signature(folds["as_given"][0]) == S.fold_signature(f))
        out["status_canonical_equals_as_given"] = ("as_given" in folds and all(
            folds["as_given"][1][k] == pg[k] for k in ("pbp_status", "lineup_status")))
        id_rows = [r for r in plays if r.get("isHomeTeam") is not None and r.get("teamId") is not None]
        out["side_rows_with_team_id"] = len(id_rows)
        out["side_rows_team_id_disagrees"] = sum(1 for r in id_rows
                                                 if (r["teamId"] == game["home_team_id"]) != r["isHomeTeam"])
        vtg = V.v_team_game(game)
        out["team_rows"] = len(vtg)
        out["site_rule_holds"] = [r["site"] for r in vtg] == (["neutral", "neutral"] if game["neutral_site"]
                                                              else ["home", "away"])
    if both_orders_in_full and final and "as_given" in folds:
        out["as_given"].update(_symmetry_part(game, record, plays, folds["as_given"][0], machine, "as_given"))
    return out
