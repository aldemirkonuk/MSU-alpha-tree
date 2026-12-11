"""Gold-v1 review loop 1 (pack 0.1.1): one test or more per finding of the three reviews (GS, GP, GT).

Each test states a behaviour that pack 0.1.0 did not have; on the 0.1.0 code or pack it fails.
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
BY_ID = {e["id"]: k for k, e in IDX.items()}
GUIDE_TEXT = (ROOT / "config" / "gold_v1" / "guide.yaml").read_text()


def _lint(core=None, sets=None):
    return gllib.validate(core or CORE, sets or SETS, hygiene=False, research=None)


def _parts(key):
    return {p["name"]: p for p in SETS[key]["n"]["parts"]}


def _tests(key):
    return {t["name"]: t for t in SETS[key]["statistic"]["tests"]}


def _questions():
    qs = {q["id"]: q for q in CORE["open_questions"]}
    for stem in gllib.SET_FILES:
        qs.update({q["id"]: q for q in gllib.load_yaml_strict(gllib._set_path(stem))["open_questions_proposed"]})
    return qs


def test_pack_is_version_0_1_1_with_a_journal_line_per_finding():
    # the pack has moved on (0.1.2 of 11 Dec 2026, tests/gold/test_v012.py); the entry of 0.1.1 stays as it was written
    assert [j["version"] for j in CORE["journal"]][:2] == ["0.1.0", "0.1.1"] and GUIDE["version"] == CORE["version"]
    entry = CORE["journal"][1]
    assert entry["version"] == "0.1.1" and entry["date"] == "2026-12-04"
    text = "\n".join(entry["entries"])
    ids = [f"GS-{i:02d}" for i in range(1, 11)] + [f"GP-{i:02d}" for i in range(1, 15)] + [f"GT-{i:02d}" for i in range(1, 14)]
    assert len(ids) == 37 and all(f"{i} (" in text for i in ids)
    assert _lint() == []


# ------------------------------------------------------------------------------------------------------- statistics
def test_gs01_zero_swap_exposure_counts_only_minutes_that_carry_truth():
    need = power.zero_event_exposure(0.025)
    old = power.zero_event_plan(0.025, 1200, 20)
    assert old["exposure"] == 120 and power.zero_event_upper(120 * 0.85) * 40 > 1.0      # what 0.1.0 planned reads 1.18
    rec = SETS["identity_player_frames"]
    ex = rec["statistic"]["exposure"]
    share = round(ex["main_camera_share"]["value"] * (1 - CORE["quality_control"]["params"]["excluded_share_max"]["value"]), 4)
    assert ex["exposure_share"] == share == 0.8075
    plan = power.run_basis(**_parts("identity_player_frames")["dense_truth"]["basis"])
    assert plan["exposure"] == 150 and plan["exposure_counted"] >= need and plan["upper_bound_at_exposure"] * 40 < 1.0
    with pytest.raises(ValueError):
        power.zero_event_plan(0.025, 1200, 20, exposure_share=0.0)
    bad = copy.deepcopy(SETS)
    bad["identity_player_frames"]["statistic"]["exposure"]["exposure_share"] = 1.0
    assert any("counts only the exposure that carries truth" in p for p in _lint(sets=bad))


def test_gs02_a_two_stage_draw_stores_the_probability_it_gives():
    # run A has 1 second, run B has 9; one run is drawn, then one second of it
    picks, stored = {"A": 0, "B": 0}, {}
    n = 3000
    for seed in range(n):
        items = [{"id": "a0", "c": "A"}] + [{"id": f"b{i}", "c": "B"} for i in range(9)]
        got, _ = sampler.draw(items, seed, "t", {"all": 1}, cluster=lambda it: it["c"])
        assert len(got) == 1
        picks[got[0]["c"]] += 1
        stored[got[0]["c"]] = got[0]["inclusion_probability"]
    assert abs(picks["A"] / n - 0.5) < 0.04, "a long run must be no likelier than a short one"
    assert stored["A"] == pytest.approx(0.5) and stored["B"] == pytest.approx(0.5 / 9, abs=1e-5)
    assert abs(picks["B"] / n / 9 - stored["B"]) < 0.01
    items = [{"id": f"x{i}", "c": i // 4} for i in range(8)]
    got, _ = sampler.draw(items, 1, "t", {"all": 2}, cluster=lambda it: it["c"], per_cluster=2)
    assert len(got) == 4 and all(0 < g["inclusion_probability"] <= 1 for g in got)
    assert {g["inclusion_probability"] for g in got} == {0.5}                           # 2 of 2 clusters, 2 of 4 items


def test_gs02_clock_instants_store_runs_drawn_over_runs_times_instants_over_seconds():
    secs = [{"id": f"r{r}s{t}", "situation": "running_whole_seconds", "cluster": f"r{r}", "t": 1000 * r + t}
            for r, length in enumerate([2, 5, 40, 3, 12, 8]) for t in range(length)]
    hits, n = {}, 2000
    for seed in range(n):
        got, rep = sampler.draw_clock_instants(secs, seed, "g", {"running_whole_seconds": 3})
        assert rep["running_whole_seconds"]["filled"] == 3 and len({g["cluster"] for g in got}) == 3
        for g in got:
            hits[g["id"]] = hits.get(g["id"], 0) + 1
            assert g["inclusion_probability"] == pytest.approx(3 / 6 / g["cluster_items"], abs=1e-5)
    # a second of the 2-second run is drawn 20 times as often as a second of the 40-second run
    short = sum(hits.get(f"r0s{t}", 0) for t in range(2)) / 2 / n
    long_ = sum(hits.get(f"r2s{t}", 0) for t in range(40)) / 40 / n
    assert short == pytest.approx(0.25, abs=0.03) and long_ == pytest.approx(0.0125, abs=0.004)
    # more instants than runs: every run gives one, the further ones go to the longest runs, never above probability 1
    got, rep = sampler.draw_clock_instants(secs, 5, "g", {"running_whole_seconds": 8})
    assert rep["running_whole_seconds"]["second_instants"] == len(got) - 6 >= 1
    assert all(0 < g["inclusion_probability"] <= 1 for g in got)


def test_gs02_the_clock_design_effect_is_measured_on_the_draw():
    w = SETS["game_clock_scorebug"]["statistic"]["weighting"]
    assert w["kind"] == "measured_on_the_draw" and 1.184 < w["measured"]["value"] <= w["design_effect"]
    assert power.kish_design_effect([1, 1, 1, 1]) == 1.0 and power.kish_design_effect([1, 3]) == pytest.approx(1.25)
    assert power.effective_n_weighted([1] * 6, ["a", "a", "a", "b", "b", "b"], 0.5) == pytest.approx(6 / 2.0)
    assert power.effective_n_weighted([1] * 6, list("abcdef"), 0.5) == pytest.approx(6.0)


def test_gs03_forced_items_are_a_certainty_stratum():
    items = [{"id": f"p{i:03d}", "full": i < 10} for i in range(100)]
    got, rep = sampler.draw(items, 3, "t", {"all": 25}, first=lambda it: it["full"])
    forced = [g for g in got if g["forced"]]
    rest = [g for g in got if not g["forced"]]
    assert len(forced) == 10 and len(rest) == 15 and rep["all"]["forced"] == 10
    assert {g["inclusion_probability"] for g in forced} == {1.0}
    assert all(g["inclusion_probability"] == pytest.approx(15 / 90, abs=1e-5) for g in rest)
    # the weights give back the population: 10 x 1 + 15 x 6 = 100
    assert sum(1 / g["inclusion_probability"] for g in got) == pytest.approx(100, abs=0.01)
    # two phases: an item that was in an earlier probability sample with p1 is in with p1 + (1 - p1) x q
    got, _ = sampler.draw(items, 3, "t", {"all": 25}, first=lambda it: it["full"], first_p=lambda it: 0.1)
    assert all(g["inclusion_probability"] == pytest.approx(0.1 + 0.9 * 15 / 90, abs=1e-5) for g in got)
    with pytest.raises(ValueError):
        sampler.draw(items, 3, "t", {"all": 5}, first=lambda it: it["full"], cluster=lambda it: it["id"])
    # the crossings of the control-state set are a plain random sample again
    assert "simple random sample per game" in SETS["control_state"]["sampling"]


def test_gs04_the_build_rule_stands_beside_the_within_gold_rule():
    br = CORE["statistics"]["build_rule"]
    icc = CORE["statistics"]["params"]["icc_game"]["value"]
    for a in br["anchors"]:
        got = power.acceptance_rows(a["target"], icc, a["tolerance"])
        assert {k: got[k] for k in a["expect"]} == a["expect"]
    row = power.acceptance_rows(0.99, icc, 0.01)
    assert row["strict_n_eff"] == power.n_zero_failures(0.99) == 299 and row["strict_games"] == 18
    assert row["policy_n_eff"] == 1018 and row["policy_games"] == 62 and row["ceiling_n_eff"] == 50.0
    assert power.games_needed(299, 0.05) == 15 and power.games_needed(10, 0.0) == 1
    bad = copy.deepcopy(CORE)
    bad["statistics"]["build_rule"]["anchors"][1]["expect"]["strict_games"] = 3
    assert any("build_rule.anchors" in p for p in _lint(core=bad))
    # every set names its tier, and no set of gold-v1 has the games its tier asks at the policy
    table = {r["id"]: r for r in B["build_rule"]}
    assert all(e["tier"] in ("must_be_right", "hard", "no_share") for e in IDX.values())
    tiered = [r for r in table.values() if r["tier"] != "no_share"]
    assert len(tiered) == 32 and all(r["games_in_gold"] < r["policy_games"] for r in tiered)
    assert all(r["verdict"] == "not shown" for r in tiered if r["tier"] == "must_be_right")
    assert table["GS-STA-01"]["target"] == 0.99 and table["GS-STA-01"]["strict_games"] == 18
    assert table["GS-TAC-02"]["icc_game"] == CORE["statistics"]["params"]["icc_game_judgement"]["value"]
    bad = copy.deepcopy(CORE)
    del bad["set_index"]["sets"]["game_clock_scorebug"]["tier"]
    assert any("tier must be" in p for p in _lint(core=bad))


def test_gs05_icc_game_is_the_measured_value_and_the_floor_follows_from_it():
    par = CORE["statistics"]["params"]
    assert par["icc_game"]["value"] == 0.06 and par["icc_game_judgement"]["value"] == 0.21
    assert par["min_games_across"]["value"] == power.games_needed(135, 0.06) == 9
    assert power.max_effective_n(7, 0.06) < 135 <= power.max_effective_n(9, 0.06)
    bad = copy.deepcopy(CORE)
    bad["statistics"]["params"]["min_games_across"]["value"] = 7
    assert any("min_games_across" in p for p in _lint(core=bad))


def test_gs06_a_zero_rule_is_only_for_a_row_that_says_zero():
    # every zero rule names the words of its row, or the answered question by which the owner accepted it
    licensed = []
    for key, rec in SETS.items():
        for t in rec["statistic"]["tests"]:
            if t["decision_rule"] == "zero_gate":
                assert bool(t.get("row_is_literal_zero")) != bool(t.get("owner_decision")), (key, t["name"])
                if t.get("owner_decision"):
                    licensed.append((key, t["name"], t["owner_decision"]))
    # the only zero rules on rows that name a share are the two replay recall rows the owner accepted (OQ-V5)
    assert licensed == [("shot_type_segments", "replay segments found", "OQ-V5"),
                        ("shot_type_segments", "replay recall in the state record", "OQ-V5")]
    assert 0.99 ** 299 < 0.05 < 0.06                                                 # what the review found: the cost of "0 of 299"
    bad = copy.deepcopy(SETS)
    next(x for x in bad["team_labels"]["statistic"]["tests"] if x["decision_rule"] == "zero_gate").pop("row_is_literal_zero")
    assert any("a zero_gate needs row_is_literal_zero" in p for p in _lint(sets=bad))
    # two zero rules on rows that name a share became reported
    assert _tests("substitutions")["starting lineups"]["decision_rule"] == "reported"
    assert _tests("bench_and_coach")["technical fouls linked"]["decision_rule"] == "reported"


def test_c1_02_replay_recall_stays_the_zero_rule_the_owner_accepted():
    """Finding C1-02 (b) of the independent check: OQ-V5 was answered on 3 Dec (the six-game census, none missed of
    299). The share reading with looser bounds is asked in OQ-V7 and is applied only after his yes."""
    qs = _questions()
    assert qs["OQ-V5"]["status"] == "answered" and "none missed" in qs["OQ-V5"]["applied"]
    t = _tests("shot_type_segments")
    for name, row in (("replay recall in the state record", "R-SR-10"), ("replay segments found", "R-VI-04")):
        x = t[name]
        assert x["serves"] == [row] and x["decision_rule"] == "zero_gate" and x["interval_method"] == "exact"
        assert x["owner_decision"] == "OQ-V5" and "row_is_literal_zero" not in x and "OQ-V7" in x["result_reads"]
    assert t["no event created from replay frames"]["row_is_literal_zero"]
    part = _parts("shot_type_segments")["replay_segments"]
    assert part["labels"] == 300 >= power.n_zero_failures(0.99) == 299
    derived = {d["name"]: d for d in SETS["shot_type_segments"]["n"]["derived"]}
    assert derived["replay recall with none missed"]["needs"] == 299 and derived["replay recall with none missed"]["short_why"]
    assert not any("tolerance" in n for n in derived if "replay" in n), "no share reading of the replay rows is sized as applied"
    # the alternative is printed in the open question with its numbers, and is nowhere a rule of the record
    q = qs["OQ-V7"]
    assert q["status"] == "open" and all(w in q["question"] for w in ("96.5 %", "95 %", "1,018", "507", "252", "255", "OQ-V5"))
    assert "Until you say yes" in q["recommended"]
    assert power.run_basis("plan", {"target": 0.99, "tolerance": 0.025})["labels"] == 252
    assert power.run_basis("plan", {"target": 0.98, "tolerance": 0.03})["labels"] == 255
    assert 0.025 > gllib.tolerance_for("gate", 0.99, CORE) and 0.03 > gllib.tolerance_for("gate", 0.98, CORE)
    fu = next(r for r in CORE["follow_ups"]["rows"] if r["id"] == "FU-16")
    assert fu["question"].startswith("OQ-V7") and "only if the owner says yes" in fu["proposed"]
    # the lint: the licence holds only while the question is answered, and only for a zero rule
    bad = copy.deepcopy(SETS)
    next(x for x in bad["shot_type_segments"]["statistic"]["tests"] if x["name"] == "replay segments found")["owner_decision"] = "OQ-V7"
    assert any("owner_decision 'OQ-V7' is not an answered question" in p for p in _lint(sets=bad))
    bad = copy.deepcopy(SETS)
    next(x for x in bad["shot_type_segments"]["statistic"]["tests"] if x["name"] == "replay segments found").pop("owner_decision")
    assert any("a zero_gate needs row_is_literal_zero" in p for p in _lint(sets=bad))
    bad = copy.deepcopy(SETS)
    next(x for x in bad["shot_type_segments"]["statistic"]["tests"] if x["name"] == "main wide camera")["owner_decision"] = "OQ-V5"
    assert any("owner_decision is only for a zero_gate" in p for p in _lint(sets=bad))


def test_c1_02_the_shot_type_set_stays_where_the_owner_put_it():
    """Finding C1-02 (a): OQ-GL-12 was answered on 3 Dec (order 17, outside the minimum schedule). Moving the set to
    third place and into the minimum is asked in OQ-GL-23 and is applied only after his yes."""
    qs = _questions()
    e = IDX["shot_type_segments"]
    assert e["order"] == 17 == SETS["shot_type_segments"]["order"] and e["in_minimum"] is False
    assert qs["OQ-GL-12"]["status"] == "answered" and "order 17 and outside the minimum" in qs["OQ-GL-12"]["applied"]
    assert "is not applied" in qs["OQ-GL-12"]["applied"]
    m = B["schedules"]["minimum"]
    assert (m["sets"], m["hours"], m["clock_hours"]) == (16, 54.24, 66.6)
    row = next(r for r in B["sets"] if r["id"] == "GS-VIS-11")
    assert not row["in_minimum"] and m["hours"] + row["hours"] == pytest.approx(59.97, abs=0.005)
    # both plans are in the open question with their numbers
    q = qs["OQ-GL-23"]
    assert q["status"] == "open" and all(w in q["question"] for w in ("16 sets", "54.24 h", "66.6 h", "17 sets", "59.97 h", "73.5 h"))
    assert "Until you say yes the set stays at order 17" in q["recommended"]
    with_it = copy.deepcopy(CORE)
    with_it["set_index"]["sets"]["shot_type_segments"]["in_minimum"] = True
    alt = gllib.budget(with_it, SETS)["schedules"]["minimum"]
    assert (alt["sets"], alt["hours"], alt["clock_hours"], alt["weeks"]["2h"]) == (17, 59.97, 73.5, 36.7)
    # the lint lets a milestone set stand outside the early orders only while its question is open
    pend = CORE["build"]["milestones"]["M0"]["pending"]
    assert [(p["set"], p["pending_question"]) for p in pend] == [("GS-VIS-11", "OQ-GL-23")]
    bad = copy.deepcopy(CORE)
    q23 = next(q for q in bad["open_questions"] if q["id"] == "OQ-GL-23")
    q23.update(status="answered", answered="2026-12-05", applied="x")
    assert any("which is not an open question" in p for p in _lint(core=bad))
    bad = copy.deepcopy(CORE)
    bad["build"]["milestones"]["M0"]["sets"].append("GS-VIS-11")
    p = _lint(core=bad)
    assert any("both in sets and pending" in x for x in p) and any("the sets of M0 and M1" in x for x in p)


def test_gs07_turnover_recall_is_not_read_on_gold_v0():
    t = _tests("turnovers")
    assert t["attribution fields"]["decision_rule"] == "reported" and "flagged items" in t["attribution fields"]["result_reads"]
    rec = t["live-ball turnover detector"]
    assert rec["part"] == "core_census" and "cannot serve recall" in rec["result_reads"]
    d = SETS["turnovers"]["n"]["derived"][0]
    assert d["needs"] == 125 and d["available_n"] >= gllib.needed_with_exclusions(125, CORE) == 132
    assert "gold v0" not in d["available"]
    f = ROOT / "results" / "gold_test" / "sampler.json"
    if f.exists():
        m = json.loads(f.read_text())["measured_counts"]["turnover rows with a steal row at the same clock (proxy for live-ball turnovers)"]
        assert m["core_extra_and_light_games"] == d["available_n"] and m["games_in_the_widest_count"] == 15


def test_gs08_no_development_game_holds_a_gold_item(tmp_path):
    pool, detail = sampler.synthetic_pool(games=36)
    res = sampler.build(pool, detail, CORE, SETS)
    sel = res["selection"]
    dev = set(sel["roles"]["development"])
    interim = sel["roles"]["interim"]
    assert len(sel["coded"]) == 17 and len(sel["held_out"]) == 17 + len(interim) and sel["single_item"] == []
    assert len(dev) == len(pool) - len(sel["held_out"]) >= 12
    # gold v0 is gold: none of its games is a development game (finding C1-01 of the independent check)
    assert interim and set(sel["gold_v0"]) <= set(sel["held_out"]) and not set(sel["gold_v0"]) & dev
    assert len(sel["development_holdout"]) == 5 and len(sel["development_training"]) == len(dev) - 5
    assert not set(sel["development_holdout"]) & set(sel["development_training"])
    by = {g["key"]: g for g in pool}
    assert {by[k]["site"] for k in sel["development_holdout"]} >= {"home", "away"}
    used = {it["game"] for parts in res["manifests"].values() for items in parts.values() for it in items if it.get("game")}
    assert used and not used & dev
    # the three single-item parts are counted on coded gold games only
    for sid, name in (("GS-STA-04", "basket_attacked"), ("GS-STA-07", "opening_tips"), ("GS-VIS-03", "kit_labels")):
        row = next(r for r in res["report"] if r["set"] == sid and r["part"] == name)
        assert row["status"] == "census" and "no development game" in row["note"]
    dv, it = CORE["game_pool"]["roles"]["development"], CORE["game_pool"]["roles"]["interim"]
    # 12 development games by the draw; since pack 0.1.2 a thirteenth, the training game G38, added after the draw
    assert dv["games"] == 13 == dv["training"] + dv["holdout"] and dv["holdout"] == 5 and it["games"] == 7
    assert dv["codes"][:12] == [f"G{i}" for i in range(25, 37)] and dv["added_after_draw"] == dv["codes"][12:] == ["G38"]
    assert it["codes"] == [f"G{i}" for i in range(18, 25)] and dv["codes"][0] == "G25" and dv["holdout_codes"] == dv["codes"][:5]
    res_ = CORE["game_pool"]["selection_rule"]["result"]
    # 24 recordings carry a gold item; the 25th of the register is G37, held out by the owner on 11 Dec 2026 (0.1.2)
    assert res_["recordings_held_out"]["value"] == 25 and res_["games_held_out"]["value"] == 24
    assert res_["development_games_with_a_gold_item"]["value"] == 0
    assert it["gold_v0_games"] == 11 == it["games"] + len(it["gold_v0_games_with_a_gold_v1_role"])
    assert _parts("team_labels")["kit_labels"]["labels"] == 16 and _parts("restarts")["opening_tips"]["labels"] == 16
    assert _parts("control_state")["basket_attacked"]["labels"] == 30
    # the game-level check names a clip of a gold game by its code and lets a training game through
    reg = {"codes": sel["codes"], "roles": sel["roles"], "held_out": sel["held_out"], "gold_v0": sel["gold_v0"],
           "development_holdout": sel["development_holdout"]}
    gold, hold, train = sel["roles"]["extra"][0], sel["development_holdout"][0], sel["development_training"][0]
    out = sampler.leak_check(f"clip of {gold} and of {train}", reg)
    assert out["leak"] and out["held_out"] == [{"code": sel["codes"][gold], "role": "extra"}]
    assert out["development_training"] == [sel["codes"][train]]
    out = sampler.leak_check(f"clips of {hold} and {train}", reg)
    assert not out["leak"] and out["development_holdout"] == [sel["codes"][hold]]
    out = sampler.leak_check(f"a clip of {interim[0]}", reg)
    assert out["leak"] and out["held_out"] == [{"code": sel["codes"][interim[0]], "role": "interim"}]
    bad = copy.deepcopy(CORE)
    bad["game_pool"]["roles"]["development"]["holdout"] = 3
    assert any("development: games, codes, training and holdout do not add up" in p for p in _lint(core=bad))
    # the pack of the first split (19 development games, gold v0 left out of the register) does not pass the lint
    bad = copy.deepcopy(CORE)
    r = bad["game_pool"]["roles"]
    r["development"].update(games=19, codes=r["interim"]["codes"] + r["development"]["codes"], holdout=7, training=12,
                            holdout_codes=[f"G{i}" for i in range(18, 25)])
    r["interim"] = "Gold v0 turnovers sit on 11 games of their own."
    p = _lint(core=bad)
    assert any("roles.interim" in x for x in p)
    bad = copy.deepcopy(CORE)
    bad["game_pool"]["selection_rule"]["result"]["recordings_held_out"]["value"] = 17
    assert any("recordings_held_out: 17 is not the 17 coded games plus the 7 interim games" in x for x in _lint(core=bad))


def test_gs09_parts_leave_room_for_the_allowed_exclusions():
    assert gllib.needed_with_exclusions(188, CORE) == 198 and gllib.needed_with_exclusions(125, CORE) == 132
    cs = _parts("control_state")["crossings"]
    assert cs["allow_for_exclusions"] and cs["labels"] == 198
    bad = copy.deepcopy(SETS)
    next(p for p in bad["control_state"]["n"]["parts"] if p["name"] == "crossings")["labels"] = 188
    assert any("gives 198 labels, the record says 188" in p for p in _lint(sets=bad))
    bad = copy.deepcopy(SETS)
    bad["identity_player_frames"]["n"]["derived"][0]["available_n"] = 192                 # the 0.1.0 figure: 192 x 0.95 < 188
    assert any("available_n 192 is below the 198" in p for p in _lint(sets=bad))


def test_gs10_hours_and_reshow_figures_agree_with_the_budget():
    rec = SETS["screens"]
    assert rec["work"][0]["items"] == 450 and rec["existing_tags_kept"]["value"] == 50
    rows = {r["id"]: r for r in B["sets"]}
    assert rows["GS-TAC-02"]["hours"] == pytest.approx(450 * 106 / 3600 + 200 * 30 / 3600, abs=0.01)
    assert "0.46 h" not in SETS["turnovers"]["second_labeller_share"]["evidence"]
    assert "gllib.reshow" in SETS["identity_player_frames"]["second_labeller_share"]["why"]
    n, _ = gllib.reshow(SETS["identity_player_frames"], CORE)
    assert str(n) in SETS["identity_player_frames"]["second_labeller_share"]["why"].replace(",", "")


# ------------------------------------------------------------------------------------------------------- protocol
def test_gp01_gold_v0_items_are_relabelled_blind():
    rec = SETS["turnovers"]
    w = rec["work"][0]
    assert w["items"] == 40 and "blind" in w["name"] and "no resolution" in w["what"]
    assert "session's resolution and its frames beside it" not in json.dumps(rec)
    assert any("resolution of a gold v0 item before he has keyed it" in x for x in rec["pre_label"]["never"])
    v0 = json.dumps(CORE["versioning"]["gold_v0"])
    assert "labelled by him blind" in v0 and "without the session's resolution" in v0


def test_gp02_a_pilot_under_the_floor_opens_no_pre_label():
    pol = CORE["protocol"]["pre_label_policy"]
    row = next(r for r in pol["measured"] if r["label_type"] == "turnover kind")
    assert (row["pilot_items"], row["right"], row["opens"]) == (22, 21, False)
    assert row["pilot_items"] < pol["params"]["prelabel_min_pilot_items"]["value"]
    assert power.lower_bound(21, 22) < pol["params"]["prelabel_min_accuracy"]["value"]
    assert SETS["turnovers"]["pre_label"]["allowed"] is False
    bad = copy.deepcopy(CORE)
    next(r for r in bad["protocol"]["pre_label_policy"]["measured"] if r["label_type"] == "turnover kind")["opens"] = True
    assert any("opens True against 21 of 22" in p for p in _lint(core=bad))


def test_gp03_the_error_audit_cannot_pull_gold_toward_the_model():
    ea = CORE["versioning"]["error_audit"]
    assert ea["model_value_shown"] is False and ea["random_items_per_model_picked_item"] == 1
    assert ea["hold_game"] == "excluded" and len(ea["gate_reported_on"]) == 2 and ea["shown"] == "blind_and_mixed"


def test_gp04_team_control_follows_rule_4_9():
    assert "ends with a try, a loose ball or a dead ball" not in GUIDE_TEXT
    assert "a fumble, a tipped pass) cannot be lost" not in GUIDE_TEXT
    assert "interrupted dribble and any loose ball after control" in GUIDE_TEXT and "rule 4-9 Art. 4" in GUIDE_TEXT
    f = SETS["control_state"]["schema"]["fields"]
    assert f["loose_after_control"]["type"] == "bool"


def test_gp05_the_turnover_chapter_carries_the_grammar_rules_and_the_owner_decisions():
    for words in ("OD-3", "OD-4", "TO-E1", "TO-S1", "A steal is credited by default", "slight tip",
                  "The shot clock runs out. That is a violation"):
        assert words in GUIDE_TEXT, words
    assert "- Time runs out before a try can be released. No turnover is charged." not in GUIDE_TEXT


def test_gp06_combination_types_are_never_the_type_of_a_gold_tag():
    combos = set(CORE["enums"]["screen_type_combination"]["values"])
    assert combos == {"stagger", "elevator", "stsb", "stsa", "double", "ddrag", "horns"}
    assert set(CORE["enums"]["maps"]["screen_combination_tags"]["map"]) == combos
    f = SETS["screens"]["schema"]["fields"]
    assert f["combination"]["enum"] == {"pack_enum": "screen_type_combination"}
    assert "never" in f["type_on_ball"]["note"] and "never" in f["type_off_ball"]["note"]
    assert "stagger, elevator, stsb, stsa, double, ddrag and horns" in GUIDE_TEXT


def test_gp07_ice_is_where_the_on_ball_defender_stands_not_a_coverage():
    m = CORE["enums"]["maps"]["coverage_tool_to_coarse"]["map"]
    assert m["ice"] is None and m["under"] is None and m["over"] is None and m["drop"] == "contain_drop"
    assert CORE["enums"]["on_ball_pre_position"]["values"] == ["ice", "none"]
    f = SETS["screens"]["schema"]["fields"]
    assert f["on_ball_pre"]["enum"] == {"pack_enum": "on_ball_pre_position"} and f["on_ball_route"]["enum"] == {"pack_enum": "on_ball_route"}
    assert "ice say what the screener" not in json.dumps(SETS["screens"]["notes"])


def test_gp08_gp09_gp10_anchors_follow_the_grammar_or_say_they_are_open():
    a = GUIDE["anchor_frames"] if "anchor_frames" in GUIDE else next(v for k, v in GUIDE.items() if isinstance(v, dict) and "release" in v)
    assert "first frame on which the ball is separated from the hands" in a["release"]["frame"]
    sm = a["screen_moment"]["frame"]
    assert all(w in sm for w in ("unused screen", "hand-off", "slip or a ghost")) and "screener is set and the defender" not in sm
    assert "is not settled" in GUIDE_TEXT and "both frames are marked" in GUIDE_TEXT
    ti = SETS[BY_ID["GS-STA-02"]]["schema"]["fields"]
    assert "gain_frame" in ti
    spot = SETS["named_spot_calibration"]["schema"]["fields"]["court_region"]["note"]
    assert "last touched the floor before the release" in spot and "rule 5-1" in spot
    assert "feet are in at the release" not in GUIDE_TEXT


def test_gp11_gp12_one_assist_rule_and_a_loose_box_test_that_fits_extreme_clicks():
    assert "no more than one dribble" not in GUIDE_TEXT and "the pass created the shot" in GUIDE_TEXT
    assert "wider than about a hand anywhere" not in GUIDE_TEXT and "Empty corners are normal" in GUIDE_TEXT


def test_gp13_values_exist_where_the_guide_and_the_flow_use_them():
    e = CORE["enums"]
    assert "session_unconfirmed" in e["label_source"]["values"]
    assert "hand_off" in e["touch_start"]["values"] and "hand_off" in e["release_kind"]["values"]
    assert {"lost", "double"} <= set(e["defender_role"]["values"])
    m = e["maps"]["gold_v0_turnover_kind"]["map"]
    assert m["dead"] == "dead_ball" and m["not_turnover"] == "not_a_turnover" and set(m.values()) <= set(e["turnover_kind"]["values"])
    assert SETS["defense_matchups"]["schema"]["fields"]["defender_role"]["enum"] == {"pack_enum": "defender_role"}
    assert any(r["id"] == "FU-35" and "146" in r["proposed"] for r in CORE["follow_ups"]["rows"])


def test_gp14_the_split_covers_the_build_and_no_session_sees_the_hold_game():
    dl = CORE["quality_control"]["double_labelling"]
    assert dl["session_blind_share_hold_game"]["value"] == 0.0
    assert "bake-off" in CORE["game_pool"]["split_rules"]["never_trained_on"] and "--leak-check" in CORE["game_pool"]["split_rules"]["never_trained_on"]
    log = CORE["versioning"]["holdout_log"]
    assert log and log[0]["id"] == "HL-01" and "G05" in log[0]["what"]
    assert "bake-off" in CORE["acceptance"]["ACC-GL-9"]["threshold"]


# ------------------------------------------------------------------------------------------------------- trace
def test_gt01_the_order_follows_the_milestones_of_the_build():
    order = {e["id"]: e["order"] for e in IDX.values()}
    ms = CORE["build"]["milestones"]
    assert ms["M0"]["sets"] == ["GS-VIS-09", "GS-VIS-01", "GS-VIS-10"] and ms["M1"]["sets"] == ["GS-TAC-12"]
    assert [order[s] for s in ms["M0"]["sets"] + ms["M1"]["sets"]] == [1, 2, 3, 4]
    assert order["GS-STA-01"] > 4 and order["GS-TAC-01"] == 5
    # the L0 truth is named with the milestone it serves, but its order is the owner's (OQ-GL-12) until OQ-GL-23
    assert ms["M0"]["pending"][0]["set"] == "GS-VIS-11" and order["GS-VIS-11"] == 17
    assert all(IDX[BY_ID[s]]["in_minimum"] for s in ms["M0"]["sets"] + ms["M1"]["sets"])
    weeks = {r["id"]: r["week_to_here"]["2h"] for r in B["sets"] if not r["dropped"]}
    assert weeks["GS-VIS-01"] < 6 and weeks["GS-VIS-10"] < 11 and weeks["GS-TAC-12"] < 12     # 18.6, 36.3 and 75.7 in 0.1.0
    assert set(CORE["build"]["layers"]) == {f"L{i}" for i in range(9)}
    bad = copy.deepcopy(CORE)
    a, b = bad["set_index"]["sets"]["game_clock_scorebug"], bad["set_index"]["sets"]["floor_points"]
    a["order"], b["order"] = b["order"], a["order"]
    assert any("the sets of M0 and M1" in p for p in _lint(core=bad))


def test_gt02_the_track_clips_carry_their_own_tracks():
    rec = SETS["full_tracks"]
    names = [w["name"] for w in rec["work"]]
    assert "track starts" in names and "track encounter checks" in names
    assert "are those of GS-VIS-04" not in json.dumps(rec["pre_label"])
    oc = next(c for c in CORE["budget"]["passes"]["overlap_credits"] if c["id"] == "OC-2")
    assert oc["sets"] == ["GS-VIS-10", "GS-VIS-04"] and oc["hours"]["value"] == pytest.approx((250 * 4 + 150 * 6) / 3600, abs=0.01)
    assert "GS-VIS-10" in CORE["build"]["layers"]["L3"]["sets"]


def test_gt03_the_shot_location_check_comes_before_m1():
    rec = SETS["named_spot_calibration"]
    assert rec["order"] == 4 and rec["hours_first_step"]["value"] == pytest.approx(86 * 12 / 3600, abs=0.01)
    assert "play-by-play" in rec["work"][0]["what"] and rec["work"][1]["in_minimum"] is False
    assert CORE["truth_sources"]["sources"]["play_by_play_shot_location"]["role"] == "checks"
    pool, detail = sampler.synthetic_pool()
    res = sampler.build(pool, detail, CORE, SETS)
    spots = res["manifests"]["GS-TAC-12"]["shot_spots"]
    assert len(spots) == 86 and all(0 < it["inclusion_probability"] <= 1 for it in spots)
    assert rec["strata"]["shot_range"]["three_pointer"] > 0.5, "threes are over-drawn so that corner threes are among them"


def test_gt04_gt05_the_rim_and_the_key_moments_have_labels():
    rim = _parts("floor_points")["rim_marks"]
    assert rim["labels"] == 294 and "GS-VIS-09" in CORE["build"]["layers"]["L2"]["sets"]
    assert CORE["build"]["layers"]["L2"]["row_pending"]["follow_up"] == "FU-32"
    p = _parts("ball_event_times")
    assert p["jump_shot_key_moments"]["labels"] == 86 == power.n_for_lower_bound(0.9, 0.1)
    assert p["release_body_points"]["labels"] == 12 * 30
    assert CORE["enums"]["jump_shot_moment"]["values"] == ["dip", "set_point", "take_off", "release", "landing"]
    bp = CORE["enums"]["body_point"]["values"]
    assert len(bp) == 12 and not any(w in x for x in bp for w in ("head", "face", "eye", "nose", "ear"))
    t = [x for x in SETS["ball_event_times"]["statistic"]["tests"] if x.get("build_layer") == "L6"]
    assert len(t) == 2 and all(not x.get("serves") for x in t)
    bad = copy.deepcopy(CORE)
    del bad["build"]["layers"]["L6"]["row_pending"]
    assert any("no serves (or a build_layer" in p for p in _lint(core=bad))


def test_gt06_gt07_rows_film_can_label_in_part_are_served_in_part():
    ps = CORE["traceability"]["partly_served"]
    assert ps["R-PL-19"]["served_by"] == ps["R-PL-07"]["served_by"] == "GS-VIS-08" and ps["R-DT-08"]["served_by"] == "GS-VIS-10"
    assert not {"R-PL-19", "R-PL-07", "R-DT-08"} & set(CORE["out_of_scope"])
    assert {"R-DT-08", "R-PL-23"} <= set(SETS["full_tracks"]["serves"])
    assert _parts("full_tracks")["line_crossings"]["labels"] == 49
    assert "R-PL-23" not in SETS["decision_reaction_timing"]["serves"]
    assert "line_crossings" not in _parts("decision_reaction_timing")
    cut = next(c for c in CORE["budget"]["cut_list"]["cuts"] if c["set"] == "GS-TAC-13")
    assert "R-PL-23" not in cut["loses"]


def test_gt08_gt09_sets_with_pixel_clicks_go_to_a_tool_that_takes_them():
    by_set = CORE["protocol"]["tools"]["by_set"]
    assert {"GS-VIS-07", "GS-VIS-08"} <= set(by_set) and all(v["choice"] == "cvat" for v in by_set.values())
    bad = copy.deepcopy(CORE)
    del bad["protocol"]["tools"]["by_set"]["GS-VIS-07"]
    assert any("set ball_frames: fields" in p and "pixel clicks" in p for p in _lint(core=bad))
    q19 = next(q for q in CORE["open_questions"] if q["id"] == "OQ-GL-19")
    assert "four need CVAT" in q19["applied"] and q19["to_do"] == "TD-11"


def test_gt10_gt13_every_question_has_a_state_and_every_open_end_a_holder():
    qs = _questions()
    old = [q for i, q in qs.items() if q["status"] != "open" and i != "OQ-GL-21"]
    assert len(old) == 44 and all(q["answered"] == "2026-12-03" and q["applied"] for q in old)
    # the 45th answer is of 11 Dec 2026: OQ-GL-21, with to-do TD-15 (pack 0.1.2)
    assert qs["OQ-GL-21"]["answered"] == "2026-12-11" and qs["OQ-GL-21"]["applied"] and qs["OQ-GL-21"]["to_do"] == "TD-15"
    todo = {t["id"]: t for t in CORE["to_dos"]["rows"]}
    assert len(todo) == 15 and {t["who"] for t in todo.values()} == {"owner", "session"}
    assert {q["to_do"] for q in qs.values() if q["status"] == "answered_to_do"} <= set(todo)
    assert sorted(i for i, q in qs.items() if q["status"] == "open") == ["OQ-GL-20", "OQ-GL-22", "OQ-GL-23",
                                                                         "OQ-GL-24", "OQ-V7", "OQ-V8"]
    assert "dropped from gold-v1" in qs["OQ-T7"]["applied"] and "OD-GL-4" in qs["OQ-T7"]["applied"]
    # what the yes changed in the records
    assert IDX["appearance_cards"]["dropped"] == "2026-12-03" and not IDX["appearance_cards"]["in_minimum"]
    assert _parts("person_boxes")["designated_team_boxes"]["labels"] == 1833
    assert "freeze forbids" not in json.dumps(SETS["person_boxes"]["pre_label"])
    assert CORE["budget"]["params"]["weekly_budget_h"]["value"] == 2.0, "the rate stays the measured one until he names it (TD-02)"
    bad = copy.deepcopy(CORE)
    bad["to_dos"]["rows"] = bad["to_dos"]["rows"][:10]
    assert any("is not in core to_dos" in p for p in _lint(core=bad))
    bad = copy.deepcopy(CORE)
    bad["open_questions"][0]["status"] = "closed"
    assert any("status must be one of" in p for p in _lint(core=bad))


def test_gt11_the_hold_game_has_its_own_schedule_line():
    hg = B["schedules"]["hold_game"]
    have = CORE["budget"]["schedules"]["hold_game"]
    assert hg["hours"] == pytest.approx(have["hours"], abs=0.05) and 8.0 < hg["hours"] < 13.0
    assert "GS-VIS-04" not in have["sets"], "the dense identity tracks are not asked on the hold game"
    assert sum(r["hours"] for r in hg["sets"] if r["id"].startswith("GS-STA")) == pytest.approx(3.0, abs=0.3)
    bad = copy.deepcopy(CORE)
    bad["budget"]["schedules"]["hold_game"]["hours"] = 3.0
    assert any("schedules.hold_game.hours" in p for p in _lint(core=bad))


def test_gt12_no_rule_rests_on_the_build_freeze_any_more():
    assert "under the build freeze" not in CORE["status"]
    cuts = CORE["budget"]["cut_list"]["cuts"]
    assert cuts[-1]["set"] == "GS-TAC-03" and "freeze that forbade" in cuts[-1]["why"]
    assert "after_detections" in CORE["acceptance"]["ACC-GL-4"]["scope"]


# ------------------------------------------------------------------------------------------------------- new facts
def test_stage_two_work_and_the_dropped_set_are_in_no_schedule():
    s2 = B["schedules"]["stage_2"]
    assert s2["sets"] == ["GS-VIS-01", "GS-VIS-02"] and s2["hours"] == pytest.approx(CORE["budget"]["schedules"]["stage_2"]["hours"], abs=0.05)
    rows = {r["id"]: r for r in B["sets"]}
    assert rows["GS-VIS-01"]["hours"] == pytest.approx(5.0, abs=0.01) and rows["GS-VIS-01"]["labels"] < SETS["person_boxes"]["n"]["labels"]
    assert rows["GS-VIS-06"]["dropped"] and B["schedules"]["full"]["sets"] == 32
    assert gllib.work_hours(SETS["person_boxes"]) - gllib.work_hours(SETS["person_boxes"], scheduled=True) == pytest.approx(4.52, abs=0.01)


def test_play_by_play_truth_and_the_new_recordings_are_stated():
    pb = CORE["build"]["play_by_play"]
    assert pb["games_held"]["value"] >= 2700 and len(pb["re_sized"]) >= 3 and "38 recordings of 37 games" in pb["cannot"]
    assert CORE["build"]["video_pool"]["new_recordings"]["value"] == 2
    q = _questions()["OQ-GL-21"]   # opened by the review of 4 Dec, answered by the owner on 11 Dec 2026 (pack 0.1.2)
    assert q["status"] == "answered_to_do" and q["answered"] == "2026-12-11" and "59.94" in q["question"]
    assert power.games_needed(1018, CORE["statistics"]["params"]["icc_game"]["value"]) == 62 < pb["games_held"]["value"]
