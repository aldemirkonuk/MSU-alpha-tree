"""Generate the two pages of the gold-v1 labelling plan (baseline 7).

  docs/data/gold_v1_plan.md   the plan: what is labelled, how many, in which order, at what cost
  docs/data/gold_v1_guide.md  the labelling guide (phase gate P0.9), a draft for the owner's review
  docs/data/gold_v1_sets.md   the full record of every label set (reference for the plan)

All three are generated from config/gold_v1/*.yaml and results/gold_test/*.json, with the fixed prose of
doc_template.md, guide_template.md and sets_template.md. Do not edit the pages by hand.

Usage: python tools/specgen/gold/gen_doc.py [--page plan|guide|sets|all] [--check]
--check regenerates in memory and exits non-zero if a page on disk differs (used by the tests).
Before writing, the script checks that every set id, acceptance id, gate, pass, cut, question, follow-up and
parameter is on the plan page, that every set, general rule, anchor and consistency check is on the guide, that
no {{PLACEHOLDER}} is left and that neither page holds a private key, a clip path or a length in feet.
The private research files are not read: the pages are the same on any machine.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gllib  # noqa: E402
import power  # noqa: E402

ROOT = gllib.REPO
OUT = {"plan": ROOT / "docs" / "data" / "gold_v1_plan.md", "guide": ROOT / "docs" / "data" / "gold_v1_guide.md",
       "sets": ROOT / "docs" / "data" / "gold_v1_sets.md"}
TEMPLATE = {"plan": HERE / "doc_template.md", "guide": HERE / "guide_template.md", "sets": HERE / "sets_template.md"}
PAGES = ["plan", "guide", "sets"]
ROW_FIELDS = {"game_code", "labeller", "confirmed_by", "status", "inclusion_probability"}   # stored with every label
GUIDE_FILE = gllib.PACK_DIR / "guide.yaml"
RESULTS = ROOT / "results" / "gold_test"
AREAS = [("VIS", "sets_vision", "Vision sets (gates G1 to G4, G8 and the identity pack)"),
         ("STA", "sets_state", "State sets (gates G5 to G7 and the live-state pack)"),
         ("TAC", "sets_tactics", "Tactics sets (phases P2 to P5 and the movement grammar)")]
FEET_RE = re.compile(r"\b\d+(?:\.\d+)?\s?(?:ft|feet|foot)\b")
AMBIGUOUS_PARAM_NAMES = {"visits", "saves_h"}   # one per pass and per reduction: they are printed in those tables


# ------------------------------------------------------------------------------------------------------------ loading
def load():
    core, sets = gllib.load_core(), gllib.load_sets()
    extras = {stem: gllib.load_yaml_strict(gllib.PACK_DIR / f"{stem}.yaml") for stem in gllib.SET_FILES}
    return {"core": core, "sets": sets, "extras": extras,
            "guide": gllib.load_yaml_strict(GUIDE_FILE),
            "budget": json.loads((RESULTS / "budget.json").read_text()),
            "sampler": json.loads((RESULTS / "sampler.json").read_text())}


# ------------------------------------------------------------------------------------------------------------ helpers
def esc(s):
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        assert len(r) == len(header), (header, r)
        out.append("| " + " | ".join(esc(x) for x in r) + " |")
    return "\n".join(out)


def num(x):
    """Numbers as the page prints them: thousands separators for whole numbers, floats as stored."""
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, int):
        return f"{x:,}"
    if isinstance(x, float):
        return f"{x:,.0f}" if x == int(x) and abs(x) >= 1000 else f"{x:g}"
    if isinstance(x, list):
        return ", ".join(num(v) for v in x)
    return str(x)


def hrs(x):
    return f"{float(x):.2f}"


def bullets(items):
    return "\n".join(f"- {x}" for x in items)


def numbered(items):
    return "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1))


def params_table(block):
    rows = [[f"`{k}`", num(p["value"]), p.get("unit", ""), p.get("why", ""), p.get("evidence", "")]
            for k, p in block.items() if gllib.is_param(p)]
    return table(["Parameter", "Value", "Unit", "Why", "Evidence"], rows)


def call_text(call):
    if not isinstance(call, dict):
        return str(call)
    args = ", ".join(f"{k}={num(v)}" for k, v in (call.get("args") or {}).items())
    return f"{call.get('fn')}({args})"


def by_id(sets):
    return sorted(sets.items(), key=lambda kv: kv[1]["id"])


def by_order(sets):
    return sorted(sets.items(), key=lambda kv: kv[1]["order"])


def set_name(d, sid):
    for _, r in d["sets"].items():
        if r["id"] == sid:
            return r["name"]
    return sid


# ----------------------------------------------------------------------------------------------- plan: the one screen
def one_screen(d):
    core, b = d["core"], d["budget"]
    sch = b["schedules"]
    rows = []
    for key, label in (("minimum", "Minimum: opens G1 to G8 on the three core games"), ("full", "Full plan: every set")):
        s = sch[key]
        rows.append([label, s["sets"], num(s["labels"]), hrs(s["hours"]), hrs(s["reshow_hours"]), s["clock_hours"],
                     s["weeks"]["2h"], s["weeks"]["5h"], s["weeks"]["10h"]])
        if key == "minimum":
            rows.append(["Minimum, only the parts a gate reads", s["sets"], "-", hrs(s["gate_parts_hours"]), "-",
                         s["gate_parts_clock_hours"], s["gate_parts_weeks"]["2h"], s["gate_parts_weeks"]["5h"],
                         s["gate_parts_weeks"]["10h"]])
    w2, w5, w10 = (core["budget"]["params"][k]["value"] for k in ("weekly_budget_h", "weekly_budget_mid_h", "weekly_budget_high_h"))
    hg, s2 = sch["hold_game"], sch["stage_2"]
    rows.append(["The hold game G04, after the freeze of gold-v1.0 (in neither schedule)", len(hg["sets"]), "-", hrs(hg["hours"]), "-",
                 hg["clock_hours"], num(round(hg["clock_hours"] / w2, 1)), num(round(hg["clock_hours"] / w5, 1)),
                 num(round(hg["clock_hours"] / w10, 1))])
    rows.append(["Stage 2, only on its trigger (in neither schedule)", len(s2["sets"]), "-", hrs(s2["hours"]), "-", "-", "-", "-", "-"])
    out = [table(["Schedule", "Sets", "Labels", "Active hours", "Re-show hours", "Clock hours", "Weeks at 2 h",
                  "at 5 h", "at 10 h"], rows)]
    status = core["budget"]["schedules"]["status"]
    out.append(status[0].upper() + status[1:])
    p = core["budget"]["params"]
    dense = next((q["labels"] for q in d["sets"]["identity_player_frames"]["n"]["parts"] if q["name"] == "dense_truth"), 0)
    full = sch["full"]["labels"]
    out.append(
        f"Active hours are Aldemir's own time with the pre-labelling the records allow and no more. Clock hours add "
        f"{num(100 * p['overhead_share']['value'])} % for pauses and tool friction (`overhead_share`, measured on his "
        f"turnover pass) and the blind re-show ({num(100 * p['reshow_share']['value'])} % of the items, at least "
        f"{b['params']['reshow_min_items']} per set). Session time is not in these figures. Of the {num(full)} labels, "
        f"{num(dense)} are player-frames of the dense identity tracks: truth read off tracks he has verified, not single "
        f"decisions. The labels he makes or confirms one by one are {num(full - dense)}.")
    ar = b["by_area"]
    out.append("Per area, before the overlap credit: " + "; ".join(
        f"{name.split(' (')[0].lower()} {ar[a]['sets']} sets, {num(ar[a]['labels'])} labels, {hrs(ar[a]['hours'])} h"
        for a, _, name in AREAS) + ".")
    return "\n\n".join(out)


def first_hours(d, limit=10.0):
    core, b = d["core"], d["budget"]
    notes = core["set_index"]["order_notes"]
    lines, prev = [], 0.0
    for s in b["sets"]:
        end = s["clock_hours_to_here"]
        name = f"**{s['id']} {set_name(d, s['id'])}**"
        if end <= limit:
            lines.append(f"{name}: finished at {num(end)} clock hours. Buys: {'; '.join(s['unlocks'])}.")
        else:
            share = (limit - prev) / (end - prev)
            lines.append(f"{name}: about {round(100 * share)} % done at {num(limit)} clock hours (it ends at "
                         f"{num(end)}). It buys, when finished: {'; '.join(s['unlocks'])}.")
            break
        prev = end
    p = core["budget"]["params"]
    w2 = limit / p["weekly_budget_h"]["value"]
    w5 = limit / p["weekly_budget_mid_h"]["value"]
    head = (f"The first {num(limit)} clock hours are {num(w2)} weeks at {num(p['weekly_budget_h']['value'])} h a week "
            f"and {num(w5)} weeks at {num(p['weekly_budget_mid_h']['value'])} h. In the order of the plan they buy:")
    tail = [f"Order {k}: {v}" for k, v in notes.items() if int(k) <= len(lines)]
    return head + "\n\n" + numbered(lines) + "\n\nWhy these come first:\n\n" + bullets(tail)


TIER_NAMES = {"must_be_right": "99 %", "hard": "95 %", "no_share": "-"}


def order_table(d):
    rows = []
    for s in d["budget"]["sets"]:
        if s.get("dropped"):
            rows.append([s["order"], f"{s['id']} {set_name(d, s['id'])}", s["gate"], "dropped", "-", "-", "-", "-", "-", "-", "-",
                         "dropped by the owner on 3 Dec 2026; the record is kept until its row is removed"])
            continue
        rows.append([s["order"], f"{s['id']} {set_name(d, s['id'])}", s["gate"], "yes" if s["in_minimum"] else "",
                     TIER_NAMES.get(s.get("tier"), "-"), num(s["labels"]), hrs(s["hours"]), s["clock_hours_to_here"],
                     s["week_to_here"]["2h"], s["week_to_here"]["5h"], s["week_to_here"]["10h"], "; ".join(s["unlocks"])])
    out = table(["Order", "Set", "Gate or phase", "Minimum", "Tier", "Labels", "Active h", "Clock h so far",
                 "Week at 2 h", "at 5 h", "at 10 h", "Unlocks"], rows)
    return d["core"]["budget"]["order_rule"] + "\n\n" + out


def build_section(d):
    """The build of docs/build/MISSION.md: the truth of every layer, the milestones, the tiers and the build rule."""
    core, b = d["core"], d["core"]["build"]
    st = core["statistics"]["build_rule"]
    out = [b["rule"]]
    out.append("**Layers.**\n\n" + table(["Layer", "Gives", "Scoreboard number", "Hand truth (set: parts)", "Needs no label", "Row still to write"], [
        [k, v["gives"], v["scoreboard"],
         "; ".join(f"{sid}: {', '.join(x.replace('_', ' ') for x in parts)}" for sid, parts in (v.get("sets") or {}).items()) or "none",
         v.get("no_label", ""),
         (f"{v['row_pending']['what']} ({v['row_pending']['follow_up']})" if v.get("row_pending") else "")]
        for k, v in b["layers"].items()]))
    out.append("**Milestones.**\n\n" + table(["Milestone", "Exit test", "Sets that hold its truth"], [
        [k, v["exit"], (", ".join(v["sets"]) or "no hand label")
         + "".join(f". Waits for the owner ({x['pending_question']}): {x['set']}. {x['why'][0].upper()}{x['why'][1:]}"
                   for x in v.get("pending") or [])]
        for k, v in b["milestones"].items()]))
    out.append("**The build rule against the within-gold rule.** " + st["what"] + " " + st["how_it_differs"] + " " + st["reading"]
               + "\n\n" + table(["Target", "Tolerance of this pack", "Effective labels, no error at all", "Games for that",
                                  "Effective labels at the policy", "Games for that"], [
                   [a["target"], a["tolerance"], num(a["expect"]["strict_n_eff"]), a["expect"]["strict_games"],
                    num(a["expect"]["policy_n_eff"]), a["expect"]["policy_games"]] for a in st["anchors"]])
               + "\n\n" + st["verdict"])
    tiers = core["set_index"]["tiers"]
    out.append("**Two accuracy tiers.**\n\n" + bullets([f"**99 % tier (must be right).** {tiers['must_be_right']}",
                                                         f"**95 % tier (hard).** {tiers['hard']}", tiers["reading"]]))
    out.append("**Per set: the tier it serves and what that tier needs** (`results/gold_test/budget.json`, build_rule).\n\n" + table(
        ["Order", "Set", "Tier", "Gold games", "icc between games", "Most effective labels those games give",
         "Games for a system with no error", "Games at the policy", "Build-rule verdict"],
        [[r["order"], f"{r['id']} {set_name(d, r['id'])}", TIER_NAMES.get(r["tier"], "-"), r.get("games_in_gold", "-"),
          r.get("icc_game", "-"), num(r["ceiling_n_eff"]) if "ceiling_n_eff" in r else "-", r.get("strict_games", "-"),
          r.get("policy_games", "-"), r.get("verdict", "dropped")] for r in d["budget"]["build_rule"]]))
    pb, vp = b["play_by_play"], b["video_pool"]
    out.append("**Play-by-play as truth.** " + pb["what"] + "\n\n" + params_table({k: pb[k] for k in ("games_held", "with_video_held_out")})
               + "\n\n" + bullets(pb["re_sized"]) + "\n\n" + pb["cannot"])
    out.append("**New recordings.** " + vp["role"] + "\n\n" + params_table({"new_recordings": vp["new_recordings"]}))
    return "\n\n".join(out)


# -------------------------------------------------------------------------------------------------------- plan: games
def games(d):
    core, sm = d["core"], d["sampler"]
    gp = core["game_pool"]
    out = [gp["what"]]
    out.append("**Roles.**\n\n" + table(["Role", "Games", "Codes", "What it is for"], [
        [k, r["games"], ", ".join(r["codes"]) or "-", r["what"]] for k, r in gp["roles"].items() if isinstance(r, dict)]))
    def _note(g):
        bits = ["added after the draw"] if g.get("added_after_the_draw") else []
        if g.get("same_game_as"):
            bits.append(f"a second recording of the game {g['same_game_as']}")
        if g.get("development"):
            bits.append(f"{g['development']} game")
        return "; ".join(bits)
    out.append("**The draw, by code** (`results/gold_test/sampler.json`; the code to game mapping is private).\n\n" + table(
        ["Code", "Role", "Clock map", "Clock availability", "Note"],
        [[c, g["role"], "yes" if g["clock_map"] else "no", (g["clock_availability_band"] or "not measured").replace("_", " "), _note(g)]
         for c, g in sm["games"]["per_code"].items()]))
    sel = gp["selection_rule"]
    out.append(f"**Why these games: the selection rule.** {sel['what']} The `seed` is {sel['seed']['value']} ({sel['seed']['why']}).\n\n"
               + numbered(sel["steps"]))
    out.append("**What the draw gave.** " + sel["result"]["what"] + "\n\n" + params_table(sel["result"]))
    out.append("**The pool.**\n\n" + table(["Group", "Recordings", "Resolution", "Frames per second", "Sites", "Note"], [
        [k.replace("_", " "), g["recordings"], g["resolution"], g["fps"],
         ", ".join(f"{s} {n}" for s, n in g["sites"].items()), g.get("note", "")]
        for k, g in gp["pool"]["groups"].items()])
        + "\n\n" + params_table({**{"recordings": gp["pool"]["recordings"]}, **gp["pool"]["scorebug"],
                                 "recording_standard_met": gp["pool"]["recording_standard_met"],
                                 **gp["pool"]["pipeline_state"]})
        + f"\n\nNot recorded anywhere: {gp['pool']['not_recorded']}")
    sr = gp["split_rules"]
    names = {"never_trained_on": "Never trained on", "d19": "Decision D19 (held-out register)", "seasons": "Seasons",
             "tuning": "Tuning", "hold_game": "Hold game", "development": "Development pool", "single_items": "Single items from other games",
             "queue": "The review queue"}
    out.append("**Split rules.**\n\n" + bullets(f"**{names.get(k, k)}.** {v}" for k, v in sr.items()))
    waits = sm.get("waits_for_pipeline_state") or []
    if waits:
        out.append("**Waits for the pipeline.** " + "; ".join(
            f"{w['code']} has no {' and no '.join(m.replace('_', ' ') for m in w['missing'])}" for w in waits) + ".")
    return "\n\n".join(out)


# --------------------------------------------------------------------------------------------------- plan: statistics
def principles(d):
    return table(["Id", "Principle", "Rule", "Where it is exact", "Acceptance"], [
        [k, p["name"], p["rule"], p["exact"], ", ".join(p["acceptance"])] for k, p in d["core"]["principles"].items()])


def worked_example(d):
    core = d["core"]
    icc_p = gllib.P("icc_same_possession", core)
    icc_g = gllib.P("icc_game", core)
    per_poss = core["budget"]["params"]["screens_per_possession"]["value"]
    n, target, games_n = 300, 0.75, 5
    inside = power.shows(n=n, cluster_size=2, icc=icc_p, target=target)
    across = power.shows(n=n, cluster_size=n // games_n, icc=icc_g, target=target)
    plain = power.shows(n=n, cluster_size=1, icc=0.0, target=target)
    cap = power.max_effective_n(games_n, icc_g)
    point = power.point_rule_pass_probability(n=n, target=target, true_rate=target)
    idn = power.shows(n=2000, cluster_size=667, icc=icc_g, target=0.95)
    return "\n".join([
        f"Decision K04 asks at least 75 % fine-coverage accuracy on {n} screens from {games_n} games. What can {n} screens show?",
        "",
        f"1. **If the {n} were independent.** The effective n is {num(plain['n_eff'])} and the test supports a tolerance of "
        f"{num(plain['tolerance_supported'])}: a classifier whose true accuracy is exactly 75 % passes in 80 % of runs when "
        f"\"pass\" means the lower bound is at or above {num(round(target - plain['tolerance_supported'], 3))}.",
        f"2. **Screens of one possession are not independent.** He tags about {num(per_poss)} screens per possession. Two "
        f"screens of one possession share the defence and the camera view, so their errors come together "
        f"(`icc_same_possession` = {num(icc_p)}, assumed). Design effect = 1 + (2 - 1) x {num(icc_p)} = {num(inside['deff'])}. "
        f"Effective n = {n} / {num(inside['deff'])} = {num(inside['n_eff'])}. Tolerance supported: "
        f"{num(inside['tolerance_supported'])}. This is the statement inside the five gold games, and it is the gate.",
        f"3. **Across games.** For games nobody labelled, the game is the cluster: {n // games_n} screens per game, "
        f"`icc_game` = {num(icc_g)} (measured on sensor properties). Design effect = 1 + ({n // games_n} - 1) x {num(icc_g)} = "
        f"{num(across['deff'])}. Effective n = {num(across['n_eff'])}. Tolerance supported: {num(across['tolerance_supported'])}. "
        f"However many screens each game gets, five games cannot give more than {games_n} / {num(icc_g)} = {num(cap)} effective labels.",
        f"4. **The bare point rule.** \"At least 75 % observed on {n}\" passes a classifier at exactly 75 % in "
        f"{num(round(100 * point))} % of runs: a coin flip. So the gate is read on the lower bound (open question OQ-GL-5).",
        "",
        f"The same sum for the identity sample of the gold-v1 definition: 2,000 player-frames on 3 games are 667 per game; "
        f"across games the design effect is {num(idn['deff'])} and the effective n is {num(idn['n_eff'])}. That is why every "
        f"gate of this plan is read inside the gold games, and the statement across games is printed beside it and checked "
        f"on the unseen hold game."])


def statistics(d):
    st = d["core"]["statistics"]
    out = ["**Two levels of statement.**\n\n" + bullets(
        f"**{k.replace('_', ' ')}.** {v['what']} Used for: {v['used_for']}." for k, v in st["inference_levels"].items())]
    out.append("**Decision rules.** Every test of every set names one of these.\n\n"
               + table(["Rule", "How a pass is read"], [[f"`{k}`", v] for k, v in st["decision_rules"].items()]))
    out.append("**Interval methods.**\n\n" + table(["Method", "Use"], [[f"`{k}`", v] for k, v in st["interval_methods"].items()]))
    out.append("**Parameters.**\n\n" + params_table(st["params"]))
    out.append("**One worked example of clustering** (computed by `tools/specgen/gold/power.py` when this page is made).\n\n"
               + worked_example(d))
    rn = st["round_numbers_examined"]
    out.append("**The round numbers of the requirements, examined.** " + rn["note"] + "\n\n" + table(
        ["Where", "Named", "What it can show", "Verdict"], [[r["where"], r["named"], r["shows"], r["verdict"]] for r in rn["rows"]]))
    return "\n\n".join(out)


# ------------------------------------------------------------------------------------------------- plan: traceability
def _id_sort(i):
    m = re.match(r"^R-([A-Z]{2})-(\d{2})([a-z]?)$", i)
    return (0, m.group(1), int(m.group(2)), m.group(3)) if m else (1, i, 0, "")


def traceability(d):
    core, sets = d["core"], d["sets"]
    tr = core["traceability"]
    inv = tr["inventory"]
    served = sorted({i for r in sets.values() for i in r["serves"]}, key=_id_sort)
    out = [f"The research inventory holds {inv['entries']} entries: "
           + ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in inv["by_kind"].items())
           + f". {len(served)} rows are served by the {len(sets)} sets below, {len(tr['merged_rows'])} merged rows are carried by "
           f"their parent and {len(core['out_of_scope'])} are out of scope. No row is without a place and no set is without a row "
           f"(acceptance ACC-GL-2). The inventory itself is private; its hash is `{inv['sha256'][:12]}`."]
    out.append("**The gates.**\n\n" + table(["Gate", "Name", "Rows that need hand labels", "Sets"], [
        [g, v["name"], ", ".join(v["rows"]), ", ".join(v["sets"])] for g, v in core["gates"].items()]))
    rows = []
    for i in served:
        for key, r in by_id(sets):
            if i not in r["serves"]:
                continue
            parts = {q["name"]: q for q in r["n"]["parts"]}
            for t in r["statistic"]["tests"]:
                if i not in (t.get("serves") or []):
                    continue
                q = parts.get(t["part"], {})
                rows.append([i, r["id"], t["name"], f"`{t['decision_rule']}`", t["interval_method"].replace("_", " "),
                             t["part"].replace("_", " "), num(q.get("labels", "-")), num(q.get("clusters", "-"))])
    out.append(f"**Every served row: test, set, statistic, n** ({len(rows)} lines for {len(served)} rows). The statistic is the "
               "name of the test in the set record; the full text of what it computes is there. n is the size of the part "
               "the test reads.\n\n"
               + table(["Row", "Set", "Statistic", "Decision rule", "Interval", "Part", "Labels", "Clusters"], rows))
    out.append("**Merged rows** (served when the row that carries them is served).\n\n"
               + table(["Merged row", "Carried by"], [[k, v] for k, v in tr["merged_rows"].items()]))
    out.append("**Out of scope** (rows that film labels cannot serve).\n\n"
               + table(["Row", "Class", "Why"], [[k, v["class"].replace("_", " "), v["why"]] for k, v in core["out_of_scope"].items()]))
    out.append("**Gate rows that need no hand label.**\n\n"
               + table(["Row", "Its truth"], [[k, v] for k, v in tr["no_hand_label_rows"].items()]))
    out.append("**Rows met by a section of the pack, not by a set.**\n\n" + table(["Row", "Kind", "Met by"], (
        [[k, "quality check", v] for k, v in tr["qa_rows"].items()]
        + [[k, "process", v] for k, v in tr["process_rows"].items()]
        + [[k, "one-off audit", v] for k, v in tr["audits"].items()])))
    return "\n\n".join(out)


# -------------------------------------------------------------------------------------------------------- plan: sets
def _strata(st):
    lines = []
    for dim, shares in st.items():
        if isinstance(shares, dict):
            lines.append(f"{dim.replace('_', ' ')}: " + ", ".join(f"{k.replace('_', ' ')} {num(v)}" for k, v in shares.items()))
        else:
            lines.append(f"{dim.replace('_', ' ')}: {shares}")
    return "; ".join(lines)


def _agreement(a):
    txt = f"{a['kind']}: {a['statistic']} (at least {num(a['threshold'])})" if a["kind"] != "point" else \
        f"point: {a['statistic']} (at most {num(a['threshold'])} m)"
    for x in a.get("also") or []:
        txt += f"; {x['kind']}: {x['statistic']} ({'at most' if x['kind'] == 'point' else 'at least'} {num(x['threshold'])})"
    return txt


def _extra_hours(r):
    out = []
    for k, v in r.items():
        if not k.startswith("hours_"):
            continue
        label = k.replace("_", " ")
        if gllib.is_param(v):
            out.append(f"{label}: {num(v['value'])} h ({v['why']})")
        elif isinstance(v, dict):
            out.append(f"{label}: " + ", ".join(f"{kk.replace('_', ' ')} {num(vv)}" for kk, vv in v.items() if kk != "note")
                       + (f" ({v['note']})" if v.get("note") else ""))
    return out


def _exposure(st, compact=False):
    """The exposure block of a zero-event plan: the share it assumes, the share at which it stops holding its need, and
    what happens when the counted share is lower. '' for a set without one."""
    ex = st.get("exposure")
    if not ex:
        return ""
    mc, be, rule = ex["main_camera_share"], ex.get("break_even") or {}, ex.get("if_share_is_lower") or {}
    out = (f"**Exposure of the zero.** {ex['what']} Main-camera share: {num(mc['value'])} ({mc['evidence']}). "
           f"**Break-even.** {be.get('reads', '')} **If the counted share is lower.** {rule.get('trigger', '')} "
           f"{rule.get('then', '')} {rule.get('never', '')}")
    if compact:
        return out
    out += f" {rule.get('not_now', '')}\n\n" + table(
        ["Counted main-camera share", "Clock minutes per game", "Minutes that count", "Owner hours added", "Bound per game if not re-sized"],
        [[num(x["main_camera_share"]), num(x["minutes_per_game"]), num(x["counted_min"]), num(x["added_h"]),
          num(x["bound_per_game_if_not_resized"])] for x in rule.get("examples") or []])
    return out


def set_compact(d, key, r):
    """The block of the plan page: what one label is, n and why, strata, pre-label rule, seconds, hours, agreement,
    what exists. The full record is on the sets page."""
    idx = d["core"]["set_index"]["sets"][key]
    st, n, icc = r["statistic"], r["n"], r["statistic"]["icc"]
    out = [f"### {r['id']} {r['name']}",
           f"Gate or phase {r['gate']}; unit {r['unit']}; order {r['order']}; minimum schedule: {'yes' if idx['in_minimum'] else 'no'}; "
           f"{num(n['labels'])} labels; {hrs(r['hours'])} h.",
           f"**One label.** {r['what']}"]
    out.append(f"**How many and why.** Cluster unit: {st['cluster_unit']}. Intra-cluster correlation {num(icc['value'])} "
               f"({icc['evidence'].split(':', 1)[0]}); design effect {num(st['design_effect'])}.\n\n"
               + table(["Part", "Labels", "Clusters", "Basis (power.py)", "Why this size"], [
                   [q["name"].replace("_", " "), num(q["labels"]), num(q.get("clusters", "-")), f"`{call_text(q['basis'])}`",
                    q.get("basis_reads") or q["what"]] for q in n["parts"]]))
    if st.get("exposure"):
        out.append(_exposure(st, compact=True))
    pl = r["pre_label"]
    pre = f"{'Allowed' if pl['allowed'] else 'Not allowed'}. By: {pl['by']}."
    if pl.get("never"):
        pre += " Never shown: " + "; ".join(pl["never"]) + "."
    sp = r["seconds_per_label"]
    work = "; ".join(f"{w['name']} {num(w['items'])} x {num(w['seconds']['value'])} s ({w['seconds']['evidence'].split(':', 1)[0]})"
                     for w in r["work"])
    extra = _extra_hours(r)
    ex = r["existing"]
    out.append(bullets([
        f"**Strata.** {_strata(r['strata'])}.",
        f"**Pre-label.** {pre}",
        f"**Seconds.** Mean {num(sp['value'])} s per label. Work items: {work}.",
        f"**Hours.** {hrs(r['hours'])} h of active time." + (" " + "; ".join(extra) + "." if extra else ""),
        f"**Agreement.** {_agreement(r['agreement'])}.",
        f"**Exists already.** {ex['v0']}. Reusable: {ex['reusable']}."]))
    return "\n\n".join(out)


def set_block(d, key, r):
    core, sm = d["core"], d["sampler"]
    idx = core["set_index"]["sets"][key]
    st = r["statistic"]
    icc = st["icc"]
    out = [f"### {r['id']} {r['name']}",
           f"Gate or phase {r['gate']}; unit {r['unit']}; order {r['order']}; minimum schedule: {'yes' if idx['in_minimum'] else 'no'}; "
           f"labeller: {r['labeller']}. Serves: {', '.join(r['serves'])}.",
           f"**One label.** {r['what']}" + (f"\n\n**Truth.** {r['truth_is']}" if r.get("truth_is") else "")]
    n = r["n"]
    part_rows = [[q["name"].replace("_", " "), q["what"], num(q["labels"]), num(q.get("clusters", "-")), q.get("tier", "-"),
                  f"`{call_text(q['basis'])}`", q.get("basis_reads", "")] for q in n["parts"]]
    out.append(f"**How many and why.** {num(n['labels'])} labels in {num(n['clusters'])} clusters. Cluster unit: {st['cluster_unit']}. "
               f"Intra-cluster correlation {num(icc['value'])} ({icc['why']}; {icc['evidence']}). Cluster size {num(st['cluster_size'])}, "
               f"design effect {num(st['design_effect'])}."
               + (f" Weighting: design effect {num(st['weighting']['design_effect'])} ({st['weighting']['why']})" if st.get("weighting") else "")
               + "\n\n" + table(["Part", "What", "Labels", "Clusters", "Tier", "Basis (power.py)", "Reads"], part_rows))
    if n.get("per_stratum"):
        out.append("Per stratum: " + "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in n["per_stratum"].items()) + ".")
    if st.get("exposure"):
        out.append(_exposure(st))
    det = []
    if n.get("derived"):
        det.append("Tests that read a part sized by another test:\n\n" + table(["Test", "Rows", "Basis", "Needs", "Available"], [
            [x["name"], ", ".join(x["serves"]), f"`{call_text(x['basis'])}`", num(x["needs"]), x["available"]] for x in n["derived"]]))
    if n.get("named_n"):
        det.append("Numbers the requirements name, examined:\n\n" + bullets(
            f"**{x['named']}** ({x['source']}): {x['verdict']}" for x in n["named_n"]))
    det.append("Tests:\n\n" + table(["Test", "Rows", "What it computes", "Rule", "Part"], [
        [t["name"], ", ".join(t.get("serves") or [f"build layer {t.get('build_layer')} (no requirement row yet)"]), t["computes"] + (f" Result reads: {t['result_reads']}." if t.get("result_reads") else ""),
         f"`{t['decision_rule']}`", t["part"].replace("_", " ")] for t in st["tests"]]))
    out.append("<details><summary>Tests, derived sizes and examined numbers</summary>\n\n" + "\n\n".join(det) + "\n\n</details>")
    out.append(f"**Strata.** {_strata(r['strata'])}.\n\n**Sampling.** {r['sampling']}\n\n**Left out.** " + "; ".join(r["exclusions"]) + ".")
    pl = r["pre_label"]
    pre = [f"**Pre-label.** {'Allowed' if pl['allowed'] else 'Not allowed'}. By: {pl['by']}. Why: {pl['why']}."]
    for k, label in (("condition", "Condition"), ("pilot", "Pilot"), ("after", "Afterwards"), ("after_he_tags", "After he has tagged")):
        if pl.get(k):
            pre.append(f"{label}: {pl[k]}.")
    if pl.get("never"):
        pre.append("Never shown: " + "; ".join(pl["never"]) + ".")
    out.append(" ".join(pre))
    sp = r["seconds_per_label"]
    work = table(["Work item", "Items", "Seconds each", "What he does", "Why this time", "Evidence"], [
        [w["name"], num(w["items"]), num(w["seconds"]["value"]), w["what"], w["seconds"]["why"], w["seconds"]["evidence"]]
        for w in r["work"]])
    extra = _extra_hours(r)
    out.append(f"**Time.** {hrs(r['hours'])} h of active time; mean {num(sp['value'])} s per label ({sp['why']}; {sp['evidence']}).\n\n" + work
               + ("\n\n" + bullets(extra) if extra else "")
               + (f"\n\nSession work: {r['session_work']}" if r.get("session_work") else ""))
    sl = r["second_labeller_share"]
    cc = core["quality_control"]["consistency_checks"]
    out.append(f"**Quality.** Agreement: {_agreement(r['agreement'])}. Re-shown blind: {num(sl['value'])} of the items ({sl['why']}). "
               "Consistency checks: " + ", ".join(f"{c} {cc[c]['name']}" for c in r["consistency_checks"]) + ".")
    ex = r["existing"]
    out.append(f"**Exists already.** {ex['v0']}. Reusable: {ex['reusable']}.")
    drawn = [p for p in sm["parts"] if p["set"] == r["id"]]
    if drawn:
        out.append("**The draw on the real pool.**\n\n" + table(["Part", "Status", "Target", "Filled", "Short", "Note"], [
            [p["part"].replace("_", " "), p["status"].replace("_", " "), num(p.get("target", "-")), num(p.get("filled", "-")),
             num(p.get("short", 0)), p.get("note", "")] for p in drawn]))
    if r.get("cannot_label_yet"):
        out.append("**Cannot be labelled yet.**\n\n" + bullets(r["cannot_label_yet"]))
    out.append("**Unlocks.** " + "; ".join(r["unlocks"]) + ".")
    if r.get("notes"):
        out.append("<details><summary>Notes of the record</summary>\n\n" + bullets(r["notes"]) + "\n\n</details>")
    return "\n\n".join(out)


def sets_section(d, full=False, first_section=6):
    out = []
    for sec, (area, stem, title) in enumerate(AREAS, first_section):
        recs = [(k, r) for k, r in by_id(d["sets"]) if r["_file"] == stem]
        a = d["budget"]["by_area"][area]
        out.append(f"## {sec}. {title}\n\n{d['extras'][stem]['status'][:1].upper() + d['extras'][stem]['status'][1:].rstrip('.')}. {a['sets']} sets, {num(a['labels'])} labels, {hrs(a['hours'])} h.")
        out.append(table(["Set", "One label is", "Gate", "Order", "Labels", "Hours", "Pre-label", "Agreement"], [
            [f"{r['id']} {r['name']}", r["unit"], r["gate"], r["order"], num(r["n"]["labels"]), hrs(r["hours"]),
             "allowed" if r["pre_label"]["allowed"] else "not allowed", f"{r['agreement']['kind']} {num(r['agreement']['threshold'])}"]
            for _, r in recs]))
        sp = d["extras"][stem].get("shared_passes")
        if sp:
            out.append("**Shared passes of this file.**\n\n" + bullets(
                f"**{k.replace('_', ' ')}.** {v['what']}" + (f" {v['counted_once']}" if v.get("counted_once") else "") for k, v in sp.items()))
        for key, r in recs:
            out.append((set_block if full else set_compact)(d, key, r))
    return "\n\n".join(out)


# ------------------------------------------------------------------------------------------- plan: quality, protocol
def quality(d):
    core = d["core"]
    qc = core["quality_control"]
    out = ["**Who is compared with whom.**\n\n" + bullets(f"**{k.replace('_', ' ')}.** {v}" for k, v in qc["raters"].items())]
    out.append("**Double labelling.**\n\n" + params_table(qc["double_labelling"]))
    out.append("**Blind re-show.** " + qc["reshow"]["floor_scope"] + "\n\n" + params_table(qc["reshow"]))
    rows = []
    for k, v in qc["agreement"]["by_kind"].items():
        lim = f"at most {num(v['max_m'])} m" if "max_m" in v else f"{num(v['min_gate'])} for gate labels, {num(v['min_class'])} elsewhere"
        rows.append([k.replace("_", " "), v["statistic"], lim])
    out.append("**Agreement per kind of label.**\n\n" + table(["Kind", "Statistic", "Threshold"], rows)
               + "\n\n" + params_table(qc["agreement"]["params"]))
    out.append("**Adjudication.**\n\n" + bullets(qc["adjudication"]))
    out.append("**Consistency checks the session runs on every batch.**\n\n" + table(
        ["Id", "Name", "Check", "Sets that use it"],
        [[k, v["name"], v["check"], num(sum(1 for r in d["sets"].values() if k in r["consistency_checks"]))]
         for k, v in qc["consistency_checks"].items()]))
    out.append("**What happens to a label that fails.**\n\n" + bullets(qc["failed_label"]) + "\n\n" + params_table(qc["params"]))
    out.append("**The limit of re-shows.** " + qc["label_error_limit"])
    return "\n\n".join(out)


def protocol(d):
    pr = d["core"]["protocol"]
    out = ["**Labellers.**\n\n" + bullets(f"**{k.replace('_', ' ')}.** {v}" for k, v in pr["labellers"].items())]
    out.append("**The flow (R-HR-12).**\n\n" + table(["Step", "Who", "What"], [[s["step"], s["who"], s["what"]] for s in pr["flow"]]))
    out.append("**Fields stored with every label.** " + ", ".join(f"`{f}`" for f in pr["label_row_fields"]) + ". " + pr["label_row_note"])
    pp = pr["pre_label_policy"]
    out.append("**Pre-labelling: what is allowed and what is not.** " + pp["rule"] + "\n\n" + params_table(pp["params"]) + "\n\n" + table(
        ["Label type", "Pilot", "Result", "Verdict"], [[m["label_type"], m["pilot"], m["result"], m["verdict"]] for m in pp["measured"]])
        + f"\n\nSession `cost`: {num(pp['cost']['value'])} {pp['cost']['unit']} ({pp['cost']['why']}; {pp['cost']['evidence']}).")
    rw = pr["review_windows"]
    rows = []
    for k, v in rw.items():
        if isinstance(v, dict) and "before_s" in v:
            rows.append([k.replace("_", " "), num(v["before_s"]), num(v["after_s"]), v.get("note", "")])
        elif isinstance(v, dict) and "from" in v:
            rows.append([k.replace("_", " "), f"from {v['from']}", f"to {v['to']}", ""])
    out.append("**Review windows (R-HR-02).**\n\n" + table(["Item", "Before (s)", "After (s)", "Note"], rows) + "\n\n"
               + bullets(rw["rules"]) + "\n\n" + params_table({"median_item_time_target_s": rw["median_item_time_target_s"]}))
    tl = pr["tools"]
    names = list(tl["candidates"])
    out.append("**Tools.** What a tool must do:\n\n" + bullets(tl["requirements"]) + "\n\n" + table(
        ["Tool", "What", "Licence", "Hosting", "Note"],
        [[k.replace("_", " "), v["what"], v["licence"], v["hosting"], v["note"]] for k, v in tl["candidates"].items()])
        + "\n\nFit per label unit:\n\n" + table(
        ["Unit"] + [n.replace("_", " ") for n in names if n != "roboflow"] + ["Choice", "Why"],
        [[u] + [v.get(n, "-") for n in names if n != "roboflow"] + [v["choice"].replace("_", " "), v["why"]] for u, v in tl["by_unit"].items()])
        + f"\n\n**Recommendation.** {tl['recommendation']}")
    out.append(f"**The guide.** {pr['guide']['rule']} {pr['guide']['seed']} The draft is `docs/data/gold_v1_guide.md`.")
    return "\n\n".join(out)


def freeze(d):
    v = d["core"]["versioning"]
    g = v["gold_v0"]
    out = ["States of a set: " + ", ".join(v["states"]) + ".", bullets(v["freeze"]),
           bullets([f"**Never trained on.** {v['never_trained_on']}", f"**The unseen game.** {v['hold_game']}",
                    f"**Regression.** {v['regression']}"]),
           f"**Gold v0 into gold v1.** {g['what']}\n\n" + params_table(g["counts"]) + "\n\n" + numbered(g["path_to_v1"])]
    return "\n\n".join(out)


def truth(d):
    ts = d["core"]["truth_sources"]
    out = [ts["rule"], table(["Source", "Role", "For", "Limit", "Evidence"], [
        [k.replace("_", " "), v["role"], v["for"], v["limit"], v["evidence"]] for k, v in ts["sources"].items()])]
    for area, stem, title in AREAS:
        t = d["extras"][stem].get("truth_instead_of_labels")
        if t:
            out.append(f"**{title.split(' (')[0]}: what nobody labels.**\n\n" + bullets(f"**{k.replace('_', ' ')}.** {v}" for k, v in t.items()))
    return "\n\n".join(out)


def budget(d):
    core, b = d["core"], d["budget"]
    bd = core["budget"]
    out = [bd["formula"], params_table(bd["params"])]
    shared = {p["id"]: p for p in b["passes"]["shared"]}
    rows = []
    for pid, p in bd["passes"]["shared"].items():
        fills = "; ".join(f"{s}: {', '.join(w)}" for s, w in p["fills"].items())
        why = p["visits"]["why"]
        if "list_size" in p:
            why += f". `list_size`: {num(p['list_size']['value'])} {p['list_size']['unit']} ({p['list_size']['why']})"
        rows.append([pid, p["name"], f"{num(p['visits']['value'])} {p['visits']['unit']}", why, fills,
                     hrs(shared[pid]["hours"])])
    out.append(f"**Passes.** {bd['passes']['rule']}\n\n" + table(["Pass", "Name", "Visits", "What one visit gives", "Fills", "Hours"], rows)
               + f"\n\nThe {len(b['passes']['shared'])} shared passes hold {hrs(b['passes']['hours_shared'])} h; {len(b['passes']['own'])} passes of single sets hold "
               f"{hrs(b['passes']['hours_own'])} h. Work items in two passes: {len(b['passes']['work_rows_in_two_passes'])}.")
    for oc in bd["passes"]["overlap_credits"]:
        out.append(f"**Overlap credit {oc['id']}** ({', '.join(oc['sets'])}), `hours`: {num(oc['hours']['value'])} h. {oc['hours']['why']}. Applies {oc['applies']}")
    sc = bd["schedules"]
    out.append(f"**Schedules.** {sc['status']}\n\n" + bullets(
        f"**{k.replace('_', ' ')}.** {sc[k]['what']}." + (f" Rule: {sc[k]['rule']}." if sc[k].get("rule") else "")
        + (f" {hrs(b['schedules'][k]['hours'])} h." if k in ("stage_2", "hold_game") else "")
        for k in ("minimum", "full", "stage_2", "hold_game"))
        + "\n\nThe hold game, per set: " + "; ".join(f"{r['id']} {hrs(r['hours'])} h" for r in b["schedules"]["hold_game"]["sets"]) + ".")
    return "\n\n".join(out)


def cuts(d):
    cl = d["core"]["budget"]["cut_list"]
    total = sum(c["saves_h"] for c in cl["cuts"])
    lost = sum(len(c["loses"]) for c in cl["cuts"])
    out = [cl["rule"], f"The {len(cl['cuts'])} cuts save {hrs(total)} h and cost {lost} rows, none of them a gate row.",
           table(["Cut", "Set", "What is dropped", "Saves (h)", "Rows lost", "Why"], [
               [c["id"], f"{c['set']} {set_name(d, c['set'])}",
                "the whole set" if c["scope"] == "whole_set" else ", ".join(p.replace("_", " ") for p in c["parts"]),
                hrs(c["saves_h"]), ", ".join(c["loses"]), c["why"]] for c in cl["cuts"]]),
           "**Reductions** (a set of the minimum schedule is never dropped whole; its n is reduced, and each reduction loosens a bound).",
           table(["Reduction", "Set", "What", "Saves (h)", "What it costs", "Question"], [
               [c["id"], f"{c['set']} {set_name(d, c['set'])}", c["what"], f"{num(c['saves_h']['value'])} ({c['saves_h']['evidence']})",
                c["costs"], c["question"]] for c in cl["reductions"]])]
    return "\n\n".join(out)


def evidence(d):
    sm = d["sampler"]
    t = sm["totals"]
    short = [p for p in sm["parts"] if p.get("short")]
    after = [p for p in sm["parts"] if p["status"] == "after_p1"]
    out = [f"The sampler (`tools/specgen/gold/sampler.py --build`, seed `{sm['seed']}`) drew the plan on the private pool: "
           f"{sm['pool']['recordings']} recordings, {sm['pool']['with_clock_map']} with a clock map, {sm['pool']['with_possession_cut']} "
           f"with a possession cut. {t['parts']} parts are reported for the {len(d['sets'])} sets: {t['drawn_or_census']} are drawn or are a "
           f"census ({t['short']} of them short), {t['after_p1']} strata wait for P1 detections and {t['derived']} ride on other sets. "
           "What the pool showed against what the records assumed is in `results/gold_test/README.md`, section 2."]
    if short:
        out.append("**Parts that are short on the real pool.**\n\n" + table(["Set", "Part", "Target", "Filled", "Short", "Note"], [
            [p["set"], p["part"].replace("_", " "), num(p["target"]), num(p["filled"]), num(p["short"]), p.get("note", "")] for p in short]))
    if after:
        out.append("**Strata that wait for P1 detections.**\n\n" + table(["Set", "Part", "How it is filled"], [
            [p["set"], p["part"].replace("_", " "), p.get("note", "")] for p in after]))
    out.append(f"Reproducibility: the same pool and seed give the hash `{sm['reproducibility_hash'][:16]}`; the synthetic pool gives "
               f"`{sm['synthetic_reproducibility_hash'][:16]}` on any machine (`tests/gold/test_sampler.py`).")
    return "\n\n".join(out)


def acceptance(d):
    return table(["Id", "Level", "Metric", "Scope", "Threshold", "On fail"], [
        [k, v["level"], v["metric"], v["scope"], v["threshold"], v["on_fail"]] for k, v in d["core"]["acceptance"].items()])


def _qlist(qs):
    out = []
    for q in qs:
        if q["status"] == "open":
            state = f"- Status: **open** since {q['opened']}."
        else:
            state = (f"- Status: answered yes on {q['answered']}" + (f" (\"{q['owner_words']}\")" if q.get("owner_words") else "")
                     + (f", with to-do {q['to_do']}" if q.get("to_do") else "") + f". Applied: {q['applied']}")
        out.append(f"**{q['id']}.** {q['question']}\n\n- Recommended: {q['recommended']}\n{state}")
    return "\n\n".join(out)


def questions(d):
    core = d["core"]
    n_extra = sum(len(d["extras"][s].get("open_questions_proposed") or []) for s in gllib.SET_FILES)
    allq = {q["id"]: q for q in core["open_questions"]}
    for stem in gllib.SET_FILES:
        allq.update({q["id"]: q for q in d["extras"][stem].get("open_questions_proposed") or []})
    n_open = sum(q["status"] == "open" for q in allq.values())
    n_todo = sum(q["status"] == "answered_to_do" for q in allq.values())
    later = sorted((q["answered"], q["id"]) for q in allq.values() if q["status"] != "open" and q["answered"] != "2026-12-03")
    later_text = "".join(f" He answered {i} on {day}." for day, i in later)
    out = [f"{len(core['open_questions'])} questions of the pack and {n_extra} of the three set files. Aldemir answered the questions of "
           f"2 Dec with \"yes to all recommended\" on 3 Dec 2026.{later_text} {len(allq) - n_open} are answered, {n_todo} of them with a "
           f"to-do that a yes could not close, and {n_open} are open (asked by the review of 4 Dec). Decisions that bind the plan:\n\n"
           + bullets(f"{o['id']} ({o['date']}): {o['text']}" for o in core["requirement"]["owner_decisions"]),
           ]
    td = core["to_dos"]
    out.append("### To-dos\n\n" + td["rule"] + "\n\n" + table(["Id", "Who", "Question", "What", "Waits for", "When"], [
        [t["id"], "Aldemir" if t["who"] == "owner" else "session", t["question"], t["what"], t["waits_for"], t.get("due", "")]
        for t in td["rows"]]))
    first = core["questions_first"]
    out.append("### Start here\n\n" + first["why"] + "\n\n" + table(["Question", "In short", "Recommended"], [
        [r["id"], r["short"], r["answer"]] for r in first["rows"]]))
    assert all(r["id"] in allq for r in first["rows"])
    out.append("### Questions of the pack\n\n" + _qlist(core["open_questions"]))
    for area, stem, title in AREAS:
        qs = d["extras"][stem].get("open_questions_proposed")
        if qs:
            out.append(f"### Questions of the {title.split(' (')[0].lower()}\n\n" + _qlist(qs))
    return "\n\n".join(out)


def follow_ups(d):
    fu = d["core"]["follow_ups"]
    kinds = {"requirement": "Live requirements (for the keeper pass)", "decision": "Decision records", "baseline": "Other baselines of the repo",
             "repo": "This repo", "tool": "Tools and pipeline"}
    out = [fu["rule"]]
    for k, title in kinds.items():
        rows = [r for r in fu["rows"] if r["kind"] == k]
        if rows:
            out.append(f"**{title}.**\n\n" + table(["Id", "Where", "Now", "Proposed wording", "Why", "Question"], [
                [r["id"], r["where"], r["now"], r["proposed"], r["why"], r.get("question", "")] for r in rows]))
    n_named = sum(len(r["n"].get("named_n") or []) for r in d["sets"].values())
    out.append(f"The full list of numbers the requirements name, {n_named} of them, is with each set in "
               "`docs/data/gold_v1_sets.md` (\"Numbers the requirements name, examined\"). The table above holds the ones that need a new wording.")
    return "\n\n".join(out)


def journal(d):
    out = []
    for j in d["core"]["journal"]:
        out.append(f"**{j['version']}** ({j['date']})\n\n" + bullets(j["entries"]))
    return "\n\n".join(out)


def build_plan(d):
    core = d["core"]
    fills = {
        "DATE": core["date"], "VERSION": core["version"], "STATUS": core["status"], "SCOPE": core["scope"].strip(),
        "THE_RULE": core["requirement"]["the_rule"].strip(), "ASK": core["requirement"]["ask"],
        "TERMS": bullets(f"**{k.capitalize()}.** {v}" for k, v in core["conventions"]["terms"].items()),
        "EVIDENCE_TAGS": bullets(f"`{k}`: {v}" for k, v in core["conventions"]["evidence_tags"]["tags"].items()),
        "ONE_SCREEN": one_screen(d), "FIRST_HOURS": first_hours(d), "ORDER": order_table(d), "GAMES": games(d),
        "BUILD": build_section(d), "PRINCIPLES": principles(d), "STATISTICS": statistics(d), "TRACEABILITY": traceability(d), "SETS": sets_section(d),
        "QUALITY": quality(d), "PROTOCOL": protocol(d), "FREEZE": freeze(d), "TRUTH": truth(d), "BUDGET": budget(d),
        "CUTS": cuts(d), "EVIDENCE": evidence(d), "ACCEPTANCE": acceptance(d), "QUESTIONS": questions(d),
        "FOLLOW_UPS": follow_ups(d), "JOURNAL": journal(d)}
    return fill(TEMPLATE["plan"].read_text(), fills)


# ------------------------------------------------------------------------------------------------------------- guide
def field_values(f, core):
    if not isinstance(f, dict):
        return ""
    if "values" in f and "enum" not in f:
        v = f["values"]
        return ", ".join(map(str, v)) if isinstance(v, list) else str(v)
    if "enum" in f:
        vals, _ = gllib.enum_values(f["enum"], core)
        e = f["enum"]
        src = e.get("source") or e.get("all_of")
        where = f" (`{src['file']}`, {src['path']})" if isinstance(src, dict) else (f" (pack list {e['pack_enum']})" if "pack_enum" in e else "")
        if len(vals) > 14:
            return f"{len(vals)} values{where}"
        return ", ".join(map(str, vals)) + where
    if "range" in f:
        return f"{f['range'][0]} to {f['range'][1]}"
    return ""


def chapter(d, n, key, r):
    core, g = d["core"], d["guide"]
    ch = g["chapters"][key]
    tool = core["protocol"]["tools"]["by_unit"][r["unit"]]["choice"].replace("_", " ")
    cc = core["quality_control"]["consistency_checks"]
    out = [f"## Chapter {n}. {r['name']} ({r['id']})",
           f"Order {r['order']} of {len(d['sets'])}. Guide version {g['guide_version']}. Tool: {tool}. "
           f"{num(sum(w['items'] for w in r['work']))} work items, {hrs(r['hours'])} h in all.",
           f"**What one label is.** {r['what']}" + (f"\n\n**The truth of this label.** {r['truth_is']}" if r.get("truth_is") else ""),
           "**Rule and grammar references.** " + "; ".join(ch["refs"]) + ".",
           "**What you do.**\n\n" + table(["Step", "Items", "About (s)", "What"], [
               [w["name"], num(w["items"]), num(w["seconds"]["value"]), w["what"]] for w in r["work"]]),
           "**Rules.**\n\n" + numbered(ch["rules"]),
           "**Edge cases.**\n\n" + bullets(ch["edge_cases"]),
           "**Examples, in words.**\n\n" + bullets(ch["examples"]),
           "**Skip.**\n\n" + bullets(r["exclusions"])]
    pl = r["pre_label"]
    shown = [f"Shown to you: {pl['by']}."]
    if pl.get("condition"):
        shown.append(f"Condition: {pl['condition']}.")
    if pl.get("never"):
        shown.append("Never shown: " + "; ".join(pl["never"]) + ".")
    out.append("**What the tool shows.** " + " ".join(shown))
    if r.get("cannot_label_yet"):
        out.append("**Not labelled yet.**\n\n" + bullets(r["cannot_label_yet"]))
    fields = r["schema"].get("fields") or {}
    out.append("**Fields.**\n\n" + table(["Field", "Type", "Values", "Note"], [
        [f"`{k}`", (f.get("type", "") if isinstance(f, dict) else "") + (f" ({f['unit']})" if isinstance(f, dict) and f.get("unit") else ""),
         field_values(f, core), f.get("note", "") if isinstance(f, dict) else ""] for k, f in fields.items() if k not in ROW_FIELDS]))
    out.append(f"**How the label is checked.** Agreement: {_agreement(r['agreement'])}. Checks that send an item back: "
               + ", ".join(f"{c} ({cc[c]['name']})" for c in r["consistency_checks"]) + ".")
    if ch.get("to_confirm"):
        out.append("**For you to confirm.**\n\n" + bullets(ch["to_confirm"]))
    return "\n\n".join(out)


def build_guide(d):
    core, g = d["core"], d["guide"]
    qc = core["quality_control"]
    pr = g["procedures"]
    proc_names = {"frame_marks": "Frame marks", "clicks": "Boxes and clicks", "numbers_and_names": "Numbers and names",
                  "what_the_tool_shows": "What the tool shows", "sessions": "Sessions"}
    ordered = by_order(d["sets"])
    n_confirm = sum(len(c.get("to_confirm") or []) for c in g["chapters"].values())
    contents = table(["Chapter", "Set", "Label", "Order", "Tool", "Hours", "Points to confirm"], [
        [n, r["id"], r["name"], r["order"], core["protocol"]["tools"]["by_unit"][r["unit"]]["choice"].replace("_", " "), hrs(r["hours"]),
         len(g["chapters"][k].get("to_confirm") or [])] for n, (k, r) in enumerate(ordered, 1)])
    fills = {
        "DATE": g["date"], "VERSION": core["version"], "GUIDE_VERSION": g["guide_version"], "STATUS": g["status"],
        "SCOPE": g["scope"].strip(), "SOURCE_NOTES": g["source_notes"].strip(), "N_CHAPTERS": str(len(ordered)),
        "N_CONFIRM": str(n_confirm),
        "GENERAL_RULES": table(["Id", "Rule", "What it says", "From", "Applies to"], [
            [k, v["name"], v["rule"], v["from"], v["applies_to"]] for k, v in g["general_rules"].items()]),
        "PROCEDURES": "\n\n".join(f"**{proc_names.get(k, k)}.**\n\n" + bullets(v) for k, v in pr.items()),
        "ANCHORS": table(["Event", "The frame that is marked", "Source"], [
            [k.replace("_", " "), v["frame"], v["source"]] for k, v in g["anchors"].items()]),
        "LABEL_ROW": ", ".join(f"`{f}`" for f in core["protocol"]["label_row_fields"]),
        "LABEL_STATUS": ", ".join(core["enums"]["label_status"]["values"]),
        "LABEL_SOURCE": ", ".join(core["enums"]["label_source"]["values"]),
        "FAILED": bullets(qc["failed_label"]), "ADJUDICATION": bullets(qc["adjudication"]),
        "CHECKS": table(["Id", "Name", "What is checked"], [[k, v["name"], v["check"]] for k, v in qc["consistency_checks"].items()]),
        "WINDOWS": bullets(core["protocol"]["review_windows"]["rules"]),
        "CONTENTS": contents,
        "CHAPTERS": "\n\n".join(chapter(d, n, k, r) for n, (k, r) in enumerate(ordered, 1)),
    }
    return fill(TEMPLATE["guide"].read_text(), fills)


# ------------------------------------------------------------------------------------------------------ fill and check
def fill(text, fills):
    for k, v in fills.items():
        text = text.replace("{{" + k + "}}", str(v))
    return text.rstrip("\n") + "\n"


def _hygiene(text, name):
    errs = []
    if re.search(r"\{\{[A-Z_]+\}\}", text):
        errs.append(f"{name}: placeholder left")
    for rx, what in gllib.FORBIDDEN_TEXT:
        m = rx.search(text)
        if m:
            errs.append(f"{name}: holds {what} ({m.group(0)!r})")
    m = FEET_RE.search(text)
    if m:
        errs.append(f"{name}: a length in feet ({m.group(0)!r})")
    return errs


def checks_plan(text, d):
    core = d["core"]
    errs = _hygiene(text, "plan")
    need = [r["id"] for r in d["sets"].values()] + list(core["acceptance"]) + list(core["gates"]) + list(core["principles"])
    need += list(core["budget"]["passes"]["shared"]) + [c["id"] for c in core["budget"]["cut_list"]["cuts"]]
    need += [c["id"] for c in core["budget"]["cut_list"]["reductions"]] + [q["id"] for q in core["open_questions"]]
    need += [o["id"] for o in core["requirement"]["owner_decisions"]] + [r["id"] for r in core["follow_ups"]["rows"]]
    need += list(core["quality_control"]["consistency_checks"]) + list(core["game_pool"]["roles"]["core"]["codes"])
    need += list(core["out_of_scope"]) + list(core["traceability"]["merged_rows"])
    for stem in gllib.SET_FILES:
        need += [q["id"] for q in d["extras"][stem].get("open_questions_proposed") or []]
    need += [t["id"] for t in core["to_dos"]["rows"]] + list(core["build"]["layers"]) + list(core["build"]["milestones"])
    for r in d["sets"].values():
        need += r["serves"]
    for i in need:
        if not re.search(r"(?<![\w-])" + re.escape(i) + r"(?![\w])", text):
            errs.append(f"plan: id {i} missing")
    for path, _ in gllib.walk_params(core):
        name = path.split(".")[-1]
        if name in AMBIGUOUS_PARAM_NAMES or "[" in name:
            continue
        if f"`{name}`" not in text:
            errs.append(f"plan: param {name} missing ({path})")
    for key in ("minimum", "full"):
        s = d["budget"]["schedules"][key]
        for v in (hrs(s["hours"]), str(s["clock_hours"])):
            if v not in text:
                errs.append(f"plan: schedule figure {v} of {key} missing")
    return errs


def checks_guide(text, d):
    core, g = d["core"], d["guide"]
    errs = _hygiene(text, "guide")
    need = [r["id"] for r in d["sets"].values()] + list(g["general_rules"]) + list(core["quality_control"]["consistency_checks"])
    for i in need:
        if not re.search(r"(?<![\w-])" + re.escape(i) + r"(?![\w])", text):
            errs.append(f"guide: id {i} missing")
    for k in g["anchors"]:
        if k.replace("_", " ") not in text:
            errs.append(f"guide: anchor {k} missing")
    for key, r in d["sets"].items():
        if f"({r['id']})" not in text:
            errs.append(f"guide: no chapter heading for {r['id']}")
        for f in (r["schema"].get("fields") or {}):
            if f not in ROW_FIELDS and f"`{f}`" not in text:
                errs.append(f"guide: field {f} of {r['id']} missing")
    if "draft" not in text[:400].lower():
        errs.append("guide: the page does not say that it is a draft")
    return errs


def build_sets(d):
    core = d["core"]
    fills = {"DATE": core["date"], "VERSION": core["version"], "STATUS": core["status"], "N_SETS": str(len(d["sets"])),
             "SETS": sets_section(d, full=True, first_section=1)}
    return fill(TEMPLATE["sets"].read_text(), fills)


def checks_sets(text, d):
    errs = _hygiene(text, "sets")
    for r in d["sets"].values():
        if f"### {r['id']} " not in text:
            errs.append(f"sets: no record for {r['id']}")
        for q in r["n"]["parts"]:
            if q["name"].replace("_", " ") not in text:
                errs.append(f"sets: part {q['name']} of {r['id']} missing")
        for t in r["statistic"]["tests"]:
            if esc(t["name"]) not in text:
                errs.append(f"sets: test {t['name']!r} of {r['id']} missing")
    return errs


def _rel(path):
    try:
        return Path(path).resolve().relative_to(ROOT)
    except ValueError:
        return path


BUILDERS = {"plan": (build_plan, checks_plan), "guide": (build_guide, checks_guide), "sets": (build_sets, checks_sets)}


def build(page, d=None):
    d = d or load()
    text = BUILDERS[page][0](d)
    return text, BUILDERS[page][1](text, d)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--page", choices=PAGES + ["all"], default="all")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    d = load()
    bad = False
    for page in (PAGES if a.page == "all" else [a.page]):
        text, errs = build(page, d)
        if errs:
            print("\n".join(errs))
            bad = True
            continue
        out = OUT[page]
        if a.check:
            if not out.exists() or out.read_text() != text:
                print(f"{_rel(out)} is out of date: run python tools/specgen/gold/gen_doc.py")
                bad = True
            continue
        out.write_text(text)
        print(f"wrote {_rel(out)} ({len(text.splitlines())} lines)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
