"""Ids and hashes (src/msu_alpha/lake/keys.py) and the loaded machine (src/msu_alpha/state/machine.py)."""
from __future__ import annotations

import math
from pathlib import Path

import pytest

from msu_alpha.lake import keys
from msu_alpha.state import machine as M

ROOT = Path(__file__).resolve().parents[2]


def test_canonical_json_is_one_byte_form():
    assert keys.canonical_json({"b": 1, "a": [1, (2, 3)], "c": "é"}) == '{"a":[1,[2,3]],"b":1,"c":"é"}'.encode("utf-8")
    assert keys.canonical_json({"x": -0.0}) == keys.canonical_json({"x": 0.0})
    for bad in ({"x": math.nan}, {"x": math.inf}, {1: "x"}, {"x": {1, 2}}):
        with pytest.raises((ValueError, TypeError)):
            keys.canonical_json(bad)


def test_ids_come_from_content_and_hold_no_position():
    a = keys.transition_id("G1", "pbp_only", "G1:cbbd:7", "T04", 0)
    assert a == keys.transition_id("G1", "pbp_only", "G1:cbbd:7", "T04", 0) and a.startswith("tr-") and len(a) == 19
    assert a != keys.transition_id("G1", "pbp_only", "G1:cbbd:7", "T04", 1)
    assert keys.transition_id("G1", "pbp_only", None, "T00", 0) == keys.det_id("tr", "G1", "pbp_only", "game", "T00", 0)
    assert keys.event_id("G1", "cbbd", 7) == "G1:cbbd:7"
    for bad in (("G1", "cbbd", None), ("G1", "cbbd", ""), ("G:1", "cbbd", 7)):
        with pytest.raises(ValueError):
            keys.event_id(*bad)
    with pytest.raises(ValueError):
        keys.det_id("zz", 1)
    with pytest.raises(ValueError):
        keys.det_id("run", 1)
    with pytest.raises(ValueError):
        keys.det_id("tr")
    assert keys.state_version("ok-0123456789abcdef") == "sv-0123456789abcdef"
    with pytest.raises(ValueError):
        keys.state_version("sv-0123")


def test_keys_equal_the_reference_library(oracle):
    import dplib as D
    parts = ("G1", "pbp_only", "G1:cbbd:7", "T04", 3)
    for prefix in ("tr", "sg", "po", "ch", "ok", "cf"):
        assert keys.det_id(prefix, *parts) == D.det_id(prefix, *parts)
    obj = {"a": [1, 2.5, None, True, "x"], "b": {"c": "é"}}
    assert keys.canonical_json(obj) == D.canonical_json(obj) and keys.content_hash(obj) == D.content_hash(obj)
    assert keys.event_id("G1", "cbbd", "42") == D.event_id("G1", "cbbd", "42")
    assert keys.row_hash({"a": 1, "row_hash": "x"}) == D.row_hash({"a": 1, "row_hash": "x"})
    refs = (("config/state_machine.yaml", None), ("config/invariants.yaml", ["constants"]))
    assert keys.config_hash(refs, ROOT) == D.config_hash(refs)
    files = ("tools/state/k09_fold.py", "src/msu_alpha/lake/keys.py")
    assert keys.code_version(files, ROOT) == D.code_version(files)
    assert keys.output_key("state_fold", "cv-1", "cf-1", [("b", "2"), ("a", "1")]) == D.output_key(
        "state_fold", "cv-1", "cf-1", [("a", "1"), ("b", "2")])
    assert keys.ID_PREFIXES == D.ID_PREFIXES and keys.ID_HEX_LEN == D.ID_HEX_LEN


def test_a_config_hash_reads_only_the_keys_a_stage_declares(tmp_path):
    (tmp_path / "config").mkdir()
    f = tmp_path / "config" / "x.yaml"
    f.write_text("a: {b: 1}\nc: 2\n", encoding="utf-8")
    h = keys.config_hash([("config/x.yaml", ["a.b"])], tmp_path)
    f.write_text("# a comment\na: {b: 1}\nc: 3\n", encoding="utf-8")
    assert keys.config_hash([("config/x.yaml", ["a.b"])], tmp_path) == h
    f.write_text("a: {b: 2}\nc: 3\n", encoding="utf-8")
    assert keys.config_hash([("config/x.yaml", ["a.b"])], tmp_path) != h


def test_the_machine_is_an_object_read_from_the_packs(machine):
    assert machine.players_on_court == 5 and machine.half_length_s == 1200 and machine.extra_period_length_s == 300
    assert machine.period_length_s(1) == machine.period_length_s(2) == 1200 and machine.period_length_s(3) == 300
    assert machine.bonus_team_foul == 7 and machine.double_bonus_team_foul == 10
    assert machine.clock_stops_after_fg_at_or_below_ds == 599
    assert machine.trip_clock_max_s == 3
    assert {"score_home", "possession_team", "lineup_away", "player_fouls"} <= machine.pbp_dims
    assert machine.spec("T04")["changes"] != "all" and machine.spec("T00")["changes"] == "all"
    assert not any(isinstance(v, M.Machine) for v in vars(M).values()), "no machine is kept in a module global"
    assert M.load_machine() is not machine and M.load_machine() == machine
    assert [r[0] for r in M.CONFIG_REFS] == ["config/state_machine.yaml", "config/invariants.yaml", "config/data_platform.yaml"]
    assert keys.config_hash(M.CONFIG_REFS, ROOT).startswith("cf-")


def test_a_pack_without_what_the_fold_reads_is_refused():
    import yaml
    sm = yaml.safe_load((ROOT / M.STATE_MACHINE_PATH).read_text(encoding="utf-8"))
    const = yaml.safe_load((ROOT / M.INVARIANTS_PATH).read_text(encoding="utf-8"))["constants"]
    assert M.build_machine(sm, dict(const)).version == str(sm["version"])
    with pytest.raises(M.MachineError):
        M.build_machine(sm, {k: v for k, v in const.items() if k != "half_length_s"})
    with pytest.raises(M.MachineError):
        M.build_machine({"dimensions": sm["dimensions"]}, dict(const))
