"""The state fold of the play-by-play product (stream E, slice E1): play rows in, stored game state out.

Contract: config/state_machine.yaml and config/data_platform.yaml (block team_neutral). Plan: docs/build/STREAM_E.md.

What other slices call:
  fold_game(game, plays, machine)        -> Fold (transitions, segments, breaks, possessions, facts for the gate)
  game_gate(fold, params)                -> one game_gate_results row; passes_gate(row)
  as_of(segments, period, game_clock_s)  -> the stored state at a reading of the game clock
  focus_game(game, focus_team_id)        -> the game seen from one team (no default focus exists)
"""
from msu_alpha.state.adapter import neutral_game
from msu_alpha.state.fold import PASS, Fold, SegmentIndex, as_of, fold_game, fold_signature, instants
from msu_alpha.state.gate import GateParams, game_gate, load_gate_params, passes_gate, without_record_status
from msu_alpha.state.machine import Machine, load_machine
from msu_alpha.state.views import focus_game, focus_possession, focus_second, v_team_game

__all__ = ["PASS", "Fold", "GateParams", "Machine", "SegmentIndex", "as_of", "focus_game", "focus_possession",
           "focus_second", "fold_game", "fold_signature", "game_gate", "instants", "load_gate_params",
           "load_machine", "neutral_game", "passes_gate", "v_team_game", "without_record_status"]
