"""One pull, end to end: gate -> request budget -> read-only client (raw store first) -> source parser ->
game match -> contracts and margin removal (parse.finalise) -> checks -> private stores -> run record.

What is asked for, and nothing more (owner, 4 Dec 2026):
- Tier A, Michigan State games: labelled snapshots (t-24h, t-1h, close), a poll every 60 s while in play,
  the final, and one back-filled price history per game.
- Tier B, every other Division I game: ONE pre-game snapshot, taken by the last slate sweep before its tip,
  and the result. No in-play values, no order books, no trade lists, no history.
- A slate comes from the one call that returns it whole. A URL is not asked again while the server's own
  `cache-control: max-age` says it cannot have changed; validators (ETag, Last-Modified) are sent back and a
  304 counts as success. Every source has a request budget per day; reaching it stops the source for the day.

Everything is written under the private storage root (never the repo), except the counts-only run record
of a one-shot command (results/markets_<date>/, R-MK-20).

Private layout added here (next to raw/, snapshots/, quarantine/):
  games/{source}/date=YYYY-MM-DD/games-{run_id}.jsonl   one line per game per pull: teams, tip, Michigan State
                                                         marker, state, game clock, score or result, pull time
  match_queue/queue-{run_id}.jsonl                       source events that need a manual match
  checks/flags-{run_id}.jsonl                            flag counts and cross-source findings per pull
  state/collector_state.json                             labels taken, games done, calls per day, stops

A source is stopped, and stays stopped until a person clears it (`resume`), when it answers 401 (login or
key asked), 403 (automated clients refused), 429 after the backoff, or 451. Blocks are never worked around.
"""
from __future__ import annotations

import fcntl
import json
import os
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

Plan = Callable[[list[datetime]], list[datetime]]   # tips of the slate -> today's sweeps still to come
from urllib.parse import urlencode

from . import checks
from .cadence import due_label, slate_day, tier_b_now
from .config import MarketsConfig, SourceDisabled
from .game_registry import load_registry
from .http import ReadOnlyClient, Transport, urllib_transport
from .matching import match_game
from .models import (Game, ManifestEntry, Market, MatchQueueItem, MatchReason, Side, SnapshotLabel, SnapshotRow,
                     Source)
from .parse import finalise
from .raw_store import RawStore
from .run_record import RunRecord
from .schedule import MSU_TEAM_ID
from .sources import cbbd, espn, kalshi, polymarket
from .store import QuarantineStore, SnapshotStore
from .team_names import build_crosswalk
from .timeutil import eastern_date, iso_utc, parse_utc, utc_now

STOP_STATUSES = {401: "login or key asked", 403: "refused (automated clients blocked or forbidden)",
                 429: "rate or quota limit, still refused after the backoff", 451: "unavailable for legal reasons"}
CBBD_ROW_CAP = 3000          # /games and /lines truncate silently at this many rows (design 1.1)
SOURCES = ("espn", "cbbd", "kalshi", "polymarket")


class SourceStopped(RuntimeError):
    """The source may not be called now: it refused us, or its request budget for the day is used."""


@dataclass
class SlateGame:
    """One game as a source lists it."""
    source: str
    key: str                       # the source's own event id
    tip_utc: datetime | None
    state: str = "pre"             # pre | in | post
    is_msu: bool = False
    game_id: str | None = None     # ESPN event ID, the project's game key, once matched
    names: list[str] = field(default_factory=list)
    ref: dict[str, Any] = field(default_factory=dict)     # what a per-game call needs (slug, token, ...)


class State:
    """Small JSON state next to the data, written atomically, so a restart does not repeat work."""
    KEYS = ("labels", "calls", "stopped", "tierb", "done", "http", "sweeps", "msu")

    def __init__(self, path: Path):
        self.path = path
        self.data: dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}
        for key in self.KEYS:
            self.data.setdefault(key, {})

    @contextmanager
    def locked(self):
        """One writer at a time (the loop and a command run by hand share this file): take the lock, read
        the file again, do the work, write it back."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path.with_suffix(".lock"), "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                self.reload()
                yield self
                self.save()
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def prune(self, now: datetime, keep_days: int = 14) -> None:
        cutoff = iso_utc(now - timedelta(days=keep_days))
        for key in ("labels", "msu"):
            self.data[key] = {g: v for g, v in self.data[key].items() if (v.get("tip") or "9") >= cutoff}
        self.data["done"] = {k: v for k, v in self.data["done"].items() if ":history:" in k or v >= cutoff}
        self.data["tierb"] = {g: tip for g, tip in self.data["tierb"].items() if tip >= cutoff}
        day = f"{now - timedelta(days=keep_days):%Y-%m-%d}"
        month = f"{now:%Y-%m}"                                # the month's calls are kept: monthly budgets
        self.data["calls"] = {s: {d: n for d, n in days.items() if d >= day or d[:7] == month}
                              for s, days in self.data["calls"].items()}
        self.data["sweeps"] = {k: v for k, v in self.data["sweeps"].items() if k.split(":")[-1] >= day}
        self.data["http"] = {u: v for u, v in self.data["http"].items() if v.get("seen", "") >= iso_utc(
            now - timedelta(days=1))}


class Collector:
    def __init__(self, cfg: MarketsConfig, *, run_id: str | None = None, transport: Transport = urllib_transport,
                 sleep: Callable[[float], None] = time.sleep, now: Callable[[], datetime] = utc_now,
                 registry_path: str | Path | None = None, records_dir: str | Path | None = None,
                 track: bool = True):
        self.cfg, self.now = cfg, now
        self.run_id = run_id or f"{now():%Y%m%dT%H%M%S}Z-{os.getpid()}"
        self.raw = RawStore(cfg.storage_root(), self.run_id)          # refuses a root inside the repo
        self.root = self.raw.root
        self.client = ReadOnlyClient(cfg, self.raw, transport=transport, sleep=sleep)
        self.snapshots, self.quarantine = SnapshotStore(self.root), QuarantineStore(self.root)
        self.record = RunRecord(self.run_id, started_utc=iso_utc(now()))
        self.records_dir = Path(records_dir) if records_dir else cfg.results_dir()
        self.registry = load_registry(registry_path)
        try:
            teams = json.loads((self.root / "state" / "cbbd_teams.json").read_text(encoding="utf-8"))["teams"]
        except (OSError, ValueError, KeyError):
            teams = None                                      # no CBBD team list yet: the seed names only
        self.xwalk = build_crosswalk(registry_path, teams)
        self.state = State(self.root / "state" / "collector_state.json")
        self.allowance: dict[str, int] = {}                  # requests allowed today, set by the caller
        self._backfilling = False
        self.pending: list[SnapshotRow] = []
        self.written = Counter()                             # snapshot rows written, by source
        self.track = track                                   # keep rows and games for weekly completeness
        self._seen_rows: list[SnapshotRow] = []
        self._seen_games: dict[str, dict[str, Game]] = {}
        self._queued: set[str] = set()
        self._names: dict[tuple[str, str], str | None] = {}
        self._known: tuple[datetime, list[Game]] | None = None
        self.stats = Counter()

    # ------------------------------------------------------------------ gates, budget, requests

    def stopped(self, source: str) -> dict | None:
        stop = self.state.data["stopped"].get(source)
        if stop and stop.get("until_utc") and parse_utc(stop["until_utc"]) <= self.now():
            del self.state.data["stopped"][source]
            return None
        return stop

    def _stop(self, source: str, reason: str, status: int | None = None, until: datetime | None = None) -> None:
        self.state.data["stopped"][source] = {"at_utc": iso_utc(self.now()), "status": status, "reason": reason,
                                              "until_utc": iso_utc(until) if until else None}
        self.state.save()
        self.record.notes.append(f"{source} stopped: {reason}")
        raise SourceStopped(f"{source}: {reason}")

    def _open(self, source: str) -> dict[str, Any]:
        """Config gate and our own stop marker, before any request."""
        src = self.cfg.require_enabled(source)
        stop = self.stopped(source)
        if stop:
            raise SourceStopped(f"{source} is stopped since {stop['at_utc']}: {stop['reason']}")
        if src.get("key_env") and not self.cfg.credential(source):
            raise SourceDisabled(f"source {source!r} waits for the environment variable {src['key_env']}")
        return src

    def budget(self, source: str, game_day: bool = True, msu_games: int = 1, backfill: bool = False) -> int:
        b = self.cfg.source(source).get("budget") or {}
        return (int(b.get("game_day" if game_day else "no_game_day", 0)) + msu_games * int(b.get("msu_game", 0))
                + (int(b.get("backfill", 0)) if backfill else 0))

    def calls_today(self, source: str, backfill: bool = False) -> int:
        """Requests made today: by the daily collection, or by back-fill runs (counted on their own budget)."""
        key = f"{source}:backfill" if backfill else source
        return int(self.state.data["calls"].get(key, {}).get(f"{self.now():%Y-%m-%d}", 0))

    def _get(self, source: str, url: str, params: dict[str, str], job_id: str) -> tuple[ManifestEntry | None, Any]:
        """One GET. Returns (manifest entry, parsed JSON), or (entry or None, None) when there is nothing new:
        not asked because the last answer is still fresh, a 304, a non-200 answer or a body that is not JSON."""
        src = self.cfg.source(source)
        now = self.now()
        key = url + ("?" + urlencode(sorted(params.items())) if params else "")
        seen = self.state.data["http"].get(key) or {}
        if seen.get("fresh_until") and parse_utc(seen["fresh_until"]) > now:
            self.stats[f"{source}_not_asked_still_fresh"] += 1
            return None, None
        day = f"{now:%Y-%m-%d}"
        if self._backfilling:                                 # a back-fill run has its own budget for the day
            allowed = int((src.get("budget") or {}).get("backfill", 0))
            calls = self.state.data["calls"].setdefault(f"{source}:backfill", {})
        else:
            allowed = self.allowance.get(source, self.budget(source))
            calls = self.state.data["calls"].setdefault(source, {})
        if calls.get(day, 0) >= allowed:
            tomorrow = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=now.tzinfo)
            self._stop(source, f"request budget of {allowed} for {day} is used"
                       + (" (back-fill)" if self._backfilling else ""), until=tomorrow)
        month_cap = (src.get("budget") or {}).get("month")
        month = sum(n for key in (source, f"{source}:backfill")
                    for d, n in self.state.data["calls"].get(key, {}).items() if d[:7] == day[:7])
        if month_cap is not None and month >= int(month_cap):
            first = datetime(now.year + (now.month == 12), now.month % 12 + 1, 1, tzinfo=now.tzinfo)
            self._stop(source, f"request budget of {month_cap} for the month {day[:7]} is used", until=first)
        calls[day] = calls.get(day, 0) + 1
        self.state.save()                                    # counted before the call: a crash cannot repeat it
        headers = {}
        if seen.get("etag"):
            headers["If-None-Match"] = seen["etag"]
        elif seen.get("last_modified"):
            headers["If-Modified-Since"] = seen["last_modified"]
        try:
            entry, resp = self.client.get(url, params=params, job_id=job_id, headers=headers or None)
        except OSError:                                      # no answer at all (network down, TLS): not a request
            calls[day] -= 1
            self.state.save()
            raise
        self.record.requests_by_source[source] += 1
        quota = {k: v for k, v in entry.headers.items() if k.startswith("x-")}
        if quota:
            self.record.quota_headers[source] = quota
        if resp.status in STOP_STATUSES:
            self._stop(source, f"HTTP {resp.status}: {STOP_STATUSES[resp.status]}", status=resp.status)
        keep = {"seen": entry.fetched_at_utc, "etag": entry.headers.get("etag") or seen.get("etag"),
                "last_modified": entry.headers.get("last-modified") or seen.get("last_modified")}
        max_age = _max_age(entry.headers.get("cache-control"))
        if max_age:
            keep["fresh_until"] = iso_utc(parse_utc(entry.fetched_at_utc) + timedelta(seconds=max_age))
        self.state.data["http"][key] = keep
        left, floor = quota.get("x-calllimit-remaining"), src.get("min_calls_remaining")
        if floor is not None and left is not None and left.strip().isdigit() and int(left) < int(floor):
            first = datetime(now.year + (now.month == 12), now.month % 12 + 1, 1, tzinfo=now.tzinfo)
            self.state.data["stopped"][source] = {
                "at_utc": iso_utc(now), "status": resp.status, "until_utc": iso_utc(first),
                "reason": f"monthly quota nearly used ({left} calls left, floor {floor})"}
        self.state.save()
        if resp.status == 304:
            self.stats[f"{source}_not_modified"] += 1
            return entry, None
        if resp.status != 200:
            self.record.notes.append(f"{source} {job_id}: HTTP {resp.status}")
            return entry, None
        try:
            return entry, json.loads(resp.body)
        except ValueError:
            self.record.notes.append(f"{source} {job_id}: body is not JSON")
            return entry, None

    # ------------------------------------------------------------------ storing

    def ingest(self, source: str, rows: list[SnapshotRow], games: dict[str, Game] | None = None,
               queue: list[MatchQueueItem] | None = None) -> int:
        """Contracts, margin removal and checks on parsed rows; rows wait in memory until flush()."""
        games = games or {}
        res = finalise(rows, games, methods=tuple(self.cfg.section("devig")["methods"]))
        ck = self.cfg.section("checks")
        checks.flag_book_outliers(res.rows, ck["xs2_spread_points"], ck["xs2_total_points"])
        checks.flag_moneyline_vs_spread(res.rows, ck["xs4_sigma_points"], ck["xs4_prob"])
        findings = [f for m in (Market.SPREAD, Market.TOTAL)
                    for f in checks.cross_source_flags(res.rows, m, ck["xsrc_flag_points"])]
        # XS-5: prediction market against the margin-free sportsbook probability of the same game and team,
        # over the rows of this pull and the rows still waiting from other sources
        wanted = {r.game_id for r in res.rows if r.game_id and r.source.value in checks.EXCHANGE_SOURCES}
        both = res.rows + self.pending + self._stored_book_rows(wanted)
        findings += checks.flag_exchange_vs_book(both, ck["xs5_prob"], ck["xs5_window_s"])
        flags = Counter(f for r in res.rows for f in r.dq_flags)
        self.record.flags_by_rule.update(flags)
        self.record.quarantined_by_rule.update(res.violations)
        self.quarantine.write(res.quarantine, self.run_id)
        for item in queue or []:
            self.record.match_queue_by_reason[f"{item.source}:{item.reason.value}"] += 1
        self._append("match_queue", f"queue-{self.run_id}.jsonl",
                     [{**asdict(q), "reason": q.reason.value} for q in queue or []])
        if flags or findings:
            self._append("checks", f"flags-{self.run_id}.jsonl", [{
                "at_utc": iso_utc(self.now()), "source": source, "rows": len(res.rows), "flags": dict(flags),
                "quarantined": dict(res.violations), "cross_source": [asdict(f) for f in findings]}])
        self.pending += res.rows
        if self.track:
            self._seen_rows += res.rows
            self._seen_games.setdefault(source, {}).update(games)
        return len(res.rows)

    def _stored_book_rows(self, game_ids: set[str]) -> list[SnapshotRow]:
        """Sportsbook moneyline rows of these games already written this month or last, for the XS-5 check."""
        if not game_ids:
            return []
        import pyarrow.parquet as pq
        now, out = self.now(), []
        months = {f"{now:%Y-%m}", f"{now.replace(day=1) - timedelta(days=1):%Y-%m}"}
        cols = ["game_id", "team_id", "market", "source", "book", "fair_prob_power", "fair_prob_mult",
                "snapshot_time_utc", "fetched_at_utc", "season", "source_event_id", "raw_ref"]
        for source in (Source.CBBD, Source.ESPN):
            for path in (self.root / "snapshots" / f"source={source.value}").glob("season=*/month=*/*.parquet"):
                if path.parent.name.split("=")[1] not in months:
                    continue
                for rec in pq.read_table(path, columns=cols).to_pylist():
                    if rec["game_id"] in game_ids and rec["market"] == "moneyline" and rec["team_id"]:
                        out.append(SnapshotRow(
                            source=source, book=rec["book"], market=Market.MONEYLINE, side=Side.TEAM,
                            snapshot_time_utc=rec["snapshot_time_utc"], fetched_at_utc=rec["fetched_at_utc"],
                            season=rec["season"], source_event_id=rec["source_event_id"], raw_ref=rec["raw_ref"],
                            game_id=rec["game_id"], team_id=rec["team_id"], fair_prob_power=rec["fair_prob_power"],
                            fair_prob_mult=rec["fair_prob_mult"]))
        return out

    def flush(self) -> int:
        """Write waiting rows to the Parquet store (one file per partition and call) and save the state."""
        n = 0
        if self.pending:
            import pyarrow.parquet as pq
            for path in self.snapshots.write(self.pending, self.run_id):
                rows = pq.read_metadata(path).num_rows
                source = next((p.split("=", 1)[1] for p in path.parts if p.startswith("source=")), "unknown")
                self.written[source] += rows
                self.record.rows_by_source[source] += rows
                n += rows
            self.pending = []
        self.state.save()
        return n

    def finish(self) -> Path:
        """Flush, add weekly completeness (counts) for what this run saw, and write the run record."""
        self.flush()
        if self.track:
            self.record.completeness = [
                {"week_start": w.week_start.isoformat(), "source": w.source, "market": w.market,
                 "scheduled": w.scheduled, "with_close": w.with_close}
                for source, games in sorted(self._seen_games.items())
                for w in checks.weekly_completeness(list(games.values()), self._seen_rows, source)]
        free = [n for n in self.record.notes if not n.startswith("count ")][-200:]
        counts = dict(self.stats)
        for s in SOURCES:
            if self.calls_today(s):
                counts[f"{s}_requests_today"] = self.calls_today(s)
                counts[f"{s}_request_budget_today"] = self.allowance.get(s, self.budget(s))
            if self.calls_today(s, backfill=True):
                counts[f"{s}_backfill_requests_today"] = self.calls_today(s, backfill=True)
                counts[f"{s}_backfill_request_budget"] = int((self.cfg.source(s).get("budget") or {}).get("backfill", 0))
        self.record.notes = free + [f"count {key}={n}" for key, n in sorted(counts.items())]
        self.record.finished_utc = iso_utc(self.now())
        return self.record.write(self.records_dir)

    def _append(self, folder: str, name: str, lines: list[dict]) -> None:
        if not lines:
            return
        path = self.root / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            for doc in lines:
                fh.write(json.dumps(doc, default=str, ensure_ascii=False) + "\n")

    def _write_games(self, source: str, day: date, lines: list[dict]) -> None:
        self._append(f"games/{source}/date={day.isoformat()}", f"games-{self.run_id}.jsonl", lines)
        self.stats[f"{source}_game_lines"] += len(lines)
        self.stats[f"{source}_msu_game_lines"] += sum(1 for g in lines if g.get("involves_msu"))

    def _line(self, sg: SlateGame, fetched: datetime, raw_ref: str, **extra) -> dict:
        return {"pulled_at_utc": iso_utc(fetched), "source": sg.source, "source_event_id": sg.key,
                "game_id": sg.game_id, "tip_utc": iso_utc(sg.tip_utc) if sg.tip_utc else None, "teams": sg.names,
                "involves_msu": sg.is_msu, "state": sg.state, "raw_ref": raw_ref, **extra}

    # ------------------------------------------------------------------ tiers, labels, matching

    def due(self, sg: SlateGame, now: datetime) -> str | None:
        """The labelled snapshot (t-24h, t-1h, close) that is due now for this game and not yet taken."""
        if sg.tip_utc is None or sg.state != "pre":
            return None
        sched = self.cfg.section("schedule")
        taken = self.state.data["labels"].setdefault(f"{sg.source}:{sg.key}",
                                                     {"tip": iso_utc(sg.tip_utc), "taken": []})
        label, missed = due_label(sg.tip_utc, now, {t.split(":")[-1] for t in taken["taken"]},
                                  sched["offsets_s"], float(sched["label_tolerance_s"]))
        for m in missed:
            taken["taken"].append(f"missed:{m}")
            self.record.flags_by_rule[f"label_missed:{m}"] += 1
        return label

    def _mark(self, sg: SlateGame, label: SnapshotLabel | None, has_rows: bool) -> None:
        if label and has_rows and label.value in self.cfg.section("schedule")["offsets_s"]:
            self.state.data["labels"].setdefault(f"{sg.source}:{sg.key}", {"tip": iso_utc(sg.tip_utc), "taken": []}
                                                 )["taken"].append(label.value)

    def _keep(self, sg: SlateGame, fetched: datetime, later: list[datetime],
              make_rows: Callable[[SnapshotLabel], list[SnapshotRow]]) -> list[SnapshotRow]:
        """The tier rule for one game seen in a slate sweep. Sweeps store pre-game values only."""
        if sg.state != "pre" or sg.tip_utc is None or sg.tip_utc <= fetched:
            return []
        if sg.is_msu:
            label = SnapshotLabel(self.due(sg, fetched) or SnapshotLabel.SWEEP.value)
            rows = make_rows(label)
            self._mark(sg, label, bool(rows))
            return rows
        key = f"{sg.source}:{sg.key}"
        if key in self.state.data["tierb"] or not tier_b_now(sg.tip_utc, fetched, later):
            return []
        rows = make_rows(SnapshotLabel.SWEEP)
        if rows:
            self.state.data["tierb"][key] = iso_utc(sg.tip_utc)
            self.stats[f"{sg.source}_tier_b_games"] += 1
        return rows

    def known_games(self) -> list[Game]:
        """The registry plus the games a schedule source (ESPN, CBBD) stored for the days around now."""
        now = self.now()
        if self._known and (now - self._known[0]).total_seconds() < 600:
            return self._known[1]
        games = {g.game_id: g for g in self.registry}
        for source in ("espn", "cbbd"):
            for back in range(-2, 3):
                folder = self.root / "games" / source / f"date={(now + timedelta(days=back)).date().isoformat()}"
                for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
                    for raw in path.read_text(encoding="utf-8").splitlines():
                        try:
                            d = json.loads(raw)
                            if d.get("game_id"):
                                games[d["game_id"]] = Game(d["game_id"], int(d.get("season") or 0),
                                                           str(d["home_team_id"]), str(d["away_team_id"]),
                                                           parse_utc(d["tip_utc"]), status=d.get("status", "scheduled"))
                        except (ValueError, KeyError, TypeError):
                            continue
        self._known = (now, list(games.values()))
        return self._known[1]

    def _resolve(self, source: str, key: str, names: list[str], tip: datetime | None, raw_ref: str,
                 queue: list[MatchQueueItem]) -> tuple[dict[str, str | None], str | None]:
        """Team names -> ESPN team IDs (crosswalk), then the game -> ESPN event ID (matching.match_game).
        An event that cannot be matched keeps game_id null, is stored anyway and gets one queue line."""
        m = self.cfg.section("matching")
        for n in names:
            if (source, n) not in self._names:
                self._names[(source, n)] = self.xwalk.lookup(
                    source, name=n, accept_score=float(m["fuzzy_accept_score"]),
                    runner_up_gap=float(m["fuzzy_runner_up_gap"])).espn_team_id
        ids = {n: self._names[(source, n)] for n in names}
        a, b = (list(ids.values()) + [None, None])[:2]
        d = match_game(a, b, self.known_games(), start_utc=tip,
                       candidate_window_s=float(m["candidate_window_s"][source]) if tip else None,
                       auto_accept_s=float(m["auto_accept_s"]))
        if d.game_id is None and f"{source}:{key}" not in self._queued:
            self._queued.add(f"{source}:{key}")
            queue.append(MatchQueueItem(
                source=source, source_event_id=key, raw_ref=raw_ref, team_a_raw=names[0] if names else "",
                team_b_raw=names[1] if len(names) > 1 else "", start_raw=iso_utc(tip) if tip else None,
                candidates=d.candidates, reason=d.reason or MatchReason.NO_CANDIDATE,
                first_seen_utc=iso_utc(self.now())))
        return ids, d.game_id

    # ------------------------------------------------------------------ the three verbs of the loop

    def sweep(self, source: str, plan: Plan | None = None, first: bool = True) -> list[SlateGame]:
        """One slate sweep. `plan` gets the tips found and returns today's sweeps still to come: they decide
        which games take their one tier B snapshot now (default: none to come, so every game not yet tipped).
        `first` adds what is read once a day: yesterday's results and the Michigan State schedule."""
        self._open(source)
        return getattr(self, f"_sweep_{source}")(plan or (lambda tips: []), first)

    def poll(self, sg: SlateGame, label: SnapshotLabel | None) -> str:
        """One call for one Michigan State game: a labelled snapshot, an in-play value (label inplay_1m) or
        the final (label None: the result is stored, no price row). Returns the game's state afterwards."""
        self._open(sg.source)
        sg.state = getattr(self, f"_poll_{sg.source}")(sg, label) or sg.state
        return sg.state

    def backfill(self, source: str, season: int) -> int:
        """Tier A only: what the source still serves for this season's finished Michigan State games,
        one history call per game, once. Rows carry flag `backfilled` and never a live label."""
        self._open(source)
        self._backfilling = True
        try:
            return getattr(self, f"_backfill_{source}")(season)
        finally:
            self._backfilling = False

    # ------------------------------------------------------------------ Kalshi

    def _kalshi_slate(self, params: dict[str, str], job: str) -> list[tuple[kalshi.KalshiGame, datetime, str]]:
        out, cursor = [], ""
        for page in range(int(self.cfg.source("kalshi").get("max_pages", 4))):
            entry, doc = self._get("kalshi", kalshi.EVENTS_URL, {**params, **({"cursor": cursor} if cursor else {})},
                                   f"{job}:{page}")
            if not isinstance(doc, dict):
                break
            fetched = parse_utc(entry.fetched_at_utc)
            out += [(g, fetched, entry.body_path) for g in kalshi.parse_events(doc)]
            cursor = doc.get("cursor") or ""
            if not cursor:
                break
        return out

    def _kalshi_game(self, g: kalshi.KalshiGame, raw_ref: str, queue: list) -> tuple[SlateGame, dict]:
        ids, gid = self._resolve("kalshi", g.event_ticker, g.teams, g.tip_utc, raw_ref, queue)
        return SlateGame("kalshi", g.event_ticker, g.tip_utc, g.state, MSU_TEAM_ID in ids.values(), gid,
                         g.teams, {"markets": [(m["ticker"], m.get("yes_sub_title")) for m in g.markets]}), ids

    def _sweep_kalshi(self, plan: Plan, first: bool) -> list[SlateGame]:
        base = {"series_ticker": kalshi.SERIES, "with_nested_markets": "true", "limit": "200"}
        out: list[SlateGame] = []
        rows, queue, lines = [], [], {}
        slate = self._kalshi_slate({**base, "status": "open", "with_milestones": "true"}, "slate")
        later = plan([g.tip_utc for g, _, _ in slate if g.tip_utc and g.state == "pre"])
        for g, fetched, ref in slate:
            sg, ids = self._kalshi_game(g, ref, queue)
            rows += self._keep(sg, fetched, later,
                               lambda label: kalshi.rows_from_game(g, fetched, ref, label, sg.game_id, ids))
            lines.setdefault(eastern_date(sg.tip_utc or fetched), []).append(self._line(sg, fetched, ref))
            out.append(sg)
        if first:                                             # results of the games settled since yesterday
            since = str(int((self.now() - timedelta(hours=36)).timestamp()))
            for g, fetched, ref in self._kalshi_slate({**base, "status": "settled", "min_close_ts": since}, "results"):
                key = f"kalshi:{g.event_ticker}"
                if g.result is None or key in self.state.data["done"]:
                    continue
                self.state.data["done"][key] = iso_utc(fetched)
                sg, _ = self._kalshi_game(g, ref, [])
                sg.state = "post"
                lines.setdefault(eastern_date(fetched), []).append(self._line(sg, fetched, ref, result=g.result))
                self.stats["kalshi_results"] += 1
        for day, items in sorted(lines.items()):
            self._write_games("kalshi", day, items)
        self.ingest("kalshi", rows, queue=queue)
        return out

    def _poll_kalshi(self, sg: SlateGame, label: SnapshotLabel | None) -> str | None:
        entry, doc = self._get("kalshi", kalshi.event_url(sg.key), {"with_nested_markets": "true"},
                               f"game:{sg.key}:{label.value if label else 'final'}")
        games = kalshi.parse_events(doc) if isinstance(doc, dict) else []
        if not games:
            return None
        g, fetched = games[0], parse_utc(entry.fetched_at_utc)
        open_ = g.state != "post"                             # a single event has no milestone: markets decide
        g.tip_utc = sg.tip_utc
        g.state = "post" if not open_ else ("in" if label == SnapshotLabel.INPLAY_1M else "pre")
        ids, gid = self._resolve("kalshi", sg.key, g.teams, sg.tip_utc, entry.body_path, [])
        rows = kalshi.rows_from_game(g, fetched, entry.body_path, label, gid, ids) if label and open_ else []
        self._mark(sg, label, bool(rows))
        self.ingest("kalshi", rows)
        sg.state = g.state
        self._write_games("kalshi", eastern_date(sg.tip_utc or fetched),
                          [self._line(sg, fetched, entry.body_path, result=g.result)])
        return g.state

    def _backfill_kalshi(self, season: int) -> int:
        src = self.cfg.source("kalshi")
        _, cutoff = self._get("kalshi", kalshi.CUTOFF_URL, {}, "cutoff")
        settled_before = parse_utc(cutoff["market_settled_ts"]) if isinstance(cutoff, dict) and cutoff.get(
            "market_settled_ts") else None
        start = str(int(datetime(season - 1, 11, 1, tzinfo=self.now().tzinfo).timestamp()))
        base = {"series_ticker": kalshi.SERIES, "status": "settled", "limit": "200"}
        tickers, cursor = [], ""
        for page in range(int(src.get("backfill_max_pages", 30))):     # light pages: events without markets
            _, doc = self._get("kalshi", kalshi.EVENTS_URL,
                               {**base, "min_close_ts": start, **({"cursor": cursor} if cursor else {})},
                               f"backfill_list:{page}")
            if not isinstance(doc, dict):
                break
            for ev in doc.get("events") or []:
                names = [n.strip() for n in str(ev.get("title") or "").split(" vs ")]
                if MSU_TEAM_ID in {self.xwalk.lookup("kalshi", name=n).espn_team_id for n in names}:
                    tickers.append(ev["event_ticker"])
            cursor = doc.get("cursor") or ""
            if not cursor:
                break
        tickers = [t for t in tickers if f"kalshi:history:{t}" not in self.state.data["done"]]
        self.stats["kalshi_backfill_msu_events_found"] += len(tickers)
        if not tickers:
            return 0
        entry, doc = self._get("kalshi", kalshi.EVENTS_URL, {
            "tickers": ",".join(tickers), "with_nested_markets": "true", "with_milestones": "true",
            "limit": "200"}, "backfill_games")
        n = 0
        for g in kalshi.parse_events(doc) if isinstance(doc, dict) else []:
            ids, gid = self._resolve("kalshi", g.event_ticker, g.teams, g.tip_utc, entry.body_path, [])
            market = next((m for m in g.markets if ids.get(str(m.get("yes_sub_title"))) == MSU_TEAM_ID), None)
            if market is None:
                continue
            end = kalshi._time(market.get("close_time")) or self.now()
            tip = g.tip_utc or (kalshi._time(market.get("expected_expiration_time")) or end) - timedelta(
                seconds=float(self.cfg.section("schedule")["inplay"]["est_game_length_s"]))
            end = min(end, tip + timedelta(seconds=float(self.cfg.section("schedule")["inplay"]["max_game_length_s"])))
            old = settled_before is not None and end < settled_before
            url = kalshi.hist_candles_url(market["ticker"]) if old else kalshi.candles_url(market["ticker"])
            e2, candles = self._get("kalshi", url, {
                "start_ts": str(int((tip - timedelta(days=1)).timestamp())), "end_ts": str(int(end.timestamp())),
                "period_interval": "1"}, f"history:{g.event_ticker}")
            if not isinstance(candles, dict):
                continue
            fetched = parse_utc(e2.fetched_at_utc)
            rows = kalshi.rows_from_candles(candles, g, market, fetched, e2.body_path, gid, ids)
            n += self.ingest("kalshi", rows)
            self.state.data["done"][f"kalshi:history:{g.event_ticker}"] = iso_utc(fetched)
            self.stats["kalshi_backfill_games"] += 1
            self.stats["kalshi_backfill_rows"] += len(rows)
            sg = SlateGame("kalshi", g.event_ticker, g.tip_utc, "post", True, gid, g.teams)
            self._write_games("kalshi", eastern_date(tip), [self._line(sg, fetched, entry.body_path, result=g.result)])
        return n

    # ------------------------------------------------------------------ Polymarket

    def _poly_game(self, g: polymarket.PolyGame, raw_ref: str, queue: list) -> tuple[SlateGame, dict]:
        ids, gid = self._resolve("polymarket", g.event_id, g.teams, g.tip_utc, raw_ref, queue)
        msu = next((n for n, i in ids.items() if i == MSU_TEAM_ID), None)
        return SlateGame("polymarket", g.event_id, g.tip_utc, g.state, msu is not None, gid, g.teams,
                         {"slug": g.slug, "team": msu, "token": g.token(msu) if msu else None,
                          "market_id": (g.winner_market() or {}).get("id")}), ids

    def _poly_pages(self, url: str, params: dict[str, str], job: str, parse) -> list[tuple]:
        out, cursor = [], ""
        for page in range(int(self.cfg.source("polymarket").get("max_pages", 4))):
            entry, doc = self._get("polymarket", url, {**params, **({"after_cursor": cursor} if cursor else {})},
                                   f"{job}:{page}")
            if not isinstance(doc, dict):
                break
            fetched = parse_utc(entry.fetched_at_utc)
            out += [(g, fetched, entry.body_path) for g in parse(doc)]
            cursor = doc.get("next_cursor") or ""
            if not cursor:
                break
        return out

    def _sweep_polymarket(self, plan: Plan, first: bool) -> list[SlateGame]:
        src, now = self.cfg.source("polymarket"), self.now()
        base = {"tag_id": str(src["tag_id"]), "sports_market_types": "moneyline", "limit": "100"}
        out: dict[str, SlateGame] = {}
        rows, queue, lines = [], [], {}
        slate = self._poly_pages(polymarket.MARKETS_URL, {
            **base, "closed": "false", "end_date_min": _iso_z(now - timedelta(seconds=300)),
            "end_date_max": _iso_z(now + timedelta(seconds=float(src["slate_ahead_s"])))},
            "slate", polymarket.games_from_markets)
        found = []
        if first:                                             # Michigan State games listed further ahead
            found = self._poly_pages(polymarket.EVENTS_URL, {
                "series_id": str(src["series_id"]), "closed": "false", "title_search": src["msu_title_search"],
                "limit": "10"}, "msu_schedule", polymarket.games_from_events)
        for g, fetched, _ in slate + found:
            if g.state == "pre" and g.tip_utc and g.tip_utc <= fetched:
                g.state = "in"                                # listed as open after its tip: not pre-game
        later = plan([g.tip_utc for g, _, _ in slate if g.tip_utc and g.state == "pre"])
        for g, fetched, ref in found + slate:                 # the full Michigan State events first
            if g.event_id in out:
                continue
            sg, ids = self._poly_game(g, ref, queue)
            types = ("moneyline", "spreads", "totals") if sg.is_msu else ("moneyline",)
            rows += self._keep(sg, fetched, later, lambda label: polymarket.rows_from_game(
                g, fetched, ref, label, sg.game_id, ids, types))
            lines.setdefault(eastern_date(sg.tip_utc or fetched), []).append(self._line(sg, fetched, ref))
            out[sg.key] = sg
        if first:                                             # results of yesterday's games
            done = self._poly_pages(polymarket.MARKETS_URL, {
                **base, "closed": "true", "end_date_min": _iso_z(now - timedelta(hours=36)),
                "end_date_max": _iso_z(now)}, "results", polymarket.games_from_markets)
            for g, fetched, ref in done:
                key = f"polymarket:{g.event_id}"
                if g.result is None or key in self.state.data["done"]:
                    continue
                self.state.data["done"][key] = iso_utc(fetched)
                sg, _ = self._poly_game(g, ref, [])
                sg.state = "post"
                lines.setdefault(eastern_date(g.tip_utc or fetched), []).append(
                    self._line(sg, fetched, ref, result=g.result, score=g.score))
                self.stats["polymarket_results"] += 1
        for day, items in sorted(lines.items()):
            self._write_games("polymarket", day, items)
        self.ingest("polymarket", rows, queue=queue)
        return list(out.values())

    def _poll_polymarket(self, sg: SlateGame, label: SnapshotLabel | None) -> str | None:
        if label == SnapshotLabel.INPLAY_1M:                  # one number per minute; the full game is 210 KB
            if not sg.ref.get("token"):
                return None
            entry, doc = self._get("polymarket", polymarket.MIDPOINT_URL, {"token_id": sg.ref["token"]},
                                   f"inplay:{sg.key}")
            if entry is None or doc is None:
                return None
            g = polymarket.PolyGame(sg.key, sg.ref.get("slug", ""), "", _season(sg.tip_utc), sg.tip_utc, "in",
                                    sg.names, [{"id": sg.ref.get("market_id"), "sportsMarketType": "moneyline"}])
            fetched = parse_utc(entry.fetched_at_utc)
            self.ingest("polymarket", polymarket.row_from_midpoint(
                doc, g, sg.ref["team"], fetched, entry.body_path, label, sg.game_id, {sg.ref["team"]: MSU_TEAM_ID}))
            return "in"
        entry, doc = self._get("polymarket", polymarket.event_url(sg.ref["slug"]), {},
                               f"game:{sg.key}:{label.value if label else 'final'}")
        games = polymarket.games_from_events(doc) if isinstance(doc, dict) else []
        if not games:
            return None
        g, fetched = games[0], parse_utc(entry.fetched_at_utc)
        ids, gid = self._resolve("polymarket", sg.key, g.teams, g.tip_utc, entry.body_path, [])
        win = g.winner_market() or {}
        sg.ref.update(market_id=win.get("id"), token=g.token(sg.ref.get("team") or ""))
        rows = polymarket.rows_from_game(g, fetched, entry.body_path, label, gid, ids,
                                         ("moneyline", "spreads", "totals")) if label and g.state != "post" else []
        self._mark(sg, label, bool(rows))
        self.ingest("polymarket", rows)
        sg.state = g.state
        self._write_games("polymarket", eastern_date(sg.tip_utc or fetched),
                          [self._line(sg, fetched, entry.body_path, result=g.result, score=g.score)])
        return g.state

    def _backfill_polymarket(self, season: int) -> int:
        src, now = self.cfg.source("polymarket"), self.now()
        found = self._poly_pages(polymarket.EVENTS_URL, {
            "series_id": str(src["series_id"]), "closed": "true", "title_search": src["msu_title_search"],
            "start_time_min": _iso_z(datetime(season - 1, 11, 1, tzinfo=now.tzinfo)), "limit": "50"},
            "backfill_games", polymarket.games_from_events)
        n = 0
        for g, fetched0, ref in found:
            sg, ids = self._poly_game(g, ref, [])
            key = f"polymarket:history:{g.event_id}"
            if not sg.is_msu or g.tip_utc is None or not sg.ref.get("token") or key in self.state.data["done"]:
                continue
            self.stats["polymarket_backfill_msu_events_found"] += 1
            inplay = self.cfg.section("schedule")["inplay"]
            end = g.tip_utc + timedelta(seconds=float(inplay["max_game_length_s"]))
            start = g.tip_utc - timedelta(days=1)
            fine = now - start < timedelta(days=float(src["minute_history_days"]))
            entry, doc = self._get("polymarket", polymarket.PRICES_URL, {
                "token_id": sg.ref["token"], "start": str(int(start.timestamp())), "end": str(int(end.timestamp())),
                "bucket_seconds": "60" if fine else "300"}, f"history:{g.event_id}")
            if not isinstance(doc, dict):
                continue
            fetched = parse_utc(entry.fetched_at_utc)
            rows = polymarket.rows_from_history(doc, g, sg.ref["team"], fetched, entry.body_path, sg.game_id, ids)
            n += self.ingest("polymarket", rows)
            self.state.data["done"][key] = iso_utc(fetched)
            self.stats["polymarket_backfill_games"] += 1
            self.stats["polymarket_backfill_rows"] += len(rows)
            sg.state = "post"
            self._write_games("polymarket", eastern_date(g.tip_utc),
                              [self._line(sg, fetched0, ref, result=g.result, score=g.score)])
        return n

    # ------------------------------------------------------------------ ESPN (gated off; see sources/espn.py)

    def _espn_game(self, ev: espn.EspnEvent, raw_ref: str, queue: list) -> SlateGame:
        """ESPN's event ID is the game key itself; the registry is the cross-check. An event that collides
        with a different registry game is stored unmatched and queued for review."""
        m = self.cfg.section("matching")
        d = match_game(ev.home_id, ev.away_id, self.registry, start_utc=ev.tip_utc,
                       candidate_window_s=float(m["candidate_window_s"]["espn"]),
                       auto_accept_s=float(m["auto_accept_s"]))
        gid: str | None = ev.event_id
        if d.candidates and d.game_id != ev.event_id and ev.event_id not in d.candidates:
            gid = None
            queue.append(MatchQueueItem(
                source="espn", source_event_id=ev.event_id, raw_ref=raw_ref, team_a_raw=ev.home_name or ev.home_id,
                team_b_raw=ev.away_name or ev.away_id, start_raw=iso_utc(ev.tip_utc), candidates=d.candidates,
                reason=d.reason or MatchReason.SOURCE_EVENT_ID_CHANGED, first_seen_utc=iso_utc(self.now())))
        return SlateGame("espn", ev.event_id, ev.tip_utc, ev.state, ev.involves_msu, gid,
                         [ev.home_name, ev.away_name],
                         {"event": {**{k: v for k, v in asdict(ev).items() if k != "odds"},
                                    "tip_utc": iso_utc(ev.tip_utc)}})

    @staticmethod
    def _ev(sg: SlateGame) -> espn.EspnEvent:
        d = dict(sg.ref["event"])
        return espn.EspnEvent(**{**d, "tip_utc": parse_utc(d["tip_utc"])})

    def _espn_line(self, sg: SlateGame, fetched: datetime, raw_ref: str) -> dict:
        ev = self._ev(sg)
        return self._line(sg, fetched, raw_ref, season=ev.season, home_team_id=ev.home_id,
                          away_team_id=ev.away_id, status=ev.status, period=ev.period, clock_s=ev.clock_s,
                          display_clock=ev.display_clock, home_score=ev.home_score, away_score=ev.away_score,
                          neutral_site=ev.neutral_site)

    def _espn_board(self, day: date, plan: Plan, only_msu: bool, label: SnapshotLabel | None,
                    lines_only: bool = False) -> list[SlateGame]:
        """One scoreboard call: every Division I game of the date."""
        want_odds = self.cfg.source("espn").get("mode") == "schedule_and_odds" and not lines_only
        entry, doc = self._get("espn", espn.SCOREBOARD_URL,
                               {"dates": f"{day:%Y%m%d}", "groups": espn.D1_GROUP, "limit": "500"},
                               f"scoreboard:{day.isoformat()}")
        if not isinstance(doc, dict):
            return []
        fetched = parse_utc(entry.fetched_at_utc)
        events, skipped = espn.parse_events(doc)
        if skipped:
            self.record.notes.append(f"espn scoreboard {day}: {skipped} entries unreadable")
        out, rows, games, queue = [], [], {}, []
        later = plan([ev.tip_utc for ev in events if ev.state == "pre"])
        for ev in events:
            sg = self._espn_game(ev, entry.body_path, queue)
            out.append(sg)
            if sg.game_id:
                games[sg.game_id] = ev.to_game()
            if not want_odds or (only_msu and not sg.is_msu):
                continue
            make = lambda lab, ev=ev, sg=sg: espn.rows_from_scoreboard(ev, fetched, entry.body_path, lab, sg.game_id)
            if label is not None and sg.is_msu and ev.state == "in":
                rows += make(label)                           # the in-play poll of a Michigan State game
            elif label is None:
                rows += self._keep(sg, fetched, later, make)
        self._write_games("espn", day, [self._espn_line(sg, fetched, entry.body_path)
                                        for sg in out if not only_msu or sg.is_msu])
        self.ingest("espn", rows, games, queue)
        return out

    def _sweep_espn(self, plan: Plan, first: bool) -> list[SlateGame]:
        today = eastern_date(self.now())
        out = self._espn_board(today, plan, False, None)
        if first:
            done = self.state.data["sweeps"].setdefault(f"espn:finals:{today - timedelta(days=1)}", {})
            if not done:                                      # yesterday's finals: one call for the date, once
                self._espn_board(today - timedelta(days=1), lambda tips: [], False, None, lines_only=True)
                done["at"] = iso_utc(self.now())
            entry, doc = self._get("espn", espn.team_schedule_url(), {"season": str(_season(self.now()))},
                                   "msu_schedule")
            if isinstance(doc, dict):                         # Michigan State games beyond today's slate
                have = {g.key for g in out}
                out += [self._espn_game(ev, entry.body_path, []) for ev in espn.parse_events(doc)[0]
                        if ev.state == "pre" and ev.event_id not in have]
        return out

    def _poll_espn(self, sg: SlateGame, label: SnapshotLabel | None) -> str | None:
        ev = self._ev(sg)
        if label == SnapshotLabel.INPLAY_1M:                  # game clock and score come with the scoreboard
            seen = [g for g in self._espn_board(eastern_date(ev.tip_utc), lambda tips: [], True, label)
                    if g.key == sg.key]
            if seen:
                sg.ref = seen[0].ref
            return seen[0].state if seen else None
        if self.cfg.source("espn").get("mode") != "schedule_and_odds":
            return None
        reported = label is None
        entry, doc = self._get("espn", espn.event_odds_url(ev.event_id), {"limit": "100"},
                               f"odds:{ev.event_id}:{'reported' if reported else label.value}")
        if not isinstance(doc, dict):
            return None
        fetched = parse_utc(entry.fetched_at_utc)
        if reported:
            ev.state = "post"
        rows, _ = espn.rows_from_core_odds(doc, ev, fetched, entry.body_path, label or SnapshotLabel.CLOSE_REPORTED,
                                           sg.game_id, reported)
        self._mark(sg, label, bool(rows))
        self.ingest("espn", rows, {sg.game_id: ev.to_game()} if sg.game_id and fetched <= ev.tip_utc or reported
                    and sg.game_id else {})
        if reported:
            has_close = any(r.snapshot_label == SnapshotLabel.CLOSE_REPORTED for r in rows)
            self.stats["espn_backfill_games_with_close"] += has_close
            self.stats["espn_backfill_games_without_close"] += not has_close
        return "post" if reported else None

    def _backfill_espn(self, season: int) -> int:
        if self.cfg.source("espn").get("mode") != "schedule_and_odds":
            raise SourceDisabled("espn mode is not schedule_and_odds: odds may not be read")
        entry, doc = self._get("espn", espn.team_schedule_url(), {"season": str(season)}, f"msu_schedule:{season}")
        if not isinstance(doc, dict):
            return 0
        fetched = parse_utc(entry.fetched_at_utc)
        before = len(self.pending)
        queue: list[MatchQueueItem] = []
        games = [self._espn_game(ev, entry.body_path, queue) for ev in espn.parse_events(doc)[0]]
        self._write_games("espn", fetched.date(), [self._espn_line(sg, fetched, entry.body_path) for sg in games])
        self.ingest("espn", [], queue=queue)
        for sg in games:
            key = f"espn:history:{sg.key}"
            if sg.state == "post" and self._ev(sg).status == "final" and key not in self.state.data["done"]:
                self._poll_espn(sg, None)
                self.state.data["done"][key] = iso_utc(self.now())
        return len(self.pending) - before

    # ------------------------------------------------------------------ CBBD (needs CBBD_API_KEY)

    def _cbbd_games(self, start: datetime, end: datetime, season: int | None = None) -> dict[str, Game]:
        """CBBD game id -> Game (ESPN event ID from `sourceId`), kept in a private cache file. /games is read
        only when asked for a window (the back-fill, and once per `games_refresh_s` for the days ahead)."""
        path = self.root / "state" / "cbbd_games.json"
        try:
            cache = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cache = {"fetched_at_utc": None, "games": {}}
        src = self.cfg.source("cbbd")
        params = {"startDateRange": _iso_z(start), "endDateRange": _iso_z(end)}
        if season:
            params["season"] = str(season)
        entry, doc = self._get("cbbd", src["base_url"] + "/games", params, "games")
        if isinstance(doc, list):
            if len(doc) >= CBBD_ROW_CAP:
                self.record.notes.append(f"cbbd games: {len(doc)} rows, the window is truncated; use a shorter one")
            gmap, _ = cbbd.game_map(doc, cbbd.team_map(self._cbbd_teams(src["base_url"])))
            for cid, g in gmap.items():
                cache["games"][cid] = {"game_id": g.game_id, "season": g.season, "home": g.home_team_id,
                                       "away": g.away_team_id, "tip": iso_utc(g.scheduled_tip_utc), "status": g.status,
                                       "home_score": g.home_score, "away_score": g.away_score}
            cache["fetched_at_utc"] = entry.fetched_at_utc
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(cache), encoding="utf-8")
        return self._cbbd_cached()

    def _cbbd_cached(self) -> dict[str, Game]:
        try:
            cache = json.loads((self.root / "state" / "cbbd_games.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {cid: Game(d["game_id"], d["season"], d["home"], d["away"], parse_utc(d["tip"]), status=d["status"],
                          home_score=d["home_score"], away_score=d["away_score"]) for cid, d in cache["games"].items()}

    def _cbbd_lines(self, start: datetime, end: datetime, plan: Plan, gmap: dict[str, Game],
                    season: int | None = None) -> list[SlateGame]:
        """ONE /lines call for a time window, every game in it. Finished games give the reported open and
        close (flag `backfilled`); a game not yet played gives the value at the pull, kept by the tier rule."""
        src = self.cfg.source("cbbd")
        params = {"startDateRange": _iso_z(start), "endDateRange": _iso_z(end)}
        if season:
            params["season"] = str(season)
        entry, lines_doc = self._get("cbbd", src["base_url"] + "/lines", params, "lines")
        if not isinstance(lines_doc, list):
            return []
        if len(lines_doc) >= CBBD_ROW_CAP:
            self.record.notes.append(f"cbbd lines: {len(lines_doc)} rows, the window is truncated; use a shorter one")
        fetched = parse_utc(entry.fetched_at_utc)
        tmap = cbbd.team_map(self._cbbd_teams(src["base_url"]))
        for gl in lines_doc:                                  # a final score in the lines row closes the game
            g = gmap.get(str(gl.get("gameId")))
            if g is not None and g.home_score is None and gl.get("homeScore") is not None:
                g.home_score, g.away_score, g.status = cbbd._int(gl.get("homeScore")), cbbd._int(gl.get("awayScore")), "final"
        rows = cbbd.parse_lines(lines_doc, gmap, tmap, fetched, entry.body_path)
        queue = self._match_cbbd(lines_doc, gmap, tmap, rows, entry.body_path)
        listed = {str(gl.get("gameId")) for gl in lines_doc}
        out: dict[str, SlateGame] = {}
        by_day: dict[date, list[dict]] = {}
        later = plan([g.scheduled_tip_utc for c, g in gmap.items() if c in listed and g.scheduled_tip_utc > fetched])
        for cbbd_id in sorted(listed & set(gmap)):
            g = gmap[cbbd_id]
            done = g.status in cbbd.FINAL or g.home_score is not None
            sg = SlateGame("cbbd", cbbd_id, g.scheduled_tip_utc, "post" if done else "pre",
                           MSU_TEAM_ID in g.team_pair, g.game_id)
            out[cbbd_id] = sg
            by_day.setdefault(eastern_date(g.scheduled_tip_utc), []).append(self._line(
                sg, fetched, entry.body_path, season=g.season, home_team_id=g.home_team_id,
                away_team_id=g.away_team_id, status=g.status, home_score=g.home_score, away_score=g.away_score))
        for day, lines in sorted(by_day.items()):
            self._write_games("cbbd", day, lines)
        keep: list[SnapshotRow] = []
        chosen: dict[str, SnapshotLabel | None] = {}
        for r in rows:
            sg = out.get(r.source_event_id)
            if r.observed_post_event:
                r.flag("backfilled")                          # the reported close and open of a finished game
                if sg is not None and r.snapshot_label == SnapshotLabel.CLOSE_REPORTED:
                    self.stats["cbbd_games_with_reported_close"] += r.source_event_id not in chosen
                    self.stats["cbbd_msu_games_with_reported_close"] += sg.is_msu and r.source_event_id not in chosen
                    chosen[r.source_event_id] = None
            elif sg is not None:
                if r.source_event_id not in chosen:
                    picked = self._keep(sg, fetched, later, lambda lab: [lab])
                    chosen[r.source_event_id] = picked[0] if picked else None
                if chosen[r.source_event_id] is None:
                    continue
                if r.snapshot_label == SnapshotLabel.SWEEP:
                    r.snapshot_label = chosen[r.source_event_id]
            if r.market.is_spread and not src.get("spread_sign_verified"):
                r.flag("spread_sign_unverified")
            keep.append(r)
        self.ingest("cbbd", keep, {g.game_id: g for g in gmap.values()}, queue)
        return list(out.values())

    def _sweep_cbbd(self, plan: Plan, first: bool) -> list[SlateGame]:
        """At most one small call per game day: /lines for yesterday's finished games (reported close and
        score) and today's games. /games is read again only every `games_refresh_s`, for the days ahead."""
        src, now = self.cfg.source("cbbd"), self.now()
        back, ahead = timedelta(seconds=float(src["window_back_s"])), timedelta(seconds=float(src["window_ahead_s"]))
        gmap = self._cbbd_cached()
        try:
            age = (now - parse_utc(json.loads((self.root / "state" / "cbbd_games.json").read_text())["fetched_at_utc"])
                   ).total_seconds()
        except (OSError, ValueError, KeyError, TypeError):
            age = None
        covered = max((g.scheduled_tip_utc for g in gmap.values()), default=now - back) >= now + ahead
        if age is None or (not covered and age >= float(src["games_min_refresh_s"])):
            # the cached schedule ends before the games of the next day: read the days ahead (about weekly)
            gmap = self._cbbd_games(now - back, now + timedelta(seconds=float(src["games_refresh_s"])) + ahead)
            covered = True
        if covered and not any(now - back <= g.scheduled_tip_utc <= now + ahead for g in gmap.values()):
            self.stats["cbbd_sweeps_skipped_no_games"] += 1    # a day without games: no call
            return []
        return self._cbbd_lines(now - back, now + ahead, plan, gmap)

    def _poll_cbbd(self, sg: SlateGame, label: SnapshotLabel | None) -> str | None:
        return None                # no per-game calls: the monthly allowance is shared (owner, 4 Dec 2026)

    def _backfill_cbbd(self, season: int) -> int:
        """Closing and opening lines of every game of the season so far, in windows of `backfill_window_days`
        (the API cuts a response at 3,000 rows): one /games and one /lines call per window."""
        src, now = self.cfg.source("cbbd"), self.now()
        before = len(self.pending)
        start = datetime(season - 1, 11, 1, tzinfo=now.tzinfo)
        while start < now:
            end = min(start + timedelta(days=float(src["backfill_window_days"])), now)
            key = f"cbbd:history:{_iso_z(start)}"
            if key not in self.state.data["done"]:
                gmap = self._cbbd_games(start, end, season)
                self._cbbd_lines(start, end, lambda tips: [], gmap, season)
                if end < now:                                 # a closed window is never asked again
                    self.state.data["done"][key] = iso_utc(now)
            start = end
        day = slate_day(now, int(self.cfg.section("schedule")["sweeps"]["morning_hour_et"]))
        plan = self.state.data["sweeps"].setdefault(f"cbbd:{day.isoformat()}", {"done": [], "planned": []})
        if not plan["done"]:                                  # the back-fill read today's window too:
            plan["done"].append(iso_utc(now))                 # no separate sweep for this slate day
        return len(self.pending) - before

    def _cbbd_teams(self, base: str) -> list[dict]:
        """The CBBD team list (CBBD team id -> ESPN team id), read once and reused for 30 days."""
        path = self.root / "state" / "cbbd_teams.json"
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if parse_utc(doc["fetched_at_utc"]) > self.now() - timedelta(days=30):
                return doc["teams"]
        except (OSError, ValueError, KeyError):
            pass
        entry, teams = self._get("cbbd", base + "/teams", {}, "teams")
        if not isinstance(teams, list):
            return []
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"fetched_at_utc": entry.fetched_at_utc, "teams": teams}), encoding="utf-8")
        return teams

    def _match_cbbd(self, lines_doc: list[dict], gmap: dict[str, Game], tmap: dict[str, str],
                    rows: list[SnapshotRow], raw_ref: str) -> list[MatchQueueItem]:
        """Lines whose game has no ESPN ID from /games: try the registry, else queue (rows stay, unmatched)."""
        m = self.cfg.section("matching")
        queue: list[MatchQueueItem] = []
        for gl in lines_doc:
            cbbd_id = str(gl.get("gameId"))
            if cbbd_id in gmap:
                continue
            home, away = tmap.get(str(gl.get("homeTeamId"))), tmap.get(str(gl.get("awayTeamId")))
            try:
                start = parse_utc(gl["startDate"])
            except (KeyError, TypeError, ValueError, AttributeError):
                start = None
            d = match_game(home, away, self.registry, start_utc=start,
                           candidate_window_s=float(m["candidate_window_s"]["cbbd"]) if start else None,
                           auto_accept_s=float(m["auto_accept_s"]))
            if d.game_id:
                for r in rows:
                    if r.source_event_id == cbbd_id:
                        r.game_id = d.game_id
                continue
            reason = d.reason if d.reason in (MatchReason.TEAM_UNMAPPED, MatchReason.MULTIPLE_CANDIDATES,
                                              MatchReason.TIME_DIFF_GT_TOLERANCE) else MatchReason.NULL_SOURCE_ID
            queue.append(MatchQueueItem(
                source="cbbd", source_event_id=cbbd_id, raw_ref=raw_ref, team_a_raw=str(gl.get("homeTeam") or ""),
                team_b_raw=str(gl.get("awayTeam") or ""), start_raw=gl.get("startDate"), candidates=d.candidates,
                reason=reason, first_seen_utc=iso_utc(self.now())))
        return queue


def _iso_z(dt: datetime) -> str:
    return parse_utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")


def _season(dt: datetime | None) -> int:
    return 0 if dt is None else dt.year + (1 if dt.month >= 7 else 0)


def _max_age(cache_control: str | None) -> int:
    for part in (cache_control or "").split(","):
        name, _, value = part.strip().partition("=")
        if name.lower() == "max-age" and value.strip().isdigit():
            return int(value)
    return 0
