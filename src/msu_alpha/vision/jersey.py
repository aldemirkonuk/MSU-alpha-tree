"""Jersey numbers on tracked boxes: crop geometry, read gating, the vote over a tracklet and the roster check.

Decision record 03: across shots only team plus jersey number, read twice, names a player. This module holds everything
of that rule that needs no recogniser and no video, so that it can be tested with known answers:

  torso_crop      where on a tracked box the number is looked for: the torso between shoulders and hips (from COCO-17
                  keypoints when they are confident, else fixed box fractions). The head is kept out by two lines: no
                  crop row above 18 percent of the box height, and none above the lowest confident head keypoint
                  (nose, eyes, ears) plus a margin. The second line needs a pose: a box without one (about 1 percent
                  of the crops on training G30) has only the first, which a raised arm or a bent body can defeat.
                  Front or back is unknown and does not matter: the same crop is read either way.
  band_crops      "bands" setting: sub-rectangles of the torso crop where a number sits (upper back and chest), BAND_HEIGHT of
                  its height at the offsets BAND_TOPS, its full width (cut to BAND_MAX_ASPECT times the band height, the
                  recogniser's shape, so that the band's HEIGHT always fills the input). No band row lies above the torso
                  crop's top, so the head stays out by the same two lines. A band is half as tall as the torso crop, so a
                  digit reaches the recogniser twice as tall; the whole-torso crop is still read beside the bands.
  input_scale     input pixels per source pixel of a crop once it is padded and resized to the recogniser's input.
  occluded_share  how much of that crop another tracked box covers (depth is unknown, so any cover counts).
  ink_span        where the marks that differ from the kit colour sit across the crop, and whether they touch a side edge.
  letterbox       the crop padded to the recogniser's aspect ratio with its own border colour (no stretching of digits).
  decode_probs    greedy decoding of a recogniser's per-position character probabilities; confidence = the least of them,
                  the end-of-text position included (that one carries the doubt about one digit against two).
  is_confident    the gate on one read. A ONE-digit read is confident only when the crop is square-on by the pose
                  (shoulders wide against the torso height), the marks touch no side edge of the crop and nothing
                  covers the crop: a two-digit number that is partly hidden must not become a one-digit read. NOT
                  caught: a digit hidden by something that is no tracked box and reaches no side of the crop (the
                  player's own arm, the ball), seen that way twice with no weaker two-digit read in the tracklet; nor
                  one hidden by an untracked body about as light or dark as the kit, which the mark test cannot tell
                  from the kit even where it reaches the crop's side. Both gaps are open under "torso" (the first
                  run's rule, kept as it was). Under "bands" the centring test below closes them as far as the crop
                  sits on the middle of the body.
  mark_offset     "bands" setting: how far the middle of the marks lies from the middle of the crop, as a share of its
                  width. A one-digit number sits in the middle of the kit; the digit that is left of a two-digit number
                  sits about half a digit and half a gap to one side. A ONE-digit read whose marks are more than
                  CENTRE_MAX off the middle is not confident (off_centre). NOT caught: a crop that is itself off the
                  body's middle by about that much (the pose decides where the crop is), or a number that is not in
                  the middle of the kit. What this costs true one-digit numbers on real footage is not known.
  vote            a number is accepted for a tracklet only when at least two confident reads agree, a stated number of
                  frames apart, and no confident read disagrees; a one-digit number is also refused when any weaker
                  read of the same tracklet saw two digits containing it; a number that is not on the roster of the
                  tracklet's team is rejected.
  frame_looks     "bands" setting: all crops of one frame are ONE look, the best-confidence confident read of that frame
                  (else its best read), so several crops of a frame never count as two agreeing looks. A frame whose
                  crops read two DIFFERENT numbers confidently gives one look per number: they disagree and block the
                  tracklet, as two disagreeing frames would. vote_looks votes on the looks; the one-digit veto still sees
                  every crop's read. vote_tracklet picks the rule by the named setting ("torso": vote, as before).
                  per_number=False is the plainer rule (exactly one look per frame, the best confident read, whatever the
                  other crops say); it is not the setting's rule and is only counted beside it in the aggregate.
  aggregate       shares with intervals, the disagreement rate inside a tracklet, numbers off the roster, and one
                  truth-free sign of a wrong name: two tracklets of one team with the same accepted number at once.
  drawn reader    at the end of this file, opt-in and apart from everything above: the input, network, fusion of looks and
                  truth-free rules of the reader trained on drawn numbers (record 03, amendment of 2026-12-26). It changes
                  no setting, threshold or result of the general reader.

Every threshold below is a convention chosen before any real read, not a fitted value: no identity labels exist. A
number accepted here is "computable", not validated. Jersey numbers and kit colour only: no face, skin or hair cue.
Rosters and reads are loaded for development training games only (G30-G36, G38); anything else is refused."""
from __future__ import annotations

import collections, json, math, re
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
CROP_SETTINGS = ("torso", "bands")   # "torso": the whole-torso crop only (the first run). "bands": that crop plus the number bands below
BAND_HEIGHT = 0.50               # a number band is this share of the torso crop's height: a digit is 1 / BAND_HEIGHT times taller in the input
BAND_TOPS = (0.0, 0.15, 0.30)    # band tops as shares of the torso crop's height below ITS top (never above it): upper, middle, lower
BAND_MAX_ASPECT = 4.0            # a band is at most this many times wider than tall (the recogniser's 32 x 128), centred; else the torso crop's width
CENTRE_MAX = 0.10                # "bands" only: a ONE-digit read is not confident when the middle of its marks is further than this share of the crop width from the crop's middle
assert min(BAND_TOPS) >= 0.0 and max(BAND_TOPS) + BAND_HEIGHT <= 1.0 and 0.0 < BAND_HEIGHT <= 1.0   # every band lies inside the torso crop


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


def band_crops(rect) -> list:
    """The number bands of one torso crop. rect = (x0, y0, x1, y1), the "rect" of an ok torso_crop. Returns
    [{"name": "band0" | "band1" | ..., "rect": (x0, y0, x1, y1)}], one per BAND_TOPS entry, top to bottom.
    Rows: round(BAND_HEIGHT * H) rows starting round(top * H) rows below the torso crop's top, H its height; never a row
    above the torso crop's top or below its bottom. Columns: all of the torso crop's, so a band cuts no number sideways
    that the torso crop does not cut; only when that is wider than BAND_MAX_ASPECT times the band height, the middle
    columns of that width (the mark test then sees a number that reaches the band's side). With the offsets as set a
    number of up to BAND_HEIGHT - 0.15 = 35 percent of the torso crop's height whose lower end is above 80 percent of it
    lies whole in at least one band; a taller or lower number is whole only in the torso crop, which is read as well."""
    x0, y0, x1, y1 = (int(v) for v in rect); H, W = y1 - y0, x1 - x0
    hb = max(1, int(round(BAND_HEIGHT * H))); wb = min(W, max(1, int(BAND_MAX_ASPECT * hb))); bx = x0 + (W - wb) // 2; out = []
    for i, t in enumerate(BAND_TOPS):
        top = max(y0, y0 + int(round(t * H))); bot = min(y1, top + hb)
        out.append({"name": f"band{i}", "rect": (bx, top, bx + wb, bot)})
    return out


def input_scale(crop_h: int, crop_w: int, input_hw=(32, 128)) -> float:
    """Input pixels per source pixel when a crop is padded to the input's shape and resized to it (letterbox, then the
    reader's resize): the smaller of the two side ratios. Under 1 the crop is shrunk, over 1 enlarged. A digit d source
    pixels tall is d * input_scale input pixels tall; enlarging adds no detail, so the source pixels that reach the
    recogniser per digit are min(d, d * input_scale)."""
    return float(min(input_hw[0] / crop_h, input_hw[1] / crop_w))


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


def mark_offset(ink: dict) -> float | None:
    """Distance of the middle of the marks from the middle of the crop, as a share of the crop width (0 = centred,
    0.5 = at a side); ink = the result of ink_span. None when no marks were found."""
    if not ink.get("ink"):
        return None
    return round(abs((float(ink["left"]) + float(ink["right"])) / 2 - 0.5), 4)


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
    crop: str = "torso"          # "torso" | "band0" | "band1" | ...: which crop of the box was read; crop_h and crop_w are of THAT crop,
                                 # edge and occluded of a band are the worse of the band's and its torso crop's
    off_centre: float | None = None   # mark_offset of the crop (a band: the larger of its own and its torso crop's); None = not measured
                                 # (every read of the "torso" setting, and reads saved before the test existed) or no marks found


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
    hiding one. A band read has BAND_HEIGHT of the least height; its edge and cover flags already hold the worse of the
    band's and its torso crop's (the reader sets them so), so a band is never trusted more than the torso crop of its box.
    Last, and only for a ONE-digit read that carries the measure (the "bands" setting): off_centre, when the middle of
    the marks is more than CENTRE_MAX of the crop width from the crop's middle (the digit left of a half-hidden two-digit
    number). A read of the "torso" setting carries no measure and is judged exactly as before."""
    n = parse_number(r.text)
    if n is None:
        return False, "not_a_number"
    if not r.conf >= p.conf_min:
        return False, "low_conf"
    if r.crop_h < (MIN_CROP_H if r.crop == "torso" else MIN_CROP_H * BAND_HEIGHT) or r.crop_w < MIN_CROP_W:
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
        if r.off_centre is not None and r.off_centre > CENTRE_MAX:
            return False, "off_centre"
    return True, ""


STATUSES = ("accepted", "agreed_unchecked", "off_roster", "may_be_partial", "disagreement", "reads_too_close", "single_read", "no_confident_read")


def vote(reads, roster=None, p: VoteParams = VoteParams(), also=None) -> dict:
    """The decision for one tracklet. reads: Read objects; roster: the set of numbers (strings) of the tracklet's team,
    or None when the team or the roster is unknown. also: every read of the tracklet when `reads` are only its looks
    (vote_looks); the may_be_partial test then searches those, so a weaker two-digit read of ANY crop still vetoes.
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
    every = reads if also is None else list(also)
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
    elif len(n) == 1 and any(m is not None and len(m) == 2 and n in m and r.conf >= p.weak_conf for r, m in ((r, parse_number(r.text)) for r in every)):
        out["status"] = "may_be_partial"
    elif roster is None:
        out["status"] = "agreed_unchecked"
    elif n not in roster:
        out["status"] = "off_roster"
    else:
        out["status"] = "accepted"; out["number"] = n
    return out


def frame_looks(reads, p: VoteParams = VoteParams(), per_number: bool = True) -> tuple[list, dict]:
    """All crops of one frame as ONE look. reads: the Read objects of one tracklet, any number per frame.
    Returns (looks, stats). Per frame: the confident read (is_confident) with the highest confidence; without a
    confident read, the read with the highest confidence (it only says why the frame gave nothing). When the confident
    reads of a frame name more than one number, the best of EACH number is a look: they disagree with one another, so
    the tracklet is blocked as by two disagreeing frames, and no number gets two looks from one frame. Ties go to the
    crop name, then the text, so the order of the reads does not matter.
    per_number=False: exactly one look per frame, its best confident read, whatever number the other crops read (the
    plainer rule; a band that misreads a number it cuts can then outvote the whole crop, which is why it is not the default).
    stats = {"frames", "crop_reads", "looks", "frames_with_a_confident_look", "frames_whose_crops_disagree", "looks_from": {crop: n}}."""
    by = collections.defaultdict(list)
    for r in reads:
        by[r.frame].append(r)
    key = lambda r: (-r.conf, r.crop, r.text)
    looks, disagree, with_conf, n_reads = [], 0, 0, 0
    for f in sorted(by):
        L = by[f]; n_reads += len(L); best = {}
        for r in sorted((r for r in L if is_confident(r, p)[0]), key=key):
            best.setdefault(parse_number(r.text), r)
        if best:
            with_conf += 1; disagree += len(best) > 1; looks += sorted(best.values(), key=key)[:None if per_number else 1]
        else:
            looks.append(min(L, key=key))
    return looks, {"frames": len(by), "crop_reads": n_reads, "looks": len(looks), "frames_with_a_confident_look": with_conf,
                   "frames_whose_crops_disagree": disagree, "looks_from": dict(sorted(collections.Counter(r.crop for r in looks).items()))}


def vote_looks(reads, roster=None, p: VoteParams = VoteParams(), per_number: bool = True) -> dict:
    """vote() on the looks of frame_looks: "read twice" means on two FRAMES, however many crops each frame has. The
    result's read counts are counts of looks; "looks" holds the stats of frame_looks."""
    reads = list(reads); looks, stats = frame_looks(reads, p, per_number)
    return {**vote(looks, roster, p, also=reads), "looks": stats}


def vote_tracklet(reads, roster=None, p: VoteParams = VoteParams(), crops: str = "torso") -> dict:
    """The vote under a named crop setting: "torso" = vote() on the reads as they are (one per frame; the first run's
    rule, unchanged), "bands" = vote_looks(). Anything else is an error."""
    if crops not in CROP_SETTINGS:
        raise ValueError(f"crops is {crops!r}; the settings are {', '.join(CROP_SETTINGS)}")
    return vote(reads, roster, p) if crops == "torso" else vote_looks(reads, roster, p)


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
    return Read(int(d["frame"]), str(d["text"]), float(d["conf"]), int(d["crop_h"]), int(d["crop_w"]), d["side_on"], d["edge"], float(d["occluded"]), d.get("source", "pose"),
                d.get("crop", "torso"), None if d.get("off_centre") is None else float(d["off_centre"]))


# ---------------------------------------------------------------- the reader trained on drawn numbers (opt-in)
# Record 03, amendment of 2026-12-26. Everything here is new and separate: the general reader's crops, gate, vote and settings
# hash do not use any of it. The network needs torch (imported only when it is built); the rest is NumPy.

READERS = ("parseq", "drawn")    # "parseq": the general scene-text reader above (default). "drawn": the small classifier below
LEGAL_NUMBERS = tuple(str(n) for n in range(100)) + ("00",)   # the 101 jersey numbers; 01-09 are not numbers
_TENS = np.array([0 if len(n) == 1 else 1 + int(n[0]) for n in LEGAL_NUMBERS]); _UNITS = np.array([int(n[-1]) for n in LEGAL_NUMBERS])   # tens class: 0 = blank, 1 + digit
DRAWN_INPUT = 64                 # the torso crop, letterboxed to a square, in this many pixels a side
DRAWN_CHANNELS = (32, 64, 128, 192)
MAP_CHANNELS = (48, 96, 160, 256)     # the wider net of the second attempt's pilot, used with the "map" head
DRAWN_HEADS = ("pool", "map")
SHORTS_ROWS = (0.50, 0.70)       # box rows of the shorts control (a place where a number is not expected)
MARGIN_GRID = (3.0, 5.0, 7.0, 9.0, 12.0)   # the only values of the naming margin; the smallest that passes on the fitting clip is taken


@dataclass(frozen=True)
class FuseParams:
    every: int = 3               # every third frame is read
    occluded_max: float = 0.25   # a crop covered by more than this share is dropped
    min_gap_frames: int = 10     # looks closer than this are one look; the first is kept
    r_cap: float = 0.98          # the most a look may claim to be readable: one wrong look moves the score by at most about 8.5
    support_rp: float = 0.5      # a supporting look: the number on top with r * p at least this
    support_n: int = 2           # ... and this many of them
    contra_rp: float = 0.9       # another number on top with r * p at least this blocks the name


def number_classes(number: str) -> tuple[int, int]:
    """(tens class, units class) of a legal number: tens 0 = blank, 1 + digit otherwise. "0" is (0, 0), "00" is (1, 0)."""
    if number not in LEGAL_NUMBERS:
        raise ValueError(f"{number!r} is not a jersey number")
    return (0 if len(number) == 1 else 1 + int(number[0])), int(number[-1])


def number_probs(tens, units) -> np.ndarray:
    """(n, 101) probabilities of LEGAL_NUMBERS from tens (n, 11: blank, 0-9) and units (n, 10) probabilities: the product,
    renormalised over the legal numbers (the mass on 01-09 is shared out)."""
    p = np.asarray(tens, float).reshape(-1, 11)[:, _TENS] * np.asarray(units, float).reshape(-1, 10)[:, _UNITS]
    return p / np.maximum(p.sum(1, keepdims=True), 1e-300)


def drawn_input(crop: np.ndarray) -> np.ndarray:
    """A crop (H, W, 3 uint8) as the drawn reader's input: letterboxed to a square and resized (bicubic) to DRAWN_INPUT."""
    import cv2
    return cv2.resize(letterbox(crop, 1.0), (DRAWN_INPUT, DRAWN_INPUT), interpolation=cv2.INTER_CUBIC)


def shorts_rect(torso_rect, box, frame_wh) -> tuple | None:
    """The torso crop moved to box rows SHORTS_ROWS, same columns, cut to the frame; None when under 12 x 12 px."""
    h = float(box[3]) - float(box[1]); y0 = int(np.ceil(max(box[1] + SHORTS_ROWS[0] * h, 0))); y1 = int(np.floor(min(box[1] + SHORTS_ROWS[1] * h, frame_wh[1])))
    x0, x1 = int(torso_rect[0]), int(torso_rect[2])
    return (x0, y0, x1, y1) if y1 - y0 >= 12 and x1 - x0 >= 12 else None


def shows_another_head(rect, other_boxes) -> bool:
    """Does the rectangle reach into the head rows (the top HEAD_FRAC) of another tracked box? Such a crop is not used by the
    drawn reader, neither to train nor to read: a crop never includes a head."""
    x0, y0, x1, y1 = rect
    return any(min(x1, b[2]) > max(x0, b[0]) and min(y1, b[1] + HEAD_FRAC * (b[3] - b[1])) > max(y0, b[1]) for b in other_boxes)


def drawn_net(channels=DRAWN_CHANNELS, blocks: int = 2, head: str = "pool"):
    """The classifier: a residual net of four stages, from scratch. Input (n, 3, 64, 64) RGB in -1..1; output (n, 22) logits:
    readable, tens (blank, 0-9), units (0-9). head "pool" (the first attempt): the last map is 8 x 8 and is averaged to 2 x 4 places, so
    that left and right stay apart. head "map" (second attempt): one halving less, so the last map is 16 x 16; two fixed channels say
    where a place is, and readable, tens and units each gather the map with an attention of their own before a linear layer."""
    import torch
    from torch import nn

    class Block(nn.Module):
        def __init__(self, a, b, stride):
            super().__init__()
            self.c1, self.b1 = nn.Conv2d(a, b, 3, stride, 1, bias=False), nn.BatchNorm2d(b); self.c2, self.b2 = nn.Conv2d(b, b, 3, 1, 1, bias=False), nn.BatchNorm2d(b)
            self.skip = nn.Sequential() if a == b and stride == 1 else nn.Sequential(nn.Conv2d(a, b, 1, stride, bias=False), nn.BatchNorm2d(b))

        def forward(self, x):
            return torch.relu(self.b2(self.c2(torch.relu(self.b1(self.c1(x))))) + self.skip(x))

    class MapHead(nn.Module):
        def __init__(self, a):
            super().__init__()
            self.look = nn.Conv2d(a + 2, 3, 1); self.out = nn.ModuleList(nn.Linear(a + 2, k) for k in (1, 11, 10))

        def forward(self, x):
            n, _, h, w = x.shape; y = torch.linspace(-1, 1, h, device=x.device, dtype=x.dtype).view(1, 1, h, 1).expand(n, 1, h, w); u = torch.linspace(-1, 1, w, device=x.device, dtype=x.dtype).view(1, 1, 1, w).expand(n, 1, h, w)
            x = torch.cat([x, u, y], 1); at = self.look(x).flatten(2).softmax(2); got = torch.einsum("nkp,ncp->nkc", at, x.flatten(2))
            return torch.cat([f(got[:, k]) for k, f in enumerate(self.out)], 1)

    if head not in DRAWN_HEADS:
        raise ValueError(f"head {head!r} is none of {DRAWN_HEADS}")
    halve = (1, 2) if head == "pool" else (1,)
    layers, a = [nn.Conv2d(3, channels[0], 5, 2, 2, bias=False), nn.BatchNorm2d(channels[0]), nn.ReLU()], channels[0]
    for i, b in enumerate(channels):
        for k in range(blocks):
            layers.append(Block(a, b, 2 if k == 0 and i in halve else 1)); a = b
    if head == "map":
        return nn.Sequential(*layers, MapHead(a))
    return nn.Sequential(*layers, nn.AdaptiveAvgPool2d((2, 4)), nn.Flatten(), nn.Linear(a * 8, 22))


def split_logits(z, t_r: float = 1.0, t_d: float = 1.0) -> tuple:
    """(readable (n,), tens (n, 11), units (n, 10)) probabilities from the net's logits as a NumPy array, with the two temperatures."""
    z = np.asarray(z, float).reshape(-1, 22); soft = lambda a: (lambda e: e / e.sum(1, keepdims=True))(np.exp(a - a.max(1, keepdims=True)))
    return 1 / (1 + np.exp(-np.clip(z[:, 0] / t_r, -60, 60))), soft(z[:, 1:12] / t_d), soft(z[:, 12:] / t_d)


# -------- fusion of the looks of one tracklet; no roster anywhere in it

def thin_looks(frames, gap: int = FuseParams.min_gap_frames) -> list:
    """Indices of the looks kept: in frame order, each at least `gap` frames after the last one kept."""
    out, last = [], None; frames = np.asarray(frames)
    for i in np.argsort(frames, kind="stable"):
        if last is None or frames[i] - last >= gap:
            out.append(int(i)); last = frames[i]
    return out


def look_scores(r, p, cap: float = FuseParams.r_cap) -> np.ndarray:
    """S(n) = sum over looks of log(r * p(n) + (1 - r) / 101), r cut at `cap`. A look with r = 0 or a flat p moves all numbers alike."""
    r = np.minimum(np.asarray(r, float).reshape(-1), cap)[:, None]; p = np.asarray(p, float).reshape(-1, len(LEGAL_NUMBERS))
    return np.log(r * p + (1 - r) / len(LEGAL_NUMBERS)).sum(0)


def fuse_looks(frames, r, p, side_on, margin: float, fp: FuseParams = FuseParams(), already_thin: bool = False) -> dict:
    """The name of one tracklet, or None. frames (n,), r (n,), p (n, 101), side_on: n of True | False | None. The looks must
    already be the uncovered ones. Named when the best score leads the second by at least `margin`, at least support_n thinned
    looks have that number on top with r * p >= support_rp (for a ONE-digit number only looks whose side_on is False count
    as support), and no thinned look has another number on top with r * p >= contra_rp."""
    k = list(range(len(frames))) if already_thin else thin_looks(frames, fp.min_gap_frames)
    out = {"name": None, "best": None, "second": None, "margin": 0.0, "looks": len(k), "support": 0, "why": "no_looks", "kept": k}
    if not k:
        return out
    rr = np.minimum(np.asarray(r, float)[k], fp.r_cap); pp = np.asarray(p, float).reshape(-1, len(LEGAL_NUMBERS))[k]; S = look_scores(rr, pp, fp.r_cap)
    order = np.argsort(-S, kind="stable"); best = int(order[0]); n = LEGAL_NUMBERS[best]; top = pp.argmax(1); rp = rr * pp.max(1)
    sup = [i for i in range(len(k)) if top[i] == best and rp[i] >= fp.support_rp and (len(n) == 2 or side_on[k[i]] is False)]
    against = bool(((top != best) & (rp >= fp.contra_rp)).any())
    out.update(best=n, second=LEGAL_NUMBERS[int(order[1])], margin=float(S[order[0]] - S[order[1]]), support=len(sup))
    out["why"] = "margin" if out["margin"] < margin else "support" if len(sup) < fp.support_n else "contradicted" if against else ""
    out["name"] = n if not out["why"] else None
    return out


def fuse_halves(frames, r, p, side_on, margin: float, fp: FuseParams = FuseParams()) -> tuple | None:
    """(name from the odd thinned looks, name from the even ones); None for a tracklet with fewer than 4 thinned looks."""
    k = thin_looks(frames, fp.min_gap_frames)
    if len(k) < 4:
        return None
    r, p = np.asarray(r, float), np.asarray(p, float); f = np.asarray(frames)
    return tuple(fuse_looks(f[h], r[h], p[h], [side_on[i] for i in h], margin, fp, already_thin=True)["name"] for h in (k[0::2], k[1::2]))


# -------- checks after the names are fixed; the roster is opened only here

def clopper_pearson(k: int, n: int, side: str, alpha: float = 0.05) -> float:
    """One-sided 1 - alpha Clopper-Pearson bound of a share k of n: side "upper" or "lower". n = 0: 1.0 and 0.0."""
    cdf = lambda q, m: sum(math.comb(n, i) * q ** i * (1 - q) ** (n - i) for i in range(m + 1))   # P(X <= m)
    if side == "upper":
        if n == 0 or k == n:
            return 1.0
        high = lambda q: cdf(q, k) > alpha              # true below the bound
    elif side == "lower":
        if n == 0 or k == 0:
            return 0.0
        high = lambda q: 1 - cdf(q, k - 1) < alpha
    else:
        raise ValueError(side)
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2; lo, hi = (mid, hi) if high(mid) else (lo, mid)
    return (lo + hi) / 2


def same_name_pairs(names: dict, places: dict, both_teams: frozenset) -> dict:
    """Pairs of tracklets with the same name in one frame. places = {id: {frame: (centre x, centre y, box width)}}. "clash":
    in some shared frame the centres are more than one box width (the narrower of the two) apart and the number is not worn by
    both teams. "duplicate_boxes": never that far apart. "both_teams_wear_it": far apart, number on both rosters, says nothing."""
    out = {"clash": 0, "duplicate_boxes": 0, "both_teams_wear_it": 0}; by = collections.defaultdict(list)
    for t, n in names.items():
        by[n].append(t)
    for n, ts in by.items():
        for i, a in enumerate(ts):
            for b in ts[:i]:
                shared = places[a].keys() & places[b].keys()
                if not shared:
                    continue
                far = any(math.dist(places[a][f][:2], places[b][f][:2]) > min(places[a][f][2], places[b][f][2]) for f in shared)
                out["duplicate_boxes" if not far else "both_teams_wear_it" if n in both_teams else "clash"] += 1
    return out


def drawn_counts(fused: dict, shorts: dict, halves: dict, n_frames: dict, places: dict, roster: dict, team_of: dict) -> dict:
    """Every count the rules need, after the names are fixed. fused, shorts = {id: result of fuse_looks} (torso and shorts looks);
    halves = {id: result of fuse_halves}; n_frames = {id: boxes} for EVERY tracklet; team_of = {id: roster team} for tracklets
    whose kit margin is large enough. No name is changed or removed here: a name off both rosters stays counted as named."""
    if len(roster) != 2:
        raise ValueError("a game has two roster teams")
    A, B = (frozenset(v) for v in roster.values()); union, both = A | B, A & B; ids = list(n_frames); names = {t: fused[t]["name"] for t in ids if t in fused and fused[t]["name"]}
    second = sum(fused[t]["second"] in union for t in names); q_union = len(union) / len(LEGAL_NUMBERS); q_second = second / len(names) if names else 0.0
    kit = [(n in roster[team_of[t]]) for t, n in names.items() if t in team_of and (n in A) != (n in B)]
    pairs = [h for t, h in halves.items() if t in n_frames and h is not None and h[0] and h[1]]
    most = max(collections.Counter(names.values()).values(), default=0)
    return {"tracklets": len(ids), "named": len(names), "distinct_numbers": len(set(names.values())), "most_names_on_one_number": most,
            "off_both_rosters": sum(n not in union for n in names.values()), "q_union": q_union, "q_second": q_second, "q": max(q_union, q_second),
            "same_name_at_once": same_name_pairs(names, places, both), "kit_judged": len(kit), "kit_match": sum(kit),
            "shorts_names_differing": sum(1 for t in ids if t in shorts and shorts[t]["name"] and shorts[t]["name"] != names.get(t)),
            "half_pairs": len(pairs), "half_disagree": sum(a != b for a, b in pairs),
            "track_frames": int(sum(n_frames.values())), "track_frames_named": int(sum(n_frames[t] for t in names))}


def fitting_margin_ok(c: dict) -> dict:
    """The four conditions on the fitting clip, for one margin: {condition: holds}. The smallest margin with all of them is taken."""
    off = c["off_both_rosters"] / c["named"] if c["named"] else 1.0
    return {"at_least_20_named": c["named"] >= 20, "off_both_rosters_corrected_at_most_5_percent": c["q"] < 1 and off / (1 - c["q"]) <= 0.05,
            "no_clash": c["same_name_at_once"]["clash"] == 0, "shorts_control_at_most_1_percent": c["shorts_names_differing"] <= 0.01 * c["tracklets"]}


def drawn_verdict(c: dict) -> dict:
    """The seven rules on the confirmation clip and the verdict. Each rule is "holds", "missed" or "too_few" (not enough cases
    to judge). Verdicts: "not confirmable" (q over 0.6), "fail" (any rule missed), "not shown" (none missed, some too few),
    "clean, not useful" (only rule 7 missed), "pass". Rule 2 counts as too_few only under 30 names, when it would be missed at
    this number even with none off the rosters AND the corrected share itself is within the limit; a share over the limit is a miss
    at any number of names. Rule 6 is too_few when no tracklet has both halves named. Neither can turn a miss into a pass."""
    n, q = c["named"], c["q"]; rules = {}
    most = c["most_names_on_one_number"] / n if n else 0.0
    rules["1_names"] = "missed" if n and most > 0.25 and n >= 30 else "too_few" if n < 30 or c["distinct_numbers"] < 6 else "holds"
    bound = lambda k: clopper_pearson(k, n, "upper") / (1 - q) if q < 1 else math.inf
    rules["2_off_both_rosters"] = "holds" if n and bound(c["off_both_rosters"]) <= 0.20 else "too_few" if n < 30 and bound(0) > 0.20 and c["off_both_rosters"] <= 0.20 * (1 - q) * n else "missed"
    rules["3_no_clash"] = "holds" if c["same_name_at_once"]["clash"] == 0 else "missed"
    k, m = c["kit_match"], c["kit_judged"]
    rules["4_kit_match"] = "too_few" if m < 12 else "holds" if k / m >= 0.75 and clopper_pearson(k, m, "lower") > 0.5 else "missed"
    rules["5_shorts_control"] = "holds" if c["shorts_names_differing"] <= 0.01 * c["tracklets"] else "missed"
    rules["6_halves"] = "too_few" if not c["half_pairs"] else "holds" if c["half_disagree"] <= 0.05 * c["half_pairs"] else "missed"
    rules["7_track_frames"] = "holds" if c["track_frames"] and c["track_frames_named"] >= 0.15 * c["track_frames"] else "missed"
    six = [v for name, v in rules.items() if name != "7_track_frames"]
    verdict = ("not confirmable" if q > 0.6 else "fail" if "missed" in six else "not shown" if "too_few" in six else
               "clean, not useful" if rules["7_track_frames"] == "missed" else "pass")
    return {"verdict": verdict, "rules": rules, "off_both_rosters_upper_bound_corrected": None if not n or q >= 1 else round(bound(c["off_both_rosters"]), 4),
            "kit_match_lower_bound": round(clopper_pearson(k, m, "lower"), 4)}
