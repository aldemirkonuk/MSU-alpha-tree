"""Shared set-up of the tests of slice E4 (docs/build/STREAM_E.md): in-game win probability.

Everything here runs without private data. `world` is a made-up private folder: made-up games (the generator of
the slice E3 tests, tests/metrics/metrics_synth.py), a made-up lines file and a split register drawn by the real rule.
test_predict_private.py reads the real private folder and is skipped when it is absent.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "src", ROOT / "tools" / "product", ROOT / "tests" / "metrics", Path(__file__).resolve().parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

N_GAMES = 45
NO_LINE_EVERY = 9               # every ninth made-up game has no line


def make_world(root: Path, n_games: int = N_GAMES) -> SimpleNamespace:
    """Games, lines and a register under `root`. A third of the games is held out by the real rule."""
    import metrics_synth as synth
    from msu_alpha.lake import split

    made = synth.games(n_games)
    synth.write_private(root, made)
    lines = []
    for i, g in enumerate(made):
        rec = g.record()
        row = {"gameId": g.gid, "season": 2026, "homeTeamId": rec["homeTeamId"], "awayTeamId": rec["awayTeamId"], "lines": []}
        if i % NO_LINE_EVERY != NO_LINE_EVERY - 1:
            spread = -round(((rec["homePoints"] - rec["awayPoints"]) / 2 + (i % 5) - 2) * 2) / 2      # a line that knows something
            row["lines"] = [{"provider": "Made Up Book", "spread": spread, "overUnder": 140.5, "homeMoneyline": -150 if spread < 0 else 130,
                             "awayMoneyline": 130 if spread < 0 else -150, "spreadOpen": spread + 0.5, "overUnderOpen": 141.0}]
        lines.append(row)
    path = root / "data" / "licensed" / "cbbd" / synth.DAY / "20_lines_2026.json"
    path.write_text(json.dumps(lines), encoding="utf-8")
    register = split.new_register(20261203, "made-up-salt")
    rows = [{"source": "cbbd", "game_id": g.gid, "code": f"P{i:02d}", "season": "2025-26", "site": "other",
             "pbp_status": "ok", "gold_registered": False} for i, g in enumerate(made, 1)]
    split.assign(register, rows, "2026-12-04")
    reg_path = split.register_path(root)
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    reg_path.write_bytes(split.dumps(register))
    return SimpleNamespace(root=root, made=made, register=register)


@pytest.fixture(scope="session")
def world(tmp_path_factory):
    return make_world(tmp_path_factory.mktemp("private"))


@pytest.fixture()
def private(world, monkeypatch, tmp_path):
    """A fresh copy of the made-up private folder (data and register only) is the private root while one test runs."""
    import shutil
    from msu_alpha.lake import held, split

    root = tmp_path / "private"
    shutil.copytree(world.root / "data", root / "data")
    reg = split.register_path(root)
    reg.parent.mkdir(parents=True)
    shutil.copy(split.register_path(world.root), reg)
    monkeypatch.setenv(held.PRIVATE_ENV, str(root))
    return SimpleNamespace(root=root, made=world.made, register=world.register)


@pytest.fixture(scope="session")
def sets(world):
    """(development GameSet, held-out GameSet) of the made-up world."""
    from msu_alpha.lake import held
    from msu_alpha.predict import dataset

    old = os.environ.get(held.PRIVATE_ENV)
    os.environ[held.PRIVATE_ENV] = str(world.root)
    try:
        dev, left_d = dataset.build("development", workers=1, register=world.register)
        ho, left_h = dataset.build("held_out", workers=1, register=world.register)
    finally:
        if old is None:
            os.environ.pop(held.PRIVATE_ENV, None)
        else:
            os.environ[held.PRIVATE_ENV] = old
    assert not left_d and not left_h
    return dev, ho


@pytest.fixture(scope="session")
def machine():
    from msu_alpha.state import load_machine
    return load_machine()
