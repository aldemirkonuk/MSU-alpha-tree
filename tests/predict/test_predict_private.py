"""Slice E4 on the real private data. Skipped when the private folder, the freeze or results/product/E4.json is absent.

Every acceptance number of results/product/E4.json has a test here.
  Development numbers are computed again from the private grid cache and compared (about a minute).
  Held-out numbers are NOT computed again: a test must not be one more read of the held-out games. They are held to
  the private report of the one logged read, to the ledger and to the model card; the pass marks are derived again
  from the stored evaluation.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "results" / "product" / "E4.json"
PRIVATE = Path(os.environ.get("MSU_ALPHA_PRIVATE") or "~/MSU-Alpha-3-private").expanduser()

pytestmark = pytest.mark.skipif(
    not (PRIVATE / "product" / "wp" / "frozen.json").exists() or not PUBLIC.exists()
    or not (PRIVATE / "product" / "holdout_games.json").exists(),
    reason="private data, the freeze of slice E4 or results/product/E4.json is absent")


def close(a, b, tol=2e-6) -> bool:
    """Equal after the rounding of the public file (6 decimals), through every dict and list."""
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(close(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(float(a) - float(b)) <= tol


@pytest.fixture(scope="module")
def public():
    return json.loads(PUBLIC.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def lib():
    import e4_lib as L
    return L


@pytest.fixture(scope="module")
def frozen(lib):
    return json.loads(lib.frozen_path().read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def register():
    from msu_alpha.lake import split
    return split.load()


@pytest.fixture(scope="module")
def dev(register):
    from msu_alpha.lake import split
    from msu_alpha.predict import dataset as D
    got = D.load("development", split.sha256(register))
    if got is None:
        pytest.skip("the development grid cache is absent or was made by other code: run tools/product/fit_wp.py")
    return got[0]


@pytest.fixture(scope="module")
def chosen(dev):
    from msu_alpha.predict import walkforward as W
    return W.choose(dev)


def test_the_public_file_belongs_to_the_register_the_freeze_and_the_code_of_today(public, frozen, register, lib):
    from msu_alpha.lake import split
    assert public["split"]["register_sha256"] == split.sha256(register) == frozen["register_sha256"]
    assert public["model"]["version"] == frozen["model_version"] == public["frozen"]["model_version"]
    assert frozen["code_sha"] == lib.code_sha() == public["frozen"]["code_sha"]
    s = split.summary(register)
    assert (public["split"]["n_development"], public["split"]["n_held_out"]) == (s["n_development"], s["n_held_out"])


def test_the_development_set_holds_development_games_only(dev, register, public):
    by_code = {r["code"]: r["set"] for r in register["games"]}
    assert {by_code[c] for c in dev.codes} == {"development"}
    assert dev.n_games == public["sets"]["development"]["n_games"] == public["model"]["fitted_on"]["n_games"]
    assert dev.n_games + sum(public["sets"]["development"]["games_left_out"].values()) == public["split"]["n_development"]
    assert len(dev.rows) == public["sets"]["development"]["n_rows"]
    assert int((~np.isnan(dev.expected_margin)).sum()) == public["sets"]["development"]["games_with_line"]


def test_the_walk_forward_choice_is_reproduced(chosen, public):
    wf = public["walk_forward_development"]
    assert chosen["chosen"] == wf["chosen"] == public["model"]["spec"] and chosen["n_blocks"] == wf["n_blocks"]
    assert close(chosen["table"], wf["candidates"])
    assert np.bincount(chosen["blocks"]).tolist() == wf["games_per_block"]
    best = min(r["brier"] for r in wf["candidates"])
    assert next(r for r in wf["candidates"] if r["spec"] == wf["chosen"])["brier"] - best <= 1e-5


def test_the_frozen_model_is_the_fit_of_the_chosen_spec_on_all_development_games(dev, public, frozen):
    from msu_alpha.predict import card as C, model as M, walkforward as W
    spec = next(s for s in M.CANDIDATES if s.name == public["model"]["spec"])
    m = W.fit_set(dev, spec, note={"register_sha256": frozen["register_sha256"]})
    assert m.version == frozen["model_version"]
    assert close({f: float(b) for f, b in zip(spec.features, m.coef)}, public["model"]["coefficients"])
    stored, card = C.load(frozen["model_version"])
    assert np.allclose(stored.coef, m.coef) and card["model_version"] == m.version
    cut = W.fit_set(dev, spec, dev.season == 2026)
    assert cut.version == frozen["cut_model_version"] == public["forward_cut_model"]["version"]


def test_the_development_pass_mark_numbers_are_reproduced(dev, chosen, public):
    from e4_lib import plain, rounded
    from msu_alpha.predict import evaluate as E
    stored = public["walk_forward_development"]["evaluation"]
    again = rounded(plain(E.evaluate(dev, chosen["oof"], label=stored["label"])))
    for key in ("n_games", "n_rows", "wp1", "b0", "b1", "pm1_brier_wp1_minus_b1", "pm2_ece", "pm3_swings",
                "source_win_probability", "market"):
        assert close(again[key], stored[key]), key
    assert stored["pm1_brier_wp1_minus_b1"]["all_games"]["upper"] < 0          # the development side of PM-1
    assert stored["pm2_ece"]["overall"]["high"] <= 0.03 and stored["pm2_ece"]["last_240_s"]["high"] <= 0.05


def test_the_fit_read_no_held_out_game_and_every_read_is_in_the_ledger(lib, public):
    reads = [ln for ln in lib.read_ledger() if ln.get("family") == "WP-1"]
    finished = [ln for ln in reads if "(finished)" in ln["what"]]
    if "held_out" not in public:
        assert not reads                                         # fitted and frozen, not scored yet
        return
    use = public["held_out_use"]
    assert use["holdout_touched"] is True and use["finished_reads_of_family_WP-1"] == len(finished) >= 1
    assert [r["look"] for r in use["reads"]] == [ln["look"] for ln in finished]
    assert all(ln["model_version"] == public["model"]["version"] for ln in finished)
    assert finished[-1]["held_out_games"] == use["held_out_games_read"] == public["sets"]["held_out"]["n_games"]
    assert all(ln["code_sha"] == public["frozen"]["code_sha"] for ln in finished)


def test_the_held_out_numbers_are_those_of_the_logged_read(lib, public, register):
    if "held_out" not in public:
        pytest.skip("the held-out games were not scored yet")
    from e4_lib import rounded
    from msu_alpha.predict import card as C
    import score_heldout
    version = public["model"]["version"]
    private = json.loads((lib.wp_dir() / f"held_out_{version}.json").read_text(encoding="utf-8"))
    assert private["log"]["look"] == 1 and private["log"]["model_version"] == version
    assert close(rounded(private["scores"]), public["held_out"])
    assert close(rounded(private["pass_marks"]), public["pass_marks"])
    assert close(rounded(lib.plain(score_heldout.pass_marks(private["scores"]["primary"]))), public["pass_marks"])
    _, card = C.load(version)
    assert close(rounded(card["held_out"]), public["held_out"]["primary"])
    assert card["status"] == ("accepted" if public["pass_marks"]["all_met"] else "not accepted") == public["exit_test"]["model_status"]
    assert card["held_out_log"]["look"] == public["held_out_use"]["reads"][-1]["look"]
    n = public["sets"]["held_out"]["n_games"]
    assert n + sum(public["sets"]["held_out"]["games_left_out"].values()) == public["split"]["n_held_out"]
    assert public["held_out"]["primary"]["n_games"] == n == public["pass_marks"]["PM-1"]["n_games"]


def test_the_pass_marks_follow_from_the_stored_numbers(public):
    if "held_out" not in public:
        pytest.skip("the held-out games were not scored yet")
    e, m = public["held_out"]["primary"], public["pass_marks"]
    pm1 = e["pm1_brier_wp1_minus_b1"]
    assert m["PM-1"]["met"] == (pm1["all_games"]["upper"] < 0 and pm1["games_with_line"]["upper"] < 0)
    assert pm1["all_games"]["upper"] == max(pm1["all_games"]["t_high"], pm1["all_games"]["boot_high"])
    assert m["PM-2"]["met"] == (e["pm2_ece"]["overall"]["high"] <= 0.03 and e["pm2_ece"]["last_240_s"]["high"] <= 0.05)
    pm3 = e["pm3_swings"]
    assert m["PM-3"]["met"] == (pm3["games_failing"]["games"] == 0)
    assert pm3["games_failing"]["games"] >= pm3["games_with_a_swing"]["games"] >= pm3["games_with_a_swing_before_the_last_step"]["games"]
    assert m["all_met"] == (m["PM-1"]["met"] and m["PM-2"]["met"] and m["PM-3"]["met"])
    assert public["held_out"]["primary"]["market"]["edge_claim"] == "none"


def test_the_public_file_holds_aggregates_only(public, register):
    from msu_alpha.lake import held
    text = PUBLIC.read_text(encoding="utf-8")
    assert register["salt"] not in text and '"codes"' not in text
    import re
    import e4_lib as L
    games = held.discover()
    assert not L.private_strings_in(text, held.forbidden_strings(games, held.load_records()))
    assert not re.findall(r'"P\d{2,4}"', text)                   # no game code at all: nothing here is by game
