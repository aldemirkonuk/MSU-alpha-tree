"""Known-answer tests of tools/vision/track_diagnose.py on made-up detections (no footage, no private file)."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "vision"))
import track_diagnose as td
from msu_alpha.vision.track import Tracker

WHITE, DARK, GREY = (200.0, 128.0, 128.0, 20.0), (60.0, 150.0, 110.0, 20.0), (120.0, 128.0, 170.0, 20.0)
H_FLOOR = np.array([[60.0, 0, 640.0], [0, 20.0, 150.0], [0, 0, 1.0]])   # court metres -> picture: 60 px a metre across, 20 along


def box(x, foot=400.0, h=120.0):
    return [x - 22.0, foot - h, x + 22.0, foot]


def clip(people, n=200, lost_camera=(), rows=None, registered=True, name="made"):
    """people: functions frame -> None or (box, score, floor flag, lab row)."""
    f_, b_, s_, fl, lab = [], [], [], [], []
    for f in range(n):
        for p in people:
            d = p(f)
            if d is not None:
                f_.append(f); b_.append(d[0]); s_.append(d[1]); fl.append(d[2]); lab.append(d[3])
    cam = np.tile(np.array([1, 0, 0, 0, 1, 0], np.float32), (n, 1)); cam[[0, *lost_camera]] = np.nan
    d = {"frame": np.array(f_, np.int32), "box": np.array(b_, np.float32).reshape(-1, 4), "score": np.array(s_, np.float32), "label": np.array(["person"] * len(f_)),
         "floor": np.array(fl, bool), "lab": np.array(lab, np.float32).reshape(-1, 4), "cam_frame": np.arange(n, dtype=np.int32), "cam": cam}
    return td.Clip(name, d, np.tile(H_FLOOR, (n, 1, 1)) if registered else None, range(n) if registered else (), rows)


def still(x, lab=WHITE, foot=400.0, when=lambda f: True, score=0.9, floor=lambda f: True, h=120.0):
    return lambda f: (box(x, foot, h), score if not callable(score) else score(f), floor(f), lab) if when(f) else None


def tracked(c, **settings):
    c.rows = td.replay(c, settings)[0]
    return c


def test_the_trial_tracker_without_a_setting_is_the_package_tracker():
    rng = np.random.default_rng(3); path = rng.uniform(100, 1100, 12); v = rng.uniform(-4, 4, 12); gone = rng.random((12, 240)) < 0.25
    people = [lambda f, k=k: None if gone[k, f] else (box(path[k] + v[k] * f, 300 + 25 * (k % 5), 110 + 10 * np.sin(f / 9 + k)), float(0.25 + 0.7 * abs(np.sin(f * 0.7 + k))), True, (WHITE, DARK)[k % 2]) for k in range(12)]
    c = clip(people, 240, lost_camera=(90, 91))

    class Old(Tracker):
        pass
    for st in ({}, {"revive": False}, {"fps": 60.0}):
        (a, ta), (b, tb) = td.replay(c, st), td.replay(c, st, Old)
        assert len(a) == len(b) > 1000 and ta.spawns == tb.spawns and ta.revival_log == tb.revival_log
        assert all(x[:2] == y[:2] and np.array_equal(x[2], y[2]) for x, y in zip(a, b))


def test_a_cut_is_told_from_a_failed_camera_motion():
    """Same people before and after: a false reset. Others elsewhere: a cut."""
    c = clip([still(x, when=lambda f: f < 120) for x in (300, 500, 700)] + [still(x, when=lambda f: f >= 120) for x in (390, 900)], lost_camera=(60, 120))
    assert c.resets == [60] and c.cuts == [0, 120] and c.span == [(0, 119), (120, 199)] and c.main == [True, True]
    assert clip([still(300)], registered=False).main == [False]


@pytest.mark.parametrize("cause, person, more", [
    ("detection_missing", still(500, when=lambda f: not 80 <= f < 170), []),
    ("floor_flag_false", still(500, floor=lambda f: not 80 <= f < 170), []),
    ("detection_below_the_score_threshold", still(500, score=lambda f: 0.1 if 80 <= f < 170 else 0.9), []),
    ("merged_or_hidden_behind_another_tracked_person", still(500, when=lambda f: not 80 <= f < 170), [still(512, foot=408.0, h=128.0)]),
])
def test_an_end_gets_the_cause_it_was_made_with(cause, person, more):
    c = clip([person, *more, still(900)])
    T = {"p": [f for f in range(200) if not 80 <= f < 170]}
    rows = [(f, 1 if f < 80 else 2, box(500), 0.9) for f in T["p"]] + [(f, 3, box(900), 0.9) for f in range(200)] + ([(f, 4, box(512, 408.0, 128.0), 0.9) for f in range(200)] if more else [])
    b = td.breaks(c, rows); end = next(e for e in b["ends"] if e["id"] == 1); start = next(s for s in b["starts"] if s["id"] == 2)
    assert end["why"] == start["why"] == cause
    if not more:
        assert "next" not in end   # 91 frames is just over the 3 s in which a new id is taken for the same person
    assert all(e["why"] == "clip_or_shot_border" for e in b["ends"] if e["id"] in (2, 3, 4))


def test_a_weak_box_is_judged_by_what_the_tracker_asks_of_it():
    """The second pass carries a track on with a box of score 0.2 to 0.4, so such a box is not "below the threshold" at an
    end (its floor flag may be why it was refused); an id can only start from 0.5, so at a start it is."""
    t = Tracker(); assert (td.LO, td.NEW) == (t.lo, t.new)
    away = lambda f: 80 <= f < 170
    rows = [(f, 1 if f < 80 else 2, box(500), 0.9) for f in range(200) if not away(f)]
    for floor, end in ((lambda f: True, "detection_there_but_not_matched"), (lambda f: not away(f), "floor_flag_false")):
        b = td.breaks(clip([still(500, score=lambda f: 0.3 if away(f) else 0.9, floor=floor)]), rows)
        assert [e["why"] for e in b["ends"] if e["id"] == 1] == [end] and [s["why"] for s in b["starts"] if s["id"] == 2] == ["detection_below_the_score_threshold"]


def test_a_shot_without_a_camera_is_not_called_a_close_up_when_its_people_are_small():
    def made(h, name):
        c = clip([still(x, h=h) for x in (300, 500, 700)], registered=False, name=name); c.rows = [(f, 1, box(300, h=h), 0.9) for f in range(200)]; return c
    main = tracked(clip([still(x) for x in (300, 500, 700)], name="main")); C = [main, made(118.0, "far"), made(300.0, "near")]
    assert td.playing_scale(C) == {("far", 0): True, ("near", 0): False}
    d = td.diagnose(C); assert d["ids_by_place"]["shot_without_a_camera"]["ids"] == 2 and d["ids_without_a_camera_in_shots_at_playing_scale"] == 1
    assert d["the_crossings_are_drawn_from"]["different_ids"] == 3 and set(d["ends_by_the_number_of_frames_looked_at"]) == {"3", "5", "10", "20"}


def test_a_thrown_away_track_and_the_picture_edge_are_named():
    c = clip([still(300), still(500), still(700)], lost_camera=(100,))
    rows = [(f, k + (3 if f > 100 else 0), box(x), 0.9) for f in range(200) if f != 100 for k, x in ((1, 300), (2, 500), (3, 700))]
    b = td.breaks(c, rows); cause = td.CAUSES[0]
    assert [e["why"] for e in b["ends"] if e["id"] <= 3] == [cause] * 3 and [s["why"] for s in b["starts"] if s["id"] > 3] == [cause] * 3
    leaving = [(f, 1, box(1000 + 3 * f), 0.9) for f in range(80)]
    assert td.breaks(clip([still(300)]), leaving)["ends"][0]["why"] == "edge_of_the_picture"


def test_place_and_the_fewest_ids():
    c = clip([still(640)])
    fr = np.arange(50)
    assert td.place_of(c, fr, np.array([box(640)] * 50)) == "on_the_floor" and td.place_of(c, fr, np.array([box(1200)] * 50)) == "outside_the_lines"   # 9.3 m from the middle line
    rows = [(f, 1, box(400), 0.9) for f in range(50)] + [(f, 2, box(410), 0.9) for f in range(60, 120)] + [(f, 3, box(900), 0.9) for f in range(52, 120)]
    q = td.fewest_ids(c, td.by_id(rows), [1, 2, 3])   # 2 can follow 1; 3 begins 8.3 m away 3 frames later and cannot; 2 and 3 are seen together
    assert q == {"fewest_chains": 2, "most_ids_in_one_frame_summed_over_shots": 2}


def covered(f):
    """Someone whose box shrinks while another person steps in front, who is gone for 40 frames and comes back unchanged."""
    if f < 60 or f >= 110:
        return box(500), 0.9, True, WHITE
    return ([478.0, 280.0, 522.0, 400.0 - 4.0 * (f - 59)], 0.9, True, WHITE) if f < 70 else None


def test_the_lost_box_shrinks_away_and_holding_its_size_brings_the_person_back():
    c = tracked(clip([covered, still(900)]))
    near = lambda rows: {r[1] for r in rows if r[2][0] < 700}
    assert len(near(c.rows)) == 2                      # today: a new id after 40 frames
    gates = dict(td.gate_log(c)); assert "height_of_the_coasted_box" in gates[max(near(c.rows))] and td.LAST_OK in gates[max(near(c.rows))]
    assert td.coasting([c])["after_30_missed_frames"]["height_ratio_p10_p50_p90"][1] < 0.6
    assert len(near(td.replay(c, td.SETTINGS["hold"])[0])) == 1


def test_each_setting_does_what_it_says():
    ids = lambda c, name: len({r[1] for r in td.replay(c, td.SETTINGS[name])[0]})
    flag = clip([still(500, floor=lambda f: not 80 <= f < 90)])
    boxes = lambda name: len(td.replay(flag, td.SETTINGS[name])[0])
    assert boxes("floor_0.5s") == boxes("today") + 10 and ids(clip([still(500, floor=lambda f: False)]), "floor_2s") == 0   # never starts an id
    reset = clip([still(x) for x in (300, 500, 700)], lost_camera=(100,))
    assert ids(reset, "today") == 6 and ids(reset, "camera") == 3
    cut = clip([still(x, when=lambda f: f < 100) for x in (300, 500, 700)] + [still(x, when=lambda f: f >= 100) for x in (390, 600, 900)], lost_camera=(100,))
    assert ids(cut, "camera") == 6                     # a real cut still ends every track
    other = clip([still(500, WHITE, when=lambda f: f < 80), still(505, DARK, when=lambda f: f >= 90)])
    assert ids(other, "today") == 1 and ids(other, "gate_light") == 2   # today the overlap passes hand the id to another kit


def test_swap_signs_count_a_change_of_kit_and_an_impossible_step():
    X = [WHITE] * 5 + [DARK] * 5 + [GREY] * 5; model = td.team_assign.fit_teams(np.array(X) + np.random.default_rng(0).normal(0, 1, (15, 4)))
    c = clip([still(400, WHITE), still(800, DARK)])
    right = [(f, 1, box(400), 0.9) for f in range(200)] + [(f, 2, box(800), 0.9) for f in range(200)]
    n = td.swap_signs(c, right, model); assert n["kit_changes"] == 0 and n["kit_pairs"] == 38 and n["speed_breaks"] == 0
    swapped = [(f, i if f < 100 else 3 - i, b, s) for f, i, b, s in right if f != 100]
    n = td.swap_signs(c, swapped, model); assert n["kit_changes"] == 2 and n["speed_breaks"] == 2 == n["speed_pairs"]   # 6.7 m in 2 frames


def crossing_clips():
    walk = lambda x0, v, lab, foot: lambda f: (box(x0 + v * f, foot), 0.9, True, lab)
    return [tracked(clip([walk(300, 1.5, WHITE, 420.0)], name="a")), tracked(clip([walk(900, -1.5, DARK, 360.0)], name="b"))]


@pytest.mark.parametrize("kind", ["cross", "hide"])
def test_crossings_hold_two_known_people_and_punish_a_wrong_hand_over(kind):
    C = crossing_clips(); S = td.crossings(C, kind, 12, 0)
    key = lambda S: [(s[0], s[1][0], [(f, w, *np.round(b, 6)) for f, w, b in s[4]]) for s in S]
    assert len(S) == 12 and key(S) == key(td.crossings(C, kind, 12, 0)) != key(td.crossings(C, kind, 12, 1))   # the seed decides
    for ci, frames, add, hide, truth in S:
        assert {w for _, w, _ in truth} == {"host", "donor"} and len(frames) == 2 * td.HALF and sum(w == "donor" for _, w, _ in truth) == len(add)
        host, donor = ({f: b for f, w, b in truth if w == k} for k in ("host", "donor"))
        if kind == "hide":
            m = frames[td.HALF]; assert min(donor) >= m and not any(f in host for f in range(m - 7, m + 7))   # gone for 15 frames at least, longer when the donor then covers him
            assert min(host) < m - 38 <= m + 38 <= max(host)

    class Glue(Tracker):   # gives every box the same id at a time: one id for whoever is seen first in the frame
        def update(self, dets, scores, frame, *a, **k):
            return [(1, dets[0], 0.9)] if len(dets) else []
    good, bad = td.judge_crossings(C, S), td.judge_crossings(C, S, make=Glue)
    assert good["scenes"] == 12 and bad["purity"] < good["purity"] and bad["swaps"] >= 6 and bad["scenes_without_break_or_swap"] == 0


def test_only_training_games_are_read(tmp_path):
    for g in ("G05", "G25", "G29", "G37"):
        with pytest.raises(PermissionError):
            td.load_clips(str(tmp_path), g)
    with pytest.raises(PermissionError):
        td.load_clips(str(tmp_path / "G25_run"), "G32")


def test_the_result_file_follows_from_its_own_numbers():
    d = json.loads((ROOT / "results" / "vision" / "track_breaks_g32_g35.json").read_text())
    part = {"G32": "G32_choice", "G35": "G35_confirmation", "G30": "G30_check", "G31": "G31_check"}

    def full(x):
        return {**x, "known_identities": {k: x[k] for k in ("cross", "hide") if k in x}}
    ok = {}
    for g, name in part.items():
        for k, v in d[name].items():
            if k in ("today", "recorded_run"):
                continue
            held = td.passes(g, full(d[name]["today"]), full(v)); ok[g, k] = all(held.values())
            assert v["fails"] == [c for c, h in held.items() if not h] and v["all_hold"] == ok[g, k], (g, k)
    won = [k for g, k in ok if g == "G32" and ok[g, k]]; chosen = min(won, key=lambda k: d["G32_choice"][k]["ids_in_main_views"])
    assert chosen == "gate_hold_camera_floor" and {k for g, k in ok if g == "G35"} == {chosen} and not ok["G35", chosen] and ok["G30", chosen] and ok["G31", chosen]
    assert d["verdict"].startswith("NOTHING ADOPTED") and d["settings_tried_on_G32"] == len(d["G32_choice"]) - 2
    h, D = d["headline"], d["diagnosis"]; assert h["ids"] == 1028 == h["on_the_floor"] + h["in_shots_without_a_camera"] + h["outside_the_lines"] + h["main_view_without_a_camera_position"]
    assert all(sum(p["ids"] for p in D[g]["ids_by_place"].values()) == D[g]["ids"] for g in D)
    assert h["of_these_in_shots_at_playing_scale"] == sum(D[g]["ids_without_a_camera_in_shots_at_playing_scale"] for g in D) <= h["in_shots_without_a_camera"]
    for g in D:
        assert D[g]["ends_by_the_number_of_frames_looked_at"]["5"] == {k: v["n"] for k, v in D[g]["ends_in_main_views"]["causes"].items()}
        for t in ("ends_in_main_views", "starts_in_main_views"):
            x = D[g][t]; assert sum(c["n"] for c in x["causes"].values()) == x["inside_the_picture"] == x["all"] - x["at_a_clip_or_shot_border"] - x["at_the_edge_of_the_picture"]
