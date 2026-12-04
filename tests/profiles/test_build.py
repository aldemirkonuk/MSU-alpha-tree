"""The builder on made-up games: counts add up, nothing depends on row order, sources are kept, nothing private
can reach a public file."""
import json
import random

import pytest

from msu_alpha.profiles import build as B
from msu_alpha.profiles import pbp
from msu_alpha.profiles.store import load_profiles

from conftest import FOCUS, OTHER, THIRD, game_one


def by_id(profiles):
    return {p["identity"]["cbbd_player_id"]: p for p in profiles}


def test_counts_of_the_made_up_player(private_root):
    profiles, sources, cov = B.build_profiles(str(private_root), today="2031-03-02")
    p = by_id(profiles)[1]
    s = p["shooting_counted"]
    assert s["games"] == 3
    assert s["fga_fgm"] == {"attempts": 10, "makes": 7}
    assert s["free_throws"] == {"attempts": 2, "makes": 1}
    assert s["by_value"] == {"2": {"attempts": 8, "makes": 5}, "3": {"attempts": 2, "makes": 2}}
    assert s["by_l1_type"] == {"dunk": {"attempts": 1, "makes": 1}, "jump_shot": {"attempts": 5, "makes": 3},
                               "layup": {"attempts": 3, "makes": 3}, "tip": {"attempts": 1, "makes": 0}}
    d = s["by_l1_detail"]
    assert d["attempts_in_long_text_games"] == 7                 # game one (6) and the one-sided game (1)
    assert d["detail"]["pull_up"] == {"attempts": 1, "makes": 0} and d["detail"]["floating"]["makes"] == 1
    assert d["detail"]["alley_oop_dunk"]["attempts"] == 1 and d["detail"]["driving_layup"]["attempts"] == 1
    assert s["assisted"] == {"2": {"assisted": 1, "unassisted": 4}, "3": {"assisted": 2, "unassisted": 0}}
    assert s["by_zone"]["no_location"] == {"attempts": 1, "makes": 0}
    assert s["by_zone"]["restricted_area"]["attempts"] == 5
    assert s["feed_distance"]["2"]["n"] == 2 and s["feed_distance"]["3"]["n"] == 1


def test_every_breakdown_sums_to_the_attempts(private_root):
    profiles, _, cov = B.build_profiles(str(private_root), today="2031-03-02")
    for p in profiles:
        s = p["shooting_counted"]
        if not s:
            continue
        fga, fgm = s["fga_fgm"]["attempts"], s["fga_fgm"]["makes"]
        for block in ("by_value", "by_zone", "by_l1_type"):
            assert sum(v["attempts"] for v in s[block].values()) == fga
            assert sum(v["makes"] for v in s[block].values()) == fgm
        assert sum(v["assisted"] + v["unassisted"] for v in s["assisted"].values()) == fgm
        assert sum(v["attempts"] for v in s["by_l1_detail"]["detail"].values()) == s["by_l1_detail"]["attempts_in_long_text_games"]
    assert cov["held"]["shot_rows"] == 17 and cov["held"]["field_goal_attempts"] == 15 and cov["held"]["free_throws"] == 2
    assert cov["held"]["unattributed_shot_rows"] == 1 and cov["level_1"]["unmapped_descriptions"] == 0
    assert sum(v["rows"] for v in cov["level_1"]["core"].values()) == 17


def test_row_order_changes_nothing(private_root):
    a = B.build_profiles(str(private_root), today="2031-03-02")
    rng = random.Random(3)
    for f in (private_root / "data" / "licensed" / "cbbd").glob("*/plays/*.json"):
        rows = json.loads(f.read_text())
        rng.shuffle(rows)
        gid = rows[0]["gameId"] if "gameId" in rows[0] else None
        assert gid is not None
        f.write_text(json.dumps(rows))
    b = B.build_profiles(str(private_root), today="2031-03-02")
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def test_team_comes_from_the_roster_then_from_games_never_from_a_one_sided_feed(private_root):
    profiles, _, cov = B.build_profiles(str(private_root), today="2031-03-02")
    p = by_id(profiles)
    assert p[1]["identity"]["team_id"] == FOCUS and p[1]["identity"]["is_focus_team"] and p[1]["identity"]["team_from"] == "roster"
    assert p[2]["identity"]["team_id"] == OTHER and not p[2]["identity"]["is_focus_team"]
    assert p[3]["identity"]["team_id"] == THIRD
    assert p[4]["identity"]["team_id"] is None and p[4]["identity"]["team_from"] == "unknown"      # seen only in the one-sided game
    assert cov["held"]["games_with_every_shot_row_on_one_team"] == 1
    assert cov["players"]["profiles_without_a_team"] == 1
    assert p[1]["identity"]["team_row_share"] == 1.0


def test_listed_facts_keep_every_source_and_the_official_page_is_the_value_of_record(private_root):
    profiles, sources, cov = B.build_profiles(str(private_root), today="2031-03-02")
    p = by_id(profiles)
    ada, gil = p[1], p[5]
    assert ada["identity"]["player_id"] == "7000001" and ada["identity"]["jersey_number"] == "0"
    assert gil["identity"]["jersey_number"] == "00"                                   # 0 and 00 are different numbers
    assert gil["shooting_counted"] is None and gil["identity"]["is_focus_team"]      # rostered, no shot yet
    h = ada["listed"]["listed_height_cm"]
    assert h["value"] == 188.0 and h["unit"] == "cm" and h["sources_disagree"] is False
    assert [s["source_class"] for s in h["sources"]] == ["official_roster", "held_roster"]
    assert h["sources"][0]["wording"] == "6' 2''"
    assert gil["listed"]["listed_height_cm"]["sources_disagree"] is True             # 7-2 on the page, 84 in in the record: more than an inch apart
    assert ada["listed"]["class_year"]["value"] == "SO" and ada["listed"]["class_year"]["sources"][0]["redshirt"] is True
    assert ada["listed"]["listed_position"]["value"] == "G"
    w = ada["body_published"]["wingspan_cm"]
    assert w["value"] == 193.0 and w["sources"][0]["wording"] and w["sources"][0]["source_ref"].startswith("https://")
    assert ada["listed"]["shooting_hand"]["value"] == "left"
    assert p[2]["listed"] == {} and p[2]["body_published"] == {} and p[2]["identity"]["player_id"] is None
    refs = {s["source_ref"] for s in sources}
    assert "https://example.test/combine" in refs and "https://example.test/roster/2030-31" in refs
    assert cov["published_facts"]["distinct_focus_players_with"]["wingspan_cm"] == 1
    assert cov["published_facts"]["distinct_focus_players_with"]["shoe_size_stated"] == 0
    assert cov["coverage_per_field"]["other_profiles"]["listed_height_cm"] == 0


def test_a_fact_for_an_unknown_field_is_refused(private_root):
    f = private_root / "data" / "profiles" / "published_facts.json"
    doc = json.loads(f.read_text())
    doc["facts"].append(dict(doc["facts"][0], field="vertical_leap_cm"))
    f.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        B.build_profiles(str(private_root), today="2031-03-02")


def test_pull_folder_range_and_newest_pull(private_root):
    assert set(pbp.held_games(str(private_root))) == {5001, 5002, 5003}
    assert set(pbp.held_games(str(private_root), through="2031-01-31")) == {5001}
    assert set(pbp.held_games(str(private_root), since="2031-02-01")) == {5002, 5003}
    later = private_root / "data" / "licensed" / "cbbd" / "2031-03-01" / "plays"
    later.mkdir(parents=True)
    (later / "5001.json").write_text(json.dumps(game_one()[:3]))
    assert "2031-03-01" in str(pbp.held_games(str(private_root))[5001])
    assert "2031-01-01" in str(pbp.held_games(str(private_root), through="2031-02-28")[5001])
    _, _, cov = B.build_profiles(str(private_root), leave_out=[5002, 5003], through="2031-02-28", today="2031-03-02")
    assert cov["held"]["games"] == 1


def test_private_files_stay_private_and_public_counts_hold_no_name(private_root, tmp_path):
    profiles, sources, cov = B.build_profiles(str(private_root), today="2031-03-02")
    out = B.write_private(profiles, sources, str(private_root), today="2031-03-02")
    assert (out / "player_profiles.json").exists() and (out / "sources.json").exists()
    with pytest.raises(ValueError):
        B.ensure_private(B.REPO / "results" / "profiles" / "player_profiles.json")
    names = {B.norm_name(p["identity"]["full_name"]) for p in profiles}
    B.assert_counts_only(cov, names)                                  # the coverage holds counts only
    for leak in ({"x": "Ada Example"}, {"x": ["see https://example.test/a"]}, {"id": 401813756}, {"t": "player 4711255"}):
        with pytest.raises(ValueError):
            B.assert_counts_only(leak, names)
    store = load_profiles(str(private_root))
    assert len(store) == len(profiles) and store.get(1, 2031)["identity"]["full_name"] == "Ada Example"
    assert store.by_player_id("7000001", 2031) is store.get(1, 2031)
    assert len(store.focus_team(2031)) == 2
    mix = store.shot_mix(1, 2031)
    assert abs(sum(mix.values()) - 1.0) < 1e-9 and mix["jump_shot"] > mix["tip"] > 0
    unseen = store.shot_mix(999, 2031)                                # an unseen player gets the pool's mix
    assert abs(sum(unseen.values()) - 1.0) < 1e-9


def test_helpers():
    assert B.feet_inches_cm("6' 10''") == 208.3 and B.feet_inches_cm("6-4") == 193.0 and B.feet_inches_cm("x") is None
    assert B.class_code("R-So.") == ("SO", True) and B.class_code("Sr.") == ("SR", False) and B.class_code("Gr.") == ("GR", False)
    assert B.class_code("Sophomore") == ("SO", False)
    assert B.norm_name("Ada  Example Jr.") == "adaexamplejr"


def test_the_package_imports_only_the_standard_library_yaml_and_itself():
    import ast
    src = B.REPO / "src" / "msu_alpha" / "profiles"
    allowed = {"__future__", "ast", "collections", "csv", "datetime", "functools", "json", "math", "os", "pathlib", "re",
               "secrets", "yaml", "msu_alpha", ""}
    for f in sorted(src.glob("*.py")):
        text = f.read_text(encoding="utf-8")
        mods = set()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                mods |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:       # a relative import stays in the package
                mods.add((node.module or "").split(".")[0])
        assert mods <= allowed, (f.name, sorted(mods - allowed))
        assert "sys.path" not in text and "importlib" not in text and "urllib" not in text and "requests" not in text, f.name
