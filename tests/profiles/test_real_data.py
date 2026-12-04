"""Checks on the held play-by-play and the private profiles. Skipped on a machine without the private folder.

They recount everything from the held files (about 15 s) and hold the public numbers, the numbers written in the
shot-type list and the private profiles to that recount. Nothing private is printed on failure beyond counts.
"""
import json
from collections import Counter
from pathlib import Path

import pytest

from msu_alpha.profiles import build as B
from msu_alpha.profiles import pack as P
from msu_alpha.profiles import shot_types as S
from msu_alpha.profiles.store import load_profiles

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "profiles"
HELD = P.private_root() / "data" / "licensed" / "cbbd"

pytestmark = pytest.mark.skipif(not (HELD.is_dir() and (RESULTS / "coverage.json").exists()),
                                reason="private play-by-play not on this machine")


@pytest.fixture(scope="module")
def public():
    return (json.loads((RESULTS / "coverage.json").read_text()), json.loads((RESULTS / "shot_type_counts.json").read_text()))


@pytest.fixture(scope="module")
def built(public):
    rng = public[0]["pull_folders"]
    return B.build_profiles(since=rng["since"], through=rng["through"])


def test_public_counts_are_reproduced_from_the_held_files(built, public):
    profiles, sources, cov = built
    cov = json.loads(json.dumps(cov))                 # tuples and counters as the file has them
    level1 = cov.pop("level_1")
    coverage, counts = public
    for k in ("held", "players", "coverage_per_field", "published_facts", "pack"):
        assert cov[k] == coverage[k], k
    for k in ("core", "detail_long_text", "descriptions", "zones", "feed_self_consistency", "unmapped_descriptions"):
        assert level1[k] == counts[k], k


def test_numbers_written_in_the_shot_type_list_equal_the_recount(built):
    _, _, cov = built
    doc = S.load_shot_types()
    l1, held = doc["level_1"], cov["held"]
    hd = l1["held_data"]
    assert (hd["games"], hd["shot_rows"], hd["field_goal_attempts"], hd["located_field_goal_attempts"], hd["free_throws"]) == (
        held["games"], held["shot_rows"], held["field_goal_attempts"], held["located_field_goal_attempts"], held["free_throws"])
    assert (hd["long_text_games"], hd["short_text_games"]) == (held["games_by_text_form"]["long"], held["games_by_text_form"]["short"])
    for core, t in l1["core"]["types"].items():
        assert t["held_rows"] == cov["level_1"]["core"][core]["rows"], core
    assert l1["detail"]["held_rows_long_text"] == cov["level_1"]["detail_long_text"]
    listed = Counter({(e["form"], e["play_type"], e["text"]): e["rows"] for e in l1["feed_descriptions"]})
    found = Counter({(e["form"], e["play_type"], e["text"]): e["rows"] for e in cov["level_1"]["descriptions"]})
    assert listed == found
    assert cov["level_1"]["unmapped_descriptions"] == 0            # every held shot row has a type from the list
    for t in doc["level_2"]["types"]:                              # weak-label counts follow from the detail counts
        w = t["feed_weak_label"]
        det = [w["detail"]] if isinstance(w.get("detail"), str) else (w.get("detail") or [])
        if not det or t["id"] in ("dunk", "layup", "tip_in", "putback", "free_throw"):
            continue                                               # these count the short text form too
        assert w["held_rows"] == sum(cov["level_1"]["detail_long_text"][d] for d in det), t["id"]


def test_every_profile_passes_the_privacy_check_and_adds_up(built):
    profiles, _, cov = built
    assert len(profiles) == cov["players"]["profiles"] > 3000
    fga = fta = 0
    for p in profiles:
        P.assert_profile_allowed(p)
        s = p["shooting_counted"]
        if not s:
            continue
        n = s["fga_fgm"]["attempts"]
        fga += n
        fta += s["free_throws"]["attempts"]
        for block in ("by_value", "by_zone", "by_l1_type"):
            assert sum(v["attempts"] for v in s[block].values()) == n
    held = cov["held"]
    # every attributed row is in exactly one profile
    assert fga + fta == held["shot_rows"] - held["unattributed_shot_rows"]


def test_focus_team_counts_equal_the_official_player_box(built):
    boxes = sorted(HELD.glob("*/[0-9][0-9]_games_players.json"))
    if not boxes:
        pytest.skip("no player box held")
    profiles, _, _ = built
    by = {(p["identity"]["cbbd_player_id"], p["identity"]["season"]): p for p in profiles}
    games = json.loads(boxes[-1].read_text())
    agg, season = {}, None
    for g in games:
        season = g["season"]
        for b in g["players"]:
            a = agg.setdefault(b["athleteId"], Counter())
            a["fga"] += b["fieldGoals"]["attempted"] or 0
            a["fgm"] += b["fieldGoals"]["made"] or 0
            a["tpa"] += b["threePointFieldGoals"]["attempted"] or 0
            a["tpm"] += b["threePointFieldGoals"]["made"] or 0
            a["fta"] += b["freeThrows"]["attempted"] or 0
            a["ftm"] += b["freeThrows"]["made"] or 0
    assert len(agg) >= 10
    wrong = 0
    for pid, a in agg.items():
        s = (by.get((pid, season)) or {}).get("shooting_counted")
        if not s:
            wrong += int(a["fga"] + a["fta"] > 0)
            continue
        three = s["by_value"].get("3", {"attempts": 0, "makes": 0})
        mine = Counter(fga=s["fga_fgm"]["attempts"], fgm=s["fga_fgm"]["makes"], tpa=three["attempts"], tpm=three["makes"],
                       fta=s["free_throws"]["attempts"], ftm=s["free_throws"]["makes"])
        wrong += int(+mine != +a)
    assert wrong == 0, f"{wrong} of {len(agg)} players differ from the official box"


def test_focus_roster_agrees_with_the_official_pages(built):
    profiles, _, cov = built
    official = P.profiles_dir() / "official_rosters.json"
    if not official.exists():
        pytest.skip("official roster pages not parsed on this machine")
    pages = {r["season"]: {B.norm_name(p["name"]) for p in r["players"]} for r in json.loads(official.read_text())["rosters"]}
    for season, names in pages.items():
        mine = {B.norm_name(p["identity"]["full_name"]) for p in profiles
                if p["identity"]["is_focus_team"] and p["identity"]["season"] == season}
        assert mine == names, f"season {season}: {len(mine ^ names)} names differ"
    f = cov["coverage_per_field"]["focus_team_profiles"]
    n = cov["players"]["focus_team_profiles"]
    assert f["jersey_number"] == f["listed_height_cm"] == f["listed_weight_kg"] == f["listed_position"] == f["class_year"] == n
    assert cov["players"]["profiles_the_feed_puts_on_the_focus_team_without_a_roster_record"] == 0


def test_public_files_hold_no_name_and_the_private_store_loads(built, public):
    profiles, _, _ = built
    names = {B.norm_name(p["identity"]["full_name"]) for p in profiles if p["identity"]["full_name"]}
    for obj in public:
        B.assert_counts_only(obj, names)
    stream_g = ROOT / "docs" / "build" / "STREAM_G.md"
    texts = [(ROOT / "config" / "player_profiles.yaml").read_text(), (ROOT / "config" / "movement_grammar" / "shot_types.yaml").read_text()]
    texts += [stream_g.read_text()] if stream_g.exists() else []
    focus = {B.norm_name(p["identity"]["full_name"]) for p in profiles if p["identity"]["is_focus_team"]}
    for text in texts:
        low = B.norm_name(text)
        assert not [n for n in focus if n in low]
    path = P.profiles_dir() / "player_profiles.json"
    if path.exists():
        assert len(load_profiles()) == len(profiles)
