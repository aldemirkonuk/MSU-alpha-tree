import math
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from msu_alpha.geometry import Court, describe, elbow, is_three, polar, ring, sector, spot  # noqa: E402

COURT = Court.load()

# named-spots constant -> key of the court block of the rules-edition file (owner decision 6 of 11 Nov 2026)
NS_TO_COURT = {"RIM_Y_FROM_END": "rim_centre_from_end_line_m", "END_Y": "end_line_y_m", "BOARD_Y": "backboard_face_y_m",
               "LANE_X": "lane_half_width_m", "FT_Y": "free_throw_line_far_edge_y_m", "ARC_R": "three_point_arc_m",
               "CORNER_X": "three_point_corner_m", "BREAK_Y": "three_point_break_y_m", "BREAK_T": "three_point_break_theta_deg",
               "RA_R": "restricted_area_outer_edge_m", "HALF_Y": "frontcourt_boundary_y_m", "SIDE_X": "sideline_x_m",
               "FAR_END_Y": "far_end_line_y_m", "LINE_W": "line_width_m"}


def test_court_constants_have_one_home_filled_from_named_spots():
    """R-CG-01 / R-RL-01: the court block of the rules-edition file is the home of the court constants. Every constant
    of config/named_spots.yaml is copied there exactly; the retired file holds no number; the geometry module reads
    the home."""
    text = (ROOT / "config" / "named_spots.yaml").read_text(encoding="utf-8")
    block = re.search(r"^constants:\n((?:  .*\n)+)", text, re.M).group(1)   # the block only: the file is large
    ns = yaml.safe_load(block)
    ns.pop("source")
    doc = yaml.safe_load((ROOT / "config" / "vocab" / "rules_edition.yaml").read_text(encoding="utf-8"))
    court = next(e for e in doc["editions"] if e["rules_edition_id"] == "ncaa_m_2026_27")["court"]
    assert set(ns) == set(NS_TO_COURT), "a named-spots constant has no key in the court block (or the reverse)"
    for name, key in NS_TO_COURT.items():
        assert court[key] == ns[name], f"{key} = {court[key]} differs from named_spots {name} = {ns[name]}"
    retired = yaml.safe_load((ROOT / "config" / "court_ncaa_men.yaml").read_text(encoding="utf-8"))
    assert list(retired) == ["retired"] and "rules_edition.yaml" in retired["retired"]
    assert (COURT.lane_half_width_m, COURT.free_throw_line_m, COURT.arc_radius_m, COURT.corner_three_m,
            COURT.restricted_radius_m, COURT.half_court_m) == (ns["LANE_X"], ns["FT_Y"], ns["ARC_R"], ns["CORNER_X"],
                                                               ns["RA_R"], ns["HALF_Y"])


def test_elbow_is_about_66_degrees_not_45():
    r, theta = polar(*elbow(COURT, "right"))
    assert math.isclose(r, 4.57, abs_tol=0.01)
    assert math.isclose(theta, 66.4, abs_tol=0.1)
    _, theta_left = polar(*elbow(COURT, "left"))
    assert math.isclose(theta_left, 113.6, abs_tol=0.1)


def test_corner_meets_arc_near_12_degrees():
    assert math.isclose(COURT.corner_theta_deg, 12.1, abs_tol=0.2)


def test_spots():
    assert spot(0.0, 0.5, COURT) == "restricted_area"
    assert spot(0.0, 3.0, COURT) == "paint"
    assert spot(6.7, 0.5, COURT) == "corner_three_right"
    assert spot(-6.7, 0.5, COURT) == "corner_three_left"
    w = 7.0 / math.sqrt(2)
    assert spot(w, w, COURT) == "wing_three_right"
    assert spot(0.0, 7.2, COURT) == "top_three"
    assert spot(3.0, 3.0, COURT) == "mid_range_right"


def test_three_point_line():
    assert not is_three(6.5, 0.5, COURT)
    assert is_three(6.65, 0.5, COURT)
    assert not is_three(0.0, 6.7, COURT)
    assert is_three(0.0, 6.8, COURT)


def test_bins():
    assert sector(44.9) == 2
    assert sector(45.0) == 3
    assert sector(180.0) == 11
    assert ring(4.57) == 9


def test_describe_corner():
    d = describe(6.7, 0.5, COURT)
    assert d["spot"] == "corner_three_right"
    assert math.isclose(d["theta_deg"], 4.3, abs_tol=0.1)
    assert math.isclose(d["r_m"], 6.72, abs_tol=0.01)
    assert d["post_zone"] == "none"


def test_describe_low_and_high_post():
    low = describe(-1.9, 0.9, COURT)
    assert low["post_zone"] == "low_post"
    assert low["landmark"] == "block_left"
    high = describe(1.8, 4.2, COURT)
    assert high["post_zone"] == "high_post"
    assert high["landmark"] == "elbow_right"
    nail = describe(0.1, 4.1, COURT)
    assert nail["landmark"] == "nail"
