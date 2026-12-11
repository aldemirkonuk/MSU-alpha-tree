"""Gold-v1 sampler: determinism, strata arithmetic and the game draw on synthetic pools; a smoke test on the real pool."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "gold"))

import gllib  # noqa: E402
import sampler  # noqa: E402

CORE = gllib.load_core()
SETS = gllib.load_sets()
SEED = CORE["game_pool"]["selection_rule"]["seed"]["value"]
RESULT = ROOT / "results" / "gold_test" / "sampler.json"


@pytest.fixture(scope="module")
def synthetic():
    pool, detail = sampler.synthetic_pool()
    return pool, sampler.build(pool, detail, CORE, SETS)


# ------------------------------------------------------------------------------------------------------- primitives
def test_u_is_stable_and_uniform_enough():
    assert sampler.u(1, "a", 2) == sampler.u(1, "a", 2)
    assert sampler.u(1, "a", 2) != sampler.u(2, "a", 2)
    xs = [sampler.u(7, "x", i) for i in range(4000)]
    assert all(0 <= x < 1 for x in xs)
    assert abs(sum(xs) / len(xs) - 0.5) < 0.02


@pytest.mark.parametrize("total,shares", [(202, {"a": 0.35, "b": 0.2, "c": 0.2, "d": 0.15, "e": 0.1}),
                                          (7, {"a": 1, "b": 1, "c": 1}), (0, {"a": 0.5, "b": 0.5}),
                                          (2416, {f"g{i}": 1.0 for i in range(12)})])
def test_allocate_sums_to_the_total_and_stays_within_one_of_the_share(total, shares):
    out = sampler.allocate(total, shares)
    assert sum(out.values()) == total
    s = sum(shares.values())
    assert all(abs(out[k] - total * shares[k] / s) < 1 for k in shares)


def test_cross_allocates_over_the_product_of_the_strata():
    out = sampler.cross(48, {"msu": 0.5, "opponent": 0.5}, {"live": 0.7, "trans": 0.1, "dead_ball_restart": 0.2})
    assert sum(out.values()) == 48 and len(out) == 6
    assert out[("msu", "live")] in (16, 17) and out[("opponent", "trans")] in (2, 3)


def _items(n, strata=("a", "b")):
    return [{"id": f"i{i:03d}", "s": strata[i % len(strata)], "c": i // 3, "t": i} for i in range(n)]


def test_draw_fills_each_stratum_and_stores_the_inclusion_probability():
    got, rep = sampler.draw(_items(100), 5, "x", {"a": 10, "b": 5}, stratum=lambda it: it["s"])
    assert rep == {"a": {"target": 10, "available": 50, "filled": 10}, "b": {"target": 5, "available": 50, "filled": 5}}
    assert {g["inclusion_probability"] for g in got if g["stratum"] == "a"} == {0.2}
    assert all(g["inclusion_probability"] > 0 for g in got)
    assert [g["rank"] for g in got] == list(range(1, 16))


def test_draw_lists_a_short_stratum_with_the_count_found():
    got, rep = sampler.draw(_items(10), 5, "x", {"a": 8, "b": 2}, stratum=lambda it: it["s"])
    assert rep["a"] == {"target": 8, "available": 5, "filled": 5}
    assert len(got) == 7


def test_draw_takes_one_item_per_cluster_and_keeps_the_gap():
    got, _ = sampler.draw(_items(90), 5, "x", {"all": 30}, cluster=lambda it: it["c"])
    assert len({g["c"] for g in got}) == len(got) == 30
    got, _ = sampler.draw(_items(90), 5, "x", {"all": 12}, gap=(lambda it: "g", lambda it: it["t"], 5))
    ts = sorted(g["t"] for g in got)
    assert all(b - a >= 5 for a, b in zip(ts, ts[1:]))


def test_a_larger_draw_of_the_same_scope_holds_the_smaller_one():
    small, _ = sampler.draw(_items(200), 5, "possessions|g", {"a": 6, "b": 6}, stratum=lambda it: it["s"])
    big, _ = sampler.draw(_items(200), 5, "possessions|g", {"a": 11, "b": 12}, stratum=lambda it: it["s"])
    assert {g["id"] for g in small} <= {g["id"] for g in big}


def test_an_item_keeps_its_place_when_the_pool_grows():
    a = [it["id"] for it in sampler.seeded_order(_items(50), 9, "s")]
    b = [it["id"] for it in sampler.seeded_order(_items(80), 9, "s") if it["id"] in set(a)]
    assert a == b


def test_draw_games_hands_a_short_stratum_to_the_games_that_hold_it():
    pools = {"g1": [dict(it, game="g1") for it in _items(40, ("a",))],
             "g2": [dict(it, game="g2") for it in _items(40, ("a", "b"))]}
    want = {"g1": {"a": 5, "b": 5}, "g2": {"a": 5, "b": 5}}
    got, rep, per = sampler.draw_games(pools, 3, "t", want, stratum=lambda it: it["s"])
    assert rep["b"]["filled"] == 10 and per == {"g1": 5, "g2": 15}


def test_first_puts_existing_labels_in_front():
    keep = {"i007", "i041"}
    got, _ = sampler.draw(_items(60), 5, "x", {"all": 4}, first=lambda it: it["id"] in keep)
    assert keep <= {g["id"] for g in got[:2]}


# ------------------------------------------------------------------------------------------------------- clock structure
def test_clock_structure_reads_runs_stops_starts_and_hidden_stretches():
    S = [[t, 1, 1200 - t, t, 0] for t in range(0, 20)]                 # runs for 20 s
    S += [[t, 1, 1200 - 19, 19, 0] for t in range(20, 26)]            # stands for 6 s
    S += [[t, 1, 1200 - 19 - (t - 25), 19 + (t - 25), 0] for t in range(26, 40)]   # runs again
    S += [[t, 1, 1200 - 19 - (t - 25), 19 + (t - 25), 0] for t in range(46, 60)]   # bug hidden 40..45, clock ran
    cs = sampler.clock_structure(S)
    sit = {s["t"]: s["situation"] for s in cs["seconds"]}
    assert sit[5] == "running_whole_seconds" and sit[22] == "stopped"
    assert sit[19] == "start_stop_window" and sit[25] == "start_stop_window"
    assert sit[46] == "after_bug_return" and sit[48] == "after_bug_return" and sit[50] == "running_whole_seconds"
    assert [s["t"] for s in cs["stops"]] == [19] and [s["t"] for s in cs["starts"]] == [25]
    assert cs["hidden"] == [{"t0": 39, "t1": 46, "length": 6, "period": 1, "pinned": "ran", "dG": 7}]
    assert [h["t"] for h in cs["ran_hidden"]] == [40, 41, 42, 43, 44, 45]
    assert sampler.locate(cs, 30.0) == (36, True)


def test_last_minute_and_time_blocks():
    S = [[t, 2, 70 - t, 2400 - 70 + t, 0] for t in range(0, 40)]
    cs = sampler.clock_structure(S)
    sit = {s["t"]: s["situation"] for s in cs["seconds"]}
    assert sit[5] == "running_whole_seconds" and sit[20] == "last_minute_tenths"
    assert sampler.time_block(0) == "first_half_early" and sampler.time_block(1199) == "first_half_late"
    assert sampler.time_block(1200) == "second_half_early" and sampler.time_block(2100) == "last_five_minutes"
    assert sampler.gtime(1, 1200) == 0 and sampler.gtime(2, 0) == 2400 and sampler.gtime(3, 300) == 2400


# ------------------------------------------------------------------------------------------------------- the game draw
def test_game_draw_follows_the_selection_rule(synthetic):
    pool, res = synthetic
    sel = res["selection"]
    by = {g["key"]: g for g in pool}
    roles = sel["roles"]
    assert [len(roles[r]) for r in ("core", "hold", "extra", "light", "source_tier")] == \
        [CORE["game_pool"]["roles"][r]["games"] for r in ("core", "hold", "extra", "light", "source_tier")]
    core = [by[k] for k in roles["core"]]
    assert sorted(g["site"] for g in core) == ["away", "home", "neutral"]
    assert len({g["venue"] for g in core}) == 3 and len({sampler.layout_of(g["network"]) for g in core}) == 3
    assert all(g["clock_availability"] >= sampler.LOW_AVAILABILITY and g["group"] == "b1g_plus_2025_26" for g in core)
    assert by[roles["extra"][0]]["screen_tags"] > 0, "G05 is the game that carries the screen tags"
    assert by[roles["extra"][1]]["group"] == "b1g_plus_2026_27"
    assert {by[k]["group"] for k in roles["hold"] + roles["source_tier"]} == {"tournament_replays_2025_26"}
    low = [k for k in roles["light"] if by[k]["clock_availability"] < sampler.LOW_AVAILABILITY]
    assert len(low) == 2
    keys = [k for ks in roles.values() for k in ks]
    # every recording has one role: 17 coded gold games, the interim games that hold gold v0, and every other
    # recording is a development game
    assert len(set(keys)) == len(keys) == len(pool)
    gold = [k for r in ("core", "hold", "extra", "light", "source_tier") for k in roles[r]]
    assert len(gold) == 17 and sel["coded"] == sel["held_out"][:17] and set(sel["coded"]) == set(gold)
    assert set(sel["held_out"]) == set(gold) | set(roles["interim"]) and len(sel["held_out"]) == 17 + len(roles["interim"])
    assert set(roles["development"]) == {g["key"] for g in pool} - set(sel["held_out"]) and sel["single_item"] == []
    codes = sel["codes"]
    assert sorted(codes.values()) == [f"G{i:02d}" for i in range(1, len(pool) + 1)]
    assert sorted(codes[k] for k in gold) == [f"G{i:02d}" for i in range(1, 18)]
    assert [codes[k] for k in roles["core"]] == ["G01", "G02", "G03"] and codes[roles["source_tier"][0]] == "G17"
    assert all(v["share"] >= 0.20 for v in sel["checks"]["d19_register"].values() if v["registered"])
    assert sel["checks"]["home_games_among_the_five_tactics_games"] >= 3


def test_gold_v0_games_are_held_out_and_never_development(synthetic):
    """Finding C1-01 of the independent check: gold v0 is frozen gold, so a recording that holds one of its items is
    in the register and is no development game. The first split of 4 Dec looked at the gold-v1 manifests only."""
    pool, res = synthetic
    sel = res["selection"]
    roles, codes = sel["roles"], sel["codes"]
    v0 = {g["key"] for g in pool if g.get("gold_v0_items")}
    assert v0 and set(sel["gold_v0"]) == v0
    assert v0 <= set(sel["held_out"]) and not v0 & set(roles["development"])
    coded = set(sel["coded"])
    assert v0 & coded and set(roles["interim"]) == v0 - coded, "some gold v0 games have a gold-v1 role; the others are interim"
    assert roles["interim"], "the synthetic pool must hold an interim game, or this test checks nothing"
    n = len(roles["interim"])
    assert sorted(codes[k] for k in roles["interim"]) == [f"G{i:02d}" for i in range(18, 18 + n)]
    assert sorted(codes[k] for k in roles["development"])[0] == f"G{18 + n:02d}"
    c = sel["checks"]
    assert c["gold_v0_games_in_the_development_pool"] == 0 and c["recordings_held_out"] == 17 + n == len(sel["held_out"])
    assert c["gold_v0_games"] == len(v0) == c["interim_games"] + c["gold_v0_games_with_a_gold_v1_role"]
    # nothing of gold-v1 is drawn on an interim game: it is held out for what it already holds
    used = {it["game"] for parts in res["manifests"].values() for items in parts.values() for it in items if it.get("game")}
    assert used <= coded
    assert res["measured"]["split by game"]["development_games_that_hold_a_gold_v0_item"] == 0
    # the flag is what moves the games: without it the same seed files them as development games, as the first split did
    bare = sampler.select_games([dict(g, gold_v0_items=0) for g in pool], res["seed"])
    assert bare["roles"]["interim"] == [] and set(roles["interim"]) <= set(bare["roles"]["development"])
    assert all(bare["roles"][r] == roles[r] for r in ("core", "hold", "extra", "light", "source_tier"))
    # the development pool keeps the holdout rule: home, away and neutral, three venues
    by = {g["key"]: g for g in pool}
    hold = sel["development_holdout"]
    assert len(hold) == CORE["game_pool"]["roles"]["development"]["holdout"]
    assert {by[k]["site"] for k in hold} == {"home", "away", "neutral"} and len({by[k]["venue"] for k in hold}) >= 3


def test_leak_check_names_an_interim_game_as_held_out(synthetic):
    _, res = synthetic
    sel = res["selection"]
    reg = {k: sel[k] for k in ("codes", "roles", "held_out", "gold_v0", "development_holdout")}
    interim, train = sel["roles"]["interim"][0], sel["development_training"][0]
    out = sampler.leak_check(f"clips of {interim} and {train}", reg)
    assert out["leak"] and out["held_out"] == [{"code": sel["codes"][interim], "role": "interim"}]
    assert out["development_training"] == [sel["codes"][train]]
    # a register that files a gold v0 game under development (the first split of 4 Dec) still reports the leak
    old = dict(reg, roles=dict(sel["roles"], interim=[], development=sel["roles"]["development"] + sel["roles"]["interim"]),
               held_out=sel["coded"])
    out = sampler.leak_check(f"clip of {interim}", old)
    assert out["leak"] and out["held_out"][0]["code"] == sel["codes"][interim] and not out["development_training"]
    out = sampler.leak_check(f"clip of {train}", old)
    assert not out["leak"] and out["development_training"] == [sel["codes"][train]]


def test_the_gold_v0_game_list_is_read_as_counts_per_game(tmp_path):
    f = tmp_path / "v0.csv"
    f.write_text("id,game,period,kind\na#001,gameA,1,live_steal\na#002,gameA,2,dead\nb#001,gameB,1,dead\nx,,1,dead\n")
    assert sampler.load_gold_v0_games(f) == {"gameA": 2, "gameB": 1}
    assert sampler.load_gold_v0_games(tmp_path / "missing.csv") == {}


def test_game_draw_changes_with_the_seed_and_not_with_the_row_order():
    pool, _ = sampler.synthetic_pool()
    a = sampler.select_games(pool, 1)["roles"]
    assert sampler.select_games(list(reversed(pool)), 1)["roles"] == a
    assert any(sampler.select_games(pool, s)["roles"]["core"] != a["core"] for s in range(2, 8))


def test_game_draw_drops_conditions_in_the_stated_order():
    pool, _ = sampler.synthetic_pool()
    for g in pool:
        g["network"] = "BTN"            # one layout only: the network condition cannot hold
    sel = sampler.select_games(pool, 3)
    assert sel["checks"]["conditions_dropped"][-1] == "network"
    assert sel["checks"]["conditions_dropped"][0] == "season_third" or sel["checks"]["conditions_dropped"] == ["network"]
    with pytest.raises(ValueError):
        sampler.select_games([g for g in pool if g["site"] != "neutral" or g["group"] != "b1g_plus_2025_26"], 3)


# ------------------------------------------------------------------------------------------------------- the build
def test_same_seed_gives_the_same_hash_on_the_synthetic_pool(synthetic):
    pool, res = synthetic
    pool2, detail2 = sampler.synthetic_pool()
    again = sampler.build(pool2, detail2, CORE, SETS)
    h1 = sampler.public_summary(res, pool)["reproducibility_hash"]
    assert h1 == sampler.public_summary(again, pool2)["reproducibility_hash"]
    other = sampler.build(pool2, detail2, CORE, SETS, seed=SEED + 1)
    assert sampler.public_summary(other, pool2)["reproducibility_hash"] != h1


def test_the_published_synthetic_hash_is_reproduced(synthetic):
    if not RESULT.exists():
        pytest.skip("results/gold_test/sampler.json is not written yet")
    pool, res = synthetic
    want = json.loads(RESULT.read_text())["synthetic_reproducibility_hash"]
    assert sampler.public_summary(res, pool)["reproducibility_hash"] == want, \
        "the sampler or a record changed: run tools/specgen/gold/sampler.py --build again"


def test_every_drawn_part_is_filled_or_listed_short(synthetic):
    _, res = synthetic
    rows = res["report"]
    assert {r["status"] for r in rows} <= {"drawn", "census", "derived", sampler.AFTER_P1, "drawn_over_the_recording",
                                           "waits_for_the_recording"}
    for r in rows:
        if r["status"] == "drawn":
            assert r["filled"] + r["short"] >= r["target"] and r["filled"] <= max(r["target"], r["filled"])
        for name, s in (r.get("strata") or {}).items():
            assert s["filled"] <= max(s["target"], s["filled"])
            if "available" in s:
                assert s["filled"] <= s["available"] or r["part"] == "visible_instants", (r["set"], r["part"], name)
    assert sum(r["status"] == sampler.AFTER_P1 for r in rows) == 4
    assert all(r.get("note") for r in rows if r["status"] in (sampler.AFTER_P1, "derived"))


def test_manifest_items_carry_a_probability_and_a_code(synthetic):
    _, res = synthetic
    codes = set(res["selection"]["codes"].values())
    n = 0
    for sid, parts in res["manifests"].items():
        for name, items in parts.items():
            for it in items:
                n += 1
                assert it["code"] in codes
                if it.get("inclusion_probability") is not None:
                    assert 0 < it["inclusion_probability"] <= 1, (sid, name)
    assert n > 5000


def test_the_shared_possession_order_nests_the_shared_passes(synthetic):
    _, res = synthetic
    m = res["manifests"]
    chain = {i["id"] for i in m["GS-TAC-04"]["chain_pass_chances"]}
    starts = {i["id"] for i in m["GS-TAC-11"]["chance_starts"]}
    scan = {i["id"] for i in m["GS-TAC-04"]["drive_scan_chances"]}
    assert chain <= starts <= scan
    calls = {(i["game"], i["id"]) for i in m["GS-STA-06"]["calls"]}
    assert {(i["game"], i["id"]) for i in m["GS-STA-05"]["call_latency"]} <= calls


def test_gold_frames_are_one_list_five_seconds_apart(synthetic):
    _, res = synthetic
    frames = res["manifests"]["gold_frames"]["list"]
    assert len(frames) == SETS["person_boxes"]["n"]["clusters"]
    assert [f["list_rank"] for f in frames] == list(range(1, len(frames) + 1))
    by_game = {}
    for f in frames:
        if f["block"] != "restart_set_up":
            by_game.setdefault(f["game"], []).append(f["t"])
    for ts in by_game.values():
        ts.sort()
        assert all(b - a >= 5 for a, b in zip(ts, ts[1:]))
    # blocks in proportion to game time: the last five minutes are one eighth of the running stills
    share = sum(f["block"] == "last_five_minutes" for f in frames) / sum(f["block"] != "restart_set_up" for f in frames)
    assert abs(share - 0.125) < 0.01


def test_public_summary_holds_no_key_and_no_video_time(synthetic):
    pool, res = synthetic
    text = json.dumps(sampler.public_summary(res, pool))
    assert not any(g["key"] in text.replace('"S', ' "S') and f'"{g["key"]}"' in text for g in pool)
    assert '"t"' not in text and "start_v" not in text


# ------------------------------------------------------------------------------------------------------- real pool (private)
needs_pool = pytest.mark.skipif(not sampler.private_data_present(), reason="the private game pool is not on this machine")


@needs_pool
def test_real_pool_smoke():
    pool, detail = sampler.load_private_pool()
    assert len(pool) == CORE["game_pool"]["pool"]["recordings"]["value"]
    res = sampler.build(pool, detail, CORE, SETS)
    summary = sampler.public_summary(res, pool)
    roles = CORE["game_pool"]["roles"]
    # since pack 0.1.2: two recordings added after the draw, one held out (frame_rate_tier) and one training game
    assert summary["games"]["counts"] == {"core": 3, "hold": 1, "extra": 3, "light": 9, "source_tier": 1, "interim": 7,
                                          "development": 13, "frame_rate_tier": 1} == {r: v["games"] for r, v in roles.items()}
    assert summary["games"]["held_out"] == 25 == CORE["game_pool"]["selection_rule"]["result"]["recordings_held_out"]["value"]
    assert summary["games"]["checks"]["games_held_out"] == 24 == CORE["game_pool"]["selection_rule"]["result"]["games_held_out"]["value"]
    assert summary["games"]["single_item_only"] == 0
    split = summary["measured_counts"]["split by game"]
    assert split["development_games_that_hold_a_manifest_item"] == 0 and split["development_games_that_hold_a_gold_v0_item"] == 0
    # the codes of the pack are the codes of the draw
    per_code = summary["games"]["per_code"]
    for r, v in roles.items():
        assert sorted(c for c, g in per_code.items() if g["role"] == r) == v["codes"], r
    sel = res["selection"]
    assert [sel["codes"][k] for k in sel["development_holdout"]] == roles["development"]["holdout_codes"]
    c = summary["games"]["checks"]
    assert (c["development_holdout"], c["development_training"]) == (roles["development"]["holdout"], roles["development"]["training"])
    assert c["development_holdout_venues_distinct"] >= 3 and set(c["development_holdout_sites"]) == {"home", "away", "neutral"}
    assert c["d19_register"]["2025-26"]["share"] == CORE["game_pool"]["selection_rule"]["result"]["d19_share_2025_26"]["value"]
    assert c["d19_register"]["2026-27"]["share"] == CORE["game_pool"]["selection_rule"]["result"]["d19_share_2026_27"]["value"]
    assert summary["games"]["checks"]["conditions_dropped"] == []
    if RESULT.exists():
        stored = json.loads(RESULT.read_text())
        assert stored["reproducibility_hash"] == summary["reproducibility_hash"], \
            "the pool, the sampler or a record changed since results/gold_test/sampler.json was written"
        assert stored["totals"] == summary["totals"]
    clock = next(r for r in summary["parts"] if r["set"] == "GS-STA-01" and r["part"] == "visible_instants")
    assert clock["filled"] == clock["target"]


@needs_pool
def test_real_pool_every_gold_v0_game_is_in_the_register():
    """Finding C1-01: every game of the private gold v0 file is held out, and none is a development game."""
    if not sampler.GOLD_V0_FILE.exists():
        pytest.skip("the private gold v0 file is not on this machine")
    v0 = sampler.load_gold_v0_games()
    interim = CORE["game_pool"]["roles"]["interim"]
    assert sum(v0.values()) == CORE["versioning"]["gold_v0"]["counts"]["items"]["value"]
    assert len(v0) == interim["gold_v0_games"]
    pool, _ = sampler.load_private_pool()
    assert {g["key"] for g in pool if g["gold_v0_items"]} == set(v0), "every game of the file is a recording of the pool"
    sel = sampler.select_games(pool, SEED, n_holdout=CORE["game_pool"]["roles"]["development"]["holdout"])
    assert set(v0) <= set(sel["held_out"]) and not set(v0) & set(sel["roles"]["development"])
    assert not set(v0) & set(sel["development_holdout"]) and not set(v0) & set(sel["development_training"])
    codes = sel["codes"]
    assert sorted(codes[k] for k in sel["roles"]["interim"]) == interim["codes"]
    assert sorted(codes[k] for k in v0 if k in sel["coded"]) == interim["gold_v0_games_with_a_gold_v1_role"]
    # the private register on this machine, if it was built, says the same, and the game-level check reports each one
    reg_file = sampler.MANIFEST_DIR / "games.json"
    if reg_file.exists():
        reg = json.loads(reg_file.read_text())
        assert set(v0) <= set(reg["held_out"]) and not set(v0) & set(reg["roles"]["development"])
        for k in v0:
            out = sampler.leak_check(f"a clip of {k}", reg)
            assert out["leak"] and out["held_out"][0]["code"] == codes[k]


@needs_pool
def test_results_hold_no_private_key_or_date():
    pool, _ = sampler.load_private_pool()
    for f in (ROOT / "results" / "gold_test").glob("*"):
        text = f.read_text()
        assert not re.search(r"\.(mp4|webm|mkv|mov)\b", text), f.name
        for g in pool:
            assert g["key"] not in text, f.name
            assert g["date"] not in text, f"{f.name} holds the date of a pool game"
