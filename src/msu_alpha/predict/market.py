"""Market numbers as probabilities: the closing line of the held lines files, and stored market prices.

Nothing here makes a network call. It reads what is held under the private root and nothing else.

The line. The licensed lines files hold, per game and provider, the closing spread of the home team (negative when
the home team is favoured), the opening spread, the total and, for some games, the two moneylines. The expected
home margin of a game is minus its closing home spread. One line per game: the first provider of PROVIDER_ORDER
that gives a closing spread.

Spread to probability. The final margin minus the expected margin is taken as normal with a standard deviation
of SIGMA_MARGIN points, so P(home wins) = Phi(expected margin / SIGMA_MARGIN). SIGMA_MARGIN is a published number
(see its comment), fixed before any fit of this stream, and never fitted here.

Moneylines. American odds to implied probabilities; the two are scaled to sum to 1 (the plain de-vig).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from msu_alpha.lake import held

# Standard deviation of (final margin - closing spread) in NCAA Division I men's basketball: 10.9 points,
# J. Wolfers, "Point Shaving: Corruption in NCAA Basketball", American Economic Review 96(2), 2006.
# Written here from memory on 4 Dec 2026 (this job makes no network call); the lead checks the citation.
SIGMA_MARGIN = 10.9
SIGMA_SOURCE = "Wolfers 2006, AER 96(2): 10.9 points (quoted from memory; to be checked by the lead)"
LINES_FILE_GLOB = "*/[0-9][0-9]_lines*.json"
PROVIDER_ORDER = ("ESPN BET", "Draft Kings", "Bovada")       # fixed order; any other provider after these, by name
MIN_PRICED_EVENTS = 200                                      # R-PR-08: no edge claim below this many priced events


def phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def spread_to_margin(home_spread: float) -> float:
    """Expected home margin in points from the home spread (home favoured by 3.5 is a spread of -3.5)."""
    return -float(home_spread)


def margin_to_probability(expected_home_margin: float, sigma: float = SIGMA_MARGIN) -> float:
    return phi(float(expected_home_margin) / sigma)


def american_to_implied(odds: float) -> float:
    """Implied probability of American odds, with the bookmaker's margin still inside."""
    odds = float(odds)
    if odds == 0:
        raise ValueError("American odds are never 0")
    return 100.0 / (odds + 100.0) if odds > 0 else -odds / (-odds + 100.0)


def devig_two_way(home_odds: float, away_odds: float) -> float:
    """P(home wins) from the two moneylines: implied probabilities scaled to sum to 1."""
    h, a = american_to_implied(home_odds), american_to_implied(away_odds)
    return h / (h + a)


def pick_line(lines: list) -> dict | None:
    """The one line of a game: the first provider of PROVIDER_ORDER with a closing spread, else the first by name."""
    usable = [ln for ln in lines or [] if isinstance(ln, dict) and ln.get("spread") is not None]
    if not usable:
        return None
    rank = {p: i for i, p in enumerate(PROVIDER_ORDER)}
    ln = min(usable, key=lambda x: (rank.get(x.get("provider"), len(rank)), str(x.get("provider"))))
    out = {"provider": ln.get("provider"), "spread": float(ln["spread"]),
           "spread_open": None if ln.get("spreadOpen") is None else float(ln["spreadOpen"]),
           "total": None if ln.get("overUnder") is None else float(ln["overUnder"]),
           "p_moneyline": None, "n_providers": len(usable)}
    if ln.get("homeMoneyline") is not None and ln.get("awayMoneyline") is not None:
        try:
            out["p_moneyline"] = devig_two_way(ln["homeMoneyline"], ln["awayMoneyline"])
        except (ValueError, ZeroDivisionError):
            out["p_moneyline"] = None
    return out


def closing_lines(root=None) -> dict:
    """{game id of the source: line} from every held lines file, read once. A later file replaces an earlier one."""
    out = {}
    for f in sorted(held.source_dir(root).glob(LINES_FILE_GLOB)):
        try:
            rows = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for g in rows if isinstance(rows, list) else []:
            if not isinstance(g, dict) or "gameId" not in g:
                continue
            ln = pick_line(g.get("lines"))
            if ln is not None:
                out[g["gameId"]] = ln
    return out


# ------------------------------------------------------------------------------------------- stored market prices
def stored_price_files(root=None) -> list:
    """The snapshot files of the market store (stream of the markets collector), if any. Read-only."""
    base = (Path(root) if root else held.private_root()) / "markets" / "snapshots"
    return sorted(p for p in base.rglob("*") if p.is_file()) if base.is_dir() else []


def stored_prices_summary(root=None) -> dict:
    """Counts of the stored market snapshot rows (stream of the markets collector), by source and phase, and how
    many of them are matched to a game. Exchange prices can be compared with the model only when they are matched
    to a game and carry a time inside the game. Counts only; no id leaves this function."""
    files = [f for f in stored_price_files(root) if f.suffix == ".parquet"]
    out = {"files": len(files), "rows": 0, "by_source_and_phase": {}, "matched_games_by_source": {}}
    if not files:
        return out
    import pyarrow.parquet as pq

    games = {}
    for f in files:
        try:
            t = pq.read_table(f, columns=["source", "market", "market_phase", "game_id"]).to_pylist()
        except Exception:                                     # a file the collector is still writing
            continue
        for r in t:
            out["rows"] += 1
            k = f"{r['source']}|{r['market']}|{r['market_phase']}"
            cell = out["by_source_and_phase"].setdefault(k, {"rows": 0, "rows_matched_to_a_game": 0})
            cell["rows"] += 1
            gid = r["game_id"]
            if gid is not None and gid == gid and str(gid) not in ("", "nan", "None"):
                cell["rows_matched_to_a_game"] += 1
                games.setdefault(r["source"], set()).add(str(gid))
    out["by_source_and_phase"] = dict(sorted(out["by_source_and_phase"].items()))
    out["matched_games_by_source"] = {k: len(v) for k, v in sorted(games.items())}
    return out


def edge_claim_allowed(n_priced_events: int, pre_registered_with_power: bool = False) -> bool:
    """R-PR-08: no edge claim on fewer than 200 priced events unless the test was pre-registered with its power."""
    return n_priced_events >= MIN_PRICED_EVENTS or pre_registered_with_power
