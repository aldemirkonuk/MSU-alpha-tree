"""Synthetic tests for the court template, registration refinement and the tracker (no footage needed)."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
pytest.importorskip("scipy")

from msu_alpha.vision import court
from msu_alpha.vision.register import refine_ls
from msu_alpha.vision.track import Tracker, iou_matrix

# a plausible court -> image homography for a 1280x720 sideline broadcast frame (pixel positions of four lane corners
# and the top of the arc, as read off an NCAA broadcast; no footage is stored)
_C = court.court_block()
_LW, _FT, _E0, _R = _C["lane_half_width_m"], _C["free_throw_line_far_edge_y_m"], _C["end_line_y_m"], _C["three_point_arc_m"]
H_TRUE = court.fit_h(np.array([[-_LW, _FT], [_LW, _FT], [-_LW, _E0], [_LW, _E0], [0.0, _R]]),
                     np.array([[652.0, 345.0], [727.0, 440.0], [1100.0, 308.0], [1228.0, 392.0], [490.0, 365.0]]))


def render_lines(H, shape=(720, 1280)):
    m = np.zeros(shape, np.uint8)
    for name, pl in court.template().items():
        if name.startswith("ft_circle_in"):
            continue
        p = court.apply_h(H, pl)
        if np.isfinite(p).all():
            cv2.polylines(m, [p.astype(np.int32).reshape(-1, 1, 2)], False, 255, 4)
    return m


def test_template_has_both_ends_and_the_rule_dimensions():
    t = court.template()
    c = court.court_block()
    assert t["lane_l_n"][0][0] == pytest.approx(-c["lane_half_width_m"])
    assert t["end_far"][0][1] == pytest.approx(c["far_end_line_y_m"])
    assert t["arc3_f"][:, 1].max() == pytest.approx(2 * c["division_line_centre_y_m"] - 0.0, abs=c["three_point_arc_m"] + 1e-6)
    # the far half is the mirror image about the division line
    assert t["ft_line_f"][0][1] == pytest.approx(2 * c["division_line_centre_y_m"] - c["free_throw_line_far_edge_y_m"])


def test_fit_h_round_trip():
    pts = np.array([[-1.83, 4.19], [1.83, 4.19], [-1.83, -1.6], [1.83, -1.6], [0.0, 6.75]])
    img = court.apply_h(H_TRUE, pts)
    H = court.fit_h(pts, img)
    assert np.abs(court.apply_h(H, pts) - img).max() < 1e-3


def test_plausible_rejects_a_collapsed_template():
    pts = court.sample_template()
    assert court.plausible(H_TRUE, (720, 1280), pts=pts)
    S = np.diag([0.05, 0.05, 1.0]); S[:2, 2] = [900, 300]
    assert not court.plausible(S @ H_TRUE, (720, 1280), pts=pts)


def test_refine_recovers_a_perturbed_registration():
    mask = render_lines(H_TRUE)
    pts = court.sample_template()
    bad = np.array([[1.0, 0.0, 14.0], [0.0, 1.0, -9.0], [0.0, 0.0, 1.0]]) @ H_TRUE
    H, cost, n = refine_ls(bad, mask, pts)
    assert n > 100 and cost < 2.0
    probe = np.array([[-1.83, 4.19], [1.83, 4.19], [0.0, 6.75]])
    assert np.abs(court.apply_h(H, probe) - court.apply_h(H_TRUE, probe)).max() < 3.0


def test_iou_matrix():
    a = np.array([[0, 0, 10, 10.0]]); b = np.array([[0, 0, 10, 10.0], [5, 0, 15, 10.0], [20, 20, 30, 30.0]])
    iou = iou_matrix(a, b)[0]
    assert iou[0] == pytest.approx(1.0) and iou[1] == pytest.approx(1 / 3, abs=1e-6) and iou[2] == 0.0


def boxes_at(xs, h=100.0, w=40.0):
    return np.array([[x, 200.0, x + w, 200.0 + h] for x in xs])


def test_tracker_keeps_ids_through_motion_and_a_camera_pan():
    tr = Tracker()
    ids = []
    for f in range(40):
        pan = 3.0 * f  # camera pans 3 px per frame; players stand still in the world
        xs = [100.0 + 5 * f - pan, 400.0 - pan, 700.0 + 2 * f - pan]
        A = np.array([[1, 0, -3.0], [0, 1, 0.0]]) if f else None
        out = tr.update(boxes_at(xs), np.array([0.9, 0.9, 0.9]), f, A)
        if f > 5:
            ids.append(sorted(t for t, _, _ in out))
    assert all(i == ids[0] for i in ids) and len(ids[0]) == 3


def test_tracker_does_not_reuse_an_id_after_a_gap():
    tr = Tracker(max_lost=5)
    for f in range(10):
        tr.update(boxes_at([100.0 + f]), np.array([0.9]), f)
    first = tr.next_id
    for f in range(10, 30):
        tr.update(np.zeros((0, 4)), np.zeros(0), f)
    tr.update(boxes_at([110.0]), np.array([0.9]), 30)
    assert tr.next_id == first + 1
