"""Helper of test_measurement.py (not a test module): dump every event the kinematics, ball_actions and transition
detectors emit on their own test scenes, with the synthetic noise switched off, at the frame rate of this process
(MOVEMENT_FPS, MP-02). Output: JSON rows [family, scene, kind, actors, t0_s, start_s, end_s] on stdout.

Noise-free on purpose: it isolates the seconds-to-frames conversion from the noise model, which has no evidence at
59.94 fps (config/movement_grammar/measurement.yaml time_base)."""
import inspect
import json
import os
import sys
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_k, "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests" / "movement"), str(ROOT / "tools" / "specgen" / "movement"),
                str(ROOT / "tools" / "specgen" / "movement" / "detectors"), str(ROOT / "tools" / "specgen" / "named_spots")]

import mvlib  # noqa: E402
import sim  # noqa: E402

_noise = sim.noise
sim.noise = lambda n, sigma_p, rng, *a, **k: 0.0 * _noise(n, sigma_p, rng, *a, **k)  # same draws, no noise
DT = mvlib.DT


def main():
    rows = []

    def add(fam, scn, evs):
        for e in evs:
            rows.append([fam, scn, e.kind, json.dumps(e.actors, sort_keys=True, default=str), round(e.t0 * DT, 3),
                         round(e.start * DT, 3), round(e.end * DT, 3)])

    import test_kinematics as TK
    for name in sorted(n for n in dir(TK) if n.startswith("S_")):
        f = getattr(TK, name)
        if any(p.default is inspect.Parameter.empty for p in inspect.signature(f.__wrapped__).parameters.values()):
            continue
        sc = f()
        sc = sc[0] if isinstance(sc, tuple) else sc
        for fn in TK.K.DETECTORS.values():
            add("kinematics", name, fn(sc))
    import test_ball_actions as TB
    for name in TB.SCENARIOS:
        sc = TB.scene(name, 1, 0.3)
        for fn in TB.BA.DETECTORS.values():
            add("ball_actions", name, fn(sc))
    import test_transition as TT
    for name in TT.SCENARIOS:
        sc = TT.scene(name)
        for fn in TT.T.DETECTORS.values():
            add("transition", name, fn(sc))
    json.dump({"fps": 1 / DT, "dt": DT, "rows": rows}, sys.stdout)


if __name__ == "__main__":
    main()
