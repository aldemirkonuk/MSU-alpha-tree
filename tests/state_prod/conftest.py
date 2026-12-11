"""Shared set-up of the tests of the production state fold (slice E1 of docs/build/STREAM_E.md).

Everything here runs without private data: the games are hand-built, with made-up teams and players, in the row
shape of the licensed play-by-play. test_held_games.py reads the private folder and is skipped when it is absent.

The reference fold of the build freeze (tools/state/k09_fold.py, tools/specgen/platform/fold_all.py) is the oracle.
Only tests import it, never src/. When the lead removes it, the tests that need it are skipped, not failed.

The hand-built games have about 27 rows over two halves, so their game clock has stretches of over a thousand
seconds without a row. The clock-gap cap of the gate is lifted for them in one fixture (`gate`); the cap itself is
tested with the value of the pack (`pack_gate`).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "src", ROOT / "tools" / "product", Path(__file__).resolve().parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

ORACLE_DIRS = (ROOT / "tools" / "specgen" / "platform", ROOT / "tools" / "state")
TOY_CLOCK_GAP_S = 1200          # one whole half: the cap can never fire on a hand-built game through this value


@pytest.fixture(scope="session")
def machine():
    from msu_alpha.state import load_machine
    return load_machine()


@pytest.fixture(scope="session")
def pack_gate():
    """The gate params exactly as the pack gives them."""
    from msu_alpha.state import load_gate_params
    return load_gate_params()


@pytest.fixture(scope="session")
def gate(pack_gate):
    """The pack's gate params with the clock-gap cap lifted for the sparse hand-built games."""
    return pack_gate.with_values(gate_max_clock_gap_s=TOY_CLOCK_GAP_S)


@pytest.fixture(scope="session")
def oracle():
    """(fold_all module, its gate params with the same lift, its class table). Skips when the oracle is gone."""
    if not all((d / f).exists() for d, f in zip(ORACLE_DIRS, ("fold_all.py", "k09_fold.py"))):
        pytest.skip("the reference fold of the build freeze is no longer in the repo")
    for d in ORACLE_DIRS:
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    import dplib
    import fold_all as F
    pack = dplib.load_pack()
    params = dict({k: dplib.P(k, pack) for k in F.gate_params(pack)}, gate_max_clock_gap_s=TOY_CLOCK_GAP_S)
    return F, params, F.break_classes(pack)
