"""Shared helpers of the freeze-exit checklist (baseline 8 of 8).

The pack is config/freeze_exit.yaml. check.py runs its auto items. Nothing here is typed in about
another pack: versions, open questions and verdicts are read from that pack's own files at run time.

No network call. Read-only on the repo, except the three writers in check.py (--write, --json,
--run-tests), which touch only config/freeze_exit.yaml (status lines) and results/freeze_exit/.
"""
from __future__ import annotations

import ast
import fnmatch
import glob as _glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
PACK = "config/freeze_exit.yaml"
PRIVATE_ENV = "MSU_ALPHA_PRIVATE"          # same variable as tools/specgen/platform/dplib.py
_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

SECTIONS = "ABCDEFGHIJ"
OWNERS = ("aldemir", "session", "msu_staff", "requirements_session")
KINDS = ("decision", "sign_off", "repo_state", "data", "rights", "environment", "measurement")
STATUSES = ("done", "open", "not_started", "not_applicable")
REQUIRED_KEYS = ("statement", "why", "owner", "kind", "check", "blocking", "effort", "depends_on", "status", "evidence")
ITEM_RE = re.compile(r"^FX-([A-J])-(\d\d)$")

# import name -> distribution name, where they differ
IMPORT_TO_DIST = {"yaml": "pyyaml", "cv2": "opencv-python", "PIL": "pillow", "sklearn": "scikit-learn",
                  "skimage": "scikit-image", "bs4": "beautifulsoup4", "dateutil": "python-dateutil"}
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}


def load_yaml(path):
    with open(path, encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_LOADER)


def norm_dist(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def get_path(node, dotted: str):
    """Value at a dotted path, or KeyError."""
    for part in [p for p in dotted.split(".") if p]:
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            raise KeyError(dotted)
    return node


def leaves(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from leaves(v)
    elif isinstance(node, (list, tuple)):
        for v in node:
            yield from leaves(v)
    else:
        yield node


def md_tables(text: str):
    """Every markdown table of a text as (header cells, list of row cells)."""
    out, cur = [], None
    for line in text.splitlines():
        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cur is None:
                cur = [cells, []]
            elif set("".join(cells)) <= set("-: "):
                continue
            else:
                cur[1].append(cells)
        elif cur is not None:
            out.append(tuple(cur))
            cur = None
    if cur is not None:
        out.append(tuple(cur))
    return out


class Ctx:
    """One run: the repo root, the pack, the private store (if present) and small caches."""

    def __init__(self, root=None, pack=None, private=None):
        self.root = Path(root) if root else ROOT
        self._pack = pack
        self._private = private
        self._yaml = {}
        self._text = {}
        self._tracked = None
        self.cache = {}

    # --- files -----------------------------------------------------------------------------------
    @property
    def pack(self):
        if self._pack is None:
            self._pack = load_yaml(self.root / PACK)
        return self._pack

    def p(self, rel) -> Path:
        return self.root / rel

    def text(self, rel) -> str:
        if rel not in self._text:
            self._text[rel] = self.p(rel).read_text(encoding="utf-8", errors="replace")
        return self._text[rel]

    def yaml(self, rel):
        if rel not in self._yaml:
            self._yaml[rel] = load_yaml(self.p(rel))
        return self._yaml[rel]

    def glob(self, pattern):
        return sorted(str(Path(p).relative_to(self.root)) for p in _glob.glob(str(self.root / pattern), recursive=True))

    def tracked(self, with_untracked=False):
        """Tracked files (git ls-files). Outside a git repo: every file under the root."""
        key = "all" if with_untracked else "tracked"
        if self._tracked is None:
            self._tracked = {}
        if key not in self._tracked:
            files = None
            if (self.root / ".git").exists():
                cmd = ["git", "-C", str(self.root), "ls-files"] + (["-co", "--exclude-standard"] if with_untracked else [])
                r = subprocess.run(cmd, capture_output=True, text=True)
                if r.returncode == 0:
                    files = [f for f in r.stdout.split("\n") if f and (self.root / f).is_file()]
            if files is None:
                files = []
                for d, dirs, names in os.walk(self.root):
                    dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
                    files += [str((Path(d) / n).relative_to(self.root)) for n in names]
            self._tracked[key] = sorted(files)
        return self._tracked[key]

    # --- the private store -------------------------------------------------------------------------
    @property
    def private(self):
        """Root of the private store, or None when it is not on this machine."""
        if self._private is None:
            self._private = Path(os.environ.get(PRIVATE_ENV) or "~/MSU-Alpha-3-private").expanduser()
        return self._private if Path(self._private).is_dir() else None

    def private_input(self, key):
        rel = (self.pack.get("private_inputs") or {}).get(key)
        if not rel or self.private is None:
            return None
        path = Path(self.private) / rel
        return path if path.exists() else None

    def live_ids(self):
        """Requirement ids of the live export (private), or None."""
        if "live_ids" not in self.cache:
            d = self.private_input("live_export")
            ids = None
            if d is not None:
                ids = set()
                for f in sorted(Path(d).glob("*.md")):
                    ids |= set(re.findall(r"\bR-[A-Z]{2,3}-\d+\b", f.read_text(encoding="utf-8", errors="replace")))
            self.cache["live_ids"] = ids
        return self.cache["live_ids"]


# --- imports ---------------------------------------------------------------------------------------
def local_module_names(ctx: Ctx, dirs=("src", "tools", "tests")):
    names = set()
    for f in ctx.tracked(with_untracked=True):
        parts = Path(f).parts
        if parts and parts[0] in dirs and f.endswith(".py"):
            names.add(Path(f).stem)
            names.update(parts[1:-1])
    return names


def third_party_imports(ctx: Ctx, dirs=("src", "tools", "tests")):
    """{top-level module: sorted files} for imports that are neither standard library nor local."""
    std = set(sys.stdlib_module_names) | {"__future__"}
    local = local_module_names(ctx, dirs)
    out, errors = {}, []
    for f in ctx.tracked(with_untracked=True):
        if not f.endswith(".py") or Path(f).parts[0] not in dirs:
            continue
        try:
            tree = ast.parse(ctx.text(f))
        except SyntaxError:
            errors.append(f)
            continue
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods = [node.module]
            for m in mods:
                top = m.split(".")[0]
                if top not in std and top not in local:
                    out.setdefault(top, set()).add(f)
    return {k: sorted(v) for k, v in out.items()}, errors


def declared_dists(ctx: Ctx):
    """Normalised distribution names declared in pyproject.toml (dependencies, extras, groups)."""
    import tomllib
    data = tomllib.loads(ctx.text("pyproject.toml"))
    reqs = list(data.get("project", {}).get("dependencies", []))
    for v in data.get("project", {}).get("optional-dependencies", {}).values():
        reqs += v
    for v in data.get("dependency-groups", {}).values():
        reqs += [x for x in v if isinstance(x, str)]
    return {norm_dist(re.split(r"[<>=!~;\[ ]", r.strip(), maxsplit=1)[0]) for r in reqs if r.strip()}


# --- other packs, read at run time --------------------------------------------------------------------
def pack_files(ctx: Ctx, spec):
    files = []
    for pat in spec.get("yaml", []):
        files += ctx.glob(pat)
    return files


def pack_version(ctx: Ctx, spec):
    """(version, date) of a pack from its version_from file, or (None, None)."""
    src = spec.get("version_from")
    if not src or not ctx.p(src).exists():
        return None, None
    d = ctx.yaml(src)
    return (str(d.get("version")) if d.get("version") is not None else None,
            str(d.get("date")) if d.get("date") is not None else None)


def _walk_blocks(node, key, acc):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                acc.append(v)
            _walk_blocks(v, key, acc)
    elif isinstance(node, list):
        for v in node:
            _walk_blocks(v, key, acc)


def open_questions(ctx: Ctx, spec):
    """Counts of a pack's open_questions rows by state. A row with no status counts as open."""
    c = {"open_with_recommended": 0, "open_other": 0, "closed": 0, "free_text": 0, "ids_open": []}
    for f in pack_files(ctx, spec):
        acc = []
        _walk_blocks(ctx.yaml(f), "open_questions", acc)
        for block in acc:
            rows = block if isinstance(block, list) else []
            for r in rows:
                if not isinstance(r, dict):
                    c["free_text"] += 1
                    continue
                st = str(r.get("status") or "open").strip().lower()
                if st.startswith("open"):
                    if str(r.get("recommended") or "").strip():
                        c["open_with_recommended"] += 1
                        c["ids_open"].append(str(r.get("id")))
                    else:
                        c["open_other"] += 1
                else:
                    c["closed"] += 1
    return c


def packs_snapshot(ctx: Ctx):
    """What status.json and the page generator print about the other packs. Read live, never typed."""
    snap = {}
    for name, spec in (ctx.pack.get("packs") or {}).items():
        version, date = pack_version(ctx, spec)
        status_line = None
        src = spec.get("version_from")
        if src and ctx.p(src).exists():
            status_line = str(ctx.yaml(src).get("status") or "")[:160]
        families = {}
        if not src:
            for f in pack_files(ctx, spec):
                d = ctx.yaml(f)
                families[Path(f).stem] = str(d.get("version"))
        oq = open_questions(ctx, spec)
        snap[name] = {"baseline": spec.get("baseline"), "version": version, "date": date, "status_line": status_line,
                      "family_versions": families or None,
                      "open_questions": {k: v for k, v in oq.items() if k != "ids_open"}}
    return snap


# --- schema ---------------------------------------------------------------------------------------------
def table_specs(ctx: Ctx):
    """{table name: set of column names} from schema/tables (two header formats: name / table)."""
    if "tables" not in ctx.cache:
        out = {}
        for f in ctx.glob("schema/tables/*.yaml"):
            d = ctx.yaml(f) or {}
            name = d.get("name") or d.get("table") or Path(f).stem
            cols = d.get("columns") or {}
            if isinstance(cols, dict):
                names = set(cols)
            else:
                names = {str(c.get("name") or c.get("column")) for c in cols if isinstance(c, dict)}
            out[str(name)] = names
        ctx.cache["tables"] = out
    return ctx.cache["tables"]


def changeset(ctx: Ctx, rel):
    """One change set as {'columns': [(table, column, type)], 'new_tables': {name: [columns]}}. Two shapes exist."""
    d = ctx.yaml(rel) or {}
    cols = []
    ca = d.get("column_additions") or {}
    if isinstance(ca, dict):
        for table, rows in ca.items():
            for r in rows or []:
                if isinstance(r, dict) and r.get("column"):
                    cols.append((str(table), str(r["column"]), str(r.get("type"))))
    else:
        for r in ca:
            if isinstance(r, dict) and r.get("column"):
                cols.append((str(r.get("table")), str(r["column"]), str(r.get("type"))))
    new = {}
    nt = d.get("new_tables") or {}
    items = nt.items() if isinstance(nt, dict) else [(r.get("table"), r) for r in nt if isinstance(r, dict)]
    for name, body in items:
        cl = (body or {}).get("columns") or []
        new[str(name)] = [str(c.get("column") or c.get("name")) for c in cl if isinstance(c, dict)]
    return {"columns": cols, "new_tables": new}


def change_set_files(ctx: Ctx):
    return [c["file"] for c in (ctx.pack.get("change_sets") or [])]


# --- the pack itself ---------------------------------------------------------------------------------
def items(pack):
    """Every item as (id, section letter, item dict), in file order."""
    out = []
    for letter, sec in (pack.get("sections") or {}).items():
        for iid, it in (sec.get("items") or {}).items():
            out.append((iid, letter, it))
    return out


_ITEM_LINE = re.compile(r"^      (FX-[A-J]-\d\d):\s*$")
_STATUS_LINE = re.compile(r"^(        status: )(\S+)(.*)$")


def set_statuses(text: str, statuses: dict) -> str:
    """Rewrite the status line of the named items in the pack text. Nothing else changes."""
    out, cur = [], None
    for line in text.split("\n"):
        m = _ITEM_LINE.match(line)
        if m:
            cur = m.group(1)
        elif cur in statuses:
            s = _STATUS_LINE.match(line)
            if s:
                line = f"{s.group(1)}{statuses[cur]}{s.group(3)}"
        out.append(line)
    return "\n".join(out)


def git_head(ctx: Ctx):
    r = subprocess.run(["git", "-C", str(ctx.root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def match_any(path: str, patterns) -> bool:
    name = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(name, p) for p in patterns)


def dump_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
