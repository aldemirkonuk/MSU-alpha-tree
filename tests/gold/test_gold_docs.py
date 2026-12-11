"""The generated pages of the gold-v1 pack (plan, labelling guide, set records) and the lint of the guide text."""
from __future__ import annotations

import copy
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "gold"))

import gen_doc  # noqa: E402
import gllib  # noqa: E402
import power  # noqa: E402

D = gen_doc.load()
CORE, SETS, GUIDE = D["core"], D["sets"], D["guide"]
RESEARCH = gllib.load_research()
PAGES = {p: gen_doc.build(p, D) for p in gen_doc.PAGES}
needs_research = pytest.mark.skipif(RESEARCH is None, reason="the private research inventory is not on this machine")


def _run(*args, env=None):
    return subprocess.run([sys.executable, str(ROOT / "tools/specgen/gold/gen_doc.py"), *args], capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


# ------------------------------------------------------------------------------------------------- the pages are current
@pytest.mark.parametrize("page", gen_doc.PAGES)
def test_page_builds_and_passes_its_own_checks(page):
    text, errs = PAGES[page]
    assert errs == []
    assert not re.search(r"\{\{[A-Z_]+\}\}", text)


@pytest.mark.parametrize("page", gen_doc.PAGES)
def test_page_on_disk_is_the_generated_page(page):
    assert gen_doc.OUT[page].read_text() == PAGES[page][0], f"run python tools/specgen/gold/gen_doc.py --page {page}"


def test_cli_check_runs_clean_for_every_page():
    out = _run("--check")
    assert out.returncode == 0, out.stdout + out.stderr


def test_pages_do_not_depend_on_the_private_research_files():
    out = _run("--check", env={"GOLD_RESEARCH_DIR": "/nonexistent"})
    assert out.returncode == 0, out.stdout + out.stderr


def test_cli_check_fails_on_a_stale_page(tmp_path, monkeypatch):
    monkeypatch.setitem(gen_doc.OUT, "plan", tmp_path / "plan.md")
    (tmp_path / "plan.md").write_text(PAGES["plan"][0] + "edited by hand\n")
    assert gen_doc.main(["--page", "plan", "--check"]) == 1
    assert gen_doc.main(["--page", "plan"]) == 0
    assert gen_doc.main(["--page", "plan", "--check"]) == 0


# ------------------------------------------------------------------------------------------------------- the plan page
def test_plan_names_every_set_row_question_and_param():
    text = PAGES["plan"][0]
    for r in SETS.values():
        assert r["id"] in text
        for i in r["serves"]:
            assert i in text, f"{i} of {r['id']}"
    for q in CORE["open_questions"]:
        assert f"**{q['id']}.**" in text
    for stem in gllib.SET_FILES:
        for q in D["extras"][stem]["open_questions_proposed"]:
            assert f"**{q['id']}.**" in text
    for name in CORE["statistics"]["params"]:
        assert f"`{name}`" in text


def test_plan_checks_catch_a_missing_id_a_placeholder_and_feet():
    text = PAGES["plan"][0]
    assert any("GS-VIS-07" in e for e in gen_doc.checks_plan(text.replace("GS-VIS-07", "GS-VIS-XX"), D))
    assert any("ACC-GL-9" in e for e in gen_doc.checks_plan(text.replace("ACC-GL-9", "ACC-GL-X"), D))
    assert any("icc_game" in e for e in gen_doc.checks_plan(text.replace("`icc_game`", "icc game"), D))
    assert any("placeholder" in e for e in gen_doc.checks_plan(text + "\n{{LEFT_OVER}}\n", D))
    assert any("feet" in e for e in gen_doc.checks_plan(text + "\nThe arc is 22 " + "fe" + "et away.\n", D))
    assert any("video file" in e for e in gen_doc.checks_plan(text + "\nsee game.mp4\n", D))


def test_plan_schedule_figures_are_the_computed_budget():
    text = PAGES["plan"][0]
    b = gllib.budget(CORE, SETS)
    for key in ("minimum", "full"):
        s = b["schedules"][key]
        row = f"| {s['sets']} | {s['labels']:,} | {s['hours']:.2f} | {s['reshow_hours']:.2f} | {s['clock_hours']} | {s['weeks']['2h']} | {s['weeks']['5h']} | {s['weeks']['10h']} |"
        assert row in text, row


def test_first_hours_follow_the_order_and_stop_at_ten():
    block = gen_doc.first_hours(D, limit=10.0)
    ids = re.findall(r"\*\*(GS-[A-Z]{3}-\d\d) ", block)
    order = [s["id"] for s in D["budget"]["sets"]]
    assert ids == order[:len(ids)] and len(ids) >= 2
    done = [s for s in D["budget"]["sets"] if not s["dropped"] and s["clock_hours_to_here"] <= 10.0]
    assert len(ids) == len(done) + 1 and "% done" in block


def test_order_table_holds_all_sets_in_order():
    text = gen_doc.order_table(D)
    rows = [ln for ln in text.splitlines() if re.match(r"^\| \d+ \| GS-", ln)]
    assert [int(r.split("|")[1]) for r in rows] == list(range(1, len(SETS) + 1))


def test_worked_example_is_computed_and_equals_the_examined_numbers():
    text = gen_doc.worked_example(D)
    k04 = next(r for r in CORE["statistics"]["round_numbers_examined"]["rows"] if r["where"].startswith("K04"))
    inside, across = k04["checks"][0]["expect"], k04["checks"][1]["expect"]
    assert f"= {inside['n_eff']:g}." in text and f"Tolerance supported: {inside['tolerance_supported']:g}." in text
    assert f"Effective n = {across['n_eff']:g}." in text and f"{across['tolerance_supported']:g}" in text
    assert f"{round(100 * k04['checks'][2]['expect'])} % of runs" in text
    assert power.design_effect(2, gllib.P("icc_same_possession", CORE)) == pytest.approx(1.2)


def test_traceability_table_has_a_line_for_every_served_row_and_test():
    text = gen_doc.traceability(D)
    for r in SETS.values():
        for t in r["statistic"]["tests"]:
            assert t.get("serves") or t.get("build_layer"), (r["id"], t["name"])
            for i in t.get("serves") or []:
                assert f"| {i} | {r['id']} | {gen_doc.esc(t['name'])} |" in text


def test_follow_ups_and_cut_list_are_on_the_page():
    text = PAGES["plan"][0]
    for r in CORE["follow_ups"]["rows"]:
        assert f"| {r['id']} |" in text and gen_doc.esc(r["proposed"]) in text
    for c in CORE["budget"]["cut_list"]["cuts"]:
        assert f"| {c['id']} |" in text


# ------------------------------------------------------------------------------------------------------ the guide page
def test_guide_says_it_is_a_draft_and_has_one_chapter_per_set_in_labelling_order():
    text = PAGES["guide"][0]
    assert "draft" in text[:300].lower()
    heads = re.findall(r"^## Chapter (\d+)\. .* \((GS-[A-Z]{3}-\d\d)\)$", text, re.M)
    by_order = [r["id"] for r in sorted(SETS.values(), key=lambda r: r["order"])]
    assert [h[1] for h in heads] == by_order
    assert [int(h[0]) for h in heads] == list(range(1, len(SETS) + 1))


def test_guide_carries_the_owner_rules_first():
    text = PAGES["guide"][0]
    assert text.index("## 1. General rules") < text.index("## 5. The chapters")
    for gp, r in GUIDE["general_rules"].items():
        assert gp in text and gen_doc.esc(r["rule"]) in text
    names = [r["name"] for r in GUIDE["general_rules"].values()]
    for must in ("Control first", "The final ruling", "Live main-camera footage only", "See the outcome before you label"):
        assert must in names


def test_guide_chapters_show_rules_edge_cases_examples_and_what_to_skip():
    text = PAGES["guide"][0]
    for key, ch in GUIDE["chapters"].items():
        for item in ch["rules"] + ch["edge_cases"] + ch["examples"]:
            assert gen_doc.esc(item) in text, (key, item[:40])
        for x in SETS[key]["exclusions"]:
            assert gen_doc.esc(x) in text


def test_guide_never_shows_what_a_record_forbids_as_a_pre_label():
    text = PAGES["guide"][0]
    scr = text[text.index("(GS-TAC-02)"):]
    scr = scr[:scr.index("## Chapter", 10)]
    assert "nobody for the tag fields" in scr      # AI pre-fill of screens failed its pilot: nothing is pre-filled
    for key, r in SETS.items():
        for never in r["pre_label"].get("never") or []:
            assert gen_doc.esc(never) in text


def test_guide_uses_no_face_and_no_health_labels():
    text = PAGES["guide"][0]
    assert "No face is used, cropped or stored" in text and "No label describes health, injury or race" in text
    card = text[text.index("(GS-VIS-06)"):]
    end = card.index("## Chapter", 10) if "## Chapter" in card[10:] else len(card)   # the dropped set is the last chapter
    assert "No protective equipment of any kind is labelled" in card[:end]


# -------------------------------------------------------------------------------------------------- lint of the guide
def _guide_problems(guide):
    problems = []
    gllib.validate_guide(CORE, guide, problems)
    return problems


def test_guide_text_is_valid():
    assert _guide_problems(GUIDE) == []
    assert set(GUIDE["chapters"]) == set(CORE["set_index"]["sets"])


def test_guide_lint_catches_a_missing_and_an_unknown_chapter():
    g = copy.deepcopy(GUIDE)
    g["chapters"]["no_such_set"] = g["chapters"].pop("screens")
    p = _guide_problems(g)
    assert any("set screens has no chapter" in x for x in p) and any("no_such_set" in x for x in p)


def test_guide_lint_catches_a_thin_chapter_a_dead_file_and_a_dead_rule():
    g = copy.deepcopy(GUIDE)
    g["chapters"]["turnovers"]["edge_cases"] = ["only one"]
    g["chapters"]["turnovers"]["refs"].append("config/gold_v1/no_such_file.yaml")
    g["chapters"]["turnovers"]["rules"].append("See GP-99 and GS-TAC-77.")
    p = _guide_problems(g)
    assert any("edge_cases needs at least 2" in x for x in p)
    assert any("no_such_file.yaml" in x for x in p)
    assert any("GP-99" in x for x in p) and any("GS-TAC-77" in x for x in p)


def test_guide_lint_catches_rule_ids_out_of_order():
    g = copy.deepcopy(GUIDE)
    g["general_rules"]["GP-77"] = g["general_rules"].pop("GP-03")
    assert any("GP-01.. in order" in x for x in _guide_problems(g))


def test_follow_up_lint_catches_bad_ids_kinds_and_questions():
    core = copy.deepcopy(CORE)
    core["follow_ups"]["rows"][0]["id"] = "FU-99"
    core["follow_ups"]["rows"][1]["kind"] = "wish"
    core["follow_ups"]["rows"][2]["question"] = "OQ-GL-999"
    del core["follow_ups"]["rows"][3]["proposed"]
    p = gllib.validate(core, SETS, hygiene=False)
    assert any("FU-01.. in order" in x for x in p) and any("kind must be" in x for x in p)
    assert any("OQ-GL-999" in x for x in p) and any("no proposed" in x for x in p)


def test_every_author_question_has_an_id_a_question_and_an_answer():
    qs = gllib.author_questions()
    # OQ-V7 and OQ-V8 were opened by the review of 4 Dec 2026
    assert sum(1 for q in qs if q.startswith("OQ-V")) == 8 and sum(1 for q in qs if q.startswith("OQ-S")) == 7
    assert sum(1 for q in qs if q.startswith("OQ-T")) == 12
    assert all(q["status"] in gllib.QUESTION_STATES and q["recommended"] for q in CORE["open_questions"])
    # the 19 questions of 2 Dec are answered (the owner's yes of 3 Dec); only questions opened on 4 Dec are open,
    # and of those five one is answered since 11 Dec 2026 (OQ-GL-21, pack 0.1.2)
    assert all(q["status"] != "open" and q["answered"] == "2026-12-03" for q in CORE["open_questions"][:19])
    later = CORE["open_questions"][19:]
    assert [q["id"] for q in later] == [f"OQ-GL-{i}" for i in range(20, 25)] and all(q["opened"] == "2026-12-04" for q in later)
    assert [(q["id"], q["answered"]) for q in later if q["status"] != "open"] == [("OQ-GL-21", "2026-12-11")]
    assert all(q["status"] == "open" for q in later if q["id"] != "OQ-GL-21")


# ------------------------------------------------------------------------------------------------------------ hygiene
@needs_research
@pytest.mark.parametrize("page", gen_doc.PAGES)
def test_pages_hold_no_private_key_and_no_game_date(page):
    text = PAGES[page][0]
    for k in RESEARCH["pool_keys"]:
        assert not k or k not in text
    for dte in set(RESEARCH["pool_dates"]):
        assert not dte or dte not in text


@pytest.mark.parametrize("page", gen_doc.PAGES)
def test_pages_hold_no_clip_path_no_feet_and_games_by_code_only(page):
    text = PAGES[page][0]
    for rx, _ in gllib.FORBIDDEN_TEXT:
        assert not rx.search(text)
    assert not gen_doc.FEET_RE.search(text)
    assert not re.search(r"MSU-Alpha-3-private/work/(review_tool|pipeline)", text)
