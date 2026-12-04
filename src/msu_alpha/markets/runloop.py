"""The `run` loop: for every source that may be called now, the fewest requests that give what is needed.

Per source and slate day (config/markets.yaml `schedule`):
- at most `sweeps.max_per_day` sweeps of the whole slate: the first when the slate day starts (or when the
  loop starts), then about one hour before the first tip and shortly before the largest batch of tips; no
  further sweep on a day without games;
- Michigan State games: a labelled snapshot at t-24h, t-1h and close, one poll every `inplay.interval_s`
  from the tip until a source reports the final (never longer than `inplay.max_game_length_s`), the final;
- a request budget per source and day (`sources.<name>.budget`); when it is used the source stops for the
  day and the log says so.

Kept alive by launchd (tools/markets/). It needs the Mac to be awake: nothing is polled while the Mac
sleeps. Every cycle writes a heartbeat; when a cycle comes later than it was due, the loop writes a GAP line
to logs/collector.log and to logs/gaps.jsonl, so a missing stretch is visible, never silent.

One run record (counts only, with requests per source) per loop run and UTC day, under {root}/run_records/:
the loop never writes into the git repository. Parsed rows wait in memory for at most `schedule.flush_s`;
raw bodies are on disk before parsing, so a crash loses no response.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import signal
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from . import COLLECTOR_VERSION
from .cadence import Wake, detect_gap, in_play, next_slate_start, plan_sweeps, slate_day
from .collector import SOURCES, Collector, SlateGame, SourceStopped
from .config import DEFAULT_PATH, MarketsConfig, SourceDisabled
from .http import RequestRefused, Transport, urllib_transport
from .models import SnapshotLabel
from .store import ensure_private
from .timeutil import iso_utc, parse_utc, utc_now


def _short(path: Path) -> str:
    """A path for the log, relative to the home folder (no user name in log lines)."""
    try:
        return "~/" + str(Path(path).resolve().relative_to(Path.home().resolve()))
    except ValueError:
        return str(path)


def setup_logging(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("msu_alpha.markets")
    log.setLevel(logging.INFO)
    wanted = str(log_dir / "collector.log")
    for h in list(log.handlers):
        if getattr(h, "baseFilename", wanted) != wanted:
            log.removeHandler(h)
    if not any(getattr(h, "baseFilename", None) == wanted for h in log.handlers):
        fmt = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%S")
        fmt.converter = time.gmtime
        handler = logging.handlers.RotatingFileHandler(wanted, maxBytes=5_000_000, backupCount=5, encoding="utf-8")
        handler.setFormatter(fmt)
        log.addHandler(handler)
        if sys.stderr.isatty():
            stream = logging.StreamHandler()
            stream.setFormatter(fmt)
            log.addHandler(stream)
    return log


class Loop:
    def __init__(self, config_path: str | Path | None = None, *, transport: Transport = urllib_transport,
                 sleep: Callable[[float], None] = time.sleep, now: Callable[[], datetime] = utc_now):
        self.config_path = Path(config_path) if config_path else DEFAULT_PATH
        self.transport, self.sleep, self.now = transport, sleep, now
        self.cfg = MarketsConfig.load_for_host(self.config_path)
        self.root = ensure_private(self.cfg.storage_root())
        self.log = setup_logging(self.root / "logs")
        self.beat_path = self.root / "state" / "heartbeat.json"
        self.collector: Collector | None = None
        self.msu: dict[str, SlateGame] = {}            # Michigan State games being followed, by source:key
        self.polled: dict[str, datetime] = {}          # last in-play poll per game
        self.last_flush = now()
        self.reasons: dict[str, str] = {}
        self.stamp: tuple = ()
        self.cycle_no = 0
        self.stop = False

    # ------------------------------------------------------------------ one cycle

    def cycle(self) -> Wake:
        t = self.now()
        self._reload(t)
        self._report_gap(t)
        col = self.collector
        assert col is not None
        with col.state.locked():                           # a command run by hand may have changed the state
            return self._cycle(col, t)

    def _cycle(self, col: Collector, t: datetime) -> Wake:
        before = dict(col.record.requests_by_source)
        active = []
        for name in SOURCES:
            ok, reason = self.cfg.activity(name)
            stop = col.stopped(name)
            if ok and stop:
                ok, reason = False, f"STOPPED since {stop['at_utc']}: {stop['reason']}"
            if self.reasons.get(name) != reason:
                (self.log.error if stop else self.log.info)("source %s: %s", name, reason)
                self.reasons[name] = reason
            if ok:
                active.append(name)
        for name in active:
            try:
                self._source(name, t)
            except SourceStopped as e:
                self.log.error("STOPPED %s. Not called again until the stop ends or a person runs `resume`.", e)
            except (SourceDisabled, RequestRefused) as e:
                self.log.error("refused before any request: %s", e)
            except Exception:                              # one bad cycle must not end the loop
                self.log.exception("cycle %d: %s failed; the raw responses are kept", self.cycle_no, name)
        sched = self.cfg.section("schedule")
        pending = len(col.pending)
        if pending and (self.now() - self.last_flush).total_seconds() >= float(sched["flush_s"]) or pending > 20000:
            self._flush()
        wake = self._next_wake(self.now(), active)
        self.cycle_no += 1
        made = {s: n - before.get(s, 0) for s, n in col.record.requests_by_source.items() if n - before.get(s, 0)}
        today = {s: f"{col.calls_today(s)}/{col.allowance.get(s, col.budget(s))}" for s in active}
        self.log.info("cycle %d: active=%s requests=%s today/budget=%s rows_waiting=%d next in %.0f s (%s)",
                      self.cycle_no, ",".join(active) or "none", made or 0, today, len(col.pending),
                      wake.seconds, wake.reason)
        self._beat(wake)
        return wake

    def _source(self, name: str, t: datetime) -> None:
        col, sched = self.collector, self.cfg.section("schedule")
        sweeps = sched["sweeps"]
        day = slate_day(t, int(sweeps["morning_hour_et"]))
        plan = col.state.data["sweeps"].setdefault(f"{name}:{day.isoformat()}", {"done": [], "planned": []})
        mine = [g for k, g in self.msu.items() if g.source == name]
        near = [g for g in mine if g.tip_utc and timedelta(hours=-4) < g.tip_utc - t < timedelta(hours=26)]
        col.allowance[name] = col.budget(name, game_day=plan.get("game_day", True), msu_games=len(near))

        # 1. slate sweeps: the first of the slate day, then the planned ones, never more than max_per_day
        sweeps = {**sweeps, "max_per_day": int(self.cfg.source(name).get("sweeps_per_day", sweeps["max_per_day"]))}
        first = not plan["done"]
        todo = [parse_utc(x) for x in plan["planned"]][max(len(plan["done"]) - 1, 0):]
        if (first or (todo and t >= todo[0])) and len(plan["done"]) < int(sweeps["max_per_day"]):
            overdue = max(1, sum(1 for x in todo if x <= t))     # sweeps missed in a gap are not made up: one now
            plan["done"] += [iso_utc(t)] * (1 if first else overdue)
            todo = todo[overdue - 1:] if not first else todo
            col.state.save()                                # written first: a restart cannot repeat the sweep

            def later(tips: list[datetime]) -> list[datetime]:
                """Sweeps still to come: today's planned ones and the first sweep of the next slate day."""
                upcoming = todo[1:]
                if first:
                    todays = [x for x in tips if slate_day(x, int(sweeps["morning_hour_et"])) == day]
                    plan["planned"] = [iso_utc(x) for x in plan_sweeps(t, todays, sweeps)]
                    plan["game_day"] = bool(todays)
                    upcoming = [parse_utc(x) for x in plan["planned"]]
                return upcoming + [next_slate_start(t, int(sweeps["morning_hour_et"]))]

            try:
                games = col.sweep(name, later, first)
            except OSError:                                 # no answer (network down): the sweep is tried again
                del plan["done"][-(1 if first else overdue):]
                col.state.save()
                raise
            for g in games:                                 # games to follow (not for a slate-only source)
                if not self.cfg.source(name).get("tier_a", True):
                    break
                if g.is_msu and g.state != "post" and g.tip_utc and g.tip_utc - t < timedelta(days=4):
                    self.msu[f"{name}:{g.key}"] = g
            self._remember()
            self.log.info("%s sweep %d of slate day %s: %d games listed, %d Michigan State, later sweeps %s",
                          name, len(plan["done"]), day, len(games), sum(g.is_msu for g in games),
                          plan["planned"][len(plan["done"]) - 1:] or "none")

        # 2. Michigan State games: labelled snapshots, in-play polls, the final
        inplay = sched["inplay"]
        for key, g in [(k, g) for k, g in self.msu.items() if g.source == name]:
            if g.tip_utc is None:
                continue
            if t < g.tip_utc:
                label = col.due(g, t)
                if label:
                    col.poll(g, SnapshotLabel(label))
                    self.log.info("%s Michigan State game %s: snapshot %s", name, g.key, label)
            elif g.state != "post" and not self._over(g, t, float(inplay["max_game_length_s"])):
                last = self.polled.get(key)
                if last is None or (t - last).total_seconds() >= float(inplay["interval_s"]) - 1.0:
                    self.polled[key] = t
                    if col.poll(g, SnapshotLabel.INPLAY_1M) == "post":
                        self.log.info("%s Michigan State game %s: final seen, in-play polling stops", name, g.key)
            elif not g.ref.get("final_done"):
                g.ref["final_done"] = True                  # once: the result (and the score where given)
                g.state = "post"
                col.poll(g, None)
                self.log.info("%s Michigan State game %s: final stored", name, g.key)
            self._remember()
        self.msu = {k: g for k, g in self.msu.items()
                    if not (g.tip_utc and g.ref.get("final_done") and t - g.tip_utc > timedelta(hours=12))}

    def _over(self, g: SlateGame, t: datetime, max_len: float) -> bool:
        """The game is over when any source following the same tip says so, or after the hard limit."""
        same = [o for o in self.msu.values() if o.tip_utc and abs((o.tip_utc - g.tip_utc).total_seconds()) < 5400]
        return any(o.state == "post" for o in same) or not in_play(g.tip_utc, g.state, t, max_len)

    def _next_wake(self, t: datetime, active: list[str]) -> Wake:
        sched = self.cfg.section("schedule")
        best = Wake(float(sched["idle_s"]), "idle")
        col = self.collector
        for name in active:
            day = slate_day(t, int(sched["sweeps"]["morning_hour_et"]))
            plan = col.state.data["sweeps"].get(f"{name}:{day.isoformat()}") or {"done": [], "planned": []}
            for x in plan["planned"][max(len(plan["done"]) - 1, 0):][:1]:
                wait = (parse_utc(x) - t).total_seconds()
                if 0 < wait < best.seconds:
                    best = Wake(wait, f"sweep:{name}")
        for g in self.msu.values():
            if g.source not in active or g.tip_utc is None:
                continue
            if g.tip_utc <= t and g.state != "post" and not self._over(g, t, float(sched["inplay"]["max_game_length_s"])):
                if float(sched["inplay"]["interval_s"]) < best.seconds:
                    best = Wake(float(sched["inplay"]["interval_s"]), "msu_inplay")
                continue
            taken = {x.split(":")[-1] for x in col.state.data["labels"].get(f"{g.source}:{g.key}", {}).get("taken", [])}
            for label, off in list(sched["offsets_s"].items()) + [("tip", 0)]:
                wait = (g.tip_utc + timedelta(seconds=off) - t).total_seconds()
                if label not in taken and 0 < wait < best.seconds:
                    best = Wake(wait, f"label:{label}:{g.source}")
        return Wake(max(best.seconds, 1.0), best.reason)

    def _remember(self) -> None:
        """Michigan State games being followed are kept in the state file: a restart resumes them."""
        self.collector.state.data["msu"] = {
            k: {"source": g.source, "key": g.key, "tip": iso_utc(g.tip_utc) if g.tip_utc else None, "state": g.state,
                "game_id": g.game_id, "names": g.names, "ref": g.ref} for k, g in self.msu.items()}
        self.collector.state.save()

    def _reload(self, t: datetime) -> None:
        """Re-read the configuration when a file changed, and start a new run record on a new UTC day."""
        stamp = tuple(p.stat().st_mtime_ns if p.exists() else 0 for p in (self.config_path, self.root / "host.yaml"))
        changed = stamp != self.stamp
        if changed:
            self.cfg = MarketsConfig.load_for_host(self.config_path)
            if self.stamp:
                self.log.info("configuration changed: re-read")
            self.stamp = stamp
        if self.collector is None or changed or self.collector.record.started_utc[:10] != f"{t:%Y-%m-%d}":
            if self.collector is not None:
                self._flush()
            self.collector = Collector(self.cfg, transport=self.transport, sleep=self.sleep, now=self.now,
                                       records_dir=self.root / "run_records", track=False)
            self.collector.state.prune(t)
            if not self.msu:
                for k, d in self.collector.state.data["msu"].items():
                    self.msu[k] = SlateGame(d["source"], d["key"], parse_utc(d["tip"]) if d.get("tip") else None,
                                            d.get("state", "pre"), True, d.get("game_id"), d.get("names") or [],
                                            d.get("ref") or {})
            self.log.info("run %s (collector %s, pid %d), storage root %s, following %d Michigan State game entries",
                          self.collector.run_id, COLLECTOR_VERSION, os.getpid(), _short(self.root), len(self.msu))

    def _report_gap(self, t: datetime) -> None:
        try:
            beat = json.loads(self.beat_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        gap = detect_gap(beat, t, float(self.cfg.section("schedule")["gap_floor_s"]))
        if gap is None:
            return
        self.log.warning("GAP: no polling from %s to %s (%.0f s). The next cycle was due at %s. The Mac was asleep "
                         "or the agent was not running; nothing was collected in that stretch.",
                         gap.last_poll_utc, gap.detected_utc, gap.missed_s, gap.due_utc)
        with open(self.root / "logs" / "gaps.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({**gap.__dict__, "planned": beat.get("reason"), "pid": os.getpid()}) + "\n")
        if self.collector is not None:
            self.collector.record.notes.append(f"gap {gap.last_poll_utc} to {gap.detected_utc}")

    def _beat(self, wake: Wake) -> None:
        t = self.now()
        self.beat_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.beat_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({
            "at_utc": iso_utc(t), "next_due_utc": iso_utc(t + timedelta(seconds=wake.seconds)),
            "interval_s": wake.seconds, "reason": wake.reason, "pid": os.getpid(), "cycle": self.cycle_no}),
            encoding="utf-8")
        os.replace(tmp, self.beat_path)

    def _flush(self) -> None:
        col = self.collector
        if col is None:
            return
        try:
            path = col.finish()
            self.log.info("stored: snapshot rows written so far %s; requests so far %s; run record %s",
                          dict(col.written), dict(col.record.requests_by_source), _short(path))
        except Exception:
            self.log.exception("writing the snapshot rows failed; they stay in memory for the next try")
        self.last_flush = self.now()

    # ------------------------------------------------------------------ run

    def run(self, max_cycles: int | None = None) -> int:
        self.log.info("loop started (pid %d). It needs the Mac awake; gaps are reported as GAP lines.", os.getpid())
        try:
            while not self.stop:
                wake = self.cycle()
                if max_cycles is not None and self.cycle_no >= max_cycles:
                    break
                due = self.now() + timedelta(seconds=wake.seconds)
                while not self.stop:                       # short steps on the wall clock: a sleeping Mac
                    left = (due - self.now()).total_seconds()   # is noticed as soon as it wakes
                    if left <= 0:
                        break
                    self.sleep(min(left, 15.0))
        finally:
            self._flush()
            self.log.info("loop stopped after %d cycles", self.cycle_no)
        return 0


def run(config_path: str | Path | None = None, max_cycles: int | None = None) -> int:
    loop = Loop(config_path)

    def _stop(signum, frame):                              # launchd sends SIGTERM on unload and shutdown
        loop.stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    return loop.run(max_cycles)
