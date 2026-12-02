"""Shared test setup for the movement-grammar suites.

DEF-T22 (defense changes_loop1 / L2-DEF-T22, closed in the 25 Oct minor-items pass): single-threaded BLAS for every
family before numpy is imported. Under a heavy machine load multithreaded BLAS made each small linear-algebra call in
mvlib.ca_rts pay a thread start-up, and one scene took ~16 s. The defense test file keeps its own setdefault as well.
"""
import os

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_k, "1")


# --------------------------------------------------------------------------------------
# One owner per event kind (foundation audit of 11 Nov 2026; config/movement_grammar/ownership.yaml)
# --------------------------------------------------------------------------------------
# Every detector module builds its events through mvlib.family_event(<family>), which records (family, kind) in
# mvlib.UNREGISTERED when the ownership table gives the kind to another family or to nobody. The fixture below fails
# the test in which that happens, so no movement test can pass while a detector emits a kind it does not own. The
# session hook catches a kind emitted outside a test (at import or collection).
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "specgen" / "movement"))


@pytest.fixture(autouse=True)
def _one_owner_per_kind():
    import mvlib

    before = set(mvlib.UNREGISTERED)
    yield
    new = sorted(mvlib.UNREGISTERED - before)
    assert not new, (
        "a detector emitted a kind that config/movement_grammar/ownership.yaml does not give to its family "
        f"(family, kind): {new}"
    )


def pytest_sessionfinish(session, exitstatus):
    mvlib = sys.modules.get("mvlib")
    left = sorted(getattr(mvlib, "UNREGISTERED", ())) if mvlib is not None else []
    if left and session.exitstatus == 0:
        print(f"\nownership: kinds emitted without an owner entry (family, kind): {left}")
        session.exitstatus = 1
