"""Lint of the cross-family ownership table (config/movement_grammar/ownership.yaml).

One owner per event kind and per item id across the eight movement-grammar families (foundation audit of 11 Nov
2026: MB-04, MB-10, MB-15, MO-03, MO-05, MO-06, MO-08, MD-01, MD-03, MD-04, MD-08). The lint fails when
  - two families emit the same kind, or a detector module emits a kind the table gives to another family or to nobody;
  - an item id is defined in two family files without an entry in the table;
  - a number marked same_as differs from the owner's number;
  - a reserved token is used with a second meaning.
The static checks read the YAML files and the detector sources; tests/movement/conftest.py adds the run-time check
(every event a detector builds in any movement test must be of a kind registered to its family).
"""
from __future__ import annotations

import ast
import os
import re
import shutil
import sys
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_k, "1")

import pytest  # noqa: E402
import yaml  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "movement"))
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "named_spots"))

import mvlib  # noqa: E402

GRAMMAR = ROOT / "config" / "movement_grammar"
DETECTORS = ROOT / "tools" / "specgen" / "movement" / "detectors"
FAMILIES = list(mvlib.FAMILIES)
PREFIX = {"ball_actions": "ba_", "bigs": "big_", "cuts": "cut_", "defense": "def_", "transition": "trn_",
          "screens": "scr_", "composition": "cmp_", "kinematics": "kin_"}


# --------------------------------------------------------------------------------------
# Lint functions (take paths, so the tests can run them on doctored copies)
# --------------------------------------------------------------------------------------
def load_family(family, grammar=GRAMMAR):
    return yaml.safe_load((Path(grammar) / f"{family}.yaml").read_text())


def items_of(family, grammar=GRAMMAR):
    return {it["id"]: it for it in load_family(family, grammar)["items"]}


def load_table(grammar=GRAMMAR):
    return mvlib.load_ownership(Path(grammar) / "ownership.yaml", refresh=True)


def lint_table(grammar=GRAMMAR):
    """Problems of the table itself: unknown owners, items that do not exist, broken variant links."""
    t = load_table(grammar)
    doc, out = t["doc"], []
    items = {f: items_of(f, grammar) for f in FAMILIES}
    for kind, e in doc["kinds"].items():
        fam = e.get("owner")
        if fam not in FAMILIES:
            out.append(f"kind {kind}: owner {fam!r} is not a family")
            continue
        if e.get("item") not in items[fam] and not str(e.get("item", "")).startswith("family:"):
            out.append(f"kind {kind}: item {e.get('item')!r} is not an item of {fam}")
        base = e.get("variant_of")
        if base is not None:
            b = doc["kinds"].get(base)
            if b is None:
                out.append(f"variant {kind}: base kind {base!r} is not registered")
            elif b["owner"] == fam:
                out.append(f"variant {kind}: base kind {base} has the same owner")
            else:
                it = items[fam].get(e.get("item"), {})
                want = f"{b['owner']}.{b['item']}"
                if it.get("variant_of") != want or not it.get("differs"):
                    out.append(f"variant {kind}: item {fam}.{e.get('item')} must carry variant_of {want} and differs")
            if not e.get("differs"):
                out.append(f"variant {kind}: no differs text in the table")
    for p in doc.get("kind_patterns", []):
        if p["owner"] not in FAMILIES:
            out.append(f"pattern {p['prefix']}: owner {p['owner']!r} is not a family")
    # back references in the family files agree with the table
    for fam in FAMILIES:
        for iid, it in items[fam].items():
            owns = it.get("owns_kind")
            for k in ([owns] if isinstance(owns, str) else owns or []):
                if t["kinds"].get(k) != fam:
                    out.append(f"{fam}.{iid}: owns_kind {k} but the table says {t['kinds'].get(k)!r}")
            if it.get("variant_of"):
                f2, i2 = it["variant_of"].split(".", 1)
                if f2 not in FAMILIES or i2 not in items[f2]:
                    out.append(f"{fam}.{iid}: variant_of {it['variant_of']} does not exist")
                elif f2 == fam:
                    out.append(f"{fam}.{iid}: variant_of points into its own family")
            if it.get("component_of"):
                f2, i2 = it["component_of"].split(".", 1)
                if f2 not in FAMILIES or i2 not in items[f2]:
                    out.append(f"{fam}.{iid}: component_of {it['component_of']} does not exist")
    return out


def lint_item_ids(grammar=GRAMMAR):
    """An item id defined in more than one family file needs an entry: only family rule items may repeat."""
    t = load_table(grammar)
    allowed = t["doc"].get("family_rule_ids", {})
    where = {}
    for fam in FAMILIES:
        for iid, it in items_of(fam, grammar).items():
            where.setdefault(iid, []).append((fam, it))
    out = []
    for iid, lst in sorted(where.items()):
        fams = sorted(f for f, _ in lst)
        if len(fams) < 2:
            continue
        entry = allowed.get(iid)
        if entry is None:
            out.append(f"item id {iid} is defined in {fams} without an ownership entry")
            continue
        if sorted(entry["families"]) != fams:
            out.append(f"item id {iid}: table lists {sorted(entry['families'])}, files have {fams}")
        if iid in t["kinds"]:
            out.append(f"item id {iid} is a family rule id and also an event kind")
        for fam, it in lst:
            if it.get("level") != "rule":
                out.append(f"item id {iid} in {fam} is not a rule item (level {it.get('level')!r})")
    for iid, entry in allowed.items():
        if iid not in where or len(where[iid]) < 2:
            out.append(f"family_rule_ids lists {iid}, which is no longer defined in two families")
    return out


def _kind_literals(src):
    """String literals passed as the kind of an event in one detector module -> {(literal, line)}.

    An event is built by Event(kind, ...) or through a module helper that forwards one of its parameters as the kind
    (found by following the calls, two levels deep). A conditional of two literals counts as both. Computed kinds
    (variables, f-strings) are not seen here; the run-time check in conftest.py covers them."""
    tree = ast.parse(src)
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    helpers = {"Event": 0}
    for _ in range(3):
        for name, fn in funcs.items():
            if name in helpers:
                continue
            params = [a.arg for a in fn.args.args]
            for c in ast.walk(fn):
                if isinstance(c, ast.Call) and getattr(c.func, "id", None) in helpers:
                    idx = helpers[c.func.id]
                    arg = c.args[idx] if len(c.args) > idx else next((k.value for k in c.keywords if k.arg == "kind"), None)
                    if isinstance(arg, ast.Name) and arg.id in params:
                        helpers[name] = params.index(arg.id)
                        break
    out = set()

    def lits(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if isinstance(node, ast.IfExp):
            return lits(node.body) + lits(node.orelse)
        return []

    for c in ast.walk(tree):
        if isinstance(c, ast.Call) and getattr(c.func, "id", None) in helpers:
            idx = helpers[c.func.id]
            arg = c.args[idx] if len(c.args) > idx else next((k.value for k in c.keywords if k.arg == "kind"), None)
            for s in lits(arg) if arg is not None else []:
                out.add((s, c.lineno))
    return out


def lint_emitted_kinds(grammar=GRAMMAR, detectors=DETECTORS):
    """Every kind a detector module names is registered to that module's family; nothing is named by two families."""
    t = load_table(grammar)
    out, seen = [], {}
    for fam in FAMILIES:
        src = (Path(detectors) / f"{fam}.py").read_text()
        if f'family_event("{fam}")' not in src:
            out.append(f"{fam}.py does not build its events through mvlib.family_event(\"{fam}\")")
        for kind, line in sorted(_kind_literals(src)):
            seen.setdefault(kind, set()).add(fam)
            owner = mvlib.kind_owner(kind, t)
            if owner is None:
                out.append(f"{fam}.py:{line} emits kind {kind!r}, which has no ownership entry")
            elif owner != fam:
                out.append(f"{fam}.py:{line} emits kind {kind!r}, owned by {owner}")
    for kind, fams in sorted(seen.items()):
        if len(fams) > 1:
            out.append(f"kind {kind!r} is emitted by {sorted(fams)}")
    # a kinds list in a family YAML (defense) names only kinds of that family
    for fam in FAMILIES:
        for iid, it in items_of(fam, grammar).items():
            for kind in it.get("kinds") or []:
                if mvlib.kind_owner(kind, t) != fam:
                    out.append(f"{fam}.{iid} lists kind {kind!r}, owned by {mvlib.kind_owner(kind, t)!r}")
    # naming rule for variants: own item name or the family prefix
    for kind, e in t["doc"]["kinds"].items():
        if e.get("variant_of") and not (kind.startswith(PREFIX[e["owner"]]) or kind == e["item"]):
            out.append(f"variant {kind}: expected the {e['owner']} prefix {PREFIX[e['owner']]!r}")
    return out


def _resolve(ref, grammar=GRAMMAR):
    """Value a same_as reference points at: family.item.param, family.shared_params.name, or path#dotted.key."""
    if "#" in ref:
        path, key = ref.split("#", 1)
        base = ROOT if Path(grammar) == GRAMMAR else Path(grammar).parents[1]
        node = yaml.safe_load((base / path).read_text())
        for part in key.split("."):
            node = node[part]
        return node
    fam, item, name = ref.split(".", 2)
    doc = load_family(fam, grammar)
    if item in ("shared_params", "globals"):
        node = doc[item] if item == "shared_params" else doc[item]["params"]
        return node[name]["value"]
    it = {i["id"]: i for i in doc["items"]}[item]
    if name in (it.get("params") or {}):
        return it["params"][name]["value"]
    return it[name]  # an item field such as min_duration_s


def same_as_locks(grammar=GRAMMAR):
    """Every (where, value, reference, scale) marked same_as in the family files."""
    out = []
    for fam in FAMILIES:
        doc = load_family(fam, grammar)
        blocks = [(f"{fam}.{it['id']}", it.get("params") or {}) for it in doc["items"]]
        if isinstance(doc.get("shared_params"), dict):
            blocks.append((f"{fam}.shared_params", doc["shared_params"]))
        for where, params in blocks:
            for name, p in params.items():
                if isinstance(p, dict) and "same_as" in p:
                    out.append((f"{where}.{name}", p["value"], p["same_as"], p.get("same_as_scale", 1)))
    return out


def lint_same_as(grammar=GRAMMAR):
    out = []
    for where, value, ref, scale in same_as_locks(grammar):
        try:
            if isinstance(ref, list):  # list-valued param: one reference per element, null = that element is not locked
                want = [value[i] if r is None else _resolve(r, grammar) for i, r in enumerate(ref)]
                scale_ok = [r is not None for r in ref]
            else:
                want, scale_ok = _resolve(ref, grammar), None
        except (KeyError, FileNotFoundError, ValueError) as ex:
            out.append(f"{where}: same_as {ref} cannot be resolved ({type(ex).__name__}: {ex})")
            continue
        if scale != 1:
            want = [w * scale if ok else w for w, ok in zip(want, scale_ok)] if isinstance(want, list) else want * scale
        if value != want:
            out.append(f"{where} = {value!r} but same_as {ref} = {want!r}")
    return out


def lint_reserved_tokens(grammar=GRAMMAR, detectors=DETECTORS):
    out = []
    for e in load_table(grammar)["doc"].get("reserved_tokens", []):
        for fam in FAMILIES:
            if fam == e["owner"]:
                continue
            src = (Path(detectors) / f"{fam}.py").read_text()
            if re.search(rf"[\"']{re.escape(e['token'])}[\"']", src):
                out.append(f"{fam}.py uses the reserved token {e['token']!r} (owner {e['owner']})")
    return out


def lint_all(grammar=GRAMMAR, detectors=DETECTORS):
    return (lint_table(grammar) + lint_item_ids(grammar) + lint_emitted_kinds(grammar, detectors)
            + lint_same_as(grammar) + lint_reserved_tokens(grammar, detectors))


# --------------------------------------------------------------------------------------
# The lint on the repository
# --------------------------------------------------------------------------------------
def test_table_is_well_formed():
    doc = load_table()["doc"]
    # 0.1.1: concepts speed_bands and reference_speed (audit MB-08, batch "kinematics, ball actions, transition")
    # 0.1.2: concepts screen_row and the readers of spain (audit MO-01 / MO-02, batch "screens, cuts, bigs")
    # 0.1.3: run_order and the lattice tokens of composition's families mode (audit MD-02 / MD-05 / MD-10, batch C)
    # 0.1.4: kinds shot_type, footwork, shot_hand and the concept shot_family (stream G shot-type list, 4 Dec 2026)
    assert doc["file"] == "ownership" and doc["version"] == "0.1.4" and doc["date"] == "2026-12-04"
    assert doc["families"] == FAMILIES
    assert lint_table() == []
    assert all({"id", "what", "why", "evidence"} <= set(c) for c in doc["changes"])


def test_run_order_is_one_pass():
    """Audit MD-05: the run order is written once and no family waits on a later one. Every family is in exactly one
    stage; a family that reads another family's events (bigs: screens; composition: all seven) comes after it; the
    defense family comes before composition and its chain items no longer name 'the composition engine' as missing
    data; composition's two defensive items no longer wait on the defense family (needs_events, a detector)."""
    doc = load_table()["doc"]
    stages = doc["run_order"]["stages"]
    flat = [f for st in stages for f in st]
    assert sorted(flat) == sorted(FAMILIES) and set(doc["run_order"]["provides"]) == set(FAMILIES)
    pos = {f: i for i, st in enumerate(stages) for f in st}
    assert pos["screens"] < pos["bigs"] and all(pos[f] < pos["composition"] for f in FAMILIES if f != "composition")
    comp = load_family("composition")
    assert comp["lattice_map"]["order"]["stages"] == stages
    assert {r["family"] for r in comp["lattice_map"]["rows"]} == set(FAMILIES) - {"composition"}
    dfn, cmp_items = items_of("defense"), items_of("composition")
    waiting = [i for i, it in dfn.items() if it.get("detectability") == "composition"]
    assert len(waiting) == 14
    for i in waiting:
        assert "composition engine" not in " ".join(dfn[i]["needs_data"]), i
        assert str(dfn[i]["provided_by"]).startswith("composition.defensive_namespace"), i
    assert "never reads it" in dfn["composition"]["rule"] and "run_order" in dfn["composition"]["rule"]
    for i in ("defensive_context", "defensive_namespace"):
        assert "needs_data" not in cmp_items[i] and cmp_items[i]["needs_events"] and cmp_items[i]["detector"] == f"detect_{i}"
    assert "never reads composition" in doc["run_order"]["provides"]["defense"]
    src = (DETECTORS / "defense.py").read_text()
    assert "import composition" not in src and "from detectors import composition" not in src


def test_every_family_references_the_table():
    for fam in FAMILIES:
        assert str(load_family(fam)["ownership"]).startswith("config/movement_grammar/ownership.yaml"), fam
        src = (DETECTORS / f"{fam}.py").read_text()
        assert f'family_event("{fam}")' in src, fam
        assert not re.search(r"\b(mvlib|mv|M|_mvlib)\.Event\(", src), f"{fam}.py builds an event without its family"


def test_no_item_id_is_defined_twice_without_an_entry():
    assert lint_item_ids() == []
    rule_ids = load_table()["doc"]["family_rule_ids"]
    assert set(rule_ids) == {"confidence_model", "noise_model"}  # the only ids that repeat: per-family rule items


def test_every_kind_has_one_owner_and_one_emitter():
    assert lint_emitted_kinds() == []
    t = load_table()
    # the kinds that used to come from two or three families
    want = {"outlet_pass": "transition", "rim_run": "transition", "protect_rim": "transition", "stop_ball": "transition",
            "transition_matched": "transition", "matchup": "defense", "box_out": "defense", "drag_screen": "screens",
            "double_drag": "screens", "screen_set": "screens", "ball_screen": "screens", "screener_post_action": "bigs",
            "post_seal": "bigs", "screen_frame": "bigs", "post_up": "ball_actions", "under": "defense",
            "no_cross": "defense", "offball_under": "defense", "offball_no_cross": "defense"}
    for kind, fam in want.items():
        assert t["kinds"][kind] == fam, kind
    variants = {k: e for k, e in t["doc"]["kinds"].items() if e.get("variant_of")}
    assert set(variants) == {"ba_outlet_pass", "ba_post_seal", "big_rim_run", "big_post_up", "cut_rim_run",
                             "def_protect_rim", "def_stop_ball", "def_transition_matched", "trn_drag_screen",
                             "trn_double_drag", "scr_post_action", "screener_set_state"}


def test_same_as_locks_hold():
    locks = same_as_locks()
    assert len(locks) >= 40
    assert lint_same_as() == []
    by = {w: (v, r) for w, v, r, _ in locks}
    assert by["cuts.cut_rim_run.length_m"] == (18.0, "transition.rim_run.min_path_m")  # MO-05
    assert by["cuts.cut_lob_finish.apex_min_m"] == (3.5, "ball_actions.lob_pass.apex_min_m")  # MO-08
    assert by["bigs.lob_ball_height.apex_min_m"][0] == 3.5
    assert by["transition.clock_buckets.two_for_one_window_s"] == ([33, 45], "config/invariants.yaml#constants.two_for_one_window_s")  # MB-10
    assert by["cuts.cut_basket.screener_precedence_s"] == (1.5, "bigs.roll.onset_after_s")  # MO-03
    assert by["defense.def_protect_rim.window_s"] == (8.0, "transition.protect_rim.window_s")  # MD-04
    assert by["transition.trn_double_drag.sep_lo_m"] == (0.7, "screens.double_drag.sep_lo_m")  # MB-04
    assert by["composition.stagger.gap_m"][0] == [2.0, 5.0]  # MD-03


def test_reserved_tokens_have_one_meaning():
    assert lint_reserved_tokens() == []
    toks = {e["token"]: e for e in load_table()["doc"]["reserved_tokens"]}
    assert toks["held_ball"]["owner"] == "ball_actions"  # MB-15
    assert '"held_ball"' in (DETECTORS / "ball_actions.py").read_text()
    assert "handler_stalled" in items_of("transition")["passed_up_break"]["rule"]


def test_concepts_have_one_owner():
    """A concept two families describe under different names (coverage, set components) has one owner item."""
    doc = load_table()["doc"]
    for name, c in doc["concepts"].items():
        owner = c["owner"]
        if "." in owner:
            fam, item = owner.split(".", 1)
            assert fam in FAMILIES and item in items_of(fam), (name, owner)
        else:
            assert owner in FAMILIES, (name, owner)
            for ref in c["items"]:
                fam, item = ref.split(".", 1)
                assert fam == owner and item in items_of(fam), (name, ref)
        for ref in c.get("readers", []):
            fam, item = ref.split(".", 1)
            assert item in items_of(fam), (name, ref)
        if "composition_token" in c:
            assert mvlib.kind_owner(c["composition_token"]) == "composition", name
        assert c["precedence"] and c["basis"], name
    cov = doc["concepts"]["ball_screen_coverage"]
    assert cov["owner"] == "defense" and "screens.ball_screen_coverage" in cov["readers"]
    # MD-01: the dictionary read and the event classes do not share a value name
    defense_kinds = {k for k, f in load_table()["kinds"].items() if f == "defense"}
    src = (DETECTORS / "screens.py").read_text()
    order = re.search(r"order = \[(.*?)\]", src, re.S).group(1)
    values = set(re.findall(r'"([a-z_]+)"', order))
    assert {"pnr_big_at_level", "pnr_big_high_drop", "pnr_big_blitz"} <= values
    assert not (values & {"at_level", "blitz", "drop_high", "drop_standard", "drop_deep"})
    assert {"at_level", "blitz", "drop_high", "drop_standard", "drop_deep"} <= defense_kinds


def test_lint_is_clean():
    assert lint_all() == []


# --------------------------------------------------------------------------------------
# The lint fails when it must (doctored copies)
# --------------------------------------------------------------------------------------
@pytest.fixture()
def copy(tmp_path):
    g = tmp_path / "config" / "movement_grammar"
    d = tmp_path / "tools" / "detectors"
    shutil.copytree(GRAMMAR, g)
    shutil.copytree(DETECTORS, d, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "config" / "invariants.yaml", tmp_path / "config" / "invariants.yaml")
    return g, d


def _edit(path, old, new, count=1):
    s = path.read_text()
    assert s.count(old) >= count, (path.name, old)
    path.write_text(s.replace(old, new))


def test_lint_fails_when_two_families_emit_the_same_kind(copy):
    g, d = copy
    assert lint_all(g, d) == []
    _edit(d / "cuts.py", '_emit("cut_rim_run"', '_emit("rim_run"')  # the 0.9.0 code: cuts emitted the transition kind
    msgs = lint_emitted_kinds(g, d)
    assert any("cuts.py" in m and "'rim_run'" in m and "owned by transition" in m for m in msgs), msgs
    assert any(m.startswith("kind 'rim_run' is emitted by ['cuts', 'transition']") for m in msgs), msgs


def test_lint_fails_on_a_kind_without_an_entry(copy):
    g, d = copy
    _edit(g / "ownership.yaml", "  cut_rim_run:", "  cut_rim_run_removed:")
    msgs = lint_all(g, d)
    assert any("emits kind 'cut_rim_run', which has no ownership entry" in m for m in msgs), msgs


def test_lint_fails_when_a_kind_gets_two_owners(copy):
    g, _ = copy
    s = (g / "ownership.yaml").read_text()
    line = next(ln for ln in s.splitlines() if ln.startswith("  rim_run:"))
    (g / "ownership.yaml").write_text(s.replace(line, line + "\n" + line.replace("transition", "cuts"), 1))
    with pytest.raises(yaml.constructor.ConstructorError, match="duplicate key 'rim_run'"):
        load_table(g)


def test_lint_fails_when_two_families_define_the_same_id(copy):
    g, d = copy
    _edit(g / "bigs.yaml", "- id: big_rim_run", "- id: rim_run")  # the 0.3.2 file: rim_run defined in bigs too
    msgs = lint_item_ids(g)
    assert any(m.startswith("item id rim_run is defined in ['bigs', 'transition'] without an ownership entry") for m in msgs), msgs


def test_lint_fails_when_a_locked_number_drifts(copy):
    g, d = copy
    _edit(g / "cuts.yaml", "length_m: {value: 18.0,", "length_m: {value: 20.0,")  # the 0.9.0 number
    msgs = lint_same_as(g)
    assert msgs == ["cuts.cut_rim_run.length_m = 20.0 but same_as transition.rim_run.min_path_m = 18.0"], msgs
    _edit(g / "cuts.yaml", "length_m: {value: 20.0,", "length_m: {value: 18.0,")
    _edit(g / "transition.yaml", "two_for_one_window_s: {value: [33, 45],", "two_for_one_window_s: {value: [40, 60],")
    assert any("two_for_one_window_s" in m for m in lint_same_as(g))


def test_lint_fails_when_a_reserved_token_gets_a_second_meaning(copy):
    g, d = copy
    _edit(d / "transition.py", '"handler_stalled"', '"held_ball"')  # the 0.1.4 code
    assert lint_reserved_tokens(g, d) == ["transition.py uses the reserved token 'held_ball' (owner ball_actions)"]


def test_run_time_check_records_a_foreign_kind():
    """mvlib.family_event stamps the family and records a kind the table gives to another family (never raises
    unless MOVEMENT_OWNERSHIP_STRICT=1). tests/movement/conftest.py fails the test in which that happens."""
    mvlib.load_ownership(refresh=True)
    make = mvlib.family_event("cuts")
    ok = make("cut_rim_run", {"runner": "p"}, 0, 0, 1, 1.0)
    assert ok.family == "cuts" and ok == mvlib.Event("cut_rim_run", {"runner": "p"}, 0, 0, 1, 1.0)  # family is not part of equality
    before = set(mvlib.UNREGISTERED)
    bad = make("rim_run", {"runner": "p"}, 0, 0, 1, 1.0)
    assert bad.family == "cuts" and ("cuts", "rim_run") in mvlib.UNREGISTERED
    unknown = make("no_such_kind", {}, 0, 0, 1, 1.0)
    assert unknown.kind == "no_such_kind" and ("cuts", "no_such_kind") in mvlib.UNREGISTERED
    mvlib.UNREGISTERED.clear()
    mvlib.UNREGISTERED.update(before)
    os.environ["MOVEMENT_OWNERSHIP_STRICT"] = "1"
    try:
        with pytest.raises(ValueError, match="owned|gives it to"):
            make("rim_run", {}, 0, 0, 1, 1.0)
    finally:
        del os.environ["MOVEMENT_OWNERSHIP_STRICT"]
        mvlib.UNREGISTERED.clear()
        mvlib.UNREGISTERED.update(before)
    assert mvlib.kind_owner("abstain_q10:dig") == "defense" and mvlib.kind_owner("abstain_unresolvable:sprint") == "kinematics"


# --------------------------------------------------------------------------------------
# One emitter per kind on the same scene (the auditor's cross-family scenes)
# --------------------------------------------------------------------------------------
def _still(x, y, d=10):
    return [(0, x, y), (d, x, y)]


def _rebound_scene(TT, t_pass, recv_xy, seed):
    """Defensive rebound by o5 at 2.0 s, pass to o1 at t_pass (movement_ball/xfam2.py of the audit)."""
    actors = {"d1": ("D", _still(2.0, 19.0)), "d2": ("D", _still(-3.0, 21.0)), "d3": ("D", _still(5.0, 14.0)),
              "d4": ("D", _still(-6, 18)), "d5": ("D", _still(4.0, 22.0)), "o5": ("O", _still(-1.5, 23.5)),
              "o1": ("O", _still(*recv_xy)), "o2": ("O", _still(-5.5, 16)), "o3": ("O", _still(6, 15)),
              "o4": ("O", _still(0.5, 19.5))}
    ball = [("hold", 0, 1.0, "d1"), ("fly", 1.0, 1.5, "d1", TT.FAR), ("fly", 1.5, 2.0, TT.FAR, "o5"),
            ("hold", 2.0, t_pass, "o5"), ("fly", t_pass, t_pass + 0.5, "o5", "o1"), ("hold", t_pass + 0.5, 10.0, "o1")]
    return TT.build(actors, ball, 10.0, seed)


def test_outlet_pass_has_one_emitter():
    """MB-04: on the same scene the transition family emits outlet_pass and ball_actions emits ba_outlet_pass (its
    narrower pass-type label). Before the fix both emitted outlet_pass with different rules."""
    import test_transition as TT
    from detectors import ball_actions as BA
    from detectors import transition as T

    assert "outlet_pass" not in BA.DETECTORS
    for seed in (1, 2, 3):
        # A: the rebounder holds 4.5 s, then passes 7.6 m: an outlet by the owner's rule, outside the variant's 3.0 s cap
        sc = _rebound_scene(TT, 6.5, (5.5, 20.5), seed)
        trn, ba = T.DETECTORS["outlet_pass"](sc), BA.DETECTORS["ba_outlet_pass"](sc)
        assert [e.kind for e in trn] == ["outlet_pass"] and trn[0].family == "transition" and not trn[0].attrs["quick"]
        assert ba == []
        # B: a 3 m pass 1.0 s after the rebound: one outlet_pass, plus the variant with its own flag
        sc = _rebound_scene(TT, 2.8, (1.5, 22.4), seed)
        trn, ba = T.DETECTORS["outlet_pass"](sc), BA.DETECTORS["ba_outlet_pass"](sc)
        assert [e.kind for e in trn] == ["outlet_pass"] and trn[0].attrs["quick"] is True
        assert [e.kind for e in ba] == ["ba_outlet_pass"] and ba[0].family == "ball_actions"
        assert ba[0].attrs["outlet_quick"] is False  # the variant's quick also needs the 6-15 m length
        every = [e for evs in BA.detect_all(sc).values() for e in evs]
        assert not [e for e in every if e.kind == "outlet_pass"]


def test_rim_run_has_one_emitter():
    """MO-05: rim_run comes from the transition family only; cuts and bigs label the same run with their own kinds."""
    import test_transition as TT
    from detectors import cuts as CU
    from detectors import transition as T
    from detectors import bigs as BG

    sc = TT.scene("break")
    trn = T.DETECTORS["rim_run"](sc)
    assert trn and {e.kind for e in trn} == {"rim_run"} and {e.family for e in trn} == {"transition"}
    cu = CU.DETECTORS["cut_rim_run"](sc)
    bg = BG.DETECTORS["big_rim_run"](sc)
    assert {e.kind for e in cu} <= {"cut_rim_run"} and {e.kind for e in bg} <= {"big_rim_run"}
    assert "rim_run" not in CU.DETECTORS and "rim_run" not in BG.DETECTORS
