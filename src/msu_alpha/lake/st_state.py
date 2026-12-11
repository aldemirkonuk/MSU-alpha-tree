"""Stages state_fold and game_gate: events -> state_transitions and state_segments; events -> game_gate_results.

The whole game is folded by msu_alpha.state (slice E1), in canonical row order: the result does not depend on the
order the rows came in. The gate folds the game again from the same events; a value computed downstream of a table
is never written back into it (rule X-15)."""
from __future__ import annotations

from msu_alpha.lake import keys
from msu_alpha.lake.st_events import source_row
from msu_alpha.state import fold as fold_mod
from msu_alpha.state import gate as gate_mod
from msu_alpha.state import machine as machine_mod

# what the fold reads of an event: no position in the file and no order index (the fold orders the rows itself)
FOLD_COLS = ("event_id", "source_play_id", "occurrence", "period", "seconds_remaining", "play_type", "side",
             "home_score", "away_score", "scoring_play", "shooting_play", "score_value", "play_text", "participant_ids",
             "floor_home", "floor_away", "floor_unknown")
GAME_COLS = ("game_id", "home_score", "away_score")
FOLD_CONFIG = [(p, list(k) if k else None) for p, k in machine_mod.CONFIG_REFS]
# the gate keeps the pack version it was read from, so the key is declared with the rest
GATE_CONFIG = FOLD_CONFIG + [(p, list(k) + ["version"]) for p, k in gate_mod.CONFIG_REFS]
_C = {}


def machine(repo):
    ck = ("machine", str(repo))
    if ck not in _C:
        _C[ck] = machine_mod.load_machine(repo)
    return _C[ck]


def gate_params(repo):
    ck = ("gate", str(repo))
    if ck not in _C:
        _C[ck] = gate_mod.load_gate_params(repo)
    return _C[ck]


def fold_of(ctx):
    """The fold of the bound events, once per pipeline run of a game."""
    if "fold" not in ctx.cache:
        ctx.cache["fold"] = fold_mod.fold_game(ctx.game, [source_row(e) for e in ctx.rows["events"]],
                                               machine(ctx.repo), "canonical")
    return ctx.cache["fold"]


def fold_inputs(ctx):
    g = ctx.game
    return [("events", keys.slice_hash(ctx.rows["events"], FOLD_COLS, ["event_id"]), ctx.src("events")),
            ("games", keys.content_hash({k: g[k] for k in GAME_COLS}), ctx.src("games"))]


def fold_run(ctx):
    f = fold_of(ctx)
    counts = {"breaks": sum(f.breaks.values()), "untyped_transitions": f.checks["untyped_transitions"],
              "segment_breaks": f.checks["segment_breaks"], "view_cells_differ": f.checks["view_cells_differ"],
              "final_score_equal": bool(f.checks["final_score_equal"])}
    return {"state_transitions": f.transitions, "state_segments": f.segments}, counts


def gate_inputs(ctx):
    g = ctx.game
    return [("events", keys.slice_hash(ctx.rows["events"], FOLD_COLS, ["event_id"]), ctx.src("events")),
            ("state_transitions", ctx.keys["state_transitions"], ctx.src("state_transitions")),
            ("games", keys.content_hash({k: g[k] for k in GAME_COLS}), ctx.src("games"))]


def gate_run(ctx):
    row = gate_mod.game_gate(fold_of(ctx), gate_params(ctx.repo))
    row["state_version"] = keys.state_version(ctx.keys["state_transitions"])
    return {"game_gate_results": [row]}, {"pbp_status": row["pbp_status"], "lineup_status": row["lineup_status"]}
