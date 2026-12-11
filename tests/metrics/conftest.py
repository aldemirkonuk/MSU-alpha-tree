"""Shared set-up of the tests of slice E3 (docs/build/STREAM_E.md): metrics served by registry id.

Everything here runs without private data. `world` builds a lake in a temp folder from made-up games (metrics_synth.py):
the production loader, the lake of slice E2 and the tables of this slice run on them exactly as on held games.
test_metrics_private.py reads the private folder and is skipped when it is absent.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "src", ROOT / "tools" / "product", Path(__file__).resolve().parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

N_GAMES = 4


@pytest.fixture(scope="session")
def world(tmp_path_factory):
    """Four made-up games in a made-up private folder, built into a lake with the tables of slice E3."""
    import metrics_synth as synth
    from msu_alpha.lake import held, runner
    from msu_alpha.lake.catalog import Lake
    from msu_alpha.metrics import stages

    root = tmp_path_factory.mktemp("private")
    old = os.environ.get(held.PRIVATE_ENV)
    os.environ[held.PRIVATE_ENV] = str(root)             # only while the made-up files are read: no other test sees it
    try:
        made = synth.games(N_GAMES)
        synth.write_private(root, made, {synth.ONE_SIDED: ("home",)})
        inputs = runner.load_inputs()
    finally:
        if old is None:
            os.environ.pop(held.PRIVATE_ENV, None)
        else:
            os.environ[held.PRIVATE_ENV] = old
    lake = Lake(root / "lake")
    r = stages.MetricRunner(lake)
    built = r.build(inputs)
    built_x = r.build_all_x(inputs)
    return SimpleNamespace(root=root, made={g.gid: g for g in made}, inputs=inputs, lake=lake, runner=r, built=built, built_x=built_x,
                           by_source={gi.source_game_id: gi for gi in inputs})


@pytest.fixture(scope="session")
def session(world):
    from msu_alpha.metrics import stages

    s = stages.open_session(world.lake)
    yield s
    s.close()


@pytest.fixture(scope="session")
def fold_session(world):
    from msu_alpha.metrics import stages

    s = stages.open_session(world.lake, box="fold_only")
    yield s
    s.close()
