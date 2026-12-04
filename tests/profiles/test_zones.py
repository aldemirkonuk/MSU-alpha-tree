"""Court regions come from config/named_spots.yaml and equal the reference evaluator of the pack."""
import importlib.util
import math
import random
import sys
from pathlib import Path

from msu_alpha.profiles import zones as Z

ROOT = Path(__file__).resolve().parents[2]
SPOTS_DIR = ROOT / "tools" / "specgen" / "named_spots"


def _load(name):
    sys.path.insert(0, str(SPOTS_DIR))
    spec = importlib.util.spec_from_file_location(f"_g_{name}", SPOTS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_point_of_the_half_court_has_exactly_one_region():
    R = Z.court_regions()
    assert len(R.ids) == 18
    n = 0
    for i in range(-80, 81):
        for j in range(-20, 280):
            assert len(R.labels(i / 10, j / 10)) == 1, (i / 10, j / 10)
            n += 1
    assert n > 40000


def test_equal_to_the_reference_evaluator():
    spotlib = _load("spotlib")
    _, spots = spotlib.load()
    R = Z.court_regions()
    rng = random.Random(20261204)
    pts = [(rng.uniform(-9, 9), rng.uniform(-3, 28)) for _ in range(4000)]
    pts += [(0.0, 0.0), (6.6008, 1.0), (-6.6008, 1.0), (6.61, 1.4118), (0.0, 6.7501), (0.0, 6.76), (1.8288, 4.191), (-1.27, 0.0),
            (7.62, 3.0), (0.0, 12.7), (0.0, 12.71)]
    for x, y in pts:
        assert sorted(R.labels(x, y)) == sorted(spotlib.court_region(spots, x, y)), (x, y)


def test_feed_frame_equals_the_checked_transform():
    cbbd_check = _load("cbbd_check")
    for X, Y in [(52.5, 250), (94, 280), (300, 30), (469, 250), (470, 250), (887.5, 250), (700, 470), (0, 0), (940, 500)]:
        a, b = Z.feed_to_rim_frame(X, Y), cbbd_check.to_rim_frame(X, Y)
        assert math.isclose(a[0], b[0], abs_tol=1e-12) and math.isclose(a[1], b[1], abs_tol=1e-12)
    assert Z.feed_to_rim_frame(None, 3) is None
    assert Z.feed_to_rim_frame(52.5, 250) == (0.0, 0.0) and Z.feed_to_rim_frame(887.5, 250) == (0.0, 0.0)


def test_named_examples_and_missing_locations():
    R = Z.court_regions()
    assert R.label(0, 0.5) == "restricted_area"
    assert R.label(0, 3.0) == "paint_non_ra"
    assert R.label(7.0, 0.5) == "corner_three_right" and R.label(-7.0, 0.5) == "corner_three_left"
    assert R.label(0, 7.5) == "top_three"
    assert R.label(0, 20) == "backcourt"
    assert R.label_feed(None, None) == "no_location"
    assert R.labels(float("nan"), 1.0) == ["unknown"]
    # the attacker's right is +x at both ends: the same spot mirrored through the centre keeps its side
    assert R.label_feed(100, 20) == R.label_feed(940 - 100, 500 - 20)


def test_expressions_outside_the_whitelist_are_refused(tmp_path):
    import pytest
    import yaml
    doc = yaml.safe_load(Z.NAMED_SPOTS.read_text())
    keep = [e for e in doc["entries"] if e.get("layer") == Z.LAYER]
    keep[0]["expr"] = "__import__('os').system('true')"
    p = tmp_path / "spots.yaml"
    p.write_text(yaml.safe_dump({"version": "t", "constants": doc["constants"], "entries": keep}))
    with pytest.raises(ValueError):
        Z.CourtRegions(p)
    keep[0]["expr"] = "bx > 0"                      # a context name: a court region may only use the point itself
    p.write_text(yaml.safe_dump({"version": "t", "constants": doc["constants"], "entries": keep}))
    with pytest.raises(ValueError):
        Z.CourtRegions(p)
