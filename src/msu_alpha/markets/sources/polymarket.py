"""Polymarket public market data for men's college basketball games (design 1.6). Pure parsing.

Allowed by the owner's statement of 2026-12-04 that he holds written permission (academic, non-commercial
research on publicly displayed data); the text of that message is not on file yet. Only unauthenticated
documented endpoints. Never read here, and removed from every stored body by the raw store
(config `polymarket.redact_fields`): wallet addresses, user names, proxy wallets and other identity fields.
No trade list, no order book, no account or order route is ever called.

Documented endpoint behind each call (docs.polymarket.com, read on 2026-12-04; all `security: []`):
- MARKETS_URL   GET gamma-api /markets/keyset      api-reference/markets/list-markets-keyset-pagination
                tag_id, sports_market_types=moneyline, closed, end_date_min/max, limit <= 100, after_cursor.
                The light slate call: one winner market per game (about 6 KB each) with its event summary.
- EVENTS_URL    GET gamma-api /events/keyset       api-reference/events/list-events-keyset-pagination
                series_id, title_search, closed, start_time_min; full events (about 56 markets, 210 KB each),
                so it is used only to find Michigan State games.
- event_url()   GET gamma-api /events/slug/{slug}  api-reference/events/get-event-by-slug (one game: winner,
                spread and total markets, score, live / ended)
- PRICES_URL    GET data-api /v2/prices-history    api-reference/markets/get-a-tokens-price-history
                token_id, start, end (window <= 15 days), bucket_seconds 60..86400; 1-minute data is kept
                at least 7 days, 5-minute at least 60 days. Body: data[] of {timestamp, price}.
- MIDPOINT_URL  GET clob /midpoint                 api-reference/market-data (one number, the in-play poll)
Gamma answers carry `cache-control: max-age=300`: a list is not asked again within 300 s.

Shape (probed 2026-12-04): a game event (series `ncaa-cbb`, slug `cbb-...`) holds one `moneyline` market
with outcomes [team A, team B] and many `spreads` and `totals` markets. `outcomes`, `outcomePrices` and
`clobTokenIds` are JSON strings. `bestBid`, `bestAsk` and `lastTradePrice` belong to the first outcome.
The tip time is the event `startTime`.

Rows: a two-outcome market gives a YES row for the first outcome and a NO row for the second. For team
markets team_id is set on both rows (the team that wins if that side wins); totals use OVER / UNDER.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ..models import Market, Phase, Side, SnapshotLabel, SnapshotRow, Source
from ..timeutil import parse_utc

GAMMA = "https://gamma-api.polymarket.com"
MARKETS_URL = GAMMA + "/markets/keyset"
EVENTS_URL = GAMMA + "/events/keyset"
PRICES_URL = "https://data-api.polymarket.com/v2/prices-history"
MIDPOINT_URL = "https://clob.polymarket.com/midpoint"
BOOK = "polymarket"
SLUG_PREFIX = "cbb-"                   # men's college basketball game events
_TYPES = {"moneyline": Market.MONEYLINE, "spreads": Market.SPREAD, "totals": Market.TOTAL}
_PAREN = re.compile(r"\(([+-]?\d+(?:\.\d+)?)\)")


def event_url(slug: str) -> str:
    return f"{GAMMA}/events/slug/{slug}"


@dataclass
class PolyGame:
    event_id: str
    slug: str
    title: str
    season: int
    tip_utc: datetime | None
    state: str                          # pre | in | post
    teams: list[str]                    # outcomes of the winner market, in the order Polymarket lists them
    markets: list[dict[str, Any]] = field(default_factory=list)
    score: str | None = None
    result: str | None = None           # winning team name once the winner market has resolved

    def winner_market(self) -> dict[str, Any] | None:
        return next((m for m in self.markets if m.get("sportsMarketType") == "moneyline"), None)

    def token(self, team: str) -> str | None:
        """CLOB token of the winner-market outcome with this name (for price history and the midpoint)."""
        m = self.winner_market()
        names, tokens = (_list(m.get("outcomes")), _list(m.get("clobTokenIds"))) if m else ([], [])
        return str(tokens[names.index(team)]) if team in names and len(tokens) == len(names) else None


def games_from_markets(doc: dict[str, Any]) -> list[PolyGame]:
    """Games of a /markets/keyset body (winner markets, each with its event summary)."""
    grouped: dict[str, PolyGame] = {}
    for m in doc.get("markets") or []:
        ev = (m.get("events") or [{}])[0]
        g = _game(ev or {"id": m.get("id"), "slug": m.get("slug"), "title": m.get("question"),
                         "startTime": m.get("gameStartTime")}, [m])
        if g is None:
            continue
        if g.event_id in grouped:
            grouped[g.event_id].markets.append(m)
        else:
            grouped[g.event_id] = g
    return list(grouped.values())


def games_from_events(doc: Any) -> list[PolyGame]:
    """Games of an /events/keyset body, or of one /events/slug/{slug} body."""
    events = doc.get("events") if isinstance(doc, dict) and "events" in doc else [doc]
    return [g for g in (_game(ev, ev.get("markets") or []) for ev in events or [] if isinstance(ev, dict)) if g]


def _game(ev: dict[str, Any], markets: list[dict[str, Any]]) -> PolyGame | None:
    slug = str(ev.get("slug") or "")
    if not ev.get("id") or not slug.startswith(SLUG_PREFIX):
        return None                     # another league or sport: not collected
    tip = _time(ev.get("startTime")) or next((t for t in (_time(m.get("gameStartTime")) for m in markets) if t), None)
    win = next((m for m in markets if m.get("sportsMarketType") == "moneyline"), None)
    teams = [str(x) for x in _list(win.get("outcomes"))] if win else []
    prices = [_f(x) for x in _list(win.get("outcomePrices"))] if win else []
    closed = bool(ev.get("ended") or ev.get("closed") or (win or {}).get("closed"))
    state = "post" if closed else "in" if ev.get("live") else "pre"
    result = None
    if win and win.get("closed") and len(prices) == len(teams) == 2 and sorted(prices) == [0.0, 1.0]:
        result = teams[prices.index(1.0)]
    return PolyGame(event_id=str(ev["id"]), slug=slug, title=str(ev.get("title") or ""),
                    season=tip.year + (1 if tip.month >= 7 else 0) if tip else 0, tip_utc=tip, state=state,
                    teams=teams, markets=list(markets), score=ev.get("score") or None, result=result)


def rows_from_game(g: PolyGame, fetched_at: datetime, raw_ref: str, label: SnapshotLabel, game_id: str | None,
                   team_ids: dict[str, str | None], types: tuple[str, ...] = ("moneyline",)) -> list[SnapshotRow]:
    """Current prices of the game's markets of the given types, with volume."""
    phase = Phase.LIVE if g.state == "in" else Phase.PREGAME
    rows: list[SnapshotRow] = []
    for m in g.markets:
        kind = _TYPES.get(str(m.get("sportsMarketType")))
        names, prices = _list(m.get("outcomes")), [_f(x) for x in _list(m.get("outcomePrices"))]
        if kind is None or str(m.get("sportsMarketType")) not in types or len(names) != 2 or len(prices) != 2:
            continue
        if prices[0] is None or prices[1] is None or m.get("closed"):
            continue
        base = dict(source=Source.POLYMARKET, book=BOOK, market=kind, snapshot_time_utc=fetched_at,
                    fetched_at_utc=fetched_at, season=g.season, source_event_id=str(m.get("id")), raw_ref=raw_ref,
                    game_id=game_id, market_phase=phase, snapshot_label=label, volume=_f(m.get("volumeNum")))
        bid, ask = _f(m.get("bestBid")), _f(m.get("bestAsk"))
        first = dict(implied_prob=prices[0], bid=bid, ask=ask, last=_f(m.get("lastTradePrice")))
        second = dict(implied_prob=prices[1], bid=None if ask is None else round(1.0 - ask, 6),
                      ask=None if bid is None else round(1.0 - bid, 6))
        line = _f(m.get("line"))
        if kind is Market.TOTAL:
            if line is None:
                continue
            pair = [SnapshotRow(**base, side=Side.OVER if str(names[0]).lower() == "over" else Side.UNDER,
                                line=line, **first),
                    SnapshotRow(**base, side=Side.UNDER if str(names[0]).lower() == "over" else Side.OVER,
                                line=line, **second)]
        else:
            lines = (None, None)
            if kind is Market.SPREAD:
                lines = _spread_lines(m, names, line)
                if lines[0] is None:
                    continue
            pair = [SnapshotRow(**base, side=Side.YES, team_id=team_ids.get(str(names[0])), line=lines[0], **first),
                    SnapshotRow(**base, side=Side.NO, team_id=team_ids.get(str(names[1])), line=lines[1], **second)]
        rows += pair
    return rows


def rows_from_history(doc: dict[str, Any], g: PolyGame, team: str, fetched_at: datetime, raw_ref: str,
                      game_id: str | None, team_ids: dict[str, str | None]) -> list[SnapshotRow]:
    """Back-filled price history of one winner-market outcome (label `movement`, flag `backfilled`)."""
    win = g.winner_market() or {}
    rows: list[SnapshotRow] = []
    for pt in doc.get("data") or []:
        p, ts = _f(pt.get("price")), pt.get("timestamp")
        if p is None or ts is None:
            continue
        when = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        r = SnapshotRow(
            source=Source.POLYMARKET, book=BOOK, market=Market.MONEYLINE, side=Side.YES, snapshot_time_utc=when,
            fetched_at_utc=fetched_at, season=g.season, source_event_id=str(win.get("id")), raw_ref=raw_ref,
            game_id=game_id, team_id=team_ids.get(team), implied_prob=p, last=p, source_time_utc=when,
            market_phase=Phase.LIVE if g.tip_utc and when > g.tip_utc else Phase.PREGAME,
            snapshot_label=SnapshotLabel.MOVEMENT, observed_post_event=True)
        r.flag("backfilled")
        rows.append(r)
    return rows


def row_from_midpoint(doc: dict[str, Any], g: PolyGame, team: str, fetched_at: datetime, raw_ref: str,
                      label: SnapshotLabel, game_id: str | None, team_ids: dict[str, str | None]) -> list[SnapshotRow]:
    mid = _f(doc.get("mid")) if isinstance(doc, dict) else None
    if mid is None:
        return []
    win = g.winner_market() or {}
    return [SnapshotRow(
        source=Source.POLYMARKET, book=BOOK, market=Market.MONEYLINE, side=Side.YES, snapshot_time_utc=fetched_at,
        fetched_at_utc=fetched_at, season=g.season, source_event_id=str(win.get("id")), raw_ref=raw_ref,
        game_id=game_id, team_id=team_ids.get(team), implied_prob=mid,
        market_phase=Phase.LIVE if g.state == "in" else Phase.PREGAME, snapshot_label=label)]


def _spread_lines(m: dict[str, Any], names: list, line: float | None) -> tuple[float | None, float | None]:
    """Signed lines of the two outcomes. The question names one team with its line: "Spread: A (-2.5)"."""
    q = str(m.get("question") or "")
    found = _PAREN.search(q)
    value = float(found.group(1)) if found else line
    if value is None:
        return None, None
    named_second = str(names[1]) in q and str(names[0]) not in q
    a = -value if named_second else value
    return a, (-a if a != 0 else 0.0)


def _list(x: Any) -> list:
    if isinstance(x, list):
        return x
    try:
        out = json.loads(x) if isinstance(x, str) else []
    except ValueError:
        return []
    return out if isinstance(out, list) else []


def _f(x: Any) -> float | None:
    try:
        return None if x in (None, "") or isinstance(x, bool) else float(x)
    except (TypeError, ValueError):
        return None


def _time(x: Any) -> datetime | None:
    try:
        return parse_utc(str(x).replace(" ", "T").replace("+00", "+00:00").replace("+00:00:00", "+00:00")) if x else None
    except (TypeError, ValueError):
        return None
