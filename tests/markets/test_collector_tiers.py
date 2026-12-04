"""The collector end to end on fixtures: gates, tiers, request budget, stops, conditional requests, identity
stripping, key redaction, matching and the prediction-market check. No network (conftest)."""
import copy
import json
from datetime import timedelta

import pytest
from _helpers import NOW, Clock, Transport, config, fixture, stored_text

from msu_alpha.markets import checks, http
from msu_alpha.markets.collector import Collector, SourceStopped
from msu_alpha.markets.config import MarketsConfig, SourceDisabled
from msu_alpha.markets.http import Response
from msu_alpha.markets.models import Market, Side, SnapshotLabel, SnapshotRow, Source
from msu_alpha.markets.parse import finalise

pytest.importorskip("pyarrow")
import pyarrow.parquet as pq  # noqa: E402


def collector(tmp_path, monkeypatch, routes, *enabled, headers=None, **changes):
    clock = Clock()
    monkeypatch.setattr(http, "utc_now", clock)
    transport = Transport(routes, headers)
    col = Collector(config(tmp_path, monkeypatch, *enabled, **changes), transport=transport, sleep=lambda s: None,
                    now=clock, records_dir=tmp_path / "records")
    return col, transport, clock


def settled(doc):
    ev = copy.deepcopy(doc["events"][3])
    for m in ev["markets"]:
        m.update(status="finalized", result="yes" if m["yes_sub_title"] == "Yale" else "no")
    return {"events": [ev], "cursor": ""}


def kalshi_routes():
    doc = fixture("kalshi_events.json")
    return [("status=settled", settled(doc)), ("/events", doc)]


def snapshot_rows(col):
    files = list((col.root / "snapshots").rglob("*.parquet"))
    return [r for f in files for r in pq.read_table(f).to_pylist()]


# ------------------------------------------------------------------ gates

def test_source_that_is_not_switched_on_raises_before_any_request(tmp_path, monkeypatch):
    col, transport, _ = collector(tmp_path, monkeypatch, kalshi_routes())
    for source in ("kalshi", "polymarket", "cbbd", "espn"):
        with pytest.raises(SourceDisabled):
            col.sweep(source)
        with pytest.raises(SourceDisabled):
            col.backfill(source, 2027)
    assert transport.calls == []


def test_espn_stays_refused_even_when_the_host_file_switches_it_on(tmp_path, monkeypatch):
    """The decision on record is 'No ESPN in the collector'; a host switch alone must not open it."""
    monkeypatch.setenv("MSU_MARKETS_ROOT", str(tmp_path / "root"))
    (tmp_path / "root").mkdir()
    (tmp_path / "root" / "host.yaml").write_text("sources:\n  espn: {enabled: true}\n  kalshi: {enabled: true}\n"
                                                 "  cbbd: {enabled: true, decision: 'recorded: forged'}\n")
    cfg = MarketsConfig.load_for_host()
    assert cfg.is_enabled("espn") and cfg.activity("espn")[0] is False
    assert cfg.activity("kalshi") == (True, "active")
    assert cfg.source("cbbd")["decision"].startswith("recorded 2026-12-04")      # only `enabled` can be set
    monkeypatch.delenv("CBBD_API_KEY", raising=False)
    assert cfg.activity("cbbd") == (False, "waiting for key CBBD_API_KEY")
    transport = Transport([])
    col = Collector(cfg, transport=transport, records_dir=tmp_path / "records")
    with pytest.raises(SourceDisabled):
        col.sweep("espn")
    with pytest.raises(SourceDisabled):
        col.sweep("cbbd")                                                        # no call without the key
    assert transport.calls == []
    assert MarketsConfig.load().is_enabled("kalshi") is False                    # the repo file ships disabled


# ------------------------------------------------------------------ tiers

def test_kalshi_sweep_keeps_one_pregame_snapshot_per_game_and_stores_unmatched(tmp_path, monkeypatch):
    col, transport, clock = collector(tmp_path, monkeypatch, kalshi_routes(), "kalshi")
    later = [NOW + timedelta(hours=3)]                       # another sweep comes before the Yale game
    games = col.sweep("kalshi", lambda tips: later, first=True)
    col.finish()
    assert len(transport.calls) == 2                         # the whole slate in one call, the results in one
    assert len(games) == 4 and [g.key[-2:] for g in games if g.is_msu] == ["T3"]
    rows = snapshot_rows(col)
    by_event = {r["source_event_id"].rsplit("-", 1)[0][-2:] for r in rows}
    assert by_event == {"T2", "T3"}                          # T1 is in play, T4 waits for the later sweep
    assert all(r["game_id"] is None and "unmatched" in r["dq_flags"] for r in rows)      # stored, not dropped
    assert {r["team_id"] for r in rows if r["source_event_id"].endswith("T3-MIC") and r["side"] == "yes"} == {"127"}
    queue = (col.root / "match_queue").glob("*.jsonl")
    assert sum(len(p.read_text().splitlines()) for p in queue) == 4
    lines = [json.loads(x) for p in (col.root / "games" / "kalshi").rglob("*.jsonl") for x in p.read_text().splitlines()]
    assert {x["result"] for x in lines if x.get("result")} == {"Yale"}
    assert sum(x["involves_msu"] for x in lines) == 1

    clock.t += timedelta(hours=3)                            # the later sweep: Yale now, Radford never again
    col.sweep("kalshi", lambda tips: [], first=False)
    col.finish()
    again = snapshot_rows(col)
    radford = [r for r in again if "T2" in r["source_event_id"]]
    yale = [r for r in again if "T4" in r["source_event_id"]]
    assert len(radford) == 4 and len(yale) == 4 and len(transport.calls) == 3


def test_polymarket_sweep_strips_identity_fields_from_everything_stored(tmp_path, monkeypatch):
    event = fixture("polymarket_event.json")
    routes = [("/events/keyset", {"events": [event]}), ("closed=true", {"markets": []}),
              ("/markets/keyset", fixture("polymarket_markets.json"))]
    col, transport, _ = collector(tmp_path, monkeypatch, routes, "polymarket")
    games = col.sweep("polymarket", first=True)
    col.finish()
    assert len(transport.calls) == 3 and sum(g.is_msu for g in games) == 1 and len(games) == 3
    rows = snapshot_rows(col)
    assert len(rows) == 4 + 6                                # two other games (winner), Michigan State (all three)
    assert {r["market"] for r in rows if r["team_id"] == "127"} == {"moneyline", "spread"}
    text = stored_text(tmp_path)
    for value in ("ab" * 20, "cd" * 20, "ef" * 20, "Quiet-Trader", "someone"):
        assert value not in text, value                      # nowhere: raw bodies, manifest, rows, state, record
    bodies = stored_text(col.root / "raw" / "polymarket" / "markets_keyset") + stored_text(
        col.root / "raw" / "polymarket" / "events_keyset")
    for field in ("submitted_by", "resolvedBy", "proxyWallet", "pseudonym", "eventCreators"):
        assert field not in bodies, field                    # the fields themselves are gone from the bodies
    manifest = [json.loads(x) for p in (col.root / "raw" / "polymarket" / "manifest").glob("*.jsonl")
                for x in p.read_text().splitlines()]
    assert {"submitted_by", "resolvedBy"} <= set(manifest[0]["redacted_fields"])
    assert manifest[0]["sha256"] != manifest[0]["sha256_received"]
    assert "Michigan State Spartans" in text                 # market data itself is kept


def test_poll_of_a_michigan_state_game_labels_in_play_and_stops_at_the_final(tmp_path, monkeypatch):
    doc = fixture("kalshi_events.json")
    ev = doc["events"][2]
    one = {"event": {k: v for k, v in ev.items() if k != "markets"}, "markets": ev["markets"]}
    over = copy.deepcopy(one)
    for m in over["markets"]:
        m.update(status="finalized", result="yes" if m["yes_sub_title"] == "Michigan St." else "no")
    state = {"doc": one}
    col, transport, clock = collector(tmp_path, monkeypatch, [("/events/KXNCAAMBGAME-T3", lambda u, h: state["doc"]),
                                                              ("/events", doc)], "kalshi")
    msu = [g for g in col.sweep("kalshi", first=False) if g.is_msu][0]
    clock.t = msu.tip_utc - timedelta(seconds=3590)
    assert col.due(msu, clock.t) == "t-1h"
    assert col.poll(msu, SnapshotLabel.T_1H) == "pre" and col.due(msu, clock.t) is None      # taken once
    clock.t = msu.tip_utc + timedelta(seconds=120)
    assert col.poll(msu, SnapshotLabel.INPLAY_1M) == "in"
    state["doc"] = over
    clock.t += timedelta(seconds=60)
    assert col.poll(msu, SnapshotLabel.INPLAY_1M) == "post"                                  # the final
    col.finish()
    labels = {(r["snapshot_label"], r["market_phase"]) for r in snapshot_rows(col)}
    assert labels == {("sweep", "pregame"), ("t-1h", "pregame"), ("inplay_1m", "live")}
    lines = [json.loads(x) for p in (col.root / "games" / "kalshi").rglob("*.jsonl") for x in p.read_text().splitlines()]
    assert lines[-1]["result"] == "Michigan St." and lines[-1]["state"] == "post"


# ------------------------------------------------------------------ budget, stops, conditional requests

def test_request_budget_stops_the_source_for_the_day(tmp_path, monkeypatch):
    col, transport, clock = collector(tmp_path, monkeypatch, kalshi_routes(), "kalshi",
                                      kalshi={"budget": {"game_day": 1, "no_game_day": 1, "msu_game": 0}})
    with pytest.raises(SourceStopped, match="request budget of 1"):
        col.sweep("kalshi", first=True)                      # the slate call is allowed, the results call is not
    assert len(transport.calls) == 1 and col.calls_today("kalshi") == 1
    with pytest.raises(SourceStopped):
        col.sweep("kalshi")
    assert len(transport.calls) == 1
    clock.t += timedelta(days=1)                             # the stop ends with the day
    col.sweep("kalshi", first=False)
    assert len(transport.calls) == 2
    record = json.loads(col.finish().read_text())
    assert record["requests_by_source"] == {"kalshi": 2}
    assert "count kalshi_requests_today=1" in record["notes"]


def test_monthly_budget_and_low_remaining_allowance_stop_cbbd(tmp_path, monkeypatch):
    monkeypatch.setenv("CBBD_API_KEY", "secret-test-key-123")
    routes = [("/teams", []), ("/games", []), ("/lines", [])]
    col, transport, _ = collector(tmp_path, monkeypatch, routes, "cbbd", headers={"X-CallLimit-Remaining": "149"},
                                  cbbd={"budget": {"game_day": 9, "no_game_day": 9, "msu_game": 0, "month": 2}})
    col._get("cbbd", "https://api.collegebasketballdata.com/lines", {"season": "2027"}, "lines")
    stop = col.stopped("cbbd")
    assert stop and "149 calls left" in stop["reason"] and stop["until_utc"].startswith("2027-01-01")
    col.state.data["stopped"].clear()
    col._get("cbbd", "https://api.collegebasketballdata.com/lines", {"season": "2026"}, "lines")
    with pytest.raises(SourceStopped, match="month 2026-12"):
        col._get("cbbd", "https://api.collegebasketballdata.com/lines", {"season": "2025"}, "lines")
    assert len(transport.calls) == 2


@pytest.mark.parametrize("status", [401, 403, 429])
def test_a_refusal_stops_the_source_until_a_person_clears_it(tmp_path, monkeypatch, status):
    col, transport, clock = collector(tmp_path, monkeypatch, [("/events", Response(status, {}, b"{}"))], "kalshi",
                                      kalshi={"budget": {"game_day": 50, "no_game_day": 50, "msu_game": 0}})
    col.client.http = {**col.client.http, "max_retries": 1}
    with pytest.raises(SourceStopped, match=f"HTTP {status}"):
        col.sweep("kalshi")
    n = len(transport.calls)
    clock.t += timedelta(days=30)
    with pytest.raises(SourceStopped):
        col.sweep("kalshi")                                  # not retried later, not worked around
    assert len(transport.calls) == n and col.stopped("kalshi")["until_utc"] is None


def test_fresh_answers_are_not_asked_again_and_validators_are_sent_back(tmp_path, monkeypatch):
    answers = [Response(200, {"Cache-Control": "public, max-age=15", "ETag": '"v1"'}, b'{"events": []}'),
               Response(304, {"ETag": '"v1"'}, b"")]
    col, transport, clock = collector(tmp_path, monkeypatch, [("/events", lambda u, h: answers.pop(0))], "kalshi")
    url, params = "https://external-api.kalshi.com/trade-api/v2/events", {"series_ticker": "KXNCAAMBGAME"}
    assert col._get("kalshi", url, params, "a")[1] == {"events": []}
    assert col._get("kalshi", url, params, "b") == (None, None)                  # still fresh: no request
    assert len(transport.calls) == 1 and col.stats["kalshi_not_asked_still_fresh"] == 1
    clock.t += timedelta(seconds=16)
    entry, doc = col._get("kalshi", url, params, "c")
    assert transport.calls[1][2]["If-None-Match"] == '"v1"'
    assert entry.status == 304 and doc is None and col.stats["kalshi_not_modified"] == 1    # a 304 is success
    assert col.stopped("kalshi") is None


def test_user_agent_is_generic_and_no_cookie_or_contact_detail_is_sent(tmp_path, monkeypatch):
    col, transport, _ = collector(tmp_path, monkeypatch, kalshi_routes(), "kalshi")
    col.sweep("kalshi", first=False)
    sent = transport.calls[0][2]
    assert sent["User-Agent"] == "market-data-reader/0.1" and set(sent) == {"User-Agent", "Accept"}
    assert "@" not in json.dumps(sent) and "msu" not in sent["User-Agent"].lower()


# ------------------------------------------------------------------ CBBD: few calls, key never stored

TEAMS = [{"id": 1, "sourceId": "127", "school": "Michigan State"}, {"id": 2, "sourceId": "2181", "school": "Drake"},
         {"id": 3, "sourceId": "43", "school": "Yale"}, {"id": 4, "sourceId": "261", "school": "Vermont"}]
GAMES = [{"id": 9001, "sourceId": "401900004", "season": 2027, "startDate": "2026-12-03T00:00:00.000Z",
          "status": "final", "homeTeamId": 3, "awayTeamId": 4, "homePoints": 70, "awayPoints": 66},
         {"id": 9002, "sourceId": "401900001", "season": 2027, "startDate": "2026-12-05T19:30:00.000Z",
          "status": "scheduled", "homeTeamId": 1, "awayTeamId": 2}]
LINES = [{"gameId": 9001, "season": 2027, "startDate": "2026-12-03T00:00:00.000Z", "homeTeamId": 3, "awayTeamId": 4,
          "lines": [{"provider": "DraftKings", "spread": -4.5, "overUnder": 139.5, "homeMoneyline": -190,
                     "awayMoneyline": 160, "spreadOpen": -3.5, "overUnderOpen": 138.5}]},
         {"gameId": 9002, "season": 2027, "startDate": "2026-12-05T19:30:00.000Z", "homeTeamId": 1, "awayTeamId": 2,
          "lines": [{"provider": "DraftKings", "spread": -12.5, "overUnder": 141.5, "homeMoneyline": -900,
                     "awayMoneyline": 600}]},
         {"gameId": 9003, "season": 2027, "startDate": "2026-12-05T20:00:00.000Z", "homeTeamId": 3, "awayTeamId": 4,
          "lines": [{"provider": "DraftKings", "spread": -1.5, "overUnder": 150.0}]}]


def test_cbbd_backfill_then_one_call_a_day_and_the_key_is_never_stored(tmp_path, monkeypatch):
    key = "secret-test-key-123"
    monkeypatch.setenv("CBBD_API_KEY", key)
    routes = [("/teams", TEAMS), ("/games", GAMES), ("/lines", LINES)]
    col, transport, clock = collector(tmp_path, monkeypatch, routes, "cbbd", headers={"X-CallLimit-Remaining": "900"},
                                      cbbd={"spread_sign_verified": False})
    col.backfill("cbbd", 2027)
    assert col.calls_today("cbbd") == 0 and col.calls_today("cbbd", backfill=True) == 7     # its own budget
    record = json.loads(col.finish().read_text())
    windows = len(transport.urls("/lines"))
    assert windows == 3 and len(transport.urls("/games")) == 3 and len(transport.urls("/teams")) == 1
    assert record["requests_by_source"] == {"cbbd": 7}       # never one call per game
    assert all(h["Authorization"] == f"Bearer {key}" for _, _, h in transport.calls)
    assert key not in stored_text(tmp_path)                  # raw store, manifest, state, run record, queue
    assert "Authorization" not in stored_text(tmp_path) and "Bearer" not in stored_text(tmp_path)
    rows = snapshot_rows(col)
    final = [r for r in rows if r["game_id"] == "401900004"]
    assert {r["snapshot_label"] for r in final} == {"close_reported", "open_reported"}
    assert all("backfilled" in r["dq_flags"] and r["observed_post_event"] for r in final)
    assert all("spread_sign_unverified" in r["dq_flags"] for r in rows if r["market"] == "spread")
    assert {r["snapshot_label"] for r in rows if r["game_id"] == "401900001"} == {"sweep"}
    assert [r for r in rows if r["source_event_id"] == "9003"] and all(           # no ESPN ID: stored, unmatched
        r["game_id"] is None and "unmatched" in r["dq_flags"] for r in rows if r["source_event_id"] == "9003")
    assert "count cbbd_games_with_reported_close=3" in record["notes"]     # the fake answers the same game per window

    assert col.state.data["sweeps"]["cbbd:2026-12-03"]["done"]          # the back-fill stands for today's sweep
    before = len(transport.calls)
    col.sweep("cbbd", first=True)                            # the daily sweep: one /lines call, /games from cache
    assert len(transport.calls) == before + 1 and "/lines" in transport.calls[-1][1]
    msu = [g for g in col.sweep("cbbd", first=False) if g.is_msu][0]
    n = len(transport.calls)
    assert col.poll(msu, SnapshotLabel.T_1H) == "pre" and len(transport.calls) == n     # no per-game calls


# ------------------------------------------------------------------ the prediction-market check (XS-5)

def _row(source, side, team, prob=None, price=None, when=NOW):
    return SnapshotRow(source=source, book="kalshi" if source == Source.KALSHI else "100:Draft Kings",
                       market=Market.MONEYLINE, side=side, snapshot_time_utc=when, fetched_at_utc=when, season=2027,
                       source_event_id="e" if source != Source.KALSHI else f"k-{team}-{side.value}", raw_ref="r",
                       game_id="401900001", team_id=team, implied_prob=prob, price_american=price,
                       snapshot_label=SnapshotLabel.SWEEP)


@pytest.mark.parametrize("market_prob,flagged", [(0.70, True), (0.87, False)])
def test_prediction_market_is_compared_with_the_margin_free_book_probability(market_prob, flagged):
    book = [_row(Source.ESPN, Side.TEAM, "127", price=-900), _row(Source.ESPN, Side.TEAM, "2181", price=600)]
    exch = [_row(Source.KALSHI, Side.YES, "127", prob=market_prob), _row(Source.KALSHI, Side.NO, None, prob=1 - market_prob)]
    rows = finalise(book + exch).rows
    assert len(rows) == 4
    findings = checks.flag_exchange_vs_book(rows, threshold=0.05)
    yes = [r for r in rows if r.source == Source.KALSHI and r.side == Side.YES][0]
    assert ("XS-5" in yes.dq_flags) is flagged and bool(findings) is flagged
    if flagged:
        fair = [r for r in rows if r.source == Source.ESPN and r.team_id == "127"][0].fair_prob_power
        assert findings[0].team_id == "127" and abs(findings[0].max_diff - (fair - 0.70)) < 1e-9 and 0.85 < fair < 0.90
        assert all("XS-5" in r.dq_flags for r in rows if r.source == Source.ESPN and r.team_id == "127")
    late = finalise([_row(Source.KALSHI, Side.YES, "127", prob=0.5, when=NOW + timedelta(hours=3)),
                     _row(Source.KALSHI, Side.NO, None, prob=0.5, when=NOW + timedelta(hours=3))]).rows
    assert checks.flag_exchange_vs_book(rows + late, threshold=0.05, window_s=3600)[len(findings):] == []


def test_kalshi_game_matches_the_cbbd_game_key_and_is_checked_against_the_book(tmp_path, monkeypatch):
    """Team names -> ESPN team IDs through the CBBD team list, game -> ESPN event ID through match_game (teams and
    tip time); then the market's win probability is compared with the stored margin-free book probability."""
    monkeypatch.setenv("CBBD_API_KEY", "k")
    teams = TEAMS + [{"id": 5, "sourceId": "2000", "school": "Yale", "displayName": "Yale Other"}]   # shared name
    games = [dict(GAMES[1], startDate="2026-12-05T19:30:00.000Z")]
    lines = [LINES[1]]
    kalshi_doc = fixture("kalshi_events.json")
    routes = [("/teams", teams), ("/games", games), ("/lines", lines), ("status=settled", {"events": [], "cursor": ""}),
              ("/events", kalshi_doc)]
    col, transport, clock = collector(tmp_path, monkeypatch, routes, "cbbd", "kalshi",
                                      cbbd={"window_ahead_s": 172800})
    assert [g.game_id for g in col.sweep("cbbd", first=True)] == ["401900001"]
    col.finish()                                             # the book rows are in the store, not in memory
    again = Collector(col.cfg, transport=transport, sleep=lambda s: None, now=clock, records_dir=tmp_path / "records")
    assert again.xwalk.lookup("kalshi", name="Drake").espn_team_id == "2181"
    assert again.xwalk.lookup("kalshi", name="Yale").espn_team_id is None            # two teams: never guessed
    msu = [g for g in again.sweep("kalshi", first=False) if g.is_msu][0]
    assert msu.game_id == "401900001"
    again.finish()
    rows = [r for r in snapshot_rows(again) if r["source"] == "kalshi" and r["game_id"] == "401900001"]
    assert len(rows) == 4 and not any("unmatched" in r["dq_flags"] for r in rows)
    flagged = {(r["team_id"], r["side"]) for r in rows if "XS-5" in r["dq_flags"]}
    assert flagged == set()                                  # 0.875 against the book's 0.88: within 0.05
    for m in kalshi_doc["events"][2]["markets"]:             # move the market away from the book
        if m["yes_sub_title"] == "Michigan St.":
            m.update(yes_bid_dollars="0.6000", yes_ask_dollars="0.6200", no_bid_dollars="0.3800", no_ask_dollars="0.4000")
    clock.t += timedelta(hours=1)
    again.sweep("kalshi", first=False)
    again.finish()
    late = [r for r in snapshot_rows(again) if r["source"] == "kalshi" and r["team_id"] == "127"
            and r["snapshot_time_utc"] == clock.t]
    assert len(late) == 1 and "XS-5" in late[0]["dq_flags"]
    found = [json.loads(x) for p in (again.root / "checks").glob("*.jsonl") for x in p.read_text().splitlines()]
    assert any(f["cross_source"] and f["cross_source"][0]["game_id"] == "401900001" for f in found)
