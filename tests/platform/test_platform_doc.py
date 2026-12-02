"""The generated texts of baseline 6 (the page, the README of the results folder, the inbox file) and the rule that
every entry of the change set says why and names the requirement rows it serves."""
from __future__ import annotations

import copy
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "platform"))

import dplib as D  # noqa: E402
import gen_doc  # noqa: E402

DOC = gen_doc.Doc()
PAGE = gen_doc.PAGE.read_text(encoding="utf-8")
README = gen_doc.README.read_text(encoding="utf-8")
INBOX = gen_doc.INBOX.read_text(encoding="utf-8")


def test_gen_doc_check_passes():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "specgen" / "platform" / "gen_doc.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_three_texts_carry_everything_and_no_placeholder():
    assert DOC.checks(PAGE, README, INBOX) == []
    for item in D.ITEMS:
        for r in DOC.items[item]["requirements"]:
            assert f"| {r['id']} | {r['tier']} |" in PAGE and f"| {r['id']} | {r['tier']} |" in INBOX
        for aid in DOC.items[item]["acceptance"]:
            assert f"| {aid} |" in PAGE
        for name in DOC.items[item]["params"]:
            assert f"| `{name}` |" in PAGE
        for t in DOC.items[item]["schemas"]["tables"]:
            assert f"| `{t}` |" in PAGE


def test_the_page_stays_under_the_render_limit():
    assert len(PAGE.encode()) <= gen_doc.MAX_PAGE_BYTES < 500 * 1024


def test_the_page_opens_with_the_four_items_and_the_rows_not_met():
    top = PAGE[: PAGE.index("## 2. How the four fit together")]
    for item in D.ITEMS:
        assert gen_doc.ITEM_TITLE[item] in top and gen_doc.ITEM_ROW[item] in top
        assert gen_doc.esc(DOC.items[item]["summary"]["proved"]) in top
    for _, aid, a in DOC.acc_rows():
        assert (f"| {aid} |" in top) == (a["status"] != "met")
    a = D.acceptance_counts(DOC.pack)
    assert f"{a['met']} met, {a['failed']} failed and kept as failed, {a['not_yet_testable']} not yet testable" in top


def test_a_failed_row_is_never_shown_as_met():
    for _, aid, a in DOC.acc_rows():
        row = next(line for line in PAGE.split("\n") if line.startswith(f"| {aid} | ") and line.count("|") > 8)
        assert f"| {gen_doc.STATUS_WORD[a['status']]} |" in row
        if a["status"] == "failed":
            assert gen_doc.esc(a["failure_note"]) in row


def test_requirement_rows_are_in_the_format_of_the_live_doc():
    assert "| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |" in PAGE
    for rid in DOC.pack["requirement"]["live_rows"]:
        assert re.search(rf"^\| {rid} \| Shall \| \*\*Priority\.\*\* ", PAGE, re.M), rid
        assert re.search(rf"^\| {rid} \| Shall \| \*\*Priority\.\*\* ", INBOX, re.M), rid
    for _, r in DOC.req_rows():
        line = next(x for x in INBOX.split("\n") if x.startswith(f"| {r['id']} | {r['tier']} |"))
        assert len(re.findall(r"(?<!\\)\|", line)) == 9
        assert line.rstrip().endswith("|") and "013 (" in line


def test_every_open_question_has_a_recommended_answer_on_the_page_and_in_the_inbox():
    qs = DOC.questions()
    assert len({q["id"] for _, q in qs}) == len(qs) >= 20
    for _, q in qs:
        assert q["recommended"].strip()
        assert gen_doc.esc(q["recommended"]) in PAGE and gen_doc.esc(q["recommended"]) in INBOX


def test_every_number_of_the_fit_section_comes_from_a_results_file():
    T, V, L, Q = (DOC.res[k] for k in ("team_neutral", "pbp_versions", "lineage", "query_layer"))
    fit = PAGE[PAGE.index("## 2. How the four fit together"): PAGE.index("## 3. Rules shared by all four items")]
    for x in (T["totals"]["inputs"]["transitions"], T["totals"]["inputs"]["segments"], V["versions"]["play_rows"], Q["lake"]["partitions"],
              Q["reference_check"]["second_computation"]["n_rows"], L["sample_test"]["sampled"], V["old_version"]["old_files_checked"]):
        assert f"{x:,}" in fit
    for st in DOC.items["lineage"]["stage_graph"]["stages"]:
        assert f"| `{st['id']}` |" in fit
    assert "made-up" in fit.lower() and "licensed" in fit


def test_the_checks_catch_a_text_that_lost_something():
    rid = DOC.items["lineage"]["requirements"][0]["id"]
    assert any(f"requirement row {rid} missing" in e for e in DOC.checks(PAGE.replace(f"| {rid} | Shall |", "| R | Shall |"), README, INBOX))
    assert any("acceptance row ACC-DP-TN-4 missing" in e for e in DOC.checks(PAGE.replace("| ACC-DP-TN-4 |", "| ACC |"), README, INBOX))
    assert any("ACC-DP-LN-9 is not met and is not shown" in e for e in DOC.checks(PAGE, README.replace("| ACC-DP-LN-9 |", "| ACC |"), INBOX))
    assert any("param id_hex_len missing" in e for e in DOC.checks(PAGE.replace("| `id_hex_len` |", "| `x` |"), README, INBOX))
    assert any("algorithm ALG-PV-4 missing" in e for e in DOC.checks(PAGE.replace("<b>ALG-PV-4. ", "<b>ALG. "), README, INBOX))
    assert any("open question OQ-DP-X-2 missing" in e for e in DOC.checks(PAGE, README, INBOX.replace("**OQ-DP-X-2.**", "**OQ.**")))
    assert any("placeholder left" in e for e in DOC.checks(PAGE + "\n{{MISSING}}\n", README, INBOX))
    assert any("more than" in e for e in DOC.checks(PAGE + "x" * gen_doc.MAX_PAGE_BYTES, README, INBOX))
    assert any("has no heading" in e for e in DOC.checks(PAGE + "\n[x](#no-such-heading)\n", README, INBOX))
    assert any("digit string of 9 or more" in e for e in DOC.checks(PAGE, README + "\ngame 401234567\n", INBOX))
    assert any("absolute path of a user" in e for e in DOC.checks(PAGE, README, INBOX + "\nsee /Users/someone/file\n"))
    assert any("a length in feet" in e for e in DOC.checks(PAGE + "\nthe line is 22 feet away\n", README, INBOX))
    assert any("cells, its header" in e for e in DOC.checks(PAGE.replace("| ACC-DP-TN-2 |", "| ACC-DP-TN-2 | x |", 1), README, INBOX))


def test_prose_from_the_pack_cannot_break_a_table_or_vanish_as_a_tag():
    assert gen_doc.esc("a | b <lake>/x *_home $f_ and _away") == "a \\| b &lt;lake>/x \\*\\_home \\$f\\_ and \\_away"
    assert gen_doc.esc("team_id stays") == "team_id stays"
    assert gen_doc.slug("2.1 The path of a row") == "21-the-path-of-a-row"
    for text in (PAGE, README, INBOX):
        body = re.sub(r"```.*?```", "", text, flags=re.S)
        body = re.sub(r"`[^`\n]*`", "", body)
        assert not re.search(r"<(?!/?details>|/?summary>|/?b>|br>)", body), re.search(r"<(?!/?details>|/?summary>|/?b>|br>).{0,40}", body).group(0)


def test_the_public_texts_hold_no_private_name():
    games = D.discover_games()
    if not games:
        pytest.skip("private data absent")
    forbidden = set()
    for g in games:
        forbidden.add(str(g.cbbd_game_id))
        rec = g.load_record() or {}
        for k in ("homeTeam", "awayTeam"):
            if isinstance(rec.get(k), str) and len(rec[k]) > 5:
                forbidden.add(rec[k])
    forbidden.discard("None")
    for name, text in (("page", PAGE), ("readme", README), ("inbox", INBOX)):
        for f in forbidden:
            if f.lower() in ("michigan state",):
                continue
            assert not re.search(rf"(?<![A-Za-z0-9]){re.escape(f)}(?![A-Za-z0-9])", text), f"{name} holds a private name or id"


# ---------------------------------------------------------------------------------- the change set says why
def _problems(changes):
    return D.validate(DOC.pack, changes, final=True)


def test_the_change_set_passes_and_every_entry_says_why_and_what_it_serves():
    ch = DOC.changes
    assert _problems(ch) == []
    for t, spec in ch["new_tables"].items():
        assert spec["why"].strip() and spec["requirements"], t
    for v, spec in ch["views"].items():
        assert spec["why"].strip() and spec["requirements"], v
    for block in ("harness_proposals", "state_machine_proposals"):
        for e in ch[block]:
            assert e["requirements"] and e["change"].strip(), e["id"]
    pack_rows = {r["id"] for _, r in DOC.req_rows()}
    named = {rid for _, rid in D.change_requirement_ids(ch)}
    assert {r for r in named if r.startswith("N-")} <= pack_rows
    assert set(DOC.pack["requirement"]["live_rows"]) <= named


@pytest.mark.parametrize("mutate, expect", [
    (lambda c: c["new_tables"]["pbp_plays"].pop("why"), "new_tables.pbp_plays: why is missing"),
    (lambda c: c["views"]["v_event"].pop("why"), "views.v_event: why is missing"),
    (lambda c: c["views"]["focus_game"].pop("requirements"), "views.focus_game: requirements is missing"),
    (lambda c: c["harness_proposals"][0].pop("requirements"), "harness_proposals.HP-1: requirements is missing"),
    (lambda c: c["state_machine_proposals"][3].__setitem__("requirements", ["SY-06"]), "requirement id SY-06 is not R-XX-nn or N-XX-nn"),
    (lambda c: c["views"]["v_lineage"].__setitem__("requirements", ["N-AS-99"]), "N-AS-99 is not a requirement row of the pack"),
    (lambda c: c["team_neutral"].pop("requirements"), "team_neutral: requirements is missing"),
    (lambda c: c["team_neutral"]["other_renames"]["state_frame"][0].pop("why"), "other_renames.state_frame.margin: needs to and why"),
    (lambda c: c["follow_ups"][0].pop("owner"), "follow_ups.FU-1: owner is missing"),
])
def test_the_lint_catches_a_change_without_a_why_or_a_row(mutate, expect):
    ch = copy.deepcopy(DOC.changes)
    mutate(ch)
    assert any(expect in p for p in _problems(ch)), _problems(ch)[:5]
