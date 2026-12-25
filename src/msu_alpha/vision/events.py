"""Event detection at play-by-play anchors (decision record results/vision/decisions/05-event-detection.md). First event: closeouts.

At a field-goal attempt the call is one of three (closeout, defender already there, open) or an explicit abstention. It reads
only court positions (metres) of the shooter and of the opposing players in a window that ends just after the anchor:
  min gap    = smallest distance from the shooter to the nearest defender anywhere in the window. Anchors come from stills at
               1.5 fps and may be 0.5 s off, so no release frame is assumed.
  gap closed = largest nearest-defender distance before that minimum, minus the minimum. A displacement in metres: a standing
               player reads up to 1 m/s of false speed here, while position scatter is centimetres.
Two numbers are fitted later, on G30 only (Rule: gap closed, window length). Every other constant below is fixed in advance
and never fitted. The call abstains whenever the window cannot be trusted (registration or a track breaks, the shooter's team
is unknown, or a broken defender track could change the answer); an abstention is reported, never guessed.

Labels are read only for training games (G30-G36, G38) and only when the owner confirmed them: load_labels refuses every other
file whole. AI suggestions are not labels and never score anything. Positions only: no face, skin, hair or appearance cue.

Label classes. The owner's answer is closeout, already_there or open (the three-way label), or "not_closeout" for a plain
"no" that says no more. A not_closeout attempt is a negative for the binary lines (precision, recall, F1 against "always
closeout", closeout rate among abstained) and is left out of the three-way table, with its counts reported beside it.
Reading it is a named setting (not_closeout="negative"); the default ("refuse") is the behaviour of 25 Dec 2026: a file that
holds one is refused whole. "unsure" is never a label.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import court

TRAINING_GAMES = frozenset({"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"})  # development training games; nothing else is read
CALLS = ("closeout", "already_there", "open")
ABSTAIN = "abstain"
LABELS = CALLS + ("not_seen",)  # not_seen: the owner could not judge the attempt; it is counted and left out of the score
NOT_CLOSEOUT = "not_closeout"   # a plain "no": not a closeout, and which of already_there / open is not said (labels.NOT_CLOSEOUT)
NOT_CLOSEOUT_SETTINGS = ("refuse", "negative")  # refuse: a file holding the label is refused whole (the default, as on 25 Dec 2026);
                                                # negative: it is read, scores as "not a closeout" and stays out of the three-way table
ATTEMPTS_KIND, REVIEW_KIND = "closeout_attempts", "closeout_review"   # the two label files the bridge (labels.py) writes for closeouts
TEAMS = ("team_a", "team_b")

FPS = 30.0
CONTEST_M = 2.0        # a defender within this distance contests the shot (config/movement_grammar/defense.yaml: closeout ends at <= 2.0 m); fixed
ANCHOR_SLACK_S = 0.5   # the window runs this far past the anchor, the assumed anchor error; fixed
MAX_HOLE_S = 0.5       # "through the window": no run of missing frames longer than this, window ends included; fixed
MIN_COVERAGE = 0.8     # and at least this share of the window's frames present; fixed
MEDIAN_K = 5           # frames of the running median on each shooter-defender distance (one bad frame cannot set a minimum or a maximum)
FLOOR_MARGIN_M = 1.5   # a foot point farther than this outside the lines is a registration or box error, not a position (as in params.py)

# Acceptance lines of the record. All must hold on the one frozen scoring run.
LINES = {"evaluable_share_min": 0.60, "precision_min": 0.75, "recall_min": 0.70, "f1_margin_over_always_closeout_min": 0.10,
         "abstained_vs_evaluable_closeout_rate_max_diff": 0.15}


class LabelRefused(ValueError):
    """A label file or game that must not be read (not a training game, not owner-confirmed, or malformed)."""


@dataclass(frozen=True)
class Rule:
    """The two fitted numbers. No default on purpose: an unfitted rule is passed explicitly and named as such."""
    gap_closed_m: float  # a contested shot is a closeout when the nearest-defender gap shrank by at least this much before its minimum
    window_s: float      # the window starts this long before the anchor


@dataclass(frozen=True)
class Call:
    call: str                        # one of CALLS, or ABSTAIN
    reason: str = ""                 # why it abstained; empty otherwise
    min_gap_m: float | None = None
    gap_closed_m: float | None = None


def _through(valid: np.ndarray, fps: float = FPS) -> bool:
    """True when a per-frame presence flag holds through the window: enough frames and no long hole (leading and trailing holes count)."""
    valid = np.asarray(valid, bool)
    if not len(valid) or valid.mean() < MIN_COVERAGE:
        return False
    edges = np.flatnonzero(np.diff(np.r_[True, valid, True].astype(int)))  # hole starts and ends, in pairs
    return not len(edges) or int((edges[1::2] - edges[::2]).max()) <= round(MAX_HOLE_S * fps)


def _median_filter(x: np.ndarray, k: int = MEDIAN_K) -> np.ndarray:
    """Running median that ignores nan; nan where fewer than half of the k frames have a value."""
    w = np.lib.stride_tricks.sliding_window_view(np.pad(np.asarray(x, float), k // 2, constant_values=np.nan), k)
    ok = np.isfinite(w).sum(1) > k // 2
    out = np.full(len(w), np.nan)
    out[ok] = np.nanmedian(w[ok], axis=1)
    return out


def _bridge(x: np.ndarray) -> np.ndarray:
    """Fill nan by linear interpolation over time, holding the first and last value at the ends; all nan stays nan."""
    ok = np.isfinite(x)
    return np.interp(np.arange(len(x)), np.flatnonzero(ok), x[ok]) if ok.any() else x


def _arrays(shooter, opponents, registered) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """shooter (T, 2), opponents (D, T, 2) and registered (T,) as arrays; ValueError when the window is empty or the lengths disagree
    (a silent mismatch would make a call on the wrong frames)."""
    shooter, registered = np.asarray(shooter, float), np.asarray(registered, bool)
    opponents = np.asarray(opponents, float); opponents = opponents if opponents.size else np.zeros((0, len(shooter), 2))
    if not len(shooter) or shooter.shape != (len(shooter), 2) or registered.shape != (len(shooter),) or opponents.shape[1:] != shooter.shape:
        raise ValueError(f"window arrays disagree or are empty: shooter {shooter.shape}, opponents {opponents.shape}, registered {registered.shape}")
    return shooter, opponents, registered


def _gaps(shooter: np.ndarray, opponents: np.ndarray, fps: float):
    """(nearest gap per frame over the defenders tracked through the window, raw distances (D, T), eligible flags (D,)).
    Each such defender's distance is bridged over its short holes first. Otherwise the nearest gap would jump to the next defender
    for the length of a hole and back, and a guarded shooter would read as a closed gap."""
    dist = np.linalg.norm(opponents - shooter[None], axis=2)
    eligible = np.array([_through(np.isfinite(d), fps) for d in opponents[:, :, 0]], bool)
    near = np.array([_bridge(_median_filter(d)) for d in dist[eligible]]).min(0) if eligible.any() else np.full(len(shooter), np.nan)
    return near, dist, eligible


def window_status(shooter: np.ndarray, opponents: np.ndarray, registered: np.ndarray, fps: float = FPS) -> str:
    """Why this window cannot be called, or "" when it can. It does not depend on the fitted gap number.
    shooter (T, 2) and opponents (D, T, 2) are court metres with nan where a player has no position; registered (T,) flags frames
    with a court registration. Reasons, in order: registration_broken, shooter_track_broken, no_defender_tracked (no opponent is
    tracked through the window, so "open" cannot be told from lost tracks), defender_track_broken (an opponent seen only in part
    of the window stands within CONTEST_M of the shooter while no fully tracked defender does: it could change the call)."""
    shooter, opponents, registered = _arrays(shooter, opponents, registered)
    if not _through(registered, fps):
        return "registration_broken"
    if not _through(np.isfinite(shooter).all(1), fps):
        return "shooter_track_broken"
    near, dist, eligible = _gaps(shooter, opponents, fps)
    if not eligible.any():
        return "no_defender_tracked"
    with np.errstate(invalid="ignore"):
        uncovered = ~(near <= CONTEST_M)  # frames where no fully tracked defender is known to be close
        if (dist[~eligible][:, uncovered] <= CONTEST_M).any():
            return "defender_track_broken"
    return ""


def closeout_call(shooter: np.ndarray, opponents: np.ndarray, registered: np.ndarray, rule: Rule, fps: float = FPS) -> Call:
    """The three-way call for one window (arrays as in window_status, cut to the window by the caller or by call_at_anchor).
    open: no defender comes within CONTEST_M. closeout: one does, and the nearest-defender gap shrank by at least
    rule.gap_closed_m before its minimum. already_there: one does and the gap did not shrink that much."""
    shooter, opponents, registered = _arrays(shooter, opponents, registered)
    reason = window_status(shooter, opponents, registered, fps)
    if reason:
        return Call(ABSTAIN, reason)
    near = _gaps(shooter, opponents, fps)[0]
    i = int(np.nanargmin(near)); lo = float(near[i]); closed = float(np.nanmax(near[:i + 1]) - lo)
    call = "open" if lo > CONTEST_M else "closeout" if closed >= rule.gap_closed_m else "already_there"
    return Call(call, "", round(lo, 2), round(closed, 2))


def positions(track_rows: list, Hs: np.ndarray, reg_ok: set[int]) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """Court positions per track from tracker rows [frame, track id, box xyxy, score]: {track id: (frames sorted, xy (n, 2))}.
    The ground point is the bottom centre of the box (the fallback of record 01) through the inverse of Hs[frame] (court to image).
    Frames outside reg_ok are dropped, and so are points off the floor: a missing frame is a hole the call can see."""
    c = court.court_block(); sx, e0, e1 = c["sideline_x_m"], c["end_line_y_m"], c["far_end_line_y_m"]
    by_t: dict[int, list] = {}; inv: dict[int, np.ndarray] = {}
    for f, tid, b, *_ in track_rows:
        if f in reg_ok:
            if f not in inv:
                inv[f] = np.linalg.inv(Hs[f])
            x, y = court.apply_h(inv[f], np.array([[(b[0] + b[2]) / 2, b[3]]], float))[0]
            if abs(x) <= sx + FLOOR_MARGIN_M and e0 - FLOOR_MARGIN_M <= y <= e1 + FLOOR_MARGIN_M:
                by_t.setdefault(int(tid), []).append((int(f), x, y))
    out = {}
    for tid, rows in by_t.items():
        a = np.array(sorted(rows)); out[tid] = (a[:, 0].astype(int), a[:, 1:])
    return out


def _window(frames: np.ndarray, xy: np.ndarray, lo: int, hi: int) -> np.ndarray:
    """Positions of one track on frames lo..hi inclusive, nan where it has none."""
    out = np.full((hi - lo + 1, 2), np.nan); m = (frames >= lo) & (frames <= hi)
    out[frames[m] - lo] = xy[m]
    return out


def _cut(anchor: int, shooter_id: int, pos: dict, teams: dict, reg_ok: set[int], window_s: float, n_frames: int, fps: float):
    """(reason, shooter, opponents, registered) for the window anchor - window_s .. anchor + ANCHOR_SLACK_S; arrays are None with a reason."""
    lo, hi = anchor - round(window_s * fps), anchor + round(ANCHOR_SLACK_S * fps)
    if lo < 0 or hi >= n_frames:
        return "window_outside_clip", None, None, None
    side = teams.get(shooter_id)
    if side not in TEAMS:
        return "shooter_team_unknown", None, None, None
    if shooter_id not in pos:
        return "shooter_track_broken", None, None, None
    opp = [_window(*pos[t], lo, hi) for t in sorted(pos) if teams.get(t) in TEAMS and teams[t] != side]
    opp = np.array([o for o in opp if np.isfinite(o).any()]).reshape(-1, hi - lo + 1, 2)
    return "", _window(*pos[shooter_id], lo, hi), opp, np.array([f in reg_ok for f in range(lo, hi + 1)])


def status_at_anchor(anchor: int, shooter_id: int, pos: dict, teams: dict, reg_ok: set[int], window_s: float, n_frames: int, fps: float = FPS) -> str:
    """window_status for the window of one anchor frame and one shooter track, plus window_outside_clip and shooter_team_unknown.
    pos is positions(); teams = {track id: "team_a" | "team_b" | anything else}; defenders are the tracks of the other team."""
    reason, sh, opp, reg = _cut(anchor, shooter_id, pos, teams, reg_ok, window_s, n_frames, fps)
    return reason or window_status(sh, opp, reg, fps)


def call_at_anchor(anchor: int, shooter_id: int, pos: dict, teams: dict, reg_ok: set[int], rule: Rule, n_frames: int, fps: float = FPS) -> Call:
    """closeout_call for the window of one anchor frame and one shooter track (the shooter is an oracle input: one click per window)."""
    reason, sh, opp, reg = _cut(anchor, shooter_id, pos, teams, reg_ok, rule.window_s, n_frames, fps)
    return Call(ABSTAIN, reason) if reason else closeout_call(sh, opp, reg, rule, fps)


def window_registered(anchor: int, reg_ok: set[int], window_s: float, n_frames: int, fps: float = FPS) -> bool:
    """True when the window of this anchor lies inside the clip and is registered through (the first thing every call needs)."""
    lo, hi = anchor - round(window_s * fps), anchor + round(ANCHOR_SLACK_S * fps)
    return lo >= 0 and hi < n_frames and _through(np.array([f in reg_ok for f in range(lo, hi + 1)]), fps)


def shooter_candidates(anchor: int, pos: dict, teams: dict, fps: float = FPS) -> list[int]:
    """Tracks of either team with a position within ANCHOR_SLACK_S of the anchor: who the shooter could be when no click exists."""
    k = round(ANCHOR_SLACK_S * fps)
    return [t for t in sorted(pos) if teams.get(t) in TEAMS and ((pos[t][0] >= anchor - k) & (pos[t][0] <= anchor + k)).any()]


def require_training(game: object) -> str:
    """The game code if it is a development training game; LabelRefused otherwise (holdout, gold, interim, a name, nothing)."""
    if not isinstance(game, str) or game not in TRAINING_GAMES:
        raise LabelRefused(f"game {game!r} is not a training game ({', '.join(sorted(TRAINING_GAMES))}); nothing is read")
    return game


@dataclass(frozen=True)
class LabelFile:
    """One owner-confirmed closeout label file of a training game, as read_label_file returns it. counts holds numbers only."""
    game: str
    labels: dict[str, str]   # {attempt id: label}; field-goal attempts only
    kind: str                # ATTEMPTS_KIND or REVIEW_KIND
    not_closeout: str        # the setting it was read with
    counts: dict


def _read_labels(path: str | Path, not_closeout: str, review_ok: bool) -> LabelFile:
    """The one reader behind load_labels and read_label_file; every refusal is of the whole file."""
    if not_closeout not in NOT_CLOSEOUT_SETTINGS:
        raise ValueError(f"not_closeout must be one of {NOT_CLOSEOUT_SETTINGS}, not {not_closeout!r}")
    try:
        d = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise LabelRefused(f"{path}: not a readable JSON file ({e})") from e
    if not isinstance(d, dict):
        raise LabelRefused(f"{path}: not a label file")
    game = require_training(d.get("game"))
    if d.get("confirmed_by_owner") is not True:
        raise LabelRefused(f"{path}: not confirmed by the owner; suggestions are not labels and score nothing")
    review = review_ok and d.get("kind") == REVIEW_KIND
    rows = d.get("rows" if review else "attempts")
    if not isinstance(rows, list) or not rows:
        raise LabelRefused(f"{path}: no attempts")
    known = (CALLS if review else LABELS) + (NOT_CLOSEOUT,)   # "not_seen" is not an answer of the review page
    out: dict[str, str] = {}; seen: set[str] = set(); n_no_shot = n_shot_unknown = 0
    for r in rows:
        label = None; shown = repr(r)
        if isinstance(r, dict):
            label = (r["answer"].get("label") if isinstance(r.get("answer"), dict) else None) if review else r.get("label")
            shown = repr({k: r.get(k) for k in ("attempt", "answer", "is_field_goal_attempt")}) if review else shown   # a review row is long: only what is read
        if not isinstance(r, dict) or not isinstance(r.get("attempt"), str) or not isinstance(label, str) or label not in known:
            raise LabelRefused(f"{path}: malformed row {shown}")
        if review and "closeout" in r["answer"] and r["answer"]["closeout"] is not (label == "closeout"):   # the bridge writes both; they must say the same
            raise LabelRefused(f"{path}: malformed row {shown}: answer.closeout contradicts answer.label")
        if label == NOT_CLOSEOUT and not_closeout == "refuse":
            raise LabelRefused(f"{path}: malformed row {shown}: the label {NOT_CLOSEOUT!r} is read only with not_closeout='negative'")
        if r.get("game", game) != game:
            raise LabelRefused(f"{path}: row {r['attempt']} is of game {r['game']!r}, not {game}")
        if r["attempt"] in seen:
            raise LabelRefused(f"{path}: attempt {r['attempt']} is labelled twice")
        seen.add(r["attempt"])
        if review:
            shot = r.get("is_field_goal_attempt")
            if not (shot is None or isinstance(shot, bool)):
                raise LabelRefused(f"{path}: malformed row {shown}")
            if not shot:                # a closeout without a shot is outside record 05; an unanswered shot question is not an attempt
                n_no_shot += shot is False; n_shot_unknown += shot is None; continue
        out[r["attempt"]] = label
    if not out:
        raise LabelRefused(f"{path}: no attempts")
    n_stand, stand = (0, None) if review else (d.get("n_plain_no_written_as_stand_in", 0), d.get("plain_no_stand_in"))
    if not review_ok:
        n_stand, stand = 0, None        # load_labels never read the two fields and still does not
    elif not isinstance(n_stand, int) or isinstance(n_stand, bool) or n_stand < 0 or stand not in (None, "already_there", "open") \
            or (n_stand > 0) != (stand is not None) or (stand is not None and sum(l == stand for l in out.values()) < n_stand):
        raise LabelRefused(f"{path}: the stand-in count for plain 'no' answers contradicts the file")
    by_label = {l: sum(v == l for v in out.values()) for l in LABELS + (NOT_CLOSEOUT,)}
    return LabelFile(game, out, REVIEW_KIND if review else ATTEMPTS_KIND, not_closeout,
                     {"n_rows_in_file": len(rows), "n_attempts": len(out), "n_attempts_by_label": by_label,
                      "n_rows_left_out_no_shot": n_no_shot, "n_rows_left_out_shot_question_not_answered": n_shot_unknown,
                      "n_plain_no_written_as_stand_in": n_stand, "plain_no_stand_in": stand})


def load_labels(path: str | Path, not_closeout: str = "refuse") -> tuple[str, dict[str, str]]:
    """(game code, {attempt id: label}) from an owner-confirmed closeout label file of a training game.
    File: {"game": "G30", "confirmed_by_owner": true, "attempts": [{"attempt": "022-1", "label": "closeout"}, ...]}, labels from
    LABELS. The whole file is refused (LabelRefused) when the game is not a training game, when any row names another game, when
    the owner has not confirmed it (AI suggestions are not labels), or when a row is malformed or repeated.
    not_closeout: "refuse" (default, unchanged) also refuses a file that holds the label "not_closeout"; "negative" reads it
    (score counts it as a non-closeout and keeps it out of the three-way table). No other check depends on the setting."""
    f = _read_labels(path, not_closeout, review_ok=False)
    return f.game, f.labels


def read_label_file(path: str | Path, not_closeout: str = "refuse") -> LabelFile:
    """load_labels with the file's own counts, for either closeout label file the bridge (labels.py) writes. Fields read:
      closeout_attempts_<game>.json  game, confirmed_by_owner, attempts[].attempt, attempts[].label (and attempts[].game if a row
                                     has one), n_plain_no_written_as_stand_in, plain_no_stand_in. A stand-in is a plain "no" the
                                     bridge wrote as already_there or open: such rows cannot be told from real ones, so the count
                                     is carried to the report (the three-way table holds them).
      closeout_review_<game>.json    (kind "closeout_review") game, confirmed_by_owner, rows[].attempt, rows[].answer.label,
                                     rows[].is_field_goal_attempt, and rows[].answer.closeout only to refuse a row where it
                                     contradicts the label. Only rows with is_field_goal_attempt true are attempts (the
                                     bridge's own rule for its attempts file); the others are counted. A plain "no" is
                                     "not_closeout" here, never a stand-in.
    The guard is that of load_labels in both: training game, owner-confirmed, no malformed or repeated row, no row of another game."""
    return _read_labels(path, not_closeout, review_ok=True)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """Wilson score interval (95% by default) for k successes in n; None when n is 0."""
    if n <= 0:
        return None
    p = k / n; d = 1 + z * z / n; mid = (p + z * z / (2 * n)) / d; half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, float(mid - half)), min(1.0, float(mid + half))


def _stats(call: np.ndarray, label: np.ndarray) -> dict:
    """Point values of the acceptance quantities; call codes: 0 abstain, 1 closeout, 2 other call; label: True = closeout. None where undefined."""
    ev = call > 0; pos = call == 1; tp = int((pos & label).sum()); n_pos, n_true, n_ev, n_ab = int(pos.sum()), int((label & ev).sum()), int(ev.sum()), int((~ev).sum())
    p = tp / n_pos if n_pos else None; r = tp / n_true if n_true else None
    f1 = None if p is None or r is None else (2 * p * r / (p + r) if p + r else 0.0)
    base = n_true / n_ev if n_ev else None; always = None if not base else 2 * base / (1 + base)  # F1 of calling every evaluable attempt a closeout
    ab = int(label[~ev].sum()) / n_ab if n_ab else None
    return {"evaluable_share": n_ev / len(call) if len(call) else None, "precision": p, "recall": r, "f1": f1, "always_closeout_f1": always,
            "f1_margin": None if f1 is None or always is None else f1 - always, "closeout_rate_evaluable": base, "closeout_rate_abstained": ab,
            "rate_diff": None if ab is None or base is None else ab - base, "_k": (tp, n_pos, n_true, n_ev, n_ab, int(label[~ev].sum()))}


def score(calls: dict[str, str], labels: dict[str, str], n_boot: int = 2000, seed: int = 0) -> dict:
    """Acceptance test of the record: calls {attempt id: call or "abstain"} against owner labels {attempt id: label}. Aggregates only.
    Every labelled attempt counts; one without a call counts as abstained, so leaving attempts out cannot help. not_seen labels are
    counted and left out. A not_closeout label (a plain "no") is a negative like already_there and open in every binary quantity
    (precision, recall, F1 and its margin, both closeout rates, the evaluable share) and is not in calls_by_label, the three-way
    table: its calls are counted in not_closeout_labels_by_call, so table + that = n_attempts_scored. already_there_vs_open says how
    often the call matches on attempts labelled and called one of the two. An unknown label is a ValueError. Shares carry Wilson 95% intervals; F1, its margin over "always closeout" and the abstained-minus-evaluable
    closeout rate carry percentile bootstrap intervals over attempts. passed is true only if every line holds on the point values;
    a quantity that cannot be computed fails its line, except the rate difference when nothing abstained (nothing was selected away)."""
    bad = {c for c in calls.values() if c not in CALLS + (ABSTAIN,)}
    if bad:
        raise ValueError(f"unknown calls {sorted(bad)}")
    bad = sorted({str(l) for l in labels.values() if not isinstance(l, str) or l not in LABELS + (NOT_CLOSEOUT,)})
    if bad:
        raise ValueError(f"unknown labels {bad}")
    ids = sorted(a for a, l in labels.items() if l in CALLS + (NOT_CLOSEOUT,))
    code = np.array([{"closeout": 1, ABSTAIN: 0}.get(calls.get(a, ABSTAIN), 2) for a in ids], int); lab = np.array([labels[a] == "closeout" for a in ids], bool)
    s = _stats(code, lab); tp, n_pos, n_true, n_ev, n_ab, ab_true = s.pop("_k")
    rng = np.random.default_rng(seed); boot = {k: [] for k in ("f1", "f1_margin", "rate_diff")}
    for _ in range(n_boot if ids else 0):
        j = rng.integers(0, len(ids), len(ids)); b = _stats(code[j], lab[j])
        for k in boot:
            if b[k] is not None:
                boot[k].append(b[k])
    def pct(k):
        return None if len(boot[k]) < 0.9 * max(1, n_boot) else [round(float(v), 3) for v in np.percentile(boot[k], [2.5, 97.5])]
    def rnd(v):
        return None if v is None else [round(x, 3) for x in v] if isinstance(v, tuple) else round(v, 3)
    L = LINES; diff = s["rate_diff"]
    lines = {"evaluable_share": s["evaluable_share"] is not None and s["evaluable_share"] >= L["evaluable_share_min"],
             "precision": s["precision"] is not None and s["precision"] >= L["precision_min"],
             "recall": s["recall"] is not None and s["recall"] >= L["recall_min"],
             "f1_margin": s["f1_margin"] is not None and s["f1_margin"] >= L["f1_margin_over_always_closeout_min"],
             "abstention_bias": (n_ab == 0 and n_ev > 0) or (diff is not None and abs(diff) <= L["abstained_vs_evaluable_closeout_rate_max_diff"])}
    table = {c: {l: 0 for l in CALLS} for c in CALLS + (ABSTAIN,)}; plain_no = {c: 0 for c in CALLS + (ABSTAIN,)}
    for a in ids:
        if labels[a] == NOT_CLOSEOUT:
            plain_no[calls.get(a, ABSTAIN)] += 1
        else:
            table[calls.get(a, ABSTAIN)][labels[a]] += 1
    two = CALLS[1:]; n_two = sum(table[c][l] for c in two for l in two); same = sum(table[c][c] for c in two)
    return {"n_attempts_scored": len(ids), "n_labelled_not_seen": sum(l == "not_seen" for l in labels.values()),
            "n_labelled_not_closeout": sum(plain_no.values()), "n_attempts_in_three_way_table": len(ids) - sum(plain_no.values()),
            "n_labelled_without_a_call_counted_as_abstained": sum(a not in calls for a in ids), "n_calls_without_a_label_ignored": sum(a not in labels for a in calls),
            "n_evaluable": n_ev, "n_abstained": n_ab, "n_closeout_labels_evaluable": n_true, "n_closeout_labels_abstained": ab_true, "n_closeout_calls": n_pos,
            "values": {k: rnd(v) for k, v in s.items()},
            "intervals_95": {"evaluable_share": rnd(wilson(n_ev, len(ids))), "precision": rnd(wilson(tp, n_pos)), "recall": rnd(wilson(tp, n_true)),
                             "closeout_rate_evaluable": rnd(wilson(n_true, n_ev)), "closeout_rate_abstained": rnd(wilson(ab_true, n_ab)),
                             "f1": pct("f1"), "f1_margin": pct("f1_margin"), "rate_diff": pct("rate_diff")},
            "interval_method": f"Wilson for shares; percentile bootstrap over attempts ({n_boot} draws, seed {seed}) for f1, f1_margin and rate_diff",
            "lines": L, "lines_met": lines, "passed": all(lines.values()), "calls_by_label": table,
            "not_closeout_labels_by_call": plain_no,
            "already_there_vs_open": {"n_labelled_and_called_one_of_the_two": n_two, "n_same": same, "share_same": rnd(same / n_two) if n_two else None,
                                      "interval_95": rnd(wilson(same, n_two))}}
