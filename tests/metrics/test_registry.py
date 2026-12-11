"""The registry scope of slice E3 and the binding files (src/msu_alpha/metrics/registry.py)."""
from __future__ import annotations

import shutil

import pytest

from msu_alpha.lake import bindings as B
from msu_alpha.metrics import registry, stages


def test_the_scope_is_the_329_entries_computable_now_in_the_box_and_play_by_play_tiers():
    reg = registry.load()
    ids = registry.scope(reg)
    tiers = [reg.by_id[i]["data_tier"] for i in ids]
    assert len(ids) == 329 and tiers.count("box") == 308 and tiers.count("pbp") == 21
    assert all(reg.by_id[i]["computable_now"] == "yes" for i in ids) and ids == sorted(ids)


def test_every_binding_names_a_registry_entry_and_none_is_stale():
    c = registry.compiler()
    assert len(c.bindings) == 157
    assert [m for m in c.bindings if m not in c.reg.by_id] == []
    assert [m for m in c.bindings if c.stale(m)] == []
    assert sum(1 for m in c.bindings if m in registry.scope()) == 156


def test_the_70_prototype_bindings_compile_to_the_text_of_the_lakes_own_copy():
    """Slice E3 keeps them in one file per category; the lake's copy stays until slice E2 is accepted. Same text."""
    old, new = B.Compiler(), registry.compiler()
    assert len(old.bindings) == 70 and set(old.bindings) <= set(new.bindings)
    for mid in old.bindings:
        assert list(old.variants(mid)) == list(new.variants(mid))
        for base in old.bases(mid):
            for v in old.variants(mid):
                assert old.compile(mid, base, v)["binding_hash"] == new.compile(mid, base, v)["binding_hash"], mid


def test_every_text_of_every_binding_compiles_at_every_grain_it_reaches():
    c = registry.compiler()
    n = 0
    for mid in c.bindings:
        for base in c.bases(mid):
            for v in c.variants(mid):
                for grain in B.REACH[base]:
                    if grain != base and c.spec(mid, v)["regrain"] == "none":
                        with pytest.raises(B.CallError):
                            c.compile(mid, grain, v)
                        continue
                    q = c.compile(mid, grain, v)
                    assert q["sql"].startswith("WITH c AS (SELECT") and q["binding_hash"].startswith("qs-")
                    n += 1
    assert n >= 600


def test_a_binding_reads_the_view_it_names_and_only_that_one():
    c = registry.compiler()
    assert c.compile("M-DEF-120", "player_game")["view"] == "v_player_game_x"
    assert c.compile("M-COACH-044", "team_season")["view"] == "v_team_game_x"
    assert c.compile("M-DEF-025", "team_game")["view"] == "v_team_game" and c.compile("M-DEF-025", "player_game")["view"] == "v_player_game"
    x = {v["name"]: v for v in stages.views()}
    assert set(x) == {"v_team_game_x", "v_player_game_x"} and not any(v["default"] for v in x.values())
    assert set(c.cols_by_view["v_team_game"]) <= set(c.cols_by_view["v_team_game_x"])            # a superset of the grain view
    assert set(c.cols_by_view["v_player_game"]) <= set(c.cols_by_view["v_player_game_x"])


def test_a_definition_is_put_in_place_in_brackets_and_may_use_another():
    defs = {"a": "x + y", "b": "a * 2"}
    assert registry.expand("b / z", defs) == "((x + y) * 2) / z"
    assert registry.expand('m("M-DEF-120") + $a + a', defs) == 'm("M-DEF-120") + $a + (x + y)'
    with pytest.raises(B.BindingError):
        registry.expand("a", {"a": "b", "b": "a"})
    assert registry.names_read("100 * sqrt(a - b) / div0(c, $k) + 2.5") == ["a", "b", "c"]


def test_the_loader_fills_in_what_a_short_entry_leaves_out():
    e = registry.complete("M-X", {"grain_base": "team_game", "unit": "ratio", "value": "stl / q", "where": {"q": "pf + 1"}}, {})
    assert e["value"] == "stl / (pf + 1)" and e["n"] == "rows" and e["regrain"] == "ratio_of_sums" and e["scale"] == 1
    assert e["components"] == {"stl": ["sum", "stl"], "pf": ["sum", "pf"], "rows": ["count_rows", None]}
    assert e["interval"] == {"method": "none"} and e["kind"] == "derived"
    with pytest.raises(B.BindingError):
        registry.complete("M-X", {"grain_base": "team_game", "unit": "u", "value": "a", "variants": {"v": {"value": "a"}}}, {})
    with pytest.raises(B.BindingError):
        registry.complete("M-X", {"value": "a"}, {})


def test_an_id_in_two_files_and_a_key_twice_are_errors(tmp_path):
    d = tmp_path / "b"
    shutil.copytree(registry.BINDINGS_DIR, d)
    assert len(registry.load_bindings(d)) == 157
    (d / "zz.yaml").write_text("bindings:\n  M-DEF-025:\n    grain_base: team_game\n    unit: count\n    value: 'stl'\n", encoding="utf-8")
    registry._C.pop(("bindings", str(d)), None)
    with pytest.raises(B.BindingError):
        registry.load_bindings(d)


def test_stamping_writes_a_missing_formula_hash_once_and_the_release_names_the_files(tmp_path):
    d = tmp_path / "b"
    shutil.copytree(registry.BINDINGS_DIR, d)
    before = registry.release(d)
    assert registry.stamp(d) == {}                                   # every entry of the repo is stamped
    f = d / "market.yaml"
    f.write_text("\n".join(ln for ln in f.read_text(encoding="utf-8").splitlines() if "formula_sha256" not in ln) + "\n", encoding="utf-8")
    assert registry.release(d) != before
    assert registry.stamp(d) == {"market.yaml": 1} and registry.stamp(d) == {}
    assert registry.release(d) == before
    assert registry.load_bindings(d)["M-MKT-113"]["formula_sha256"] == registry.load().formula_sha256("M-MKT-113")


def test_a_changed_registry_formula_makes_the_binding_stale():
    reg = registry.load()
    c = B.Compiler({"M-DEF-025": dict(registry.load_bindings()["M-DEF-025"], formula_sha256="0" * 64)}, reg, views=stages.views())
    assert c.stale("M-DEF-025")
