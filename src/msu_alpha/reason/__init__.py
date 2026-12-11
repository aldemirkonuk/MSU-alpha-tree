"""The game reasoning engine (stream F): the countable truths of one game as constraints for the vision layers.

    from msu_alpha.reason import load_game, discover
    engine = load_game(game)                    # raises GateFailed when the game fails the game-quality gate
    engine.on_court(team, t)                    # the five of a team, or the candidates
    engine.same_ten_window(t)                   # the live window between two stops: nobody enters or leaves
    engine.state(t)                             # score, fouls, timeouts, possession, arrow, bonus, with the rule
    engine.anchors(t0, t1)                      # rows that name a player at a clock reading (and a place)
    engine.unaccounted(seen_locked, t)          # who must be on the court but is not among the locked tracks
    engine.reachable(xy, dt)                    # where a player can be dt seconds after he was last seen
    engine.contradictions(observations)         # claims of the vision layer that the rules exclude

Plan, guarantees and acceptance numbers: docs/build/STREAM_F.md.
"""
from msu_alpha.reason.anchors import Anchor
from msu_alpha.reason.engine import (Contradiction, GameEngine, GateFailed, Reach, SameTen, State, Unaccounted,
                                     load_game)
from msu_alpha.reason.loader import HeldGame, discover
from msu_alpha.reason.oncourt import CANDIDATES, CERTAIN, UNKNOWN, Lineup
from msu_alpha.reason.params import Params
from msu_alpha.reason.statefold import FOLD_USED, Packs, fold_state

__all__ = ["Anchor", "CANDIDATES", "CERTAIN", "Contradiction", "FOLD_USED", "GameEngine", "GateFailed", "HeldGame",
           "Lineup", "Packs", "Params", "Reach", "SameTen", "State", "UNKNOWN", "Unaccounted", "discover",
           "fold_state", "load_game"]
