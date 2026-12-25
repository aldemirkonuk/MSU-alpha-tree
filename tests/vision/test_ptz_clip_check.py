"""Known-answer tests of the truth-free health check of registered clips. Rows are made from known cameras; no footage."""
import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("scipy")

from msu_alpha.vision import court, ptz

_TOOL = Path(__file__).resolve().parents[2] / "tools" / "vision" / "ptz_clip_check.py"
_spec = importlib.util.spec_from_file_location("ptz_clip_check", _TOOL)
chk = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(chk)

C, COURT, FPS = chk.seq.SYN_C, court.court_block(), 30.0
OK = ("A", "B")


def row(k, y=7.0, f=2200.0, accepted=True, status="keyframes", keys=OK, score=0.1, **kw):
    pan, tilt = chk.seq.aim((0.0, y))
    r = {"frame": k, "status": status, "pan": pan, "tilt": tilt, "f": f, "inliers": 100, "rms_px": 1.0, "n_sources": len(keys),
         "keyframes": [{"keyframe": n, "inliers": 50 + k, "rms_px": 1.0, "pan": pan, "tilt": tilt, "f": 2200.0} for n in keys],
         "score_m": score, "score_max_m": score, "accepted": accepted, "accepted_top_two": accepted, "chain": 0, "keyframes_tried": 7, "seconds": 1.0, "in_step": True}
    if status == "lost":
        r.update(pan=None, tilt=None, f=None, keyframes=[], n_sources=0, score_m=None, score_max_m=None)
    return {**r, **kw}


def bad(k, **kw):
    return row(k, accepted=False, **kw)


def record(rows, game="G32", still="S_1", **kw):
    truth = {"frame": 3, "picture_diff": 0.0, "offset_frames": 0, "n_clicks": 5, "error_m_median": 0.1, "error_m_mean": 0.1, "error_m_max": 0.2, "status": "keyframes",
             "n_sources": 2, "score_m": 0.1, "score_max_m": 0.1, "accepted": True, "accepted_top_two": True, "why": None}
    return {"game": game, "still": still, "C": list(map(float, C)), "keyframes": {"A": 1, "B": 1}, "picture": [720, 1280], "frame_step": 1, "frames_per_second": FPS,
            "rows": rows, "truth": truth, "seconds": 10.0, **kw}


def test_a_smooth_pan_and_zoom_has_no_cut():
    rows = [row(k, y=5 + 8 * k / FPS, f=2200 * 1.01 ** k) for k in range(60)]      # 8 m/s along the floor, 1% zoom a frame
    assert chk.cut_frames(rows, FPS) == [] and chk.segments(rows, FPS) == [(0, 59)]


@pytest.mark.parametrize("after", [dict(y=12.0), dict(f=2200 * 1.3), dict(f=2200 / 1.3)])
def test_a_cut_is_the_first_frame_of_the_new_shot_and_splits_the_run(after):
    rows = [row(k) for k in range(10)] + [row(k, **after) for k in range(10, 20)]
    assert chk.cut_frames(rows, FPS) == [10]
    assert chk.segments(rows, FPS) == [(0, 9), (10, 19)]


def test_tilt_alone_makes_a_cut():
    a = row(0); b = row(1); b["tilt"] = a["tilt"] + np.radians(2.5)
    assert chk.cut_frames([a, b], FPS) == [1]
    b["tilt"] = a["tilt"] + np.radians(1.5)
    assert chk.cut_frames([a, b], FPS) == [] and chk.cut_frames([a, b], FPS, 0.5) == [1]


def test_a_pan_that_flips_by_a_full_turn_is_no_cut():
    rows = [row(k) for k in range(6)]
    for r in rows:
        r["pan"] = np.pi - 0.002 + 0.001 * r["frame"] - (2 * np.pi if r["frame"] >= 3 else 0)
    assert abs(rows[3]["pan"] - rows[2]["pan"]) > 6 and chk.cut_frames(rows, FPS) == []


def test_the_allowance_grows_over_a_gap_and_bad_fits_make_no_cut():
    deg = lambda k, d: {**row(k), "pan": row(0)["pan"] + np.radians(d)}
    gap = [bad(k, y=20.0, f=150.0) for k in range(1, 10)]
    assert chk.cut_frames([deg(0, 0), *gap, deg(10, 15)], FPS) == []               # 45 degrees a second
    assert chk.cut_frames([deg(0, 0), *gap, deg(10, 25)], FPS) == [10]             # 75 degrees a second
    assert chk.segments([deg(0, 0), *gap, deg(10, 15)], FPS) == [(0, 0), (10, 10)]


def test_limits_are_per_second_not_per_frame():
    a, b = row(0), row(1); b["pan"] = a["pan"] + np.radians(1.5)
    assert chk.cut_frames([a, b], 30.0) == [] and chk.cut_frames([a, b], 60.0) == [1]


def test_steadiness_known_answer():
    still = [row(k) for k in range(5)]
    assert [s["residual_m"] for s in chk.steadiness(still, C, (720, 1280), COURT, FPS)] == pytest.approx([0, 0, 0], abs=1e-9)
    jolt = [row(k, f=2210.0 if k == 2 else 2200.0) for k in range(5)]              # one frame off: known floor displacement
    px = np.array([(u * 1280, v * 720) for u, v in chk.POINTS_UV]); at = lambda f: ptz.to_floor(C, *chk.seq.aim((0.0, 7.0)), f, px)
    Xa, Xb = at(2200.0), at(2210.0); far = np.linalg.norm(Xa - Xb, axis=1)
    got = chk.steadiness(jolt, C, (720, 1280), COURT, FPS)
    assert got[1]["residual_m"] == pytest.approx(far[chk.on_court(Xb, COURT)].max())
    assert got[0]["residual_m"] == pytest.approx(far[chk.on_court(Xa, COURT)].max() / 2)


def test_steadiness_needs_three_accepted_frames_and_marks_cuts_and_set_changes():
    rows = [row(0), row(1), bad(2), row(3), row(4), row(5, keys=("B", "A")), row(6, keys=("A", "C")), row(7, keys=("A", "C"), y=12.0), row(8, keys=("A", "C"), y=12.0)]
    got = {s["frame"]: s for s in chk.steadiness(rows, C, (720, 1280), COURT, FPS)}
    assert sorted(got) == [4, 5, 6, 7]
    assert [got[k]["set_changes"] for k in (4, 5, 6, 7)] == [False, True, True, False]   # order and inlier counts do not matter
    assert [got[k]["spans_cut"] for k in (4, 5, 6, 7)] == [False, False, True, True]


def test_a_wrong_but_steady_camera_passes():
    """What the file warns of: every camera 3 degrees off, no residual, no cut."""
    rows = [{**r, "pan": r["pan"] + np.radians(3)} for r in (row(k) for k in range(30))]
    p = chk.report([record(rows)])["pooled"]
    assert p["steadiness_m"]["all"]["max"] == 0 and p["cuts"]["count"] == 0


def test_reasons_are_exclusive_and_ordered():
    odd = bad(0); odd["keyframes"][1]["f"] = 150.0
    assert [chk.reason(r) for r in (row(0), bad(0, status="lost"), bad(0, status="chained", keys=()), bad(0, f=150.0), odd, bad(0, keys=("A",)), bad(0, score=0.5))] \
        == [None, "lost", "chained", "absurd_fit", "absurd_fit", "one_source", "pair_disagreement"]


def _world():
    a = [row(k, y=6.0) for k in range(40)] + [row(k, y=22.0) for k in range(40, 60)] + [bad(60, status="lost"), bad(61, keys=("A",)), bad(62, score=0.6), bad(63, f=150.0, score=20.0)]
    return [record(a), record([row(k, y=22.0) for k in range(20)], game="G35", still="S_2")]


def test_report_known_answer():
    out = chk.report(_world(), {"G32": ["S_1"], "G35": ["S_2", "S_3"]}); p, g = out["pooled"], out["games"]
    assert out["covers"]["clips"] == 2 and out["covers"]["clicked_clips_without_a_record"] == {"G32": [], "G35": ["S_3"]}
    assert (p["frames"], p["accepted"]) == (84, 80)
    assert [(e["still"], e["frame"], e["returns_within_5_frames"]) for e in out["cut_events"]] == [("S_1", 40, False)]
    assert p["steadiness_m"]["within_a_shot"]["max"] == 0 and p["steadiness_m"]["above_0.3_m"] == p["steadiness_m"]["above_0.3_m_spanning_a_cut"] == 2
    assert p["not_accepted"]["by_reason"] == {"lost": 1, "chained": 0, "absurd_fit": 1, "one_source": 1, "pair_disagreement": 1}
    assert (p["view_centre"]["low_y_half"], p["view_centre"]["high_y_half"]) == (40, 40)
    assert g["G32"]["view_centre"]["both_ends_found"] and not g["G35"]["view_centre"]["both_ends_found"]
    assert p["segments"]["longest_s"] == [1.33, 0.67, 0.67]
    assert out["loo_report"]["games"]["G32"]["accepted"] == 60
    assert "frames" not in out["loo_report"]["games"]["G32"]["truth"] and out["loo_report"]["games"]["G32"]["truth"]["truth_frames_accepted"] == 1
    assert "only 2 of the 2 clicked frames" in out["steadiness_is_not_accuracy"]


@pytest.mark.parametrize("y, low, high", [(6.0, 5, 0), (12.6, 5, 0), (12.85, 0, 5), (22.0, 0, 5)])
def test_the_halves_are_named_the_right_way_round_and_meet_at_midcourt(y, low, high):
    """y is measured from the basket, so midcourt is 12.73 m and not half of 28.65 m."""
    v = chk.report([record([row(k, y=y) for k in range(5)])])["pooled"]["view_centre"]
    assert (v["low_y_half"], v["high_y_half"]) == (low, high)
    assert (COURT["end_line_y_m"] + COURT["far_end_line_y_m"]) / 2 == pytest.approx(COURT["division_line_centre_y_m"], abs=1e-3)


def test_a_cut_to_a_view_over_the_horizon_does_not_blank_the_steadiness():
    up = [{**row(k), "tilt": 0.0} for k in range(4, 8)]
    s = chk.report([record([row(k) for k in range(4)] + up)])["pooled"]["steadiness_m"]
    assert all(np.isfinite(v) for v in s["all"].values()) and s["within_a_shot"]["max"] == 0


def test_a_clicked_game_without_any_record_is_named():
    out = chk.report([record([row(k) for k in range(4)])], {"G32": ["S_1"], "G35": ["S_9"]})
    assert out["covers"]["clicked_clips_without_a_record"] == {"G32": [], "G35": ["S_9"]}


@pytest.mark.parametrize("frames", [(2, 1, 0), (0, 1, 1)])
def test_rows_out_of_order_are_refused(frames):
    for f in (chk.cut_frames, chk.segments):
        with pytest.raises(ValueError):
            f([row(k) for k in frames], FPS)


def test_records_the_wording_would_be_false_for_are_refused():
    rows = [row(k) for k in range(4)]; refused = lambda *recs: pytest.raises(SystemExit, chk.report, list(recs)).value.code
    assert "counted twice" in refused(record(rows), record(rows))
    assert "own clicked still" in refused(record(rows, keyframes={"A": 1, "S_1": 1}))
    assert "own clicked still" in refused(record([row(k, keys=("A", "S_1")) for k in range(4)]))
    assert "every_frame" in refused(record(rows, named_settings={"mode": "anchored", "anchor_every": 15}))
    assert "accept rule" in refused(record([row(k, score=0.4) for k in range(4)]))      # a looser limit or the top-two rule
    assert "accept rule" in refused(record([bad(k, score=0.25) for k in range(4)]))     # a stricter limit
    out = chk.report([record(rows, named_settings={"sift_features": 8000})])
    assert out["named_settings"] == {"sift_features": 8000}


def test_a_one_frame_glitch_says_that_the_view_returns():
    out = chk.report([record([row(k, f=3000.0 if k == 10 else 2200.0) for k in range(20)])])
    assert [(e["frame"], e["returns_within_5_frames"]) for e in out["cut_events"]] == [(10, True), (11, False)]


def test_a_clip_without_accepted_frames_is_reported():
    p = chk.report([record([bad(k, status="lost") for k in range(5)])])["pooled"]
    assert p["accepted"] == 0 and p["steadiness_m"]["all"] == {"n": 0} and p["segments"]["count"] == 0 and p["accepted_focal_px"] is None


def test_refusals():
    with pytest.raises(SystemExit):
        chk.report([record([row(0)], game="G37")])
    with pytest.raises(SystemExit):
        chk.report([record([row(0)], frame_step=2)])


def test_command_line_writes_strict_json(tmp_path, monkeypatch):
    for r in _world():
        (tmp_path / f"ptzloo_{r['game']}_{r['still']}_rows.json").write_text(json.dumps(r))
    monkeypatch.setattr("sys.argv", ["x", "--rows-dir", str(tmp_path), "--out", str(tmp_path / "out.json")])
    chk.main()
    text = (tmp_path / "out.json").read_text()
    assert json.loads(text, parse_constant=lambda s: pytest.fail(s))["covers"]["clips"] == 2 and str(tmp_path) not in text


def test_public_record_is_aggregate_only():
    path = _TOOL.parents[2] / "results" / "vision" / "ptz_clips_g32_g35.json"
    text = path.read_text(); d = json.loads(text)
    assert not re.search(r"/Users/|@|\.mp4", text) and '"rows"' not in text and '"C"' not in text and '"error_m"' not in text and set(d["games"]) <= set(chk.seq.TRAINING_GAMES)
    p = d["pooled"]
    assert p["accepted"] + sum(p["not_accepted"]["by_reason"].values()) == p["frames"] == sum(g["frames"] for g in d["loo_report"]["games"].values())
    assert p["accepted"] == sum(g["accepted"] for g in d["loo_report"]["games"].values()) and p["cuts"]["count"] == len(d["cut_events"])
