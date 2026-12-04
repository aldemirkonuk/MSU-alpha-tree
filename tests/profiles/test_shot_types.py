"""config/movement_grammar/shot_types.yaml: the list is sound, level 1 reads the feed text, and level 2 extends the
existing grammar without repeating or contradicting it."""
import re
from pathlib import Path

import pytest
import yaml

from msu_alpha.profiles import shot_types as S

ROOT = Path(__file__).resolve().parents[2]
DOC = S.load_shot_types()
GRAMMAR = ROOT / "config" / "movement_grammar"


def test_the_list_is_sound():
    assert S.validate() == []


def test_level_1_core_is_five_types_by_play_type():
    assert DOC["level_1"]["core"]["order"] == ["free_throw", "jump_shot", "layup", "dunk", "tip"]
    assert [S.core_type(p) for p in ("MadeFreeThrow", "JumpShot", "LayUpShot", "DunkShot", "TipShot")] == DOC["level_1"]["core"]["order"]
    assert S.core_type("Defensive Rebound") is None and S.core_type(None) is None


@pytest.mark.parametrize("play_type,text,core,detail,ft", [
    ("JumpShot", "Ada Example misses 25-foot three point jumper", "jump_shot", "jump_shot_plain", 25),
    ("JumpShot", "Ada Example makes 26-foot three point step back jumpshot (Bo Sample assists)", "jump_shot", "step_back", 26),
    ("JumpShot", "Ada Example makes 14-foot pullup jump shot", "jump_shot", "pull_up", 14),
    ("JumpShot", "Ada Example misses 23-foot three point pullup jump shot", "jump_shot", "pull_up", 23),
    ("JumpShot", "Ada Example makes 9-foot floating jump shot", "jump_shot", "floating", 9),
    ("JumpShot", "Ada Example makes 11-foot turnaround jump shot", "jump_shot", "turnaround", 11),
    ("JumpShot", "Ada Example misses 6-foot hook shot", "jump_shot", "hook", 6),
    ("LayUpShot", "Ada Example makes driving layup", "layup", "driving_layup", None),
    ("LayUpShot", "Ada Example misses layup", "layup", "layup_plain", None),
    ("DunkShot", "Ada Example makes 1-foot alley oop dunk (Bo Sample assists)", "dunk", "alley_oop_dunk", 1),
    ("DunkShot", "Ada Example makes dunk", "dunk", "dunk_plain", None),
    ("TipShot", "Ada Example makes 2-foot tip in layup", "tip", "tip_layup", 2),
    ("TipShot", "Ada Example makes tip in dunk", "tip", "tip_dunk", None),
    ("MadeFreeThrow", "Ada Example misses free throw 2 of 3", "free_throw", "free_throw", None),
])
def test_long_text_rows(play_type, text, core, detail, ft):
    c = S.classify_row(play_type, text)
    assert (c["core"], c["detail"], c["form"], c["distance_ft"], c["mapped"]) == (core, detail, "long", ft, True)
    assert "ada" not in c["description"] and "sample" not in c["description"]       # no name survives the parse


@pytest.mark.parametrize("play_type,text,core", [
    ("JumpShot", "Ada Example made Three Point Jumper. Assisted by Bo Sample.", "jump_shot"),
    ("JumpShot", "Ada Example missed Jumper.", "jump_shot"),
    ("LayUpShot", "Ada Example made Layup. Assisted by Bo Sample.", "layup"),
    ("DunkShot", "Ada Example missed Dunk.", "dunk"),
    ("TipShot", "Ada Example made Two Point Tip Shot.", "tip"),
    ("MadeFreeThrow", "Ada Example missed Free Throw.", "free_throw"),
])
def test_short_text_rows_have_a_core_type_and_no_detail(play_type, text, core):
    c = S.classify_row(play_type, text)
    assert (c["core"], c["detail"], c["form"], c["mapped"]) == (core, None, "short", True)
    assert "ada" not in c["description"] and "sample" not in c["description"]


def test_free_throw_trip_and_unknown_text():
    assert S.classify_row("MadeFreeThrow", "Ada Example makes free throw 1 of 2")["trip"] == (1, 2)
    c = S.classify_row("JumpShot", "Ada Example makes 12-foot sky hook from the logo")
    assert c["core"] == "jump_shot" and c["detail"] == "hook" and c["mapped"] is False     # typed, and flagged as new
    c = S.classify_row("JumpShot", "")
    assert c["core"] == "jump_shot" and c["form"] is None and c["mapped"] is False


def test_every_listed_description_is_read_as_the_list_says():
    seen = set()
    for e in DOC["level_1"]["feed_descriptions"]:
        verb = "makes" if e["form"] == "long" else "made"
        c = S.classify_row(e["play_type"], f"Ada Example {verb} {e['text']}")
        assert (c["core"], c["detail"], c["mapped"]) == (e["core"], e["detail"], True), e
        assert (e["form"], e["play_type"], e["text"]) not in seen
        seen.add((e["form"], e["play_type"], e["text"]))


def test_counts_written_in_the_list_add_up():
    l1 = DOC["level_1"]
    rows = l1["feed_descriptions"]
    assert sum(e["rows"] for e in rows) == l1["held_data"]["shot_rows"]
    for form in ("short", "long"):
        assert sum(e["rows"] for e in rows if e["form"] == form) == l1["text_forms"][form]["shot_rows"]
    for core, t in l1["core"]["types"].items():
        assert sum(e["rows"] for e in rows if e["core"] == core) == t["held_rows"], core
    for detail, n in l1["detail"]["held_rows_long_text"].items():
        assert sum(e["rows"] for e in rows if e["detail"] == detail) == n, detail
    assert l1["held_data"]["field_goal_attempts"] + l1["held_data"]["free_throws"] == l1["held_data"]["shot_rows"]
    assert l1["text_forms"]["short"]["games"] + l1["text_forms"]["long"]["games"] == l1["held_data"]["games"]


def test_level_2_has_the_asked_types_and_one_decision_order():
    ids = S.level_2_ids()
    for want in ("catch_and_shoot", "pull_up", "step_back", "fadeaway", "turnaround", "floater_runner", "finger_roll",
                 "reverse_layup", "putback", "alley_oop", "hook", "layup", "dunk", "tip_in", "free_throw", "unknown"):
        assert want in ids
    foot = DOC["level_2"]["footwork"]["values"]
    assert "euro_step" in foot and "hop" in foot and "step_through" in foot
    assert DOC["level_2"]["hand"]["values"] == ["left", "right", "both", "unknown"]
    hook = next(t for t in DOC["level_2"]["types"] if t["id"] == "hook")
    assert set(hook["variants"]) == {"jump_hook", "running_hook", "post_hook"}
    order = DOC["level_2"]["decision_order"]
    assert order[0] == "free_throw" and order[-1] == "unknown" and len(order) == len(set(order)) == len(ids)
    # the more specific test comes first: a step-back is also off the dribble, a putback dunk is also a dunk
    assert order.index("step_back") < order.index("pull_up") < order.index("catch_and_shoot")
    assert order.index("alley_oop") < order.index("putback") < order.index("dunk") < order.index("layup")


def test_each_level_2_type_can_be_checked_by_a_camera():
    moments = set(DOC["moments"])
    for t in DOC["level_2"]["types"]:
        if t["id"] == "unknown":
            continue
        assert t["differs_from"], t["id"]                      # at least one nearest neighbour, with the difference
        assert t["needs"]["video"] in DOC["video_classes"], t["id"]
        assert t["fingerprint_features"], t["id"]
        words = set(re.findall(r"[a-z_]+", t["definition"].lower().replace("take-off", "takeoff").replace("set point", "set_point").replace("rim frame", "rim_frame")))
        assert words & (moments | {"catch", "rebound", "state"}), f"{t['id']}: the definition names no moment"


def test_existing_grammar_items_are_named_not_redefined():
    ba = {it["id"]: it for it in yaml.safe_load((GRAMMAR / "ball_actions.yaml").read_text())["items"]}
    for item in DOC["extends"]["ball_actions_items"]:
        assert item in ba, item
    for t in DOC["level_2"]["types"]:
        if "owner_item" in t:
            fam, item = t["owner_item"].split(".")
            assert fam == "ball_actions" and item in ba and t["id"] == item
    # the numbers the three older shot items own are not restated with another value
    shared = DOC["level_2"]["shared_params"]
    assert shared["jump_shot_min_r_m"]["value"] == ba["catch_and_shoot"]["params"]["min_r_m"]["value"] == ba["pull_up"]["params"]["min_r_m"]["value"]
    for t in ("catch_and_shoot", "held_jumper"):
        text = next(x for x in DOC["level_2"]["types"] if x["id"] == t)["definition"]
        assert "2.0 s" in text and ba["catch_and_shoot"]["params"]["max_touch_s"]["value"] == 2.0


def test_same_as_numbers_equal_the_vocabulary():
    vocab = yaml.safe_load((ROOT / "config" / "vocab" / "actions_extra.yaml").read_text())

    def dig(path):
        o = vocab
        for seg in path.split("."):
            o = o[seg]
        return o

    n = 0
    for name, p in DOC["level_2"]["shared_params"].items():
        ref = p.get("same_as", "")
        if not ref.startswith("config/vocab/actions_extra.yaml#"):
            continue
        path, _, quoted = ref.split("#", 1)[1].partition(": ")
        text = dig(path)
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", quoted)]
        assert nums, name
        for v in nums:
            assert re.search(rf"(?<![\d.]){re.escape(str(v).rstrip('0').rstrip('.'))}(?:0*)(?![\d])", text), (name, v, text)
        vals = p["value"] if isinstance(p["value"], list) else [p["value"]]
        assert [float(v) for v in vals] == nums, name
        n += 1
    assert n >= 6
    for t in DOC["level_2"]["types"]:                           # a type that says same_as points at a real entry
        if "same_as" in t:
            assert isinstance(dig(t["same_as"].split("#", 1)[1]), str), t["id"]
    for fid, f in DOC["level_2"]["footwork"]["values"].items():
        for ref in (f.get("vocab") or "").replace(" and ", "; finish_subtypes.values.").split("; "):
            if ref:
                assert dig(ref) is not None, (fid, ref)


def test_proposed_kinds_do_not_collide_with_the_ownership_table():
    own = yaml.safe_load((GRAMMAR / "ownership.yaml").read_text())
    kinds = set(own["kinds"])
    proposed = [re.match(r"(\w+):", k).group(1) for k in DOC["ownership_entries"]["kinds"]]
    assert proposed == ["shot_type", "footwork", "shot_hand"]
    for k in proposed:  # registered in ownership.yaml 0.1.4, each to the ball_actions item of the same name
        assert own["kinds"][k] == {"owner": "ball_actions", "item": k}, k
    assert own["concepts"]["shot_family"]["owner"] == "ball_actions.shot_type"
    # no type or footwork id reuses a kind another family owns (the three older shot kinds are ball_actions' own)
    mine = set(S.level_2_ids()) | set(DOC["level_2"]["footwork"]["values"])
    clash = {k for k in mine & kinds if own["kinds"][k]["owner"] != "ball_actions"}
    assert clash == set(), clash
    assert (mine & kinds) == {"catch_and_shoot", "pull_up", "held_jumper"}


def test_public_taxonomies_are_cited_and_targets_follow_the_tiers():
    tax = DOC["public_taxonomies"]
    assert sum(1 for v in tax.values() if isinstance(v, dict) and str(v.get("url", "")).startswith("https://")) >= 3
    assert len(DOC["training_plan"]) == 10
    assert DOC["targets"]["level_1"]["target"] == 0.99 and DOC["targets"]["level_2"]["target"] == 0.95
