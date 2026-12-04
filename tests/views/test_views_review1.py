"""Review round 1 of the views catalogue (0.1.1, 3 Dec 2026): one group of tests per finding of the three reviewers
(attack VA, evidence VE, trace VT). Every test here fails on 0.1.0, except the rows marked control."""
from __future__ import annotations

import copy
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "views"))

import gen_doc  # noqa: E402
import gen_wireframes as gw  # noqa: E402
import vwlib  # noqa: E402

CORE = vwlib.load_core()
VIEWS = vwlib.load_views()
REFS = vwlib.Refs()
DC = CORE["display_contract"]
SVG = "{http://www.w3.org/2000/svg}"
LIVE, PACKET = "live_game_state_panel", "halftime_packet"
GOLD = vwlib._yaml(ROOT / "config" / "gold_v1" / "core.yaml")
LS_CORE = vwlib._yaml(vwlib.LIVE_STATE_CORE)
LS_BOARD = vwlib._yaml(ROOT / "config" / "live_state" / "fields_scoreboard.yaml")
CHANGES = vwlib.load_yaml_strict(vwlib.CHANGES)
PAGE = (gen_doc.OUT_DIR / gen_doc.PAGE).read_text()


def el(view, key, views=VIEWS):
    return next(e for e in views[view]["elements"] if e["key"] == key)


def lint(view, mutate):
    """The problems of one record after a change made on a copy."""
    views = vwlib.good_copy(VIEWS, view)
    mutate(views[view], lambda key: el(view, key, views))
    return vwlib.validate(CORE, views, require_all=False)


def core_lint(mutate):
    core = copy.deepcopy(CORE)
    mutate(core)
    return vwlib.validate(core, {}, require_all=False)


def caught(problems, needle):
    assert any(needle in p for p in problems), f"expected {needle!r} in {problems[:6]}"


def strings(name):
    return [t.text for t in ET.parse(gw.OUT_DIR / name).getroot().iter(f"{SVG}text")]


def param(view, name):
    return VIEWS[view]["params"][name]


def test_the_pack_is_version_0_1_1_in_every_file():
    assert CORE["version"] == "0.1.1" and CORE["date"] == "2026-12-03"
    for stem in vwlib.VIEW_FILES:
        doc = vwlib.load_yaml_strict(vwlib.PACK_DIR / f"{stem}.yaml")
        assert (doc["version"], doc["date"]) == ("0.1.1", "2026-12-03"), stem
    assert CHANGES["version"] == "0.1.1"


# --------------------------------------------------------------------------------------------------------------------
# VA-01: an unconfirmed clock step at D0 is never drawn solid, and never with an age or an interval the state lacks
def test_va01_the_panel_mirrors_the_relock_limits_of_the_state():
    game_clock = LS_BOARD["fields"]["game_clock_s"]["params"]
    for name in ("clock_relock_after_s", "clock_relock_confirm_after_s", "clock_correction_max_s"):
        assert param(LIVE, name)["value"] == game_clock[name]["value"], name
    caught(lint(LIVE, lambda r, e: r["params"].pop("clock_relock_confirm_after_s")), "a live panel mirrors the live-state limit")


def test_va01_the_clock_tile_and_the_banner_say_what_an_unconfirmed_step_shows():
    clock = el(LIVE, "clock_period")
    for text in (clock["by_grade"]["carried"], clock["by_grade"]["inferred"], clock["by_level"]["D0_full"], clock["number_rule"]["age"]):
        assert "unconfirmed" in text and "interval" in text, text[:80]
    assert "no interval" in clock["by_grade"]["inferred"] and 'neither "ago" nor an interval' in clock["by_grade"]["carried"]
    assert clock["by_level"]["D0_full"] != "Solid."
    banner = el(LIVE, "as_of_banner")["by_grade"]
    assert "clock unconfirmed" in banner["carried"] and "clock unconfirmed" in banner["inferred"]
    g1 = next(a for a in CORE["acceptance"] if a["id"] == "ACC-VW-G1")["threshold"]
    assert "unconfirmed clock step at D0" in g1


def test_va01_the_wireframe_draws_the_unconfirmed_step_without_age_or_interval():
    d1 = strings("live_panel_d1.svg")
    assert "unconfirmed 20 s" in d1 and "unconfirmed 5 s" in d1
    relock, confirm = param(LIVE, "clock_relock_after_s")["value"], param(LIVE, "clock_relock_confirm_after_s")["value"]
    assert f"taken after {gw.n(relock)} s, unconfirmed up to {gw.n(confirm)} s" in d1
    assert d1.count("12 s ago") == 2      # the carried clock of the level and of the strip; the unconfirmed tiles print no "ago"


# --------------------------------------------------------------------------------------------------------------------
# VA-02: the shot clock, the last minute and the running flag follow the limits of the state
def test_va02_the_panel_mirrors_the_shorter_limits():
    want = {"shot_clock_prov_max_s": LS_BOARD["fields"]["shot_clock_s"]["params"]["shot_clock_inferred_max_s"]["value"],
            "shot_clock_greyed_max_s": LS_BOARD["fields"]["shot_clock_s"]["params"]["shot_clock_carried_max_s"]["value"],
            "running_flag_prov_max_s": LS_BOARD["fields"]["game_clock_running"]["params"]["running_flag_inferred_max_s"]["value"],
            "clock_prov_last_minute_max_s": LS_CORE["profiles"]["clock"]["params"]["clock_inferred_max_last_minute_s"]["value"]}
    for name, value in want.items():
        assert param(LIVE, name)["value"] == value and param(LIVE, name)["mirrors"], name
    assert (want["shot_clock_prov_max_s"], want["shot_clock_greyed_max_s"]) == (1.0, 10.0)
    d1 = el(LIVE, "clock_period")["by_level"]["D1_bug_away"]
    assert "The shot clock follows the game clock" not in d1
    for name in want:
        assert name in d1, name


@pytest.mark.parametrize("name", ["shot_clock_prov_max_s", "shot_clock_greyed_max_s", "running_flag_prov_max_s", "clock_prov_last_minute_max_s", "no_whistle_prov_max_s"])
def test_va02_a_panel_that_drops_a_mirrored_limit_is_caught(name):
    caught(lint(LIVE, lambda r, e: r["params"].pop(name)), "a live panel mirrors the live-state limit")


def test_va02_the_d1_wireframe_shows_what_the_state_holds_at_12_s():
    d1 = strings("live_panel_d1.svg")
    assert not any("running?" in s for s in d1), 'a "?" is kept for HOLD'
    assert not any(s.startswith("shot clock 6") for s in d1), "the state has dropped the shot clock after 10 s"
    assert "shot clock – · away 12 s" in d1 and "2nd half · running 12 s ago" in d1
    sc_prov, sc_grey = param(LIVE, "shot_clock_prov_max_s")["value"], param(LIVE, "shot_clock_greyed_max_s")["value"]
    assert any(f"shot clock: prov {gw.n(sc_prov)} s, a dash after {gw.n(sc_grey)} s" in s for s in d1)


def test_va02_the_generator_reads_the_limits_from_the_record():
    p = gw.Pack()
    p.views[LIVE]["params"]["shot_clock_greyed_max_s"]["value"] = 15.0      # then the shot clock is still held at 12 s
    with pytest.raises(AssertionError):
        gw.live_panel(p, "D1_bug_away")


# --------------------------------------------------------------------------------------------------------------------
# VA-03: the words of a record may not describe a grade better than the state gives
UPGRADES = [
    ("carried drawn solid", "clock_period", lambda e: e["by_grade"].update(carried="Solid digits, no badge, no age."), "by_grade.carried names an appearance the grade may not have"),
    ("carried without its mark", "clock_period", lambda e: e["by_grade"].update(carried="The digits as read."), "by_grade.carried carries none of the marks of the grade"),
    ("unknown drawn as digits", "clock_period", lambda e: e["by_grade"].update(unknown="0:00, solid."), "by_grade.unknown names an appearance the grade may not have"),
    ("quarantined shown, with a negation", "clock_period", lambda e: e["by_grade"].update(quarantined="The contradicted reading is shown solid; never a dash, never unknown."), "by_grade.quarantined names an appearance"),
    ("inferred without prov", "score", lambda e: e["by_grade"].update(inferred="Shown like an observed value."), "by_grade.inferred carries none of the marks"),
    ("imputed drawn filled", "mini_court", lambda e: e["by_grade"].update(imputed="A filled marker, est."), "by_grade.imputed names an appearance"),
    ("a replay shown solid", "clock_period", lambda e: e["by_level"].update(D3_replay="The clock seen inside the replay is shown, solid."), "by_level.D3_replay names an appearance"),
    ("an override that shows better", "score", lambda e: e.update(grade_rule={"carried": "Shown solid like observed, no age.", "inferred": "Shown solid, no prov badge."}), "grade_rule.carried names an appearance"),
    ("an override that drops prov", "score", lambda e: e.update(grade_rule={"inferred": "Shown solid, no prov badge."}), "grade_rule.inferred names an appearance"),
]


@pytest.mark.parametrize("name,key,mutate,needle", UPGRADES, ids=[u[0] for u in UPGRADES])
def test_va03_a_record_that_upgrades_a_grade_in_words_is_caught(name, key, mutate, needle):
    caught(lint(LIVE, lambda r, e: mutate(e(key))), needle)


def test_va03_the_word_rules_are_in_the_contract_and_say_their_limit():
    tl = DC["grades"]["text_lint"]
    assert set(tl["by_grade"]) == {"inferred", "carried", "imputed", "unknown", "quarantined"}
    assert "does not understand a sentence" in tl["limit"]
    caught(core_lint(lambda c: c["display_contract"]["grades"]["text_lint"]["by_grade"].pop("carried")), "text_lint.by_grade.carried: needs say_any and never")


# --------------------------------------------------------------------------------------------------------------------
# VA-04: a number keeps the parts of its class
def test_va04_a_part_that_negates_itself_is_refused():
    caught(lint(LIVE, lambda r, e: e("clock_period")["number_rule"].update(age="none")), "negates age")
    caught(lint(PACKET, lambda r, e: e("four_factors")["number_rule"][2].update(interval="not printed", n="none")), "negates interval")
    caught(lint(PACKET, lambda r, e: e("four_factors")["number_rule"][2].update(interval="not printed", n="none")), "negates n")
    caught(lint("possession_explorer", lambda r, e: e("trails_and_arrows")["number_rule"].update(band="printed in the inspector")), "negates band")


def test_va04_numbers_none_cannot_hide_a_metric():
    def hide(r, e):
        e("score")["numbers"] = "none"
        del e("score")["number_rule"]
    problems = lint(LIVE, hide)
    caught(problems, "says numbers: none but reads metrics")
    caught(problems, "shows a number but has no number_rule")


def test_va04_no_record_keeps_a_negated_part():
    neg = DC["numbers"]["part_negations"]
    for key, rec in VIEWS.items():
        for e in rec["elements"]:
            rule = e.get("number_rule")
            for b in (rule if isinstance(rule, list) else [rule] if rule else []):
                spec = DC["numbers"]["classes"][b["class"]]
                for part in spec["must_show"]:
                    assert not any(re.search(rx, str(b[part]).strip(), re.I) for rx in neg["must_show"]), (key, e["key"], part, b[part])
    assert "not printed" not in el(LIVE, "observability")["number_rule"]["age"]
    assert "age" in el(LIVE, "observability")["by_grade"]["carried"]


# --------------------------------------------------------------------------------------------------------------------
# VA-05: nothing on the review screens gives the guess away on a blind item
BLIND_ELEMENTS = [("review_item", k) for k in ("court", "guess_panel", "variant_screen", "variant_identity", "variant_scoreboard", "blind_reshow", "label_history", "inspector",
                                                "adjudication", "look_again", "variant_interval")] + [("review_queue", k) for k in ("queue_list", "label_counts", "inspector")]


@pytest.mark.parametrize("view,key", BLIND_ELEMENTS, ids=[f"{v}.{k}" for v, k in BLIND_ELEMENTS])
def test_va05_an_element_that_can_show_the_guess_states_its_blind_rule(view, key):
    assert el(view, key)["blind_rule"].strip()
    caught(lint(view, lambda r, e: e(key).pop("blind_rule")), "so it states blind_rule")


def test_va05_the_blind_rule_names_what_each_panel_hides():
    assert "both rule results" in el("review_item", "variant_screen")["blind_rule"] and "coverage" in el("review_item", "variant_screen")["blind_rule"]
    assert "roster number" in el("review_item", "variant_identity")["blind_rule"] and "no posterior" in el("review_item", "variant_identity")["blind_rule"]
    assert "no probable name" in el("review_item", "court")["blind_rule"]
    assert "hidden on audit items" not in el("review_queue", "queue_list")["shows"]
    assert "no earlier label" in el("review_queue", "inspector")["blind_rule"]
    b1 = next(a for a in CORE["acceptance"] if a["id"] == "ACC-VW-B1")["threshold"]
    assert "no element of the review item screen or of the queue shows the guess" in b1 and "adjudications" in b1


def test_va05_a_blind_rule_outside_the_review_screens_is_refused():
    caught(lint("coach_quiz", lambda r, e: e("system_answer").update(blind_rule="hidden")), "blind_rule belongs to the views of display_contract.blind.views")


def test_va05_the_review_item_wireframe_is_a_blind_item_and_shows_no_guess():
    s = strings("review_item.svg")
    assert "guess hidden" in s and not any("0.62" in x or "containment," in x for x in s)
    assert sum(x == "hidden until answered" for x in s) >= 4 and not any(x.startswith("ringed") for x in s)


# --------------------------------------------------------------------------------------------------------------------
# VA-06: no probable or unlocked identity on a live view, and no probable label in a tile or a table
def _add(rec, element, tables=()):
    rec["elements"].append(element)
    rec["depends_on"]["tables"] = list(rec["depends_on"]["tables"]) + list(tables)


def test_va06_a_live_table_of_probable_names_is_caught():
    probable = {"key": "probable_names", "kind": "table", "shows": "the probable name of every chain on HOLD", "phase": "P1",
                "inputs": {"tables": ["identity_frames.probable_player_id", "identity_frames.chain_id"]}, "identity_rule": "locked_or_hold",
                "number_rule": {"class": "label", "confidence": "beside", "version": "in the footer", "link": "frames"}, "grade_rule": "contract"}
    problems = lint(LIVE, lambda r, e: _add(r, probable))
    caught(problems, "reads the probable tier (identity_frames.probable_player_id); a live or as_of_known element shows locked or HOLD only")
    caught(problems, "a probable label appears on video, court and overlay layers only")


def test_va06_a_live_tile_of_jersey_votes_is_caught():
    vote = {"key": "jersey_guess", "kind": "tile", "shows": "the jersey number CV voted for each track", "phase": "P1",
            "inputs": {"tables": ["tracks.jersey_number_voted", "tracks.jersey_vote_conf"]},
            "number_rule": {"class": "label", "confidence": "beside", "version": "in the footer", "link": "frames"}, "grade_rule": "contract"}
    problems = lint(LIVE, lambda r, e: _add(r, vote))
    caught(problems, "reads an unlocked jersey vote (tracks.jersey_number_voted)")
    caught(problems, "reads player identity, so identity_rule must be one of")


def test_va06_an_offline_table_may_not_print_a_probable_name_either():
    def add(r, e):
        e("action_list")["inputs"]["tables"].append("identity_frames.probable_player_id")
        r["depends_on"]["tables"].append("identity_frames")
    caught(lint("possession_explorer", add), "in a table; a probable label appears on video, court and overlay layers only")


def test_va06_no_live_element_reads_a_vote_or_a_probable_column():
    prob, vote = re.compile(DC["identity"]["probable_column_pattern"]), re.compile(DC["identity"]["vote_column_pattern"])
    for e in VIEWS[LIVE]["elements"]:
        for c in (e.get("inputs") or {}).get("tables") or []:
            assert not prob.search(c.partition(".")[2]) and not vote.search(c.partition(".")[2]), (e["key"], c)


# --------------------------------------------------------------------------------------------------------------------
# VA-07: the pass values are those the live state writes; a live view reads a live run; the horn is T20
def test_va07_the_pass_list_is_the_domain_of_the_live_state_field():
    assert REFS.passes() == ["blind", "anchored", "pbp_only"] == DC["as_of"]["passes"]
    caught(core_lint(lambda c: c["display_contract"]["as_of"]["passes"].append("live")), "differ from the pass values the live state writes")
    caught(lint(PACKET, lambda r, e: r["as_of"].update({"pass": ["live"]})), "as_of.pass ['live'] must be among")
    for key, rec in VIEWS.items():
        assert "live" not in rec["as_of"].get("pass", []), key


def test_va07_the_half_time_packet_reads_a_live_run_and_counts_from_the_horn():
    rec = VIEWS[PACKET]
    assert rec["as_of"]["pass"] == ["blind", "anchored"]
    assert "never reads a post run" in rec["notes"] and "never reads the anchored pass" not in rec["notes"]
    assert "run_records.mode" in el(PACKET, "as_of_banner")["inputs"]["tables"] and "run_records.mode" in el(LIVE, "as_of_banner")["inputs"]["tables"]
    trigger = CORE["refresh_classes"]["half_time"]["trigger"]
    assert "T20" in trigger and "T21" not in trigger
    assert vwlib._yaml(vwlib.STATE_MACHINE)["transitions"]["T20"]
    assert "never read" in DC["as_of"]["live_run_rule"]
    assert next(q for q in CORE["open_questions"] if q["id"] == "OQ-VW-42")["status"].startswith("open")


# --------------------------------------------------------------------------------------------------------------------
# VA-08: after a whistle of unknown cause the count is carried, and the inferred claim ends
def test_va08_the_foul_tracker_follows_the_counter_profile():
    assert param(LIVE, "no_whistle_prov_max_s")["value"] == LS_CORE["profiles"]["counter"]["params"]["no_whistle_inferred_max_s"]["value"] == 30.0
    fouls, timeouts = el(LIVE, "foul_tracker"), el(LIVE, "timeouts_left")
    assert 'marks team fouls "prov"' not in fouls["by_level"]["D2_off_main"] and "greys team fouls" in fouls["by_level"]["D2_off_main"]
    for tile in (fouls, timeouts):
        assert "no_whistle_prov_max_s" in tile["by_grade"]["inferred"] and "no_whistle_prov_max_s" in tile["by_grade"]["carried"], tile["key"]
    assert "Three causes" in fouls["by_grade"]["carried"]


# --------------------------------------------------------------------------------------------------------------------
# VA-09: the appearance checks of a live panel do not hang on an optional key
def test_va09_a_live_panel_without_the_flag_and_without_its_tables_is_caught():
    def strip(r, e):
        r.pop("covers_all_live_state")
        r.pop("not_shown")
        for x in r["elements"]:
            x.pop("by_grade", None)
            x.pop("by_level", None)
    problems = lint(LIVE, strip)
    caught(problems, "a live_panel record states covers_all_live_state: true")
    caught(problems, "element clock_period: by_level must say what the tile shows at each of")
    caught(problems, "element score: by_grade must say what the tile shows at each of")
    assert sum("by_grade must say" in p for p in problems) >= 10


def test_va09_the_coverage_check_runs_without_the_flag():
    def drop(r, e):
        r.pop("covers_all_live_state")
        e("score")["inputs"]["live_state"].remove("ties")
    caught(lint(LIVE, drop), "live-state field ties is in no element and not in not_shown")


@pytest.mark.parametrize("view,key", [("coach_quiz", "system_answer"), ("monitoring_board", "latency_trend"), ("game_processing_report", "latency"),
                                      ("win_probability_chart", "half_and_windows"), (PACKET, "runs")])
def test_va09_an_as_known_element_that_reads_a_moving_field_states_every_grade_and_level(view, key):
    e0 = el(view, key)
    assert list(e0["by_grade"]) == REFS.grades() and list(e0["by_level"]) == REFS.levels()
    caught(lint(view, lambda r, e: e(key).pop("by_grade")), "by_grade must say what the tile shows at each of")
    caught(lint(view, lambda r, e: e(key)["by_level"].pop("D4_break")), "by_level must say what the tile shows at each of")


def test_va09_control_a_frozen_card_that_reads_fixed_fields_needs_no_grade_table():
    assert DC["degraded"]["live_like"]["static_profiles"] == ["fixed"]
    context = el("pregame_card", "context")
    assert {REFS.ls_index()[f]["profile"] for f in context["inputs"]["live_state"]} == {"fixed"} and "by_grade" not in context
    caught(core_lint(lambda c: c["display_contract"]["degraded"]["live_like"].update(static_profiles=["frozen"])), "live_like.static_profiles")


# --------------------------------------------------------------------------------------------------------------------
# VA-10: an as-known element shows no row that was built with later data
def test_va10_a_rating_that_is_not_point_in_time_is_refused_on_an_as_known_element():
    for view, key in (("pregame_card", "ratings"), ("opponent_scouting_packet", "opponent_normal")):
        assert el(view, key)["pit_rule"] == "refuse", (view, key)
        caught(lint(view, lambda r, e: e(key).update(pit_rule="mark")), "an as_of_known element shows no row that is not point-in-time: pit_rule must be refuse")
        caught(lint(view, lambda r, e: e(key).pop("pit_rule")), "reads a point-in-time flag, so pit_rule must be one of")
    source = el("pregame_card", "ratings")["number_rule"]["source"]
    assert "is not shown" in source and "is marked" not in source
    assert "refuses it" in DC["as_of"]["rules"]["point_in_time"]
    caught(lint("pregame_card", lambda r, e: e("context").update(pit_rule="refuse")), "pit_rule without a point-in-time flag")


# --------------------------------------------------------------------------------------------------------------------
# VA-11: an element never reads another as-of than its view says, unless the view is mixed
def test_va11_an_event_time_element_in_an_as_known_view_is_caught():
    def mix(r, e):
        e("four_factors")["as_of"] = "as_of_event"
        e("score_block")["as_of"] = "as_of_event"
    problems = lint(PACKET, mix)
    caught(problems, "element four_factors: reads as_of_event in a view that is as_of_known; mark the view mixed")
    caught(problems, "element score_block: reads as_of_event in a view that is as_of_known")


def test_va11_the_processing_report_is_marked_mixed():
    rec = VIEWS["game_processing_report"]
    assert rec["as_of"]["view"] == "mixed" and el("game_processing_report", "latency")["as_of"] == "as_of_known"
    for e in rec["elements"]:
        if e["kind"] != "control":
            assert e.get("as_of") in vwlib.AS_OF, e["key"]
    caught(lint("game_processing_report", lambda r, e: r["as_of"].update(view="as_of_event")), "element latency: reads as_of_known in a view that is as_of_event")


# --------------------------------------------------------------------------------------------------------------------
# VA-12: an owner-only column stays with the owner; an aggregate view holds no player column and no clip export
@pytest.mark.parametrize("view,note,line", [("player_card", "owner_note", "availability_line"), ("pregame_card", "owner_notes", "availability")])
def test_va12_the_private_note_has_its_own_owner_only_element(view, note, line):
    assert el(view, note)["audience"] == ["owner"] and "msu_staff" in VIEWS[view]["audience"]
    assert "availability.is_private_note" not in el(view, line)["inputs"]["tables"]
    exports = [i for i in VIEWS[view]["interactions"] if i["action"] == "export" and i["at"] == "view"]
    assert exports and all(note in i["excludes"] for i in exports)
    caught(lint(view, lambda r, e: e(note).pop("audience")), "reads an owner-only column, so the element states audience ['owner']")
    caught(lint(view, lambda r, e: [i.pop("excludes") for i in r["interactions"] if i["action"] == "export"]), f"excludes must name ['{note}']")
    caught(lint(view, lambda r, e: e(line)["inputs"]["tables"].append("availability.is_private_note")), "reads an owner-only column")
    caught(lint(view, lambda r, e: r["interactions"].append({"action": "export", "at": note, "target": "the note", "produces": "page"})), "has a narrower audience than its view and is not exported")


def test_va12_an_aggregate_view_with_player_rows_or_a_clip_export_is_caught():
    def add(r, e):
        r["elements"].append({"key": "player_rows", "kind": "table", "shows": "value credit per player", "inputs": {"tables": ["value_credits.player_id", "value_credits.value_delta_xpts"]},
                              "identity_rule": "locked_or_hold", "number_rule": {"class": "descriptive", "n": "rows", "descriptive_mark": "descriptive", "link": "rows"}, "grade_rule": "contract"})
        r["elements"].append({"key": "clips", "kind": "control", "component": "clip_export", "shows": "clip references", "inputs": {}})
        r["depends_on"]["tables"] = list(r["depends_on"]["tables"]) + ["value_credits", "clip_index", "video_files"]
        r["depends_on"]["baselines"] = sorted(set(r["depends_on"]["baselines"]) | {"identity_pack"})
    assert VIEWS["calibration_report"]["privacy"] == "shareable_aggregate"
    problems = lint("calibration_report", add)
    caught(problems, "reads the player column value_credits.player_id in a view of privacy class shareable_aggregate")
    caught(problems, "a view of privacy class shareable_aggregate cannot export a clip reference")


def test_va12_the_privacy_audit_also_looks_as_a_staff_reader():
    p1 = next(a for a in CORE["acceptance"] if a["id"] == "ACC-VW-P1")["threshold"]
    assert "rendered and exported as a staff reader" in p1 and "ACC-VW-P1" in CORE["conventions"]["staff_status"]
    assert "0 rows flagged owner-only" in p1 and "FU-VW-22" in DC["privacy"]["owner_only_columns"]["row_rule"]
    assert any(f["id"] == "FU-VW-22" and "data-platform" in f["owner"] for f in CORE["follow_ups"])
    for qid in ("OQ-VW-26", "OQ-VW-39"):
        assert next(q for q in CORE["open_questions"] if q["id"] == qid)["status"].startswith("closed")


# --------------------------------------------------------------------------------------------------------------------
# VA-13: a wireframe draws the parts its record promises, and counters move between D0 and D1
def test_va13_every_possession_row_and_every_action_row_carries_its_band():
    s = strings("possession_explorer.svg")
    values = [x for x in s if re.fullmatch(r"[01]\.\d\d", x)]
    assert sum(bool(re.fullmatch(r"±0\.\d\d", x)) for x in s) == 9 and "band" in s            # nine possessions, one band each
    assert sum(bool(re.fullmatch(r"-?0\.\d\d to 0\.\d\d", x)) for x in s) == 5 and "band of the change" in s
    assert len(values) >= 9 and not any("band and version in the inspector" in x or "band in row" in x for x in s)
    assert any(re.search(r"\+0\.08 \(0\.02 to 0\.14\)", x) for x in s)                         # the pass arrow, as its number rule says


def test_va13_every_spot_of_the_player_card_carries_rate_count_and_interval():
    nodes = [t for t in ET.parse(gw.OUT_DIR / "player_card.svg").getroot().iter(f"{SVG}text") if t.get("text-anchor") == "middle"]      # the labels under the spot markers
    s = [t.text for t in nodes]
    rates = [x for x in s if re.fullmatch(r"\d\d %", x)]
    assert len(rates) == 7
    assert sum(bool(re.fullmatch(r"\d+/\d+", x)) for x in s) == len(rates) + 1                 # makes/attempts at every spot, also the one with too few
    assert sum(bool(re.fullmatch(r"\d\d to \d\d", x)) for x in s) == len(rates)
    assert s.count("too few") == 1


def test_va13_counters_move_on_between_d0_and_d1():
    d0, d1 = strings("live_panel_d0.svg"), strings("live_panel_d1.svg")
    assert any("HOLD 6 s" in x and "stint 3:10" in x for x in d0) and any("HOLD 18 s" in x and "stint 3:22" in x for x in d1)
    assert any("4 s since control" in x for x in d0) and any("16 s since control" in x for x in d1)
    assert "3:10" in d0 and "3:22" in d1 and "3:10" not in d1


# --------------------------------------------------------------------------------------------------------------------
# VA-14: an uncertain cell is not painted as a measured zero
def test_va14_a_cell_whose_band_crosses_zero_keeps_its_stored_value():
    band = next(b for b in el("heat_maps", "value_map")["number_rule"] if b["class"] == "model")["band"]
    assert "drawn in the mid stop" not in band and "filled with the stored value" in band and "hatch" in band
    assert any("An uncertain value is not zero either" in d for d in VIEWS["heat_maps"]["definitions"])


# --------------------------------------------------------------------------------------------------------------------
# VE-01: an element is not earlier than the data tier of its metrics and the phase of its tracking tables
def test_ve01_phase_order_knows_the_two_parallel_tracks():
    rank = CORE["conventions"]["phase_rank"]
    assert vwlib.phase_ok("P0p", "P0p", rank) and vwlib.phase_ok("P3", "P0m", rank) and vwlib.phase_ok("P0", "P0", rank)
    assert not vwlib.phase_ok("P0", "P0p", rank) and not vwlib.phase_ok("P0p", "P0m", rank) and not vwlib.phase_ok("P0p", "P1", rank)


def test_ve01_no_element_is_earlier_than_its_inputs():
    conv = CORE["conventions"]
    tiers, rank = REFS.metric_tiers(), conv["phase_rank"]
    for key, rec in VIEWS.items():
        for e in rec["elements"]:
            phase, later = e.get("phase") or rec["phase"], e.get("later") or {}
            for m in (e.get("inputs") or {}).get("metrics") or []:
                assert vwlib.phase_ok(later.get(tiers[m], phase), conv["tier_phases"][tiers[m]], rank), (key, e["key"], m, tiers[m])


PHASE_CASES = [
    ("a tracking table in a P0p view", "passing_network", lambda r, e: e("pair_table").pop("later"), "is earlier than P1, the phase of the tracking_broadcast metric"),
    ("a play-by-play metric in a P0 view", "player_card", lambda r, e: e("spot_shooting_map").pop("phase"), "is earlier than P0p, the phase of the pbp metric"),
    ("a market metric in a P0 view", "pregame_card", lambda r, e: e("context").pop("later"), "is earlier than P0m, the phase of the market metric"),
    ("a tracking table on the live panel", LIVE, lambda r, e: e("mini_court").pop("phase"), "is earlier than P1, the phase of the table"),
    ("later that is not later", "passing_network", lambda r, e: e("pair_table").update(later={"tracking_broadcast": "P0p"}), "which is not later than the phase P0p of the element"),
    ("later of an unknown tier", "passing_network", lambda r, e: e("pair_table").update(later={"guesswork": "P3"}), "later must map a registry tier or a phased table"),
]


@pytest.mark.parametrize("name,view,mutate,needle", PHASE_CASES, ids=[c[0] for c in PHASE_CASES])
def test_ve01_an_element_earlier_than_its_inputs_is_caught(name, view, mutate, needle):
    caught(lint(view, mutate), needle)


def test_ve01_the_phase_table_of_the_page_lists_the_late_inputs():
    section = PAGE[PAGE.index("## 10. What each project phase"):PAGE.index("## 11.")]
    row = next(line for line in section.splitlines() if line.startswith("| P5 "))
    assert "VW-REV-05 `pair_table` (tracking broadcast inputs)" in row and "VW-CARD-01 `tendencies` (tracking broadcast inputs)" in row
    assert "VW-LIVE-01 `mini_court`" in next(line for line in section.splitlines() if line.startswith("| P1 "))
    r1 = next(a for a in CORE["acceptance"] if a["id"] == "ACC-VW-R1")["threshold"]
    assert "names under later shows a dash" in r1


# --------------------------------------------------------------------------------------------------------------------
# VE-02: no protective equipment on the appearance card
def test_ve02_the_appearance_card_reads_no_protective_equipment():
    card = el("review_item", "appearance_card")
    cue = re.compile(DC["identity"]["banned_cue_column_pattern"])
    assert not any(cue.search(c.partition(".")[2]) for c in card["inputs"]["tables"])
    assert "no protective equipment" in card["shows"]
    for col in ("sleeves", "leg_sleeves", "tape"):
        caught(lint("review_item", lambda r, e: e("appearance_card")["inputs"]["tables"].append(f"appearance_cards.{col}")), "protective equipment is not an identity cue")
    s = " ".join(strings("review_item.svg"))
    assert "tape" not in s and "sleeve" not in s and "headband" in s
    assert "protective_equipment" in vwlib._yaml(vwlib.IDENTITY_PACK)["forbidden_cues"]


# --------------------------------------------------------------------------------------------------------------------
# VE-03: a column that a change set renames or drops is not read under its old name
@pytest.mark.parametrize("old,view,key", [("possessions.pre_win_prob", LIVE, "wp_leverage_strip"), ("state_second.margin", "win_probability_chart", "wp_curve"),
                                          ("state_frame.players_on_floor", LIVE, "flag_feed")])
def test_ve03_an_old_column_name_is_caught(old, view, key):
    assert old in REFS.renamed()
    caught(lint(view, lambda r, e: e(key)["inputs"]["tables"].append(old)), f"column {old!r} is renamed or dropped by schema/platform_changes.yaml")


def test_ve03_no_view_reads_a_renamed_column_and_the_curve_says_whose_probability_it_is():
    renamed = REFS.renamed()
    for key, rec in VIEWS.items():
        for e in rec["elements"]:
            for c in (e.get("inputs") or {}).get("tables") or []:
                assert c not in renamed, (key, e["key"], c)
    curve = el("win_probability_chart", "wp_curve")
    assert "possessions.pre_win_prob_off" in curve["inputs"]["tables"] and "state_second.margin_home" in curve["inputs"]["tables"]
    assert "1 minus the value on an away possession" in curve["shows"]


# --------------------------------------------------------------------------------------------------------------------
# VE-04: the live panel names the classes that redraw its clocks and ages
def test_ve04_the_live_panel_ticks():
    rf = VIEWS[LIVE]["refresh"]
    assert rf == {"class": "on_event", "also": ["per_second", "per_tenth"]}
    assert CORE["refresh_classes"]["per_tenth"]["budget_s"]["value"] == LS_BOARD["fields"]["game_clock_s"]["params"]["clock_tenths_step_s"]["value"]
    caught(lint(LIVE, lambda r, e: r.update(refresh={"class": "on_event"})), "a live panel shows a running clock and ages, so refresh names a ticking class")
    caught(lint(LIVE, lambda r, e: r["refresh"].update(also=["hourly"])), "refresh.also must be a list of other refresh classes")
    caught(lint(LIVE, lambda r, e: r["refresh"].update(every_s=1)), "refresh has the unknown key 'every_s'")
    assert "`per_second`, budget 1 s" in PAGE[PAGE.index("### VW-LIVE-01"):PAGE.index("### VW-LIVE-01") + 3000]


# --------------------------------------------------------------------------------------------------------------------
# VE-05: a budget is a trigger-to-view time; a lead time is a param
def test_ve05_lead_times_are_params_and_the_telestrator_is_drawn_on_request():
    pre = CORE["refresh_classes"]["pre_game"]
    assert pre["budget_s"]["value"] == 300.0 and pre["params"]["snapshot_lead_s"]["value"] == 900.0 and pre["params"]["packet_ready_before_tip_s"]["value"] == 86400.0
    assert "A lead time before tip is not a budget" in CORE["refresh_classes"]["budget_meaning"]
    assert VIEWS["opponent_scouting_packet"]["refresh"] == {"class": "pre_game"}
    tele = VIEWS["telestrator_freeze_frame"]
    assert tele["refresh"]["class"] == "on_select" and tele["min_width_px"] == DC["visual_standard"]["params"]["workspace_min_width_px"]["value"]
    caught(lint("telestrator_freeze_frame", lambda r, e: r.update(min_width_px=375)), "is below the 1280 px of a workspace view")


# --------------------------------------------------------------------------------------------------------------------
# VE-06: undo restores a state version; a label is withdrawn by a new row
def test_ve06_a_label_is_withdrawn_not_undone():
    actions = CORE["interaction_grammar"]["actions"]
    assert "append-only" in actions["withdraw_label"]["result"] and "state version" in actions["undo"]["result"]
    used = [i["action"] for i in VIEWS["review_item"]["interactions"]]
    assert "withdraw_label" in used and "undo" not in used
    e1 = next(a for a in CORE["acceptance"] if a["id"] == "ACC-VW-E1")
    assert "A stored label is outside this test" in e1["scope"] and "still stored unchanged" in e1["threshold"]
    assert len(actions) == 20


# --------------------------------------------------------------------------------------------------------------------
# VE-07 and VT-08: the clip windows are those of the labelling plan, the transition and the turnover window included
def test_ve07_every_review_window_of_the_plan_is_a_mirrored_param():
    windows = {k: v for k, v in GOLD["protocol"]["review_windows"].items() if isinstance(v, dict) and ("before_s" in v or "from" in v)}
    assert set(windows) == {"shot", "ball_screen", "foul", "turnover", "transition", "default"}
    params = VIEWS["review_item"]["params"]
    for name, w in windows.items():
        for side, value in w.items():
            if side == "note":
                continue
            p = params[f"window_{name}_{side}"]
            assert p["value"] == value and p["mirrors"] == f"config/gold_v1/core.yaml:protocol.review_windows.{name}.{side}", (name, side)
    assert (params["window_turnover_before_s"]["value"], params["window_turnover_after_s"]["value"]) == (3.0, 2.0)
    assert (params["window_transition_from"]["value"], params["window_transition_to"]["value"]) == ("secure catch", "first shot")
    caught(lint("review_item", lambda r, e: r["params"]["window_turnover_after_s"].update(value=3.0)), "differs from config/gold_v1/core.yaml")


# --------------------------------------------------------------------------------------------------------------------
# VE-08: the stops of both scales are contrast-checked on the chart surface
def test_ve08_scale_stops_are_in_the_palette_table_and_the_lint():
    rows = [r for r in vwlib.palette_table(CORE) if r[0] in ("sequential", "diverging") and r[3] == "dark"]
    vs = DC["visual_standard"]
    assert len(rows) == len(vs["sequential"]["stops"]) + len(vs["diverging"]["stops"])
    chart = vwlib.tokens(CORE, "dark")["bg.chart"]
    for scale in ("sequential", "diverging"):
        got = [round(vwlib.contrast(h, chart), 2) for h in vs[scale]["stops"]]
        assert got == vs[scale]["ratio_on_chart"], scale
        assert min(got) < 3.0 and vs[scale]["outline"] == "mark.cell_edge"
    assert vwlib.contrast(vwlib.tokens(CORE, "dark")["mark.cell_edge"], chart) >= 3.0
    caught(core_lint(lambda c: c["display_contract"]["visual_standard"]["diverging"]["ratio_on_chart"].__setitem__(6, 3.5)), "visual_standard.diverging: ratio_on_chart")
    caught(core_lint(lambda c: c["display_contract"]["visual_standard"]["sequential"].pop("outline")), "so outline must name a mark token that is a checked graphic pair")
    assert "every stop of the sequential and the diverging scale" in next(a for a in CORE["acceptance"] if a["id"] == "ACC-VW-3")["scope"]


@pytest.mark.parametrize("name", sorted(gw.WIREFRAMES))
def test_ve08_a_mark_filled_from_a_scale_is_outlined(name):
    vs = DC["visual_standard"]
    stops = {h.upper() for h in vs["sequential"]["stops"] + vs["diverging"]["stops"]}
    edge = vwlib.tokens(CORE, "dark")["mark.cell_edge"].upper()
    for node in ET.parse(gw.OUT_DIR / name).getroot().iter():
        if (node.get("fill") or "").upper() in stops:
            assert (node.get("stroke") or "").upper() == edge, f"{name}: a {node.tag.split('}')[1]} filled {node.get('fill')} has no cell edge"


# --------------------------------------------------------------------------------------------------------------------
# VE-09: a budget that is a sum of two values of another pack is checked as a sum
def test_ve09_the_on_event_budget_mirrors_the_sum_of_two_live_state_values():
    b = CORE["refresh_classes"]["on_event"]["budget_s"]
    e2e = LS_CORE["latency_budget"]["end_to_end"]
    assert isinstance(b["mirrors"], list) and len(b["mirrors"]) == 2
    assert b["value"] == round(e2e["frame_to_state_p95_s"]["value"] + e2e["state_to_view_s"]["value"], 9)
    caught(core_lint(lambda c: c["refresh_classes"]["on_event"]["budget_s"].update(value=0.4)), "refresh_classes.on_event.budget_s: value 0.4 differs from")
    for where, obj in [("core", CORE)] + list(VIEWS.items()):
        for path, p in vwlib.iter_params(obj):
            assert not (str(p.get("evidence", "")).startswith("config:") and "mirrors" not in p), f"{where} {path}: a config value that is typed by hand"


# --------------------------------------------------------------------------------------------------------------------
# VE-10: three acceptance rows get a machine pass mark
@pytest.mark.parametrize("text,what", [("Riverton 68-61", "the word 'Riverton'"), ("Riverton 68-61", "the number pair '68-61'"), ("#23 at the elbow", "the jersey number #23"),
                                       ("Coach Smith calls time", "the word 'Smith'")])
def test_ve10_a_text_outside_the_fixture_is_refused(text, what):
    assert what in gw.fixture_problems(text, DC["visual_standard"]["wireframe_fixture"])


def test_ve10_the_generator_stops_on_a_text_outside_the_fixture():
    p = gw.Pack()
    c = gw.Canvas(p, "player_card", 375, 100)
    c.text(10, 20, "Home 61, Away 58 · VW-LIVE-01 · K06", 360)      # control: fixture words and ids pass
    with pytest.raises(gw.Overflow):
        c.text(10, 40, "Riverton leads", 300)
    with pytest.raises(SystemExit):
        p.num("home", 23)


@pytest.mark.parametrize("name", sorted(gw.WIREFRAMES))
def test_ve10_every_wireframe_text_comes_from_the_fixture(name):
    fx = DC["visual_standard"]["wireframe_fixture"]
    for t in ET.parse(gw.OUT_DIR / name).getroot().iter(f"{SVG}text"):
        if t.get("class") != "key":
            assert gw.fixture_problems(t.text, fx) == [], t.text


def test_ve10_the_three_rows_say_how_they_are_measured():
    acc = {a["id"]: a for a in CORE["acceptance"]}
    assert "within 1 frame of that key frame" in acc["ACC-VW-N1"]["threshold"]
    assert "touch_target_px" in acc["ACC-VW-S1"]["threshold"] and "does not scroll sideways" in acc["ACC-VW-S1"]["threshold"]
    assert "wireframe_fixture" in acc["ACC-VW-S2"]["threshold"]
    caught(core_lint(lambda c: c["display_contract"]["visual_standard"]["wireframe_fixture"].update(teams=["Home", "Riverton"])), "the teams of a wireframe are Home and Away")


# --------------------------------------------------------------------------------------------------------------------
# VT-01: the guess is shown only where the pre-label policy of the labelling plan opens it
def test_vt01_the_review_item_follows_the_pre_label_policy():
    policy = GOLD["protocol"]["pre_label_policy"]
    assert DC["blind"]["policy"] == "config/gold_v1/core.yaml:protocol.pre_label_policy"
    assert param("review_item", "prelabel_min_accuracy")["value"] == policy["params"]["prelabel_min_accuracy"]["value"]
    text = " ".join(VIEWS["review_item"]["definitions"])
    assert "prefilled on a normal item" not in text and "the guess is shown only on an open item" in text
    assert "On an open item" in el("review_item", "guess_panel")["shows"]
    assert "85" not in DC["blind"]["blind_item"], "the confidence floor is read from the plan, not copied"
    caught(core_lint(lambda c: c["display_contract"]["blind"].update(policy="config/gold_v1/core.yaml:protocol.no_such_policy")), "does not resolve to the pre-label policy")
    q9 = next(q for q in CORE["open_questions"] if q["id"] == "OQ-VW-9")
    assert q9["status"].startswith("closed") and q9["recommended"].startswith("No.")
    assert any(f["id"] == "FU-VW-15" and "R-HR-02" in f["where"] for f in CORE["follow_ups"])
    assert strings("review_item.svg")[1].startswith("a screen item, blind")


# --------------------------------------------------------------------------------------------------------------------
# VT-02: a HOLD says whether its candidate list is open or closed
@pytest.mark.parametrize("key", ["lineup_identity", "mini_court", "flag_feed"])
def test_vt02_a_live_element_that_shows_hold_reads_the_open_flag(key):
    hold = DC["identity"]["hold_columns"]
    assert hold == ["identity_frames.candidates_open", "identity_frames.candidate_kind"]
    assert set(hold) <= set(el(LIVE, key)["inputs"]["tables"])
    caught(lint(LIVE, lambda r, e: e(key)["inputs"]["tables"].remove("identity_frames.candidates_open")), "shows HOLD candidates, so it reads")


def test_vt02_open_closed_and_no_list_are_drawn_apart():
    unknown = el(LIVE, "lineup_identity")["by_grade"]["unknown"]
    assert '"one of"' in unknown and '"these or another"' in unknown and "class_unknown" in unknown
    assert "these or another" in DC["identity"]["hold_display"]
    assert any("? one of #2, #15" in s for s in strings("live_panel_d0.svg"))
    assert any(f["id"] == "FU-VW-14" for f in CORE["follow_ups"])


# --------------------------------------------------------------------------------------------------------------------
# VT-03: adjudication, look again and the re-show floor of the labelling plan have a screen
def test_vt03_the_re_show_rule_is_the_one_of_the_plan():
    reshow = GOLD["quality_control"]["reshow"]
    for view in ("review_item", "labeller_agreement_report"):
        p = VIEWS[view]["params"]
        assert (p["reshow_share"]["value"], p["reshow_min_items"]["value"], p["reshow_min_gap_days"]["value"]) == \
            (reshow["share"]["value"], reshow["min_items"]["value"], reshow["min_gap_days"]["value"]) == (0.05, 60, 7), view
        assert all("quality_control.reshow" in p[k]["mirrors"] for k in ("reshow_share", "reshow_min_items", "reshow_min_gap_days"))


def test_vt03_adjudication_and_look_again_are_elements_of_the_review_item():
    adj, again = el("review_item", "adjudication"), el("review_item", "look_again")
    assert "unmarked and in random order" in adj["shows"] and "rule of the labelling guide" in adj["shows"]
    assert "after the answer of the owner is stored" in again["shows"]
    text = " ".join(VIEWS["labeller_agreement_report"]["definitions"])
    assert "adjudication" in text and "look again" in text
    assert "waits for its adjudication is listed by label type and item only" in el("labeller_agreement_report", "disagreement_list")["shows"]
    cols = {c["column"] for c in CHANGES["column_additions"]["review_queue"]} | {c["column"] for c in CHANGES["column_additions"]["review_labels"]}
    assert {"item_kind", "adjudication_order"} <= cols


# --------------------------------------------------------------------------------------------------------------------
# VT-04: the agreement lines are those of the labelling plan
def test_vt04_the_agreement_report_uses_the_lines_of_the_plan():
    ag = GOLD["quality_control"]["agreement"]["params"]
    p = VIEWS["labeller_agreement_report"]["params"]
    assert "kappa_min" not in p and "shared_sample_min" not in p
    for name in ("kappa_min_gate", "kappa_min_class", "shared_items_min", "time_tolerance_frames", "point_agreement_max_m"):
        assert p[name]["value"] == ag[name]["value"] and name in p[name]["mirrors"], name
    assert (p["kappa_min_gate"]["value"], p["kappa_min_class"]["value"], p["shared_items_min"]["value"]) == (0.8, 0.75, 100)
    matrix = el("labeller_agreement_report", "agreement_matrix")
    assert matrix["number_rule"][0]["min_n"] == p["shared_items_min"]["value"]
    assert "the gate line" in matrix["shows"] and "median distance for a point label" in matrix["shows"]
    caught(lint("labeller_agreement_report", lambda r, e: r["params"]["kappa_min_gate"].update(value=0.75)), "differs from config/gold_v1/core.yaml")


# --------------------------------------------------------------------------------------------------------------------
# VT-05: every label unit of the plan has a screen, or is named as drawn in the outside tool
def test_vt05_every_label_unit_of_the_plan_is_mapped():
    lu = DC["blind"]["label_units"]
    plan = REFS.label_units()
    assert set(lu["screens"]) | set(lu["outside"]) == set(plan)
    assert {u for u, tool in plan.items() if tool == "review_tool"} == set(lu["screens"]) and set(lu["outside"]) == {"box", "player-frame", "track", "point"}
    assert lu["screens"]["instant"] == "review_item.variant_instant" and lu["screens"]["interval"] == "review_item.variant_interval"
    assert el("review_item", "variant_instant") and el("review_item", "variant_interval")
    assert "label-row fields" in CORE["out_of_scope"]["external_labelling_tool"]
    caught(core_lint(lambda c: c["display_contract"]["blind"]["label_units"]["outside"].pop("point")), "differ from the label units of the labelling plan")
    caught(core_lint(lambda c: c["display_contract"]["blind"]["label_units"]["screens"].update(box=c["display_contract"]["blind"]["label_units"]["outside"].pop("box"))), "the plan labels the unit box in cvat")
    caught(lint("review_item", lambda r, e: r["elements"].remove(e("variant_interval"))), "sends the label unit interval to the element 'variant_interval'")


# --------------------------------------------------------------------------------------------------------------------
# VT-06: the switch-log kinds are those of the identity pack
def test_vt06_the_switch_log_kinds_are_read_from_the_identity_pack():
    kinds = REFS.switch_log_kinds()
    assert len(kinds) == 9 and DC["identity"]["switch_log_kinds"] == kinds and "offline_correction" not in kinds
    definitions = " ".join(VIEWS["identity_quality_report"]["definitions"])
    for k in kinds:
        assert k in definitions, k
    shows = el("identity_quality_report", "switch_log")["shows"]
    assert "offline correction" not in shows and "window alarm" in shows and "live against offline" in shows
    caught(core_lint(lambda c: c["display_contract"]["identity"]["switch_log_kinds"].append("offline_correction")), "differ from the kinds of the identity pack")
    q29 = next(q for q in CORE["open_questions"] if q["id"] == "OQ-VW-29")
    assert "offline correction row" not in q29["recommended"] and "FU-VW-16" in q29["recommended"]


# --------------------------------------------------------------------------------------------------------------------
# VT-07: the per-game diff of the blind and the anchored pass has a place
def test_vt07_the_pass_diff_is_a_section_of_the_processing_report():
    diff = el("game_processing_report", "pass_diff")
    assert diff["requirements"] == ["R-SR-13"] and "R-SR-13" in VIEWS["game_processing_report"]["requirements"]
    assert "field by field" in diff["shows"] and "pass_diffs.agreement" in diff["inputs"]["tables"]
    assert any(r.get("req") == ["R-SR-13"] and r.get("element") == "pass_diff" for r in CORE["inventory"]["rows"])
    assert "R-SR-13" in CHANGES["new_tables"]["pass_diffs"]["requirement"]
    assert "game_processing_report" in vwlib.requirement_coverage(VIEWS)["R-SR-13"]


# --------------------------------------------------------------------------------------------------------------------
# VT-09: one proposal for review_labels, with the names of the labelling plan
def test_vt09_the_proposed_label_columns_carry_the_names_of_the_plan():
    proposed = {c["column"] for c in CHANGES["column_additions"]["review_labels"]}
    plan = set(GOLD["protocol"]["label_row_fields"])
    assert {"guide_version", "seconds_spent", "confirmed_by", "confirmed_at"} <= proposed & plan
    assert not {"seconds_on_item", "owner_confirmed_at_utc"} & proposed
    history = el("review_item", "label_history")["inputs"]["tables"]
    for col in ("guide_version", "confirmed_by", "confirmed_at"):
        assert f"review_labels.{col}" in history, col


# --------------------------------------------------------------------------------------------------------------------
# VT-10: the layered tree is traced to the row that asks for it
def test_vt10_the_tree_cites_the_layered_view_row():
    assert CORE["components"]["tree_navigator"]["requirements"] == ["R-VZ-06d"]
    for view in ("win_probability_chart", "postgame_report"):
        assert el(view, "tree")["requirements"] == ["R-VZ-06d"] and "R-AS-07" not in VIEWS[view]["requirements"], view
    rows = [r for r in CORE["inventory"]["rows"] if r.get("component") == "tree_navigator" and r.get("req")]
    assert rows and all(r["req"] == ["R-VZ-06d"] for r in rows)
    assert vwlib.requirement_coverage(VIEWS)["R-AS-07"] == {"studio_game_canvas"}


# --------------------------------------------------------------------------------------------------------------------
# VT-11: a question that committed material answers is not asked again
def test_vt11_answered_questions_are_closed_with_their_source():
    q = {x["id"]: x for x in CORE["open_questions"]}
    for qid, source in (("OQ-VW-7", "config/identity_pack.yaml"), ("OQ-VW-9", "config/gold_v1/core.yaml"), ("OQ-VW-10", "R-PR-19"), ("OQ-VW-17", "half_time.budget_s")):
        assert q[qid]["status"].startswith("closed 3 Dec 2026") and source in q[qid]["status"], qid
    assert q["OQ-VW-28"]["status"].startswith("merged into OQ-VW-7") and q["OQ-VW-37"]["status"].startswith("merged into OQ-VW-13")
    assert "OQ-LS-5" in q["OQ-VW-15"]["status"] and "OQ-LS-5" in next(f for f in CORE["follow_ups"] if f["id"] == "FU-VW-10")["why"]
    still_open = [x for x in CORE["open_questions"] if x["status"].startswith("open")]
    assert len(CORE["open_questions"]) == 43 and len(still_open) == 35
    assert "35 open, each with a recommended answer; 8 closed or merged" in PAGE


# --------------------------------------------------------------------------------------------------------------------
# VT-12: the grains are those of the query layer, with its spelling
def test_vt12_the_query_grains_are_those_of_the_data_platform():
    conv = CORE["conventions"]
    platform = vwlib._yaml(vwlib.DATA_PLATFORM)["conventions"]["grains"]
    assert conv["query_grains"] == platform and len(platform) == 11 and set(platform) <= set(conv["grains"])
    assert "team_game" in conv["grains"] and not any("-" in g or " " in g for g in conv["query_grains"])
    used = {rec["grain"] for rec in VIEWS.values()}
    assert not used & {"player-game", "player-season", "lineup stint", "team-season"}
    assert DC["privacy"]["player_grains"] == ["player_game", "player_season"]
    caught(core_lint(lambda c: c["conventions"]["query_grains"].remove("team_game")), "differ from the query-layer grains of the data platform")


# --------------------------------------------------------------------------------------------------------------------
# the page carries the new parts of the contract
def test_the_page_prints_the_new_contract_parts():
    for needle in ("### Label honesty on the review screens", "**Blind item.**", "**Label units.**", "**Live runs.**", "**Switch-log kinds.**", "**Made-up content of the wireframes.**",
                   "Outline of every cell: `mark.cell_edge`", "**The words of a record are checked.**", "shown to owner only; left off every export"):
        assert needle in PAGE, needle
    reference = (gen_doc.OUT_DIR / gen_doc.REFERENCE).read_text()
    assert "On a blind item: " in reference and "(leaves out `owner_note`)" in reference


def test_the_journal_has_an_entry_per_finding_and_is_printed_in_full_on_the_reference_page():
    review = next(j for j in CORE["journal"] if j["step"] == "review 1")
    ids = [f"VA-{i:02d}" for i in range(1, 15)] + [f"VE-{i:02d}" for i in range(1, 11)] + [f"VT-{i:02d}" for i in range(1, 13)]
    for fid in ids:
        entries = [e for e in review["entries"] if re.match(rf"(?:V[AET]-\d\d and )?{fid}\b|.* and {fid}\. ", e)]
        assert len(entries) == 1 and "Wrong:" in entries[0] and "Changed:" in entries[0], fid
    reference = (gen_doc.OUT_DIR / gen_doc.REFERENCE).read_text()
    for j in CORE["journal"]:
        for e in j["entries"]:
            assert gen_doc.html_safe(e) in reference, e[:60]
    assert "and 36 more entries on the reference page" in PAGE and "VA-14. Wrong" not in PAGE
    assert len(PAGE.encode()) < gen_doc.MAX_PAGE_BYTES - 15_000, "the first page keeps room under its cap"
