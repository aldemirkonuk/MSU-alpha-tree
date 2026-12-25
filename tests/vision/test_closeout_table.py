"""Descriptive closeout-suggestion table (tools/vision/closeout_table.py). Everything here is hand-made: invented teams,
invented players, an invented register and invented play-by-play in the wording of the real feed."""
import importlib.util
import json
from pathlib import Path

import pytest

from msu_alpha.vision import events, labels

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("_closeout_table_for_tests", ROOT / "tools" / "vision" / "closeout_table.py")
tool = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(tool)

HOME, AWAY = "Home College", "Visiting State"
TRAIN, HOLD, GOLD, ODD = "rec_train", "rec_hold", "rec_gold", "rec_odd"
REGISTER = {"codes": {TRAIN: "G30", HOLD: "G25", GOLD: "G05", ODD: "G99"},
            "roles": {"development": [TRAIN, HOLD, ODD], "extra": [GOLD]},
            "development_training": [TRAIN, ODD], "development_holdout": [HOLD], "held_out": [GOLD]}


@pytest.fixture
def reg(tmp_path):
    p = tmp_path / "games.json"; p.write_text(json.dumps(REGISTER))
    return labels.load_register(p)


def world(rec=TRAIN):
    """Four possessions, six attempts, known answers.
      1 (home attacks, visitors defend): three by Ann Able, missed, closeout
      2 (visitors attack, home defends): layup made (contest) with an and-one free throw; then a tip-in in the rows that is
                                         not among the judged attempts
      3 (home attacks):                  dunk made (uncontested), three made (closeout)
      4 (visitors attack):               jumper missed (not_seen), jumper missed (contest); one closeout without a shot
    """
    def poss(n, off, shots, pbp):
        return {"n": n, "id": f"{rec}#{n:03d}", "offense": off, "defense": HOME if off == AWAY else AWAY, "clip": "/private/somewhere.mp4",
                "play_by_play": pbp, "shots": [{"clock": c, "shooter_text": t, "clip_t": 5.0 + i} for i, (c, t) in enumerate(shots)]}
    s1 = [("19:40", "Ann Able missed Three Point Jumper.")]
    s2 = [("19:10", "Bo Baker made Layup. Assisted by Cy Cole.")]
    s3 = [("18:50", "Dee Dunn made Dunk."), ("18:41", "Ann Able made Three Point Jumper. Assisted by Dee Dunn.")]
    s4 = [("18:20", "Cy Cole missed Jumper."), ("18:12", "Bo Baker missed Jumper.")]
    manifest = {"game": f"2025-11-21 {AWAY} at {HOME}", "possessions": [
        poss(1, HOME, s1, [["19:40", HOME, s1[0][1]], ["19:38", AWAY, "Bo Baker Defensive Rebound."]]),
        poss(2, AWAY, s2, [["19:10", AWAY, s2[0][1]], ["19:10", HOME, "Foul on Dee Dunn."], ["19:10", AWAY, "Bo Baker made Free Throw."],
                           ["19:05", AWAY, "Cy Cole made Two Point Tip Shot."]]),
        poss(3, HOME, s3, [["18:50", HOME, s3[0][1]], ["18:41", HOME, s3[1][1]]]),
        poss(4, AWAY, s4, [["18:20", AWAY, s4[0][1]], ["18:18", AWAY, "Cy Cole Offensive Rebound."], ["18:12", AWAY, s4[1][1]],
                           ["18:10", HOME, "Ann Able Block."]])]}
    def sug(n, off, classes, clocks, closeouts):
        return {"n": n, "offense": off, "seen_whole_possession": True, "note": "",
                "closeouts": [{"clip_t": 4.0, "shot_taken": st, "closed_out_player": who, "defender_number": num} for st, who, num in closeouts],
                "shots": [{"clock": c, "clip_t": 5.0, "defence": d} for c, d in zip(clocks, classes)]}
    first = [sug(1, HOME, ["closeout"], ["19:40"], [(True, "Ann Able", "33")]),
             sug(2, AWAY, ["contest"], ["19:10"], []),
             sug(3, HOME, ["uncontested", "closeout"], ["18:50", "18:41"], [(True, "Ann Able", None)]),
             sug(4, AWAY, ["not_seen", "contest"], ["18:20", "18:12"], [(False, None, "5")])]
    second = [sug(3, HOME, ["uncontested", "contest"], ["18:50", "18:41"], []),      # one class differs, closeout count 0 against 1
              sug(4, AWAY, ["not_seen", "contest"], ["18:20", "18:12"], [(False, None, "5")])]
    return manifest, {"game": f"{AWAY} at {HOME}, 2025-11-21", "status": "AI suggestions", "possessions": first, "second_pass_sample": second}


# --------------------------------------------------------------------------------------------- play-by-play text
@pytest.mark.parametrize("text, made, points, kind", [
    ("Ann Able missed Three Point Jumper.", False, 3, "jumper"),
    ("Ann Able made Three Point Jumper. Assisted by Dee Dunn.", True, 3, "jumper"),
    ("Bo Baker made Jumper.", True, 2, "jumper"),
    ("Bo Baker missed Jumper.", False, 2, "jumper"),
    ("Bo Baker missed Layup.", False, 2, "layup"),
    ("Dee Dunn made Layup. Assisted by Cy Cole Jr..", True, 2, "layup"),
    ("Dee Dunn made Dunk. Assisted by Cy Cole Jr..", True, 2, "dunk"),
    ("Dee Dunn missed Dunk.", False, 2, "dunk"),
    ("Cy Cole made Two Point Tip Shot.", True, 2, "tip"),
    ("Cy Cole missed Two Point Tip Shot.", False, 2, "tip"),
    ("Cy Cole made Hook Shot.", True, 2, "hook"),
])
def test_parse_shot_text_field_goals(text, made, points, kind):
    assert tool.parse_shot_text(text) == {"made": made, "points": points, "kind": kind}


@pytest.mark.parametrize("text", ["Bo Baker made Free Throw.", "Bo Baker missed Free Throw.", "Bo Baker Defensive Rebound.", "Foul on Dee Dunn.",
                                  "Ann Able Turnover.", "Ann Able Steal.", "Ann Able Block.", "", None, 7])
def test_parse_shot_text_is_none_for_everything_that_is_not_a_field_goal(text):
    assert tool.parse_shot_text(text) is None


def test_parse_shot_text_refuses_an_unknown_kind_without_naming_the_player():
    with pytest.raises(ValueError) as e:
        tool.parse_shot_text("Ann Able made Something Odd.")
    assert "something odd" in str(e.value) and "Able" not in str(e.value)


def test_a_made_three_assisted_by_a_two_point_shooter_stays_a_three_and_an_assist_does_not_make_a_three():
    assert tool.parse_shot_text("Bo Baker made Layup. Assisted by Three Point Pete.")["points"] == 2


def test_attempts_in_play_by_play_ignore_and_one_free_throws_and_the_other_team():
    m, _ = world()
    got = tool.attempts_in_play_by_play(m["possessions"][1]["play_by_play"], AWAY)
    assert got == [{"clock": "19:10", "made": True, "points": 2, "kind": "layup"}, {"clock": "19:05", "made": True, "points": 2, "kind": "tip"}]
    assert tool.attempts_in_play_by_play(m["possessions"][1]["play_by_play"], HOME) == []
    assert tool.attempts_in_play_by_play(None, AWAY) == [] and tool.attempts_in_play_by_play([["x"], "y"], AWAY) == []


# ---------------------------------------------------------------------------------------------------- the interval
def test_rate_carries_the_wilson_interval_known_answers():
    assert tool.rate(5, 10) == {"n": 10, "made": 5, "make_rate": 0.5, "interval_95": [0.237, 0.763]}
    assert tool.rate(0, 10)["interval_95"] == [0.0, 0.278]
    assert tool.rate(10, 10)["interval_95"] == [0.722, 1.0]
    assert tool.rate(1, 1)["interval_95"] == [0.207, 1.0]
    r = tool.rate(14, 46)     # by hand: p 0.3043, z 1.96 -> centre 0.3194, half 0.1285
    assert r["make_rate"] == 0.304 and r["interval_95"] == [0.191, 0.448]
    assert tool.rate(0, 0) == {"n": 0, "made": 0, "make_rate": None, "interval_95": None}


def test_wilson_matches_the_closed_form():
    k, n, z = 3, 7, 1.96
    p = k / n; d = 1 + z * z / n; mid = (p + z * z / (2 * n)) / d; half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    assert tool.rate(k, n)["interval_95"] == [round(mid - half, 3), round(mid + half, 3)]
    lo, hi = tool.rate(k, n)["interval_95"]
    assert 0 <= lo < p < hi <= 1 and (hi - lo) > (tool.rate(30, 70)["interval_95"][1] - tool.rate(30, 70)["interval_95"][0])


@pytest.mark.parametrize("k, n", [(-1, 3), (4, 3), (1.5, 3), (1, -2)])
def test_rate_refuses_what_is_not_a_count(k, n):
    with pytest.raises(ValueError):
        tool.rate(k, n)


# -------------------------------------------------------------------------------------------------------- the join
def test_join_known_rows():
    rows = tool.join(*world())
    assert [(r["n"], r["i"], r["defence"], r["made"], r["points"], r["kind"], r["defending_side"]) for r in rows] == [
        (1, 0, "closeout", False, 3, "jumper", "visiting side"),
        (2, 0, "contest", True, 2, "layup", "home side"),
        (3, 0, "uncontested", True, 2, "dunk", "visiting side"),
        (3, 1, "closeout", True, 3, "jumper", "visiting side"),
        (4, 0, "not_seen", False, 2, "jumper", "home side"),
        (4, 1, "contest", False, 2, "jumper", "home side")]


def test_join_does_not_depend_on_the_order_of_possessions():
    m, s = world(); s["possessions"].reverse()
    assert tool.join(m, s) == tool.join(*world())


def _break(what):
    m, s = world()
    if what == "missing possession": s["possessions"].pop()
    elif what == "extra shot": s["possessions"][0]["shots"].append({"clock": "19:30", "defence": "contest"})
    elif what == "clock": s["possessions"][2]["shots"][1]["clock"] = "18:40"
    elif what == "offense": s["possessions"][0]["offense"] = AWAY
    elif what == "class": s["possessions"][0]["shots"][0]["defence"] = "open"
    elif what == "free throw as attempt":            # in the judged attempt AND in the rows, so only the parser can refuse it
        m["possessions"][0]["shots"][0]["shooter_text"] = m["possessions"][0]["play_by_play"][0][2] = "Ann Able made Free Throw."
    elif what == "text not in the rows": m["possessions"][0]["shots"][0]["shooter_text"] = "Ann Able made Three Point Jumper."
    elif what == "text is the other team's row": m["possessions"][0]["play_by_play"][0][1] = AWAY
    elif what == "text at another clock": m["possessions"][0]["play_by_play"][0][0] = "19:41"
    elif what == "unknown wording": m["possessions"][0]["shots"][0]["shooter_text"] = m["possessions"][0]["play_by_play"][0][2] = "Ann Able made Something Odd."
    elif what == "other game line": s["game"] = f"{AWAY} at Somewhere Else, 2025-11-21"
    elif what == "sides swapped in the suggestions": s["game"] = f"{HOME} at {AWAY}, 2025-11-21"
    elif what == "no game line in the suggestions": del s["game"]
    elif what == "class is not a text": s["possessions"][0]["shots"][0]["defence"] = ["closeout"]
    elif what == "repeated number": s["possessions"][1]["n"] = 1
    elif what == "no home side": m["game"] = f"2025-11-21 {AWAY} vs {HOME}"
    elif what == "third team": m["possessions"][0]["defense"] = "Somebody Else"
    return m, s


@pytest.mark.parametrize("what", ["missing possession", "extra shot", "clock", "offense", "class", "free throw as attempt", "repeated number",
                                  "no home side", "third team", "text not in the rows", "text is the other team's row", "text at another clock",
                                  "unknown wording", "other game line", "sides swapped in the suggestions", "no game line in the suggestions",
                                  "class is not a text"])
def test_join_refuses_every_mismatch(what):
    with pytest.raises(tool.JoinError):
        tool.join(*_break(what))


def test_sides_reads_both_spellings_of_the_game_line():
    m, s = world()
    assert tool.sides(m) == {HOME: "home side", AWAY: "visiting side"}
    m["game"] = s["game"]                                   # "<visitor> at <home>, <date>"
    assert tool.sides(m) == {HOME: "home side", AWAY: "visiting side"}


# ------------------------------------------------------------------------------------------------------ the tables
def test_tables_known_answers():
    t = tool.tables(tool.join(*world()))
    assert t["all_attempts"] == tool.rate(3, 6)
    assert t["by_suggested_defence_class"] == {"closeout": tool.rate(1, 2), "contest": tool.rate(1, 2), "uncontested": tool.rate(1, 1)}
    assert t["not_seen"] == tool.rate(0, 1)
    assert t["by_shot_value"] == {"2 points": tool.rate(2, 4), "3 points": tool.rate(1, 2)}
    assert t["by_defending_side"] == {"home side": tool.rate(1, 3), "visiting side": tool.rate(2, 3)}
    assert t["by_shot_value_and_suggested_class"]["3 points"] == {"closeout": tool.rate(1, 2), "contest": tool.rate(0, 0), "uncontested": tool.rate(0, 0)}
    assert t["by_shot_value_and_suggested_class"]["2 points"] == {"closeout": tool.rate(0, 0), "contest": tool.rate(1, 2), "uncontested": tool.rate(1, 1)}
    assert t["by_defending_side_and_suggested_class"]["home side"] == {"closeout": tool.rate(0, 0), "contest": tool.rate(1, 2), "uncontested": tool.rate(0, 0)}
    assert t["by_defending_side_and_suggested_class"]["visiting side"]["closeout"] == tool.rate(1, 2)
    assert t["shot_kind_counts"] == {"dunk": 1, "jumper": 4, "layup": 1}


def test_every_attempt_is_counted_once_in_each_split():
    t = tool.tables(tool.join(*world())); n = t["all_attempts"]["n"]
    assert sum(r["n"] for r in t["by_shot_value"].values()) == n == sum(r["n"] for r in t["by_defending_side"].values())
    assert sum(r["n"] for r in t["by_suggested_defence_class"].values()) + t["not_seen"]["n"] == n
    assert sum(r["made"] for r in t["by_shot_value"].values()) == t["all_attempts"]["made"]


def test_suggested_closeouts_counts_shot_and_no_shot_and_sides():
    assert tool.suggested_closeouts(*world()) == {"n": 3, "with_shot": 2, "without_shot": 1, "defender_number_read": 2,
                                                  "by_defending_side": {"home side": 1, "visiting side": 2}}


def test_second_pass_agreement_known_answers():
    sp = tool.second_pass_agreement(world()[1])
    assert sp["n_possessions_sampled"] == 2 and sp["n_possessions_first_pass"] == 4
    assert sp["same_closeout_count_per_possession"] == {"n": 2, "same": 1, "share": 0.5, "interval_95": [round(v, 3) for v in events.wilson(1, 2)]}
    assert sp["same_defence_class_per_attempt"] == {"n": 4, "same": 3, "share": 0.75, "interval_95": [0.301, 0.954]}
    assert sp["class_pairs_first_to_second"] == {"closeout -> contest": 1, "contest -> contest": 1, "not_seen -> not_seen": 1, "uncontested -> uncontested": 1}
    assert sp["closeouts_in_sample"] == {"first_pass": 2, "second_pass": 1}


def test_second_pass_refuses_a_possession_the_first_pass_lacks_or_shots_that_do_not_pair():
    _, s = world(); s["second_pass_sample"][0]["n"] = 9
    with pytest.raises(tool.JoinError):
        tool.second_pass_agreement(s)
    _, s = world(); s["second_pass_sample"][1]["shots"].pop()
    with pytest.raises(tool.JoinError):
        tool.second_pass_agreement(s)


def test_an_empty_second_pass_gives_no_share():
    _, s = world(); s["second_pass_sample"] = []
    sp = tool.second_pass_agreement(s)
    assert sp["same_closeout_count_per_possession"] == {"n": 0, "same": 0, "share": None, "interval_95": None}


def test_play_by_play_check_finds_the_field_goal_that_was_never_judged():
    assert tool.play_by_play_check(world()[0]) == {"field_goal_rows_of_the_attacking_team_in_play_by_play": 7, "attempts_listed_for_judging": 6,
                                                   "possessions_where_the_two_counts_differ": 1,
                                                   "kinds_in_play_by_play": {"dunk": 1, "jumper": 4, "layup": 1, "tip": 1}}


# -------------------------------------------------------------------------------------------------------- the guard
def test_recording_key_and_its_refusals():
    m, _ = world()
    assert tool.recording_key(m) == TRAIN
    m["possessions"][0]["id"] = f"{HOLD}#001"
    with pytest.raises(tool.JoinError):
        tool.recording_key(m)
    m["possessions"][0]["id"] = "no number sign"
    with pytest.raises(tool.JoinError):
        tool.recording_key(m)
    with pytest.raises(tool.JoinError):
        tool.recording_key({"possessions": []})


def test_build_runs_for_the_training_game(reg):
    out = tool.build("G30", *world(), reg)
    assert out["game"] == "G30" and out["game_role"] == "training" and out["tier"] == "computable"
    assert out["n_attempts"] == 6 and out["n_possessions"] == 4 and out["tables"]["all_attempts"] == tool.rate(3, 6)


@pytest.mark.parametrize("game", ["G25", "G05", "G37", "G99", "g30", "Visiting State at Home College", None, 30])
def test_a_game_that_is_not_a_training_game_is_refused(reg, game):
    with pytest.raises(events.LabelRefused):
        tool.build(game, *world(), reg)


@pytest.mark.parametrize("rec", [HOLD, GOLD, ODD, "rec_nobody_knows"])
def test_a_manifest_of_a_holdout_gold_or_unknown_recording_is_refused_even_under_a_training_code(reg, rec):
    with pytest.raises(events.LabelRefused):
        tool.build("G30", *world(rec), reg)


def test_a_training_manifest_under_another_training_code_is_refused(reg):
    with pytest.raises(events.LabelRefused):
        tool.build("G31", *world(), reg)


def test_main_refuses_a_non_training_game_before_opening_any_file(tmp_path, capsys):
    out = tmp_path / "out.json"
    rc = tool.main(["--game", "G25", "--manifest", str(tmp_path / "does_not_exist.json"), "--suggestions", str(tmp_path / "nor_this.json"),
                    "--register", str(tmp_path / "nor_that.json"), "--out", str(out)])
    assert rc == 2 and not out.exists() and "refused" in capsys.readouterr().err


def _files(tmp_path, rec=TRAIN):
    m, s = world(rec)
    for name, d in (("m.json", m), ("s.json", s), ("games.json", REGISTER)):
        (tmp_path / name).write_text(json.dumps(d))
    return ["--manifest", str(tmp_path / "m.json"), "--suggestions", str(tmp_path / "s.json"), "--register", str(tmp_path / "games.json")]


def test_main_refuses_a_holdout_manifest_and_writes_nothing(tmp_path, capsys):
    out = tmp_path / "out.json"
    assert tool.main(["--game", "G30", *_files(tmp_path, HOLD), "--out", str(out)]) == 2
    assert not out.exists() and "holdout" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------------- the output
def test_main_writes_a_file_whose_first_line_says_what_it_is(tmp_path, capsys):
    out = tmp_path / "out.json"
    assert tool.main(["--game", "G30", *_files(tmp_path), "--out", str(out)]) == 0
    text = out.read_text(); first = text.splitlines()[0]
    for must in ("UNCONFIRMED AI SUGGESTIONS", "ONE game", "intervals are wide", "No claim about defence quality", "once the owner confirms labels"):
        assert must in first
    d = json.loads(text)
    assert list(d)[0] == "notice" and d["schema"] == tool.SCHEMA and d["tables"]["all_attempts"]["n"] == 6
    read = " ".join(d["reading"])
    for must in ("UNCONFIRMED AI SUGGESTIONS", "ONE game", "intervals are wide", "No claim about defence quality", "not labels", "not an accuracy",
                 "Not done"):
        assert must in read
    assert "UNCONFIRMED AI SUGGESTIONS" in capsys.readouterr().out


def test_the_output_holds_aggregates_only(tmp_path):
    out = tmp_path / "out.json"
    assert tool.main(["--game", "G30", *_files(tmp_path), "--out", str(out)]) == 0
    text = out.read_text()
    for name in (HOME, AWAY, "Ann Able", "Bo Baker", "Cy Cole", "Dee Dunn", TRAIN, "clip_t", "defender_number\"", "somewhere.mp4", str(tmp_path), "19:40"):
        assert name not in text

    def keys(v):
        return {k for k in v} | {x for u in v.values() for x in keys(u)} if isinstance(v, dict) else set().union(*map(keys, v)) if isinstance(v, list) else set()
    assert not keys(json.loads(text)) & {"n_", "i", "clock", "evidence", "note", "shooter_text", "closed_out_player", "possessions"}


def test_names_in_collects_teams_players_and_the_recording():
    got = tool.names_in(*world())
    assert {HOME, AWAY, TRAIN, "Ann Able", "Bo Baker", "Cy Cole", "Dee Dunn"} <= got


def test_render_refuses_a_name_a_path_or_a_missing_notice():
    ok = {"notice": tool.NOTICE, "x": 1}
    text = tool.render(ok)
    assert text.splitlines()[0].startswith('{"notice": "UNCONFIRMED AI SUGGESTIONS') and json.loads(text) == ok
    with pytest.raises(ValueError):
        tool.render({"x": 1, "notice": tool.NOTICE})
    with pytest.raises(ValueError):
        tool.render({"notice": "a table"})
    with pytest.raises(ValueError):
        tool.render({"notice": tool.NOTICE, "x": "shot by ann able"}, {"Ann Able"})
    with pytest.raises(ValueError):
        tool.render({"notice": tool.NOTICE, "x": "/Users/somebody/file"})
    with pytest.raises(ValueError):
        tool.render({"notice": tool.NOTICE, "x": "someone@example.org"})


def test_reading_says_overlap_only_when_the_intervals_do_overlap():
    r = lambda k, n: tool.rate(k, n)
    def t(cls):
        z = {c: r(0, 0) for c in tool.CLASSES}
        return {"all_attempts": r(0, 0), "by_suggested_defence_class": cls, "not_seen": r(0, 0),
                "by_shot_value_and_suggested_class": {"2 points": z, "3 points": {c: r(0, cls[c]["n"] // 2) for c in tool.CLASSES}}}
    co = {"n": 0, "with_shot": 0, "without_shot": 0}; sh = {"n": 0, "same": 0, "interval_95": None}
    sp = {"same_closeout_count_per_possession": sh, "same_defence_class_per_attempt": sh, "closeouts_in_sample": {"first_pass": 0}}
    pbp = {"field_goal_rows_of_the_attacking_team_in_play_by_play": 0, "attempts_listed_for_judging": 0, "possessions_where_the_two_counts_differ": 0}
    apart = tool.reading(t({"closeout": r(2, 40), "contest": r(20, 40), "uncontested": r(38, 40)}), co, sp, pbp)[1]
    assert "closeout and contest" in apart and "closeout and uncontested" in apart and "contest and uncontested" in apart
    assert "not a finding about defence" in apart and "All class intervals overlap" not in apart
    close = tool.reading(t({"closeout": r(19, 40), "contest": r(20, 40), "uncontested": r(21, 40)}), co, sp, pbp)[1]
    assert "All class intervals overlap." in close and "do not overlap" not in close
    assert tool.reading(t({c: r(0, 0) for c in tool.CLASSES}), co, sp, pbp)[1] == "The intervals are wide."


def test_table_text_has_a_line_per_row_with_n_and_interval():
    lines = tool.table_text(tool.tables(tool.join(*world())))
    assert lines[0].startswith("SUGGESTED, NOT CONFIRMED")
    assert "  closeout: 1/2 = 0.500 (0.095-0.905)" in lines and "  3 points, contest: n=0" in lines
    assert "  home side defending: 1/3 = 0.333 (0.061-0.792)" in lines and "  visiting side defending, closeout: 1/2 = 0.500 (0.095-0.905)" in lines
    assert "  3 points, closeout: 1/2 = 0.500 (0.095-0.905)" in lines and not any(l.startswith("  home side:") for l in lines)
    assert "all attempts: 3/6 = 0.500 (0.188-0.812)" in lines


# ------------------------------------------------------------------------------- review: attempts to break it (26 Dec)
CANARY = "Zed Quux"


def test_a_free_text_in_the_second_pass_class_is_refused_and_never_repeated():
    """The class pairs become keys of the public file: a second pass that wrote a sentence instead of a class must stop the run."""
    _, s = world(); s["second_pass_sample"][0]["shots"][0]["defence"] = f"{CANARY} was left open"
    with pytest.raises(tool.JoinError) as e:
        tool.second_pass_agreement(s)
    assert CANARY not in str(e.value) and "second pass, possession 3" in str(e.value)
    _, s = world(); s["possessions"][2]["shots"][0]["defence"] = f"{CANARY} was left open"   # the first pass, read on its own
    with pytest.raises(tool.JoinError) as e:
        tool.second_pass_agreement(s)
    assert CANARY not in str(e.value)
    m, s = world(); s["possessions"][0]["shots"][0]["defence"] = f"{CANARY} was left open"
    with pytest.raises(tool.JoinError) as e:
        tool.join(m, s)
    assert CANARY not in str(e.value)


def test_main_writes_nothing_when_the_second_pass_holds_a_free_text(tmp_path, capsys):
    args = _files(tmp_path); m, s = world(); s["second_pass_sample"][1]["shots"][1]["defence"] = f"{CANARY} contest"
    (tmp_path / "s.json").write_text(json.dumps(s)); out = tmp_path / "out.json"
    assert tool.main(["--game", "G30", *args, "--out", str(out)]) == 2 and not out.exists()
    io = capsys.readouterr(); assert CANARY not in io.err + io.out


def test_no_free_text_of_the_inputs_reaches_the_output(tmp_path):
    """Every text field the real files carry (notes, evidence, shot text, the closed-out player, alignment, clip) holds a marker here."""
    m, s = world()
    for p in m["possessions"]:
        p["alignment"] = f"high {CANARY}"; p["clip"] = f"/private/{CANARY}.mp4"; p["clip_dur"] = 9.87654
    for key in ("possessions", "second_pass_sample"):
        for p in s[key]:
            p["note"] = f"{CANARY} drives"; p["seen_whole_possession"] = CANARY
            for c in p["closeouts"]:
                c.update(evidence=f"frame 12 shows {CANARY}", shot_text=f"{CANARY} missed Jumper.", closed_out_number=CANARY, confidence=CANARY,
                         closed_out_player=None)
    s["status"] = f"suggestions by {CANARY}"
    for name, d in (("m.json", m), ("s.json", s), ("games.json", REGISTER)):
        (tmp_path / name).write_text(json.dumps(d))
    out = tmp_path / "out.json"
    assert tool.main(["--game", "G30", "--manifest", str(tmp_path / "m.json"), "--suggestions", str(tmp_path / "s.json"),
                      "--register", str(tmp_path / "games.json"), "--out", str(out)]) == 0
    text = out.read_text()
    assert CANARY not in text and "Quux" not in text and "9.87654" not in text and "frame 12" not in text
    assert json.loads(text)["tables"] == tool.tables(tool.join(*world()))          # and the extra fields change no number


def test_a_shot_answer_that_is_a_text_is_refused_not_counted_as_a_shot():
    m, s = world(); s["possessions"][3]["closeouts"][0]["shot_taken"] = "false"
    with pytest.raises(tool.JoinError):
        tool.suggested_closeouts(m, s)
    m, s = world(); del s["possessions"][3]["closeouts"][0]["shot_taken"]
    with pytest.raises(tool.JoinError):
        tool.suggested_closeouts(m, s)
    m, s = world(); s["possessions"].append({"n": 9, "offense": HOME, "closeouts": [], "shots": []})
    with pytest.raises(tool.JoinError):
        tool.suggested_closeouts(m, s)


def test_second_pass_refuses_another_attacking_team():
    _, s = world(); s["second_pass_sample"][0]["offense"] = AWAY
    with pytest.raises(tool.JoinError):
        tool.second_pass_agreement(s)


def test_the_outcome_cannot_be_changed_in_the_judged_attempt_alone():
    """Made or missed is the play-by-play's: a manifest whose attempt text says 'made' where the row says 'missed' is refused."""
    m, s = world(); m["possessions"][3]["shots"][1]["shooter_text"] = "Bo Baker made Jumper."
    with pytest.raises(tool.JoinError) as e:
        tool.join(m, s)
    assert "Baker" not in str(e.value) and "possession 4" in str(e.value)


def test_two_attempts_on_the_same_clock_pair_by_order():
    m, s = world()
    m["possessions"][3]["shots"][1]["clock"] = m["possessions"][3]["play_by_play"][2][0] = "18:20"
    s["possessions"][3]["shots"][1]["clock"] = s["second_pass_sample"][1]["shots"][1]["clock"] = "18:20"
    rows = [r for r in tool.join(m, s) if r["n"] == 4]
    assert [(r["i"], r["defence"]) for r in rows] == [(0, "not_seen"), (1, "contest")]


@pytest.mark.parametrize("text, made, points, kind", [
    ("Tip Hooker made Three Point Jumper.", True, 3, "jumper"),           # shot words in the NAME are not the shot
    ("Mia Dunkley missed Layup.", False, 2, "layup"),
    ("Three Point Pete missed Dunk.", False, 2, "dunk"),
    ("Al Madewell missed Jumper. Assisted by nobody made Three Point Jumper.", False, 2, "jumper"),   # only the first made / missed counts
    ("Jay Jr. made Layup.", True, 2, "layup"),
    ("Kay Free Throw made Jumper.", True, 2, "jumper"),
    ("ann able MISSED three point jumper.", None, None, None),             # the feed writes made / missed in lower case; anything else is no attempt
])
def test_parse_shot_text_reads_the_shot_not_the_name(text, made, points, kind):
    got = tool.parse_shot_text(text)
    assert got == (None if made is None else {"made": made, "points": points, "kind": kind})


@pytest.mark.parametrize("text", ["Bo Baker made 3-pt jump shot.", "Bo Baker missed Three Pointer.", "Bo Baker made Finger Roll."])
def test_parse_shot_text_stops_on_a_wording_it_does_not_know_instead_of_counting_a_two(text):
    with pytest.raises(ValueError):
        tool.parse_shot_text(text)


def test_main_stops_on_an_unknown_wording_in_a_row_that_was_never_judged(tmp_path, capsys):
    args = _files(tmp_path); m, _ = world(); m["possessions"][1]["play_by_play"].append(["19:01", AWAY, "Cy Cole made Scoop Shot."])
    (tmp_path / "m.json").write_text(json.dumps(m)); out = tmp_path / "out.json"
    assert tool.main(["--game", "G30", *args, "--out", str(out)]) == 2 and not out.exists()
    err = capsys.readouterr().err
    assert "nothing written" in err and "Cole" not in err


def test_main_refuses_a_holdout_manifest_before_the_suggestions_are_opened(tmp_path, capsys):
    args = _files(tmp_path, HOLD); (tmp_path / "s.json").unlink(); out = tmp_path / "out.json"
    assert tool.main(["--game", "G30", *args, "--out", str(out)]) == 2          # a missing suggestions file would be a FileNotFoundError
    assert not out.exists() and "holdout" in capsys.readouterr().err


def test_main_refuses_a_file_that_is_not_json_and_writes_nothing(tmp_path, capsys):
    args = _files(tmp_path); (tmp_path / "s.json").write_text("{not json"); out = tmp_path / "out.json"
    assert tool.main(["--game", "G30", *args, "--out", str(out)]) == 2 and not out.exists()


def test_the_reading_claims_nothing_about_defence(reg):
    out = tool.build("G30", *world(), reg); read = " ".join(out["reading"]).lower()
    for banned in ("mostly reflects", "better defence", "defends better than", "significant", "validated", "accuracy of", "proves", "shows that"):
        assert banned not in read
    assert "says nothing about which side defends better" in read and "cannot be separated from its shot mix" in read
    assert "how the sample was chosen is not recorded" in read
    assert out["status"].startswith("unconfirmed AI suggestions") and out["tier"] == "computable"


def test_the_reading_names_the_size_of_the_smallest_class_when_intervals_stand_apart():
    r = tool.rate
    t = {"all_attempts": r(22, 61), "by_suggested_defence_class": {"closeout": r(2, 40), "contest": r(12, 12), "uncontested": r(8, 9)}, "not_seen": r(0, 0),
         "by_shot_value_and_suggested_class": {"2 points": {}, "3 points": {c: r(0, 1) for c in tool.CLASSES}}}
    sh = {"n": 0, "same": 0, "interval_95": None}
    line = tool.reading(t, {"n": 0, "with_shot": 0, "without_shot": 0},
                        {"same_closeout_count_per_possession": sh, "same_defence_class_per_attempt": sh, "closeouts_in_sample": {"first_pass": 0}},
                        {"field_goal_rows_of_the_attacking_team_in_play_by_play": 0, "attempts_listed_for_judging": 0,
                         "possessions_where_the_two_counts_differ": 0})[1]
    assert "the smallest (uncontested) holds 9 attempt(s)" in line and "not a test" in line and "contest and uncontested" not in line


def test_wilson_known_values_from_an_independent_computation():
    """Values worked outside this code base with z = 1.959964 (they agree with z = 1.96 to three places)."""
    for k, n, lo, hi in [(8, 9, 0.565, 0.980), (27, 63, 0.314, 0.551), (49, 120, 0.325, 0.498), (20, 23, 0.679, 0.955), (15, 16, 0.717, 0.989),
                         (0, 2, 0.0, 0.658), (7, 7, 0.646, 1.0)]:
        assert tool.rate(k, n)["interval_95"] == [lo, hi]


def test_the_table_is_the_same_whichever_way_the_game_line_is_written_and_flips_with_the_sides(reg):
    m, s = world(); base = tool.tables(tool.join(m, s))["by_defending_side"]
    m["game"] = f"{HOME} at {AWAY}"; s["game"] = f"2025-11-21 {HOME} at {AWAY}"      # the same game with the sides exchanged
    flipped = tool.tables(tool.join(m, s))["by_defending_side"]
    assert flipped == {"home side": base["visiting side"], "visiting side": base["home side"]}
