"""Stage box_from_pbp: events, lineup stints and possessions -> team_game_pbp (two rows) and player_game_pbp
(one row per player seen). Lineage class rule: a row carries its grain keys; its inputs are the rows the counting
rule selects, per output column."""
from __future__ import annotations

from collections import Counter, defaultdict

from msu_alpha.lake import keys
from msu_alpha.lake.parquet import STATS
from msu_alpha.lake.paths import PASS
from msu_alpha.lake.st_stints import CONFIG, period_len_ds, period_lengths_ds  # noqa: F401  (CONFIG is declared)

SIDES = ("home", "away")
FG_TYPES = ("JumpShot", "LayUpShot", "DunkShot", "TipShot", "HookShot")
FOULS = ("PersonalFoul", "Technical Foul")
EVENT_COLS = ("event_id", "period", "play_type", "side", "scoring_play", "score_value", "participant_ids", "shot",
              "home_score", "away_score")
STINT_COLS = ("stint_key", "side", "lineup", "duration_ds")
POSS_COLS = ("possession_key", "side")
GAME_COLS = ("game_id", "home_team_id", "away_team_id")


def box_credits(e: dict) -> list:
    """The box-score credits of one event: [(stat, amount, player id or None)]. A field-goal try is an attempt
    whatever its result; a three is a try of value 3; a made shot gives its value in points and an assist to the
    passer the row names; a free-throw row is an attempt and, when it scores, a make; offensive and defensive
    rebound rows count, a dead-ball rebound row does not; personal and technical foul rows both count as fouls; a
    turnover row without a player is a team turnover and still a turnover."""
    pt, shot = e["play_type"], e["shot"] or {}
    first = e["participant_ids"][0] if e["participant_ids"] else None
    out = []
    if pt in FG_TYPES or pt == "MadeFreeThrow":
        shooter = shot.get("shooter_id") if shot.get("shooter_id") is not None else first
        made, value = bool(e["scoring_play"]), e["score_value"] or 0
        if pt == "MadeFreeThrow":
            out.append(("fta", 1, shooter))
            if made:
                out += [("ftm", 1, shooter), ("points", value, shooter)]
        else:
            three = shot.get("range") == "three_pointer" if shot.get("range") else value == 3
            out.append(("fga", 1, shooter))
            if three:
                out.append(("fg3a", 1, shooter))
            if made:
                out += [("fgm", 1, shooter), ("points", value, shooter)]
                if three:
                    out.append(("fg3m", 1, shooter))
                if shot.get("assisted") and shot.get("assisted_by_id") is not None:
                    out.append(("ast", 1, shot["assisted_by_id"]))
    elif pt == "Offensive Rebound":
        out.append(("oreb", 1, first))
    elif pt == "Defensive Rebound":
        out.append(("dreb", 1, first))
    elif pt == "Steal":
        out.append(("stl", 1, first))
    elif pt == "Block Shot":
        out.append(("blk", 1, first))
    elif pt in FOULS:
        out.append(("pf", 1, first))
    elif pt == "Lost Ball Turnover":
        out.append(("tov", 1, first))
        if first is None:
            out.append(("team_tov", 1, None))
    return out


def inputs(ctx):
    g = ctx.game
    return [("events", keys.slice_hash(ctx.rows["events"], EVENT_COLS, ["event_id"]), ctx.src("events")),
            ("lineup_stints", keys.slice_hash(ctx.rows["lineup_stints"], STINT_COLS, ["stint_key"]), ctx.src("lineup_stints")),
            ("possessions", keys.slice_hash(ctx.rows["possessions"], POSS_COLS, ["possession_key"]), ctx.src("possessions")),
            ("games", keys.content_hash({k: g[k] for k in GAME_COLS}), ctx.src("games"))]


def run(ctx):
    g, gid = ctx.game, ctx.game["game_id"]
    lengths = period_lengths_ds(ctx.repo)
    team = {s: dict.fromkeys(STATS + ("team_tov",), 0) for s in SIDES}
    by_period = {s: Counter() for s in SIDES}
    lead = {s: 0 for s in SIDES}
    players = defaultdict(lambda: dict.fromkeys(STATS, 0))
    max_period = 1
    for e in ctx.rows["events"]:
        max_period = max(max_period, e["period"])
        if e["home_score"] is not None and e["away_score"] is not None:
            lead["home"] = max(lead["home"], e["home_score"] - e["away_score"])
            lead["away"] = max(lead["away"], e["away_score"] - e["home_score"])
        side = e["side"]
        if side not in SIDES:
            continue
        for stat, amount, player in box_credits(e):
            team[side][stat] += amount
            if player is not None and stat != "team_tov":
                players[(side, player)][stat] += amount
            if stat == "points":
                by_period[side][e["period"]] += amount
    seconds = defaultdict(int)
    for s in ctx.rows["lineup_stints"]:
        for p in (q for q in s["lineup"].split("|") if q):
            seconds[(s["side"], p)] += s["duration_ds"] // 10
    known = {(side, str(p)): p for side, p in players}
    for side, p in seconds:
        known.setdefault((side, p), int(p) if p.lstrip("-").isdigit() else p)
    n_poss = Counter(p["side"] for p in ctx.rows["possessions"])
    game_seconds = sum(period_len_ds(p, lengths) for p in range(1, max_period + 1)) // 10
    teams, plrs = [], []
    for side in SIDES:
        tid = g[f"{side}_team_id"]
        teams.append({"row_id": keys.det_id("tg", gid, PASS, tid), "game_id": gid, "pass": PASS, "team_id": tid,
                      "side": side, **{k: team[side][k] for k in STATS},
                      "points_by_period": [by_period[side][p] for p in range(1, max_period + 1)],
                      "team_tov": team[side]["team_tov"], "possessions": n_poss[side], "largest_lead": lead[side],
                      "game_seconds": game_seconds})
    for (side, ps), p in sorted(known.items(), key=lambda kv: kv[0]):
        tid = g[f"{side}_team_id"]
        plrs.append({"row_id": keys.det_id("pg", gid, PASS, tid, p), "game_id": gid, "pass": PASS, "team_id": tid,
                     "player_id": p, "side": side, "seconds_played": seconds.get((side, ps), 0),
                     **players.get((side, p), dict.fromkeys(STATS, 0))})
    return {"team_game_pbp": teams, "player_game_pbp": plrs}, {"team_rows": len(teams), "player_rows": len(plrs)}
