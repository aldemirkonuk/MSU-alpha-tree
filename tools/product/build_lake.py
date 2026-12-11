"""Slice E2: build the private lake of the play-by-play product from the files already held. No network call.

  OMP_NUM_THREADS=1 PYTHONPATH=src ~/MSU-Alpha-3-private/venv-product/bin/python tools/product/build_lake.py --first 37
  ... --all                 every held game with a final game record (several hundred thousand small files)
  ... --codes P01 P17       named games
  ... --skip-built          a game whose box rows have a pointer is not touched (resume after a stop)

The lake goes to ~/MSU-Alpha-3-private/lake (or --lake). A second run over unchanged files writes no partition and
moves no pointer; every stage execution leaves a run record. Prints counts only: no game id leaves this tool.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from msu_alpha.lake import held, paths, runner  # noqa: E402
from msu_alpha.lake.catalog import Lake  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--first", type=int)
    g.add_argument("--all", action="store_true")
    g.add_argument("--codes", nargs="+")
    ap.add_argument("--lake", default=None)
    ap.add_argument("--skip-built", action="store_true")
    ap.add_argument("--no-plan", action="store_true", help="hash every slice again instead of planning from manifests")
    ap.add_argument("--progress", type=int, default=500)
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    games = held.discover()
    if not games:
        print("the private play-by-play is absent: nothing to build")
        return 1
    if a.first:
        games = games[:a.first]
    no_record = []
    inputs = runner.load_inputs(a.codes, games=games, no_record=no_record)
    lake = Lake(a.lake or paths.lake_root())
    r = runner.Runner(lake)
    stat, errors, skipped = Counter(), Counter(), 0
    t1 = time.perf_counter()
    for n, gi in enumerate(inputs, 1):
        if a.skip_built and lake.current("team_game_pbp", gi.game_id) is not None:
            skipped += 1
        else:
            rep = r.build([gi], planned=not a.no_plan)[gi.code]
            if "error" in rep:
                errors[rep["error"].split(":")[0]] += 1
            else:
                stat.update(rep["stages"].values())
                stat["games_planned_as_up_to_date"] += bool(rep.get("planned"))
        if a.progress and n % a.progress == 0:
            print(f"  {n} of {len(inputs)} games, {time.perf_counter() - t1:.0f} s", flush=True)
    out = {"games_held": len(games), "games_without_a_final_record": len(no_record), "games_run": len(inputs) - skipped,
           "games_skipped_as_built": skipped, "games_failed_by_error": dict(errors), "stage_status": dict(sorted(stat.items())),
           "partitions_written": r.files_written, "pointer_lines_added": getattr(lake, "pointer_lines_added", 0),
           "run_records_written": getattr(lake, "runs_written", 0), "games_in_the_lake": len(lake.games()),
           "load_s": round(t1 - t0, 1), "build_s": round(time.perf_counter() - t1, 1)}
    print(json.dumps(out, indent=1))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
