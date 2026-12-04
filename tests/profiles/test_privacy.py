"""The hard exclusions of config/player_profiles.yaml hold in the pack, in the builder and in the loader."""
import copy

import pytest

from msu_alpha.profiles import build as B
from msu_alpha.profiles import pack as P
from msu_alpha.profiles.store import ProfileStore

REQUIRED_EXCLUSIONS = {"face", "skin", "hair", "race_ethnicity", "health", "birth_date"}
FIELD_KEYS = {"group", "definition", "unit", "type", "grain", "source_class", "verified_by", "privacy_class", "state"}


def test_pack_names_every_hard_exclusion():
    pack = P.load_pack()
    ids = {e["id"] for e in pack["privacy"]["excluded"]}
    assert REQUIRED_EXCLUSIONS <= ids
    assert {"protective_equipment", "tattoos"} <= ids          # the identity pack's forbidden cues, kept here too
    for e in pack["privacy"]["excluded"]:
        assert e["what"] and e["basis"]


def test_every_field_is_fully_described():
    pack = P.load_pack()
    assert len(pack["fields"]) >= 30
    for fid, f in pack["fields"].items():
        assert FIELD_KEYS <= set(f), fid
        assert f["group"] in pack["groups"], fid
        assert f["privacy_class"] in pack["privacy_classes"], fid
        for sc in f["source_class"]:
            assert pack["source_classes"][sc]["accepted"] is True, (fid, sc)
    assert pack["source_classes"]["forum_or_guess"]["accepted"] is False


def test_no_field_of_the_pack_is_an_excluded_thing():
    pack = P.load_pack()
    for fid, f in pack["fields"].items():
        assert P.key_is_forbidden(fid, pack) is None, fid
        if f["privacy_class"] == "excluded":
            assert f["type"] == "closed" and f["source_class"] == []
    # the one closed field is the kit item the privacy rule shuts
    closed = [fid for fid, f in pack["fields"].items() if f["privacy_class"] == "excluded"]
    assert closed == ["arm_and_leg_coverings"]


@pytest.mark.parametrize("key", [
    "face_image", "headshot_url", "face_embedding", "skin_colour", "skin_tone", "hair_type", "hairstyle", "hair",
    "race", "ethnicity", "nationality", "health_status", "injury", "injuries", "injury_history", "medical_notes",
    "birth_date", "date_of_birth", "dob", "birthday", "tattoos", "knee_brace", "arm_sleeve", "knee_pads", "body_fat_pct",
    "hometown", "facial_hair"])
def test_excluded_keys_are_refused_at_any_depth(key):
    base = {"identity": {"cbbd_player_id": 1, "season": 2031}, "listed": {}, "body_published": {}}
    for where in ("top", "listed", "deep"):
        p = copy.deepcopy(base)
        if where == "top":
            p[key] = 1
        elif where == "listed":
            p["listed"][key] = {"value": 1}
        else:
            p["body_published"]["wingspan_cm"] = {"sources": [{key: "x"}]}
        with pytest.raises(P.ProfilePrivacyError):
            P.assert_profile_allowed(p)


@pytest.mark.parametrize("key", ["shooting_hand", "hand_length_cm", "listed_height_cm", "wingspan_cm", "headband",
                                 "shoe_colour", "release_height", "base_width", "by_zone", "restricted_area",
                                 "paint_non_ra", "trace", "embrace"])
def test_allowed_keys_pass(key):
    assert P.key_is_forbidden(key) is None


@pytest.mark.parametrize("wording", [
    "He returned from a knee injury with a 7-foot wingspan.", "Known for his long hair and a 6-11 wingspan.",
    "Born on 1 January, he wears size 16.", "After surgery he measured 6-4."])
def test_a_wording_that_mixes_in_an_excluded_fact_is_refused(wording):
    p = {"body_published": {"wingspan_cm": {"value": 213.4, "sources": [{"wording": wording}]}}}
    with pytest.raises(P.ProfilePrivacyError):
        P.assert_profile_allowed(p)
    P.assert_profile_allowed({"body_published": {"wingspan_cm": {"sources": [{"wording": "Has a 6-11 wingspan."}]}}})


def test_unknown_top_level_block_is_refused():
    with pytest.raises(P.ProfilePrivacyError):
        P.assert_profile_allowed({"identity": {}, "appearance": {}})


def test_builder_never_copies_birth_date_or_hometown_from_a_roster(private_root):
    profiles, sources, cov = B.build_profiles(str(private_root), today="2031-03-02")
    text = repr(profiles)
    assert "2010-01-01" not in text and "Nowhere" not in text and "dateOfBirth" not in text
    for p in profiles:
        P.assert_profile_allowed(p)
    assert ProfileStore(profiles)                                  # the loader runs the same check


def test_loader_refuses_a_tampered_profile(private_root):
    profiles, _, _ = B.build_profiles(str(private_root), today="2031-03-02")
    bad = copy.deepcopy(profiles)
    bad[0]["listed"]["hair_type"] = {"value": "x"}
    with pytest.raises(P.ProfilePrivacyError):
        ProfileStore(bad)


def test_video_slots_start_as_not_measured():
    slots = P.video_slots()
    assert {"release_height", "shooting_pocket", "base_width", "release_time"} <= set(slots)
    assert all(s["state"] == "not measured yet" and s["by_shot_type"] == {} for s in slots.values())
