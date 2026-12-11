"""Stage events_from_pbp: pbp_plays -> events. One row per play; sides from the pull's own label map (ALG-TN-2);
order_index is the canonical order inside a clock reading (ORD-03), which does not depend on the order received;
source_order_index keeps the position the source gave."""
from __future__ import annotations

import json
from collections import Counter

from msu_alpha.lake import keys
from msu_alpha.lake.paths import PASS, SOURCE
from msu_alpha.lake.st_parse import version_fold_input
from msu_alpha.state import adapter, typer

SIDES = ("home", "away")
CONFIG = [("config/state_machine.yaml", ["pbp_mapping"])]


def source_row(e: dict) -> dict:
    """An events row in the shape the fold's adapter reads. Sides are the only labels: no team name."""
    side = e["side"]
    return {"sourceId": e["source_play_id"] + (f"~{e['occurrence']}" if e["occurrence"] else ""), "period": e["period"],
            "secondsRemaining": e["seconds_remaining"], "playType": e["play_type"],
            "isHomeTeam": {"home": True, "away": False}.get(side), "team": side if side in SIDES else None,
            "homeScore": e["home_score"], "awayScore": e["away_score"], "scoringPlay": e["scoring_play"],
            "shootingPlay": e["shooting_play"], "scoreValue": e["score_value"], "playText": e["play_text"],
            "participants": [{"id": i} for i in e["participant_ids"]],
            "onFloor": [{"id": i, "team": "home"} for i in e["floor_home"]]
            + [{"id": i, "team": "away"} for i in e["floor_away"]] + [{"id": None, "team": "?"}] * e["floor_unknown"]}


def inputs(ctx):
    return [("pbp_plays", version_fold_input(ctx.rows["pbp_plays"]), ctx.src("pbp_plays")),
            ("games", keys.content_hash({"game_id": ctx.game["game_id"]}), ctx.src("games"))]


def run(ctx):
    gid = ctx.game["game_id"]
    plays = sorted(ctx.rows["pbp_plays"], key=lambda p: p["file_index"])
    raw = [json.loads(p["body"]) for p in plays]
    lmap, _ = adapter.label_map(raw)
    events = []
    for r, p in zip(raw, plays):
        floor = {"home": [], "away": []}
        unknown = 0
        for q in r.get("onFloor") or []:
            s = lmap.get(q.get("team"))
            if s in floor:
                floor[s].append(q["id"])
            else:
                unknown += 1
        si = r.get("shotInfo")
        shot = None if not si else {
            "made": si.get("made"), "range": si.get("range"), "assisted": si.get("assisted"),
            "shooter_id": (si.get("shooter") or {}).get("id"), "assisted_by_id": (si.get("assistedBy") or {}).get("id"),
            "x": (si.get("location") or {}).get("x"), "y": (si.get("location") or {}).get("y")}
        spid = p["source_play_id"] + (f"~{p['occurrence']}" if p["occurrence"] else "")
        events.append({"game_id": gid, "pass": PASS, "event_id": keys.event_id(gid, SOURCE, spid),
                       "source_play_id": p["source_play_id"], "occurrence": p["occurrence"], "period": r["period"],
                       "seconds_remaining": r["secondsRemaining"], "source_order_index": p["source_order_index"],
                       "order_index": None, "order_source": "canonical_rule", "play_type": r["playType"],
                       "side": adapter.source_side(r), "team_id": r.get("teamId"), "home_score": r.get("homeScore"),
                       "away_score": r.get("awayScore"), "scoring_play": bool(r.get("scoringPlay")),
                       "shooting_play": bool(r.get("shootingPlay")), "score_value": r.get("scoreValue"),
                       "play_text": r.get("playText"), "participant_ids": [q.get("id") for q in r.get("participants") or []],
                       "shot": shot, "floor_home": floor["home"], "floor_away": floor["away"], "floor_unknown": unknown})
    by_id = {e["event_id"]: e for e in events}
    rows, _ = adapter.adapt([source_row(e) for e in events], gid, "canonical")
    inst = Counter()
    for q in typer.reorder(rows, Counter()):
        e = by_id[q["id"]]
        k = (e["period"], e["seconds_remaining"])
        e["order_index"] = inst[k]
        inst[k] += 1
    return {"events": events}, {"n_events": len(events), "labels": len(lmap)}
