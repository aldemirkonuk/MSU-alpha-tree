"""Slice E4: what the two tools share (tools/product/fit_wp.py and tools/product/score_heldout.py).

The freeze. fit_wp.py ends by writing <private root>/product/wp/frozen.json: the model version, the spec, the hash
of the code that fits, predicts and scores, and the hash of the split register. score_heldout.py refuses to read a
held-out game when any of them has changed since: what is scored is exactly what was frozen.

The public file. results/product/E4.json holds aggregates and counts only. No game id, no name and no list of
game codes by set is written to it.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from msu_alpha.lake import held, keys, paths, split  # noqa: E402

LABEL = "build-E4"
PUBLIC = REPO / "results" / "product" / "E4.json"
FROZEN_FILES = tuple(f"src/msu_alpha/predict/{n}.py" for n in
                     ("features", "dataset", "market", "baselines", "model", "walkforward", "score", "evaluate"))
PY = "OMP_NUM_THREADS=1 PYTHONPATH=src ~/MSU-Alpha-3-private/venv-product/bin/python"
COMMANDS = [f"{PY} tools/product/split_games.py --add --batch 2026-12-05    # once: the later games get their set",
            f"{PY} tools/product/fit_wp.py --workers 2                      # development games only; ends with the freeze",
            f"{PY} tools/product/score_heldout.py --rehearsal               # the scoring path on development games",
            f"{PY} tools/product/score_heldout.py --workers 2               # the one logged read of the held-out games",
            f"{PY} tools/product/score_heldout.py --publish                 # only if the public file was not written: from the private report of that read, no game is read again"]


def wp_dir() -> Path:
    return paths.ensure_private(paths.product_root() / "wp")


def scratch() -> Path:
    d = paths.ensure_private(held.private_root() / "work" / "stream_e" / LABEL)
    d.mkdir(parents=True, exist_ok=True)
    return d


def code_sha() -> str:
    return keys.det_id("cv", [[f, keys.file_sha256(REPO / f)] for f in FROZEN_FILES])


def frozen_path() -> Path:
    return wp_dir() / "frozen.json"


def ledger_path() -> Path:
    return paths.product_root() / "heldout_reads.jsonl"


def read_ledger() -> list:
    p = ledger_path()
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.exists() else []


def plain(o):
    """numpy values to plain JSON values; NaN and infinity to null."""
    if isinstance(o, dict):
        return {str(k): plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [plain(v) for v in o]
    if isinstance(o, np.ndarray):
        return plain(o.tolist())
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        f = float(o)
        return f if np.isfinite(f) else None
    return o


def rounded(o, digits: int = 6):
    if isinstance(o, dict):
        return {k: rounded(v, digits) for k, v in o.items()}
    if isinstance(o, list):
        return [rounded(v, digits) for v in o]
    if isinstance(o, float):
        return round(o, digits)
    return o


def write_private(name: str, body: dict) -> Path:
    return paths.atomic_write(wp_dir() / name, (json.dumps(plain(body), indent=1, sort_keys=True) + "\n").encode())


def read_public() -> dict:
    return json.loads(PUBLIC.read_text(encoding="utf-8")) if PUBLIC.exists() else {}


def private_strings_in(text: str, forbidden: set) -> list:
    """The real ids and names of held games that a text for the public repo holds.

    A name is looked for anywhere in the text (6 letters or more), and as a whole quoted string. An id is looked
    for as a whole quoted string, inside any quoted string, and, for the 9-digit ids, as a whole number.
    The source's own game ids have 6 digits: as bare numbers they cannot be told from the counts this file is made
    of (213,570 scored rows is also some game's id), so a bare 6-digit number is not taken for an id. No code path
    writes an id: the body is built from aggregates, and the tests check that."""
    numbers = set(re.findall(r"(?<![\d.eE+-])\d+(?![\d.])", text))
    strings = re.findall(r'"([^"]*)"', text)
    quoted = set(strings)
    inside = " ".join(strings)
    bad = []
    for s in forbidden:
        if s in quoted:
            bad.append(s)
        elif s.isdigit():
            if (len(s) >= 9 and s in numbers) or re.search(rf"(?<!\d){re.escape(s)}(?!\d)", inside):
                bad.append(s)
        elif len(s) >= 6 and s in text:
            bad.append(s)
    return bad


def write_public(body: dict) -> None:
    """Writes results/product/E4.json after checking that no real id or name of a held game is inside."""
    text = json.dumps(rounded(plain(body)), indent=1) + "\n"
    games = held.discover()
    bad = private_strings_in(text, held.forbidden_strings(games, held.load_records()))
    register = split.load()
    if register["salt"] in text:
        bad.append("salt")
    if bad:
        raise SystemExit(f"{len(bad)} private strings would reach the public file: nothing written")
    PUBLIC.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC.write_text(text, encoding="utf-8")


def set_summary(gs, left: dict) -> dict:
    seasons = {str(int(s)): int((gs.season == s).sum()) for s in np.unique(gs.season)}
    return {"n_games": gs.n_games, "n_rows": int(len(gs.rows)), "games_left_out": dict(left),
            "games_by_season": seasons, "games_with_line": int((~np.isnan(gs.expected_margin)).sum()),
            "games_at_neutral_site": int((gs.home_site == 0).sum()),
            "games_with_extra_period": int((gs.n_periods > 2).sum()),
            "home_win_share": float(gs.y_home.mean()) if gs.n_games else None}
