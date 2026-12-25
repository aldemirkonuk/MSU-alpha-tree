"""Jersey numbers on tracked boxes: crop geometry, read gating, the vote over a tracklet and the roster check.

Decision record 03: across shots only team plus jersey number, read twice, names a player. This module holds everything
of that rule that needs no recogniser and no video, so that it can be tested with known answers:

  torso_crop      where on a tracked box the number is looked for: the torso between shoulders and hips (from COCO-17
                  keypoints when they are confident, else fixed box fractions). The head is kept out by two lines: no
                  crop row above 18 percent of the box height, and none above the lowest confident head keypoint
                  (nose, eyes, ears) plus a margin. The second line needs a pose: a box without one (about 1 percent
                  of the crops on training G30) has only the first, which a raised arm or a bent body can defeat.
                  Front or back is unknown and does not matter: the same crop is read either way.
  occluded_share  how much of that crop another tracked box covers (depth is unknown, so any cover counts).
  ink_span        where the marks that differ from the kit colour sit across the crop, and whether they touch a side edge.
  letterbox       the crop padded to the recogniser's aspect ratio with its own border colour (no stretching of digits).
  decode_probs    greedy decoding of a recogniser's per-position character probabilities; confidence = the least of them,
                  the end-of-text position included (that one carries the doubt about one digit against two).
  is_confident    the gate on one read. A ONE-digit read is confident only when the crop is square-on by the pose
                  (shoulders wide against the torso height), the marks touch no side edge of the crop and nothing
                  covers the crop: a two-digit number that is partly hidden must not become a one-digit read. NOT
                  caught: a digit hidden by something that is no tracked box and reaches no side of the crop (the
                  player's own arm, the ball), seen that way twice with no weaker two-digit read in the tracklet.
  vote            a number is accepted for a tracklet only when at least two confident reads agree, a stated number of
                  frames apart, and no confident read disagrees; a one-digit number is also refused when any weaker
                  read of the same tracklet saw two digits containing it; a number that is not on the roster of the
                  tracklet's team is rejected.
  aggregate       shares with intervals, the disagreement rate inside a tracklet, numbers off the roster, and one
                  truth-free sign of a wrong name: two tracklets of one team with the same accepted number at once.

Every threshold below is a convention chosen before any real read, not a fitted value: no identity labels exist. A
number accepted here is "computable", not validated. Jersey numbers and kit colour only: no face, skin or hair cue.
Rosters and reads are loaded for development training games only (G30-G36, G38); anything else is refused."""
from __future__ import annotations

import collections, json, re
from dataclasses import dataclass, asdict
import numpy as np

TRAINING_GAMES = frozenset({"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"})

L_SH, R_SH, L_HIP, R_HIP = 5, 6, 11, 12  # COCO-17
HEAD_FRAC = 0.18                 # no crop row lies above this share of the box height (the head); same line as track.torso_lab
HEAD_KPS = (0, 1, 2, 3, 4)       # COCO-17 nose, eyes, ears
HEAD_PAD = 0.05                  # ... nor above the lowest confident head keypoint plus this share of the box height (nose to chin)
BOX_ROWS, BOX_COLS = (0.18, 0.55), (0.15, 0.85)   # the crop without keypoints, as shares of the box
KP_CONF = 0.5                    # least keypoint confidence of both shoulders and both hips for the pose crop
POSE_PAD = 1.15                  # the pose crop is this much wider than the wider of shoulders and hips
MIN_HALF_WIDTH = 0.30            # ... and at least this share of the torso height to each side of the torso centre
SIDE_ON_RATIO = 0.45             # shoulder width / torso height under this: the body is turned, a digit may be hidden
MIN_CROP_H, MIN_CROP_W = 24, 16  # pixels; smaller crops are not read at all
INK_CONTRAST = 25.0              # grey levels between kit and marks under which a crop has no marks
INK_SHARE = (0.02, 0.50)         # the marks are the minority class and at least this share of the crop
INK_COL = 0.15                   # a column carries marks when this share of its rows does
EDGE_FRAC = 0.08                 # marks within this share of the crop width of a side edge touch that edge


class GameRefused(PermissionError):
    """A game that is not a development training game."""


def require_training_game(game) -> str:
    """The game code if it is a development training game; GameRefused otherwise (holdout, gold, a name, nothing)."""
    if not isinstance(game, str) or game not in TRAINING_GAMES:
        raise GameRefused(f"game {game!r} is not a development training game ({', '.join(sorted(TRAINING_GAMES))}); nothing is read")
    return game


def game_codes(*paths) -> set:
    """Game codes (G25, g25) named anywhere in each path, every folder included: a file two folders below a folder
    named after a holdout game is still a file of that game. A capital G with two digits counts wherever it stands
    (regG30c); a small g only at the start of a name part, so that random lower-case temporary names rarely match. A
    folder that looks like a game by accident is refused too: that errs on the safe side."""
    return {g.upper() for p in paths if p for g in re.findall(r"G\d\d(?!\d)|(?<![A-Za-z0-9])g\d\d(?!\d)", str(p).replace("\\", "/"))}


def refuse_other_games(*paths) -> None:
    """Any game code in a path outside the training games is refused before the file is opened."""
    named = game_codes(*paths)
    if named - TRAINING_GAMES:
        raise GameRefused(f"refused: {sorted(named - TRAINING_GAMES)} in the input paths is not a development training game")


# ---------------------------------------------------------------- crop geometry

def torso_crop(box, frame_wh, kp=None, conf=None) -> dict:
    """The rectangle to read on one tracked box. box = (x1, y1, x2, y2) px; frame_wh = (width, height); kp = (17, 2)
    COCO keypoints and conf = (17,) or None.
    Returns {"ok", "rect": (x0, y0, x1, y1) ints with x1, y1 exclusive, "source": "pose" | "box", "side_on": True |
    False | None (None: no pose, so unknown), "why": "" | "too_small" | "bad_box"}.
    Pose crop: from the LOWER of the two shoulders down to the mean hip height, centred on the four points, POSE_PAD
    times the wider of shoulders and hips and at least MIN_HALF_WIDTH of the torso height to each side. Box crop: BOX_ROWS
    and BOX_COLS. Either way the crop is cut to the box and the frame, its top is never above HEAD_FRAC of the box and,
    when keypoints are given, never above the lowest confident head keypoint (HEAD_KPS, whatever its x) plus HEAD_PAD
    of the box height; a body whose head hangs into the torso rows loses rows or the whole crop (too_small)."""
    x1, y1, x2, y2 = (float(v) for v in box); W, H = frame_wh; w, h = x2 - x1, y2 - y1
    if not np.isfinite([x1, y1, x2, y2]).all() or w <= 0 or h <= 0:
        return {"ok": False, "rect": None, "source": "box", "side_on": None, "why": "bad_box"}
    floor_top = y1 + HEAD_FRAC * h
    source, side_on = "box", None
    top, bot, left, right = y1 + BOX_ROWS[0] * h, y1 + BOX_ROWS[1] * h, x1 + BOX_COLS[0] * w, x1 + BOX_COLS[1] * w
    if kp is not None and conf is not None:
        kp = np.asarray(kp, float).reshape(17, 2); conf = np.asarray(conf, float).reshape(17); four = [L_SH, R_SH, L_HIP, R_HIP]
        head_y = [kp[i, 1] for i in HEAD_KPS if np.isfinite(kp[i]).all() and conf[i] >= KP_CONF]
        if head_y:
            floor_top = max(floor_top, max(head_y) + HEAD_PAD * h)
        if np.isfinite(kp[four]).all() and (conf[four] >= KP_CONF).all():
            sh_y, hip_y = kp[[L_SH, R_SH], 1].mean(), kp[[L_HIP, R_HIP], 1].mean(); torso_h = hip_y - sh_y
            if torso_h > 0:
                sh_w, hip_w = abs(kp[L_SH, 0] - kp[R_SH, 0]), abs(kp[L_HIP, 0] - kp[R_HIP, 0])
                half = max(POSE_PAD * max(sh_w, hip_w) / 2, MIN_HALF_WIDTH * torso_h); cx = kp[four, 0].mean()
                top, bot, left, right = kp[[L_SH, R_SH], 1].max(), hip_y, cx - half, cx + half
                source, side_on = "pose", bool(sh_w / torso_h < SIDE_ON_RATIO)
    top = max(top, floor_top)
    x0, xe = int(np.ceil(max(left, x1, 0))), int(np.floor(min(right, x2, W)))
    y0, ye = int(np.ceil(max(top, y1, 0))), int(np.floor(min(bot, y2, H)))
    if xe - x0 < MIN_CROP_W or ye - y0 < MIN_CROP_H:
        return {"ok": False, "rect": (x0, y0, xe, ye), "source": source, "side_on": side_on, "why": "too_small"}
    return {"ok": True, "rect": (x0, y0, xe, ye), "source": source, "side_on": side_on, "why": ""}


def occluded_share(rect, other_boxes) -> float:
    """Largest share of the crop rectangle that one other tracked box of the same frame covers (0 with no other box).
    Which of the two bodies is in front is unknown, so cover by any box counts."""
    x0, y0, x1, y1 = rect; area = max((x1 - x0) * (y1 - y0), 1e-9); best = 0.0
    for b in other_boxes:
        iw = min(x1, b[2]) - max(x0, b[0]); ih = min(y1, b[3]) - max(y0, b[1])
        if iw > 0 and ih > 0:
            best = max(best, float(iw * ih / area))
    return best


def _otsu(g: np.ndarray) -> float:
    hist = np.bincount(np.clip(g, 0, 255).astype(np.uint8).ravel(), minlength=256).astype(float); p = hist / hist.sum()
    w0 = np.cumsum(p); m = np.cumsum(p * np.arange(256)); mt = m[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mt * w0 - m) ** 2 / (w0 * (1 - w0))
    return float(np.nanargmax(np.where(np.isfinite(between), between, np.nan)))


def ink_span(crop) -> dict:
    """Where the marks sit across a crop (H, W) grey or (H, W, 3) BGR uint8. The crop is split into two lightness
    classes (Otsu); the minority class is "marks" when the classes are at least INK_CONTRAST grey levels apart and the
    minority holds a share inside INK_SHARE. Returns {"ink": bool, "left", "right": the mark columns' extent as shares
    of the width (None without marks), "touch_left", "touch_right": marks within EDGE_FRAC of that edge, "share"}.
    It cannot tell a digit from a stripe, an arm or the floor at the crop's side: anything there counts as touching,
    which only ever makes a read less trusted."""
    a = np.asarray(crop)
    g = np.floor(np.clip((a.astype(float) @ np.array([0.114, 0.587, 0.299])) if a.ndim == 3 else a.astype(float), 0, 255))   # whole grey levels, as the threshold is
    none = {"ink": False, "left": None, "right": None, "touch_left": False, "touch_right": False, "share": 0.0}
    if g.size == 0 or g.max() - g.min() < INK_CONTRAST:
        return none
    t = _otsu(g); hi = g > t
    if hi.all() or not hi.any() or g[hi].mean() - g[~hi].mean() < INK_CONTRAST:
        return none
    mark = hi if hi.mean() <= 0.5 else ~hi; share = float(mark.mean())
    if not INK_SHARE[0] <= share <= INK_SHARE[1]:
        return {**none, "share": round(share, 4)}
    cols = np.where(mark.mean(0) >= INK_COL)[0]
    if not len(cols):
        return {**none, "share": round(share, 4)}
    Wc = g.shape[1]; m = max(1, int(round(EDGE_FRAC * Wc)))
    return {"ink": True, "left": round(float(cols[0] / Wc), 4), "right": round(float((cols[-1] + 1) / Wc), 4),
            "touch_left": bool(cols[0] < m), "touch_right": bool(cols[-1] >= Wc - m), "share": round(share, 4)}


def letterbox(crop: np.ndarray, aspect: float = 4.0) -> np.ndarray:
    """The crop padded on two opposite sides to width / height = aspect (the recogniser's input shape) with the median
    colour of its own border pixels, so that digits are scaled but not stretched. Same dtype, crop centred."""
    a = np.asarray(crop); h, w = a.shape[:2]
    border = np.concatenate([a[0].reshape(w, -1), a[-1].reshape(w, -1), a[:, 0].reshape(h, -1), a[:, -1].reshape(h, -1)])
    fill = np.median(border, 0).astype(a.dtype)
    W2, H2 = (max(w, int(round(h * aspect))), h) if w / h < aspect else (w, max(h, int(round(w / aspect))))
    out = np.empty((H2, W2) + a.shape[2:], a.dtype); out[...] = fill if a.ndim == 3 else fill[0]
    y, x = (H2 - h) // 2, (W2 - w) // 2; out[y:y + h, x:x + w] = a
    return out


# ---------------------------------------------------------------- reads

def decode_probs(probs, itos, eos: int = 0) -> tuple[str, list]:
    """Greedy decoding of one recogniser output. probs = (T, C) probabilities per position; itos[c] = the character of
    class c; class `eos` ends the text. Returns (text, the probability of every chosen class up to and INCLUDING the
    end class). When no position chooses the end class the text has no confirmed end: a 0.0 is appended."""
    p = np.asarray(probs, float); text, each = "", []
    for row in p:
        c = int(row.argmax()); each.append(float(row[c]))
        if c == eos:
            return text, each
        text += itos[c]
    return text, each + [0.0]


def parse_number(text) -> str | None:
    """A read as a jersey number, or None. Only one or two digits count: "7", "23", "0", "00". Anything else (letters,
    three digits, an empty read, a leading zero as in "07") is not a number."""
    s = text.strip() if isinstance(text, str) else ""
    return s if re.fullmatch(r"[0-9]|[1-9][0-9]|00", s) else None


@dataclass(frozen=True)
class Read:
    frame: int
    text: str                    # what the recogniser returned, unchanged
    conf: float                  # least per-position probability, end position included
    crop_h: int
    crop_w: int
    side_on: bool | None         # from the pose; None = no pose crop, orientation unknown
    edge: bool | None            # marks touch a side edge of the crop; None = no marks found
    occluded: float              # largest share of the crop under another tracked box
    source: str = "pose"         # "pose" | "box"


@dataclass(frozen=True)
class VoteParams:
    conf_min: float = 0.90       # a confident read has at least this confidence
    weak_conf: float = 0.50      # a two-digit read at or above this can veto a one-digit number it contains
    occluded_max: float = 0.25   # a crop covered by more than this share is never confident
    min_reads: int = 2           # "read twice"
    min_gap_frames: int = 10     # ... on frames at least this far apart (neighbouring frames are one look, not two)
    off_roster_vetoes: bool = True   # a confident read of a number nobody on the team wears blocks the tracklet


def is_confident(r: Read, p: VoteParams = VoteParams()) -> tuple[bool, str]:
    """(confident, why not). Order of the reasons: not_a_number, low_conf, small_crop, occluded, and for a ONE-digit
    read also edge (marks touch a side edge), no_marks (the mark test found nothing to judge) and not_square_on (the
    pose says turned, or there is no pose). Two-digit reads need none of the last three: a digit cannot be added by
    hiding one."""
    n = parse_number(r.text)
    if n is None:
        return False, "not_a_number"
    if not r.conf >= p.conf_min:
        return False, "low_conf"
    if r.crop_h < MIN_CROP_H or r.crop_w < MIN_CROP_W:
        return False, "small_crop"
    if r.occluded > p.occluded_max:
        return False, "occluded"
    if len(n) == 1:
        if r.edge is None:
            return False, "no_marks"
        if r.edge:
            return False, "edge"
        if r.side_on is not False:
            return False, "not_square_on"
    return True, ""


STATUSES = ("accepted", "agreed_unchecked", "off_roster", "may_be_partial", "disagreement", "reads_too_close", "single_read", "no_confident_read")


def vote(reads, roster=None, p: VoteParams = VoteParams()) -> dict:
    """The decision for one tracklet. reads: Read objects; roster: the set of numbers (strings) of the tracklet's team,
    or None when the team or the roster is unknown.
    status, in this order of tests on the confident reads:
      no_confident_read   none
      disagreement        they name more than one number (with off_roster_vetoes False, numbers off the roster are
                          taken out first and only counted, unless no other number is left)
      single_read         one number, fewer than min_reads confident reads
      reads_too_close     one number, but its first and last confident read are under min_gap_frames apart
      may_be_partial      a one-digit number, and some read of the tracklet at or above weak_conf saw two digits that
                          contain it (confident or not, any crop)
      off_roster          agreed, but the team's roster has no such number
      agreed_unchecked    agreed, no roster to check against: NOT a name
      accepted            agreed and on the roster
    "number" is set only for accepted; "agreed" is the single confident number whenever there is exactly one."""
    reads = list(reads); gate = [is_confident(r, p) for r in reads]
    nums = [parse_number(r.text) for r in reads]
    conf = [(r.frame, n) for r, n, (ok, _) in zip(reads, nums, gate) if ok]
    why = collections.Counter(w for ok, w in gate if not ok)
    counts = collections.Counter(n for _, n in conf)
    off = sorted(n for n in counts if roster is not None and n not in roster)
    out = {"status": "", "number": None, "agreed": None, "n_reads": len(reads), "n_number_reads": sum(n is not None for n in nums),
           "n_confident": len(conf), "confident_counts": dict(sorted(counts.items())), "off_roster_numbers": off,
           "n_confident_off_roster": sum(counts[n] for n in off), "roster_checked": roster is not None, "unconfident_reasons": dict(sorted(why.items()))}
    voting = counts if p.off_roster_vetoes else collections.Counter({n: c for n, c in counts.items() if n not in off})
    if not counts:
        out["status"] = "no_confident_read"; return out
    if not voting:  # every confident read is off the roster: judged like any other number, it ends as off_roster at best
        voting = counts
    if len(voting) > 1:
        out["status"] = "disagreement"; return out
    n = next(iter(voting)); out["agreed"] = n; frames = sorted(f for f, m in conf if m == n)
    if len(frames) < p.min_reads:
        out["status"] = "single_read"
    elif frames[-1] - frames[0] < p.min_gap_frames:
        out["status"] = "reads_too_close"
    elif len(n) == 1 and any(m is not None and len(m) == 2 and n in m and r.conf >= p.weak_conf for r, m in zip(reads, nums)):
        out["status"] = "may_be_partial"
    elif roster is None:
        out["status"] = "agreed_unchecked"
    elif n not in roster:
        out["status"] = "off_roster"
    else:
        out["status"] = "accepted"; out["number"] = n
    return out


# ---------------------------------------------------------------- roster and teams

def _roster_number(v) -> str:
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        raise ValueError(f"roster entry {v!r} is not a jersey number")
    s = str(v) if isinstance(v, int) else v.strip()
    if parse_number(s) is None:
        raise ValueError(f"roster entry {v!r} is not a jersey number (0-99 or \"00\")")
    return s


def load_roster(path, game) -> dict:
    """The roster file of ONE game: {team: [numbers]}, numbers as integers or strings ("00" is a string). Returns
    {team: frozenset of number strings}. Refused for any game that is not a development training game, and when the
    file is not that shape, a team is empty or a number is listed twice for a team. Nothing here invents a roster:
    the stream owner supplies the file."""
    require_training_game(game); refuse_other_games(path)
    raw = json.load(open(path))
    if not isinstance(raw, dict) or not raw or not all(isinstance(v, list) and v for v in raw.values()):
        raise ValueError("a roster file is {team: [numbers]} with at least one team and no empty team")
    out = {}
    for team, values in raw.items():
        nums = [_roster_number(v) for v in values]
        dup = sorted(n for n, c in collections.Counter(nums).items() if c > 1)
        if dup:
            raise ValueError(f"roster of {team!r} lists {dup} more than once")
        out[str(team)] = frozenset(nums)
    return out


def kit_of_groups(ids, features, groups: dict, weights=None) -> dict:
    """Which of the two team groups wears the lighter kit: {"team_a": "light" | "dark", "team_b": ...}, from the per-track
    median lightness (features[i][0], the L of team_assign's team_features.json) of the tracks in each group, weighted
    by `weights` (samples per track) when given. {} when a group has no track or both are equally light. The group
    names of a clustering follow box counts and can swap between runs; the kit lightness does not."""
    L = {int(t): float(f[0]) for t, f in zip(ids, features)}
    w = {int(t): float(v) for t, v in zip(ids, weights)} if weights is not None else {}
    mean = {}
    for g in ("team_a", "team_b"):
        ts = [t for t, gg in groups.items() if gg == g and t in L and np.isfinite(L[t])]
        if not ts:
            return {}
        ww = np.array([w.get(t, 1.0) for t in ts]); mean[g] = float((np.array([L[t] for t in ts]) * ww).sum() / max(ww.sum(), 1e-9))
    if mean["team_a"] == mean["team_b"]:
        return {}
    light = max(mean, key=mean.get)
    return {g: ("light" if g == light else "dark") for g in mean}


def roster_team_of_kits(roster: dict, kit_light: str = "") -> dict:
    """{"light": roster team, "dark": roster team}. A roster whose two teams are named "light" and "dark" maps itself;
    any other two-team roster needs kit_light, the name of the team in the lighter kit. {} when that is not given or
    not possible, or when it contradicts the names (teams "light" and "dark" with kit_light "dark"): then no number
    is checked against a roster and none is accepted."""
    teams = sorted(roster)
    if set(teams) == {"light", "dark"}:
        return {"light": "light", "dark": "dark"} if kit_light in ("", "light") else {}
    if len(teams) == 2 and kit_light in teams:
        return {"light": kit_light, "dark": [t for t in teams if t != kit_light][0]}
    return {}


# ---------------------------------------------------------------- aggregates

def wilson(k: int, n: int, z: float = 1.96) -> list | None:
    """95 percent Wilson interval of a share k of n, rounded to 4 places; None when n is 0."""
    if n <= 0:
        return None
    q = k / n; c = q + z * z / (2 * n); h = z * np.sqrt(q * (1 - q) / n + z * z / (4 * n * n)); d = 1 + z * z / n
    return [round(max(0.0, float((c - h) / d)), 4), round(min(1.0, float((c + h) / d)), 4)]


def bootstrap_ratio(num, den, seed: int = 0, n_boot: int = 2000) -> list | None:
    """95 percent percentile interval of sum(num) / sum(den) when whole units (tracklets) are resampled with
    replacement: the interval of a share of track-frames, whose frames are not independent inside a tracklet."""
    num, den = np.asarray(num, float), np.asarray(den, float)
    if not len(den) or den.sum() <= 0:
        return None
    idx = np.random.default_rng(seed).integers(0, len(den), (n_boot, len(den))); d = den[idx].sum(1); ok = d > 0
    lo, hi = np.percentile(num[idx].sum(1)[ok] / d[ok], [2.5, 97.5])
    return [round(float(lo), 4), round(float(hi), 4)]


def _share(k: int, n: int) -> float | None:
    return round(k / n, 4) if n else None


def simultaneous_duplicates(votes: dict, spans: dict, teams: dict) -> int:
    """Pairs of tracklets of one team with the same accepted number whose frame spans overlap. One player is not in
    two places, so each pair holds at least one wrong name (or a wrong team). spans = {id: (first, last frame)}."""
    by = collections.defaultdict(list)
    for t, v in votes.items():
        if v["status"] == "accepted" and teams.get(t):
            by[(teams[t], v["number"])].append(spans[t])
    return sum(1 for L in by.values() for i in range(len(L)) for j in range(i) if L[i][0] <= L[j][1] and L[j][0] <= L[i][1])


def aggregate(votes: dict, n_frames: dict, spans: dict | None = None, teams: dict | None = None, min_frames: int = 1, seed: int = 0) -> dict:
    """Public numbers for one run: counts, shares and intervals only, no row per tracklet. votes = {tracklet id: the
    result of vote()}; n_frames = {id: boxes of the tracklet}; teams = {id: roster team or None}; tracklets shorter
    than min_frames are left out. Shares of tracklets carry a Wilson interval, shares of track-frames an interval from
    resampling whole tracklets. Nothing here is checked against truth."""
    ids = [t for t in votes if n_frames.get(t, 0) >= min_frames]; n = len(ids)
    fr = np.array([n_frames[t] for t in ids], float); status = [votes[t]["status"] for t in ids]
    acc = np.array([s == "accepted" for s in status], bool); agr = np.array([s in ("accepted", "agreed_unchecked", "off_roster") for s in status], bool)
    two = [t for t in ids if votes[t]["n_confident"] >= 2]; dis = [t for t in two if len(votes[t]["confident_counts"]) > 1]
    conf_reads = sum(votes[t]["n_confident"] for t in two); minority = sum(votes[t]["n_confident"] - max(votes[t]["confident_counts"].values()) for t in two)
    checked = [t for t in ids if votes[t]["roster_checked"]]; conf_checked = sum(votes[t]["n_confident"] for t in checked)
    off_reads = sum(votes[t]["n_confident_off_roster"] for t in checked)
    off_hist = collections.Counter()
    for t in checked:
        for m in votes[t]["off_roster_numbers"]:
            off_hist[m] += votes[t]["confident_counts"][m]
    why = collections.Counter()
    for t in ids:
        why.update(votes[t]["unconfident_reasons"])
    named = {(teams.get(t), votes[t]["number"]) for t in ids if votes[t]["status"] == "accepted"} if teams else set()
    out = {"tracklets": n, "track_frames": int(fr.sum()), "min_frames_per_tracklet": min_frames,
           "status_counts": {s: status.count(s) for s in STATUSES},
           "tracklets_with_an_accepted_number": {"k": int(acc.sum()), "n": n, "share": _share(int(acc.sum()), n), "interval_95_wilson": wilson(int(acc.sum()), n)},
           "track_frames_on_a_tracklet_with_an_accepted_number": {"k": int(fr[acc].sum()), "n": int(fr.sum()), "share": _share(int(fr[acc].sum()), int(fr.sum())),
                                                                  "interval_95_tracklets_resampled": bootstrap_ratio(fr * acc, fr, seed)},
           "tracklets_agreed_twice_before_the_roster_check": {"k": int(agr.sum()), "n": n, "share": _share(int(agr.sum()), n), "interval_95_wilson": wilson(int(agr.sum()), n)},
           "track_frames_agreed_twice_before_the_roster_check": {"k": int(fr[agr].sum()), "n": int(fr.sum()), "share": _share(int(fr[agr].sum()), int(fr.sum())),
                                                                 "interval_95_tracklets_resampled": bootstrap_ratio(fr * agr, fr, seed)},
           "disagreement_inside_a_tracklet": {"tracklets_with_2_or_more_confident_reads": len(two), "of_those_with_more_than_one_number": len(dis),
                                              "rate": _share(len(dis), len(two)), "interval_95_wilson": wilson(len(dis), len(two)),
                                              "confident_reads_in_those_tracklets": conf_reads, "of_those_not_the_tracklets_most_read_number": minority,
                                              "read_rate": _share(minority, conf_reads)},
           "off_roster": {"tracklets_with_a_roster_to_check": len(checked), "confident_reads_checked": conf_checked, "confident_reads_off_roster": off_reads,
                          "share_of_checked_confident_reads": _share(off_reads, conf_checked), "interval_95_wilson_reads_as_independent": wilson(off_reads, conf_checked),
                          "tracklets_with_any_off_roster_confident_read": sum(bool(votes[t]["off_roster_numbers"]) for t in checked),
                          "tracklets_agreed_twice_on_an_off_roster_number": status.count("off_roster"),
                          "most_read_off_roster_numbers": dict(off_hist.most_common(20))},
           "reads": {"all": sum(votes[t]["n_reads"] for t in ids), "a_number": sum(votes[t]["n_number_reads"] for t in ids),
                     "confident": sum(votes[t]["n_confident"] for t in ids), "unconfident_by_first_reason": dict(sorted(why.items()))},
           "distinct_team_and_number_pairs_accepted": len(named)}
    if spans is not None and teams is not None:
        sub = {t: votes[t] for t in ids}
        out["pairs_of_one_team_with_the_same_accepted_number_at_once"] = simultaneous_duplicates(sub, spans, teams)
    return out


def read_to_json(r: Read) -> dict:
    return asdict(r)


def read_from_json(d: dict) -> Read:
    return Read(int(d["frame"]), str(d["text"]), float(d["conf"]), int(d["crop_h"]), int(d["crop_w"]), d["side_on"], d["edge"], float(d["occluded"]), d.get("source", "pose"))
