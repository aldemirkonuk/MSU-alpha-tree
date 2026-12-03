"""Item 4 of the data-platform pack (play-by-play corrections): tools/specgen/platform/pbp_versions.py.

Everything above the last section runs without private data. The game is hand-built, with made-up teams, players
and text, in the row shape of the licensed play-by-play (all 33 fields). The last section is a smoke test on one
held game and is skipped when the private play-by-play is absent.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "platform"))

import dplib  # noqa: E402
import fold_all as F  # noqa: E402
import pbp_versions as V  # noqa: E402

RESULT = ROOT / "results" / "platform_test" / "pbp_versions.json"
PACK = dplib.load_pack()
ACC = PACK["pbp_versions"]["acceptance"]

HOME_NAME, AWAY_NAME, HOME_ID, AWAY_ID = "Alpha U", "Beta St", 11, 22
H = [{"id": i, "name": f"h{i}", "team": HOME_NAME} for i in range(1, 7)]
A = [{"id": i, "name": f"a{i}", "team": AWAY_NAME} for i in range(11, 17)]
START = H[:5] + A[:5]
AFTER_SUB = H[1:6] + A[:5]                  # h1 out, h6 in
FETCHED = "2030-01-02T03:04:05.000000Z"


def row(n, period, sec, pt, side, text, hs, as_, scoring=False, value=0, players=(), on=None, rng=None, assist=None):
    """One play row in the source's shape (33 fields). n is the play id inside the made-up game."""
    shot = None
    if rng:
        shot = {"shooter": {"id": players[0], "name": f"player {players[0]}"}, "made": scoring, "range": rng, "assisted": assist is not None,
                "assistedBy": {"id": assist, "name": f"player {assist}" if assist else None}, "location": {"x": 100.5 + n, "y": 50.0}}
    home = {"home": True, "away": False}.get(side)
    return {"gameId": 1, "gameSourceId": "77", "gameStartDate": "2030-01-01T00:00:00.000Z", "season": 2030, "seasonType": "regular",
            "gameType": "STD", "tournament": None, "id": 5000 + n, "sourceId": f"77{n:04d}", "playType": pt, "isHomeTeam": home,
            "teamId": {"home": HOME_ID, "away": AWAY_ID}.get(side), "team": {"home": HOME_NAME, "away": AWAY_NAME}.get(side),
            "conference": {"home": "East", "away": "West"}.get(side), "teamSeed": None,
            "opponentId": {"home": AWAY_ID, "away": HOME_ID}.get(side), "opponent": {"home": AWAY_NAME, "away": HOME_NAME}.get(side),
            "opponentConference": {"home": "West", "away": "East"}.get(side), "opponentSeed": None,
            "homeScore": hs, "awayScore": as_, "homeWinProbability": 0.5, "period": period, "clock": f"{sec // 60}:{sec % 60:02d}",
            "secondsRemaining": sec, "scoringPlay": scoring, "shootingPlay": bool(rng), "scoreValue": value,
            "wallclock": "2030-01-01T00:00:00.000Z", "playText": text, "participants": [{"id": p, "name": f"player {p}"} for p in players],
            "shotInfo": shot, "onFloor": copy.deepcopy(on if on is not None else START)}


def clean_game():
    """Two halves, 9-4: tip, shots, rebounds, a two-shot foul, a steal, a timeout with a substitution, a tip-in."""
    s = AFTER_SUB
    return [
        row(1, 1, 1200, "Jumpball", None, "Start game", 0, 0),
        row(2, 1, 1199, "Jumpball", "home", "Jump Ball won by Alpha U", 0, 0),
        row(3, 1, 1180, "JumpShot", "home", "h2 makes three point jumper", 3, 0, True, 3, [2], rng="three_pointer", assist=4),
        row(4, 1, 1160, "LayUpShot", "away", "a11 misses layup", 3, 0, False, 2, [11], rng="rim"),
        row(5, 1, 1158, "Defensive Rebound", "home", "h3 Defensive Rebound.", 3, 0, players=[3]),
        row(6, 1, 1140, "JumpShot", "home", "h2 misses jumper", 3, 0, False, 2, [2], rng="jumper"),
        row(7, 1, 1138, "Defensive Rebound", "away", "a13 Defensive Rebound.", 3, 0, players=[13]),
        row(8, 1, 1100, "PersonalFoul", "home", "Foul on h3.", 3, 0, players=[3]),
        row(9, 1, 1100, "MadeFreeThrow", "away", "a12 makes free throw 1 of 2", 3, 1, True, 1, [12], rng="free_throw"),
        row(10, 1, 1100, "MadeFreeThrow", "away", "a12 makes free throw 2 of 2", 3, 2, True, 1, [12], rng="free_throw"),
        row(11, 1, 1080, "Lost Ball Turnover", "home", "h2 bad pass turnover", 3, 2, players=[2]),
        row(12, 1, 1080, "Steal", "away", "a14 Steal.", 3, 2, players=[14]),
        row(13, 1, 1070, "DunkShot", "away", "a14 makes dunk", 3, 4, True, 2, [14], rng="rim"),
        row(14, 1, 1060, "ShortTimeOut", "home", "Alpha U Timeout", 3, 4),
        row(15, 1, 1060, "Substitution", "home", "h1 subbing out for Alpha U", 3, 4, players=[1]),
        row(16, 1, 1060, "Substitution", "home", "h6 subbing in for Alpha U", 3, 4, players=[6]),
        row(17, 1, 1040, "JumpShot", "home", "h6 makes jumper", 5, 4, True, 2, [6], on=s, rng="jumper"),
        row(18, 1, 0, "End Period", None, "End of 1st half", 5, 4, on=s),
        row(19, 2, 1180, "JumpShot", "away", "a11 misses jumper", 5, 4, False, 2, [11], on=s, rng="jumper"),
        row(20, 2, 1178, "Defensive Rebound", "home", "h3 Defensive Rebound.", 5, 4, players=[3], on=s),
        row(21, 2, 1170, "LayUpShot", "home", "h3 makes layup", 7, 4, True, 2, [3], on=s, rng="rim", assist=2),
        row(22, 2, 1150, "Lost Ball Turnover", "away", "a12 traveling turnover", 7, 4, players=[12], on=s),
        row(23, 2, 1130, "JumpShot", "home", "h4 misses jumper", 7, 4, False, 2, [4], on=s, rng="jumper"),
        row(24, 2, 1128, "Offensive Rebound", "home", "h5 Offensive Rebound.", 7, 4, players=[5], on=s),
        row(25, 2, 1127, "TipShot", "home", "h5 makes tip in", 9, 4, True, 2, [5], on=s, rng="rim"),
        row(26, 2, 0, "End Period", None, "End of 2nd half", 9, 4, on=s),
        row(27, 2, 0, "End Game", None, "End of Game", 9, 4, on=s),
    ]


GAME = {"game_id": "G1", "home_team_id": HOME_ID, "away_team_id": AWAY_ID, "home_score": 9, "away_score": 4, "neutral_site": False,
        "home_away_source": "made up"}


def body(rows) -> bytes:
    return json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def by_id(rows, n):
    return next(r for r in rows if r["sourceId"] == f"77{n:04d}")


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    d = tmp_path_factory.mktemp("private")
    mp.setenv(dplib.PRIVATE_ENV, str(d))
    yield d
    mp.undo()


@pytest.fixture(scope="module")
def lake_a(root):
    """Lake A of the hand-built game: its one pull registered, then registered again."""
    lake_dir, info = V.build_game("T01", GAME, body(clean_game()), {"etag": 'W/"1-x"', "date": "x"}, 200, FETCHED, root)
    return lake_dir, info


def run_trial(root, lake_a, kind, t=0, **kw):
    return V.trial("T01", kind, t, GAME, lake_a[0], body(clean_game()), FETCHED, root / "trials" / f"{kind}_{t}", **kw)


# ------------------------------------------------------------------------------------------------- field classes
def test_every_field_of_a_play_row_has_a_class():
    fc = V.FieldClasses()
    for r in clean_game():
        for path, _ in V.leaves(r):
            assert fc.of(path) in V.CLASS_ORDER, path


def test_an_empty_or_null_container_takes_the_highest_class_below_it():
    fc = V.FieldClasses()
    assert fc.of("participants") == "attribution" and fc.of("shotInfo") == "attribution" and fc.of("onFloor") == "attribution"
    assert fc.of("participants[3].name") == "cosmetic" and fc.of("participants[3].id") == "attribution"
    assert fc.of("a_field_nobody_listed") == "unclassified" and fc.in_fold("a_field_nobody_listed")


def test_the_fold_input_of_a_row_holds_no_cosmetic_and_no_timing_field():
    fi = V.fold_input(by_id(clean_game(), 3), V.FieldClasses())
    assert "homeWinProbability" not in fi and "wallclock" not in fi and "clock" not in fi and "id" not in fi
    assert not any(k.endswith(".name") for k in fi)
    assert fi["secondsRemaining"] == 1180 and fi["shotInfo.range"] == "three_pointer" and fi["participants[0].id"] == 2


# ------------------------------------------------------------------------------------------ ALG-PV-1: versions
def test_a_version_is_the_content_in_file_order_not_the_bytes():
    rows = clean_game()
    v1, plays = V.parse_pull("G1", rows)
    v2, _ = V.parse_pull("G1", json.loads(json.dumps(rows, indent=3, sort_keys=True)))      # other bytes, same content
    assert v1["pbp_version_id"] == v2["pbp_version_id"] and v1["pbp_version_id"].startswith("pv-")
    assert v1["n_plays"] == 27 and v1["n_duplicate_source_ids"] == 0 and v1["unclassified_fields"] == []
    assert [p["file_index"] for p in plays] == list(range(27))
    assert [p["source_order_index"] for p in plays[7:10]] == [0, 1, 2]                      # three rows of one second


def test_two_rows_that_swap_inside_a_second_make_a_new_version():
    rows = clean_game()
    rows[8], rows[9] = rows[9], rows[8]
    v1, v2 = V.parse_pull("G1", clean_game())[0], V.parse_pull("G1", rows)[0]
    assert v1["pbp_version_id"] != v2["pbp_version_id"] and v1["fold_input_sha256"] != v2["fold_input_sha256"]


def test_a_cosmetic_change_makes_a_new_version_with_the_same_fold_input():
    rows = clean_game()
    by_id(rows, 5)["homeWinProbability"] = 0.9
    by_id(rows, 5)["participants"][0]["name"] = "another spelling"
    by_id(rows, 6)["wallclock"] = "2030-01-01T00:00:09.000Z"
    v1, v2 = V.parse_pull("G1", clean_game())[0], V.parse_pull("G1", rows)[0]
    assert v1["pbp_version_id"] != v2["pbp_version_id"] and v1["fold_input_sha256"] == v2["fold_input_sha256"]


def test_a_duplicated_play_id_is_counted_and_matched_by_occurrence():
    rows = clean_game()
    dup = copy.deepcopy(by_id(rows, 12))
    rows.insert(12, dup)
    v, plays = V.parse_pull("G1", rows)
    assert v["n_duplicate_source_ids"] == 1 and [p["occurrence"] for p in plays if p["source_play_id"] == "770012"] == [0, 1]
    changed = copy.deepcopy(rows)
    changed[12]["scoreValue"] = 7                                                           # the second of the two
    _, s = V.diff_versions(rows, changed)
    assert s["changed"] == {"770012~1": ["scoreValue"]} and s["n_added"] == s["n_removed"] == 0


def test_the_same_file_twice_is_two_pulls_one_version_and_no_new_partition(lake_a):
    lake_dir, info = lake_a
    assert info["twice"] == {"pulls": 2, "versions": 1, "new_partitions": 0, "is_change": False}
    lake = V.Lake(lake_dir)
    assert len(lake.cat("raw_pulls")) == 2 and len({p["pull_id"] for p in lake.cat("raw_pulls")}) == 2
    assert len({p["sha256"] for p in lake.cat("raw_pulls")}) == 1 and lake.raw_ok()
    assert all(p["has_headers"] and p["etag"] for p in lake.cat("raw_pulls"))
    assert info["partitions"] == len(V.CONTENT)


def test_a_not_modified_answer_is_a_pull_without_a_body_that_keeps_the_version(root):
    lake = V.Lake(root / "lake_304")
    first = V.register_pull(lake, GAME, body(clean_game()), FETCHED, {"etag": "e1"})
    n = len(lake.partitions())
    rep = V.register_pull(lake, GAME, None, V.utc_plus(FETCHED, days=1), {"etag": "e1"}, http_status=304, schedule_slot="t_plus_1d")
    pulls = lake.cat("pbp_version_pulls")
    assert len(pulls) == 2 and pulls[1]["http_status"] == 304 and pulls[1]["body_sha256"] is None and not pulls[1]["is_change"]
    assert rep["pbp_version_id"] == first["pbp_version_id"] and len(lake.cat("pbp_versions")) == 1 and len(lake.partitions()) == n
    assert lake.cat("raw_pulls")[1]["body_path"] is None and lake.raw_ok()


# ---------------------------------------------------------------------------------------------- ALG-PV-2: the diff
ALL_KINDS = list(V.KINDS) + [V.CONTROL]


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_the_diff_reports_exactly_the_edit_on_every_eligible_row(kind):
    base = clean_game()
    lmap, _ = F.label_map(base)
    el = V.eligible(kind, base, lmap)
    assert el, f"the hand-built game has no row for {kind}"
    for i in el:
        rows = clean_game()
        ed = V.correct(kind, rows, i, lmap)
        _, s = V.diff_versions(base, ed.rows)
        assert {k: s[k] for k in ("added", "removed", "moved", "changed")} == ed.expected(), (kind, i)
        assert s["n_rekeyed"] == 0
        assert s["change_class"] == ("cosmetic" if kind == V.CONTROL else "structural" if kind != "recredit_rebound" else "attribution")


def test_what_each_kind_edits():
    base = clean_game()
    lmap, _ = F.label_map(base)

    def edit(kind, n):
        rows = clean_game()
        return V.correct(kind, rows, next(i for i, r in enumerate(rows) if r["sourceId"] == f"77{n:04d}"), lmap)

    e = edit("two_to_three", 13)                                   # the away dunk becomes a three
    r = by_id(e.rows, 13)
    assert (r["scoreValue"], r["awayScore"], r["shotInfo"]["range"]) == (3, 5, "three_pointer")
    assert all(q["awayScore"] == 5 for q in e.rows[13:]) and all(q["awayScore"] <= 2 for q in e.rows[:12]) and e.rows[-1]["homeScore"] == 9
    e = edit("remove_made_shot", 3)                                # the opening three is gone
    assert len(e.rows) == 26 and e.rows[-1]["homeScore"] == 6 and e.removed == {"770003"}
    e = edit("insert_turnover", 5)
    new = e.rows[5]
    assert (new["playType"], new["period"], new["secondsRemaining"], new["isHomeTeam"]) == ("Lost Ball Turnover", 1, 1158, True)
    assert new["sourceId"] == "770028" and new["participants"][0]["id"] == 1 and (new["homeScore"], new["awayScore"]) == (3, 0)
    e = edit("recredit_rebound", 5)
    assert by_id(e.rows, 5)["participants"] == [{"id": 1, "name": "h1"}]
    e = edit("insert_substitution", 8)                             # h1 out, h6 in, at the foul
    assert [q["playText"] for q in e.rows[8:10]] == ["h1 subbing out for Alpha U", "h6 subbing in for Alpha U"]
    assert {p["id"] for p in by_id(e.rows, 9)["onFloor"]} == {p["id"] for p in START}       # same instant: lineup at its start
    assert {p["id"] for p in by_id(e.rows, 11)["onFloor"]} == {p["id"] for p in AFTER_SUB}  # later instants carry the swap
    assert {p["id"] for p in by_id(e.rows, 14)["onFloor"]} == {p["id"] for p in AFTER_SUB}  # the instant of the next sub of h1
    assert by_id(e.rows, 17)["onFloor"] == by_id(base, 17)["onFloor"]                       # after it: as the source had it
    e = edit("clock_move", 5)
    assert (by_id(e.rows, 5)["secondsRemaining"], by_id(e.rows, 5)["clock"]) == (1160, "19:20")
    e = edit("swap_in_second", 9)
    assert [q["sourceId"] for q in e.rows[8:10]] == ["770010", "770009"]
    e = edit("foul_changes_team", 8)
    r = by_id(e.rows, 8)
    assert (r["isHomeTeam"], r["teamId"], r["team"], r["opponentId"], r["participants"][0]["id"]) == (False, AWAY_ID, AWAY_NAME, HOME_ID, 11)


def test_a_seeded_trial_is_repeatable_and_names_no_row_when_none_is_eligible():
    b = body(clean_game())
    a1, a2 = V.synthetic("T01", "clock_move", 0, b), V.synthetic("T01", "clock_move", 0, b)
    assert a1[0] == a2[0] and a1[2] == a2[2]
    picks = {V.synthetic("T01", "clock_move", t, b)[2] for t in range(12)}
    assert len(picks) > 1                                               # the trial number moves the pick
    no_three = [r for r in clean_game() if r["scoreValue"] != 3]
    assert V.synthetic("T01", "two_to_three", 0, body(no_three)) is None


def test_an_inserted_row_does_not_make_its_neighbours_moved():
    base, rows = clean_game(), clean_game()
    new = copy.deepcopy(by_id(rows, 9))
    new.update(sourceId="779999", id=9999)
    rows.insert(9, new)                                                 # between the two free throws of one second
    _, s = V.diff_versions(base, rows)
    assert s["added"] == ["779999"] and s["moved"] == [] and s["changed"] == {}


def test_a_play_that_comes_back_under_a_new_id_is_rekeyed_inside_the_tolerance():
    tol = V.params()["rekey_clock_tol_s"]
    base, rows = clean_game(), clean_game()
    r = by_id(rows, 13)
    r.update(sourceId="778888", secondsRemaining=r["secondsRemaining"] + tol)
    out, s = V.diff_versions(base, rows)
    assert (s["n_rekeyed"], s["n_added"], s["n_removed"]) == (1, 0, 0)
    assert [d["new_value"] for d in out if d["change_kind"] == "rekeyed"] == ['"778888"']
    assert s["changed"] == {"778888": ["secondsRemaining"]}
    r["secondsRemaining"] += 1                                          # one second past the tolerance
    _, s = V.diff_versions(base, rows)
    assert (s["n_rekeyed"], s["n_added"], s["n_removed"]) == (0, 1, 1)


def test_two_candidates_for_one_removed_row_are_not_paired():
    base, rows = clean_game(), clean_game()
    by_id(rows, 9)["sourceId"] = "778001"                               # two free throws of one player in one second
    by_id(rows, 10)["sourceId"] = "778002"                              # have the same signature: no pair is unique
    _, s = V.diff_versions(base, rows)
    assert s["n_rekeyed"] == 0 and s["n_added"] == 2 and s["n_removed"] == 2
    rows = clean_game()
    by_id(rows, 9)["sourceId"] = "778001"                               # one of them alone is a unique pair
    assert V.diff_versions(base, rows)[1]["n_rekeyed"] == 1


def test_the_earliest_changed_instant_ignores_cosmetic_and_timing_fields():
    base, rows = clean_game(), clean_game()
    by_id(rows, 3)["homeWinProbability"] = 0.1
    by_id(rows, 4)["wallclock"] = "2030-01-01T00:00:01.000Z"
    _, s = V.diff_versions(base, rows)
    assert s["earliest"] is None and s["change_class"] == "timing" and s["n_changed"] == 2
    by_id(rows, 20)["participants"][0]["id"] = 4
    _, s = V.diff_versions(base, rows)
    assert s["earliest"] == V.pos(2, 1178) == s["latest"] and s["change_class"] == "attribution"
    by_id(rows, 7)["secondsRemaining"] = 1139
    _, s = V.diff_versions(base, rows)
    assert s["earliest"] == V.pos(1, 1139) and s["latest"] == V.pos(2, 1178) and s["change_class"] == "structural"


def test_predicted_dimensions_are_an_upper_bound_by_field_group():
    dims = V.all_dimensions()
    base = clean_game()

    def pred(mutate):
        rows = clean_game()
        mutate(rows)
        return V.predicted_dimensions(V.diff_versions(base, rows)[1], dims)

    assert pred(lambda r: by_id(r, 13).update(awayScore=5)) == {"score_home", "score_away"}
    assert pred(lambda r: by_id(r, 3)["shotInfo"].update(range="jumper")) == set()
    assert pred(lambda r: by_id(r, 5)["participants"][0].update(id=4)) == {"player_fouls", "lineup_home", "lineup_away"}
    assert pred(lambda r: by_id(r, 5).update(playType="Offensive Rebound")) == dims
    assert pred(lambda r: r.pop(4)) == dims
    assert pred(lambda r: by_id(r, 5).update(homeWinProbability=0.9)) == set()


# ------------------------------------------------------------------------------------- the pipeline on the game
def test_the_pipeline_of_the_hand_built_game_is_sound(lake_a):
    lake_dir, info = lake_a
    assert info["fold_equals_item_1"] and info["possessions_equal_item_1"] and info["breaks"] == 0
    assert info["box_points_equal_final"] and info["possession_points_equal_final"]
    assert info["duplicate_source_ids"] == 0 and info["rows_out_of_clock_order"] == 0 and info["unclassified_fields"] == 0
    s = V.Session(V.Lake(lake_dir), "G1")
    teams = {t["side"]: t for t in s.rows("team_game_pbp")}
    assert (teams["home"]["points"], teams["home"]["fgm"], teams["home"]["fga"], teams["home"]["fg3m"], teams["home"]["oreb"], teams["home"]["dreb"]) == (9, 4, 6, 1, 1, 2)
    assert (teams["away"]["points"], teams["away"]["ftm"], teams["away"]["fta"], teams["away"]["stl"], teams["away"]["tov"]) == (4, 2, 2, 1, 1)
    assert teams["home"]["points_by_period"] == [5, 4] and teams["home"]["largest_lead"] == 5 and teams["away"]["largest_lead"] == 1
    assert teams["home"]["ast"] == 2 and teams["home"]["pf"] == 1 and teams["home"]["game_seconds"] == 2400
    players = {p["player_id"]: p for p in s.rows("player_game_pbp")}
    assert players[1]["seconds_played"] == 140 and players[6]["seconds_played"] == 2260 and players[2]["seconds_played"] == 2400
    assert (players[2]["points"], players[2]["ast"], players[4]["ast"], players[12]["ftm"]) == (3, 1, 1, 2)
    assert sum(p["points"] for p in players.values()) == 13
    stints = sorted((x for x in s.rows("lineup_stints") if x["side"] == "home"), key=lambda x: x["stint_num"])
    assert [x["duration_ds"] for x in stints] == [1400, 22600] and stints[0]["end_transition_id"] == stints[1]["start_transition_id"]
    chances = s.rows("chances")
    assert sum(c["points_home"] for c in chances) == 9 and sum(c["points_away"] for c in chances) == 4
    assert s.state_version.startswith("sv-") and s.state_version[3:] == s.keys["state_transitions"][3:]


def test_content_partitions_hold_nothing_of_a_run_and_two_builds_are_byte_identical(root, lake_a):
    import pyarrow.parquet as pq

    other = V.Lake(root / "lake_again")
    V.register_pull(other, GAME, body(clean_game()), "2031-05-05T05:05:05.000000Z", None)      # another time, no headers
    a = V.Lake(lake_a[0])
    fa, fb = {k: v for k, v in a.files().items() if k.startswith("processed")}, {k: v for k, v in other.files().items() if k.startswith("processed")}
    assert fa == fb and len(fa) == len(V.CONTENT)
    for p in a.partitions():
        t = pq.read_table(p)
        assert not any(("utc" in c or "run_id" in c or c.endswith("_at")) for c in t.column_names), p
        meta = {k.decode(): v.decode() for k, v in t.schema.metadata.items()}
        assert set(meta) == {"schema_version", "output_key", "content_hash", "config_hash", "code_version"}


def test_reading_as_known_at_a_time(lake_a):
    lake = V.Lake(lake_a[0])
    early = V.Session(lake, "G1", "2029-12-31T00:00:00.000000Z")
    assert early.keys == {} and early.snapshot_id is None
    with pytest.raises(LookupError, match="E-NOT-BUILT"):
        early.rows("events")
    now, at = V.Session(lake, "G1"), V.Session(lake, "G1", FETCHED)
    assert now.snapshot_id == at.snapshot_id and now.snapshot_id.startswith("sn-") and set(now.keys) == set(V.CONTENT)


# ------------------------------------------------------------------------------------------ ALG-PV-4: change sets
def test_a_row_that_differs_only_in_an_ordinal_is_renumber_not_change():
    od = {"possession_seq", "chance_seq"}
    t = {"transition_id": "tr-1", "period": 1, "game_clock_ds": 100, "order_index": 0, "changes": {"possession_seq": 4, "possession_team": "home"}}
    t2 = dict(t, order_index=3, changes={"possession_seq": 5, "possession_team": "home"})
    t3 = dict(t, changes={"possession_seq": 4, "possession_team": "away"})
    rows = V.change_rows("state_transitions", [t], [t2], "ok-a", "ok-b", "G1", (1, -100), (1, -100), od)
    assert [r["op"] for r in rows] == ["renumber"] and rows[0]["old_row_hash"] != rows[0]["new_row_hash"]
    assert [r["op"] for r in V.change_rows("state_transitions", [t], [t3], "ok-a", "ok-b", "G1", (1, -100), (1, -100), od)] == ["change"]
    s = {"segment_id": "sg-1", "dimension": "possession_seq", "value": "4", "from_period": 1, "from_gc_ds": 100, "from_order": 0,
         "to_period": 1, "to_gc_ds": 50, "to_order": 1}
    assert [r["op"] for r in V.change_rows("state_segments", [s], [dict(s, value="5", to_order=2)], "ok-a", "ok-b", "G1", None, None, od)] == ["renumber"]
    assert [r["op"] for r in V.change_rows("state_segments", [s], [dict(s, to_gc_ds=40)], "ok-a", "ok-b", "G1", None, None, od)] == ["change"]
    sc = dict(s, dimension="score_home")
    assert [r["op"] for r in V.change_rows("state_segments", [sc], [dict(sc, value="5")], "ok-a", "ok-b", "G1", None, None, od)] == ["change"]


def test_the_ordinal_columns_of_the_tool_are_the_ones_the_pack_lists():
    mine = {t: list(spec["ordinals"]) for t, spec in V.TABLES.items() if spec.get("ordinals")}
    assert mine == dplib.P("ordinal_columns", PACK)
    assert set(V.params()["ordinal_dimensions"]) == {"possession_seq", "chance_seq"} == set(V.POSS_MARKS)
    assert set(V.KINDS) == {"two_to_three", "remove_made_shot", "insert_turnover", "recredit_rebound", "insert_substitution",
                            "clock_move", "swap_in_second", "foul_changes_team"}


def test_change_rows_mark_what_ends_before_the_earliest_change_and_what_starts_after_the_range():
    seg = {"segment_id": "sg-1", "dimension": "score_home", "value": "1", "from_period": 1, "from_gc_ds": 9000, "from_order": 0,
           "to_period": 1, "to_gc_ds": 8000, "to_order": 0}
    late = dict(seg, segment_id="sg-2", from_gc_ds=3000, to_gc_ds=2000)
    rows = V.change_rows("state_segments", [seg, late], [dict(seg, value="2"), dict(late, value="2")], "ok-a", "ok-b", "G1", (1, -7000), (1, -6000), set())
    got = {r["row_id"]: (r["before_earliest_change"], r["_after"]) for r in rows}
    assert got == {"sg-1": (True, False), "sg-2": (False, True)}
    assert V.apply_change_set("state_segments", [seg, late], [dict(seg, value="2"), dict(late, value="2")], rows) == 0
    assert V.apply_change_set("state_segments", [seg, late], [dict(seg, value="2"), dict(late, value="2")], rows[:1]) == 1


# -------------------------------------------------------------------------------- ALG-PV-7: the four checks, by kind
@pytest.fixture(scope="module")
def trials(root, lake_a):
    return {kind: run_trial(root, lake_a, kind, revert=(kind == "two_to_three")) for kind in ALL_KINDS}


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_the_four_checks_hold_for_every_kind(trials, kind):
    t = trials[kind]
    assert t["status"] == "ok" and t["new_version"] and t["diff_equals_edit"]
    # (a) the incremental result is the clean full build, file for file; old + change set = new
    assert t["tables_unequal"] == [] and t["tables_compared"] == len(V.CONTENT) and t["values_equal_clean"] and t["snapshot_equal_clean"]
    assert t["apply_rows_differ"] == 0
    # (b) nothing that ends before the earliest changed instant differs; nothing outside the predicted dimensions
    assert sum(r["before"] for r in t["reach"].values()) == 0 and t["dimensions_unpredicted"] == []
    # (c) the old version is unchanged and readable
    assert t["old_files_changed"] == 0 and t["old_files"] == len(V.CONTENT) + 2 and t["as_of_differs"] == 0 and t["as_of_after_is_new"]
    # (d) the changed rows resolve to the new pull
    assert t["lineage_unresolved"] == 0 and t["retracted_still_current"] == 0 and t["bound_version_is_new"] and t["raw_hash_ok"]
    # Hops are counted in the one unit of rule X-18: table-to-table steps from the changed row down to the raw pull.
    # Until review loop 1 this line compared a count that stopped at the play rows, and walked a stint straight to
    # its transitions, with lineage_max_hops (5). In the unit of the pack the longest chain of this pipeline has 6
    # steps (player box row, stint, segment, transition, event, play row, pull): over the bound of R-DQ-04, which is
    # what ACC-DP-LN-10 reports as failed. The claim was changed, not the count.
    assert t["lineage_max_hops"] <= V.LONGEST_ROW_CHAIN == 6 and (t["lineage_rows"] == 0) == (t["lineage_max_hops"] == 0)
    if kind == "insert_substitution":                 # a new stint of a player who came in: the longest chain, over the bound of 5
        assert t["lineage_max_hops"] == V.LONGEST_ROW_CHAIN > dplib.P("lineage_max_hops", PACK)
    # the stat corrections are exactly the values that differ between two full computations: inside the incremental
    # lake, and against the clean build of the corrected file
    assert t["stat"]["sets_equal"] and t["stat"]["sets_equal_to_clean"] and t["stat"]["n_published"] == t["published_expected"]
    assert t["machine_gate_new"] == 0


def test_only_the_stages_whose_declared_slice_changed_run_again(trials):
    def ran(kind):
        return {s for s, st in trials[kind]["stages"].items() if st == "ok"}

    assert set(trials[V.CONTROL]["stages"].values()) == {"not_needed"} and not trials[V.CONTROL]["state_version_new"]
    assert ran("recredit_rebound") == {"events_from_pbp", "state_fold", "box_from_pbp"}        # no possession, no stint
    assert ran("clock_move") == {"events_from_pbp", "state_fold", "possessions_chances"}       # no box row reads a clock
    assert ran("insert_substitution") == {"events_from_pbp", "state_fold", "lineup_stints", "box_from_pbp"}
    assert ran("two_to_three") == {"events_from_pbp", "state_fold", "possessions_chances", "box_from_pbp"}
    assert trials["recredit_rebound"]["tables_not_rebuilt"] == 3 and trials["two_to_three"]["state_version_new"]
    for kind in V.KINDS:
        assert trials[kind]["clean_build_stages"] == len(V.PIPELINE)


def test_what_a_correction_touches_on_the_hand_built_game(trials):
    t = trials["recredit_rebound"]                    # one event, two player rows; no state row, no team row, no possession
    changed = {tb: r["insert"] + r["retract"] + r["change"] for tb, r in t["reach"].items()}
    assert changed["events"] == 1 and changed["player_game_pbp"] == 2 and changed["team_game_pbp"] == 0
    assert changed["state_segments"] == 0 and changed["possessions"] == 0 and t["dimensions"] == []
    assert t["stat"]["n_differ"] > 0 and t["stat"]["n_recomputed"] < t["stat"]["n_values"]
    t = trials["two_to_three"]
    assert set(t["dimensions"]) <= {"score_home", "score_away"} and t["reaches_end"]
    assert t["reach"]["team_game_pbp"]["change"] >= 1 and t["stat"]["n_published"] == t["published_expected"]
    t = trials[V.CONTROL]
    assert t["stat"]["n_rows"] == 0 and t["lineage_rows"] == 0 and all(not r["output_moved"] for r in t["reach"].values())
    assert t["diff"]["change_class"] == "cosmetic"


def test_a_binding_is_scored_again_only_when_a_column_it_reads_moved(trials):
    reads = V.binding_reads()
    for m, (other, _) in V.TEAM_BINDINGS.items():                       # the flags written next to the bindings are true
        assert other == any(role == "other" for role, _ in reads[m]), m
    for m, (team, other, _) in V.PLAYER_BINDINGS.items():
        assert team == any(role == "team" for role, _ in reads[m]) and other == any(role == "other" for role, _ in reads[m]), m
    assert reads["M-SHOOT-004"] == {("self", "fgm"), ("self", "fga")}
    assert ("other", "dreb") in reads["M-REB-007"] and ("team", "game_seconds") in reads["M-PROF-013"]
    t = trials["recredit_rebound"]["stat"]                              # two player rows moved in one rebound column
    assert t["n_recomputed"] in (2, 4) and t["n_differ"] <= t["n_recomputed"] and t["sets_equal"]
    for kind in V.KINDS:
        st = trials[kind]["stat"]
        assert st["n_differ"] <= st["n_recomputed"] <= st["n_values"] and st["sets_equal"], kind


def test_a_reverted_correction_returns_to_the_old_version_and_to_outputs_that_exist(trials):
    rv = trials["two_to_three"]["revert"]
    assert rv == {"same_version": True, "new_content_partitions": 0, "snapshot_is_old": True, "stages_run": 0}


def test_the_pointer_log_only_grows_and_the_timeline_shows_each_stretch(root, lake_a):
    work = root / "trials" / "kept"
    V.trial("T01", "clock_move", 1, GAME, lake_a[0], body(clean_game()), FETCHED, work, keep=True, revert=True)
    a, b = V.Lake(lake_a[0]), V.Lake(work / "B")
    for table in V.CONTENT:
        la, lb = a.pointer_lines(table, "G1"), b.pointer_lines(table, "G1")
        assert lb[:len(la)] == la                                      # the past of the log is untouched
    assert len(b.pointer_lines("events", "G1")) == 3 and len(b.pointer_lines("lineup_stints", "G1")) == 1
    assert [ln["reason"] for ln in b.pointer_lines("events", "G1")] == ["first_build", "pbp_correction", "pbp_correction"]
    tl = V.version_timeline(b, "G1")
    assert [x["pbp_version_id"] for x in tl] == [tl[0]["pbp_version_id"], tl[1]["pbp_version_id"], tl[0]["pbp_version_id"]]
    assert tl[0]["current_from_utc"] == FETCHED and tl[0]["current_to_utc"] == tl[1]["current_from_utc"] == V.utc_plus(FETCHED, days=1)
    assert tl[2]["current_to_utc"] is None and len(b.cat("pbp_versions")) == 2 and len(b.cat("pbp_version_pulls")) == 4
    # the change set and the stat corrections of the correction are stored next to the content
    assert len(b.partitions(["change_sets"])) == 2 and len(b.partitions(["stat_corrections"])) == 2 and len(b.partitions(["pbp_diffs"])) == 2
    c = V.Lake(work / "C")
    assert len(c.cat("pbp_versions")) == 1 and len(c.partitions()) == len(V.CONTENT)


def test_check_a_catches_a_stage_that_reads_more_than_it_declares(root, monkeypatch):
    """The box stage reads the credited player. With that column left out of its declared slice a re-credited rebound
    does not re-run it, and the incremental result is no longer the clean build: the check names the table."""
    monkeypatch.setattr(V, "BOX_EVENT_COLS", tuple(c for c in V.BOX_EVENT_COLS if c != "participant_ids"))
    lake_dir, _ = V.build_game("T02", GAME, body(clean_game()), None, 200, FETCHED, root / "undeclared")
    t = V.trial("T02", "recredit_rebound", 0, GAME, lake_dir, body(clean_game()), FETCHED, root / "undeclared" / "trial")
    assert t["stages"]["box_from_pbp"] == "skipped_cached" and t["tables_unequal"] == ["player_game_pbp"]
    assert not t["values_equal_clean"] and t["stat"]["n_rows"] == 0        # the stale player rows went unnoticed downstream
    # PE-6: the re-score check that reads its newer values from the incremental lake stays green on this fault (the
    # lake agrees with itself); the check against the clean build turns red.
    assert t["stat"]["sets_equal"] and not t["stat"]["sets_equal_to_clean"]


def test_a_published_value_that_changes_is_marked(root, lake_a):
    t = run_trial(root, lake_a, "remove_made_shot", 1)
    assert t["stat"]["n_published"] == t["published_expected"] > 0 and t["stat"]["n_rows"] > t["stat"]["n_published"]


# ------------------------------------------------------------------------------------ review loop 1 (2 Dec 2026)
def test_a_score_correction_fails_the_game_gate_until_the_game_record_is_pulled_again(trials):
    """PE-1. The synthetic score kinds move the running score and leave the game row as it was: the gate of item 1
    marks the corrected version broken_score, so it is withdrawn, not served. With the final score a pull of the
    game record would give, the same version passes."""
    for kind in ("two_to_three", "remove_made_shot"):
        t = trials[kind]
        assert t["gate_before"] in V.GATE_PASS and t["gate_after"] == "broken_score", kind
        assert t["gate_after_with_the_record_pulled_again"] in V.GATE_PASS, kind
    for kind in ("insert_turnover", "recredit_rebound", "insert_substitution", "clock_move", "swap_in_second", "foul_changes_team", V.CONTROL):
        assert trials[kind]["gate_after"] in V.GATE_PASS, kind                # these kinds leave the score alone: the version stays served
    assert trials[V.CONTROL]["gate_after"] == trials[V.CONTROL]["gate_before"] == "ok"


def test_the_share_of_rows_changed_is_not_the_share_computed_again(trials):
    """PE-3. The change set of a re-credited rebound is 3 rows; the stages that ran wrote three whole partitions."""
    t = trials["recredit_rebound"]
    changed, rewritten = V.game_share(t), V.rewritten_share(t)
    assert 0 < changed < rewritten < 1
    moved = [tb for tb in V.DERIVED if t["reach"][tb]["output_moved"]]
    assert sorted(moved) == ["events", "player_game_pbp", "state_segments", "state_transitions", "team_game_pbp"]
    assert rewritten == sum(t["reach"][tb]["n_new"] for tb in moved) / sum(t["reach"][tb]["n_new"] for tb in V.DERIVED)
    assert V.rewritten_share(trials[V.CONTROL]) == 0 == V.game_share(trials[V.CONTROL])


def test_a_stint_is_walked_through_its_lineup_segment_and_hops_end_at_the_pull(root, lake_a):
    """PE-5. One unit for hops: table-to-table steps from the row down to the raw pull row."""
    sess = V.Session(V.Lake(lake_a[0]), "G1")
    res = V.Resolver(sess)
    ev = sess.rows("events")[3]["event_id"]
    assert V.Resolver.hops_to_the_pull(res.resolve("events", ev)) == 2                       # event, play row, pull
    tr = next(t for t in sess.rows("state_transitions") if t["source_event_id"] == ev)
    assert V.Resolver.hops_to_the_pull(res.resolve("state_transitions", tr["transition_id"])) == 3
    stint = next(s for s in sess.rows("lineup_stints") if s["end_transition_id"])
    seg = [s for s in sess.rows("state_segments") if s["dimension"] == f"lineup_{stint['side']}" and s["opened_by_transition_id"] == stint["start_transition_id"]]
    assert len(seg) == 1                                                                     # the segment its opening transition opened
    assert res.resolve("lineup_stints", stint["stint_key"]) >= 1 + res.resolve("state_segments", seg[0]["segment_id"])
    came_in = next(p for p in sess.rows("player_game_pbp") if p["player_id"] == 6)          # h6 entered by a substitution row
    assert V.Resolver.hops_to_the_pull(res.resolve("player_game_pbp", came_in["row_id"])) == V.LONGEST_ROW_CHAIN == 6
    away = next(p for p in sess.rows("player_game_pbp") if p["player_id"] == 13)            # the away side never substitutes: its one stint
    assert V.Resolver.hops_to_the_pull(res.resolve("player_game_pbp", away["row_id"])) == 5    # was opened by the game row, one step fewer
    assert V.Resolver.hops_to_the_pull(0) == 0                                               # an unresolved row has no hop count


def test_was_published_is_a_view_and_sees_a_value_shown_after_the_partition_was_written(root):
    """PT-9. Correct, revert, show a value, correct again: the change-set stage finds its key and is skipped, so a
    flag stored in the partition would still say that nothing was shown."""
    lake_dir, _ = V.build_game("T09", GAME, body(clean_game()), None, 200, FETCHED, root / "published")
    lake = V.Lake(lake_dir)
    body_b = V.synthetic("T09", "recredit_rebound", 0, body(clean_game()))[0]
    first = V.register_pull(lake, GAME, body_b, V.utc_plus(FETCHED, days=1))
    assert first["is_change"] and first["stat"]["n_rows"] > 0 and first["stat"]["n_published"] == 0       # nothing was shown yet
    (part,) = lake.partitions(["stat_corrections"])
    stored = lake.read_partition("stat_corrections", part.relative_to(lake.root).parts[3].split("=", 1)[1], "G1")
    assert "was_published" not in stored[0] and "was_published" not in dict(V.TABLES["stat_corrections"]["schema"])
    before_hash = dplib.file_sha256(part)
    V.register_pull(lake, GAME, body(clean_game()), V.utc_plus(FETCHED, days=2))                           # the revert
    sess_a = V.Session(lake, "G1")
    keys = [(r["metric_id"], r["grain"], r["team_id"], r["player_id"]) for r in stored]
    assert V.serve(lake, sess_a, keys, "a_report") == len(keys)                                            # a product shows the old values
    again = V.register_pull(lake, GAME, body_b, V.utc_plus(FETCHED, days=3))                               # the same correction again
    runs = [json.loads(q.read_text()) for q in sorted(lake.root.glob("catalog/stage_runs/*/*.json"))]
    assert sorted(r["status"] for r in runs if r["stage"] == "change_sets") == ["ok", "ok", "skipped_cached"]     # written twice, then found
    assert len(lake.partitions(["stat_corrections"])) == 2 and dplib.file_sha256(part) == before_hash      # the partition was not written again
    view = V.v_stat_correction(lake, lake.read_partition("stat_corrections", part.relative_to(lake.root).parts[3].split("=", 1)[1], "G1"))
    assert all(r["was_published"] for r in view) and again["stat"]["n_published"] == len(stored)


def test_a_between_table_holds_its_two_keys_and_nothing_of_a_run():
    changes = dplib.load_changes()["new_tables"]
    for t in ("change_sets", "stat_corrections"):
        assert changes[t]["kind"] == "between"
        cols = [n for n, _ in V.TABLES[t]["schema"]]
        assert [c for c in cols if c.endswith(("_utc", "run_id"))] == []
        assert cols == [c["column"] for c in changes[t]["columns"]]                 # the prototype stores the columns of the change set
    assert dplib._check_content_rule({"new_tables": {"x": {"kind": "content", "columns": [{"column": "from_output_key"}]}}})
    assert dplib._check_content_rule({"new_tables": {"x": {"kind": "between", "columns": [{"column": "from_output_key"}]}}})     # a pair, or nothing



# --------------------------------------------------------------------------------------------- the public result
needs_result = pytest.mark.skipif(not RESULT.exists(), reason="results/platform_test/pbp_versions.json is not written yet")


@needs_result
def test_the_result_file_is_public_safe_and_names_every_key_the_acceptance_rows_cite():
    res = json.loads(RESULT.read_text(encoding="utf-8"))
    dplib.assert_public_safe(res)
    for name, row in ACC.items():
        if row["status"] in ("met", "failed"):
            exists, resolves = dplib._results_ref_ok(row["results"])
            assert exists and resolves, name
    assert set(res["per_game"]) == {f"P{i:02d}" for i in range(1, res["scope"]["games"] + 1)}


@needs_result
def test_the_result_file_holds_the_numbers_the_acceptance_rows_claim():
    res = json.loads(RESULT.read_text(encoding="utf-8"))
    n, v = res["scope"]["trials_run"], res["versions"]
    assert res["scope"]["trials_in_error"] == 0 and n + res["scope"]["trials_not_applicable"] == res["scope"]["games"] * 8 * res["scope"]["trials_per_game_and_kind"]
    assert v["games_two_pulls_one_version"] == v["games"] and v["new_partitions_on_the_second_pull"] == 0              # ACC-DP-PV-1
    assert res["diff"]["diff_equals_edit"] == res["diff"]["trials"] and res["diff"]["duplicate_source_play_ids"] == 0  # ACC-DP-PV-2
    assert res["equality"]["equal_to_clean_build"] == n and res["equality"]["old_plus_change_set_is_new"] == n         # ACC-DP-PV-3
    assert res["reach"]["change_set_rows_before_the_earliest_change"] == 0                                             # ACC-DP-PV-4
    assert res["reach"]["trials_with_a_dimension_outside_the_prediction"] == 0
    assert res["old_version"]["old_files_changed"] == 0 and res["as_of_known"]["sessions_that_differ"] == 0            # ACC-DP-PV-5, 6
    assert res["lineage"]["rows_unresolved"] == 0 and res["lineage"]["retracted_rows_still_current"] == 0              # ACC-DP-PV-7
    sc = res["stat_corrections"]                                         # the re-score mechanism (stand-in bindings), not ACC-DP-PV-9 as a whole
    assert sc["sets_equal"] == sc["sets_equal_to_the_clean_build"] == n and sc["rows_for_a_cosmetic_change"] == 0
    assert ACC["ACC-DP-PV-9"]["status"] == "failed"                      # against what the query layer serves the stored rows do not hold
    g = res["gate"]                                                      # PE-1: the gate of item 1 on every corrected version
    assert g["trials"] == n == g["trials_whose_corrected_version_stays_served"] + sum(v for k, v in g["by_status_after"].items() if k not in V.GATE_PASS)
    assert set(g["by_kind"]["two_to_three"]) == {"broken_score"} or "broken_attribution" in g["by_kind"]["two_to_three"]
    assert res["reach"]["share_of_derived_rows_rewritten"]["median"] >= res["reach"]["share_of_derived_rows_changed"]["median"]
    assert res["lineage"]["largest_hop_count_to_the_raw_pull"] == V.LONGEST_ROW_CHAIN
    assert set(res["per_kind"]) == set(V.KINDS) | {V.CONTROL}


# ------------------------------------------------------------------------------- real data (skipped when absent)
GAMES = dplib.discover_games()
needs_data = pytest.mark.skipif(not GAMES, reason="private play-by-play is absent")


@needs_data
@pytest.mark.parametrize("kind", ["two_to_three", "clock_move", "insert_substitution"])
def test_smoke_one_held_game(monkeypatch, kind):
    monkeypatch.delenv(dplib.PRIVATE_ENV, raising=False)                # the real private root, not the temp one of this module
    ref = GAMES.by_code("P01")
    game = F.neutral_game(F.game_record(ref))
    raw = ref.plays_path.read_bytes()
    headers, status = V.read_headers(ref.headers_path())
    root = dplib.private_root() / "work" / dplib.SCRATCH_DATE / V.LABEL / "pytest_smoke" / kind
    lake_dir, info = V.build_game("P01", game, raw, headers, status, V.fetched_at(headers, ref.plays_path), root)
    assert info["twice"]["versions"] == 1 and info["fold_equals_item_1"] and info["duplicate_source_ids"] == 0
    t = V.trial("P01", kind, 0, game, lake_dir, raw, V.fetched_at(headers, ref.plays_path), root / "trial")
    assert t["status"] == "ok" and t["diff_equals_edit"] and t["tables_unequal"] == [] and t["apply_rows_differ"] == 0
    assert sum(r["before"] for r in t["reach"].values()) == 0 and t["old_files_changed"] == 0 and t["as_of_differs"] == 0
    assert t["lineage_unresolved"] == 0 and t["stat"]["sets_equal"]
    dplib.assert_public_safe(t, GAMES.forbidden_strings())
    import shutil

    shutil.rmtree(root)
