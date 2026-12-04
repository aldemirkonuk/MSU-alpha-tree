"""Build the player profiles (stream G) and write the public counts.

  PYTHONPATH=src python tools/profiles/build_profiles.py --through 2026-12-04

Private output: <private root>/data/profiles/player_profiles.json and sources.json.
Public output:  results/profiles/coverage.json and shot_type_counts.json (counts only; checked before writing).
Nothing reads the order of rows inside a clock second, so two runs on the same files give the same files.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from msu_alpha.profiles import build as B  # noqa: E402

RESULTS = REPO / "results" / "profiles"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", default=None, help="first pull folder (ISO date)")
    ap.add_argument("--through", default=None, help="last pull folder (ISO date)")
    ap.add_argument("--root", default=None, help="private root (default: the usual one)")
    ap.add_argument("--leave-out", default=None, help="file with one game id per line to leave out (held-out games)")
    ap.add_argument("--no-public", action="store_true", help="do not write results/profiles/")
    a = ap.parse_args(argv)
    leave = [int(x) for x in Path(a.leave_out).read_text().split()] if a.leave_out else ()
    profiles, sources, cov = B.build_profiles(a.root, a.since, a.through, leave)
    cov["left_out_games"] = len(leave)
    out = B.write_private(profiles, sources, a.root)
    print(f"private: {len(profiles)} profiles, {len(sources)} sources -> {out}")
    if not a.no_public:
        names = {B.norm_name(p["identity"]["full_name"]) for p in profiles if p["identity"]["full_name"]}
        level1 = cov.pop("level_1")
        counts = {"what": "Level-1 shot types counted on the held play-by-play (stream G). Counts only.",
                  "pack": cov["pack"], "pull_folders": cov["pull_folders"], "held": cov["held"], **level1}
        for name, obj in (("coverage", cov), ("shot_type_counts", counts)):
            B.assert_counts_only(obj, names)
            RESULTS.mkdir(parents=True, exist_ok=True)
            (RESULTS / f"{name}.json").write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"public: {RESULTS}/coverage.json, shot_type_counts.json")
    print(json.dumps({"players": cov["players"], "held": cov["held"]}, indent=1))


if __name__ == "__main__":
    main()
