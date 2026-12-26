"""Known-answer tests of tools/vision/floor_test.py on a drawn camera and made-up detections (no footage, no private file)."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "vision"))
import floor_test as ft
import track_diagnose as td
from msu_alpha.vision import court, ptz

WHITE, DARK, GREY = (200.0, 128.0, 128.0, 20.0), (60.0, 150.0, 110.0, 20.0), (120.0, 128.0, 170.0, 20.0)
K = ft.COURT; SX, E0, E1 = K["sideline_x_m"], K["end_line_y_m"], K["far_end_line_y_m"]
C = np.array([24.0, 12.7, -8.5])


def camera(x=0.0, y=12.7, f=1300.0):
    d = np.array([x, y, 0.0]) - C
    return ptz.homography(C, float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d))), f)


H = camera(); HINV = np.linalg.inv(H)


def person(x, y, h=100.0, w=40.0):
    """A box whose bottom centre is the picture of the floor point (x, y)."""
    u, v = court.apply_h(H, np.array([[x, y]]))[0]
    return [u - w / 2, v - h, u + w / 2, v]


def clip(people, n=200, name="made", accepted=None, bridged=()):
    """people: functions frame -> None or (box, score, colour flag, lab row)."""
    rows = [(f, *d) for f in range(n) for p in people if (d := p(f)) is not None]; cam = np.tile(np.array([1, 0, 0, 0, 1, 0], np.float32), (n, 1)); cam[0] = np.nan
    d = {"frame": np.array([r[0] for r in rows], np.int32), "box": np.array([r[1] for r in rows], np.float32).reshape(-1, 4), "score": np.array([r[2] for r in rows], np.float32),
         "label": np.array(["person"] * len(rows)), "floor": np.array([r[3] for r in rows], bool), "lab": np.array([r[4] for r in rows], np.float32).reshape(-1, 4), "cam_frame": np.arange(n, dtype=np.int32), "cam": cam}
    c = td.Clip(name, d, np.tile(H, (n, 1, 1)), range(n) if accepted is None else accepted); c.Hinv_bridged = {**{f: HINV for f in bridged}, **c.Hinv}
    c.rows = td.replay(c)[0]
    return c


def stand(x, y, lab=WHITE, colour=lambda f: True, score=0.9):
    return lambda f: (person(x, y), score, colour(f), lab)


def test_the_foot_point_and_the_distance_outside_the_lines():
    P = np.array([[0.0, 5.0], [-SX - 0.7, 10.0], [SX + 0.2, 20.0], [0.0, E0 - 1.2], [3.0, E1 + 2.0], [-SX - 3.0, E0 - 4.0], [SX - 0.4, 12.0]])
    got = ft.feet([person(x, y) for x, y in P], HINV); assert np.allclose(got, P, atol=1e-6)
    assert np.allclose(ft.outside_m(got), [-min(SX, 5 - E0), 0.7, 0.2, 1.2, 2.0, 5.0, -0.4], atol=1e-6)
    assert ft.camera_flag([person(*p) for p in P], HINV, 0.5).tolist() == [True, False, True, False, False, False, True]
    assert [ft.side(p) for p in P[1:5]] == ["far_sideline", "near_sideline", "end_line", "end_line"]


def test_a_box_that_ends_above_the_horizon_is_nowhere():
    b = [[600, -900, 640, -700], person(0, 5)]   # the first would land on the floor BEHIND the camera
    xy = ft.feet(b, HINV); assert np.isnan(xy[0]).all() and np.isfinite(xy[1]).all()
    assert ft.outside_m(xy)[0] == np.inf and ft.camera_flag(b, HINV, 1.5).tolist() == [False, True]
    assert ft.camera_flag(b, -3 * HINV, 1.5).tolist() == [False, True]   # the scale and sign of a homography mean nothing


def test_the_camera_flag_stands_only_where_a_camera_is():
    c = clip([stand(0, 5, colour=lambda f: False), stand(-SX - 2, 10)], n=60, accepted=range(35), bridged=(35, 36)); g = ft.with_camera_flag(c, 0.5)
    for f in range(60):
        assert g.at[f]["floor"].tolist() == ([True, False] if f <= 36 else [False, True]) and c.at[f]["floor"].tolist() == [False, True]
    assert set(ft.cameras(c)) == set(range(37)) and len(c.Hinv) == 35


def test_hidden_feet_move_a_person_away_from_the_camera_by_the_line_of_sight():
    c = clip([stand(0, 12.7)], n=20); r = ft.hidden_feet([c]); s = r["lowest_20_percent_hidden"]["all"]
    b = np.array([person(0, 12.7)]); b[0, 3] -= 20; want = np.linalg.norm(ft.feet(b, HINV)[0] - [0, 12.7])
    assert s["metres_p10_p50_p90"][1] == pytest.approx(want, abs=0.006) and s["share_moved_away_from_the_camera"] == 1.0
    a = clip([stand(-SX + 0.1, 12.7)], n=20); q = ft.hidden_feet([a])["lowest_20_percent_hidden"]["share_of_people_inside_who_would_fail"]
    assert q["0.25"] == 1.0   # beside the far line a fifth of the body is enough to leave the court


def test_boxes_are_counted_where_they_belong():
    front = lambda f: (person(-1.5, 5.0, h=100.0), 0.9, True, DARK)
    c = clip([stand(0, 1.0, colour=lambda f: False), stand(-SX - 0.3, 10), stand(-SX - 2.5, 15, score=0.3), front], n=10)
    r = ft.compare_flags([c]); a, b = r["boxes_a_track_may_use_score_0.2"], r["boxes_an_id_may_start_from_score_0.5"]
    assert (a["boxes"], b["boxes"]) == (40, 30) and b["by_margin"]["0.25"] == {"camera_true": 20, "agree": pytest.approx(1 / 3, abs=1e-4), "only_camera": 10, "only_colour": 10, "both": 10, "neither": 0}
    assert a["inside_the_lines"]["colour_false_by_part_of_the_floor"]["lane"]["colour_false"] == 10 and a["outside_the_lines_by_side"]["far_sideline"]["boxes"] == 20
    for g in ft.MARGINS:
        m = a["by_margin"][str(g)]; assert m["both"] + m["only_camera"] + m["only_colour"] + m["neither"] == 40
    assert sum(x["boxes"] for x in a["by_metres_outside_the_lines"]) == 40
    lo, up = np.array([100.0, 100, 140, 200]), np.array([[105.0, 150, 145, 260]]); assert ft.covered(lo, up) and not ft.covered(up[0], lo[None])


def test_a_second_box_on_the_same_person_hides_nobody():
    a = person(0, 5); second = [a[0] + 2, a[1] + 6, a[2] + 2, a[3] + 6]; front = [a[0] + 5, a[1] + 55, a[2] + 5, a[3] + 55]
    d = lambda other, score: {"box": np.array([a, other]), "score": np.array([0.9, score])}
    seen = [ft.covered(np.array(a), ft.others_of(x, 0)) for x in (d(second, 0.9), d(front, 0.9), d(front, 0.3))]
    assert seen == [False, True, False] and ft.covered(np.array(a), np.array([second]))   # the last: what counting every box gave
    assert ft.second_boxes([a, second, front]) == 1 and ft.second_boxes([a]) == ft.second_boxes([]) == 0


def test_a_false_colour_flag_no_longer_breaks_a_track_and_the_set_in_person_is_asked_too():
    gone = lambda f: not 60 <= f < 140; c = clip([stand(0, 5, colour=gone), stand(3, 15)]); g = ft.with_camera_flag(c, 0.5); rows = td.replay(g)[0]
    assert len({r[1] for r in rows}) == 2 and len(rows) > len(c.rows) + 70
    p = ft.people([c], [g], {}); q = ft.people([c], [c], {}); assert p["mean"] > q["mean"] + 0.3 and p["share_above_13"] == 0 and p["most"] == 2
    add = {f: {"box": np.array([person(-SX - 1.0, 9.0)]), "score": np.array([0.9]), "floor": np.array([True]), "lab": np.array([WHITE])} for f in (3, 4)}
    s = [(0, [3, 4], add, {}, [])]; t = ft.scenes_with_camera_flag([c], s, 0.5); assert not t[0][2][3]["floor"][0] and add[3]["floor"][0] and ft.scenes_with_camera_flag([c], s, 1.5)[0][2][3]["floor"][0]


def made(ids, idf1=0.9, above=0.0):
    x = {"swaps": 10, "idf1": idf1}
    return {"ids_in_main_views": ids, "boxes": 1000, "swap_signs": {"kit_changes": 1, "kit_window_pairs": 100, "speed_breaks": 1, "speed_pairs": 100}, "known_identities": {"cross": x, "hide": x}, "people_per_frame": {"share_above_13": above}}


def test_the_choice_follows_the_written_rule():
    a = {"today": made(100), "camera_0.5m": made(85), "camera_1.0m": made(85), "camera_1.5m": made(80, 0.8), "camera_0.5m_gate_hold_camera": made(50), "gate_hold_camera": made(10)}
    assert ft.choose(a)[0] == "camera_0.5m"            # stage A before stage B, the smaller margin at a tie, a failed one never
    b = {**a, "camera_0.5m": made(95), "camera_1.0m": made(95)}; assert ft.choose(b)[0] == "camera_0.5m_gate_hold_camera"
    b["camera_0.5m_gate_hold_camera"] = made(95); assert ft.choose(b)[0] is None and "gate_hold_camera" not in ft.choose(b)[1]
    assert ft.crowded(made(1), made(1, above=0.1)) and not ft.crowded(made(1), made(1))


def test_a_choice_needs_every_setting_of_the_rule_from_the_right_game_and_code():
    A = {f"camera_{m}m": made(95) for m in ft.MARGINS}; B = {f"camera_{m}m_gate_hold_camera": made(80) for m in ft.MARGINS}
    f = lambda x, game="G32", code=None: {"game": game, "code_sha256": code or ft.fingerprint(), "settings": x}; T = {"today": made(100)}
    assert ft.choose(ft.complete([f({**T, **A}), f(B)]))[0] == "camera_0.25m_gate_hold_camera"
    won = {**A, "camera_1.0m": made(80)}; assert ft.choose(ft.complete([f({**T, **won})]))[0] == "camera_1.0m"   # the second stage is not needed then
    few = {k: v for k, v in A.items() if k != "camera_1.0m"}
    for bad in ([f({**T, **B})], [f({**T, **A})], [f({**T, **few}), f(B)], [f(A), f(B)], [f({**T, **A}), f(B, "G30")], [f({**T, **A}), f(B, code={"x": "y"})], [f({**T, **A}), f({**B, **T})]):
        with pytest.raises(SystemExit):
            ft.complete(bad)


def test_no_setting_runs_on_a_game_kept_for_the_confirmation(tmp_path, monkeypatch):
    read = []; monkeypatch.setattr(td, "load_clips", lambda runs, game: read.append(game) or [clip([stand(0, 5)], n=3)]); monkeypatch.setattr(td, "add_bridge", lambda c, p: None)
    monkeypatch.setattr(ft, "trial", lambda c, names: {}); go = lambda what, g: ft.main([what, "--runs", "x", "--ptz", "y", "--game", g, "--out", str(tmp_path / "o.json")])
    for what in ("trial", "flags"):
        for g in ("G33", "G34", "G35", "G36", "G38"):
            with pytest.raises(SystemExit):
                go(what, g)
        with pytest.raises(PermissionError):
            go(what, "G37")
    assert not read; go("trial", "G32"); assert read == ["G32"] and json.loads((tmp_path / "o.json").read_text())["game"] == "G32"


def test_the_confirmation_is_read_once_and_only_as_frozen(tmp_path, monkeypatch):
    s = json.loads(json.dumps(ft.frozen_setting("camera_1.0m_gate_hold_camera"))); F = {"setting": s, "setting_sha256": ft.digest(s), "code_sha256": ft.fingerprint()}; m = tmp_path / "done.json"; calls = []
    load = lambda: calls.append(1) or ["clips"]
    with pytest.raises(PermissionError):
        ft.confirm("G25", F, load, m)
    for g, f in [*((g, F) for g in ft.USED), ("G34", {**F, "setting": None}), ("G34", {**F, "setting": {**s, "margin_m": 0.5}}), ("G34", {**F, "code_sha256": {}})]:
        with pytest.raises(SystemExit):
            ft.confirm(g, f, load, m)
    assert not calls
    monkeypatch.setattr(ft, "readiness", lambda c: {"ready": False}); ran = []; monkeypatch.setattr(ft, "trial", lambda c, names: ran.append(m.exists()) or {k: made(100 if k == "today" else 95) for k in names})
    assert ft.confirm("G34", F, load, m)["verdict"].startswith("not run") and not ran and not m.exists()
    monkeypatch.setattr(ft, "readiness", lambda c: {"ready": True}); got = ft.confirm("G34", F, load, m)
    assert got["verdict"] == "confirmed" and ran == [True] and got["conditions"]["all_hold"]
    with pytest.raises(SystemExit):
        ft.confirm("G34", F, load, m)
    with pytest.raises(SystemExit):
        ft.confirm("G34", F, load)   # nowhere to write that it was read
    here, there = tmp_path / "copy.json", tmp_path / "game.json"; ran.clear(); ft.confirm("G34", F, load, here, there); assert here.exists() and there.exists()
    here.unlink()                    # a copied frozen file has no marker beside it; the game's folder still has one
    with pytest.raises(SystemExit):
        ft.confirm("G34", F, load, here, there)
    assert len(ran) == 1
    with pytest.raises(SystemExit):
        ft.outside_the_repository(str(ROOT / "results" / "vision" / "x.json"))


def test_a_game_is_ready_only_with_every_precondition(monkeypatch):
    c = clip([stand(0, 5), stand(3, 15)]); half = clip([stand(0, 5), stand(3, 15)], accepted=range(90)); n = {"ids": 15, "scenes": ft.SCENES}
    monkeypatch.setattr(td, "pieces", lambda clips: [(0, i) for i in range(n["ids"])]); monkeypatch.setattr(td, "crossings", lambda clips, k, m, seed: [0] * n["scenes"])
    assert ft.readiness([c] * 4)["ready"] and not ft.readiness([c] * 3)["ready"] and not ft.readiness([half] * 4)["ready"]
    n["ids"] = 14; assert not ft.readiness([c] * 4)["ready"]
    n.update(ids=15, scenes=149); assert not ft.readiness([c] * 4)["ready"]


def test_a_small_game_is_not_ready():
    r = ft.readiness([clip([stand(0, 5), stand(3, 15)])]); assert not r["ready"] and r["clips"] == 1 and r["camera_share_of_main_view_frames"] == 1.0


def test_the_result_file_follows_from_its_own_numbers():
    d = json.loads((ROOT / "results" / "vision" / "floor_test_g32.json").read_text()); T = d["trial_on_G32"]
    name, V = ft.choose({k: v for k, v in T.items() if k in ft.SETTINGS}); assert name == d["choice"]["name"] == d["frozen"]["setting"]["name"]
    assert all(T[k]["fails"] == [c for c, h in v.items() if not h and c != "all_hold"] and T[k]["warning_more_frames_above_13"] == ft.crowded(T["today"], T[k]) for k, v in V.items())
    old = json.loads((ROOT / "results" / "vision" / "track_breaks_g32_g35.json").read_text())["G32_choice"]["today"]
    assert all(T["today"][k] == old[k] for k in ("ids", "ids_in_main_views", "boxes", "swap_signs")) and all(T["today"]["known_identities"][k]["swaps"] == old[k]["swaps"] for k in ("cross", "hide"))
    assert d["frozen"]["setting_sha256"] == ft.digest(d["frozen"]["setting"]) and d["verdict"].startswith("NOTHING ADOPTED")
    R = d["who_the_flags_let_in_on_8_stills"]["roles"]; assert sum(r["boxes"] for r in R.values()) == 134
    assert "/Users/" not in json.dumps(d) and d["frozen"]["code_sha256"]["floor_test.py"] == ft.fingerprint()["floor_test.py"]   # an edit blocks confirm: run the trial and freeze again
    S = d["other_draws_of_the_crossings"]; keep = lambda t, x: all(x[k]["swaps"] <= t[k]["swaps"] and x[k]["idf1"] >= t[k]["idf1"] for k in ("cross", "hide"))
    for k in ("frozen", "colour_flag_same_tracker", "frozen_with_the_set_in_person_always_on_the_floor"):
        assert S["draws_that_meet_the_four_crossing_conditions"][k] == sum(keep(r["today"], r[k]) for r in S["by_seed"].values())
    assert all(S["by_seed"]["0"][a][k][x] == T[b]["known_identities"][k][x] for a, b in (("today", "today"), ("frozen", name), ("colour_flag_same_tracker", ft.REPORTED)) for k in ("cross", "hide") for x in ("swaps", "idf1"))
