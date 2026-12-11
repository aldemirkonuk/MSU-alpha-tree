"""The engine on held games. Skipped when the private folder is absent. Development games only: a held-out game is
read by tools/reason/acceptance.py alone, to score. Nothing of a game is printed: assertions carry game codes."""
import json
import re
import sys
from pathlib import Path

import pytest

from msu_alpha.reason import CERTAIN, GateFailed, discover, load_game
from test_order_independence import shuffled, signature

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "msu_alpha" / "reason"


def test_production_code_does_not_import_the_evidence_tools():
    for f in PACKAGE.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(from|import)\s+(tools|k09_fold|fold_all|dplib)\b", text, re.M), f.name
        assert "sys.path" not in text, f.name


def test_public_results_hold_aggregates_only():
    path = ROOT / "results" / "reason" / "acceptance.json"
    if not path.exists():
        pytest.skip("no acceptance file yet")
    doc = json.loads(path.read_text(encoding="utf-8"))

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, v in o.items():
                assert k not in ("code", "game_id", "player", "name", "team", "codes"), k
                walk(v, k)
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif isinstance(o, str):
            assert not re.fullmatch(r"P\d{2,5}", o), "a game code in the public file"
            assert not re.fullmatch(r"\d{5,}", o), "an id in the public file"
    walk({k: v for k, v in doc.items() if k != "engine_params"})
    for prm in doc["engine_params"]:                         # the engine's parameters: a name, a value, a source
        assert set(prm) == {"name", "value", "unit", "source", "kind"}
        walk({k: v for k, v in prm.items() if k != "name"})
    assert doc["holdout_touched"] in (True, False) and doc["fold_used"]


@pytest.fixture(scope="module")
def sample(held, packs, params):
    """Engines of a spread of development games that pass the gate."""
    out = []
    step = max(1, len(held) // 14)
    for g in held[::step]:
        try:
            out.append((g, load_game(g, packs, params)))
        except GateFailed:
            continue
    assert len(out) >= 8
    return out


def test_loader_codes_are_the_project_codes(held):
    games = discover()
    assert [g.code for g in games[:3]] == ["P01", "P02", "P03"]
    assert [g.number for g in games] == list(range(1, len(games) + 1))
    assert len({g.game_id for g in games}) == len(games) and all(g.pulls for g in games)
    assert repr(games[0]) == "HeldGame(P01)" and str(games[0].game_id) not in repr(games[0])
    assert {g.split_set for g in games} <= {"development", "held_out", "excluded", "unassigned"}
    assert all(g.counts_as == "development" for g in held)


def test_a_game_the_register_excludes_gets_no_engine(packs, params):
    excluded = [g for g in discover() if g.split_set == "excluded"]
    if not excluded:
        pytest.skip("the register excludes no game")
    with pytest.raises(GateFailed):
        load_game(excluded[0], packs, params)


def test_engine_invariants_on_held_games(sample):
    for g, e in sample:
        periods = max(r["period"] for r in e.rows)
        assert sum(w.length_s for w in e.windows) == 2400 + 300 * (periods - 2), g.code
        assert len(e.windows) == len(e.stops) - 1, g.code
        home = {p for p, s in e.player_side.items() if s == "home"}
        for side in ("home", "away"):
            for lu in e.lineup[side]:
                if lu.status == CERTAIN:
                    assert len(set(lu.players)) == 5 and not lu.candidates, g.code
                    assert (set(lu.players) <= home) == (side == "home"), g.code
                else:
                    assert lu.reasons, g.code
        t = e.tally()
        end = e.state(e.end_elapsed_s).values
        assert (t["teams"]["home"]["points"], t["teams"]["away"]["points"]) == (end["score_home"], end["score_away"]), g.code
        assert (end["score_home"], end["score_away"]) == (e.fold.game["home_score"], e.fold.game["away_score"]), g.code
        for a in e.all_anchors:
            assert a.player in {str(p["id"]) for p in e.rows[a.row]["participants"]}, g.code


def test_score_at_every_clock_reading_is_the_running_score_of_the_rows(sample):
    for g, e in sample:
        best = {}
        for i, r in enumerate(e.rows):
            k = (r["period"], r["clock_s"])
            theirs = (int(r["home_score"] or 0), int(r["away_score"] or 0))
            st = e.state(event=i).values
            best[k] = (max(best.get(k, ((0, 0),))[0], theirs, key=sum), (st["score_home"], st["score_away"]))
        assert all(a == b for a, b in best.values()), g.code


def test_real_rows_shuffled_inside_a_second_give_the_same_engine(sample, packs, params):
    from msu_alpha.reason import GameEngine
    for g, e in sample[:3]:
        plays = g.load_plays()
        base = signature(e)
        again = signature(GameEngine(g.record, shuffled(plays, 7), packs, params))
        for part in base:
            assert again[part] == base[part], f"{g.code}: {part} depends on the row order inside a clock reading"


def test_state_equals_the_reference_fold(sample):
    """The oracle of the build freeze (tools/state/k09_fold.py through tools/specgen/platform/fold_all.py), fed
    the rows in the canonical order of the production adapter, ends in the same countable state."""
    sys.path.insert(0, str(ROOT / "tools" / "specgen" / "platform"))
    try:
        import fold_all as F
    except Exception as x:                                     # the oracle is evidence code: it may be removed
        pytest.skip(f"reference fold not importable: {type(x).__name__}")
    from msu_alpha.state.adapter import order_rows
    fields = ("score_home", "score_away", "team_fouls_home", "team_fouls_away", "timeouts_left_home",
              "timeouts_left_away", "possession_seq", "chance_seq", "arrow", "period")
    for g, e in sample[:5]:
        plays, _ = order_rows(g.load_plays())
        ref = F.fold_game(F.neutral_game(g.record), plays)
        assert len(ref.transitions) == len(e.fold.transitions), g.code
        last = ref.snapshots[-1]
        mine = e.fold.snapshots[-1]
        swap = {"home": "home", "away": "away"}
        for f in fields:
            assert str(mine.get(f)) == str(last.get(f) if f != "arrow" else swap.get(last.get(f), last.get(f))), (g.code, f)
        for dim, val in last.items():
            if dim.startswith("player_fouls:"):
                assert mine.get(dim) == val, g.code


def test_minutes_against_the_box_on_development_games(held, packs, params):
    boxed = [g for g in held if any(b.get("players") for b in g.player_box)]
    if not boxed:
        pytest.skip("no player box held")
    n = within = starters_checked = 0
    for g in boxed[:: max(1, len(boxed) // 12)]:
        try:
            e = load_game(g, packs, params)
        except GateFailed:
            continue
        for b in g.player_box:
            if not b.get("players"):
                continue
            side = e.side_of(b["teamId"])
            if not all(lu.certain for lu in e.lineup[side]):
                continue
            sec = e.seconds_on_court(side)
            for pl in b["players"]:
                n += 1
                within += abs(sec.get(str(pl["athleteId"]), (0, 0))[0] / 60 - (pl["minutes"] or 0)) < 1.0
            want = {str(pl["athleteId"]) for pl in b["players"] if pl.get("starter")}
            if len(want) == 5:
                assert set(e.lineup[side][0].players) == want, g.code
                starters_checked += 1
    assert n > 80 and starters_checked > 5
    assert within / n >= 0.95, f"{within} of {n} player-games within the box's rounding"
