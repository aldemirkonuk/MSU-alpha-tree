"""Command line of the market collector.

  python -m msu_alpha.markets status                         which sources may run, and what is stored
  python -m msu_alpha.markets collect --source S [--once]    one pass for one source: the slate sweep that is
                                                             due now and what is due for Michigan State games
  python -m msu_alpha.markets backfill --source S [--season Y]   this season's finished Michigan State games
  python -m msu_alpha.markets run [--max-cycles N]           the loop (kept alive by launchd, tools/markets/)
  python -m msu_alpha.markets resume --source S              clear a stop after a person has looked at it

Sources are switched on in the private host file <storage root>/host.yaml. A key is read from the
environment only; tools/markets/run_collector.sh takes it from the macOS keychain for that one process.
Nothing here places an order or logs in anywhere.
"""
from __future__ import annotations

import argparse
import json
import sys

from .collector import SOURCES, Collector, SourceStopped
from .config import MarketsConfig, SourceDisabled
from .http import RequestRefused
from .timeutil import utc_now


def status(cfg: MarketsConfig) -> int:
    root = cfg.storage_root()
    try:
        state = json.loads((root / "state" / "collector_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    day = f"{utc_now():%Y-%m-%d}"
    for name, src in cfg.data["sources"].items():
        flag = "ENABLED" if src.get("enabled") else "disabled"
        ok, reason = cfg.activity(name)
        stop = (state.get("stopped") or {}).get(name)
        if stop:
            reason = f"STOPPED since {stop['at_utc']}: {stop['reason']}"
        key = src.get("key_env")
        key_note = f" key {key}: {'set' if cfg.credential(name) else 'not set'}" if key else ""
        calls = (state.get("calls") or {}).get(name, {}).get(day, 0)
        extra = (state.get("calls") or {}).get(f"{name}:backfill", {}).get(day, 0)
        used = f" | requests today {calls} (+{extra} back-fill)" if calls or extra else ""
        print(f"{name:12s} {flag:9s}{key_note} | {'ACTIVE' if ok and not stop else reason}{used}")
        print(f"{'':12s} decision: {str(src.get('decision', ''))[:150]}")
    print(f"storage root: {root}")
    try:
        beat = json.loads((root / "state" / "heartbeat.json").read_text(encoding="utf-8"))
        print(f"loop: last cycle {beat['at_utc']} (pid {beat['pid']}), next due {beat['next_due_utc']} ({beat['reason']})")
    except (OSError, ValueError, KeyError):
        print("loop: no heartbeat yet")
    for name in SOURCES:
        files = list((root / "snapshots" / f"source={name}").rglob("*.parquet"))
        raw = sum(1 for _ in (root / "raw" / name).rglob("*.json.gz"))
        if files or raw:
            rows = "?"
            try:
                import pyarrow.parquet as pq
                rows = sum(pq.read_metadata(f).num_rows for f in files)
            except ImportError:
                pass
            print(f"stored {name:10s}: {rows} snapshot rows in {len(files)} files, {raw} raw responses")
    return 0


def _one_shot(cfg: MarketsConfig, args) -> int:
    name = args.source
    try:
        if args.command == "collect":
            from .runloop import Loop
            if args.date:
                print("note: the slate call of each source lists its open games; --date is not needed and is ignored")
            loop = Loop(args.config)
            loop._reload(loop.now())
            col = loop.collector
            col.records_dir, col.track = cfg.results_dir(), True
            with col.state.locked():                       # the loop may be running: one writer at a time
                loop._source(name, loop.now())
                col.flush()
        else:
            col = Collector(cfg)
            with col.state.locked():
                n = col.backfill(name, args.season or _season())
                col.flush()
            print(f"back-fill {name}: {n} rows parsed")
    except (SourceDisabled, RequestRefused, SourceStopped) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    finally:
        if "col" in locals():
            path = col.finish()
            print(f"{name}: requests {dict(col.record.requests_by_source)}, snapshot rows written {dict(col.written)}, "
                  f"quarantined {dict(col.record.quarantined_by_rule)}, match queue {dict(col.record.match_queue_by_reason)}")
            print("\n".join(n for n in col.record.notes if n.startswith("count ")))
            print(f"run record: {path}")
    return 0


def _season() -> int:
    now = utc_now()
    return now.year + (1 if now.month >= 7 else 0)


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=None)
    p = argparse.ArgumentParser(prog="python -m msu_alpha.markets", parents=[common])
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("status", parents=[common])
    c = sub.add_parser("collect", parents=[common])
    c.add_argument("--source", required=True, choices=SOURCES)
    c.add_argument("--date", action="append", help="accepted for compatibility; the slate call needs no date")
    c.add_argument("--once", action="store_true", help="one pass (the default and only mode of this command)")
    b = sub.add_parser("backfill", parents=[common])
    b.add_argument("--source", required=True, choices=SOURCES)
    b.add_argument("--season", type=int, default=None, help="ending year of the season (2027 = 2026-27)")
    r = sub.add_parser("run", parents=[common])
    r.add_argument("--max-cycles", type=int, default=None)
    x = sub.add_parser("resume", parents=[common])
    x.add_argument("--source", required=True, choices=SOURCES)
    args = p.parse_args(argv)
    cfg = MarketsConfig.load_for_host(args.config)
    if args.command == "status":
        return status(cfg)
    if args.command == "run":
        from .runloop import run
        return run(args.config, args.max_cycles)
    if args.command == "resume":
        col = Collector(cfg)
        with col.state.locked():
            was = col.state.data["stopped"].pop(args.source, None)
        print(f"{args.source}: {'stop cleared: ' + was['reason'] if was else 'was not stopped'}")
        return 0
    return _one_shot(cfg, args)


if __name__ == "__main__":
    sys.exit(main())
