"""The freeze-exit pack (config/freeze_exit.yaml) is well formed and bound to its checker.

No private data is needed. The tools are loaded by file path under names of their own, so this folder never
puts tools/specgen/freeze_exit on sys.path (its check.py shares a file name with the named-spot checker).
"""
import importlib.util
import inspect
import json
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


fx = _load("freeze_exit_check", "tools/specgen/freeze_exit/check.py")
felib = fx.felib
PACK = felib.load_yaml(ROOT / felib.PACK)
ITEMS = felib.items(PACK)
BY_ID = {iid: it for iid, _, it in ITEMS}


def test_header():
    assert PACK["pack"] == "freeze_exit"
    assert str(PACK["version"]) == "0.1.0"
    assert PACK["date"] == "2026-12-03"
    assert PACK["status"] == "proposal"
    assert PACK["baseline"] == "8 of 8"
    assert "lifted" in PACK["state_at_writing"]
    for key in ("principles", "how_to_read", "packs", "change_sets", "harnesses", "waits", "exit_sequence", "first_week", "cut", "journal"):
        assert PACK.get(key), key
    assert len(PACK["principles"]) >= 5


def test_sections_a_to_j():
    assert list(PACK["sections"]) == list(felib.SECTIONS)
    for letter, sec in PACK["sections"].items():
        assert sec["title"] and sec["intent"] and sec["items"], letter


def test_every_item_has_the_required_keys():
    for iid, _, it in ITEMS:
        missing = [k for k in felib.REQUIRED_KEYS if k not in it]
        assert not missing, f"{iid} lacks {missing}"
        assert it["owner"] in felib.OWNERS, iid
        assert it["kind"] in felib.KINDS, iid
        assert it["status"] in felib.STATUSES, iid
        assert isinstance(it["blocking"], bool), iid
        assert isinstance(it["depends_on"], list), iid
        assert it["check"]["type"] in ("auto", "manual"), iid
        assert str(it["check"].get("how") or "").strip(), f"{iid} does not say how it is checked"
        for k in ("statement", "why", "effort", "evidence"):
            assert isinstance(it[k], str) and it[k].strip(), f"{iid} {k}"


def test_a_statement_is_one_sentence_that_is_true_or_false():
    for iid, _, it in ITEMS:
        s = it["statement"]
        assert s.endswith("."), iid
        assert "?" not in s, iid
        assert len(s) <= 260, f"{iid}: {len(s)} characters"


def test_ids_are_unique_and_gap_free_per_section():
    seen = {}
    for iid, letter, _ in ITEMS:
        m = felib.ITEM_RE.match(iid)
        assert m, iid
        assert m.group(1) == letter, f"{iid} sits in section {letter}"
        seen.setdefault(letter, []).append(int(m.group(2)))
    assert len(BY_ID) == len(ITEMS)
    for letter, nums in seen.items():
        assert nums == list(range(1, len(nums) + 1)), f"section {letter}: {nums}"


def test_depends_on_resolves_and_has_no_cycle():
    for iid, _, it in ITEMS:
        for d in it["depends_on"]:
            assert d in BY_ID, f"{iid} depends on unknown {d}"
            assert d != iid
    state = {}

    def visit(i, trail):
        if state.get(i) == 2:
            return
        assert state.get(i) != 1, f"cycle: {' -> '.join(trail + [i])}"
        state[i] = 1
        for d in BY_ID[i]["depends_on"]:
            visit(d, trail + [i])
        state[i] = 2
    for iid in BY_ID:
        visit(iid, [])


def test_blocking_items_say_what_they_block_and_the_others_say_when():
    for iid, _, it in ITEMS:
        if it["blocking"]:
            assert str(it.get("blocks") or "").strip(), f"{iid} is blocking and names no build step"
        else:
            assert str(it.get("when") or "").strip(), f"{iid} is not blocking and names no day or milestone"


def test_a_blocking_item_never_waits_on_one_that_may_slip():
    for iid, _, it in ITEMS:
        if it["blocking"]:
            for d in it["depends_on"]:
                assert BY_ID[d]["blocking"] or BY_ID[d]["status"] == "done", f"{iid} (blocking) depends on {d} (not blocking)"


def test_every_auto_item_has_a_check_and_every_check_has_an_item():
    used = set()
    for iid, _, it in ITEMS:
        chk = it["check"]
        if chk["type"] != "auto":
            assert "fn" not in chk, f"{iid} is manual and names a check"
            continue
        fn = fx.CHECKS.get(chk.get("fn"))
        assert fn is not None, f"{iid}: no check named {chk.get('fn')} in check.py"
        used.add(chk["fn"])
        params = inspect.signature(fn).parameters
        for a in chk.get("args") or {}:
            assert a in params, f"{iid}: {chk['fn']} takes no argument {a}"
        for name, p in list(params.items())[1:]:
            if p.default is inspect.Parameter.empty:
                assert name in (chk.get("args") or {}), f"{iid}: {chk['fn']} needs {name}"
    assert used == set(fx.CHECKS), f"checks with no item: {sorted(set(fx.CHECKS) - used)}"


def test_manual_items_that_are_done_name_their_proof():
    for iid, _, it in ITEMS:
        if it["check"]["type"] == "manual" and it["status"] == "done":
            assert re.search(r"[\w/]+\.(md|yaml|json|csv)", it["evidence"]), f"{iid} is done with no file as evidence"


def test_decisions_for_aldemir_carry_a_recommended_answer_and_what_it_unblocks():
    n = 0
    for iid, letter, it in ITEMS:
        if letter == "B" and it["check"]["type"] == "manual":
            n += 1
            assert str(it.get("recommended") or "").strip(), iid
            assert isinstance(it.get("unblocks"), list), iid
            for u in it["unblocks"]:
                assert u in BY_ID, f"{iid} unblocks unknown {u}"
    assert n >= 10


def test_risks_say_why_acceptable_and_what_reopens_them():
    for iid, letter, it in ITEMS:
        if letter == "J":
            assert str(it.get("acceptable_because") or "").strip(), iid
            assert str(it.get("reopens_when") or "").strip(), iid


def test_section_i_maps_every_p0_step():
    text = " ".join(it["statement"] for iid, letter, it in ITEMS if letter == "I")
    for n in range(1, 11):
        assert re.search(rf"\bP0\.{n}\b", text), f"P0.{n} has no first task"
    assert "P0m" in text


def test_exit_sequence_and_first_week_point_at_items():
    steps = PACK["exit_sequence"]["steps"]
    assert [s["step"] for s in steps] == list(range(1, len(steps) + 1))
    for s in steps:
        assert s["who"] in felib.OWNERS and s["what"].strip() and s["items"]
        for i in s["items"]:
            assert i in BY_ID, f"step {s['step']}: {i}"
    days = {k: v for k, v in PACK["first_week"].items() if k != "note"}
    flat = [i for v in days.values() for i in v]
    assert len(flat) == len(set(flat)), "an item is planned on two days"
    for i in flat:
        assert i in BY_ID, i
    for iid, _, it in ITEMS:      # every blocking item is in the sequence, whatever its status today
        if it["blocking"]:
            assert any(iid in s["items"] for s in steps), f"{iid} blocks and is in no step of the exit sequence"


def test_packs_block_points_at_real_files():
    ctx = fx.Ctx()
    packs = PACK["packs"]
    assert sorted(s["baseline"] for s in packs.values()) == list(range(1, 8))
    for name, spec in packs.items():
        assert felib.pack_files(ctx, spec), f"{name}: no pack file"
        if spec.get("version_from"):
            assert (ROOT / spec["version_from"]).exists(), name
        for cmd in (spec.get("lint") or []) + (spec.get("page_checks") or []):
            assert (ROOT / cmd[0]).exists(), f"{name}: {cmd[0]}"
        for f in (spec.get("pages") or []) + (spec.get("results") or []):
            assert (ROOT / f).exists(), f"{name}: {f}"


def test_change_sets_block_lists_every_change_set_once_in_order():
    cs = PACK["change_sets"]
    assert [c["order"] for c in cs] == list(range(1, len(cs) + 1))
    on_disk = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "schema").glob("*changes*.yaml"))
    assert sorted(c["file"] for c in cs) == on_disk


def test_harness_block_is_consistent():
    h = PACK["harnesses"]
    assert h["rule"].strip()
    for folder, spec in h["folders"].items():
        assert (ROOT / folder).is_dir(), folder
        assert spec["class"] in h["classes"], folder
        for name, f in (spec.get("files") or {}).items():
            assert f["class"] in h["classes"], f"{folder}/{name}"
            assert (ROOT / folder / name).exists(), f"{folder}/{name}"


def test_waits_block():
    rows = PACK["waits"]
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert r["owner"] in felib.OWNERS and r["what"] and r["settles"], r["id"]
        assert not str(r["needed_by"]).upper().startswith("P0"), f"{r['id']} is needed inside P0"


def test_statuses_are_written_in_place_and_nothing_else_changes():
    text = (ROOT / felib.PACK).read_text(encoding="utf-8")
    same = felib.set_statuses(text, {iid: it["status"] for iid, _, it in ITEMS})
    assert same == text
    target = ITEMS[0][0]
    other = "not_applicable"
    changed = felib.set_statuses(text, {target: other})
    diff = [(a, b) for a, b in zip(text.split("\n"), changed.split("\n")) if a != b]
    assert len(diff) == 1 and diff[0][1].strip() == f"status: {other}"
    assert felib.items(felib.yaml.safe_load(changed))[0][2]["status"] == other


def test_auto_statuses_in_the_pack_are_those_of_the_last_checker_run():
    path = ROOT / fx.STATUS_JSON
    if not path.exists():
        pytest.skip("no checker run recorded yet")
    run = json.loads(path.read_text(encoding="utf-8"))
    assert run["pack"] == "freeze_exit" and run["version"] == str(PACK["version"])
    assert set(run["items"]) == set(BY_ID), "the last run and the pack do not hold the same items: run check.py --write --json"
    for iid, _, it in ITEMS:
        if it["check"]["type"] == "auto":
            assert it["status"] == run["items"][iid]["status"], f"{iid}: run check.py --write --json"
            assert it["status"] in ("done", "open"), iid
    assert set(run["packs"]) == set(PACK["packs"])


def test_this_baseline_holds_nothing_private():
    files = [felib.PACK, "tools/specgen/freeze_exit/check.py", "tools/specgen/freeze_exit/felib.py",
             "tools/specgen/freeze_exit/gen_doc.py", "tools/specgen/freeze_exit/doc_template.md",
             "tests/freeze_exit/test_freeze_exit_spec.py", "tests/freeze_exit/test_freeze_exit_checks.py",
             "tests/freeze_exit/test_freeze_exit_doc.py"]
    if (ROOT / "docs/freeze_exit_checklist.md").exists():
        files.append("docs/freeze_exit_checklist.md")
    if (ROOT / fx.STATUS_JSON).exists():
        files.append(fx.STATUS_JSON)

    class Only(fx.Ctx):
        def tracked(self, with_untracked=False):
            return files
    ctx = Only()
    for kind in ("private_keys", "secrets", "abs_paths"):
        ok, detail = fx.tracked_scan(ctx, kind)
        assert ok, f"{kind}: {detail}"
