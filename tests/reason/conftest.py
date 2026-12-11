"""Shared set-up of the stream F tests.

Made-up games (reason_synth.py) run anywhere. Tests that read private data ask for the `held` fixture and are skipped
when the private folder is absent. Real-data tests read development games only: a held-out game is read by the
acceptance tool alone (tools/reason/acceptance.py), to score.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from msu_alpha.reason import GameEngine, Packs, Params, discover  # noqa: E402

import reason_synth as synth  # noqa: E402


@pytest.fixture(scope="session")
def packs():
    return Packs.load()


@pytest.fixture(scope="session")
def params():
    return Params.load()


@pytest.fixture(scope="session")
def make(packs, params):
    """make(seed, faults) -> (engine, builder with the truth). Built once per argument set."""
    cache = {}

    def build(seed=1, faults=()):
        key = (seed, tuple(faults))
        if key not in cache:
            record, plays, b = synth.game(seed, faults)
            cache[key] = (GameEngine(record, plays, packs, params, code="made-up"), b)
        return cache[key]
    return build


@pytest.fixture(scope="session")
def held():
    """Development games of the private folder (never a held-out game)."""
    games = [g for g in discover() if g.counts_as == "development"]
    if not games:
        pytest.skip("no private data")
    return games
