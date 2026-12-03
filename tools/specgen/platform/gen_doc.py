"""Generate the three public texts of baseline 6 from config/data_platform.yaml, schema/platform_changes.yaml and
results/platform_test/*.json:

  docs/data/data_platform.md                                   the page (prose from doc_template.md)
  results/platform_test/README.md                              what was run and what it proves
  coord/requirements_inbox/013-data-platform-four-items.md     the proposed rows for the requirements session

Usage: python tools/specgen/platform/gen_doc.py [--check]
--check regenerates in memory and exits non-zero if a file on disk differs (used by the tests).
Before writing, the script lints the pack (dplib.validate, final) and checks every text: every requirement id,
acceptance id, decision, algorithm, parameter, table, view, rule, open question and proposal appears, every link
has its heading, no {{PLACEHOLDER}} is left, the page stays under MAX_PAGE_BYTES, and no text holds a real game id.
Every number on the three texts is read from the YAML or from a results file; nothing is typed in here.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dplib as D  # noqa: E402

ROOT = D.REPO
PAGE = ROOT / "docs" / "data" / "data_platform.md"
README = D.RESULTS_DIR / "README.md"
INBOX = ROOT / "coord" / "requirements_inbox" / "013-data-platform-four-items.md"
TEMPLATE = HERE / "doc_template.md"
BINDINGS = HERE / "sql" / "metric_bindings.yaml"
MAX_PAGE_BYTES = 450_000   # a rendered Markdown page is cut off near 500 KiB (the limit the views catalogue uses)
RESULT_NAMES = ("team_neutral", "query_layer", "lineage", "pbp_versions", "integration")
ITEM_TITLE = {"team_neutral": "Team-neutral storage", "query_layer": "One SQL query layer by metric id",
              "lineage": "Row lineage", "pbp_versions": "Play-by-play corrections"}
ITEM_ROW = {"team_neutral": "R-MD-35", "query_layer": "R-EN-18", "lineage": "R-EN-19", "pbp_versions": "R-SY-20"}
ITEM_TOOL = {"team_neutral": "fold_all.py", "query_layer": "query_layer.py", "lineage": "lineage.py", "pbp_versions": "pbp_versions.py"}
STATUS_WORD = {"met": "met", "failed": "**failed**", "pending_prototype": "**pending**", "not_yet_testable": "not yet testable"}
# the id a row of each table of the pipeline is known by (names of cross_item.ids, or the key columns)
TABLE_ROW_ID = {"raw_pulls": "pull_id", "pbp_plays": "pbp_version_id + position in the pull", "games": "game_id",
                "team_box": "game_id, team_id", "player_box": "game_id, player_id", "events": "event_id",
                "state_transitions": "transition_id", "state_segments": "segment_id",
                "game_gate_results": "game_id, pass, state_version", "possessions": "possession_key", "chances": "chance_key",
                "lineup_stints": "stint_key", "team_game_pbp": "team_game_id", "player_game_pbp": "player_game_id",
                "pbp_diffs": "diff_id", "change_sets": "change_set_id", "stat_corrections": "stat_correction_id",
                "metric_value_log": "lineage_handle"}


# ---------------------------------------------------------------------------------------------------------- text
def esc(s) -> str:
    """Prose from the YAML, safe inside a Markdown table cell or paragraph. The pack holds no Markdown of its own."""
    s = str(s).replace("\n", " ").strip()
    s = s.replace("<", "&lt;").replace("|", "\\|").replace("*", "\\*").replace("$", "\\$")
    return re.sub(r"(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])", r"\\_", s)


def code(s) -> str:
    return "`" + str(s).replace("|", "\\|") + "`"


def codes(xs, sep=", ") -> str:
    return sep.join(code(x) for x in xs)


def table(header, rows, align=None) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join((align or {}).get(i, "---") for i in range(len(header))) + "|"]
    for r in rows:
        assert len(r) == len(header), (header, r)
        out.append("| " + " | ".join(str(x).replace("\n", " ") for x in r) + " |")
    return "\n".join(out)


def details(summary, body) -> str:
    return f"<details><summary><b>{summary}</b></summary>\n\n{body}\n\n</details>"


def n(x) -> str:
    """A count with thousands separators; a float in its shortest useful form."""
    if x is None:
        return "-"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, int):
        return f"{x:,}"
    if isinstance(x, float):
        return f"{x:,.0f}" if x == int(x) and abs(x) >= 1000 else f"{x:.4g}"
    return str(x)


def pct(x, nd=1) -> str:
    return "-" if x is None else f"{100 * x:.{nd}f} %"


def of(a, b) -> str:
    return f"{n(a)} of {n(b)}"


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading."""
    h = re.sub(r"[`*]", "", heading.strip().lower())
    h = re.sub(r"[^a-z0-9 \-_]", "", h)
    return h.replace(" ", "-")


def fmt_value(v) -> str:
    """A param value in one table cell."""
    if isinstance(v, dict):
        parts = []
        for k, x in v.items():
            if isinstance(x, dict):
                inner = "; ".join(f"{kk} = {', '.join(map(str, xx)) if isinstance(xx, list) else xx}" for kk, xx in x.items())
                parts.append(f"{code(k)}: {esc(inner)}")
            else:
                parts.append(f"{code(k)}: {esc(', '.join(map(str, x)) if isinstance(x, list) else x)}")
        return "<br>".join(parts)
    if isinstance(v, list):
        return esc(", ".join(str(x) for x in v))
    return esc(v)


def steps_md(steps) -> str:
    out = []
    for s in steps:
        m = re.match(r"^(\d+)\.\s+(.*)$", str(s), re.S)
        out.append(f"{m.group(1)}. {esc(m.group(2))}" if m else f"- {esc(s)}")
    return "\n".join(out)


# ----------------------------------------------------------------------------------------------------------- doc
class Doc:
    def __init__(self):
        self.pack = D.load_pack()
        self.changes = D.load_changes()
        self.res = {name: json.loads((D.RESULTS_DIR / f"{name}.json").read_text(encoding="utf-8")) for name in RESULT_NAMES}
        self.metric_names = {k: v.get("name", "") for k, v in (D.load_yaml_strict(BINDINGS).get("bindings") or {}).items()}
        self.acc = D.acceptance_counts(self.pack)
        self.items = {i: self.pack[i] for i in D.ITEMS}
        self.run_date = max(e["date"] for i in D.ITEMS for e in self.items[i]["journal"] if isinstance(e, dict))     # the day the prototypes ran
        self.doc_date = self.pack["journal"][-1]["date"]                                      # the day of the last pack entry

    # ---- lookups
    def R(self, ref):
        """'file#dotted.key' -> the value in results/platform_test/file.json."""
        name, _, key = ref.partition("#")
        return D.dig(self.res[name], key)

    def acc_rows(self):
        return [(item, aid, a) for item in D.ITEMS for aid, a in self.items[item]["acceptance"].items()]

    def req_rows(self):
        return [(item, r) for item in D.ITEMS for r in self.items[item]["requirements"]]

    def questions(self):
        out = [("all four items", q) for q in self.pack.get("open_questions") or []]
        return out + [(ITEM_TITLE[i], q) for i in D.ITEMS for q in self.items[i].get("open_questions") or []]

    def param_names(self):
        return [k for k in D.params(self.pack) if not k.startswith("_")]

    def item_proposals(self, item):
        pr = self.items[item].get("proposals") or []
        return pr.get("rows") if isinstance(pr, dict) else pr

    # ---- section 1
    def four_items(self):
        rows = []
        for k, item in enumerate(D.ITEMS, 1):
            s = self.items[item]["summary"]
            rows.append([f"**{k}. {ITEM_TITLE[item]}**<br>{ITEM_ROW[item]}", esc(self.items[item]["ask"]), esc(s["exact"]), esc(s["proved"]), esc(s["open"])])
        return table(["Item", "Aldemir's ask", "What is now exact", "What the prototype proved", "What is still open"], rows)

    def acceptance_summary(self, link=True):
        a = self.acc
        total = sum(a.values())
        per = []
        for item in D.ITEMS:
            c = {}
            for x in self.items[item]["acceptance"].values():
                c[x["status"]] = c.get(x["status"], 0) + 1
            per.append([ITEM_TITLE[item], n(len(self.items[item]["requirements"])), n(sum(c.values())), n(c.get("met", 0)), n(c.get("failed", 0)), n(c.get("not_yet_testable", 0))])
        per.append(["**All four**", f"**{n(len(self.req_rows()))}**", f"**{n(total)}**", f"**{n(a['met'])}**", f"**{n(a['failed'])}**", f"**{n(a['not_yet_testable'])}**"])
        out = [table(["Item", "Requirement rows", "Acceptance rows", "Met", "Failed", "Not yet testable"], per), "",
               f"The {n(a['failed'] + a['not_yet_testable'])} rows that are not met, each kept visible:", ""]
        rows = []
        for item, aid, x in self.acc_rows():
            if x["status"] == "met":
                continue
            found = x.get("measured") or x.get("reason") or ""
            rows.append([aid, STATUS_WORD[x["status"]], esc(x["metric"]), esc(found), esc(self.waits_on(aid, x))])
        out.append(table(["Acceptance row", "Status", "What it measures", "What was found, or why it cannot run", "Waits on"], rows))
        return "\n".join(out)

    def waits_on(self, aid, x):
        text = " ".join(str(x.get(k, "")) for k in ("failure_note", "reason"))
        ids = sorted(set(re.findall(r"OQ-DP-[A-Z]+-\d+", text)))
        for _, q in self.questions():
            if aid in f"{q['question']} {q['recommended']} {q['status']}" and q["id"] not in ids:
                ids.append(q["id"])
        return ", ".join(ids) if ids else "-"

    # ---- section 2
    def fit(self):
        T, Q, L, V = (self.res[k] for k in ("team_neutral", "query_layer", "lineage", "pbp_versions"))
        per_table = L["sample_test"]["per_table"]
        rows = []
        for k, st in enumerate(self.items["lineage"]["stage_graph"]["stages"], 1):
            for w in st["writes"]:
                rid = TABLE_ROW_ID[w]
                rows.append([n(k), code(st["id"]), codes(st["reads"]), code(w), st["lineage_class"], n(per_table[w]["n_rows"]) if w in per_table else "-",
                             ", ".join(code(x) if re.fullmatch(r"[a-z_]+", x) else esc(x) for x in rid.split(", "))])
        ex = L["trace"]["made_up_example"]
        mid = ex["metric_id"]
        tn_tot, gate = T["totals"], T["gate"]
        cc = L["cross_check"]["by_table"]["possessions"]
        kinds = V["reach"]["share_of_derived_rows_changed_by_kind"]
        rewritten = V["reach"]["share_of_derived_rows_rewritten_by_kind"]
        o = []
        o += ["### 2.1 The path of a row", "",
              f"The stage graph of the prototype pipeline, in run order. Every stage declares the tables, config keys and code files it reads; "
              f"a run checks the declaration against what it reached ({n(L['graph']['stages'])} stages, {n(L['graph']['cycles'])} cycles, "
              f"{n(L['graph']['tables_with_two_writers'])} tables with two writers, {n(L['graph']['code_reach']['stages_reaching_a_file_they_do_not_declare'])} stages reaching a file they do not declare). "
              f"Rows are those of the lake that holds all {n(L['scope']['games'])} held games with one synthetic correction each.", "",
              table(["Step", "Stage", "Reads", "Writes", "Lineage class", "Rows in the lake", "A row is known by"], rows), "",
              "The catalogue tables (`stage_runs`, `stage_outputs`, `current_pointers`, `pbp_versions`, `pbp_version_pulls`, `snapshots`) are written by the runner around every stage, not by a stage.", ""]
        o += ["### 2.2 One possession, from the pull to a number and through a correction", "",
              f"1. **The pull (item 4).** The response of the source is stored as bytes under its sha256 and registered as a pull ({code('pull_id')}: an event). "
              f"Its play rows in canonical form give the version ({code('pbp_version_id')}: content). Measured: {n(V['versions']['games'])} pulls, {n(V['versions']['play_rows'])} play rows, "
              f"{n(V['diff']['duplicate_source_play_ids'])} duplicate play ids of the source. The same file registered a second time is 2 pulls, 1 version and "
              f"{n(V['versions']['new_partitions_on_the_second_pull'])} new partitions ({of(V['versions']['games_two_pulls_one_version'], V['versions']['games'])} games).",
              f"2. **Events and the fold (item 1).** Each play row becomes an event whose id comes from the source's own play id ({code('event_id')}). The fold reads one game row and one version, "
              f"no team name and no focus team, and writes typed transitions and segments with sides home and away. Measured: {n(tn_tot['inputs']['transitions'])} transitions, "
              f"{n(tn_tot['inputs']['segments'])} segments, {n(tn_tot['machine_gate']['untyped_transitions'])} untyped, {n(tn_tot['machine_gate']['segment_breaks'])} segment breaks. "
              f"Folding the mirrored game gives the mirror of the fold in {of(T['mirror']['all_games']['games_equal'], T['mirror']['all_games']['games'])} games, "
              f"{n(T['mirror']['all_games']['cells_differ'])} cells different. The output key of the fold is the state version ({code('state_version')}).",
              f"3. **The game gate (item 1).** The game gets a status before anything is served: {', '.join(f'{n(v)} {code(k)}' for k, v in sorted(gate['by_pbp_status'].items(), key=lambda kv: -kv[1]))}. "
              f"A fold-derived value of a game that failed the gate is answered {code('no_data')}, and a focus view gives no row of it (rule X-16). "
              f"The gate also asks that every period is covered by rows (largest stretch of clock without a row on the held games: {n(gate['measured']['clock_gap_max_s']['max'])} s, "
              f"cap {n(gate['params']['gate_max_clock_gap_s'])} s) and that the points sit on rows of the side that scored them ({of(gate['measured']['games_points_credited_equal'], gate['games'])} games).",
              f"4. **The possession row (items 1 and 3).** A possession is opened by a transition, and its identity is made from that transition ({code('possession_key')}); its number is an ordinal next to the key (rule X-4). "
              f"The row names the transition that opened it and the transition that closed it, and rests on every row from the one to the other, both included (rule X-11). "
              f"Measured: {n(cc['n_rows'])} possession rows; for {of(cc['own_inputs_equal_the_rule'], cc['n_rows'])} the inputs by this rule equal a brute-force list "
              f"(every input row of a game deleted once). {n(cc['rows_with_a_carried_input'])} rows also hold values carried in from before their range (the number, the two scores at the start, the side).",
              f"5. **The lake (item 2).** The row is written to {code(self.pack['cross_item']['layout']['processed'].split(' (')[0])} with a manifest and a pointer line. "
              f"Measured: {n(Q['lake']['partitions'])} partitions, {n(Q['lake']['partitions_with_manifest'])} with a manifest, {n(Q['lake']['partitions_without_a_pointer'])} without a pointer, "
              f"{n(Q['lake']['partitions_with_equal_path_and_file_hash_in_two_builds'])} byte-equal in a second build.",
              f"6. **A metric by id (item 2).** A view or a dashboard asks {code('metric(id, grain, keys, filters, parameters, as_of_event, variant)')} and nothing else. The possession feeds {code('v_possession')} and the team-game row; "
              f"the binding of the id is compiled to one SQL text. In the made-up example below {code(mid)} ({esc(self.metric_names.get(mid, ''))}) at grain {code(ex['grain'])} answers value {n(ex['value'])} {esc(ex['unit'])}, "
              f"n = {n(ex['n'])}, status {code(ex['status'])}, box source {code(ex['box_source'])}, with a lineage handle. On the held games {of(Q['reference_check']['second_computation']['match'], Q['reference_check']['second_computation']['n_rows'])} "
              f"served rows equal a second computation that shares no code with the views.",
              f"7. **Lineage (item 3).** From the served value the handle opens the snapshot, the snapshot names the partitions, the row names its input rows by its lineage class, and the walk ends at play rows at their position in a raw file whose bytes hash to what the pull row says. "
              f"The made-up value takes {n(ex['hops_from_the_value_to_the_raw_pull'])} hops to the raw pull and reaches {n(ex['n_by_table']['raw_pulls'])} raw rows. On the held games "
              f"{of(L['sample_test']['resolved'], L['sample_test']['sampled'])} sampled rows of {n(L['sample_test']['tables'])} tables resolve.",
              f"8. **A correction (item 4).** A later pull with different play rows is a new version. The two versions are diffed on the source's play id, the game is folded again whole, each table gets a change set by row identity, "
              f"the pointers of the game move together, and every served value that moved gets a stat correction. The old version is not touched: {of(V['old_version']['old_files_changed'], V['old_version']['old_files_checked'])} old files changed, and "
              f"{of(L['old_version']['rows_of_the_snapshot_before']['reach_the_old_pull'] + L['old_version']['rows_of_the_snapshot_before']['reach_no_play_by_play_pull'], L['old_version']['rows_of_the_snapshot_before']['sampled'])} "
              f"rows of the snapshots before a correction still resolve, none to the new pull. A 1-point fix changes the stored score at the start of this possession "
              f"when it comes later in the game: a made 2 that becomes a 3 changes a median of {pct(V['per_kind']['two_to_three']['share_of_rows_changed_by_table']['possessions']['median'], 0)} of the game's possession rows, "
              f"against {pct(V['per_kind']['two_to_three']['share_of_rows_changed_by_table']['state_segments']['median'])} of its segment rows (resolution C11). A re-credited rebound changes "
              f"{pct(V['per_kind']['recredit_rebound']['share_of_rows_changed_by_table']['possessions']['median'])} of the possession rows. "
              f"A corrected version passes the game gate again before it is served: {of(V['gate']['trials_whose_corrected_version_fails_the_gate'], V['gate']['trials'])} synthetic corrections give a version the gate withdraws "
              f"(the score kinds, whose game record was not corrected with them; OQ-DP-PV-5).", ""]
        o += [f"**The made-up trace** (two hand-built games; the play text is invented, not licensed; {esc(ex['gate_note'])}):", "",
              table(["Position in the made-up file", "Made-up play text"], [[n(r["position"]), esc(r["made_up_line"])] for r in ex["raw_lines"]]), "",
              f"Registry formula: {esc(ex['registry_formula'])}. Components added up again from the raw rows: "
              + ", ".join(f"{code(k)} = {n(v)}" for k, v in ex["component_values"].items()) + f"; value {n(ex['value'])}.", "",
              details("The compiled SQL text of this value", "```sql\n" + ex["compiled_sql"] + "\n```"), ""]
        allc, allr = V["reach"]["share_of_derived_rows_changed"], V["reach"]["share_of_derived_rows_rewritten"]
        o += ["**What a correction changes, and what it computes again** (synthetic corrections on every held game). Rows changed is the size of the change set: "
              "the share of a game's derived rows inserted, retracted or changed. Rows rewritten is the compute: a stage that runs, runs on the whole game and writes a whole partition, "
              "so every row of a table whose stage ran is computed and written again.", "",
              table(["Correction kind", "Trials", "Rows changed, median", "Largest", "Rows rewritten, median", "Gate status of the corrected version"],
                    [[code(k), n(v["n"]), pct(v["median"], 2), pct(v["max"]), pct(rewritten[k]["median"], 0),
                      ", ".join(f"{n(c)} {code(s)}" for s, c in sorted(V["gate"]["by_kind"][k].items(), key=lambda kv: -kv[1]))] for k, v in kinds.items()]
                    + [["**all trials**", n(allc["n"]), pct(allc["median"], 2), pct(allc["max"]), pct(allr["median"], 0),
                        ", ".join(f"{n(c)} {code(s)}" for s, c in sorted(V["gate"]["by_status_after"].items(), key=lambda kv: -kv[1]))]],
                    align={1: "---:", 2: "---:", 3: "---:", 4: "---:"})]
        return "\n".join(o)

    # ---- section 3
    def shared(self):
        ci = self.pack["cross_item"]
        conv = self.pack["conventions"]
        o = ["### 3.1 The rule", "", esc(self.pack["requirement"]["the_rule"]), "",
             "### 3.2 One id and version scheme", "",
             f"H(x) is the hex sha256 of the canonical JSON of x; an id is its prefix, a hyphen and the first {n(ci['params']['id_hex_len']['value'])} characters. "
             f"`tools/specgen/platform/dplib.py` implements every rule and the lint checks that the prefixes below are the ones the code uses.", "",
             table(["Id", "Prefix", "Made from", "Carried by", "Why"],
                   [[code(k), code(v["prefix"]) if v["prefix"] != "none" else "none", esc("; ".join(map(str, v["made_from"]))), codes(v["carried_by"]), esc(v["why"])] for k, v in ci["ids"].items()]), "",
             "### 3.3 One vocabulary", "", esc(ci["vocabulary"]["rule"]), "",
             table(["Word", "Id column", "Means", "Not said"], [[esc(k), code(v["id"]), esc(v["means"]), esc(", ".join(v["avoid"]))] for k, v in ci["vocabulary"]["terms"].items()]), "",
             "### 3.4 Cross-item rules", "",
             table(["Rule", "Text", "Serves"], [[r["id"], esc(r["rule"]), ", ".join(r["serves"])] for r in ci["rules"]]), "",
             "### 3.5 The lake layout", "",
             table(["Part", "Path or rule"], [[esc(k.replace("_", " ")), esc(v)] for k, v in ci["layout"].items()]), "",
             "### 3.6 The hash", "", f"Function: {code(ci['hash']['function'])}. Canonical JSON:", "",
             "\n".join(f"- {esc(x)}" for x in ci["hash"]["canonical_json"]), "",
             table(["Parameter", "Value", "Unit", "Why", "Evidence"], [[code(k), fmt_value(v["value"]), esc(v["unit"]), esc(v["why"]), esc(v["evidence"])] for k, v in ci["params"].items()]), "",
             "### 3.7 Contradictions between live rows, resolved", "",
             table(["Id", "Rows", "The clash", "Resolved"], [[r["id"], ", ".join(r["rows"]), esc(r["clash"]), esc(r["resolved"])] for r in ci["resolutions"]]), "",
             "### 3.8 Conventions", "",
             f"- **Sides.** {esc(conv['sides'])}", f"- **Game codes.** {esc(conv['game_codes'])}", f"- **Grains.** {codes(conv['grains'])}",
             f"- **Passes.** {esc(conv['passes'])}", f"- **Units.** {esc(conv['units'])}", f"- **Time.** {esc(conv['time'])}",
             f"- **A value that cannot be computed.** {esc(conv['none_value'])}", f"- **Requirement rows.** {esc(conv['requirement_rows'])}",
             f"- **Requirement ids.** {esc(self.pack['requirement']['ids_note'])} Checked against: {esc(self.pack['requirement']['checked_against'])} "
             f"Highest live number per family: {', '.join(f'{k} {v}' for k, v in self.pack['requirement']['live_max'].items())}. "
             f"Merged live rows this pack touches: {'; '.join(f'{a} into {b}' for a, b in self.pack['requirement']['merged_rows'].items())}. {esc(self.pack['requirement']['renumbered_in_0_1_1'])}", "",
             table(["Acceptance status", "Means"], [[code(k), esc(v)] for k, v in conv["acceptance_status"].items()]), "",
             esc(conv["evidence_tags"]["rule"]), "",
             table(["Evidence tag", "Means"], [[code(k), esc(v)] for k, v in conv["evidence_tags"]["tags"].items()])]
        return "\n".join(o)

    # ---- per item
    def requirement_table(self, item, inbox=False):
        priority = set(self.pack["requirement"]["live_rows"])
        rows = []
        for r in self.items[item]["requirements"]:
            origin = {"sharpens": f"sharpens {r['id']}", "splits": f"splits {r.get('from', '')}", "new": "new"}[r["kind"]]
            text = ("**Priority.** " if r["id"] in priority else "") + esc(r["requirement"])
            rows.append([r["id"], r["tier"], text, esc(r["product"]), esc(r["unit"]), esc(r["exceptions"]), esc(r["test"]), f"013 ({origin})"])
        head = ["Proposal" if inbox else "ID", "Tier", "Text" if inbox else "Requirement", "Product", "Unit", "Exceptions", "Test", "Inbox ID"]
        return table(head, rows)

    def requirement_status_table(self, item):
        acc = {aid: a for _, aid, a in self.acc_rows()}        # a row may cite an acceptance row of another item
        rows = []
        for r in self.items[item]["requirements"]:
            rows.append([r["id"], esc(r["test_data"]), ", ".join(f"{a} ({STATUS_WORD[acc[a]['status']]})" for a in r["acceptance"])])
        return table(["Row", "Test data", "Acceptance rows"], rows)

    def decisions(self, item):
        rows, rej = [], []
        for d in self.items[item]["decisions"]:
            chosen = next(o for o in d["options"] if o["key"] == d["choice"])
            rows.append([d["id"], esc(d["question"]), esc(chosen["option"]), esc(d["why"])])
            for o in d["options"]:
                if o["key"] != d["choice"]:
                    rej.append([d["id"], esc(o["option"]), esc(o.get("why", ""))])
        return (table(["Decision", "Question", "Choice", "Why"], rows) + "\n\n"
                + details(f"Options not taken ({len(rej)}), each with the reason", table(["Decision", "Option", "Why not"], rej)))

    def schemas(self, item):
        sch = self.items[item]["schemas"]
        new, views = self.changes.get("new_tables") or {}, self.changes.get("views") or {}
        rows = []
        for t, spec in sch["tables"].items():
            if spec["change"] == "new":
                c = new[t]
                cols = [x["column"] for x in c["columns"]]
                rows.append([code(t), "new", esc(c["grain"]) + "<br>key: " + codes(c["primary_key"]), codes(cols), esc(c["why"])])
            else:
                rows.append([code(t), spec["change"], "as `schema/tables`", codes(spec["columns"]), esc(spec.get("note", ""))])
        o = [table(["Table", "Change", "Grain and key", "Columns (all of a new table; those this item names of an existing one)", "Why, or note"], rows), ""]
        vrows = []
        for v, spec in sch["views"].items():
            c = views[v]
            vrows.append([code(v), esc(c["layer"]), esc(c["grain"]), codes(c["reads"]), codes(spec["columns"]), esc(c["why"])])
        o += [table(["View", "Layer", "Grain", "Reads", "Columns this item names", "Why"], vrows), "",
              "Types, null rules and the definition of every column: `schema/platform_changes.yaml` (proposed, not applied)."]
        if sch.get("change_set"):
            o += ["", esc(sch["change_set"])]
        if sch.get("note"):
            o += ["", esc(sch["note"])]
        return "\n".join(o)

    def algorithms(self, item):
        return "\n\n".join(details(f"{aid}. {esc(a['name'])} ({len(a['steps'])} steps)", steps_md(a["steps"])) for aid, a in self.items[item]["algorithms"].items())

    def params(self, item):
        return table(["Parameter", "Value", "Unit", "Why", "Evidence"],
                     [[code(k), fmt_value(v["value"]), esc(v["unit"]), esc(v["why"]), esc(v["evidence"])] for k, v in self.items[item]["params"].items()])

    def acceptance(self, item):
        rows = []
        for aid, a in self.items[item]["acceptance"].items():
            found = esc(a.get("measured") or a.get("reason") or "")
            if a.get("failure_note"):
                found += "<br>" + esc(a["failure_note"])
            rows.append([aid, esc(a["metric"]), esc(a["scope"]), esc(a["threshold"]), STATUS_WORD[a["status"]], found, code(a["results"]) if a.get("results") else "-", esc(a["on_fail"])])
        return table(["Acceptance row", "Metric", "Scope", "Threshold", "Status", "Measured, or why not", "Results", "On fail"], rows)

    def prototype(self, item):
        p = self.items[item]["prototype"]
        o = [f"- **Tool:** {code(p['tool'])}. **Results:** {code(p['results_file'])}. Status: {esc(p['status'])}.",
             f"- **Run again:** `python tools/specgen/platform/{ITEM_TOOL[item]} --check` runs the prototype on the private data and compares with the results file (times left out)."]
        for k, label in (("engine", "Engine"), ("pipeline", "Pipeline"), ("private_outputs", "Private outputs")):
            if p.get(k):
                o.append(f"- **{label}:** {esc(p[k])}")
        o += ["", "What the prototype proved:", ""] + [f"- {esc(x)}" for x in p["proved"]]
        if p.get("not_proved"):
            o += ["", "What it does not prove:", ""] + [f"- {esc(x)}" for x in p["not_proved"]]
        if p.get("changes_in_other_prototypes"):
            o += ["", "Changes it needed in the other prototypes:", ""] + [f"- {esc(x)}" for x in p["changes_in_other_prototypes"]]
        return "\n".join(o)

    def proposals(self, item):
        rows = []
        for r in self.item_proposals(item):
            target = r.get("target") or r.get("file")
            why = r.get("why") or r.get("fault") or ""
            ev = r.get("evidence") or r.get("measured") or ""
            rows.append([r["id"], esc(target), esc(r["change"]), esc(why), esc(ev), esc(r["disposition"])])
        return table(["Proposal", "Against", "Change", "Why, or the fault", "Evidence", "What the integration did with it"], rows)

    # ---- results, per item (used by the page and by the README)
    def results_team_neutral(self):
        T = self.res["team_neutral"]
        tot, m, fv, g, ns, b = T["totals"], T["mirror"], T["focus_views"], T["gate"], T["neutral_site"], T["breaks"]
        mg, rp, gf, inp = tot["machine_gate"], tot["repeatable"], tot["game_facts"], tot["inputs"]
        o = [table(["Check", "Result"], [
            ["Games folded (pass `pbp_only`)", f"{n(inp['games'])}: {n(inp['pbp_rows'])} play rows, {n(inp['transitions'])} transitions ({n(inp['transitions_inferred'])} inferred), {n(inp['segments'])} segments; {n(inp['games_at_a_neutral_site'])} at a neutral site, {n(inp['games_with_extra_periods'])} with extra periods"],
            ["Machine gate", f"{n(mg['untyped_transitions'])} untyped transitions, {n(mg['transitions_outside_listed_dimensions'])} outside the listed dimensions, {n(mg['segment_breaks'])} segment breaks, {of(mg['view_cells_differ'], mg['view_cells'])} view cells differ; {of(mg['games_passing'], mg['games'])} games pass"],
            ["Repeatable", f"{of(rp['second_run_equal'], rp['games'])} games equal on a second run; {of(rp['names_and_team_ids_recoded_equal'], rp['games'])} equal with every team label and team id replaced by a code"],
            ["Final score", f"equal to the game record in {of(gf['final_score_equal'], gf['games_checked'])} gate-checked games ({of(gf['final_score_equal_all_games'], inp['games'])} over all); points of all possessions equal the final score in {of(gf['games_points_in_possessions_equal_final'], gf['games_checked'])}"],
            ["Possession balance", f"**{of(gf['games_over_possession_cap'], gf['games_checked'])} games exceed a difference of {n(g['params']['gate_possession_diff_max'])}** per period group (largest {n(gf['possession_diff_max_per_group'])}); {n(gf['possessions'])} possessions counted from the state"],
            ["Mirror test", f"fold(mirror(x)) = mirror(fold(x)) in {of(m['all_games']['games_equal'], m['all_games']['games'])} games ({of(m['games_equal'], m['games_tested'])} gate-passing), {n(m['cells_differ'])} cells differ, {n(m['floor_placed_by_default'])} players placed by default"],
            ["The replaced name rule of the harness", f"{n(m['replaced_rule_name_equals_home']['cells_differ'])} cells differ in {', '.join(m['replaced_rule_name_equals_home']['games_not_equal'])}; {n(m['replaced_rule_name_equals_home']['floor_placed_by_default'])} on-floor entries placed by default"],
            ["Focus views", f"{n(fv['views'])} views (two per game): {of(fv['cells_differ'], fv['cells_compared'])} cells differ between a game and its mirror; {n(fv['cells_differ_team_a_vs_team_b_swapped'])} between the two teams after the swap; {of(fv['sum_rule_broken'], fv['sum_rule_rows'])} rows break the sum rule; {of(fv['calls_without_focus_refused'], fv['games'])} calls without a focus team refused"],
            ["Game gate", "; ".join(f"{n(v)} `{k}`" for k, v in sorted(g["by_pbp_status"].items(), key=lambda kv: -kv[1])) + f" (P03 is `{g['P03']}`). Lineup: " + "; ".join(f"{n(v)} `{k}`" for k, v in sorted(g["by_lineup_status"].items(), key=lambda kv: -kv[1]))],
            ["Gate: coverage and credit", f"largest stretch of game clock without a row: median {n(g['measured']['clock_gap_max_s']['median'])} s, largest {n(g['measured']['clock_gap_max_s']['max'])} s (cap {n(g['params']['gate_max_clock_gap_s'])} s, set after seeing these games); "
                                          f"{n(len(g['measured']['games_with_a_period_without_rows']))} games with a period without rows; points credited to the side that scored them in {of(g['measured']['games_points_credited_equal'], g['games'])} games "
                                          f"(not in {', '.join(g['measured']['games_points_credited_differ']) or 'none'}); {of(mg['side_credited_rows_without_a_side'], mg['side_credited_rows'])} rows of a side-credited play type without a side; "
                                          f"{n(len(T['games_without_a_game_record']))} games without a game record. No held game tests the caps from above: the rejecting cases are made-up games in the tests"],
            ["Neutral site", f"{n(ns['neutral_rows'])} neutral team rows in {n(ns['neutral_site_games'])} games; {n(ns['home_rows'])} home and {n(ns['away_rows'])} away rows in the others; the rule holds in {of(ns['games_site_rule_holds'], ns['games'])}"],
            ["Breaks", f"{n(b['total'])} in all: " + ", ".join(f"{n(v)} `{k}`" for k, v in sorted(b["by_class"].items(), key=lambda kv: -kv[1])) + f"; {n(b['kinds_seen'])} kinds, {n(b['unclassified_kinds'])} unclassified, {n(b['spec_fault_kinds_without_proposal'])} spec-fault kinds without a proposal"],
            ["Fold time", f"median {T['timing']['fold_s_per_game']['median']:.2f} s per game, largest {T['timing']['fold_s_per_game']['max']:.2f} s (wall time on the laptop; not compared by --check)"],
        ]), ""]
        gap_class = {}
        for bc in self.items["team_neutral"]["break_classes"]:
            e = gap_class.setdefault(bc["gap"], {"class": set(), "kinds": 0, "proposals": set()})
            e["class"].add(bc["class"])
            e["kinds"] += 1
            if bc.get("proposal"):
                e["proposals"].update(re.findall(r"[HS]P-\d+", str(bc["proposal"])))
        o += ["Breaks by cause (every break is counted, classed and kept; rule X-8):", "",
              table(["Cause", "Class", "Breaks", "Kinds", "Proposal"],
                    [[code(k), ", ".join(sorted(gap_class[k]["class"])), n(v), n(gap_class[k]["kinds"]), ", ".join(sorted(gap_class[k]["proposals"])) or "-"]
                     for k, v in sorted(b["by_gap"].items(), key=lambda kv: -kv[1])], align={2: "---:", 3: "---:"}), ""]
        pr = T["proposals"]
        prow = []
        for pid in [k for k in pr if k != "all_tried"] + ["all_tried"]:
            x = pr[pid]
            if "breaks_before_without_lineup" in x:
                prow.append([pid if pid != "all_tried" else "**all that could be tried**", n(x["breaks_before_without_lineup"]), n(x["breaks_after_without_lineup"]),
                             of(x["games_machine_gate_holds"], x["games"]), of(x["games_final_score_equal"], x["games"])])
            else:
                prow.append([pid, "-", "-", "-", esc(x["tried_on"])])
        o += ["State-machine and harness proposals tried on the input rows (breaks without lineup breaks, the games that pass step 2 of the gate):", "",
              table(["Proposal", "Breaks before", "Breaks after", "Machine gate holds", "Final score equal"], prow), ""]
        grows = []
        for c, x in T["games"].items():
            gt = x["gate"]
            grows.append([c, n(x["pbp_rows"]), n(x["transitions"]), n(x["segments"]), n(x["untyped_transitions"]), n(x["segment_breaks"]), n(x["view_cells_differ"]),
                          n(x["final_score_equal"]), n(x["possession_diff_max_per_period"]), n(gt["breaks_spec_fault"]), n(gt["breaks_source_gap"]), n(gt["breaks_lineup"]),
                          n(x["mirror_cells_differ"]), code(gt["pbp_status"]), code(gt["lineup_status"])])
        o.append(details(f"Per game ({len(grows)} game codes)",
                         table(["Game", "Play rows", "Transitions", "Segments", "Untyped", "Segment breaks", "View cells differ", "Final score equal", "Largest possession difference",
                                "Typing faults", "Source gaps", "Lineup breaks", "Mirror cells differ", "Play-by-play status", "Lineup status"], grows)
                         + "\n\nTyping faults, source gaps and lineup breaks are the counts the gate uses. P03 is the game whose every row is credited to one team: its on-floor labels map to neither side, "
                         + f"so its {n(g['measured']['unknown_floor_labels'])} label faults are counted apart."))
        return "\n".join(o)

    def break_classes(self):
        kinds = self.res["team_neutral"]["breaks"]["kinds"]
        rows = []
        for bc in self.items["team_neutral"]["break_classes"]:
            k = kinds[bc["kind"]]
            rows.append([esc(bc["kind"]), bc["class"], code(bc["gap"]), n(k["count"]), n(k["games"]), f"{esc(bc['method'])}, {n(bc['read'])}", esc(bc.get("proposal") or "-"), esc(bc["seen"])])
        return table(["Break kind (the counter the fold writes, with its context)", "Class", "Cause", "Breaks", "Games", "How classed, instances", "Proposal", "What was seen"], rows)

    def results_query_layer(self):
        Q = self.res["query_layer"]
        lake, ref, cov, tm, sv = Q["lake"], Q["reference_check"], Q["coverage"], Q["timing"], Q["served"]
        sc = ref["second_computation"]
        pub = ref["published"]
        pub_cells = sum((v.get("publisher_call") or v["default"])["n_rows"] for v in pub.values())
        pub_default_mismatch = sum(v["default"]["mismatch"] for v in pub.values())
        pub_unexplained = sum((v.get("publisher_call") or v["default"])["mismatch"] for v in pub.values())
        by_def = sorted({k.split(" ")[0] for k, v in pub.items() if v["default_mismatch_cause"]})
        l4 = ref["l4_stored_values"]
        l4_all = sum(1 for v in l4.values() if v["common"] == v["l4_values"])
        s, same, asof, fvo, bd = Q["sessions"], Q["same_text"], Q["as_of_event"], Q["fold_vs_official"], Q["bindings"]
        o = [table(["Check", "Result"], [
            ["Engine", f"{esc(Q['engine']['version'])}; DuckDB installed: {n(Q['engine']['duckdb_installed'])}. The prepared DuckDB session script has {n(Q['engine']['duckdb_script_statements'])} statements and was not executed"],
            ["Lake", f"{n(lake['partitions'])} partitions for {n(lake['games'])} games, {n(lake['bytes'])} bytes; {n(lake['partitions_with_manifest'])} with a manifest, {n(lake['partitions_without_a_pointer'])} without a pointer, {n(lake['partitions_with_equal_path_and_file_hash_in_two_builds'])} with equal path and file hash in a second build"],
            ["Served by id", f"{n(sv['ids'])} required ids (at least {n(sv['ids_min'])}): {n(sv['answers'])} answers, {n(len(sv['ids_not_bound_or_stale']))} not bound or stale. In all {n(bd['bindings'])} ids are bound, {n(bd['texts_compiled'])} SQL texts compiled, {n(bd['texts_failed'])} failed, {n(len(bd['stale_bindings']))} stale"],
            ["Second computation", f"{of(sc['match'], sc['n_rows'])} served rows equal an independent pandas computation ({n(sc['metrics'])} ids, {n(sc['calls'])} calls; largest difference {sc['largest_abs_diff']:.1e})"],
            ["Against the publisher", f"{n(pub_cells)} published cells compared: {n(pub_unexplained)} unexplained. The default call differs in {n(pub_default_mismatch)} rows of {n(len(by_def))} ids ({', '.join(by_def)}), all of cause `source_definition`; the call that names the publisher's definition matches every one. Mismatches of cause binding fault or unknown: {n(ref['binding_fault_or_unknown'])}"],
            ["Stored L4 values", f"{n(len(l4))} checks against the private L4 reproduction: in {n(l4_all)} every stored value is found at the stored decimals; in the other {n(len(l4) - l4_all)} the stored value is already rounded to a whole number and is found when read as rounded"],
            ["Answers", f"{n(Q['answers']['answers'])} answers, {n(Q['answers']['answers_with_a_null_required_field'])} with a null required field; {n(Q['answers']['zero_denominator_cases'])} zero denominators, {n(Q['answers']['zero_denominator_cases_not_answered_undefined'])} not answered `undefined`; by status: " + ", ".join(f"{n(v)} `{k}`" for k, v in Q["answers"]["by_status"].items() if v)],
            ["Season grain", f"{of(bd['season_components_equal_summed_game_components'], bd['season_rows_checked'])} season rows are the ratio of summed game components; in {n(bd['season_rows_where_the_mean_of_game_values_would_differ'])} the mean of the game values would be a different number. "
                             f"{n(bd['game_answers_with_some_components_and_not_others'])} game answers hold some of their components and not others; {n(bd['season_rows_that_leave_a_game_row_out'])} season rows leave a game row out because a component is missing on it, and say so on the answer"],
            ["Sessions and versions", f"one synthetic correction per game, {n(s['games'])} games: the as-of session before equals what was served before in {n(s['as_of_before_equals_served_before'])}; the latest session equals a clean build of the corrected file in {n(s['latest_equals_clean_build_of_the_corrected_file'])}; a pin to the old state version equals the as-of session in {n(s['pin_to_the_old_state_version_equals_as_of_before'])}; a pin to a version not built raises in {n(s['pin_to_a_version_not_built_raises'])}. {of(s['values_changed_by_the_correction'], s['values_compared'])} values changed"],
            ["Same text for every consumer", f"{n(same['answers'])} answers asked twice: {n(same['same_binding_hash'])} same binding hash, {n(same['same_value'])} same value, {n(same['same_lineage_handle'])} same lineage handle; {of(same['logged_values_equal_to_a_new_query'], same['rows_logged'])} logged values equal a new query"],
            ["Cuts (as-of event)", f"halftime margin equals the first-half points in {of(asof['halftime_margin_equals_first_half_points'], asof['games_with_a_halftime_margin'])} games; {of(asof['cut_over_games']['season_rows_equal_to_the_games_before_the_cut'], asof['cut_over_games']['season_rows'])} season rows as of a tip time equal the games before it; {of(asof['cuts_refused_where_the_view_cannot_cut'], asof['cuts_that_must_be_refused'])} impossible cuts refused"],
            ["Fold alone against the official box", f"team cells {of(fvo['team_rows']['equal'], fvo['team_rows']['n_rows'])} equal ({n(fvo['team_rows']['differ'])} differ); player cells {of(fvo['player_rows']['equal'], fvo['player_rows']['n_rows'])} equal ({n(fvo['player_rows']['differ'])} differ); {n(fvo['answers_without_a_box_source'])} answers without a box source"],
            ["Neutrality of the SQL", f"{n(Q['neutrality']['texts'])} texts, {n(Q['neutrality']['team_literals_or_names'])} with a team literal or name"],
            ["Timing", f"opening a session over all games: {tm['open_session_s']['median']:.2f} s median, {tm['open_session_s']['max']:.2f} s largest; a call: {tm['all_calls_s']['median'] * 1000:.1f} ms median, {tm['all_calls_s']['max'] * 1000:.0f} ms largest over {n(tm['calls_timed'])} calls; budget {n(tm['budget_s'])} s"],
            ["The ten common queries (the Shall timing test of R-EN-18)", f"{n(tm['common_queries_two_games']['queries'])} queries over {n(tm['common_queries_two_games']['games'])} games: largest {tm['common_queries_two_games']['largest_s'] * 1000:.1f} ms, {n(tm['common_queries_two_games']['queries_over_budget'])} over the budget; run by the shim, not by DuckDB"],
            ["Stat corrections against what is served", (lambda c: f"one correction on each of {n(c['games'])} games: {n(c['served_values_changed'])} served answers changed ({', '.join(f'{n(v)} {k}' for k, v in c['served_values_by_change'].items())}), on {n(c['served_keys_changed'])} keys; "
                                                                    f"the stat_corrections rows of item 4 hold {n(c['served_keys_with_a_stored_row'])} of those keys, **miss {n(c['served_keys_without_a_stored_row'])}** and hold **{n(c['stored_keys_whose_served_value_did_not_change'])} keys whose served value did not change**; "
                                                                    f"equal in {of(c['games_where_the_stored_rows_are_exactly_the_served_keys'], c['games'])} games (ACC-DP-PV-9, failed)")(s["stat_corrections_against_served_values"])],
        ]), ""]
        vrows = [[code(v), n(x.get("n_rows")), n(x.get("duplicate_keys")), n(x.get("null_keys")), "yes" if x.get("served") else "defined, not served"] for v, x in Q["views"].items() if v != "focus_macros"]
        fm = Q["views"]["focus_macros"]
        o += ["Grain views on the held games:", "", table(["View", "Rows", "Duplicate keys", "Null keys", "Served"], vrows, align={1: "---:", 2: "---:", 3: "---:"}), "",
              f"Focus macros: {n(fm['focus_game_views'])} game views and {n(fm['focus_possession_views'])} possession views, {of(fm['cells_differ'], fm['cells'])} cells differ from the views of item 1; "
              f"{n(fm['focus_possession_rows_of_games_that_failed_the_gate'])} possession rows served for the {n(fm['games_that_failed_the_gate'])} game that failed the gate.", ""]
        crow = []
        for label, key in (("computable now = yes", "computable_now_yes"), ("computable now = after_pbp", "computable_now_after_pbp")):
            c = cov[key]
            for tier, x in c["by_tier"].items():
                crow.append([label, tier, n(x["served"]), n(x["bindable_now"]), n(x["needs_missing_table_or_column"]), n(x["needs_source_not_held"])])
            x = c["total"]
            crow.append([f"**{label}**", f"**all ({n(c['entries'])})**", f"**{n(x['served'])}**", f"**{n(x['bindable_now'])}**", f"**{n(x['needs_missing_table_or_column'])}**", f"**{n(x['needs_source_not_held'])}**"])
        o += ["Coverage of the metric registry (every entry in exactly one class):", "",
              table(["Registry flag", "Data tier", "Served", "Bindable now", "Needs a table or column that does not exist", "Needs a source we do not hold"], crow, align={2: "---:", 3: "---:", 4: "---:", 5: "---:"}), "",
              "Tables the unserved entries need most: "
              + "; ".join(f"`{x['table']}` {n(x['entries'])}" for x in cov["computable_now_yes"]["most_needed_missing_tables"][:6]) + " (flag yes); "
              + "; ".join(f"`{x['table']}` {n(x['entries'])}" for x in cov["computable_now_after_pbp"]["most_needed_missing_tables"][:6]) + " (flag after_pbp). "
              f"The registry's own count block says {n(cov['registry_count_block_says_yes'])} entries with the flag yes; counting the entries gives {n(cov['computable_now_yes']['entries'])}.", ""]
        mrows = []
        for mid, x in sc["per_metric"].items():
            p_ = [f"{k.split('(')[1].rstrip(')')}: {of((v.get('publisher_call') or v['default'])['match'], (v.get('publisher_call') or v['default'])['n_rows'])}"
                  + ("" if v["reproduced_by"] == "default call" else " by " + ", ".join(f"{a} {b}" for a, b in v["reproduced_by"].items()).replace("{", "").replace("}", "").replace("'", ""))
                  for k, v in pub.items() if k.split(" ")[0] == mid]
            req = sv["per_metric"].get(mid)
            mrows.append([code(mid), esc(self.metric_names.get(mid, "")), "required" if req else "also bound", of(x["match"], x["n_rows"]), esc("; ".join(p_)) or "-"])
        o.append(details(f"Every bound metric id ({len(mrows)})",
                         table(["Metric id", "Name", "List", "Rows equal to the second computation", "Published cells equal (team, player)"], mrows)))
        return "\n".join(o)

    def results_lineage(self):
        L = self.res["lineage"]
        st, cc, g, rr, rb, tp, ov, hp, old, tm = (L[k] for k in ("sample_test", "cross_check", "graph", "run_records", "rebuild", "tamper", "overhead", "hops", "old_version", "timing"))
        trials = tp["trials"]
        modes = {}
        for t in trials:
            modes.setdefault(t["mode"], []).append(t)
        ff = rr["forced_failure"]
        half = cc["range_read_as_first_written_half_open"]
        o = [table(["Check", "Result"], [
            ["The 1 % test (R-EN-19)", f"{of(st['resolved'], st['sampled'])} sampled rows resolve to input files, input rows, config hash and code version, on {of(st['tables_with_every_sampled_row_resolved'], st['tables'])} tables ({n(st['n_rows'])} rows in all); {n(st['checked']['partitions_hashed'])} partition files and {n(st['checked']['raw_files_hashed'])} raw files hashed again on the way"],
            ["Old lineage after a correction", f"{of(old['rows_of_the_snapshot_before']['resolved'], old['rows_of_the_snapshot_before']['sampled'])} rows of the snapshots before a correction resolve, {n(old['rows_of_the_snapshot_before']['reach_the_new_pull'])} reach the new pull; {n(old['partitions_bound_by_both_snapshots'])} partitions are shared by both snapshots and {of(old['of_them_resolving_to_a_different_pull_in_each_snapshot'], old['rows_checked_in_them'])} rows checked in them resolve to a different pull in each"],
            ["Brute-force cross-check", f"every input row of every game deleted once: {of(cc['all_rows_whose_inputs_differ'], cc['all_rows_checked'])} rows have inputs that differ from the rule; {n(cc['inputs_after_the_row'])} inputs after a row. Read half-open, as first written, " + ", ".join(f"{of(v['rows_whose_inputs_differ'], v['n_rows'])} `{k}`" for k, v in half.items()) + " rows would name the wrong inputs"],
            ["Stage graph", f"{n(g['stages'])} stages, {n(g['tables_written'])} tables written: {n(g['cycles'])} cycles, {n(g['tables_with_two_writers'])} tables with two writers, {n(g['reads_without_writer_or_source'])} reads without a writer; {n(len(g['stages_that_differ_from_the_code']))} stages differ from the code; {n(g['code_reach']['stages_reaching_a_file_they_do_not_declare'])} reach a file they do not declare. Longest chain: {n(g['longest_chain_of_stages']['stages'])} stages"],
            ["Run records", f"{n(rr['stage_executions'])} stage executions ({', '.join(f'{n(v)} {k}' for k, v in rr['by_status'].items())}), {n(rr['records_with_a_missing_field'])} with a missing field (the {n(rr['fields_checked']['record'])} field names of the change set, {n(rr['fields_checked']['of_an_input'])} of an input, {n(rr['fields_checked']['of_an_output'])} of an output); {of(rr['version_ids_that_open_to_their_parts'], rr['version_ids'])} version ids open to their parts; run records hold {pct(tm['share_of_the_first_build_inside_run_records'], 0)} of the wall time of the first build"],
            ["A forced failure", f"stage `{ff['failed_stage']}` made to raise: {n(ff['failed_run_records'])} failed record with its error and inputs, {n(ff['pointers_moved'])} pointers moved, the raw pull kept. The same bytes registered again run {n(ff['retry_stages_run'])} stages (a failed correction stays stuck; proposal PP-LN-5)"],
            ["Rebuild", f"{of(rb['equal_path_and_file_hash_in_two_builds'], rb['content_partitions'])} partitions equal in two builds, {n(rb['duplicate_row_ids'])} duplicate row ids; a second run writes {n(rb['second_run_planned']['files_written'])} files and takes {pct(tm['second_run_planned_share'])} of the first when planned from the run records ({pct(tm['second_run_as_written_share'])} as first written, hashing every slice again)"],
            ["Tamper", f"{n(len(trials))} trials (one byte changed): " + "; ".join(f"{n(len(v))} on `{k}`" for k, v in modes.items()) + f". In {n(sum(1 for t in trials if t['hash_mismatches'] == 1 and t['the_changed_file_is_the_mismatch']))} exactly one hash mismatch, the changed file; {n(sum(t['partitions_flagged_of_another_game'] for t in trials))} partitions of another game flagged; {n(tp['mismatches_after_every_file_is_put_back'])} mismatches after the files are put back"],
            ["Trace of a number", f"{of(sum(1 for t in L['trace']['traces'] if t.get('equal')), len(L['trace']['traces']))} traces on a held game reach exactly the raw play rows a direct count from the file gives"],
            ["Storage cost", f"**{ov['total']['_bytes_per_row']:.0f} bytes per row, {pct(ov['total']['_share_of_partition_bytes'])} of the partition bytes** (cap {pct(self.items['lineage']['params']['lineage_overhead_cap_share']['value'], 0)}); {pct(ov['total']['share_of_partition_bytes_without_run_records'])} without run records. An edge table, the rejected option, would add {pct(ov['edge_table_rejected_option']['share_of_partition_bytes'], 0)} ({n(ov['edge_table_rejected_option']['edges'])} edges)"],
            ["Hops", f"one unit (rule X-18): table-to-table steps from the row down to the raw pull row. Bound {n(hp['bound'])} (R-DQ-04). **Manifest chain at most {n(hp['largest_manifest_chain'])}** (over the bound: {', '.join(hp['tables_over_the_bound_by_manifest_chain'])}); **row chain at most {n(hp['largest_row_chain'])}** (over the bound: {', '.join(hp['tables_over_the_bound_by_row_chain'])})"],
        ]), ""]
        srows = []
        for t, x in st["per_table"].items():
            ovt = ov["per_table"].get(t, {})
            srows.append([code(t), x["lineage_class"], n(x["n_rows"]), of(x["resolved"], x["sampled"]), n(hp["manifest_chain_by_table"].get(t)), n(hp["row_chain_by_table"].get(t)),
                          f"{ovt['bytes_per_row_without_run_records']:.1f}" if "bytes_per_row_without_run_records" in ovt else "-"])
        o += ["Per table:", "", table(["Table", "Lineage class", "Rows", "Sampled rows that resolve", "Manifest chain (hops)", "Row chain (hops)", "Lineage bytes per row, without run records"], srows,
                                      align={2: "---:", 3: "---:", 4: "---:", 5: "---:", 6: "---:"}), ""]
        rrows = [[esc(x["what"]), n(x["stage_executions"]), n(x["stages_run"]), n(x["stage_skipped_with_a_changed_input"]), n(x["stage_run_without_a_reason"]),
                  of(x["current_partitions_equal_to_a_clean_build"], x["current_partitions_compared"])] for x in L["selective_rerun"].values()]
        o += ["Selective re-run (one change at a time, then every current partition compared with a build from nothing):", "",
              table(["Change", "Stage executions", "Run", "Skipped with a changed input", "Run without a reason", "Partitions equal to a clean build"], rrows, align={1: "---:", 2: "---:", 3: "---:", 4: "---:"})]
        return "\n".join(o)

    def results_pbp_versions(self):
        V = self.res["pbp_versions"]
        sc, eq, rc, old, lin, ak, ver, df, stc, tm = (V[k] for k in ("scope", "equality", "reach", "old_version", "lineage", "as_of_known", "versions", "diff", "stat_corrections", "timing"))
        gt = V["gate"]
        o = [table(["Check", "Result"], [
            ["Trials", f"{n(sc['games'])} games x {n(len(sc['kinds']))} kinds x {n(sc['trials_per_game_and_kind'])} trials: {n(sc['trials_run'])} ran, {n(sc['trials_not_applicable'])} not applicable (no eligible row), {n(sc['trials_in_error'])} in error; plus {n(sc['control_trials'])} cosmetic controls and {n(ver['reverts'])} reverts"],
            ["(a) Incremental equals a clean full build", f"{of(eq['equal_to_clean_build'], eq['trials'])} trials; {n(eq['files_compared'])} Parquet files compared, {n(eq['files_unequal'])} unequal; {n(eq['derived_tables_not_rebuilt_and_equal_to_clean'])} table files were not rebuilt and are byte-equal to the clean build; old output plus change set equals new output in {of(eq['old_plus_change_set_is_new'], eq['trials'])}"],
            ["(b) Reach", f"{n(rc['change_set_rows_before_the_earliest_change'])} changed rows end before the earliest changed instant; {n(rc['trials_with_a_dimension_outside_the_prediction'])} trials change a dimension outside the prediction. The clock-overlap wording of R-SY-20 does not hold: {of(rc['trials_with_changed_rows_after_the_changed_clock_range'], rc['trials'])} trials change rows after the changed clock range and {n(rc['trials_that_reach_the_last_transition'])} reach the last transition"],
            ["(c) The old version", f"{of(old['old_files_changed'], old['old_files_checked'])} old files changed; {of(ak['sessions_that_differ'], ak['sessions_before_the_correction'])} as-of sessions before the correction differ; {of(ak['sessions_at_the_correction_that_see_the_new_version'], ak['trials'])} sessions at the correction see the new version"],
            ["(d) Lineage of the changed rows", f"{of(lin['rows_checked'] - lin['rows_unresolved'], lin['rows_checked'])} changed rows resolve to the new pull, in at most {n(lin['largest_hop_count_to_the_raw_pull'])} hops from the row to the raw pull (rule X-18; over the bound of 5, as ACC-DP-LN-10 says); {n(lin['retracted_rows_still_current'])} retracted rows still current"],
            ["The game gate on the corrected version", f"{of(gt['trials_whose_corrected_version_stays_served'], gt['trials'])} corrected versions pass the gate of item 1 and stay served; **{n(gt['trials_whose_corrected_version_fails_the_gate'])} fail it and are withdrawn** (" + ", ".join(f"{n(v)} `{k}`" for k, v in gt["by_status_after"].items()) + f"); with the final score a pull of the game record would give: " + ", ".join(f"{n(v)} `{k}`" for k, v in gt["by_status_after_with_the_game_record_pulled_again"].items()) + f". {n(gt['trials_on_a_game_that_failed_the_gate_before'])} trials ran on the game that failed the gate before"],
            ["Versions", f"the same file twice: {of(ver['games_two_pulls_one_version'], ver['games'])} games give 2 pulls, 1 version, {n(ver['new_partitions_on_the_second_pull'])} new partitions. A cosmetic change: a new version in {of(stc['control_trials_with_a_new_version'], stc['control_trials'])}, {n(stc['stages_run_for_a_cosmetic_change'])} stages run, {n(stc['rows_for_a_cosmetic_change'])} rows changed. A revert: back to the old version id in {of(ver['reverts_back_to_the_old_version'], ver['reverts'])}, {n(ver['reverts_new_content_partitions'])} new content partitions"],
            ["Diff", f"{of(df['diff_equals_edit'], df['trials'])} diffs equal the edit made; {of(df['duplicate_source_play_ids'], ver['play_rows'])} play ids of the source duplicated; {n(ver['fields_without_a_class'])} fields without a class"],
            ["Re-score (the mechanism, on stand-in bindings)", f"the stat corrections equal the values that differ against a clean build of the corrected file in {of(stc['sets_equal_to_the_clean_build'], stc['trials'])} trials; {of(stc['values_recomputed'], stc['values_in_all'])} values recomputed, {n(stc['correction_rows'])} changed "
                                                               f"({n(stc['correction_rows_in_trials_whose_version_is_withdrawn'])} of them in trials whose version the gate withdraws). Scored with {esc(stc['scored_with'])}"],
            ["Compute", f"{n(eq['stages_run_incremental'])} stages run incrementally against {n(eq['stages_run_clean_build'])} in clean builds ({n(eq['stages_skipped_incremental'])} skipped). A stage that runs writes its whole partition: a median of {pct(rc['share_of_derived_rows_rewritten']['median'], 0)} of a game's derived rows is rewritten, while a median of {pct(rc['share_of_derived_rows_changed']['median'], 2)} changes"],
            ["Time", f"incremental {tm['incremental_s']['median']:.2f} s median against {tm['clean_build_s']['median']:.2f} s for a clean build of one game: at this tier the skip buys a proof of what is untouched, not time"],
        ]), ""]
        krows = []
        for k in sc["kinds"]:
            x = V["per_kind"][k]
            sh, below = x["share_of_derived_rows_changed"], x["share_of_rows_changed_below_events"]
            krows.append([code(k), n(x["trials"]), n(x["not_applicable"]), of(x["check_a_equal_to_clean_build"], x["trials"]), n(x["check_b_trials_with_rows_before_the_change"]),
                          n(x["check_c_old_files_changed"]), of(x["check_d_rows_resolved"], x["check_d_rows"]), pct(sh["median"], 2), pct(sh["max"]), pct(below["median"], 2),
                          pct(x["share_of_derived_rows_rewritten"]["median"], 0), n(x["trials_whose_corrected_version_fails_the_gate"]), pct(x["metric_values_recomputed_share"]["median"])])
        o += ["Per correction kind (rows changed = rows of the game's derived tables inserted, retracted or changed: the size of the change set; rows rewritten = rows of the tables whose stage ran: the compute):", "",
              table(["Kind", "Trials", "Not applicable", "(a) equal to a clean build", "(b) trials with a row before the change", "(c) old files changed", "(d) changed rows that resolve",
                     "Rows changed, median", "Largest", "Median below the events table", "Rows rewritten, median", "Versions the gate withdraws", "Metric values recomputed, median"], krows,
                    align={i: "---:" for i in range(1, 13)}), "",
              table(["Table", "Share of its rows changed, median", "Largest"], [[code(t), pct(x["median"], 2), pct(x["max"])] for t, x in rc["share_of_rows_changed_by_table"].items()], align={1: "---:", 2: "---:"}), "",
              "A cumulative column spreads a change: the running score of the source sits on every later event row, and the score at the start sits on every later possession row (resolution C11)."]
        return "\n".join(o)

    def results(self, item):
        return getattr(self, f"results_{item}")()

    # ---- item section of the page
    def item_section(self, k, item):
        it = self.items[item]
        s = it["summary"]
        o = [f"**The ask.** {esc(it['ask'])}", "", f"- **Now exact.** {esc(s['exact'])}", f"- **Proved.** {esc(s['proved'])}", f"- **Open.** {esc(s['open'])}",
             f"- **Live rows sharpened or split:** {', '.join(it['live_rows'])}.", "",
             f"### {k}.1 Requirement rows", "", "In the format of the live requirements, ready to paste. The last column is the inbox reference.", "",
             self.requirement_table(item), "", self.requirement_status_table(item), "",
             f"### {k}.2 Design decisions", "", self.decisions(item), "",
             f"### {k}.3 Schemas", "", self.schemas(item), ""]
        if item == "query_layer":
            sch = it["schemas"]
            bc = sch["binding_contract"]
            fb, ab = sch["first_bindings"], sch["also_bound"]
            o += ["**View files.** " + esc(sch["view_files"]["place"]) + ". " + esc(sch["view_files"]["header"]) + " Dialect: " + esc(sch["view_files"]["dialect"]), "",
                  "**Columns defined but not served yet:**", "", table(["View", "Columns", "Why"], [[code(v), codes(x["columns"]), esc(x["why"])] for v, x in sch["not_served_yet"].items()]), "",
                  f"**Answer statuses:** {codes(sch['answer_statuses'])}.", "",
                  f"**The binding of a metric** ({esc(bc['file'])}):", "", table(["Field", "Holds"], [[code(f), esc(t)] for f, t in bc["fields"].items()]), "",
                  f"**The named list `first_bindings`.** {esc(fb['rule'])}", "",
                  table(["Grain", "Metric ids"], [[code(g_), codes(ids_)] for g_, ids_ in fb.items() if g_ != "rule"]), "",
                  f"**Also bound.** {esc(ab['rule'])} {esc(ab['on_team_and_player_rows'])}", "",
                  table(["Grain", "Metric ids"], [[code(g_), codes(ids_)] for g_, ids_ in ab.items() if isinstance(ids_, list) and g_ != "several_values_under_one_id"]), "",
                  f"Ids that hold several values (served through a variant): {codes(ab['several_values_under_one_id'])}.", ""]
        if item == "lineage":
            o += ["**Lineage classes** (how a row of a table names its inputs):", "", table(["Class", "Rule"], [[code(c), esc(t)] for c, t in it["lineage_classes"].items()]), "",
                  f"**The stage graph.** {esc(it['stage_graph']['note'])} The stages in run order are the table of [section 2.1](#21-the-path-of-a-row); what each declares:", "",
                  details(f"Declared config keys and code files of the {len(it['stage_graph']['stages'])} stages",
                          table(["Stage", "Config it declares", "Code it declares"], [[code(st["id"]), esc("; ".join(st["config"])) or "none", codes(st["code"])] for st in it["stage_graph"]["stages"]])), ""]
        if item == "pbp_versions":
            o += [f"**State dimensions the stages below the fold read:** {codes(it['schemas']['dimensions_read'])}.", ""]
        o += [f"### {k}.4 Algorithms", "", "Exact, numbered steps. Open one to read it.", "", self.algorithms(item), "",
              f"### {k}.5 Parameters", "", self.params(item), "",
              f"### {k}.6 What the prototype measured", "", self.results(item), ""]
        if item == "team_neutral":
            o += [details(f"Every break kind with its class ({len(it['break_classes'])})", self.break_classes()), ""]
        o += [f"### {k}.7 Acceptance", "", self.acceptance(item), "",
              f"### {k}.8 The prototype", "", self.prototype(item), "",
              f"### {k}.9 Proposals this item wrote against other files", "", self.proposals(item)]
        return "\n".join(o)

    # ---- section 8
    def measured(self):
        tags = {}
        rows_assumed = []
        blocks = [("cross-item", self.pack["cross_item"]["params"])] + [(ITEM_TITLE[i], self.items[i]["params"]) for i in D.ITEMS]
        for where, block in blocks:
            for k, v in block.items():
                tag = v["evidence"].split(":")[0]
                tags[tag] = tags.get(tag, 0) + 1
                if tag == "assumed":
                    rows_assumed.append([code(k), where, fmt_value(v["value"]), esc(v["unit"]), esc(v["evidence"])])
        total = sum(tags.values())
        T, V, L, Q = (self.res[k] for k in ("team_neutral", "pbp_versions", "lineage", "query_layer"))
        o = [f"Every parameter carries a why and an evidence tag. Of {n(total)} parameters:", "",
             table(["Evidence tag", "Parameters", "Means"], [[code(k), n(v), esc(self.pack["conventions"]["evidence_tags"]["tags"][k])] for k, v in sorted(tags.items(), key=lambda kv: -kv[1])], align={1: "---:"}), "",
             f"The {n(len(rows_assumed))} assumed parameters, each with the measurement that will replace it:", "",
             table(["Parameter", "Item", "Value", "Unit", "Why assumed, and what replaces it"], rows_assumed), "",
             "**What the numbers rest on.**", "",
             f"- {n(T['games_held'])} held games, all with the focus programme on one side. Every game has two teams, so home and away are both tested; a game between two other teams is not held.",
             f"- {n(V['scope']['trials_run'])} corrections, all synthetic: made by editing a held pull. No game is held in two real pulls.",
             f"- {esc(self.items['query_layer']['prototype']['engine'])}",
             f"- The play-by-play tier only: no frame table and no second table exists, so nothing is measured about them (storage share, class `partition`).",
             f"- Wall times are from one laptop shared with other runs; they are reported and not compared by `--check`.", "",
             "**What is not proven**, row by row:", ""]
        for item, aid, a in self.acc_rows():
            if a["status"] == "not_yet_testable":
                o.append(f"- {aid} (not yet testable): {esc(a['reason'])}")
            elif a["status"] == "failed":
                o.append(f"- {aid} (failed): {esc(a['failure_note'])}")
        for x in self.items["lineage"]["prototype"].get("not_proved") or []:
            o.append(f"- Lineage: {esc(x)}")
        o.append(f"- Corrections: {esc(V['scope']['note'])} The session checks on the SQL of item 2 hold on {n(Q['sessions']['games'])} games with one correction each (ACC-DP-QL-7), and the pipeline of item 3 runs them on {n(L['scope']['games_with_a_synthetic_correction'])} games. "
                 f"The stat corrections do not hold against what the query layer serves (ACC-DP-PV-9, failed): follow-up FU-2 makes them a stage of the query layer.")
        o.append(f"- The gate caps: the three caps of the game gate were set after seeing the {n(T['games_held'])} held games; no held game tests one from above (OQ-DP-TN-7).")
        return "\n".join(o)

    # ---- section 9
    def questions_section(self):
        qs = self.questions()
        calls = [q for _, q in qs if re.search(r"\bcalls?\b", f"{q['question']} {q['recommended']}") and "no external call" not in q["recommended"]]
        o = [f"{n(len(qs))} questions. Each has a recommended answer; an unanswered question does not block the other baselines. The first {n(len(self.pack.get('open_questions') or []))} are about the baseline as a whole.", ""]
        for group in ["all four items"] + [ITEM_TITLE[i] for i in D.ITEMS]:
            rows = [[q["id"], esc(q["question"]), esc(q["recommended"]), esc(q["status"])] for g_, q in qs if g_ == group]
            if rows:
                o += [f"**{group[0].upper() + group[1:]}**", "", table(["Id", "Question", "Recommended answer", "Status"], rows), ""]
        o += ["**Calls on outside sources this baseline would want.** None was made: this baseline made no network call. The questions that ask for one:", "",
              table(["Id", "What would be pulled"], [[q["id"], esc(q["recommended"])] for q in calls])]
        return "\n".join(o)

    # ---- section 10
    def follow_ups(self):
        ch = self.changes
        tn = ch["team_neutral"]
        c = tn["counts"]
        n_other = sum(len(v) for v in tn["other_renames"].values())
        n_add = sum(len(v) for v in ch["column_additions"].values())
        n_new_cols = sum(len(v["columns"]) for v in ch["new_tables"].values())
        disp = {}
        for _, r in D.proposal_rows(self.pack):
            k = str(r["disposition"]).partition(":")[0]
            disp[k] = disp.get(k, 0) + 1
        o = [f"Everything below is a proposal. Nothing in `schema/tables`, `config/state_machine.yaml`, `tools/state/`, `config/metrics.yaml` or the live requirements was edited. Change set: `schema/platform_changes.yaml` ({esc(ch['status'])}).", "",
             "### 10.1 The change set in numbers", "",
             table(["Part of the change set", "Size"], [
                 ["Audit for team-relative columns", f"{n(c['tables_scanned'])} table specs and {n(c['columns_scanned'])} columns scanned; {n(c['flagged'])} flagged in {n(c['tables_touched'])} tables = {n(c['changed'])} changed + {n(c['kept_row_relative'])} kept as relative to the row's own team + {n(c['false_hits'])} false hits"],
                 ["Renames the token scan cannot see", f"{n(n_other)} in {n(len(tn['other_renames']))} tables; {n(len(tn['definition_fixes']))} definition fixes; {n(len(tn['global_metadata']['renames']))} renames in `schema/global_metadata.yaml`"],
                 ["Columns added to existing tables", f"{n(n_add)} in {n(len(ch['column_additions']))} tables"],
                 ["Existing columns redefined", n(len(ch["column_redefinitions"]))],
                 ["New tables", f"{n(len(ch['new_tables']))} with {n(n_new_cols)} columns"],
                 ["Views", n(len(ch["views"]))],
                 ["Proposals for the state machine", n(len(ch["state_machine_proposals"]))],
                 ["Proposals for the K09 harness", n(len(ch["harness_proposals"]))],
                 ["Text fixes to live requirement rows", n(len(ch["requirement_text_fixes"]))],
                 ["Follow-up work", n(len(ch["follow_ups"]))],
             ]), "",
             f"The {n(len(D.proposal_rows(self.pack)))} proposals the four items wrote against each other's blocks and against other files (sections 4.9 to 7.9) each have a disposition: "
             + ", ".join(f"{n(v)} {esc(k.replace('_', ' '))}" for k, v in sorted(disp.items(), key=lambda kv: -kv[1])) + ".", "",
             "### 10.2 Text fixes to live requirement rows", "",
             table(["Row", "Fix"], [[e["row"], esc(e["fix"])] for e in ch["requirement_text_fixes"]]), "",
             "### 10.3 Proposals for `config/state_machine.yaml`", "",
             table(["Id", "Where", "Fault", "Change", "Measured", "Serves"], [[e["id"], esc(e["file"]), esc(e.get("fault", "-")), esc(e["change"]), esc(e.get("measured", "-")), ", ".join(e["requirements"])] for e in ch["state_machine_proposals"]]), "",
             "### 10.4 Proposals for the K09 harness (`tools/state/k09_fold.py`)", "",
             table(["Id", "Where", "Fault", "Change", "Measured", "Serves"], [[e["id"], esc(e["file"]), esc(e.get("fault", "-")), esc(e["change"]), esc(e.get("measured", "-")), ", ".join(e["requirements"])] for e in ch["harness_proposals"]]), "",
             "### 10.5 Follow-up work", "",
             table(["Id", "From", "Owner", "Work"], [[e["id"], ", ".join(e["from"]), esc(e["owner"]), esc(e["work"])] for e in ch["follow_ups"]]), "",
             "### 10.6 Existing columns whose meaning changes", "",
             table(["Column", "Fix", "Why", "Serves"], [[code(f"{e['table']}.{e['column']}"), esc(e["fix"]), esc(e["why"]), ", ".join(e["requirements"])] for e in ch["column_redefinitions"]]), "",
             "### 10.7 Every rename of the team-neutral change set", ""]
        arows = []
        for t, cols in tn["audit"].items():
            for col, d in cols.items():
                to = d.get("to")
                new = codes(to if isinstance(to, list) else [to]) if to else ""
                if d.get("values_map"):
                    new += ("; " if new else "") + "values " + ", ".join(f"{code(a)} to {code(b)}" for a, b in d["values_map"].items())
                arows.append([code(f"{t}.{col}"), esc(d["action"].replace("_", " ")), new or "-", esc(d["why"])])
        orows = [[code(f"{t}.{e['column']}"), codes(e["to"] if isinstance(e["to"], list) else [e["to"]]), esc(e["why"])] for t, es in tn["other_renames"].items() for e in es]
        o += [esc(tn["rule"]), "",
              details(f"The {len(arows)} flagged columns, one disposition each", table(["Column", "Action", "New name or values", "Why"], arows)), "",
              details(f"The {len(orows)} renames the token scan cannot see", table(["Column", "New name", "Why"], orows)), "",
              details(f"The {n_add} columns added to existing tables",
                      table(["Column", "Type", "Definition", "Serves"], [[code(f"{t}.{e['column']}"), esc(e["type"]), esc(e["definition"]), ", ".join(e["requirements"])] for t, es in ch["column_additions"].items() for e in es])), "",
              f"- {esc(tn['kept_as_model'])}", f"- Metric inputs: {esc(tn['metric_inputs']['note'])}", f"- Live game state: {esc(tn['live_state_note'])}"]
        return "\n".join(o)

    # ---- section 11
    def journal(self):
        o = []
        for j in self.pack["journal"]:
            o += [f"**Pack {j['version']}, {j['date']}**", ""] + [f"- {esc(e)}" for e in j["entries"]] + [""]
        for item in D.ITEMS:
            o += [details(f"{ITEM_TITLE[item]}: {len(self.items[item]['journal'])} entries", "\n".join(f"- {e['date']}: {esc(e['entry'])}" if isinstance(e, dict) else f"- {esc(e)}" for e in self.items[item]["journal"])), ""]
        return "\n".join(o).rstrip()

    # ---- the page
    def build_page(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        T = self.res["team_neutral"]
        fill = {"DATE": self.pack["date"], "RUN_DATE": self.run_date, "DOC_DATE": self.doc_date, "VERSION": self.pack["version"], "STATUS": esc(self.pack["status"]), "SCOPE": esc(self.pack["scope"]),
                "N_GAMES": n(T["games_held"]), "N_REQ": n(len(self.req_rows())), "N_ACC": n(sum(self.acc.values())),
                "N_MET": n(self.acc["met"]), "N_FAILED": n(self.acc["failed"]), "N_NYT": n(self.acc["not_yet_testable"]), "N_QUESTIONS": n(len(self.questions())),
                "FOUR_ITEMS": self.four_items(), "ACCEPTANCE_SUMMARY": self.acceptance_summary(), "FIT": self.fit(), "SHARED": self.shared(),
                "MEASURED": self.measured(), "QUESTIONS": self.questions_section(), "FOLLOW_UPS": self.follow_ups(), "JOURNAL": self.journal(),
                "FILES": "\n".join(f"- **{esc(k.replace('_', ' '))}:** {esc(v)}" for k, v in self.pack["files"].items())}
        for k, item in enumerate(D.ITEMS, 4):
            fill[f"ITEM_{k - 3}"] = self.item_section(k, item)
        for k, v in fill.items():
            text = text.replace("{{" + k + "}}", str(v))
        return text

    # ---- the README of the results folder
    def build_readme(self):
        T, Q, L, V, I = (self.res[k] for k in RESULT_NAMES)
        a = self.acc
        o = ["# Data platform (baseline 6): four reference prototypes on the held play-by-play", "",
             f"Generated by `tools/specgen/platform/gen_doc.py` from the JSON files of this folder and `config/data_platform.yaml` (pack {self.pack['version']} of {self.pack['date']}; prototypes run {self.run_date}). Do not edit by hand.",
             "Aggregates and game codes P01.. only: no team name, no game id of a source, no play text, no hash and no row id. The code to game rule is `dplib.discover_games` (the order of the private files).", "",
             "The page that explains the design is [docs/data/data_platform.md](../../docs/data/data_platform.md).", "",
             "## What was run", "",
             table(["Item", "Tool", "What it proved", "Games", "Results file"], [
                 [f"{k}. {ITEM_TITLE[item]}", code(self.items[item]["prototype"]["tool"]), esc(self.items[item]["summary"]["proved"]), n(T["games_held"]), code(Path(self.items[item]["prototype"]["results_file"]).name)]
                 for k, item in enumerate(D.ITEMS, 1)]
                 + [["All four", "`tools/specgen/platform/dplib.py --integration`", f"The numbers the four files share ({of(I['shared_numbers']['n_equal'], I['shared_numbers']['n_checked'])} equal) and the stored columns of the prototype lake against the spec", n(T["games_held"]), "`integration.json`"]]), "",
             f"- **Data.** The {n(T['games_held'])} games of licensed play-by-play we hold ({n(T['totals']['inputs']['pbp_rows'])} play rows), with the official team and player box for {n(Q['games']['with_official_team_box'])} of them. Private; never in this repo.",
             f"- **Corrections.** No game is held in two real pulls. Item 4 edits a held pull: {n(V['scope']['trials_run'])} synthetic corrections of {n(len(V['scope']['kinds']))} kinds, {n(V['scope']['control_trials'])} cosmetic controls and {n(V['versions']['reverts'])} reverts. Items 2 and 3 use one synthetic correction per game.",
             "- **Network.** No call to any data source was made.",
             f"- **Outputs.** Every Parquet file, lake, run record and lineage table is under the private scratch folder, never in the repo ({n(Q['lake']['partitions'])} partitions for item 2, {n(L['rebuild']['content_partitions'])} for item 3 with the corrections).", "",
             "## Headline", "", self.four_items(), "",
             f"{n(len(self.req_rows()))} requirement rows and {n(sum(a.values()))} acceptance rows: {n(a['met'])} met, {n(a['failed'])} failed and kept as failed, {n(a['not_yet_testable'])} not yet testable.", "",
             self.acceptance_summary(), ""]
        for k, item in enumerate(D.ITEMS, 1):
            o += [f"## Item {k}. {ITEM_TITLE[item]} (`{Path(self.items[item]['prototype']['results_file']).name}`)", "", self.results(item), ""]
            if item == "pbp_versions":
                grows = [[c, n(x["n_plays"]), n(x["trials"]), n(x["not_applicable"]), of(x["equal_to_clean_build"], x["trials"]), pct(x["share_of_derived_rows_changed_median"], 2), n(x["breaks"])] for c, x in V["per_game"].items()]
                o += [details(f"Per game ({len(grows)} game codes)", table(["Game", "Play rows", "Trials", "Not applicable", "Equal to a clean build", "Rows changed, median", "Breaks of the fold"], grows)), ""]
        o += ["## Numbers the four files share (`integration.json`)", "",
              table(["What", "Values", "Equal"], [[esc(x["what"]), "<br>".join(f"{code(k)} = {n(v)}" for k, v in x["values"].items()),
                                                    "yes" if x["equal"] else (f"difference {n(x['difference'])}, explained" if x.get("difference") is not None else "no")] for x in I["shared_numbers"]["list"]]), "",
              f"Stored columns of the prototype lake: {n(I['stored_columns']['n_stored'])} columns in {n(I['stored_columns']['n_tables'])} tables, {n(I['stored_columns']['n_stored_in_spec'])} under the name the spec gives; "
              f"{n(I['stored_columns']['n_tables_with_a_prototype_name'])} tables still store some columns under a prototype name; {n(I['stored_columns']['n_spec_columns_of_new_tables_not_stored'])} columns of a new table of the spec are not stored.", "",
              "## What this proves", ""]
        for item in D.ITEMS:
            o += [f"**{ITEM_TITLE[item]}**", ""] + [f"- {esc(x)}" for x in self.items[item]["prototype"]["proved"]] + [""]
        o += ["## What it cannot prove", "",
              f"- **Nothing about a game between two other teams.** All {n(T['games_held'])} held games have the focus programme on one side. Name-blindness ({of(T['totals']['repeatable']['names_and_team_ids_recoded_equal'], T['totals']['repeatable']['games'])} games equal with names replaced) and the mirror test are the evidence until such a game is pulled.",
              f"- **Nothing about a real correction.** All {n(V['scope']['trials_run'])} corrections are synthetic. What a source really changes between two pulls, and how often, is unknown.",
              f"- **Not that DuckDB reads the SQL the same way.** {esc(self.items['query_layer']['prototype']['engine'])}",
              "- **Nothing about frame or second tables.** None is built; the storage share of lineage and the lineage class `partition` are untested at that tier.",
              f"- **Not that the fold types every legal sequence.** {n(T['breaks']['by_class'].get('spec_fault', 0))} breaks are typing faults of ours with proposals written and not applied; the possession balance fails in {of(T['totals']['game_facts']['games_over_possession_cap'], T['totals']['game_facts']['games_checked'])} games until they are.",
              f"- **Not that a stat correction is written for every served value that moved.** {esc(V['scope']['note'])} Measured against the query layer on one correction per game, the stored rows miss served values that moved and hold rows for values that did not (ACC-DP-PV-9, failed).",
              f"- **Not that a score correction is served.** {n(V['gate']['trials_whose_corrected_version_fails_the_gate'])} of {n(V['gate']['trials'])} synthetic corrections give a version the game gate withdraws, because the game record is not corrected with the play-by-play (OQ-DP-PV-5).",
              f"- **Not that the gate caps reject bad games not yet seen.** They were set after seeing the {n(T['games_held'])} held games; the rejecting cases are made-up games in the tests (OQ-DP-TN-7).",
              "- **No timing claim.** Wall times come from one laptop shared with other runs.", ""]
        for item, aid, x in self.acc_rows():
            if x["status"] != "met":
                o.append(f"- {aid} ({x['status'].replace('_', ' ')}): {esc(x.get('failure_note') or x.get('reason'))}")
        o += ["", "## How to run it again", "",
              "```",
              "PY=~/MSU-Alpha-3-private/venv-test/bin/python",
              "OMP_NUM_THREADS=1 $PY tools/specgen/platform/dplib.py --check --final      # the lint of the pack and the change set",
              "OMP_NUM_THREADS=1 $PY tools/specgen/platform/fold_all.py --check           # item 1, about half a minute",
              "OMP_NUM_THREADS=1 $PY tools/specgen/platform/query_layer.py --check        # item 2, about two minutes",
              "OMP_NUM_THREADS=1 $PY tools/specgen/platform/lineage.py --check            # item 3, about ten minutes",
              "OMP_NUM_THREADS=1 $PY tools/specgen/platform/pbp_versions.py --check --workers 2   # item 4, about ten minutes",
              "OMP_NUM_THREADS=1 $PY tools/specgen/platform/gen_doc.py --check            # this file, the page and the inbox file",
              "OMP_NUM_THREADS=1 $PY -m pytest tests/platform -q -p no:cacheprovider",
              "```", "",
              "Each `--check` runs the prototype again on the private data and compares with the results file here, times left out. Without the private data the synthetic tests still run and the real-data tests are skipped."]
        return "\n".join(o) + "\n"

    # ---- the inbox file
    def build_inbox(self):
        ch = self.changes
        a = self.acc
        T, Q, L, V = (self.res[k] for k in ("team_neutral", "query_layer", "lineage", "pbp_versions"))
        reqs = self.req_rows()
        req = self.pack["requirement"]
        sharpened = [r["id"] for _, r in reqs if r["kind"] == "sharpens"]
        kinds = {}
        for _, r in reqs:
            kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
        o = ["# Requirements inbox 013 · Data platform: the four priority items as requirements", "",
             f"From: Mac session (msu-colab), {self.doc_date} (pack `config/data_platform.yaml` {self.pack['version']}, baseline 6 of 8). Aldemir's pick of 19 Oct from inbox 011: "
             "home / away storage for any D-I game, one SQL query layer by metric id, row lineage, play-by-play corrections pulled again and propagated. "
             f"To: requirements session. Status: proposal (add-only; nothing in the live doc was edited). Ids checked against {esc(req['checked_against'])}", "",
             "Generated by `tools/specgen/platform/gen_doc.py` from the pack; do not edit by hand. The page with decisions, schemas, algorithms and results: `docs/data/data_platform.md`.", "",
             "## What exists", "",
             f"- `config/data_platform.yaml`: {n(len(reqs))} requirement rows ({n(kinds.get('sharpens', 0))} sharpen a live row under its id, {n(kinds.get('splits', 0))} split one, {n(kinds.get('new', 0))} are new), "
             f"{n(sum(len(self.items[i]['decisions']) for i in D.ITEMS))} decisions, {n(sum(len(self.items[i]['algorithms']) for i in D.ITEMS))} numbered algorithms, {n(len(self.param_names()))} parameters, {n(sum(a.values()))} acceptance rows; "
             f"one id and version scheme ({n(len(self.pack['cross_item']['ids']))} ids), {n(len(self.pack['cross_item']['rules']))} cross-item rules, {n(len(self.pack['cross_item']['resolutions']))} contradictions between live rows resolved.",
             f"- `tools/specgen/platform/`: the lint (`dplib.py`) and four reference prototypes, run on the {n(T['games_held'])} held games ({n(T['totals']['inputs']['pbp_rows'])} play rows). Results: `results/platform_test/README.md`.",
             f"- `schema/platform_changes.yaml` (proposed, not applied): {n(ch['team_neutral']['counts']['flagged'])} flagged columns each with a disposition, {n(len(ch['new_tables']))} new tables, {n(len(ch['views']))} views, {n(len(ch['requirement_text_fixes']))} text fixes to live rows.",
             f"- Acceptance: {n(a['met'])} of {n(sum(a.values()))} rows met, {n(a['failed'])} failed and kept as failed, {n(a['not_yet_testable'])} not yet testable.", "",
             "Headline per item:", ""]
        for k, item in enumerate(D.ITEMS, 1):
            o.append(f"{k}. **{ITEM_TITLE[item]} ({ITEM_ROW[item]}).** {esc(self.items[item]['summary']['proved'])} Open: {esc(self.items[item]['summary']['open'])}")
        o += ["", "## Proposed changes to requirements", "",
              "One table per item, in the column order of the live doc (ID, Tier, Requirement, Product, Unit, Exceptions, Test, Inbox ID). "
              f"A row with a live id replaces the text of that row ({', '.join(sharpened)}: the four Priority rows and R-EN-11). An N- id is a placeholder numbered on from the highest live number of its family ("
              + ", ".join(f"{k} {v}" for k, v in req["live_max"].items()) + "), so it shares a number with no live row; the requirements session assigns the final id.", "",
              "Rows the live text has merged away are not rewritten under their old id. Their clause is sharpened inside the row it was merged into: "
              + "; ".join(f"{a} is now part of {b}" for a, b in req["merged_rows"].items()) + f". {esc(req['renumbered_in_0_1_1'])}", "",
              "Where a row of this file departs from the letter of a live row, the departure is declared in the row (its Exceptions or its Test) and in the text fixes below. "
              "Three matter most: the test of R-MD-35 is replaced, with each live clause carried by a named row; the Shall timing test of R-EN-18 stays a Shall with ten named queries; "
              "the official-box clauses and the 7-day bound of R-SY-20 are carried over unchanged and are not yet testable.", ""]
        for k, item in enumerate(D.ITEMS, 1):
            o += [f"### {k}. {ITEM_TITLE[item]}", "", self.requirement_table(item, inbox=True), ""]
        o += ["## Text fixes to other live rows", "", "Smaller edits to rows this baseline does not rewrite whole. Each comes from a decision or a measurement of the pack.", "",
              table(["Row", "Fix"], [[e["row"], esc(e["fix"])] for e in ch["requirement_text_fixes"]]), "",
              "## Contradictions between live rows, as resolved here", "",
              table(["Rows", "The clash", "Resolved"], [[", ".join(r["rows"]), esc(r["clash"]), esc(r["resolved"])] for r in self.pack["cross_item"]["resolutions"]]), "",
              "## Acceptance rows not met", "",
              table(["Acceptance row", "Status", "Serves", "What was found, or why it cannot run"],
                    [[aid, STATUS_WORD[x["status"]], ", ".join(r["id"] for _, r in reqs if aid in r["acceptance"]), esc(x.get("measured") or x.get("reason") or "")] for _, aid, x in self.acc_rows() if x["status"] != "met"]), "",
              "## Questions", "", "For Aldemir unless a line says otherwise. Each has a recommended answer.", ""]
        for i, (_, q) in enumerate(self.questions(), 1):
            o.append(f"{i}. **{q['id']}.** {esc(q['question'])} Recommended: {esc(q['recommended'])}")
        return "\n".join(o) + "\n"

    # ---- checks
    def checks(self, page, readme, inbox):
        errs = []
        add = errs.append
        for name, text in (("page", page), ("readme", readme), ("inbox", inbox)):
            if re.search(r"\{\{[A-Z_0-9]+\}\}", text):
                add(f"{name}: placeholder left")
            if re.search(r"(?<![\d.,])\d{9,}(?![\d,])", text):
                add(f"{name}: a digit string of 9 or more (a source id?)")
            if re.search(r"(?<![A-Za-z0-9_`./\-])/(Users|home)/", text):
                add(f"{name}: an absolute path of a user")
            if re.search(r"\b\d+(\.\d+)?\s?(ft|feet|foot)\b", text):
                add(f"{name}: a length in feet")
        if len(page.encode()) > MAX_PAGE_BYTES:
            add(f"page: {len(page.encode())} bytes, more than {MAX_PAGE_BYTES}: its end would not be rendered")
        # the page carries everything
        for item, r in self.req_rows():
            if f"| {r['id']} | {r['tier']} |" not in page:
                add(f"page: requirement row {r['id']} missing")
            if f"| {r['id']} | {r['tier']} |" not in inbox:
                add(f"inbox: requirement row {r['id']} missing")
        for item, aid, x in self.acc_rows():
            if f"| {aid} |" not in page:
                add(f"page: acceptance row {aid} missing")
            if x["status"] != "met" and (f"| {aid} |" not in readme or f"| {aid} |" not in inbox):
                add(f"readme or inbox: acceptance row {aid} is not met and is not shown")
        for name in self.param_names():
            if f"| `{name}` |" not in page:
                add(f"page: param {name} missing")
        for item in D.ITEMS:
            it = self.items[item]
            for t in list(it["schemas"]["tables"]) + list(it["schemas"]["views"]):
                if f"| `{t}` |" not in page:
                    add(f"page: table or view {t} of {item} missing")
            for d in it["decisions"]:
                if f"| {d['id']} |" not in page:
                    add(f"page: decision {d['id']} missing")
            for aid in it["algorithms"]:
                if f"<b>{aid}. " not in page:
                    add(f"page: algorithm {aid} missing")
            for r in self.item_proposals(item):
                if f"| {r['id']} |" not in page:
                    add(f"page: proposal {r['id']} missing")
            if ITEM_TITLE[item] not in readme or Path(it["prototype"]["results_file"]).name not in readme:
                add(f"readme: item {item} or its results file missing")
        for t in list(self.changes["new_tables"]) + list(self.changes["views"]):
            if f"`{t}`" not in page:
                add(f"page: {t} of the change set missing")
        for bc in self.items["team_neutral"]["break_classes"]:
            if f"| {esc(bc['kind'])} |" not in page:
                add(f"page: break kind missing: {bc['kind'][:40]}")
        ci = self.pack["cross_item"]
        for k in ci["ids"]:
            if f"| `{k}` |" not in page:
                add(f"page: id {k} missing")
        for r in ci["rules"] + ci["resolutions"]:
            if f"| {r['id']} |" not in page:
                add(f"page: {r['id']} missing")
        for st in self.items["lineage"]["stage_graph"]["stages"]:
            if f"| `{st['id']}` |" not in page:
                add(f"page: stage {st['id']} missing")
        for _, q in self.questions():
            if f"| {q['id']} |" not in page:
                add(f"page: open question {q['id']} missing")
            if f"**{q['id']}.**" not in inbox:
                add(f"inbox: open question {q['id']} missing")
        for block in ("state_machine_proposals", "harness_proposals", "follow_ups"):
            for e in self.changes[block]:
                if f"| {e['id']} |" not in page:
                    add(f"page: {e['id']} of the change set missing")
        for e in self.changes["requirement_text_fixes"]:
            if esc(e["fix"]) not in page or esc(e["fix"]) not in inbox:
                add(f"page or inbox: text fix of {e['row']} missing")
        for name in RESULT_NAMES:
            if f"{name}.json" not in readme:
                add(f"readme: {name}.json is not named")
        # counts said in prose equal the pack
        a = self.acc
        if f"{n(a['met'])} met, {n(a['failed'])} failed" not in readme:
            add("readme: acceptance counts missing")
        # links
        anchors = {slug(h) for h in re.findall(r"^#+ (.*)$", page, re.M)}
        for target, anchor in re.findall(r"\]\(([A-Za-z0-9_./\-]*)#([a-z0-9\-_]+)\)", page):
            if not target and anchor not in anchors:
                add(f"page: link to #{anchor} has no heading")
        for text, base in ((page, PAGE.parent), (readme, README.parent), (inbox, INBOX.parent)):
            for target in re.findall(r"\]\(([A-Za-z0-9_./\-]+\.(?:md|yaml|json|py|svg))(?:#[a-z0-9\-_]*)?\)", text):
                if not (base / target).resolve().exists() and (base / target).resolve() not in (PAGE.resolve(), README.resolve(), INBOX.resolve()):
                    add(f"link to {target} from {base.name}/ does not exist")
        # no table row with a wrong number of cells (an unescaped pipe)
        for name, text in (("page", page), ("readme", readme), ("inbox", inbox)):
            width = None
            in_code = False
            for line in text.split("\n"):
                if line.startswith("```"):
                    in_code = not in_code
                if in_code or not line.startswith("|"):
                    width = None
                    continue
                cells = len(re.findall(r"(?<!\\)\|", line)) - 1
                if width is None:
                    width = cells
                elif cells != width:
                    add(f"{name}: a table row has {cells} cells, its header {width}: {line[:60]}")
        return sorted(set(errs))


def outputs(doc):
    return {PAGE: doc.build_page(), README: doc.build_readme(), INBOX: doc.build_inbox()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="regenerate in memory and fail if a file on disk differs")
    a = ap.parse_args(argv)
    doc = Doc()
    problems = D.validate(doc.pack, doc.changes, final=True)
    if problems:
        print("\n".join(f"FAIL {p}" for p in problems[:20]))
        print("the pack does not pass its lint; nothing is written")
        return 1
    out = outputs(doc)
    errs = doc.checks(out[PAGE], out[README], out[INBOX])
    if errs:
        print("\n".join(errs))
        return 1
    if a.check:
        stale = [str(p.relative_to(ROOT)) for p, text in out.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print(f"out of date: {', '.join(stale)}: run python tools/specgen/platform/gen_doc.py")
            return 1
        print(f"{len(out)} generated texts equal a fresh build")
        return 0
    for p, text in out.items():
        p.write_text(text, encoding="utf-8")
        print(f"wrote {p.relative_to(ROOT)} ({len(text.splitlines())} lines, {len(text.encode()) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
