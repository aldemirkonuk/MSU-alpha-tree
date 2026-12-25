"""Bridge from tagger exports to label files (msu_alpha.vision.labels, tools/vision/labels_from_tagger.py).
Everything here is hand-made: an invented register, invented recording names, invented exports in the three schemas."""
import importlib.util
import json
import os
import re
from pathlib import Path

import pytest

from msu_alpha.vision import events, labels

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("_labels_from_tagger_for_tests", ROOT / "tools" / "vision" / "labels_from_tagger.py")
tool = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(tool)

TRAIN, TRAIN2, GOLD, HOLD, RATE, ODD = "rec_train_a", "rec_train_b", "rec_gold", "rec_hold", "rec_rate", "rec_odd"
REGISTER = {"codes": {TRAIN: "G30", TRAIN2: "G31", GOLD: "G05", HOLD: "G25", RATE: "G37", ODD: "G99"},
            "roles": {"development": [TRAIN, TRAIN2, HOLD, ODD], "extra": [GOLD], "frame_rate_tier": [RATE]},
            "development_training": [TRAIN, TRAIN2, ODD], "development_holdout": [HOLD], "held_out": [GOLD, RATE]}
# possession 001: one stretch of the recording; 002: two stretches with 20 s of dead time cut out between them
POSS = {TRAIN: {f"{TRAIN}#001": {"segs": [[50.0, 20.0]], "clock": [[0.0, 1, 1200], [1.0, 1, 1199], [5.0, 1, 1195]]},
                f"{TRAIN}#002": {"segs": [[100.0, 10.0], [130.0, 5.0]], "clock": [[2.0, 1, 900], [12.0, 2, 890]]}},
        TRAIN2: {f"{TRAIN2}#007": {"segs": [[10.0, 30.0]], "clock": []}}}


@pytest.fixture(autouse=True)
def private_root_is_the_test_folder(tmp_path, monkeypatch):
    """Label files may be written under the private folder only; in the tests that folder is the test's own temporary one."""
    monkeypatch.setattr(labels, "PRIVATE_ROOT", tmp_path)


@pytest.fixture
def reg(tmp_path):
    p = tmp_path / "games.json"; p.write_text(json.dumps(REGISTER))
    return labels.load_register(p)


def poss(key):
    return POSS[key]   # a KeyError here means a refused game's possessions were asked for


def tag(i, key, n, t, vt=None, **kw):
    return {"id": f"t{i}", "gk": key, "pid": f"{key}#{n}", "team": "Home", "t": t, "vt": vt, "clock": None, "fam": "on", "type": "pnr", "exit": None,
            "read": "use", "action": None, "cov": "drop", "scr": "15", "usr": "3", **kw}


# ------------------------------------------------------------------------------------------------ register and guard
def test_register_roles(reg):
    assert reg.roles == {"G30": "training", "G31": "training", "G05": "gold (extra)", "G25": "holdout", "G37": "gold (frame_rate_tier)", "G99": "training"}
    assert labels.role_of(reg, TRAIN) == ("G30", "training") and labels.role_of(reg, code="G05") == ("G05", "gold (extra)")
    assert labels.role_of(reg, "never_heard_of") == (None, "unknown") and labels.role_of(reg, None) == (None, "unknown")


@pytest.mark.parametrize("change", [{"codes": {TRAIN: "G30", GOLD: "G30"}}, {"development_holdout": [TRAIN]}, {"held_out": [TRAIN]}, {"codes": {}},
                                    {"gold_v0": [TRAIN2]}, {"coded": [TRAIN]}])
def test_register_that_contradicts_itself_is_an_error(tmp_path, change):
    p = tmp_path / "games.json"; p.write_text(json.dumps({**REGISTER, **change}))
    with pytest.raises(ValueError):
        labels.load_register(p)


def test_guard_passes_training_and_names_the_role_of_everything_else(reg):
    assert labels.require_training(reg, TRAIN) == "G30" and labels.require_training(reg, code="G31") == "G31"
    for key, words in ((GOLD, "G05 is a gold (extra) game"), (HOLD, "G25 is a holdout game"), (RATE, "G37 is a gold (frame_rate_tier) game"),
                       ("never_heard_of", "role unknown"), (ODD, "not in events.TRAINING_GAMES")):
        with pytest.raises(labels.LabelRefused, match=re.escape(words)):
            labels.require_training(reg, key)
    with pytest.raises(labels.LabelRefused):
        labels.require_training(reg, code="G26")   # a code the register does not hold


def test_no_recording_name_is_kept_in_the_code():
    for f in ("src/msu_alpha/vision/labels.py", "tools/vision/labels_from_tagger.py"):
        assert not re.search(r"\d{4}-\d{2}-\d{2}_\w+_(at|vs)_", (ROOT / f).read_text())


# -------------------------------------------------------------------------------------------------------- conversions
def test_clip_seconds_to_recording_seconds():
    segs = POSS[TRAIN][f"{TRAIN}#002"]["segs"]
    assert labels.clip_to_recording(segs, 0) == 100.0 and labels.clip_to_recording(segs, 4.5) == 104.5
    assert labels.clip_to_recording(segs, 10.0) == 110.0      # the end of the first stretch belongs to it, as in the tagger
    assert labels.clip_to_recording(segs, 10.5) == 130.5      # past the cut: 20 s of dead time are skipped
    assert labels.clip_to_recording(segs, 15.0) == 135.0
    for bad in (15.1, -0.1, None, float("nan"), "3", True):
        assert labels.clip_to_recording(segs, bad) is None
    assert labels.clip_to_recording([], 1.0) is None and labels.clip_to_recording(None, 1.0) is None


def test_recording_seconds_to_frames():
    assert labels.recording_to_frame(104.5) == 3135 and labels.recording_to_frame(104.5, fps=60) == 6270
    assert labels.recording_to_frame(104.5, 30, clip_start_s=100.0, n_frames=3600) == 135
    assert labels.recording_to_frame(99.0, 30, clip_start_s=100.0) is None            # before the clip
    assert labels.recording_to_frame(220.0, 30, clip_start_s=100.0, n_frames=3600) is None  # frame 3600 is one past the end
    assert labels.recording_to_frame(219.98, 30, clip_start_s=100.0, n_frames=3600) == 3599


def test_clock_and_locate():
    p = POSS[TRAIN][f"{TRAIN}#002"]
    assert labels.clock_at(p["clock"], 5.0) == (1, 900.0) and labels.clock_at(p["clock"], 12.0) == (2, 890.0)
    assert labels.clock_at(p["clock"], 0.5) == (1, 900.0)    # before the first reading: the first one, as the tagger shows
    assert labels.clock_at([], 3.0) is None
    assert labels.locate(p, 12.0) == {"clip_t": 12.0, "recording_s": 132.0, "frame": 3960, "period": 2, "clock_s": 890.0}
    assert labels.locate(p, 99.0) is None


def test_possession_file_is_read_for_training_games_only(reg, tmp_path):
    data = {"built": "x", "games": [{"meta": {"key": k}, "possessions": [{"id": pid, "n": 1, **v, "lines": ["private"]} for pid, v in ps.items()]} for k, ps in POSS.items()]
            + [{"meta": {"key": GOLD}, "possessions": [{"id": f"{GOLD}#001", "segs": [[0, 9]], "clock": []}]}]}
    f = tmp_path / "data.js"; f.write_text("window.SCREENS_DATA = " + json.dumps(data) + ";\n")
    got = labels.load_possessions(f, TRAIN, reg)
    assert got == POSS[TRAIN]                                  # segs and clock only, and of this game only
    for key in (GOLD, HOLD, "never_heard_of"):
        with pytest.raises(labels.LabelRefused):
            labels.load_possessions(tmp_path / "does_not_exist.js", key, reg)   # refused before the file is opened


# --------------------------------------------------------------------------------------------------- (a) screen tagger
def screen_export():
    tags = [tag(1, TRAIN, "001", 4.0, vt=54.0),
            tag(2, TRAIN, "002", 12.0, vt=132.0, fam="off", type="pin", exit="curl"),
            tag(3, TRAIN, "002", 12.0, vt=140.0),                 # stored recording time disagrees: the clip was cut again
            tag(4, TRAIN, "002", 40.0),                           # outside the clip
            tag(5, TRAIN, "009", 1.0),                            # possession not in the data
            tag(1, TRAIN, "001", 5.0),                            # id repeated
            tag(6, GOLD, "001", 3.0, vt=3.0), tag(7, GOLD, "002", 3.0), tag(8, HOLD, "001", 3.0), tag(9, "never_heard_of", "001", 3.0)]
    states = {f"{TRAIN}#001": {"upd": 1, "hc": True, "co": 2, "hu": {"bump": 1}, "ht": [["co", 3.0], ["bump", 6.0], ["co", None]],
                               "cd": [{"t": 3.0, "shot": 1, "d": "33", "o": ""}, {"t": None, "shot": None, "d": "", "o": " 4 "}]},
              f"{TRAIN}#002": {"upd": 1, "unclear": True, "hc": True, "co": 0},                   # counted, none: a label; its tag carries the unclear flag
              f"{TRAIN}#003": {"upd": 1, "none": True},                                           # no screen: a label; hustle never counted
              f"{TRAIN}#004": {"upd": 1, "none": True, "unclear": True, "hc": True, "co": 1, "coq": True},   # unclear twice: no label
              f"{TRAIN}#005": {"upd": 1, "hc": True, "hu": {"sprint": 1}},                        # unknown hustle type
              f"{TRAIN}#006": {"upd": 1, "co": 1},                                                # counted before the details existed; possession unknown
              f"{GOLD}#001": {"upd": 1, "hc": True, "co": 3}, f"{HOLD}#001": {"upd": 1, "none": True}}
    return {"schema": labels.SCREENS, "exported": "2099-01-01T00:00:00.000Z", "games": [{"key": k, "title": "x", "cbbd_id": 1} for k in REGISTER["codes"]],
            "tags": tags, "possessions": states}


def test_screen_tags_and_hustle_counts(reg):
    c = labels.from_screen_tags(screen_export(), reg, poss)
    assert sorted(c.files) == ["hustle_G30.json", "screens_G30.json"]            # nothing for G05, G25 or the unknown game
    s, h = c.files["screens_G30.json"], c.files["hustle_G30.json"]
    assert s["game"] == "G30" and s["confirmed_by_owner"] is True and s["fps"] == 30.0 and s["source"]["schema"] == labels.SCREENS
    assert [t["id"] for t in s["tags"]] == ["t1", "t2"]
    assert s["tags"][0] == {"id": "t1", "possession": "001", "clip_t": 4.0, "recording_s": 54.0, "frame": 1620, "period": 1, "clock_s": 1199.0, "fam": "on", "type": "pnr",
                            "exit": None, "read": "use", "action": None, "cov": "drop", "scr": "15", "usr": "3", "team": "Home", "possession_marked_unclear": False}
    assert (s["tags"][1]["recording_s"], s["tags"][1]["frame"], s["tags"][1]["period"], s["tags"][1]["possession_marked_unclear"]) == (132.0, 3960, 2, True)
    assert s["possessions_without_screen"] == ["003"]
    assert [p["possession"] for p in h["possessions"]] == ["001", "002"]
    p1 = h["possessions"][0]
    assert p1["counts"] == {"co": 2, "cont": 0, "bump": 1, "dbl": 0, "stunt": 0, "rot": 0, "defl": 0, "chg": 0, "dive": 0, "box": 0}
    assert [(x["type"], x["recording_s"], x["frame"]) for x in p1["presses"]] == [("co", 53.0, 1590), ("bump", 56.0, 1680), ("co", None, None)]
    assert [(x["recording_s"], x["shot"], x["defender"], x["player"]) for x in p1["closeouts"]] == [(53.0, True, "33", None), (None, None, None, "4")]
    assert p1["n_times_not_placed"] == 2
    assert h["possessions"][1]["counts"]["co"] == 0 and h["possessions"][1]["presses"] == []
    r = c.report
    assert r["games"]["G30"] == {"role": "training", "refused": False, "why": "", "rows_in_export": {"screen_tags": 6, "possession_states": 6},
                                 "labels_written": {"screen_tags": 2, "possessions_without_screen": 1, "hustle_possessions": 2}}
    assert r["games"]["G05"]["refused"] and r["games"]["G05"]["role"] == "gold (extra)" and r["games"]["G05"]["rows_in_export"] == {"screen_tags": 2, "possession_states": 1}
    assert "gold (extra)" in r["games"]["G05"]["why"] and r["games"]["G05"]["labels_written"] == {}
    assert r["games"]["G25"]["role"] == "holdout" and r["games"]["unknown"]["role"] == "unknown"
    assert r["n_rows_in_export"] == 18 and r["n_rows_refused_game_not_training"] == 6 and r["rows_refused_by_role"] == {"gold (extra)": 3, "holdout": 2, "unknown": 1}
    assert r["n_rows_left_out_in_training_games"] == {"tag_time_disagrees_with_possession_data": 1, "tag_time_outside_possession_clip": 1, "tag_possession_unknown": 1,
                                                      "tag_malformed_or_repeated": 1, "no_screen_possession_marked_unclear": 1,
                                                      "hustle_possession_unclear_or_not_seen": 1, "hustle_state_malformed": 1, "hustle_possession_unknown": 1}
    assert r["n_labels_written"] == 5
    assert TRAIN not in json.dumps(c.files) + json.dumps(r) and GOLD not in json.dumps(r)   # codes only; no recording name leaves


def test_export_on_a_gold_game_is_refused_and_nothing_is_written(reg, tmp_path, capsys):
    """The owner's screen tags so far are all on a gold game: such an export gives no label file at all."""
    export = {"schema": labels.SCREENS, "exported": "2099-01-01T00:00:00.000Z", "games": [{"key": GOLD}],
              "tags": [tag(i, GOLD, f"{i % 25:03d}", 3.0, vt=3.0) for i in range(50)], "possessions": {f"{GOLD}#{i:03d}": {"upd": 1, "none": i < 6} for i in range(25)}}
    def never(key):
        raise AssertionError("possession data of a refused game was asked for")
    c = labels.from_screen_tags(export, reg, never)
    assert c.files == {} and c.report["n_labels_written"] == 0 and c.report["n_rows_refused_game_not_training"] == 75
    assert c.report["rows_refused_by_role"] == {"gold (extra)": 75}
    # the same through the tool, with a real output folder: the folder is not even created
    (tmp_path / "games.json").write_text(json.dumps(REGISTER)); (tmp_path / "export.json").write_text(json.dumps(export)); out = tmp_path / "labels_out"
    code = tool.main([str(tmp_path / "export.json"), "--register", str(tmp_path / "games.json"), "--possessions", str(tmp_path / "no_such_data.js"), "--out-dir", str(out)])
    io = capsys.readouterr(); summary = json.loads(io.out)
    assert code == 0 and not out.exists() and summary["label_files"] == [] and summary["n_label_files_written"] == 0
    assert "game G05 is a gold (extra) game, not a training game" in io.err and "75 rows counted, none converted" in io.err
    assert GOLD not in io.out and GOLD not in io.err


# ------------------------------------------------------------------------------------------------- (b) closeout review
def review_row(key, n, suffix, a, clip_t=4.0, kind="suggested", s_shot=True, s_def="33", **own):
    r = {"id": f"{key}#{n}|{suffix}", "n": int(n), "kind": kind, "clip_t": clip_t, "suggested_shot": s_shot, "suggested_defender": s_def, "suggested_player": "A Name", "upd": 1, **own}
    return {**r, "a": a} if a else r


def review_export():
    rows = [review_row(TRAIN, "001", "c0", "yes", 4.0, shot=True, d="12"),                        # confirmed, shot marked by the owner
            review_row(TRAIN, "001", "c1", "yes", 6.0),                                           # confirmed, shot question not touched
            review_row(TRAIN, "001", "c2", "no", 8.0, shot=True),                                 # suggestion rejected by the owner
            review_row(TRAIN, "002", "c0", "yes", 3.0, s_shot=False, shot=False),                 # a closeout without a shot: out of the attempts
            review_row(TRAIN, "002", "s14:50", "no", 12.0, kind="contest", s_def=""),             # a shot of the play-by-play, not a closeout
            review_row(TRAIN, "002", "s14:41", "yes", 14.0, kind="uncontested", s_def=""),        # the owner overrules the suggestion
            review_row(TRAIN, "001", "s19:55", "unsure", 9.0, kind="contest"),                    # not a label
            review_row(TRAIN, "001", "s19:40", "maybe", 9.5, kind="contest"),                     # not an answer of the page
            review_row(TRAIN, "001", "s19:30", "no", 99.0, kind="contest"),                       # time outside the clip
            review_row(TRAIN, "009", "c0", "yes"),                                                # possession unknown
            review_row(GOLD, "001", "c0", "yes", shot=True), review_row(HOLD, "001", "s1:02", "no"), {"id": "garbage", "a": "yes"}]
    return {"schema": labels.REVIEW, "exported": "2099-01-02T00:00:00.000Z", "game": "A title, not a key", "rows": rows}


def test_closeout_review_keeps_answer_and_suggestion_apart(reg):
    c = labels.from_closeout_review(review_export(), reg, poss)
    assert sorted(c.files) == ["closeout_review_G30.json"]                    # no attempts file without the name for a "no"
    f = c.files["closeout_review_G30.json"]; rows = {x["row"]: x for x in f["rows"]}
    assert sorted(rows) == ["001|c0", "001|c1", "001|c2", "002|c0", "002|s14:41", "002|s14:50"]
    assert (f["n_closeout_yes"], f["n_closeout_no"], f["n_shot_question_not_answered"]) == (4, 2, 1)
    a = rows["001|c0"]
    assert a["answer"] == {"closeout": True, "label": "closeout", "shot": True, "shot_from": "owner", "defender": "12", "player": None}
    assert a["suggestion"] == {"kind": "suggested", "kind_from": "export", "says_closeout": True, "label": "closeout", "shot": True, "defender": "33",
                               "player": None}                                              # kept, apart; the suggested name is not copied
    assert a["answered"] == "before_kind" and f["n_answers_by_page_format"] == {"before_kind": 6}
    assert a["anchor"]["recording_s"] == 54.0 and a["anchor"]["frame"] == 1620 and "not an owner answer" in a["anchor"]["from"]
    assert (a["is_field_goal_attempt"], a["is_field_goal_attempt_from"]) == (True, "owner")
    assert rows["001|c1"]["answer"] == {"closeout": True, "label": "closeout", "shot": None, "shot_from": None, "defender": None, "player": None}   # the pre-filled 33 is not his answer
    assert (rows["001|c1"]["is_field_goal_attempt"], rows["001|c1"]["is_field_goal_attempt_from"]) == (None, "not_answered")
    assert rows["001|c2"]["answer"]["closeout"] is False and rows["001|c2"]["suggestion"]["kind"] == "suggested"
    assert rows["001|c2"]["answer"]["label"] == "not_closeout"                 # an old-format no says no more than that
    assert f["n_answers_by_label"] == {"closeout": 4, "not_closeout": 2}
    assert rows["002|c0"]["is_field_goal_attempt"] is False
    assert (rows["002|s14:50"]["is_field_goal_attempt"], rows["002|s14:50"]["is_field_goal_attempt_from"]) == (True, "play_by_play_shot_row")
    assert rows["002|s14:41"]["answer"]["closeout"] is True and rows["002|s14:41"]["suggestion"]["kind"] == "uncontested"
    assert rows["002|s14:50"]["anchor"]["recording_s"] == 132.0 and rows["002|s14:50"]["anchor"]["period"] == 2
    assert "A Name" not in json.dumps(c.files)
    r = c.report
    assert r["games"]["G30"]["rows_in_export"] == {"review_rows": 10} and r["games"]["G30"]["labels_written"] == {"closeout_answers": 6}
    assert r["n_rows_refused_game_not_training"] == 3 and r["rows_refused_by_role"] == {"gold (extra)": 1, "holdout": 1, "unknown": 1}
    assert r["n_rows_left_out_in_training_games"] == {"answer_unsure_is_not_a_label": 1, "row_malformed_or_repeated": 1, "row_possession_unknown_or_time_outside_clip": 2,
                                                      "answer_outside_attempts_file_no_shot": 1, "answer_outside_attempts_file_shot_not_answered": 1,
                                                      "attempts_file_not_written_plain_no_without_stand_in": 2}


def test_closeout_attempts_file_is_read_by_the_event_code(reg, tmp_path):
    c = labels.from_closeout_review(review_export(), reg, poss, not_closeout_as="already_there")
    att = c.files["closeout_attempts_G30.json"]
    assert att["attempts"] == [{"attempt": "001-c0", "label": "closeout"}, {"attempt": "001-c2", "label": "already_there"},
                               {"attempt": "002-s14:50", "label": "already_there"}, {"attempt": "002-s14:41", "label": "closeout"}]
    assert att["shot_question_taken_from_unchanged_suggestion"] is False and "does not say more" in att["note"]
    paths = labels.write_private(c.files, tmp_path / "out")
    assert sorted(p.name for p in paths) == ["closeout_attempts_G30.json", "closeout_review_G30.json"]
    game, lab = events.load_labels(tmp_path / "out" / "closeout_attempts_G30.json")
    assert game == "G30" and lab == {"001-c0": "closeout", "001-c2": "already_there", "002-s14:50": "already_there", "002-s14:41": "closeout"}
    s = events.score({"001-c0": "closeout", "001-c2": "open", "002-s14:50": "closeout", "002-s14:41": "abstain"}, lab, n_boot=50)
    assert s["n_attempts_scored"] == 4 and s["n_evaluable"] == 3 and s["values"]["precision"] == 0.5 and s["values"]["recall"] == 1.0
    as_open = labels.from_closeout_review(review_export(), reg, poss, not_closeout_as="open").files["closeout_attempts_G30.json"]["attempts"]
    assert [x["label"] for x in as_open] == ["closeout", "open", "open", "closeout"]
    # the unchanged pre-fill may decide the shot question on request, and the file says so; it never decides the label
    c2 = labels.from_closeout_review(review_export(), reg, poss, not_closeout_as="open", accept_unchanged_shot=True)
    att2 = c2.files["closeout_attempts_G30.json"]
    assert [x["attempt"] for x in att2["attempts"]] == ["001-c0", "001-c1", "001-c2", "002-s14:50", "002-s14:41"] and att2["shot_question_taken_from_unchanged_suggestion"] is True
    assert {x["row"]: x["is_field_goal_attempt_from"] for x in c2.files["closeout_review_G30.json"]["rows"]}["001|c1"] == "suggestion_left_unchanged_by_owner"
    with pytest.raises(ValueError):
        labels.from_closeout_review(review_export(), reg, poss, not_closeout_as="not_seen")


def test_only_unsure_answers_give_no_label_file(reg):
    e = {"schema": labels.REVIEW, "exported": "x", "rows": [review_row(TRAIN, "001", "c0", "unsure"), review_row(TRAIN, "001", "s19:55", "unsure", kind="contest")]}
    c = labels.from_closeout_review(e, reg, poss, not_closeout_as="open")
    assert c.files == {} and c.report["n_labels_written"] == 0 and c.report["n_rows_left_out_in_training_games"] == {"answer_unsure_is_not_a_label": 2}


def test_anchors_of_a_tracked_clip(reg):
    f = labels.from_closeout_review(review_export(), reg, poss).files["closeout_review_G30.json"]
    # a clip that starts at 52 s of the recording and has 3 s (90 frames): only the attempt at 54.0 s is inside, at frame 60
    assert labels.anchors_in_clip(f, 52.0, 90) == {"game": "G30", "anchors": [{"attempt": "001-c0", "possession": "001", "frame": 60}]}
    got = labels.anchors_in_clip(f, 0.0, 30 * 200)["anchors"]            # the whole recording: attempts only (no-shot and unanswered rows stay out)
    assert [(a["attempt"], a["frame"]) for a in got] == [("001-c0", 1620), ("001-c2", 1740), ("002-s14:50", 3960), ("002-s14:41", 4020)]
    with pytest.raises(labels.LabelRefused):
        labels.anchors_in_clip({**f, "game": "G05"}, 0.0, 100)
    with pytest.raises(labels.LabelRefused):
        labels.anchors_in_clip({"kind": "screens", "game": "G30", "rows": []}, 0.0, 100)


# --------------------------------------------------------------------------------------------------- (c) court truth
def court_export():
    lm = {"ft_near": {"x_m": 1.8288, "y_from_rim_m": 4.191}, "arc_top": {"x_m": 0, "y_from_rim_m": 6.7501}}
    frames = [{"name": "G30_04", "game": "G30", "pts": {"ft_near": [640.5, 300.0], "arc_top": [700, 410.2], "moon": [1, 2], "ft_far": [5, 5]}, "side": "left", "view": "wide", "upd": 1},
              {"name": "G30_02", "game": "G30", "pts": {"ft_near": [1, 2]}, "bad": True, "upd": 1},     # the owner's answer: not usable
              {"name": "G30_09", "game": "G30", "pts": {}, "side": "right", "upd": 1},                     # looked at, nothing answered
              {"name": "G31_01", "game": "G30", "pts": {"ft_near": [1, 2]}},                               # name and game disagree
              {"name": "G30_04", "game": "G30", "pts": {"ft_near": [9, 9]}},                               # repeated
              {"name": "G30_11", "game": "G30", "pts": {"ft_near": [1, None], "arc_top": [3.0, 4.0]}},
              {"name": "G05_01", "game": "G05", "pts": {"ft_near": [1, 2]}}, {"name": "G25_01", "game": "G25", "pts": {"ft_near": [1, 2]}},
              {"name": "G99_01", "game": "G99", "pts": {"ft_near": [1, 2]}}, {"name": "X_1", "pts": {"ft_near": [1, 2]}}]
    return {"schema": labels.COURT, "exported": "2099-01-03T00:00:00.000Z", "landmarks": lm, "frames": frames}


def test_court_truth(reg):
    c = labels.from_court_truth(court_export(), reg)
    assert sorted(c.files) == ["court_truth_G30.json"]
    fr = c.files["court_truth_G30.json"]["frames"]
    assert [f["frame"] for f in fr] == ["G30_02", "G30_04", "G30_11"]
    assert fr[0] == {"frame": "G30_02", "usable": False, "basket_side_in_view": None, "view": None, "points": {}}
    assert fr[1]["points"] == {"ft_near": {"image_px": [640.5, 300.0], "court_m": [1.8288, 4.191]}, "arc_top": {"image_px": [700.0, 410.2], "court_m": [0, 6.7501]}}
    assert (fr[1]["basket_side_in_view"], fr[1]["view"], fr[1]["usable"]) == ("left", "wide", True)
    assert list(fr[2]["points"]) == ["arc_top"]
    r = c.report
    assert r["games"]["G30"]["labels_written"] == {"frames_with_points": 2, "points": 3, "frames_marked_not_usable": 1}
    assert r["rows_refused_by_role"] == {"gold (extra)": 1, "holdout": 1, "training": 1, "unknown": 1}   # G99: the two lists disagree, so it is refused
    assert "disagree" in r["games"]["G99"]["why"] and r["games"]["G99"]["refused"]
    assert r["n_rows_left_out_in_training_games"] == {"point_unknown_name_or_not_two_numbers": 3, "frame_without_an_answer": 1, "frame_name_malformed_repeated_or_of_another_game": 2}


# ------------------------------------------------------------------------------------------------- entry and writing
def test_convert_dispatches_and_refuses_unknown_schemas(reg):
    assert sorted(labels.convert(screen_export(), reg, poss).files) == ["hustle_G30.json", "screens_G30.json"]
    assert sorted(labels.convert(review_export(), reg, poss, not_closeout_as="open").files) == ["closeout_attempts_G30.json", "closeout_review_G30.json"]
    assert sorted(labels.convert(court_export(), reg).files) == ["court_truth_G30.json"]
    for bad in ({"schema": "msu_turnover_labels_v1"}, {}, [], None):
        with pytest.raises(labels.LabelRefused):
            labels.convert(bad, reg, poss)
    with pytest.raises(labels.LabelRefused):
        labels.from_court_truth(screen_export(), reg)


def test_label_files_are_written_privately_only(reg, tmp_path):
    files = labels.from_court_truth(court_export(), reg).files
    for inside in (ROOT, ROOT / "results" / "vision", ROOT / "data" / "labels"):
        with pytest.raises(labels.LabelRefused, match="inside the repository"):
            labels.write_private(files, inside)
    assert not (ROOT / "data" / "labels").exists()
    for bad in ({"court_truth_G05.json": {**files["court_truth_G30.json"], "game": "G05"}}, {"../x.json": files["court_truth_G30.json"]}, {"x.txt": files["court_truth_G30.json"]}):
        with pytest.raises(labels.LabelRefused):
            labels.write_private(bad, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
    assert labels.write_private({}, tmp_path / "empty") == [] and not (tmp_path / "empty").exists()
    paths = labels.write_private(files, tmp_path / "ok")
    assert json.loads(paths[0].read_text()) == files["court_truth_G30.json"]
    assert labels.OUT_DIR.is_relative_to(Path.home() / "MSU-Alpha-3-private") and not labels.OUT_DIR.is_relative_to(ROOT)


def test_tool_takes_the_latest_export_and_a_dry_run_writes_nothing(reg, tmp_path, capsys):
    old = screen_export(); old["exported"] = "2098-01-01T00:00:00.000Z"; old["tags"] = old["tags"][:1]
    for name, d in (("a.json", screen_export()), ("b.json", old), ("c.json", court_export()), ("d.json", {"schema": "something_else"})):
        (tmp_path / name).write_text(json.dumps(d))
    (tmp_path / "e.json").write_text("not json")
    paths = [tmp_path / n for n in ("a.json", "b.json", "c.json", "d.json", "e.json")]
    s = tool.run(paths, reg, poss, tmp_path / "out", dry_run=True)
    assert s["n_files_given"] == 5 and s["n_files_not_an_export"] == 2 and s["n_exports_superseded_by_a_later_one"] == 1 and s["dry_run"] is True
    assert s["label_files"] == ["court_truth_G30.json", "hustle_G30.json", "screens_G30.json"] and s["n_label_files_written"] == 0 and not (tmp_path / "out").exists()
    assert [r["schema"] for r in s["exports"]] == [labels.COURT, labels.SCREENS] and s["exports"][1]["games"]["G30"]["labels_written"]["screen_tags"] == 2
    assert TRAIN not in json.dumps(s) and GOLD not in json.dumps(s)
    s = tool.run(paths, reg, poss, tmp_path / "out")
    assert s["n_label_files_written"] == 3 and sorted(p.name for p in (tmp_path / "out").iterdir()) == s["label_files"]
    assert json.loads((tmp_path / "out" / "screens_G30.json").read_text())["tags"][0]["frame"] == 1620


# ------------------------------------------------------------------------------------------- review: attempts to break it
def test_output_folder_must_be_private_whatever_its_spelling(reg, tmp_path, monkeypatch):
    """Found in review: the repository check compared spellings, so on a case-insensitive disk another spelling of the
    repository path was accepted; and any folder outside the repository was accepted, private or not."""
    files = labels.from_court_truth(court_export(), reg).files
    monkeypatch.setattr(labels, "PRIVATE_ROOT", tmp_path / "private")
    with pytest.raises(labels.LabelRefused, match="outside the private folder"):
        labels.write_private(files, tmp_path / "elsewhere")
    assert not (tmp_path / "elsewhere").exists()
    assert [p.name for p in labels.write_private(files, tmp_path / "private" / "labels")] == ["court_truth_G30.json"]
    other = Path(str(ROOT).swapcase())
    if other != ROOT and other.exists() and os.path.samefile(other, ROOT):       # a case-insensitive disk (this Mac)
        monkeypatch.setattr(labels, "PRIVATE_ROOT", Path("/"))                     # even if everything were private, the repository is not
        for inside in (other, other / "results" / "vision" / "no_such_folder" / "deeper"):
            with pytest.raises(labels.LabelRefused, match="inside the repository"):
                labels.write_private(files, inside)
        assert not (ROOT / "results" / "vision" / "no_such_folder").exists()
    real = tmp_path / "private" / "real"; real.mkdir(); link = tmp_path / "private" / "link"; link.symlink_to(ROOT, target_is_directory=True)
    monkeypatch.setattr(labels, "PRIVATE_ROOT", tmp_path / "private")
    with pytest.raises(labels.LabelRefused, match="inside the repository"):      # a link from the private folder into the repository
        labels.write_private(files, link / "data" / "labels_never")
    assert not (ROOT / "data" / "labels_never").exists()


def test_a_row_cannot_borrow_a_training_game(reg):
    """A row names its game twice (key and possession id). Whichever names a refused game, the row gives no label."""
    never_gold = lambda key: POSS[key]
    e = {"schema": labels.SCREENS, "exported": "x", "tags": [
            {**tag(1, TRAIN, "001", 4.0), "pid": f"{GOLD}#001"},      # says training, possession of a gold game
            {**tag(2, GOLD, "001", 4.0), "pid": f"{TRAIN}#001"},      # says gold, possession of a training game
            {**tag(3, TRAIN, "001", 4.0), "pid": f"{GOLD}#001#{TRAIN}#001"}, {**tag(4, TRAIN, "001", 4.0), "pid": None}, "not a tag", None],
         "possessions": {f"{GOLD}#001": {"hc": True, "co": 1}, f"{TRAIN}#001 ": {"none": True}, "#001": {"none": True}, TRAIN: {"none": True}}}
    c = labels.from_screen_tags(e, reg, never_gold)
    assert c.files == {} and c.report["n_labels_written"] == 0
    assert c.report["games"]["G05"]["rows_in_export"] == {"screen_tags": 1, "possession_states": 1}
    assert c.report["games"]["G30"]["rows_in_export"] == {"screen_tags": 2} and c.report["n_rows_left_out_in_training_games"] == {"tag_malformed_or_repeated": 2}
    assert c.report["games"]["unknown"]["rows_in_export"] == {"screen_tags": 3, "possession_states": 3}
    r = {"schema": labels.REVIEW, "exported": "x", "rows": [review_row(GOLD, "001", "c0", "yes", shot=True), {**review_row(TRAIN, "001", "c0", "yes"), "id": [1]},
                                                             {**review_row(TRAIN, "001", "c0", "yes"), "id": f"{TRAIN}#001|c0|{GOLD}#001|c0"}]}
    c = labels.from_closeout_review(r, reg, never_gold, not_closeout_as="open")
    assert c.files == {} and c.report["rows_refused_by_role"] == {"gold (extra)": 1, "unknown": 2}
    court = {"schema": labels.COURT, "exported": "x", "landmarks": court_export()["landmarks"],
             "frames": [{"name": "G30_01", "game": "G05", "pts": {"ft_near": [1, 2]}}, {"name": "G05_01", "game": "G30", "pts": {"ft_near": [1, 2]}},
                        {"name": "G30_01", "game": TRAIN, "pts": {"ft_near": [1, 2]}}, {"name": "G30_01\n", "game": "G30", "pts": {"ft_near": [1, 2]}}]}
    c = labels.from_court_truth(court, reg)
    assert c.files == {} and c.report["rows_refused_by_role"] == {"gold (extra)": 1, "unknown": 1}
    assert c.report["n_rows_left_out_in_training_games"] == {"frame_name_malformed_repeated_or_of_another_game": 2}


def test_malformed_exports_and_possession_data_place_nothing(reg):
    """Found in review: each of these raised TypeError, KeyError or AttributeError instead of being counted or refused."""
    assert labels.clip_to_recording([[None, 3.0]], 1.0) is None and labels.clip_to_recording([[0.0, 5.0], [9.0]], 1.0) is None
    assert labels.clip_to_recording("segs", 1.0) is None and labels.clip_to_recording([[0.0, float("inf")]], 1.0) is None
    assert labels.clock_at([[0.0]], 1.0) is None and labels.clock_at([[0.0, 1, None]], 1.0) is None and labels.clock_at("x", 1.0) is None
    assert labels.locate({"segs": [[10.0, 5.0]], "clock": [[0.0]]}, 2.0) == {"clip_t": 2.0, "recording_s": 12.0, "frame": 360, "period": None, "clock_s": None}
    bad_poss = lambda key: {f"{TRAIN}#001": {"segs": [[None, 3.0]], "clock": [[0]]}}
    e = {"schema": labels.SCREENS, "exported": "x", "tags": [tag(1, TRAIN, "001", 1.0)], "possessions": {}}
    c = labels.from_screen_tags(e, reg, bad_poss)
    assert c.files == {} and c.report["n_rows_left_out_in_training_games"] == {"tag_time_outside_possession_clip": 1}
    for bad in ({**e, "possessions": [1]}, {**e, "tags": {"a": 1}}):
        with pytest.raises(labels.LabelRefused, match="malformed"):
            labels.from_screen_tags(bad, reg, poss)
    with pytest.raises(labels.LabelRefused, match="malformed"):
        labels.from_closeout_review({"schema": labels.REVIEW, "rows": {"a": 1}}, reg, poss)
    for bad in ({"frames": {"a": 1}}, {"frames": [], "landmarks": [1]}):
        with pytest.raises(labels.LabelRefused, match="malformed"):
            labels.from_court_truth({"schema": labels.COURT, **bad}, reg)
    court = {"schema": labels.COURT, "exported": "x", "landmarks": {"a": {}, "b": {"x_m": 1.0, "y_from_rim_m": "2"}, "c": {"x_m": 1.0, "y_from_rim_m": 2.0}},
             "frames": [{"name": "G30_01", "game": "G30", "pts": {"a": [1, 2], "b": [1, 2], "c": [3, 4]}}, {"name": "G30_02", "game": "G30", "pts": [1, 2]}]}
    c = labels.from_court_truth(court, reg)
    assert list(c.files["court_truth_G30.json"]["frames"][0]["points"]) == ["c"] and len(c.files["court_truth_G30.json"]["frames"]) == 1
    assert c.report["n_rows_left_out_in_training_games"] == {"point_unknown_name_or_not_two_numbers": 2, "frame_without_an_answer": 1}


def test_each_owner_answer_is_counted_once(reg):
    """Found in review: n_labels_written added the attempts file to the answers it repeats (10 for 6 answers) and points to frames."""
    c = labels.from_closeout_review(review_export(), reg, poss, not_closeout_as="open")
    assert c.report["games"]["G30"]["labels_written"] == {"closeout_answers": 6, "closeout_attempts": 4} and c.report["n_labels_written"] == 6
    c = labels.from_court_truth(court_export(), reg)
    assert c.report["games"]["G30"]["labels_written"]["points"] == 3 and c.report["n_labels_written"] == 3      # 2 frames with points + 1 marked not usable


def test_closeout_files_say_which_rows_were_answered(reg):
    """The review page opens on the suggested closeouts only, so the answered rows can be a set chosen by the suggestion."""
    only_suggested = {**review_export(), "rows": [r for r in review_export()["rows"] if "|c" in str(r.get("id"))] + [review_row(TRAIN, "001", "c7", "unsure")]}
    c = labels.from_closeout_review(only_suggested, reg, poss, not_closeout_as="already_there", accept_unchanged_shot=True)
    cov = c.files["closeout_attempts_G30.json"]["coverage"]
    assert cov["n_answers_by_suggestion_kind"] == {"suggested": 4} and cov["n_attempts_by_suggestion_kind"] == {"suggested": 3} and cov["n_unsure_left_out"] == 1
    assert "selected by the suggestion" in cov["note"]
    full = labels.from_closeout_review(review_export(), reg, poss).files["closeout_review_G30.json"]["coverage"]
    assert full["n_answers_by_suggestion_kind"] == {"contest": 1, "suggested": 4, "uncontested": 1} and full["n_unsure_left_out"] == 1


def test_tool_merges_reviews_of_two_games_and_counts_rows_lost_with_an_older_screen_export(reg, tmp_path):
    """Found in review: the tool kept only the latest export of each schema. A closeout review holds one game, so the review
    of a second game silently replaced the first; and rows only in an older screen export vanished without a count."""
    first = {"schema": labels.REVIEW, "exported": "2099-01-02T00:00:00.000Z", "rows": [review_row(TRAIN, "001", "c0", "yes", 4.0, shot=True), review_row(TRAIN, "001", "c1", "no", 6.0, shot=True)]}
    second = {"schema": labels.REVIEW, "exported": "2099-01-05T00:00:00.000Z", "rows": [review_row(TRAIN2, "007", "c0", "yes", 5.0, shot=True),
                                                                                       review_row(TRAIN, "001", "c1", "yes", 6.0, shot=True)]}   # he changed his mind
    court_a = court_export(); court_b = {**court_export(), "exported": "2099-01-04T00:00:00.000Z", "frames": [{"name": "G31_03", "game": "G31", "pts": {"arc_top": [5, 6]}},
                                                                                                             {"name": "G30_04", "game": "G30", "pts": {"arc_top": [7, 8]}}]}
    old_screens = {**screen_export(), "exported": "2098-01-01T00:00:00.000Z"}; old_screens["tags"] = old_screens["tags"] + [tag(77, TRAIN, "001", 4.0, vt=54.0)]
    old_screens["possessions"] = {**old_screens["possessions"], f"{TRAIN}#050": {"none": True}}
    names = []
    for i, d in enumerate((second, first, court_b, court_a, screen_export(), old_screens)):   # given newest first: the order of the files must not matter
        (tmp_path / f"{i}.json").write_text(json.dumps(d)); names.append(tmp_path / f"{i}.json")
    s = tool.run(names, reg, poss, tmp_path / "out", not_closeout_as="open")
    assert (s["n_exports_superseded_by_a_later_one"], s["n_rows_only_in_a_superseded_export_not_converted"], s["n_exports_merged_into_a_later_one"]) == (1, 2, 2)
    assert s["label_files"] == ["closeout_attempts_G30.json", "closeout_attempts_G31.json", "closeout_review_G30.json", "closeout_review_G31.json",
                                "court_truth_G30.json", "court_truth_G31.json", "hustle_G30.json", "screens_G30.json"]
    read = lambda n: json.loads((tmp_path / "out" / n).read_text())
    assert read("closeout_attempts_G30.json")["attempts"] == [{"attempt": "001-c0", "label": "closeout"}, {"attempt": "001-c1", "label": "closeout"}]   # the later answer
    assert read("closeout_attempts_G31.json")["attempts"] == [{"attempt": "007-c0", "label": "closeout"}]
    assert read("closeout_review_G31.json")["rows"][0]["anchor"]["recording_s"] == 15.0 and read("closeout_review_G31.json")["rows"][0]["anchor"]["period"] is None
    g30 = {f["frame"]: f for f in read("court_truth_G30.json")["frames"]}
    assert sorted(g30) == ["G30_02", "G30_04", "G30_11"] and g30["G30_04"]["points"] == {"arc_top": {"image_px": [7.0, 8.0], "court_m": [0, 6.7501]}}   # the later clicks
    assert [t["id"] for t in read("screens_G30.json")["tags"]] == ["t1", "t2"]               # t77 was deleted after the older export: it stays deleted
    (tmp_path / "x.json").write_text(json.dumps({**court_export(), "exported": "2099-02-01T00:00:00.000Z", "landmarks": {"arc_top": {"x_m": 0, "y_from_rim_m": 6.0}}}))
    with pytest.raises(labels.LabelRefused, match="different landmark tables"):
        tool.run([*names, tmp_path / "x.json"], reg, poss, tmp_path / "out2", not_closeout_as="open")
    assert not (tmp_path / "out2").exists()


# ------------------------------------------------------------------------ closeout review page of 25 Dec 2026 (record 05)
def new_row(key, n, suffix, a, clip_t=4.0, no_kind=None, shot=True, s_shot=True, s_def="33", s_player="4", **own):
    """A row as the changed page exports it: the stored answer is laid over the suggestion's fields, so "kind" is the OWNER's
    (None, or which no) and the suggestion's kind is gone from the row; "shot" is the state shown when he answered."""
    r = {"id": f"{key}#{n}|{suffix}", "n": int(n), "kind": no_kind, "clip_t": clip_t, "suggested_shot": s_shot, "suggested_defender": s_def, "suggested_player": s_player,
         "a": a, "upd": 2, **own}
    return r if shot is None else {**r, "shot": shot}


def new_export():
    rows = [new_row(TRAIN, "001", "c0", "yes", 4.0, d="12"),                                      # closeout, shot as shown (= suggested)
            new_row(TRAIN, "001", "c1", "no", 6.0, "already_there", d="33", o="4"),               # three-way: defender already there
            new_row(TRAIN, "001", "c2", "no", 8.0, "open"),                                       # three-way: nobody near
            new_row(TRAIN, "002", "c0", "yes", 3.0, shot=False),                                  # he pressed "No shot": out of the attempts
            new_row(TRAIN, "002", "s14:50", "no", 12.0, "already_there", s_def=""),               # another shot, kind of the suggestion lost
            new_row(TRAIN, "002", "s14:41", "no", 14.0, "open", shot=None, s_shot=None, s_def=""),  # nothing to show for the shot: a pbp shot row
            new_row(TRAIN, "001", "s19:55", "unsure", 9.0),                                       # never a label, though it carries a shot
            new_row(TRAIN, "001", "s19:40", "yes", 9.5, "open"),                                  # a yes with a kind of no: not written by the page
            new_row(TRAIN, "001", "s19:30", "no", 10.0, "somewhere"),                             # an unknown kind
            new_row(GOLD, "001", "c0", "no", 4.0, "open")]
    return {"schema": labels.REVIEW, "exported": "2099-02-01T00:00:00.000Z", "rows": rows}


def test_review_answer_reads_both_page_formats():
    ra = labels.review_answer
    assert ra({"id": "k#001|c0", "a": "yes", "kind": None}) == {"format": "kind_recorded", "label": "closeout", "no_kind": None, "suggestion_kind": "suggested",
                                                               "suggestion_kind_from": "row_id"}
    assert ra({"id": "k#001|c0", "a": "no", "kind": "already_there"})["label"] == "already_there"
    assert ra({"id": "k#001|s1:02", "a": "no", "kind": "open"}) == {"format": "kind_recorded", "label": "open", "no_kind": "open", "suggestion_kind": None,
                                                                   "suggestion_kind_from": None}
    assert ra({"id": "k#001|c0", "a": "no", "kind": None})["label"] == "not_closeout"                 # a plain no since the change: no subtype
    assert ra({"id": "k#001|c0", "a": "unsure", "kind": None})["label"] is None
    old = ra({"id": "k#001|s1:02", "a": "no", "kind": "contest"})                                     # before the change "kind" is the suggestion's
    assert old == {"format": "before_kind", "label": "not_closeout", "no_kind": None, "suggestion_kind": "contest", "suggestion_kind_from": "export"}
    assert ra({"id": "k#001|c3", "a": "yes"}) == {"format": "before_kind", "label": "closeout", "no_kind": None, "suggestion_kind": "suggested", "suggestion_kind_from": "row_id"}
    assert ra({"id": "k#001|s1:02", "a": "unsure", "kind": "not_seen"})["label"] is None
    for bad in ({"id": "k#001|c0", "a": "yes", "kind": "open"}, {"id": "k#001|c0", "a": "unsure", "kind": "already_there"}, {"id": "k#001|c0", "a": "no", "kind": "x"},
                {"id": "k#001|c0", "a": "no", "kind": 3}, {"id": "k#001|c0", "a": "maybe", "kind": None}, {"id": 7, "a": "yes", "kind": None},
                {"id": "k#001|c0", "a": "no", "kind": ["open"]}):
        assert ra(bad) is None
    assert not set(labels.SUGGESTION_KINDS) & set(labels.NO_KINDS)             # the two meanings of "kind" can be told apart by value


def test_three_way_label_and_shot_come_from_the_new_page_without_a_switch(reg, tmp_path):
    c = labels.from_closeout_review(new_export(), reg, poss)                    # no stand-in for a no, no shot switch
    f = c.files["closeout_review_G30.json"]; rows = {x["row"]: x for x in f["rows"]}
    assert sorted(rows) == ["001|c0", "001|c1", "001|c2", "002|c0", "002|s14:41", "002|s14:50"]
    assert {k: x["answer"]["label"] for k, x in rows.items()} == {"001|c0": "closeout", "001|c1": "already_there", "001|c2": "open", "002|c0": "closeout",
                                                                  "002|s14:41": "open", "002|s14:50": "already_there"}
    assert f["n_answers_by_label"] == {"already_there": 2, "closeout": 2, "open": 2} and f["n_answers_by_page_format"] == {"kind_recorded": 6}
    assert (f["n_closeout_yes"], f["n_closeout_no"], f["n_shot_question_not_answered"]) == (2, 4, 0)
    a = rows["001|c1"]
    assert a["answer"] == {"closeout": False, "label": "already_there", "shot": True, "shot_from": "shown_when_owner_answered", "defender": "33", "player": "4"}
    assert a["suggestion"] == {"kind": "suggested", "kind_from": "row_id", "says_closeout": True, "label": "closeout", "shot": True, "defender": "33", "player": "4"}
    assert (a["is_field_goal_attempt"], a["is_field_goal_attempt_from"]) == (True, "shown_when_owner_answered")
    assert (rows["002|c0"]["is_field_goal_attempt"], rows["002|c0"]["answer"]["shot"]) == (False, False)          # his "No shot" beats the suggested shot
    assert rows["002|s14:50"]["suggestion"] == {"kind": None, "kind_from": None, "says_closeout": False, "label": None, "shot": True, "defender": None, "player": "4"}
    assert (rows["002|s14:41"]["is_field_goal_attempt"], rows["002|s14:41"]["is_field_goal_attempt_from"]) == (True, "play_by_play_shot_row")
    assert f["coverage"]["n_answers_by_suggestion_kind"] == {"other_shot_kind_not_in_export": 2, "suggested": 4}
    att = c.files["closeout_attempts_G30.json"]                                # written without --not-closeout-as: every no says which
    assert att["attempts"] == [{"attempt": "001-c0", "label": "closeout"}, {"attempt": "001-c1", "label": "already_there"}, {"attempt": "001-c2", "label": "open"},
                               {"attempt": "002-s14:50", "label": "already_there"}, {"attempt": "002-s14:41", "label": "open"}]
    assert att["n_plain_no_written_as_stand_in"] == 0 and att["plain_no_stand_in"] is None and "as the owner answered" in att["note"]
    assert att["n_attempts_by_shot_source"] == {"play_by_play_shot_row": 1, "shown_when_owner_answered": 4} and att["shot_question_taken_from_unchanged_suggestion"] is False
    assert att["n_attempts_by_owner_label"] == {"already_there": 2, "closeout": 1, "open": 2}
    r = c.report
    assert r["n_rows_left_out_in_training_games"] == {"answer_unsure_is_not_a_label": 1, "row_malformed_or_repeated": 2, "answer_outside_attempts_file_no_shot": 1}
    assert r["n_rows_refused_game_not_training"] == 1 and r["games"]["G30"]["labels_written"] == {"closeout_answers": 6, "closeout_attempts": 5}
    labels.write_private(c.files, tmp_path / "out")
    game, lab = events.load_labels(tmp_path / "out" / "closeout_attempts_G30.json")          # the event code reads the three-way labels as they are
    assert game == "G30" and lab == {"001-c0": "closeout", "001-c1": "already_there", "001-c2": "open", "002-s14:50": "already_there", "002-s14:41": "open"}
    s = events.score({"001-c0": "closeout", "001-c1": "already_there", "001-c2": "closeout", "002-s14:50": "open", "002-s14:41": "abstain"}, lab, n_boot=50)
    assert s["calls_by_label"]["already_there"] == {"closeout": 0, "already_there": 1, "open": 0} and s["calls_by_label"]["closeout"]["open"] == 1
    # the two switches change nothing on rows that carry their own answers
    c2 = labels.from_closeout_review(new_export(), reg, poss, not_closeout_as="open", accept_unchanged_shot=True)
    assert c2.files["closeout_attempts_G30.json"]["attempts"] == att["attempts"] and c2.files["closeout_review_G30.json"]["rows"] == f["rows"]


def test_plain_no_stays_not_closeout_and_needs_a_stand_in_for_the_event_file(reg, tmp_path):
    e = new_export(); e["rows"] = e["rows"][:3] + [new_row(TRAIN, "002", "s14:50", "no", 12.0)]      # the last is a plain no ("No (other)")
    c = labels.from_closeout_review(e, reg, poss)
    f = c.files["closeout_review_G30.json"]
    assert f["n_answers_by_label"] == {"already_there": 1, "closeout": 1, "not_closeout": 1, "open": 1}
    assert [x["answer"]["label"] for x in f["rows"] if x["row"] == "002|s14:50"] == ["not_closeout"]
    assert sorted(c.files) == ["closeout_review_G30.json"]                     # the event code has no label for a plain no: no file, and a count
    assert c.report["n_rows_left_out_in_training_games"] == {"attempts_file_not_written_plain_no_without_stand_in": 1}
    c = labels.from_closeout_review(e, reg, poss, not_closeout_as="already_there")
    att = c.files["closeout_attempts_G30.json"]
    assert [x["label"] for x in att["attempts"]] == ["closeout", "already_there", "open", "already_there"]       # the owner's "open" is not overwritten by the stand-in
    assert att["n_plain_no_written_as_stand_in"] == 1 and att["plain_no_stand_in"] == "already_there" and "1 plain 'no'" in att["note"]
    assert att["n_attempts_by_owner_label"] == {"already_there": 1, "closeout": 1, "not_closeout": 1, "open": 1}
    assert [x["answer"]["label"] for x in c.files["closeout_review_G30.json"]["rows"]] == ["closeout", "already_there", "open", "not_closeout"]   # the review file never takes the stand-in
    labels.write_private({"closeout_attempts_G30.json": {**att, "attempts": att["attempts"] + [{"attempt": "x", "label": "not_closeout"}]}}, tmp_path / "out")
    with pytest.raises(labels.LabelRefused, match="malformed row"):            # why a plain no cannot be written as it is: load_labels refuses the whole file
        events.load_labels(tmp_path / "out" / "closeout_attempts_G30.json")


def test_unsure_is_never_a_label_in_the_new_format(reg):
    e = {"schema": labels.REVIEW, "exported": "x", "rows": [new_row(TRAIN, "001", "c0", "unsure"), new_row(TRAIN, "001", "s19:55", "unsure", shot=False)]}
    c = labels.from_closeout_review(e, reg, poss, not_closeout_as="open", accept_unchanged_shot=True)
    assert c.files == {} and c.report["n_labels_written"] == 0 and c.report["n_rows_left_out_in_training_games"] == {"answer_unsure_is_not_a_label": 2}
    assert c.report["owner_vs_suggestion"] == {}


def test_old_and_new_answers_in_one_export_keep_their_own_shot_rule(reg):
    """The changed page still exports answers stored before the change: those rows keep the suggestion's kind and have a shot
    only if he pressed one, so the old switch still decides them; rows answered since never need it."""
    e = {"schema": labels.REVIEW, "exported": "x", "rows": [review_row(TRAIN, "001", "c0", "yes", 4.0),                 # old, shot untouched
                                                             review_row(TRAIN, "001", "c1", "yes", 6.0, shot=False),     # old, he pressed "No shot"
                                                             new_row(TRAIN, "001", "c2", "no", 8.0, "open")]}            # new
    plain = labels.from_closeout_review(e, reg, poss)
    rows = {x["row"]: x for x in plain.files["closeout_review_G30.json"]["rows"]}
    assert [(x["answered"], x["is_field_goal_attempt"], x["is_field_goal_attempt_from"]) for x in rows.values()] == [
        ("before_kind", None, "not_answered"), ("before_kind", False, "owner"), ("kind_recorded", True, "shown_when_owner_answered")]
    assert plain.files["closeout_attempts_G30.json"]["attempts"] == [{"attempt": "001-c2", "label": "open"}]
    assert plain.files["closeout_review_G30.json"]["n_answers_by_page_format"] == {"before_kind": 2, "kind_recorded": 1}
    sw = labels.from_closeout_review(e, reg, poss, accept_unchanged_shot=True)
    att = sw.files["closeout_attempts_G30.json"]
    assert att["attempts"] == [{"attempt": "001-c0", "label": "closeout"}, {"attempt": "001-c2", "label": "open"}] and att["shot_question_taken_from_unchanged_suggestion"] is True
    assert att["n_attempts_by_shot_source"] == {"shown_when_owner_answered": 1, "suggestion_left_unchanged_by_owner": 1}


def test_agreement_of_owner_and_suggestion_is_counted_and_only_described(reg):
    c = labels.from_closeout_review(new_export(), reg, poss)
    ag = c.report["owner_vs_suggestion"]["G30"]
    assert ag == c.files["closeout_review_G30.json"]["owner_vs_suggestion"] and "Description only" in ag["note"] and "not an accuracy" in ag["note"]
    # closeout yes/no: c0 yes, c1 no, c2 no, 002 c0 yes against "suggested" (2 of 4); the two other shots: no against "not suggested" (2 of 2)
    assert ag["closeout_yes_no"] == {"n": 6, "n_agree": 4, "share": 0.667, "interval_95": [0.3, 0.903], "n_suggestion_not_seen_left_out": 0}
    # three-way: only the four suggested rows have a known suggestion kind (closeout); he agreed on two
    assert ag["three_way"] == {"n": 4, "n_agree": 2, "share": 0.5, "interval_95": [0.15, 0.85], "n_not_comparable": 2}
    assert ag["shot"] == {"n": 5, "n_agree": 4, "share": 0.8, "interval_95": [0.376, 0.964],          # 002 c0: he pressed "No shot"; one row had no shot on either side
                          "n_owner_value_started_from_the_suggestion": 5}                             # all five were answered on the changed page: agreement is the default there
    assert ag["defender_number"] == {"n": 2, "n_agree": 1, "share": 0.5, "interval_95": [0.095, 0.905]}   # he typed 12 against 33, and 33 against 33
    assert ag["n_owner_label_by_suggestion_kind"] == {"other_shot_kind_not_in_export": {"already_there": 1, "open": 1}, "suggested": {"already_there": 1, "closeout": 2, "open": 1}}
    # old format: the suggestion's kind is in the row, so the three-way comparison needs only a three-way answer: none there but the yes rows
    old = labels.from_closeout_review(review_export(), reg, poss).report["owner_vs_suggestion"]["G30"]
    assert old["closeout_yes_no"]["n"] == 6 and old["closeout_yes_no"]["n_agree"] == 4                # c2: no against suggested; s14:41: yes against uncontested
    assert (old["three_way"]["n"], old["three_way"]["n_agree"], old["three_way"]["n_not_comparable"]) == (4, 3, 2)   # the two plain no's cannot be compared three-way
    assert old["shot"]["n"] == 3 and old["shot"]["n_agree"] == 3 and old["shot"]["n_owner_value_started_from_the_suggestion"] == 0 and old["defender_number"] == {"n": 1, "n_agree": 0, "share": 0.0, "interval_95": [0.0, 0.793]}
    empty = labels.agreement([])
    assert empty["closeout_yes_no"] == {"n": 0, "n_agree": 0, "share": None, "interval_95": None, "n_suggestion_not_seen_left_out": 0} and empty["n_owner_label_by_suggestion_kind"] == {}
    assert "4 Name" not in json.dumps(c.files) and "A Name" not in json.dumps(labels.from_closeout_review(review_export(), reg, poss).files)   # a suggested name is never copied


def test_tool_reports_agreement_and_writes_three_way_labels_without_switches(reg, tmp_path, capsys):
    old = {"schema": labels.REVIEW, "exported": "2099-01-02T00:00:00.000Z", "rows": [review_row(TRAIN2, "007", "c0", "no", 5.0, shot=True)]}   # an old export of another game
    (tmp_path / "new.json").write_text(json.dumps(new_export())); (tmp_path / "old.json").write_text(json.dumps(old))
    s = tool.run([tmp_path / "new.json", tmp_path / "old.json"], reg, poss, tmp_path / "out")
    assert s["label_files"] == ["closeout_attempts_G30.json", "closeout_review_G30.json", "closeout_review_G31.json"]   # G31's plain no has no stand-in
    rep = s["exports"][0]
    assert rep["owner_vs_suggestion"]["G30"]["closeout_yes_no"]["n_agree"] == 4 and rep["owner_vs_suggestion"]["G31"]["closeout_yes_no"] == {"n": 1, "n_agree": 0, "share": 0.0,
                                                                                                                                         "interval_95": [0.0, 0.793],
                                                                                                                                         "n_suggestion_not_seen_left_out": 0}
    assert rep["n_rows_left_out_in_training_games"]["attempts_file_not_written_plain_no_without_stand_in"] == 1
    assert json.loads((tmp_path / "out" / "closeout_attempts_G30.json").read_text())["n_attempts_by_owner_label"] == {"already_there": 2, "closeout": 1, "open": 2}
    s2 = tool.run([tmp_path / "new.json", tmp_path / "old.json"], reg, poss, tmp_path / "out2", not_closeout_as="open")
    assert "closeout_attempts_G31.json" in s2["label_files"]
    assert json.loads((tmp_path / "out2" / "closeout_attempts_G31.json").read_text())["attempts"] == [{"attempt": "007-c0", "label": "open"}]
    printed = json.dumps(s)
    assert TRAIN not in printed and TRAIN2 not in printed and str(tmp_path) not in printed     # counts only: no recording name, no path


# ------------------------------------------------------------------------------------- review: tests that try to break it
def _wilson_by_hand(k, n, z=1.96):
    """The Wilson interval written out again, not taken from events.wilson."""
    p = k / n; centre = (k + z * z / 2) / (n + z * z); half = z * ((p * (1 - p) * n + z * z / 4) ** 0.5) / (n + z * z)
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]


def test_the_suggestion_never_names_the_kind_of_a_no(reg):
    """A plain no on a row the AI called a contest or an open shot must stay "not_closeout": the suggestion's kind is of the
    same three words as the label, and copying it would turn a suggestion into a label."""
    e = {"schema": labels.REVIEW, "exported": "x", "rows": [
        review_row(TRAIN, "002", "s14:50", "no", 12.0, kind="contest"),                               # old page: kind is the suggestion's
        review_row(TRAIN, "002", "s14:41", "no", 14.0, kind="uncontested"),
        {**new_row(TRAIN, "001", "s19:55", "no", 9.0), "suggested_kind": "contest"},                  # changed page, plain no, should the page ever export the kind
        {**new_row(TRAIN, "001", "c0", "no", 4.0, "open"), "suggested_kind": "contest"}]}             # his "open" against a suggested contest
    c = labels.from_closeout_review(e, reg, poss)
    rows = {x["row"]: x for x in c.files["closeout_review_G30.json"]["rows"]}
    assert {k: x["answer"]["label"] for k, x in rows.items()} == {"002|s14:50": "not_closeout", "002|s14:41": "not_closeout", "001|s19:55": "not_closeout", "001|c0": "open"}
    assert [rows[k]["suggestion"]["label"] for k in ("002|s14:50", "002|s14:41", "001|s19:55", "001|c0")] == ["already_there", "open", "already_there", "already_there"]
    assert rows["001|s19:55"]["suggestion"]["kind_from"] == "export" and rows["001|c0"]["suggestion"]["says_closeout"] is False
    assert sorted(c.files) == ["closeout_review_G30.json"]                     # three plain no's, no stand-in: no file for the event code
    both = labels.from_closeout_review(e, reg, poss, not_closeout_as="open", accept_unchanged_shot=True)
    assert {x["attempt"]: x["label"] for x in both.files["closeout_attempts_G30.json"]["attempts"]} == {
        "002-s14:50": "open", "002-s14:41": "open", "001-s19:55": "open", "001-c0": "open"}          # the stand-in, never the suggested "already_there"
    assert both.files["closeout_attempts_G30.json"]["n_plain_no_written_as_stand_in"] == 3
    ag = c.report["owner_vs_suggestion"]["G30"]
    assert (ag["three_way"]["n"], ag["three_way"]["n_agree"], ag["three_way"]["n_not_comparable"]) == (1, 0, 3)    # only his "open" can be compared, and it differs


def test_shot_on_the_changed_page_is_only_ever_the_rows_own_boolean(reg):
    """Rows of the changed page with something other than a stored true / false under "shot": nothing else in the row may
    answer the shot question for a suggested closeout, and the old switch is the only way the suggested shot is taken."""
    e = {"schema": labels.REVIEW, "exported": "x", "rows": [
        new_row(TRAIN, "001", "c0", "yes", 4.0, shot=None),                                           # the suggestion had no shot value to show: nothing was stored
        new_row(TRAIN, "001", "c1", "yes", 6.0, shot=1),                                              # not a value the page writes
        new_row(TRAIN, "001", "c2", "no", 8.0, "open", shot="true"),
        new_row(TRAIN, "002", "c0", "yes", 3.0, shot=None, s_shot="yes"),                             # a suggested shot that is not a boolean
        new_row(TRAIN, "002", "s14:50", "no", 12.0, "already_there", shot=False)]}                    # he says the play-by-play shot row had no shot
    c = labels.from_closeout_review(e, reg, poss)
    rows = {x["row"]: x for x in c.files["closeout_review_G30.json"]["rows"]}
    assert [(k, x["is_field_goal_attempt"], x["is_field_goal_attempt_from"]) for k, x in sorted(rows.items())] == [
        ("001|c0", None, "not_answered"), ("001|c1", None, "not_answered"), ("001|c2", None, "not_answered"), ("002|c0", None, "not_answered"),
        ("002|s14:50", False, "shown_when_owner_answered")]
    assert all(x["answer"]["shot"] is None and x["answer"]["shot_from"] is None for k, x in rows.items() if k != "002|s14:50")
    assert rows["002|c0"]["suggestion"]["shot"] is None                        # only a boolean is kept as the suggested shot
    assert "closeout_attempts_G30.json" not in c.files and c.files["closeout_review_G30.json"]["n_shot_question_not_answered"] == 4
    sw = labels.from_closeout_review(e, reg, poss, accept_unchanged_shot=True)  # the old switch: suggested_shot where it is a boolean, and it is named
    got = {x["row"]: x["is_field_goal_attempt_from"] for x in sw.files["closeout_review_G30.json"]["rows"]}
    assert got == {"001|c0": "suggestion_left_unchanged_by_owner", "001|c1": "suggestion_left_unchanged_by_owner", "001|c2": "suggestion_left_unchanged_by_owner",
                   "002|c0": "not_answered", "002|s14:50": "shown_when_owner_answered"}
    assert sw.files["closeout_attempts_G30.json"]["shot_question_taken_from_unchanged_suggestion"] is True
    assert c.report["owner_vs_suggestion"]["G30"]["shot"]["n"] == 1            # only the one row where both sides hold a boolean


def test_agreement_numbers_recomputed_by_hand_and_not_seen_is_no_call():
    """agreement() on rows written out by hand, with the intervals recomputed here. A "not seen" suggestion made no call:
    it is neither agreed nor disagreed with on the yes / no question."""
    def row(label, kind, shot=None, s_shot=None, shot_from=None, d=None, s_d=None):
        return {"answer": {"closeout": label == "closeout", "label": label, "shot": shot, "shot_from": shot_from, "defender": d, "player": None},
                "suggestion": {"kind": kind, "says_closeout": kind == "suggested", "label": labels.SUGGESTED_LABEL.get(kind), "shot": s_shot, "defender": s_d, "player": None}}
    rows = ([row("closeout", "suggested", True, True, "owner", "5", "5")] * 7 + [row("already_there", "suggested", True, True, "shown_when_owner_answered", "0", "00")] * 2
            + [row("not_closeout", "suggested", False, True, "owner")] + [row("already_there", "contest")] * 3 + [row("open", "contest")] + [row("closeout", "uncontested")]
            + [row("closeout", "not_seen")] + [row("open", "not_seen", True, False, "owner")] + [row("open", None)] * 2)
    ag = labels.agreement(rows)
    # yes / no: 19 rows less the 2 "not seen" = 17; agree: 7 closeout-on-suggested + 3 + 1 no-on-contest + 2 no-on-unknown = 13
    assert ag["closeout_yes_no"] == {"n": 17, "n_agree": 13, "share": 0.765, "interval_95": _wilson_by_hand(13, 17), "n_suggestion_not_seen_left_out": 2}
    assert _wilson_by_hand(13, 17) == [0.527, 0.904]
    # three-way: both sides hold one of the three words on 7 + 2 + 3 + 1 + 1 = 14 rows; agree on 7 + 3 = 10; 19 - 14 = 5 not comparable
    assert ag["three_way"] == {"n": 14, "n_agree": 10, "share": 0.714, "interval_95": _wilson_by_hand(10, 14), "n_not_comparable": 5}
    # shot: 7 + 2 + 1 + 1 = 11 rows with both values; agree on 9; two of the eleven started from the suggestion
    assert ag["shot"] == {"n": 11, "n_agree": 9, "share": 0.818, "interval_95": _wilson_by_hand(9, 11), "n_owner_value_started_from_the_suggestion": 2}
    # defender: "0" and "00" are two jersey numbers, not one
    assert ag["defender_number"] == {"n": 9, "n_agree": 7, "share": 0.778, "interval_95": _wilson_by_hand(7, 9)}
    assert ag["n_owner_label_by_suggestion_kind"] == {"contest": {"already_there": 3, "open": 1}, "not_seen": {"closeout": 1, "open": 1},
                                                      "other_shot_kind_not_in_export": {"open": 2}, "suggested": {"already_there": 2, "closeout": 7, "not_closeout": 1},
                                                      "uncontested": {"closeout": 1}}
    assert len(ag["caveats"]) == 3 and "not an accuracy" in ag["note"] and not any(w in json.dumps(ag).lower() for w in ("precision", "recall"))


def test_a_new_format_export_of_a_held_out_game_gives_nothing_and_the_printed_summary_holds_counts_only(reg, tmp_path, capsys):
    """Rows of the changed page on a gold, a frame-rate-tier and a holdout game beside a training game: refused whatever
    they carry, their possessions never asked for (poss raises KeyError), and nothing the owner typed or the AI named is printed."""
    rows = [new_row(RATE, "001", "c0", "no", 4.0, "open"), new_row(GOLD, "001", "c0", "yes", 4.0), new_row(HOLD, "001", "s1:02", "no", 4.0, "already_there"),
            new_row(TRAIN, "001", "c0", "no", 4.0, "already_there", d="717", o="828", s_player="Typed Surname", s_def="939")]
    (tmp_path / "e.json").write_text(json.dumps({"schema": labels.REVIEW, "exported": "x", "rows": rows}))
    s = tool.run([tmp_path / "e.json"], reg, poss, tmp_path / "out")
    assert s["label_files"] == ["closeout_attempts_G30.json", "closeout_review_G30.json"] and sorted(p.name for p in (tmp_path / "out").iterdir()) == s["label_files"]
    rep = s["exports"][0]
    assert rep["rows_refused_by_role"] == {"gold (extra)": 1, "gold (frame_rate_tier)": 1, "holdout": 1} and rep["n_labels_written"] == 1
    assert set(rep["owner_vs_suggestion"]) == {"G30"}                          # no agreement number of a refused game
    printed = json.dumps(s)
    for private in ("Typed Surname", "717", "828", "939", "001", TRAIN, RATE, GOLD, HOLD, str(tmp_path)):
        assert private not in printed
    assert "Typed Surname" not in (tmp_path / "out" / "closeout_review_G30.json").read_text()
