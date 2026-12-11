"""The split by game (rule E-SPLIT-1, src/msu_alpha/lake/split.py). Made-up games only, except the last test,
which reads the private register and is skipped when it is absent."""
import copy
import json
from collections import Counter
from pathlib import Path

import pytest

from msu_alpha.lake import split as S

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "results" / "product" / "split.json"


def game(i, season="2025-26", site="home", status="ok_with_gaps", gold=False):
    return {"source": "toy", "game_id": 1000 + i, "code": f"T{i:02d}", "season": season, "site": site,
            "pbp_status": status, "gold_registered": gold}


def pool():
    out = [game(i, site="home") for i in range(17)]
    out += [game(i, site="away") for i in range(17, 27)]
    out += [game(i, site="neutral") for i in range(27, 34)]
    out += [game(i, season="2026-27", site="home") for i in range(34, 36)]
    return out


def draw(games=None, seed=7, salt="s", batch="2026-01-01"):
    return S.assign(S.new_register(seed, salt), games if games is not None else pool(), batch)


def sets(reg):
    return {S.game_key(r): r["set"] for r in reg["games"]}


def test_quota_is_round_half_up_of_a_third():
    assert [S.quota(k) for k in range(1, 11)] == [0, 1, 1, 1, 2, 2, 2, 3, 3, 3]
    assert S.quota(17) == 6 and S.quota(36) == 12


def test_every_stratum_holds_its_quota_and_about_a_third_overall():
    reg = draw()
    for s in S.summary(reg)["strata"].values():
        assert s["n_held_out"] == S.quota(s["n_games"])
        assert s["n_development"] + s["n_held_out"] == s["n_games"]
    assert S.summary(reg)["n_held_out"] == 6 + 3 + 2 + 1
    assert S.summary(reg)["n_development"] == 36 - 12


def test_same_input_same_register_and_order_of_input_does_not_matter():
    a, b = draw(), draw(list(reversed(pool())))
    assert S.dumps(a) == S.dumps(b)
    assert S.sha256(a) == S.sha256(b)


def test_seed_and_salt_change_the_draw():
    base = sets(draw())
    assert sets(draw(seed=8)) != base
    assert sets(draw(salt="t")) != base


def test_a_broken_game_is_in_neither_set():
    games = pool() + [game(90, site="neutral", status="broken_attribution"), game(91, status="missing_record")]
    reg = draw(games)
    assert S.set_of(reg, "toy", 1090) == "excluded" and S.set_of(reg, "toy", 1091) == "excluded"
    assert sets(reg) == {**sets(draw()), ("toy", "1090"): "excluded", ("toy", "1091"): "excluded"}
    assert S.summary(reg)["excluded_by_gate_status"] == {"broken_attribution": 1, "missing_record": 1}


def test_gold_registered_games_are_always_held_out_and_count_towards_the_quota():
    games = pool()
    for i in (27, 28, 29):                       # three of the seven neutral games: more than the quota of two
        games[i]["gold_registered"] = True
    games[0]["gold_registered"] = True
    reg = draw(games)
    assert all(r["set"] == "held_out" for r in reg["games"] if r["gold_registered"])
    strata = S.summary(reg)["strata"]
    assert strata["2025-26|neutral"]["n_held_out"] == 3          # forced above the quota, nothing more is drawn
    assert strata["2025-26|home"]["n_held_out"] == S.quota(17)   # the registered game is one of the six
    assert S.summary(reg)["n_gold_registered_not_held_out"] == 0


def test_new_games_never_move_an_old_assignment():
    reg = draw()
    before = copy.deepcopy(reg["games"])
    later = [game(i, site="home") for i in range(40, 52)] + [game(60, season="2027-28", site="other")]
    S.assign(reg, later + pool()[:5], "2026-02-01")              # five old games offered again: skipped
    after = {S.game_key(r): r for r in reg["games"]}
    assert all(after[S.game_key(r)] == r for r in before)
    assert len(reg["games"]) == 36 + 13
    home = S.summary(reg)["strata"]["2025-26|home"]
    assert home["n_games"] == 29 and home["n_held_out"] == S.quota(29)
    assert S.set_of(reg, "toy", 1060) == "development"           # the first game of a new stratum
    assert [r["batch"] for r in reg["games"]] == sorted(r["batch"] for r in reg["games"])


def test_one_game_at_a_time_gives_the_quota_too():
    reg = S.new_register(7, "s")
    for i in range(30):
        S.assign(reg, [game(i)], f"2026-01-{i + 1:02d}")
    assert S.summary(reg)["n_held_out"] == S.quota(30)
    assert [r["position"] for r in reg["games"]] == list(range(1, 31))


def test_an_excluded_game_enters_when_a_later_version_passes_the_gate():
    reg = draw(pool() + [game(90, status="broken_score")])
    frozen = {k: v for k, v in sets(reg).items() if v != "excluded"}
    S.assign(reg, [game(90, status="broken_score")], "2026-03-01")
    assert S.set_of(reg, "toy", 1090) == "excluded"
    S.assign(reg, [game(90, status="ok")], "2026-03-02")
    assert S.set_of(reg, "toy", 1090) in ("development", "held_out")
    assert {k: v for k, v in sets(reg).items() if k != ("toy", "1090")} == frozen
    S.assign(reg, [game(90, status="broken_score")], "2026-03-03")      # a later failure does not take it out again
    assert S.set_of(reg, "toy", 1090) in ("development", "held_out")


def test_the_rule_reads_no_result():
    a = pool()
    b = [dict(g, home_score=99, away_score=1, winner="home") for g in pool()]
    assert sets(draw(a)) == sets(draw(b))
    assert all("score" not in k for r in draw(b)["games"] for k in r)


def test_bad_rows_are_refused():
    with pytest.raises(S.SplitError):
        draw([game(1, site="elsewhere")])
    with pytest.raises(S.SplitError):
        draw([game(1), game(1)])
    with pytest.raises(S.SplitError):
        draw([{"source": "toy", "game_id": 1}])
    with pytest.raises(S.SplitError):
        S.new_register(7, "")
    with pytest.raises(S.SplitError):
        S.assign({"rule": "other", "seed": 1, "salt": "s", "share": [1, 3], "games": []}, [], "b")


def test_summary_is_public_safe():
    reg = draw(pool() + [game(90, status="broken_score")])
    text = json.dumps(S.summary(reg))
    assert reg["salt"] not in json.loads(text).values()
    for r in reg["games"]:
        assert str(r["game_id"]) not in text and r["code"] not in text and r["rank"] not in text
    assert S.summary(reg)["register_sha256"] == S.sha256(reg)
    assert S.summary(reg)["seasons"]["2025-26"]["held_out_share"] >= 0.20        # decision D19


def test_load_and_read_back(tmp_path):
    reg = draw()
    p = S.register_path(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_bytes(S.dumps(reg))
    back = S.load(p)
    assert S.dumps(back) == S.dumps(reg)
    assert Counter(sets(back).values()) == Counter(development=24, held_out=12)
    assert len(S.games_of(back, "held_out")) == 12 and S.set_of(back, "toy", 999999) is None
    with pytest.raises(S.SplitError):
        S.games_of(back, "test")


@pytest.mark.skipif(not (S.register_path().exists() and PUBLIC.exists()), reason="private register not on this machine")
def test_private_register_equals_the_public_record():
    reg, pub = S.load(), json.loads(PUBLIC.read_text())
    assert S.sha256(reg) == pub["register_sha256"]
    assert S.register_path().read_bytes() == S.dumps(reg)
    assert {k: pub[k] for k in S.summary(reg)} == S.summary(reg)
    assert pub["n_gold_registered_not_held_out"] == 0
    assert all(y["held_out_share"] >= 0.20 for y in pub["seasons"].values())
    for s in pub["strata"].values():
        assert S.quota(s["n_games"]) <= s["n_held_out"] <= S.quota(s["n_games"]) + s["n_gold_registered"]
