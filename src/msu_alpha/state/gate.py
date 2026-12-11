"""Break classes and the game-quality gate (config/data_platform.yaml, ALG-TN-4 and ALG-TN-6).

A break is a place where the play rows and the state machine disagree. Every break kind has one class in the pack
(team_neutral.break_classes). The gate reads the counts of a fold and gives the game two statuses: pbp_status and
lineup_status. A game that does not pass is used by no product.

The caps and the class table come from the pack and from nowhere else. A kind outside the table is unclassified
and is counted against the game.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from msu_alpha.state.adapter import NO_SIDE_TYPES, other  # noqa: F401  (NO_SIDE_TYPES is part of the gate's contract)
from msu_alpha.state.possessions import POS01, POS02, possession_balance
from msu_alpha.state.typer import FOUL_TYPES, TIMEOUT_TYPES

REPO = Path(__file__).resolve().parents[3]
PLATFORM_PATH = "config/data_platform.yaml"
PARAM_NAMES = ("gate_min_minority_side_share", "gate_possession_diff_max", "gate_max_spec_fault_breaks",
               "gate_max_source_gap_breaks", "gate_max_lineup_breaks", "gate_max_clock_gap_s")
# What the gate stage declares as its config (cross_item.ids.config_hash).
CONFIG_REFS = ((PLATFORM_PATH, [f"team_neutral.params.{n}" for n in PARAM_NAMES] + ["team_neutral.break_classes"]),)

PASSING = ("ok", "ok_with_gaps")
# stopped before the break caps (steps 2 to 5 of the gate), or nothing to fold
GATE_FAIL = ("missing", "missing_record", "broken_attribution", "broken_coverage", "broken_score")
MACHINE_GATE = "machine_gate"
LIN01 = "LIN-01 on-floor label that maps to neither side (player left out)"

# context suffixes of ALG-TN-6 step 5
OPENING = " | in the opening possession of a period"
NO_FT_NUMBER = " | pull without free-throw numbers"
TRIP_SPLIT = " | foul and free throws on two clock readings"
TIMEOUT_AFTER_SUBS = " | timeout row of the same instant listed after the substitutions"
LINEUP_SEED = " | lineup seeded from a first row without five and five"
AT_FT_TRIP = " | at a free-throw trip"
CONTEXT_RULES = (OPENING, NO_FT_NUMBER, TRIP_SPLIT, AT_FT_TRIP, TIMEOUT_AFTER_SUBS, LINEUP_SEED)
LINEUP_KINDS = ("IV onFloor at an instant start differs from the substitution-row lineup",
                "IV lineup not 5 players after a substitution group")
FT_TRIP_KINDS = ("IV defensive rebound by the team with the ball", "IV offensive rebound by the team without the ball",
                 POS02)
OPENING_KINDS = ("IV shot by the team without the ball", "IV offensive rebound by the team without the ball",
                 "IV defensive rebound by the team with the ball", "IV turnover by the team without the ball",
                 "TRN-03 T04 from S1", "TRN-03 T22 from S1", POS01, POS02)
_SKIP_BACK = ("Substitution", "Dead Ball Rebound") + TIMEOUT_TYPES


class GateError(ValueError):
    """The pack does not hold what the gate needs."""


@dataclass(frozen=True)
class GateParams:
    """The caps of the gate and the class table, as one pack version gives them."""
    values: dict                                   # param name -> value (PARAM_NAMES)
    classes: dict = field(repr=False)              # break kind -> its row of team_neutral.break_classes
    pack_version: str = ""

    def __getitem__(self, name):
        return self.values[name]

    def with_values(self, **changed) -> "GateParams":
        """A copy with some caps changed. For tests and for measuring a cap; a stored gate row uses the pack."""
        unknown = set(changed) - set(PARAM_NAMES)
        if unknown:
            raise GateError(f"not a gate param: {sorted(unknown)}")
        return replace(self, values={**self.values, **changed})

    def with_classes(self, classes: dict) -> "GateParams":
        return replace(self, classes=dict(classes))


def gate_params_from_pack(pack: dict) -> GateParams:
    try:
        tn = pack["team_neutral"]
        values = {n: tn["params"][n]["value"] for n in PARAM_NAMES}
        classes = {b["kind"]: b for b in tn["break_classes"]}
    except (KeyError, TypeError) as e:
        raise GateError(f"the platform pack lacks {e}") from None
    return GateParams(values=values, classes=classes, pack_version=str(pack.get("version")))


def load_gate_params(repo=None) -> GateParams:
    """Reads the pack (a YAML parse of a large file): load once and pass it on."""
    path = (Path(repo) if repo else REPO) / PLATFORM_PATH
    return gate_params_from_pack(yaml.safe_load(path.read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------------------- ALG-TN-6: break classes
def class_of(kind: str, classes: dict) -> tuple:
    """-> (class, gap). A machine-gate break is a spec fault whatever the table says. A kind outside the table is
    unclassified."""
    if kind.startswith(("TRN-01", "TRN-02", "SEG-")):
        return "spec_fault", MACHINE_GATE
    b = classes.get(kind)
    if b is None:
        return "unclassified", "unclassified"
    return b["class"], b.get("gap") or b["class"]


def is_lineup(gap: str) -> bool:
    return gap.startswith("lineup")


def _team_rebound(row) -> bool:
    return row["ptype"] in ("Offensive Rebound", "Defensive Rebound") and not row["participants"]


def _back_over_dead_rows(plays: list, i: int) -> int:
    """Index of the last row before i, in the same period, that is not a substitution, a timeout or a team rebound."""
    period = plays[i]["period"]
    j = i - 1
    while j >= 0 and plays[j]["period"] == period and (plays[j]["ptype"] in _SKIP_BACK or _team_rebound(plays[j])):
        j -= 1
    return j


def break_context(kind: str, fold, i, first_change: dict, trip_clock_max_s: int) -> str:
    """The context rule that splits a mixed break kind (ALG-TN-6 step 5). -> a suffix, or '' when no rule applies.
    Each rule reads only the rows around the break, in the order the walk read them."""
    if kind in LINEUP_KINDS and not fold.adapter["first_row_has_five_and_five"]:
        return LINEUP_SEED
    if i is None:
        return ""
    rows, r = fold.plays, fold.plays[i]
    if kind in OPENING_KINDS and r["period"] >= 2 and i <= first_change.get(r["period"], len(rows)):
        return OPENING
    if kind.startswith("IV single free throw before the bonus") and not fold.adapter["ft_numbers_in_text"]:
        return NO_FT_NUMBER
    if kind.startswith("TRN-03 T12 from"):
        j = _back_over_dead_rows(rows, i)
        if j >= 0 and rows[j]["period"] == r["period"] and 0 < rows[j]["clock_s"] - r["clock_s"] <= trip_clock_max_s and (
                (rows[j]["ptype"] in FOUL_TYPES and rows[j]["side"] == other(r["side"]))
                or (rows[j]["ptype"] == "MadeFreeThrow" and rows[j]["side"] == r["side"])):
            return TRIP_SPLIT
    if kind in FT_TRIP_KINDS or kind.startswith(("TRN-03 T06 from", "TRN-03 T08 from")):
        j = _back_over_dead_rows(rows, i)
        if r["ptype"] == "MadeFreeThrow" or (
                j >= 0 and rows[j]["period"] == r["period"] and rows[j]["ptype"] == "MadeFreeThrow"):
            return AT_FT_TRIP
    if kind.startswith("TRN-03 T22 during live play"):
        j = i + 1
        while j < len(rows) and (rows[j]["period"], rows[j]["clock_s"]) == (r["period"], r["clock_s"]):
            if rows[j]["ptype"] in TIMEOUT_TYPES:
                return TIMEOUT_AFTER_SUBS
            j += 1
    return ""


def refine_breaks(fold, trip_clock_max_s: int) -> None:
    """Move every break instance a context rule explains from its kind to `<kind><suffix>` (counts and positions)."""
    row_of = {r["id"]: i for i, r in enumerate(fold.plays)}
    start_seq, first_change = {}, {}
    for t, snap in zip(fold.transitions, fold.snapshots):
        per = t["period"]
        if t["ttype"] == "T01":
            start_seq[per] = snap.get("possession_seq")
        elif (per in start_seq and per not in first_change and snap.get("possession_seq") != start_seq[per]
              and t["source_event_id"]):
            first_change[per] = row_of[t["source_event_id"]]
    for kind in list(fold.where):
        keep = []
        for i in fold.where[kind]:
            suffix = break_context(kind, fold, i, first_change, trip_clock_max_s)
            if suffix:
                fold.breaks[kind] -= 1
                fold.breaks[kind + suffix] += 1
                fold.where.setdefault(kind + suffix, []).append(i)
            else:
                keep.append(i)
        fold.where[kind] = keep
    for kind in [k for k, v in fold.breaks.items() if v <= 0]:
        del fold.breaks[kind]
        fold.where.pop(kind, None)


# -------------------------------------------------------------------------------------- ALG-TN-4: the game gate
def breaks_by_class(breaks, classes: dict) -> Counter:
    """Counts by class as the gate reads them: lineup breaks and machine-gate breaks apart, LIN-01 left out."""
    by = Counter()
    for kind, n in breaks.items():
        if kind == LIN01:
            continue                                        # counted apart: unknown_floor_labels
        cls, gap = class_of(kind, classes)
        by["lineup" if is_lineup(gap) else "machine" if gap == MACHINE_GATE else cls] += n
    return by


def game_gate(fold, params: GateParams) -> dict:
    """One game_gate_results row (without state_version, which the writer adds)."""
    c, a = fold.checks, fold.adapter
    by = breaks_by_class(fold.breaks, params.classes)
    bal = possession_balance(fold.poss)
    diff_max = max(bal["per_group"].values(), default=0)
    machine = (c["untyped_transitions"] + c["transitions_outside_listed_dimensions"] + c["segment_breaks"]
               + c["view_cells_differ"])
    row = {"game_id": fold.game["game_id"], "pass": fold.pass_,
           "untyped_transitions": c["untyped_transitions"], "segment_breaks": c["segment_breaks"],
           "view_cells_differ": c["view_cells_differ"],
           "minority_side_share": round(a["minority_side_share"], 6), "periods_missing": c["periods_missing"],
           "clock_gap_max_s": c["clock_gap_max_s"], "final_score_equal": c["final_score_equal"],
           "points_credited_equal": c["points_credited_equal"], "possession_diff_max": diff_max,
           "breaks_spec_fault": by["spec_fault"] + by["machine"], "breaks_source_gap": by["source_gap"],
           "breaks_label_fault": by["label_fault"], "breaks_lineup": by["lineup"],
           "breaks_unclassified": by["unclassified"], "unknown_floor_labels": a["unknown_floor_labels"]}
    counted = by["spec_fault"] + by["source_gap"] + by["label_fault"] + by["unclassified"]
    poss_ok = diff_max <= params["gate_possession_diff_max"]
    if c["pbp_rows"] == 0:
        status = "missing"
    elif a["minority_side_share"] < params["gate_min_minority_side_share"] or not a["label_map_valid"]:
        status = "broken_attribution"       # step 2: one side on (nearly) every row, or a label on both sides
    elif c["periods_missing"] or c["clock_gap_max_s"] > params["gate_max_clock_gap_s"]:
        status = "broken_coverage"          # step 3: a period or a stretch of the clock has no row
    elif not c["final_score_equal"]:
        status = "broken_score"             # step 4
    elif not c["points_credited_equal"]:
        status = "broken_attribution"       # step 5: points sit on rows of the side that did not score them
    elif machine > params["gate_max_spec_fault_breaks"]:
        status = "too_many_gaps"            # the machine gate failed: nothing of this game is used
    elif counted == 0 and poss_ok:
        status = "ok"
    elif counted + (0 if poss_ok else 1) <= params["gate_max_source_gap_breaks"]:
        status = "ok_with_gaps"
    else:
        status = "too_many_gaps"
    row["pbp_status"] = status
    if a["floor_entries"] == 0:
        row["lineup_status"] = "missing"
    elif by["lineup"] <= params["gate_max_lineup_breaks"] and a["unknown_floor_labels"] == 0:
        row["lineup_status"] = "ok"
    else:
        row["lineup_status"] = "unreliable"
    return row


def without_record_status() -> dict:
    """The statuses of a game no games file names (ALG-TN-4 step 7). Nothing of it is folded or served."""
    return {"pbp_status": "missing_record", "lineup_status": "missing"}


def passes_gate(gate_row: dict) -> bool:
    return gate_row["pbp_status"] in PASSING
