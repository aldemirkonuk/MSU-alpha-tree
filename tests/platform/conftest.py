"""Shared set-up of the platform tests.

The hand-built games of these tests have 27 rows over two halves, so their game clock has stretches of up to 1,127 s
without a row. The clock-gap cap of the game gate (ALG-TN-4 step 3, param gate_max_clock_gap_s) is made for real
pulls, where the longest held stretch is 43 s. For the hand-built games the cap is lifted here, in one place, and
only the cap: every other gate step runs on them as written (periods present, score, credit, breaks).

The cap itself is tested with the value of the pack in test_team_neutral.py (test_gate_coverage_*), on hand-built
games made dense for that purpose. The real-data smoke tests are not touched by the lift: no held game is near the
cap, and their expected numbers come from results files that were written with the pack's value.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "platform"))

TOY_CLOCK_GAP_S = 1200          # one whole half: the cap can never fire on a hand-built game through this value


@pytest.fixture(autouse=True, scope="session")
def _hand_built_games_have_sparse_clocks():
    """Every reader of the gate params (the gate stages of items 2 and 4, the selective re-run of item 3, which
    loads them again from a copy of the pack) goes through fold_all.gate_params, which looks at
    fold_all.GATE_PARAM_OVERRIDES first. The lift is one entry there. Config hashes and output keys are not touched:
    they are made from the text of the pack."""
    import fold_all as F
    import pbp_versions as PV
    import query_layer as Q

    assert F.GATE_PARAM_OVERRIDES == {}, "the override table is empty outside the tests"
    F.GATE_PARAM_OVERRIDES["gate_max_clock_gap_s"] = TOY_CLOCK_GAP_S
    for mod in (Q, PV):
        mod._C.pop("gate", None)
    yield
    F.GATE_PARAM_OVERRIDES.clear()
    for mod in (Q, PV):
        mod._C.pop("gate", None)
