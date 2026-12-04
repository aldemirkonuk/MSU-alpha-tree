"""Gold-v1 budget: hours per set and per pass, the two schedules, the order and the cut list."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "gold"))

import gllib  # noqa: E402

CORE = gllib.load_core()
SETS = gllib.load_sets()
B = gllib.budget(CORE, SETS)
RESULT = ROOT / "results" / "gold_test" / "budget.json"


def _problems(core):
    return [p for p in gllib.validate(core, SETS, hygiene=False, research=None) if "budget" in p]


def test_every_set_has_its_hours_from_its_work_items():
    assert len(B["sets"]) == 33
    for r in B["sets"]:
        rec = SETS[r["set"]]
        total = sum(w["items"] * w["seconds"]["value"] for w in rec["work"]) / 3600
        later = sum(w["items"] * w["seconds"]["value"] for w in rec["work"] if w.get("stage", 1) > 1) / 3600
        # the record states all its work; a schedule row counts stage 1 only and shows stage 2 beside it
        assert abs(rec["hours"] - total) <= 0.05
        assert abs(r["hours"] - (total - later)) < 0.006 and abs(r["stage2_hours"] - later) < 0.006
        assert r["gate_part_hours"] <= r["hours"] + 0.006
        assert (r["gate_part_hours"] > 0) == (r["gate"] in gllib.GATES)
    assert {r["id"] for r in B["sets"] if r["stage2_hours"]} == {"GS-VIS-01", "GS-VIS-02"}
    assert [r["id"] for r in B["sets"] if r["dropped"]] == ["GS-VIS-06"]


def test_every_work_item_lies_in_exactly_one_pass():
    p = B["passes"]
    assert p["work_rows_in_two_passes"] == []
    total = sum(r["hours"] + r["stage2_hours"] for r in B["sets"])   # a pass holds every work item, stage 2 too
    assert abs(p["hours_shared"] + p["hours_own"] - total) < 0.3      # rounding of the two-decimal figures
    rows = sum(len(SETS[r["set"]]["work"]) for r in B["sets"])
    named = sum(len(n) for ps in CORE["budget"]["passes"]["shared"].values() for n in ps["fills"].values())
    assert named + sum(o["work_rows"] for o in p["own"]) == rows
    # nine shared passes since 0.1.1: the pass of the breaks went when the timed runs moved to the track clips
    assert all(len(x["sets"]) >= 2 for x in p["shared"]) and len(p["shared"]) == 9
    assert "PASS-09" not in CORE["budget"]["passes"]["shared"]


def test_schedules_are_the_sum_of_their_sets_less_the_credit():
    over = CORE["budget"]["params"]["overhead_share"]["value"]
    for name, pick in (("minimum", lambda r: r["in_minimum"]), ("full", lambda r: True)):
        s = B["schedules"][name]
        rows = [r for r in B["sets"] if pick(r) and not r["dropped"]]
        raw = sum(gllib.work_hours(SETS[r["set"]], scheduled=True, minimum=(name == "minimum")) for r in rows)
        assert s["sets"] == len(rows) and s["labels"] == sum(r["labels"] for r in rows)
        assert abs(s["hours"] - (raw - s["overlap_credit_hours"])) < 0.006
        assert abs(s["clock_hours"] - (s["hours"] * (1 + over) + s["reshow_hours"])) < 0.06
        for rate, h in (("2h", 2.0), ("5h", 5.0), ("10h", 10.0)):
            assert abs(s["weeks"][rate] - s["clock_hours"] / h) < 0.06
        assert s["gate_parts_hours"] <= s["hours"]
    assert B["schedules"]["minimum"]["sets"] == 16 and B["schedules"]["full"]["sets"] == 32
    # work that waits for a trigger and the dropped set are in neither schedule
    full_all = sum(gllib.work_hours(SETS[r["set"]]) for r in B["sets"])
    dropped = sum(gllib.work_hours(SETS[r["set"]]) for r in B["sets"] if r["dropped"])
    credit = B["schedules"]["full"]["overlap_credit_hours"]
    assert abs(B["schedules"]["full"]["hours"] + credit + B["schedules"]["stage_2"]["hours"] + dropped - full_all) < 0.02
    assert B["schedules"]["minimum"]["gate_parts_hours"] == B["schedules"]["full"]["gate_parts_hours"]


def test_core_states_the_computed_schedules():
    for name in ("minimum", "full"):
        have, want = CORE["budget"]["schedules"][name], B["schedules"][name]
        assert have["sets"] == want["sets"] and have["labels"] == want["labels"]
        for k in ("hours", "reshow_hours", "clock_hours", "gate_parts_hours"):
            assert abs(have[k] - want[k]) <= 0.1, (name, k)
        assert have["weeks"] == pytest.approx(want["weeks"], abs=0.1)


def test_minimum_schedule_serves_every_gate_row_and_only_gate_sets():
    idx = CORE["set_index"]["sets"]
    gate_sets = {s for g in CORE["gates"].values() for s in g["sets"]}
    minimum = {e["id"] for e in idx.values() if e["in_minimum"]}
    assert gate_sets <= minimum
    early = {s for m in ("M0", "M1") for s in CORE["build"]["milestones"][m]["sets"]}
    # a set of the minimum is read by a gate, or it is truth of the first two milestones of the build
    assert all(e["gate"] in gllib.GATES or e["id"] in early for e in idx.values() if e["in_minimum"])
    # beyond the gate lists: the substitution set (an identity input G3 waits for) and the M1 shot check. The L0
    # truth (GS-VIS-11) is outside the minimum, where the owner put it on 3 Dec (OQ-GL-12), until he answers OQ-GL-23
    assert minimum - gate_sets == {"GS-STA-08", "GS-TAC-12"}
    assert "GS-TAC-12" in early and "GS-VIS-11" not in early and "GS-VIS-11" not in minimum
    assert [p["set"] for p in CORE["build"]["milestones"]["M0"]["pending"]] == ["GS-VIS-11"]
    assert not any(e.get("dropped") and e["in_minimum"] for e in idx.values())


def test_reshow_is_five_percent_with_a_floor_of_sixty_items():
    for r in B["sets"]:
        want = max(0.05 * r["work_items"], min(60, r["work_items"]))
        assert abs(r["reshow_items"] - want) <= 0.5
        assert r["reshow_hours"] <= r["hours"] + 0.01


def test_order_table_runs_from_one_and_accumulates():
    assert [r["order"] for r in B["sets"]] == list(range(1, 34))
    assert [r["id"] for r in B["sets"] if r["clock_hours_to_here"] is None] == ["GS-VIS-06"], "only the dropped set has no place"
    clock = [r["clock_hours_to_here"] for r in B["sets"] if not r["dropped"]]
    assert clock == sorted(clock) and abs(clock[-1] - (B["schedules"]["full"]["clock_hours"]
                                                       + B["schedules"]["full"]["overlap_credit_hours"] * 1.15)) < 0.5
    assert all(r["unlocks"] for r in B["sets"])


def test_sets_that_ride_on_another_set_come_after_it():
    order = {r["id"]: r["order"] for r in B["sets"]}
    opens = {"PASS-02": "GS-STA-03", "PASS-03": "GS-STA-05", "PASS-04": "GS-VIS-08", "PASS-05": "GS-TAC-04",
             "PASS-06": "GS-TAC-04", "PASS-07": "GS-TAC-04", "PASS-08": "GS-TAC-02", "PASS-09": "GS-TAC-09",
             "PASS-10": "GS-VIS-10"}      # since 0.1.1 the track clips make the tracks and the dense set reuses them
    fills = {pid: ps["fills"] for pid, ps in CORE["budget"]["passes"]["shared"].items()}
    for p in B["passes"]["shared"]:
        if p["id"] in opens:
            for s in p["sets"]:
                if order[opens[p["id"]]] <= order[s]:
                    continue
                # a set that comes earlier may ride only with work of a later step, which the minimum schedule leaves out
                work = {w["name"]: w for w in SETS[next(k for k, e in CORE["set_index"]["sets"].items() if e["id"] == s)]["work"]}
                assert all(work[n].get("in_minimum") is False for n in fills[p["id"]][s]), (p["id"], s)
                assert (p["id"], s) == ("PASS-07", "GS-TAC-12")
    assert order["GS-TAC-08"] == order["GS-TAC-02"] + 1, "the possession census comes right after the screens"
    for later in ("GS-TAC-06", "GS-TAC-09", "GS-TAC-10", "GS-TAC-04"):
        assert order["GS-TAC-08"] < order[later]


def test_cut_list_saves_its_work_items_and_loses_its_rows():
    cuts = {c["id"]: c for c in CORE["budget"]["cut_list"]["cuts"]}
    assert len(cuts) == 12
    for c in B["cut_list"]["cuts"]:
        assert abs(cuts[c["id"]]["saves_h"] - c["saves_h"]) <= 0.05
        assert sorted(cuts[c["id"]]["loses"]) == c["loses"] and c["loses"], c["id"]
    gate_rows = {r for g in CORE["gates"].values() for r in g["rows"]}
    assert not gate_rows & {r for c in B["cut_list"]["cuts"] for r in c["loses"]}, "no cut may cost a gate row"
    assert all(r["question"] for r in CORE["budget"]["cut_list"]["reductions"])


def test_lint_catches_budget_mistakes():
    core = copy.deepcopy(CORE)
    core["budget"]["schedules"]["minimum"]["hours"] += 1.0
    assert any("schedules.minimum.hours" in p for p in _problems(core))
    core = copy.deepcopy(CORE)
    core["budget"]["passes"]["shared"]["PASS-02"]["fills"]["GS-VIS-07"] = ["ball stills"]
    assert any("counted in one pass only" in p for p in _problems(core))
    core = copy.deepcopy(CORE)
    core["budget"]["passes"]["shared"]["PASS-02"]["fills"]["GS-STA-03"] = ["no such work item"]
    assert any("has no work item" in p for p in _problems(core))
    core = copy.deepcopy(CORE)
    core["budget"]["cut_list"]["cuts"][0]["saves_h"] = 9.0
    core["budget"]["cut_list"]["cuts"][2]["loses"] = ["R-RF-01"]
    probs = _problems(core)
    assert any("CUT-01: saves_h" in p for p in probs) and any("CUT-03: loses" in p for p in probs)
    core = copy.deepcopy(CORE)
    core["budget"]["schedules"]["full"]["weeks"]["2h"] = 10.0
    assert any("schedules.full.weeks.2h" in p for p in _problems(core))


def test_lint_holds_the_class_lists_of_the_set_files_to_core():
    sets = copy.deepcopy(SETS)
    f = next(f for f in sets["person_boxes"]["schema"]["fields"].values() if f.get("proposed_enum"))
    f["values"] = list(f["values"]) + ["a_class_nobody_defined"]
    assert any("does not hold" in p for p in gllib.validate(CORE, sets, hygiene=False, research=None))
    for stem in ("sets_vision", "sets_state"):
        doc = gllib.load_yaml_strict(gllib._set_path(stem))
        for name, vals in doc["proposed_enums"].items():
            assert CORE["enums"][name]["values"] == vals, name


def test_lint_holds_game_strata_to_the_codes_of_the_pool():
    sets = copy.deepcopy(SETS)
    g = sets["make_frames"]["strata"]["game"]
    g["source_tier_replay"] = g.pop("G17")
    assert any("is not a game code" in p for p in gllib.validate(CORE, sets, hygiene=False, research=None))
    used = {g for rec in SETS.values() for g in rec["strata"].get("game", {})}
    assert used <= {f"G{i:02d}" for i in range(1, 18)} and "G04" not in used, "no set draws from the hold game"


def test_budget_file_is_the_computed_budget():
    if not RESULT.exists():
        pytest.skip("results/gold_test/budget.json is not written yet")
    assert json.loads(RESULT.read_text()) == json.loads(json.dumps(B)), \
        "a record or the core changed: run tools/specgen/gold/gllib.py --budget results/gold_test/budget.json"
