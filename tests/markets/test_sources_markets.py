"""Parsers of the three slate sources on small fixtures: Kalshi and Polymarket (shape recorded from the public
endpoints on 2026-12-04), ESPN (synthetic; the source is gated off)."""
from _helpers import NOW, fixture

from msu_alpha.markets.models import Market, Phase, Side, SnapshotLabel
from msu_alpha.markets.parse import finalise
from msu_alpha.markets.sources import espn, kalshi, polymarket
from msu_alpha.markets.timeutil import parse_utc

MSU = {"Michigan St.": "127", "Michigan State Spartans": "127"}


def test_kalshi_events_give_tip_state_and_teams_from_the_milestone():
    games = {g.event_ticker[-2:]: g for g in kalshi.parse_events(fixture("kalshi_events.json"))}
    assert [games[k].state for k in ("T1", "T2", "T3")] == ["in", "pre", "pre"]
    msu = games["T3"]
    assert msu.tip_utc == parse_utc("2026-12-05T19:30:00Z") and msu.season == 2027
    assert msu.teams == ["Drake", "Michigan St."] and (msu.away, msu.home) == ("Drake", "Michigan St.")


def test_kalshi_rows_are_yes_and_no_pairs_that_sum_to_one():
    g = [x for x in kalshi.parse_events(fixture("kalshi_events.json")) if x.event_ticker.endswith("T3")][0]
    rows = kalshi.rows_from_game(g, NOW, "raw/x", SnapshotLabel.T_24H, None, MSU)
    assert len(rows) == 4 and {r.side for r in rows} == {Side.YES, Side.NO}
    res = finalise(rows)
    assert res.quarantine == [] and len(res.rows) == 4
    yes = [r for r in res.rows if r.side == Side.YES and r.team_id == "127"][0]
    assert (yes.bid, yes.ask, yes.volume, yes.market, yes.market_phase) == (0.87, 0.88, 1200.0, Market.MONEYLINE, Phase.PREGAME)
    assert abs(yes.implied_prob - 0.875) < 1e-9 and abs(yes.booksum - 1.0) < 1e-9
    assert all("unmatched" in r.dq_flags and r.snapshot_label == SnapshotLabel.T_24H for r in res.rows)


def test_kalshi_single_event_body_and_settled_result():
    doc = fixture("kalshi_events.json")
    ev = doc["events"][2]
    for m in ev["markets"]:
        m.update(status="finalized", result="yes" if m["yes_sub_title"] == "Michigan St." else "no")
    g = kalshi.parse_events({"event": {k: v for k, v in ev.items() if k != "markets"}, "markets": ev["markets"]})[0]
    assert g.state == "post" and g.result == "Michigan St." and g.tip_utc is None


def test_kalshi_candles_both_spellings_are_backfilled_rows_at_the_candle_time():
    g = [x for x in kalshi.parse_events(fixture("kalshi_events.json")) if x.event_ticker.endswith("T3")][0]
    market = g.markets[1]
    rows = kalshi.rows_from_candles(fixture("kalshi_candles.json"), g, market, NOW, "raw/c", None, MSU)
    assert len(rows) == 3 and all(r.snapshot_label == SnapshotLabel.MOVEMENT and "backfilled" in r.dq_flags
                                  and r.observed_post_event and r.snapshot_time_utc != NOW for r in rows)
    assert rows[1].last == 0.87 and rows[0].last is None and rows[0].team_id == "127"
    old = {"candlesticks": [{"end_period_ts": 1796498940, "yes_bid": {"close": "0.4000"}, "yes_ask": {"close": "0.4200"},
                             "price": {"close": "0.4100"}, "volume": "7.00", "open_interest": "9.00"}]}
    r = kalshi.rows_from_candles(old, g, market, NOW, "raw/c", None, MSU)[0]
    assert (r.bid, r.ask, r.last, r.volume, r.open_interest) == (0.40, 0.42, 0.41, 7.0, 9.0)


def test_polymarket_winner_listing_keeps_only_mens_games():
    games = polymarket.games_from_markets(fixture("polymarket_markets.json"))
    assert [g.slug for g in games] == ["cbb-rad-ecu-2026-12-04", "cbb-drake-mst-2026-12-05", "cbb-yale-uvm-2026-12-04"]
    msu = games[1]
    assert msu.tip_utc == parse_utc("2026-12-05T19:30:00Z") and msu.teams == ["Drake Bulldogs", "Michigan State Spartans"]
    assert msu.token("Michigan State Spartans") == "9002002" and msu.state == "pre"


def test_polymarket_rows_winner_spread_and_total():
    g = polymarket.games_from_events(fixture("polymarket_event.json"))[0]
    rows = polymarket.rows_from_game(g, NOW, "raw/p", SnapshotLabel.T_1H, None, MSU, ("moneyline", "spreads", "totals"))
    res = finalise(rows)
    assert res.quarantine == [] and len(res.rows) == 6
    win = {r.team_id: r for r in res.rows if r.market == Market.MONEYLINE}
    assert abs(win["127"].implied_prob - 0.87) < 1e-9 and win["127"].side == Side.NO and win["127"].bid == 0.865
    spread = {r.team_id: r.line for r in res.rows if r.market == Market.SPREAD}
    assert spread == {"127": -12.5, None: 12.5}
    total = {r.side: r for r in res.rows if r.market == Market.TOTAL}
    assert total[Side.OVER].line == 141.5 and abs(total[Side.OVER].implied_prob - 0.51) < 1e-9
    only_winner = polymarket.rows_from_game(g, NOW, "raw/p", SnapshotLabel.SWEEP, None, MSU)
    assert len(only_winner) == 2


def test_polymarket_history_and_midpoint():
    g = polymarket.games_from_events(fixture("polymarket_event.json"))[0]
    rows = polymarket.rows_from_history(fixture("polymarket_history.json"), g, "Michigan State Spartans", NOW,
                                        "raw/h", None, MSU)
    assert len(rows) == 4 and rows[0].implied_prob == 0.86 and rows[0].team_id == "127"
    assert all("backfilled" in r.dq_flags and r.snapshot_label == SnapshotLabel.MOVEMENT for r in rows)
    g.state = "in"
    mid = polymarket.row_from_midpoint({"mid": "0.91"}, g, "Michigan State Spartans", NOW, "raw/m",
                                       SnapshotLabel.INPLAY_1M, None, MSU)
    assert mid[0].implied_prob == 0.91 and mid[0].market_phase == Phase.LIVE
    assert polymarket.row_from_midpoint({"error": "no book"}, g, "x", NOW, "raw/m", SnapshotLabel.INPLAY_1M, None, {}) == []


def test_espn_scoreboard_events_clock_score_and_rows():
    events, skipped = espn.parse_events(fixture("espn_scoreboard.json"))
    assert skipped == 1 and [e.state for e in events] == ["pre", "pre", "in", "post"]
    msu, live, done = events[0], events[2], events[3]
    assert msu.involves_msu and msu.tip_utc == parse_utc("2026-12-05T19:30:00Z") and msu.season == 2027
    assert (live.clock_s, live.period, live.home_score, live.away_score) == (754.0, 2, 40, 38)
    assert done.to_game().status == "final" and done.to_game().home_score == 70
    rows = finalise(espn.rows_from_scoreboard(msu, NOW, "raw/s", SnapshotLabel.SWEEP, msu.event_id)).rows
    assert len(rows) == 6 and {r.book for r in rows} == {"100:Draft Kings"}
    spread = {r.team_id: (r.line, r.price_american) for r in rows if r.market == Market.SPREAD}
    assert spread == {"127": (-12.5, -112), "2181": (12.5, -108)}
    ml = [r for r in rows if r.market == Market.MONEYLINE and r.team_id == "127"][0]
    assert ml.price_american == -900 and 0.8 < ml.fair_prob_power < 0.9
    assert espn.rows_from_scoreboard(done, NOW, "raw/s", SnapshotLabel.SWEEP, done.event_id) == []
    assert all(r.market_phase == Phase.LIVE and "inplay_unverified" in r.dq_flags
               for r in espn.rows_from_scoreboard(live, NOW, "raw/s", SnapshotLabel.SWEEP, live.event_id))


def test_espn_core_odds_live_and_reported():
    msu = espn.parse_events(fixture("espn_scoreboard.json"))[0][0]
    doc = fixture("espn_core_odds.json")
    rows, _ = espn.rows_from_core_odds(doc, msu, NOW, "raw/o", SnapshotLabel.T_1H, msu.event_id, reported=False)
    assert {r.market_phase for r in rows if "Live" in r.book} == {Phase.LIVE}
    assert {r.snapshot_label for r in rows} == {SnapshotLabel.T_1H} and all(r.snapshot_time_utc == NOW for r in rows)
    back, skipped = espn.rows_from_core_odds(doc, msu, NOW, "raw/o", SnapshotLabel.CLOSE_REPORTED, msu.event_id, True)
    assert skipped == 1 and not any("Live" in r.book for r in back)          # live provider is never a close
    assert {r.snapshot_label for r in back} == {SnapshotLabel.CLOSE_REPORTED, SnapshotLabel.OPEN_REPORTED}
    assert all(r.observed_post_event and "backfilled" in r.dq_flags and r.snapshot_time_utc == msu.tip_utc
               and r.fetched_at_utc == NOW for r in back)
    opened = {r.team_id: r.line for r in back if r.market == Market.SPREAD and r.snapshot_label == SnapshotLabel.OPEN_REPORTED}
    assert opened == {"127": -11.5, "2181": 11.5}
    assert finalise(back).quarantine == []
