"""The numbers the engine uses that are not rules of the game, each with its source.

Two kinds. Limits of the body (how fast a player can move): read from the pack, never typed here. Errors of the
feed (how far a row's clock reading lies from the moment on video): measured on the project's own recordings, the
measurement named beside each value. A value marked `assumed` has no measurement yet and says what would replace it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from msu_alpha.geometry import EDITION

REPO = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Param:
    name: str
    value: float
    unit: str
    source: str
    kind: str = "measured"          # pack, measured, derived, assumed

    def __float__(self):
        return float(self.value)


@dataclass(frozen=True)
class Params:
    """All of them, by name. `Params.load()` reads the packs; the measured values are fixed below."""
    items: dict = field(default_factory=dict)

    def __getitem__(self, name) -> float:
        return float(self.items[name].value)

    def describe(self) -> list:
        return [vars(p) for p in self.items.values()]

    @classmethod
    def load(cls, repo=None) -> "Params":
        repo = Path(repo) if repo else REPO
        inv = yaml.safe_load((repo / "config" / "invariants.yaml").read_text(encoding="utf-8"))["constants"]
        rules = yaml.safe_load((repo / "config" / "vocab" / "rules_edition.yaml").read_text(encoding="utf-8"))
        court = next(e for e in rules["editions"] if e["rules_edition_id"] == EDITION)["court"]
        phys = inv["physics"]
        ps = [
            # ---- limits of the body (R-IV-13)
            Param("max_player_speed_mps", phys["max_player_speed_mps"], "m/s",
                  "config/invariants.yaml constants.physics.max_player_speed_mps (R-IV-13, a proposal to calibrate)",
                  "pack"),
            Param("max_player_accel_mps2", phys["max_player_accel_mps2"], "m/s^2",
                  "config/invariants.yaml constants.physics.max_player_accel_mps2 (R-IV-13, a proposal to calibrate)",
                  "pack"),
            Param("off_court_margin_m", 2.0, "m",
                  "assumed: how far past a boundary line a player in the game is still taken to stand (a throw-in, "
                  "a save, the bench side). Replaced by the measured spread of tracked foot points outside the lines",
                  "assumed"),
            # ---- the court (config/vocab/rules_edition.yaml, court block)
            Param("court_length_m", court["court_length_m"], "m", "config/vocab/rules_edition.yaml court.court_length_m",
                  "pack"),
            Param("court_width_m", court["court_width_m"], "m", "config/vocab/rules_edition.yaml court.court_width_m",
                  "pack"),
            Param("rim_centre_from_end_line_m", court["rim_centre_from_end_line_m"], "m",
                  "config/vocab/rules_edition.yaml court.rim_centre_from_end_line_m", "pack"),
            Param("free_throw_line_y_m", court["free_throw_line_far_edge_y_m"], "m",
                  "config/vocab/rules_edition.yaml court.free_throw_line_far_edge_y_m (rim frame)", "pack"),
            # ---- rules the engine counts with
            Param("players_on_court", inv["players_per_team_on_court"], "players",
                  "config/invariants.yaml constants.players_per_team_on_court", "pack"),
            Param("foul_out_count", inv["foul_out_count"], "fouls",
                  "config/invariants.yaml constants.foul_out_count (Rule 4-12.1)", "pack"),
            Param("bonus_team_foul", inv["bonus_team_foul"], "fouls", "config/invariants.yaml (Rule 8-2.1)", "pack"),
            Param("double_bonus_team_foul", inv["double_bonus_team_foul"], "fouls",
                  "config/invariants.yaml (Rule 8-2.2)", "pack"),
            # ---- clock error of the feed
            Param("clock_resolution_s", 1.0, "s", "the feed gives whole seconds (secondsRemaining)", "measured"),
            Param("sub_clock_tolerance_s", 3.0, "s",
                  "derived: three times the clock error of one keyed row, 1.05 s (results/live_state_test/"
                  "measured_sensors.json, summary.pbp_wallclock.entry_jitter.robust_sigma_single_entry_s, 5,135 row "
                  "pairs of 33 recordings). On development games 34 of the 46 acts found on the wrong side of the "
                  "player's own substitution lay within 3 s of it", "derived"),
            Param("act_before_row_s", 3.6, "s",
                  "derived, 95 %: a made field goal goes through the net at most this long before the moment the "
                  "game clock shows the row's reading. From the score change on the scorebug against the row's "
                  "clock second (2.5th percentile -1 s; measured_sensors.json, summary.score."
                  "made_fg_lag_vs_pbp_clock_s, n = 1,344) less the largest lag from net to scorebug, 2.6 s "
                  "(results/w3_intake/made_basket_lag.md, n = 10)", "derived"),
            Param("act_after_row_s", 6.5, "s",
                  "derived, 95 %: and at most this long after it (97.5th percentile 8 s less the smallest lag from "
                  "net to scorebug, 1.5 s). 31 of 1,375 tested makes were not on the scorebug within 15 s: for "
                  "them the interval does not hold", "derived"),
            Param("act_before_row_wide_s", 6.6, "s",
                  "derived, 99 % of the makes seen within 15 s (smallest measured lag -4 s less 2.6 s)", "derived"),
            Param("act_after_row_wide_s", 10.5, "s",
                  "derived, 99 % of the makes seen within 15 s (99.5th percentile 12 s less 1.5 s)", "derived"),
            Param("act_interval_measured_on", 1.0, "flag",
                  "the two intervals are measured on made field goals only. For every other act (miss, rebound, "
                  "foul, turnover, steal, block) the same interval is assumed until a labelled sample exists",
                  "assumed"),
        ]
        return cls({p.name: p for p in ps})


def reach_m(dt_s: float, v_max: float, a_max: float, speed_mps: float | None = None) -> float:
    """The largest distance a player can cover in dt seconds.

    With no known speed at the start the bound is v_max x dt (he may already be at full speed). With a known speed
    he first has to reach full speed at a_max: distance = v0 t + a t^2 / 2 up to the time he gets there, then
    v_max for the rest."""
    if dt_s <= 0:
        return 0.0
    if speed_mps is None:
        return v_max * dt_s
    v0 = max(0.0, min(float(speed_mps), v_max))
    t_a = (v_max - v0) / a_max
    if dt_s <= t_a:
        return v0 * dt_s + 0.5 * a_max * dt_s * dt_s
    return v0 * t_a + 0.5 * a_max * t_a * t_a + v_max * (dt_s - t_a)
