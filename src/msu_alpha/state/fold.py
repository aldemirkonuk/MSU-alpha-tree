"""The production state fold, pass pbp_only: one game row and one play-by-play pull in, the stored state out.

  rows of the pull -> neutral rows (adapter) -> typed transitions (typer) -> ids and order -> state segments
  -> segment checks and the as-of read -> possessions -> break kinds with their context.

Contracts: config/state_machine.yaml (the machine), config/data_platform.yaml (team_neutral, cross_item.ids).
The fold reads the game row, the pull and the packs, and nothing else (N-MD-36): no team name, no team id, no
clock of the machine it runs on. The same input gives the same rows and the same ids on every run.

Reference of the build freeze: tools/state/k09_fold.py and tools/specgen/platform/fold_all.py. This module gives
the same transitions, segments and break counters; tests/state_prod/ holds it to that on every held game.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from msu_alpha.lake import keys
from msu_alpha.state import adapter, gate, possessions as poss_mod
from msu_alpha.state.machine import Machine, load_machine
from msu_alpha.state.typer import Typer

PASS = "pbp_only"
SOURCE = adapter.SOURCE
STAGE = "state_fold"
END_OF_INSTANT = 1 << 30                 # an order index after every transition of one clock reading


@dataclass
class Fold:
    game: dict
    transitions: list                    # stored rows (dicts); `changes` is a dict here, canonical JSON on disk
    segments: list
    breaks: Counter
    notes: Counter
    where: dict = field(repr=False, default_factory=dict)       # break kind -> row indexes in `plays`
    plays: list = field(repr=False, default_factory=list)       # the neutral rows in the order the walk read them
    snapshots: list = field(repr=False, default_factory=list)   # the walk's full state after each transition
    adapter: dict = field(default_factory=dict)                 # facts of the adapter (sides, labels, row order)
    checks: dict = field(default_factory=dict)                  # facts of the fold the gate reads
    poss: list = field(repr=False, default_factory=list)        # neutral possession rows
    pass_: str = PASS


# ------------------------------------------------------------------------------------------------ order and ids
def finalise(transitions: list, game_id: str, pass_: str = PASS) -> list:
    """Order index inside a clock reading, and the ids of cross_item.ids (no clock, no order, no side inside)."""
    order, seen = defaultdict(int), Counter()
    for t in transitions:
        k = (t.period, t.gc_ds)
        t.order_index = order[k]
        order[k] += 1
        trigger = t.source_event_id or "game"
        t.transition_id = keys.transition_id(game_id, pass_, trigger, t.ttype, seen[(trigger, t.ttype)])
        seen[(trigger, t.ttype)] += 1
    ids = [t.transition_id for t in transitions]
    if len(ids) != len(set(ids)):
        raise ValueError("transition ids collide")
    return transitions


def sort_key(period: int, gc_ds: int, order_index: int) -> tuple:
    """Game time as one sortable key: period up, game clock down, order inside the clock reading up."""
    return (period, -gc_ds, order_index)


# ------------------------------------------------------------------------------------------------- segments
def to_segments(transitions: list) -> list:
    """Transitions -> half-open segments per (dimension, dimension key). A segment opens where a transition
    changes its dimension and closes where the next one does. The last segment of a dimension ends at the last
    transition of the game."""
    if not transitions:
        return []
    end = transitions[-1]
    open_, segs = {}, []
    for t in transitions:
        for dim, val in t.changes.items():
            base, _, dim_key = dim.partition(":")
            cur = open_.get(dim)
            if cur is not None:
                if cur["value"] == str(val):
                    continue
                cur.update(to_period=t.period, to_gc_ds=t.gc_ds, to_order=t.order_index)
            seg = {"dimension": base, "dim_key": dim_key, "value": str(val), "from_period": t.period,
                   "from_gc_ds": t.gc_ds, "from_order": t.order_index, "to_period": end.period,
                   "to_gc_ds": end.gc_ds, "to_order": end.order_index, "opened_by_transition_id": t.transition_id,
                   "src": "pbp", "dq": "inferred" if t.inferred else "observed"}
            segs.append(seg)
            open_[dim] = seg
    return segs


def _from_key(s) -> tuple:
    return sort_key(s["from_period"], s["from_gc_ds"], s["from_order"])


def _to_key(s) -> tuple:
    return sort_key(s["to_period"], s["to_gc_ds"], s["to_order"])


def dimension_name(s) -> str:
    return s["dimension"] + (":" + s["dim_key"] if s["dim_key"] else "")


class SegmentIndex:
    """Segments by dimension, sorted by their start, for the as-of read."""

    def __init__(self, segments: list):
        by = defaultdict(list)
        for s in segments:
            by[dimension_name(s)].append(s)
        self.rows, self.starts = {}, {}
        for dim, rows in by.items():
            rows.sort(key=_from_key)
            self.rows[dim] = rows
            self.starts[dim] = [_from_key(s) for s in rows]

    def at(self, key: tuple) -> dict:
        """{dimension: value} of the last segment of each dimension that starts at or before `key`."""
        out = {}
        for dim, starts in self.starts.items():
            i = bisect_right(starts, key)
            if i:
                out[dim] = self.rows[dim][i - 1]["value"]
        return out


def as_of(segments, period: int, game_clock_s: float, order_index: int | None = None) -> dict:
    """The stored state at a reading of the game clock: {dimension: value}, values as stored (text).

    With no order index the state is the one after every transition of that clock reading. `segments` is a list
    of segment rows or a SegmentIndex (build one when many readings are asked)."""
    index = segments if isinstance(segments, SegmentIndex) else SegmentIndex(segments)
    order = END_OF_INSTANT if order_index is None else order_index
    return index.at(sort_key(period, int(round(game_clock_s * 10)), order))


def check_segments(segments: list, transitions: list) -> Counter:
    """SEG-01 overlap, SEG-02 gap, SEG-03 zero length, SEG-04 a boundary without exactly one transition."""
    br = Counter()
    by = defaultdict(list)
    for s in segments:
        by[(s["dimension"], s["dim_key"])].append(s)
    ids = Counter(t.transition_id for t in transitions)
    for rows in by.values():
        rows.sort(key=_from_key)
        for a, b in zip(rows, rows[1:]):
            if _to_key(a) > _from_key(b):
                br["SEG-01 overlap"] += 1
            if _to_key(a) < _from_key(b):
                br["SEG-02 gap"] += 1
        for s in rows:
            if _from_key(s) == _to_key(s) and s is not rows[-1]:
                br["SEG-03 zero-length"] += 1
            if ids.get(s["opened_by_transition_id"]) != 1:
                br["SEG-04 boundary without exactly one transition"] += 1
    return br


def view_equals_walk(segments: list, transitions: list, pbp_dims) -> tuple:
    """The as-of read at every transition against the state the walk held there. -> (cells that differ, cells)."""
    index = SegmentIndex(segments)
    differ = cells = 0
    for t in transitions:
        view = index.at(sort_key(t.period, t.gc_ds, t.order_index))
        for dim, val in t.snapshot.items():
            if dim == "flow_state" or dim.split(":")[0] not in pbp_dims:
                continue
            cells += 1
            if view.get(dim) != str(val):
                differ += 1
    return differ, cells


# ---------------------------------------------------------------------------------------------------- the fold
def _empty_fold(game: dict, facts: dict, machine: Machine) -> Fold:
    """A game whose pull holds no row: nothing is folded and the gate says missing."""
    checks = {"pbp_rows": 0, "transitions": 0, "transitions_inferred": 0, "segments": 0, "untyped_transitions": 0,
              "transitions_outside_listed_dimensions": 0, "segment_breaks": 0, "view_cells": 0, "view_cells_differ": 0,
              "final_score_equal": False, "ended_in_final": False, "periods": 0,
              **adapter.coverage([], machine.half_length_s, machine.extra_period_length_s),
              **adapter.credited_points([]), "points_credited_equal": False}
    facts = dict(facts, ft_numbers_in_text=False, first_row_has_five_and_five=False)
    return Fold(game, [], [], Counter(), Counter(), {}, [], [], facts, checks, [])


def fold_game(game: dict, plays: list, machine: Machine | None = None, row_order: str = "canonical") -> Fold:
    """One neutral game row (adapter.neutral_game) and the rows of one pull in, the stored state out.

    machine: the loaded packs (state.machine.load_machine). Pass it when more than one game is folded; without it
    the packs are read again on every call.
    row_order: canonical (the default: the result does not depend on the order the rows came in) or as_given (the
    order received is the last sort key; kept to compare with the reference fold of the build freeze)."""
    machine = machine or load_machine()
    game_id = game["game_id"]
    rows, facts = adapter.adapt(plays, game_id, row_order)
    if not rows:
        return _empty_fold(game, facts, machine)
    facts["ft_numbers_in_text"] = adapter.has_ft_numbers(rows)
    typer = Typer(machine)
    walked = typer.run(rows, (game["home_score"], game["away_score"]))
    finalise(walked, game_id, PASS)
    segs = to_segments(walked)
    seg_breaks = check_segments(segs, walked)
    differ, cells = view_equals_walk(segs, walked, machine.pbp_dims)
    transitions = [{"game_id": game_id, "pass": PASS, "transition_id": t.transition_id, "ttype": t.ttype,
                    "subtype": t.subtype, "period": t.period, "game_clock_ds": t.gc_ds, "order_index": t.order_index,
                    "team": t.team, "flow_from": t.flow_from, "flow_to": t.flow_to, "changes": dict(t.changes),
                    "player_ids": [str(p) for p in t.player_ids], "source_event_id": t.source_event_id,
                    "dq": "inferred" if t.inferred else "observed"} for t in walked]
    segments = [{"game_id": game_id, "pass": PASS,
                 "segment_id": keys.segment_id(game_id, PASS, s["dimension"], s["dim_key"], s["opened_by_transition_id"]),
                 **s} for s in segs]
    ids = [s["segment_id"] for s in segments]
    if len(ids) != len(set(ids)):
        raise ValueError("segment ids collide")
    breaks = Counter(dict(typer.breaks)) + Counter(dict(seg_breaks))
    if facts["unknown_floor_labels"]:
        breaks[gate.LIN01] = facts["unknown_floor_labels"]
    last = typer.state
    final = (game["home_score"], game["away_score"])
    checks = {
        "pbp_rows": len(rows), "transitions": len(walked), "transitions_inferred": sum(t.inferred for t in walked),
        "segments": len(segments),
        "untyped_transitions": sum(v for k, v in breaks.items() if k.startswith("TRN-01")),
        "transitions_outside_listed_dimensions": sum(v for k, v in breaks.items() if k.startswith("TRN-02")),
        "segment_breaks": sum(v for k, v in breaks.items() if k.startswith("SEG-")),
        "view_cells": cells, "view_cells_differ": differ,
        "final_score_equal": (last.get("score_home"), last.get("score_away")) == final,
        "ended_in_final": typer.flow == "final",
        "periods": max(r["period"] for r in rows),
        **adapter.coverage(rows, machine.half_length_s, machine.extra_period_length_s),
        **adapter.credited_points(rows),
    }
    checks["points_credited_equal"] = (checks["periods_credit_differs"] == 0 and
                                       (checks["points_credited_home"], checks["points_credited_away"]) == final)
    f = Fold(game, transitions, segments, breaks, Counter(dict(typer.notes)),
             {k: list(v) for k, v in typer.where.items()}, typer.plays, [t.snapshot for t in walked], facts, checks)
    f.poss = poss_mod.possessions(game_id, PASS, f.transitions, f.snapshots)
    row_of = {r["id"]: i for i, r in enumerate(f.plays)}
    opener = {t["transition_id"]: row_of.get(t["source_event_id"]) for t in transitions}
    for kind, tid in poss_mod.possession_breaks(f.poss):        # the two possession checks the walk does not make
        f.breaks[kind] += 1
        f.where.setdefault(kind, []).append(opener.get(tid))
    first_floor = Counter(p["side"] for p in f.plays[0]["floor"])
    f.adapter["first_row_has_five_and_five"] = (
        (first_floor["home"], first_floor["away"]) == (machine.players_on_court,) * 2)
    gate.refine_breaks(f, machine.trip_clock_max_s)
    return f


def fold_signature(f: Fold) -> str:
    """Hash of everything stored (transitions and segments, ids included) plus the break counters."""
    return keys.content_hash({"transitions": f.transitions,
                              "segments": sorted(f.segments, key=lambda s: s["segment_id"]),
                              "breaks": dict(sorted(f.breaks.items()))})


def instants(f: Fold) -> list:
    """The neutral state at every clock reading that holds a transition (the sparse form of the second grain):
    the walk's state after the last transition of the reading."""
    out = []
    for t, snap in zip(f.transitions, f.snapshots):
        row = {"game_id": f.game["game_id"], "period": t["period"], "game_clock_s": t["game_clock_ds"] / 10,
               "score_home": snap.get("score_home", 0), "score_away": snap.get("score_away", 0),
               "possession_team": snap.get("possession_team", "none"),
               "team_fouls_home": snap.get("team_fouls_home", 0), "team_fouls_away": snap.get("team_fouls_away", 0),
               "timeouts_left_home": snap.get("timeouts_left_home"), "timeouts_left_away": snap.get("timeouts_left_away")}
        if out and (out[-1]["period"], out[-1]["game_clock_s"]) == (row["period"], row["game_clock_s"]):
            out[-1] = row
        else:
            out.append(row)
    return out
