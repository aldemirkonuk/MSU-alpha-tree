"""Generate docs/freeze_exit_checklist.md (baseline 8 of 8): the freeze-exit checklist with its live status.

The page is built from config/freeze_exit.yaml (the items) and results/freeze_exit/status.json (the last run of
check.py: the status of every auto item, its finding, and a snapshot of the seven other packs), with the fixed
prose of doc_template.md. Do not edit the page by hand.

    python tools/specgen/freeze_exit/check.py --write --json    first: the run the page prints
    python tools/specgen/freeze_exit/gen_doc.py                 write the page
    python tools/specgen/freeze_exit/gen_doc.py --check         exit 1 when the page on disk differs

Nothing about another pack is typed here or in the template: versions, open questions and verdicts come from
the snapshot the checker took of each pack when it ran. Before writing, the script checks that every item id,
wait, step and change set is on the page, that every open blocking item of the owner is in his list, that no
{{PLACEHOLDER}} is left and that the page holds no local path and no key of a private recording.

This folder is never put on sys.path (its check.py shares a file name with the named-spot checker), so the
helper is loaded by file path, as check.py does.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_felib():
    name = "freeze_exit_felib"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, HERE / "felib.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


felib = _load_felib()
ROOT = felib.ROOT
PAGE = "docs/freeze_exit_checklist.md"
STATUS_JSON = "results/freeze_exit/status.json"
TEMPLATE = HERE / "doc_template.md"

OWNER_NAME = {"aldemir": "Aldemir", "session": "sessions", "requirements_session": "requirements session",
              "msu_staff": "MSU staff"}
OWNER_ORDER = ["aldemir", "session", "requirements_session", "msu_staff"]
GROUPS = ["Decisions", "Sign-offs", "Things only you can provide or obtain"]
BUCKET_NAME = {"after_week_1": "After week 1", "any_day_aldemir": "Any day", "every_run": "Every run"}
LONG_MIN = 15                      # an ask above this many minutes is named apart in the totals
LOCAL_PATH_RE = re.compile(r"/Users/|/home/[a-z]|/private/tmp|/var/folders")


# ------------------------------------------------------------------------------------------------------------ loading
def load(root=ROOT):
    root = Path(root)
    pack = felib.load_yaml(root / felib.PACK)
    path = root / STATUS_JSON
    run = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    return {"pack": pack, "run": run, "items": felib.items(pack), "template": TEMPLATE.read_text(encoding="utf-8")}


def consistency(d):
    """The run on disk is the run of this pack. Without that the page would print statuses nobody measured."""
    run, errs = d["run"], []
    if run is None:
        return [f"{STATUS_JSON} does not exist: run python tools/specgen/freeze_exit/check.py --write --json"]
    ids = {iid for iid, _, _ in d["items"]}
    if set(run.get("items") or {}) != ids or str(run.get("version")) != str(d["pack"].get("version")):
        return ["the last checker run and the pack do not hold the same items: run check.py --write --json"]
    for iid, _, it in d["items"]:
        if it["check"]["type"] == "auto" and it["status"] != run["items"][iid]["status"]:
            errs.append(f"{iid}: the pack says {it['status']}, the last run says {run['items'][iid]['status']}: "
                        "run check.py --write --json")
    return errs


# ------------------------------------------------------------------------------------------------------------ helpers
def esc(s):
    """One table cell or list line: no line break, no cell break, nothing markdown would read as a tag or as emphasis."""
    return (str(s).replace("\n", " ").replace("|", "\\|").replace("<", "&lt;").replace("*", "\\*").strip())


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        assert len(r) == len(header), (header, r)
        out.append("| " + " | ".join(esc(x) for x in r) + " |")
    return "\n".join(out)


def is_open(it):
    return it["status"] not in ("done", "not_applicable")


def is_his(it):
    """An item that costs Aldemir time: he owns it, or it carries a line for him (ask)."""
    return it["owner"] == "aldemir" or bool(it.get("ask"))


def minutes(it):
    """Minutes of the owner named in the effort text ('3 min', '1 h to read', '2 min to answer; 10 min to send')."""
    found = re.findall(r"(\d+)\s*(min|h)\b", str(it.get("effort") or ""))
    return sum(int(n) * (60 if unit == "h" else 1) for n, unit in found) if found else None


def dur(m):
    if m is None:
        return "not timed"
    if m < 60:
        return f"{m} min"
    return f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "")


def status_text(d, iid, it):
    word = it["status"].replace("_", " ")
    if it["check"]["type"] != "auto":
        return word
    result = d["run"]["items"][iid]["result"]
    return f"{word} ({ {'pass': 'pass', 'fail': 'fail', 'not_checkable': 'not checkable here'}[result] })"


def finding(d, iid, it):
    """What stands behind the status: the finding of the last run (auto) or the named evidence (manual)."""
    if it["check"]["type"] == "auto":
        return d["run"]["items"][iid].get("detail") or ""
    return it["evidence"]


def last_run(d, iid, it):
    """For the short tables: the finding of the machine, or the plain fact that a person reads this item."""
    if it["check"]["type"] == "auto":
        return d["run"]["items"][iid].get("detail") or ""
    return f"read by a person, not by the machine ({it['status'].replace('_', ' ')})"


def group_of(letter, it):
    """Decisions first (section B, or kind decision), then sign-offs, then what only he can provide or obtain."""
    if letter == "B" or it["kind"] == "decision":
        return 0
    return 1 if it["kind"] == "sign_off" else 2


def buckets(d):
    """item id -> (order, label) of its place in the first-week plan."""
    out = {}
    for n, (key, ids) in enumerate((k, v) for k, v in d["pack"]["first_week"].items() if k != "note"):
        label = BUCKET_NAME.get(key) or key.replace("_", " ").capitalize()
        for i in ids:
            out[i] = (n, label)
    return out


def closes_too(d):
    """item id -> ids of the items that its answer also closes (asked_in)."""
    out = {}
    for iid, _, it in d["items"]:
        if it.get("asked_in"):
            out.setdefault(it["asked_in"], []).append(iid)
    return out


def his_blocking(d):
    return [(iid, it) for iid, _, it in d["items"] if is_his(it) and it["blocking"] and is_open(it) and not it.get("asked_in")]


def his_other(d):
    rows = [(iid, it) for iid, _, it in d["items"] if is_his(it) and not it["blocking"] and is_open(it) and not it.get("asked_in")]
    b = buckets(d)
    return sorted(rows, key=lambda r: (b.get(r[0], (99, ""))[0], r[0]))


def blocking_open(d):
    return [(iid, it) for iid, _, it in d["items"] if it["blocking"] and is_open(it)]


def step_of(d):
    out = {}
    for s in d["pack"]["exit_sequence"]["steps"]:
        for i in s["items"]:
            out.setdefault(i, s["step"])
    return out


def total_line(rows):
    timed = [(iid, minutes(it)) for iid, it in rows if minutes(it) is not None]
    untimed = [iid for iid, it in rows if minutes(it) is None]
    total = sum(m for _, m in timed)
    long = [(iid, m) for iid, m in timed if m > LONG_MIN]
    text = f"{dur(total)} for {len(timed)} item{'s' if len(timed) != 1 else ''}"
    if long and len(long) < len(timed):
        text += (f"; {dur(total - sum(m for _, m in long))} without the long ones ("
                 + ", ".join(f"{iid} {dur(m)}" for iid, m in long) + ")")
    if untimed:
        text += f". Not timed: {', '.join(untimed)}"
    return text + "."


# ------------------------------------------------------------------------------------------------------------ verdict
def verdict(d):
    rows = blocking_open(d)
    by_owner = {}
    for _, it in rows:
        by_owner[it["owner"]] = by_owner.get(it["owner"], 0) + 1
    mine = his_blocking(d)
    failed = d["run"]["summary"]["blocking_auto_failed"]
    lines = []
    if rows:
        parts = ", ".join(f"{by_owner[o]} for {'the ' if o != 'aldemir' else ''}{OWNER_NAME[o]}" for o in OWNER_ORDER if o in by_owner)
        lines.append(f"1. **{len(rows)} blocking items are open**: {parts}.")
    else:
        lines.append("1. **No blocking item is open.**")
    if failed:
        lines.append(f"2. {len(failed)} of them are checked by the machine and fail on the last run, so the checker exits 1. "
                     f"The other {len(rows) - len(failed)} are read by a person or cannot be checked on this machine.")
    else:
        lines.append("2. No blocking item that the machine checks fails on the last run; the checker exits 0.")
    steps = d["pack"]["exit_sequence"]["steps"]
    theirs = {iid for iid, it in rows if not is_his(it)}
    nxt = next((s for s in steps if any(i in theirs for i in s["items"])), None)
    session_part = (f"step {nxt['step']} of the exit sequence: {nxt['what'][0].lower() + nxt['what'][1:]}" if nxt else None)
    if mine:
        t = sum(minutes(it) or 0 for _, it in mine)
        a = (f"3. **Next action, yours:** answer the {len(mine)} question{'s' if len(mine) != 1 else ''} of section 1 "
             f"({dur(t)}).")
        if session_part:
            a += f" The sessions do not wait for you: their next step is {session_part}"
        lines.append(a)
    elif session_part:
        lines.append(f"3. **Next action:** nothing blocks on you. The sessions' next step is {session_part}")
    else:
        lines.append("3. **Next action:** none. Every blocking item is done.")
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------------ Aldemir's list
def ask_of(it):
    return it.get("ask") or it["statement"]


def his_list(d):
    mine = his_blocking(d)
    if not mine:
        return "Nothing blocks on you today."
    also = closes_too(d)
    out = []
    for n, title in enumerate(GROUPS):
        rows = [(iid, it) for iid, it in mine if group_of(iid[3], it) == n]
        if not rows:
            continue
        out.append(f"**{title}**\n")
        for iid, it in rows:
            out.append(f"- [ ] **{iid}** ({dur(minutes(it))}). {esc(ask_of(it))}")
            if it.get("recommended"):
                out.append(f"  - Recommended: {esc(it['recommended'])}")
            out.append(f"  - Why: {esc(it['why'])}")
            out.append(f"  - Until you answer, this is held: {esc(it['blocks'])}.")
            if also.get(iid):
                out.append(f"  - Your answer also closes {', '.join(also[iid])}.")
        out.append("")
    out.append(f"Total: {total_line(mine)}")
    return "\n".join(out)


def his_other_table(d):
    rows = his_other(d)
    if not rows:
        return "Nothing else is open for you."
    also = closes_too(d)
    body = []
    for iid, it in rows:
        ask = ask_of(it) + (f" (Your answer also closes {', '.join(also[iid])}.)" if also.get(iid) else "")
        owner = "" if it["owner"] == "aldemir" else f" (item of the {OWNER_NAME[it['owner']]})"
        if it["check"]["type"] == "auto":
            ask += f" (Last run: {last_run(d, iid, it)}.)"
        body.append(["[ ]", iid + owner, ask, it.get("recommended") or "", dur(minutes(it)), it["when"]])
    return table(["", "Item", "Question or action", "Recommended", "Your time", "By when"], body) + f"\n\nTotal: {total_line(rows)}"


# ------------------------------------------------------------------------------------------------- what the sessions do
def on_your_answer(d):
    by_id = {iid: it for iid, _, it in d["items"]}
    rows = [(iid, it) for iid, it in his_blocking(d) + his_other(d) if it["blocking"] or it.get("unblocks")]
    if not rows:
        return "No answer of yours opens the way for another item."
    body = []
    for iid, it in rows:
        opens = "; ".join(f"{u} ({by_id[u]['statement'].rstrip('.')})" for u in it.get("unblocks") or []) or "nothing else"
        body.append([iid, it["check"]["how"], opens])
    return table(["Your item", "How your answer is recorded", "What the sessions can then close"], body)


def without_you(d):
    steps = step_of(d)
    rows = sorted(((iid, it) for iid, it in blocking_open(d) if not is_his(it)), key=lambda r: (steps.get(r[0], 99), r[0]))
    if not rows:
        return "No blocking item of a session is open."
    body = [[steps.get(iid, ""), iid, OWNER_NAME[it["owner"]], it["statement"], it["blocks"], last_run(d, iid, it)] for iid, it in rows]
    return table(["Step", "Item", "Owner", "Must become true", "Holds up", "Finding of the last run"], body)


# --------------------------------------------------------------------------------------------------------------- waits
def waits(d):
    body = [[w["id"], w["what"], w["settles"], w["needed_by"], OWNER_NAME[w["owner"]]] for w in d["pack"]["waits"]]
    out = table(["Wait", "What", "Settled by", "First needed by", "Who"], body)
    staff = [iid for iid, _, it in d["items"] if it["owner"] == "msu_staff" and is_open(it)]
    if staff:
        out += f"\n\nOpen items owned by MSU staff: {', '.join(staff)}. None is blocking."
    return out


# --------------------------------------------------------------------------------------------------------- how to read
def principles(d):
    return "\n".join(f"- **{k}.** {esc(v)}" for k, v in d["pack"]["principles"].items())


def how_to_read(d):
    h = d["pack"]["how_to_read"]
    names = {"item_keys": "Keys of an item", "owner": "Owner", "blocking": "Blocking", "status": "Status",
             "effort": "Effort", "day_0": "Day 0"}
    return "\n".join(f"- **{names.get(k, k)}.** {esc(v)}" for k, v in h.items())


def counts(d):
    s = d["run"]["summary"]
    by = s["by_status"]
    return (f"{s['items']} items: {s['auto']} checked by the machine, {s['manual']} by a person. "
            + ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(by.items(), key=lambda kv: -kv[1])) + ".")


# --------------------------------------------------------------------------------------------------------------- packs
def packs_table(d):
    body = []
    for name, p in sorted(d["run"]["packs"].items(), key=lambda kv: kv[1].get("baseline") or 0):
        q = p.get("open_questions") or {}
        version = p.get("version") or ("per family" if p.get("family_versions") else "none")
        body.append([p.get("baseline"), name.replace("_", " "), version, p.get("date") or "",
                     (p.get("status_line") or "").split(". ")[0][:110],
                     q.get("open_with_recommended", 0), q.get("open_other", 0), q.get("free_text", 0), q.get("closed", 0)])
    return table(["Baseline", "Pack", "Version", "Date", "Status line of the pack (start)", "Open, with a recommended answer",
                  "Open, other", "Free text", "Closed"], body)


# ------------------------------------------------------------------------------------------------------------ sections
def section_table(d, letter):
    body = []
    for iid, sec, it in d["items"]:
        if sec != letter:
            continue
        blocking = f"yes: {it['blocks']}" if it["blocking"] else f"no: {it['when']}"
        body.append([iid, it["statement"], OWNER_NAME[it["owner"]], blocking,
                     f"{it['check']['type']}: {it['check']['how']}", status_text(d, iid, it), finding(d, iid, it)])
    return table(["Item", "Statement", "Owner", "Blocking", "Check", "Status", "Evidence or finding"], body)


def change_sets(d):
    body = [[c["order"], f"`{c['file']}`", (c.get("pack") or "none").replace("_", " "), c["note"]] for c in d["pack"]["change_sets"]]
    return "The order in which the change sets are applied:\n\n" + table(["Order", "Change set", "Pack", "Note"], body)


def harnesses(d):
    h = d["pack"]["harnesses"]
    classes = table(["Class", "Meaning"], [[k, v] for k, v in h["classes"].items()])
    rows = []
    for folder, spec in h["folders"].items():
        files = "; ".join(f"{n}: {f['class']}" for n, f in (spec.get("files") or {}).items())
        rows.append([f"`{folder}`", spec["class"], spec.get("note") or "", files])
    return (f"The rule: {esc(h['rule'])}\n\n{classes}\n\nThe proposal per folder:\n\n"
            + table(["Folder", "Class", "Note", "Files with a class of their own"], rows))


EXTRA = {"D": change_sets, "G": harnesses}


def sections(d):
    out = []
    by = d["run"]["summary"]["by_section"]
    for letter, sec in d["pack"]["sections"].items():
        c = by[letter]
        out.append(f"### {letter}. {sec['title']}\n")
        out.append(f"{esc(sec['intent'])}\n")
        out.append(f"{c['items']} items, {c['done']} done, {c['blocking_open']} blocking and open.\n")
        out.append(section_table(d, letter) + "\n")
        if letter in EXTRA:
            out.append(EXTRA[letter](d) + "\n")
    return "\n".join(out).rstrip("\n")


# ------------------------------------------------------------------------------------- exit sequence, first week, risks
def exit_sequence(d):
    by_id = {iid: it for iid, _, it in d["items"]}
    body = []
    for s in d["pack"]["exit_sequence"]["steps"]:
        left = [i for i in s["items"] if is_open(by_id[i])]
        state = "done" if not left else f"open: {', '.join(left)}"
        body.append([s["step"], OWNER_NAME[s["who"]], s["what"], f"{len(s['items']) - len(left)} of {len(s['items'])} done", state])
    return esc(d["pack"]["exit_sequence"]["note"]) + "\n\n" + table(["Step", "Who", "What", "Items", "State"], body)


def first_week(d):
    by_id = {iid: it for iid, _, it in d["items"]}
    fw = d["pack"]["first_week"]
    body = []
    for key, ids in fw.items():
        if key == "note":
            continue
        label = BUCKET_NAME.get(key) or key.replace("_", " ").capitalize()
        if key == "any_day_aldemir":
            label = "Any day (Aldemir)"
        body.append([label, ", ".join(i for i in ids if is_open(by_id[i])) or "none", ", ".join(i for i in ids if not is_open(by_id[i])) or "none"])
    planned = {i for k, v in fw.items() if k != "note" for i in v}
    rest = [iid for iid, _, it in d["items"] if iid not in planned and is_open(it)]
    out = esc(fw["note"]) + "\n\n" + table(["When", "Open", "Done"], body)
    if rest:
        out += f"\n\nOpen and on no day: {', '.join(rest)}."
    return out


def risks(d):
    body = [[iid, it["statement"], it["acceptable_because"], it["reopens_when"], status_text(d, iid, it)]
            for iid, sec, it in d["items"] if sec == "J"]
    return table(["Item", "Risk", "Why it is acceptable", "What reopens it", "Status"], body)


def cut(d):
    return table(["Left out", "Why"], [[c["what"], c["why"]] for c in d["pack"]["cut"]])


def journal(d):
    return "\n\n".join(f"**{j['date']}, version {j['version']}, {j['by']}.** {esc(j['entry'])}" for j in d["pack"]["journal"])


def commands(d):
    return "\n".join(f"- {k.replace('_', ' ')}: `{v.split(' (')[0]}`" + (f" ({v.split(' (', 1)[1]}" if " (" in v else "")
                     for k, v in d["pack"]["commands"].items())


# --------------------------------------------------------------------------------------------------------------- build
def build(d):
    """Returns (text, errors)."""
    errs = consistency(d)
    if errs:
        return "", errs
    pack, run = d["pack"], d["run"]
    fill = {
        "DATE": pack["date"], "VERSION": pack["version"], "STATUS": pack["status"], "BASELINE": pack["baseline"],
        "RUN": run["run"], "HEAD": run["head"],
        "PRIVATE": "present" if run.get("private_store_present") else "absent (items that need it stay open)",
        "STATE": esc(pack["state_at_writing"]), "SCOPE": esc(pack["scope"]), "COUNTS": counts(d),
        "VERDICT": verdict(d), "HIS_LIST": his_list(d), "HIS_OTHER": his_other_table(d),
        "ON_YOUR_ANSWER": on_your_answer(d), "WITHOUT_YOU": without_you(d), "WAITS": waits(d),
        "PRINCIPLES": principles(d), "HOW_TO_READ": how_to_read(d), "PACKS": packs_table(d), "SECTIONS": sections(d),
        "EXIT_SEQUENCE": exit_sequence(d), "FIRST_WEEK": first_week(d), "RISKS": risks(d), "CUT": cut(d),
        "JOURNAL": journal(d), "COMMANDS": commands(d),
    }
    text = d["template"]
    for key, value in fill.items():
        token = "{{" + key + "}}"
        if token not in text:
            errs.append(f"the template has no {token}")
        text = text.replace(token, str(value))
    text = text.rstrip("\n") + "\n"
    return text, errs + post_check(d, text)


def post_check(d, text):
    errs = [f"placeholder left on the page: {m}" for m in sorted(set(re.findall(r"\{\{[A-Z_]+\}\}", text)))]
    for iid, _, _ in d["items"]:
        if f"| {iid} |" not in text:
            errs.append(f"{iid} has no row on the page")
    part = text.split("\n## 1. ", 1)[-1].split("\n## 2. ", 1)[0]
    for iid, _ in his_blocking(d):
        if f"**{iid}**" not in part:
            errs.append(f"{iid} blocks, is his and is not in section 1")
    part = text.split("\n## 2. ", 1)[-1].split("\n## 3. ", 1)[0]
    for iid, _ in his_other(d):
        if iid not in part:
            errs.append(f"{iid} costs him time and is not in section 2")
    for w in d["pack"]["waits"]:
        if f"| {w['id']} |" not in text:
            errs.append(f"wait {w['id']} is not on the page")
    for c in d["pack"]["change_sets"]:
        if c["file"] not in text:
            errs.append(f"change set {c['file']} is not on the page")
    for j in d["pack"]["journal"]:
        if f"**{j['date']}, version {j['version']}" not in text:
            errs.append(f"journal entry of {j['date']} is not on the page")
    if LOCAL_PATH_RE.search(text):
        errs.append("the page holds a path of a local machine")
    for shape in d["pack"].get("private_shapes") or []:
        if re.search(shape, text):
            errs.append("the page holds a string shaped like the key of a private recording")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="compare the page on disk with what would be written")
    a = ap.parse_args(argv)
    text, errs = build(load())
    if errs:
        print("\n".join(errs))
        return 1
    out = ROOT / PAGE
    if a.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{PAGE} is out of date: run python tools/specgen/freeze_exit/check.py --write --json, then "
                  "python tools/specgen/freeze_exit/gen_doc.py")
            return 1
        print(f"{PAGE} is up to date")
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {PAGE} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
