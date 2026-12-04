"""Schedule decisions, the gap detector and the run loop on fixtures (no network, no real sleep)."""
import copy
import json
from datetime import timedelta

import pytest
from _helpers import NOW, Clock, Transport, fixture

from msu_alpha.markets import http
from msu_alpha.markets.cadence import (detect_gap, due_label, in_play, next_slate_start, plan_sweeps, slate_day,
                                        tier_b_now)
from msu_alpha.markets.config import MarketsConfig
from msu_alpha.markets.runloop import Loop
from msu_alpha.markets.timeutil import iso_utc, parse_utc

pytest.importorskip("pyarrow")
SCHED = MarketsConfig.load().section("schedule")
TIP = parse_utc("2026-12-05T19:30:00Z")


def test_one_label_per_pull_only_before_tip_and_never_late():
    off, tol = SCHED["offsets_s"], SCHED["label_tolerance_s"]
    assert due_label(TIP, TIP - timedelta(hours=25), set(), off, tol) == (None, [])
    assert due_label(TIP, TIP - timedelta(hours=24) + timedelta(seconds=30), set(), off, tol) == ("t-24h", [])
    assert due_label(TIP, TIP - timedelta(hours=24) + timedelta(seconds=30), {"t-24h"}, off, tol) == (None, [])
    assert due_label(TIP, TIP - timedelta(hours=20), set(), off, tol) == (None, ["t-24h"])        # too late: missed
    assert due_label(TIP, TIP - timedelta(seconds=3500), set(), off, tol) == ("t-1h", ["t-24h"])
    assert due_label(TIP, TIP - timedelta(seconds=200), {"t-24h", "t-1h"}, off, tol) == ("close", [])
    assert due_label(TIP, TIP + timedelta(seconds=1), set(), off, tol) == (None, [])              # never after tip


def test_at_most_three_sweeps_on_a_game_day_and_none_without_games():
    first = parse_utc("2026-12-05T14:00:00Z")                                    # 09:00 US-Eastern
    tips = [parse_utc(f"2026-12-05T{h}:00:00Z") for h in ("17", "19", "23")] + [parse_utc("2026-12-06T00:00:00Z")] * 40
    later = plan_sweeps(first, tips, SCHED["sweeps"])
    assert later == [parse_utc("2026-12-05T16:00:00Z"), parse_utc("2026-12-05T23:50:00Z")]        # 1 h before the
    assert len(later) + 1 <= SCHED["sweeps"]["max_per_day"]                      # first tip, 10 min before the batch
    assert plan_sweeps(first, [], SCHED["sweeps"]) == []                         # a day without games
    assert plan_sweeps(first, [first + timedelta(minutes=20)], SCHED["sweeps"]) == []             # nothing worth a call
    assert plan_sweeps(first, tips, {**SCHED["sweeps"], "max_per_day": 1}) == []


def test_each_game_gets_its_snapshot_from_the_last_sweep_before_its_tip():
    s1, s2, s3 = (parse_utc(f"2026-12-05T{t}:00Z") for t in ("14:00", "16:00", "23:50"))
    early, evening = parse_utc("2026-12-05T17:00:00Z"), parse_utc("2026-12-06T00:00:00Z")
    assert not tier_b_now(early, s1, [s2, s3]) and tier_b_now(early, s2, [s3])
    assert not tier_b_now(evening, s2, [s3]) and tier_b_now(evening, s3, [])
    assert not tier_b_now(early, s3, [])                                         # already tipped: never stored
    tomorrow = next_slate_start(s3, 9)
    assert tomorrow == parse_utc("2026-12-06T14:00:00Z")
    assert not tier_b_now(parse_utc("2026-12-06T18:00:00Z"), s3, [tomorrow])     # belongs to the next slate day
    assert slate_day(parse_utc("2026-12-06T05:00:00Z"), 9).isoformat() == "2026-12-05"   # after midnight: same slate
    assert slate_day(parse_utc("2026-12-06T14:00:00Z"), 9).isoformat() == "2026-12-06"


def test_in_play_only_from_tip_to_final_with_a_hard_stop():
    assert not in_play(TIP, "pre", TIP - timedelta(seconds=1), 12600)
    assert in_play(TIP, "pre", TIP, 12600) and in_play(TIP, "in", TIP + timedelta(hours=2), 12600)
    assert not in_play(TIP, "post", TIP + timedelta(hours=2), 12600)
    assert not in_play(TIP, "in", TIP + timedelta(seconds=12601), 12600)


def test_gap_detector():
    beat = {"at_utc": iso_utc(NOW), "next_due_utc": iso_utc(NOW + timedelta(seconds=300)), "interval_s": 300}
    assert detect_gap(None, NOW) is None and detect_gap({}, NOW) is None
    assert detect_gap(beat, NOW + timedelta(seconds=310)) is None                # on time
    assert detect_gap(beat, NOW + timedelta(seconds=599)) is None                # late, but not a whole interval
    gap = detect_gap(beat, NOW + timedelta(hours=2))                             # the Mac slept
    assert gap.missed_s == 7200 and gap.late_s == 6900 and gap.last_poll_utc == iso_utc(NOW)
    minute = {"at_utc": iso_utc(NOW), "next_due_utc": iso_utc(NOW + timedelta(seconds=60)), "interval_s": 60}
    assert detect_gap(minute, NOW + timedelta(seconds=170)) is None              # floor of 120 s
    assert detect_gap(minute, NOW + timedelta(seconds=200)) is not None


# ------------------------------------------------------------------ the loop

def loop_on_kalshi(tmp_path, monkeypatch, start):
    root = tmp_path / "root"
    root.mkdir()
    (root / "host.yaml").write_text("sources:\n  kalshi: {enabled: true}\n")
    monkeypatch.setenv("MSU_MARKETS_ROOT", str(root))
    clock = Clock(start)
    monkeypatch.setattr(http, "utc_now", clock)
    doc = fixture("kalshi_events.json")
    ev = doc["events"][2]
    one = {"event": {k: v for k, v in ev.items() if k != "markets"}, "markets": copy.deepcopy(ev["markets"])}
    state = {"one": one}
    transport = Transport([("status=settled", {"events": [], "cursor": ""}),
                           ("/events/KXNCAAMBGAME-T3", lambda u, h: state["one"]), ("/events", doc)])
    loop = Loop(transport=transport, sleep=lambda s: None, now=clock)
    return loop, transport, clock, state, root


def test_loop_sweeps_once_then_idles_and_reports_a_gap(tmp_path, monkeypatch):
    loop, transport, clock, _, root = loop_on_kalshi(tmp_path, monkeypatch, NOW)
    wake = loop.cycle()
    assert len(transport.calls) == 2                         # first sweep of the slate day: slate + results
    assert wake.reason == "idle" and wake.seconds == 300     # the heartbeat; the next sweep is an hour away
    plan = loop.collector.state.data["sweeps"]["kalshi:2026-12-03"]
    assert len(plan["done"]) == 1 and [x[11:16] for x in plan["planned"]] == ["06:00", "06:50"]
    stored = {r.source_event_id.rsplit("-", 1)[0][-2:] for r in loop.collector.pending}
    assert stored == {"T3"}          # Michigan State now; T2 waits for the last sweep before its tip; T4 tips
    clock.t += timedelta(seconds=300)                        # in the next slate day
    loop.cycle()
    assert len(transport.calls) == 2                         # an idle cycle makes no request
    clock.t += timedelta(hours=2)                            # the Mac slept through both planned sweeps
    loop.cycle()
    loop.cycle()
    plan = loop.collector.state.data["sweeps"]["kalshi:2026-12-03"]             # the state is re-read each cycle
    assert len(transport.calls) == 3 and len(plan["done"]) == 3      # one late sweep, the other is not made up
    log = (root / "logs" / "collector.log").read_text()
    assert "GAP: no polling from 2026-12-04T05:05:00" in log and "cycle 4" in log
    gaps = [json.loads(x) for x in (root / "logs" / "gaps.jsonl").read_text().splitlines()]
    assert len(gaps) == 1 and gaps[0]["missed_s"] == 7200
    beat = json.loads((root / "state" / "heartbeat.json").read_text())
    assert beat["cycle"] == 4 and beat["at_utc"] == iso_utc(clock.t)
    loop._flush()
    record = json.loads(next((root / "run_records").rglob("run_*.json")).read_text())
    assert record["requests_by_source"] == {"kalshi": 3} and record["rows_by_source"] == {"kalshi": 8}   # Michigan State, both sweeps
    assert any(n.startswith("gap ") for n in record["notes"]) and "count kalshi_requests_today=3" in record["notes"]
    from msu_alpha.markets.config import REPO
    assert REPO not in (root / "run_records").resolve().parents      # the loop never writes into the repo


def test_loop_follows_a_michigan_state_game_from_label_to_final(tmp_path, monkeypatch):
    loop, transport, clock, state, root = loop_on_kalshi(tmp_path, monkeypatch, TIP - timedelta(seconds=3590))
    assert loop.cycle().reason == "idle"                     # new slate day: the sweep carries the t-1h label
    clock.t = TIP - timedelta(seconds=299)
    assert loop.cycle().reason == "label:tip:kalshi"         # the sweep before the tips carries the close label
    assert len(transport.urls("/events/KXNCAAMBGAME-T3")) == 0 and len(transport.calls) == 3
    clock.t = TIP + timedelta(seconds=1)
    for _ in range(3):                                       # in play: one call a minute for the one game
        assert loop.cycle().reason == "msu_inplay"
        clock.t += timedelta(seconds=60)
    clock.t += timedelta(seconds=1)
    assert loop.cycle().reason == "msu_inplay" and len(transport.urls("/events/KXNCAAMBGAME-T3")) == 4
    for m in state["one"]["markets"]:
        m.update(status="finalized", result="yes" if m["yes_sub_title"] == "Michigan St." else "no")
    clock.t += timedelta(seconds=60)
    loop.cycle()                                             # the poll sees the final
    clock.t += timedelta(seconds=60)
    loop.cycle()                                             # the final is stored, once
    for _ in range(3):
        clock.t += timedelta(seconds=60)
        assert loop.cycle().reason != "msu_inplay"
    assert len(transport.urls("/events/KXNCAAMBGAME-T3")) == 6           # polling stopped at the final
    loop._flush()
    import pyarrow.parquet as pq
    labels = [r["snapshot_label"] for f in (root / "snapshots").rglob("*.parquet")
              for r in pq.read_table(f).to_pylist() if r["team_id"] == "127"]
    assert labels.count("t-1h") == 1 and labels.count("close") == 1 and labels.count("inplay_1m") == 4
    log = (root / "logs" / "collector.log").read_text()
    assert "final seen, in-play polling stops" in log and "final stored" in log
    assert loop.collector.calls_today("kalshi") <= loop.collector.allowance["kalshi"]

    before = len(transport.calls)
    again = Loop(transport=transport, sleep=lambda s: None, now=clock)          # a restart resumes, repeats nothing
    again.cycle()
    assert len(transport.calls) == before and len(again.msu) == 1


def test_a_sweep_that_got_no_answer_is_tried_again_and_not_counted(tmp_path, monkeypatch):
    loop, transport, clock, _, root = loop_on_kalshi(tmp_path, monkeypatch, NOW)
    good = transport.routes

    def down(url, headers):
        raise OSError("network is down")
    transport.routes = [("/events", down)]
    loop.cycle()                                             # the loop survives and logs it
    plan = loop.collector.state.data["sweeps"]["kalshi:2026-12-03"]
    assert plan["done"] == [] and loop.collector.calls_today("kalshi") == 0
    assert "kalshi failed" in (root / "logs" / "collector.log").read_text()
    transport.routes = good
    clock.t += timedelta(seconds=300)
    loop.cycle()
    plan = loop.collector.state.data["sweeps"]["kalshi:2026-12-03"]
    assert len(plan["done"]) == 1 and loop.collector.calls_today("kalshi") == 2


def test_a_command_run_by_hand_and_the_loop_do_not_overwrite_each_other(tmp_path, monkeypatch):
    loop, transport, clock, _, root = loop_on_kalshi(tmp_path, monkeypatch, NOW)
    loop.cycle()
    from msu_alpha.markets.collector import Collector
    other = Collector(loop.cfg, transport=transport, sleep=lambda s: None, now=clock, records_dir=tmp_path / "rec")
    with other.state.locked():                               # e.g. a back-fill started in a terminal
        other.state.data["done"]["kalshi:history:X"] = "2026-12-04T05:01:00.000000Z"
        other.state.data["calls"].setdefault("kalshi:backfill", {})["2026-12-04"] = 5
    clock.t += timedelta(seconds=300)
    loop.cycle()                                             # the loop reads the file again before it writes
    state = json.loads((root / "state" / "collector_state.json").read_text())
    assert state["done"]["kalshi:history:X"] and state["calls"]["kalshi:backfill"]["2026-12-04"] == 5
    assert state["calls"]["kalshi"]["2026-12-04"] == 2
