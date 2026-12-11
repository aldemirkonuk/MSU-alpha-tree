"""What the production code may read and import (N-MD-36; docs/build/STREAM_E.md, section 2)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "msu_alpha"
FOLD_PATH = [SRC / "state" / n for n in ("adapter.py", "typer.py", "fold.py", "possessions.py", "gate.py", "machine.py")]
ORACLE_MODULES = {"k09_fold", "fold_all", "dplib", "query_layer", "lineage", "pbp_versions", "e1_census", "split_games"}


def imports_of(path: Path) -> set:
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            out.add(node.module or "")
    return out


def test_src_never_imports_from_tools_and_never_touches_the_import_path():
    files = sorted((SRC / "state").glob("*.py")) + sorted((SRC / "lake").glob("*.py"))
    assert len(files) >= 10
    for f in files:
        mods = imports_of(f)
        roots = {m.split(".")[0] for m in mods}
        assert not roots & (ORACLE_MODULES | {"tools", "tests"}), f.name
        text = f.read_text(encoding="utf-8")
        assert "sys.path" not in text and "importlib" not in text and "__import__" not in text, f.name


def test_the_state_package_needs_only_the_standard_library_and_yaml():
    allowed = {"__future__", "bisect", "collections", "dataclasses", "pathlib", "re", "yaml", "msu_alpha", "hashlib",
               "json", "math", "os"}
    for f in sorted((SRC / "state").glob("*.py")) + [SRC / "lake" / "keys.py", SRC / "lake" / "held.py"]:
        assert {m.split(".")[0] for m in imports_of(f)} <= allowed, f.name


def test_the_fold_path_holds_no_programme_name_no_team_id_and_makes_no_network_call():
    banned = re.compile(r"michigan|spartan|\bmsu\b|urllib|requests|http|socket", re.I)
    name_fields = re.compile(r"""["'](homeTeam|awayTeam|opponent|venue)["']""")      # the fields that hold a team name
    for f in FOLD_PATH:
        text = f.read_text(encoding="utf-8")
        hits = [m.group(0) for m in banned.finditer(text)] + [m.group(0) for m in name_fields.finditer(text)]
        assert not hits, (f.name, hits)
        assert not re.search(r"\b\d{6,}\b", text), f"{f.name}: a number long enough to be an id"


def test_the_fold_reads_no_clock_of_the_machine_it_runs_on():
    for f in FOLD_PATH + [SRC / "state" / "views.py", SRC / "state" / "symmetry.py", SRC / "lake" / "keys.py"]:
        roots = {m.split(".")[0] for m in imports_of(f)}
        assert not roots & {"time", "datetime", "random", "uuid", "secrets", "socket"}, f.name
