"""The page docs/freeze_exit_checklist.md is generated, complete and in step with the pack and the last checker run.

No private data is needed. The generator is loaded by file path under a name of its own: several tool folders
hold a gen_doc.py, and this folder is never put on sys.path.
"""
import copy
import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name, rel):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


gd = _load("freeze_exit_gen_doc", "tools/specgen/freeze_exit/gen_doc.py")
REFRESH = "run python tools/specgen/freeze_exit/check.py --write --json, then python tools/specgen/freeze_exit/gen_doc.py"


@pytest.fixture(scope="module")
def d():
    data = gd.load()
    if data["run"] is None:
        pytest.skip("no checker run recorded yet")
    return data


def part(text, start, end):
    return text.split(f"\n## {start}", 1)[-1].split(f"\n## {end}", 1)[0]


def test_page_on_disk_is_what_the_generator_writes(d):
    text, errs = gd.build(d)
    assert not errs, errs
    assert (ROOT / gd.PAGE).read_text(encoding="utf-8") == text, REFRESH


def test_header_prints_the_pack_and_the_run(d):
    text, _ = gd.build(d)
    head = "\n".join(text.split("\n")[:5])
    assert f"Version {d['pack']['version']}" in head and f"Date: {d['pack']['date']}" in head
    assert d["run"]["run"] in head and d["run"]["head"] in head


def test_every_item_has_one_row_in_its_section(d):
    text, _ = gd.build(d)
    body = part(text, "7. ", "8. ")
    for iid, letter, it in d["items"]:
        assert body.count(f"| {iid} |") == 1, iid
        row = next(line for line in body.split("\n") if line.startswith(f"| {iid} |"))
        assert it["status"].replace("_", " ") in row, iid
    for letter, sec in d["pack"]["sections"].items():
        assert f"### {letter}. {sec['title']}" in body


def test_verdict_counts_are_those_of_the_pack(d):
    text, _ = gd.build(d)
    lines = [x for x in part(text, "The verdict", "1. ").split("\n") if re.match(r"\d\. ", x)]
    assert len(lines) == 3
    blocking = [it for _, _, it in d["items"] if it["blocking"] and it["status"] != "done"]
    if blocking:
        assert f"**{len(blocking)} blocking items are open**" in lines[0]
        for owner, name in gd.OWNER_NAME.items():
            n = sum(it["owner"] == owner for it in blocking)
            if n:
                assert re.search(rf"\b{n} for (the )?{name}", lines[0]), (owner, n)
    assert lines[2].startswith("3. **Next action")


def test_his_blocking_items_are_questions_with_a_box_and_the_minutes(d):
    text, _ = gd.build(d)
    sec1 = part(text, "1. ", "2. ")
    mine = gd.his_blocking(d)
    for iid, it in mine:
        line = next(x for x in sec1.split("\n") if f"**{iid}**" in x)
        assert line.startswith("- [ ] "), iid
        assert it.get("ask"), f"{iid} blocks on him and has no line for him"
        assert gd.minutes(it) is not None, f"{iid} blocks on him and is not timed"
    if mine:
        assert f"Total: {gd.dur(sum(gd.minutes(it) for _, it in mine))} for {len(mine)} item" in sec1
        order = [gd.group_of(iid[3], it) for iid, it in mine]
        titles = [t for t in gd.GROUPS if f"**{t}**" in sec1]
        assert titles == [gd.GROUPS[n] for n in sorted(set(order))]
    else:
        assert "Nothing blocks on you today." in sec1
    for iid, _, it in d["items"]:          # nothing of another owner, and nothing done, is put in front of him
        if f"**{iid}**" in sec1:
            assert gd.is_his(it) and it["blocking"] and gd.is_open(it), iid


def test_everything_else_that_costs_him_time_is_in_section_2(d):
    text, _ = gd.build(d)
    sec2 = part(text, "2. ", "3. ")
    for iid, it in gd.his_other(d):
        assert f"| {iid}" in sec2, iid
    for iid, _, it in d["items"]:
        if it.get("asked_in"):
            assert f"also closes {iid}" in text or not gd.is_open(it), iid
        if it["owner"] == "aldemir" and gd.is_open(it) and not it.get("asked_in"):
            assert it.get("ask"), f"{iid} is his and open, and has no line for him"


def test_waits_sequence_first_week_risks_and_journal_are_complete(d):
    text, _ = gd.build(d)
    for w in d["pack"]["waits"]:
        assert f"| {w['id']} |" in part(text, "4. ", "5. ")
    seq = part(text, "8. ", "9. ")
    for s in d["pack"]["exit_sequence"]["steps"]:
        assert f"| {s['step']} | " in seq
    risks = part(text, "10. ", "11. ")
    for iid, letter, it in d["items"]:
        if letter == "J":
            assert f"| {iid} |" in risks
    for j in d["pack"]["journal"]:
        assert f"**{j['date']}, version {j['version']}" in part(text, "12. ", "Commands")


def test_minutes_and_durations():
    m = gd.minutes
    assert m({"effort": "3 min"}) == 3
    assert m({"effort": "1 h to read the guide"}) == 60
    assert m({"effort": "2 min to answer; 10 min to send"}) == 12
    assert m({"effort": "none for Aldemir"}) is None
    assert m({"effort": "his recording time for two or three games"}) is None
    assert [gd.dur(x) for x in (None, 5, 60, 86, 206)] == ["not timed", "5 min", "1 h", "1 h 26 min", "3 h 26 min"]


def test_cells_cannot_break_a_table_or_hide_text():
    assert gd.esc("a|b\nc <date> run_*.json") == "a\\|b c &lt;date> run_\\*.json"


def test_a_stale_run_is_refused(d):
    stale = copy.deepcopy(d)
    iid = next(i for i, _, it in stale["items"] if it["check"]["type"] == "auto")
    stale["run"]["items"][iid]["status"] = "open" if stale["run"]["items"][iid]["status"] == "done" else "done"
    text, errs = gd.build(stale)
    assert text == "" and any(iid in e for e in errs)
    gone = copy.deepcopy(d)
    gone["run"]["items"].pop(iid)
    assert gd.build(gone)[1]
    none = dict(d, run=None)
    assert "does not exist" in gd.build(none)[1][0]


def test_when_nothing_blocks_on_him_the_page_says_so(d):
    calm = copy.deepcopy(d)
    for iid, _, it in calm["items"]:
        if gd.is_his(it) and it["blocking"]:
            it["status"] = "done"
            calm["run"]["items"][iid]["status"] = "done"
    assert gd.his_list(calm) == "Nothing blocks on you today."
    assert "nothing blocks on you" in gd.verdict(calm) or "Every blocking item is done" in gd.verdict(calm)


def test_nothing_about_another_pack_is_typed_into_the_template_or_the_generator():
    for rel in ("tools/specgen/freeze_exit/doc_template.md", "tools/specgen/freeze_exit/gen_doc.py"):
        body = (ROOT / rel).read_text(encoding="utf-8")
        assert not re.search(r"\b\d+\.\d+\.\d+\b", body), f"{rel} holds a version number"
        assert not re.search(r"\b(identity|views|gold|named.spots|live.state|platform)\b[^\n]{0,40}\b(accepted|passes|failed)\b", body), rel


def test_the_page_holds_no_local_path_and_no_private_key_shape(d):
    text, _ = gd.build(d)
    assert not gd.LOCAL_PATH_RE.search(text)
    for shape in d["pack"]["private_shapes"]:
        assert not re.search(shape, text)
    assert "{{" not in text
