"""Games of one set as arrays (src/msu_alpha/predict/dataset.py). A game of another set is never read."""
from __future__ import annotations

import numpy as np
import pytest

from msu_alpha.lake import split
from msu_alpha.predict import dataset as D, features as F


def test_only_the_two_sets_can_be_asked_for(private):
    for bad in ("excluded", "all", "", "holdout"):
        with pytest.raises(D.SetError):
            D.games_of_set(bad, private.register)


def test_a_set_holds_exactly_the_games_the_register_lists(private):
    dev = D.games_of_set("development", private.register)
    ho = D.games_of_set("held_out", private.register)
    ids = lambda pairs: {str(g.source_game_id) for g, _ in pairs}          # noqa: E731
    assert ids(dev) == {k[1] for k in split.games_of(private.register, "development")}
    assert ids(ho) == {k[1] for k in split.games_of(private.register, "held_out")}
    assert not ids(dev) & ids(ho) and len(dev) == 30 and len(ho) == 15


def test_a_game_the_register_does_not_hold_is_in_no_set(private):
    reg = split.new_register(1, "s")
    rows = [{"source": "cbbd", "game_id": g.gid, "code": f"P{i:02d}", "season": "2025-26", "site": "other", "pbp_status": "ok",
             "gold_registered": False} for i, g in enumerate(private.made[:20], 1)]
    split.assign(reg, rows, "2026-12-04")
    got = D.games_of_set("development", reg) + D.games_of_set("held_out", reg)
    assert len(got) == 20                                        # the other 25 made-up games are not listed, so not read


def test_a_game_that_fails_the_gate_or_has_no_final_score_is_left_out_and_counted(private, tmp_path, monkeypatch):
    import json
    dev = D.games_of_set("development", private.register)
    victim = dev[0][0]
    rows = json.loads(open(victim.pulls[-1]).read())
    for r in rows:
        r["isHomeTeam"] = True if r["isHomeTeam"] is not None else None       # every row on one side: broken attribution
    open(victim.pulls[-1], "w").write(json.dumps(rows))
    gs, left = D.build("development", workers=1, register=private.register)
    assert gs.n_games == 29 and left == {"gate": 1} and victim.code not in gs.codes


def test_the_arrays_of_a_set(sets, world):
    dev, ho = sets
    assert dev.which == "development" and ho.which == "held_out"
    assert dev.n_games == 30 and ho.n_games == 15 and not set(dev.codes) & set(ho.codes)
    assert dev.rows.shape == (30 * 81, len(F.COLUMNS)) and list(np.bincount(dev.game)) == [81] * 30
    by_code = {f"P{i:02d}": g for i, g in enumerate(world.made, 1)}
    for k, code in enumerate(dev.codes):
        g = by_code[code]
        assert dev.y_home[k] == float(g.score["home"] > g.score["away"])
        assert dev.home_site[k] == (0.0 if g.neutral else 1.0) and dev.season[k] == 2026 and dev.n_periods[k] == 2
        assert dev.col("margin")[dev.game == k][-1] == g.score["home"] - g.score["away"]
    n_without = sum(1 for i in range(len(world.made)) if i % 9 == 8)
    assert np.isnan(dev.expected_margin).sum() + np.isnan(ho.expected_margin).sum() == n_without
    has = ~np.isnan(dev.expected_margin)
    assert np.all(~np.isnan(dev.p_moneyline[has])) and np.all(np.isnan(dev.p_moneyline[~has]))
    assert np.allclose(dev.spread_open[has], -dev.expected_margin[has] + 0.5)


def test_the_expected_margin_is_minus_the_closing_home_spread():
    rec = {"homePoints": 70, "awayPoints": 61, "neutralSite": False, "startDate": "2026-01-05T00:00:00.000Z", "season": 2026}
    f = D.game_facts(rec, {"spread": -4.5, "spread_open": -3.0, "p_moneyline": 0.66})
    assert f["expected_margin"] == 4.5 and f["y_home"] == 1.0 and f["home_site"] == 1.0 and f["p_moneyline"] == 0.66
    assert f["day"] == 739621 and f["spread_open"] == -3.0
    g = D.game_facts(dict(rec, homePoints=60, neutralSite=True), None)
    assert np.isnan(g["expected_margin"]) and g["y_home"] == 0.0 and g["home_site"] == 0.0 and np.isnan(g["p_moneyline"])


def test_take_renumbers_the_games(sets):
    dev, _ = sets
    sub = dev.take(np.arange(dev.n_games) % 3 == 0)
    assert sub.n_games == 10 and sub.codes == dev.codes[::3] and list(np.bincount(sub.game)) == [81] * 10
    assert np.array_equal(sub.rows[sub.game == 1], dev.rows[dev.game == 3], equal_nan=True)
    assert np.array_equal(sub.y_home, dev.y_home[::3])
    by_pos = dev.take([3, 0])
    assert by_pos.codes == [dev.codes[3], dev.codes[0]]


def test_the_cache_is_private_and_belongs_to_one_register_and_one_code_version(private, sets, monkeypatch):
    dev, _ = sets
    assert D.load("development") is None
    path = D.save(dev, {"gate": 2}, "sha-a")
    assert str(private.root) in str(path) and path.name == "grid_development.npz"
    got, left = D.load("development", "sha-a")
    assert left == {"gate": 2} and got.codes == dev.codes and np.array_equal(got.rows, dev.rows, equal_nan=True)
    assert np.array_equal(got.expected_margin, dev.expected_margin, equal_nan=True) and got.which == "development"
    assert D.load("development", "sha-b") is None                # another register: built again
    assert D.load("held_out", "sha-a") is None
    monkeypatch.setattr(D, "code_version", lambda repo=None: "cv-other")
    assert D.load("development", "sha-a") is None                # other code: built again


def test_the_cache_refuses_a_path_inside_the_repo(sets, monkeypatch):
    from msu_alpha.lake import held, paths
    dev, _ = sets
    monkeypatch.setenv(held.PRIVATE_ENV, str(paths.REPO / "results"))
    with pytest.raises(paths.PrivatePathError):
        D.save(dev, {}, "sha")
