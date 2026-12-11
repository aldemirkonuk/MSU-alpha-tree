"""SQL text of the query layer and the compiler of metric bindings (config/data_platform.yaml, ALG-QL-2).

The grain views and focus macros are the files of sql/views and sql/macros. A binding of sql/metric_bindings.yaml
is compiled to one SQL text per (grain view, grain, variant); the text is tied to the registry formula by a hash
(stale when the registry's formula text changed) and named by its binding hash. A value is written once: a rate is
numerator over denominator of summed components, so the same text serves a game and a season.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yaml

from msu_alpha.lake.keys import det_id
from msu_alpha.lake.paths import REPO

SQL_DIR = Path(__file__).resolve().parent / "sql"
BINDINGS_FILE = SQL_DIR / "metric_bindings.yaml"
METRICS = REPO / "config" / "metrics.yaml"
GATE_PASS = ("ok", "ok_with_gaps")
_C = {}


class _UniqueKeyLoader(yaml.SafeLoader):
    """A mapping with the same key twice is an error, not a silent overwrite."""


def _unique_mapping(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        k = loader.construct_object(key_node, deep=deep)
        if k in seen:
            raise BindingError(f"duplicate key {k!r} in the binding file")
        seen.add(k)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


class CallError(ValueError):
    """A call the entry point refuses (unknown grain, key, filter, parameter, variant; a cut a view cannot make)."""


class BindingError(ValueError):
    """A binding that cannot be compiled."""


_HEADER = re.compile(r"^--\s*([a-z_]+):\s*(.*)$")


def read_sql(path: Path) -> dict:
    """A view or macro file: header lines `-- key: value`, free comment lines, then one SELECT."""
    meta, body = {}, []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = _HEADER.match(line)
        if m and not body:
            meta[m.group(1)] = m.group(2).strip()
        elif not line.startswith("--"):
            body.append(line)
    lst = lambda k: [x.strip() for x in meta.get(k, "").split(",") if x.strip()]         # noqa: E731
    return {"name": meta.get("view") or meta.get("macro"), "file": path.name, "layer": meta.get("layer"), "grain": meta.get("grain"),
            "key": lst("key"), "reads": lst("reads"), "filters": lst("filters"), "clock": lst("clock"), "cut": meta.get("cut"),
            "gate": meta.get("gate"), "served": meta.get("served", "yes") == "yes", "parameters": lst("parameters"),
            "default": meta.get("default", "yes") == "yes",
            "sql": "\n".join(body).strip(), "is_macro": "macro" in meta}


def sql_views() -> list:
    if "views" not in _C:
        _C["views"] = [read_sql(p) for p in sorted((SQL_DIR / "views").glob("*.sql"))]
    return _C["views"]


def sql_macros() -> dict:
    if "macros" not in _C:
        _C["macros"] = {m["name"]: m for m in (read_sql(p) for p in sorted((SQL_DIR / "macros").glob("*.sql")))}
    return _C["macros"]


def view_of_grain() -> dict:
    return {v["grain"]: v for v in sql_views()}


def view_columns(sql: str) -> list:
    """Output column names of a view text: the last name of each item of its final select list."""
    depth, start, last_select = 0, None, None
    for m in re.finditer(r"\(|\)|\bSELECT\b|\bFROM\b", sql):
        t = m.group(0)
        if t == "(":
            depth += 1
        elif t == ")":
            depth -= 1
        elif t == "SELECT" and depth == 0:
            last_select, start = m.end(), None
        elif t == "FROM" and depth == 0 and last_select is not None and start is None:
            start = (last_select, m.start())
    items, depth, cur = [], 0, ""
    for ch in sql[start[0]:start[1]]:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            items.append(cur)
            cur = ""
        else:
            cur += ch
    items.append(cur)
    return [re.split(r"\s|\.", it.strip())[-1] for it in items if it.strip()]


_NOT_SHARED = (
    (r"::", "the :: cast"), (r"\bILIKE\b", "ILIKE"), (r"\bQUALIFY\b", "QUALIFY"), (r"\b(GREATEST|LEAST)\s*\(", "GREATEST / LEAST"),
    (r"\bIFNULL\s*\(", "IFNULL"), (r"\b(STRFTIME|DATE_TRUNC|EPOCH|JULIANDAY)\s*\(", "a date function"), (r"//", "integer division //"),
    (r"\b(UNNEST|LIST|STRUCT|JSON_EXTRACT|LIST_VALUE)\s*\(", "a list, struct or JSON function"), (r"\[", "list indexing"),
    (r"`", "a back-quoted name"), (r'"', "a double-quoted name"), (r"\b(PRAGMA|ATTACH|GLOB|ROWID)\b", "an engine-only keyword"),
    (r"\bGROUP BY ALL\b|\bEXCLUDE\b|\bREPLACE\s*\(", "a DuckDB-only shorthand"), (r"\bSELECT\s+\*", "SELECT * (columns are named)"),
)


def dialect_problems(sql: str) -> list:
    """Why a SQL text is outside the part of the dialect DuckDB and the shim's engine share. Empty = inside.
    A division is always CAST(a AS DOUBLE) / b: an integer divided by an integer is a different number in the two."""
    text = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    out = [what for rx, what in _NOT_SHARED if re.search(rx, text, re.I)]
    for m in re.finditer(r"/", text):
        before = text[:m.start()].rstrip()
        if not before.endswith("AS DOUBLE)"):
            out.append("a division whose left side is not CAST(... AS DOUBLE)")
            break
    return out



_read_sql = read_sql


class Registry:
    """config/metrics.yaml as the query layer reads it: id -> the entry; the formula text is hashed as written."""

    def __init__(self, path=METRICS):
        doc = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        self.version = str(doc["version"])
        self.by_id = {m["id"]: m for c in doc["categories"] for m in c["metrics"]}
        self.count_block = doc.get("counts") or {}

    def formula_sha256(self, metric_id: str) -> str:
        return hashlib.sha256(self.by_id[metric_id]["formula"].encode("utf-8")).hexdigest()


def registry() -> Registry:
    if "registry" not in _C:
        _C["registry"] = Registry()
    return _C["registry"]


def load_bindings(path=BINDINGS_FILE) -> dict:
    doc = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    return doc["bindings"]


GRAIN_KEYS = {"event": ["game_id", "event_id"], "possession": ["game_id", "possession_key"], "chance": ["game_id", "chance_key"],
              "lineup_stint": ["game_id", "stint_key"], "team_game": ["game_id", "team_id"], "player_game": ["game_id", "team_id", "player_id"],
              "game": ["game_id"], "team_season": ["season", "team_id"], "player_season": ["season", "team_id", "player_id"],
              "second": ["game_id", "period", "game_clock_s"], "frame": ["game_id", "video_id", "frame_index"]}
REACH = {"event": ("event", "game"), "possession": ("possession", "team_game", "game"), "chance": ("chance", "team_game", "game"),
         "lineup_stint": ("lineup_stint", "team_game"), "team_game": ("team_game", "team_season"),
         "player_game": ("player_game", "player_season"), "second": ("second",), "frame": ("frame",)}
AGGS = {"sum": "SUM({})", "max": "MAX({})", "min": "MIN({})", "count": "COUNT({})", "count_rows": "COUNT(*)"}
_TOKEN = re.compile(r'\s*(?:(\d+\.\d+|\d+)|m\("(M-[A-Z]+-\d{3}[a-z]?)"\)|\$([a-z_][A-Za-z0-9_]*)|([A-Za-z_][A-Za-z0-9_]*)|([-+*/(),]))')
_SQL_WORDS = {"CASE", "WHEN", "THEN", "ELSE", "END", "AND", "OR", "NOT", "IS", "NULL", "IN"}
# Functions a value expression may call (slice E3): name -> (number of arguments, SQL text). Each is total: where
# the mathematical function is not defined the SQL gives NULL, and the answer is undefined, never an engine error.
# div0(a, b) is a / b with the value 0 where b is 0 (the registry's rule for a term whose attempts are zero).
FUNCS = {
    "sqrt": (1, "SQRT(CASE WHEN {0} >= 0 THEN {0} END)"),
    "exp": (1, "EXP({0})"),
    "ln": (1, "LN(CASE WHEN {0} > 0 THEN {0} END)"),
    "abs": (1, "ABS({0})"),
    "pow": (2, "POWER(CASE WHEN {0} > 0 THEN {0} END, {1})"),
    "div0": (2, "COALESCE(CAST({0} AS DOUBLE) / NULLIF({1}, 0), 0)"),
    "max2": (2, "(CASE WHEN {0} >= {1} THEN {0} ELSE {1} END)"),
}


def parse_value(text: str):
    """A value expression -> a tree: ('num', text) | ('ref', metric id) | ('param', name) | ('comp', name) |
    ('neg', x) | (op, left, right) with op in + - * / | ('fn:name', argument, ...) with name in FUNCS."""
    toks, pos = [], 0
    text = text.strip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise BindingError(f"cannot read the value expression at: {text[pos:pos + 20]!r}")
        num, ref, par, name, op = m.groups()
        toks.append(("num", num) if num else ("ref", ref) if ref else ("param", par) if par else ("comp", name) if name else ("op", op))
        pos = m.end()
    i = 0

    def peek():
        return toks[i] if i < len(toks) else (None, None)

    def atom():
        nonlocal i
        kind, v = peek()
        i += 1
        if kind == "op" and v == "(":
            e = expr()
            if peek() != ("op", ")"):
                raise BindingError("a bracket is not closed")
            i += 1
            return e
        if kind == "op" and v == "-":
            return ("neg", atom())
        if kind == "comp" and v in FUNCS and peek() == ("op", "("):
            i += 1
            args = [expr()]
            while peek() == ("op", ","):
                i += 1
                args.append(expr())
            if peek() != ("op", ")"):
                raise BindingError(f"the call of {v} is not closed")
            i += 1
            if len(args) != FUNCS[v][0]:
                raise BindingError(f"{v} takes {FUNCS[v][0]} argument(s), not {len(args)}")
            return ("fn:" + v, *args)
        if kind in ("num", "ref", "param", "comp"):
            return (kind, v)
        raise BindingError(f"unexpected {v!r} in a value expression")

    def term():
        nonlocal i
        e = atom()
        while peek() in (("op", "*"), ("op", "/")):
            op = peek()[1]
            i += 1
            e = (op, e, atom())
        return e

    def expr():
        nonlocal i
        e = term()
        while peek() in (("op", "+"), ("op", "-")):
            op = peek()[1]
            i += 1
            e = (op, e, term())
        return e

    tree = expr()
    if i != len(toks):
        raise BindingError("text is left over after the value expression")
    return tree


def _walk(tree):
    yield tree
    for sub in tree[1:]:
        if isinstance(sub, tuple):
            yield from _walk(sub)


class Compiler:
    """A binding -> the SQL text of one (grain view, grain, variant) and its binding_hash (ALG-QL-2)."""

    def __init__(self, bindings: dict | None = None, reg: Registry | None = None, views: list | None = None):
        """views: more views than the eleven grain views (slice E3). A view whose header says `default: no` is read
        only by a binding that names it (`view: v_...`); the grain views stay the default of their grain."""
        self.bindings = bindings if bindings is not None else load_bindings()
        self.reg = reg or registry()
        every = list(sql_views()) + list(views or [])
        self.views = {v["grain"]: v for v in every if v.get("default", True)}
        self.columns = {g: view_columns(v["sql"]) for g, v in self.views.items()}
        self.by_name = {v["name"]: v for v in every}
        self.cols_by_view = {v["name"]: view_columns(v["sql"]) for v in every}
        self._cache = {}

    def view_of(self, metric_id, base) -> dict:
        """The view a binding is computed on: the one it names, else the grain view of its base."""
        name = self.bindings[metric_id].get("view")
        if isinstance(name, dict):
            name = name.get(base)
        if name is None:
            return self.views[base]
        if name not in self.by_name or self.by_name[name]["grain"] != base:
            raise BindingError(f"{metric_id} names view {name!r}, which is no view of grain {base}")
        return self.by_name[name]

    # -- the binding as written
    def bases(self, metric_id) -> list:
        gb = self.bindings[metric_id]["grain_base"]
        return list(gb) if isinstance(gb, list) else [gb]

    def base_for(self, metric_id, grain) -> str:
        for base in self.bases(metric_id):
            if grain in REACH.get(base, ()):
                return base
        raise CallError(f"{metric_id} is bound on {self.bases(metric_id)}; grain {grain} cannot be reached from there")

    def variants(self, metric_id) -> dict:
        b = self.bindings[metric_id]
        return b.get("variants") or {"default": {"value": b["value"]}}

    def default_variant(self, metric_id) -> str:
        return next(iter(self.variants(metric_id)))

    def stale(self, metric_id) -> bool:
        """Step 1: the registry's formula text changed after the binding was written."""
        return metric_id not in self.reg.by_id or self.reg.formula_sha256(metric_id) != self.bindings[metric_id].get("formula_sha256")

    def spec(self, metric_id, variant=None) -> dict:
        """The fields of one variant: the binding's, overridden by the variant's own."""
        b = self.bindings[metric_id]
        vs = self.variants(metric_id)
        variant = variant or self.default_variant(metric_id)
        if variant not in vs:
            raise CallError(f"{metric_id} has no variant {variant!r}; it has {list(vs)}")
        v = vs[variant]
        return {"variant": variant, "value": v["value"], "scale": v.get("scale", b.get("scale", 1)), "n": v.get("n", b["n"]),
                "unit": v.get("unit", b["unit"]), "n_unit": b["n_unit"], "components": b["components"], "parameters": b.get("parameters") or {},
                "min_n": b.get("min_n"), "interval": b.get("interval") or {"method": "none"}, "regrain": b["regrain"],
                "row_filter": b.get("row_filter"), "kind": b["kind"]}

    # -- step 3: the variant and its references to other metrics
    def _resolve(self, metric_id, variant, base, seen=()) -> tuple:
        """-> (value tree with every reference replaced, {component: [agg, expr]}, {parameter: default})."""
        if metric_id in seen:
            raise BindingError(f"{metric_id} refers to itself through {seen}")
        if metric_id not in self.bindings:
            raise BindingError(f"a value refers to {metric_id}, which has no binding")
        if base not in self.bases(metric_id):
            raise BindingError(f"a reference across grain views: {metric_id} is not bound on {base}")
        s = self.spec(metric_id, variant)
        comps, pars = {}, dict(s["parameters"])

        def sub(t):
            if t[0] == "ref":
                rt, rc, rp = self._resolve(t[1], None, base, seen + (metric_id,))
                rs = self.spec(t[1])
                self._merge(comps, rc, t[1])
                for k, v in rp.items():
                    if pars.setdefault(k, v) != v:
                        raise BindingError(f"parameter {k} has two defaults through a reference to {t[1]}")
                return rt if rs["scale"] == 1 else ("*", ("num", str(rs["scale"])), rt)
            return t if t[0] in ("num", "param", "comp") else (t[0],) + tuple(sub(x) for x in t[1:])

        tree = sub(parse_value(s["value"]))
        used = {t[1] for t in _walk(tree) if t[0] == "comp"} | {s["n"]}
        own = {k: v for k, v in s["components"].items() if k in used}
        self._merge(comps, own, metric_id)
        missing = used - set(comps)
        if missing:
            raise BindingError(f"{metric_id}: the value or n names {sorted(missing)}, which is no component")
        for t in _walk(tree):
            if t[0] == "param" and t[1] not in pars:
                raise BindingError(f"{metric_id}: the value names ${t[1]}, which is no parameter of the binding")
        return tree, comps, pars

    @staticmethod
    def _merge(into, more, who):
        for k, v in more.items():
            if into.setdefault(k, v) != v:
                raise BindingError(f"component {k} is defined twice with different text (through {who})")

    # -- steps 4 to 8
    def _expr_sql(self, t) -> str:
        if t[0] == "num":
            return t[1]
        if t[0] == "comp":
            return f"c_{t[1]}"
        if t[0] == "param":
            return f"$p_{t[1]}"
        if t[0] == "neg":
            return f"(-{self._expr_sql(t[1])})"
        if t[0].startswith("fn:"):
            return FUNCS[t[0][3:]][1].format(*(self._expr_sql(x) for x in t[1:]))
        a, b = self._expr_sql(t[1]), self._expr_sql(t[2])
        return f"(CAST({a} AS DOUBLE) / NULLIF({b}, 0))" if t[0] == "/" else f"({a} {t[0]} {b})"

    def _component_sql(self, name, agg, expr, columns, pars, complete="") -> str:
        """complete: the SQL condition "every component of this text is there on the row" (ALG-QL-2 step 5). A row
        that fails it enters no component, the row count included, so numerator and denominator read the same rows."""
        if agg not in AGGS:
            raise BindingError(f"component {name}: aggregation {agg} is not one of {sorted(AGGS)}")
        if agg == "count_rows":
            return f"SUM(CASE WHEN {complete} THEN 1 ELSE 0 END)" if complete else "COUNT(*)"
        if "/" in expr:
            raise BindingError(f"component {name}: a division belongs in the value expression, where it is guarded")
        for word in re.findall(r"\$?[A-Za-z_][A-Za-z0-9_]*", expr):
            if word.startswith("$"):
                if word[1:] not in pars:
                    raise BindingError(f"component {name}: {word} is no parameter of the binding")
            elif word.upper() not in _SQL_WORDS and word not in columns:
                raise BindingError(f"component {name}: {word} is no column of the grain view")
        text = re.sub(r"\$([A-Za-z_][A-Za-z0-9_]*)", r"$p_\1", expr)
        return AGGS[agg].format(f"CASE WHEN {complete} THEN {text} END" if complete else text)

    def filterable(self, base, grain, view=None) -> list:
        v = view or self.views[base]
        return sorted(set(v["key"]) | set(GRAIN_KEYS[grain]) | set(v["filters"]))

    def compile(self, metric_id, grain, variant=None) -> dict:
        """-> {sql, binding_hash, keys, components, parameters, spec, base}. One text per (metric, grain, variant):
        every filter, key and cut is in the text as an optional predicate, so the text does not depend on the call."""
        variant = variant or self.default_variant(metric_id)
        ck = (metric_id, grain, variant)
        if ck in self._cache:
            return self._cache[ck]
        base = self.base_for(metric_id, grain)
        s = self.spec(metric_id, variant)
        if grain != base and s["regrain"] == "none":
            raise CallError(f"{metric_id} says regrain: none; it is served at grain {base} only")
        view = self.view_of(metric_id, base)
        cols = self.cols_by_view[view["name"]]
        tree, comps, pars = self._resolve(metric_id, variant, base)
        keys = GRAIN_KEYS[grain]
        for k in keys:
            if k not in cols:
                raise BindingError(f"grain {grain} needs column {k}, which view {view['name']} does not have")
        where = []
        if s["row_filter"]:
            where.append(f"({s['row_filter']})")
        if view["gate"]:
            where.append(f"{view['gate']} IN ({', '.join(repr(x) for x in GATE_PASS)})")
        where += [f"($f_{c} IS NULL OR {c} = $f_{c})" for c in self.filterable(base, grain, view)]
        if view["clock"]:
            pc, cc = view["clock"]
            where.append(f"($a_period IS NULL OR {pc} < $a_period OR ({pc} = $a_period AND {cc} >= $a_seconds_remaining))")
        if view["cut"]:
            where.append(f"($a_before_tip_utc IS NULL OR {view['cut']} < $a_before_tip_utc)")
        has_box = "box_source" in cols
        official = ["SUM(CASE WHEN box_source = 'official' THEN 1 ELSE 0 END) AS n_official"] if has_box else []
        # the complete-row rule: one condition for the whole text, over every component expression the value or n names
        exprs = sorted({re.sub(r"\$([A-Za-z_][A-Za-z0-9_]*)", r"$p_\1", e) for a, e in comps.values() if a != "count_rows"})
        complete = " AND ".join(f"({e}) IS NOT NULL" for e in exprs)
        left_out = f"SUM(CASE WHEN {complete} THEN 0 ELSE 1 END) AS n_rows_left_out" if complete else "0 AS n_rows_left_out"
        inner = ", ".join([*keys, "COUNT(*) AS n_rows", left_out, *official]
                          + [f"{self._component_sql(k, a, e, cols, pars, complete)} AS c_{k}" for k, (a, e) in sorted(comps.items())])
        value = self._expr_sql(tree)
        outer = ", ".join([*keys, f"{s['scale']} * {value} AS value" if s["scale"] != 1 else f"{value} AS value", f"c_{s['n']} AS n", "n_rows",
                           "n_rows_left_out"] + (["n_official"] if has_box else []) + [f"c_{k}" for k in sorted(comps)])
        sql = (f"WITH c AS (SELECT {inner} FROM {view['name']} WHERE {' AND '.join(where)} GROUP BY {', '.join(keys)}) "
               f"SELECT {outer} FROM c ORDER BY {', '.join(keys)}")
        sql = re.sub(r"\s+", " ", sql).strip()
        used = {t[1] for t in _walk(tree) if t[0] == "comp"}
        out = {"sql": sql, "binding_hash": det_id("qs", sql), "keys": keys, "components": sorted(comps), "value_components": sorted(used),
               "parameters": pars, "spec": s, "base": base, "view": view["name"], "filterable": self.filterable(base, grain, view), "has_box": has_box,
               "clock": bool(view["clock"]), "cut": bool(view["cut"])}
        self._cache[ck] = out
        return out


