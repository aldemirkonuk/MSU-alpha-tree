"""The tables of slice E3 that the lake of slice E2 lacks, their stages, and the session that serves them.

Two kinds of stage, both written through the one partition writer of the lake, each with a run record, a manifest
and a pointer per game:

- ingest (lineage class key): columns of the held official files that the lake's own box tables do not keep.
  team_box_x (fast-break points, points in the paint, points off turnovers), player_box_x (ejected, and the
  publisher's own ratings, kept as source values only), games_x (attendance, game type, seeds, venue id).
- event tables (lineage class key): one row per play-by-play event of a kind, read from the lake's events table.
  score_events, shots, free_throws, rebounds, fouls, turnovers, timeouts.

Not built here, and named by the coverage report as missing: state_second, foul_state, rosters, ratings_snapshots,
profile_snapshots, team_game_context, game_officials, venues, predictions (see coverage.NOT_BUILT).

`MetricSession` is the lake's Session with these tables bound and the views of sql/views created. A game without
these tables still opens: the columns are null and a call answers no_data.
"""
from __future__ import annotations

import time
from pathlib import Path

from msu_alpha.lake import bindings as B
from msu_alpha.lake import keys, parquet, paths
from msu_alpha.lake import stages as lake_stages
from msu_alpha.lake.catalog import Lake
from msu_alpha.lake.paths import PASS, SOURCE
from msu_alpha.lake.query import BASE, Session
from msu_alpha.lake.runner import Ctx, Runner

SQL_DIR = Path(__file__).resolve().parent / "sql"
_M = "src/msu_alpha/metrics/"
SIDES = ("home", "away")
FG_TYPES = ("JumpShot", "LayUpShot", "DunkShot", "TipShot", "HookShot")      # the field-goal rows of the source
TIMEOUT_TYPES = ("ShortTimeOut", "RegularTimeOut", "OfficialTVTimeOut")

# ------------------------------------------------------------------------------------------------- the tables
TABLES_X = {
    "team_box_x": {"stage": "team_box_x_ingest", "order": lambda r: str(r["team_id"]), "columns": [
        ("game_id", "s"), ("team_id", "i"), ("source", "s"), ("fast_break_points", "i"), ("points_in_paint", "i"),
        ("points_off_turnovers", "i"), ("points_by_period", "j")]},
    "player_box_x": {"stage": "player_box_x_ingest", "order": lambda r: (str(r["team_id"]), str(r["player_id"])),
                     "columns": [
        ("game_id", "s"), ("team_id", "i"), ("player_id", "i"), ("source", "s"), ("ejected", "b"),
        ("ortg_source", "f"), ("drtg_source", "f"), ("usage_source", "f"), ("game_score_source", "f")]},
    "games_x": {"stage": "games_x_ingest", "order": lambda r: r["game_id"], "id": "game_id", "columns": [
        ("game_id", "s"), ("attendance", "i"), ("game_type", "s"), ("home_seed", "i"), ("away_seed", "i"),
        ("venue_id", "i")]},
    "score_events": {"stage": "event_tables", "id": "event_id", "order": lambda r: r["seq"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("event_id", "s"), ("seq", "i"), ("period", "i"), ("game_clock_s", "i"),
        ("side", "s"), ("delta_points", "i"), ("score_home_after", "i"), ("score_away_after", "i"),
        ("scorer_player_id", "i"), ("event_kind", "s")]},
    "shots": {"stage": "event_tables", "id": "event_id", "order": lambda r: r["seq"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("event_id", "s"), ("seq", "i"), ("period", "i"), ("game_clock_s", "i"),
        ("side", "s"), ("shooter_id", "i"), ("made", "b"), ("value_attempted", "i"), ("shot_type", "s"),
        ("shot_range", "s"), ("assisted_official", "b"), ("assister_id", "i"), ("loc_x", "f"), ("loc_y", "f")]},
    "free_throws": {"stage": "event_tables", "id": "event_id", "order": lambda r: r["seq"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("event_id", "s"), ("seq", "i"), ("period", "i"), ("game_clock_s", "i"),
        ("side", "s"), ("shooter_player_id", "i"), ("made", "b")]},
    "rebounds": {"stage": "event_tables", "id": "event_id", "order": lambda r: r["seq"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("event_id", "s"), ("seq", "i"), ("period", "i"), ("game_clock_s", "i"),
        ("side", "s"), ("off_def", "s"), ("rebounder_id", "i"), ("is_team_rebound", "b"),
        ("is_dead_ball_rebound", "b")]},
    "fouls": {"stage": "event_tables", "id": "event_id", "order": lambda r: r["seq"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("event_id", "s"), ("seq", "i"), ("period", "i"), ("game_clock_s", "i"),
        ("side", "s"), ("fouler_id", "i"), ("foul_type", "s")]},
    "turnovers": {"stage": "event_tables", "id": "event_id", "order": lambda r: r["seq"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("event_id", "s"), ("seq", "i"), ("period", "i"), ("game_clock_s", "i"),
        ("side", "s"), ("player_id", "i"), ("is_team_turnover", "b"), ("live_ball", "b"), ("stealer_id", "i")]},
    "timeouts": {"stage": "event_tables", "id": "event_id", "order": lambda r: r["seq"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("event_id", "s"), ("seq", "i"), ("period", "i"), ("game_clock_s", "i"),
        ("side", "s"), ("timeout_type", "s")]},
}
EVENT_TABLES = ("score_events", "shots", "free_throws", "rebounds", "fouls", "turnovers", "timeouts")
INGEST_X = ("games_x_ingest", "team_box_x_ingest", "player_box_x_ingest")
SOURCE_OF = {"games_x_ingest": "games_ingest", "team_box_x_ingest": "team_box_ingest",
             "player_box_x_ingest": "player_box_ingest"}       # the held file of the lake's own ingest stage
EVENT_COLS = ("event_id", "period", "seconds_remaining", "order_index", "play_type", "side", "scoring_play",
              "score_value", "home_score", "away_score", "participant_ids", "shot")


def _dig(o, dotted):
    for k in dotted.split("."):
        o = None if o is None else o.get(k)
    return o


def team_box_x_row(game_id: str, team_id, stats: dict) -> dict:
    return {"game_id": game_id, "team_id": team_id, "source": SOURCE, "fast_break_points": _dig(stats, "points.fastBreak"),
            "points_in_paint": _dig(stats, "points.inPaint"), "points_off_turnovers": _dig(stats, "points.offTurnovers"),
            "points_by_period": _dig(stats, "points.byPeriod")}


def player_box_x_row(game_id: str, team_id, p: dict) -> dict:
    f = lambda k: None if p.get(k) is None else float(p[k])                                # noqa: E731
    return {"game_id": game_id, "team_id": team_id, "player_id": p.get("athleteId"), "source": SOURCE,
            "ejected": p.get("ejected"), "ortg_source": f("offensiveRating"), "drtg_source": f("defensiveRating"),
            "usage_source": f("usage"), "game_score_source": f("gameScore")}


def games_x_row(game_id: str, record: dict) -> dict:
    """Columns of the game record the lake's games row does not keep. No team or venue name is taken over."""
    return {"game_id": game_id, "attendance": record.get("attendance"), "game_type": record.get("gameType"),
            "home_seed": record.get("homeSeed"), "away_seed": record.get("awaySeed"), "venue_id": record.get("venueId")}


def derive_x(stage: str, file_rows: list, address: list, game_id: str) -> list:
    """The stored rows of one ingest stage of this slice, from the parsed source file and the positions in it."""
    if stage == "games_x_ingest":
        return [games_x_row(game_id, file_rows[address[0]])]
    if stage == "team_box_x_ingest":
        t = file_rows[address[0]]
        return [team_box_x_row(game_id, t["teamId"], t["teamStats"]), team_box_x_row(game_id, t["opponentId"], t["opponentStats"])]
    if stage == "player_box_x_ingest":
        return [player_box_x_row(game_id, file_rows[i]["teamId"], p) for i in address for p in file_rows[i].get("players") or []]
    raise KeyError(stage)


# ------------------------------------------------------------------------------------------- the event tables
def event_rows(game_id: str, events: list) -> dict:
    """The seven event tables of one game from its events rows, in the canonical order of the events.

    A field-goal row is a shot whatever its result; its value is 3 when the source's range says three_pointer (or,
    without a range, when the row's value is 3), else 2. A free-throw row is one attempt. A rebound row without a
    player is a team rebound; a dead-ball rebound row is kept and flagged, as the box does not count it. A steal row
    marks the turnover row of the same clock reading and the other side as a live-ball turnover. A score event is a
    row on which the score of exactly one side rises against the row before it."""
    ev = sorted(events, key=lambda e: (e["period"], -e["seconds_remaining"], e["order_index"] if e["order_index"] is not None else 0))
    out = {t: [] for t in EVENT_TABLES}
    steals = {}
    for e in ev:
        if e["play_type"] == "Steal" and e["side"] in SIDES:
            steals.setdefault((e["period"], e["seconds_remaining"], e["side"]), []).append(e)
    sh = sa = 0
    for seq, e in enumerate(ev):
        pt, side, shot = e["play_type"], e["side"], e["shot"] or {}
        first = e["participant_ids"][0] if e["participant_ids"] else None
        base = {"game_id": game_id, "pass": PASS, "event_id": e["event_id"], "seq": seq, "period": e["period"],
                "game_clock_s": e["seconds_remaining"], "side": side}
        if e["home_score"] is not None and e["away_score"] is not None:
            dh, da = e["home_score"] - sh, e["away_score"] - sa
            if (dh > 0) != (da > 0) and dh >= 0 and da >= 0:
                scorer = shot.get("shooter_id") if shot.get("shooter_id") is not None else first
                out["score_events"].append({**base, "side": "home" if dh > 0 else "away", "delta_points": dh + da,
                                            "score_home_after": e["home_score"], "score_away_after": e["away_score"],
                                            "scorer_player_id": scorer if side == ("home" if dh > 0 else "away") else None,
                                            "event_kind": "free_throw" if pt == "MadeFreeThrow" else "field_goal" if pt in FG_TYPES else "other"})
            sh, sa = max(sh, e["home_score"]), max(sa, e["away_score"])
        if pt in TIMEOUT_TYPES:                      # an official timeout has no side
            out["timeouts"].append({**base, "side": side if side in SIDES else None, "timeout_type": pt})
        if side not in SIDES:
            continue
        if pt in FG_TYPES:
            three = shot.get("range") == "three_pointer" if shot.get("range") else e["score_value"] == 3
            out["shots"].append({**base, "shooter_id": shot.get("shooter_id") if shot.get("shooter_id") is not None else first,
                                 "made": bool(e["scoring_play"]), "value_attempted": 3 if three else 2, "shot_type": pt,
                                 "shot_range": shot.get("range"), "assisted_official": bool(shot.get("assisted")) if e["scoring_play"] else False,
                                 "assister_id": shot.get("assisted_by_id") if e["scoring_play"] else None,
                                 "loc_x": None if shot.get("x") is None else float(shot["x"]),
                                 "loc_y": None if shot.get("y") is None else float(shot["y"])})
        elif pt == "MadeFreeThrow":
            out["free_throws"].append({**base, "shooter_player_id": shot.get("shooter_id") if shot.get("shooter_id") is not None else first,
                                       "made": bool(e["scoring_play"])})
        elif pt in ("Offensive Rebound", "Defensive Rebound", "Dead Ball Rebound"):
            out["rebounds"].append({**base, "off_def": {"Offensive Rebound": "off", "Defensive Rebound": "def"}.get(pt),
                                    "rebounder_id": first, "is_team_rebound": first is None,
                                    "is_dead_ball_rebound": pt == "Dead Ball Rebound"})
        elif pt in ("PersonalFoul", "Technical Foul"):
            out["fouls"].append({**base, "fouler_id": first, "foul_type": "technical" if pt == "Technical Foul" else "personal"})
        elif pt == "Lost Ball Turnover":
            other = "away" if side == "home" else "home"
            st = steals.get((e["period"], e["seconds_remaining"], other)) or []
            sp = st[0]["participant_ids"][0] if st and st[0]["participant_ids"] else None
            out["turnovers"].append({**base, "player_id": first, "is_team_turnover": first is None, "live_ball": bool(st),
                                     "stealer_id": sp})
    return out


def event_inputs(ctx):
    return [("events", keys.slice_hash(ctx.rows["events"], EVENT_COLS, ["event_id"]), ctx.src("events")),
            ("games", keys.content_hash({"game_id": ctx.game["game_id"]}), ctx.src("games"))]


def event_run(ctx):
    out = event_rows(ctx.game["game_id"], ctx.rows["events"])
    return out, {t: len(out[t]) for t in EVENT_TABLES}


_L = "src/msu_alpha/lake/"
COMMON = (_L + "keys.py", _L + "paths.py", _L + "parquet.py", _M + "stages.py")
STAGES_X = {
    "games_x_ingest": {"reads": ("raw_pulls",), "writes": ("games_x",), "lineage_class": "key", "config": [], "code": COMMON},
    "team_box_x_ingest": {"reads": ("raw_pulls",), "writes": ("team_box_x",), "lineage_class": "key", "config": [], "code": COMMON},
    "player_box_x_ingest": {"reads": ("raw_pulls",), "writes": ("player_box_x",), "lineage_class": "key", "config": [],
                            "code": COMMON},
    "event_tables": {"reads": ("events", "games"), "writes": EVENT_TABLES, "lineage_class": "key", "config": [],
                     "code": COMMON, "inputs": event_inputs, "run": event_run},
}
PIPELINE_X = ("event_tables",)


def register() -> None:
    """Enter this slice's tables in the partition writer's table list. Run at import; doing it twice changes nothing."""
    for name, spec in TABLES_X.items():
        parquet.TABLES.setdefault(name, spec)


register()
ALL_STAGES = {**lake_stages.STAGES, **STAGES_X}


# ------------------------------------------------------------------------------------------------ the runner
class _Keys(dict):
    """Output key per table of one game: what a stage of this run wrote, else what the lake holds as current."""

    def __init__(self, lake, gid):
        super().__init__()
        self.lake, self.gid = lake, gid

    def __missing__(self, table):
        key = self.lake.current(table, self.gid)
        if key is None:
            raise LookupError(f"{table} of the game is not built")
        self[table] = key
        return key


class MetricRunner(Runner):
    """The lake's runner with the stages of this slice. build_x(game input) runs them for a game the lake holds."""

    def __init__(self, lake: Lake | None = None, repo=None):
        super().__init__(lake, repo, stages=ALL_STAGES)

    def ingest_x(self, sid: str, gid: str, src, reason="first_build") -> str:
        table = self.stages[sid]["writes"][0]
        pull = self.register_source(src.file)
        t0, c0 = time.perf_counter(), time.process_time()
        rows = derive_x(sid, src.file.rows, src.address, gid)
        inputs = [("source_rows", keys.content_hash(rows), {"table": "raw_pulls", "pull_id": pull["pull_id"], "address": list(src.address)})]
        key, run_id = self.key_of(sid, inputs), paths.new_run_id()
        status = "skipped_cached"
        if not self.lake.manifest(table, key):
            status = "ok"
            self._write(table, key, gid, rows, sid, inputs, run_id)
        self.lake.set_pointer(table, gid, key, src.file.fetched, reason, run_id)
        self.record(sid, status, key, inputs, [{"table": table, "n_rows": len(rows)}], t0, c0, gid, run_id=run_id)
        return status

    def pipeline_x(self, gid: str, reason="first_build") -> dict:
        lake = self.lake
        gkey = lake.current("games", gid)
        if gkey is None or lake.current("events", gid) is None:
            raise LookupError("the lake holds no events of this game: build the lake first (tools/product/build_lake.py)")
        ctx = Ctx(lake, lake.read_partition("games", gkey, gid)[0], self.repo)
        ctx.keys = _Keys(lake, gid)
        known = lake.pointer_lines("events", gid)[-1]["known_from_utc"]
        report = {}
        for sid in PIPELINE_X:
            st = self.stages[sid]
            t0, c0 = time.perf_counter(), time.process_time()
            inputs, key = [], None
            try:
                inputs = st["inputs"](ctx)
                key, run_id = self.key_of(sid, inputs), paths.new_run_id()
                counts = {}
                if all(lake.manifest(t, key) for t in st["writes"]):
                    status = "skipped_cached"
                else:
                    status = "ok"
                    out, counts = st["run"](ctx)
                    for t in st["writes"]:
                        ctx.rows[t] = self._write(t, key, gid, out[t], sid, inputs, run_id, counts)
            except Exception as e:
                self.record(sid, "failed", key, inputs, [], t0, c0, gid, error=f"{type(e).__name__}: {e}"[:500])
                raise
            for t in st["writes"]:
                ctx.keys[t] = key
                lake.set_pointer(t, gid, key, known, reason, run_id)
            self.record(sid, status, key, inputs,
                        [{"table": t, "n_rows": (lake.manifest(t, key) or {}).get("n_rows")} for t in st["writes"]],
                        t0, c0, gid, counts, run_id)
            report[sid] = status
        return report

    def build_x(self, gi) -> dict:
        """The tables of this slice for one game the lake already holds. A second run writes no partition."""
        rep = {}
        with self.lake.transaction():
            for sid in INGEST_X:
                src = gi.sources.get(SOURCE_OF[sid])
                if src is not None:
                    rep[sid] = self.ingest_x(sid, gi.game_id, src)
            rep.update(self.pipeline_x(gi.game_id))
        return rep

    def build_all_x(self, games: list) -> dict:
        out = {}
        for gi in games:
            try:
                out[gi.code] = self.build_x(gi)
            except Exception as e:                                   # the failed record is written; the run goes on
                out[gi.code] = {"error": f"{type(e).__name__}: {e}"[:300]}
        return out


# ------------------------------------------------------------------------------------------------ the session
def views() -> list:
    """The views of this slice, in the record shape of the lake's own (bindings.read_sql)."""
    return [B.read_sql(p) for p in sorted((SQL_DIR / "views").glob("*.sql"))]


def _cols(table, drop=("source", "pass", "points_by_period")) -> list:
    return [c for c, _ in parquet.TABLES[table]["columns"] if c not in drop]


class MetricSession(Session):
    """The lake's session with the tables and views of slice E3. The official columns the lake's own base tables
    do not load (tech_fouls, flagrant_fouls, starter) are loaded here from the same partitions."""

    EXTRA_BASE = {"team_box": BASE["team_box"] + ["tech_fouls", "flagrant_fouls"], "player_box": BASE["player_box"] + ["starter"],
                  **{t: _cols(t) for t in TABLES_X}}
    EXTRA_OFFICIAL = ("team_box_x", "player_box_x")
    EXTRA_VIEWS = tuple(views())

    def stage_spec(self, sid) -> dict:
        return ALL_STAGES[sid]


def open_session(lake: Lake | None = None, as_of=None, **kw) -> MetricSession:
    """A session of slice E3: bound to one snapshot, with the metric compiler of this slice (registry.compiler())."""
    from msu_alpha.metrics import registry

    kw.setdefault("compiler", registry.compiler())
    return MetricSession(lake if lake is not None else Lake(), as_of or "latest", **kw)
