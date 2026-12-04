"""Synthetic tests of the freeze-exit checks, each on a temporary folder. No private data, no network.

A check returns (True | False | None, detail). The tests build a tiny repo that must pass and one that must fail.
"""
import importlib.util
import json
import sys
import textwrap
from pathlib import Path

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

KEY = "2031-01-15_Alpha_at_" + "Beta_7654321"     # the public shape of a recording key; an invented game, split so this file passes the scan


def put(root, rel, body):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body).lstrip("\n"), encoding="utf-8")
    return path


def ctx_of(root, pack=None, private=None):
    return fx.Ctx(root=root, pack=pack or {}, private=private or Path(root) / "no_private_store")


# ----- private-pattern scan ---------------------------------------------------------------------------
SHAPES = {"private_shapes": [r"\d{4}-\d{2}-\d{2}_[A-Za-z]+_at_[A-Za-z]+_\d{5,}"]}


def test_private_scan_finds_a_key_of_the_public_shape_and_never_prints_it(tmp_path):
    put(tmp_path, "docs/clean.md", "nothing here\n2031-01-15 Alpha at Beta\n")
    assert fx.tracked_scan(ctx_of(tmp_path, SHAPES), "private_keys")[0] is True
    put(tmp_path, "results/run.json", json.dumps({"game": KEY}))
    ok, detail = fx.tracked_scan(ctx_of(tmp_path, SHAPES), "private_keys")
    assert ok is False and "results/run.json" in detail
    assert KEY not in detail and "7654321" not in detail
    assert "not on this machine" in detail


def test_private_scan_reads_the_private_list_when_it_is_there(tmp_path):
    repo, store = tmp_path / "repo", tmp_path / "store"
    put(store, "lists/patterns.txt", "# comment\nsecret-game-name\nre:(?<!\\d)4455667(?!\\d)\n")
    pack = dict(SHAPES, private_inputs={"patterns_file": "lists/patterns.txt"})
    put(repo, "a.md", "id 144556670 is a longer number\n")
    assert fx.tracked_scan(ctx_of(repo, pack, store), "private_keys") == (True, "0 of 1 tracked files match")
    put(repo, "b.md", "see secret-game-name\n")
    put(repo, "c.md", "game 4455667 here\n")
    ok, detail = fx.tracked_scan(ctx_of(repo, pack, store), "private_keys")
    assert ok is False and "2 of 3" in detail and "secret-game-name" not in detail and "4455667" not in detail


def test_secret_and_path_scans(tmp_path):
    put(tmp_path, "ok.py", "token_count = 3\npath = 'data/games.csv'\n")
    assert fx.tracked_scan(ctx_of(tmp_path), "secrets")[0] is True
    assert fx.tracked_scan(ctx_of(tmp_path), "abs_paths")[0] is True
    put(tmp_path, "bad.py", "API_KEY = '" + "abcdefghijklmnopqrstuvwxyz012345'\n")      # split: this file must pass the scan itself
    put(tmp_path, "notes.md", "see /Use" + "rs/somebody/Projects/x.md\n")
    ok, detail = fx.tracked_scan(ctx_of(tmp_path), "secrets")
    assert ok is False and "bad.py" in detail and "abcdefghij" not in detail
    ok, detail = fx.tracked_scan(ctx_of(tmp_path), "abs_paths")
    assert ok is False and "notes.md" in detail
    assert fx.tracked_scan(ctx_of(tmp_path), "abs_paths", skip=["notes.md"])[0] is True


def test_binary_files_are_skipped_by_the_scans(tmp_path):
    (tmp_path / "blob.bin").write_bytes(b"\0\1\2" + KEY.encode())
    assert fx.tracked_scan(ctx_of(tmp_path, SHAPES), "private_keys")[0] is True


def test_forbidden_files_and_gitignore(tmp_path):
    put(tmp_path, "docs/a.md", "x\n")
    pats = ["*.mp4", "*.parquet", "docs/rules/*", "*.pdf"]
    assert fx.tracked_forbidden(ctx_of(tmp_path), pats)[0] is True
    put(tmp_path, "docs/rules/book.txt", "x\n")
    put(tmp_path, "out/part.parquet", "x\n")
    ok, detail = fx.tracked_forbidden(ctx_of(tmp_path), pats)
    assert ok is False and "docs/rules/book.txt" in detail and "out/part.parquet" in detail
    put(tmp_path, ".gitignore", "*.mp4\n# note\n.venv/\ndocs/rules/*.pdf\n")
    ok, detail = fx.gitignore_covers(ctx_of(tmp_path), ["clip.mp4", ".venv/bin/python", "docs/rules/book.pdf", "clip.webm", ".env"])
    assert ok is False and detail.endswith("clip.webm, .env")
    put(tmp_path, ".gitignore", "*.mp4\n*.webm\n.env\n")
    assert fx.gitignore_covers(ctx_of(tmp_path), ["clip.webm", ".env", "a/b/clip.mp4"])[0] is True


# ----- import scan ------------------------------------------------------------------------------------------
def _project(root, deps='["pyyaml>=6"]', extras=""):
    put(root, "pyproject.toml", f"""
        [project]
        name = "x"
        dependencies = {deps}
        {extras}
        """)


def test_import_scan_separates_standard_local_and_third_party(tmp_path):
    _project(tmp_path)
    put(tmp_path, "src/pkg/__init__.py", "")
    put(tmp_path, "src/pkg/core.py", "import os, json\nimport yaml\nfrom pkg import other\nfrom . import sibling\n")
    put(tmp_path, "tools/helper.py", "import numpy as np\nfrom scipy.stats import norm\n")
    put(tmp_path, "tests/test_a.py", "import helper\nimport pytest\ntry:\n    import duckdb\nexcept ImportError:\n    duckdb = None\n")
    used, errors = felib.third_party_imports(ctx_of(tmp_path))
    assert errors == [] and sorted(used) == ["duckdb", "numpy", "pytest", "scipy", "yaml"]
    ok, detail = fx.imports_declared(ctx_of(tmp_path))
    assert ok is False and detail.endswith("duckdb, numpy, pytest, scipy")           # yaml maps to pyyaml: declared


def test_imports_declared_passes_with_extras_and_private_modules(tmp_path):
    _project(tmp_path, deps='["PyYAML>=6", "numpy>=1.26"]', extras='[project.optional-dependencies]\ndev = ["pytest>=8"]')
    put(tmp_path, "tools/a.py", "import yaml, numpy\nimport private_builder\n")
    put(tmp_path, "tests/test_a.py", "import pytest\n")
    assert fx.imports_declared(ctx_of(tmp_path))[0] is False
    assert fx.imports_declared(ctx_of(tmp_path), private_modules=["private_builder"])[0] is True
    ok, detail = fx.private_imports(ctx_of(tmp_path), ["private_builder"])
    assert ok is False and "tools/a.py" in detail
    put(tmp_path, "tools/a.py", "import yaml, numpy\n")
    assert fx.private_imports(ctx_of(tmp_path), ["private_builder"])[0] is True


def test_a_file_that_does_not_parse_fails_the_import_check(tmp_path):
    _project(tmp_path)
    put(tmp_path, "tools/broken.py", "def f(:\n")
    ok, detail = fx.imports_declared(ctx_of(tmp_path))
    assert ok is False and "do not parse" in detail


def test_lock_and_licence_rows(tmp_path):
    _project(tmp_path, deps='["pyyaml>=6", "numpy>=1.26"]')
    put(tmp_path, "tools/a.py", "import yaml, numpy\n")
    assert fx.lock_covers(ctx_of(tmp_path))[0] is False                                # no lock file
    put(tmp_path, "uv.lock", 'version = 1\n[[package]]\nname = "pyyaml"\nversion = "6.0"\n')
    ok, detail = fx.lock_covers(ctx_of(tmp_path))
    assert ok is False and "numpy" in detail
    put(tmp_path, "uv.lock", 'version = 1\n[[package]]\nname = "PyYAML"\n[[package]]\nname = "numpy"\n')
    assert fx.lock_covers(ctx_of(tmp_path))[0] is True
    put(tmp_path, "LICENSES.md", "| PyYAML | parsing | MIT |\n")
    ok, detail = fx.licence_rows(ctx_of(tmp_path), "libraries")
    assert ok is False and detail == "no row for: numpy"
    assert fx.licence_rows(ctx_of(tmp_path), "sources", names=["PyYAML"])[0] is True


def test_module_collisions(tmp_path):
    for folder in ("a", "b"):
        put(tmp_path, f"tools/specgen/{folder}/gen_doc.py", "X = 1\n")
        put(tmp_path, f"tests/{folder}/test_{folder}.py",
            f'import sys\nsys.path.insert(0, str(ROOT / "tools" / "specgen" / "{folder}"))\nimport gen_doc\n')
    put(tmp_path, "tools/specgen/c/gen_doc.py", "X = 1\n")                        # never put on the path: no collision by itself
    ok, detail = fx.module_collisions(ctx_of(tmp_path))
    assert ok is False and detail.endswith("gen_doc")
    (tmp_path / "tools/specgen/b/gen_doc.py").rename(tmp_path / "tools/specgen/b/gen_b_doc.py")
    put(tmp_path, "tests/b/test_b.py", 'import sys\nsys.path.insert(0, str(ROOT / "tools" / "specgen" / "b"))\nimport gen_b_doc\n')
    assert fx.module_collisions(ctx_of(tmp_path))[0] is True


def test_tools_temp_paths_and_src_reaching_into_tools(tmp_path):
    put(tmp_path, "tools/gen.py", "SRC = 'schema/tables'\n")
    put(tmp_path, "src/pkg/a.py", "import json\n")
    assert fx.dead_paths(ctx_of(tmp_path))[0] is True
    assert fx.src_imports_tools(ctx_of(tmp_path))[0] is True
    put(tmp_path, "tools/old.py", "SRC = '/tmp/cl" + "aude-501/scratch/parsed.json'\n")
    put(tmp_path, "src/pkg/b.py", "import gen\n")
    assert fx.dead_paths(ctx_of(tmp_path)) == (False, "1 tools read a session temp folder: tools/old.py")
    ok, detail = fx.src_imports_tools(ctx_of(tmp_path))
    assert ok is False and "src/pkg/b.py" in detail


def test_harness_coverage(tmp_path):
    pack = {"harnesses": {"classes": {"oracle": "", "seed": ""},
                          "folders": {"tools/specgen/x": {"class": "oracle", "files": {"lib.py": {"class": "seed"}}}}}}
    put(tmp_path, "tools/specgen/x/lib.py", "")
    put(tmp_path, "tools/specgen/x/sub/det.py", "")
    ctx = ctx_of(tmp_path, pack)
    assert fx.harness_class(ctx, "tools/specgen/x/lib.py") == "seed"
    assert fx.harness_class(ctx, "tools/specgen/x/sub/det.py") == "oracle"
    assert fx.harness_coverage(ctx)[0] is True
    put(tmp_path, "tools/new/thing.py", "")
    ok, detail = fx.harness_coverage(ctx_of(tmp_path, pack))
    assert ok is False and "tools/new/thing.py" in detail


# ----- counts ----------------------------------------------------------------------------------------------------
def test_counts_mismatches_is_exact_and_ignores_keys_it_cannot_count():
    actual = {"metrics": 3, "by_category": {"a": 2, "b": 1}, "by_verified": {"true": 2, "false": 1}}
    assert fx.counts_mismatches({"metrics": 3, "by_category": {"a": 2, "b": 1}, "parameter_keys": 99}, actual) == []
    assert fx.counts_mismatches({"metrics": 4, "by_category": {"a": 2}, "by_verified": {"true": 2, False: 1}}, actual) \
        == ["metrics", "by_category", "by_verified"]


def test_counts_block_on_a_small_registry(tmp_path):
    body = {"counts": {"metrics": 3, "categories": 2, "by_category": {"shooting": 2, "defense": 1},
                       "by_data_tier": {"pbp": 2, "box": 1}, "by_verified": {"true": 2, "false": 1}},
            "categories": [{"key": "shooting", "metrics": [{"data_tier": "pbp", "verified": True}, {"data_tier": "box", "verified": True}]},
                           {"key": "defense", "metrics": [{"data_tier": "pbp", "verified": False}]}]}
    put(tmp_path, "config/metrics.yaml", felib.yaml.safe_dump(body))
    assert fx.counts_block(ctx_of(tmp_path), "config/metrics.yaml") == (True, "counts block equals the file (3 metrics)")
    body["counts"]["metrics"] = 4
    body["counts"]["by_data_tier"] = {"pbp": 3}
    put(tmp_path, "config/metrics.yaml", felib.yaml.safe_dump(body))
    ok, detail = fx.counts_block(ctx_of(tmp_path), "config/metrics.yaml")
    assert ok is False and detail.endswith("by_data_tier, metrics")


# ----- drift: one decided value per check ---------------------------------------------------------------------------
INV = """
    constants:
      restricted_area_radius_m: 1.22
      physics: {max_player_speed_mps: 10, max_player_accel_mps2: 12}
      foul_trouble:
        half_1: {fouls: 2, while_elapsed_s_at_most: 900}
        half_2_early: {fouls: 3, while_remaining_s_above: 600}
    reset_table:
      - {cause: a}
      - {cause: b}
    columns: {tape: {type: string}, shoes: {type: string}}
    """


def test_drift_checks_fail_on_the_old_value_and_pass_on_the_decided_one(tmp_path):
    put(tmp_path, "inv.yaml", INV)
    put(tmp_path, "vocab.yaml", "count_causes: 3\n")
    c = ctx_of(tmp_path)
    assert fx.yaml_value(c, "inv.yaml", "constants.restricted_area_radius_m", equals=1.27)[0] is False
    assert fx.yaml_value(c, "inv.yaml", "constants.physics", has_values=[10, 9.0, 12, 0.3, 0.5]) == (False, "constants.physics lacks the decided values [9.0, 0.3, 0.5]")
    assert fx.yaml_value(c, "inv.yaml", "constants.foul_trouble", child_with={"fouls": 3, "any_value": 300})[0] is False
    assert fx.yaml_value(c, "inv.yaml", "reset_table", count_equals={"file": "vocab.yaml", "path": "count_causes"})[0] is False
    assert fx.yaml_value(c, "inv.yaml", "columns", lacks_keys=["tape", "sleeves"]) == (False, "columns still has ['tape']")
    assert fx.yaml_value(c, "inv.yaml", "constants.missing", equals=1)[0] is False
    assert fx.yaml_value(c, "absent.yaml", "x", equals=1)[0] is False
    put(tmp_path, "inv.yaml", """
        constants:
          physics: {hard_mps: 10.0, review_mps: 9.0, review_window_s: 0.3, accel_mps2: 12, accel_window_s: 0.5}
          foul_trouble:
            half_1_late: {fouls: 3, while_remaining_s_at_most: 300}
        reset_table: [{cause: a}, {cause: b}, {cause: c}]
        columns: {shoes: {type: string}}
        """)
    c = ctx_of(tmp_path)
    assert fx.yaml_value(c, "inv.yaml", "constants.restricted_area_radius_m", equals=1.27, absent_ok=True)[0] is True
    assert fx.yaml_value(c, "inv.yaml", "constants.physics", has_values=[10, 9.0, 12, 0.3, 0.5])[0] is True
    assert fx.yaml_value(c, "inv.yaml", "constants.foul_trouble", child_with={"fouls": 3, "any_value": 300})[0] is True
    assert fx.yaml_value(c, "inv.yaml", "reset_table", count_equals={"file": "vocab.yaml", "path": "count_causes"})[0] is True
    assert fx.yaml_value(c, "inv.yaml", "columns", lacks_keys=["tape", "sleeves"])[0] is True


def test_text_and_path_conditions(tmp_path):
    put(tmp_path, "a/README.md", "BUILD FREEZE LIFTED\nstatus: done\n")
    put(tmp_path, "a/two.md", "status: paused\n")
    c = ctx_of(tmp_path)
    assert fx.text(c, file="a/README.md", must_contain=["FREEZE LIFTED"], must_not_contain=["by editing this line"])[0] is True
    assert fx.text(c, file="a/README.md", must_contain=["freeze lifted"])[0] is False
    assert fx.text(c, file="a/README.md", must_contain=["freeze lifted"], ignore_case=True)[0] is True
    assert fx.text(c, glob="a/*.md", must_not_contain=["status: paused"]) == (False, "a/two.md: still holds 'status: paused' (1x)")
    assert fx.text(c, glob="a/*.md", must_not_match=[r"pass: \[[^\]]*\blive\b"])[0] is True
    assert fx.text(c, file="a/none.md", must_contain=["x"])[0] is False
    assert fx.text(c, all=[{"file": "a/README.md", "must_contain": ["done"]}, {"file": "a/two.md", "must_not_contain": ["paused"]}])[0] is False
    assert fx.paths(c, exist=["a/README.md"], absent=["a/gone.md"], any_glob=["a/*.md"])[0] is True
    ok, detail = fx.paths(c, exist=["b.md"], absent=["a/two.md"], any_glob=[".github/workflows/*.yml"])
    assert ok is False and "missing: b.md" in detail and "still there: a/two.md" in detail and "none of" in detail


# ----- decisions and tables -------------------------------------------------------------------------------------------
DECISIONS = """
    # Decisions

    | # | Item | Status | Decision |
    |---|---|---|---|
    | 1 | Sign-off | Decided | Revision 7 is signed. |
    | 2 | Keys | Decided by you: **later** | Still to do. |
    | 3 | Open one | Open | |

    ## Baselines as accepted

    | Baseline | Version | Accepted as |
    |---|---|---|
    | 1 Spots | 0.3.4 | Reviewed |
    | 2 Grammar | family versions of 2 Dec | Audit closed |

    | Source | Decision | Why |
    |---|---|---|
    | Paid history | Off | no budget |
    | Other | | |
    """


def test_decision_rows_and_table_cells(tmp_path):
    put(tmp_path, "d.md", DECISIONS)
    c = ctx_of(tmp_path)
    assert fx.decision_rows(c, "d.md", rows=[1, 2])[0] is True
    assert fx.decision_rows(c, "d.md", rows=[1, 3]) == (False, "rows without a decision: 3")
    assert fx.decision_rows(c, "d.md", count=3)[0] is False            # row 3 is open
    assert fx.decision_rows(c, "d.md", count=18)[0] is False
    assert fx.decision_rows(c, "none.md", count=3)[0] is False
    assert fx.md_row(c, "d.md", "Source", "Paid history", "Decision") == (True, "Paid history: Off")
    assert fx.md_row(c, "d.md", "Source", "Other", "Decision")[0] is False
    assert fx.md_row(c, "d.md", "Source", "Missing", "Decision")[0] is False


def _packs(root, spots_version="0.3.4"):
    put(root, "config/spots.yaml", f"""
        version: {spots_version}
        date: '2026-11-20'
        status: proposal under the build freeze
        open_questions:
          - {{id: Q1, question: a, recommended: yes, status: 'Open - needs the owner'}}
          - {{id: Q2, question: b, recommended: yes, status: 'closed 3 Dec 2026'}}
          - {{id: Q3, question: c}}
        follow_ups:
          - {{id: FU-1, status: 'not applied: proposal'}}
          - {{id: FU-2, status: 'done in 0.3.4'}}
        acceptance:
          ACC-1: {{status: met}}
          ACC-2: {{status: failed}}
        """)
    put(root, "config/grammar/cuts.yaml", "version: 0.9.2\nstatus: proposal\nopen_questions: ['free text one', 'free text two']\n")
    put(root, "docs/spots.md", "# Spots\n\nDate: 2026-11-20. Version 0.3.4. Status: proposal under the build freeze.\n")
    put(root, "results/spots.json", json.dumps({"version": "0.3.4"}))
    put(root, "results/other.json", json.dumps({"pack": {"version": "0.3.3"}}))
    put(root, "results/bare.json", json.dumps({"rows": 3}))
    return {"packs": {
        "spots": {"baseline": 1, "yaml": ["config/spots.yaml"], "version_from": "config/spots.yaml", "pages": ["docs/spots.md"],
                  "results": ["results/spots.json"]},
        "grammar": {"baseline": 2, "yaml": ["config/grammar/*.yaml"], "version_from": None, "pages": [], "results": []}}}


def test_other_packs_are_read_not_typed(tmp_path):
    pack = _packs(tmp_path)
    put(tmp_path, "d.md", DECISIONS)
    c = ctx_of(tmp_path, pack)
    assert felib.open_questions(c, pack["packs"]["spots"]) == {"open_with_recommended": 1, "open_other": 1, "closed": 1, "free_text": 0, "ids_open": ["Q1"]}
    assert fx.open_questions_decided(c) == (False, "still marked open with a recommended answer: spots 1")
    assert fx.open_questions_structured(c) == (False, "free-text questions without id, owner or status: grammar 2")
    assert fx.pack_versions(c)[0] is True
    assert fx.pack_results(c)[0] is True
    assert fx.accepted_versions(c, "d.md")[0] is True
    ok, detail = fx.status_lines(c, "under the build freeze")
    assert ok is False and detail.startswith("2 files")
    assert fx.rows_status(c, "config/spots.yaml", ["follow_ups"], ["not applied"]) == (False, "1 of 2 rows not done: FU-1")
    assert fx.rows_status(c, "config/spots.yaml", ["follow_ups"], ["waits"])[0] is True
    assert fx.rows_status(c, "config/spots.yaml", ["nothing"], ["x"])[0] is False
    assert fx.acceptance_failed(c, "config/spots.yaml", allowed=["ACC-2"])[0] is True
    assert fx.acceptance_failed(c, "config/spots.yaml", allowed=[]) == (False, "failed rows beyond the accepted ones: ACC-2")
    snap = felib.packs_snapshot(c)
    assert snap["spots"]["version"] == "0.3.4" and snap["grammar"]["family_versions"] == {"cuts": "0.9.2"}


def test_a_pack_that_moved_on_is_caught_everywhere(tmp_path):
    pack = _packs(tmp_path, spots_version="0.3.5")
    pack["packs"]["spots"]["results"] += ["results/other.json", "results/bare.json"]
    put(tmp_path, "d.md", DECISIONS)
    c = ctx_of(tmp_path, pack)
    ok, detail = fx.pack_versions(c)
    assert ok is False and "page 0.3.4, pack 0.3.5" in detail
    ok, detail = fx.pack_results(c)
    assert ok is False and "built from 0.3.4" in detail and "built from 0.3.3" in detail and "no version" in detail
    assert fx.accepted_versions(c, "d.md") == (False, "spots 0.3.5 (accepted 0.3.4)")


def test_lints_and_page_checks_run_the_other_pack_s_own_command(tmp_path):
    put(tmp_path, "tools/ok.py", "print('0 problems')\n")
    put(tmp_path, "tools/bad.py", "import sys\nprint('page is out of date')\nsys.exit(1)\n")
    pack = {"packs": {"a": {"baseline": 1, "lint": [["tools/ok.py", "--check"]], "page_checks": [["tools/ok.py"]]},
                      "b": {"baseline": 2, "lint": [], "page_checks": [["tools/bad.py", "--check"]]}}}
    c = ctx_of(tmp_path, pack)
    assert fx.pack_lints(c) == (True, "1 lints pass; no lint command: b")
    assert fx.pack_pages(c) == (False, "b: bad.py exit 1")


def test_waits_must_name_a_phase_after_p0(tmp_path):
    assert fx.waits_outside_p0(ctx_of(tmp_path, {"waits": [{"id": "W-1", "needed_by": "P1"}, {"id": "W-2", "needed_by": "M2"}]}))[0] is True
    assert fx.waits_outside_p0(ctx_of(tmp_path, {"waits": [{"id": "W-1", "needed_by": "P0.9"}, {"id": "W-2"}]})) == (False, "needed inside P0: W-1, W-2")


# ----- schema change sets ---------------------------------------------------------------------------------------------
def _schema(root):
    put(root, "schema/tables/games.yaml", "name: games\ncolumns:\n  game_id: {type: string}\n  score_home: {type: int}\n")
    put(root, "schema/tables/events.yaml", "table: events\ncolumns:\n  - {name: event_id, type: string}\n")
    put(root, "schema/one_changes.yaml", """
        column_additions:
          games:
            - {column: score_home, type: int}
            - {column: lead_msu, type: int}
          spot_intervals:
            - {column: spot, type: string}
        new_tables:
          spot_intervals: {columns: [{column: start_s, type: float}]}
        """)
    put(root, "schema/two_changes.yaml", """
        column_additions:
          - {table: games, column: lead_msu, type: bool}
          - {table: events, column: event_id, type: string}
          - {table: card_template, column: x, type: string}
        new_tables:
          - {table: runs, columns: [{column: run_id, type: string}]}
        """)
    return {"change_sets": [{"order": 1, "file": "schema/one_changes.yaml"}, {"order": 2, "file": "schema/two_changes.yaml"}]}


def test_change_sets_parse_conflict_and_apply(tmp_path):
    pack = _schema(tmp_path)
    c = ctx_of(tmp_path, pack)
    assert felib.table_specs(c) == {"games": {"game_id", "score_home"}, "events": {"event_id"}}
    ok, detail = fx.changesets_parse(c)
    assert ok is False and "card_template" in detail and "spot_intervals" not in detail      # declared new: fine
    assert fx.changesets_conflicts(c) == (False, "1 proposed twice with different types: games.lead_msu")
    ok, detail = fx.changesets_team_neutral(c)
    assert ok is False and "games.lead_msu" in detail
    ok, detail = fx.changeset_applied(c, "schema/one_changes.yaml")
    assert ok is False and "2 of 3 columns and 1 of 1 new tables" in detail
    assert fx.tables_declared(c, ["games", "runs", "spot_intervals"])[0] is True
    assert fx.tables_declared(c, ["games", "ball_paths"]) == (False, "1 of 2 in no schema file: ball_paths")
    assert fx.first_build(c, "schema/first_build.yaml")[0] is False
    put(tmp_path, "schema/first_build.yaml", "tables: [games, runs, video_segments]\n")
    ok, detail = fx.first_build(ctx_of(tmp_path, pack), "schema/first_build.yaml")
    assert ok is False and "video_segments" in detail
    put(tmp_path, "schema/first_build.yaml", "tables: [games, runs]\n")
    assert fx.first_build(ctx_of(tmp_path, pack), "schema/first_build.yaml")[0] is True


def test_a_clean_applied_change_set_passes(tmp_path):
    put(tmp_path, "schema/tables/games.yaml", "name: games\ncolumns:\n  game_id: {type: string}\n  lead_home: {type: int}\n")
    put(tmp_path, "schema/tables/runs.yaml", "name: runs\ncolumns:\n  run_id: {type: string}\n")
    put(tmp_path, "schema/one_changes.yaml", "column_additions:\n  games: [{column: lead_home, type: int}]\nnew_tables:\n  runs: {columns: [{column: run_id, type: string}]}\n")
    c = ctx_of(tmp_path, {"change_sets": [{"order": 1, "file": "schema/one_changes.yaml"}]})
    assert fx.changesets_parse(c)[0] and fx.changesets_conflicts(c)[0] and fx.changesets_team_neutral(c)[0]
    assert fx.changeset_applied(c, "schema/one_changes.yaml") == (True, "all 1 columns and 1 tables are in schema/tables")


# ----- requirements, with and without the private store -------------------------------------------------------------------
def test_requirement_checks_say_so_when_the_private_copy_is_absent(tmp_path):
    pack = {"private_inputs": {"live_export": "live", "keeper_log": "keeper/log.jsonl"}, "packs": {}}
    c = ctx_of(tmp_path, pack)
    assert fx.live_markers(c, "pending sign-off")[0] is None
    assert fx.requirement_ids_resolve(c)[0] is None
    assert fx.keeper_changes(c, 1, 2)[0] is None
    put(tmp_path, "config/hyp.yaml", "hypotheses:\n  - {id: H1}\n  - {id: H2}\n")
    assert fx.hypotheses(c, "config/hyp.yaml", expect_count=2)[0] is True
    assert fx.hypotheses(c, "config/hyp.yaml", expect_count=3)[0] is False


def test_requirement_checks_against_a_private_copy(tmp_path):
    repo, store = tmp_path / "repo", tmp_path / "store"
    put(store, "live/01_a.md", "| R-ID-01 | text (keeper pass, pending sign-off) |\n| R-ID-02 | text |\n")
    put(store, "live/38_hypothesis_registry.md", "H1 and H2 and H3\n")
    put(store, "keeper/log.jsonl", '{"change_id": "CH-1", "status": "applied", "doc_revision_after": 9}\n{"change_id": "CH-2", "status": "superseded"}\n{"change_id": "CH-3", "status": "proposed"}\n')
    put(repo, "config/p.yaml", "rows: [R-ID-01, R-ID-09]\n")
    put(repo, "config/hyp.yaml", "hypotheses:\n  - {id: H1}\n")
    pack = {"private_inputs": {"live_export": "live", "keeper_log": "keeper/log.jsonl"},
            "packs": {"p": {"baseline": 1, "yaml": ["config/p.yaml"], "version_from": None}}}
    c = ctx_of(repo, pack, store)
    assert fx.live_markers(c, "pending sign-off") == (False, "1 rows carry 'pending sign-off'")
    ok, detail = fx.requirement_ids_resolve(c)
    assert ok is False and "config/p.yaml (1)" in detail
    ok, detail = fx.hypotheses(c, "config/hyp.yaml", expect_count=1)
    assert ok is False and "missing H2, H3" in detail
    assert fx.keeper_changes(c, 1, 2) == (True, "1 applied and 1 superseded of 2; revision after: 9")
    assert fx.keeper_changes(c, 1, 4) == (False, "not applied: CH-3, CH-4")
    put(repo, "docs/req.md", "> Revision 9, exported today.\n\n| R-ID-01 | a |\n| R-ID-02 | b |\n")
    assert fx.requirements_export(c, "docs/req.md", min_ids=2)[0] is True
    assert fx.requirements_export(c, "docs/req.md", min_ids=3)[0] is False
    put(repo, "docs/req.md", "> Revision 9.\n\n| R-ID-01 | a |\n| R-ID-03 | see ~/MSU-private/x |\n")
    ok, detail = fx.requirements_export(ctx_of(repo, pack, store), "docs/req.md", min_ids=2, forbidden=["MSU-private"])
    assert ok is False and "holds 'MSU-private'" in detail and "1 missing, 1 extra" in detail
    put(repo, "docs/req.md", "| R-ID-01 | a |\n| R-ID-02 | b |\n")
    assert "does not name its revision" in fx.requirements_export(ctx_of(repo, pack, store), "docs/req.md", min_ids=2)[1]


# ----- the suite result file ---------------------------------------------------------------------------------------------
def test_the_suite_status_is_read_from_the_result_file(tmp_path):
    import datetime as dt
    c = ctx_of(tmp_path)
    ok, detail = fx.tests_result(c)
    assert ok is False and "--run-tests" in detail
    today = dt.date.today().isoformat()
    good = {"date": today + "T10:00Z", "scope": "tests", "exit_code": 0, "passed": 40, "failed": 0, "errors": 0, "head": "abc1234"}
    put(tmp_path, fx.TESTS_JSON, json.dumps(good))
    assert fx.tests_result(ctx_of(tmp_path))[0] is True
    for change in ({"failed": 2, "exit_code": 1}, {"errors": 2, "exit_code": 2}, {"scope": "tests/gold"},
                   {"date": (dt.date.today() - dt.timedelta(days=30)).isoformat() + "T10:00Z"}):
        put(tmp_path, fx.TESTS_JSON, json.dumps(dict(good, **change)))
        assert fx.tests_result(ctx_of(tmp_path))[0] is False, change


def test_run_tests_writes_the_result_file(tmp_path):
    put(tmp_path, "tests/test_tiny.py", "def test_ok():\n    assert True\n\n\ndef test_bad():\n    assert False\n")
    data = fx.run_tests(ctx_of(tmp_path), ["tests/test_tiny.py"], "results/freeze_exit/tests.json")
    on_disk = json.loads((tmp_path / "results/freeze_exit/tests.json").read_text())
    assert on_disk == data
    assert (data["passed"], data["failed"], data["exit_code"], data["scope"]) == (1, 1, 1, "tests/test_tiny.py")
    assert data["failed_tests"] == ["tests/test_tiny.py::test_bad"]
    assert fx.tests_result(ctx_of(tmp_path))[0] is False                 # failed, and not the whole suite


# ----- the runner ---------------------------------------------------------------------------------------------------------
def _item(**kw):
    base = {"statement": "X.", "why": "y", "owner": "session", "kind": "repo_state", "blocking": True, "effort": "none",
            "depends_on": [], "status": "open", "evidence": "e"}
    base.update(kw)
    return base


def test_runner_statuses_summary_and_exit_rule(tmp_path):
    put(tmp_path, "a.md", "hello\n")
    pack = {"private_inputs": {"live_export": "live"}, "sections": {
        "A": {"items": {
            "FX-A-01": _item(check={"type": "auto", "fn": "text", "args": {"file": "a.md", "must_contain": ["hello"]}}),
            "FX-A-02": _item(check={"type": "auto", "fn": "text", "args": {"file": "a.md", "must_contain": ["bye"]}}),
            "FX-A-03": _item(check={"type": "auto", "fn": "no_such_check", "args": {}}, blocking=False),
            "FX-A-04": _item(check={"type": "auto", "fn": "live_markers", "args": {"marker": "m"}}),
            "FX-A-05": _item(check={"type": "auto", "fn": "yaml_value", "args": {"file": "a.md", "path": "x", "nonsense": 1}}, blocking=False),
            "FX-A-06": _item(check={"type": "manual", "how": "He says yes."}, owner="aldemir", status="not_started")}}}}
    rows = {r["id"]: r for r in fx.run_checks(ctx_of(tmp_path, pack))}
    assert (rows["FX-A-01"]["result"], rows["FX-A-01"]["status"]) == ("pass", "done")
    assert (rows["FX-A-02"]["result"], rows["FX-A-02"]["status"]) == ("fail", "open")
    assert rows["FX-A-03"]["result"] == "fail" and "no check named" in rows["FX-A-03"]["detail"]
    assert (rows["FX-A-04"]["result"], rows["FX-A-04"]["status"]) == ("not_checkable", "open")
    assert rows["FX-A-05"]["result"] == "fail" and "raised" in rows["FX-A-05"]["detail"]       # a broken check does not stop the run
    assert (rows["FX-A-06"]["result"], rows["FX-A-06"]["status"]) == ("manual", "not_started")  # never guessed
    s = fx.summary(list(rows.values()))
    assert s["blocking_auto_failed"] == ["FX-A-02"]            # not_checkable is not a failure; non-blocking failures do not stop
    assert s["blocking_open_by_owner"] == {"session": 2, "aldemir": 1}
    assert s["by_section"]["A"] == {"items": 6, "done": 1, "blocking_open": 3}
    only = fx.run_checks(ctx_of(tmp_path, pack), only="FX-A-01")
    assert [r["id"] for r in only] == ["FX-A-01"]


# ----- the private store: files, hashes; run summaries (added with the page generator, 4 Dec) ----------
def test_private_files_never_guesses_and_never_prints_content(tmp_path):
    repo, store = tmp_path / "repo", tmp_path / "store"
    repo.mkdir()
    assert fx.private_files(ctx_of(repo), ["letters/a.txt"])[0] is None          # no private store on this machine
    store.mkdir()
    ok, detail = fx.private_files(ctx_of(repo, private=store), ["letters/a.txt"])
    assert ok is False and "letters/a.txt" in detail
    put(store, "letters/a.txt", "RECORD: the text was not pasted. TODO FOR THE OWNER: save it. secret-word\n")
    ok, detail = fx.private_files(ctx_of(repo, private=store), ["letters/a.txt"], must_not_contain=["TODO FOR THE OWNER"])
    assert ok is False and "placeholder" in detail and "secret-word" not in detail
    put(store, "letters/a.txt", "the message itself\n")
    assert fx.private_files(ctx_of(repo, private=store), ["letters/a.txt"], must_not_contain=["TODO FOR THE OWNER"])[0] is True


def test_private_hash_compares_the_record_with_the_private_file(tmp_path):
    import hashlib
    repo, store = tmp_path / "repo", tmp_path / "store"
    body = '{"games": ["x", "y"]}\n'
    good = hashlib.sha256(body.encode()).hexdigest()
    args = dict(private_file="lists/held.json", file="results/split.json", path="register_sha256")
    repo.mkdir()
    assert fx.private_hash(ctx_of(repo), **args)[0] is False                      # no public record at all
    put(repo, "results/split.json", json.dumps({"register_sha256": "not a hash"}))
    assert fx.private_hash(ctx_of(repo), **args)[0] is False
    put(repo, "results/split.json", json.dumps({"register_sha256": good}))
    assert fx.private_hash(ctx_of(repo), **args)[0] is None                       # recorded, but no private store here
    store.mkdir()
    assert fx.private_hash(ctx_of(repo, private=store), **args)[0] is False       # the private file is missing
    (store / "lists").mkdir()
    (store / "lists" / "held.json").write_text(body, encoding="utf-8")
    assert fx.private_hash(ctx_of(repo, private=store), **args)[0] is True
    (store / "lists" / "held.json").write_text(body + " ", encoding="utf-8")
    ok, detail = fx.private_hash(ctx_of(repo, private=store), **args)
    assert ok is False and good not in detail


def test_run_rows_needs_a_stored_row_of_a_named_source(tmp_path):
    args = dict(glob="results/markets_*/run_*.json", key="rows_by_source")
    assert fx.run_rows(ctx_of(tmp_path), **args)[0] is False
    put(tmp_path, "results/markets_2031-01-15/run_1.json", json.dumps({"rows_by_source": {}}))
    put(tmp_path, "results/markets_2031-01-15/run_2.json", "not json")
    assert fx.run_rows(ctx_of(tmp_path), **args)[0] is False
    put(tmp_path, "results/markets_2031-01-16/run_3.json", json.dumps({"rows_by_source": {"keyed": 40}}))
    assert fx.run_rows(ctx_of(tmp_path), **args)[0] is True
    ok, detail = fx.run_rows(ctx_of(tmp_path), sources=["open_a", "open_b"], **args)
    assert ok is False and "open_a" in detail
    put(tmp_path, "results/markets_2031-01-16/run_4.json", json.dumps({"rows_by_source": {"open_b": 7}}))
    ok, detail = fx.run_rows(ctx_of(tmp_path), sources=["open_a", "open_b"], **args)
    assert ok is True and "open_b 7" in detail
