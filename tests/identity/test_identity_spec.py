"""Schema checks for config/identity_pack.yaml (single source of truth for the identity pack)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "specgen" / "identity"))

import idlib  # noqa: E402

SPEC = idlib.SPEC
CODE = "\n".join(p.read_text() for p in (ROOT / "tools" / "specgen" / "identity").glob("*.py"))
TESTS = "\n".join(p.read_text() for p in (ROOT / "tests" / "identity").glob("test_*.py"))
SPEC_TEXT = idlib.SPEC_PATH.read_text()


def test_every_param_has_value_unit_and_why():
    for owner, block in idlib.param_blocks(SPEC):
        for name, p in block.items():
            assert set(p) >= {"value", "unit", "why"}, (owner, name)
            assert str(p["why"]).strip() and str(p["unit"]).strip(), (owner, name)


def test_param_names_unique_and_read_by_code():
    params = idlib.flat_params(SPEC)  # raises on duplicates
    used = set(re.findall(r'(?:prm|P)\["([a-z0-9_]+)"\]', CODE))
    assert used <= set(params), sorted(used - set(params))
    unused = set(params) - used
    assert unused == set(SPEC["production_only_params"]), sorted(unused ^ set(SPEC["production_only_params"]))


def test_no_face_or_ethnicity_cues():
    forbidden = set(SPEC["forbidden_cues"])
    assert {"face", "skin_tone", "hair_colour", "hair_texture", "race", "ethnicity"} <= forbidden
    cue_ids = {c["id"] for c in SPEC["cues"]}
    assert not cue_ids & forbidden
    fields = SPEC["reference_pack"]["per_player_season"]["fields"]
    assert not set(fields) & forbidden
    assert "skin" in fields["reid_template"]["type"]  # the crop is masked
    assert any("face" in s.lower() for s in SPEC["standing_constraints"])
    for name, cfg in SPEC["harness"]["configs"].items():
        assert set(cfg["cues"]) <= {"team", "jersey", "appearance", "height", "gait"}, name


def test_state_machine_is_closed():
    states = set(SPEC["state_machine"]["states"])
    ids = [t["id"] for t in SPEC["state_machine"]["transitions"]]
    assert len(ids) == len(set(ids))
    for t in SPEC["state_machine"]["transitions"]:
        src = t["from"] if isinstance(t["from"], list) else [t["from"]]
        assert set(src) <= states and t["to"] in states, t["id"]


def test_every_hard_case_has_a_test():
    """A hard case names its tests, or says `test: none` with the reason why the harness cannot test it (review round
    2, TR-10: three hard cases of the requirements were missing from the list with no reason given)."""
    for hc in SPEC["hard_cases"]:
        if hc["test"] == "none":
            assert len(str(hc.get("reason", "")).strip()) > 40, hc["id"]
            continue
        assert "reason" not in hc, hc["id"]
        names = [n.strip() for n in hc["test"].split(",")]
        for n in names:
            assert re.search(rf"def {n}\(", TESTS), (hc["id"], n)
    ids = {h["id"] for h in SPEC["hard_cases"]}
    assert {"HC-orientation", "HC-uniform-variant", "HC-arena-light"} <= ids


def test_every_transition_is_named_in_a_test():
    """TR-10: the YAML said the tests cover every state-machine rule; nothing checked it. Every SM id must appear in the
    docstring (or, as sm<N>, in the name) of a test function, and the solver must know every state of the YAML."""
    funcs = re.findall(r'def (test_\w+)\([^)]*\):\n\s+(?:r?"""(.*?)""")?', TESTS, flags=re.S)
    for t in SPEC["state_machine"]["transitions"]:
        n = t["id"].split("-")[1]
        hit = [name for name, doc in funcs if re.search(rf"SM-{n}\b", doc or "") or re.search(rf"sm{n}(?!\d)", name)]
        assert hit, f"{t['id']} is named in no test"
    assert idlib.STATES == list(SPEC["state_machine"]["states"]) and "per_box" in SPEC["state_machine"]


def test_acceptance_refers_to_defined_metrics():
    metric_ids = {m["id"] for m in SPEC["metrics"]} | {"invariants"}
    for a in SPEC["acceptance"]:
        assert a["metric"] in metric_ids, a["id"]
        assert a["threshold"] and a["on_fail"], a["id"]
    assert any(a["id"] == "ACC-1" and "0" in a["threshold"] for a in SPEC["acceptance"])


def test_version_and_journal():
    assert re.fullmatch(r"\d+\.\d+\.\d+", SPEC["version"])
    assert SPEC["journal"][-1]["version"] == SPEC["version"] or SPEC["journal"][0]["version"] == SPEC["version"]


def test_generated_doc_is_current():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "specgen" / "identity" / "gen_doc.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_owner_decisions_25_oct_recorded():
    """OD-8 .. OD-10 (owner decisions 25 Oct 2026): journal entry with what / why / evidence; zero swaps absolute,
    probable tier offline-only and outside every locked metric; recording standard and the ShotTracker action item in
    requirement / acceptance / open items; live panel HOLD with candidates, no provisional labels."""
    j = next(x for x in SPEC["journal"] if x["version"] == "0.1.1")  # the entry of the version that recorded them
    assert tuple(map(int, SPEC["version"].split("."))) >= (0, 1, 1)
    dec = {x["id"]: x for x in j["decisions"]}
    assert set(dec) == {"OD-8", "OD-9", "OD-10"}
    assert all(x[k] and "owner decision 25 Oct 2026" in x["why"] for x in dec.values() for k in ("what", "why", "evidence"))
    assert "absolute" in SPEC["requirement"]["zero_swaps"]
    rs = SPEC["requirement"]["recording_standard"]
    assert rs["min_resolution"] == "1080p" and rs["min_fps"] >= 59.94 and rs["acceptance"] == "ACC-R1"
    acc = {a["id"]: a for a in SPEC["acceptance"]}
    assert "ACC-R1" in acc and "ACC-P1" in acc and "team-level" in acc["ACC-R1"]["on_fail"]
    assert any(x["id"] == "AI-1" and "ShotTracker" in x["action"] for x in SPEC["open_items"])
    assert {"PW-1", "PW-2"} <= {x["id"] for x in SPEC["planned_work"]}
    assert "never shows a provisional" in SPEC["outputs"]["live_panel"]["rule"]
    assert any("tier" in f for f in SPEC["outputs"]["per_frame"]["fields"])
    assert "offline only" in SPEC["assignment"]["rule"] and SPEC["assignment"]["params"]["p_probable"]["value"] < idlib.P["p_lock"]
    assert all(q.get("decision") for q in SPEC["open_questions"] if q["id"] in ("OQ-2", "OQ-4", "OQ-5", "OQ-6"))


def test_review_round_2_recorded():
    """Review round 2 (independent lenses, 11 Nov 2026): rows continue after RV-10 in the shape of round 1, the 0.2.0
    journal entry exists, and the harness-realism batch left its marks in acceptance, metrics, sources and questions."""
    r1, r2 = SPEC["review_round_1"], SPEC["review_round_2"]
    ids = [x["id"] for x in r1 + r2]
    assert ids == [f"RV-{i:02d}" for i in range(1, len(ids) + 1)] and len(r2) >= 9
    assert all(str(x[k]).strip() for x in r2 for k in ("finding", "fix", "evidence"))
    j = next(x for x in SPEC["journal"] if x["version"] == "0.2.0")
    assert j["date"] == SPEC["date"] == "2026-11-11" and len(j["changes"]) >= 3
    acc = {a["id"]: a for a in SPEC["acceptance"]}
    assert {"ACC-H1", "ACC-H3", "ACC-R2"} <= set(acc)
    assert not any("ShotTracker" in str(acc[i]) for i in ("ACC-H1", "ACC-H3", "ACC-R2"))  # nothing new depends on staff data
    assert {"swap_rate_bound", "swap_mechanism", "pairwise_sigma_p"} <= {m["id"] for m in SPEC["metrics"]}
    refs = " ".join(x["ref"] for x in SPEC["research"]["sources"])
    assert all(k in refs for k in ("Koshkina", "Crang", "KaliCalib", "PRTreID", "SoccerNet 2023"))
    assert "Basket-AI" not in SPEC_TEXT  # a source that is not in the pack
    assert any(q["id"] == "OQ-7" for q in SPEC["open_questions"]) and any(x["id"] == "PW-4" for x in SPEC["planned_work"])
    oq3 = next(q for q in SPEC["open_questions"] if q["id"] == "OQ-3")["question"]
    assert all(k in oq3 for k in ("legible-frame share", "truncation", "repeats the same wrong read"))
    assert "sigma_p" in SPEC["conventions"]["terms"]


def test_review_round_2_purity_batch_recorded():
    """Review round 2, batch A1 (tracklet and chain purity): the rules, parameters, state machine, metric, acceptance row
    and journal rows RV-22 to RV-26 are in the pack, and what was not applied is on record."""
    r2 = {x["id"]: x for x in SPEC["review_round_2"]}
    assert {"RV-22", "RV-23", "RV-24", "RV-25", "RV-26"} <= set(r2)
    tr, ch, asg = SPEC["tracklets"]["rule"], SPEC["chains"]["rule"], SPEC["assignment"]["rule"]
    assert all(k in tr for k in ("OPP GUARD", "UNRESOLVED GROUP", "EDGE BAND"))
    assert "CONTINUATION" in ch and "lock inherited)" not in ch.replace("\n", " ").split("CONTINUATION")[0]
    assert all(k in asg for k in ("COLOUR LATCH", "BRACKET"))
    for name, sec in (("unresolved_clear_s", "tracklets"), ("edge_band_m", "tracklets"), ("colour_latch_n", "assignment"),
                      ("bracket_nats", "assignment")):
        assert name in SPEC[sec]["params"], name
    assert idlib.P["unresolved_clear_s"] >= idlib.P["clear_s"] and idlib.P["edge_band_m"] >= idlib.P["fov_edge_m"]
    sm3 = next(t for t in SPEC["state_machine"]["transitions"] if t["id"] == "SM-3")
    assert sm3["from"] == "LOCKED" and sm3["to"] == "RECONFIRM"  # a lock is never inherited on geometry alone
    terms = SPEC["conventions"]["terms"]
    assert "by construction" not in terms["tracklet"] and "chain_purity" in terms["tracklet"]
    assert "by construction" not in next(p["rule"] for p in SPEC["design_principles"] if p["id"] == "DP2")
    assert "chain_purity" in {m["id"] for m in SPEC["metrics"]}
    acc = {a["id"]: a for a in SPEC["acceptance"]}
    assert acc["ACC-H4"]["metric"] == "chain_purity" and "hard" in acc["ACC-H4"]["scope"] and "ShotTracker" not in str(acc["ACC-H4"])
    assert any(q["id"] == "OQ-8" and "R-DT-06" in q["question"] for q in SPEC["open_questions"])  # TR-06: needs the owner
    pw = {x["id"] for x in SPEC["planned_work"]}
    assert {"PW-5", "PW-6", "PW-7"} <= pw
    j = next(x for x in SPEC["journal"] if x["version"] == "0.2.0")
    assert any("purity" in c.lower() for c in j["changes"])


def test_review_round_2_evidence_batch_recorded():
    """Evidence-model and open-world batch (RV-27 to RV-36): the rules exist in the YAML text, their parameters are in
    the right blocks, the state machine, outputs, metrics and acceptance rows follow, and nothing new needs staff data."""
    r2 = {x["id"]: x for x in SPEC["review_round_2"]}
    assert {f"RV-{i}" for i in range(27, 37)} <= set(r2)
    asg, sc, tr = SPEC["assignment"]["rule"], SPEC["swap_catch"]["rule"], SPEC["tracklets"]["rule"]
    assert all(k in asg for k in ("NOT IN THE LINEUP", "LINEUP CONFLICT", "KIT FIT", "BOUNDARY", "HELD", "OWN-CUE SUPPORT over the roster"))
    assert "dummy labels with score log(dummy_eps) absorb the extras" not in asg          # the closed world is gone
    assert all(k in sc for k in ("WINDOW ALARM", "WINDOW CHECK")) and "SIGMA ESTIMATE" in tr
    jersey = next(c for c in SPEC["cues"] if c["id"] == "jersey_number")
    assert all(k in jersey["model"] for k in ("TRUNCATION", "REPEATED READ")) and "OWN TORSO" in jersey["validity"]
    assert "number_in_torso_ios" in SPEC["production_only_params"] and "number_in_torso_ios" in jersey["params"]
    for sec, names in (("assignment", ("lineup_conflict_nats", "lineup_conflict_s", "kit_fit_nats", "app_fit_min", "boundary_band_m",
                                       "boundary_jersey_nats", "court_length_m", "court_width_m")),
                       ("swap_catch", ("alarm_window_s", "alarm_window_nats")), ("tracklets", ("sigma_est_scale", "sigma_est_max_m")),
                       ("cue_common", ("evidence_derate", "derate_tolerance"))):
        for name in names:
            assert name in SPEC[sec]["params"], name
    assert all(k in jersey["params"] for k in ("e_trunc", "p_repeat_misread"))
    P = idlib.P
    assert P["sighting_gap_s"] >= 1.0 and 0 < P["p_repeat_misread"] <= 0.5 and P["dummy_eps"] >= 1e-2
    assert P["sighting_cap_nats"] - __import__("math").log(P["p_repeat_misread"]) < P["twin_jersey_nats"] + 1  # two agreeing views never lock a twin
    assert P["own_margin_nats"] >= 6.0 and P["evidence_derate"] <= 0.25
    assert abs(P["court_length_m"] - 28.65) < 0.01 and abs(P["court_width_m"] - 15.24) < 0.01  # metres, the court of named_spots
    sm = {t["id"]: t for t in SPEC["state_machine"]["transitions"]}
    assert sm["SM-11"]["to"] == "ALARM" and "LINEUP CONFLICT" in sm["SM-11"]["when"] and "WINDOW ALARM" in sm["SM-7"]["when"]
    assert "reserved" in SPEC["state_machine"]["states"]["HELD"]
    out = SPEC["outputs"]
    assert "lineup_conflict" in str(out["switch_log"]["fields"]) and "window_alarm" in str(out["switch_log"]["fields"])
    assert "must be 1.0" not in out["per_possession"]["rule"] and "lineup_conflicts" in str(out["per_possession"]["fields"])
    assert "forced_label_reliability" in {m["id"] for m in SPEC["metrics"]}
    acc = {a["id"]: a for a in SPEC["acceptance"]}
    assert acc["ACC-8"]["metric"] == "forced_label_reliability" and "ACC-H5" in acc
    assert not any("ShotTracker" in str(acc[i]) for i in ("ACC-8", "ACC-H3", "ACC-H5"))  # lead note: no staff data
    prof = SPEC["harness"]["cue_profiles"]
    assert {"hard_uncalibrated", "good_all_ml"} <= set(prof)
    assert prof["hard"]["assigner_overrides"]["kappa_app"] < P["kappa_app"] and prof["hard_uncalibrated"]["assigner_overrides"] == {}
    assert "refit on MSU crops (the harness uses the simulator" not in SPEC_TEXT            # ST-3: the sentence that removed the margin
    assert "evidence_derate" in SPEC["harness"]["calibration_note"] or "EVIDENCE DE-RATE" in SPEC["harness"]["calibration_note"]
    hc = {h["id"] for h in SPEC["hard_cases"]}
    assert {"HC-same-kit-non-player", "HC-colour-run", "HC-truncated-number", "HC-neighbour-number", "HC-held-label"} <= hc
    assert {"PW-9", "PW-10", "PW-11", "PW-12", "PW-13"} <= {x["id"] for x in SPEC["planned_work"]}
    j = next(x for x in SPEC["journal"] if x["version"] == "0.2.0")
    assert any("open-world" in c for c in j["changes"])


def test_review_round_2_outputs_batch_recorded():
    """Review round 2, batch B (metrics, acceptance honesty, outputs, tests, research text; RV-37 onward) and the owner
    decisions of 11 Nov 2026: what the YAML must say after it."""
    r2 = {x["id"]: x for x in SPEC["review_round_2"]}
    assert {f"RV-{i}" for i in range(37, 50)} <= set(r2)
    acc = {a["id"]: a for a in SPEC["acceptance"]}
    # every acceptance row of the gold sample names the requirement rows it answers; nothing depends on staff data
    for i in ("ACC-1", "ACC-2", "ACC-3", "ACC-4", "ACC-5", "ACC-6", "ACC-7", "ACC-8", "ACC-9", "ACC-10", "ACC-C1"):
        assert acc[i].get("requirement_ids"), i
        assert "ShotTracker" not in str(acc[i]), i
    assert "ShotTracker ids" not in SPEC["gold_sample"]["plan"].split("no row depends on")[0]
    assert "Hand labels alone" in SPEC["gold_sample"]["plan"] and "never along a chain of the system" in SPEC["gold_sample"]["plan"]
    # owner decision 11 Nov 2026: 0 wrong locked labels plus a coverage figure; coverage rows report, they do not gate
    assert "11 Nov 2026" in SPEC["requirement"]["zero_swaps"]
    for i in ("ACC-3", "ACC-4", "ACC-6"):
        assert acc[i]["threshold"].startswith("reported") and acc[i].get("reachable_at"), i
    assert acc["ACC-4"]["metric"] == "coverage_of_view" and "in view" in acc["ACC-5"]["threshold"]
    assert "== 0" in acc["ACC-1"]["threshold"] and "upper bound" in acc["ACC-1"]["threshold"]
    assert acc["ACC-2"]["threshold"].startswith("<= 1")              # the owner has not answered OQ-10: unchanged
    oq = {q["id"]: q for q in SPEC["open_questions"]}
    assert {"OQ-10", "OQ-11", "OQ-12"} <= set(oq) and "Recommendation" in oq["OQ-10"]["question"]
    # audit of the 0.2.0 change set (AUD-1, RV-50): three questions of the evidence batch reach the owner, each with its default
    assert {"OQ-13", "OQ-14", "OQ-15"} <= set(oq)
    for i in ("OQ-13", "OQ-14", "OQ-15"):
        assert "Default until decided" in oq[i]["question"] and oq[i]["question"].rstrip().endswith("?") and not oq[i].get("decision"), i
    q13 = oq["OQ-13"]["question"]                                      # ACC-H3 is met with a de-rated assigner only
    assert all(k in q13 for k in ("ACC-H3", "de-rated", "kappa_app 10.5", "own_margin_nats 6.0", "seeds 1-5", "seeds 6-10", "hard_uncalibrated"))
    assert "hard_uncalibrated" in acc["ACC-H3"]["scope"] and "de-rated" in acc["ACC-H3"]["scope"]
    assert all(k in oq["OQ-14"]["question"] for k in ("BOUNDARY", "corner shooters", "inbounders", "0.6 points"))
    assert all(k in oq["OQ-15"]["question"] for k in ("30 / 22 %", "gold-v1", "baseline 4"))
    assert {"RV-50", "RV-51"} <= set(r2) and "OQ-13" in r2["RV-50"]["fix"] and "seeds 6-8" in r2["RV-51"]["evidence"]
    # requirement map: every identity row of the live requirements (R-ID-01 .. R-ID-16) is mapped or out of scope
    rm = {x["id"]: x for x in SPEC["requirement_map"]}
    assert {f"R-ID-{i:02d}" for i in range(1, 17)} <= set(rm)
    for x in SPEC["requirement_map"]:
        assert set(x["acceptance"]) <= set(acc), x["id"]
        assert x["acceptance"] or any(k in x["status"] for k in ("out of scope", "dropped", "standing constraint", "outputs.", "reference_pack",
                                                                 "harness ablation", "open question")), x["id"]
    used = {r_ for a in SPEC["acceptance"] for r_ in a.get("requirement_ids", [])}
    assert used <= set(rm), sorted(used - set(rm))
    live = Path.home() / "MSU-Alpha-3-private/work/live_doc_export_2026-11-11/sections/09_player_identity_and_appearance_layer.md"
    if live.exists():  # the private working copy of the live requirements, when present
        assert set(re.findall(r"R-ID-\d\d", live.read_text())) <= set(rm)
    assert {"R-ID-01", "R-ID-04", "R-ID-06"} <= {x["id"] for x in SPEC["requirement_proposals"]}
    assert not re.search(r"requirements? lines? \d", SPEC_TEXT)        # rows are cited by id, never by line number
    # owner decisions 11 Nov 2026: no headshots, no protective equipment, staff items excluded
    rp = SPEC["reference_pack"]
    assert "headshot_ref" not in rp["per_player_season"]["fields"]
    card = rp["per_player_game_card"]["fields"]
    assert not {"sleeve", "tape_or_wrist", "tights_or_knee_sleeve"} & set(card)
    assert {"headshot", "protective_equipment"} <= set(SPEC["forbidden_cues"])
    items = {x["id"]: x for x in SPEC["open_items"]}
    for i in ("AI-1", "AI-2"):
        assert items[i]["status"].startswith("no response from MSU staff as of 11 Nov 2026; excluded for now; tracked"), i
    assert not {"ACC-1", "ACC-P1", "gold_sample"} & set(items["AI-1"]["feeds"])
    # metrics and parameters
    mids = {m["id"] for m in SPEC["metrics"]}
    assert {"coverage_of_view", "coverage_by_context", "amb_share", "time_to_restore_after_cut", "candidate_recall", "live_catch",
            "review_load"} <= mids
    ttr = next(m for m in SPEC["metrics"] if m["id"] == "time_to_reconfirm")["definition"]
    assert "censored" in ttr and "ALL" in ttr
    assert not {"candidate_min_p", "review_hold_s", "calibration_slack"} & set(SPEC["production_only_params"])
    P = idlib.P
    assert P["calibration_edges"][0] == P["p_unlock"] and P["review_chain_s"] < P["review_hold_s"]
    assert "oracle_cues" in SPEC["harness"]["cue_profiles"]
    # outputs: candidate lists, lock state, every log kind, the tables proposal (no schema file edited)
    out = SPEC["outputs"]
    assert "candidates_open" in str(out["per_frame"]["fields"]) and "candidates_open" in str(out["live_panel"]["fields"])
    for k in ("live_vs_offline", "review_hold", "invariant_break", "release_substitution"):
        assert k in str(out["switch_log"]["fields"]), k
    tb = out["tables"]
    assert "Proposal" in tb["status"] and (ROOT / tb["change_set"]).exists() and len(tb["changes"]) >= 6
    import yaml
    cs = yaml.safe_load((ROOT / tb["change_set"]).read_text())
    assert "identity_frames" in cs["new_tables"] and "identity_tier" in str(cs["column_additions"]["player_positions"])
    assert "CANDIDATE LIST" in SPEC["confidence_and_abstention"]["rule"]
    # the sentences that differed from the code (TR-11)
    sm = {t["id"]: t for t in SPEC["state_machine"]["transitions"]}
    assert "uniform prior" in sm["SM-8"]["when"] and "group child of the encounter" not in sm["SM-8"]["when"]
    assert "message_leak" in SPEC["chains"]["rule"] and "DUPLICATE GUARD" in SPEC["assignment"]["rule"]
    assert "class evidence" in SPEC["swap_catch"]["rule"] and "review_chain_s" in SPEC["swap_catch"]["rule"]
    assert "(1 - outlier_h)" in SPEC["assignment"]["params"]["confusable_rate"]["why"]
    assert "each side" in next(c for c in SPEC["cues"] if c["id"] == "lineup")["params"]["sub_window_s"]["unit"]
    # research text
    refs = " ".join(x["ref"] for x in SPEC["research"]["sources"])
    assert all(k in refs for k in ("Yamada", "GTA", "SportsMOT", "Sony", "SkillCorner", "Balaji", "Golovkin"))
    assert "themoonlight" not in SPEC_TEXT and "do not publish their identity methods" not in SPEC["research"]["summary"]
    pw = {x["id"]: x for x in SPEC["planned_work"]}
    for text in (SPEC["requirement"]["recording_standard"]["why"], pw["PW-1"]["why"]):   # SOTA-12: what 60 fps does and does not
        assert "doubles jersey-read chances" not in text and "twice the frames per jersey" not in text
        assert "does not by itself double" in text
    assert {"PW-14", "PW-15", "PW-16", "PW-17"} <= set(pw) and "coverage/" in pw["PW-16"]["measure"]
    j = next(x for x in SPEC["journal"] if x["version"] == "0.2.0")
    assert any("Outputs and honesty batch" in c for c in j["changes"])


def test_no_text_is_cut_at_a_comma_by_yaml():
    """A flow mapping with an unquoted text that holds a comma loads as a shorter text plus a stray key with no value.
    Ten such texts were found on 2 Dec 2026 (why / when texts and one on_fail). No key with a space may have a null value."""
    bad = []

    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if v is None and isinstance(k, str) and (" " in k or k.endswith(")")):
                    bad.append(path + "/" + k)
                walk(v, path + "/" + str(k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, path + "[%d]" % i)

    walk(SPEC)
    assert not bad, bad
