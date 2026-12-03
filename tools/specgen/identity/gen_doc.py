"""Generate docs/data/identity_pack.md from config/identity_pack.yaml and the harness results.

Usage: python tools/specgen/identity/gen_doc.py [--out docs/data/identity_pack.md] [--check]
--check regenerates in memory and exits non-zero if the file on disk differs (used by the tests).
After writing, the script checks that every parameter, hard case, acceptance test and transition id appears
on the page and that no {{PLACEHOLDER}} is left.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import harness as hz  # noqa: E402
import idlib  # noqa: E402

ROOT = HERE.parents[2]
SPEC = idlib.SPEC
OUT = ROOT / "docs" / "data" / "identity_pack.md"
RESULTS = ROOT / SPEC["harness"]["results_file"]
CONFIG_ORDER = list(SPEC["harness"]["configs"])
CONFIG_NOTE = {
    "naive_tracker": "standard tracker, labels kept once given",
    "motion_team": "pure tracklets + team colour",
    "motion_team_lineup": "+ PBP lineup",
    "plus_jersey": "+ jersey numbers",
    "plus_appearance": "+ torso/legs appearance",
    "full": "+ height and gait (the spec)",
    "full_no_jersey": "spec without jersey numbers",
    "full_no_lineup": "spec without the lineup",
    "full_forced": "spec, but always emits its best guess",
    "naive_tracklets_full_catch": "standard tracker upstream + all cues, alarms, splits",
}


def esc(s):
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        assert len(r) == len(header), (header, r)
        out.append("| " + " | ".join(esc(x) for x in r) + " |")
    return "\n".join(out)


def params_table(block):
    if not block:
        return "_No parameters._"
    rows = []
    for k, p in block.items():
        v = p["value"]
        rows.append([f"`{k}`", v if not isinstance(v, list) else ", ".join(str(x) for x in v), p["unit"], p["why"]])
    return table(["Parameter", "Value", "Unit", "Why"], rows)


def fmt(x, nd=3):
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def provenance(res):
    """Which spec made the results, and whether that is the spec on this page (behaviour hash: parameters, cue profiles,
    configs; prose and journal edits do not change it)."""
    now = hz.spec_hashes()["params_sha256"]
    made = sorted({(r.get("spec_version", res.get("spec_version")), r.get("params_sha256", res.get("params_sha256"))) for r in res["per_game"]},
                  key=lambda x: (str(x[0]), str(x[1])))
    txt = "; ".join(f"spec {v}" + (f" (parameter hash `{h[:12]}`)" if h else " (no parameter hash recorded)") for v, h in made)
    stale = any(h != now for _, h in made)
    return (f"Results computed with {txt}. This page: spec {SPEC['version']} (parameter hash `{now[:12]}`). "
            + ("**The results are older than the spec on this page: every number in this section is stale until the harness is re-run.**"
               if stale else "The results match the spec on this page.")), stale


def reconfirm_cell(x):
    """Median over all player-crossings / share within 2 s / share never re-confirmed inside the horizon. Rows written
    before the censored crossings were counted (RV-41) carry the survivors' median only and are not printed."""
    rp = x.get("reconfirm_pooled")
    if not rp:
        return "not run (rows older than RV-41)"
    med = f"{rp['median_s']:.1f}" if rp["median_s"] is not None else f"> {idlib.P['reconfirm_horizon_s']:.0f}"
    return f"{med} / {fmt(rp['within_2s'], 2)} / {fmt(rp['censored_share'], 2)}"


def extra_tables(res, by):
    """Tables of review round 2, batch B (config full): where the labels are, the ceiling the tracklet layer leaves,
    what a HOLD box carries, and the load on the review queue. Rows without the new fields are skipped."""
    out = []
    profs = [p_ for p_ in SPEC["harness"]["cue_profiles"] if any(k[0] == "full" and k[1] == p_ for k in by)]
    sigs = lambda p_: sorted({k[2] for k in by if k[0] == "full" and k[1] == p_})  # noqa: E731
    pct = lambda v: "-" if v is None else f"{100 * v:.1f} %"  # noqa: E731
    # coverage by context
    names = [("all", "all player boxes"), ("near_0_1", "nearest player < 1.0 m"), ("near_1_1.5", "1.0-1.5 m"), ("near_1.5_2", "1.5-2.0 m"),
             ("near_2_3", "2.0-3.0 m"), ("near_3_up", ">= 3.0 m"), ("rim_0_2.5", "rim < 2.5 m"), ("rim_7_up", "rim >= 7 m"),
             ("risk_zone", "id_swap_risk zone"), ("contact_any", "any player < 1.2 m"), ("contact_teammate", "teammate < 1.2 m")]
    rows = []
    for p_ in profs:
        for sg in sigs(p_):
            x = by.get(("full", p_, sg, "offline"))
            if not x or not x.get("context"):
                continue
            c = x["context"]
            rows.append([f"`{p_}`", f"{sg:.2f}"] + [pct(c[k]["coverage"]) if k in c else "-" for k, _ in names]
                        + [pct(c["risk_zone"]["boxes"] / c["all"]["boxes"]) if c.get("all", {}).get("boxes") else "-"])
    if rows:
        out.append("**Where the locked labels are** (metric `coverage_by_context`, offline, true positions). Share of player boxes "
                   "with a locked label, by how close the nearest other player is, by distance to the nearer rim and inside the "
                   "identity-swap risk zone of the movement grammar (an opponent within "
                   f"{idlib.P['context_risk_dist_m']} m, rim within {idlib.P['context_risk_r_max_m']} m). A player stat built on locked "
                   "frames is a sample of open-floor play.\n\n"
                   + table(["Cue profile", "sigma_p (m)"] + [n for _, n in names] + ["Boxes in the risk zone"], rows))
    # ceiling
    rows = []
    for p_ in profs:
        for sg in sigs(p_):
            x = by.get(("full", p_, sg, "offline"))
            if not x or x.get("amb_share") is None:
                continue
            rs = x.get("restore_pooled") or {}
            rows.append([f"`{p_}`", f"{sg:.2f}", pct(x["amb_share"]), pct(1 - x["amb_share"]), pct(x["coverage"]), pct(x.get("coverage_of_view")),
                         pct(x.get("min_player_coverage")), fmt(x["idf1"]),
                         (f"{rs['median_s']:.1f}" if rs.get("median_s") is not None else f"> {idlib.P['restore_horizon_s']:.0f}") if rs else "-",
                         pct(rs.get("censored_share")) if rs else "-", x["games"]])
    if rows:
        out.append("**The ceiling the tracklet layer leaves** (offline). Boxes inside encounter segments are never labelled by rule, so "
                   "1 - `amb_share` is the most any cue can reach; the row `oracle_cues` (near-perfect cues) shows how much of that the "
                   "label rules give back. Restore = time from a camera cut to the first correct label of a player in view "
                   "(`time_to_restore_after_cut`, R-ID-07), median over all cases and the share never restored before the next cut "
                   f"or within {idlib.P['restore_horizon_s']:.0f} s.\n\n"
                   + table(["Cue profile", "sigma_p (m)", "Boxes in encounter segments", "Ceiling", "Coverage (player boxes)",
                            "Coverage (in-view frames)", "Lowest player", "IDF1", "Restore median (s)", "Never restored", "Game-runs"], rows))
    # candidates
    rows = []
    for p_ in profs:
        for sg in sigs(p_):
            for mode in ("live", "offline"):
                x = by.get(("full", p_, sg, mode))
                if not x or not x.get("hold_boxes"):
                    continue
                rows.append([f"`{p_}`", f"{sg:.2f}", mode, x["hold_boxes"], pct(x["candidate_open_share"]),
                             f"{x['cand_closed_hit']} of {x['cand_closed']}", fmt(x.get("candidate_recall"), 4),
                             x["cand_closed"] - x["cand_closed_hit"], fmt(x.get("candidate_list_size"), 2), pct(x.get("candidate_open_recall"))])
    if rows:
        out.append("**What a HOLD box carries** (OD-10, metric `candidate_recall`). A closed list says: he is one of these. An open "
                   "list says: these, or somebody who is not visible. Misses are closed lists without the true player.\n\n"
                   + table(["Cue profile", "sigma_p (m)", "Mode", "HOLD player boxes", "Open or no list", "Closed lists with the true player",
                            "Recall", "Misses", "Mean closed list size", "Open lists with the true player"], rows))
    # review queue and live record
    rows = []
    for p_ in profs:
        for sg in sigs(p_):
            off, live = by.get(("full", p_, sg, "offline")), by.get(("full", p_, sg, "live"))
            if not off or off.get("log_kinds") is None or not off.get("exposure"):
                continue
            mins = off["exposure"]["play_minutes"]
            lk, ll = off["log_kinds"], (live or {}).get("log_kinds") or {}
            per = lambda n: f"{n / mins:.2f}" if mins else "-"  # noqa: E731
            rows.append([f"`{p_}`", f"{sg:.2f}", per(lk.get("review_hold:chain", 0)), per(lk.get("review_hold:label", 0)),
                         per(lk.get("live_vs_offline", 0)), per(sum(v for k, v in ll.items() if "alarm" in k)),
                         per(lk.get("offline_split", 0)), per(lk.get("lineup_conflict", 0)),
                         (live or {}).get("live_wrong_boxes", "-"), (live or {}).get("live_uncaught_wrong_boxes", "-"),
                         (live or {}).get("live_unconfirmed_boxes", "-")])
    if rows:
        out.append("**Review queue and the live record** (rows per minute of play, no truth used; then truth: wrong live boxes and how "
                   "many of them no alarm row or `live_vs_offline` row covers).\n\n"
                   + table(["Cue profile", "sigma_p (m)", "HOLD chains >= " + f"{idlib.P['review_chain_s']:.0f} s", "Labels unseen >= "
                            + f"{idlib.P['review_hold_s']:.0f} s", "live_vs_offline", "Live alarms", "Offline splits", "Lineup conflicts",
                            "Wrong live boxes", "of them uncovered", "Live labels offline does not confirm"], rows))
    return out


def gate_rows(res, prof):
    """Config full, offline, at the two acceptance noise levels: the rows ACC-H1 (good) and ACC-H3 (hard) are judged on."""
    return [r for r in res["per_game"] if r["config"] == "full" and r["profile"] == prof and r["mode"] == "offline"
            and round(r["sigma_p"], 2) in (0.15, 0.3)]


def gate_verdict(res, prof):
    """-> (verdict text, events, game-runs present, game-runs required). A zero on fewer game-runs than required
    (three games x seeds 1..harness.params.seeds x two noise levels) is not a pass."""
    rows = gate_rows(res, prof)
    need = {(g, sg, sd) for g in sorted({r["game"] for r in res["per_game"]}) for sg in (0.15, 0.3) for sd in range(1, int(idlib.P["seeds"]) + 1)}
    have = {(r["game"], round(r["sigma_p"], 2), r["seed"]) for r in rows}
    ev = sum(r["swap_events"] for r in rows if (r["game"], round(r["sigma_p"], 2), r["seed"]) in need)
    n, m = len(have & need), len(need)
    if not rows:
        return "not run", 0, 0, m
    if ev:
        return f"NOT met ({ev} swap events in {n} of {m} game-runs)", ev, n, m
    if n < m:
        return f"not evaluated ({n} of {m} game-runs, 0 swap events so far)", ev, n, m
    return f"met (0 swap events in {m} game-runs)", ev, n, m


def derated_note(by):
    """What every printed ACC-H3 verdict carries (OQ-13): the hard profile is read with an assigner de-rated for that
    recording, and the same recording read with good-video parameters (hard_uncalibrated) is counted beside it over the
    same two noise levels. Counted from the stored summary rows; a missing row prints as not run, never as zero."""
    xs = {m_: [by.get(("full", "hard_uncalibrated", sg, m_)) for sg in (0.15, 0.3)] for m_ in ("offline", "live")}
    if not all(x is not None for v in xs.values() for x in v):
        return "assigner de-rated for the hard recording; read with good-video parameters, `hard_uncalibrated`: not run; open question OQ-13"
    n = {m_: sum(x["swap_events"] for x in v) for m_, v in xs.items()}
    runs = sum(x["games"] for x in xs["offline"])
    return (f"assigner de-rated for the hard recording; read with good-video parameters, `hard_uncalibrated`: {n['offline']} offline / "
            f"{n['live']} live swap events in {runs} game-runs; open question OQ-13")


def purity_verdict(res):
    """ACC-H4 (chain purity): swap events on impure chains and labelled foreign boxes over the game-runs ACC-H1 (good)
    and ACC-H3 (hard) are judged on. Rows written before the metric existed do not count as run."""
    parts, bad, short = [], False, False
    for prof in ("good", "hard"):
        m = gate_verdict(res, prof)[3]
        rows = [r for r in gate_rows(res, prof) if r.get("impure_labelled_boxes") is not None]
        n = len({(r["game"], round(r["sigma_p"], 2), r["seed"]) for r in rows})
        if not rows:
            parts.append(f"`{prof}` not run")
            short = True
            continue
        ev = sum(r["swap_mechanism"].get("impure_chain", 0) for r in rows)
        lab = sum(r["impure_labelled_boxes"] for r in rows)
        parts.append(f"`{prof}` {ev} swap events on impure chains, {lab} labelled foreign boxes in {n} of {m} game-runs")
        bad |= bool(ev or lab)
        short |= n < m
    return ("NOT met" if bad else "not evaluated" if short else "met") + " (" + "; ".join(parts) + ")"


DANGER_PROFILES = ("poor_uncalibrated", "hard_uncalibrated", "good_all_ml")


def danger_verdict(res):
    """ACC-H5 (danger rows): every danger profile must have been run, and the de-rate check (derate_ok, written by the
    harness per detection set) must be false on every one of its runs: the harness has to be able to show an assigner
    that is not de-rated. The swap events of these rows are reported beside it; they are not a pass or fail of the pack."""
    runs = res.get("cue_stats_runs") or []
    parts, bad, short = [], False, False
    for prof in DANGER_PROFILES:
        cs = [c for c in runs if c["profile"] == prof and c.get("app_derate") is not None]
        if not cs:
            parts.append(f"`{prof}` not run")
            short = True
            continue
        dr = sorted(c["app_derate"] for c in cs)
        ok = sum(1 for c in cs if c.get("derate_ok"))
        rows = [r for r in res["per_game"] if r["config"] == "full" and r["profile"] == prof]
        ev = {m_: sum(r["swap_events"] for r in rows if r["mode"] == m_) for m_ in ("offline", "live")}
        parts.append(f"`{prof}` de-rate {dr[0]:.2f} to {dr[-1]:.2f}, derate_ok true in {ok} of {len(cs)} runs, swap events offline "
                     f"{ev['offline']}, live {ev['live']}")
        bad |= ok > 0
    return ("NOT met" if bad else "not evaluated" if short else "met") + " (" + "; ".join(parts) + ")"


def acceptance_table(res, by):
    """Every acceptance row with the requirement rows it answers and what the harness can say about it: the value at
    sigma_p 0.15 / 0.30 m on the good profile (config full), and the ceiling where the row has one."""
    rows = []
    gold = "needs the gold sample (MSU film)"
    g15, g30 = by.get(("full", "good", 0.15, "offline")), by.get(("full", "good", 0.3, "offline"))
    l15, l30 = by.get(("full", "good", 0.15, "live")), by.get(("full", "good", 0.3, "live"))
    full = [s_ for s_ in res["summary"] if s_["config"] == "full"]

    def pair(key, nd=3, src=(g15, g30)):
        if not all(src) or any(x.get(key) is None for x in src):
            return None
        return " / ".join(fmt(x[key], nd) for x in src)

    for a in SPEC["acceptance"]:
        i = a["id"]
        if i in ("ACC-H1", "ACC-H3"):
            v = gate_verdict(res, "good" if i == "ACC-H1" else "hard")[0]
            if i == "ACC-H3" and v != "not run":
                v += f"; {derated_note(by)}"
        elif i == "ACC-H4":
            v = purity_verdict(res)
        elif i == "ACC-H2":
            x = by.get(("naive_tracker", "good", 0.3, "offline"))
            v = "not run" if x is None else (f"met ({x['idsw']} switches)" if x["idsw"] > 0 else "NOT met")
        elif i == "ACC-1":
            v = "gold sample; on the harness see ACC-H1 and ACC-H3"
        elif i == "ACC-2":
            p_ = pair("swap_events", 0, (l15, l30))
            u_ = pair("live_uncaught_wrong_boxes", 0, (l15, l30))
            v = gold if p_ is None else f"harness, good, live: {p_} swap events in {l15['games']} + {l30['games']} game-runs" \
                + (f"; wrong live boxes no row covers: {u_}" if u_ is not None else "")
        elif i in ("ACC-3", "ACC-4", "ACC-5", "ACC-6", "ACC-10"):
            key, nd = {"ACC-3": ("idf1", 3), "ACC-4": ("coverage_of_view", 3), "ACC-5": ("min_player_coverage", 3),
                       "ACC-6": ("reconfirm_within_2s", 2), "ACC-10": ("restore_censored_share", 2)}[i]
            what = {"ACC-3": "IDF1", "ACC-4": "coverage of in-view frames", "ACC-5": "lowest player coverage",
                    "ACC-6": "share re-confirmed within 2 s", "ACC-10": "share never restored"}[i]
            p_ = pair(key, nd)
            if i == "ACC-6" and all((x or {}).get("reconfirm_pooled") for x in (g15, g30)):  # pooled, as in the results table
                p_ = " / ".join(fmt(x["reconfirm_pooled"]["within_2s"], 2) for x in (g15, g30))
            v = gold if p_ is None else f"harness, good, offline: {what} {p_} at 0.15 / 0.30 m"
            if i == "ACC-6" and p_ is not None and g15.get("reconfirm_pooled"):
                v += "; median " + " / ".join((f"{x['reconfirm_pooled']['median_s']:.1f} s" if x["reconfirm_pooled"]["median_s"] is not None
                                               else f"> {idlib.P['reconfirm_horizon_s']:.0f} s") for x in (g15, g30))
            if a.get("reachable_at"):
                v += f". Ceiling: {a['reachable_at']}"
        elif i == "ACC-7":
            keys = ("inv1_duplicates", "inv2_over_five", "inv3_outside_lineup", "inv4_chain_label_changes", "inv5_label_without_team")
            n = [sum(s_.get(k, 0) or 0 for s_ in full) for k in keys]
            have45 = any(s_.get("inv4_chain_label_changes") is not None for s_ in full)
            v = f"harness, config full: {sum(n[:3])} breaks of ID-INV-1..3" + (f", {n[3]} of ID-INV-4, {n[4]} of ID-INV-5" if have45 else
                                                                               " (ID-INV-4 and ID-INV-5: rows older than RV-40)")
        elif i == "ACC-8":
            vs = [(s_["profile"], s_["sigma_p"], s_["mode"], s_.get("acc8_pass"), s_.get("acc8_failed_bins")) for s_ in full
                  if s_.get("acc8_bins_judged")]
            bad = [f"{p_} {sg:.2f} {m_} (bins from {', '.join(map(str, fb))})" for p_, sg, m_, ok, fb in vs if ok is False]
            v = "not run (rows older than RV-40)" if not vs else (f"harness: met on {len(vs)} of {len(vs)} summary rows" if not bad else
                                                               f"harness: NOT met on {len(bad)} of {len(vs)} summary rows: " + "; ".join(bad))
        elif i == "ACC-9":
            ok = g15 and g15.get("context")
            v = "not run (rows older than RV-39)" if not ok else "reported (table Where the locked labels are): risk zone " \
                + " / ".join(f"{100 * x['context']['risk_zone']['coverage']:.1f} %" for x in (g15, g30)) + " at 0.15 / 0.30 m"
        elif i == "ACC-C1":
            xs = [s_ for s_ in full if s_["profile"] == "good" and round(s_["sigma_p"], 2) in (0.15, 0.3) and s_.get("cand_closed")]
            miss = sum(s_["cand_closed"] - s_["cand_closed_hit"] for s_ in xs)
            tot = sum(s_["cand_closed"] for s_ in xs)
            v = "not run (rows older than RV-42)" if not xs else (f"harness, good: {'met' if miss == 0 else 'NOT met'} ({miss} closed lists "
                                                               f"of {tot} without the true player, recall {1 - miss / tot:.4f})")
        elif i == "ACC-P1":
            v = "reported (probable tier table)" if any(s_.get("probable_labels") is not None for s_ in res["summary"]) else "not run"
        elif i in ("ACC-R1", "ACC-R2"):
            v = "not measurable on the harness (per-game check on our own film)"
        elif i == "ACC-H5":
            v = danger_verdict(res)
        else:
            v = gold
        rows.append([i, ", ".join(a.get("requirement_ids") or []) or "-", f"`{a['metric']}`", a["threshold"], v])
    return table(["Id", "Requirement", "Metric", "Threshold", "Harness status"], rows)


def results_section(res):
    if res is None:
        return ("_The harness has not been run yet (`python tools/specgen/identity/harness.py`)._", "", "")
    summ = [s for s in res["summary"]]
    by = {(s["config"], s["profile"], s["sigma_p"], s["mode"]): s for s in summ}
    games = sorted({r["game"] for r in res["per_game"]})
    frames = {}
    for r in res["per_game"]:
        frames[r["game"]] = max(frames.get(r["game"], 0), r["frames"])
    minutes = sum(frames.values()) * res.get("dt", 0.04) / 60
    prov, stale = provenance(res)
    tables = []
    for prof in SPEC["harness"]["cue_profiles"]:
        rows = []
        for cfg in CONFIG_ORDER:
            for sig in sorted({s["sigma_p"] for s in summ if s["profile"] == prof and s["config"] == cfg}):
                off, live = by.get((cfg, prof, sig, "offline")), by.get((cfg, prof, sig, "live"))
                if off is None:
                    continue
                rows.append([f"`{cfg}`", CONFIG_NOTE.get(cfg, ""), f"{sig:.2f}", off["swap_events"], live["swap_events"] if live else "-",
                             fmt(off["idf1"]), fmt(off["hota"]), fmt(off["coverage"]), fmt(live["coverage"]) if live else "-",
                             reconfirm_cell(off), off["games"]])
        if rows:
            note = SPEC["harness"]["cue_profiles"][prof]["note"]
            tables.append(f"**Cue profile `{prof}`** ({note}). Swaps are summed over the game-runs (games x seeds); the scores are weighted by "
                          "player boxes. Re-confirm (offline): median over ALL player-crossings / share within 2 s / share never "
                          f"labelled again within {idlib.P['reconfirm_horizon_s']:.0f} s; a median beyond that horizon prints as "
                          f"> {idlib.P['reconfirm_horizon_s']:.0f}.\n\n"
                          + table(["Config", "What it is", "sigma_p (m)", "Swaps offline", "Swaps live", "IDF1 offline", "HOTA offline",
                                   "Coverage offline", "Coverage live", "Re-confirm: median (s) / within 2 s / never", "Game-runs"], rows))
    # exposure and rate bounds (config full): a zero is a bound, not a proof
    erows = []
    for prof in SPEC["harness"]["cue_profiles"]:
        for sig in sorted({s["sigma_p"] for s in summ if s["profile"] == prof and s["config"] == "full"}):
            for mode in ("offline", "live"):
                x = by.get(("full", prof, sig, mode))
                e = x.get("exposure") if x else None
                if e:
                    erows.append([f"`{prof}`", f"{sig:.2f}", mode, f"{e['game_runs']} (seeds {', '.join(map(str, x['seeds']))})", fmt(e["play_minutes"], 0),
                                  fmt(e["labelled_player_hours"], 1), e["crossings"], e["chains"], e["swap_events"], x["runs_with_swaps"],
                                  fmt(e["rate_per_game"], 2), fmt(e["upper_per_game"], 2), fmt(e["upper_per_labelled_player_hour"]),
                                  f"{e['upper_per_crossing']:.1e}"])
    if erows:
        conf = int(round(100 * idlib.P["bound_confidence"]))
        tables.append(f"**Exposure and swap rate** (config `full`). A count of zero is a bound, not a proof: the last three columns are "
                      f"the one-sided {conf} % upper bounds on the rate the count supports (exact Poisson; 3.0 events when none is seen). "
                      f"A game is {idlib.P['game_minutes']:.0f} minutes of play.\n\n"
                      + table(["Cue profile", "sigma_p (m)", "Mode", "Game-runs", "Play (min)", "Labelled player-hours", "Crossings", "Chains",
                               "Swap events", "Runs with a swap", "Events per game", "Upper bound per game", "Upper bound per labelled player-hour",
                               "Upper bound per crossing"], erows))
    mrows = []
    for prof in SPEC["harness"]["cue_profiles"]:
        for sig in sorted({s["sigma_p"] for s in summ if s["profile"] == prof and s["config"] == "full"}):
            for mode in ("offline", "live"):
                x = by.get(("full", prof, sig, mode))
                if x and x.get("swap_mechanism"):
                    mc = x["swap_mechanism"]
                    mrows.append([f"`{prof}`", f"{sig:.2f}", mode, x["swap_events"]] + [mc.get(k, 0) for k in MECHANISMS]
                                 + [mc.get("cross_team", 0), mc.get("impure_chain", 0) if x.get("clean_chains") is not None else "-"])
    if mrows:
        tables.append("**Swap events by mechanism** (config `full`; attribution by co-occurrence with the simulated error, metric "
                      "`swap_mechanism`). `other` is what the rules do on their own: tracklet impurity and appearance. The last column "
                      "counts the events whose chain also holds boxes of the labelled player himself (the label is right, the box is "
                      "foreign: tracklet impurity); every other event is a wrong decision about a whole chain.\n\n"
                      + table(["Cue profile", "sigma_p (m)", "Mode", "Swap events"] + [k.replace("_", " ") for k in MECHANISMS]
                              + ["of which cross-team", "of which impure chain"], mrows))
    prows = []
    for prof in SPEC["harness"]["cue_profiles"]:
        for sig in sorted({s["sigma_p"] for s in summ if s["profile"] == prof and s["config"] == "full"}):
            for mode in ("offline", "live"):
                x = by.get(("full", prof, sig, mode))
                if x and x.get("clean_chains") is not None:
                    prows.append([f"`{prof}`", f"{sig:.2f}", mode, x["clean_chains"], x["impure_clean_chains"], x["impure_minority_boxes"],
                                  x["impure_teammate_boxes"], x["impure_opponent_boxes"], x["impure_non_player_boxes"],
                                  f"{1e6 * x['impure_minority_boxes'] / max(1, x['clean_chain_boxes']):.1f}", x["impure_labelled_boxes"]])
    if prows:
        tables.append("**Chain purity** (config `full`, metric `chain_purity`). Purity is measured, not guaranteed: a clean chain is "
                      "impure when its boxes belong to more than one true person; its minority boxes are the foreign ones. A foreign "
                      "box that carries a locked label is a swap.\n\n"
                      + table(["Cue profile", "sigma_p (m)", "Mode", "Clean chains", "Impure", "Foreign boxes", "of a teammate",
                               "of an opponent", "of a non-player", "Foreign boxes per million", "Foreign boxes with a label"], prows))
    tables.extend(extra_tables(res, by))
    tables.append("**Acceptance on the harness.**\n\n" + acceptance_table(res, by))
    full_good = [by.get(("full", "good", sg, "offline")) for sg in (0.15, 0.3)]
    naive = by.get(("naive_tracker", "good", 0.3, "offline"))
    head = prov + "\n\n" + (f"Three NBA SportVU 2015-16 games ({', '.join(games)}; {minutes:.0f} minutes of tracked play per seed) with true ids; "
                            "ids stripped, noise, broadcast view, occlusions, cuts and simulated cues added (section 14). ")
    if all(x is not None for x in full_good):
        v1 = gate_verdict(res, "good")
        head += (f"The spec (`full`, cue profile good) makes **{full_good[0]['swap_events']} swap events offline at sigma_p 0.15 m and "
                 f"{full_good[1]['swap_events']} at 0.30 m in {full_good[0]['games']} and {full_good[1]['games']} game-runs** "
                 f"(acceptance ACC-H1: {v1[0]}). ")
    v3 = gate_verdict(res, "hard")
    if v3[2]:
        fh = [by.get(("full", "hard", sg, "offline")) for sg in (0.15, 0.3)]
        head += (f"On the hard cue profile (error structure of real video, rates assumed) it makes **{fh[0]['swap_events'] if fh[0] else '-'} "
                 f"and {fh[1]['swap_events'] if fh[1] else '-'}** (ACC-H3: {v3[0]}; {derated_note(by)}). ")
    else:
        head += "The hard cue profile has not been run (ACC-H3: not run). "
    if naive is not None:
        head += f"A standard tracker on the same detections makes {naive['swap_events']} (sigma_p 0.30 m, good)."
    f = []
    s3 = {c: by.get((c, "good", 0.3, "offline")) for c in CONFIG_ORDER}
    if all(s3.get(c) for c in ("full", "naive_tracker")):
        f.append(f"- **Prevention, not repair.** The standard tracker extends tracks through crossings and keeps the first label: "
                 f"{s3['naive_tracker']['swap_events']} swap events at sigma_p 0.30 m. With the same detections and cues, pure tracklets, "
                 f"encounter groups and abstention give {s3['full']['swap_events']}.")
    if s3.get("naive_tracklets_full_catch"):
        f.append(f"- **Catching after the fact is not enough.** Giving the standard tracker every cue, live alarms and offline "
                 f"change-point splits still leaves {s3['naive_tracklets_full_catch']['swap_events']} swap events "
                 f"({s3['naive_tracklets_full_catch']['offline_splits']} splits applied): swaps must be prevented at the tracklet layer, "
                 "and alarms and splits are the safety net.")
    if s3.get("full_forced"):
        f.append(f"- **Abstention is necessary.** The same spec forced to always emit its best guess makes "
                 f"{s3['full_forced']['swap_events']} swap events, with coverage {fmt(s3['full_forced']['coverage'])} instead of "
                 f"{fmt(s3['full']['coverage'])}.")
    if s3.get("motion_team") and s3.get("motion_team_lineup"):
        f.append(f"- **Team colour and the lineup alone label nobody** (coverage {fmt(s3['motion_team']['coverage'])} and "
                 f"{fmt(s3['motion_team_lineup']['coverage'])}): they only decide which five candidates a box can be.")
    steps = [c for c in ("plus_jersey", "plus_appearance", "full") if s3.get(c)]
    if steps:
        def sw(c, mode):
            return " / ".join(str(by[(c, "good", sg, mode)]["swap_events"]) for sg in sigs_good if (c, "good", sg, mode) in by)
        sigs_good = sorted({s_["sigma_p"] for s_ in summ if s_["profile"] == "good" and s_["config"] in steps})
        f.append("- **Each identity cue adds coverage** (offline, sigma_p 0.30 m): " + "; ".join(
            f"`{c}` {fmt(s3[c]['coverage'])}" for c in steps) + ". Swap events at sigma_p " + " / ".join(f"{sg:.2f}" for sg in sigs_good)
            + " m where run: " + "; ".join(f"`{c}` offline {sw(c, 'offline')}, live {sw(c, 'live')}" for c in steps) + ".")
    if s3.get("full_no_jersey") and s3.get("full_no_lineup"):
        f.append(f"- **Dropping a cue costs coverage:** without jersey numbers {fmt(s3['full_no_jersey']['coverage'])} "
                 f"(swaps {s3['full_no_jersey']['swap_events']}); without the lineup {fmt(s3['full_no_lineup']['coverage'])} "
                 f"(swaps {s3['full_no_lineup']['swap_events']}).")
    fs = [by.get(("full", "good", sg, "offline")) for sg in (0.15, 0.3, 0.5)]
    if all(fs):
        f.append(f"- **Position precision sets the coverage.** At sigma_p 0.15 / 0.30 / 0.50 m the spec labels "
                 f"{fmt(fs[0]['coverage'])} / {fmt(fs[1]['coverage'])} / {fmt(fs[2]['coverage'])} of player boxes offline "
                 f"(swaps {fs[0]['swap_events']} / {fs[1]['swap_events']} / {fs[2]['swap_events']}). Two players closer than "
                 "about 4 sigma cannot be kept apart by motion, so their boxes wait on HOLD until a cue says who is who."
                 + (f" Stress row 0.75 m: {fmt(by[('full', 'good', 0.75, 'offline')]['coverage'])} "
                    f"(swaps {by[('full', 'good', 0.75, 'offline')]['swap_events']}): position precision is a precondition (ACC-R2), not a lever."
                    if ("full", "good", 0.75, "offline") in by else ""))
    for alt, what in (("masked_app", "a weaker appearance cue (skin- and head-masked crops, OQ-7)"), ("lit_jersey", "the jersey visibility published for hockey broadcast (OQ-3)")):
        fa = by.get(("full", alt, 0.3, "offline"))
        if fa and fs[1]:
            f.append(f"- **`{alt}`**: with {what} the spec labels {fmt(fa['coverage'])} of player boxes offline at sigma_p 0.30 m instead of "
                     f"{fmt(fs[1]['coverage'])} (swaps {fa['swap_events']}). The good-video coverage is an upper estimate until these are measured.")
    fp = [by.get(("full", "poor", sg, "offline")) for sg in (0.15, 0.3, 0.5)]
    fu = [by.get(("full", "poor_uncalibrated", sg, "offline")) for sg in (0.15, 0.3, 0.5)]
    if all(fp):
        f.append(f"- **Poor video** (720p, dim, blur), assigner calibrated for it: swaps {fp[0]['swap_events']} / {fp[1]['swap_events']} / "
                 f"{fp[2]['swap_events']}, coverage {fmt(fp[0]['coverage'])} / {fmt(fp[1]['coverage'])} / {fmt(fp[2]['coverage'])} at sigma_p "
                 "0.15 / 0.30 / 0.50 m: appearance no longer separates teammates, so almost every label waits for agreeing jersey reads "
                 "in separate views (REPEATED READ rule).")
    if all(fu):
        fu_live = [by.get(("full", "poor_uncalibrated", sg, "live")) for sg in (0.15, 0.3, 0.5)]
        sw_l = " / ".join(str(x["swap_events"]) if x else "-" for x in fu_live)
        if sum(x["swap_events"] for x in fu):
            f.append(f"- **Calibration is a safety rule, not a tuning detail.** The same poor video read with the good-video cue parameters "
                     f"makes {fu[0]['swap_events']} / {fu[1]['swap_events']} / {fu[2]['swap_events']} swap events offline (live {sw_l}; coverage "
                     f"{fmt(fu[0]['coverage'])} / {fmt(fu[1]['coverage'])} / {fmt(fu[2]['coverage'])}): overconfident appearance evidence locks "
                     "wrong labels. Cue parameters must be refitted per recording quality on labelled crops before any label is trusted.")
        else:
            danger = []
            for prof in ("hard_uncalibrated", "good_all_ml"):
                xs = [by.get(("full", prof, sg, m)) for sg in (0.15, 0.3, 0.5) for m in ("offline", "live")]
                if all(xs):
                    danger.append(f"`{prof}` {sum(x['swap_events'] for x in xs[0::2])} offline and {sum(x['swap_events'] for x in xs[1::2])} live")
            f.append(f"- **Calibration is a safety rule, not a tuning detail.** The same poor video read with the good-video cue parameters "
                     f"makes {fu[0]['swap_events']} / {fu[1]['swap_events']} / {fu[2]['swap_events']} swap events offline and {sw_l} live "
                     f"(coverage {fmt(fu[0]['coverage'])} / {fmt(fu[1]['coverage'])} / {fmt(fu[2]['coverage'])} instead of "
                     f"{fmt(fp[0]['coverage']) if fp[0] else '-'} / {fmt(fp[1]['coverage']) if fp[1] else '-'} / {fmt(fp[2]['coverage']) if fp[2] else '-'}): "
                     "the higher coverage is bought with over-confident evidence, and the 0.2.0 lock conditions catch most of it here, not all"
                     + (f" (the other danger rows over 0.15 / 0.30 / 0.50 m: {'; '.join(danger)} swap events)" if danger else "")
                     + ". Cue parameters must be refitted and de-rated per recording quality on labelled crops before any label is trusted (ACC-H5).")
    prow = []
    for prof in SPEC["harness"]["cue_profiles"]:
        for sg in (0.15, 0.3, 0.5):
            x = by.get(("full", prof, sg, "offline"))
            if x is not None and x.get("probable_labels") is not None:
                prow.append([f"`{prof}`", f"{sg:.2f}", x["swap_events"], fmt(x["coverage"]), fmt(x["probable_coverage_gain"]),
                             fmt(x["coverage_with_probable"]), x["probable_labels"], x["probable_wrong_frames"],
                             fmt(x["probable_error_rate"], 4), x["probable_wrong_events"]])
    if prow:
        tables.append("**Probable tier** (owner decision OD-8: offline only, flagged, shown to viewers, never feeds stats; config `full`). "
                      "Locked swaps and coverage are the locked tier's own numbers and do not change; probable errors are logged "
                      "here and are not locked swaps.\n\n"
                      + table(["Cue profile", "sigma_p (m)", "Locked swaps", "Locked coverage", "Probable gain", "Coverage with probable",
                               "Probable labels", "Probable wrong", "Probable error rate", "Probable wrong runs"], prow))
        g3 = by.get(("full", "good", 0.3, "offline"))
        if g3 and g3.get("probable_labels") is not None:
            f.append(f"- **Probable tier** (OD-8, offline, flagged, never in stats): at sigma_p 0.30 m on good video it adds "
                     f"{fmt(g3['probable_coverage_gain'])} of player boxes ({fmt(g3['coverage'])} -> {fmt(g3['coverage_with_probable'])}) "
                     f"with {g3['probable_wrong_frames']} wrong of {g3['probable_labels']} probable labels "
                     f"(error rate {fmt(g3['probable_error_rate'], 4)}, {g3['probable_wrong_events']} wrong runs); locked swaps unchanged.")
    fg = by.get(("full", "good", 0.3, "offline"))
    if fg and fg.get("calibration"):
        f.append("- **Posterior calibration** (`full`, good, sigma_p 0.30 m, offline): " + "; ".join(
            f"posterior {b['bin'][0]}-{b['bin'][1]}: {b['labels']} labels, {b['wrong']} wrong" for b in fg["calibration"]) + ".")
    if summ:
        def inv_of(s_):
            return s_.get("inv1_duplicates", 0) + s_.get("inv2_over_five", 0) + s_.get("inv3_outside_lineup", 0)
        inv = sum(inv_of(s_) for s_ in summ)
        bad = sorted({s_["config"] for s_ in summ if inv_of(s_)})
        dg = sum(s_.get("dup_guard", 0) for s_ in summ)
        dgc = sorted({s_["config"] for s_ in summ if s_.get("dup_guard", 0)})
        inv_full = sum(inv_of(s_) for s_ in summ if s_["config"] == "full")
        f.append(f"- Invariants ID-INV-1 to ID-INV-3: {inv_full} breaks in config `full` over every cue profile and noise level; {inv} over "
                 "every config" + (f" (configs: {', '.join(f'`{c}`' for c in bad)})" if bad else "") + ". Since 0.2.0 every hit of the "
                 f"duplicate guard counts as an ID-INV-1 break (ACC-7); the guard removed a repeated label {dg} times"
                 + (f" (configs: {', '.join(f'`{c}`' for c in dgc)}: the configs that never abstain)" if dgc else "") + ".")
    f.append("- The cue error rates are assumptions (section 14); the real jersey read rate and OCR error on our recordings are the "
             "largest unknowns (open question OQ-3).")
    return head, "\n\n".join(tables), "\n".join(f)


MECHANISMS = ["same_kit_non_player", "official", "lineup_wrong", "overlap_unflagged", "colour_run", "jersey_misread", "other"]


def cue_stats_table(res):
    """What each cue profile assumes, in the units the literature reports (measured on the simulated detections)."""
    cs = (res or {}).get("cue_stats") or []
    if not cs:
        return "_Not in the results file yet (written by the harness from 0.2.0 on)._"
    rows = [[f"`{c['profile']}`", c["runs"], fmt(c["legible_frame_share"]), fmt(c["sightings_per_visible_s"], 2), fmt(c["no_read_window_share"]),
             fmt(c["app_rank1_teammates"], 2), fmt(c["app_rank1_teammates_lookalikes"], 2),
             f"{c['pbp_rows']['rows']} / {c['pbp_rows']['late']} / {c['pbp_rows']['missing']} / {c['pbp_rows']['wrong_player']}",
             fmt(c.get("app_kappa_fit"), 1), derate_cell(c), sigma_est_cell(res, c["profile"])]
            for c in cs]
    lit = ["published", "-", "0.059 hockey, 0.122 soccer", "-", "0.504 hockey 720p", "0.90-0.91 unmasked crops", "-", "-", "-", "-", "-"]
    lim = idlib.P["evidence_derate"] * (1 + idlib.P["derate_tolerance"])
    return table(["Cue profile", "Runs", "Player boxes with a jersey read", "Sightings per visible second",
                  f"{idlib.P['sighting_window_s']} s windows without a read", "Appearance rank-1 among on-court teammates", "Same, look-alike pairs",
                  "Lineup rows: all / late / missing / wrong player", "Fitted appearance concentration",
                  f"De-rate of the assigner (kappa_app / fitted; EVIDENCE DE-RATE asks <= {lim:.2f})",
                  "sigma_p estimated / simulated (SIGMA ESTIMATE; median per simulated sigma_p)"], rows + [lit])


def sigma_est_cell(res, prof):
    """Median of estimated / simulated sigma_p over the runs of one cue profile, per simulated noise level: the estimate
    is not equally good everywhere, so one figure over all levels would hide where it is low."""
    by = {}
    for c in res.get("cue_stats_runs") or []:
        if c["profile"] == prof and c.get("sigma_p_estimated") and c["sigma_p"] > 0:
            by.setdefault(round(c["sigma_p"], 2), []).append(c["sigma_p_estimated"] / c["sigma_p"])
    return "; ".join(f"{sg:.2f} m: {sorted(v)[len(v) // 2]:.2f}" for sg, v in sorted(by.items())) or "-"


def derate_cell(c):
    """De-rate of one cue profile (mean over its runs) and whether it keeps the EVIDENCE DE-RATE rule."""
    v = c.get("app_derate")
    if v is None:
        return "-"
    return f"{v:.2f} ({'ok' if v <= idlib.P['evidence_derate'] * (1 + idlib.P['derate_tolerance']) else 'NOT de-rated'})"


def build():
    tpl = (HERE / "doc_template.md").read_text()
    res = json.loads(RESULTS.read_text()) if RESULTS.exists() else None
    head, rtable, findings = results_section(res)
    rep = {
        "DATE": SPEC["date"], "VERSION": SPEC["version"], "STATUS": SPEC["status"], "RESULTS_FILE": SPEC["harness"]["results_file"],
        "P_LOCK": idlib.P["p_lock"], "HEADLINE": head, "RESULTS_TABLE": rtable, "FINDINGS": findings,
    }
    rq = SPEC["requirement"]
    rs = rq.get("recording_standard")
    rep["CONSTRAINTS"] = "\n".join(f"- {c}" for c in SPEC["standing_constraints"]) + \
        "\n\nForbidden as cues: " + ", ".join(f"`{c}`" for c in SPEC["forbidden_cues"]) + "." + \
        (f"\n\n**Zero swaps.** {rq['zero_swaps']}" if rq.get("zero_swaps") else "") + \
        (f"\n\n**Recording standard ({rs['acceptance']}).** {rs['rule']} Why: {rs['why']}." if rs else "")
    r = SPEC["research"]
    rep["RESEARCH"] = r["summary"].strip() + "\n\n" + table(["Source", "What it supports"], [[f"[{s['ref']}]({s['url']})", s["supports"]] for s in r["sources"]]) \
        + "\n\n" + r["provider_note"].strip()
    rep["PRINCIPLES"] = table(["Id", "Rule", "Why"], [[p["id"], p["rule"], p["why"]] for p in SPEC["design_principles"]])
    rp = SPEC["reference_pack"]
    parts = [rp["summary"]]
    for key, title in (("per_player_season", "Per player, per season"), ("per_player_game_card", "Per player, per game (appearance card)"),
                       ("per_team_game_kit", "Per team, per game (kit card)")):
        blk = rp[key]
        if "filled" in blk:
            title += f". Filled {blk['filled']}"
        rows = [[f"`{k}`", v.get("type", ""), v.get("source", v.get("unit", "")), v.get("why", "")] for k, v in blk["fields"].items()]
        parts.append(f"**{title}.**\n\n" + table(["Field", "Type", "Source", "Why"], rows))
    parts.append(f"Privacy: {rp['privacy']}")
    rep["PACK"] = "\n\n".join(parts)
    cues = []
    for c in SPEC["cues"]:
        s = [f"### 6.{c['order']} `{c['id']}`", "", f"- **Observation:** {c['observation']}", f"- **Model:** {c['model'].strip()}",
             f"- **Valid when:** {c['validity']}"]
        if c.get("hard_cases"):
            s.append("- **Hard cases:** " + "; ".join(c["hard_cases"]))
        s += ["", params_table(c.get("params") or {})]
        cues.append("\n".join(s))
    cues.append("### Common to all cues\n\n" + (esc(SPEC["cue_common"]["rule"]) + "\n\n" if SPEC["cue_common"].get("rule") else "")
                + params_table(SPEC["cue_common"]["params"]))
    rep["CUES"] = "\n\n".join(cues)
    rules = []
    for sec, title in (("tracklets", "7.1 Tracklets"), ("chains", "7.2 Chains"), ("assignment", "7.3 Joint assignment")):
        b = SPEC[sec]
        rules.append(f"### {title}\n\n{b['summary']}\n\n```text\n{b['rule'].rstrip()}\n```\n\n{params_table(b['params'])}"
                     + (f"\n\nOutputs: {', '.join(b['outputs'])}." if b.get("outputs") else ""))
    rep["RULES"] = "\n\n".join(rules)
    sm = SPEC["state_machine"]
    rep["STATE_MACHINE"] = sm["summary"] + "\n\n" + table(["State", "Meaning"], [[f"`{k}`", v] for k, v in sm["states"].items()]) + "\n\n" \
        + table(["Id", "From", "To", "When"], [[t["id"], ", ".join(t["from"]) if isinstance(t["from"], list) else t["from"], t["to"], t["when"]]
                                                for t in sm["transitions"]]) \
        + "\n\nInvariants checked on every frame:\n\n" + "\n".join(f"- **{i['id']}**: {i['rule']}" for i in sm["invariants"])
    sc = SPEC["swap_catch"]
    rep["SWAP_CATCH"] = f"{sc['summary']}\n\n```text\n{sc['rule'].rstrip()}\n```\n\n{params_table(sc['params'])}"
    ca = SPEC["confidence_and_abstention"]
    rep["ABSTAIN"] = f"```text\n{ca['rule'].rstrip()}\n```\n\n{params_table(ca['params'])}"
    rep["HARD_CASES"] = table(["Id", "Case", "Handling", "Test"], [[h["id"], h["case"], h["handling"],
                                                                      f"`{h['test']}`" if h["test"] != "none" else f"none: {h['reason']}"]
                                                                     for h in SPEC["hard_cases"]])
    o = SPEC["outputs"]
    rep["OUTPUTS"] = "\n".join(
        f"- **{k.replace('_', ' ')}**: " + ", ".join(f"`{x}`" for x in v["fields"]) + (f". {v['rule']}" if v.get("rule") else "")
        for k, v in o.items() if k != "tables")
    if o.get("tables"):
        tb = o["tables"]
        rep["OUTPUTS"] += f"\n\n**Tables these outputs need (proposal, `{tb['change_set']}`).** {tb['status']} {tb['why']}\n\n" \
            + table(["Table", "Change", "What", "Why"], [[f"`{x['table']}`", x["change"], x["what"], x["why"]] for x in tb["changes"]])
    rep["METRICS"] = table(["Id", "Metric", "Definition"], [[f"`{m['id']}`", m["name"], m["definition"]] for m in SPEC["metrics"]]) + "\n\n" \
        + table(["Id", "Requirement", "Metric", "Scope", "Threshold", "If it fails"],
                [[a["id"], ", ".join(a.get("requirement_ids") or []) or "-", f"`{a['metric']}`", a["scope"], a["threshold"], a["on_fail"]]
                 for a in SPEC["acceptance"]]) \
        + f"\n\n**Gold sample.** {SPEC['gold_sample']['plan']}" \
        + ("\n\n**Requirement map** (live requirements document; every identity row is mapped or out of scope with a reason).\n\n"
           + table(["Requirement", "What it asks", "Pack", "Status"], [[x["id"], x["asks"], ", ".join(x.get("acceptance") or []) or "-",
                                                                        x["status"]] for x in SPEC["requirement_map"]])
           if SPEC.get("requirement_map") else "") \
        + ("\n\n**Proposed requirement wording** (for the requirements session; nothing in the requirements files was edited).\n\n"
           + table(["Requirement", "Now", "Proposed", "Why"], [[x["id"], x["now"], x["proposed"], x["why"]]
                                                                for x in SPEC["requirement_proposals"]])
           if SPEC.get("requirement_proposals") else "")
    h = SPEC["harness"]
    prof_keys = list(h["cue_profiles"]["good"])
    prof_keys += [k for k in h["cue_profile_options"] if any(k in p_ for p_ in h["cue_profiles"].values())]

    def cell(v):
        if isinstance(v, list):
            return ", ".join(map(str, v))
        if isinstance(v, dict):
            return "; ".join(f"{a} {b}" for a, b in v.items()) or "none (YAML values)"
        return v
    prof_rows = [[k] + [cell(h["cue_profiles"][p].get(k, "off" if k in h["cue_profile_options"] else {} if k == "assigner_overrides" else ""))
                        for p in h["cue_profiles"]] for k in prof_keys]
    opt_rows = [[f"`{k}`", cell(v["default"]) if v["default"] is not None else "none", v["unit"], v["meaning"], v["basis"]]
                for k, v in h["cue_profile_options"].items()]
    cfg_rows = [[f"`{k}`", v["tracklets"], ", ".join(v["cues"]), v["lineup"], v["abstain"], v["alarms"], v["splits"], v.get("note", "")]
                for k, v in h["configs"].items()]
    rep["HARNESS"] = h["summary"].strip() + f"\n\nData: {h['data']}\n\n" + params_table(h["params"]) \
        + f"\n\n{h['calibration_note']}" \
        + f"\n\nNoise grid sigma_p: {', '.join(map(str, h['noise_grid_sigma_p_m']))} m (white + AR(1) mix of tools/specgen/movement/sim.py). {h['noise_grid_note']}" \
        + "\n\nHeights are not in SportVU; they are drawn per roster position (G / F / C mean and sd: " \
        + "; ".join(f"{k} {v[0]} / {v[1]} m" for k, v in h["height_by_position_m"].items()) + ")." \
        + "\n\n**Cue profiles** (simulator truth; the assigner keeps the YAML cue parameters except for the row " \
          "assigner_overrides):\n\n" \
        + table(["Field"] + list(h["cue_profiles"]), prof_rows) \
        + "\n\n**Optional error models** (switched on by " + " and ".join(f"`{p_}`" for p_, v in h["cue_profiles"].items()
                                                                          if any(k in v for k in h["cue_profile_options"])) \
        + "; off in every other profile; every one draws from a side random stream, so the stored profiles good, poor and " \
          "poor_uncalibrated reproduce the 0.1.1 detections bit for bit when the box-order shuffle is off):\n\n" \
        + table(["Option", "Off value", "Unit", "What it simulates", "Basis"], opt_rows) \
        + "\n\n**What each profile assumes, in literature units** (measured on the simulated detections; compare with our own film, OQ-3 and OQ-7):\n\n" \
        + cue_stats_table(res) \
        + f"\n\n**What this harness cannot show.** {h['cannot_show'].strip()}" \
        + "\n\n**Configs** (ablations of the spec):\n\n" + table(["Config", "Tracklets", "Cues", "Lineup", "Abstain", "Alarms", "Splits", "Note"], cfg_rows) \
        + ("\n\nProduction-only parameters (act on pixels, OCR scores, crop banks or the gold sample; the harness has none): "
           + ", ".join(f"`{p}`" for p in SPEC["production_only_params"]) + ".")
    rep["QUESTIONS"] = "\n".join(f"- **{q['id']}**: {q['question']}" + (f" **{q['decision']}**" if q.get("decision") else "")
                                  for q in SPEC["open_questions"])
    if SPEC.get("open_items"):
        rep["QUESTIONS"] += "\n\n**Action items**\n\n" + table(["Id", "Action", "Owner", "Status"], [
            [x["id"], x["action"], x["owner"], x["status"]] for x in SPEC["open_items"]])
    if SPEC.get("planned_work"):
        rep["QUESTIONS"] += "\n\n**Planned work (coverage levers)**\n\n" + table(["Id", "Lever", "Why", "How it is measured"], [
            [x["id"], x["lever"], x["why"], x["measure"]] for x in SPEC["planned_work"]])
    jr = []
    for j in SPEC["journal"]:
        jr.append(f"**{j['version']} ({j['date']})**\n\n" + "\n".join(f"- {c}" for c in j["changes"])
                  + ("\n\n" + table(["Id", "What", "Why", "Evidence"], [[x["id"], x["what"], x["why"], x["evidence"]]
                                                                        for x in j["decisions"]]) if j.get("decisions") else ""))
    if SPEC.get("review_round_1"):
        rr = SPEC["review_round_1"]
        jr.append("**Review round 1 (self-review against the requirements and hard cases)**\n\n"
                  + table(["Id", "Finding", "Fix", "Evidence"], [[x["id"], x["finding"], x["fix"], x["evidence"]] for x in rr]))
    if SPEC.get("review_round_2"):
        rr = SPEC["review_round_2"]
        jr.append("**Review round 2 (independent lenses, 11 Nov 2026)**\n\n"
                  + table(["Id", "Finding", "Fix", "Evidence"], [[x["id"], x["finding"], x["fix"], x["evidence"]] for x in rr]))
    rep["JOURNAL"] = "\n\n".join(jr)
    out = tpl
    for k, v in rep.items():
        out = out.replace("{{" + k + "}}", str(v))
    return out


def checks(text):
    errs = []
    if re.search(r"\{\{[A-Z_]+\}\}", text):
        errs.append("placeholder left")
    for name in idlib.P:
        if f"`{name}`" not in text:
            errs.append(f"param {name} missing")
    for h in SPEC["hard_cases"]:
        if h["id"] not in text:
            errs.append(f"hard case {h['id']} missing")
    for a in SPEC["acceptance"]:
        if a["id"] not in text:
            errs.append(f"acceptance {a['id']} missing")
    for t in SPEC["state_machine"]["transitions"]:
        if t["id"] not in text:
            errs.append(f"transition {t['id']} missing")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--results", default=None, help="preview on another results file (a gate file); never with --check")
    a = ap.parse_args()
    if a.results:
        global RESULTS
        RESULTS = Path(a.results)
    text = build()
    errs = checks(text)
    if errs:
        print("\n".join(errs))
        sys.exit(1)
    out = Path(a.out)
    if a.check:
        if not out.exists() or out.read_text() != text:
            print(f"{out} is out of date: run python tools/specgen/identity/gen_doc.py")
            sys.exit(1)
        return
    out.write_text(text)
    print(f"wrote {out} ({len(text.splitlines())} lines)")


if __name__ == "__main__":
    main()
