"""Gold-v1 pack: loader and lint (config/gold_v1/*.yaml).

Usage:
  python tools/specgen/gold/gllib.py --check                                  # core and every sets file
  python tools/specgen/gold/gllib.py --check config/gold_v1/sets_state.yaml   # one sets file on its own
  python tools/specgen/gold/gllib.py --summary                                # counts: rows, sets, records, hours

The pack is core.yaml (principles, statistics, game pool, protocol, quality control, versioning, budget, set_index,
traceability, acceptance) plus three sets files. A set record is one label set: what is labelled, which rows it serves,
the statistic of every row, the sample size with the power.py call that gives it, strata, pre-label decision, hours.

What the lint checks (validate):
  core    header; every param {value, unit, why, evidence} complete with a known evidence tag; the seven principles and
          their acceptance ids; the statistics params; pack enums and their maps to the movement grammar; the game pool
          (roles, codes, counts); tools per label unit; consistency-check ids; the set index (ids unique and gap-free
          per area, orders 1..N, known gates and units); gates G1-G8 (every row that needs labels is served by a set of
          the minimum schedule); acceptance; open questions; the examined round numbers re-run through power.py.
  trace   every served id is a live requirement id (private index, when present) or a baseline reference whose file
          holds its anchor text; every label-needing row of the research inventory (private, when present) is served by
          a set, carried by a merged parent or listed out of scope; every other inventory row has its place; no set
          without a row.
  record  id, area, gate, unit, order and serves equal the index; required keys; every enum cited exists in its file;
          every served row names its statistic; decision rules and interval methods exist; the design effect equals
          1 + (m - 1) x icc; every n.part reproduces from its power.py call within 1 label; tolerances follow the
          policy; strata sum to 1; the pre-label decision is complete; hours = items x seconds / 3600; the agreement
          threshold is not below the policy; consistency checks exist; no set is reusable for training.
  hygiene no clip path, video file name or game key in the pack; with the private pool file present, none of its keys
          or game dates (the private list of recordings added after the draw is read with it).
  0.1.2   the recordings added after the draw (roles, codes after the last drawn code, the register counts held to
          results/gold_test/sampler.json); set_index games recomputed from the sampler (index_games); the break-even
          main-camera share of a zero-event plan and the rule for a lower measured share (exposure_break_even).

The private research files are read from GOLD_RESEARCH_DIR (default ~/MSU-Alpha-3-private/work/gold_2026-11-11/research).
Without them the trace checks that need them are skipped and named by research_skipped().
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import math
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import power  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
PACK_DIR = REPO / "config" / "gold_v1"
CORE = PACK_DIR / "core.yaml"
GUIDE = PACK_DIR / "guide.yaml"   # the text of the labelling guide: general rules, anchor frames, one chapter per set
SET_FILES = ["sets_vision", "sets_state", "sets_tactics"]
AREA_OF_FILE = {"sets_vision": "VIS", "sets_state": "STA", "sets_tactics": "TAC"}
SAMPLER_RESULT = REPO / "results" / "gold_test" / "sampler.json"
RESEARCH_DIR = Path(os.environ.get("GOLD_RESEARCH_DIR",
                                   Path.home() / "MSU-Alpha-3-private" / "work" / "gold_2026-11-11" / "research"))

PARAM_KEYS = ("value", "unit", "why", "evidence")
GATES = [f"G{i}" for i in range(1, 9)]
GATE_VALUES = set(GATES) | {"P1", "P2", "P3", "P4", "P5", "baseline 1", "baseline 2", "baseline 3", "baseline 4",
                           "baseline 5", "baseline 6"}
PRINCIPLES = [f"P{i}" for i in range(1, 8)]
ID_RE = re.compile(r"^GS-(VIS|STA|TAC)-(\d{2})$")
REQ_RE = re.compile(r"^R-[A-Z]{2}-\d{2}[a-z]?$")
CODE_RE = re.compile(r"^G\d{2}$")
RECORD_KEYS = ["id", "name", "serves", "gate", "unit", "order", "what", "schema", "statistic", "n", "strata",
               "sampling", "exclusions", "pre_label", "labeller", "second_labeller_share", "seconds_per_label",
               "hours", "agreement", "consistency_checks", "existing", "training_use", "unlocks", "notes"]
STAT_PARAMS = ["conf", "power", "tolerance_gate_cap", "tolerance_class", "icc_same_clip", "icc_same_frame",
               "icc_same_possession", "icc_same_clock_run", "icc_game", "min_gap_same_track_s",
               "label_error_share_of_allowed", "min_games_across", "bootstrap_resamples"]
TIERS = ("gate", "class", "report")
FORBIDDEN_TEXT = [(re.compile(r"\.(mp4|webm|mkv|mov)\b"), "a video file name"),
                  (re.compile(r"/clips/|items\.js|data\.js"), "a clip or label path"),
                  (re.compile(r"\b20\d\d-\d\d-\d\d_[A-Za-z]"), "a game key")]
FORBIDDEN_KEYS = {"reusable_for_training", "train_on", "training_set"}


# ------------------------------------------------------------------------------------------------------------- loading
class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that refuses a mapping with the same key twice (plain YAML keeps the last one silently)."""


def _unique_mapping(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise ValueError(f"key {key!r} is written twice (line {key_node.start_mark.line + 1})")
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def load_yaml_strict(path):
    try:
        return yaml.load(Path(path).read_text(), Loader=_UniqueKeyLoader)
    except ValueError as e:
        raise ValueError(f"{Path(path).name}: {e}") from None


def load_core(path=CORE):
    return load_yaml_strict(path)


def load_guide(path=GUIDE):
    """The guide text, or None when the file is not written yet."""
    return load_yaml_strict(path) if Path(path).exists() else None


def author_questions(files=None):
    """-> {question id: sets file stem} over the open_questions_proposed of the set files."""
    out = {}
    for stem in (files or SET_FILES):
        p = _set_path(stem)
        if not p.exists():
            continue
        for q in (load_yaml_strict(p) or {}).get("open_questions_proposed") or []:
            out[q.get("id")] = p.stem
    return out


def _set_path(stem):
    if str(stem).endswith(".yaml"):
        p = Path(stem)
        if not p.exists():
            p = REPO / stem
        if not p.exists():
            raise FileNotFoundError(f"sets file not found: {stem}")
        return p
    return PACK_DIR / f"{stem}.yaml"


def load_sets(files=None):
    """-> {set_key: record}, each record tagged with _file (the stem of its sets file). A file not written yet is skipped."""
    out = {}
    for stem in (files or SET_FILES):
        p = _set_path(stem)
        if not p.exists():
            continue
        doc = load_yaml_strict(p) or {}
        for key, rec in (doc.get("sets") or {}).items():
            if key in out:
                raise ValueError(f"set {key!r} is written in two files")
            rec = dict(rec)
            rec["_file"] = p.stem
            out[key] = rec
    return out


def load_research(directory=None):
    """The private research inventory, or None when it is not on this machine."""
    d = Path(directory) if directory else RESEARCH_DIR
    tests, ids = d / "label_tests.json", d / "requirement_ids.txt"
    if not (tests.exists() and ids.exists()):
        return None
    pool, added = d / "pool_private.csv", d / "pool_added_private.csv"
    rows = list(csv.DictReader(pool.open())) if pool.exists() else []
    rows += list(csv.DictReader(added.open())) if added.exists() else []   # recordings added after the draw (pack 0.1.2)
    return {"tests": json.loads(tests.read_text()),
            "ids": {x.strip() for x in ids.read_text().splitlines() if x.strip()},
            "sha256": hashlib.sha256(tests.read_bytes()).hexdigest(),
            "ids_sha256": hashlib.sha256(ids.read_bytes()).hexdigest(),
            "pool_keys": [r.get("key", "") for r in rows],
            "pool_dates": [r.get("date", "") for r in rows if re.match(r"^\d{4}-\d{2}-\d{2}$", r.get("date", ""))]}


def load_sampler_summary(path=None):
    """results/gold_test/sampler.json (aggregates of the draw on the real pool), or None when it is not written."""
    path = Path(path) if path else SAMPLER_RESULT
    return json.loads(path.read_text()) if path.exists() else None


def research_skipped(research="auto"):
    """Names of the checks that cannot run without the private research files ([] when they are present)."""
    if research == "auto":
        research = load_research()
    return [] if research else ["served ids against the live requirement index", "coverage of the research inventory",
                                "gate lists against the inventory", "pool keys and dates in the pack text"]


# ------------------------------------------------------------------------------------------------------------- helpers
def is_param(o):
    return isinstance(o, dict) and "value" in o and ("evidence" in o or "why" in o)


def walk_params(obj, path=""):
    """Yield (dotted path, param) for every param dict anywhere in a document."""
    if is_param(obj):
        yield path, obj
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not str(k).startswith("_"):
                yield from walk_params(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_params(v, f"{path}[{i}]")


def dig(obj, dotted):
    cur = obj
    for part in str(dotted).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            raise KeyError(dotted)
    return cur


def P(name, core=None):
    """Value of a statistics param."""
    core = core or load_core()
    return core["statistics"]["params"][name]["value"]


def evidence_ok(text, core):
    return isinstance(text, str) and text.split(":", 1)[0] in core["conventions"]["evidence_tags"]["tags"] \
        and ":" in text and text.split(":", 1)[1].strip() != ""


def _norm(v):
    """YAML 1.1 reads a bare off / on as a boolean (config/state_machine.yaml shot_clock_status has such a value)."""
    if v is False:
        return "off"
    if v is True:
        return "on"
    return v


def _collection(node):
    """Names a config node offers: keys of a mapping, ids of a list of records, or the items of a plain list."""
    if isinstance(node, dict):
        return {_norm(k) for k in node}
    if isinstance(node, list):
        out = set()
        for it in node:
            if isinstance(it, dict):
                out.add(it.get("id", it.get("name")))
            else:
                out.add(_norm(it))
        return out
    return {_norm(node)}


_YAML_CACHE = {}


def _repo_yaml(rel):
    if rel not in _YAML_CACHE:
        _YAML_CACHE[rel] = yaml.safe_load((REPO / rel).read_text())
    return _YAML_CACHE[rel]


def enum_values(spec, core):
    """Resolve an enum spec of a schema field. -> (values, problem or None)."""
    if not isinstance(spec, dict):
        return [], "enum is not a mapping"
    if "pack_enum" in spec:
        e = (core.get("enums") or {}).get(spec["pack_enum"])
        if not isinstance(e, dict) or not e.get("values"):
            return [], f"pack enum {spec['pack_enum']!r} is not defined in core.enums"
        return list(e["values"]), None
    src = spec.get("source") or spec.get("all_of")
    if not isinstance(src, dict) or "file" not in src or "path" not in src:
        return [], "an enum needs pack_enum, or values with source {file, path}, or all_of {file, path}"
    if not (REPO / src["file"]).exists():
        return [], f"enum source file {src['file']} does not exist"
    try:
        have = _collection(dig(_repo_yaml(src["file"]), src["path"]))
    except KeyError:
        return [], f"enum source path {src['path']} is not in {src['file']}"
    if "all_of" in spec:
        return (sorted(map(str, have)), None) if have else ([], f"{src['file']} {src['path']} is empty")
    vals = spec.get("values") or []
    if not vals:
        return [], "enum has no values"
    missing = [v for v in vals if v not in have]
    if missing:
        return vals, f"enum values {missing} are not in {src['file']} {src['path']}"
    return vals, None


def served_ids(core):
    """-> {id: [set keys]} over the whole index."""
    out = {}
    for key, e in core["set_index"]["sets"].items():
        for i in e.get("serves") or []:
            out.setdefault(i, []).append(key)
    return out


def tolerance_for(tier, target, core):
    """The tolerance the policy gives a share target of a tier (gate, class)."""
    if tier == "gate":
        return round(min(1 - target, P("tolerance_gate_cap", core)), 6)
    if tier == "class":
        return P("tolerance_class", core)
    return None


def needed_with_exclusions(n, core):
    """Items to draw so that the allowed excluded share (quality_control.params.excluded_share_max) still leaves n."""
    share = core["quality_control"]["params"]["excluded_share_max"]["value"]
    return int(math.ceil(n / (1 - share) - 1e-9))


def _close(a, b, tol):
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False


def _run(call):
    """Run {fn, args} through power.py. shows and plain functions are allowed for examined numbers."""
    fn, args = call.get("fn"), call.get("args") or {}
    if fn in power.BASIS_FUNCTIONS:
        return power.run_basis(fn, args)
    if fn in ("shows", "n_zero_failures", "zero_event_upper", "n_for_lower_bound", "n_paired_difference",
              "mdd_paired", "wilson_half_width", "tolerance_supported", "max_effective_n", "effective_n",
              "design_effect", "pass_probability", "point_rule_pass_probability", "kappa_half_width",
              "zero_event_exposure", "n_for_half_width"):
        return getattr(power, fn)(**args)
    raise ValueError(f"unknown power function {fn!r}")


def check_examined(where, row, problems):
    """An examined number: {call: {fn, args}, expect: {...} or a number}. Re-run and compare."""
    call = row.get("check")
    if call is None:
        return
    if not isinstance(call, dict) or "fn" not in call or "expect" not in row:
        problems.append(f"{where}: an examined number needs check {{fn, args}} and expect")
        return
    try:
        got = _run(call)
    except Exception as e:  # noqa: BLE001 - any failure of the call is a lint problem
        problems.append(f"{where}: power.{call.get('fn')} failed: {e}")
        return
    exp = row["expect"]
    if not isinstance(exp, dict):
        exp, got = {"value": exp}, {"value": got}
    for k, want in exp.items():
        have = got.get(k) if isinstance(got, dict) else None
        tol = 0.6 if (isinstance(want, (int, float)) and abs(want) >= 20) else 0.0015
        if not _close(have, want, tol):
            problems.append(f"{where}: power.{call['fn']} gives {k} = {have}, the pack says {want}")


# ------------------------------------------------------------------------------------------------------------- core lint
def _validate_core(core, problems, research):
    for k in ("pack", "version", "date", "owner", "status", "baseline", "scope", "requirement", "files", "conventions",
              "principles", "statistics", "enums", "game_pool", "protocol", "quality_control", "versioning",
              "truth_sources", "budget", "gates", "set_index", "out_of_scope", "traceability", "acceptance", "journal",
              "open_questions"):
        if k not in core:
            problems.append(f"core: section {k} is missing")
    if problems:
        return
    if core["pack"] != "gold_v1":
        problems.append("core: pack must be gold_v1")
    if not re.match(r"^\d+\.\d+\.\d+$", str(core["version"])):
        problems.append("core: version is not x.y.z")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(core["date"])):
        problems.append("core: date is not an ISO date string")
    if core["journal"][-1]["version"] != core["version"]:
        problems.append("core: the last journal entry is not the pack version")

    # params
    for path, p in walk_params(core):
        for k in PARAM_KEYS:
            if p.get(k) in (None, ""):
                problems.append(f"core {path}: param has no {k}")
        if p.get("evidence") and not evidence_ok(p["evidence"], core):
            problems.append(f"core {path}: evidence does not start with a known tag")
    for name, e in core["enums"].items():
        if name == "maps":
            continue
        vals = e.get("values") or []
        if not vals or len(set(vals)) != len(vals):
            problems.append(f"core enums.{name}: values are missing or repeated")
        if not evidence_ok(e.get("evidence"), core):
            problems.append(f"core enums.{name}: evidence does not start with a known tag")

    # principles
    acc = core["acceptance"]
    if list(core["principles"]) != PRINCIPLES:
        problems.append(f"core: principles must be {PRINCIPLES}")
    for pid, p in core["principles"].items():
        for k in ("name", "rule", "exact", "acceptance"):
            if not p.get(k):
                problems.append(f"core principles.{pid}: no {k}")
        for a in p.get("acceptance") or []:
            if a not in acc:
                problems.append(f"core principles.{pid}: acceptance {a} does not exist")
    used = {a for p in core["principles"].values() for a in p.get("acceptance") or []}
    for a, row in acc.items():
        if not re.match(r"^ACC-GL-\d+$", a):
            problems.append(f"core acceptance: {a} is not ACC-GL-n")
        for k in ("level", "metric", "scope", "threshold", "on_fail"):
            if not row.get(k):
                problems.append(f"core acceptance.{a}: no {k}")
        if a not in used and a not in ("ACC-GL-1", "ACC-GL-5"):
            problems.append(f"core acceptance.{a}: no principle names it")
    nums = sorted(int(a.rsplit("-", 1)[1]) for a in acc if re.match(r"^ACC-GL-\d+$", a))
    if nums != list(range(1, len(nums) + 1)):
        problems.append("core acceptance: ids are not gap-free from ACC-GL-1")

    # statistics
    st = core["statistics"]
    for name in STAT_PARAMS:
        if name not in st.get("params", {}):
            problems.append(f"core statistics.params: {name} is missing")
    for sec in ("inference_levels", "decision_rules", "interval_methods"):
        if not st.get(sec):
            problems.append(f"core statistics: {sec} is missing")
    for i, row in enumerate((st.get("round_numbers_examined") or {}).get("rows") or []):
        for k in ("where", "named", "shows", "verdict"):
            if not row.get(k):
                problems.append(f"core statistics.round_numbers_examined[{i}]: no {k}")
        for j, chk in enumerate(row.get("checks") or []):
            check_examined(f"core statistics.round_numbers_examined[{i}].checks[{j}]", chk, problems)

    # enum maps
    maps = core["enums"].get("maps") or {}
    m = maps.get("screen_type_to_grammar")
    if m:
        tool = [v for n in ("screen_type_on_ball", "screen_type_hand_off", "screen_type_off_ball")
                for v in core["enums"][n]["values"]]
        if sorted(m["map"]) != sorted(tool):
            problems.append("core enums.maps.screen_type_to_grammar: keys are not exactly the tool's screen types")
        try:
            have = _collection(dig(_repo_yaml(m["file"]), m["path"]))
            for k, v in m["map"].items():
                if v is not None and v not in have:
                    problems.append(f"core enums.maps.screen_type_to_grammar: {k} -> {v} is not an item of {m['file']}")
        except (KeyError, FileNotFoundError):
            problems.append("core enums.maps.screen_type_to_grammar: file or path not found")
    m = maps.get("coverage_tool_to_coarse")
    if m:
        if sorted(m["map"]) != sorted(core["enums"]["coverage_tool"]["values"]):
            problems.append("core enums.maps.coverage_tool_to_coarse: keys are not exactly the tool's coverage values")
        for k, v in m["map"].items():
            if v is not None and v not in core["enums"]["coverage_coarse"]["values"]:
                problems.append(f"core enums.maps.coverage_tool_to_coarse: {k} -> {v} is not a coarse class")

    # game pool
    gp = core["game_pool"]
    groups = gp["pool"]["groups"]
    if sum(g["recordings"] for g in groups.values()) != gp["pool"]["recordings"]["value"]:
        problems.append("core game_pool: the groups do not add up to the pool")
    for gname, g in groups.items():
        if sum(g["sites"].values()) != g["recordings"]:
            problems.append(f"core game_pool.groups.{gname}: sites do not add up to its recordings")
    codes = []
    for role, r in gp["roles"].items():
        if not isinstance(r, dict):
            problems.append(f"core game_pool.roles.{role}: a role is a mapping with games and codes")
            continue
        if role not in core["enums"]["game_role"]["values"]:
            problems.append(f"core game_pool.roles: {role} is not a game_role")
        if len(r["codes"]) != r["games"]:
            problems.append(f"core game_pool.roles.{role}: {r['games']} games but {len(r['codes'])} codes")
        codes += r["codes"]
    if any(not CODE_RE.match(c) for c in codes) or len(set(codes)) != len(codes):
        problems.append("core game_pool.roles: codes must be unique G01..")
    if sorted(codes) != [f"G{i:02d}" for i in range(1, len(codes) + 1)]:
        problems.append("core game_pool.roles: codes are not gap-free from G01")
    if gp["roles"]["core"]["games"] != 3 or gp["roles"]["hold"]["games"] != 1:
        problems.append("core game_pool.roles: the gold-v1 definition asks 3 core games and 1 hold game")
    for k in ("never_trained_on", "d19", "seasons", "tuning", "hold_game", "queue"):
        if not gp["split_rules"].get(k):
            problems.append(f"core game_pool.split_rules: no {k}")

    # protocol, quality control
    units = core["set_index"]["units"]
    tools = core["protocol"]["tools"]
    for u in units:
        row = tools["by_unit"].get(u)
        if not row:
            problems.append(f"core protocol.tools.by_unit: unit {u} has no row")
        elif row.get("choice") not in tools["candidates"] or not row.get("why"):
            problems.append(f"core protocol.tools.by_unit.{u}: choice is not a candidate, or no why")
    for name, c in tools["candidates"].items():
        for k in ("what", "licence", "hosting"):
            if not c.get(k):
                problems.append(f"core protocol.tools.candidates.{name}: no {k}")
    for name, w in core["protocol"]["review_windows"].items():
        if isinstance(w, dict) and "before_s" in w and not (w["before_s"] > 0 and w["after_s"] > 0):
            problems.append(f"core protocol.review_windows.{name}: windows must be positive")
    cc = core["quality_control"]["consistency_checks"]
    for cid, c in cc.items():
        if not re.match(r"^CC-\d{2}$", cid) or not c.get("name") or not c.get("check"):
            problems.append(f"core quality_control.consistency_checks.{cid}: bad id, or no name / check")
    want = power.n_zero_failures(core["quality_control"]["reshow"]["self_agreement_min"]["value"],
                                 P("conf", core))
    if core["quality_control"]["reshow"]["min_items"]["value"] < want:
        problems.append(f"core quality_control.reshow.min_items: below the {want} re-shows a zero needs")
    v0 = core["versioning"]["gold_v0"]["counts"]
    if v0["owner_decided"]["value"] + v0["session_resolved"]["value"] != v0["items"]["value"]:
        problems.append("core versioning.gold_v0: owner-decided and session-resolved items do not add up")
    for name, s in core["truth_sources"]["sources"].items():
        if s.get("role") not in ("replaces", "checks", "never") or not s.get("for") or not s.get("limit") \
                or not evidence_ok(s.get("evidence"), core):
            problems.append(f"core truth_sources.{name}: role, for, limit or evidence is missing")

    # set index
    idx = core["set_index"]["sets"]
    seen, per_area, orders = set(), {}, []
    for key, e in idx.items():
        m = ID_RE.match(str(e.get("id")))
        if not m:
            problems.append(f"index {key}: id {e.get('id')} is not GS-<AREA>-NN")
            continue
        if e["id"] in seen:
            problems.append(f"index {key}: id {e['id']} is used twice")
        seen.add(e["id"])
        per_area.setdefault(m.group(1), []).append(int(m.group(2)))
        if e.get("area") != m.group(1) or AREA_OF_FILE.get(e.get("file")) != m.group(1):
            problems.append(f"index {key}: area or file does not fit the id")
        if e.get("gate") not in GATE_VALUES:
            problems.append(f"index {key}: gate {e.get('gate')!r} is not known")
        if e.get("unit") not in units:
            problems.append(f"index {key}: unit {e.get('unit')!r} is not known")
        if not isinstance(e.get("in_minimum"), bool):
            problems.append(f"index {key}: in_minimum must be true or false")
        if not e.get("serves") or len(set(e["serves"])) != len(e["serves"]):
            problems.append(f"index {key}: serves is empty or repeats an id")
        orders.append(e.get("order"))
    for area, ns in per_area.items():
        if sorted(ns) != list(range(1, len(ns) + 1)):
            problems.append(f"index: ids of area {area} are not gap-free from 01")
    if sorted(o for o in orders if isinstance(o, int)) != list(range(1, len(idx) + 1)):
        problems.append("index: order must be the whole numbers 1..N, each once")

    # gates
    by_id = {e["id"]: (k, e) for k, e in idx.items() if "id" in e}
    served = served_ids(core)
    if list(core["gates"]) != GATES:
        problems.append("core gates: must be G1..G8 in order")
    for g, row in core["gates"].items():
        for sid in row.get("sets") or []:
            if sid not in by_id:
                problems.append(f"core gates.{g}: set {sid} is not in the index")
            elif not by_id[sid][1].get("in_minimum"):
                problems.append(f"core gates.{g}: set {sid} is not in the minimum schedule")
        gate_keys = {by_id[s][0] for s in row.get("sets") or [] if s in by_id}
        for r in row.get("rows") or []:
            if not gate_keys & set(served.get(r, [])):
                problems.append(f"core gates.{g}: row {r} is not served by a set of this gate")

    # budget and open questions
    for sched in ("minimum", "full"):
        if sched not in core["budget"]["schedules"]:
            problems.append(f"core budget.schedules: {sched} is missing")
    oq = [q.get("id") for q in core["open_questions"]]
    if oq != [f"OQ-GL-{i}" for i in range(1, len(oq) + 1)]:
        problems.append("core open_questions: ids are not OQ-GL-1.. in order")
    for q in core["open_questions"]:
        for k in ("question", "recommended", "status"):
            if not q.get(k):
                problems.append(f"core open_questions.{q.get('id')}: no {k}")

    _validate_trace(core, problems, research)


def _validate_trace(core, problems, research):
    tr = core["traceability"]
    served = served_ids(core)
    refs = tr["baseline_refs"]
    for rid, ref in refs.items():
        f = REPO / ref["file"]
        if not f.exists():
            problems.append(f"trace baseline_refs.{rid}: file {ref['file']} does not exist")
        elif ref["anchor"] not in f.read_text():
            problems.append(f"trace baseline_refs.{rid}: anchor {ref['anchor']!r} is not in {ref['file']}")
    places = {"set": set(served), "out_of_scope": set(core["out_of_scope"]), "merged": set(tr["merged_rows"]),
              "qa": set(tr["qa_rows"]), "process": set(tr["process_rows"]), "audit": set(tr["audits"]),
              "no_hand_label": set(tr["no_hand_label_rows"])}
    names = list(places)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            both = places[a] & places[b]
            if both:
                problems.append(f"trace: {sorted(both)} are placed under {a} and under {b}")
    for i in served:
        if REQ_RE.match(i):
            if research and i not in research["ids"]:
                problems.append(f"trace: served id {i} is not in the live requirement index")
        elif i not in refs:
            problems.append(f"trace: served id {i} is neither a requirement id nor a baseline reference")
    for row, why in core["out_of_scope"].items():
        if not why.get("class") or not why.get("why"):
            problems.append(f"out_of_scope {row}: no class or why")
    for mrow, parent in tr["merged_rows"].items():
        if parent not in served:
            problems.append(f"trace merged_rows: {mrow} is carried by {parent}, which no set serves")
    if not research:
        return

    inv = tr["inventory"]
    tests = research["tests"]
    if research["sha256"] != inv["sha256"] or research["ids_sha256"] != inv["requirement_ids_sha256"]:
        problems.append("trace inventory: the research files changed since the index was built (sha256 differs)")
    by_kind = {}
    for t in tests:
        by_kind.setdefault(t["kind"], []).append(t)
    if {k: len(v) for k, v in by_kind.items()} != inv["by_kind"] or len(tests) != inv["entries"]:
        problems.append("trace inventory: counts by kind differ from the research inventory")
    if len(research["ids"]) != inv["requirement_ids"]:
        problems.append("trace inventory: the number of requirement ids differs")
    label_ids = {t["id"] for t in by_kind.get("label_test", [])}
    for t in by_kind.get("label_test", []):
        i = t["id"]
        if t.get("merged_into"):
            if tr["merged_rows"].get(i) != t["merged_into"]:
                problems.append(f"trace: merged row {i} must be carried by {t['merged_into']}")
        elif i not in served and i not in core["out_of_scope"]:
            problems.append(f"trace: label-needing row {i} is served by no set and is not out of scope")
    for i in served:
        if i not in label_ids:
            problems.append(f"trace: served id {i} is not a label-needing row of the inventory")
    for i in list(core["out_of_scope"]) + list(tr["merged_rows"]):
        if i not in label_ids:
            problems.append(f"trace: {i} is listed out of scope or merged but is not a label-needing row")
    for key, e in core["set_index"]["sets"].items():
        if not set(e.get("serves") or []) & label_ids:
            problems.append(f"trace: set {key} serves no label-needing row (a set nobody reads is cut)")
    for kind, place in (("qa", "qa_rows"), ("process", "process_rows"), ("audit", "audits"),
                        ("gate_row_no_hand_label", "no_hand_label_rows")):
        want = {t["id"] for t in by_kind.get(kind, [])}
        if want != set(tr[place]):
            problems.append(f"trace {place}: differs from the inventory ({sorted(want ^ set(tr[place]))})")
    for g in GATES:
        want = {t["id"] for t in by_kind.get("label_test", []) if t["gate"] == g}
        if want != set(core["gates"][g]["rows"]):
            problems.append(f"core gates.{g}: rows differ from the inventory ({sorted(want ^ set(core['gates'][g]['rows']))})")


# ------------------------------------------------------------------------------------------------------------- budget
def work_hours(rec, names=None, scheduled=False, minimum=False):
    """Active hours of a record's work items (all of them, or the named ones). Unknown names raise KeyError.

    scheduled=True leaves out the work items marked stage 2 or later: they wait for a trigger and no schedule counts them.
    minimum=True also leaves out the work items marked in_minimum: false (a later step of a set whose first step is
    in the minimum schedule).
    """
    rows = {w["name"]: w for w in rec.get("work") or []}
    if names is None:
        names = list(rows)
    return sum(rows[n]["items"] * rows[n]["seconds"]["value"] for n in names
               if not (scheduled and rows[n].get("stage", 1) > 1)
               and not (minimum and rows[n].get("in_minimum") is False)) / 3600.0


def stage2_hours(rec):
    return work_hours(rec) - work_hours(rec, scheduled=True)


def scheduled_labels(rec):
    """Labels of a record less the parts whose name ends in _stage_2 (they wait for a trigger)."""
    return rec["n"]["labels"] - sum(p.get("labels") or 0 for p in rec["n"].get("parts") or []
                                    if str(p.get("name", "")).endswith("_stage_2") and not p.get("inside"))


def hold_game_schedule(core, sets):
    """Hours of the hold-game labels: per set, the gate-part hours of its scheduled work times the share of one game."""
    hg = core["budget"]["schedules"].get("hold_game") or {}
    by_id = {e["id"]: k for k, e in core["set_index"]["sets"].items()}
    over = core["budget"]["params"]["overhead_share"]["value"]
    rows, total = [], 0.0
    for sid, row in (hg.get("sets") or {}).items():
        rec = sets[by_id[sid]]
        gate = core["set_index"]["sets"][by_id[sid]]["gate"]
        base = min(gate_part_hours(rec, gate), work_hours(rec, scheduled=True)) - float(row.get("less_h", 0.0))
        h = base / row["games"]
        rows.append({"id": sid, "games": row["games"], "hours": round(h, 2)})
        total += h
    return {"sets": rows, "hours": round(total, 2), "clock_hours": round(total * (1 + over), 1)}


def gate_part_hours(rec, gate):
    """Hours of the parts a gate reads. Sets outside G1-G8 have none."""
    if gate not in GATES:
        return 0.0
    if "hours_split" in rec:
        return float(rec["hours_split"]["gate_parts"])
    for k in ("hours_gate_parts", "hours_first_step"):
        if k in rec:
            return float(rec[k]["value"])
    return float(rec["hours"])


def reshow(rec, core):
    """Blind re-show of a set: max(5 %, 60 items, or all if fewer) at the mean seconds per item. -> (items, hours).
    Counted on the scheduled work items (stage 1); stage 2 brings its own re-show when it is triggered."""
    rs = core["quality_control"]["reshow"]
    items = sum(w["items"] for w in rec.get("work") or [] if w.get("stage", 1) == 1)
    if not items:
        return 0, 0.0
    n = max(rs["share"]["value"] * items, min(rs["min_items"]["value"], items))
    return int(round(n)), n * (work_hours(rec, scheduled=True) * 3600.0 / items) / 3600.0


TIERS = {"must_be_right": 0.99, "hard": 0.95}


def build_rule_table(core, sets=None):
    """Per set of the index: the accuracy tier of docs/build/MISSION.md it serves and what that tier needs when games are
    the sampling unit (power.acceptance_rows at the icc of the set: icc_game, or icc_game_judgement for a judgement set)."""
    par = core["statistics"]["params"]
    out = []
    for key, e in sorted(core["set_index"]["sets"].items(), key=lambda kv: kv[1]["order"]):
        tier = e.get("tier")
        if tier not in TIERS:
            out.append({"id": e["id"], "order": e["order"], "tier": tier})
            continue
        icc = par["icc_game_judgement" if e.get("judgement") else "icc_game"]["value"]
        target = TIERS[tier]
        row = power.acceptance_rows(target, icc, tolerance_for("gate", target, core), par["power"]["value"], par["conf"]["value"],
                                    games_in_gold=e.get("games", 3))
        out.append({"id": e["id"], "order": e["order"], "tier": tier, "target": target, "icc_game": icc,
                    "games_in_gold": e.get("games", 3), "strict_n_eff": row["strict_n_eff"], "strict_games": row["strict_games"],
                    "policy_n_eff": row["policy_n_eff"], "policy_games": row["policy_games"],
                    "ceiling_n_eff": row["ceiling_n_eff"],
                    "verdict": "not shown" if e.get("games", 3) < row["strict_games"] else
                               "a perfect system can be shown" if e.get("games", 3) < row["policy_games"] else "can be shown"})
    return out


def rows_lost(rec, parts=None):
    """Rows a cut loses: every served row (whole set), or the rows whose every test reads one of the cut parts."""
    if parts is None:
        return sorted(rec["serves"])
    reads = {}
    for t in rec["statistic"].get("tests") or []:
        for r in t.get("serves") or []:
            reads.setdefault(r, set()).add(t.get("part"))
    return sorted(r for r, ps in reads.items() if ps <= set(parts))


def budget(core=None, sets=None):
    """Labels and hours per set and per pass, the two schedules, the order and the cut list, from the records."""
    core = load_core() if core is None else core
    sets = load_sets() if sets is None else sets
    b, idx = core["budget"], core["set_index"]["sets"]
    by_id = {e["id"]: k for k, e in idx.items()}
    over = b["params"]["overhead_share"]["value"]
    rates = {"2h": b["params"]["weekly_budget_h"]["value"], "5h": b["params"]["weekly_budget_mid_h"]["value"],
             "10h": b["params"]["weekly_budget_high_h"]["value"]}
    rows = []
    for key, e in sorted(idx.items(), key=lambda kv: kv[1]["order"]):
        rec = sets[key]
        n, rh = reshow(rec, core)
        h = work_hours(rec, scheduled=True)
        rows.append({"order": e["order"], "id": e["id"], "set": key, "gate": e["gate"], "in_minimum": e["in_minimum"],
                     "dropped": bool(e.get("dropped")), "tier": e.get("tier"),
                     "labels": scheduled_labels(rec), "work_items": sum(w["items"] for w in rec.get("work") or [] if w.get("stage", 1) == 1),
                     "hours": round(h, 2), "stage2_hours": round(stage2_hours(rec), 2),
                     "gate_part_hours": round(min(gate_part_hours(rec, e["gate"]), h), 2),
                     "reshow_items": n, "reshow_hours": round(rh, 2), "reshow_hours_exact": rh,
                     "unlocks": list(rec["unlocks"])[:2]})
    cum = 0.0
    for r in rows:
        if r["dropped"]:
            r["clock_hours_to_here"], r["week_to_here"] = None, None
            continue
        cum += r["hours"] * (1 + over) + r["reshow_hours"]
        r["clock_hours_to_here"] = round(cum, 1)
        r["week_to_here"] = {k: round(cum / v, 1) for k, v in rates.items()}

    # passes: every work item lies in exactly one pass
    seen, passes = {}, []
    for pid, ps in (b.get("passes") or {}).get("shared", {}).items():
        hours, items = 0.0, 0
        for sid, names in ps["fills"].items():
            rec = sets[by_id[sid]]
            hours += work_hours(rec, names)
            items += sum(w["items"] for w in rec["work"] if w["name"] in names)
            for nm in names:
                seen.setdefault((sid, nm), []).append(pid)
        passes.append({"id": pid, "name": ps["name"], "visits": ps["visits"]["value"], "unit": ps["visits"]["unit"],
                       "sets": sorted(ps["fills"]), "work_items": items, "hours": round(hours, 2)})
    own = []
    for r in rows:
        rec = sets[r["set"]]
        names = [w["name"] for w in rec.get("work") or [] if (r["id"], w["name"]) not in seen]
        if names:
            own.append({"id": f"own:{r['id']}", "sets": [r["id"]], "work_rows": len(names),
                        "work_items": sum(w["items"] for w in rec["work"] if w["name"] in names),
                        "hours": round(work_hours(rec, names), 2)})
    credits = (b.get("passes") or {}).get("overlap_credits") or []

    def schedule(pick, minimum=False):
        chosen = [r for r in rows if pick(r) and not r["dropped"]]
        ids = {r["id"] for r in chosen}
        credit = sum(c["hours"]["value"] for c in credits if set(c["sets"]) <= ids)
        active = sum(work_hours(sets[r["set"]], scheduled=True, minimum=minimum) for r in chosen) - credit
        rsh = sum(r["reshow_hours_exact"] * work_hours(sets[r["set"]], scheduled=True, minimum=minimum)
                  / max(1e-9, work_hours(sets[r["set"]], scheduled=True)) for r in chosen)
        gate = sum(min(gate_part_hours(sets[r["set"]], r["gate"]), work_hours(sets[r["set"]], scheduled=True)) for r in chosen) - credit
        gate_rs = sum(r["reshow_hours_exact"] * min(gate_part_hours(sets[r["set"]], r["gate"]), work_hours(sets[r["set"]], scheduled=True))
                      / max(1e-9, work_hours(sets[r["set"]], scheduled=True)) for r in chosen)
        clock = active * (1 + over) + rsh
        gclock = gate * (1 + over) + gate_rs
        return {"sets": len(chosen), "labels": sum(r["labels"] for r in chosen), "hours": round(active, 2),
                "overlap_credit_hours": round(credit, 2), "reshow_hours": round(rsh, 2), "clock_hours": round(clock, 1),
                "weeks": {k: round(clock / v, 1) for k, v in rates.items()},
                "gate_parts_hours": round(gate, 2), "gate_parts_clock_hours": round(gclock, 1),
                "gate_parts_weeks": {k: round(gclock / v, 1) for k, v in rates.items()}}

    cuts = []
    for c in (b.get("cut_list") or {}).get("cuts") or []:
        rec = sets[by_id[c["set"]]]
        whole = c.get("scope") == "whole_set"
        cuts.append({"id": c["id"], "set": c["set"], "scope": "whole_set" if whole else "parts",
                     "saves_h": round(work_hours(rec) if whole else work_hours(rec, c["work"]), 2),
                     "loses": rows_lost(rec, None if whole else c["parts"]),
                     "in_minimum": idx[by_id[c["set"]]]["in_minimum"]})
    schedules = {"minimum": schedule(lambda r: r["in_minimum"], minimum=True), "full": schedule(lambda r: True)}
    areas = {}
    for r in rows:
        r.pop("reshow_hours_exact")
        if r["dropped"]:
            continue
        a = areas.setdefault(idx[r["set"]]["area"], {"sets": 0, "labels": 0, "hours": 0.0})
        a["sets"] += 1
        a["labels"] += r["labels"]
        a["hours"] = round(a["hours"] + work_hours(sets[r["set"]], scheduled=True), 2)
    return {"pack": core["pack"], "version": core["version"], "date": core["date"],
            "params": {"overhead_share": over, "reshow_share": core["quality_control"]["reshow"]["share"]["value"],
                       "reshow_min_items": core["quality_control"]["reshow"]["min_items"]["value"], "weekly_hours": rates},
            "sets": rows, "by_area": areas,
            "passes": {"shared": passes, "own": own, "work_rows_in_two_passes": sorted(f"{k[0]}:{k[1]}" for k, v in seen.items() if len(v) > 1),
                       "hours_shared": round(sum(p["hours"] for p in passes), 2),
                       "hours_own": round(sum(p["hours"] for p in own), 2),
                       "overlap_credits": [{"id": c["id"], "sets": c["sets"], "hours": c["hours"]["value"]} for c in credits]},
            "schedules": {"minimum": schedules["minimum"], "full": schedules["full"],
                          "stage_2": {"hours": round(sum(r["stage2_hours"] for r in rows), 2),
                                      "sets": [r["id"] for r in rows if r["stage2_hours"]]},
                          "hold_game": hold_game_schedule(core, sets)},
            "build_rule": build_rule_table(core, sets),
            "cut_list": {"cuts": cuts, "reductions": (b.get("cut_list") or {}).get("reductions") or []}}


def _validate_budget(core, sets, problems):
    b, idx = core["budget"], core["set_index"]["sets"]
    by_id = {e["id"]: k for k, e in idx.items()}
    for k in ("weekly_budget_h", "weekly_budget_mid_h", "weekly_budget_high_h", "overhead_share", "reshow_share"):
        if k not in b.get("params", {}):
            problems.append(f"core budget.params: {k} is missing")
            return
    if any(k not in sets for k in idx):
        return   # a partial load (one file) cannot check passes or sums
    shared = (b.get("passes") or {}).get("shared") or {}
    named = {}
    for pid, ps in shared.items():
        if not re.match(r"^PASS-\d{2}$", pid) or not ps.get("name") or not is_param(ps.get("visits")):
            problems.append(f"core budget.passes.{pid}: bad id, or no name / visits param")
        if len(ps.get("fills") or {}) < 2:
            problems.append(f"core budget.passes.{pid}: a shared pass fills at least two sets")
        for sid, names in (ps.get("fills") or {}).items():
            rec = sets.get(by_id.get(sid))
            if rec is None:
                problems.append(f"core budget.passes.{pid}: set {sid} has no record")
                continue
            have = {w["name"] for w in rec.get("work") or []}
            for nm in names:
                if nm not in have:
                    problems.append(f"core budget.passes.{pid}: {sid} has no work item {nm!r}")
                if (sid, nm) in named:
                    problems.append(f"core budget.passes.{pid}: work item {sid}:{nm} is already in {named[(sid, nm)]} "
                                    f"(a label is counted in one pass only)")
                named[(sid, nm)] = pid
    for c in (b.get("passes") or {}).get("overlap_credits") or []:
        if not is_param(c.get("hours")) or any(sid not in by_id for sid in c.get("sets") or []) or not c.get("applies"):
            problems.append(f"core budget.passes.overlap_credits.{c.get('id')}: needs sets of the index, an hours param and applies")
    try:
        got = budget(core, sets)
    except KeyError as e:
        problems.append(f"core budget: cannot be computed ({e})")
        return
    hg_have, hg_want = b["schedules"].get("hold_game") or {}, got["schedules"]["hold_game"]
    if not hg_have.get("sets"):
        problems.append("core budget.schedules.hold_game: the hold-game labels the owner accepted (OQ-V6, OQ-S7) need their sets and hours")
    else:
        for k, tol in (("hours", 0.05), ("clock_hours", 0.1)):
            if not _close(hg_have.get(k), hg_want[k], tol):
                problems.append(f"core budget.schedules.hold_game.{k}: {hg_have.get(k)} is not the {hg_want[k]} of the records")
    if not _close((b["schedules"].get("stage_2") or {}).get("hours"), got["schedules"]["stage_2"]["hours"], 0.05):
        problems.append(f"core budget.schedules.stage_2.hours: is not the {got['schedules']['stage_2']['hours']} of the stage-2 work items")
    for name in ("minimum", "full"):
        want, have = got["schedules"][name], b["schedules"][name]
        for k in ("sets", "labels"):
            if have.get(k) != want[k]:
                problems.append(f"core budget.schedules.{name}.{k}: {have.get(k)} is not the {want[k]} of the records")
        for k, tol in (("hours", 0.05), ("reshow_hours", 0.05), ("clock_hours", 0.1), ("gate_parts_hours", 0.05),
                       ("gate_parts_clock_hours", 0.1)):
            if not _close(have.get(k), want[k], tol):
                problems.append(f"core budget.schedules.{name}.{k}: {have.get(k)} is not the {want[k]} of the records")
        for wk in ("weeks", "gate_parts_weeks"):
            for rate, v in want[wk].items():
                if not _close((have.get(wk) or {}).get(rate), v, 0.1):
                    problems.append(f"core budget.schedules.{name}.{wk}.{rate}: {(have.get(wk) or {}).get(rate)} is not {v}")
    cl = b.get("cut_list") or {}
    computed = {c["id"]: c for c in got["cut_list"]["cuts"]}
    ids = [c.get("id") for c in cl.get("cuts") or []]
    if ids != [f"CUT-{i:02d}" for i in range(1, len(ids) + 1)]:
        problems.append("core budget.cut_list: ids are not CUT-01.. in order")
    for c in cl.get("cuts") or []:
        w = computed.get(c.get("id"))
        if not w:
            continue
        if not _close(c.get("saves_h"), w["saves_h"], 0.05):
            problems.append(f"core budget.cut_list.{c['id']}: saves_h {c.get('saves_h')} is not the {w['saves_h']} of its work items")
        if sorted(c.get("loses") or []) != w["loses"]:
            problems.append(f"core budget.cut_list.{c['id']}: loses differs from the rows its parts carry ({w['loses']})")
        if not c.get("why"):
            problems.append(f"core budget.cut_list.{c['id']}: no why")
    for r in cl.get("reductions") or []:
        if r.get("set") not in by_id or not is_param(r.get("saves_h")) or not r.get("costs"):
            problems.append(f"core budget.cut_list.reductions.{r.get('id')}: needs a set of the index, a saves_h param and costs")


# ------------------------------------------------------------------------------------- break-even of a zero-event plan
def _zero_event_part(rec):
    return next(p for p in rec["n"]["parts"] if isinstance(p.get("basis"), dict) and p["basis"].get("fn") == "zero_event_plan")


def exposure_break_even(rec, core):
    """How far a zero-event plan clears its need, and the main-camera share at which it stops doing so.

    Only main-camera minutes that are not excluded count as exposure. needed = power.zero_event_exposure(max_rate);
    sampled = the clock minutes the plan samples; kept = 1 - core excluded_share_max. The plan holds its need while
    sampled x main-camera share x kept >= needed, so the break-even share is needed / (sampled x kept)."""
    args = _zero_event_part(rec)["basis"]["args"]
    plan = power.run_basis("zero_event_plan", args)
    need = power.zero_event_exposure(args["max_rate"])
    kept = 1 - core["quality_control"]["params"]["excluded_share_max"]["value"]
    return {"needed_min": need, "sampled_clock_min": plan["exposure"], "counted_min": plan["exposure_counted"],
            "margin": plan["exposure_counted"] / need - 1, "main_camera_share": need / (plan["exposure"] * kept),
            "exposure_share": need / plan["exposure"], "games": plan["clusters"], "kept": kept,
            "minutes_per_game": args.get("round_exposure_to")}


def dense_minutes_per_game(rec, core, main_camera_share):
    """The re-size rule of a zero-event plan when the counted main-camera share is known (statistic.exposure
    .if_share_is_lower): the fewest whole clock minutes per game whose main-camera, not excluded part holds the needed
    exposure; never fewer than the plan has. -> minutes per game, the minutes that count, the owner hours added, and
    the bound (in events per 1 / max_rate, so per game) if the plan were not re-sized."""
    be = exposure_break_even(rec, core)
    args = _zero_event_part(rec)["basis"]["args"]
    share = main_camera_share * be["kept"]
    plan = power.zero_event_plan(args["max_rate"], args.get("units_per_exposure", 1.0), round_exposure_to=be["games"],
                                 exposure_share=round(share, 9))            # one whole minute more on every game
    minutes = max(int(round(plan["exposure"] / be["games"])), int(be["minutes_per_game"]))
    grows = ((rec["statistic"].get("exposure") or {}).get("if_share_is_lower") or {}).get("work_that_grows") or []
    per_minute = sum(w["items"] * w["seconds"]["value"] for w in rec["work"] if w["name"] in grows) / 3600 / be["minutes_per_game"]
    return {"minutes_per_game": minutes, "counted_min": minutes * be["games"] * share,
            "added_h": (minutes - be["minutes_per_game"]) * per_minute, "owner_h_per_added_minute_per_game": per_minute,
            "bound_per_game_if_not_resized": power.zero_event_upper(be["sampled_clock_min"] * share) / args["max_rate"]}


def _check_break_even(where, rec, core, problems):
    """Note C2-03 of the second independent check (pack 0.1.2): a zero-event plan that rests on an assumed main-camera
    share states the share at which it stops holding its need, and what happens when the counted share is lower."""
    ex = rec["statistic"].get("exposure") or {}
    be, rule = ex.get("break_even"), ex.get("if_share_is_lower")
    if not isinstance(be, dict) or not isinstance(rule, dict):
        problems.append(f"{where} statistic.exposure: a zero-event plan states its break-even main-camera share "
                        f"(break_even) and what happens when the counted share is lower (if_share_is_lower)")
        return
    want = exposure_break_even(rec, core)
    for k, tol in (("needed_min", 0.006), ("sampled_clock_min", 1e-9), ("counted_min", 0.05), ("margin", 0.0006),
                   ("exposure_share", 0.00006)):
        if not _close(be.get(k), want[k], tol):
            problems.append(f"{where} statistic.exposure.break_even.{k}: {be.get(k)} is not the {want[k]:.4f} the plan gives")
    got = be.get("main_camera_share")
    if not isinstance(got, (int, float)) or not want["main_camera_share"] <= got <= want["main_camera_share"] + 0.001:
        problems.append(f"{where} statistic.exposure.break_even.main_camera_share: {got} is not the break-even share "
                        f"{want['main_camera_share']:.4f} rounded up to three places")
    assumed = (ex.get("main_camera_share") or {}).get("value")
    if isinstance(assumed, (int, float)) and assumed < want["main_camera_share"]:
        problems.append(f"{where} statistic.exposure: the assumed main-camera share {assumed} is below the break-even "
                        f"{want['main_camera_share']:.4f}: the plan does not hold its need")
    for k in ("trigger", "then", "never"):
        if not rule.get(k):
            problems.append(f"{where} statistic.exposure.if_share_is_lower: no {k}")
    if isinstance(got, (int, float)) and str(got) not in str(rule.get("trigger", "")):
        problems.append(f"{where} statistic.exposure.if_share_is_lower.trigger: must name the break-even share {got}")
    names = {w["name"] for w in rec.get("work") or []}
    if not rule.get("work_that_grows") or set(rule["work_that_grows"]) - names:
        problems.append(f"{where} statistic.exposure.if_share_is_lower.work_that_grows: must name work items of the record")
        return
    rows = rule.get("examples") or []
    if len(rows) < 3 or not any(isinstance(r.get("main_camera_share"), (int, float)) and r["main_camera_share"] < want["main_camera_share"]
                                for r in rows):
        problems.append(f"{where} statistic.exposure.if_share_is_lower.examples: at least three rows, one of them below "
                        f"the break-even share")
    for r in rows:
        w = dense_minutes_per_game(rec, core, r["main_camera_share"])
        for k, tol in (("minutes_per_game", 1e-9), ("counted_min", 0.05), ("added_h", 0.006), ("bound_per_game_if_not_resized", 0.0006)):
            if not _close(r.get(k), w[k], tol):
                problems.append(f"{where} statistic.exposure.if_share_is_lower.examples: at a share of {r['main_camera_share']} "
                                f"{k} is {w[k]:.3f}, the record says {r.get(k)}")
    per = dense_minutes_per_game(rec, core, assumed or 1.0)["owner_h_per_added_minute_per_game"]
    if not _close(rule.get("owner_h_per_added_minute_per_game"), per, 0.006):
        problems.append(f"{where} statistic.exposure.if_share_is_lower.owner_h_per_added_minute_per_game: "
                        f"{rule.get('owner_h_per_added_minute_per_game')} is not the {per:.3f} h its work items give")


# ------------------------------------------------------------------------------------------------------------- record lint
def _check_part(where, part, core, stat, problems, rec_strata=None):
    for k in ("name", "what", "basis", "labels"):
        if part.get(k) in (None, ""):
            problems.append(f"{where}: no {k}")
            return
    basis = part["basis"]
    if not isinstance(basis, dict) or basis.get("fn") not in power.BASIS_FUNCTIONS:
        problems.append(f"{where}: basis.fn must be one of {sorted(power.BASIS_FUNCTIONS)}")
        return
    args = basis.get("args") or {}
    try:
        got = power.run_basis(basis["fn"], args)
    except Exception as e:  # noqa: BLE001
        problems.append(f"{where}: power.{basis['fn']} failed: {e}")
        return
    if part.get("allow_for_exclusions"):
        # the part is sized so that the allowed excluded share still leaves what the plan needs
        ratio = got["clusters"] / got["labels"] if got["labels"] else 1.0
        got = dict(got, labels=needed_with_exclusions(got["labels"], core))
        got["clusters"] = int(math.ceil(got["labels"] * ratio - 1e-9))
    if abs(got["labels"] - part["labels"]) > 1:
        problems.append(f"{where}: power.{basis['fn']} gives {got['labels']} labels, the record says {part['labels']}")
    if "clusters" in part and abs(got["clusters"] - part["clusters"]) > 1:
        problems.append(f"{where}: power.{basis['fn']} gives {got['clusters']} clusters, the record says {part['clusters']}")
    if basis["fn"] == "zero_event_plan":
        ex = stat.get("exposure") or {}
        mc = (ex.get("main_camera_share") or {}).get("value")
        want = None if mc is None else round(mc * (1 - core["quality_control"]["params"]["excluded_share_max"]["value"]), 4)
        if want is None or not _close(ex.get("exposure_share"), want, 1e-4) or not _close(args.get("exposure_share"), want, 1e-4):
            problems.append(f"{where}: a zero-event plan counts only the exposure that carries truth: statistic.exposure "
                            f"needs main_camera_share, and exposure_share (record and basis) must be {want}")
    # tolerance and icc follow the pack
    if basis["fn"] == "plan":
        tier = part.get("tier")
        if tier not in ("gate", "class"):
            problems.append(f"{where}: a plan needs tier gate or class")
        else:
            want = tolerance_for(tier, args.get("target", 0), core)
            if not _close(args.get("tolerance"), want, 1e-9) and not part.get("tolerance_why"):
                problems.append(f"{where}: tolerance {args.get('tolerance')} is not the policy value {want} "
                                f"of tier {tier} (give tolerance_why to depart from it)")
        for k, pname in (("power", "power"), ("conf", "conf")):
            if k in args and not _close(args[k], P(pname, core), 1e-9):
                problems.append(f"{where}: {k} {args[k]} is not the pack value {P(pname, core)}")
    if "icc" in args and args["icc"] != 0:
        if not _close(args["icc"], stat.get("icc", {}).get("value"), 1e-9) and not part.get("icc_why"):
            problems.append(f"{where}: icc {args['icc']} is not the icc of the record's statistic (give icc_why)")
    if args.get("weight_deff", 1.0) != 1.0 and (stat.get("weighting") or {}).get("kind") == "measured_on_the_draw":
        # the weights are those the draw stored; the plan holds the largest design effect it can carry
        w = stat["weighting"]
        if not is_param(w.get("measured")) or not _close(w.get("design_effect"), args["weight_deff"], 0.0005):
            problems.append(f"{where}: measured weighting needs a measured param, and design_effect equal to weight_deff")
        elif w["measured"]["value"] > args["weight_deff"] + 1e-9:
            problems.append(f"{where}: the measured design effect {w['measured']['value']} is above the {args['weight_deff']} "
                            f"the plan can carry: the sample cannot show its threshold")
    elif args.get("weight_deff", 1.0) != 1.0:
        w = stat.get("weighting") or {}
        dim = w.get("dimension")
        sample = (rec_strata or {}).get(dim)
        if not sample or not isinstance(w.get("population"), dict) or not evidence_ok(w.get("evidence"), core):
            problems.append(f"{where}: weight_deff needs statistic.weighting {{dimension, population, evidence, design_effect}}")
        else:
            try:
                want = power.weighting_design_effect(w["population"], sample)
                if not _close(w.get("design_effect"), want, 0.005) or not _close(args["weight_deff"], want, 0.005):
                    problems.append(f"{where}: weight_deff {args['weight_deff']} is not the {want:.3f} its strata give")
            except ValueError as e:
                problems.append(f"{where}: weighting: {e}")
    if "at_least" in part:
        try:
            floor = power.run_basis(part["at_least"]["fn"], part["at_least"].get("args") or {})["labels"]
            if part["labels"] < floor:
                problems.append(f"{where}: {part['labels']} labels are below the {floor} its at_least plan needs")
            if "needs" in part["at_least"] and abs(part["at_least"]["needs"] - floor) > 1:
                problems.append(f"{where}: at_least.needs {part['at_least']['needs']} is not the {floor} power.py gives")
        except Exception as e:  # noqa: BLE001
            problems.append(f"{where}: at_least failed: {e}")


def _validate_record(key, rec, core, problems):
    where = f"set {key}"
    idx = core["set_index"]["sets"].get(key)
    if idx is None:
        problems.append(f"{where}: not in the set index")
        return
    for k in RECORD_KEYS:
        if k not in rec or rec[k] in (None, "", [], {}):
            problems.append(f"{where}: no {k}")
    if any(p.startswith(where + ": no ") for p in problems):
        return
    for k in ("id", "gate", "unit", "order"):
        if rec[k] != idx[k]:
            problems.append(f"{where}: {k} {rec[k]!r} differs from the index ({idx[k]!r})")
    if sorted(rec["serves"]) != sorted(idx["serves"]):
        problems.append(f"{where}: serves differs from the index ({sorted(set(rec['serves']) ^ set(idx['serves']))})")
    if AREA_OF_FILE.get(rec.get("_file")) != idx["area"] or rec.get("_file") != idx["file"]:
        problems.append(f"{where}: written in {rec.get('_file')}, the index says {idx['file']}")

    def _forbidden(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in FORBIDDEN_KEYS:
                    problems.append(f"{where}: key {path}{k} marks the set as reusable for training")
                _forbidden(v, f"{path}{k}.")
        elif isinstance(o, list):
            for v in o:
                _forbidden(v, path)
    _forbidden(rec)
    if rec["training_use"] != "never":
        problems.append(f"{where}: training_use must be never (R-HR-07)")

    # params of the record
    for path, p in walk_params({k: v for k, v in rec.items() if not k.startswith("_")}):
        for k in PARAM_KEYS:
            if p.get(k) in (None, ""):
                problems.append(f"{where} {path}: param has no {k}")
        if p.get("evidence") and not evidence_ok(p["evidence"], core):
            problems.append(f"{where} {path}: evidence does not start with a known tag")

    # schema
    fields = (rec["schema"] or {}).get("fields") or {}
    if not fields:
        problems.append(f"{where}: schema.fields is empty")
    for fname, f in fields.items():
        if not isinstance(f, dict) or not f.get("type"):
            problems.append(f"{where} schema.{fname}: no type")
            continue
        if f["type"] == "enum":
            _, prob = enum_values(f.get("enum"), core)
            if prob:
                problems.append(f"{where} schema.{fname}: {prob}")
        if f.get("proposed_enum"):
            e = (core.get("enums") or {}).get(f["proposed_enum"])
            if not isinstance(e, dict) or not e.get("values"):
                problems.append(f"{where} schema.{fname}: class list {f['proposed_enum']!r} is not in core.enums")
            elif isinstance(f.get("values"), list) and [v for v in f["values"] if v not in e["values"]]:
                problems.append(f"{where} schema.{fname}: values that core.enums.{f['proposed_enum']} does not hold")
        if "range" in f and "source" in f:
            try:
                if list(dig(_repo_yaml(f["source"]["file"]), f["source"]["path"])) != list(f["range"]):
                    problems.append(f"{where} schema.{fname}: range differs from {f['source']['file']}")
            except (KeyError, FileNotFoundError):
                problems.append(f"{where} schema.{fname}: range source not found")
    for need in ("labeller", "confirmed_by", "status"):
        if need not in fields:
            problems.append(f"{where} schema: field {need} is missing (R-HR-05, R-HR-16)")

    # statistic
    stat = rec["statistic"]
    rules, methods = core["statistics"]["decision_rules"], core["statistics"]["interval_methods"]
    covered = set()
    part_names = {p.get("name") for p in rec["n"].get("parts") or []}
    for i, t in enumerate(stat.get("tests") or []):
        for k in ("name", "computes", "decision_rule", "interval_method"):
            if not t.get(k):
                problems.append(f"{where} statistic.tests[{i}]: no {k}")
        if not t.get("serves"):
            # truth the build asks and no requirement row names yet: the test names its layer (core build.layers)
            layer = (core.get("build") or {}).get("layers", {}).get(t.get("build_layer")) or {}
            parts_of = (layer.get("sets") or {}).get(idx["id"]) or []
            if not layer.get("row_pending") or t.get("part") not in parts_of:
                problems.append(f"{where} statistic.tests[{i}]: no serves (or a build_layer whose core build.layers "
                                f"entry lists this part and has row_pending)")
        if t.get("decision_rule") == "zero_gate" and not t.get("row_is_literal_zero") and not t.get("owner_decision"):
            problems.append(f"{where} statistic.tests[{i}]: a zero_gate needs row_is_literal_zero, the words of the row "
                            f"that say 0, never or 100 %; a row that names a share below 1 is a share_gate (or "
                            f"owner_decision, the answered question by which the owner accepted the zero rule)")
        if t.get("owner_decision") and (t.get("decision_rule") != "zero_gate" or t.get("row_is_literal_zero")):
            problems.append(f"{where} statistic.tests[{i}]: owner_decision is only for a zero_gate on a row that does "
                            f"not say zero, and stands in place of row_is_literal_zero")
        if t.get("decision_rule") not in rules:
            problems.append(f"{where} statistic.tests[{i}]: decision rule {t.get('decision_rule')!r} is not in core")
        if t.get("interval_method") not in methods:
            problems.append(f"{where} statistic.tests[{i}]: interval method {t.get('interval_method')!r} is not in core")
        if t.get("part") not in part_names:
            problems.append(f"{where} statistic.tests[{i}]: part {t.get('part')!r} is not a part of n")
        covered |= set(t.get("serves") or [])
    missing = set(rec["serves"]) - covered
    if missing:
        problems.append(f"{where}: served rows without a statistic: {sorted(missing)}")
    if covered - set(rec["serves"]):
        problems.append(f"{where}: statistic rows that the set does not serve: {sorted(covered - set(rec['serves']))}")
    for k in ("cluster_unit", "icc", "cluster_size", "design_effect"):
        if stat.get(k) in (None, ""):
            problems.append(f"{where} statistic: no {k}")
    if isinstance(stat.get("icc"), dict) and stat.get("cluster_size") and stat.get("design_effect") is not None:
        want = power.design_effect(stat["cluster_size"], stat["icc"].get("value", 0))
        if not _close(stat["design_effect"], want, 0.005):
            problems.append(f"{where} statistic: design_effect {stat['design_effect']} is not 1 + (m - 1) x icc = {want:.3f}")
        pname = stat["icc"].get("param")
        if pname and not _close(P(pname, core) if pname in core["statistics"]["params"] else None,
                                stat["icc"].get("value"), 1e-9):
            problems.append(f"{where} statistic: icc differs from core statistics.params.{pname}")

    # n
    n = rec["n"]
    parts = n.get("parts") or []
    if not parts:
        problems.append(f"{where} n: no parts")
    for i, part in enumerate(parts):
        _check_part(f"{where} n.parts[{part.get('name', i)}]", part, core, stat, problems, rec.get("strata"))
        if part.get("inside") and part["inside"] not in part_names:
            problems.append(f"{where} n.parts[{part.get('name', i)}]: inside names no part")
    if any(isinstance(p.get("basis"), dict) and p["basis"].get("fn") == "zero_event_plan" for p in parts):
        _check_break_even(where, rec, core, problems)
    own = [p.get("labels", 0) for p in parts if not p.get("inside") and isinstance(p.get("labels"), (int, float))]
    if n.get("combine") not in ("sum", "max"):
        problems.append(f"{where} n: combine must be sum or max")
    elif own:
        want = sum(own) if n["combine"] == "sum" else max(own)
        if not _close(n.get("labels"), want, 1):
            problems.append(f"{where} n: labels {n.get('labels')} is not the {n['combine']} of its parts ({want})")
    if not isinstance(n.get("clusters"), (int, float)) or n["clusters"] < 1:
        problems.append(f"{where} n: clusters is missing")
    if not n.get("per_stratum"):
        problems.append(f"{where} n: per_stratum is missing")
    for i, row in enumerate(n.get("named_n") or []):
        for k in ("named", "source", "verdict"):
            if not row.get(k):
                problems.append(f"{where} n.named_n[{i}]: no {k}")
        for j, chk in enumerate(row.get("checks") or []):
            check_examined(f"{where} n.named_n[{i}].checks[{j}]", chk, problems)
    for i, row in enumerate(n.get("derived") or []):
        try:
            got = power.run_basis(row["basis"]["fn"], row["basis"].get("args") or {})["labels"]
            if abs(got - row["needs"]) > 1:
                problems.append(f"{where} n.derived[{i}]: power.py gives {got}, the record says {row['needs']}")
            if "available_n" in row and not row.get("top_up") and not row.get("short_why"):
                floor = needed_with_exclusions(row["needs"], core)
                if row["available_n"] < floor:
                    problems.append(f"{where} n.derived[{i}]: available_n {row['available_n']} is below the {floor} that "
                                    f"leave {row['needs']} after the allowed excluded share (give top_up or short_why)")
        except Exception as e:  # noqa: BLE001
            problems.append(f"{where} n.derived[{i}]: {e}")

    # strata
    strata = rec["strata"]
    if not isinstance(strata, dict):
        problems.append(f"{where}: strata must be a mapping of dimensions")
    else:
        for dim, shares in strata.items():
            if not isinstance(shares, dict) or not shares:
                problems.append(f"{where} strata.{dim}: no shares")
            elif any(not isinstance(v, (int, float)) or v <= 0 for v in shares.values()) \
                    or abs(sum(shares.values()) - 1.0) > 1e-6:
                problems.append(f"{where} strata.{dim}: shares sum to {sum(shares.values()):.4f}, not 1")
            if dim == "game" and isinstance(shares, dict):   # one vocabulary: a game is named by its code
                codes = {c for r, v in core["game_pool"]["roles"].items() if isinstance(v, dict) for c in v.get("codes", [])}
                for g in shares:
                    if g not in codes:
                        problems.append(f"{where} strata.game: {g!r} is not a game code of core game_pool.roles")

    # pre-label, labeller, second labeller
    pl = rec["pre_label"]
    if not isinstance(pl.get("allowed"), bool):
        problems.append(f"{where} pre_label: allowed must be true or false")
    for k in ("by", "why", "checks"):
        if not pl.get(k):
            problems.append(f"{where} pre_label: no {k}")
    if pl.get("allowed") is True and not (pl.get("pilot") or pl.get("condition")):
        problems.append(f"{where} pre_label: allowed needs a measured pilot or a condition")
    if pl.get("allowed") is False and not pl.get("pilot"):
        problems.append(f"{where} pre_label: a refusal names the pilot that measured it")
    cc = core["quality_control"]["consistency_checks"]
    for c in list(pl.get("checks") or []) + list(rec["consistency_checks"]):
        if c not in cc:
            problems.append(f"{where}: consistency check {c} is not in core")
    if rec["labeller"] != "owner":
        problems.append(f"{where}: labeller must be owner (R-HR-12: only his confirmed labels are gold)")
    sls = rec["second_labeller_share"]
    if not is_param(sls) or not 0 <= sls.get("value", -1) <= 1:
        problems.append(f"{where}: second_labeller_share must be a param between 0 and 1")

    # hours
    spl = rec["seconds_per_label"]
    if not is_param(spl) or not spl.get("value", 0) > 0:
        problems.append(f"{where}: seconds_per_label must be a param above 0")
    work = rec.get("work") or []
    hours = rec["hours"]
    if work:
        total = 0.0
        for w in work:
            if not w.get("name") or not isinstance(w.get("items"), (int, float)) or not is_param(w.get("seconds")):
                problems.append(f"{where} work: every row needs name, items and a seconds param")
                continue
            total += w["items"] * w["seconds"]["value"]
        if not _close(hours, total / 3600, 0.05):
            problems.append(f"{where}: hours {hours} is not the sum of items x seconds / 3600 = {total / 3600:.2f}")
        if is_param(spl) and isinstance(n.get("labels"), (int, float)) \
                and not _close(n["labels"] * spl["value"] / 3600, hours, max(0.05, 0.02 * hours)):
            problems.append(f"{where}: labels x seconds_per_label / 3600 = {n['labels'] * spl['value'] / 3600:.2f} h, "
                            f"not the {hours} h of the work items")
    elif is_param(spl) and isinstance(n.get("labels"), (int, float)):
        if not _close(hours, n["labels"] * spl["value"] / 3600, 0.05):
            problems.append(f"{where}: hours {hours} is not labels x seconds / 3600 = "
                            f"{n['labels'] * spl['value'] / 3600:.2f}")

    # agreement
    ag = rec["agreement"]
    kinds = core["quality_control"]["agreement"]["by_kind"]
    for a in [ag] + list(ag.get("also") or []):
        kind = kinds.get(a.get("kind"))
        if not kind or not a.get("statistic"):
            problems.append(f"{where} agreement: kind {a.get('kind')!r} is not in core, or no statistic")
            continue
        tier = "min_gate" if idx["gate"] in GATES else "min_class"
        if "max_m" in kind:
            if a.get("threshold") is None or a["threshold"] > kind["max_m"]:
                problems.append(f"{where} agreement: threshold must be at most {kind['max_m']} m")
        elif a.get("threshold") is None or a["threshold"] < kind[tier]:
            problems.append(f"{where} agreement: threshold {a.get('threshold')} is below the policy {kind[tier]}")

    ex = rec["existing"]
    if not isinstance(ex, dict) or not ex.get("v0") or not ex.get("reusable"):
        problems.append(f"{where} existing: needs v0 and reusable")
    if not isinstance(rec["unlocks"], list):
        problems.append(f"{where}: unlocks must be a list")


GUIDE_KEYS = ("pack", "version", "guide_version", "date", "status", "scope", "general_rules", "procedures", "anchors", "chapters")
CHAPTER_MIN = {"refs": 1, "rules": 3, "edge_cases": 2, "examples": 1}
FOLLOW_UP_KINDS = ("requirement", "decision", "baseline", "repo", "tool")
_FILE_REF = re.compile(r"(?:config|docs|registry|results|tools)/[\w/.\-]+\.(?:yaml|md|csv|json|py)")


def validate_guide(core, guide, problems):
    """Lint of config/gold_v1/guide.yaml: one chapter per set of the index and none besides, every chapter with its
    references, rules, edge cases and examples, every cited file, general rule and set id real."""
    for k in GUIDE_KEYS:
        if k not in guide:
            problems.append(f"guide: section {k} is missing")
    if any(p.startswith("guide: section") for p in problems):
        return
    if guide["pack"] != core["pack"] or str(guide["version"]) != str(core["version"]):
        problems.append("guide: pack and version must be those of core.yaml")
    rules = guide["general_rules"]
    if list(rules) != [f"GP-{i:02d}" for i in range(1, len(rules) + 1)]:
        problems.append("guide general_rules: ids are not GP-01.. in order")
    for k, r in rules.items():
        for f in ("name", "rule", "from", "applies_to"):
            if not (isinstance(r, dict) and r.get(f)):
                problems.append(f"guide general_rules.{k}: no {f}")
    for k, a in guide["anchors"].items():
        if not (isinstance(a, dict) and a.get("frame") and a.get("source")):
            problems.append(f"guide anchors.{k}: needs frame and source")
    index = core["set_index"]["sets"]
    ids = {e["id"] for e in index.values()}
    for key in index:
        if key not in guide["chapters"]:
            problems.append(f"guide: set {key} has no chapter")
    for key, ch in guide["chapters"].items():
        where = f"guide chapter {key}"
        if key not in index:
            problems.append(f"{where}: no set of that name in the index")
        if not isinstance(ch, dict):
            problems.append(f"{where}: not a mapping")
            continue
        for f, least in CHAPTER_MIN.items():
            v = ch.get(f)
            if not isinstance(v, list) or len(v) < least or not all(isinstance(x, str) and x.strip() for x in v):
                problems.append(f"{where}: {f} needs at least {least} text item(s)")
        if "to_confirm" in ch and not (isinstance(ch["to_confirm"], list) and all(isinstance(x, str) for x in ch["to_confirm"])):
            problems.append(f"{where}: to_confirm must be a list of texts")
    text = yaml.safe_dump(guide, allow_unicode=True, width=100000)
    for rel in sorted(set(_FILE_REF.findall(text))):
        if not (REPO / rel).exists():
            problems.append(f"guide: cites {rel}, which does not exist")
    for gp in sorted(set(re.findall(r"GP-\d\d", text))):
        if gp not in rules:
            problems.append(f"guide: cites {gp}, which is not a general rule")
    for sid in sorted(set(re.findall(r"GS-(?:VIS|STA|TAC)-\d\d", text))):
        if sid not in ids:
            problems.append(f"guide: cites {sid}, which is not a set of the index")
    for k in FORBIDDEN_KEYS:
        if re.search(rf"^\s*{k}:", text, re.M):
            problems.append(f"guide: key {k} is not allowed")


def _validate_follow_ups(core, problems):
    """Open questions of the set files and the follow-up edits: ids in order, every field there, every cited question real."""
    known = author_questions()
    for qid, stem in known.items():
        if not re.match(r"^OQ-[VST]\d+$", str(qid)):
            problems.append(f"{stem} open_questions_proposed: id {qid!r} is not OQ-V<n>, OQ-S<n> or OQ-T<n>")
    for stem in SET_FILES:
        p = _set_path(stem)
        if not p.exists():
            continue
        for q in (load_yaml_strict(p) or {}).get("open_questions_proposed") or []:
            for f in ("question", "recommended"):
                if not q.get(f):
                    problems.append(f"{stem} open_questions_proposed.{q.get('id')}: no {f}")
    own_ids = {q.get("id") for q in core["open_questions"]}
    for r in (core.get("questions_first") or {}).get("rows") or []:
        if r.get("id") not in own_ids | set(known):
            problems.append(f"core questions_first: {r.get('id')} is not an open question of the pack")
        if not (r.get("short") and r.get("answer")):
            problems.append(f"core questions_first.{r.get('id')}: needs short and answer")
    fu = core.get("follow_ups")
    if fu is None:
        return
    rows = fu.get("rows") or []
    if [r.get("id") for r in rows] != [f"FU-{i:02d}" for i in range(1, len(rows) + 1)]:
        problems.append("core follow_ups: ids are not FU-01.. in order")
    own = {q.get("id") for q in core["open_questions"]}
    for r in rows:
        where = f"core follow_ups.{r.get('id')}"
        for f in ("where", "now", "proposed", "why"):
            if not r.get(f):
                problems.append(f"{where}: no {f}")
        if r.get("kind") not in FOLLOW_UP_KINDS:
            problems.append(f"{where}: kind must be one of {list(FOLLOW_UP_KINDS)}")
        q = r.get("question")
        if q and str(q).split(" ")[0] not in own | set(known):
            problems.append(f"{where}: question {q!r} is not an open question of the pack")


QUESTION_STATES = ("answered", "answered_to_do", "open")


def _validate_review1(core, sets, problems):
    """Rules added by review loop 1 (pack 0.1.1): the build rule, the split by game, pilots, questions and to-dos, tools."""
    st, par = core["statistics"], core["statistics"]["params"]
    icc = par["icc_game"]["value"]
    # the across-games floor follows from the measured icc, and the build-rule anchors are recomputed
    want = power.games_needed(135, icc)
    if par["min_games_across"]["value"] != want:
        problems.append(f"core statistics.params.min_games_across: {par['min_games_across']['value']} is not "
                        f"power.games_needed(135, icc_game {icc}) = {want}")
    for a in (st.get("build_rule") or {}).get("anchors") or []:
        got = power.acceptance_rows(a["target"], icc, a["tolerance"], par["power"]["value"], par["conf"]["value"])
        for k, v in a["expect"].items():
            if got[k] != v:
                problems.append(f"core statistics.build_rule.anchors: target {a['target']} {k} is {got[k]}, the pack says {v}")
    if not (st.get("build_rule") or {}).get("anchors"):
        problems.append("core statistics.build_rule: missing (the acceptance rule of docs/build/MISSION.md beside the within-gold rule)")
    # tiers
    for key, e in core["set_index"]["sets"].items():
        if e.get("tier") not in tuple(TIERS) + ("no_share",):
            problems.append(f"index {key}: tier must be must_be_right, hard or no_share (the accuracy tier of the build it serves)")
    # pilots: a pre-label opens only on enough items and enough right
    pol = core["protocol"]["pre_label_policy"]
    n_min, acc = pol["params"]["prelabel_min_pilot_items"]["value"], pol["params"]["prelabel_min_accuracy"]["value"]
    for row in pol.get("measured") or []:
        if "pilot_items" not in row or "right" not in row or "opens" not in row:
            problems.append(f"core protocol.pre_label_policy.measured {row.get('label_type')!r}: needs pilot_items, right and opens")
            continue
        ok = row["pilot_items"] >= n_min and row["right"] / max(1, row["pilot_items"]) >= acc
        if bool(row["opens"]) != ok:
            problems.append(f"core protocol.pre_label_policy.measured {row.get('label_type')!r}: opens {row['opens']} against "
                            f"{row['right']} of {row['pilot_items']} (floor {n_min} items, {acc} right)")
    # questions: a state each; a to-do for every yes that cannot close its question
    todos = {t.get("id"): t for t in (core.get("to_dos") or {}).get("rows") or []}
    if list(todos) != [f"TD-{i:02d}" for i in range(1, len(todos) + 1)]:
        problems.append("core to_dos: ids are not TD-01.. in order")
    for t in todos.values():
        for k in ("who", "what", "waits_for", "question"):
            if not t.get(k):
                problems.append(f"core to_dos.{t.get('id')}: no {k}")
        if t.get("who") not in ("owner", "session"):
            problems.append(f"core to_dos.{t.get('id')}: who must be owner or session")
    qs = [(q, "core") for q in core["open_questions"]]
    for stem in SET_FILES:
        pth = _set_path(stem)
        if pth.exists():
            qs += [(q, stem) for q in (load_yaml_strict(pth) or {}).get("open_questions_proposed") or []]
    cited = set()
    for q, where in qs:
        state = q.get("status")
        if state not in QUESTION_STATES:
            problems.append(f"{where} question {q.get('id')}: status must be one of {list(QUESTION_STATES)}")
        if state in ("answered", "answered_to_do") and not (q.get("answered") and q.get("applied")):
            problems.append(f"{where} question {q.get('id')}: an answered question needs answered (date) and applied (what changed)")
        if state == "answered_to_do":
            if q.get("to_do") not in todos:
                problems.append(f"{where} question {q.get('id')}: to_do {q.get('to_do')!r} is not in core to_dos")
            cited.add(q.get("to_do"))
        if state == "open" and not q.get("opened"):
            problems.append(f"{where} question {q.get('id')}: an open question needs opened (date)")
    known_q = {q.get("id") for q, _ in qs}
    for t in todos.values():
        if t.get("question") not in known_q:
            problems.append(f"core to_dos.{t.get('id')}: question {t.get('question')!r} is not a question of the pack")
    # the split by game
    gp = core["game_pool"]
    dev = gp["roles"]["development"]
    if dev.get("games") != len(dev.get("codes") or []) or dev.get("training", 0) + dev.get("holdout", 0) != dev.get("games"):
        problems.append("core game_pool.roles.development: games, codes, training and holdout do not add up")
    if list(dev.get("holdout_codes") or []) != list(dev.get("codes") or [])[:dev.get("holdout", 0)]:
        problems.append("core game_pool.roles.development: holdout_codes are not the first codes of the role")
    # gold v0 is frozen gold (R-VA-17): its games are held out, so the role interim exists and the roles fill the pool
    interim = gp["roles"].get("interim")
    if not isinstance(interim, dict) or not interim.get("codes"):
        problems.append("core game_pool.roles.interim: missing (the recordings that hold gold v0 items and have no "
                        "gold-v1 role are held-out games with codes of their own)")
    else:
        roles = {r: v for r, v in gp["roles"].items() if isinstance(v, dict)}
        after = sum(len(v.get("added_after_draw") or []) for r, v in roles.items() if r != "development")   # held out after the draw
        coded = sum(v.get("games", 0) for r, v in roles.items() if r not in ("interim", "development")) - after
        if sum(v.get("games", 0) for v in roles.values()) != gp["pool"]["recordings"]["value"]:
            problems.append("core game_pool.roles: the roles do not add up to the recordings of the pool")
        res = gp["selection_rule"]["result"]
        if res["recordings_held_out"]["value"] != coded + interim["games"] + after:
            problems.append(f"core game_pool.selection_rule.result.recordings_held_out: "
                            f"{res['recordings_held_out']['value']} is not the {coded} coded games plus the "
                            f"{interim['games']} interim games"
                            + (f" plus the {after} recording(s) held out after the draw" if after else ""))
        with_role = interim.get("gold_v0_games_with_a_gold_v1_role") or []
        gold_codes = {c for r, v in roles.items() if r not in ("interim", "development") for c in v.get("codes") or []}
        if set(with_role) - gold_codes:
            problems.append("core game_pool.roles.interim.gold_v0_games_with_a_gold_v1_role: a code that has no gold-v1 role")
        if interim.get("gold_v0_games") != interim["games"] + len(with_role) \
                or (res.get("gold_v0_games") or {}).get("value") != interim.get("gold_v0_games"):
            problems.append("core game_pool.roles.interim: gold_v0_games is not the interim games plus the gold v0 "
                            "games with a gold-v1 role (and selection_rule.result.gold_v0_games must say the same)")
        if res["development_games_with_a_gold_item"]["value"] != 0:
            problems.append("core game_pool.selection_rule.result: a development game holds a gold item")
    # a zero rule on a row that does not say zero stands only on an answered question of the owner
    states = {q.get("id"): q.get("status") for q, _ in qs}
    for key, rec in (sets or {}).items():
        for i, t in enumerate((rec.get("statistic") or {}).get("tests") or []):
            od = t.get("owner_decision")
            if od and states.get(od) not in ("answered", "answered_to_do"):
                problems.append(f"set {key} statistic.tests[{i}]: owner_decision {od!r} is not an answered question of the pack")
    # tools: a set with a pixel field or a stepped frame mark on a player cannot use a page that takes keys only
    tools = core["protocol"]["tools"]
    for key, rec in (sets or {}).items():
        e = core["set_index"]["sets"].get(key) or {}
        fields = (rec.get("schema") or {}).get("fields") or {}
        pixel = [f for f, v in fields.items() if isinstance(v, dict) and v.get("unit") == "pixel"]
        choice = ((tools.get("by_set") or {}).get(e.get("id")) or tools["by_unit"].get(e.get("unit")) or {}).get("choice")
        if pixel and choice != "cvat":
            problems.append(f"set {key}: fields {pixel} are pixel clicks but its tool is {choice!r} "
                            f"(core protocol.tools.by_set must send it to cvat)")
    # the build: every layer names sets and parts that exist; the truth of the first milestones is labelled first
    b = core.get("build") or {}
    by_id = {e["id"]: k for k, e in core["set_index"]["sets"].items()}
    for L in [f"L{i}" for i in range(9)]:
        row = (b.get("layers") or {}).get(L)
        if not row:
            problems.append(f"core build.layers: {L} is missing")
            continue
        for sid, parts in (row.get("sets") or {}).items():
            if sid not in by_id:
                problems.append(f"core build.layers.{L}: set {sid} is not in the index")
            elif sets and by_id[sid] in sets:
                have = {p.get("name") for p in sets[by_id[sid]]["n"].get("parts") or []}
                for pn in parts:
                    if pn not in have:
                        problems.append(f"core build.layers.{L}: {sid} has no part {pn!r}")
    ms = b.get("milestones") or {}
    order = {e["id"]: e["order"] for e in core["set_index"]["sets"].values()}
    for m, row in ms.items():
        # truth a milestone needs whose place in the order the owner has decided otherwise: it stays where he put it
        # and is named here with the open question that asks him again. Once he has answered, the entry must go.
        for pend in (row or {}).get("pending") or []:
            sid, q = pend.get("set"), pend.get("pending_question")
            if sid not in by_id or not pend.get("why"):
                problems.append(f"core build.milestones.{m}.pending: needs a set of the index and a why")
            if sid in ((row or {}).get("sets") or []):
                problems.append(f"core build.milestones.{m}: {sid} is both in sets and pending")
            if states.get(q) != "open":
                problems.append(f"core build.milestones.{m}.pending: {sid} waits for {q!r}, which is not an open question: "
                                f"move the set into sets (and into the early orders) or drop the entry")
    early = [sid for m in ("M0", "M1") for sid in (ms.get(m) or {}).get("sets") or []]
    if not early:
        problems.append("core build.milestones: M0 and M1 need their sets")
    elif sorted(order.get(sid, 99) for sid in early) != list(range(1, len(early) + 1)):
        problems.append(f"core build.milestones: the sets of M0 and M1 ({early}) must be orders 1 to {len(early)}")
    for sid in early:
        k = by_id.get(sid)
        if k and not core["set_index"]["sets"][k].get("in_minimum"):
            problems.append(f"core build.milestones: {sid} is truth of M0 or M1 and must be in the minimum schedule")
    for key, e in core["set_index"]["sets"].items():
        if e.get("dropped") and e.get("in_minimum"):
            problems.append(f"index {key}: a dropped set cannot be in the minimum schedule")


def index_games(summary):
    """set id -> the gold games the largest part of the set lies on (core set_index.tiers.reading; note C2-02 of the
    second independent check, pack 0.1.2).

    summary = results/gold_test/sampler.json. The largest part of a set is its row with the most items (filled, or the
    target when the row is not drawn yet); rows that are pieces of one record part (part_of) count as one part. Its
    games are the distinct game codes its items lie on (game_codes). Ties go to the part on more games."""
    groups = {}
    for r in summary.get("parts") or []:
        g = groups.setdefault(r["set"], {}).setdefault(r.get("part_of") or r["part"], {"items": 0, "codes": set(), "known": True})
        g["items"] += r["filled"] if r.get("filled") is not None else (r.get("target") or 0)
        g["codes"] |= set(r.get("game_codes") or [])
        g["known"] = g["known"] and "game_codes" in r
    out = {}
    for sid, parts in groups.items():
        name, best = max(parts.items(), key=lambda kv: (kv[1]["items"], len(kv[1]["codes"]), kv[0]))
        out[sid] = {"games": len(best["codes"]) if best["known"] else None, "part": name, "items": best["items"],
                    "codes": sorted(best["codes"])}
    return out


def _validate_v012(core, sets, problems, sampler):
    """Rules added by pack 0.1.2: the recordings added after the draw (owner answer of 11 Dec 2026 to OQ-GL-21), the
    register held to the sampler's counts, and set_index games recomputed from the sampler (note C2-02)."""
    gp = core["game_pool"]
    roles = {r: v for r, v in gp["roles"].items() if isinstance(v, dict)}
    res = gp["selection_rule"]["result"]
    dev, tier = roles.get("development") or {}, roles.get("frame_rate_tier") or {}
    all_codes = sorted(c for v in roles.values() for c in v.get("codes") or [])
    added = [c for v in roles.values() for c in v.get("added_after_draw") or []]
    for r, v in roles.items():
        if set(v.get("added_after_draw") or []) - set(v.get("codes") or []):
            problems.append(f"core game_pool.roles.{r}.added_after_draw: names a code that is not a code of the role")
    # a recording added after the draw is coded after every recording of the draw: no earlier code moves
    if added and sorted(added) != all_codes[len(all_codes) - len(added):]:
        problems.append(f"core game_pool.roles: the recordings added after the draw ({sorted(added)}) must carry the last "
                        f"codes of the pool: the codes of the draw do not change")
    if set(dev.get("added_after_draw") or []) & set(dev.get("holdout_codes") or []):
        problems.append("core game_pool.roles.development.added_after_draw: an added recording is a training game, never "
                        "a holdout game (the holdout games are drawn)")
    n_groups = sum(g["recordings"] for k, g in gp["pool"]["groups"].items() if k.startswith("added_"))
    if n_groups != len(added):
        problems.append(f"core game_pool.pool.groups: the groups added after the draw hold {n_groups} recordings, the roles "
                        f"name {len(added)} (added_after_draw)")
    # a held-out recording added after the draw: every one of its codes is added, and a second recording names its game
    held = {c for r, v in roles.items() if r != "development" for c in v.get("codes") or []}
    if tier:
        if sorted(tier.get("added_after_draw") or []) != sorted(tier.get("codes") or []):
            problems.append("core game_pool.roles.frame_rate_tier: every code of the role is a recording added after the draw")
        same = tier.get("same_game_as")
        if same is not None and (same not in held or same in (tier.get("codes") or [])):
            problems.append(f"core game_pool.roles.frame_rate_tier.same_game_as: {same!r} is not a held-out game of the draw "
                            f"(a second recording is held out exactly when its game is)")
        ids = {e["id"] for e in core["set_index"]["sets"].values()}
        if not isinstance(tier.get("label_sets"), list) or set(tier["label_sets"]) - ids:
            problems.append("core game_pool.roles.frame_rate_tier.label_sets: the sets that draw from the recording, by id "
                            "([] while none does: a set added here adds labelling hours and must be shown in the budget)")
        by_key = {k: e["id"] for k, e in core["set_index"]["sets"].items()}
        for key, rec in (sets or {}).items():
            on = set(((rec.get("strata") or {}).get("game") or {})) & set(tier.get("codes") or [])
            if on and by_key.get(key) not in (tier.get("label_sets") or []):
                problems.append(f"set {key}: draws from {', '.join(sorted(on))}, a recording held out after the draw, but "
                                f"core game_pool.roles.frame_rate_tier.label_sets does not name {by_key.get(key)}")
    seconds = sum(1 for r, v in roles.items() if r != "development" and v.get("same_game_as"))
    if (res.get("games_held_out") or {}).get("value") != res["recordings_held_out"]["value"] - seconds:
        problems.append(f"core game_pool.selection_rule.result.games_held_out: must be recordings_held_out "
                        f"({res['recordings_held_out']['value']}) less the {seconds} second recording(s) of a held-out game")
    # the answered question is carried into the build section, and an open one is not acted on
    state = next((q.get("status") for q in core["open_questions"] if q.get("id") == "OQ-GL-21"), None)
    vp = (core.get("build") or {}).get("video_pool") or {}
    if state in ("answered", "answered_to_do"):
        if list(vp.get("held_out") or []) != list(tier.get("codes") or []) \
                or list(vp.get("training") or []) != list(dev.get("added_after_draw") or []) \
                or len(added) != (vp.get("new_recordings") or {}).get("value") or "none yet" in str(vp.get("role")):
            problems.append("core build.video_pool: OQ-GL-21 is answered, so held_out and training name the codes of "
                            "roles.frame_rate_tier and roles.development.added_after_draw, and together they are the new_recordings")
    elif added:
        problems.append("core game_pool.roles: recordings added after the draw have a role, but OQ-GL-21 is not answered")
    # the register and the roles are those of the draw on the real pool
    if sampler is None:
        problems.append("results/gold_test/sampler.json is missing: run tools/specgen/gold/sampler.py --build (the lint holds "
                        "the register counts and set_index games to it)")
        return
    sg = sampler.get("games") or {}
    if {r: v.get("games") for r, v in roles.items()} != sg.get("counts"):
        problems.append(f"core game_pool.roles: the games per role are not those of results/gold_test/sampler.json ({sg.get('counts')})")
    per_code = sg.get("per_code") or {}
    for r, v in roles.items():
        if sorted(c for c, g in per_code.items() if g.get("role") == r) != sorted(v.get("codes") or []):
            problems.append(f"core game_pool.roles.{r}: its codes are not the codes the sampler gave the role")
    for c in dev.get("added_after_draw") or []:
        if (per_code.get(c) or {}).get("development") != "training":
            problems.append(f"core game_pool.roles.development.added_after_draw: the sampler does not file {c} as a training game")
    if tier.get("same_game_as") and any((per_code.get(c) or {}).get("same_game_as") != tier["same_game_as"] for c in tier.get("codes") or []):
        problems.append("core game_pool.roles.frame_rate_tier.same_game_as: not the game the sampler names for the recording")
    checks = sg.get("checks") or {}
    for name, got in (("recordings_held_out", sg.get("held_out")), ("games_held_out", checks.get("games_held_out"))):
        if (res.get(name) or {}).get("value") != got:
            problems.append(f"core game_pool.selection_rule.result.{name}: {(res.get(name) or {}).get('value')} is not the "
                            f"{got} of results/gold_test/sampler.json")
    for season, row in (checks.get("d19_register") or {}).items():
        name = "d19_share_" + season.replace("-", "_")
        if (res.get(name) or {}).get("value") != row.get("share"):
            problems.append(f"core game_pool.selection_rule.result.{name}: {(res.get(name) or {}).get('value')} is not the "
                            f"share {row.get('share')} of the sampler's D19 register for {season}")
    if (sampler.get("pool") or {}).get("recordings") != gp["pool"]["recordings"]["value"]:
        problems.append("core game_pool.pool.recordings: not the recordings of results/gold_test/sampler.json")
    # set_index games: the games of the largest part of each set, from the sampler
    want = index_games(sampler)
    for key, e in core["set_index"]["sets"].items():
        w = want.get(e["id"])
        if w is None or w["games"] is None:
            problems.append(f"index {key}: results/gold_test/sampler.json gives no game codes for {e['id']}: run sampler.py --build")
        elif e.get("games") != w["games"]:
            problems.append(f"index {key}: games {e.get('games')} is not the {w['games']} distinct game codes of its largest "
                            f"part in results/gold_test/sampler.json ({w['part']}, {w['items']} items)")


def _hygiene(problems, research, files=None):
    paths = [CORE, GUIDE] + [_set_path(s) for s in (files or SET_FILES)]
    for p in paths:
        if not p.exists():
            continue
        text = p.read_text()
        for rx, what in FORBIDDEN_TEXT:
            m = rx.search(text)
            if m:
                problems.append(f"hygiene {p.name}: holds {what} ({m.group(0)!r})")
        if research:
            for k in research["pool_keys"]:
                if k and k in text:
                    problems.append(f"hygiene {p.name}: holds a private game key")
            for d in set(research["pool_dates"]):
                if d and d in text:
                    problems.append(f"hygiene {p.name}: holds the date of a pool game ({d})")


def validate(core=None, sets=None, require_all=None, research="auto", hygiene=True, sampler="auto"):
    """Lint the pack. -> list of problem strings (empty = valid).

    sets = {} lints the core alone. require_all=None follows core.set_index.records_complete.
    research: "auto" reads the private research files when present; None skips the checks that need them.
    sampler: "auto" reads results/gold_test/sampler.json; a dict is taken as that summary.
    """
    core = load_core() if core is None else core
    sets = load_sets() if sets is None else sets
    if research == "auto":
        research = load_research()
    if sampler == "auto":
        sampler = load_sampler_summary()
    problems = []
    _validate_core(core, problems, research)
    if any(p.startswith("core: section") for p in problems):
        return problems
    for key, rec in sets.items():
        _validate_record(key, rec, core, problems)
    if sets and not any(p.startswith("set ") and ": no " in p for p in problems):
        _validate_budget(core, sets, problems)
    if require_all is None:
        require_all = bool(core["set_index"].get("records_complete"))
    if require_all:
        for key in core["set_index"]["sets"]:
            if key not in sets:
                problems.append(f"index {key}: no record (set_index.records_complete is true)")
        guide = load_guide()
        if guide is None:
            problems.append("guide: config/gold_v1/guide.yaml is missing (the labelling guide of phase gate P0.9)")
        else:
            validate_guide(core, guide, problems)
    _validate_follow_ups(core, problems)
    _validate_review1(core, sets, problems)
    _validate_v012(core, sets, problems, sampler)
    if hygiene:
        _hygiene(problems, research)
    return problems


def summary(core=None, sets=None):
    core = load_core() if core is None else core
    sets = load_sets() if sets is None else sets
    idx = core["set_index"]["sets"]
    served = served_ids(core)
    return {"sets": len(idx), "records_written": sorted(sets), "records_pending": len(idx) - len(sets),
            "served_ids": len(served), "out_of_scope": len(core["out_of_scope"]),
            "merged_rows": len(core["traceability"]["merged_rows"]),
            "minimum_schedule_sets": sum(1 for e in idx.values() if e["in_minimum"]),
            "hours_written": round(sum(r.get("hours", 0) for r in sets.values()), 2),
            "labels_written": {k: r["n"]["labels"] for k, r in sets.items()},
            "research_skipped": research_skipped()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", nargs="?", const="all", metavar="SETS_FILE")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--budget", nargs="?", const="-", metavar="OUT_JSON", help="print the budget, or write it to a file")
    a = ap.parse_args(argv)
    if a.budget:
        text = json.dumps(budget(), indent=1, ensure_ascii=False) + "\n"
        if a.budget == "-":
            print(text)
        else:
            Path(a.budget).parent.mkdir(parents=True, exist_ok=True)
            Path(a.budget).write_text(text)
        return 0
    if a.summary:
        print(json.dumps(summary(), indent=1))
        return 0
    core = load_core()
    sets = load_sets() if a.check in (None, "all") else load_sets([a.check])
    problems = validate(core, sets, require_all=None if a.check in (None, "all") else False)
    skipped = research_skipped()
    for p in problems:
        print("PROBLEM", p)
    for s in skipped:
        print("SKIPPED", s, "(private research files not found)")
    pending = len(core["set_index"]["sets"]) - len(load_sets())
    print(f"{len(problems)} problems; {len(sets)} records checked; {pending} index entries without a record yet")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
