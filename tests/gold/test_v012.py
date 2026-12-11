"""Gold-v1 pack 0.1.2 (11 Dec 2026): the owner's answer on the two 59.94 fps recordings (OQ-GL-21) and two notes of
the second independent check (C2-02: set_index games; C2-03: the break-even share of the zero-swap exposure).

Each test states a behaviour that pack 0.1.1 did not have; on the 0.1.1 code or pack it fails. The two recordings
are named by their codes only (G37, G38); the made-up recordings of the synthetic pool are X0 and X1.
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "gold"))

import gllib  # noqa: E402
import power  # noqa: E402
import sampler  # noqa: E402

CORE = gllib.load_core()
SETS = gllib.load_sets()
GUIDE = gllib.load_guide()
B = gllib.budget(CORE, SETS)
IDX = CORE["set_index"]["sets"]
ROLES = CORE["game_pool"]["roles"]
RESULT = ROOT / "results" / "gold_test"
SUMMARY = json.loads((RESULT / "sampler.json").read_text())
SEED = CORE["game_pool"]["selection_rule"]["seed"]["value"]
PAGES = {p: (ROOT / "docs" / "data" / f"gold_v1_{p}.md").read_text() for p in ("plan", "guide", "sets")}


def _lint(core=None, sets=None, **kw):
    return gllib.validate(core or CORE, sets or SETS, hygiene=False, research=None, **kw)


def _questions():
    return {q["id"]: q for q in CORE["open_questions"]}


def _added(pool, held_role="frame_rate_tier", same="tagged"):
    """Two recordings added after the draw, with the shape of the two of 11 Dec 2026: X0 is a second recording of the
    screen-tag game (a game the draw holds out) and is held out; X1 shows a game of two other teams and is a training
    game. Built here, not by the sampler, so that the same rows can be given to the 0.1.1 code."""
    tagged = next(g for g in pool if g.get("screen_tags"))
    base = {"group": "added_after_the_draw", "season_index": None, "clock_availability": None, "possessions_cut": 0,
            "screen_tags": 0, "jersey_pairing": None, "gold_v0_items": 0, "duration_s": 4700.0}
    return [dict(base, key="X0", season=tagged["season"], site=tagged["site"], venue=tagged["venue"], network="Fox",
                 assigned_role=held_role, same_game_as=tagged["key"] if same == "tagged" else same, added_order=0),
            dict(base, key="X1", season="2026-27", site="no_msu_team", venue="Arena X1", network="ESPN",
                 assigned_role="training", same_game_as=None, added_order=1)]


@pytest.fixture(scope="module")
def drawn():
    pool, detail = sampler.synthetic_pool()
    return pool, detail, sampler.select_games(pool, SEED)


# ------------------------------------------------------------------------------------------------------- the version
def test_pack_is_version_0_1_2_and_the_journal_says_what_changed():
    assert CORE["version"] == "0.1.2" and CORE["date"] == "2026-12-11" and GUIDE["version"] == "0.1.2"
    entry = CORE["journal"][-1]
    assert entry["version"] == "0.1.2" and entry["date"] == "2026-12-11"
    text = "\n".join(entry["entries"])
    assert all(w in text for w in ("OQ-GL-21", "G37", "G38", "C2-02", "C2-03", "0.841", "frame_rate_tier"))
    assert "No code from G01 to G36 changed" in text and "Hours are unchanged" in text
    od = {o["id"]: o for o in CORE["requirement"]["owner_decisions"]}
    assert od["OD-GL-8"]["date"] == "2026-12-11" and "OQ-GL-21" in od["OD-GL-8"]["text"]


# ------------------------------------------------------------------------------------- item 1: the sampler, by game
def test_added_recordings_take_part_in_no_draw_and_are_coded_last(drawn):
    pool, _, before = drawn
    sel = sampler.select_games(pool + _added(pool), SEED)
    # every recording of the draw keeps its code and its role
    assert all(sel["codes"][k] == c for k, c in before["codes"].items())
    for r, keys in before["roles"].items():
        assert sel["roles"][r][:len(keys)] == keys, r
    assert sel["development_holdout"] == before["development_holdout"]
    # the two added recordings carry the last two codes, in the order they were added
    n = len(pool)
    assert (sel["codes"]["X0"], sel["codes"]["X1"]) == (f"G{n + 1:02d}", f"G{n + 2:02d}")
    assert sorted(sel["codes"].values()) == [f"G{i:02d}" for i in range(1, n + 3)]
    # X0 is held out, X1 is a training game and no holdout game
    assert sel["roles"]["frame_rate_tier"] == ["X0"] and "X0" in sel["held_out"] and "X0" not in sel["roles"]["development"]
    assert sel["roles"]["development"][-1] == "X1" and sel["development_training"][-1] == "X1"
    assert "X1" not in sel["development_holdout"] and "X1" not in sel["held_out"]
    assert sel["coded"] == before["coded"], "an added recording is no coded game of gold-v1: no single item is drawn on it"
    assert sel["added"] == ["X0", "X1"]
    # the row order of the pool does not matter, and neither does the place of the added rows in it
    again = sampler.select_games(list(reversed(_added(pool) + pool)), SEED)
    assert again["codes"] == sel["codes"] and again["roles"] == sel["roles"]


def test_a_second_recording_adds_a_recording_to_the_register_and_no_game(drawn):
    pool, _, before = drawn
    sel = sampler.select_games(pool + _added(pool), SEED)
    tagged = next(g for g in pool if g.get("screen_tags"))
    c, c0 = sel["checks"], before["checks"]
    assert c["recordings_held_out"] == c0["recordings_held_out"] + 1 == len(sel["held_out"])
    assert sel["same_game"] == {"X0": tagged["key"]}
    assert c["games_held_out"] == c0["recordings_held_out"] == c0["games_held_out"]
    assert c["second_recordings_of_a_held_out_game"] == {sel["codes"]["X0"]: sel["codes"][tagged["key"]]}
    assert (c["development_training"], c["development_holdout"]) == (c0["development_training"] + 1, c0["development_holdout"])
    # D19 counts games: the season of the second recording keeps its share; the season of the new game gets one more game
    s0, s1 = tagged["season"], "2026-27"
    assert c["d19_register"][s0] == dict(c0["d19_register"][s0], second_recordings=1)
    assert c["d19_register"][s1]["footage"] == c0["d19_register"][s1]["footage"] + 1
    assert c["d19_register"][s1]["registered"] == c0["d19_register"][s1]["registered"]
    assert c["d19_register"][s1]["development"] == c0["d19_register"][s1]["development"] + 1
    assert c["d19_register"][s1]["share"] < c0["d19_register"][s1]["share"]


def test_leak_check_classes_the_two_added_recordings(drawn):
    pool, _, _ = drawn
    sel = sampler.select_games(pool + _added(pool), SEED)
    tagged = next(g for g in pool if g.get("screen_tags"))
    reg = {k: sel[k] for k in ("codes", "roles", "held_out", "gold_v0", "development_holdout")}
    reg["same_game"] = sel.get("same_game", {})
    out = sampler.leak_check("clips of X0 and of X1", reg)
    assert out["leak"], "a clip of the held-out recording is a leak"
    assert out["held_out"] == [{"code": sel["codes"]["X0"], "role": "frame_rate_tier",
                                                "same_game_as": sel["codes"][tagged["key"]]}]
    assert out["development_training"] == [sel["codes"]["X1"]] and out["development_holdout"] == []
    out = sampler.leak_check("a training list that names X1 only", reg)
    assert not out["leak"] and out["development_training"] == [sel["codes"]["X1"]]
    # a register that files the second recording as a development game still reports it: its game is held out
    wrong = dict(reg, roles=dict(sel["roles"], frame_rate_tier=[], development=sel["roles"]["development"] + ["X0"]),
                 held_out=[k for k in sel["held_out"] if k != "X0"])
    out = sampler.leak_check("a clip of X0", wrong)
    assert out["leak"] and out["held_out"][0]["code"] == sel["codes"]["X0"] and not out["development_training"]


def test_the_sampler_refuses_a_role_that_splits_a_game(drawn):
    pool, _, before = drawn
    tagged = next(g for g in pool if g.get("screen_tags"))
    with pytest.raises(ValueError, match="held-out game"):      # a second recording of a gold game as a training game
        sampler.select_games(pool + [dict(_added(pool)[0], assigned_role="training")], SEED)
    with pytest.raises(ValueError, match="holdout game"):       # ... or of a holdout game of the development pool
        sampler.select_games(pool + [dict(_added(pool)[0], assigned_role="training",
                                          same_game_as=before["development_holdout"][0])], SEED)
    with pytest.raises(ValueError, match="development game"):   # a held-out recording of a game that is trained on
        sampler.select_games(pool + [dict(_added(pool)[0], same_game_as=before["development_training"][0])], SEED)
    with pytest.raises(ValueError, match="must be one of"):
        sampler.select_games(pool + [dict(_added(pool)[0], assigned_role="core")], SEED)
    with pytest.raises(ValueError, match="not a recording of the draw"):
        sampler.select_games(pool + [dict(_added(pool)[0], same_game_as="no such recording")], SEED)
    # a second recording of a training game may be a training game
    sel = sampler.select_games(pool + [dict(_added(pool)[1], same_game_as=before["development_training"][0])], SEED)
    assert sel["development_training"][-1] == "X1" and tagged["key"] in sel["held_out"]


def test_the_build_draws_nothing_on_an_added_recording_and_keeps_every_manifest():
    pool, detail = sampler.synthetic_pool()
    base = sampler.build(pool, detail, CORE, SETS)
    pool2, detail2 = sampler.synthetic_pool()
    res = sampler.build(pool2 + _added(pool2), detail2, CORE, SETS)
    assert res["manifests"] == base["manifests"], "the same items, with the same codes, in every part of every set"
    used = {it["game"] for parts in res["manifests"].values() for items in parts.values() for it in items if it.get("game")}
    assert not used & {"X0", "X1"}
    assert "X0" in res["selection"]["held_out"] and "X1" in res["selection"]["development_training"]
    assert all(res["selection"]["codes"][k] == c for k, c in base["selection"]["codes"].items())
    split = res["measured"]["split by game"]
    assert split["recordings"] == len(pool) + 2 and split["held_out_recordings"] == base["measured"]["split by game"]["held_out_recordings"] + 1
    assert split["held_out_with_a_gold_item"] == base["measured"]["split by game"]["held_out_with_a_gold_item"]
    assert (split["held_out_added_after_the_draw"], split["development_training_added_after_the_draw"]) == (1, 1)
    summary = sampler.public_summary(res, pool2 + _added(pool2))
    per_code = summary["games"]["per_code"]
    x0, x1 = res["selection"]["codes"]["X0"], res["selection"]["codes"]["X1"]
    assert per_code[x0]["role"] == "frame_rate_tier" and per_code[x0]["added_after_the_draw"] and per_code[x0]["same_game_as"]
    assert per_code[x1]["role"] == "development" and per_code[x1]["development"] == "training"
    assert summary["games"]["held_out"] == len(res["selection"]["held_out"])
    text = json.dumps(summary)
    assert '"X0"' not in text and '"X1"' not in text, "the summary names games by code only"


# ------------------------------------------------------------------------------------------ item 1: the pack
def test_the_pack_carries_the_two_recordings_by_role_and_code():
    gp = CORE["game_pool"]
    dv, ft = ROLES["development"], ROLES["frame_rate_tier"]
    assert gp["pool"]["recordings"]["value"] == 38 == sum(g["recordings"] for g in gp["pool"]["groups"].values())
    assert gp["pool"]["groups"]["added_59_94_fps"]["recordings"] == 2 and gp["pool"]["groups"]["added_59_94_fps"]["fps"] == 59.94
    assert "frame_rate_tier" in CORE["enums"]["game_role"]["values"]
    # the codes of 0.1.1 are where they were
    want = {"core": ["G01", "G02", "G03"], "hold": ["G04"], "extra": ["G05", "G06", "G07"],
            "light": [f"G{i:02d}" for i in range(8, 17)], "source_tier": ["G17"], "interim": [f"G{i}" for i in range(18, 25)]}
    assert all(ROLES[r]["codes"] == c for r, c in want.items())
    assert dv["codes"] == [f"G{i}" for i in range(25, 37)] + ["G38"] and dv["holdout_codes"] == [f"G{i}" for i in range(25, 30)]
    assert (dv["games"], dv["holdout"], dv["training"], dv["added_after_draw"]) == (13, 5, 8, ["G38"])
    assert (ft["games"], ft["codes"], ft["added_after_draw"], ft["same_game_as"]) == (1, ["G37"], ["G37"], "G05")
    assert sum(v["games"] for v in ROLES.values()) == 38
    # the gold role of the held-out recording: held for the 59.94 sets, no label set yet, so no hour is added
    assert ft["label_sets"] == [] and "TD-15" in ft["what"] and "no hour is added" in ft["what"]
    assert not any("G37" in json.dumps(r.get("strata") or {}) or "G38" in json.dumps(r.get("strata") or {}) for r in SETS.values())
    res = gp["selection_rule"]["result"]
    assert (res["recordings_held_out"]["value"], res["games_held_out"]["value"]) == (25, 24)
    assert (res["d19_share_2025_26"]["value"], res["d19_share_2026_27"]["value"]) == (0.667, 0.5)
    assert any(s.startswith("Added after the draw") and "G37" in s and "G38" in s for s in gp["selection_rule"]["steps"])
    # the register is read per layer: the play-by-play split of the product build is another layer
    d19 = gp["split_rules"]["d19"]
    assert "25 recordings of 24 games" in d19 and "per layer" in d19 and "play-by-play" in d19 and "stream E" in d19
    terms = CORE["conventions"]["terms"]
    assert "25 recordings of 24 games" in terms["held-out game"] and "G37" in terms["held-out game"]
    vp = CORE["build"]["video_pool"]
    assert (vp["held_out"], vp["training"], vp["decided"], vp["new_recordings"]["value"]) == (["G37"], ["G38"], "2026-12-11", 2)
    assert "none yet" not in vp["role"] and "38 recordings of 37 games" in CORE["build"]["play_by_play"]["cannot"]
    log = {x["id"]: x for x in CORE["versioning"]["holdout_log"]}
    assert "G37" in log["HL-03"]["what"] and "G05" in log["HL-03"]["what"] and "OQ-GL-22" in log["HL-03"]["status"]


def test_oq_gl_21_is_decided_with_the_owners_words_and_the_rest_stays_open():
    qs = _questions()
    q = qs["OQ-GL-21"]
    assert (q["status"], q["answered"], q["owner_words"], q["to_do"]) == ("answered_to_do", "2026-12-11", "yes to all recommended", "TD-15")
    assert q["opened"] == "2026-12-04" and "59.94" in q["question"] and "G37" in q["applied"] and "G38" in q["applied"]
    todo = {t["id"]: t for t in CORE["to_dos"]["rows"]}
    assert todo["TD-15"]["question"] == "OQ-GL-21" and todo["TD-15"]["who"] == "session" and "G37" in todo["TD-15"]["what"]
    # the questions he was not asked on 11 Dec are still open, each with its recommended answer
    for i in ("OQ-GL-20", "OQ-GL-22", "OQ-GL-23", "OQ-GL-24"):
        assert qs[i]["status"] == "open" and qs[i]["recommended"] and "answered" not in qs[i]
    first = [r["id"] for r in CORE["questions_first"]["rows"]]
    assert "OQ-GL-21" not in first and first[:4] == ["OQ-GL-20", "OQ-GL-22", "OQ-GL-24", "OQ-GL-23"]


def test_no_labelling_hour_is_added_by_the_two_recordings():
    s = B["schedules"]
    assert (s["minimum"]["sets"], s["minimum"]["hours"], s["minimum"]["clock_hours"]) == (16, 54.24, 66.6)
    assert (s["full"]["sets"], s["full"]["hours"], s["full"]["clock_hours"]) == (32, 119.84, 150.1)
    assert s["stage_2"]["hours"] == 5.13 and s["hold_game"]["hours"] == 9.95
    stored = json.loads((RESULT / "budget.json").read_text())
    assert stored["version"] == "0.1.2" and stored["schedules"]["minimum"]["hours"] == 54.24 and stored["schedules"]["full"]["hours"] == 119.84


def test_the_lint_holds_the_added_recordings_and_the_register_to_the_draw():
    assert _lint() == []

    def bad(change):
        core = copy.deepcopy(CORE)
        change(core)
        return _lint(core=core)
    roles = lambda c: c["game_pool"]["roles"]  # noqa: E731
    res = lambda c: c["game_pool"]["selection_rule"]["result"]  # noqa: E731
    # a second recording is held out exactly when its game is
    p = bad(lambda c: roles(c)["frame_rate_tier"].update(same_game_as="G30"))
    assert any("same_game_as: 'G30' is not a held-out game of the draw" in x for x in p)
    # the codes of the draw do not move: an added recording carries one of the last codes
    p = bad(lambda c: roles(c)["development"].update(added_after_draw=["G30"]))
    assert any("must carry the last codes of the pool" in x for x in p)
    p = bad(lambda c: roles(c)["development"].update(holdout_codes=["G25", "G26", "G27", "G28", "G38"]))
    assert any("never a holdout game" in x for x in p)
    # the register counts are those of the draw
    p = bad(lambda c: res(c)["recordings_held_out"].update(value=24))
    assert any("recordings_held_out: 24 is not the 17 coded games plus the 7 interim games plus the 1 recording(s) held out "
               "after the draw" in x for x in p) and any("recordings_held_out: 24 is not the 25 of results" in x for x in p)
    assert any("games_held_out" in x for x in bad(lambda c: res(c)["games_held_out"].update(value=25)))
    assert any("d19_share_2026_27: 0.667 is not the share 0.5" in x for x in bad(lambda c: res(c)["d19_share_2026_27"].update(value=0.667)))
    # the pack of 0.1.1 (12 development games, no held-out 59.94 recording) is not the draw any more
    def old_roles(c):
        del roles(c)["frame_rate_tier"]
        roles(c)["development"].update(games=12, codes=[f"G{i}" for i in range(25, 37)], training=7, added_after_draw=[])
        c["game_pool"]["pool"]["recordings"]["value"] = 36
        del c["game_pool"]["pool"]["groups"]["added_59_94_fps"]
        res(c)["recordings_held_out"]["value"] = 24
    p = bad(old_roles)
    assert any("the games per role are not those of results/gold_test/sampler.json" in x for x in p)
    assert any("build.video_pool: OQ-GL-21 is answered" in x for x in p)
    # a role without the owner's answer, and an answer that the build section does not carry
    def reopen(c):
        q = next(q for q in c["open_questions"] if q["id"] == "OQ-GL-21")
        q.update(status="open")
        c["to_dos"]["rows"] = [t for t in c["to_dos"]["rows"] if t["id"] != "TD-15"]
    assert any("OQ-GL-21 is not answered" in x for x in bad(reopen))
    assert any("build.video_pool" in x for x in bad(lambda c: c["build"]["video_pool"].update(held_out=[])))
    assert any("label_sets" in x for x in bad(lambda c: roles(c)["frame_rate_tier"].update(label_sets=["GS-VIS-99"])))
    # a set that draws from the held-out 59.94 recording must be named in the role: it adds labelling hours
    sets = copy.deepcopy(SETS)
    sets["identity_player_frames"]["strata"]["game"] = {"G01": 0.167, "G02": 0.167, "G03": 0.167, "G37": 0.167, "G06": 0.166, "G07": 0.166}
    assert any("draws from G37" in x and "label_sets" in x for x in _lint(sets=sets))
    # without the sampler's summary the lint says so
    assert any("sampler.json is missing" in x for x in _lint(sampler=None))


# ------------------------------------------------------------------------------- item 2: set_index games (note C2-02)
def _largest_part_games(summary):
    """An independent reading of the rule: per set, the rows that are pieces of one record part are one part; the part
    with the most items (filled, else the target) gives the games: its distinct game codes."""
    parts = {}
    for r in summary["parts"]:
        key = (r["set"], r.get("part_of", r["part"]))
        items = r.get("filled")
        items = r.get("target") or 0 if items is None else items
        n, codes = parts.get(key, (0, frozenset()))
        parts[key] = (n + items, codes | frozenset(r["game_codes"]))
    out = {}
    for (sid, _), (n, codes) in parts.items():
        if sid not in out or (n, len(codes)) > out[sid]:
            out[sid] = (n, len(codes))
    return {sid: g for sid, (_, g) in out.items()}


def test_c2_02_set_index_games_are_the_games_of_the_largest_part():
    assert all("game_codes" in r and r["games"] == len(r["game_codes"]) for r in SUMMARY["parts"])
    want = _largest_part_games(SUMMARY)
    assert {e["id"]: e["games"] for e in IDX.values()} == {e["id"]: want[e["id"]] for e in IDX.values()}
    assert {sid: w["games"] for sid, w in gllib.index_games(SUMMARY).items() if sid in want and sid != "gold_frames"} == \
        {sid: g for sid, g in want.items() if sid != "gold_frames"}
    by_id = {e["id"]: e["games"] for e in IDX.values()}
    # the five defaults the check found, and what the draw says
    assert [by_id[i] for i in ("GS-VIS-05", "GS-STA-02", "GS-STA-06", "GS-STA-07", "GS-TAC-13")] == [4, 3, 7, 6, 3]
    # the widest part is not the largest: single items on 15 or 16 games do not raise the value
    assert (by_id["GS-STA-04"], by_id["GS-VIS-03"], by_id["GS-TAC-01"]) == (3, 3, 3)
    rows = {(r["set"], r["part"]): r for r in SUMMARY["parts"]}
    assert rows[("GS-STA-04", "basket_attacked")]["games"] == 15 and rows[("GS-VIS-03", "kit_labels")]["games"] == 16
    # the jersey windows are drawn in two rows of one record part: three core games and the source-tier replay
    assert rows[("GS-VIS-05", "read_rate_windows_core")]["part_of"] == rows[("GS-VIS-05", "read_rate_windows_source_tier")]["part_of"]
    assert gllib.index_games(SUMMARY)["GS-VIS-05"]["codes"] == ["G01", "G02", "G03", "G17"]
    # the build-rule table reads the value
    table = {r["id"]: r for r in B["build_rule"]}
    assert all(table[e["id"]]["games_in_gold"] == e["games"] for e in IDX.values() if e["tier"] != "no_share")
    assert [i for i, r in table.items() if r.get("verdict") == "a perfect system can be shown"] == ["GS-VIS-11"]
    assert "one, the shot-type set" in CORE["set_index"]["tiers"]["reading"]


def test_c2_02_index_games_on_a_small_summary():
    rows = [{"set": "A", "part": "few_wide", "filled": 30, "game_codes": [f"G{i:02d}" for i in range(1, 16)]},
            {"set": "A", "part": "many_narrow", "filled": 198, "game_codes": ["G01", "G02", "G03"]},
            {"set": "B", "part": "one", "part_of": "p", "filled": 287, "game_codes": ["G01", "G02", "G03"]},
            {"set": "B", "part": "two", "part_of": "p", "filled": 99, "game_codes": ["G17"]},
            {"set": "B", "part": "other", "filled": 300, "game_codes": ["G01"]},
            {"set": "C", "part": "planned", "target": 50, "filled": None, "game_codes": ["G01", "G02"]},
            {"set": "C", "part": "tie", "filled": 50, "game_codes": ["G01", "G02", "G03"]},
            {"set": "D", "part": "old_row", "filled": 5}]
    got = gllib.index_games({"parts": rows})
    assert (got["A"]["games"], got["A"]["part"]) == (3, "many_narrow")
    assert (got["B"]["games"], got["B"]["part"], got["B"]["items"]) == (4, "p", 386)
    assert (got["C"]["games"], got["C"]["part"]) == (3, "tie"), "a tie goes to the part on more games"
    assert got["D"]["games"] is None, "a row without game codes is not counted as zero games"


def test_c2_02_the_lint_recomputes_the_games_of_every_set():
    for key, wrong in (("restarts", 3), ("jersey_numbers", 6), ("decision_reaction_timing", 5), ("game_clock_scorebug", 3)):
        bad = copy.deepcopy(CORE)
        bad["set_index"]["sets"][key]["games"] = wrong
        p = _lint(core=bad)
        assert any(f"index {key}: games {wrong} is not the {IDX[key]['games']} distinct game codes of its largest part" in x for x in p), key
    # a summary of the draw without game codes cannot stand in for the recomputation
    old = copy.deepcopy(SUMMARY)
    for r in old["parts"]:
        r.pop("game_codes", None)
    assert any("gives no game codes for GS-VIS-01" in x for x in _lint(sampler=old))


# ---------------------------------------------------------------- item 3: the break-even share of GS-VIS-04 (note C2-03)
def test_c2_03_the_record_states_the_break_even_share():
    rec = SETS["identity_player_frames"]
    ex = rec["statistic"]["exposure"]
    be = ex["break_even"]
    need = -math.log(0.05) / 0.025                      # minutes that must count: one event per 40 minutes, one-sided 95 %
    kept = 1 - CORE["quality_control"]["params"]["excluded_share_max"]["value"]
    sampled = 6 * 25
    assert be["sampled_clock_min"] == sampled and be["needed_min"] == round(need, 2) == 119.83
    assert be["counted_min"] == round(sampled * ex["main_camera_share"]["value"] * kept, 1) == 121.1
    assert be["margin"] == round(sampled * ex["main_camera_share"]["value"] * kept / need - 1, 3) == 0.011
    exact = need / (sampled * kept)
    assert be["main_camera_share"] == math.ceil(exact * 1000) / 1000 == 0.841 and be["exposure_share"] == round(need / sampled, 4)
    assert ex["main_camera_share"]["value"] > be["main_camera_share"], "the assumed share clears it, by 0.009"
    # just below the stated share the 150 minutes no longer bound the rate under one event per game; at it they do
    assert power.zero_event_upper(sampled * 0.840 * kept) * 40 > 1.0 >= power.zero_event_upper(sampled * 0.841 * kept) * 40
    got = gllib.exposure_break_even(rec, CORE)
    assert got["main_camera_share"] == pytest.approx(exact) and got["margin"] == pytest.approx(0.0108, abs=0.0001)
    assert "0.841" in be["reads"] and "1.1 %" in be["reads"]


def test_c2_03_the_rule_for_a_lower_counted_share():
    rec = SETS["identity_player_frames"]
    rule = rec["statistic"]["exposure"]["if_share_is_lower"]
    assert "first 100 draws" in rule["trigger"] and "0.841" in rule["trigger"] and "re-sized before its first block" in rule["then"]
    assert "119.83" in rule["never"] and "not taken" in rule["not_now"].lower()
    need, kept = -math.log(0.05) / 0.025, 0.95
    work = {w["name"]: w for w in rec["work"]}
    per_minute = sum(work[n]["items"] * work[n]["seconds"]["value"] for n in rule["work_that_grows"]) / 3600 / 25
    assert rule["owner_h_per_added_minute_per_game"] == round(per_minute, 2) == 0.25
    shares = [x["main_camera_share"] for x in rule["examples"]]
    assert shares == sorted(shares, reverse=True) and shares[0] == 0.85 and min(shares) <= 0.7 and 0.841 in shares
    for x in rule["examples"]:
        s = x["main_camera_share"]
        m = max(25, math.ceil(need / (6 * s * kept) - 1e-9))        # the fewest whole minutes per game that hold the need
        assert x["minutes_per_game"] == m, s
        assert x["counted_min"] == pytest.approx(6 * m * s * kept, abs=0.05) and x["counted_min"] >= 119.8
        assert x["added_h"] == pytest.approx((m - 25) * per_minute, abs=0.006)
        assert x["bound_per_game_if_not_resized"] == pytest.approx(-math.log(0.05) / (150 * s * kept) * 40, abs=0.0006)
        assert (x["bound_per_game_if_not_resized"] > 1.0) == (s < 0.841), "below the break-even the kept plan reads above one per game"
        assert gllib.dense_minutes_per_game(rec, CORE, s)["minutes_per_game"] == m
    by = {x["main_camera_share"]: x["minutes_per_game"] for x in rule["examples"]}
    assert (by[0.85], by[0.841], by[0.84], by[0.8], by[0.75], by[0.7]) == (25, 25, 26, 27, 29, 31)
    # the plan itself is not re-sized now: 6 x 25 minutes and the hours of 0.1.1
    part = next(p for p in rec["n"]["parts"] if p["name"] == "dense_truth")
    assert part["basis"]["args"]["round_exposure_to"] == 25 and part["labels"] == 145350 and rec["hours"] == 7.89


def test_c2_03_the_lint_recomputes_the_break_even_and_asks_for_the_rule():
    def bad(change):
        sets = copy.deepcopy(SETS)
        change(sets["identity_player_frames"]["statistic"]["exposure"])
        return _lint(sets=sets)
    assert any("states its break-even main-camera share" in x for x in bad(lambda ex: ex.pop("break_even", None)))
    assert any("states its break-even main-camera share" in x for x in bad(lambda ex: ex.pop("if_share_is_lower", None)))
    assert any("break_even.main_camera_share: 0.8 is not the break-even share 0.8409" in x
               for x in bad(lambda ex: ex["break_even"].update(main_camera_share=0.8)))
    assert any("break_even.main_camera_share: 0.84 " in x for x in bad(lambda ex: ex["break_even"].update(main_camera_share=0.84))), \
        "rounded down, the trigger would let a share pass that does not hold the need"
    assert any("break_even.margin" in x for x in bad(lambda ex: ex["break_even"].update(margin=0.05)))
    assert any("if_share_is_lower: no never" in x for x in bad(lambda ex: ex["if_share_is_lower"].pop("never")))
    assert any("must name the break-even share 0.841" in x
               for x in bad(lambda ex: ex["if_share_is_lower"].update(trigger="A counted share that is too low is the trigger.")))
    assert any("at a share of 0.8 minutes_per_game is 27.000, the record says 26" in x
               for x in bad(lambda ex: ex["if_share_is_lower"]["examples"][3].update(minutes_per_game=26)))
    assert any("one of them below the break-even share" in x
               for x in bad(lambda ex: ex["if_share_is_lower"].update(examples=ex["if_share_is_lower"]["examples"][:2])))
    assert any("owner_h_per_added_minute_per_game" in x
               for x in bad(lambda ex: ex["if_share_is_lower"].update(owner_h_per_added_minute_per_game=0.1)))

    # an assumed share under the break-even is a plan that does not hold its need
    def low(ex):
        ex["main_camera_share"]["value"] = 0.83
    assert any("the assumed main-camera share 0.83 is below the break-even 0.8409" in x for x in bad(low))


# ------------------------------------------------------------------------------------------------------- the pages
def test_the_pages_show_the_roles_the_answer_and_the_break_even():
    plan, sets = PAGES["plan"], PAGES["sets"]
    assert "Version 0.1.2" in plan and "| frame_rate_tier | 1 | G37 |" in plan
    assert "| G37 | frame_rate_tier | no | not measured | added after the draw; a second recording of the game G05 |" in plan
    assert "| G38 | development | no | not measured | added after the draw; training game |" in plan
    assert 'answered yes on 2026-12-11 ("yes to all recommended"), with to-do TD-15' in plan
    assert "He answered OQ-GL-21 on 2026-12-11." in plan and "6 are open" in plan
    assert "| TD-15 | session | OQ-GL-21 |" in plan and "| OQ-GL-21 | The two new 59.94 fps games" not in plan
    for page in (plan, sets):
        assert "**Break-even.**" in page and "main-camera share of 0.841" in page and "**If the counted share is lower.**" in page
    assert "| 0.8 | 27 | 123.1 | 0.51 | 1.051 |" in sets
    assert "| 21 | GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays | 99 % | 6 | 0.06 | 100 | 18 | 62 | not shown |" in plan, \
        "the build-rule table prints the recomputed games"


# ------------------------------------------------------------------------------------------------------- real pool (private)
needs_pool = pytest.mark.skipif(not sampler.private_data_present(), reason="the private game pool is not on this machine")


@needs_pool
def test_real_pool_the_two_added_recordings_and_every_earlier_code():
    pool, _ = sampler.load_private_pool()
    added = [g for g in pool if g.get("assigned_role")]
    assert len(pool) == 38 and len(added) == 2 and {g["assigned_role"] for g in added} == {"frame_rate_tier", "training"}
    n_holdout = ROLES["development"]["holdout"]
    sel = sampler.select_games(pool, SEED, n_holdout=n_holdout)
    before = sampler.select_games([g for g in pool if not g.get("assigned_role")], SEED, n_holdout=n_holdout)
    assert len(before["codes"]) == 36 and all(sel["codes"][k] == c for k, c in before["codes"].items())
    held = next(g for g in added if g["assigned_role"] == "frame_rate_tier")
    train = next(g for g in added if g["assigned_role"] == "training")
    assert (sel["codes"][held["key"]], sel["codes"][train["key"]]) == ("G37", "G38")
    assert sel["codes"][held["same_game_as"]] == ROLES["frame_rate_tier"]["same_game_as"] == "G05"
    assert held["key"] in sel["held_out"] and train["key"] in sel["development_training"] and train["key"] not in sel["held_out"]
    assert len(sel["held_out"]) == 25 and sel["checks"]["games_held_out"] == 24
    assert sel["checks"]["d19_register"]["2025-26"] == dict(before["checks"]["d19_register"]["2025-26"], second_recordings=1)
    assert sel["checks"]["d19_register"]["2026-27"]["share"] == 0.5
    # the private register on this machine, if it was built, classes them the same way
    reg_file = sampler.MANIFEST_DIR / "games.json"
    if reg_file.exists():
        reg = json.loads(reg_file.read_text())
        out = sampler.leak_check(f"a clip of {held['key']} and a clip of {train['key']}", reg)
        assert out["leak"] and out["held_out"] == [{"code": "G37", "role": "frame_rate_tier", "same_game_as": "G05"}]
        assert out["development_training"] == ["G38"]
    # nothing in the repo names them otherwise: no key of an added recording and no team of its game in the pack, the
    # pages, the results or the tests
    import csv
    with sampler.ADDED_FILE.open(newline="") as f:
        rows = list(csv.DictReader(f))
    words = {r["key"] for r in rows} | {team.split()[0] for r in rows for team in r["opponent"].split(" vs ")}
    files = [*(ROOT / "config" / "gold_v1").glob("*.yaml"), *RESULT.glob("*"), *(ROOT / "tests" / "gold").glob("*.py"),
             *(ROOT / "tools" / "specgen" / "gold").glob("*"), *(ROOT / "docs" / "data").glob("gold_v1_*.md")]
    for f in files:
        if f.is_file():
            text = f.read_text(errors="ignore")
            assert not any(w in text for w in words), f.name
