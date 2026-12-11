"""The one door between the reasoning engine and the state fold.

The engine does not fold: the countable state (score, period, fouls, timeouts, possession, arrow) is the walk of
the project's state machine (config/state_machine.yaml), run by the production fold of stream E
(src/msu_alpha/state/). `fold_state` is the only function of this package that calls it, so a change of the fold's
interface is a change of this file and nothing else.

What the engine takes from the fold:
  rows         the neutral play rows in the order the walk read them (canonical order, then ORD-03 inside a clock
               reading: the result does not depend on the order the source returned)
  transitions  the typed transitions, each with the state after it (the walk's snapshot)
  gate         the game-quality gate row (config/data_platform.yaml, ALG-TN-4)
A game that fails the gate, or has no record, gives no engine output (GateFailed).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from msu_alpha.state import fold_game, game_gate, load_gate_params, load_machine, neutral_game, passes_gate
from msu_alpha.state.gate import without_record_status

FOLD_USED = "msu_alpha.state.fold.fold_game (production fold of stream E, slice E1), row_order canonical"


class GateFailed(ValueError):
    """The game does not pass the game-quality gate: the engine gives nothing for it."""

    def __init__(self, status: str, lineup_status: str = "missing"):
        super().__init__(f"game gate: {status}")
        self.status = status
        self.lineup_status = lineup_status


@dataclass
class Packs:
    """The packs the fold reads, loaded once (a YAML parse of large files)."""
    machine: object
    gate_params: object
    rule_names: dict = field(default_factory=dict)     # transition type -> its name in config/state_machine.yaml

    @classmethod
    def load(cls, repo=None) -> "Packs":
        import yaml
        from pathlib import Path
        from msu_alpha.state import machine as machine_mod
        root = Path(repo) if repo else machine_mod.REPO
        sm = yaml.safe_load((root / machine_mod.STATE_MACHINE_PATH).read_text(encoding="utf-8"))
        names = {k: str(v.get("name") or k) for k, v in sm["transitions"].items()}
        return cls(load_machine(repo), load_gate_params(repo), names)


@dataclass
class StateFold:
    game: dict                                   # the neutral game row (ids, the two scores, the site flag)
    rows: list = field(repr=False)               # neutral rows, in walk order
    transitions: list = field(repr=False)        # dict rows of the fold
    snapshots: list = field(repr=False)          # state after each transition
    gate: dict = field(default_factory=dict)
    breaks: dict = field(default_factory=dict)
    notes: dict = field(default_factory=dict)
    where: dict = field(repr=False, default_factory=dict)    # break kind -> indexes into rows
    machine: object = field(repr=False, default=None)


def fold_state(record: dict | None, plays: list, packs: Packs | None = None, check_gate: bool = True) -> StateFold:
    """Game record and the rows of one pull -> the state walk. Raises GateFailed when the gate does not pass
    (check_gate=False returns the fold with its gate row all the same: for reports of what failed)."""
    if record is None or record.get("homePoints") is None or record.get("awayPoints") is None:
        row = without_record_status()
        if check_gate:
            raise GateFailed(row["pbp_status"], row["lineup_status"])
        return StateFold({}, [], [], [], row)
    packs = packs or Packs.load()
    fold = fold_game(neutral_game(record), plays, packs.machine)
    row = game_gate(fold, packs.gate_params)
    if check_gate and not passes_gate(row):
        raise GateFailed(row["pbp_status"], row["lineup_status"])
    return StateFold(fold.game, fold.plays, fold.transitions, fold.snapshots, row, dict(fold.breaks),
                     dict(fold.notes), {k: list(v) for k, v in fold.where.items()}, packs.machine)
