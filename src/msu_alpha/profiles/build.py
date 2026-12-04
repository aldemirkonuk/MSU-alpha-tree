"""Build the private profiles and the public counts.

Inputs (all optional except the held play-by-play): the held roster records, the public registry file, the parsed
official roster pages and the hand-kept file of published facts (both in <private root>/data/profiles/).
Outputs: <private root>/data/profiles/player_profiles.json and sources.json (private), and a coverage dict with
counts only, which the command-line tool writes to results/profiles/.
"""
from __future__ import annotations

import csv
import json
import os
import re
import secrets
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import pbp
from .pack import PACK, REPO, assert_profile_allowed, load_pack, private_root, profiles_dir, video_slots
from .shooting import ShootingCounter, rim_distance_m
from .shot_types import SHOT_TYPES, load_shot_types
from .zones import court_regions, feed_to_rim_frame

FOCUS_TEAM_NAME = "Michigan State"
INCH_CM, LB_KG = 2.54, 0.45359237
POSITION = {"guard": "G", "forward": "F", "center": "C", "g": "G", "f": "F", "c": "C"}
CLASS = {"fr": "FR", "freshman": "FR", "so": "SO", "sophomore": "SO", "jr": "JR", "junior": "JR", "sr": "SR",
         "senior": "SR", "gr": "GR", "graduate": "GR"}
# What a published fact may be about, and the unit it is stored in.
FACT_FIELDS = {"wingspan_cm": "cm", "standing_reach_cm": "cm", "hand_length_cm": "cm", "hand_width_cm": "cm",
               "height_without_shoes_cm": "cm", "shoe_size_stated": "US men's size", "shooting_hand": None}
ROSTER_KEEP = ("id", "sourceId", "name", "jersey", "position", "height", "weight")   # never dateOfBirth, hometown


def norm_name(name) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def feet_inches_cm(text):
    """6' 10'' or 6-10 or 6'4.5 -> centimetres."""
    m = re.match(r"\s*(\d)\s*['′\-]\s*(\d{1,2}(?:\.\d+)?)", str(text or ""))
    return round((int(m.group(1)) * 12 + float(m.group(2))) * INCH_CM, 1) if m else None


def class_code(text):
    t = re.sub(r"[^a-z\-]", "", str(text or "").lower())
    redshirt = t.startswith("r-") or t.startswith("redshirt")
    t = t.replace("redshirt", "").replace("r-", "").strip("-")
    return (CLASS.get(t), redshirt)


def _src(source_class, ref, date, wording=None, **more):
    out = {"source_class": source_class, "source_ref": ref, "source_date": date}
    if wording is not None:
        out["wording"] = wording
    out.update(more)
    return out


def _value(value, unit, sources):
    return {"value": value, "unit": unit, "sources": sources}


# --------------------------------------------------------------------------------------------------- roster inputs
def held_rosters(root=None) -> dict:
    """{(provider athlete id, season): record} from every held roster file (NN_roster_<season>.json), reduced to
    the keys the profile may hold. Also returns the focus team id under the key 'team_id'."""
    base = (Path(root) if root else private_root()) / "data" / "licensed" / "cbbd"
    out, team_id = {}, None
    for f in sorted(base.glob("*/[0-9][0-9]_roster_*.json")) if base.is_dir() else []:
        try:
            teams = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for t in teams if isinstance(teams, list) else []:
            if t.get("team") != FOCUS_TEAM_NAME:
                continue
            team_id = t.get("teamId")
            for p in t.get("players", []):
                rec = {k: p.get(k) for k in ROSTER_KEEP}
                rec["_file"] = f"{f.parent.name}/{f.name}"
                out[(p["id"], t["season"])] = rec
    return {"players": out, "team_id": team_id}


def public_registry(path=None) -> dict:
    """{(espn id, season): row} of registry/rosters.csv (number, position, height, weight, class). No hometown."""
    path = Path(path) if path else REPO / "registry" / "rosters.csv"
    out = {}
    if not path.exists():
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[(str(r["espn_id"]), int(r["season"]))] = {k: r[k] for k in ("jersey", "position", "height_cm", "weight_kg", "class")}
    return out


def _read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# ------------------------------------------------------------------------------------------------------- the build
def count_shots(root=None, since=None, through=None, leave_out=()):
    """Read every held game once. Returns (counters by (player, season), totals)."""
    doc, regions = load_shot_types(), court_regions()
    games = pbp.held_games(root, since, through)
    counters = {}
    tot = {"games": 0, "games_by_season": Counter(), "games_by_form": Counter(), "shot_rows": 0, "fga": 0, "fta": 0,
           "fga_located": 0, "unattributed_rows": 0, "core": Counter(), "core_makes": Counter(), "detail": Counter(),
           "descriptions": Counter(), "unmapped": Counter(), "value_vs_line_disagree": 0, "zones": Counter(),
           "consistency": Counter(), "names_per_id": defaultdict(set), "one_sided_games": 0}
    leave_out = set(leave_out)
    for gid in sorted(games):
        if gid in leave_out:
            continue
        rows = pbp.load_rows(games[gid])
        tot["games"] += 1
        tot["games_by_season"][rows[0].get("season")] += 1
        forms = Counter()
        shots = list(pbp.shot_rows(rows))
        two_sided = len({r["team_id"] for r in shots}) >= 2     # a feed that puts every row on one team names no team
        tot["one_sided_games"] += int(bool(shots) and not two_sided)
        for row in shots:
            tot["shot_rows"] += 1
            key = (row["shooter_id"], row["season"])
            if row["shooter_id"] is None:
                tot["unattributed_rows"] += 1
                key = (None, row["season"])
            c = counters.setdefault(key, ShootingCounter(regions, doc)).add(row, team_vote=two_sided)
            forms[c["form"]] += 1
            if c["core"] is None:
                continue
            tot["core"][c["core"]] += 1
            tot["core_makes"][c["core"]] += int(row["made"])
            tot["descriptions"][(c["form"], row["play_type"], c["description"])] += 1
            if not c["mapped"]:
                tot["unmapped"][(c["form"], row["play_type"], c["description"])] += 1
            if c["detail"]:
                tot["detail"][c["detail"]] += 1
            if row["shooter_id"] is not None and row["shooter_name"]:
                tot["names_per_id"][row["shooter_id"]].add(norm_name(row["shooter_name"]))
            if c["core"] == "free_throw":
                tot["fta"] += 1
                continue
            tot["fga"] += 1
            p = feed_to_rim_frame(row["x"], row["y"])
            if p is None:
                tot["zones"]["no_location"] += 1
                continue
            tot["fga_located"] += 1
            tot["zones"][regions.label(*p)] += 1
            if regions.is_three(*p) != (row["value"] == 3):
                tot["value_vs_line_disagree"] += 1
            r = rim_distance_m(row["x"], row["y"])
            # how often the scorer's type and the location tell different stories (the cap on level-1 agreement)
            tot["consistency"][f"{c['core']}_located"] += 1
            if c["core"] == "jump_shot" and r <= regions.C["RA_R"]:
                tot["consistency"]["jump_shot_in_restricted_area"] += 1
            if c["core"] in ("layup", "dunk", "tip") and r > 3.0:
                tot["consistency"][f"{c['core']}_beyond_3m"] += 1
        tot["games_by_form"][forms.most_common(1)[0][0] if forms else None] += 1
    return counters, tot


def build_profiles(root=None, since=None, through=None, leave_out=(), registry_path=None, today=None):
    """All profiles as a list of dicts (the pack's shape), the sources list and the coverage counts."""
    pack = load_pack()
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    counters, tot = count_shots(root, since, through, leave_out)
    held = held_rosters(root)
    focus_team = held["team_id"]
    registry = public_registry(registry_path)
    pdir = profiles_dir(root)
    official = _read_json(pdir / "official_rosters.json", {"rosters": []})
    facts = _read_json(pdir / "published_facts.json", {"facts": []})
    official_by = {}
    for ros in official.get("rosters", []):
        for p in ros.get("players", []):
            official_by[(norm_name(p["name"]), ros["season"])] = (ros, p)
    facts_by = defaultdict(list)
    for f in facts.get("facts", []):
        facts_by[norm_name(f["player"])].append(f)

    keys = {k for k in counters if k[0] is not None}
    keys |= set(held["players"])                           # a rostered player without a shot still gets a profile
    by_name_season = {}
    profiles, sources, unrostered_focus = [], {}, []

    def note_source(s, field):
        ref = s["source_ref"]
        e = sources.setdefault(ref, {"source_class": s["source_class"], "source_ref": ref, "source_date": s.get("source_date"),
                                     "read_date": s.get("read_date", today), "fields": Counter()})
        e["fields"][field] += 1

    for pid, season in sorted(keys, key=lambda k: (k[1], k[0])):
        counter = counters.get((pid, season))
        ros = held["players"].get((pid, season))
        name = (ros or {}).get("name") or (counter.name if counter else None)
        team_id = focus_team if ros else (counter.team_id if counter else None)   # a roster record outranks the vote
        is_focus = ros is not None
        if not ros and team_id is not None and team_id == focus_team:
            unrostered_focus.append(pid)          # shot rows say the focus team, no roster record: counted, not trusted
        espn = str(ros["sourceId"]) if ros and ros.get("sourceId") else None
        identity = {
            "player_id": espn, "cbbd_player_id": pid, "full_name": name, "team_id": team_id,
            "is_focus_team": bool(is_focus), "season": season, "jersey_number": None,
            "id_status": "espn_and_cbbd" if espn else "cbbd_only",
            "team_row_share": counter.team_row_share if counter else None,
            "team_from": "roster" if ros else ("games" if team_id is not None else "unknown"),
        }
        listed, body = {}, {}
        if is_focus:
            cand = defaultdict(list)                       # field -> [(value, source)]
            if ros:
                s = lambda: _src("held_roster", ros["_file"], ros["_file"].split("/")[0])  # noqa: E731
                if ros.get("jersey") not in (None, ""):
                    cand["jersey_number"].append((str(ros["jersey"]), s()))
                if ros.get("height"):
                    cand["listed_height_cm"].append((round(ros["height"] * INCH_CM, 1), s()))
                if ros.get("weight"):
                    cand["listed_weight_kg"].append((round(ros["weight"] * LB_KG, 1), s()))
                if ros.get("position"):
                    cand["listed_position"].append((POSITION.get(str(ros["position"]).lower()), s()))
            reg = registry.get((espn, season)) if espn else None
            if reg:
                s = lambda: _src("public_registry", "registry/rosters.csv", None)  # noqa: E731
                cand["jersey_number"].append((reg["jersey"], s()))
                cand["listed_height_cm"].append((float(reg["height_cm"]), s()))
                cand["listed_weight_kg"].append((float(reg["weight_kg"]), s()))
                cand["listed_position"].append((POSITION.get(reg["position"].lower()), s()))
                cand["class_year"].append((class_code(reg["class"])[0], s()))
            off = official_by.get((norm_name(name), season))
            if off:
                o_ros, o = off
                s = lambda w: _src("official_roster", o_ros["url"], o_ros.get("page_date"), w, read_date=o_ros.get("read_date"))  # noqa: E731
                cand["jersey_number"].insert(0, (str(o["jersey"]), s(o["jersey"])))
                if feet_inches_cm(o.get("height")):
                    cand["listed_height_cm"].insert(0, (feet_inches_cm(o["height"]), s(o["height"])))
                w = re.match(r"\s*(\d{2,3})", str(o.get("weight") or ""))
                if w:
                    cand["listed_weight_kg"].insert(0, (round(int(w.group(1)) * LB_KG, 1), s(o["weight"])))
                if o.get("position"):
                    cand["listed_position"].insert(0, (POSITION.get(o["position"].lower()), s(o["position"])))
                if o.get("class"):
                    code, redshirt = class_code(o["class"])
                    cand["class_year"].insert(0, (code, dict(s(o["class"]), redshirt=redshirt)))
            tol = {"listed_height_cm": 2.6, "listed_weight_kg": 2.5}
            unit = {"listed_height_cm": "cm", "listed_weight_kg": "kg"}
            for field, items in cand.items():
                items = [(v, s) for v, s in items if v is not None]
                if not items:
                    continue
                v0 = items[0][0]                                     # value of record: official page, then held, then registry
                disagree = any((abs(v - v0) > tol[field]) if field in tol else (v != v0) for v, _ in items[1:])
                entry = _value(v0, unit.get(field), [dict(s, value=v) for v, s in items])
                entry["sources_disagree"] = bool(disagree)
                if field == "jersey_number":
                    identity["jersey_number"] = v0
                    identity["jersey_sources"] = entry["sources"]
                    identity["jersey_sources_disagree"] = bool(disagree)
                else:
                    listed[field] = entry
                for _, s in items:
                    note_source(s, field)
            for f in facts_by.get(norm_name(name), []):
                if f["field"] not in FACT_FIELDS:
                    raise ValueError(f"published fact for an unknown field {f['field']!r}")
                s = _src(f["source_class"], f["url"], f.get("source_date"), f.get("wording"), read_date=f.get("read_date"),
                         grade=f.get("grade"), note=f.get("note"))
                entry = _value(f["value"], FACT_FIELDS[f["field"]], [dict(s, value=f["value"], stated_as=f.get("stated_as"))])
                target = listed if f["field"] == "shooting_hand" else body
                if f["field"] in target:
                    target[f["field"]]["sources"] += entry["sources"]
                else:
                    target[f["field"]] = entry
                note_source(s, f["field"])
        profile = {
            "identity": identity,
            "listed": listed,
            "body_published": body,
            "kit_per_game": {"state": "not read yet", "games": {}},
            "shooting_counted": counter.as_block() if counter else None,
            "video": video_slots(pack),
            "meta": {"pack_version": pack["version"], "shot_types_version": load_shot_types()["version"], "built": today},
        }
        assert_profile_allowed(profile, pack)
        profiles.append(profile)
        by_name_season[(norm_name(name), season)] = profile

    unmatched_facts = sorted({f["player"] for f in facts.get("facts", [])
                              if not any(k[0] == norm_name(f["player"]) for k in by_name_season)})
    tot["unrostered_focus_profiles"] = len(unrostered_focus)
    coverage = coverage_counts(profiles, tot, counters, official, facts, unmatched_facts, since, through)
    src_list = [dict(v, fields=dict(v["fields"])) for v in sources.values()]
    return profiles, src_list, coverage


def _has(p, block, field):
    b = p.get(block) or {}
    v = b.get(field)
    return v is not None and v != {} and v != []


def coverage_counts(profiles, tot, counters, official, facts, unmatched_facts, since, through) -> dict:
    """Counts only: nothing here names a player, a team or a game."""
    pack, doc = load_pack(), load_shot_types()
    focus = [p for p in profiles if p["identity"]["is_focus_team"]]
    others = [p for p in profiles if not p["identity"]["is_focus_team"]]

    def cov(group, block, field):
        return sum(1 for p in group if _has(p, block, field))

    def field_cov(group):
        out = {
            "player_id": cov(group, "identity", "player_id"), "cbbd_player_id": cov(group, "identity", "cbbd_player_id"),
            "jersey_number": cov(group, "identity", "jersey_number"),
            "listed_height_cm": cov(group, "listed", "listed_height_cm"), "listed_weight_kg": cov(group, "listed", "listed_weight_kg"),
            "listed_position": cov(group, "listed", "listed_position"), "class_year": cov(group, "listed", "class_year"),
            "shooting_hand": cov(group, "listed", "shooting_hand"),
        }
        for f in ("wingspan_cm", "standing_reach_cm", "hand_length_cm", "hand_width_cm", "height_without_shoes_cm", "shoe_size_stated"):
            out[f] = cov(group, "body_published", f)
        out["shooting_counted"] = sum(1 for p in group if p["shooting_counted"])
        out["shooting_counted_with_long_text"] = sum(1 for p in group if p["shooting_counted"]
                                                     and p["shooting_counted"]["by_l1_detail"]["attempts_in_long_text_games"] > 0)
        out["kit_per_game"] = 0
        out["video_slots_measured"] = 0
        return out

    def distinct(group, field):
        seen = {}
        for p in group:
            pid = p["identity"]["cbbd_player_id"]
            block = "listed" if field == "shooting_hand" else "body_published"
            seen[pid] = seen.get(pid, False) or _has(p, block, field)
        return sum(seen.values())

    fga_bins = Counter()
    for p in profiles:
        n = p["shooting_counted"]["fga_fgm"]["attempts"] if p["shooting_counted"] else 0
        fga_bins["0" if n == 0 else "1-19" if n < 20 else "20-49" if n < 50 else "50-99" if n < 100 else "100-199" if n < 200 else "200+"] += 1
    disagreements = Counter()
    for p in focus:
        for f, e in p["listed"].items():
            if e.get("sources_disagree"):
                disagreements[f] += 1
        if p["identity"].get("jersey_sources_disagree"):
            disagreements["jersey_number"] += 1
    grades = Counter((f["field"], f.get("grade") or "ungraded") for f in facts.get("facts", []))
    desc = [{"form": k[0], "play_type": k[1], "text": k[2], "rows": v} for k, v in
            sorted(tot["descriptions"].items(), key=lambda kv: (kv[0][0] != "short", -kv[1], kv[0][2]))]
    return {
        "what": "Stream G: coverage of the player profiles and counts of the level-1 shot types. Counts only.",
        "pack": {"player_profiles": pack["version"], "shot_types": doc["version"], "named_spots": court_regions().version},
        "pull_folders": {"since": since, "through": through},
        "held": {"games": tot["games"], "games_by_season": {str(k): v for k, v in sorted(tot["games_by_season"].items(), key=str)},
                 "games_by_text_form": {str(k): v for k, v in tot["games_by_form"].items()},
                 "shot_rows": tot["shot_rows"], "field_goal_attempts": tot["fga"], "free_throws": tot["fta"],
                 "located_field_goal_attempts": tot["fga_located"],
                 "unattributed_shot_rows": tot["unattributed_rows"],
                 "games_with_every_shot_row_on_one_team": tot["one_sided_games"],
                 "provider_ids_with_two_names": sum(1 for v in tot["names_per_id"].values() if len(v) > 1),
                 "value_against_three_point_line_disagreements": tot["value_vs_line_disagree"]},
        "players": {
            "profiles": len(profiles),
            "distinct_players": len({p["identity"]["cbbd_player_id"] for p in profiles}),
            "focus_team_profiles": len(focus),
            "focus_team_distinct_players": len({p["identity"]["cbbd_player_id"] for p in focus}),
            "other_profiles": len(others),
            "by_season": {str(k): v for k, v in sorted(Counter(p["identity"]["season"] for p in profiles).items())},
            "profiles_by_field_goal_attempts": dict(fga_bins),
            "profiles_whose_shot_rows_name_two_teams": sum(1 for p in profiles if (p["identity"]["team_row_share"] or 1) < 1),
            "profiles_without_a_team": sum(1 for p in profiles if p["identity"]["team_id"] is None),
            "profiles_the_feed_puts_on_the_focus_team_without_a_roster_record": tot.get("unrostered_focus_profiles", 0),
        },
        "coverage_per_field": {"focus_team_profiles": field_cov(focus), "other_profiles": field_cov(others)},
        "published_facts": {
            "distinct_focus_players_with": {f: distinct(focus, f) for f in
                                            ("wingspan_cm", "standing_reach_cm", "height_without_shoes_cm", "hand_length_cm",
                                             "hand_width_cm", "shooting_hand", "shoe_size_stated")},
            "facts_by_field_and_grade": {f"{k[0]}|{k[1]}": v for k, v in sorted(grades.items())},
            "facts_not_matched_to_a_profile": len(unmatched_facts),
            "official_roster_pages": [{"season": r["season"], "players": len(r["players"])} for r in official.get("rosters", [])],
            "listed_fact_disagreements_between_sources": dict(disagreements),
        },
        "level_1": {
            "core": {k: {"rows": tot["core"][k], "makes": tot["core_makes"][k]} for k in doc["level_1"]["core"]["order"]},
            "detail_long_text": {k: tot["detail"][k] for k in doc["level_1"]["detail"]["order"]},
            "descriptions": desc,
            "unmapped_descriptions": sum(tot["unmapped"].values()),
            "zones": dict(sorted(tot["zones"].items())),
            "feed_self_consistency": dict(sorted(tot["consistency"].items())),
        },
    }


# ---------------------------------------------------------------------------------------------------------- writing
def _atomic(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def ensure_private(path) -> Path:
    """Refuse a path inside the public repo: profiles hold names and licensed counts per player."""
    p = Path(path).expanduser().resolve()
    repo = REPO.resolve()
    if p == repo or repo in p.parents:
        raise ValueError(f"profiles must not be written inside the public repo: {p}")
    return p


def write_private(profiles, sources, root=None, today=None) -> Path:
    out = ensure_private(profiles_dir(root))
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    body = {"pack": str(PACK.relative_to(REPO)), "shot_types": str(SHOT_TYPES.relative_to(REPO)), "built": today,
            "profiles": profiles}
    _atomic(out / "player_profiles.json", (json.dumps(body, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode())
    _atomic(out / "sources.json", (json.dumps({"built": today, "sources": sources}, indent=1, sort_keys=True,
                                               ensure_ascii=False) + "\n").encode())
    return out


def assert_counts_only(obj, names=(), _path=""):
    """A public result holds no player name, no long id and no url: raise otherwise."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert_counts_only(k, names, f"{_path}/{k}")
            assert_counts_only(v, names, f"{_path}/{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            assert_counts_only(v, names, f"{_path}[{i}]")
    elif isinstance(obj, str):
        low = norm_name(obj)
        if re.search(r"(?<!\d)\d{6,}(?!\d)", obj) or "http" in obj.lower():
            raise ValueError(f"public result holds an id or a url at {_path}")
        for n in names:
            if n and len(n) >= 6 and n in low:
                raise ValueError(f"public result holds a name at {_path}")
    elif isinstance(obj, int) and not isinstance(obj, bool) and abs(obj) >= 10 ** 7:
        raise ValueError(f"public result holds a long number at {_path}")
