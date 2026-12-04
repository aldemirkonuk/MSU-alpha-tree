"""ESPN schedule and odds parsers (design 1.2). Pure parsing: nothing here calls ESPN.

STATUS on 2026-12-03: GATED OFF and never run against the live service. The owner decision on record is
D39 of 19 Oct 2026, "No ESPN in the collector" (docs/requirements_review/decisions_d01_d45_ab.md), because
the Disney Terms of Use bar automated extraction (docs/research/espn_sr_massey_access.md, section 1). The
`espn` block in config/markets.yaml stays `pending` until the owner changes that decision in his own words.
The JSON shapes below follow design 1.2 (probed on 18 Oct 2026) and the synthetic fixtures in
tests/markets/fixtures/; they are UNVERIFIED against a response of the 2026-27 season.

Shapes read here:
- site scoreboard / team schedule: events[].competitions[0] with competitors (homeAway, team.id, score),
  status (type.state pre|in|post, period, clock) and, before and during a game, odds[] per provider.
- core odds: items[] per provider with homeTeamOdds / awayTeamOdds and top-level over/under, each holding
  `open`, `close` and `current` blocks. The top-level `spread` is the home team's handicap.

Rules taken from design 1.2 "Data traps":
- providers named "... Live Odds" hold an in-game value; they are never read as a closing line (trap 5);
- open == close is flagged `open_equals_close` (open possibly unknown, trap 3);
- a price in the point field (|x| > 50) is left to contract C-07, which quarantines it (trap 1);
- `moneylineWinner` / `spreadWinner` are never read (they stay false after games end).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..models import Game, Market, Phase, Side, SnapshotLabel, SnapshotRow, Source
from ..odds import parse_american
from ..schedule import MSU_TEAM_ID
from ..timeutil import parse_utc

SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
CORE = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball"
SCOREBOARD_URL = SITE + "/scoreboard"
D1_GROUP = "50"                      # every Division I game of the date

_STATUS = {"STATUS_POSTPONED": "postponed", "STATUS_CANCELED": "canceled", "STATUS_CANCELLED": "canceled"}
_STATE = {"pre": "scheduled", "in": "in_progress", "post": "final"}


def team_schedule_url(team_id: str = MSU_TEAM_ID) -> str:
    return f"{SITE}/teams/{int(team_id)}/schedule"


def event_odds_url(event_id: str) -> str:
    return f"{CORE}/events/{int(event_id)}/competitions/{int(event_id)}/odds"


@dataclass
class EspnEvent:
    event_id: str
    season: int
    tip_utc: datetime
    home_id: str
    away_id: str
    home_name: str = ""
    away_name: str = ""
    state: str = "pre"                 # pre | in | post (ESPN status.type.state)
    status_name: str = ""
    period: int | None = None
    clock_s: float | None = None       # seconds left in the period, as ESPN reports it
    display_clock: str | None = None
    home_score: int | None = None
    away_score: int | None = None
    neutral_site: bool = False
    conference_game: bool = False
    odds: list[dict[str, Any]] = field(default_factory=list)

    @property
    def involves_msu(self) -> bool:
        return MSU_TEAM_ID in (self.home_id, self.away_id)

    @property
    def status(self) -> str:
        return _STATUS.get(self.status_name) or _STATE.get(self.state, "scheduled")

    def to_game(self) -> Game:
        return Game(game_id=self.event_id, season=self.season, home_team_id=self.home_id,
                    away_team_id=self.away_id, scheduled_tip_utc=self.tip_utc, neutral_site=self.neutral_site,
                    conference_game=self.conference_game, status=self.status,
                    home_score=self.home_score, away_score=self.away_score)


def parse_events(doc: dict[str, Any]) -> tuple[list[EspnEvent], int]:
    """Events of a scoreboard or team-schedule body. Returns (events, entries skipped as unreadable)."""
    out: list[EspnEvent] = []
    skipped = 0
    for ev in doc.get("events") or []:
        e = _event(ev)
        if e is None:
            skipped += 1
        else:
            out.append(e)
    return out, skipped


def _event(ev: dict[str, Any]) -> EspnEvent | None:
    comp = (ev.get("competitions") or [{}])[0]
    sides = {c.get("homeAway"): c for c in comp.get("competitors") or []}
    home, away = sides.get("home"), sides.get("away")
    when = ev.get("date") or comp.get("date")
    if not ev.get("id") or not when or not home or not away:
        return None
    try:
        tip = parse_utc(when)
        home_id, away_id = str(home["team"]["id"]), str(away["team"]["id"])
    except (KeyError, TypeError, ValueError):
        return None
    status = comp.get("status") or ev.get("status") or {}
    typ = status.get("type") or {}
    year = (ev.get("season") or {}).get("year")
    return EspnEvent(
        event_id=str(ev["id"]), season=int(year) if year else tip.year + (1 if tip.month >= 7 else 0), tip_utc=tip,
        home_id=home_id, away_id=away_id,
        home_name=str(home["team"].get("displayName") or ""), away_name=str(away["team"].get("displayName") or ""),
        state=str(typ.get("state") or "pre"), status_name=str(typ.get("name") or ""),
        period=_int(status.get("period")), clock_s=_float(status.get("clock")),
        display_clock=status.get("displayClock"),
        home_score=_score(home.get("score")), away_score=_score(away.get("score")),
        neutral_site=bool(comp.get("neutralSite")), conference_game=bool(comp.get("conferenceCompetition")),
        odds=[o for o in comp.get("odds") or [] if isinstance(o, dict)],
    )


def rows_from_scoreboard(ev: EspnEvent, fetched_at: datetime, raw_ref: str, label: SnapshotLabel,
                         game_id: str | None) -> list[SnapshotRow]:
    """Current values of every provider carried in the scoreboard feed, for a game not yet final."""
    rows: list[SnapshotRow] = []
    if ev.state == "post":
        return rows
    for item in ev.odds:
        book = _book(item)
        if book is None:
            continue
        phase = Phase.LIVE if ev.state == "in" or "live" in book.lower() else Phase.PREGAME
        ps, ml, tot = item.get("pointSpread") or {}, item.get("moneyline") or {}, item.get("total") or {}
        hto, ato = item.get("homeTeamOdds") or {}, item.get("awayTeamOdds") or {}
        values = _Values(
            home_line=_num(_latest(ps.get("home")).get("line")), away_line=_num(_latest(ps.get("away")).get("line")),
            home_spread_price=_price(_latest(ps.get("home")).get("odds")),
            away_spread_price=_price(_latest(ps.get("away")).get("odds")),
            home_ml=_first(_price(_latest(ml.get("home")).get("odds")), _price(hto.get("moneyLine"))),
            away_ml=_first(_price(_latest(ml.get("away")).get("odds")), _price(ato.get("moneyLine"))),
            total=_first(_num(_latest(tot.get("over")).get("line")), _num(item.get("overUnder"))),
            over_price=_first(_price(_latest(tot.get("over")).get("odds")), _price(item.get("overOdds"))),
            under_price=_first(_price(_latest(tot.get("under")).get("odds")), _price(item.get("underOdds"))),
        )
        flags = _top_level_spread(values, item)
        if ev.state == "in":
            flags.append("inplay_unverified")     # whether this value moves in play is not verified
        rows += _emit(ev, values, book, label, phase, fetched_at, fetched_at, raw_ref, game_id, False, flags)
    return rows


def rows_from_core_odds(doc: dict[str, Any], ev: EspnEvent, fetched_at: datetime, raw_ref: str,
                        label: SnapshotLabel, game_id: str | None, reported: bool) -> tuple[list[SnapshotRow], int]:
    """Rows of one core odds body. Returns (rows, providers skipped).

    reported=False: the `current` block of every provider, as a snapshot at the pull time.
    reported=True (finished game): the `close` and `open` blocks as close_reported / open_reported, keyed on
    the scheduled tip so a second pull adds nothing, with observed_post_event=True. The pull time is in
    fetched_at_utc. These are back-filled values and are never labelled as a live snapshot.
    """
    rows: list[SnapshotRow] = []
    skipped = 0
    for item in doc.get("items") or []:
        book = _book(item)
        if book is None:
            skipped += 1
            continue
        live_provider = "live" in book.lower()
        if reported and live_provider:
            skipped += 1                      # an in-game value frozen during the game, not a close
            continue
        if not reported:
            v = _block(item, "current")
            flags = _top_level_spread(v, item)
            hto, ato = item.get("homeTeamOdds") or {}, item.get("awayTeamOdds") or {}
            v.home_spread_price = _first(v.home_spread_price, _price(hto.get("spreadOdds")))
            v.away_spread_price = _first(v.away_spread_price, _price(ato.get("spreadOdds")))
            v.home_ml = _first(v.home_ml, _price(hto.get("moneyLine")))
            v.away_ml = _first(v.away_ml, _price(ato.get("moneyLine")))
            v.total = _first(v.total, _num(item.get("overUnder")))
            v.over_price = _first(v.over_price, _price(item.get("overOdds")))
            v.under_price = _first(v.under_price, _price(item.get("underOdds")))
            phase = Phase.LIVE if ev.state == "in" or live_provider else Phase.PREGAME
            if ev.state == "in" and not live_provider:
                flags.append("inplay_unverified")
            rows += _emit(ev, v, book, label, phase, fetched_at, fetched_at, raw_ref, game_id, False, flags)
            continue
        close, opened = _block(item, "close"), _block(item, "open")
        same = close.lines() == opened.lines() and not close.empty()
        rows += _emit(ev, close, book, SnapshotLabel.CLOSE_REPORTED, Phase.PREGAME, ev.tip_utc, fetched_at,
                      raw_ref, game_id, True, ["backfilled"])
        rows += _emit(ev, opened, book, SnapshotLabel.OPEN_REPORTED, Phase.PREGAME, ev.tip_utc, fetched_at,
                      raw_ref, game_id, True, ["backfilled"] + (["open_equals_close"] if same else []))
    return rows, skipped


@dataclass
class _Values:
    home_line: float | None = None
    away_line: float | None = None
    home_spread_price: int | None = None
    away_spread_price: int | None = None
    home_ml: int | None = None
    away_ml: int | None = None
    total: float | None = None
    over_price: int | None = None
    under_price: int | None = None

    def lines(self) -> tuple:
        return (self.home_line, self.away_line, self.home_ml, self.away_ml, self.total)

    def empty(self) -> bool:
        return all(x is None for x in self.lines())


def _block(item: dict[str, Any], name: str) -> _Values:
    h = (item.get("homeTeamOdds") or {}).get(name) or {}
    a = (item.get("awayTeamOdds") or {}).get(name) or {}
    t = item.get(name) or {}
    return _Values(
        home_line=_num(_american(h.get("pointSpread"))), away_line=_num(_american(a.get("pointSpread"))),
        home_spread_price=_price(_american(h.get("spread"))), away_spread_price=_price(_american(a.get("spread"))),
        home_ml=_price(_american(h.get("moneyLine"))), away_ml=_price(_american(a.get("moneyLine"))),
        total=_num(_american(t.get("total"))),
        over_price=_price(_american(t.get("over"))), under_price=_price(_american(t.get("under"))),
    )


def _top_level_spread(v: _Values, item: dict[str, Any]) -> list[str]:
    """Fill a missing spread from the top-level `spread` (the home team's handicap, design 1.2)."""
    flags: list[str] = []
    if v.home_line is None and v.away_line is None and _float(item.get("spread")) is not None:
        v.home_line = _float(item.get("spread"))
        flags.append("spread_from_top_level")
    if v.home_line is not None and v.away_line is None:
        v.away_line = -v.home_line if v.home_line != 0 else 0.0
    elif v.away_line is not None and v.home_line is None:
        v.home_line = -v.away_line if v.away_line != 0 else 0.0
    return flags


def _emit(ev: EspnEvent, v: _Values, book: str, label: SnapshotLabel, phase: Phase, snapshot_time: datetime,
          fetched_at: datetime, raw_ref: str, game_id: str | None, post_event: bool,
          flags: list[str]) -> list[SnapshotRow]:
    base = dict(source=Source.ESPN, book=book, snapshot_time_utc=snapshot_time, fetched_at_utc=fetched_at,
                season=ev.season, source_event_id=ev.event_id, raw_ref=raw_ref, game_id=game_id,
                market_phase=phase, snapshot_label=label, observed_post_event=post_event)
    rows: list[SnapshotRow] = []
    if v.home_line is not None and v.away_line is not None:
        rows.append(SnapshotRow(**base, market=Market.SPREAD, side=Side.TEAM, team_id=ev.home_id,
                                line=v.home_line, price_american=v.home_spread_price))
        rows.append(SnapshotRow(**base, market=Market.SPREAD, side=Side.TEAM, team_id=ev.away_id,
                                line=v.away_line, price_american=v.away_spread_price))
    if v.home_ml is not None and v.away_ml is not None:
        rows.append(SnapshotRow(**base, market=Market.MONEYLINE, side=Side.TEAM, team_id=ev.home_id,
                                price_american=v.home_ml))
        rows.append(SnapshotRow(**base, market=Market.MONEYLINE, side=Side.TEAM, team_id=ev.away_id,
                                price_american=v.away_ml))
    if v.total is not None:
        rows.append(SnapshotRow(**base, market=Market.TOTAL, side=Side.OVER, line=v.total,
                                price_american=v.over_price))
        rows.append(SnapshotRow(**base, market=Market.TOTAL, side=Side.UNDER, line=v.total,
                                price_american=v.under_price))
    for r in rows:
        for f in flags:
            r.flag(f)
    return rows


def _book(item: dict[str, Any]) -> str | None:
    """`{provider id}:{name}`; the id is the stable key, the name is a label that ESPN has changed before."""
    prov = item.get("provider") or {}
    if prov.get("id") in (None, ""):
        return None
    return f"{prov['id']}:{prov.get('name') or 'unknown'}"


def _latest(node: Any) -> dict[str, Any]:
    """Scoreboard blocks hold `open` and `close`; before tip `close` is the latest value."""
    node = node if isinstance(node, dict) else {}
    for key in ("close", "current"):
        if isinstance(node.get(key), dict):
            return node[key]
    return {}


def _american(node: Any) -> Any:
    return node.get("american") if isinstance(node, dict) else None


def _first(*values):
    return next((x for x in values if x is not None), None)


def _num(x: Any) -> float | None:
    """A point value: 6.5, "+6.5", "o145.5", "u145.5", "PK" or "EVEN" (0). Junk gives None."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    t = str(x).strip().upper()
    if t in ("PK", "PICK", "EVEN", "EV"):
        return 0.0
    try:
        return float(t.lstrip("OU").replace("+", ""))
    except ValueError:
        return None


def _price(x: Any) -> int | None:
    if isinstance(x, bool):
        return None
    try:
        return parse_american(x)
    except (TypeError, ValueError):
        return None


def _float(x: Any) -> float | None:
    try:
        return None if x is None or isinstance(x, bool) else float(x)
    except (TypeError, ValueError):
        return None


def _int(x: Any) -> int | None:
    f = _float(x)
    return None if f is None else int(f)


def _score(x: Any) -> int | None:
    """Scoreboard gives "63"; the team schedule gives {"value": 63.0}."""
    return _int(x.get("value") if isinstance(x, dict) else x)
