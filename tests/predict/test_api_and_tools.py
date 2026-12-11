"""win_probability on a lake session, the model card, and the two tools end to end on made-up games."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np
import pytest

from msu_alpha import predict as P, state as S
from msu_alpha.predict import card as C, features as F, model as M, walkforward as W

ROOT = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------------------------------------- the card
def test_a_card_names_data_period_features_scores_and_failures(sets):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[3], note={"register_sha256": "abc"})
    c = C.model_card(m, walk_forward={"chosen": "x"}, development={"n_games": 1})
    assert c["model_version"] == m.version and c["family"] == "WP-1" and c["output"] == "M-SIT-055"
    assert c["status"] == "not accepted" and C.model_card(m, accepted=True)["status"] == "accepted"
    assert c["data"]["n_games"] == dev.n_games and c["data"]["set"] == "development" and c["data"]["register_sha256"] == "abc"
    assert c["period"]["first_game_day"] <= c["period"]["last_game_day"] and c["period"]["first_game_day"].startswith("2026-01")
    assert [f["name"] for f in c["features"]] == list(m.spec.features) and all(f["reads"] for f in c["features"])
    assert c["known_failures"] and c["held_out"] is None and c["walk_forward"] == {"chosen": "x"}
    json.dumps(c)


def test_every_feature_names_what_it_reads_and_the_ids_are_in_the_registry():
    from msu_alpha.metrics import registry
    ids = registry.load().by_id
    assert set(C.FEATURE_SOURCES) == set(M.FEATURES)
    named = {s for v in C.FEATURE_SOURCES.values() for s in v if s.startswith("M-")}
    named |= {C.OUTPUT_METRIC_ID} | set(C.SCORE_METRIC_IDS.values())
    assert all(s.split(" ")[0] in ids for s in named)


def test_a_version_resolves_to_its_card_or_is_refused(sets, tmp_path):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[0])
    C.save(m, C.model_card(m), tmp_path)
    again, card = C.load(m.version, tmp_path)
    assert again.version == m.version == card["model_version"] and np.allclose(again.coef, m.coef)
    with pytest.raises(LookupError):
        C.load("wp1-000000000000", tmp_path)


# ------------------------------------------------------------------------------ win_probability on a session
@pytest.fixture(scope="module")
def lake_session(world):
    import os
    from msu_alpha.lake import held, runner
    from msu_alpha.lake.catalog import Lake
    from msu_alpha.metrics import stages

    old = os.environ.get(held.PRIVATE_ENV)
    os.environ[held.PRIVATE_ENV] = str(world.root)
    try:
        inputs = runner.load_inputs()[:4]
    finally:
        if old is None:
            os.environ.pop(held.PRIVATE_ENV, None)
        else:
            os.environ[held.PRIVATE_ENV] = old
    lake = Lake(world.root / "lake_e4")
    stages.MetricRunner(lake).build(inputs)
    s = stages.open_session(lake)
    yield s
    s.close()


def test_the_rows_of_a_session_equal_the_model_on_the_fold(lake_session, world, sets, tmp_path, machine):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[4])
    C.save(m, C.model_card(m), tmp_path)
    g = world.made[0]
    rows = P.win_probability(lake_session, f"S{g.gid}", m.version, expected_margin=4.5, models_root=tmp_path)
    grid = F.grid_of_fold(S.fold_game(S.neutral_game(g.record()), g.rows, machine), machine)
    X = M.design(m.spec, *(F.column(grid, n) for n in ("margin", "seconds_left", "poss", "bonus", "timeouts")),
                 np.full(len(grid), 4.5), np.full(len(grid), 0.0 if g.neutral else 1.0))
    p, lo, hi = M.predict(m, X, F.column(grid, "terminal"), F.column(grid, "margin"))
    assert len(rows) == 81 and np.allclose([r["probability"] for r in rows], p)
    assert np.allclose([r["band_low"] for r in rows], lo) and np.allclose([r["band_high"] for r in rows], hi)
    assert [(r["period"], r["clock_s"]) for r in rows[:2]] == [(1, 1200.0), (1, 1170.0)]
    assert rows[-1]["terminal"] and rows[-1]["probability"] in (0.0, 0.5, 1.0)
    assert rows[-1]["probability"] == (1.0 if g.score["home"] > g.score["away"] else 0.0 if g.score["home"] < g.score["away"] else 0.5)


def test_every_row_carries_the_model_version_and_the_status_of_its_card(lake_session, world, sets, tmp_path):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[0])
    C.save(m, C.model_card(m), tmp_path)
    gid = f"S{world.made[1].gid}"
    rows = P.win_probability(lake_session, gid, m.version, expected_margin=None, models_root=tmp_path)
    assert {r["model_version"] for r in rows} == {m.version} and {r["status"] for r in rows} == {"not accepted"}
    assert {r["family"] for r in rows} == {"WP-1"} and {r["band_kind"] for r in rows} == {"parameter_95"}
    assert all(r["band_low"] <= r["probability"] <= r["band_high"] for r in rows)
    C.save(m, C.model_card(m, accepted=True), tmp_path)
    assert {r["status"] for r in P.win_probability(lake_session, gid, m.version, None, tmp_path)} == {"accepted"}


def test_an_unknown_version_or_game_is_refused(lake_session, world, sets, tmp_path):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[0])
    C.save(m, C.model_card(m), tmp_path)
    with pytest.raises(LookupError):
        P.win_probability(lake_session, f"S{world.made[0].gid}", "wp1-ffffffffffff", None, tmp_path)
    with pytest.raises(LookupError):
        P.win_probability(lake_session, "S999999", m.version, None, tmp_path)


def test_the_line_of_a_game_is_looked_up_in_the_held_lines_files(lake_session, private, sets, tmp_path):
    dev, _ = sets
    m = W.fit_set(dev, M.CANDIDATES[0])
    C.save(m, C.model_card(m), tmp_path)
    g = private.made[0]
    from msu_alpha.predict import market
    mu = market.spread_to_margin(market.closing_lines()[g.gid]["spread"])
    a = P.win_probability(lake_session, f"S{g.gid}", m.version, models_root=tmp_path)
    b = P.win_probability(lake_session, f"S{g.gid}", m.version, expected_margin=mu, models_root=tmp_path)
    assert [r["probability"] for r in a] == [r["probability"] for r in b]


# ------------------------------------------------------------------------------------------------ boundaries
def imports_of(path: Path) -> set:
    mods = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def test_the_predict_package_imports_no_tool_no_network_module_and_nothing_heavy():
    allowed = {"__future__", "numpy", "scipy", "json", "math", "hashlib", "dataclasses", "pathlib", "datetime", "collections",
               "multiprocessing", "pyarrow", "msu_alpha"}
    for f in sorted((ROOT / "src" / "msu_alpha" / "predict").glob("*.py")):
        tops = {m.split(".")[0] for m in imports_of(f)}
        assert tops <= allowed, (f.name, tops - allowed)
        text = f.read_text(encoding="utf-8")
        assert "sys.path" not in text and "sklearn" not in text
        for m in imports_of(f):
            assert not m.startswith("msu_alpha.markets") and not m.startswith("msu_alpha.vision")


def test_the_model_reads_no_identity_no_result_field_and_not_the_source_probability():
    text = (ROOT / "src" / "msu_alpha" / "predict" / "model.py").read_text(encoding="utf-8")
    for word in ("homeWinProbability", "source_wp", "team_id", "teamId", "athlete", "homePoints", "excitement", "Elo"):
        assert word not in text
    wf = (ROOT / "src" / "msu_alpha" / "predict" / "walkforward.py").read_text(encoding="utf-8")
    assert "source_wp" not in wf and "p_moneyline" not in wf


# ------------------------------------------------------------------------------------- the two tools, end to end
@pytest.fixture()
def tools(private, tmp_path, monkeypatch):
    import e4_lib as L
    import fit_wp
    import score_heldout
    monkeypatch.setattr(L, "PUBLIC", tmp_path / "E4.json")
    return L, fit_wp, score_heldout


def test_fit_then_freeze_then_one_logged_read(tools, private, capsys):
    L, fit_wp, score_heldout = tools
    with pytest.raises(SystemExit):
        score_heldout.main([])                                   # no freeze yet: nothing is read
    assert fit_wp.main(["--workers", "1"]) == 0
    frozen = json.loads(L.frozen_path().read_text())
    public = json.loads(L.PUBLIC.read_text())
    assert public["model"]["version"] == frozen["model_version"] and "held_out" not in public and "pass_marks" not in public
    assert public["sets"]["development"]["n_games"] == 30 and "held_out" not in public["sets"]
    assert public["walk_forward_development"]["chosen"] == public["model"]["spec"]
    assert len(public["walk_forward_development"]["candidates"]) == 9
    assert not L.read_ledger()                                   # the fit read no held-out game
    assert not (L.wp_dir() / "grid_held_out.npz").exists()
    model, card = __import__("msu_alpha.predict.card", fromlist=["load"]).load(frozen["model_version"])
    assert card["status"] == "not accepted" and card["held_out"] is None and card["walk_forward"]["chosen"] == model.spec.name

    assert score_heldout.main(["--rehearsal"]) == 0              # the scoring path on development games only
    assert not L.read_ledger() and not (L.wp_dir() / "grid_held_out.npz").exists()
    assert json.loads((L.scratch() / "rehearsal.json").read_text())["rehearsal"] is True
    assert "held_out" not in json.loads(L.PUBLIC.read_text())

    assert score_heldout.main(["--workers", "1"]) == 0           # the one read
    ledger = L.read_ledger()
    assert [ln["look"] for ln in ledger] == [1, 1] and ledger[0]["family"] == "WP-1" and ledger[1]["held_out_games"] == 15
    public = json.loads(L.PUBLIC.read_text())
    assert public["sets"]["held_out"]["n_games"] == 15 and public["held_out"]["primary"]["n_games"] == 15
    assert set(public["pass_marks"]) == {"PM-1", "PM-2", "PM-3", "all_met"}
    assert public["held_out_use"] == {"holdout_touched": True, "held_out_games_read": 15, "finished_reads_of_family_WP-1": 1,
                                      "reads": public["held_out_use"]["reads"]}
    assert set(public["held_out"]) >= {"primary", "forward_by_date", "forward_cut", "by_season"}
    _, card = __import__("msu_alpha.predict.card", fromlist=["load"]).load(frozen["model_version"])
    assert card["held_out"]["n_games"] == 15 and card["held_out_log"]["look"] == 1
    assert card["status"] == ("accepted" if public["pass_marks"]["all_met"] else "not accepted")

    with pytest.raises(SystemExit):
        score_heldout.main([])                                   # a second read is refused
    assert len(L.read_ledger()) == 2
    assert score_heldout.main(["--again", "test of the reason"]) == 0
    assert [ln["look"] for ln in L.read_ledger()] == [1, 1, 2, 2] and L.read_ledger()[-1]["reason"] == "test of the reason"
    assert json.loads(L.PUBLIC.read_text())["held_out_use"]["finished_reads_of_family_WP-1"] == 2


def test_a_change_after_the_freeze_stops_the_read_before_a_held_out_game_is_touched(tools, monkeypatch):
    L, fit_wp, score_heldout = tools
    fit_wp.main(["--workers", "1"])
    monkeypatch.setattr(L, "code_sha", lambda: "cv-changed")
    with pytest.raises(SystemExit):
        score_heldout.main([])
    assert not L.read_ledger() and not (L.wp_dir() / "grid_held_out.npz").exists()


def test_a_changed_register_stops_the_read(tools, private, monkeypatch):
    L, fit_wp, score_heldout = tools
    fit_wp.main(["--workers", "1"])
    from msu_alpha.lake import split
    monkeypatch.setattr(split, "sha256", lambda reg: "another-register")
    with pytest.raises(SystemExit):
        score_heldout.main([])
    assert not L.read_ledger()


def test_the_public_file_holds_no_id_no_name_and_no_code_list(tools, private):
    L, fit_wp, score_heldout = tools
    fit_wp.main(["--workers", "1"])
    score_heldout.main(["--workers", "1"])
    text = L.PUBLIC.read_text()
    for g in private.made:
        assert f"Home {g.team_id['home']}" not in text and f"S{g.gid}" not in text
    assert '"P01"' not in text and "codes" not in text and private.register["salt"] not in text
    with pytest.raises(SystemExit):
        L.write_public({"leak": f"S{private.made[0].gid}"})
    with pytest.raises(SystemExit):
        L.write_public({"leak": private.made[0].name["home"] + " wins"})


def test_the_check_of_the_public_file_tells_an_id_from_a_count():
    import e4_lib as L
    forbidden = {"213570", "401812345", "Made Up State", "Rice"}
    check = lambda body: L.private_strings_in(json.dumps(body), forbidden)                  # noqa: E731
    assert check({"n_rows": 213570, "ece": 0.213570}) == []          # a count that equals a 6-digit id is a count
    assert check({"game": "213570"}) == ["213570"]                   # the same digits as a string are an id
    assert check({"note": "see game 213570 for this"}) == ["213570"]
    assert check({"note": "1213570 rows"}) == []                     # part of a longer number is not the id
    assert check({"n": 401812345}) == ["401812345"] and check({"x": 0.401812345}) == []
    assert check({"note": "a Made Up State game"}) == ["Made Up State"]
    assert check({"note": "priced events, Rice pudding"}) == [] and check({"team": "Rice"}) == ["Rice"]


def test_publish_writes_the_public_part_again_without_reading_a_game(tools, private, monkeypatch):
    L, fit_wp, score_heldout = tools
    fit_wp.main(["--workers", "1"])
    score_heldout.main(["--workers", "1"])
    first = json.loads(L.PUBLIC.read_text())
    body = dict(first)
    for k in ("held_out", "pass_marks", "exit_test", "held_out_use", "stored_market_prices"):
        body.pop(k)
    body["sets"] = {"development": first["sets"]["development"]}
    L.PUBLIC.write_text(json.dumps(body))                            # as if the public write had been stopped
    from msu_alpha.predict import dataset as D
    monkeypatch.setattr(D, "build", lambda *a, **k: (_ for _ in ()).throw(AssertionError("a game was read")))
    n_ledger = len(L.read_ledger())
    assert score_heldout.main(["--publish"]) == 0
    again = json.loads(L.PUBLIC.read_text())
    assert len(L.read_ledger()) == n_ledger                          # no new read
    assert again["held_out"] == first["held_out"] and again["pass_marks"] == first["pass_marks"]
    assert again["sets"]["held_out"] == first["sets"]["held_out"] and "note" in again["held_out_use"]


def test_fit_twice_gives_the_same_model_and_keeps_the_freeze_and_the_held_out_part(tools):
    L, fit_wp, score_heldout = tools
    fit_wp.main(["--workers", "1"])
    a = json.loads(L.frozen_path().read_text())
    score_heldout.main(["--workers", "1"])
    public = json.loads(L.PUBLIC.read_text())
    fit_wp.main(["--workers", "1", "--rebuild"])
    assert json.loads(L.frozen_path().read_text()) == a          # the same model: the time of the freeze stays
    again = json.loads(L.PUBLIC.read_text())
    assert again["held_out"] == public["held_out"] and again["pass_marks"] == public["pass_marks"]
    from msu_alpha.predict import card as C
    _, card = C.load(a["model_version"])
    assert card["held_out"]["n_games"] == 15 and card["held_out_log"]["look"] == 1 and card["walk_forward"] is not None
    assert len(L.read_ledger()) == 2                             # fitting again read no held-out game
