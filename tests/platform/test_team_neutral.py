"""Item 1 of the data-platform pack (team-neutral storage): tools/specgen/platform/fold_all.py.

Everything above the last section runs without private data. The games are hand-built, with made-up teams and
players, in the row shape of the licensed play-by-play. The last section is a smoke test on the held games and is
skipped when the private play-by-play is absent.
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "platform"))

import dplib  # noqa: E402
import fold_all as F  # noqa: E402

PACK = dplib.load_pack()
PACK_PARAMS = {k: dplib.P(k, PACK) for k in F.gate_params(PACK)}      # the gate params as the pack gives them (real pulls)
# The hand-built games have 27 rows over two halves: their clock has stretches of up to 1,127 s without a row. The
# clock-gap cap is lifted for them (see conftest.py); every other gate step runs as written. The cap itself is
# tested with the pack's value in the coverage tests below.
PARAMS = dict(PACK_PARAMS, gate_max_clock_gap_s=1200)
CLASSES = F.break_classes(PACK)
RESULT = ROOT / "results" / "platform_test" / "team_neutral.json"

HOME_NAME, AWAY_NAME, HOME_ID, AWAY_ID = "Alpha U", "Beta St", 11, 22
H = [{"id": i, "name": f"h{i}", "team": HOME_NAME} for i in range(1, 7)]
A = [{"id": i, "name": f"a{i}", "team": AWAY_NAME} for i in range(11, 17)]
START = H[:5] + A[:5]
AFTER_SUB = H[1:6] + A[:5]                  # h1 out, h6 in


def row(n, period, sec, pt, side, text, hs, as_, scoring=False, value=0, players=(), on=None):
    """One play row in the source's shape. n is the source's own play id inside the made-up game."""
    return {"id": 5000 + n, "sourceId": f"S{n:03d}", "period": period, "secondsRemaining": sec, "clock": f"{sec // 60}:{sec % 60:02d}",
            "playType": pt, "isHomeTeam": {"home": True, "away": False}.get(side),
            "team": {"home": HOME_NAME, "away": AWAY_NAME}.get(side), "teamId": {"home": HOME_ID, "away": AWAY_ID}.get(side),
            "opponent": {"home": AWAY_NAME, "away": HOME_NAME}.get(side), "opponentId": {"home": AWAY_ID, "away": HOME_ID}.get(side),
            "playText": text, "homeScore": hs, "awayScore": as_, "scoringPlay": scoring, "scoreValue": value,
            "participants": [{"id": p, "name": f"player {p}"} for p in players], "onFloor": copy.deepcopy(on if on is not None else START),
            "wallclock": None}


def record(home=9, away=4, neutral=False):
    return {"id": 1, "sourceId": "G1", "homeTeam": HOME_NAME, "awayTeam": AWAY_NAME, "homeTeamId": HOME_ID, "awayTeamId": AWAY_ID,
            "homePoints": home, "awayPoints": away, "neutralSite": neutral}


def clean_game():
    """Two halves, 9-4, no break of any kind: tip, shots, rebounds, a two-shot foul, a steal, a timeout with a
    substitution, a dead-ball turnover, a tip-in."""
    s = AFTER_SUB
    return [
        row(1, 1, 1200, "Jumpball", None, "Start game", 0, 0),
        row(2, 1, 1199, "Jumpball", "home", "Jump Ball won by Alpha U", 0, 0),
        row(3, 1, 1180, "JumpShot", "home", "h2 makes three point jumper", 3, 0, True, 3, [2]),
        row(4, 1, 1160, "LayUpShot", "away", "a11 misses layup", 3, 0, False, 2, [11]),
        row(5, 1, 1158, "Defensive Rebound", "home", "h3 Defensive Rebound.", 3, 0, players=[3]),
        row(6, 1, 1140, "JumpShot", "home", "h2 misses jumper", 3, 0, False, 2, [2]),
        row(7, 1, 1138, "Defensive Rebound", "away", "a13 Defensive Rebound.", 3, 0, players=[13]),
        row(8, 1, 1100, "PersonalFoul", "home", "Foul on h3.", 3, 0, players=[3]),
        row(9, 1, 1100, "MadeFreeThrow", "away", "a12 makes free throw 1 of 2", 3, 1, True, 1, [12]),
        row(10, 1, 1100, "MadeFreeThrow", "away", "a12 makes free throw 2 of 2", 3, 2, True, 1, [12]),
        row(11, 1, 1080, "Lost Ball Turnover", "home", "h2 bad pass turnover", 3, 2, players=[2]),
        row(12, 1, 1080, "Steal", "away", "a14 Steal.", 3, 2, players=[14]),
        row(13, 1, 1070, "DunkShot", "away", "a14 makes dunk", 3, 4, True, 2, [14]),
        row(14, 1, 1060, "ShortTimeOut", "home", "Alpha U Timeout", 3, 4),
        row(15, 1, 1060, "Substitution", "home", "h1 subbing out for Alpha U", 3, 4, players=[1]),
        row(16, 1, 1060, "Substitution", "home", "h6 subbing in for Alpha U", 3, 4, players=[6]),
        row(17, 1, 1040, "JumpShot", "home", "h6 makes jumper", 5, 4, True, 2, [6], on=s),
        row(18, 1, 0, "End Period", None, "End of 1st half", 5, 4, on=s),
        row(19, 2, 1180, "JumpShot", "away", "a11 misses jumper", 5, 4, False, 2, [11], on=s),
        row(20, 2, 1178, "Defensive Rebound", "home", "h3 Defensive Rebound.", 5, 4, players=[3], on=s),
        row(21, 2, 1170, "LayUpShot", "home", "h3 makes layup", 7, 4, True, 2, [3], on=s),
        row(22, 2, 1150, "Lost Ball Turnover", "away", "a12 traveling turnover", 7, 4, players=[12], on=s),
        row(23, 2, 1130, "JumpShot", "home", "h4 misses jumper", 7, 4, False, 2, [4], on=s),
        row(24, 2, 1128, "Offensive Rebound", "home", "h5 Offensive Rebound.", 7, 4, players=[5], on=s),
        row(25, 2, 1127, "TipShot", "home", "h5 makes tip in", 9, 4, True, 2, [5], on=s),
        row(26, 2, 0, "End Period", None, "End of 2nd half", 9, 4, on=s),
        row(27, 2, 0, "End Game", None, "End of Game", 9, 4, on=s),
    ]


def fold(plays=None, rec=None, proposals=()):
    return F.fold_game(F.neutral_game(rec or record()), plays if plays is not None else clean_game(), proposals)


def by_source(plays, sid):
    return next(r for r in plays if r["sourceId"] == sid)


# ----------------------------------------------------------------------------------------------- the clean game
def test_clean_game_folds_without_a_break():
    f = fold()
    assert dict(f.breaks) == {}
    c = f.checks
    assert (c["untyped_transitions"], c["segment_breaks"], c["view_cells_differ"]) == (0, 0, 0) and c["view_cells"] > 0
    assert c["final_score_equal"] and c["ended_in_final"]
    assert f.adapter["floor_placed_by_default"] == 0 and f.adapter["unknown_floor_labels"] == 0
    assert F.game_gate(f, f.poss, PARAMS, CLASSES)["pbp_status"] == "ok"
    assert F.game_gate(f, f.poss, PARAMS, CLASSES)["lineup_status"] == "ok"


def test_the_game_row_takes_over_no_name():
    g = F.neutral_game(record())
    assert set(g) == {"game_id", "home_team_id", "away_team_id", "home_score", "away_score", "neutral_site", "home_away_source"}
    assert HOME_NAME not in json.dumps(g) and AWAY_NAME not in json.dumps(g)


# ------------------------------------------------------------------------------------ ALG-TN-2: sides without names
def test_label_map_comes_from_the_rows_of_the_pull():
    lmap, ambiguous = F.label_map(clean_game())
    assert lmap == {HOME_NAME: "home", AWAY_NAME: "away"} and ambiguous == []


def test_an_unknown_floor_label_is_left_out_and_counted_never_placed_by_default():
    plays = clean_game()
    for r in plays:
        r["onFloor"][9]["team"] = "Gamma Tech"              # a label no row of the pull carries
    rows, facts = F.adapt(plays, "G1")
    assert facts["unknown_floor_labels"] == len(plays) and facts["floor_placed_by_default"] == 0
    assert all(len(r["onFloor"]) == 9 and {p["team"] for p in r["onFloor"]} <= {F.HOME, F.AWAY} for r in rows)
    f = fold(plays)
    assert f.breaks[F.LIN01] == len(plays)
    assert all("15" not in s["value"].split("|") for s in f.segments if s["dimension"].startswith("lineup_"))
    assert F.game_gate(f, f.poss, PARAMS, CLASSES)["lineup_status"] == "unreliable"


def test_a_label_seen_on_both_sides_makes_the_map_invalid_and_the_game_broken():
    plays = clean_game()
    by_source(plays, "S013")["team"] = HOME_NAME            # an away row that carries the home label
    lmap, ambiguous = F.label_map(plays)
    assert lmap == {} and ambiguous == [HOME_NAME]
    f = fold(plays)
    assert not f.adapter["label_map_valid"] and f.adapter["floor_placed_by_map"] == 0
    assert F.game_gate(f, f.poss, PARAMS, CLASSES)["pbp_status"] == "broken_attribution"


def test_the_fold_does_not_move_when_names_and_team_ids_are_replaced():
    base = F.fold_signature(fold())
    rg, rp = F.recode(record(), clean_game())
    assert rg["homeTeam"] != HOME_NAME and rg["homeTeamId"] != HOME_ID and rp[2]["team"] != HOME_NAME and rp[2]["teamId"] != HOME_ID
    assert F.fold_signature(fold(rp, rg)) == base
    assert F.fold_signature(fold()) == base                 # and a second run gives the same rows and ids


def test_rows_reach_the_fold_under_the_event_id_of_the_source_play_id():
    f = fold()
    ids = {t["source_event_id"] for t in f.transitions if t["source_event_id"]}
    assert "G1:cbbd:S003" in ids and all(i.startswith("G1:cbbd:S") for i in ids)
    assert len({t["transition_id"] for t in f.transitions}) == len(f.transitions)
    assert len({s["segment_id"] for s in f.segments}) == len(f.segments)


def test_a_transition_id_holds_no_clock_and_no_order():
    a = fold()
    plays = clean_game()
    by_source(plays, "S013")["secondsRemaining"] = 1069     # the dunk, one second later; nothing else changes
    b = fold(plays)
    ta = {t["source_event_id"]: t["transition_id"] for t in a.transitions if t["source_event_id"] == "G1:cbbd:S013" and t["ttype"] == "T05"}
    tb = {t["source_event_id"]: t["transition_id"] for t in b.transitions if t["source_event_id"] == "G1:cbbd:S013" and t["ttype"] == "T05"}
    assert ta and ta == tb
    assert [t["transition_id"] for t in a.transitions] == [t["transition_id"] for t in b.transitions]


# ----------------------------------------------------------------------------------------- ALG-TN-3: the mirror
def test_mirror_of_the_input_is_its_own_inverse_and_touches_no_label():
    g, p = F.mirror_input(record(), clean_game())
    assert (g["homeTeam"], g["homeTeamId"], g["homePoints"]) == (AWAY_NAME, AWAY_ID, 4)
    assert p[2]["isHomeTeam"] is False and (p[2]["homeScore"], p[2]["awayScore"]) == (0, 3)
    assert p[2]["team"] == HOME_NAME and p[2]["teamId"] == HOME_ID and p[0]["isHomeTeam"] is None
    g2, p2 = F.mirror_input(g, p)
    assert g2 == record() and p2 == clean_game()


def mirror_diff(plays, rec=None):
    rec = rec or record()
    f = fold(plays, rec)
    gm, pm = F.mirror_input(F.neutral_game(rec), plays)
    fm = F.fold_game(gm, pm)
    return F.diff_rows(*F.mirror_rows(f.transitions, f.segments), fm.transitions, fm.segments), f, fm


def test_fold_of_the_mirror_is_the_mirror_of_the_fold():
    diff, f, fm = mirror_diff(clean_game())
    assert sum(diff.values()) == 0, dict(diff)
    assert dict(fm.breaks) == dict(f.breaks)
    last, last_m = f.snapshots[-1], fm.snapshots[-1]
    assert (last["score_home"], last["score_away"]) == (9, 4) and (last_m["score_home"], last_m["score_away"]) == (4, 9)
    assert [t["transition_id"] for t in f.transitions] == [t["transition_id"] for t in fm.transitions]      # no side in an id


def test_a_segment_id_follows_the_mirrored_dimension():
    f = fold()
    _, sg = F.mirror_rows(f.transitions, f.segments)
    a = next(s for s in f.segments if s["dimension"] == "score_home" and s["value"] == "3")
    b = next(s for s in sg if s["opened_by_transition_id"] == a["opened_by_transition_id"] and s["dimension"] == "score_away")
    assert b["value"] == "3" and b["segment_id"] != a["segment_id"]
    assert b["segment_id"] == dplib.det_id("sg", "G1", F.PASS, "score_away", "", a["opened_by_transition_id"])
    poss = next(s for s in f.segments if s["dimension"] == "possession_team" and s["value"] == "home")
    poss_m = next(s for s in sg if s["segment_id"] == poss["segment_id"])
    assert poss_m["value"] == "away"                         # a dimension without a side keeps its id; its value is swapped


def test_the_mirror_test_has_power():
    f = fold()
    tr, sg = F.mirror_rows(f.transitions, f.segments)
    assert sum(F.diff_rows(tr, sg, f.transitions, f.segments).values()) > 0          # unmirrored output is not the mirror
    bad = copy.deepcopy(tr)
    t = next(t for t in bad if "score_away" in t["changes"])
    t["changes"]["score_away"] += 1
    gm, pm = F.mirror_input(F.neutral_game(record()), clean_game())
    fm = F.fold_game(gm, pm)
    diff = F.diff_rows(bad, sg, fm.transitions, fm.segments)
    assert diff == {"transitions.changes.score_away": 1}


def test_the_replaced_name_rule_fails_the_mirror_where_the_new_rule_passes():
    plays = clean_game()
    for r in plays:                                         # every on-floor entry of the away side under a third label
        for p in r["onFloor"]:
            if p["team"] == AWAY_NAME:
                p["team"] = "Beta State Univ."
    cells, by_default = F.harness_rule_mirror_cells(record(), plays)
    assert cells > 0 and by_default == 5 * len(plays)       # the old rule puts them on a side by default and is not symmetric
    diff, f, _ = mirror_diff(plays)
    assert sum(diff.values()) == 0 and f.adapter["floor_placed_by_default"] == 0 and f.breaks[F.LIN01] == 5 * len(plays)


# ------------------------------------------------------------------------------------ ALG-TN-4: the game gate
def test_gate_one_side_on_every_row_is_broken_attribution():
    plays = clean_game()
    for r in plays:
        if r["isHomeTeam"] is not None:
            r["isHomeTeam"], r["team"], r["teamId"] = False, AWAY_NAME, AWAY_ID
    f = fold(plays)
    g = F.game_gate(f, f.poss, PARAMS, CLASSES)
    assert g["minority_side_share"] == 0 and g["pbp_status"] == "broken_attribution"
    assert f.checks["untyped_transitions"] == 0 and f.checks["segment_breaks"] == 0      # the machine gate alone does not see it


def test_gate_a_record_that_is_not_final_is_broken_score():
    f = fold(rec=record(0, 0))
    assert F.game_gate(f, f.poss, PARAMS, CLASSES)["pbp_status"] == "broken_score"


def gap_game():
    """The clean game without the rebound row S007: the away side shoots free throws and scores without the ball."""
    return [r for r in clean_game() if r["sourceId"] != "S007"]


def test_gate_counts_classed_breaks_and_caps_them():
    f = fold(gap_game())
    assert f.checks["final_score_equal"] and sum(f.breaks.values()) > 0
    g = F.game_gate(f, f.poss, PARAMS, CLASSES)
    assert g["breaks_unclassified"] == 0 and g["pbp_status"] == "ok_with_gaps"
    tight = dict(PARAMS, gate_max_source_gap_breaks=0)
    assert F.game_gate(f, f.poss, tight, CLASSES)["pbp_status"] == "too_many_gaps"
    g2 = F.game_gate(f, f.poss, PARAMS, {})                  # no class table: every break is unclassified, and counted
    assert g2["breaks_unclassified"] == sum(f.breaks.values()) and g2["pbp_status"] != "ok"


def test_gate_a_machine_break_blocks_the_game():
    f = fold()
    f.breaks["SEG-02 gap"] += 1
    f.checks["segment_breaks"] = 1
    g = F.game_gate(f, f.poss, PARAMS, CLASSES)
    assert g["pbp_status"] == "too_many_gaps" and g["breaks_spec_fault"] == 1
    assert F.class_of("TRN-01 untyped playType Mystery", CLASSES) == ("spec_fault", F.MACHINE_GATE)


def test_gate_lineup_statuses():
    plays = clean_game()
    for r in plays:
        r["onFloor"] = []
    f = fold(plays)
    assert F.game_gate(f, f.poss, PARAMS, CLASSES)["lineup_status"] == "missing"
    f = fold()
    f.breaks[F.LINEUP_KINDS[0]] = PARAMS["gate_max_lineup_breaks"] + 1
    g = F.game_gate(f, f.poss, PARAMS, CLASSES)
    assert g["lineup_status"] == "unreliable" and g["breaks_lineup"] == PARAMS["gate_max_lineup_breaks"] + 1
    assert g["pbp_status"] == "ok"                           # lineup breaks are counted apart


# ------------------------------------------------------------------------------ possessions and the two checks
def test_possessions_alternate_and_their_points_add_up_to_the_final_score():
    f = fold()
    poss = [p for p in f.poss if p["side"] in F.SIDES]
    assert (sum(p["points_home"] for p in f.poss), sum(p["points_away"] for p in f.poss)) == (9, 4)
    assert all(a["side"] != b["side"] for a, b in zip(poss, poss[1:]) if a["period"] == b["period"])
    assert len({p["possession_key"] for p in poss}) == len(poss)
    bal = F.possession_balance(f.poss)
    assert max(bal["per_period"].values()) <= 1 and max(bal["per_group"].values()) <= 1
    assert F.period_group(1) == 1 and F.period_group(2) == 2 and F.period_group(3) == 2


def test_pos_02_two_possessions_in_a_row_are_counted():
    f = fold(gap_game())
    assert sum(v for k, v in f.breaks.items() if k.startswith(F.POS02)) >= 1


def test_pos_01_points_without_an_open_possession_in_an_extra_period():
    plays = [r for r in clean_game() if r["sourceId"] != "S027"]
    s = AFTER_SUB
    plays += [row(28, 3, 280, "LayUpShot", "home", "h3 makes layup", 11, 4, True, 2, [3], on=s),
              row(29, 3, 0, "End Period", None, "End of 1st overtime", 11, 4, on=s),
              row(30, 3, 0, "End Game", None, "End of Game", 11, 4, on=s)]
    f = fold(plays, record(11, 4))
    assert f.breaks[F.POS01 + F.OPENING] == 1
    assert F.class_of(F.POS01 + F.OPENING, CLASSES)[0] == "spec_fault"
    assert (sum(p["points_home"] for p in f.poss), sum(p["points_away"] for p in f.poss)) == (11, 4)       # still every point


# --------------------------------------------------------------------------- ALG-TN-6: context rules, proposals
def test_context_opening_possession_of_the_second_half():
    plays = clean_game()
    first = by_source(plays, "S019")                        # the first shot of the second half, by the other side
    first.update(isHomeTeam=True, team=HOME_NAME, teamId=HOME_ID, playText="h4 misses jumper", participants=[{"id": 4, "name": "player 4"}])
    by_source(plays, "S020").update(isHomeTeam=False, team=AWAY_NAME, teamId=AWAY_ID, playText="a13 Defensive Rebound.",
                                    participants=[{"id": 13, "name": "player 13"}])
    f = fold(plays)
    assert any(k.endswith(F.OPENING) for k in f.breaks), dict(f.breaks)
    assert all(F.class_of(k, CLASSES)[1] == "opening_possession" for k in f.breaks if k.endswith(F.OPENING))


def split_trip_game():
    plays = clean_game()
    for sid in ("S009", "S010"):
        by_source(plays, sid)["secondsRemaining"] = 1099   # the free throws one second after their foul
    return plays


def test_context_trip_on_two_clock_readings_and_proposal_sp_5():
    f = fold(split_trip_game())
    kind = "TRN-03 T12 from S2" + F.TRIP_SPLIT
    assert f.breaks[kind] >= 1 and F.class_of(kind, CLASSES) == ("spec_fault", "free_throw_trip")
    fixed = fold(split_trip_game(), proposals=("trip_clock",))
    assert dict(fixed.breaks) == {} and fixed.checks["final_score_equal"]
    assert F.fold_signature(fold(proposals=F.PROPOSALS)) == F.fold_signature(fold())        # a clean game is not touched


def no_number_game():
    plays = clean_game()
    by_source(plays, "S009")["playText"] = "a12 made Free Throw."
    by_source(plays, "S010")["playText"] = "a12 made Free Throw."
    return plays


def test_context_pull_without_free_throw_numbers_and_proposal_hp_5():
    assert F.has_ft_numbers(clean_game()) and not F.has_ft_numbers(no_number_game())
    f = fold(no_number_game())
    kind = "IV single free throw before the bonus with no shot (technical not typed?)" + F.NO_FT_NUMBER
    assert f.breaks[kind] == 1 and F.class_of(kind, CLASSES) == ("spec_fault", "free_throw_text")
    fixed = fold(no_number_game(), proposals=("ft_numbers",))
    assert dict(fixed.breaks) == {}
    numbered = F.apply_proposals(no_number_game(), ("ft_numbers",))
    assert [by_source(numbered, s)["playText"][-19:] for s in ("S009", "S010")] == ["(free throw 1 of 2)", "(free throw 2 of 2)"]


def test_context_timeout_listed_after_the_substitutions_and_proposal_sp_7():
    plays = clean_game()
    i = next(n for n, r in enumerate(plays) if r["sourceId"] == "S014")
    plays[i:i + 3] = [plays[i + 1], plays[i + 2], plays[i]]                 # substitutions first, then the timeout that allowed them
    by_source(plays, "S011")["secondsRemaining"] = by_source(plays, "S012")["secondsRemaining"] = 1065
    by_source(plays, "S013")["playType"] = "Steal"                          # live ball when the instant starts
    by_source(plays, "S013").update(scoringPlay=False, scoreValue=0, homeScore=3, awayScore=2, playText="a14 Steal.")
    for r in plays[plays.index(by_source(plays, "S013")) + 1:]:
        r["awayScore"] -= 2
    f = fold(plays, record(9, 2))
    kind = "TRN-03 T22 during live play (dead ball missing from PBP)" + F.TIMEOUT_AFTER_SUBS
    assert f.breaks[kind] == 1 and F.class_of(kind, CLASSES)[0] == "spec_fault"
    assert kind not in fold(plays, record(9, 2), proposals=("timeout_first",)).breaks


def test_break_class_table_is_complete_and_points_at_proposals():
    block = PACK["team_neutral"]
    proposals = {p["id"] for p in block["proposals"]} | {p["id"] for p in dplib.load_changes()["harness_proposals"]}
    suffixes = (F.OPENING, F.NO_FT_NUMBER, F.TRIP_SPLIT, F.AT_FT_TRIP, F.TIMEOUT_AFTER_SUBS, F.LINEUP_SEED)
    kinds = [b["kind"] for b in block["break_classes"]]
    assert len(kinds) == len(set(kinds))
    for b in block["break_classes"]:
        assert b["class"] in ("spec_fault", "source_gap", "label_fault"), b["kind"]
        assert b["method"] in ("read", "measured", "family") and isinstance(b["read"], int) and b["seen"], b["kind"]
        assert b["method"] != "read" or 0 < b["read"] <= dplib.P("break_review_sample_n", PACK), b["kind"]
        assert b["gap"], b["kind"]
        if b["class"] != "source_gap":
            assert b.get("proposal") in proposals, f"{b['kind']}: a fault of ours or of a label names a proposal"
        if " | " in b["kind"]:
            assert b["kind"].endswith(suffixes), b["kind"]
    for p in block["proposals"]:
        assert all(p.get(k) for k in ("id", "file", "class", "fault", "change", "measured")), p.get("id")
    assert set(F.TRIED) <= proposals


# ------------------------------------------------------------------------- ALG-TN-5: team-keyed and focus views
def test_team_rows_and_the_site_rule():
    rows = F.v_team_game(F.neutral_game(record()))
    assert [(r["team_id"], r["side"], r["site"], r["opp_team_id"], r["points"], r["opp_points"]) for r in rows] == \
        [(HOME_ID, "home", "home", AWAY_ID, 9, 4), (AWAY_ID, "away", "away", HOME_ID, 4, 9)]
    assert [r["site"] for r in F.v_team_game(F.neutral_game(record(neutral=True)))] == ["neutral", "neutral"]


def test_focus_views_need_a_team_and_give_no_rows_for_a_team_that_does_not_play():
    game = F.neutral_game(record())
    f = fold()
    with pytest.raises(ValueError):
        F.focus_game(game, None)
    with pytest.raises(ValueError):
        F.focus_possession(game, f.poss, None)
    assert F.focus_game(game, 999) == [] and F.focus_possession(game, f.poss, 999) == [] and F.focus_second(game, F.instants(f), 999) == []
    fg = F.focus_game(game, AWAY_ID)[0]
    assert (fg["side_focus"], fg["score_focus"], fg["score_other"], fg["margin_focus"], fg["win_focus"]) == ("away", 4, 9, -5, False)


def test_focus_views_of_the_two_teams_are_each_other_with_focus_and_other_swapped():
    game, f = F.neutral_game(record()), fold()
    inst = F.instants(f)
    for build in (lambda t: F.focus_game(game, t), lambda t: F.focus_possession(game, f.poss, t), lambda t: F.focus_second(game, inst, t)):
        a, b = build(HOME_ID), build(AWAY_ID)
        assert a and F.cells_differ(F.swap_focus_other(a), b)[0] == 0
    fs = F.focus_second(game, inst, HOME_ID)
    assert all(r["score_focus"] + r["score_other"] == n["score_home"] + n["score_away"] for r, n in zip(fs, inst))
    assert fs[-1]["score_focus"] == 9 and fs[-1]["margin_focus"] == 5
    fp = F.focus_possession(game, f.poss, HOME_ID)
    assert {r["ball_focus"] for r in fp} == {"focus", "other"} and sum(r["points"] for r in fp) == 13


def test_a_focus_view_is_the_same_on_the_game_and_on_its_mirror_except_the_listing():
    game, f = F.neutral_game(record()), fold()
    gm, pm = F.mirror_input(game, clean_game())
    fm = F.fold_game(gm, pm)
    for team in (HOME_ID, AWAY_ID):
        a, b = F.focus_game(game, team)[0], F.focus_game(gm, team)[0]
        assert {k for k in a if a[k] != b[k]} == set(F.MIRRORED_FOCUS_COLUMNS)
        assert b["side_focus"] == F.swap_side(a["side_focus"])
        assert F.cells_differ(F.focus_possession(game, f.poss, team), F.focus_possession(gm, fm.poss, team))[0] == 0
        assert F.cells_differ(F.focus_second(game, F.instants(f), team), F.focus_second(gm, F.instants(fm), team))[0] == 0


def test_the_fold_path_holds_no_programme_name_and_no_team_id_constant():
    src = (ROOT / "tools" / "specgen" / "platform" / "fold_all.py").read_text(encoding="utf-8")
    low = src.split("ALG-TN-2: sides without names")[1].lower()     # everything after the discovery of the private files
    for word in dplib.ALWAYS_FORBIDDEN:                      # msu, our, their, us, them, foe, spartan(s) as a name token
        assert not [t for t in dplib._tokens(low) if t == word and word in ("msu", "spartan", "spartans", "foe")], word
    assert "msu_side" not in low and "focus_side" not in low
    body = src.split("def harness_rule_fold")[0] + src.split("# --------------------------------------------------------------------------------------- names and ids as codes")[1]
    assert '["homeTeam"]' not in body and '["awayTeam"]' not in body           # names are read only by the replaced rule and by recode


# --------------------------------------------------------------------------------------- private row-level output
def test_partitions_are_private_byte_stable_and_hold_nothing_of_the_run(tmp_path, monkeypatch):
    import pyarrow.parquet as pq

    monkeypatch.setenv(dplib.PRIVATE_ENV, str(tmp_path))
    game, plays = F.neutral_game(record()), clean_game()
    f = fold()
    gate = F.game_gate(f, f.poss, PARAMS, CLASSES)
    a = F.write_game(tmp_path / "lake_a", game, plays, f, gate)
    b = F.write_game(tmp_path / "lake_b", game, plays, fold(), gate)
    assert [o["file_sha256"] for o in a] == [o["file_sha256"] for o in b]              # two runs, the same bytes (rule X-1)
    assert {o["table"] for o in a} == {"state_transitions", "state_segments", "game_gate_results"}
    key = a[0]["output_key"]
    path = tmp_path / "lake_a" / "processed" / "state_transitions" / "stage=state_fold" / f"key={key}" / "game_id=G1" / "pass=pbp_only" / "part-0.parquet"
    t = pq.read_table(path)
    assert t.num_rows == len(f.transitions) and pq.ParquetFile(path).num_row_groups == 1
    meta = {k.decode(): v.decode() for k, v in t.schema.metadata.items()}
    assert meta["output_key"] == key and meta["content_hash"] == a[0]["content_hash"] and "run" not in "".join(meta)
    gate_cols = set(pq.read_table(str(path).replace("state_transitions", "game_gate_results")).column_names)
    proposed = dplib.proposed(dplib.load_changes())["tables"]["game_gate_results"]
    assert gate_cols == proposed, gate_cols ^ proposed
    assert F.fold_output_key(game, plays) == key and F.fold_output_key(game, plays[:-1]) != key
    with pytest.raises(dplib.PrivatePathError):
        F.write_game(ROOT / "results" / "lake", game, plays, f, gate)


# ------------------------------------------------------------------------------------------- the public result
needs_result = pytest.mark.skipif(not RESULT.exists(), reason="results/platform_test/team_neutral.json not written yet")


@needs_result
def test_public_result_is_safe_and_its_totals_are_the_sums_of_its_games():
    res = json.loads(RESULT.read_text(encoding="utf-8"))
    dplib.assert_public_safe(res)
    games = res["games"]
    assert len(games) == res["games_held"] == res["totals"]["inputs"]["games"]
    assert sorted(games) == [f"P{i:02d}" for i in range(1, len(games) + 1)]
    t = res["totals"]
    for key, col in (("pbp_rows", "pbp_rows"), ("transitions", "transitions"), ("segments", "segments")):
        assert t["inputs"][key] == sum(g[col] for g in games.values())
    assert t["machine_gate"]["view_cells"] == sum(g["view_cells"] for g in games.values())
    assert res["breaks"]["total"] == sum(g["breaks_total"] for g in games.values()) == sum(k["count"] for k in res["breaks"]["kinds"].values())
    assert res["gate"]["games_with_both_statuses"] == len(games)


@needs_result
def test_public_result_meets_every_acceptance_row_the_pack_marks_met():
    res = json.loads(RESULT.read_text(encoding="utf-8"))
    acc = PACK["team_neutral"]["acceptance"]
    for aid, a in acc.items():
        if a["status"] == "met" and "team_neutral.json" in a["results"]:
            assert dplib._results_ref_ok(a["results"]) == (True, True), aid
    m = res["totals"]["machine_gate"]
    assert (m["untyped_transitions"], m["transitions_outside_listed_dimensions"], m["segment_breaks"], m["view_cells_differ"]) == (0, 0, 0, 0)      # TN-2
    r = res["totals"]["repeatable"]
    assert r["second_run_equal"] == r["names_and_team_ids_recoded_equal"] == r["games"]                                                           # TN-3
    g = res["totals"]["game_facts"]                                                                                                               # TN-4:
    assert g["final_score_equal"] == g["games_points_in_possessions_equal_final"] == g["games_checked"]                                           # its score parts hold,
    assert (g["games_over_cap_per_group"] > 0) == (acc["ACC-DP-TN-4"]["status"] == "failed")                                                     # its possession part is marked as it is
    mi = res["mirror"]
    assert mi["games_equal"] == mi["games_tested"] > 0 and mi["cells_differ"] == 0 and mi["floor_placed_by_default"] == 0                          # TN-5
    fv = res["focus_views"]
    assert fv["views"] == 2 * res["games_held"] and fv["cells_differ"] == 0 and fv["cells_differ_team_a_vs_team_b_swapped"] == 0                   # TN-6
    assert fv["sum_rule_broken"] == 0 and fv["calls_without_focus_refused"] == res["games_held"] and fv["rows_for_a_team_that_does_not_play"] == 0
    assert res["gate"]["P03"] == "broken_attribution"                                                                                             # TN-7
    assert res["breaks"]["unclassified_kinds"] == 0 and res["breaks"]["spec_fault_kinds_without_proposal"] == 0                                    # TN-8
    ns = res["neutral_site"]
    assert ns["games_site_rule_holds"] == ns["games"] and ns["neutral_rows"] == 2 * ns["neutral_site_games"]                                       # TN-10
    assert set(res["breaks"]["kinds"]) <= set(CLASSES)
    for pid in F.TRIED:
        p = res["proposals"][pid]
        assert p["breaks_after"] < p["breaks_before"] and p["games_machine_gate_holds"] == p["games_final_score_equal"] == p["games"]


# ------------------------------------------------------- ALG-TN-4 steps 3 and 5: coverage and credit (review loop 1)
CONST = F.harness()[1]


def clock_rows(*periods, step=30):
    """Rows that hold a period and a clock only: one every `step` seconds from the full clock down to 0."""
    out = []
    for p in periods:
        full = CONST["half_length_s"] if p <= 2 else CONST["extra_period_length_s"]
        out += [{"period": p, "secondsRemaining": sec} for sec in range(full, -1, -step)]
    return out


def test_coverage_measures_the_longest_stretch_of_clock_without_a_row():
    cap = PACK_PARAMS["gate_max_clock_gap_s"]
    assert F.coverage(clock_rows(1, 2), CONST) == {"periods_missing": 0, "clock_gap_max_s": 30}
    assert F.coverage(clock_rows(1, 2, 3), CONST) == {"periods_missing": 0, "clock_gap_max_s": 30}       # an extra period is 300 s long
    assert F.coverage(clock_rows(2), CONST) == {"periods_missing": 1, "clock_gap_max_s": 1200}           # period 1 is gone
    assert F.coverage(clock_rows(1), CONST) == {"periods_missing": 1, "clock_gap_max_s": 1200}           # a game has two halves at least
    assert F.coverage(clock_rows(1, 3), CONST)["periods_missing"] == 1                                   # a hole between two periods
    rows = clock_rows(1, 2)
    middle = [r for r in rows if not (r["period"] == 2 and 300 < r["secondsRemaining"] < 900)]         # the middle of a half removed
    assert F.coverage(middle, CONST) == {"periods_missing": 0, "clock_gap_max_s": 600} and 600 > cap
    tail = [r for r in rows if not (r["period"] == 2 and r["secondsRemaining"] < 400)]                  # the end of the game removed
    assert F.coverage(tail, CONST)["clock_gap_max_s"] == 420 > cap
    late = [r for r in rows if not (r["period"] == 1 and r["secondsRemaining"] > 1000)]                 # the start of the game removed
    assert F.coverage(late, CONST)["clock_gap_max_s"] == 210 > cap
    shuffled = list(reversed(rows))                                                                      # file order is not the clock
    assert F.coverage(shuffled, CONST) == {"periods_missing": 0, "clock_gap_max_s": 30}


def test_gate_a_game_with_a_period_removed_is_broken_coverage():
    """The attack of review loop 1 (PA-01): the running score of the last row stays right when rows are gone, so the
    score check cannot see it. Before the coverage step this game passed the gate."""
    plays = [r for r in clean_game() if r["period"] != 1]
    f = fold(plays)
    assert f.checks["final_score_equal"] and f.checks["periods_missing"] == 1
    assert F.game_gate(f, f.poss, PARAMS, CLASSES)["pbp_status"] == "broken_coverage"
    only_first = [r for r in clean_game() if r["period"] == 1]
    f = fold(only_first, record(5, 4))
    assert f.checks["final_score_equal"] and F.game_gate(f, f.poss, PARAMS, CLASSES)["pbp_status"] == "broken_coverage"


def test_gate_the_clock_gap_cap_of_the_pack():
    cap = PACK_PARAMS["gate_max_clock_gap_s"]
    f = fold()
    assert f.checks["periods_missing"] == 0 and f.checks["clock_gap_max_s"] > cap             # the hand-built game is sparse
    assert F.game_gate(f, f.poss, PACK_PARAMS, CLASSES)["pbp_status"] == "broken_coverage"    # the pack's cap does fire
    f.checks["clock_gap_max_s"] = cap
    assert F.game_gate(f, f.poss, PACK_PARAMS, CLASSES)["pbp_status"] == "ok"                 # at the cap: passes
    f.checks["clock_gap_max_s"] = cap + 1
    g = F.game_gate(f, f.poss, PACK_PARAMS, CLASSES)
    assert g["pbp_status"] == "broken_coverage" and g["clock_gap_max_s"] == cap + 1 and g["periods_missing"] == 0
    assert not F.passes_gate(g)


def to_home(r):
    r.update(isHomeTeam=True, team=HOME_NAME, teamId=HOME_ID, opponent=AWAY_NAME, opponentId=AWAY_ID)


def test_gate_a_basket_credited_to_the_other_side_is_broken_attribution():
    """The attack of review loop 2 of the reviewers (PA-02): flag and label of a made basket moved to the other side,
    the running score untouched. The label map stays valid and the final score stays right; only the credit differs."""
    plays = clean_game()
    to_home(by_source(plays, "S013"))                                         # the away dunk, now a home row
    assert F.label_map(plays)[1] == []
    f = fold(plays)
    c = f.checks
    assert c["final_score_equal"] and not c["points_credited_equal"]
    assert (c["points_credited_home"], c["points_credited_away"]) == (11, 2) and c["periods_credit_differs"] == 1
    g = F.game_gate(f, f.poss, PARAMS, CLASSES)
    assert g["pbp_status"] == "broken_attribution" and g["points_credited_equal"] is False
    clean = fold()
    assert clean.checks["points_credited_equal"] and (clean.checks["points_credited_home"], clean.checks["points_credited_away"]) == (9, 4)


def test_the_credit_check_is_per_period_and_side_and_says_what_it_cannot_see():
    plays = clean_game()
    base = F.credited_points(plays)
    assert base == {"points_credited_home": 9, "points_credited_away": 4, "periods_credit_differs": 0}
    # a scoring row without a side: its points are credited to nobody
    p2 = clean_game()
    by_source(p2, "S021").update(isHomeTeam=None)
    assert F.credited_points(p2) == {"points_credited_home": 7, "points_credited_away": 4, "periods_credit_differs": 1}
    # the stated limit: two baskets of equal value exchanged between the sides inside one period keep every sum
    p3 = clean_game()
    to_home(by_source(p3, "S013"))                                            # away 2 -> home
    by_source(p3, "S017").update(isHomeTeam=False, team=AWAY_NAME, teamId=AWAY_ID)        # home 2 -> away, same period
    assert F.credited_points(p3) == base


def test_every_row_of_a_side_credited_play_type_carries_a_side():
    f = fold()
    a = f.adapter
    assert a["side_credited_rows_without_a_side"] == 0 and a["side_credited_rows"] == 27 - 5       # two jump-ball rows, two period ends, the game end
    plays = clean_game()
    by_source(plays, "S005").update(isHomeTeam=None)                           # a rebound credited to nobody
    assert fold(plays).adapter["side_credited_rows_without_a_side"] == 1
    assert set(F.NO_SIDE_TYPES) == {"OfficialTVTimeOut", "End Period", "End Game", "Jumpball"}


def test_a_focus_view_gives_no_row_of_a_game_that_failed_the_gate():
    f = fold()
    g = F.neutral_game(record())
    ok, bad = {"pbp_status": "ok_with_gaps"}, {"pbp_status": "broken_attribution"}
    assert len(F.focus_possession(g, f.poss, HOME_ID, gate_row=ok)) == len(F.focus_possession(g, f.poss, HOME_ID)) > 0
    assert F.focus_possession(g, f.poss, HOME_ID, gate_row=bad) == [] and F.focus_second(g, F.instants(f), HOME_ID, gate_row=bad) == []
    assert len(F.focus_game(g, HOME_ID)) == 1                                  # the game row itself is not the fold's


# -------------------------------------------------------------- the loader names no programme (review loop 1, PE-2)
def private_root(tmp_path, games_file: str | None):
    day = tmp_path / "data" / "licensed" / "cbbd" / "2030-01-02"
    day.mkdir(parents=True)
    plays = clean_game()
    for r in plays:
        r["gameId"] = 1
    (day / "03_plays_game.json").write_text(json.dumps(plays), encoding="utf-8")
    if games_file:
        (day / games_file).write_text(json.dumps([dict(record(), status="final", season=2030)]), encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("name", ["02_games_all.json", "07_games_of_two_other_teams.json", "02_games_msu.json"])
def test_a_game_record_is_found_by_game_id_in_any_games_file(tmp_path, name):
    games = dplib.discover_games(private_root(tmp_path, name))
    assert len(games) == 1 and games[0].code == "P01"
    rec = games[0].load_record()
    assert (rec["homePoints"], rec["awayPoints"]) == (9, 4) and F.game_record(games[0]) == rec


def test_a_game_without_a_record_is_a_gate_status_not_a_crash(tmp_path, monkeypatch):
    root = private_root(tmp_path, None)
    monkeypatch.setenv(dplib.PRIVATE_ENV, str(root))
    games = dplib.discover_games()
    assert len(games) == 1 and games[0].load_record(missing_ok=True) is None and F.game_record(games[0]) is None
    with pytest.raises(KeyError):
        games[0].load_record()
    _, res = F.run_all(write=False)
    assert res["games_held"] == 1 and res["games_folded"] == 0 and res["games_without_a_game_record"] == ["P01"]
    assert res["gate"]["status"] == {"P01": {"pbp_status": "missing_record", "lineup_status": "missing"}}
    assert res["gate"]["by_pbp_status"] == {"missing_record": 1}
    dplib.assert_public_safe(res)



# ----------------------------------------------------------------------------- real data (skipped when it is absent)
REAL = dplib.discover_games()
needs_private = pytest.mark.skipif(not REAL or not RESULT.exists(), reason="private play-by-play or the results file not present")


@needs_private
@pytest.mark.parametrize("code", ["P01", "P03", "P36"])
def test_real_game_gives_the_numbers_of_the_results_file(code):
    ref = REAL.by_code(code)
    got = F.run_game(code, F.game_record(ref), ref.load_plays(), PACK_PARAMS, CLASSES)
    want = json.loads(RESULT.read_text(encoding="utf-8"))["games"][code]
    got = json.loads(json.dumps({k: v for k, v in got.items() if k in want}))
    assert got == want
    dplib.assert_public_safe(got, REAL.forbidden_strings())
    assert got["mirror_cells_differ"] == 0 and got["untyped_transitions"] == 0 and got["segment_breaks"] == 0
    if code == "P03":
        assert got["gate"]["pbp_status"] == "broken_attribution" and got["mirror_harness_rule_cells_differ"] > 0
    else:
        assert got["gate"]["pbp_status"] in ("ok", "ok_with_gaps") and got["final_score_equal"]


@needs_private
def test_the_latest_game_record_is_the_final_one():
    ref = REAL.by_code("P36")
    rec = F.game_record(ref)
    assert rec["homePoints"] + rec["awayPoints"] > 0
    plays = ref.load_plays()
    assert (plays[-1]["homeScore"], plays[-1]["awayScore"]) == (rec["homePoints"], rec["awayPoints"])


def test_the_gate_params_of_a_run_are_those_of_the_pack():
    """The tests lift the clock-gap cap for the hand-built games through fold_all.GATE_PARAM_OVERRIDES (conftest.py).
    Nothing else is lifted, a run of a prototype starts with the table empty, and the results file of item 1 shows
    the params its run used."""
    assert F.GATE_PARAM_OVERRIDES == {"gate_max_clock_gap_s": 1200}
    assert {k: v for k, v in F.gate_params(PACK).items() if k != "gate_max_clock_gap_s"} == {k: v for k, v in PACK_PARAMS.items() if k != "gate_max_clock_gap_s"}
    assert PACK_PARAMS["gate_max_clock_gap_s"] == PACK["team_neutral"]["params"]["gate_max_clock_gap_s"]["value"] == 120
    if RESULT.exists():
        assert json.loads(RESULT.read_text(encoding="utf-8"))["gate"]["params"] == PACK_PARAMS
    out = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import fold_all as F; print(F.GATE_PARAM_OVERRIDES, F.gate_params()['gate_max_clock_gap_s'])",
                          str(ROOT / "tools" / "specgen" / "platform")], capture_output=True, text=True, check=True).stdout.split()
    assert out == ["{}", "120"]                                              # a fresh process: empty table, the pack's cap
