"""Turn a saved official roster page into the private file official_rosters.json.

The page is fetched once per season by hand (one request, a generic client, no login) and saved outside the repo.
This tool reads only the visible text of the player cards: number, name, position, class, height, weight. It
does not read hometown, school or any image, and it stores no part of the page.

Usage:
  python tools/profiles/parse_roster_page.py --page <saved.html> --season 2026 --url <page url> --read-date 2026-12-04
Season is the ending year (2026 = 2025-26). The result is merged into <private root>/data/profiles/official_rosters.json.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from msu_alpha.profiles.build import _atomic, ensure_private  # noqa: E402
from msu_alpha.profiles.pack import profiles_dir  # noqa: E402

LABELS = {"Position": "position", "Academic Year": "class", "Height": "height", "Weight": "weight"}
STOP = {"Jersey Number", "Hometown", "Last School", "Full Bio"}


def visible_lines(source: str) -> list:
    body = re.sub(r"(?is)<(script|style|svg|noscript)[^>]*>.*?</\1>", " ", source)
    text = re.sub(r"(?s)<[^>]+>", "\n", body)
    return [x for x in (html.unescape(l).strip() for l in text.split("\n")) if x]


def parse_players(lines: list) -> list:
    """Cards of the form: 'Jersey Number', <number>, <name>, then label and value pairs."""
    out, seen = [], set()
    i = 0
    while i < len(lines):
        if lines[i] == "Jersey Number" and i + 2 < len(lines) and lines[i + 2] not in LABELS:
            rec = {"jersey": lines[i + 1], "name": lines[i + 2]}
            j = i + 3
            while j < len(lines) and lines[j] != "Jersey Number" and j < i + 30:
                if lines[j] in LABELS and j + 1 < len(lines) and lines[j + 1] not in LABELS and lines[j + 1] not in STOP:
                    rec[LABELS[lines[j]]] = lines[j + 1]
                j += 1
            if rec["name"] not in seen and re.fullmatch(r"\d{1,2}", rec["jersey"]):
                seen.add(rec["name"])
                out.append(rec)
            i = j
        else:
            i += 1
    return out


def page_title(lines: list):
    return next((l for l in lines if re.search(r"20\d\d-\d\d .*Roster", l)), None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--page", required=True)
    ap.add_argument("--season", type=int, required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--read-date", required=True)
    ap.add_argument("--root", default=None, help="private root (default: the usual one)")
    a = ap.parse_args(argv)
    lines = visible_lines(Path(a.page).read_text(encoding="utf-8", errors="replace"))
    players = parse_players(lines)
    if not players:
        sys.exit("no player card found: the page layout changed")
    out = ensure_private(profiles_dir(a.root) / "official_rosters.json")
    doc = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"rosters": []}
    doc["rosters"] = [r for r in doc["rosters"] if r["season"] != a.season]
    doc["rosters"].append({"season": a.season, "url": a.url, "read_date": a.read_date, "page_title": page_title(lines),
                           "page_date": None, "players": players})
    doc["rosters"].sort(key=lambda r: r["season"])
    _atomic(out, (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode())
    print(f"season {a.season}: {len(players)} players; fields per player: {sorted(set(k for p in players for k in p))}")


if __name__ == "__main__":
    main()
