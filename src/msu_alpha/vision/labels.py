"""Bridge from the owner's tagger exports to private label files (decision records 05 and 06).

The owner labels in three private web pages; each exports one JSON file. This module turns an export into label files that
the event code can read, and refuses everything that may not be read:

  msu_screen_tags_v1      screen tags, plus a per-possession state with the hustle counts (closeouts, bumps, ...)
  msu_closeout_review_v1  the owner's yes / no (already there, open, or plain) / unsure on each suggested closeout or other
                          shot of one game
  msu_court_truth_v1      clicked court landmarks on still frames

Rules, all enforced here and tested:
  - A game is converted only if it is a TRAINING game: the private register gives its code and role, and the code must also
    be in events.TRAINING_GAMES. Every other game (gold, holdout, unknown) is refused with a message that names its role; its
    rows are counted (only the game key of each row is looked at) and none is converted. The register (recording name -> code)
    is read at run time and is never copied into the repository. The guard trusts the register it is given: a forged register
    could rename a game, so the private one is the default and any other is the caller's responsibility.
  - A label is only what the owner answered. "unsure", "unclear" and an answer that was never given are not labels: such rows
    are counted and left out. The AI suggestion a row answered is kept apart, under "suggestion", and never becomes a label;
    how often the two agree is reported as a description, never as an accuracy.
  - Clip seconds become recording seconds through the possession's segments ([[recording start, duration], ...]: dead time is
    cut out of a possession clip), and recording seconds become frames of the recording at a stated frame rate.
  - Label files are written under the private folder only: a path inside the repository, or anywhere outside the private
    folder, is refused (compared by file identity, so another spelling of the same folder does not pass).
  - The closeout review holds only the rows the owner answered. Its label files say how many answers there are per kind of
    suggestion, because a review of the suggested closeouts alone is a set selected by the suggestion, not every attempt.

Jersey numbers and kit names may pass through; no face, skin, hair or health cue exists in any of the three exports.
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import events
from .events import LabelRefused

SCREENS, REVIEW, COURT = "msu_screen_tags_v1", "msu_closeout_review_v1", "msu_court_truth_v1"
OUT_SCHEMA = "msu_vision_labels_v1"
PRIVATE_ROOT = Path.home() / "MSU-Alpha-3-private"   # label files may be written under this folder only
PRIVATE = PRIVATE_ROOT / "work"
REGISTER = PRIVATE / "gold_2026-11-11" / "evidence" / "manifests" / "games.json"
POSSESSIONS = PRIVATE / "review_tool" / "screens" / "data.js"   # read-only
OUT_DIR = PRIVATE / "labels"
REPO = Path(__file__).resolve().parents[3]

FPS = events.FPS
SEG_EPS_S = 1e-6        # the tagger's own tolerance at a segment end
VT_TOLERANCE_S = 0.05   # a tag stores the recording time it was made at; farther than this from the recomputed one means the
                        # possession clip was cut again after tagging, and the row is refused instead of guessed
HUSTLE_TYPES = ("co", "cont", "bump", "dbl", "stunt", "rot", "defl", "chg", "dive", "box")  # the tagger's keys; co = closeout
TAG_FIELDS = ("fam", "type", "exit", "read", "action", "cov", "scr", "usr", "team")           # the owner's choices on a screen tag
ANSWERS = ("yes", "no", "unsure")
SUGGESTION_KINDS = ("suggested", "contest", "uncontested", "not_seen")   # the review page's kinds of AI-suggested rows
NO_KINDS = ("already_there", "open")                                     # which "no" the owner gave (page of 25 Dec 2026)
SUGGESTED_LABEL = {"suggested": "closeout", "contest": "already_there", "uncontested": "open"}   # a suggestion kind read as a three-way label
NOT_CLOSEOUT = "not_closeout"                                            # a plain "no": not a closeout, and no more is said
DERIVED_COUNTS = ("closeout_attempts", "points")  # counted per game, but not labels of their own: the attempts file repeats the
                                                  # closeout answers, and points lie inside the frames already counted


def _is_num(v) -> bool:
    """A finite number (not a bool)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


# ------------------------------------------------------------------------------------------------- register and guard
@dataclass(frozen=True)
class Register:
    """codes: recording name -> game code; roles: game code -> "training", "holdout", "gold (<register role>)" or "unknown"."""
    codes: dict[str, str]
    roles: dict[str, str]


def load_register(path: str | Path = REGISTER) -> Register:
    """The private game register. A game is "training" only when it is in development_training, "holdout" when in
    development_holdout; every other registered game is gold, named with its register role. ValueError when the register
    contradicts itself (a code used twice, a training game that is also held out)."""
    d = json.loads(Path(path).read_text())
    codes = d.get("codes")
    if not isinstance(codes, dict) or not codes:
        raise ValueError("register: no 'codes' mapping")
    if len(set(codes.values())) != len(codes):
        raise ValueError("register: a game code is used for two recordings")
    training, holdout = set(d.get("development_training", [])), set(d.get("development_holdout", []))
    if training & holdout or any(training & set(d.get(k) or []) for k in ("held_out", "gold_v0", "coded")):
        raise ValueError("register: a training game is also a holdout, held-out or gold game")
    named: dict[str, list[str]] = {}
    for role, names in (d.get("roles") or {}).items():
        for n in names:
            named.setdefault(n, []).append(role)
    roles = {}
    for name, code in codes.items():
        if name in training:
            roles[code] = "training"
        elif name in holdout:
            roles[code] = "holdout"
        elif name in named:
            roles[code] = f"gold ({', '.join(sorted(named[name]))})"
        else:
            roles[code] = "unknown"
    return Register(dict(codes), roles)


def role_of(reg: Register, key: str | None = None, code: str | None = None) -> tuple[str | None, str]:
    """(game code or None, role) of a recording name (tagger game key) or of a game code."""
    if code is None:
        code = reg.codes.get(key) if isinstance(key, str) else None
    if not isinstance(code, str) or code not in reg.roles:
        return None, "unknown"
    return code, reg.roles[code]


def require_training(reg: Register, key: str | None = None, code: str | None = None) -> str:
    """The game code when the register calls the game a training game AND events.TRAINING_GAMES holds it; LabelRefused with
    the game's role otherwise. Both lists must agree: a register that promotes a game cannot open it on its own."""
    c, role = role_of(reg, key, code)
    if c is None:
        raise LabelRefused("this game is not in the register (role unknown); it is refused: none of its rows is converted and nothing is written")
    if role != "training":
        raise LabelRefused(f"game {c} is a {role} game, not a training game ({', '.join(sorted(events.TRAINING_GAMES))}); "
                           f"it is refused: none of its rows is converted and nothing is written")
    if c not in events.TRAINING_GAMES:
        raise LabelRefused(f"game {c} is a training game in the register but not in events.TRAINING_GAMES; the two lists disagree, so it is refused")
    return c


# ------------------------------------------------------------------------------------------------------ conversions
def clip_to_recording(segs: list, clip_t: float) -> float | None:
    """Recording seconds of a time inside a possession clip. segs = [[recording start seconds, duration], ...] are the kept
    stretches, played back to back (the same walk as the tagger's own). None when the time is not inside the clip."""
    if not _is_num(clip_t) or clip_t < 0 or not isinstance(segs, (list, tuple)):
        return None
    if not all(isinstance(g, (list, tuple)) and len(g) == 2 and _is_num(g[0]) and _is_num(g[1]) for g in segs):
        return None                     # a malformed segment list places nothing: no time is guessed
    off = 0.0
    for start, dur in segs:
        if clip_t <= off + dur + SEG_EPS_S:
            return round(start + (clip_t - off), 2)
        off += dur
    return None


def recording_to_frame(recording_s: float, fps: float = FPS, clip_start_s: float = 0.0, n_frames: int | None = None) -> int | None:
    """Frame index at `fps`: of the recording by default, or of a clip that starts at clip_start_s (recording seconds) and has
    n_frames frames. None when the time lies outside that clip."""
    f = round((recording_s - clip_start_s) * fps)
    return None if f < 0 or (n_frames is not None and f >= n_frames) else int(f)


def clock_at(clock: list, clip_t: float) -> tuple[int, float] | None:
    """(period, seconds left) read off the scoreboard at a clip time: the last entry [clip seconds, period, seconds left] at or
    before it, or the first entry when the time is earlier than all of them (as the tagger shows it). None without a clock
    or when the clock list is malformed."""
    if not isinstance(clock, (list, tuple)) or not all(isinstance(c, (list, tuple)) and len(c) >= 3 and all(_is_num(z) for z in c[:3]) for c in clock):
        return None
    best = None
    for c in clock:
        if c[0] <= clip_t + 0.01:
            best = c
        else:
            break
    best = best or (clock[0] if clock else None)
    return None if best is None else (int(best[1]), float(best[2]))


def locate(poss: dict, clip_t, fps: float = FPS) -> dict | None:
    """{"clip_t", "recording_s", "frame", "period", "clock_s"} of a clip time in one possession; None when it cannot be placed."""
    rec = clip_to_recording(poss.get("segs"), clip_t)
    if rec is None:
        return None
    c = clock_at(poss.get("clock"), clip_t)
    return {"clip_t": clip_t, "recording_s": rec, "frame": recording_to_frame(rec, fps), "period": c[0] if c else None, "clock_s": c[1] if c else None}


def load_possessions(path: str | Path, key: str, reg: Register) -> dict[str, dict]:
    """{possession id: {"segs", "clock"}} of ONE training game from the tagger's data file (window.SCREENS_DATA = {...}).
    The guard runs first; no other game's possessions leave this function."""
    require_training(reg, key)
    s = Path(path).read_text()
    d = json.loads(s[s.index("{"): s.rindex("}") + 1])
    return {p["id"]: {"segs": p.get("segs") or [], "clock": p.get("clock") or []}
            for g in d.get("games", []) if g.get("meta", {}).get("key") == key for p in g.get("possessions", [])}


# ---------------------------------------------------------------------------------------------------------- reports
@dataclass
class Converted:
    """files: {file name: label file}; report: counts only (per game code and role, per refusal reason), safe to print."""
    files: dict[str, dict] = field(default_factory=dict)
    report: dict = field(default_factory=dict)


class _Tally:
    """Counts per game (by code, never by recording name) and per reason; no row is kept. n_labels_written counts each owner
    answer once: the counts named in DERIVED_COUNTS stay in the per-game rows and are left out of that sum."""

    def __init__(self, schema: str, exported):
        self.schema, self.exported, self.games, self.left_out = schema, exported, {}, Counter()
        self._verdict: dict = {}

    def game(self, reg: Register, key=None, code=None) -> tuple[str | None, dict]:
        """(code if the game may be converted else None, the game's count row). The guard's verdict is kept per game."""
        k = ("code", code) if code is not None else ("key", key)
        if k not in self._verdict:
            c, role = role_of(reg, key if code is None else None, code)
            try:
                require_training(reg, key if code is None else None, code); refused = ""
            except LabelRefused as e:
                refused = str(e)
            self._verdict[k] = (c or "unknown", role, refused)
        name, role, refused = self._verdict[k]
        row = self.games.setdefault(name, {"role": role, "refused": bool(refused), "why": refused, "rows_in_export": Counter(), "labels_written": Counter()})
        return (None if refused else name), row

    def report(self) -> dict:
        games = {g: {**r, "rows_in_export": dict(r["rows_in_export"]), "labels_written": dict(r["labels_written"])} for g, r in sorted(self.games.items())}
        by_role: Counter = Counter()
        for r in games.values():
            if r["refused"]:
                by_role[r["role"]] += sum(r["rows_in_export"].values())
        return {"schema": self.schema, "exported": self.exported, "games": games,
                "n_rows_in_export": sum(sum(r["rows_in_export"].values()) for r in games.values()),
                "n_rows_refused_game_not_training": sum(by_role.values()), "rows_refused_by_role": dict(by_role),
                "n_rows_left_out_in_training_games": dict(self.left_out),
                "n_labels_written": sum(v for r in games.values() for k, v in r["labels_written"].items() if k not in DERIVED_COUNTS)}


def _head(kind: str, code: str, export: dict, fps: float | None = None) -> dict:
    h = {"schema": OUT_SCHEMA, "kind": kind, "game": code, "confirmed_by_owner": True,
         "source": {"schema": export.get("schema"), "exported": export.get("exported")}}
    return {**h, "fps": fps} if fps else h


def _split_pid(pid) -> tuple[str, str] | None:
    """(game key, possession number as text) of a possession id "<game key>#NNN"; None when it is not one."""
    m = re.fullmatch(r"(.+)#(\d+)", pid) if isinstance(pid, str) else None
    return (m.group(1), m.group(2)) if m else None


def _num(v) -> str | None:
    """A jersey number field as the owner typed it; None when empty."""
    v = str(v).strip() if v is not None else ""
    return v or None


# ---------------------------------------------------------------------------------------------- (a) the screen tagger
def from_screen_tags(export: dict, reg: Register, possessions: Callable[[str], dict], fps: float = FPS) -> Converted:
    """Screen tags and hustle counts per training game: files screens_<game>.json and hustle_<game>.json.

    Everything in this export was entered by the owner (the tagger holds no suggestion), so each kept row is a label.
    Screens: one row per tag with its time placed in the recording; a possession marked "no screen" is a label too; a
    possession marked unclear without a tag is not. A tag is left out when its possession is unknown, its time is outside the
    clip, or the recording time it stored disagrees with the possession data (the clip was cut again after tagging).
    Hustle: for each counted possession the counts per type (co = closeouts; a type not pressed is 0), the timed presses and
    the closeout details (shot taken or not, defender and closed-out player numbers). A possession flagged unclear / not seen
    is not a label, and neither is one that was never counted."""
    if export.get("schema") != SCREENS:
        raise LabelRefused(f"not a {SCREENS} export")
    tally = _Tally(SCREENS, export.get("exported")); poss_of: dict[str, dict] = {}; out: dict[str, dict] = {}

    def poss(code: str, key: str) -> dict:
        if code not in poss_of:
            poss_of[code] = possessions(key)
        return poss_of[code]

    def files(code: str) -> dict:
        return out.setdefault(code, {"screens": {**_head("screens", code, export, fps), "tags": [], "possessions_without_screen": []},
                                     "hustle": {**_head("hustle", code, export, fps), "hustle_types": list(HUSTLE_TYPES), "possessions": []}})

    tags = export.get("tags") or []; states = export.get("possessions") or {}
    if not isinstance(tags, list) or not isinstance(states, dict):
        raise LabelRefused(f"malformed {SCREENS} export: 'tags' must be a list and 'possessions' a mapping; nothing is converted")
    tagged: set[str] = set(); seen: set[str] = set()
    for t in tags:
        pid = t.get("pid") if isinstance(t, dict) else None; sp = _split_pid(pid)
        key = sp[0] if sp else (t.get("gk") if isinstance(t, dict) else None)
        code, row = tally.game(reg, key); row["rows_in_export"]["screen_tags"] += 1
        if code is None:
            continue
        if not sp or t.get("gk") != sp[0] or not isinstance(t.get("id"), str) or t["id"] in seen or not t.get("fam"):
            tally.left_out["tag_malformed_or_repeated"] += 1; continue
        seen.add(t["id"])
        p = poss(code, key).get(pid)
        if p is None:
            tally.left_out["tag_possession_unknown"] += 1; continue
        at = locate(p, t.get("t"), fps)
        if at is None:
            tally.left_out["tag_time_outside_possession_clip"] += 1; continue
        if isinstance(t.get("vt"), (int, float)) and abs(t["vt"] - at["recording_s"]) > VT_TOLERANCE_S:
            tally.left_out["tag_time_disagrees_with_possession_data"] += 1; continue
        tagged.add(pid)
        files(code)["screens"]["tags"].append({"id": t["id"], "possession": sp[1], **at, **{k: t.get(k) for k in TAG_FIELDS},
                                               "possession_marked_unclear": bool((states.get(pid) or {}).get("unclear"))})
        row["labels_written"]["screen_tags"] += 1

    for pid, s in states.items():
        sp = _split_pid(pid); code, row = tally.game(reg, sp[0] if sp else None); row["rows_in_export"]["possession_states"] += 1
        if code is None:
            continue
        if not isinstance(s, dict):
            tally.left_out["possession_state_malformed"] += 1; continue
        # screens: "none" is the owner's answer that the possession has no screen
        if s.get("none") and pid not in tagged:
            if s.get("unclear"):
                tally.left_out["no_screen_possession_marked_unclear"] += 1
            else:
                files(code)["screens"]["possessions_without_screen"].append(sp[1]); row["labels_written"]["possessions_without_screen"] += 1
        # hustle
        if not (s.get("hc") or s.get("co") is not None):
            continue                                    # never counted: no answer, so no label and nothing to report
        if s.get("coq"):
            tally.left_out["hustle_possession_unclear_or_not_seen"] += 1; continue
        hu = s.get("hu") or {}; co = s.get("co") or 0
        ht, cd = s.get("ht") or [], s.get("cd") or []
        ok = (isinstance(hu, dict) and set(hu) <= set(HUSTLE_TYPES) - {"co"} and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in [co, *hu.values()])
              and isinstance(ht, list) and all(isinstance(x, list) and len(x) == 2 and x[0] in HUSTLE_TYPES for x in ht)
              and isinstance(cd, list) and all(isinstance(x, dict) for x in cd))
        if not ok:
            tally.left_out["hustle_state_malformed"] += 1; continue
        p = poss(code, sp[0]).get(pid)
        if p is None:
            tally.left_out["hustle_possession_unknown"] += 1; continue
        presses = [{"type": k, **(locate(p, t, fps) or {"clip_t": t, "recording_s": None, "frame": None, "period": None, "clock_s": None})} for k, t in ht]
        closeouts = [{**(locate(p, c.get("t"), fps) or {"clip_t": c.get("t"), "recording_s": None, "frame": None, "period": None, "clock_s": None}),
                      "shot": {1: True, 0: False}.get(c.get("shot")), "defender": _num(c.get("d")), "player": _num(c.get("o"))} for c in cd]
        files(code)["hustle"]["possessions"].append({"possession": sp[1], "counts": {"co": co, **{k: hu.get(k, 0) for k in HUSTLE_TYPES[1:]}},
                                                     "presses": presses, "closeouts": closeouts,
                                                     "n_times_not_placed": sum(x["recording_s"] is None for x in presses + closeouts)})
        row["labels_written"]["hustle_possessions"] += 1

    res = Converted(report=tally.report())
    for code, f in sorted(out.items()):
        if f["screens"]["tags"] or f["screens"]["possessions_without_screen"]:
            f["screens"]["tags"].sort(key=lambda r: (r["possession"], r["clip_t"])); f["screens"]["possessions_without_screen"].sort()
            res.files[f"screens_{code}.json"] = f["screens"]
        if f["hustle"]["possessions"]:
            f["hustle"]["possessions"].sort(key=lambda r: r["possession"])
            res.files[f"hustle_{code}.json"] = f["hustle"]
    return res


# ------------------------------------------------------------------------------------------ (b) the closeout review
def review_answer(r: dict) -> dict | None:
    """What one answered review row says, with the owner's answer and the AI suggestion read apart. None when malformed.

    The page changed on 25 Dec 2026. Before, a stored answer held "a" and, only when he pressed them, "shot", "d", "o".
    Since, every answer also stores "kind" (None, or for a "no" which no: "already_there" / "open") and "shot" (the shot
    state the page showed when he answered: the suggestion's unless he had pressed the other button). The export lays the
    stored answer OVER the suggestion's fields, and both use the key "kind": in a row answered since the change the
    suggestion's kind is overwritten by the owner's. The two value sets do not overlap, so the value tells them apart:
      "kind" absent or one of SUGGESTION_KINDS -> answered before the change ("before_kind"); kind is the suggestion's
      "kind" None, "already_there" or "open"   -> answered since ("kind_recorded"); kind is the owner's, and the suggestion's
                                                  kind is known only as far as the row id gives it (cI rows are the
                                                  suggested closeouts; an sM:SS row is another shot, which kind is lost)
    Should the page export the suggestion's kind under a key of its own, "suggested_kind" (one of SUGGESTION_KINDS), that
    value is read in either format wherever the row's "kind" does not already give the suggestion's.
    Returns {"format", "label", "no_kind", "suggestion_kind", "suggestion_kind_from"}; label is "closeout", "already_there",
    "open", NOT_CLOSEOUT (a plain no: no subtype is invented) or None for "unsure", which is never a label."""
    a = r.get("a"); k = r.get("kind")
    if a not in ANSWERS or not isinstance(r.get("id"), str):
        return None
    by_id = "suggested" if re.search(r"\|c\d+$", r["id"]) else None
    if "kind" not in r or (isinstance(k, str) and k in SUGGESTION_KINDS):
        fmt, no_kind, s_kind, s_from = "before_kind", None, (k if "kind" in r else by_id), ("export" if "kind" in r else "row_id" if by_id else None)
    elif k is None or (isinstance(k, str) and k in NO_KINDS):
        if k is not None and a != "no":
            return None                 # the page clears the kind of a yes or an unsure: this row was not written by it
        fmt, no_kind, s_kind, s_from = "kind_recorded", k, by_id, ("row_id" if by_id else None)
    else:
        return None
    sk = r.get("suggested_kind")
    if s_from != "export" and isinstance(sk, str) and sk in SUGGESTION_KINDS:
        s_kind, s_from = sk, "export"
    label = None if a == "unsure" else "closeout" if a == "yes" else (no_kind or NOT_CLOSEOUT)
    return {"format": fmt, "label": label, "no_kind": no_kind, "suggestion_kind": s_kind, "suggestion_kind_from": s_from}


def _share(k: int, n: int) -> dict:
    iv = events.wilson(k, n)
    return {"n": n, "n_agree": k, "share": round(k / n, 3) if n else None, "interval_95": [round(x, 3) for x in iv] if iv else None}


def agreement(rows: list[dict]) -> dict:
    """How often the owner's answer and the AI suggestion say the same, over review rows as from_closeout_review writes
    them. A DESCRIPTION only: the owner saw the suggestion while answering, the rows he answered are a selection, and since
    25 Dec the shot answer starts from the suggested one, so none of these shares is an accuracy of the suggestions and
    none validates anything. Counts with Wilson 95% intervals; a question is compared only on rows where both sides hold it:
      closeout_yes_no  owner's yes / no against "the row was suggested as a closeout"; a row whose suggestion is known to
                       be "not_seen" made no call and is left out and counted. Where the suggestion's kind is not in
                       the export (other shots answered since the page change) a "not_seen" cannot be told from a
                       contest or an open shot, and the row is compared as "not suggested as a closeout".
      three_way        closeout / already_there / open on both sides (rows where he gave a three-way label and the
                       suggestion's kind is known and is not "not_seen"); the rest is counted as not comparable
      shot             both hold a shot value. On rows answered since the page change his value STARTS as the suggested
                       one and differs only where he pressed the other button, so agreement there is the default, not a
                       finding; those rows are counted (n_owner_value_started_from_the_suggestion).
      defender_number  he typed one and one was suggested. A suggested number he left untouched is not stored by the page,
                       so the rows where he accepted it silently are missing and this share reads low."""
    yn = [(x["answer"]["closeout"], x["suggestion"]["says_closeout"]) for x in rows if x["suggestion"]["kind"] != "not_seen"]
    tw = [(x["answer"]["label"], x["suggestion"]["label"]) for x in rows if x["answer"]["label"] in events.CALLS and x["suggestion"]["label"] in events.CALLS]
    shr = [x for x in rows if isinstance(x["answer"]["shot"], bool) and isinstance(x["suggestion"]["shot"], bool)]
    sh = [(x["answer"]["shot"], x["suggestion"]["shot"]) for x in shr]
    df = [(x["answer"]["defender"], x["suggestion"]["defender"]) for x in rows if x["answer"]["defender"] and x["suggestion"]["defender"]]
    table: dict = {}
    for x in rows:
        t = table.setdefault(_kind_name(x["suggestion"]), {}); t[x["answer"]["label"]] = t.get(x["answer"]["label"], 0) + 1
    def cmp(pairs):
        return _share(sum(p == q for p, q in pairs), len(pairs))
    return {"note": "Description only: the owner answered with the suggestion in view, on rows he chose; not an accuracy of the suggestions, nothing is validated by it.",
            "caveats": ["shot: on rows answered since the page change the owner's value starts as the suggested one; agreement there is the default, not a finding.",
                        "defender_number: only rows where he typed a number; a suggested number he left untouched is not stored, so this share reads low.",
                        "closeout_yes_no: where the suggestion's kind is not in the export, a 'not seen' suggestion is compared as 'not suggested as a closeout'."],
            "closeout_yes_no": {**cmp(yn), "n_suggestion_not_seen_left_out": len(rows) - len(yn)},
            "three_way": {**cmp(tw), "n_not_comparable": len(rows) - len(tw)},
            "shot": {**cmp(sh), "n_owner_value_started_from_the_suggestion": sum(x["answer"]["shot_from"] == "shown_when_owner_answered" for x in shr)},
            "defender_number": cmp(df),
            "n_owner_label_by_suggestion_kind": {k: dict(sorted(v.items())) for k, v in sorted(table.items())}}


def _kind_name(suggestion: dict) -> str:
    return suggestion["kind"] or "other_shot_kind_not_in_export"


def from_closeout_review(export: dict, reg: Register, possessions: Callable[[str], dict], fps: float = FPS,
                         not_closeout_as: str | None = None, accept_unchanged_shot: bool = False) -> Converted:
    """The owner's answers on suggested closeouts and other shots: closeout_review_<game>.json, and when every attempt has
    a label the event code knows also closeout_attempts_<game>.json in the format of events.load_labels.

    A review row is "<game key>#NNN|cI" (the I-th suggested closeout of possession NNN, with or without a shot) or
    "<game key>#NNN|sM:SS" (a shot of the play-by-play, named by its clock). The label is the owner's answer alone
    (review_answer): yes -> "closeout"; no with a kind -> "already_there" or "open", the three-way label of record 05;
    a plain no -> "not_closeout", with no subtype invented; "unsure" is not a label and is left out. What the AI suggested
    (kind, three-way reading of the kind, shot, defender and player numbers) is copied under "suggestion" and decides
    nothing; a suggested player that is not a number (a name) is not copied. agreement() of the two is added as a description.
    The row's time is the suggested moment, read from stills: it is kept under "anchor" as a time to look at, not as an answer.

    Shot question. The attempts file holds field-goal attempts only (record 05 leaves closeouts without a shot out). The
    shot answer is the row's own boolean "shot" and nothing else decides it by default:
      - row answered since the page change (review_answer format "kind_recorded"): the page stored the shot state it showed
        when he answered, so the value is taken as his ("shown_when_owner_answered"); no switch is needed.
      - row answered before: "shot" exists only if he pressed a shot button ("owner").
    Taking a boolean "shot" is safe in both formats because only the page writes it, from his session, and never copies
    suggested_shot into it except at the moment he answers with it in view; the format (the VALUE of "kind", see
    review_answer) only names where the value came from and what a missing one means. Without a "shot": a play-by-play shot
    row is an attempt ("play_by_play_shot_row"); a suggested closeout is NOT an attempt unless accept_unchanged_shot, the
    switch for old exports, which takes suggested_shot for the shot question only (never for the label) and says so.

    Attempts file. events.load_labels knows closeout / already_there / open (and not_seen), not "not_closeout". So the file
    is written when every attempt of the game has a three-way label, or when not_closeout_as ("already_there" or "open")
    names the label a plain no is written as (the score treats both the same; the file counts the stand-ins). Otherwise
    it is not written and the plain no's are counted under attempts_file_not_written_plain_no_without_stand_in."""
    if export.get("schema") != REVIEW:
        raise LabelRefused(f"not a {REVIEW} export")
    if not_closeout_as not in (None, *NO_KINDS):
        raise ValueError("not_closeout_as must be 'already_there' or 'open'")
    tally = _Tally(REVIEW, export.get("exported")); poss_of: dict[str, dict] = {}; rows_of: dict[str, list] = {}
    rows = export.get("rows") or []
    if not isinstance(rows, list):
        raise LabelRefused(f"malformed {REVIEW} export: 'rows' must be a list; nothing is converted")
    ids = Counter(r["id"] for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str))
    unsure_of: Counter = Counter()
    for r in rows:
        m = re.fullmatch(r"(.+)#(\d+)\|((c\d+)|(s\d+:\d\d))", r.get("id", "")) if isinstance(r, dict) and isinstance(r.get("id"), str) else None
        code, grow = tally.game(reg, m.group(1) if m else None); grow["rows_in_export"]["review_rows"] += 1
        if code is None:
            continue
        ra = review_answer(r)
        if ids[r["id"]] > 1 or ra is None:
            tally.left_out["row_malformed_or_repeated"] += 1; continue
        if ra["label"] is None:
            tally.left_out["answer_unsure_is_not_a_label"] += 1; unsure_of[code] += 1; continue
        key, num, suffix = m.group(1), m.group(2), m.group(3)
        if code not in poss_of:
            poss_of[code] = possessions(key)
        p = poss_of[code].get(f"{key}#{num}")
        at = locate(p, r.get("clip_t"), fps) if p is not None else None
        if at is None:
            tally.left_out["row_possession_unknown_or_time_outside_clip"] += 1; continue
        own_shot = r.get("shot") if isinstance(r.get("shot"), bool) else None
        shot_from = None if own_shot is None else "shown_when_owner_answered" if ra["format"] == "kind_recorded" else "owner"
        if own_shot is not None:
            attempt, src = own_shot, shot_from
        elif suffix.startswith("s"):
            attempt, src = True, "play_by_play_shot_row"
        elif accept_unchanged_shot and isinstance(r.get("suggested_shot"), bool):
            attempt, src = r["suggested_shot"], "suggestion_left_unchanged_by_owner"
        else:
            attempt, src = None, "not_answered"
        s_player = _num(r.get("suggested_player"))
        rows_of.setdefault(code, []).append({
            "row": f"{num}|{suffix}", "attempt": f"{num}-{suffix}", "possession": num, "answered": ra["format"],
            "answer": {"closeout": ra["label"] == "closeout", "label": ra["label"], "shot": own_shot, "shot_from": shot_from,
                       "defender": _num(r.get("d")), "player": _num(r.get("o"))},
            "is_field_goal_attempt": attempt, "is_field_goal_attempt_from": src,
            "suggestion": {"kind": ra["suggestion_kind"], "kind_from": ra["suggestion_kind_from"], "says_closeout": ra["suggestion_kind"] == "suggested",
                           "label": SUGGESTED_LABEL.get(ra["suggestion_kind"]), "shot": r.get("suggested_shot") if isinstance(r.get("suggested_shot"), bool) else None, "defender": _num(r.get("suggested_defender")),
                           "player": s_player if s_player and re.fullmatch(r"\d{1,2}", s_player) else None},
            "anchor": {**at, "from": "suggested moment read from stills; a time to look at, not an owner answer"}})
        grow["labels_written"]["closeout_answers"] += 1
    res = Converted(); agree: dict[str, dict] = {}
    for code, rs in sorted(rows_of.items()):
        rs.sort(key=lambda x: (x["possession"], x["anchor"]["clip_t"]))
        n_unknown = sum(x["is_field_goal_attempt"] is None for x in rs)
        # Which rows the owner answered is itself a selection: the page opens on the suggested closeouts only.
        coverage = {"n_answers_by_suggestion_kind": dict(sorted(Counter(_kind_name(x["suggestion"]) for x in rs).items())), "n_unsure_left_out": unsure_of[code],
                    "note": "Only rows the owner answered are here; the export does not say how many attempts the game has. Record 05 scores against a "
                            "label for every attempt: if mostly suggested closeouts were answered, the set was selected by the suggestion, and "
                            "precision or recall on it is not the record's."}
        agree[code] = agreement(rs)
        res.files[f"closeout_review_{code}.json"] = {**_head("closeout_review", code, export, fps), "coverage": coverage, "rows": rs,
                                                     "n_closeout_yes": sum(x["answer"]["closeout"] for x in rs), "n_closeout_no": sum(not x["answer"]["closeout"] for x in rs),
                                                     "n_answers_by_label": dict(sorted(Counter(x["answer"]["label"] for x in rs).items())),
                                                     "n_answers_by_page_format": dict(sorted(Counter(x["answered"] for x in rs).items())),
                                                     "n_shot_question_not_answered": n_unknown, "owner_vs_suggestion": agree[code]}
        attempts = [x for x in rs if x["is_field_goal_attempt"]]
        tally.left_out["answer_outside_attempts_file_no_shot"] += sum(x["is_field_goal_attempt"] is False for x in rs)
        tally.left_out["answer_outside_attempts_file_shot_not_answered"] += n_unknown
        n_plain = sum(x["answer"]["label"] == NOT_CLOSEOUT for x in attempts)
        if n_plain and not not_closeout_as:
            tally.left_out["attempts_file_not_written_plain_no_without_stand_in"] += n_plain
        elif attempts:
            stand_in = (f"{n_plain} plain 'no' answers are written as '{not_closeout_as}', which stands for 'not a closeout' and does not say more. " if n_plain else
                        "Every 'no' here says which: already_there or open, as the owner answered. ")
            res.files[f"closeout_attempts_{code}.json"] = {
                "game": code, "confirmed_by_owner": True, "schema": OUT_SCHEMA, "kind": "closeout_attempts", "source": {"schema": REVIEW, "exported": export.get("exported")},
                "note": stand_in + "'unsure' rows are left out. Attempt ids are the review rows (possession-row), not the ids of an older anchors file.",
                "coverage": {**coverage, "n_attempts_by_suggestion_kind": dict(sorted(Counter(_kind_name(x["suggestion"]) for x in attempts).items()))},
                "n_plain_no_written_as_stand_in": n_plain, "plain_no_stand_in": not_closeout_as if n_plain else None,
                "n_attempts_by_owner_label": dict(sorted(Counter(x["answer"]["label"] for x in attempts).items())),
                "n_attempts_by_shot_source": dict(sorted(Counter(x["is_field_goal_attempt_from"] for x in attempts).items())),
                "shot_question_taken_from_unchanged_suggestion": bool(accept_unchanged_shot and any(x["is_field_goal_attempt_from"].startswith("suggestion") for x in attempts)),
                "attempts": [{"attempt": x["attempt"], "label": not_closeout_as if x["answer"]["label"] == NOT_CLOSEOUT else x["answer"]["label"]} for x in attempts]}
            tally.games[code]["labels_written"]["closeout_attempts"] += len(attempts)
    tally.left_out = Counter({k: v for k, v in tally.left_out.items() if v})
    res.report = tally.report()
    res.report["owner_vs_suggestion"] = agree          # per game code; a description only, see agreement()
    return res


def anchors_in_clip(review_file: dict, clip_start_s: float, n_frames: int, fps: float | None = None) -> dict:
    """Anchors for tools/vision/closeout_eval.py ({"game", "anchors": [{"attempt", "possession", "frame"}]}) from a
    closeout_review label file: the field-goal attempts whose anchor lies inside a tracked clip that starts at clip_start_s
    (recording seconds) and has n_frames frames. Frames are of that clip. The attempt ids match the attempts file."""
    if review_file.get("kind") != "closeout_review":
        raise LabelRefused("not a closeout_review label file")
    game = events.require_training(review_file.get("game")); fps = fps or review_file.get("fps") or FPS; out = []
    for x in review_file["rows"]:
        f = recording_to_frame(x["anchor"]["recording_s"], fps, clip_start_s, n_frames) if x["is_field_goal_attempt"] else None
        if f is not None:
            out.append({"attempt": x["attempt"], "possession": x["possession"], "frame": f})
    return {"game": game, "anchors": out}


# ------------------------------------------------------------------------------------------------- (c) court truth
def from_court_truth(export: dict, reg: Register) -> Converted:
    """Clicked court landmarks per training game: court_truth_<game>.json.

    A frame is "<game code>_<n>" with "pts" {landmark: [x, y] image pixels}, the basket side in view, the view class and
    "bad" (the owner's answer that the still is not usable: kept as such, with no points). Each point carries the court
    metres of the export's own landmark table (x across the court with the near sideline positive, y from the rim of the
    basket in view). A frame is left out when its name and game disagree, or when it is neither marked unusable nor has
    a point; a point with an unknown name or without two finite pixel numbers is left out alone."""
    if export.get("schema") != COURT:
        raise LabelRefused(f"not a {COURT} export")
    frames = export.get("frames") or []; lm = export.get("landmarks") or {}
    if not isinstance(frames, list) or not isinstance(lm, dict):
        raise LabelRefused(f"malformed {COURT} export: 'frames' must be a list and 'landmarks' a mapping; nothing is converted")
    lm = {k: v for k, v in lm.items() if isinstance(v, dict) and _is_num(v.get("x_m")) and _is_num(v.get("y_from_rim_m"))}  # a landmark without metres is unknown
    tally = _Tally(COURT, export.get("exported")); out: dict[str, dict] = {}; seen: set[str] = set()
    for f in frames:
        game = f.get("game") if isinstance(f, dict) else None
        code, row = tally.game(reg, code=game if isinstance(game, str) else ""); row["rows_in_export"]["frames"] += 1
        if code is None:
            continue
        name = f.get("name")
        if not isinstance(name, str) or not re.fullmatch(re.escape(code) + r"_\d+", name) or name in seen:
            tally.left_out["frame_name_malformed_repeated_or_of_another_game"] += 1; continue
        seen.add(name); pts = {}
        for k, v in (f.get("pts") if isinstance(f.get("pts"), dict) else {}).items():
            good = k in lm and isinstance(v, (list, tuple)) and len(v) == 2 and all(_is_num(z) for z in v)
            if good:
                pts[k] = {"image_px": [float(v[0]), float(v[1])], "court_m": [lm[k]["x_m"], lm[k]["y_from_rim_m"]]}
            else:
                tally.left_out["point_unknown_name_or_not_two_numbers"] += 1
        usable = not f.get("bad")
        if usable and not pts:
            tally.left_out["frame_without_an_answer"] += 1; continue
        g = out.setdefault(code, {**_head("court_truth", code, export), "court_frame": "x across the court, near sideline positive; y from the rim of the basket in view; metres",
                                  "frames": []})
        g["frames"].append({"frame": name, "usable": usable, "basket_side_in_view": f.get("side"), "view": f.get("view"), "points": pts if usable else {}})
        row["labels_written"]["frames_with_points" if usable else "frames_marked_not_usable"] += 1
        row["labels_written"]["points"] += len(pts) if usable else 0
    res = Converted(report=tally.report())
    for code, g in sorted(out.items()):
        g["frames"].sort(key=lambda r: r["frame"]); res.files[f"court_truth_{code}.json"] = g
    return res


# ------------------------------------------------------------------------------------------------- entry and writing
def convert(export: dict, reg: Register, possessions: Callable[[str], dict] | None = None, fps: float = FPS,
            not_closeout_as: str | None = None, accept_unchanged_shot: bool = False) -> Converted:
    """Dispatch on the export's schema. possessions(game key) gives {possession id: {"segs", "clock"}}; by default the
    tagger's private data file, read for training games only."""
    if not isinstance(export, dict):
        raise LabelRefused("not an export")
    possessions = possessions or (lambda key: load_possessions(POSSESSIONS, key, reg))
    schema = export.get("schema")
    if schema == SCREENS:
        return from_screen_tags(export, reg, possessions, fps)
    if schema == REVIEW:
        return from_closeout_review(export, reg, possessions, fps, not_closeout_as, accept_unchanged_shot)
    if schema == COURT:
        return from_court_truth(export, reg)
    raise LabelRefused(f"unknown export schema {schema!r}; known: {SCREENS}, {REVIEW}, {COURT}")


def _inside(path: Path, root: Path) -> bool:
    """True when path is root or lies under it. Existing folders are compared by file identity, not by spelling: on a
    case-insensitive disk another spelling of the same folder is the same folder."""
    path, root = Path(path).expanduser().resolve(), Path(root).expanduser().resolve()
    for p in (path, *path.parents):
        if p == root:
            return True
        try:
            if os.path.samefile(p, root):
                return True
        except OSError:
            pass                        # one of the two does not exist: not the same folder
    return False


def write_private(files: dict[str, dict], out_dir: str | Path = OUT_DIR) -> list[Path]:
    """Write label files and return their paths. The folder must lie under the private folder (PRIVATE_ROOT) and outside the
    repository (LabelRefused otherwise), and every file must be of a training game. Nothing is written when `files` is
    empty; the folder is not even created."""
    out_dir = Path(out_dir).expanduser().resolve()
    if _inside(out_dir, REPO):
        raise LabelRefused("label files are private: the output folder is inside the repository, nothing is written")
    if not _inside(out_dir, PRIVATE_ROOT):
        raise LabelRefused("label files are private: the output folder is outside the private folder, nothing is written")
    for name, f in files.items():
        events.require_training(f.get("game"))
        if Path(name).name != name or not name.endswith(".json"):
            raise LabelRefused(f"bad label file name {name!r}")
    paths = []
    if files:
        out_dir.mkdir(parents=True, exist_ok=True)
    for name, f in sorted(files.items()):
        p = out_dir / name; p.write_text(json.dumps(f, indent=1) + "\n"); paths.append(p)
    return paths
