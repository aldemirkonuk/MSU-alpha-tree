"""Coverage of the registry by the bindings of slice E3: every entry of the slice in exactly one class.

served               the id has a binding that is not stale. `in_part` says the binding leaves variants of the entry
                     unserved; each of them names what it waits on (the binding's not_served list).
waits_on_table       not served: an input of the entry is a table or a column the lake does not hold yet. The row
                     names every missing table.column, or the table a hand-written note names (WAITS).
waits_on_source      not served: the entry needs a source that is not held (an external input, or nothing internal).
inputs_held          not served although every listed input is held and no note says why. Counted, never hidden.

An input is held when its table is served by a view of the session and the view has the column. The registry lists
the inputs of every variant of an entry, so this is a strict test: an entry can be served in its box form while an
input of another variant is missing (then it is served in part).
"""
from __future__ import annotations

import re
from collections import Counter

from msu_alpha.lake.bindings import Compiler
from msu_alpha.metrics import registry, stages

CLASSES = ("served", "waits_on_table", "waits_on_source", "inputs_held")
# registry table -> the views of the session that hold its columns
TABLE_VIEWS = {"team_box": ("v_team_game_x",), "player_box": ("v_player_game_x",), "games": ("v_game", "v_team_game_x"),
               "possessions": ("v_possession",), "chances": ("v_chance",), "lineup_stints": ("v_lineup_stint",),
               "events": ("v_event",)}
# tables of this slice that are stored and not yet read by a view: their stored columns are held
STORED = stages.EVENT_TABLES
# registry column -> the name the session serves it under
ALIASES = {("team_box", "possessions_source"): "possessions_source", ("games", "attendance"): "attendance",
           ("player_box", "starter"): "starter", ("player_box", "ejected"): "ejected",
           ("player_box", "ortg_source"): "ortg_source", ("player_box", "usage_source"): "usage_source"}
# Tables the registry names that no stage builds yet, and what each waits on.
NOT_BUILT = {
    "state_second": "a stage that expands the fold to one row per second (score, margin, fouls, bonus, timeouts)",
    "foul_state": "the foul counts per player and team by time, from the fold",
    "rosters": "the roster files of the licensed source, not held (class year, height, position, transfer origin)",
    "players": "the player master of the licensed source, not held",
    "teams": "the team master with division and conference by date, not held",
    "venues": "the venue master (capacity, elevation), not held",
    "ratings_snapshots": "opponent-adjusted ratings: they need every Division I game in the lake (37 games are built)",
    "profile_snapshots": "player and team profiles by date: they need the season of every game in the lake",
    "predictions": "model outputs of slice E4",
    "pregame_cards": "the pre-game card of a later slice",
    "team_game_context": "rest, travel and schedule context: needs the full schedule and the venue master",
    "player_game_context": "age and status by game: needs the roster files",
    "game_officials": "the officials of a game: no held file lists them",
    "officials": "the officials master: not held",
    "availability": "availability reports: not held",
    "market_snapshots": "market prices by time: the market store of another stream",
    "possession_value": "expected points of a possession: a model of a later slice",
    "transition_phases": "transition phases: read from video",
    "load_stint_bins": "movement load: read from video",
    "accel_efforts": "movement efforts: read from video",
    "id_crosswalk": "the id crosswalk across sources: not built",
    "simulation_runs": "the simulation engine of a later slice",
    "run_requirement_results": "results of requirement runs: not stored in the lake",
}
# Entries whose listed inputs are all held and that are still not served: what each really waits on.
LEAGUE = "a league table over every Division I team-game of the season (the lake holds 37 games)"
WAITS = {
    "M-DEF-126": ("waits_on_table", LEAGUE + ": division points per possession and pace"),
    "M-IMP-023": ("waits_on_source", "Box Plus-Minus (M-IMP-022), which is not served: its coefficients are fitted on league data not held"),
    "M-IMP-025": ("waits_on_source", "Box Plus-Minus (M-IMP-022), which is not served"),
    "M-IMP-026": ("waits_on_source", "Box Plus-Minus (M-IMP-022), which is not served"),
    "M-IMP-042": ("waits_on_table", LEAGUE + ": league totals and league pace"),
    "M-IMP-050": ("waits_on_table", LEAGUE + ": division points per game and pace"),
    "M-IMP-051": ("waits_on_table", LEAGUE + ": division points per possession"),
    "M-IMP-052": ("waits_on_table", LEAGUE + ": division points per possession"),
    "M-IMP-053": ("waits_on_table", LEAGUE + ": offensive and defensive win shares (M-IMP-051, M-IMP-052)"),
    "M-IMP-074": ("waits_on_table", LEAGUE + ": league rating before the tip"),
    "M-PROF-015": ("waits_on_table", LEAGUE + ": league pace"),
    "M-PROF-044": ("waits_on_table", LEAGUE + ": league pace"),
    "M-PROF-049": ("waits_on_table", "a rank inside the team and season: the binding contract has no rank; needs a player-season table"),
    "M-PROF-069": ("waits_on_source", "a decay parameter fitted to predict the next game: no fit in this slice"),
    "M-SHOOT-053": ("waits_on_table", LEAGUE + ": league shooting percentages"),
    "M-SHOOT-054": ("waits_on_table", LEAGUE + ": league points per shot and true shooting"),
    "M-SIT-081": ("waits_on_table", "every game of the team's schedule in order: a session over one set of the split has gaps"),
    "M-TEFF-014": ("waits_on_table", LEAGUE + ": a fit over the offences and defences of the season"),
    "M-TEFF-016": ("waits_on_table", LEAGUE + ": league pace"),
    "M-TEFF-027": ("waits_on_table", LEAGUE),
    "M-TEFF-032": ("waits_on_table", LEAGUE + ": Division I mean and spread of each factor, and fitted weights"),
    "M-TEFF-033": ("waits_on_table", LEAGUE + ": opponent averages of each factor"),
    "M-FOUL-142": ("waits_on_table", LEAGUE + ": the home and road means of the league"),
    "M-SIT-023": ("waits_on_table", "score_events is stored; an event-grain view over it with a running sum is not written"),
    "M-SIT-024": ("waits_on_table", "score_events is stored; an event-grain view over it with a running sum is not written"),
    "M-SIT-026": ("waits_on_table", "score_events is stored; a team-game table of runs (team_game_flow) is not built"),
    "M-SIT-027": ("waits_on_table", "score_events is stored; a team-game table of runs (team_game_flow) is not built"),
    "M-SIT-028": ("waits_on_table", "score_events is stored; a team-game table of runs (team_game_flow) is not built"),
    "M-SIT-029": ("waits_on_table", "score_events is stored; a team-game table of runs (team_game_flow) is not built"),
}
_INPUT = re.compile(r"^([a-z][a-z0-9_]*)\.([a-z_][a-z0-9_]*)")


def held_columns(compiler: Compiler) -> dict:
    """{registry table: the set of column names the session holds for it}."""
    out = {t: set().union(*(compiler.cols_by_view.get(v, []) for v in vs)) for t, vs in TABLE_VIEWS.items()}
    for t in STORED:
        out[t] = {c for c, _ in stages.TABLES_X[t]["columns"]}
    return out


def classify(reg=None, compiler: Compiler | None = None) -> dict:
    """{metric id: {class, in_part, missing, why, tier, category}} for every entry of the slice."""
    reg = reg or registry.load()
    c = compiler or registry.compiler()
    held = held_columns(c)
    out = {}
    for mid in registry.scope(reg):
        m = reg.by_id[mid]
        inputs = [str(i) for i in m.get("inputs") or []]
        internal = [(x.group(1), x.group(2)) for x in (_INPUT.match(i) for i in inputs) if x and x.group(1) != "external"]
        external = [i for i in inputs if i.startswith("external:")]
        missing = sorted({f"{t}.{col}" for t, col in internal if col not in held.get(t, ()) and ALIASES.get((t, col)) not in held.get(t, ())})
        row = {"tier": m.get("data_tier"), "category": m.get("category"), "in_part": False, "missing": [], "why": None}
        b = c.bindings.get(mid)
        if b is not None and not c.stale(mid):
            row.update({"class": "served", "in_part": bool(b.get("not_served")) or bool(missing),
                        "missing": list(b.get("not_served") or []) + [f"input of another variant not held: {x}" for x in missing]})
        elif mid in WAITS:
            row.update({"class": WAITS[mid][0], "why": WAITS[mid][1]})
        elif not internal:
            row.update({"class": "waits_on_source", "missing": external or inputs, "why": "no input of the entry is a table of the lake"})
        elif missing:
            tables = sorted({x.split(".")[0] for x in missing})
            row.update({"class": "waits_on_table", "missing": missing,
                        "why": "; ".join(f"{t}: {NOT_BUILT[t]}" if t in NOT_BUILT else f"{t}: the column is not held" for t in tables)})
        else:
            row.update({"class": "inputs_held", "why": "every listed input is held; no binding is written and no note says why"})
        out[mid] = row
    return out


def summary(rows: dict) -> dict:
    """Counts of a classification: by class, by tier, the most needed missing tables, the entries served in part."""
    by_class = Counter(r["class"] for r in rows.values())
    by_tier = {}
    for r in rows.values():
        by_tier.setdefault(r["tier"], Counter())[r["class"]] += 1
    tables = Counter()
    for r in rows.values():
        if r["class"] == "waits_on_table":
            tables.update({x.split(".")[0] for x in r["missing"]})
    unnamed = [m for m, r in rows.items() if r["class"] != "served" and not (r["missing"] or r["why"])]
    return {"entries": len(rows), "classes": list(CLASSES), "by_class": {k: by_class[k] for k in CLASSES},
            "every_entry_in_exactly_one_class": sum(by_class[k] for k in CLASSES) == len(rows),
            "by_tier": {t: {k: c[k] for k in CLASSES} for t, c in sorted(by_tier.items())},
            "served": by_class["served"], "served_in_full": sum(1 for r in rows.values() if r["class"] == "served" and not r["in_part"]),
            "served_in_part": sum(1 for r in rows.values() if r["class"] == "served" and r["in_part"]),
            "not_served_without_a_named_table_or_source": len(unnamed),
            "most_needed_missing_tables": [{"table": t, "entries": n} for t, n in tables.most_common(12)]}
