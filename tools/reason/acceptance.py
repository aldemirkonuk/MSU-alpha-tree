"""Acceptance numbers of the game reasoning engine (stream F), with games as the sampling unit.

Usage (python of ~/MSU-Alpha-3-private/venv-product, from the repo root):
  OMP_NUM_THREADS=1 PYTHONPATH=src python tools/reason/acceptance.py --sets development        # while building
  OMP_NUM_THREADS=1 PYTHONPATH=src python tools/reason/acceptance.py --sets development held_out --write

What it reads, all private and read-only: every held game (play rows, game record, box scores) and the register
of the split by game. What it writes: one line per game in <private root>/work/stream_f/acceptance/games.jsonl
(a game already scored by the same code is not scored again), and with --write the public
results/reason/acceptance.json: aggregates per set, no game id, no game code, no name, no row.

Held-out games are read to score, never to choose: nothing in src/msu_alpha/reason/ was written or tuned with a
held-out game open. The run record says `holdout_touched`.

The sets. `development` is the development set of the register plus every held game the register does not hold
yet (counted apart as `unassigned`); `held_out` is the held-out set of the register. A game the gate fails is in
neither and gets no engine output.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy import stats

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from msu_alpha.reason import CERTAIN, FOLD_USED, GateFailed, Packs, Params, load_game  # noqa: E402
from msu_alpha.reason import loader  # noqa: E402

SEED = 20261203
BOOT = 10000
PUBLIC = REPO / "results" / "reason" / "acceptance.json"
TARGET = 0.99                                    # the "must be right" tier of docs/build/MISSION.md
PLAYER_STATS = ("points", "fouls", "rebounds", "turnovers", "assists", "steals", "blocks", "fgm", "fga", "fg3m",
                "fg3a", "ftm", "fta", "oreb", "dreb")
TEAM_STATS = ("points", "fouls", "rebounds", "turnovers", "oreb", "dreb", "fgm", "fga", "fg3a", "fta", "steals",
              "blocks", "assists")
CORE_STATS = ("points", "fouls", "rebounds", "turnovers")
_STATE = {}


SCORE_VERSION = "1"                              # raise when score_game changes what it writes per game


def code_version() -> str:
    """The engine's code and the per-game scoring: a game scored by the same version is not scored again."""
    h = hashlib.sha256(SCORE_VERSION.encode())
    for f in sorted((REPO / "src" / "msu_alpha" / "reason").glob("*.py")):
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


# ------------------------------------------------------------------------------------------- one game
def _box_player(pl: dict) -> dict:
    return {"points": pl["points"], "fouls": pl["fouls"], "rebounds": pl["rebounds"]["total"],
            "oreb": pl["rebounds"]["offensive"], "dreb": pl["rebounds"]["defensive"], "turnovers": pl["turnovers"],
            "assists": pl["assists"], "steals": pl["steals"], "blocks": pl["blocks"],
            "fgm": pl["fieldGoals"]["made"], "fga": pl["fieldGoals"]["attempted"],
            "fg3m": pl["threePointFieldGoals"]["made"], "fg3a": pl["threePointFieldGoals"]["attempted"],
            "ftm": pl["freeThrows"]["made"], "fta": pl["freeThrows"]["attempted"]}


def _engine_player(c: dict) -> dict:
    return {"points": c["points"], "fouls": c["pf"] + c["tf"], "rebounds": c["reb"], "oreb": c["oreb"],
            "dreb": c["dreb"], "turnovers": c["tov"], "assists": c["ast"], "steals": c["stl"], "blocks": c["blk"],
            "fgm": c["fgm"], "fga": c["fga"], "fg3m": c["fg3m"], "fg3a": c["fg3a"], "ftm": c["ftm"], "fta": c["fta"]}


def _box_team(st: dict) -> dict:
    return {"points": st["points"]["total"], "fouls": st["fouls"]["total"], "rebounds": st["rebounds"]["total"],
            "oreb": st["rebounds"]["offensive"], "dreb": st["rebounds"]["defensive"],
            "turnovers": st["turnovers"]["total"], "fgm": st["fieldGoals"]["made"],
            "fga": st["fieldGoals"]["attempted"], "fg3a": st["threePointFieldGoals"]["attempted"],
            "fta": st["freeThrows"]["attempted"], "steals": st["steals"], "blocks": st["blocks"],
            "assists": st["assists"]}


def score_game(game, packs, params) -> dict:
    """Aggregates of one game: no id, no name, no row."""
    out = {"code": game.code, "register_set": game.split_set, "set": game.counts_as,
           "has_player_box": any(b.get("players") for b in game.player_box), "has_team_box": bool(game.team_box)}
    try:
        e = load_game(game, packs, params)
    except GateFailed as x:
        out.update(passed=False, pbp_status=x.status, lineup_status=x.lineup_status)
        return out
    out.update(passed=True, pbp_status=e.gate["pbp_status"], lineup_status=e.gate["lineup_status"])
    s = e.summary()
    tol = e.tolerance_s
    total = s["game_clock_s"]
    core = 0.0                                    # clock farther than the tolerance from a stop with a substitution
    for w in e.windows:
        if e._ten_status(w.index) != CERTAIN:
            continue
        cut = sum(tol for k in (w.index, w.index + 1)
                  if any(e.rows[i]["ptype"] == "Substitution" for i in e.stops[k].rows))
        core += max(0.0, w.length_s - cut)
    reasons = defaultdict(float)
    for side in ("home", "away"):
        for lu, w in zip(e.lineup[side], e.windows):
            for r in lu.reasons:
                reasons["".join(ch for ch in r if not ch.isdigit())] += w.length_s
    cert = [s["on_court_share"][x][CERTAIN] for x in ("home", "away")]
    out.update(clock_s=total, windows=s["windows"], stops=s["stops"],
               stops_without_logged_whistle=s["stops_without_logged_whistle"],
               certain_share=sum(cert) / 2, candidates_share=sum(s["on_court_share"][x]["candidates"] for x in ("home", "away")) / 2,
               unknown_share=sum(s["on_court_share"][x]["unknown"] for x in ("home", "away")) / 2,
               ten_known_share=s["same_ten_known_share"], ten_core_share=core / total,
               known_lengths=[int(x) for x in s["known_window_lengths_s"]],
               has_break=any(v for v in s["lineup_break_windows"].values()),
               sides_with_break=sum(1 for v in s["lineup_break_windows"].values() if v),
               break_seconds_by_reason=dict(reasons), jitter_acts_dropped=s["jitter_acts_dropped"],
               anchors=s["anchors"], anchors_by_kind=s["anchors_by_kind"], anchors_with_place=s["anchors_with_place"],
               anchors_with_feed_location=s["anchors_with_feed_location"],
               anchors_by_strength=dict(Counter(a.strength for a in e.all_anchors)))
    # score at every event against the running values of the rows
    rows_eq, readings = 0, {}
    for i, r in enumerate(e.rows):
        st = e.state(event=i).values
        mine, theirs = (st["score_home"], st["score_away"]), (int(r["home_score"] or 0), int(r["away_score"] or 0))
        rows_eq += mine == theirs
        k = (r["period"], r["clock_s"])
        best = readings.get(k, ((0, 0), None))[0]
        readings[k] = (max(best, theirs, key=sum), mine)
    out.update(rows=len(e.rows), rows_score_equal=rows_eq, readings=len(readings),
               readings_score_equal=sum(1 for a, b in readings.values() if a == b))
    # the box: minutes and counts per player
    tally = e.tally()
    boxes = []
    for b in game.player_box:
        if not b.get("players"):
            continue
        side = e.side_of(b["teamId"])
        sec = e.seconds_on_court(side)
        open_s = sec[None][1]
        all_certain = all(lu.certain for lu in e.lineup[side])
        ids = {str(pl["athleteId"]) for pl in b["players"]}
        rows = [(str(pl["athleteId"]), float(pl["minutes"] or 0), pl) for pl in b["players"]]
        rows += [(p, 0.0, None) for p, v in sec.items() if p is not None and p not in ids and v[0] > 0]
        n = w05 = w1 = w15 = cons = over = 0
        worst = 0.0
        counts = {k: [0, 0] for k in PLAYER_STATS}
        for pid, minutes, pl in rows:
            lo, maybe = sec.get(pid, (0.0, 0.0))
            hi = lo + maybe + open_s
            n += 1
            if all_certain:
                d = abs(lo / 60 - minutes)
                w05 += d <= 0.5
                w1 += d < 1.0
                w15 += d <= 1.5
                worst = max(worst, d)
            cons += lo / 60 - 1.0 < minutes < hi / 60 + 1.0
            over += lo / 60 - minutes >= 1.0
            if pl is not None:
                mine = _engine_player(tally["players"].get((side, pid)) or defaultdict(int))
                for k, v in _box_player(pl).items():
                    counts[k][1] += 1
                    counts[k][0] += mine[k] == (v or 0)
        first = e.lineup[side][0]
        starters = {str(pl["athleteId"]) for pl in b["players"] if pl.get("starter")}
        boxes.append({"players": n, "all_certain": all_certain, "within_05": w05, "within_1": w1, "within_15": w15,
                      "consistent": cons, "certain_over": over, "worst_min": round(worst, 3), "counts": counts,
                      "starters_equal": (set(first.players) == starters) if first.certain and len(starters) == 5 else None})
    out["boxes"] = boxes
    team = {k: [0, 0] for k in TEAM_STATS}
    for b in game.team_box[:1]:
        side = e.side_of(b["teamId"])
        for sd, st in ((side, b["teamStats"]), ("away" if side == "home" else "home", b["opponentStats"])):
            c = dict(tally["teams"][sd])
            mine = _engine_player(c)
            for k, v in _box_team(st).items():
                team[k][1] += 1
                team[k][0] += mine[k] == (v or 0)
    out["team_box"] = team
    return out


def _init():
    _STATE["packs"], _STATE["params"] = Packs.load(), Params.load()
    _STATE["games"] = {g.code: g for g in loader.discover()}


def _work(code):
    try:
        return score_game(_STATE["games"][code], _STATE["packs"], _STATE["params"])
    except Exception as x:                        # a crash is a result too: it is counted, never hidden
        g = _STATE["games"][code]
        return {"code": code, "register_set": g.split_set, "set": g.counts_as, "passed": False,
                "pbp_status": "engine_error", "lineup_status": "missing", "error": type(x).__name__}


# ------------------------------------------------------------------------------------------ statistics
def _boot(n: int, stat) -> np.ndarray:
    """BOOT resamples of n games, in chunks that fit in memory. stat(index matrix) -> one value per resample."""
    rng = np.random.default_rng(SEED)
    out, left = [], BOOT
    step = max(1, 2_000_000 // n)
    while left > 0:
        k = min(step, left)
        out.append(stat(rng.integers(0, n, (k, n))))
        left -= k
    return np.concatenate(out)


def mean_ci(values) -> dict:
    """Mean over games with a t interval and a game bootstrap (percentile)."""
    v = np.asarray(values, dtype=float)
    n = len(v)
    if n == 0:
        return {"n_games": 0, "value": None}
    m = float(v.mean())
    out = {"n_games": n, "value": round(m, 6), "min_game": round(float(v.min()), 6)}
    if n > 1:
        sd = float(v.std(ddof=1))
        h = float(stats.t.ppf(0.975, n - 1)) * sd / math.sqrt(n)
        boot = _boot(n, lambda idx: v[idx].mean(axis=1))
        out.update(sd_between_games=round(sd, 6), t95=[round(m - h, 6), round(m + h, 6)],
                   boot95=[round(float(np.quantile(boot, 0.025)), 6), round(float(np.quantile(boot, 0.975)), 6)])
    return out


def ratio_ci(num, den) -> dict:
    """A pooled share (sum of num over sum of den) with a bootstrap over games."""
    a, b = np.asarray(num, dtype=float), np.asarray(den, dtype=float)
    keep = b > 0
    a, b = a[keep], b[keep]
    n = len(a)
    if n == 0:
        return {"n_games": 0, "value": None}
    out = {"n_games": n, "n_items": int(b.sum()), "value": round(float(a.sum() / b.sum()), 6)}
    if n > 1:
        out["sd_between_games"] = round(float((a / b).std(ddof=1)), 6)
        boot = _boot(n, lambda idx: a[idx].sum(axis=1) / b[idx].sum(axis=1))
        out["boot95"] = [round(float(np.quantile(boot, 0.025)), 6), round(float(np.quantile(boot, 0.975)), 6)]
    out["games_all_right"] = share(int((a == b).sum()), n)
    return out


def share_ci(k: int, n: int) -> tuple:
    """Exact (Clopper-Pearson) 95 % interval of a share of games."""
    if n == 0:
        return (None, None)
    lo = 0.0 if k == 0 else float(stats.beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(0.975, k + 1, n - k))
    return (round(lo, 6), round(hi, 6))


def share(k: int, n: int) -> dict:
    lo, hi = share_ci(k, n)
    return {"n_games": n, "k": k, "value": round(k / n, 6) if n else None, "exact95": [lo, hi]}


def decide(m: dict, target=TARGET) -> dict:
    """One acceptance line. The lower end that decides is the smaller of the t and the bootstrap lower ends. When
    no game of the sample fails there is nothing to resample: the lower end is then the exact bound for no
    failure in n games, 0.025 ** (1 / n). Games needed: (1.96 s / d) ** 2 with s the spread between games and d
    the distance from the estimate to the target; with no failing game, the n at which the exact bound reaches it."""
    if not m or m.get("value") is None:
        return {"value": None, "verdict": "no data"}
    n, value = m["n_games"], m["value"]
    lows = [x[0] for x in (m.get("t95"), m.get("boot95"), m.get("exact95")) if x]
    no_failure = value == 1.0 and not m.get("sd_between_games")
    if no_failure:
        lower, how = round(0.025 ** (1 / n), 6), "no failing game: exact bound for 0 of n"
        needed = math.ceil(math.log(0.025) / math.log(target))
    else:
        lower, how = (min(lows) if lows else None), "smaller lower end of the intervals by game"
        sd, d = m.get("sd_between_games"), value - target
        needed = (math.ceil((1.96 * sd / d) ** 2) if sd is not None and d > 0 else None)
    out = {"value": value, "lower95": lower, "n_games": n, "how": how,
           "verdict": "no interval" if lower is None else "meets 99 %" if lower >= target else "not accepted"}
    if out["verdict"] == "not accepted":
        out["games_needed"] = needed if needed is not None else "the estimate is under the target: more games do not help"
    return out


# ----------------------------------------------------------------------------------------- aggregation
def aggregate(rows: list) -> dict:
    """The numbers of one set."""
    ok = [r for r in rows if r["passed"]]
    out = {"games": len(rows), "games_passing_gate": len(ok),
           "games_failing_gate": dict(Counter(r["pbp_status"] for r in rows if not r["passed"])),
           "unassigned_counted_as_development": sum(1 for r in rows if r["register_set"] == "unassigned"),
           "lineup_status_of_passing_games": dict(Counter(r["lineup_status"] for r in ok))}
    if not ok:
        return out
    boxed = [r for r in ok if r["boxes"]]
    tb = [(r, b) for r in boxed for b in r["boxes"]]
    clean = [(r, b) for r, b in tb if b["all_certain"]]

    def per_game(key, den="players", only_clean=True):
        num, d = defaultdict(float), defaultdict(float)
        for r, b in (clean if only_clean else tb):
            num[r["code"]] += b[key]
            d[r["code"]] += b[den]
        codes = sorted(d)
        return [num[c] for c in codes], [d[c] for c in codes]

    a = {}
    for key, label in (("within_1", "minutes_within_rounding_lt_1_min"), ("within_05", "minutes_within_half_a_minute"),
                       ("within_15", "minutes_within_1p5_min")):
        a[label] = ratio_ci(*per_game(key))
    a["minutes_consistent_all_team_games"] = ratio_ci(*per_game("consistent", only_clean=False))
    st = [b["starters_equal"] for _, b in tb if b["starters_equal"] is not None]
    a["starters_equal_box_team_games"] = share(sum(st), len(st))
    a["team_games_with_player_box"] = len(tb)
    a["team_games_all_certain"] = len(clean)
    a["worst_difference_min"] = max((b["worst_min"] for _, b in clean), default=None)
    a["share_of_game_time_certain"] = mean_ci([r["certain_share"] for r in ok])
    a["share_of_game_time_candidates"] = mean_ci([r["candidates_share"] for r in ok])
    a["share_of_game_time_unknown"] = mean_ci([r["unknown_share"] for r in ok])
    out["a_on_court"] = a

    b_ = {"players": {}, "teams": {}}
    for k in PLAYER_STATS:
        num, den = defaultdict(float), defaultdict(float)
        for r, b in tb:
            num[r["code"]] += b["counts"][k][0]
            den[r["code"]] += b["counts"][k][1]
        codes = sorted(den)
        b_["players"][k] = ratio_ci([num[c] for c in codes], [den[c] for c in codes])
    num, den = defaultdict(float), defaultdict(float)
    for r, b in tb:
        for k in CORE_STATS:
            num[r["code"]] += b["counts"][k][0]
            den[r["code"]] += b["counts"][k][1]
    codes = sorted(den)
    b_["players"]["points_fouls_rebounds_turnovers_together"] = ratio_ci([num[c] for c in codes], [den[c] for c in codes])
    teamed = [r for r in ok if any(v[1] for v in r["team_box"].values())]
    for k in TEAM_STATS:
        b_["teams"][k] = ratio_ci([r["team_box"][k][0] for r in teamed], [r["team_box"][k][1] for r in teamed])
    b_["score_at_every_clock_reading"] = ratio_ci([r["readings_score_equal"] for r in ok], [r["readings"] for r in ok])
    b_["score_at_every_row"] = ratio_ci([r["rows_score_equal"] for r in ok], [r["rows"] for r in ok])
    b_["fouls_note"] = "the feed carries no running foul count: fouls are checked against the box only"
    out["b_counts"] = b_

    lengths = np.array([x for r in ok for x in r["known_lengths"]], dtype=float)
    med = [float(np.median(r["known_lengths"])) for r in ok if r["known_lengths"]]
    out["c_same_ten"] = {
        "share_of_game_time_known": mean_ci([r["ten_known_share"] for r in ok]),
        "share_farther_than_tolerance_from_a_substitution_stop": mean_ci([r["ten_core_share"] for r in ok]),
        "windows_per_game": mean_ci([r["windows"] for r in ok]),
        "known_window_length_s": {"n_windows": int(len(lengths)),
                                  **{f"p{q}": float(np.quantile(lengths, q / 100)) for q in (10, 25, 50, 75, 90, 99)},
                                  "max": float(lengths.max()), "mean": round(float(lengths.mean()), 2)},
        "median_known_window_length_s_per_game": mean_ci(med),
        "stops_per_game": mean_ci([r["stops"] for r in ok]),
        "stops_known_only_from_substitution_rows_per_game": mean_ci([r["stops_without_logged_whistle"] for r in ok]),
    }
    kinds = sorted({k for r in ok for k in r["anchors_by_kind"]})
    out["d_anchors"] = {
        "per_game": mean_ci([r["anchors"] for r in ok]),
        "per_game_by_kind": {k: round(float(np.mean([r["anchors_by_kind"].get(k, 0) for r in ok])), 2) for k in kinds},
        "with_a_place_per_game": mean_ci([r["anchors_with_place"] for r in ok]),
        "with_a_feed_location_per_game": mean_ci([r["anchors_with_feed_location"] for r in ok]),
        "share_of_field_goal_tries_with_a_feed_location": ratio_ci(
            [r["anchors_with_feed_location"] for r in ok],
            [r["anchors_by_kind"].get("field_goal_made", 0) + r["anchors_by_kind"].get("field_goal_missed", 0) for r in ok]),
        "per_game_by_strength": {k: round(float(np.mean([r["anchors_by_strength"].get(k, 0) for r in ok])), 2)
                                 for k in ("strong", "medium", "weak")},
        "games_without_any_feed_location": sum(1 for r in ok if r["anchors_with_feed_location"] == 0),
    }
    brk = [r for r in ok if r["has_break"]]
    reasons = defaultdict(float)
    for r in brk:
        for k, v in r["break_seconds_by_reason"].items():
            reasons[k] += v
    tb_brk = [(r, b) for r, b in tb if not b["all_certain"]]
    n_pg = sum(b["players"] for _, b in tb_brk)
    over_games = Counter()
    for r, b in tb:
        over_games[r["code"]] += b["certain_over"]
    out["e_unreliable_feed"] = {
        "games_with_a_lineup_break": share(len(brk), len(ok)),
        "team_sides_with_a_break": sum(r["sides_with_break"] for r in brk),
        "share_of_their_team_time_not_certain": mean_ci([1 - r["certain_share"] for r in brk]),
        "team_seconds_by_reason": {k.strip(): round(v) for k, v in sorted(reasons.items(), key=lambda x: -x[1])},
        "box_team_games_with_a_break": len(tb_brk),
        "their_player_games": n_pg,
        "their_player_games_inside_the_engine_interval": sum(b["consistent"] for _, b in tb_brk),
        "certain_time_exceeds_box_by_a_minute_or_more": {
            "player_games": sum(b["certain_over"] for _, b in tb), "of": sum(b["players"] for _, b in tb),
            "games_with_one": share(sum(1 for v in over_games.values() if v), len(over_games))},
        "acts_dropped_as_clock_error_per_game": mean_ci([r["jitter_acts_dropped"] for r in ok]),
    }
    return out


def headline(agg: dict) -> dict:
    """The acceptance lines. A line of kind `accuracy` is held to the 99 % bar. A line of kind `coverage` says how
    much of a game the engine can call certain: it is reported with its interval and has no bar."""
    if "a_on_court" not in agg:
        return {}
    a, b, c = agg["a_on_court"], agg["b_counts"], agg["c_same_ten"]

    def cover(m):
        if not m or m.get("value") is None:
            return {"kind": "coverage", "value": None}
        lows = [x for x in (m.get("t95"), m.get("boot95")) if x]
        return {"kind": "coverage", "value": m["value"], "n_games": m["n_games"],
                "interval95": [min(x[0] for x in lows), max(x[1] for x in lows)] if lows else None}

    def acc(m):
        return {"kind": "accuracy", **decide(m)}
    return {
        "a_minutes_within_box_rounding": acc(a["minutes_within_rounding_lt_1_min"]),
        "a_starters_equal_box": acc(a["starters_equal_box_team_games"]),
        "a_game_time_certain": cover(a["share_of_game_time_certain"]),
        "b_player_points": acc(b["players"]["points"]), "b_player_fouls": acc(b["players"]["fouls"]),
        "b_player_rebounds": acc(b["players"]["rebounds"]), "b_player_turnovers": acc(b["players"]["turnovers"]),
        "b_team_points": acc(b["teams"]["points"]), "b_team_fouls": acc(b["teams"]["fouls"]),
        "b_team_rebounds": acc(b["teams"]["rebounds"]), "b_team_turnovers": acc(b["teams"]["turnovers"]),
        "b_score_at_every_clock_reading": acc(b["score_at_every_clock_reading"]),
        "c_same_ten_known": cover(c["share_of_game_time_known"]),
    }


# ------------------------------------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", nargs="+", default=["development"], choices=["development", "held_out"])
    ap.add_argument("--limit", type=int, default=0, help="score at most this many games per set (a smoke run)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--write", action="store_true", help="write results/reason/acceptance.json")
    a = ap.parse_args(argv)
    if a.workers > 2:
        ap.error("at most 2 worker processes")
    games = loader.discover()
    if not games:
        sys.exit("no private data: nothing to score")
    version = code_version()
    work = loader.private_root() / "work" / "stream_f" / "acceptance"
    work.mkdir(parents=True, exist_ok=True)
    cache_file = work / f"games_{version}.jsonl"
    done = {}
    if cache_file.exists():
        for line in cache_file.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["code"]] = r
    excluded = [g for g in games if g.counts_as == "excluded"]
    todo = []
    for name in a.sets:
        chosen = [g for g in games if g.counts_as == name]
        if a.limit:
            chosen = chosen[:: max(1, len(chosen) // a.limit)][: a.limit]
        todo += chosen
    new = [g.code for g in todo if g.code not in done]
    print(f"{len(todo)} games asked, {len(new)} to score, code {version}", flush=True)
    if new:
        with Pool(a.workers, initializer=_init) as pool, cache_file.open("a", encoding="utf-8") as fh:
            for n, r in enumerate(pool.imap_unordered(_work, new, chunksize=8), 1):
                done[r["code"]] = r
                fh.write(json.dumps(r, sort_keys=True) + "\n")
                if n % 500 == 0:
                    fh.flush()
                    print(f"  {n} of {len(new)}", flush=True)
    by_set = {name: [done[g.code] for g in todo if g.counts_as == name] for name in a.sets}
    report = {
        "what": "Acceptance numbers of the game reasoning engine (stream F). Aggregates only: no game id, no game "
                "code, no name, no row. Games are the sampling unit of every interval.",
        "date": dt.date.today().isoformat(), "code_version": version, "fold_used": FOLD_USED,
        "holdout_touched": "held_out" in a.sets, "smoke_run_limit": a.limit or None,
        "seed": SEED, "bootstrap_resamples": BOOT, "target_must_be_right_tier": TARGET,
        "games_held": len(games), "games_excluded_by_the_register": len(excluded),
        "engine_params": Params.load().describe(),
        "sets": {name: aggregate(rows) for name, rows in by_set.items()},
    }
    report["headline"] = {name: headline(agg) for name, agg in report["sets"].items()}
    text = json.dumps(report, indent=1, sort_keys=True)
    (work / "last_report.json").write_text(text + "\n", encoding="utf-8")
    if a.write and not a.limit:
        PUBLIC.parent.mkdir(parents=True, exist_ok=True)
        PUBLIC.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {PUBLIC.relative_to(REPO)}")
    for name, lines in report["headline"].items():
        print(f"== {name}: {report['sets'][name]['games_passing_gate']} of {report['sets'][name]['games']} games pass the gate")
        for k, v in lines.items():
            if v["kind"] == "coverage":
                print(f"  {k:36s} {v.get('value')}  interval {v.get('interval95')}  n={v.get('n_games')}  coverage")
            else:
                print(f"  {k:36s} {v.get('value')}  lower {v.get('lower95')}  n={v.get('n_games')}  {v['verdict']}"
                      f"  {('needs ' + str(v['games_needed'])) if 'games_needed' in v else ''}")
    return report


if __name__ == "__main__":
    main()
