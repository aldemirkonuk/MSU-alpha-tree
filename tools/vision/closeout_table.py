#!/usr/bin/env python3
"""A DESCRIPTIVE table of one training game's field-goal attempts by SUGGESTED defence class (decision record 05).

  PYTHONPATH=src python tools/vision/closeout_table.py --game G30 --manifest MANIFEST.json --suggestions SUGGESTIONS.json \
      [--register REGISTER.json] [--out results/vision/closeout_suggestions_G30.json]

What goes in (both private, both stay private):
  MANIFEST     the possessions of one game with their play-by-play rows and the field-goal attempts of each possession
               (clock, play-by-play text, clip time), and which team attacks and which defends;
  SUGGESTIONS  an agent's reading of still frames: per attempt one of closeout / contest / uncontested / not_seen, the
               suggested closeouts of each possession (with or without a shot), and a blind second pass on a sample.

What comes out: counts and make rates with Wilson 95% intervals by suggested defence class, by shot value, by defending
side (home side / visiting side) and by class within shot value, plus how often the blind second pass agrees with the first.
Made or missed and two or three points come from the play-by-play TEXT of each attempt, never from the pictures.

What this is NOT. The classes are AI SUGGESTIONS; the owner has confirmed none. Nothing here is a label, an accuracy or a
finding about defence. The file exists so the owner can see the shape of the table his confirmed labels will fill. The
notice says so in the file's first line and the reading repeats it.

Rules enforced here and tested:
  - Training games only. The game code must be in events.TRAINING_GAMES before any file is opened; the manifest's own
    recording name must then resolve, through the private register, to that same training game (labels.require_training).
    Anything else is refused (LabelRefused) and nothing is written.
  - The join is strict: the two files must name the same two teams in their game line, hold the same possessions, the same
    number of attempts in each and the same clock on each attempt, and agree on the attacking team; and the text of every
    attempt must be a play-by-play row of the attacking team at that clock in the same possession. Any mismatch is a
    JoinError; no attempt is guessed or dropped.
  - Free throws are not field-goal attempts: an and-one free throw is ignored. An attempt text that is not recognised is an
    error, not a silent two-pointer.
  - Aggregates only in the output: no row per attempt, no clip time, no jersey number, no player or team name, no path.
    Every word in the output comes from this file's own fixed wording: a defence class outside the four known ones is
    refused in both passes, so no free text of the inputs can become a key. The text is then also checked against every
    name in the inputs before it is written.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from msu_alpha.vision import events, labels
from msu_alpha.vision.events import LabelRefused

SCHEMA = "msu_vision_closeout_suggestion_table_v1"
CLASSES = ("closeout", "contest", "uncontested")   # the three suggested defence classes that enter the class table
NOT_SEEN = "not_seen"                              # the agent could not see the attempt: counted, in no class row
SIDES = ("home side", "visiting side")
SHOT_KINDS = (("tip", "tip"), ("dunk", "dunk"), ("layup", "layup"), ("hook", "hook"), ("jumper", "jumper"))  # (word in the text, kind)
NOTICE = ("UNCONFIRMED AI SUGGESTIONS on ONE game: the defence classes below were suggested by an agent from still frames and "
          "the owner has confirmed none of them. The intervals are wide. No claim about defence quality follows from this "
          "table; it only shows what the table will look like once the owner confirms labels.")
_RESULT = re.compile(r"\b(made|missed)\s+([^.]*)")
_GAME = re.compile(r"^(?:\d{4}-\d{2}-\d{2}\s+)?(?P<away>.+?)\s+at\s+(?P<home>.+?)(?:,\s*\d{4}-\d{2}-\d{2})?$")


class JoinError(ValueError):
    """The manifest and the suggestion file do not describe the same attempts; nothing is joined."""


# ------------------------------------------------------------------------------------------------ play-by-play text
def parse_shot_text(text: object) -> dict | None:
    """{"made": bool, "points": 2 or 3, "kind": tip | dunk | layup | hook | jumper} for the play-by-play text of a field-goal
    attempt; None for every other row (free throw, rebound, foul, turnover, steal, block, anything without made / missed).
    "Three Point" in the text makes it a three; every other field goal is a two. A made / missed text of an unknown kind is a
    ValueError (the message holds only the words after made / missed, never the player)."""
    if not isinstance(text, str):
        return None
    m = _RESULT.search(text)
    if not m:
        return None
    what = m.group(2).strip().lower()
    if "free throw" in what:
        return None
    kind = next((k for word, k in SHOT_KINDS if word in what), None)
    if kind is None:
        raise ValueError(f"unrecognised shot description after '{m.group(1)}': {what!r}")
    return {"made": m.group(1) == "made", "points": 3 if "three point" in what else 2, "kind": kind}


def attempts_in_play_by_play(rows: object, offense: str) -> list[dict]:
    """The field-goal attempts of `offense` among a possession's play-by-play rows ([clock, team, text]), in order, each as
    parse_shot_text returns it plus its clock. Free throws (an and-one included) and the other team's rows are left out."""
    out = []
    for r in rows if isinstance(rows, (list, tuple)) else []:
        if not (isinstance(r, (list, tuple)) and len(r) == 3) or r[1] != offense:
            continue
        s = parse_shot_text(r[2])
        if s is not None:
            out.append({"clock": r[0], **s})
    return out


# ------------------------------------------------------------------------------------------------------- the guard
def recording_key(manifest: dict) -> str:
    """The one recording name every possession id of the manifest starts with ("<recording>#<number>"). JoinError when a
    possession has no such id or the manifest mixes recordings."""
    keys = set()
    for p in manifest.get("possessions") or []:
        pid = p.get("id") if isinstance(p, dict) else None
        if not isinstance(pid, str) or "#" not in pid:
            raise JoinError("a manifest possession has no '<recording>#<number>' id")
        keys.add(pid.rsplit("#", 1)[0])
    if len(keys) != 1:
        raise JoinError(f"the manifest names {len(keys)} recordings; exactly one is needed")
    return keys.pop()


def require_training_manifest(game: object, manifest: dict, reg: labels.Register) -> str:
    """The game code when it is a training game AND the manifest's recording is that same training game in the register;
    LabelRefused otherwise (a holdout or gold game, an unknown recording, a manifest of another game than the one asked for)."""
    code = events.require_training(game)
    found = labels.require_training(reg, key=recording_key(manifest))
    if found != code:
        raise LabelRefused(f"the manifest is of training game {found}, not of {code}, the game asked for; nothing is built")
    return code


def _teams(line: object) -> tuple[str, str] | None:
    """(visitor, home) from a game line "[date] <visitor> at <home>[, date]"; None when the line does not read so."""
    m = _GAME.match(line.strip()) if isinstance(line, str) else None
    return (m.group("away").strip(), m.group("home").strip()) if m and m.group("away").strip() != m.group("home").strip() else None


def sides(manifest: dict) -> dict[str, str]:
    """{team name: "home side" | "visiting side"} from the manifest's game line "[date] <visitor> at <home>". JoinError when
    the line has no " at " (a neutral floor has no home side) or a possession names a team that is neither."""
    teams = _teams(manifest.get("game"))
    if teams is None:
        raise JoinError("the manifest's game line is not '<visitor> at <home>'; home and visiting side cannot be told")
    out = {teams[1]: SIDES[0], teams[0]: SIDES[1]}
    for p in manifest.get("possessions") or []:
        if not isinstance(p, dict) or p.get("offense") not in out or p.get("defense") not in out or p.get("offense") == p.get("defense"):
            raise JoinError(f"possession {p.get('n')!r}: offence and defence are not the two teams of the game line")
    return out


# -------------------------------------------------------------------------------------------------------- the join
def _by_n(possessions: object, what: str) -> dict:
    out = {}
    for p in possessions if isinstance(possessions, list) else []:
        n = p.get("n") if isinstance(p, dict) else None
        if not isinstance(n, int) or isinstance(n, bool) or n in out:
            raise JoinError(f"{what}: a possession without a number, or a number used twice")
        out[n] = p
    return out


def _known_class(d: object, where: str) -> str:
    """The defence class when it is one of the four known ones; JoinError otherwise. The message never repeats the value:
    a free text in that field must reach neither the output nor the screen."""
    if not isinstance(d, str) or (d not in CLASSES and d != NOT_SEEN):
        raise JoinError(f"{where}: a defence class that is not one of {', '.join(CLASSES + (NOT_SEEN,))}")
    return d


def _match_shots(n: int, m_shots: object, s_shots: object, what: str) -> list[tuple[dict, dict]]:
    """Pairs (manifest attempt, suggested attempt) of one possession, by order, with the clock as the check."""
    m_shots, s_shots = m_shots or [], s_shots or []
    if len(m_shots) != len(s_shots):
        raise JoinError(f"possession {n}: {len(m_shots)} attempts in the manifest, {len(s_shots)} in the {what}")
    for a, b in zip(m_shots, s_shots):
        if a.get("clock") != b.get("clock"):
            raise JoinError(f"possession {n}: attempt clocks differ between the manifest and the {what}")
    return list(zip(m_shots, s_shots))


def join(manifest: dict, suggestions: dict) -> list[dict]:
    """One row per field-goal attempt: {"n", "i", "defence", "made", "points", "kind", "defending_side"}. The defence class
    is the suggestion's; made / missed, the points and the kind are parsed from the manifest's play-by-play text of that
    attempt; the defending side is the manifest's defence read as home or visiting side. JoinError on any mismatch (other
    possessions, another number of attempts, another clock, another attacking team, another game line, an unknown class, an
    attempt text that is not a field-goal attempt or is not a play-by-play row of the attacking team at that clock in its
    possession). The rows are for counting only; they are never written."""
    side = sides(manifest)
    if _teams(suggestions.get("game")) != _teams(manifest.get("game")):
        raise JoinError("the two files do not name the same visitor and home team in their game line")
    mp, sp = _by_n(manifest.get("possessions"), "manifest"), _by_n(suggestions.get("possessions"), "suggestions")
    if set(mp) != set(sp):
        raise JoinError(f"the two files hold different possessions ({len(mp)} against {len(sp)}, {len(set(mp) ^ set(sp))} not shared)")
    rows = []
    for n in sorted(mp):
        m, s = mp[n], sp[n]
        if m.get("offense") != s.get("offense"):
            raise JoinError(f"possession {n}: the two files name different attacking teams")
        own_rows = {(r[0], r[2]) for r in m.get("play_by_play") or [] if isinstance(r, (list, tuple)) and len(r) == 3 and r[1] == m.get("offense")}
        for i, (a, b) in enumerate(_match_shots(n, m.get("shots"), s.get("shots"), "suggestions")):
            d = _known_class(b.get("defence"), f"possession {n}")
            if (a.get("clock"), a.get("shooter_text")) not in own_rows:
                raise JoinError(f"possession {n}: the text of attempt {i + 1} is not a play-by-play row of the attacking team at its clock")
            try:
                shot = parse_shot_text(a.get("shooter_text"))
            except ValueError as e:
                raise JoinError(f"possession {n}: attempt {i + 1}: {e}") from None
            if shot is None:
                raise JoinError(f"possession {n}: attempt {i + 1} has no field-goal text in the manifest")
            rows.append({"n": n, "i": i, "defence": d, **shot, "defending_side": side[m["defense"]]})
    return rows


# ------------------------------------------------------------------------------------------------------ the tables
def rate(k: int, n: int) -> dict:
    """{"n", "made", "make_rate", "interval_95"} for k makes in n attempts; rate and Wilson 95% interval rounded to 3 places,
    both None when n is 0."""
    if not (isinstance(k, int) and isinstance(n, int)) or k < 0 or n < 0 or k > n:
        raise ValueError(f"rate: {k!r} of {n!r} is not a count of makes in attempts")
    iv = events.wilson(k, n)
    return {"n": n, "made": k, "make_rate": round(k / n, 3) if n else None, "interval_95": [round(v, 3) for v in iv] if iv else None}


def _group(rows: list[dict], key, names) -> dict:
    return {str(name): rate(sum(r["made"] for r in rows if key(r) == name), sum(1 for r in rows if key(r) == name)) for name in names}


def tables(rows: list[dict]) -> dict:
    """Attempts and make rate, each with n and a Wilson 95% interval: over all attempts, by suggested defence class (not_seen
    attempts are counted apart and are in no class row), by shot value, by defending side, and by class within shot value and
    within defending side. Every attempt is in "all", in exactly one shot value and in exactly one side."""
    seen = [r for r in rows if r["defence"] in CLASSES]
    val = lambda r: f"{r['points']} points"
    values = ("2 points", "3 points")
    return {
        "all_attempts": rate(sum(r["made"] for r in rows), len(rows)),
        "by_suggested_defence_class": _group(seen, lambda r: r["defence"], CLASSES),
        "not_seen": rate(sum(r["made"] for r in rows if r["defence"] == NOT_SEEN), sum(1 for r in rows if r["defence"] == NOT_SEEN)),
        "by_shot_value": _group(rows, val, values),
        "by_defending_side": _group(rows, lambda r: r["defending_side"], SIDES),
        "by_shot_value_and_suggested_class": {v: _group([r for r in seen if val(r) == v], lambda r: r["defence"], CLASSES) for v in values},
        "by_defending_side_and_suggested_class": {s: _group([r for r in seen if r["defending_side"] == s], lambda r: r["defence"], CLASSES)
                                                  for s in SIDES},
        "shot_kind_counts": dict(sorted(Counter(r["kind"] for r in rows).items())),
    }


def suggested_closeouts(manifest: dict, suggestions: dict) -> dict:
    """Counts of the suggested closeouts themselves (a closeout need not end in a shot): how many, with and without a shot,
    by defending side, and on how many a defender number was read. Counts only; no number is carried. JoinError when a
    closeout's shot answer is not true or false (a text "false" would otherwise count as a shot)."""
    side = sides(manifest); mp = _by_n(manifest.get("possessions"), "manifest")
    n = shot = read = 0; by_side = Counter()
    for num, p in sorted(_by_n(suggestions.get("possessions"), "suggestions").items()):
        if num not in mp:
            raise JoinError(f"possession {num} of the suggestions is not in the manifest")
        for c in p.get("closeouts") or []:
            if not isinstance(c, dict) or not isinstance(c.get("shot_taken"), bool):
                raise JoinError(f"possession {num}: a suggested closeout does not say true or false for the shot")
            n += 1; shot += c["shot_taken"]; read += c.get("defender_number") not in (None, "")
            by_side[side[mp[num]["defense"]]] += 1
    return {"n": n, "with_shot": shot, "without_shot": n - shot, "defender_number_read": read, "by_defending_side": {s: by_side[s] for s in SIDES}}


def _share(k: int, n: int) -> dict:
    iv = events.wilson(k, n)
    return {"n": n, "same": k, "share": round(k / n, 3) if n else None, "interval_95": [round(v, 3) for v in iv] if iv else None}


def second_pass_agreement(suggestions: dict) -> dict:
    """How often the blind second pass says the same as the first pass on its sample of possessions: the same NUMBER of
    closeouts in a possession, and the same defence class on an attempt (attempts paired by order, checked by clock), with
    the pairs counted as "first pass -> second pass". JoinError when a sampled possession is not in the first pass or its
    attempts do not pair, when the two passes name different attacking teams, or when either pass holds a class outside
    the four known ones (the classes become keys of the output, so nothing else may get there). Two passes by the same
    kind of reader agreeing is not an accuracy."""
    first = _by_n(suggestions.get("possessions"), "suggestions"); second = _by_n(suggestions.get("second_pass_sample"), "second pass")
    same_count = n_shots = same_class = 0; pairs = Counter(); co_first = co_second = 0
    for n in sorted(second):
        if n not in first:
            raise JoinError(f"second pass: possession {n} is not in the first pass")
        a, b = first[n], second[n]
        if a.get("offense") != b.get("offense"):
            raise JoinError(f"second pass: possession {n}: the two passes name different attacking teams")
        ca, cb = len(a.get("closeouts") or []), len(b.get("closeouts") or [])
        same_count += ca == cb; co_first += ca; co_second += cb
        for x, y in _match_shots(n, a.get("shots"), b.get("shots"), "second pass"):
            dx, dy = _known_class(x.get("defence"), f"first pass, possession {n}"), _known_class(y.get("defence"), f"second pass, possession {n}")
            n_shots += 1; same_class += dx == dy; pairs[f"{dx} -> {dy}"] += 1
    return {"n_possessions_sampled": len(second), "n_possessions_first_pass": len(first),
            "same_closeout_count_per_possession": _share(same_count, len(second)),
            "same_defence_class_per_attempt": _share(same_class, n_shots),
            "class_pairs_first_to_second": dict(sorted(pairs.items())),
            "closeouts_in_sample": {"first_pass": co_first, "second_pass": co_second}}


def play_by_play_check(manifest: dict) -> dict:
    """Field-goal attempts of the attacking team found in the possessions' own play-by-play rows against the attempts the
    manifest lists for judging: totals and the number of possessions where the two counts differ. A description of the
    input, so a field goal that was never judged (a tip-in between two listed shots) is not lost from sight."""
    in_rows = listed = differ = 0; kinds = Counter()
    for p in manifest.get("possessions") or []:
        found = attempts_in_play_by_play(p.get("play_by_play"), p.get("offense")); n = len(p.get("shots") or [])
        in_rows += len(found); listed += n; differ += len(found) != n; kinds.update(f["kind"] for f in found)
    return {"field_goal_rows_of_the_attacking_team_in_play_by_play": in_rows, "attempts_listed_for_judging": listed,
            "possessions_where_the_two_counts_differ": differ, "kinds_in_play_by_play": dict(sorted(kinds.items()))}


# ------------------------------------------------------------------------------------------------------ the output
def _cell(r: dict) -> str:
    if not r["n"]:
        return "n=0"
    return f"{r['made']}/{r['n']} = {r['make_rate']:.3f} ({r['interval_95'][0]:.3f}-{r['interval_95'][1]:.3f})"


def table_text(t: dict) -> list[str]:
    """The tables as plain lines, "made/attempts = make rate (Wilson 95% interval)", for a person to read."""
    out = ["SUGGESTED, NOT CONFIRMED - made/attempts = make rate (95% interval)", f"all attempts: {_cell(t['all_attempts'])}", "by suggested defence class:"]
    out += [f"  {c}: {_cell(t['by_suggested_defence_class'][c])}" for c in CLASSES] + [f"  not seen (in no class): {_cell(t['not_seen'])}", "by shot value:"]
    out += [f"  {v}: {_cell(r)}" for v, r in t["by_shot_value"].items()] + ["by defending side (attempts AGAINST that side's defence):"]
    out += [f"  {s} defending: {_cell(r)}" for s, r in t["by_defending_side"].items()]
    for title, key, tail in (("by shot value and suggested class:", "by_shot_value_and_suggested_class", ""),
                             ("by defending side and suggested class:", "by_defending_side_and_suggested_class", " defending")):
        out.append(title)
        out += [f"  {g}{tail}, {c}: {_cell(r)}" for g, d in t[key].items() for c, r in d.items()]
    return out


def reading(t: dict, co: dict, sp: dict, pbp: dict) -> list[str]:
    """What the numbers may and may not be read as; every figure is taken from the tables."""
    cls = t["by_suggested_defence_class"]; have = [c for c in CLASSES if cls[c]["n"]]
    widths = [cls[c]["interval_95"][1] - cls[c]["interval_95"][0] for c in have]
    apart = [f"{x} and {y}" for i, x in enumerate(have) for y in have[i + 1:]
             if cls[x]["interval_95"][1] < cls[y]["interval_95"][0] or cls[y]["interval_95"][1] < cls[x]["interval_95"][0]]
    by_val = t["by_shot_value_and_suggested_class"]
    mix = ", ".join(f"{c} {by_val['3 points'][c]['n']} of {cls[c]['n']}" for c in have)
    a, b = sp["same_closeout_count_per_possession"], sp["same_defence_class_per_attempt"]
    iv = lambda r: f" (95% interval {r['interval_95'][0]:.2f}-{r['interval_95'][1]:.2f})" if r["n"] else ""
    wide = "The intervals are wide"
    if widths:
        wide += f": the 95% interval of a class's make rate spans {min(widths):.2f} to {max(widths):.2f} of the scale."
        small = min(have, key=lambda c: cls[c]["n"])
        wide += (" All class intervals overlap." if not apart else
                 f" The intervals of {'; '.join(apart)} do not overlap. That is not a test and not a finding about defence: the classes "
                 f"are unconfirmed, the smallest ({small}) holds {cls[small]['n']} attempt(s), several pairs were looked at, and the "
                 "classes hold different shots (next line).")
    else:
        wide += "."
    out = [
        "These are UNCONFIRMED AI SUGGESTIONS on ONE game: an agent's reading of still frames, none confirmed by the owner. They are not labels.",
        wide,
        "No claim about defence quality follows. The table exists so the owner can see what it will look like once he confirms labels.",
        (f"The classes differ in which shots they hold. Threes per class: {mix}. A class's make rate cannot be separated from its "
         "shot mix here, so no difference between classes may be read as the effect of the defence.") if have else "No attempt has a suggested class.",
        f"{t['not_seen']['n']} of {t['all_attempts']['n']} attempts were not seen by the agent and are in no class row.",
        "By defending side: the rows count the attempts taken AGAINST that side's defence; a side's row is the other side's shooting in one "
        "game and says nothing about which side defends better.",
        f"Suggested closeouts: {co['n']} ({co['with_shot']} with a shot, {co['without_shot']} without); closeouts without a shot are undercounted "
        "because the stills are sparse, and they have no make rate.",
        f"Blind second pass: the same closeout count in {a['same']} of {a['n']} sampled possessions{iv(a)} and the same class on {b['same']} of "
        f"{b['n']} attempts{iv(b)}; {sp['closeouts_in_sample']['first_pass']} first-pass closeouts in the sample, so it says little about "
        "closeouts. How the sample was chosen is not recorded in the file. Two passes by the same kind of reader agreeing is not an accuracy.",
        f"Made or missed and two or three points come from the play-by-play text. The play-by-play rows hold "
        f"{pbp['field_goal_rows_of_the_attacking_team_in_play_by_play']} field-goal rows of the attacking team against "
        f"{pbp['attempts_listed_for_judging']} attempts judged (the counts differ in {pbp['possessions_where_the_two_counts_differ']} "
        "possession(s)); free throws are in neither.",
        "Not done: no owner confirmation, no second game, no test of any difference, no adjustment for shot distance or shooter.",
    ]
    return out


def build(game: object, manifest: dict, suggestions: dict, reg: labels.Register) -> dict:
    """The whole output for one training game (LabelRefused for any other): notice first, then the reading, the tables as text
    and as numbers, the suggested-closeout counts, the second-pass agreement and the input check. Aggregates only."""
    code = require_training_manifest(game, manifest, reg)
    rows = join(manifest, suggestions)
    t, co, sp, pbp = tables(rows), suggested_closeouts(manifest, suggestions), second_pass_agreement(suggestions), play_by_play_check(manifest)
    return {"notice": NOTICE, "schema": SCHEMA, "game": code, "game_role": "training", "tier": "computable",
            "status": "unconfirmed AI suggestions; not labels; descriptive only; one game",
            "reading": reading(t, co, sp, pbp), "table_text": table_text(t),
            "n_possessions": len(manifest.get("possessions") or []), "n_attempts": len(rows),
            "interval_method": "Wilson score interval, 95%, on makes out of attempts (and on agreements out of pairs)",
            "tables": t, "suggested_closeouts": co, "second_pass": sp, "play_by_play_check": pbp,
            "definitions": {"defence class": "the agent's suggestion per field-goal attempt: closeout (a defender runs out to the shooter), "
                                             "contest (a defender already there), uncontested, or not_seen",
                            "made, shot value": "parsed from the play-by-play text of the attempt; free throws are not attempts",
                            "defending side": "home side or visiting side, from the game line '<visitor> at <home>'"}}


def names_in(manifest: dict, suggestions: dict) -> set[str]:
    """Every team and player name the inputs hold (teams, the player before made / missed, "Assisted by", "Foul on", the
    closed-out player) and the recording name: what the output must not contain."""
    out = set()
    add = lambda v: out.add(v.strip()) if isinstance(v, str) and len(v.strip()) >= 3 else None
    for p in manifest.get("possessions") or []:
        add(p.get("offense")); add(p.get("defense")); add(str(p.get("id") or "").rsplit("#", 1)[0])
        texts = [r[2] for r in p.get("play_by_play") or [] if isinstance(r, (list, tuple)) and len(r) == 3] + [s.get("shooter_text") for s in p.get("shots") or []]
        for tx in texts:
            if not isinstance(tx, str):
                continue
            m = _RESULT.search(tx)
            if m:
                add(tx[:m.start()])
            for tail in re.findall(r"(?:Assisted by|Foul on)\s+(.+?)\.(?:\.|\s|$)", tx):
                add(tail)
    for key in ("possessions", "second_pass_sample"):
        for p in suggestions.get(key) or []:
            add(p.get("offense"))
            for c in p.get("closeouts") or []:
                add(c.get("closed_out_player"))
    return out


def render(out: dict, forbidden: set[str] = frozenset()) -> str:
    """The file's text: JSON whose FIRST LINE holds the notice. ValueError when the notice is not the first key, or when the
    text holds a forbidden name, a home path or an e-mail sign."""
    if next(iter(out), None) != "notice" or "UNCONFIRMED AI SUGGESTIONS" not in str(out["notice"]):
        raise ValueError("the notice must be the first entry of the output")
    body = json.dumps(out, indent=1, ensure_ascii=True)
    text = "{" + body[len("{\n "):] + "\n"
    low = text.lower()
    hit = sorted(n for n in forbidden if n and n.lower() in low)
    if hit or "/users/" in low or "/home/" in low or "@" in text:
        raise ValueError(f"the output would hold {len(hit)} name(s) from the inputs, a home path or an e-mail sign; nothing is written")
    return text


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--game", required=True, help="training game code, e.g. G30")
    ap.add_argument("--manifest", required=True); ap.add_argument("--suggestions", required=True)
    ap.add_argument("--register", default=str(labels.REGISTER), help="private game register (default: the private one)")
    ap.add_argument("--out", help="where to write the table; printed only when left out")
    a = ap.parse_args(argv)
    try:
        events.require_training(a.game)                      # first: no file is opened for a game that is not a training game
        reg = labels.load_register(a.register)
        manifest = json.loads(Path(a.manifest).read_text())
        require_training_manifest(a.game, manifest, reg)     # second: the manifest's own recording, before the suggestions are opened
        suggestions = json.loads(Path(a.suggestions).read_text())
        out = build(a.game, manifest, suggestions, reg)
        out["inputs"] = {"manifest_sha256_16": _sha(Path(a.manifest)), "suggestions_sha256_16": _sha(Path(a.suggestions)),
                         "where": "both input files are private and stay private"}
        text = render(out, names_in(manifest, suggestions))
    except (LabelRefused, JoinError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except ValueError as e:                                  # an unreadable file, an unknown shot wording, a name in the output
        print(f"stopped, nothing written: {e}", file=sys.stderr)
        return 2
    if a.out:
        Path(a.out).write_text(text)
    print("\n".join([out["notice"], ""] + out["table_text"] + [""] + out["reading"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
