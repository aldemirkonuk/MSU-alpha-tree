"""The state machine and the rule constants, loaded once into an object (no module global).

Contract: config/state_machine.yaml (dimensions, transitions), config/invariants.yaml (constants) and one param of
config/data_platform.yaml (trip_clock_max_s, read by a context rule of the break classes). The fold reads from a
Machine only what it needs: which dimensions the play-by-play pass may write, what each transition type may change
and from which flow states it is allowed, and the numbers of the rules book.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
STATE_MACHINE_PATH = "config/state_machine.yaml"
INVARIANTS_PATH = "config/invariants.yaml"
PLATFORM_PATH = "config/data_platform.yaml"
TRIP_CLOCK_KEY = "team_neutral.params.trip_clock_max_s"
# What the fold stage declares as its config (cross_item.ids.config_hash): the whole machine, the constants block
# and the one param of the platform pack that a break context rule reads.
CONFIG_REFS = ((STATE_MACHINE_PATH, None), (INVARIANTS_PATH, ["constants"]), (PLATFORM_PATH, [TRIP_CLOCK_KEY]))

LIVE_FLOWS = frozenset({"S3", "S4", "S4a", "S4b", "S4c", "S5", "S6"})
# player_fouls is written per player (dimension key = player id). The play-by-play pass writes it with every foul.
PER_KEY_DIMENSIONS = ("player_fouls",)


class MachineError(ValueError):
    """The pack does not hold what the fold needs."""


@dataclass(frozen=True)
class Machine:
    transitions: dict            # ttype -> {"allowed_from": "any" | tuple of flow states, "changes": "all" | frozenset}
    pbp_dims: frozenset          # dimensions stored as segments that the play-by-play pass can write
    constants: dict              # config/invariants.yaml, block constants
    version: str
    trip_clock_max_s: int = 3    # config/data_platform.yaml, team_neutral.params (ALG-TN-6 step 5)

    # ---- the numbers the typer reads, each from the pack ----
    @property
    def players_on_court(self) -> int:
        return int(self.constants["players_per_team_on_court"])

    @property
    def half_length_s(self) -> int:
        return int(self.constants["half_length_s"])

    @property
    def extra_period_length_s(self) -> int:
        return int(self.constants["extra_period_length_s"])

    @property
    def regulation_periods(self) -> int:
        return 2                 # two halves (Rule 5-6.1); every later period is an extra period

    def period_length_s(self, period: int) -> int:
        return self.half_length_s if period <= self.regulation_periods else self.extra_period_length_s

    @property
    def clock_stops_after_fg_at_or_below_ds(self) -> int:
        return int(round(float(self.constants["game_clock_stop_after_fg_at_or_below_s"]) * 10))

    @property
    def bonus_team_foul(self) -> int:
        return int(self.constants["bonus_team_foul"])

    @property
    def double_bonus_team_foul(self) -> int:
        return int(self.constants["double_bonus_team_foul"])

    @property
    def timeouts(self) -> dict:
        return self.constants["timeouts"]["at_least_3_media"]

    def spec(self, ttype: str) -> dict:
        return self.transitions[ttype]


def build_machine(sm: dict, constants: dict, trip_clock_max_s: int = 3) -> Machine:
    """A Machine from the parsed pack. Raises when a part the fold reads is missing."""
    try:
        dims = sm["dimensions"]
        pbp = {d for d, spec in dims.items() if spec.get("stored") == "segment" and "pbp" in spec.get("sources", [])}
        pbp.update(PER_KEY_DIMENSIONS)
        transitions = {}
        for ttype, spec in sm["transitions"].items():
            allowed, changes = spec["allowed_from"], spec["changes"]
            transitions[ttype] = {
                "allowed_from": allowed if isinstance(allowed, str) else tuple(allowed),
                "changes": changes if isinstance(changes, str) else frozenset(changes),
            }
        for name in ("players_per_team_on_court", "half_length_s", "extra_period_length_s", "bonus_team_foul",
                     "double_bonus_team_foul", "game_clock_stop_after_fg_at_or_below_s", "timeouts"):
            constants[name]
        constants["timeouts"]["at_least_3_media"]["to30_per_game"]
    except (KeyError, TypeError) as e:
        raise MachineError(f"the state-machine pack lacks {e}") from None
    return Machine(transitions=transitions, pbp_dims=frozenset(pbp), constants=constants,
                   version=str(sm.get("version")), trip_clock_max_s=int(trip_clock_max_s))


def load_machine(repo=None) -> Machine:
    """Reads the three packs. Costs a YAML parse: load once and pass the Machine on (fold_game takes it)."""
    repo = Path(repo) if repo else REPO
    sm = yaml.safe_load((repo / STATE_MACHINE_PATH).read_text(encoding="utf-8"))
    constants = yaml.safe_load((repo / INVARIANTS_PATH).read_text(encoding="utf-8"))["constants"]
    platform = yaml.safe_load((repo / PLATFORM_PATH).read_text(encoding="utf-8"))
    try:
        trip = platform["team_neutral"]["params"]["trip_clock_max_s"]["value"]
    except (KeyError, TypeError) as e:
        raise MachineError(f"the platform pack lacks {e}") from None
    return build_machine(sm, constants, trip)
