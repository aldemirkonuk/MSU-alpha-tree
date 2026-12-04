"""Kalshi public market data for men's college basketball games (design 1.5). Pure parsing.

Allowed by written permission recorded on 2026-12-04 (academic, non-commercial research on publicly
displayed data). Only unauthenticated documented endpoints; no key, no login, no signed request, nothing that
touches orders or an account.

Documented endpoint behind each call (docs.kalshi.com, read on 2026-12-04; all declare `security: []`):
- EVENTS_URL        GET /events                       api-reference/events/get-events
                    series_ticker=KXNCAAMBGAME, status, with_nested_markets, with_milestones, min_close_ts,
                    limit <= 200, cursor. One call returns the whole open slate (190 events on 2026-12-04).
- event_url()       GET /events/{event_ticker}        api-reference/events/get-event (one game)
- candles_url()     GET /series/{series}/markets/{ticker}/candlesticks   market/get-market-candlesticks
                    start_ts, end_ts (s), period_interval 1|60|1440, at most 5,000 periods per request.
- hist_candles_url() GET /historical/markets/{ticker}/candlesticks       historical/get-historical-market-candlesticks
                    for markets settled before `market_settled_ts` of GET /historical/cutoff (CUTOFF_URL).
Unauthenticated requests have their own, unpublished limits; responses carry `cache-control: max-age=15`.

Shape (probed 2026-12-04): one event per game with two binary markets, "<team> wins" for each team
(`yes_sub_title` is the team). Prices are fixed-point dollar strings (`yes_bid_dollars`, ...), counts are
`*_fp` strings. Tickers are never parsed. The tip time and the game status come from the event's milestone
(`start_date`, `details.status`), not from `occurrence_datetime`, which is the expected end.

Rows: each market gives a YES row (the probability that its team wins; team_id set when the name is mapped)
and the complementary NO row, so the pair sums to 1 by construction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ..models import Market, Phase, Side, SnapshotLabel, SnapshotRow, Source
from ..timeutil import parse_utc

BASE = "https://external-api.kalshi.com/trade-api/v2"
SERIES = "KXNCAAMBGAME"
EVENTS_URL = BASE + "/events"
CUTOFF_URL = BASE + "/historical/cutoff"
BOOK = "kalshi"
_STATE = {"scheduled": "pre", "in_progress": "in", "live": "in"}
_OPEN_MARKET = {"initialized", "inactive", "active"}


def event_url(event_ticker: str) -> str:
    return f"{BASE}/events/{event_ticker}"


def candles_url(market_ticker: str, series: str = SERIES) -> str:
    return f"{BASE}/series/{series}/markets/{market_ticker}/candlesticks"


def hist_candles_url(market_ticker: str) -> str:
    return f"{BASE}/historical/markets/{market_ticker}/candlesticks"


@dataclass
class KalshiGame:
    event_ticker: str
    title: str
    season: int
    tip_utc: datetime | None           # milestone start_date; None when the event has no milestone
    state: str                         # pre | in | post
    teams: list[str]                   # team names as Kalshi shows them (yes_sub_title of each market)
    home: str | None = None
    away: str | None = None
    markets: list[dict[str, Any]] = field(default_factory=list)
    result: str | None = None          # name of the team whose market settled yes


def parse_events(doc: dict[str, Any]) -> list[KalshiGame]:
    """Games of a GET /events body (list) or a GET /events/{ticker} body (one event)."""
    events = doc.get("events")
    if events is None and isinstance(doc.get("event"), dict):
        ev = dict(doc["event"])
        ev.setdefault("markets", doc.get("markets") or [])
        events = [ev]
    by_event: dict[str, dict] = {}
    for ms in doc.get("milestones") or []:
        for t in ms.get("primary_event_tickers") or []:
            by_event[t] = ms
    out = []
    for ev in events or []:
        ticker = ev.get("event_ticker")
        if not ticker:
            continue
        markets = [m for m in ev.get("markets") or [] if m.get("ticker") and m.get("market_type", "binary") == "binary"]
        ms = by_event.get(ticker) or {}
        tip = _time(ms.get("start_date"))
        status = str((ms.get("details") or {}).get("status") or "")
        open_ = any(m.get("status") in _OPEN_MARKET for m in markets) or not markets
        state = _STATE.get(status, "post" if status else ("pre" if open_ else "post"))
        if not open_:
            state = "post"
        away, home = _split(ms.get("title"), " at ")
        ref = tip or _time(ev.get("strike_date")) or _first_time(markets)
        won = [m.get("yes_sub_title") for m in markets if m.get("result") == "yes"]
        out.append(KalshiGame(
            event_ticker=str(ticker), title=str(ev.get("title") or ""),
            season=ref.year + (1 if ref.month >= 7 else 0) if ref else 0, tip_utc=tip, state=state,
            teams=[str(m.get("yes_sub_title") or "") for m in markets], home=home, away=away, markets=markets,
            result=str(won[0]) if len(won) == 1 else None))
    return out


def rows_from_game(g: KalshiGame, fetched_at: datetime, raw_ref: str, label: SnapshotLabel,
                   game_id: str | None, team_ids: dict[str, str | None]) -> list[SnapshotRow]:
    """Current yes / no quotes of every market of the game, with volume and open interest."""
    phase = Phase.LIVE if g.state == "in" else Phase.PREGAME
    rows: list[SnapshotRow] = []
    for m in g.markets:
        bid, ask = _f(m.get("yes_bid_dollars")), _f(m.get("yes_ask_dollars"))
        if bid is None or ask is None:
            continue
        base = dict(source=Source.KALSHI, book=BOOK, market=Market.MONEYLINE, snapshot_time_utc=fetched_at,
                    fetched_at_utc=fetched_at, season=g.season, source_event_id=str(m["ticker"]), raw_ref=raw_ref,
                    game_id=game_id, market_phase=phase, snapshot_label=label,
                    volume=_f(m.get("volume_fp")), open_interest=_f(m.get("open_interest_fp")))
        yes = SnapshotRow(**base, side=Side.YES, team_id=team_ids.get(str(m.get("yes_sub_title") or "")),
                          bid=bid, ask=ask, last=_f(m.get("last_price_dollars")),
                          bid_size=_f(m.get("yes_bid_size_fp")), ask_size=_f(m.get("yes_ask_size_fp")))
        no = SnapshotRow(**base, side=Side.NO, bid=_f(m.get("no_bid_dollars")), ask=_f(m.get("no_ask_dollars")))
        if no.bid is None or no.ask is None:
            no.bid, no.ask = round(1.0 - ask, 6), round(1.0 - bid, 6)
        for r in (yes, no):
            if m.get("status") != "active":
                r.flag(f"market_{m.get('status')}")
        rows += [yes, no]
    return rows


def rows_from_candles(doc: dict[str, Any], g: KalshiGame, market: dict[str, Any], fetched_at: datetime,
                      raw_ref: str, game_id: str | None, team_ids: dict[str, str | None]) -> list[SnapshotRow]:
    """Back-filled price history of one market: one YES row per candle (label `movement`, flag `backfilled`).

    Reads both field spellings: the live tier (`close_dollars`, `volume_fp`) and the historical tier
    (`close`, `volume`). The time of a row is the end of its candle, never the pull time.
    """
    rows: list[SnapshotRow] = []
    team = team_ids.get(str(market.get("yes_sub_title") or ""))
    for c in doc.get("candlesticks") or []:
        end = c.get("end_period_ts")
        bid, ask = _candle(c.get("yes_bid"), "close"), _candle(c.get("yes_ask"), "close")
        if end is None or bid is None or ask is None:
            continue
        when = datetime.fromtimestamp(int(end), tz=timezone.utc)
        r = SnapshotRow(
            source=Source.KALSHI, book=BOOK, market=Market.MONEYLINE, side=Side.YES, snapshot_time_utc=when,
            fetched_at_utc=fetched_at, season=g.season, source_event_id=str(market["ticker"]), raw_ref=raw_ref,
            game_id=game_id, team_id=team, bid=bid, ask=ask, last=_candle(c.get("price"), "close"),
            volume=_f(c.get("volume_fp", c.get("volume"))),
            open_interest=_f(c.get("open_interest_fp", c.get("open_interest"))), source_time_utc=when,
            market_phase=Phase.LIVE if g.tip_utc and when > g.tip_utc else Phase.PREGAME,
            snapshot_label=SnapshotLabel.MOVEMENT, observed_post_event=True)
        r.flag("backfilled")
        rows.append(r)
    return rows


def _candle(node: Any, key: str) -> float | None:
    if not isinstance(node, dict):
        return None
    return _f(node.get(f"{key}_dollars", node.get(key)))


def _f(x: Any) -> float | None:
    try:
        return None if x in (None, "") or isinstance(x, bool) else float(x)
    except (TypeError, ValueError):
        return None


def _time(x: Any) -> datetime | None:
    try:
        return parse_utc(x) if x else None
    except (TypeError, ValueError):
        return None


def _first_time(markets: list[dict]) -> datetime | None:
    return next((t for t in (_time(m.get("expected_expiration_time")) for m in markets) if t), None)


def _split(title: Any, sep: str) -> tuple[str | None, str | None]:
    parts = str(title or "").split(sep)
    return (parts[0].strip(), parts[1].strip()) if len(parts) == 2 else (None, None)
