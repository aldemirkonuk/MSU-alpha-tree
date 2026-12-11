"""The metric registry as slice E3 reads it, and the bindings of this slice (one file per registry category).

registry.load()      config/metrics.yaml: id -> entry (tier, formula, unit, parameters), with the scope of the slice
registry.scope()     the ids of the slice: computable_now = yes in the box tier and the play-by-play tier
load_bindings()      bindings/<category>.yaml, each entry made complete (see below)
compiler()           the lake's binding compiler over these bindings and the views of this slice

A binding file is written short. The loader fills in what an entry leaves out, so that the compiler of the lake
(src/msu_alpha/lake/bindings.py) reads a complete entry in the shape of the platform pack's binding contract:

  kind         derived
  scale        1
  n            rows (the number of grain rows read), n_unit games
  min_n        none; interval none
  regrain      ratio_of_sums
  components   every name the value expression reads that the entry does not define is the sum of the view
               column of that name; `rows` is the row count
  where        {name: expression}: a name defined once and used in the value; it is put in place of the name, in
               brackets, before the compiler reads the value. A file may hold `definitions` shared by its entries,
               and bindings/_definitions.yaml holds those shared by all files. An entry's own `where` wins.
  not_served   the variants of the registry entry this binding does not serve yet, each with what it waits on

The 70 entries of the reference prototype are kept as written (they are complete already); a test compares their
compiled text with the lake's own copy.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from msu_alpha.lake import bindings as B
from msu_alpha.lake.bindings import BindingError, Compiler, Registry

BINDINGS_DIR = Path(__file__).resolve().parent / "bindings"
DEFINITIONS_FILE = "_definitions.yaml"
SCOPE_TIERS = ("box", "pbp")
SCOPE_STATUS = "yes"
DEFAULTS = {"kind": "derived", "scale": 1, "n": "rows", "n_unit": "games", "min_n": None, "regrain": "ratio_of_sums"}
_WORD = re.compile(r'm\("M-[A-Z]+-\d{3}[a-z]?"\)|\$[A-Za-z_][A-Za-z0-9_]*|\d+\.\d+|\d+|[A-Za-z_][A-Za-z0-9_]*')
_C = {}


def load(path=B.METRICS) -> Registry:
    """The registry (the lake's reader of config/metrics.yaml, read once)."""
    ck = ("registry", str(path))
    if ck not in _C:
        _C[ck] = Registry(path)
    return _C[ck]


def scope(reg: Registry | None = None) -> list:
    """The ids of slice E3, in id order: computable now, box tier or play-by-play tier."""
    reg = reg or load()
    return sorted(i for i, m in reg.by_id.items() if m.get("computable_now") == SCOPE_STATUS and m.get("data_tier") in SCOPE_TIERS)


def expand(text: str, defs: dict, _seen=()) -> str:
    """Put each defined name's expression in its place, in brackets. A definition may use other definitions."""
    def one(m):
        w = m.group(0)
        if w in defs and w not in B.FUNCS:
            if w in _seen:
                raise BindingError(f"definition {w} refers to itself")
            return "(" + expand(str(defs[w]), defs, _seen + (w,)) + ")"
        return w
    return _WORD.sub(one, str(text))


def names_read(text: str) -> list:
    """The component names a value expression reads: its words that are no number, parameter, reference or function."""
    out = []
    for w in _WORD.findall(str(text)):
        if w[0].isdigit() or w.startswith(("$", 'm("')) or w in B.FUNCS:
            continue
        if w not in out:
            out.append(w)
    return out


def complete(metric_id: str, entry: dict, defs: dict) -> dict:
    """One entry as written -> the complete entry the compiler reads."""
    e = dict(entry)
    own = {**defs, **(e.pop("where", None) or {})}
    for k, v in DEFAULTS.items():
        e.setdefault(k, v)
    e.setdefault("interval", {"method": "none"})
    if ("value" in e) == ("variants" in e):
        raise BindingError(f"{metric_id}: an entry has either value or variants")
    if "value" in e:
        e["value"] = expand(e["value"], own)
        values = [e["value"]]
    else:
        e["variants"] = {k: dict(v, value=expand(v["value"], own)) for k, v in e["variants"].items()}
        values = [v["value"] for v in e["variants"].values()]
    comps = dict(e.get("components") or {})
    ns = [e["n"]] + [v["n"] for v in (e.get("variants") or {}).values() if "n" in v]
    for name in [w for v in values for w in names_read(v)] + ns:
        if name not in comps:
            comps[name] = ["count_rows", None] if name == "rows" else ["sum", name]
    e["components"] = comps
    for k in ("unit", "grain_base"):
        if k not in e:
            raise BindingError(f"{metric_id}: the entry lacks {k}")
    return e


def load_bindings(directory=BINDINGS_DIR) -> dict:
    """{metric id: complete entry} over every category file, in file order. An id in two files is an error."""
    directory = Path(directory)
    ck = ("bindings", str(directory))
    if ck in _C:
        return _C[ck]
    shared = {}
    if (directory / DEFINITIONS_FILE).exists():
        shared = (yaml.load((directory / DEFINITIONS_FILE).read_text(encoding="utf-8"), Loader=B._UniqueKeyLoader) or {}).get("definitions") or {}
    out, where = {}, {}
    for f in sorted(directory.glob("*.yaml")):
        if f.name == DEFINITIONS_FILE:
            continue
        doc = yaml.load(f.read_text(encoding="utf-8"), Loader=B._UniqueKeyLoader) or {}
        defs = {**shared, **(doc.get("definitions") or {})}
        for mid, entry in (doc.get("bindings") or {}).items():
            if mid in out:
                raise BindingError(f"{mid} is bound in {where[mid]} and in {f.name}")
            out[mid] = dict(complete(mid, entry, defs), file=f.name)
            where[mid] = f.name
    _C[ck] = out
    return out


def compiler(directory=BINDINGS_DIR, reg: Registry | None = None) -> Compiler:
    """The lake's compiler over the bindings and the views of this slice."""
    from msu_alpha.metrics import stages

    ck = ("compiler", str(directory), id(reg))
    if ck not in _C:
        _C[ck] = Compiler(load_bindings(directory), reg or load(), views=stages.views())
    return _C[ck]


def release(directory=BINDINGS_DIR) -> str:
    """One name for the registry version, the binding files and the views of this slice together: what a held-out
    read is logged against. Not an id of the platform pack's id table: a plain hash with the prefix `release-`."""
    import hashlib

    files = sorted(Path(directory).glob("*.yaml")) + sorted((Path(__file__).resolve().parent / "sql" / "views").glob("*.sql"))
    h = hashlib.sha256(load().version.encode("utf-8"))
    for f in files:
        h.update(f.name.encode("utf-8") + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return "release-" + h.hexdigest()[:16]


def stamp(directory=BINDINGS_DIR, reg: Registry | None = None) -> dict:
    """Write `formula_sha256` into every entry that lacks it: the hash of the registry's formula text the entry was
    written against. An entry that has one keeps it (a changed formula then answers stale_binding until the entry is
    read again and stamped by hand). -> {file name: entries stamped}."""
    reg = reg or load()
    head = re.compile(r"^  (M-[A-Z]+-\d{3}[a-z]?):\s*$")
    out = {}
    for f in sorted(Path(directory).glob("*.yaml")):
        lines = f.read_text(encoding="utf-8").splitlines()
        starts = [i for i, ln in enumerate(lines) if head.match(ln)]
        add = []
        for a, b in zip(starts, starts[1:] + [len(lines)]):
            mid = head.match(lines[a]).group(1)
            if mid in reg.by_id and not any(ln.startswith("    formula_sha256:") for ln in lines[a:b]):
                add.append((a + 1, f"    formula_sha256: {reg.formula_sha256(mid)}"))
        for at, text in reversed(add):
            lines.insert(at, text)
        if add:
            f.write_text("\n".join(lines) + "\n", encoding="utf-8")
            out[f.name] = len(add)
    _C.clear()
    return out
