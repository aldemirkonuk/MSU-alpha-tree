"""The engine on made-up games whose truth is known (tests/reason/reason_synth.py)."""
import pytest

import reason_synth as synth
from msu_alpha.reason import CANDIDATES, CERTAIN, GameEngine, GateFailed

SEEDS = (1, 2, 3, 4, 5)


@pytest.mark.parametrize("seed", SEEDS)
def test_windows_tile_the_game_clock(make, seed):
    e, _ = make(seed)
    assert len(e.windows) == len(e.stops) - 1
    assert e.windows[0].start_elapsed_s == 0 and e.windows[-1].end_elapsed_s == 2400
    for a, b in zip(e.windows, e.windows[1:]):
        assert a.end_elapsed_s == b.start_elapsed_s
    assert sum(w.length_s for w in e.windows) == 2400
    for k, w in enumerate(e.windows):                 # a window lies between its two stops
        assert e.stops[k].elapsed_s == w.start_elapsed_s and e.stops[k + 1].elapsed_s == w.end_elapsed_s


@pytest.mark.parametrize("seed", SEEDS)
def test_no_substitution_inside_a_window(make, seed):
    e, _ = make(seed)
    for i, r in enumerate(e.rows):
        if r["ptype"] == "Substitution":
            assert e.row_place[i][0] == "stop"
    for w in e.windows:
        assert all(e.rows[i]["ptype"] != "Substitution" for i in w.rows)
    causes = {c for d in e.stops for c in d.causes}
    assert {"game_start", "foul", "free_throw", "violation", "timeout", "substitution", "period_end",
            "period_start", "game_end"} <= causes
    assert all(d.logged_whistle for d in e.stops)     # every stop of the made-up game has its own row


@pytest.mark.parametrize("seed", SEEDS)
def test_clean_feed_every_window_certain_and_true(make, seed):
    e, b = make(seed)
    for w in e.windows:
        if w.length_s <= 0:
            continue
        truth = synth.truth_at(b, w.period, (w.start_clock_s + w.end_clock_s) / 2)
        for side in ("home", "away"):
            lu = e.lineup[side][w.index]
            assert lu.status == CERTAIN and lu.closed and not lu.candidates
            assert {int(p) for p in lu.players} == truth[side]
            assert lu.rows                             # the answer names the rows it rests on
    assert e.summary()["same_ten_known_share"] == 1.0


@pytest.mark.parametrize("seed", SEEDS)
def test_on_court_by_clock_reading(make, seed):
    e, b = make(seed)
    tol = e.tolerance_s
    certain = 0
    for elapsed in range(5, 2400, 7):
        period, clock = (1, 1200 - elapsed) if elapsed <= 1200 else (2, 2400 - elapsed)
        truth = synth.truth_at(b, period, clock)
        near_change = any(abs(e.elapsed((p, c)) - elapsed) <= tol for p, c, _ in b.changes)
        for side in ("home", "away"):
            lu = e.on_court(side, (period, clock))
            assert e.on_court(side, float(elapsed)).players == lu.players      # both forms of time
            assert truth[side] <= {int(p) for p in lu.possible}
            if lu.status == CERTAIN:
                assert {int(p) for p in lu.players} == truth[side]
                certain += 1
            else:
                assert near_change and lu.status == CANDIDATES and lu.closed
            if not near_change:
                assert lu.status == CERTAIN
    assert certain > 500


def test_on_court_by_event_index_and_team_id(make):
    e, b = make(1)
    for i, snap in b.truth:
        row = e.rows[i]
        if row["ptype"] in ("JumpShot", "Defensive Rebound", "Offensive Rebound", "Steal"):
            src = next(n for n, r in enumerate(b.rows) if r["sourceId"] == row["play_id"])
            for side in ("home", "away"):
                lu = e.on_court(side, event=i)
                assert lu.status == CERTAIN and {int(p) for p in lu.players} == b.truth[src][1][side]
    assert e.on_court(1, (1, 600)).players == e.on_court("home", (1, 600)).players   # a team id of the record
    with pytest.raises(KeyError):
        e.on_court("visitors", (1, 600))


def test_same_ten_window_answer(make):
    e, _ = make(2)
    w = next(w for w in e.windows if w.length_s > 2 * e.tolerance_s + 2)
    t = (w.start_elapsed_s + w.end_elapsed_s) / 2
    ten = e.same_ten_window(t)
    assert ten.window == w.index and not ten.on_boundary and ten.status == CERTAIN
    assert ten.start_elapsed_s < t < ten.end_elapsed_s and ten.length_s == w.length_s
    assert ten.core == (w.start_elapsed_s + e.tolerance_s, w.end_elapsed_s - e.tolerance_s)
    assert ten.opens_after["stop"] == w.index and ten.closes_at["stop"] == w.index + 1
    assert ten.opens_after["causes"] and "players_entering" in ten.closes_at
    lo, hi, t0, t1 = ten.stint                           # the same ten by the rows, over several whistles
    assert lo <= w.index <= hi and t0 <= w.start_elapsed_s and t1 >= w.end_elapsed_s
    for k in range(lo, hi + 1):
        assert set(e.lineup["home"][k].players) == set(ten.home.players)
    if lo > 0:
        before = e.window(lo - 1)
        assert (set(before.home.players), set(before.away.players)) != (set(ten.home.players), set(ten.away.players))
    edge = e.same_ten_window(w.start_elapsed_s)
    assert edge.on_boundary and edge.window == w.index   # on a stop's reading: the window that starts there
    live = w.rows[0] if w.rows else None
    if live is not None:
        assert e.same_ten_window(event=live).window == w.index


def test_dead_balls_between_two_moments(make):
    e, _ = make(2)
    every = e.dead_balls()
    assert len(every) == len(e.stops) and every[0]["causes"][0] == "game_start"
    assert [d["elapsed_s"] for d in every] == sorted(d["elapsed_s"] for d in every)
    half = e.dead_balls((1, 1200), (1, 0))
    assert all(d["elapsed_s"] <= 1200 for d in half) and half == e.dead_balls((1, 0), (1, 1200))
    brk = next(d for d in every if "period_start" in d["causes"])
    assert brk["elapsed_s"] == 1200 and brk["players_entering"] == {"home": 2, "away": 2} and brk["rows"]


@pytest.mark.parametrize("seed", SEEDS)
def test_state_counts_with_the_rule_that_set_them(make, seed):
    e, b = make(seed)
    end = e.state((2, 0))
    assert (end.values["score_home"], end.values["score_away"]) == (b.score["home"], b.score["away"])
    assert end.values["period"] == 2
    assert end.changed_by["score_home"]["rule"] in ("made field goal", "free-throw attempt result")
    assert end.changed_by["score_home"]["row"] is not None and end.rows
    # after every row the score is the running score of the row, and fouls are the fouls called so far
    fouls = {}
    team = {"home": 0, "away": 0}
    for i, r in enumerate(e.rows):
        st = e.state(event=i)
        assert (st.values["score_home"], st.values["score_away"]) == (r["home_score"], r["away_score"])
        if r["period"] == 2 and e.rows[i - 1]["period"] == 1:
            team = {"home": 0, "away": 0}               # team fouls start again in the second half
        if r["ptype"] == "PersonalFoul":
            p = str(r["participants"][0]["id"])
            fouls[p] = fouls.get(p, 0) + 1
            team[r["side"]] += 1
            assert st.changed_by["team_fouls_" + r["side"]]["ttype"] == "T09"
        assert st.values["player_fouls"] == fouls
        assert (st.values["team_fouls_home"], st.values["team_fouls_away"]) == (team["home"], team["away"])
        for side, opp in (("home", "away"), ("away", "home")):
            want = "double_bonus" if team[opp] >= 10 else "one_and_one" if team[opp] >= 7 else "none"
            assert st.values["bonus_" + side] == want
    assert set(end.certainty.values()) <= {"certain", "inferred", "doubt"}
    assert end.certainty["score_home"] == "certain"


def test_team_fouls_are_in_doubt_after_a_technical_foul(packs, params):
    """The feed does not give the class of a technical foul, and only some count as team fouls."""
    record, plays, _ = synth.game(2)
    i = next(n for n, r in enumerate(plays) if r["playType"] == "PersonalFoul" and r["period"] == 1)
    tech = dict(plays[i], playType="Technical Foul", sourceId=str(int(plays[i]["sourceId"]) + 500000),
                id=plays[i]["id"] + 500000, playText="Technical foul")
    e = GameEngine(record, plays[:i + 1] + [tech] + plays[i + 1:], packs, params)
    side = "home" if tech["isHomeTeam"] else "away"
    opp = "away" if side == "home" else "home"
    row = next(n for n, r in enumerate(e.rows) if r["ptype"] == "Technical Foul")
    before, after = e.state(event=row - 1), e.state(event=row)
    assert before.certainty[f"team_fouls_{side}"] == "certain"
    assert after.certainty[f"team_fouls_{side}"] == "doubt" and after.certainty[f"bonus_{opp}"] == "doubt"
    assert after.certainty[f"team_fouls_{opp}"] == "certain" and after.certainty["score_home"] == "certain"
    assert e.state((2, 600)).certainty[f"team_fouls_{side}"] == "certain"      # a new half, a new count
    anchor = next(a for a in e.all_anchors if a.kind == "technical_foul")
    assert anchor.strength == "weak" and anchor.during_stop


def test_state_on_a_stop_reading_says_what_changes_there(make):
    e, _ = make(3)
    i = next(i for i, r in enumerate(e.rows) if r["ptype"] == "MadeFreeThrow" and r["scoring"])
    r = e.rows[i]
    at = e.state((r["period"], r["clock_s"]))
    assert at.at_stop and any(x.startswith("score_") for x in at.changing)
    w = next(w for w in e.windows if w.length_s > 4)
    inside = e.state((w.start_elapsed_s + w.end_elapsed_s) / 2 + 0.25)
    assert not inside.at_stop and inside.changing == ()


def test_possession_follows_the_ball(make):
    e, _ = make(4)
    for i, r in enumerate(e.rows):
        if r["ptype"] == "Defensive Rebound":
            assert e.state(event=i).values["possession_team"] == r["side"]
        if r["ptype"] == "JumpShot" and r["scoring"]:
            assert e.state(event=i).values["possession_team"] != r["side"]


@pytest.mark.parametrize("seed", SEEDS)
def test_anchors_name_who_what_when_where(make, seed):
    e, b = make(seed)
    kinds = {a.kind for a in e.all_anchors}
    assert {"field_goal_made", "field_goal_missed", "assist", "rebound_defensive", "foul", "free_throw_made",
            "turnover", "steal", "sub_in", "sub_out", "jump_ball"} <= kinds
    by_play = {r["sourceId"]: r for r in b.rows}
    for a in e.all_anchors:
        src = by_play[e.rows[a.row]["play_id"]]
        assert int(a.player) in {p["id"] for p in src["participants"]}
        assert a.side == ("home" if src["isHomeTeam"] else "away") or a.kind == "jump_ball"
        assert a.t_lo <= a.elapsed_s <= a.t_hi and (a.period, a.clock_s) == (src["period"], src["secondsRemaining"])
        if a.kind.startswith("field_goal"):
            loc = src["shotInfo"]["location"]
            assert a.strength == "strong" and a.place.kind == "feed_location"
            assert (a.place.x_m, a.place.y_m) == pytest.approx((loc["x"] * 0.03048, loc["y"] * 0.03048))
            assert int(a.player) == src["shotInfo"]["shooter"]["id"] and a.detail["value"] in (2, 3)
        if a.kind.startswith("free_throw"):
            assert a.during_stop and a.stop is not None and a.t_lo == a.t_hi == e.stops[a.stop].elapsed_s
            assert a.place is not None and a.place.kind == "rule" and a.place.rim_y_m == pytest.approx(4.191)
            # the line of the basket his team attacks in that period: where its tries lie
            assert a.place.end == e.attacked_end[(a.side, a.period)]["end"]
        if a.kind in ("sub_in", "sub_out"):
            assert a.strength == "weak" and a.place is None
        if a.kind in ("rebound_defensive", "steal", "turnover", "foul", "assist"):
            assert a.strength == "medium"
    # the anchors count what the builder scored
    t = e.tally()
    assert t["teams"]["home"]["points"] == b.score["home"] and t["teams"]["away"]["points"] == b.score["away"]
    assert sum(c["pf"] for c in t["players"].values()) == sum(b.fouls.values())
    for (side, p), c in t["players"].items():
        assert c["pf"] == b.fouls.get(int(p), 0)


def test_anchor_query_by_time_kind_and_player(make):
    e, _ = make(1)
    made = [a for a in e.all_anchors if a.kind == "field_goal_made"][5]
    got = e.anchors((made.period, made.clock_s + 1), (made.period, made.clock_s - 1))
    assert made in got and all(a.t_hi >= made.elapsed_s - 1 and a.t_lo <= made.elapsed_s + 1 for a in got)
    assert e.anchors(made.elapsed_s, made.elapsed_s, kinds=("field_goal_made",), player=made.player) == [made]
    assert all(a.side == "away" for a in e.anchors(team="away"))
    assert len(e.anchors()) == len(e.all_anchors)
    assert all(a.strength == "strong" for a in e.anchors(strength="strong"))


def test_unaccounted_names_who_must_still_be_on(make):
    e, b = make(1)
    w = next(w for w in e.windows if w.length_s > 12)
    t = (w.start_elapsed_s + w.end_elapsed_s) / 2
    five = {s: list(e.lineup[s][w.index].players) for s in ("home", "away")}
    bench = next(p for p in map(str, synth.ROSTER["home"]) if p not in five["home"])
    got = e.unaccounted({"home": five["home"][:3], "away": five["away"]}, t)
    assert set(got["home"].must_be_on) == set(five["home"][3:]) and got["home"].free_places == 2
    assert set(got["home"].entering_track_can_be) == set(five["home"][3:]) and got["home"].closed
    assert got["away"].must_be_on == () and got["away"].free_places == 0 and not got["away"].impossible
    # the impossible: a locked player who sits, six locked, the wrong team, a player nobody knows
    bad = e.unaccounted({"home": five["home"] + [bench]}, t)["home"]
    assert {k for k, _, _ in bad.impossible} == {"six_locked", "locked_on_bench"}
    assert ("locked_on_bench", bench) in {(k, p) for k, p, _ in bad.impossible}
    wrong = e.unaccounted([("away", five["home"][0])], t)["away"]
    assert wrong.impossible[0][0] == "wrong_team"
    ghost = e.unaccounted({"home": ["999"]}, t)["home"]
    assert ghost.impossible[0][0] == "unknown_player"
    # a plain list of player ids: the side is looked up
    assert e.unaccounted(five["home"], t)["home"].must_be_on == ()
    # by event index too
    assert e.unaccounted({"home": five["home"][:4]}, event=w.rows[0])["home"].free_places == 1


def test_reachable_region(make, params):
    e, _ = make(1)
    r = e.reachable((14.0, 7.6), 2.0)
    assert r.radius_m == params["max_player_speed_mps"] * 2.0 and len(r.sources) == 5 and r.certainty == "bound"
    assert r.contains((14.0, 7.6)) and r.contains((30.0, 7.6)) and not r.contains((35.0, 7.6))   # the floor ends
    assert not r.contains((14.0, 7.6 + 20.1)) and e.reachable((14.0, 7.6), 0).radius_m == 0
    slow = e.reachable((14.0, 7.6), 1.0, speed_mps=0.0)
    assert slow.radius_m < e.reachable((14.0, 7.6), 1.0).radius_m
    assert slow.bounds[0] < 0 and slow.bounds[2] > params["court_length_m"]


def test_contradictions(make):
    e, _ = make(1)
    w = next(w for w in e.windows if w.length_s > 12)
    t = (w.start_elapsed_s + w.end_elapsed_s) / 2
    home = list(e.lineup["home"][w.index].players)
    bench = next(p for p in map(str, synth.ROSTER["home"]) if p not in home)
    assert e.contradictions([{"player": p, "t": t, "xy": (10 + i, 5)} for i, p in enumerate(home)]) == []
    kinds = lambda obs: sorted(c.kind for c in e.contradictions(obs))      # noqa: E731
    assert kinds([{"player": bench, "t": t}]) == ["not_on_court"]
    assert kinds([{"player": p, "t": t} for p in home + [bench]]) == ["not_on_court", "six_on_court"]
    assert kinds([{"player": home[0], "t": t, "xy": (2, 2)}, {"player": home[0], "t": t, "xy": (20, 9)}]) == ["two_places"]
    assert kinds([{"player": home[0], "t": t, "xy": (2, 2)}, {"player": home[0], "t": t + 1, "xy": (26, 9)}]) == ["too_fast"]
    assert kinds([{"player": home[0], "t": t, "xy": (2, 2)}, {"player": home[0], "t": t + 1, "xy": (9, 4)}]) == []
    assert kinds([{"player": home[0], "side": "away", "t": t}]) == ["wrong_team"]
    assert kinds([{"player": "999", "t": t}]) == ["unknown_player"]
    c = e.contradictions([{"player": bench, "t": t}])[0]
    assert c.observations == (0,) and c.rows


def test_a_game_that_fails_the_gate_gives_nothing(packs, params):
    record, plays, _ = synth.game(1)
    bad = dict(record, homePoints=record["homePoints"] + 2)          # the rows do not reach the final score
    with pytest.raises(GateFailed) as x:
        GameEngine(bad, plays, packs, params)
    assert x.value.status == "broken_score"
    with pytest.raises(GateFailed) as x:
        GameEngine(None, plays, packs, params)
    assert x.value.status == "missing_record"
    one_side = [dict(r, isHomeTeam=False if r["isHomeTeam"] is not None else None) for r in plays]
    with pytest.raises(GateFailed):
        GameEngine(record, one_side, packs, params)
