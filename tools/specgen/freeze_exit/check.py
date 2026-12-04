"""Checker of the freeze-exit checklist (baseline 8 of 8): runs every auto item of config/freeze_exit.yaml.

    python tools/specgen/freeze_exit/check.py              print the table; exit 1 when a blocking auto item fails
    python tools/specgen/freeze_exit/check.py --json       also write results/freeze_exit/status.json
                                                           (then run gen_doc.py: the page prints the last run)
    python tools/specgen/freeze_exit/check.py --write      also write the auto statuses into the pack (never by hand)
    python tools/specgen/freeze_exit/check.py --only FX-H  run the items whose id starts with FX-H
    python tools/specgen/freeze_exit/check.py --run-tests  run the test suite once and write results/freeze_exit/tests.json
                                                           (slow; the checker itself only READS that file)

An auto item names its check in the pack: check: {type: auto, fn: <name below>, args: {...}, how: <plain words>}.
A check returns (True | False | None, detail). None means "cannot be checked on this machine" (the private
store is absent); the item then stays open and is never counted as a failure.
Manual items are listed with their owner and never guessed.
Details hold file names and counts only: no matched private text is ever printed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path



def _load_felib():
    """felib is loaded by path under a name of its own: this folder is never put on sys.path, so the
    file name check.py cannot shadow tools/specgen/named_spots/check.py in a shared test process."""
    name = "freeze_exit_felib"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / "felib.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


felib = _load_felib()
Ctx = felib.Ctx

STATUS_JSON = "results/freeze_exit/status.json"
TESTS_JSON = "results/freeze_exit/tests.json"
CHECKS = {}


def check(fn):
    CHECKS[fn.__name__] = fn
    return fn


def _short(names, n=4):
    names = list(names)
    return ", ".join(names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


# ===== texts, paths, values ==========================================================================
@check
def text(ctx, file=None, glob=None, all=None, must_contain=(), must_not_contain=(), must_not_match=(), ignore_case=False):
    """Plain conditions on one file, on every file of a glob, or on a list of such blocks (all)."""
    if all:
        bad = []
        for block in all:
            ok, detail = text(ctx, **block)
            if not ok:
                bad.append(detail)
        return (not bad, "; ".join(bad) if bad else f"{len(all)} files as required")
    files = [file] if file else ctx.glob(glob)
    if file and not ctx.p(file).exists():
        return False, f"{file} does not exist"
    problems = []
    for f in files:
        body = ctx.text(f)
        hay = body.lower() if ignore_case else body
        for s in must_contain:
            if (s.lower() if ignore_case else s) not in hay:
                problems.append(f"{f}: lacks '{s}'")
        for s in must_not_contain:
            n = hay.count(s.lower() if ignore_case else s)
            if n:
                problems.append(f"{f}: still holds '{s}' ({n}x)")
        n = sum(len(re.findall(pat, body)) for pat in must_not_match)
        if n:
            problems.append(f"{f}: {n} matches of a forbidden pattern")
    return (not problems, _short(problems, 3) if problems else f"{len(files)} file(s) as required")


@check
def paths(ctx, exist=(), absent=(), any_glob=()):
    problems = [f"missing: {p}" for p in exist if not ctx.p(p).exists()]
    problems += [f"still there: {p}" for p in absent if ctx.p(p).exists()]
    if any_glob and not any(ctx.glob(g) for g in any_glob):
        problems.append("none of: " + ", ".join(any_glob))
    return (not problems, "; ".join(problems) if problems else "as required")


@check
def private_files(ctx, files, must_not_contain=()):
    """Files of the private store exist and hold none of the given markers (a placeholder text, for example).
    Only the markers are looked for; nothing of the content is ever printed."""
    if ctx.private is None:
        return None, "the private store is not on this machine"
    problems = []
    for rel in files:
        path = Path(ctx.private) / rel
        if not path.is_file():
            problems.append(f"missing in the private store: {rel}")
        elif any(s in path.read_text(encoding="utf-8", errors="replace") for s in must_not_contain):
            problems.append(f"{rel} is still a placeholder")
    return (not problems, "; ".join(problems) if problems else f"{len(files)} private file(s) as required")


@check
def private_hash(ctx, private_file, file, path):
    """A public JSON or YAML file records the SHA-256 of a private file, and the private file has that hash.
    Without the private store only the record is checked, and the result is None (cannot be checked here)."""
    if not ctx.p(file).exists():
        return False, f"{file} does not exist"
    try:
        want = str(felib.get_path(ctx.yaml(file), path))
    except KeyError:
        want = ""
    if not re.fullmatch(r"[0-9a-f]{64}", want):
        return False, f"{file} records no SHA-256 at {path}"
    if ctx.private is None:
        return None, f"{file} records a hash; the private store is not on this machine"
    target = Path(ctx.private) / private_file
    if not target.is_file():
        return False, f"missing in the private store: {private_file}"
    same = hashlib.sha256(target.read_bytes()).hexdigest() == want
    return same, (f"the private file has the hash recorded in {file}" if same
                  else f"the private file does not have the hash recorded in {file}")


@check
def run_rows(ctx, glob, key, sources=()):
    """At least one run summary (JSON, counts only) counts a stored row under `key`, for one of `sources` if given."""
    files = ctx.glob(glob)
    if not files:
        return False, f"no run summary matches {glob}"
    best = {}
    for f in files:
        try:
            rows = json.loads(ctx.text(f)).get(key) or {}
        except (ValueError, AttributeError):
            continue
        for src, n in rows.items():
            if (not sources or src in sources) and isinstance(n, (int, float)):
                best[src] = max(best.get(src, 0), int(n))
    got = {s: n for s, n in best.items() if n > 0}
    if not got:
        return False, f"{len(files)} run summaries, none with a stored row" + (f" for {', '.join(sources)}" if sources else "")
    return True, f"{len(files)} run summaries; most rows in one run: " + ", ".join(f"{s} {n}" for s, n in sorted(got.items()))


@check
def yaml_value(ctx, file, path, equals=None, absent_ok=False, has_values=None, child_with=None,
               count_equals=None, lacks_keys=None):
    """One decided value against a config file. Each drift item is one call with its decided value."""
    if not ctx.p(file).exists():
        return False, f"{file} does not exist"
    try:
        node = felib.get_path(ctx.yaml(file), path)
    except KeyError:
        return (True, f"{path} is absent (allowed)") if absent_ok else (False, f"{file}: no key {path}")
    if equals is not None:
        same = node == equals or (isinstance(node, (int, float)) and isinstance(equals, (int, float))
                                  and abs(float(node) - float(equals)) < 1e-9)
        return same, f"{path} = {node}; decided {equals}"
    if has_values is not None:
        have = [v for v in felib.leaves(node) if isinstance(v, (int, float)) and not isinstance(v, bool)]
        missing = [v for v in has_values if not any(abs(float(h) - float(v)) < 1e-9 for h in have)]
        return not missing, (f"{path} lacks the decided values {missing}" if missing else f"{path} holds {has_values}")
    if child_with is not None:
        for child in (node.values() if isinstance(node, dict) else node):
            if not isinstance(child, dict):
                continue
            vals = list(felib.leaves(child))
            if all((child.get(k) == v) if k != "any_value" else (v in vals) for k, v in child_with.items()):
                return True, f"{path} has an entry with {child_with}"
        return False, f"{path} has no entry with {child_with}"
    if count_equals is not None:
        want = felib.get_path(ctx.yaml(count_equals["file"]), count_equals["path"])
        want = want if isinstance(want, int) else len(want)
        return len(node) == want, f"{path} has {len(node)} rows; {count_equals['file']} says {want}"
    if lacks_keys is not None:
        keys = set(node) if isinstance(node, dict) else {str(c.get("name") or c.get("column")) for c in node if isinstance(c, dict)}
        still = [k for k in lacks_keys if k in keys]
        return not still, (f"{path} still has {still}" if still else f"{path} has none of {lacks_keys}")
    return False, "no condition given"


@check
def rows_status(ctx, file, paths, bad_prefixes):
    """Rows of the named lists whose status starts with a 'not done' prefix. Read from the owning pack."""
    d = ctx.yaml(file)
    bad, total = [], 0
    for p in paths:
        try:
            rows = felib.get_path(d, p)
        except KeyError:
            return False, f"{file}: no list {p}"
        for r in rows:
            if not isinstance(r, dict):
                continue
            total += 1
            st = str(r.get("status") or "").strip().lower()
            if any(st.startswith(b) for b in bad_prefixes):
                bad.append(str(r.get("id") or r.get("row") or "?"))
    return not bad, (f"{len(bad)} of {total} rows not done: {_short(bad, 6)}" if bad else f"all {total} rows done")


# ===== decisions =======================================================================================
def _decision_rows(ctx, file):
    for header, rows in felib.md_tables(ctx.text(file)):
        if header and header[0] == "#":
            return {r[0]: r for r in rows if r and r[0].isdigit()}
    return {}


@check
def decision_rows(ctx, file, rows=None, count=None, prefix="Decided"):
    """Rows of the decision page (| # | Item | Status | Decision |) that carry a decision."""
    if not ctx.p(file).exists():
        return False, f"{file} does not exist"
    table = _decision_rows(ctx, file)
    want = [str(r) for r in rows] if rows else sorted(table, key=int)
    if count is not None and len(table) != count:
        return False, f"{file} has {len(table)} rows, expected {count}"
    bad = [r for r in want if r not in table or not table[r][2].startswith(prefix) or not table[r][3].strip()]
    return not bad, (f"rows without a decision: {', '.join(bad)}" if bad else f"{len(want)} rows decided in {file}")


@check
def md_row(ctx, file, header, row, column):
    """One cell of a markdown table (found by its first header cell and its first row cell) is filled."""
    for head, rows in felib.md_tables(ctx.text(file)):
        if head and head[0] == header and column in head:
            for r in rows:
                if r and r[0] == row:
                    cell = r[head.index(column)].strip()
                    return bool(cell), f"{row}: {cell[:60] or 'no entry'}"
    return False, f"{file} has no row '{row}' in a table headed '{header}'"


@check
def keeper_changes(ctx, first, last):
    """Change ids of the keeper's log (private) that are neither applied nor superseded."""
    path = ctx.private_input("keeper_log")
    if path is None:
        return None, "the keeper's change log is not on this machine"
    state = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            state[str(r.get("change_id"))] = (str(r.get("status")), r.get("doc_revision_after"))
    want = [f"CH-{i}" for i in range(first, last + 1)]
    bad = [c for c in want if state.get(c, ("missing",))[0] not in ("applied", "superseded")]
    revs = sorted({v[1] for c, v in state.items() if c in want and v[1]})
    done = sum(1 for c in want if state.get(c, ("",))[0] == "applied")
    return not bad, (f"not applied: {_short(bad, 6)}" if bad
                     else f"{done} applied and {len(want) - done} superseded of {len(want)}; revision after: {revs[-1] if revs else '?'}")


@check
def accepted_versions(ctx, file):
    """The acceptance table of the decision page against the version each pack holds today."""
    table = None
    for header, rows in felib.md_tables(ctx.text(file)):
        if header and header[0].lower() == "baseline":
            table = rows
    if table is None:
        return False, f"{file} has no acceptance table"
    by_no = {}
    for r in table:
        m = re.match(r"(\d+)", r[0])
        if m:
            by_no[int(m.group(1))] = r[1]
    newer, missing, same = [], [], 0
    for name, spec in ctx.pack["packs"].items():
        version, _ = felib.pack_version(ctx, spec)
        accepted = by_no.get(spec["baseline"])
        if accepted is None:
            missing.append(name)
        elif version is None or not re.fullmatch(r"\d+\.\d+\.\d+", accepted.strip()):
            same += 1                                   # family versions: nothing to compare
        elif accepted.strip() != version:
            newer.append(f"{name} {version} (accepted {accepted.strip()})")
        else:
            same += 1
    bad = newer + [f"{m} has no acceptance row" for m in missing]
    return not bad, ("; ".join(bad) if bad else f"{same} baselines at their accepted version")


# ===== the other packs =================================================================================
def _run(ctx, cmd):
    """One tool of another pack, by its own command line. Cached: several items read the same run."""
    key = ("run", tuple(cmd))
    if key not in ctx.cache:
        env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable] + list(cmd), cwd=ctx.root, capture_output=True, text=True, env=env, timeout=600)
            lines = [x for x in (r.stdout + "\n" + r.stderr).strip().splitlines() if x.strip()]
            ctx.cache[key] = (r.returncode, (lines[-1] if lines else "")[:120])
        except Exception as e:  # a tool that cannot start is a failed check, not a crash of the checker
            ctx.cache[key] = (99, f"{type(e).__name__}"[:120])
    return ctx.cache[key]


def _run_all(ctx, field):
    jobs = [(name, cmd) for name, spec in ctx.pack["packs"].items() for cmd in spec.get(field) or []]
    with ThreadPoolExecutor(max_workers=3) as ex:
        results = list(ex.map(lambda j: _run(ctx, j[1]), jobs))
    return [(name, cmd, rc, last) for (name, cmd), (rc, last) in zip(jobs, results)]


@check
def pack_lints(ctx):
    res = _run_all(ctx, "lint")
    none = [n for n, s in ctx.pack["packs"].items() if not s.get("lint")]
    bad = [f"{n}: {Path(c[0]).name} exit {rc}" for n, c, rc, _ in res if rc != 0]
    tail = f"; no lint command: {', '.join(none)}" if none else ""
    return not bad, ("; ".join(bad) if bad else f"{len(res)} lints pass") + tail


@check
def pack_pages(ctx):
    res = _run_all(ctx, "page_checks")
    bad = [f"{n}: {Path(c[0]).name} exit {rc}" for n, c, rc, _ in res if rc != 0]
    return not bad, ("; ".join(bad) if bad else f"{len(res)} generators agree with their pages")


@check
def pack_versions(ctx):
    bad, n = [], 0
    for name, spec in ctx.pack["packs"].items():
        version, date = felib.pack_version(ctx, spec)
        for page in spec.get("pages") or []:
            n += 1
            if not ctx.p(page).exists():
                bad.append(f"{page} missing")
                continue
            head = "\n".join(ctx.text(page).splitlines()[:8])
            m = re.search(r"[Vv]ersion (\d+\.\d+\.\d+)", head)
            if not m or m.group(1) != version:
                bad.append(f"{page}: page {m.group(1) if m else 'no version'}, pack {version}")
            elif date and date not in head:
                bad.append(f"{page}: pack date {date} not on the page")
    return not bad, ("; ".join(bad) if bad else f"{n} pages carry their pack's version and date")


def _result_version(d):
    for k in ("spec_version", "pack_version", "version"):
        if isinstance(d, dict) and isinstance(d.get(k), str):
            return d[k]
    for k in ("pack", "meta", "header"):
        if isinstance(d, dict) and isinstance(d.get(k), dict):
            for kk in ("version", "spec_version", "pack_version"):
                if isinstance(d[k].get(kk), str):
                    return d[k][kk]
    return None


@check
def pack_results(ctx):
    bad, n = [], 0
    for name, spec in ctx.pack["packs"].items():
        version, _ = felib.pack_version(ctx, spec)
        for f in spec.get("results") or []:
            n += 1
            if not ctx.p(f).exists():
                bad.append(f"{f} missing")
                continue
            got = _result_version(json.loads(ctx.text(f)))
            if got is None:
                bad.append(f"{f}: no version")
            elif got != version:
                bad.append(f"{f}: built from {got}, pack is {version}")
    return not bad, (_short(bad, 5) if bad else f"{n} results files built from the current pack versions")


@check
def open_questions_decided(ctx):
    left = {}
    for name, spec in ctx.pack["packs"].items():
        n = felib.open_questions(ctx, spec)["open_with_recommended"]
        if n:
            left[name] = n
    return not left, ("still marked open with a recommended answer: " + ", ".join(f"{k} {v}" for k, v in left.items())
                      if left else "no pack lists an answered question as open")


@check
def open_questions_structured(ctx):
    free = {}
    for name, spec in ctx.pack["packs"].items():
        n = felib.open_questions(ctx, spec)["free_text"]
        if n:
            free[name] = n
    return not free, ("free-text questions without id, owner or status: " + ", ".join(f"{k} {v}" for k, v in free.items())
                      if free else "every open question is a row with an id and a status")


@check
def status_lines(ctx, forbidden):
    bad = []
    for name, spec in ctx.pack["packs"].items():
        for f in felib.pack_files(ctx, spec):
            if forbidden in str((ctx.yaml(f) or {}).get("status") or ""):
                bad.append(f)
        for page in spec.get("pages") or []:
            if ctx.p(page).exists() and forbidden in "\n".join(ctx.text(page).splitlines()[:6]):
                bad.append(page)
    return not bad, (f"{len(bad)} files still say '{forbidden}': {_short(bad, 3)}" if bad else "no pack or page says it")


@check
def acceptance_failed(ctx, file, allowed):
    """Failed acceptance rows of a pack, read from the pack; allowed = the rows accepted as failed at the exit."""
    acc = []
    felib._walk_blocks(ctx.yaml(file), "acceptance", acc)
    failed = sorted(i for block in acc if isinstance(block, dict) for i, r in block.items()
                    if isinstance(r, dict) and str(r.get("status") or "").lower().startswith("fail"))
    extra = [i for i in failed if i not in allowed]
    return not extra, (f"failed rows beyond the accepted ones: {', '.join(extra)}" if extra
                       else f"{len(failed)} failed rows, all among the {len(allowed)} accepted at the exit")


@check
def waits_outside_p0(ctx):
    rows = ctx.pack.get("waits") or []
    bad = [str(r.get("id")) for r in rows if str(r.get("needed_by") or "").strip().upper().startswith("P0")
           or not str(r.get("needed_by") or "").strip()]
    return not bad, (f"needed inside P0: {', '.join(bad)}" if bad else f"{len(rows)} waiting items, none needed by a P0 step")


# ===== schema change sets ================================================================================
@check
def changesets_parse(ctx):
    tables = felib.table_specs(ctx)
    files = felib.change_set_files(ctx)
    loaded, problems = {}, []
    for f in files:
        try:
            loaded[f] = felib.changeset(ctx, f)
        except Exception as e:
            problems.append(f"{f}: {type(e).__name__}")
    declared = set(tables) | {t for cs in loaded.values() for t in cs["new_tables"]}
    for f, cs in loaded.items():
        unknown = sorted({t for t, _, _ in cs["columns"] if t not in declared})
        if unknown:
            problems.append(f"{f}: columns for tables that do not exist: {_short(unknown, 3)}")
    return not problems, ("; ".join(problems) if problems else f"{len(files)} change sets parse; every target table exists or is declared new")


@check
def changesets_conflicts(ctx):
    seen = {}
    for f in felib.change_set_files(ctx):
        for table, col, typ in felib.changeset(ctx, f)["columns"]:
            seen.setdefault((table, col), []).append((f, typ))
    twice = {k: v for k, v in seen.items() if len(v) > 1}
    diff = sorted(f"{t}.{c}" for (t, c), v in twice.items() if len({typ for _, typ in v}) > 1)
    same = sorted(f"{t}.{c}" for (t, c), v in twice.items() if len({typ for _, typ in v}) == 1)
    msg = []
    if diff:
        msg.append(f"{len(diff)} proposed twice with different types: {_short(diff, 3)}")
    if same:
        msg.append(f"{len(same)} proposed twice with one type: {_short(same, 3)}")
    return not twice, ("; ".join(msg) if msg else "no column is proposed twice")


@check
def changesets_team_neutral(ctx, pattern=r"(^|_)(msu|opp|opponent)(_|$)"):
    rx = re.compile(pattern)
    bad = sorted({f"{t}.{c}" for f in felib.change_set_files(ctx) for t, c, _ in felib.changeset(ctx, f)["columns"] if rx.search(c)})
    return not bad, (f"{len(bad)} proposed columns are relative to one team: {_short(bad, 3)}" if bad else "no proposed column is relative to one team")


@check
def changeset_applied(ctx, file):
    tables = felib.table_specs(ctx)
    cs = felib.changeset(ctx, file)
    miss_c = [f"{t}.{c}" for t, c, _ in cs["columns"] if c not in tables.get(t, set())]
    miss_t = [t for t in cs["new_tables"] if t not in tables]
    total = len(cs["columns"]) + len(cs["new_tables"])
    if not miss_c and not miss_t:
        return True, f"all {len(cs['columns'])} columns and {len(cs['new_tables'])} tables are in schema/tables"
    return False, f"not applied: {len(miss_c)} of {len(cs['columns'])} columns and {len(miss_t)} of {len(cs['new_tables'])} new tables missing from schema/tables ({total} in all)"


@check
def tables_declared(ctx, names):
    declared = set(felib.table_specs(ctx)) | {t for f in felib.change_set_files(ctx) for t in felib.changeset(ctx, f)["new_tables"]}
    missing = [n for n in names if n not in declared]
    return not missing, (f"{len(missing)} of {len(names)} in no schema file: {_short(missing, 4)}" if missing else f"all {len(names)} are declared")


@check
def first_build(ctx, file):
    if not ctx.p(file).exists():
        return False, f"{file} does not exist"
    d = ctx.yaml(file) or {}
    names = d.get("tables") or []
    names = [n if isinstance(n, str) else str(n.get("table") or n.get("name")) for n in names]
    declared = set(felib.table_specs(ctx)) | {t for f in felib.change_set_files(ctx) for t in felib.changeset(ctx, f)["new_tables"]}
    missing = [n for n in names if n not in declared]
    ok = bool(names) and not missing
    return ok, (f"{len(names)} tables listed, all declared" if ok else f"{len(names)} tables listed; not declared anywhere: {_short(missing, 4)}")


# ===== counts, hypotheses, requirements ====================================================================
def counts_mismatches(declared: dict, actual: dict):
    """Keys of a declared counts block that differ from the real counts. Pure; tested on its own."""
    bad = []
    for k, v in declared.items():
        if k not in actual:
            continue
        a = actual[k]
        if isinstance(v, dict) and isinstance(a, dict):
            dv = {str(x): y for x, y in v.items()}
            if dv != {str(x): y for x, y in a.items()}:
                bad.append(k)
        elif v != a:
            bad.append(k)
    return bad


@check
def counts_block(ctx, file):
    """config/metrics.yaml: the counts block against the entries the file really holds."""
    d = ctx.yaml(file)
    metrics = [(c.get("key"), m) for c in d.get("categories") or [] for m in c.get("metrics") or []]
    from collections import Counter

    def by(field):
        return dict(Counter(str(m.get(field)).lower() if isinstance(m.get(field), bool) else str(m.get(field)) for _, m in metrics))
    actual = {"metrics": len(metrics), "categories": len(d.get("categories") or []),
              "by_category": dict(Counter(k for k, _ in metrics))}
    for field in ("data_tier", "computable_now", "direction", "verified", "verification_depth"):
        actual[field] = by(field)
        actual["by_" + field] = by(field)
    bad = counts_mismatches(d.get("counts") or {}, actual)
    return not bad, (f"counts block differs from the file in: {', '.join(bad)}" if bad
                     else f"counts block equals the file ({len(metrics)} metrics)")


@check
def hypotheses(ctx, file, expect_count):
    ids = {str(h.get("id")) for h in (ctx.yaml(file) or {}).get("hypotheses") or []}
    live_dir = ctx.private_input("live_export")
    if live_dir is not None:
        live = set()
        for f in Path(live_dir).glob("*hypothesis_registry*.md"):
            live |= set(re.findall(r"\bH\d+\b", f.read_text(encoding="utf-8", errors="replace")))
        missing = sorted(live - ids, key=lambda s: int(s[1:]))
        return not missing, (f"{file} holds {len(ids)} ids; the live registry holds {len(live)}; missing {_short(missing, 6)}"
                             if missing else f"{len(ids)} ids, the same as the live registry")
    return len(ids) >= expect_count, f"{file} holds {len(ids)} ids; {expect_count} expected (live registry not readable here)"


@check
def requirements_export(ctx, file, min_ids, forbidden=()):
    body = ctx.text(file)
    ids = set(re.findall(r"\bR-[A-Z]{2,3}-\d+\b", body))
    problems = []
    if len(ids) < min_ids:
        problems.append(f"{len(ids)} requirement ids (at least {min_ids} expected)")
    if not re.search(r"(?i)\brev(ision)? \d+", "\n".join(body.splitlines()[:12])):
        problems.append("the head does not name its revision")
    for s in forbidden:
        if s in body:
            problems.append(f"holds '{s}'")
    live = ctx.live_ids()
    if live is not None and ids and ids != live:
        problems.append(f"ids differ from the live export ({len(live - ids)} missing, {len(ids - live)} extra)")
    return not problems, ("; ".join(problems) if problems else f"{len(ids)} ids, revision named, nothing private")


@check
def live_markers(ctx, marker):
    d = ctx.private_input("live_export")
    if d is None:
        return None, "the private working copy of the requirements is not on this machine"
    n = sum(f.read_text(encoding="utf-8", errors="replace").count(marker) for f in Path(d).glob("*.md"))
    return n == 0, f"{n} rows carry '{marker}'"


@check
def requirement_ids_resolve(ctx):
    live = ctx.live_ids()
    if live is None:
        return None, "the private working copy of the requirements is not on this machine"
    missing = {}
    for name, spec in ctx.pack["packs"].items():
        for f in felib.pack_files(ctx, spec):
            ids = set(re.findall(r"\bR-[A-Z]{2,3}-\d+\b", ctx.text(f))) - live
            if ids:
                missing[f] = sorted(ids)
    n = sum(len(v) for v in missing.values())
    return not missing, (f"{n} cited ids are not in the live requirements: " + _short([f"{k} ({len(v)})" for k, v in missing.items()], 3)
                         if missing else f"every R- id cited by the packs is one of the {len(live)} live ids")


# ===== environment ==============================================================================================
@check
def imports_declared(ctx, private_modules=()):
    used, errors = felib.third_party_imports(ctx)
    declared = felib.declared_dists(ctx)
    missing = sorted(m for m in used if m not in private_modules
                     and felib.norm_dist(felib.IMPORT_TO_DIST.get(m, m)) not in declared)
    msg = f"imported but not declared in pyproject.toml: {', '.join(missing)}" if missing else f"all {len(used)} third-party imports are declared"
    if errors:
        msg += f"; {len(errors)} files do not parse"
    return not missing and not errors, msg


@check
def private_imports(ctx, private_modules):
    used, _ = felib.third_party_imports(ctx)
    hit = {m: used[m] for m in private_modules if m in used}
    return not hit, ("; ".join(f"{m} in {_short(v, 2)}" for m, v in hit.items()) if hit else "no public tool imports a private module")


@check
def lock_covers(ctx, file="uv.lock"):
    import tomllib
    if not ctx.p(file).exists():
        return False, f"{file} does not exist"
    if file not in ctx.tracked():
        return False, f"{file} is not tracked"
    lock = tomllib.loads(ctx.text(file))
    names = {felib.norm_dist(p.get("name", "")) for p in lock.get("package", [])}
    declared = felib.declared_dists(ctx)
    missing = sorted(declared - names)
    return not missing, (f"declared but not locked: {', '.join(missing)}" if missing else f"{len(declared)} declared packages are locked")


@check
def licence_rows(ctx, kind, names=(), file="LICENSES.md", private_modules=()):
    body = ctx.text(file).lower()
    if kind == "libraries":
        used, _ = felib.third_party_imports(ctx)
        want = sorted(felib.IMPORT_TO_DIST.get(m, m) for m in used if m not in private_modules)
    else:
        want = list(names)
    missing = [n for n in want if n.lower() not in body]
    return not missing, (f"no row for: {', '.join(missing)}" if missing else f"{len(want)} {kind} have a row")


def _folders_on_path(ctx):
    """Tool folders that some test or tool puts on sys.path (sys.path.insert(0, str(ROOT / "tools" / ...)))."""
    out = set()
    for f in ctx.tracked(with_untracked=True):
        if f.endswith(".py") and f.split("/")[0] in ("tests", "tools"):
            for line in ctx.text(f).splitlines():
                if "sys.path." in line:
                    parts = [x for q in re.findall(r"[\"']([^\"']+)[\"']", line) for x in q.split("/") if x]
                    if "tools" in parts:
                        out.add("/".join(parts[parts.index("tools"):]))
    return out


@check
def module_collisions(ctx):
    """Tool modules with one file name in several folders that tests put on sys.path: one test process
    loads only the first, so the others' tests break (the cause of the suite not collecting on 3 Dec)."""
    on_path = _folders_on_path(ctx)
    by_name = {}
    for f in ctx.tracked(with_untracked=True):
        if f.startswith("tools/") and f.endswith(".py") and str(Path(f).parent) in on_path:
            by_name.setdefault(Path(f).stem, []).append(f)
    dup = {n for n, v in by_name.items() if len(v) > 1}
    used = set()
    for f in ctx.tracked(with_untracked=True):
        if f.startswith("tests/") and f.endswith(".py"):
            for m in re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][A-Za-z0-9_]*)", ctx.text(f), flags=re.M):
                if m in dup:
                    used.add(m)
    return not used, (f"tests import by bare name modules that exist in several tool folders on sys.path: {', '.join(sorted(used))}"
                      if used else "no test imports an ambiguous tool module")


@check
def tests_result(ctx, file=TESTS_JSON, max_age_days=7):
    if not ctx.p(file).exists():
        return False, f"no result file: run check.py --run-tests ({file})"
    r = json.loads(ctx.text(file))
    age = (dt.date.today() - dt.date.fromisoformat(r["date"][:10])).days
    problems = []
    if r.get("scope") != "tests":
        problems.append(f"scope was {r.get('scope')}, not the whole suite")
    if r.get("failed") or r.get("errors") or r.get("exit_code") != 0:
        problems.append(f"{r.get('failed')} failed, {r.get('errors')} errors, exit {r.get('exit_code')}")
    if age > max_age_days:
        problems.append(f"run is {age} days old")
    head = felib.git_head(ctx)
    note = f"{r.get('passed')} passed on {r['date'][:10]} at {r.get('head')}" + ("" if r.get("head") == head else f" (HEAD is now {head})")
    return not problems, ("; ".join(problems) + "; " if problems else "") + note


@check
def dead_paths(ctx, patterns=(r"/private/tmp/c[l]aude", r"/tmp/c[l]aude-", r"/var/f[o]lders/")):
    # the character classes keep this file from matching its own patterns
    rx = re.compile("|".join(patterns))
    hit = [f for f in ctx.tracked() if f.startswith("tools/") and f.endswith(".py") and rx.search(ctx.text(f))]
    return not hit, (f"{len(hit)} tools read a session temp folder: {_short(hit, 3)}" if hit else "no tool reads a session temp folder")


@check
def disk_free(ctx, min_gb):
    free = shutil.disk_usage(ctx.root).free / 1e9
    return free >= min_gb, f"{free:.0f} GB free; {min_gb} GB wanted"


@check
def module_installed(ctx, name):
    ok = importlib.util.find_spec(name) is not None
    return ok, f"{name} is {'installed' if ok else 'not installed'} in the environment that ran this check"


# ===== evidence harnesses =========================================================================================
def harness_class(ctx, path):
    """Class of a tool file from the harnesses block: longest folder prefix, then per-file exceptions."""
    best = None
    for folder, spec in (ctx.pack.get("harnesses", {}).get("folders") or {}).items():
        if path.startswith(folder.rstrip("/") + "/") and (best is None or len(folder) > len(best[0])):
            best = (folder, spec)
    if best is None:
        return None
    return (best[1].get("files") or {}).get(Path(path).name, {}).get("class") or best[1].get("class")


@check
def harness_coverage(ctx):
    classes = set(ctx.pack["harnesses"]["classes"])
    files = [f for f in ctx.tracked(with_untracked=True) if f.startswith("tools/") and f.endswith(".py")]
    bad = [f for f in files if harness_class(ctx, f) not in classes]
    return not bad, (f"{len(bad)} tool files have no class: {_short(bad, 3)}" if bad else f"all {len(files)} tool files have a class")


@check
def src_imports_tools(ctx):
    tool_mods = {Path(f).stem for f in ctx.tracked(with_untracked=True) if f.startswith("tools/") and f.endswith(".py")}
    src_mods = {Path(f).stem for f in ctx.tracked(with_untracked=True) if f.startswith("src/") and f.endswith(".py")}
    hit = []
    for f in ctx.tracked(with_untracked=True):
        if f.startswith("src/") and f.endswith(".py"):
            body = ctx.text(f)
            mods = set(re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][A-Za-z0-9_]*)", body, flags=re.M))
            if (mods & (tool_mods - src_mods)) or re.search(r"sys\.path.*tools", body) or "tools.specgen" in body:
                hit.append(f)
    return not hit, (f"src files that reach into tools/: {_short(hit, 3)}" if hit else "nothing under src/ imports from tools/")


# ===== hygiene ========================================================================================================
SCANS = {
    "secrets": [r"(?i)(api[_-]?key|apikey|token|secret|passwd|password|bearer|authorization)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_\-\.=/+]{20,}",
                r"AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9]{24,}|AIza[0-9A-Za-z_\-]{30,}",
                r"Bearer [A-Za-z0-9+/=_\-]{20,}"],
    "abs_paths": [r"/Users/[A-Za-z0-9_.-]+/", r"/home/[a-z][a-z0-9_-]+/", r"/private/tmp/c[l]aude", r"[A-Z]:\\\\Users\\\\"],
}


def scan_files(ctx, regexes, skip=()):
    """{file: number of lines that match}. Binary files are skipped. Pure apart from reading."""
    rx = [re.compile(r) for r in regexes]
    hits = {}
    for f in ctx.tracked():
        if felib.match_any(f, skip):
            continue
        try:
            raw = ctx.p(f).read_bytes()
        except OSError:
            continue
        if b"\0" in raw[:4096]:
            continue
        n = sum(1 for line in raw.decode("utf-8", "replace").split("\n") if any(r.search(line) for r in rx))
        if n:
            hits[f] = n
    return hits


def private_patterns(ctx):
    path = ctx.private_input("patterns_file")
    if path is None:
        return None
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line[3:] if line.startswith("re:") else re.escape(line))
    return out


@check
def tracked_scan(ctx, kind, skip=()):
    """kind: private_keys (public shape + the private list), secrets, abs_paths."""
    if kind == "private_keys":
        regexes = list(ctx.pack.get("private_shapes") or [])
        extra = private_patterns(ctx)
        regexes += extra or []
        note = "" if extra is not None else " (private key list not on this machine: public shapes only)"
    else:
        regexes, note = SCANS[kind], ""
    hits = scan_files(ctx, regexes, skip)
    n = len(ctx.tracked())
    return not hits, (f"{len(hits)} of {n} tracked files match: {_short(sorted(hits), 4)}" if hits else f"0 of {n} tracked files match") + note


@check
def tracked_forbidden(ctx, patterns):
    hit = [f for f in ctx.tracked() if felib.match_any(f, patterns)]
    return not hit, (f"tracked files that must stay out: {_short(hit, 4)}" if hit else f"no tracked file matches {len(patterns)} forbidden patterns")


@check
def gitignore_covers(ctx, samples):
    """Each sample path must be ignored by .gitignore (the patterns are read from the file, simple glob rules)."""
    pats = [x.strip() for x in ctx.text(".gitignore").splitlines() if x.strip() and not x.strip().startswith(("#", "!"))]

    def ignored(path):
        for p in pats:
            q = p.rstrip("/")
            if felib.match_any(path, [q, q + "/*"]) or any(part == q for part in path.split("/")[:-1]):
                return True
        return False
    missing = [s for s in samples if not ignored(s)]
    return not missing, (f".gitignore would let these in: {', '.join(missing)}" if missing else f"{len(samples)} sample paths are ignored")


@check
def git_clean(ctx):
    r = subprocess.run(["git", "-C", str(ctx.root), "status", "--porcelain"], capture_output=True, text=True)
    if r.returncode != 0:
        return None, "not a git work tree"
    lines = [x for x in r.stdout.splitlines() if x.strip()]
    mod = sum(1 for x in lines if not x.startswith("??"))
    return not lines, f"{mod} modified and {len(lines) - mod} untracked paths"


# ===== running =========================================================================================================
def result_status(ok):
    return {True: "done", False: "open", None: "open"}[ok]


def run_checks(ctx, only=None):
    rows = []
    for iid, letter, it in felib.items(ctx.pack):
        chk = it.get("check") or {}
        if only and not iid.startswith(only):
            continue
        row = {"id": iid, "section": letter, "owner": it.get("owner"), "kind": it.get("kind"),
               "blocking": bool(it.get("blocking")), "type": chk.get("type")}
        if chk.get("type") == "auto":
            fn = CHECKS.get(chk.get("fn"))
            if fn is None:
                ok, detail = False, f"no check named {chk.get('fn')} in check.py"
            else:
                try:
                    ok, detail = fn(ctx, **(chk.get("args") or {}))
                except Exception as e:  # one broken check must not hide the others
                    ok, detail = False, f"check raised {type(e).__name__}: {str(e)[:80]}"
            row.update(result={True: "pass", False: "fail", None: "not_checkable"}[ok], status=result_status(ok), detail=detail)
        else:
            row.update(result="manual", status=it.get("status"), detail=str(chk.get("how") or "")[:140])
        rows.append(row)
    return rows


def summary(rows):
    out = {"items": len(rows), "auto": sum(r["type"] == "auto" for r in rows), "manual": sum(r["type"] != "auto" for r in rows),
           "by_status": {}, "by_section": {}, "blocking_open_by_owner": {}, "blocking_auto_failed": []}
    for r in rows:
        out["by_status"][r["status"]] = out["by_status"].get(r["status"], 0) + 1
        s = out["by_section"].setdefault(r["section"], {"items": 0, "done": 0, "blocking_open": 0})
        s["items"] += 1
        s["done"] += r["status"] == "done"
        if r["blocking"] and r["status"] != "done":
            s["blocking_open"] += 1
            out["blocking_open_by_owner"][r["owner"]] = out["blocking_open_by_owner"].get(r["owner"], 0) + 1
        if r["blocking"] and r["result"] == "fail":
            out["blocking_auto_failed"].append(r["id"])
    return out


def print_table(rows, manual=True):
    mark = {"pass": "PASS", "fail": "FAIL", "not_checkable": "n/a ", "manual": "man "}
    print(f"{'item':<9} {'blk':<3} {'owner':<20} {'res':<4} detail")
    for r in rows:
        if r["type"] != "auto" and not manual:
            continue
        tail = r["detail"] if r["type"] == "auto" else f"[{r['status']}] {r['detail']}"
        print(f"{r['id']:<9} {'yes' if r['blocking'] else 'no':<3} {str(r['owner']):<20} {mark[r['result']]:<4} {tail[:150]}")


def run_tests(ctx, paths, out):
    """The documented suite command, once. Writes the result file the checker reads. Slow by design."""
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"] + list(paths)
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    t0 = time.time()
    r = subprocess.run(cmd, cwd=ctx.root, capture_output=True, text=True, env=env)
    tail = (r.stdout.strip().splitlines() or [""])[-1]

    def num(word):
        m = re.search(rf"(\d+) {word}", tail)
        return int(m.group(1)) if m else 0
    dirty = subprocess.run(["git", "-C", str(ctx.root), "status", "--porcelain"], capture_output=True, text=True).stdout.strip() != ""
    failed = [x.split(" ", 1)[1].split(" - ")[0] for x in r.stdout.splitlines() if x.startswith(("FAILED ", "ERROR "))]
    data = {"date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "command": "python " + " ".join(cmd[1:]),
            "scope": " ".join(paths) if paths else "tests", "exit_code": r.returncode, "passed": num("passed"),
            "failed": num("failed"), "errors": num("error"), "skipped": num("skipped"), "duration_s": round(time.time() - t0),
            "head": felib.git_head(ctx), "tree_dirty": dirty, "summary_line": tail[:200], "failed_tests": failed[:60]}
    felib.dump_json(ctx.p(out), data)
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true", help=f"write {STATUS_JSON}")
    ap.add_argument("--write", action="store_true", help="write the auto statuses into the pack")
    ap.add_argument("--only", default=None, help="run only the items whose id starts with this")
    ap.add_argument("--auto-only", action="store_true", help="print the auto items only")
    ap.add_argument("--run-tests", nargs="*", default=None, metavar="PATH",
                    help=f"run pytest (whole suite, or the given paths) and write {TESTS_JSON}; nothing else")
    ap.add_argument("--tests-out", default=TESTS_JSON, help="where --run-tests writes (tests of this tool use a scratch file)")
    args = ap.parse_args(argv)
    ctx = Ctx()
    if args.run_tests is not None:
        data = run_tests(ctx, args.run_tests, args.tests_out)
        print(f"{data['summary_line']}  ->  {args.tests_out}")
        return 0 if data["exit_code"] == 0 else 1
    rows = run_checks(ctx, args.only)
    print_table(rows, manual=not args.auto_only)
    s = summary(rows)
    print(f"\n{s['items']} items ({s['auto']} auto, {s['manual']} manual); status: {s['by_status']}; "
          f"blocking and open by owner: {s['blocking_open_by_owner']}")
    if args.only and (args.json or args.write):
        print("--json and --write need a full run; nothing written")
    else:
        if args.write:
            path = ctx.p(felib.PACK)
            path.write_text(felib.set_statuses(path.read_text(encoding="utf-8"),
                                               {r["id"]: r["status"] for r in rows if r["type"] == "auto"}), encoding="utf-8")
        if args.json:
            felib.dump_json(ctx.p(STATUS_JSON), {
                "pack": ctx.pack.get("pack"), "version": str(ctx.pack.get("version")), "date": str(ctx.pack.get("date")),
                "run": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "head": felib.git_head(ctx),
                "private_store_present": ctx.private is not None, "summary": s,
                "packs": felib.packs_snapshot(ctx),
                "items": {r["id"]: {k: r[k] for k in ("status", "result", "detail", "blocking", "owner", "type")} for r in rows}})
            print("the page prints this run: now run python tools/specgen/freeze_exit/gen_doc.py")
    if s["blocking_auto_failed"]:
        print(f"blocking auto items that fail: {', '.join(s['blocking_auto_failed'])}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
