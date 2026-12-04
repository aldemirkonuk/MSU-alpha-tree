"""The profile pack (config/player_profiles.yaml): loading, and the privacy check every profile passes.

A profile is refused when a key at any depth names an excluded thing (face, skin, hair, race, health, protective
equipment, tattoos, birth date), or when a stored source wording holds one of the forbidden words. The check runs
in the builder before anything is written and in the loader after anything is read.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
PACK = REPO / "config" / "player_profiles.yaml"
PRIVATE_ENV = "MSU_ALPHA_PRIVATE"

# The profile's top-level blocks; every other top-level key is refused.
TOP_LEVEL = ("identity", "listed", "body_published", "kit_per_game", "shooting_counted", "video", "meta")


class ProfilePrivacyError(ValueError):
    """A profile holds something the privacy rule excludes."""


def private_root() -> Path:
    return Path(os.environ.get(PRIVATE_ENV) or "~/MSU-Alpha-3-private").expanduser()


def profiles_dir(root=None) -> Path:
    return (Path(root) if root else private_root()) / "data" / "profiles"


@lru_cache(maxsize=4)
def _load(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_pack(path=PACK) -> dict:
    return _load(str(path))


def fields(pack=None, group=None) -> dict:
    f = (pack or load_pack())["fields"]
    return {k: v for k, v in f.items() if group is None or v["group"] == group}


def _key_tokens(key: str) -> list:
    return [t for t in re.split(r"[^a-z0-9]+", str(key).lower()) if t]


def key_is_forbidden(key, pack=None):
    """The forbidden token a key holds, or None. A single word matches the start of any token of the key (hair ->
    hairstyle, injur -> injuries, pad -> pads); words joined by an underscore match inside the key. The guard
    errs on the side of refusing: a harmless key that starts like a forbidden word has to be renamed."""
    toks = _key_tokens(key)
    joined = "_".join(toks)
    for f in (pack or load_pack())["privacy"]["forbidden_key_tokens"]:
        f = str(f).lower()
        if "_" in f:
            if f in joined:
                return f
            continue
        for t in toks:
            if t.startswith(f):
                return f
    return None


def wording_is_forbidden(text, pack=None):
    low = f" {str(text).lower()} "
    for w in (pack or load_pack())["privacy"]["forbidden_value_words"]:
        if re.search(r"(?<![a-z])" + re.escape(str(w).lower()) + r"(?![a-z])", low):
            return w
    return None


def _walk(obj, path, pack):
    if isinstance(obj, dict):
        for k, v in obj.items():
            bad = key_is_forbidden(k, pack)
            if bad:
                raise ProfilePrivacyError(f"excluded key {k!r} at {path or '/'} (token {bad!r})")
            if k == "wording" and isinstance(v, str):
                w = wording_is_forbidden(v, pack)
                if w:
                    raise ProfilePrivacyError(f"a stored wording at {path}/{k} holds the excluded word {w!r}")
            _walk(v, f"{path}/{k}", pack)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _walk(v, f"{path}[{i}]", pack)


def assert_profile_allowed(profile: dict, pack=None) -> dict:
    """Raise ProfilePrivacyError unless the profile holds only the pack's blocks and nothing excluded."""
    pack = pack or load_pack()
    if not isinstance(profile, dict):
        raise ProfilePrivacyError("a profile is a mapping")
    extra = set(profile) - set(TOP_LEVEL)
    if extra:
        raise ProfilePrivacyError(f"unknown top-level block(s) {sorted(extra)}; the pack lists {list(TOP_LEVEL)}")
    _walk(profile, "", pack)
    return profile


def video_slots(pack=None) -> dict:
    """The empty video block of a new profile: every slot of the pack, marked not measured yet."""
    out = {}
    for fid, f in fields(pack, "video_slots").items():
        out[fid.split(".", 1)[1]] = {"state": "not measured yet", "unit": f["unit"], "by_shot_type": {}}
    return out
