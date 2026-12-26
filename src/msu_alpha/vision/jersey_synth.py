"""Drawn jersey numbers: the training pictures of the small jersey reader (decision record 03, amendment of 2026-12-26).

A sample is a torso crop of 24 to 50 source pixels with a number, half a number or no number on it, drawn 8 times too large,
averaged down to source size, and only then blurred, sharpened, given noise, compressed, letterboxed and enlarged to the
reader's 64 x 64 input. The last two steps are those of jersey.drawn_input, so training and reading see the same enlargement.

  RANGES          every range of the drawing model; nothing else decides how a sample looks
  build_atlas     glyphs as signed distance fields: digits 0-9 of each font (or of the block digits drawn here), so that the
                  stroke width and outlines are thresholds, not redrawings. For every glyph set the range of stroke widths that
                  keeps each digit in one piece with its holes open is measured, and never left
  compose         the parameters of one batch: 55 percent readable, 45 percent not. Numbers are uniform over the 101 legal
                  ones in every batch (a number that would be unreadable is placed again, not replaced by another)
  visible_share   how much of each digit's strokes lies inside the crop and under no cover, from geometry alone
  render          the pictures of a batch as (n, 3, 64, 64) uint8 RGB, on any torch device
  draw_batch      compose + render + labels
  swap_set, paired_params, milder   the same samples in other fonts, or with one thing made mild (pilot of the second attempt)
  draw_pieces     drawn track pieces: one shirt seen 3 to 12 times (gate E of the second attempt; ranges in PIECES)

LABEL. "Unreadable" when the digits are under 5 source px tall or any digit shows less than 60 percent of its strokes; so a
two-digit number with one digit hidden is unreadable, never a one-digit number. Contrast and blur do not enter the label.

All chance comes from one NumPy generator on the CPU: the same seed gives the same sample, to rounding, on every device.
Colours are random: no skin tone, face or hair is drawn, no team's kit or roster is used. No footage is needed; patches of real
cloth (the shorts of training game G32) can be handed in as a base texture and never enter this repository."""
from __future__ import annotations

import math
import numpy as np
from msu_alpha.vision.jersey import DRAWN_INPUT, LEGAL_NUMBERS, number_classes

SS = 8                           # drawn this many times larger than the source
PAD = 4                          # source px drawn beyond the crop on each side, so that blur and compression have a neighbourhood
MIN_DIGIT_PX = 5.0
MIN_VISIBLE = 0.60
READABLE_SHARE = 0.55
ATLAS_PX, ATLAS_PAD, ATLAS_MAX_W = 64, 0.25, 1.1    # atlas pixels per digit height; margin and widest digit in digit heights
STRIP_HW = (24, 192)             # a lettering strip, squeezed to this shape
NEG_KINDS = ("cloth", "lettering", "stripes", "folds", "arms", "hidden", "too_small")
NEG_SHARES = (0.15, 0.20, 0.10, 0.10, 0.10, 0.25, 0.10)
BLANK_KINDS = ("cloth", "lettering", "stripes", "folds", "arms")     # no digit anywhere

RANGES = {"crop_h": (24, 50), "aspect": (0.6, 1.4), "digit_frac": (0.17, 0.40), "digit_px": None, "centre_x": (-0.20, 0.20), "top": (0.05, 0.45),
          "stroke": (0.12, 0.28), "outlines": (0, 2), "outline_w": (0.03, 0.08), "gap": (0.0, 0.25), "yaw": 50.0, "roll": 15.0, "pitch": 15.0,
          "fold": 0.12, "shade": 0.25, "cover": (0.0, 0.60), "cover_share": 0.5, "contrast": (15.0, 200.0), "blur": (0.4, 1.5), "motion": (0.0, 5.0),
          "halo_share": 0.30, "quality": (25, 85), "noise": (0.0, 6.0), "real_texture_share": 0.30, "panel_share": 0.25, "stripe_share": 0.10, "line_share": 0.35}
GATE_D = {"digit_px": (9.0, 11.0), "blur": (0.4, 1.0), "yaw": 30.0, "cover_share": 0.0}   # the test of the amendment: these ranges, all others as above


# ---------------------------------------------------------------- glyphs

def block_digits(stroke: float, width: float, cut: float, px: int = 256) -> list:
    """The ten digits as masks (bool, px rows) with straight strokes and cut corners. In digit heights: stroke width, digit
    width, and how much of each outer corner is cut."""
    import cv2
    a = stroke / 2; L, R, T, B, M = a, width - a, a, 1 - a, 0.5; c = min(cut, (R - L) / 2.2, 0.2)
    top_r, bot_r = [(R - c, T), (R, T + c)], [(R, B - c), (R - c, B)]; top_l, bot_l = [(L, T + c), (L + c, T)], [(L + c, B), (L, B - c)]; k = min(c, 0.12)
    mid = (L + R) / 2 + 0.06; e = min(0.17, 0.42 - 3 * a)     # e: how far an open end comes back, so that thick strokes stay apart
    lines = {0: [[*top_l, *top_r, *bot_r, *bot_l, top_l[0]]],
             1: [[(mid - 0.20, T + 0.13), (mid, T), (mid, B)]] + ([[(mid - 0.2, B), (mid + 0.2, B)]] if cut > 0.08 else []),
             2: [[(L, T + e), *top_l, *top_r, (R, M - k), (R - k, M), (L + k, M), (L, M + k), (L, B), (R, B)]],
             3: [[(L, T + e), *top_l, *top_r, (R, M - k), (R - k, M), (L + 0.12, M)], [(R - k, M), (R, M + k), *bot_r, *bot_l, (L, B - e)]],
             4: [[(R - 0.12, B), (R - 0.12, T), (L, 0.62), (R, 0.62)]] if cut > 0.08 else [[(L, T), (L, 0.58), (R, 0.58)], [(R, T), (R, B)]],
             5: [[(R, T), (L, T), (L, M - 0.03), (R - c, M - 0.03), (R, M - 0.03 + c), *bot_r, *bot_l, (L, B - e)]],
             6: [[(R, T + e), *top_r[::-1], *top_l[::-1], *bot_l[::-1], *bot_r[::-1], (R, M + k), (R - k, M), (L, M)]],
             7: [[(L, T), (R, T), (R, T + 0.12), ((L + R) / 2 - 0.05, B)]],
             8: [[*top_l, *top_r, (R, M - k), (R - k, M), (R, M + k), *bot_r, *bot_l, (L, M + k), (L + k, M), (L, M - k), top_l[0]], [(L + k, M), (R - k, M)]],
             9: [[(L, B - e), *bot_l[::-1], *bot_r[::-1], *top_r[::-1], *top_l[::-1], (L, M - k), (L + k, M), (R, M)]]}
    out, m = [], int(0.3 * px); pen = max(1, int(round(stroke * px)))
    for d in range(10):
        im = np.zeros((px + 2 * m, int((width + 0.6) * px) + 2 * m), np.uint8)
        for line in lines[d]:
            cv2.polylines(im, [np.round(np.array(line) * px + m).astype(np.int32)], False, 255, 1)
        out.append(cv2.dilate(im, np.ones((pen, pen), np.uint8)) > 0)
    return out


def font_digits(path: str, axes: dict | None = None, text="0123456789", px: int = 340) -> list:
    """Glyph masks of a TrueType file at one point of its variation axes ({"Weight": 700}, by axis name; None: as it is)."""
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(path, px)
    if axes:
        have = f.get_variation_axes(); name = lambda a: a["name"].decode() if isinstance(a["name"], bytes) else a["name"]
        if set(axes) - {name(a) for a in have}:
            raise ValueError(f"the font has the axes {[name(a) for a in have]}, not {sorted(axes)}")
        f.set_variation_by_axes([float(np.clip(axes.get(name(a), a["default"]), a["minimum"], a["maximum"])) for a in have])
    out = []
    for ch in text:
        im = Image.new("L", (3 * px, 3 * px)); ImageDraw.Draw(im).text((px, px // 2), ch, font=f, fill=255); m = np.asarray(im) > 127; out.append(plain_zero(m) if ch == "0" else m)
    return out


def plain_zero(mask):
    """A zero without the dot some fonts set inside it to tell it from an O (Graduate does; no jersey has one). Only a second piece that
    lies wholly inside the ring and is under a fifth of its area goes; anything else is left for the shape check to refuse."""
    import cv2
    n, lab, st, _ = cv2.connectedComponentsWithStats(np.asarray(mask, np.uint8), connectivity=8)
    if n != 3:
        return mask
    ring, dot = (1, 2) if st[1, cv2.CC_STAT_AREA] >= st[2, cv2.CC_STAT_AREA] else (2, 1)
    filled = np.zeros(mask.shape, np.uint8); cv2.drawContours(filled, cv2.findContours((lab == ring).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, 1, -1)
    return lab == ring if filled[lab == dot].all() and st[dot, cv2.CC_STAT_AREA] < 0.2 * st[ring, cv2.CC_STAT_AREA] else mask


def _shape(mask) -> tuple:
    """(pieces, holes) of a mask."""
    import cv2
    m = np.pad(np.asarray(mask, np.uint8), 1); return cv2.connectedComponents(m, connectivity=8)[0] - 1, cv2.connectedComponents(1 - m, connectivity=4)[0] - 2


HOLES = (1, 0, 0, 0, None, 0, 1, 0, 2, 1)   # a 4 may be open or closed


def _field(mask) -> tuple:
    """A glyph mask scaled to height 1 as a signed distance field (inside positive, in digit heights) in one atlas cell, its width and its mean stroke width."""
    import cv2
    ys, xs = np.nonzero(mask); g = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.uint8); H = 256
    w = min(ATLAS_MAX_W, g.shape[1] / g.shape[0]); g = (cv2.resize(g * 255, (max(2, int(round(w * H))), H), interpolation=cv2.INTER_AREA) > 127).astype(np.uint8)
    q = H // ATLAS_PX; cw, ch = int((ATLAS_MAX_W + 2 * ATLAS_PAD) * ATLAS_PX), int((1 + 2 * ATLAS_PAD) * ATLAS_PX); big = np.zeros((ch * q, cw * q), np.uint8)
    y0, x0 = (big.shape[0] - H) // 2, (big.shape[1] - g.shape[1]) // 2; big[y0:y0 + H, x0:x0 + g.shape[1]] = g
    dist = lambda m: cv2.distanceTransform(m, cv2.DIST_L2, 5); sdf = (dist(big) - dist(1 - big)) / H
    cs = cv2.findContours(big, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0]; stroke = 2 * float(g.sum()) / max(sum(cv2.arcLength(c, True) for c in cs), 1.0)
    return cv2.resize(sdf, (cw, ch), interpolation=cv2.INTER_AREA).astype(np.float32), g.shape[1] / H, stroke * H / H / H


def _offsets(fields) -> tuple:
    """The range of threshold shifts (digit heights) for which every digit stays in one piece with its own holes, less a step at each end."""
    def good(o):
        for d, f in enumerate(fields):
            n, h = _shape(f + o > 0)
            if n != 1 or (h != HOLES[d] if HOLES[d] is not None else h != base4):
                return False
        return True
    base4 = _shape(fields[4] > 0)[1]
    if not good(0.0):
        raise ValueError("a digit of this glyph set is not one piece with its usual holes")
    step = 0.005; lo = hi = 0.0
    while lo > -0.12 and good(lo - step):
        lo -= step
    while hi < 0.08 and good(hi + step):
        hi += step
    return min(0.0, lo + 2 * step), max(0.0, hi - 2 * step)


def letter_strips(rng, fonts=(), n: int = 48) -> tuple:
    """n strips of 4 to 9 random capital letters (random strings, no name) as (n, H, W) masks and their width / height."""
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    strips, aspect = [], []
    for i in range(n):
        s = "".join(chr(65 + int(k)) for k in rng.integers(0, 26, rng.integers(4, 10)))
        if fonts and i % 2:
            f = ImageFont.truetype(fonts[(i // 2) % len(fonts)], 60); im = Image.new("L", (900, 160)); ImageDraw.Draw(im).text((20, 20), s, font=f, fill=255); a = np.asarray(im)
        else:
            a = np.zeros((160, 900), np.uint8); cv2.putText(a, s, (20, 100), cv2.FONT_HERSHEY_DUPLEX, 2.6, 255, int(rng.integers(5, 13)), cv2.LINE_AA)
        ys, xs = np.nonzero(a > 127); a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        strips.append(cv2.resize(a, STRIP_HW[::-1], interpolation=cv2.INTER_AREA).astype(np.float32) / 255); aspect.append(a.shape[1] / a.shape[0])
    return np.stack(strips), np.array(aspect, np.float32)


def block_sets() -> list:
    """The block-digit glyph sets, one family: [(name, family, masks)]."""
    return [(f"block_{s}_{w}_{c}", "block", block_digits(s, w, c)) for s, w, c in
            ((0.16, 0.55, 0.0), (0.16, 0.62, 0.14), (0.20, 0.58, 0.10), (0.20, 0.70, 0.18), (0.22, 0.62, 0.0), (0.18, 0.75, 0.12))]


def build_atlas(sets, seed: int = 0, letter_fonts=(), n_strips: int = 48) -> dict:
    """sets = [(name, family, ten masks)]. Returns the glyph fields (sets, 11, H, W) with cell 10 empty, widths, stroke
    widths, allowed threshold shifts, the family of each set and the lettering strips."""
    F, W, S, O = [], [], [], []
    for name, _, masks in sets:
        cells = [_field(m) for m in masks]
        try:
            O.append(_offsets([c[0] for c in cells]))
        except ValueError as e:
            raise ValueError(f"glyph set {name}: {e}") from None
        F.append(np.stack([c[0] for c in cells] + [np.full_like(cells[0][0], -1.0)])); W.append([c[1] for c in cells] + [0.0]); S.append(float(np.median([c[2] for c in cells])))
    strips, aspect = letter_strips(np.random.default_rng([seed, 77]), letter_fonts, n_strips); fam = [f for _, f, _ in sets]
    return {"names": [n for n, _, _ in sets], "family": fam, "families": sorted(set(fam)), "field": np.stack(F), "width": np.array(W, np.float32), "stroke": np.array(S, np.float32),
            "shift": np.array(O, np.float32), "strips": strips, "strip_aspect": aspect, "noise": np.random.default_rng([seed, 78]).standard_normal((4, 512, 512)).astype(np.float32)}


# ---------------------------------------------------------------- parameters

def _colour(rng, grey):
    """RGB with exactly this grey level (0.299, 0.587, 0.114) and a random tint, a third of them untinted."""
    n = len(grey); k = np.array([0.299, 0.587, 0.114]); t = rng.uniform(-1, 1, (n, 3)); t -= (t @ k)[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        room = np.where(t > 0, (255 - grey[:, None]) / t, np.where(t < 0, -grey[:, None] / t, np.inf)).min(1)
    return (grey[:, None] + t * (room * rng.uniform(0, 1, n) * (rng.random(n) > 0.33))[:, None]).astype(np.float32)


_AXES = np.array([[1, 0], [-1, 0], [0, 1], [0, -1]], float)     # where a cover comes in from: left, right, top, bottom


def _place(q: dict, atlas: dict) -> None:
    """Glyph threshold, scale, the two digits' places and the number's width, from set, digits, digit height, stroke and gap."""
    g, dig, t = q["set"], q["digits"], q["stroke_t"]; lo, hi = atlas["shift"][g].T; o = np.clip((t - atlas["stroke"][g]) / (2 * (1 - t)), lo, hi); q["shift"] = o; q["scale"] = q["digit_h"] / (1 + 2 * o)
    gw = (atlas["width"][g[:, None], dig] + 2 * o[:, None]) * q["scale"][:, None]; two = dig[:, 0] < 10; gap = q["gap"] * gw.sum(1) / 2
    q["off"] = np.stack([-(gw[:, 1] + gap) / 2, np.where(two, (gw[:, 0] + gap) / 2, 0.0)], 1); q["num_w"] = np.where(two, gw.sum(1) + gap, gw[:, 1])


def _pose(q: dict) -> None:
    """The cloth-to-picture homography and its inverse from the angles (yaw, pitch, roll; radians) and the crop height."""
    (cy, cp, cr), (sy, sp, sr) = np.cos(q["ang"]).T, np.sin(q["ang"]).T; n = len(cy)
    r = np.empty((n, 3, 2)); r[:, 0, 0], r[:, 0, 1] = cr * cy - sr * sp * sy, -sr * cp; r[:, 1, 0], r[:, 1, 1] = sr * cy + cr * sp * sy, cr * cp; r[:, 2, 0], r[:, 2, 1] = -cp * sy, sp
    H = np.zeros((n, 3, 3)); H[:, :2, :2] = r[:, :2]; H[:, 2, :2] = r[:, 2] / (6.0 * q["h"])[:, None]; H[:, 2, 2] = 1; q["H"] = H; q["Hinv"] = np.linalg.inv(H)


def _cover_to(q: dict, depth) -> None:
    """The cover's edge at this share of the crop, from the side q["side"]."""
    axis = _AXES[q["side"]]; ext = np.where(q["side"] < 2, q["w"], q["h"]); q["cov_p"] = np.stack([q["w"] / 2, q["h"] / 2], 1) - axis * (ext / 2)[:, None] + axis * (depth * ext)[:, None]


def draw_params(rng, n: int, atlas: dict, numbers, kinds, spec: dict | None = None) -> dict:
    """n parameter sets, every entry an array of length n. numbers: indices into LEGAL_NUMBERS (ignored for kinds without a number); kinds: "number" or one of NEG_KINDS."""
    R = {**RANGES, **(spec or {})}; U = lambda lo, hi, *s: rng.uniform(lo, hi, (n, *s)); kinds = np.asarray(kinds); numbers = np.asarray(numbers)
    has = np.isin(kinds, ("number", "hidden", "too_small")); q = {"kind": kinds, "number": np.where(has, numbers, -1), "has": has}
    fam = rng.integers(0, len(atlas["families"]), n); pick = rng.random(n); of = [np.flatnonzero(np.array(atlas["family"]) == f) for f in atlas["families"]]
    g = np.array([of[f][int(p * len(of[f]))] for f, p in zip(fam, pick)]); q["set"] = g
    h = rng.integers(R["crop_h"][0], R["crop_h"][1] + 1, n); w = np.clip(np.round(h * U(*R["aspect"])), 16, 70).astype(int); q["h"], q["w"] = h, w
    dh = U(*R["digit_px"]) if R["digit_px"] else h * U(*R["digit_frac"]); dh = np.where(kinds == "too_small", U(3.0, MIN_DIGIT_PX - 0.01), dh); q["digit_h"] = dh
    q["cx"], q["cy"] = w * (0.5 + U(*R["centre_x"])), h * U(*R["top"]) + dh / 2
    tens = np.array([number_classes(x)[0] - 1 for x in LEGAL_NUMBERS]); units = np.array([number_classes(x)[1] for x in LEGAL_NUMBERS])   # -1: no tens digit
    dig = np.stack([np.where(tens[numbers] < 0, 10, tens[numbers]), units[numbers]], 1); dig[~has] = 10; q["digits"] = dig
    q["stroke_t"], q["gap"] = U(*R["stroke"]), U(*R["gap"]); _place(q, atlas)
    k = rng.integers(R["outlines"][0], R["outlines"][1] + 1, n); ow = U(*R["outline_w"], 2); q["ol1"], q["ol2"] = np.where(k >= 1, ow[:, 0], 0) * dh, np.where(k >= 2, ow.sum(1), np.where(k >= 1, ow[:, 0], 0)) * dh
    q["ang"] = np.deg2rad(np.stack([U(-R["yaw"], R["yaw"]), U(-R["pitch"], R["pitch"]), U(-R["roll"], R["roll"])], 1)); _pose(q)
    fold = np.where(kinds == "folds", 1.0, rng.random(n)); wl = U(0.4, 1.4, 2) * h[:, None]; th = U(0, 2 * math.pi, 2)
    q["fold_amp"] = (R["fold"] * fold * dh)[:, None] * np.stack([(m := U(0, 1)), 1 - m], 1); q["fold_k"] = (2 * math.pi / wl)[..., None] * np.stack([np.cos(th), np.sin(th)], -1); q["fold_ph"] = U(0, 2 * math.pi, 4)
    q["shade"] = R["shade"] * fold[:, None] * U(-0.5, 0.5, 2)
    cov = np.where(kinds == "hidden", True, np.where(kinds == "arms", True, rng.random(n) < R["cover_share"])); depth = np.where(cov, U(*R["cover"]), 0.0)
    depth = np.where((kinds == "hidden") & cov, U(0.2, 0.60), depth); side = rng.integers(0, 4, n); tilt = U(-0.35, 0.35); axis = _AXES[side]; q["side"] = side
    ca, sa = np.cos(tilt), np.sin(tilt); nrm = np.stack([axis[:, 0] * ca - axis[:, 1] * sa, axis[:, 0] * sa + axis[:, 1] * ca], 1)
    _cover_to(q, depth); q["cov_n"] = nrm; q["cov_on"] = cov & (depth > 0)
    arm = np.where(kinds == "arms", rng.random(n) < 0.7, rng.random(n) < 0.35); q["cov_half"] = np.where(arm, U(0.08, 0.20) * h, 1e6); q["cov_at"] = np.where(arm, U(-0.35, 0.35) * np.where(side < 2, h, w), 0.0)
    # colours: the contrast between kit and ink is drawn first, then a kit that has room for it
    c = U(*R["contrast"]); light = rng.random(n) < 0.5; kit = np.where(light, U(0, 1) * (255 - c), c + U(0, 1) * (255 - c)); q["contrast"], q["light"] = c, light
    q["kit"], q["kit_grey"] = _colour(rng, kit), kit; q["ink"] = _colour(rng, np.where(light, kit + c, kit - c)); q["ol1_c"], q["ol2_c"] = _colour(rng, U(0, 255)), _colour(rng, U(0, 255))
    q["cover_c"], q["panel_c"], q["line_c"] = _colour(rng, U(0, 255)), _colour(rng, U(0, 255)), _colour(rng, U(0, 255))
    q["panel"] = np.where((rng.random(n) < R["panel_share"])[:, None], U(0.0, 0.22, 2), 0.0) * w[:, None]
    st = np.where(kinds == "stripes", True, rng.random(n) < R["stripe_share"]); amp = np.where(has, U(-0.35, 0.35) * c, U(-80, 80)); q["stripe_amp"] = np.where(st, amp, 0.0)
    a = np.where(rng.random(n) < 0.6, rng.integers(0, 2, n) * math.pi / 2, U(0, math.pi)); q["stripe_k"] = np.stack([np.cos(a), np.sin(a)], 1) / (U(0.12, 0.6) * h)[:, None]; q["stripe_ph"], q["stripe_duty"] = U(0, 1), U(0.2, 0.6)
    ln = np.where(kinds == "lettering", True, rng.random(n) < R["line_share"]); s = rng.integers(0, len(atlas["strips"]), n); lh = np.where(has, U(0.05, 0.14), U(0.06, 0.25)) * h
    lw = np.minimum(lh * atlas["strip_aspect"][s] * U(0.7, 1.1), 1.1 * w); up = np.where(rng.random(n) < 0.6, -1.0, 1.0); q["strip"], q["line_wh"], q["line_on"] = s, np.stack([lw, lh], 1), ln
    q["line_xy"] = np.stack([np.where(has, 0.0, U(-0.1, 0.1) * w), np.where(has, up * (dh * (0.5 + U(0.25, 0.7)) + lh / 2), U(-0.3, 0.3) * h)], 1)
    q["line_same"] = rng.random(n) < 0.6
    L, bang, sig = U(*R["motion"]), U(0, math.pi), U(*R["blur"]); q["motion"] = np.stack([L * np.cos(bang), L * np.sin(bang)], 1); q["blur"] = sig; q["halo"] = np.where(rng.random(n) < R["halo_share"], U(0.3, 1.2), 0.0)
    q["quality"] = rng.integers(R["quality"][0], R["quality"][1] + 1, n); q["grid"] = rng.integers(0, 16, (n, 2)); q["noise"] = U(*R["noise"]); q["noise_at"] = rng.integers(0, 512, (n, 2))
    q["texture"] = np.where(rng.random(n) < R["real_texture_share"], rng.random(n), -1.0); q["flip"] = rng.random(n) < 0.5
    return q


def _cell_points(atlas: dict) -> tuple:
    """Sample points of an atlas cell (every 4th pixel): (indices, (points, 2) positions in digit heights from the cell's middle)."""
    H, W = atlas["field"].shape[-2:]; yy, xx = np.meshgrid(np.arange(1, H, 4), np.arange(1, W, 4), indexing="ij")
    return (yy.ravel(), xx.ravel()), np.stack([(xx.ravel() + 0.5) / ATLAS_PX - W / ATLAS_PX / 2, (yy.ravel() + 0.5) / ATLAS_PX - H / ATLAS_PX / 2], 1)


def _covered(q, x, y):
    """Is (x, y), source px from the crop's corner, under the cover? x, y: (n, m)."""
    dx, dy = x - q["cov_p"][:, :1], y - q["cov_p"][:, 1:]; nx, ny = q["cov_n"][:, :1], q["cov_n"][:, 1:]
    return q["cov_on"][:, None] & (dx * nx + dy * ny < 0) & (abs(-dx * ny + dy * nx - q["cov_at"][:, None]) < q["cov_half"][:, None])


def visible_share(q: dict, atlas: dict) -> np.ndarray:
    """(n, 2): the share of the tens and the units digit's strokes inside the crop and under no cover; 1 where there is no such digit. Folds (up to 12 percent of a digit) are left out."""
    (iy, ix), at = _cell_points(atlas); n = len(q["h"]); out = np.ones((n, 2))
    for k in (0, 1):
        ink = atlas["field"][q["set"], q["digits"][:, k]][:, iy, ix] + q["shift"][:, None] > 0
        u, v = at[:, 0] * q["scale"][:, None] + q["off"][:, k:k + 1], at[:, 1] * q["scale"][:, None]; H = q["H"]
        z = H[:, 2, :1] * u + H[:, 2, 1:2] * v + 1; x = q["cx"][:, None] + (H[:, 0, :1] * u + H[:, 0, 1:2] * v) / z; y = q["cy"][:, None] + (H[:, 1, :1] * u + H[:, 1, 1:2] * v) / z
        seen = ink & (x >= 0) & (x <= q["w"][:, None]) & (y >= 0) & (y <= q["h"][:, None]) & ~_covered(q, x, y); tot = ink.sum(1)
        out[:, k] = np.where(tot > 0, seen.sum(1) / np.maximum(tot, 1), 1.0)
    return out


def is_readable(q: dict, atlas: dict) -> np.ndarray:
    """The label of every sample; the visible shares it rests on are left in q["visible"]."""
    q["visible"] = visible_share(q, atlas)
    return q["has"] & (q["digit_h"] >= MIN_DIGIT_PX) & (q["visible"] >= MIN_VISIBLE).all(1)


def compose(rng, n: int, atlas: dict, spec: dict | None = None, readable_share: float = READABLE_SHARE, neg_kinds=NEG_KINDS, neg_shares=NEG_SHARES, tries: int = 8) -> dict:
    """The parameters of n samples, round(readable_share * n) of them readable, in random order, with "readable" and "visible".
    A slot whose sample has not the state it must have is drawn again, up to `tries` times in all; what still fails is placed in the middle
    without cover (readable slots) or becomes plain cloth (hidden slots)."""
    nr = int(round(readable_share * n)); p = np.asarray(neg_shares, float); kinds = np.array(["number"] * nr + list(rng.choice(np.array(neg_kinds, dtype=object), n - nr, p=p / p.sum())), dtype=object)
    numbers = rng.integers(0, len(LEGAL_NUMBERS), n); q = draw_params(rng, n, atlas, numbers, kinds, spec); want = kinds == "number"; bad = is_readable(q, atlas) != want
    for _ in range(tries - 1):
        i = np.flatnonzero(bad)
        if not i.size:
            break
        again = draw_params(rng, len(i), atlas, numbers[i], kinds[i], spec); bad[i] = is_readable(again, atlas) != want[i]
        for k in q:
            q[k][i] = again[k]
    if (fix := np.flatnonzero(bad & (kinds == "number"))).size:
        calm = draw_params(rng, len(fix), atlas, numbers[fix], ["number"] * len(fix), {**(spec or {}), "cover_share": 0.0, "centre_x": (0.0, 0.0), "aspect": (1.2, 1.4), "digit_frac": (0.22, 0.30), "top": (0.2, 0.3)})
        is_readable(calm, atlas)
        for k in q:
            q[k][fix] = calm[k]
    if (fix := np.flatnonzero(bad & (kinds != "number"))).size:
        calm = draw_params(rng, len(fix), atlas, numbers[fix], ["cloth"] * len(fix), spec)
        is_readable(calm, atlas)
        for k in q:
            q[k][fix] = calm[k]
    order = rng.permutation(n); q = {k: v[order] for k, v in q.items()}
    q["readable"] = q["has"] & (q["digit_h"] >= MIN_DIGIT_PX) & (q["visible"] >= MIN_VISIBLE).all(1)
    return q


# ---------------------------------------------------------------- the same sample in another font, or milder (second attempt, pilot)

def swap_set(q: dict, sets, atlas: dict) -> dict:
    """The same samples in the glyph sets `sets` (n,): shift, scale, places, width and visibility are worked out anew, everything else stays."""
    out = {k: v.copy() for k, v in q.items()}; out["set"] = np.asarray(sets).copy(); _place(out, atlas); out["readable"] = is_readable(out, atlas)
    return out


def pick_sets(atlas: dict, families, u_family, u_set) -> np.ndarray:
    """A glyph set per sample from two uniform draws in 0..1: every family alike often, every set of a family alike often."""
    of = [np.flatnonzero(np.array(atlas["family"]) == f) for f in families]
    return np.array([of[int(a * len(of))][int(b * len(of[int(a * len(of))]))] for a, b in zip(u_family, u_set)])


def paired_params(rng, n: int, atlas: dict, groups: dict, spec: dict | None = None, tries: int = 400) -> dict:
    """{group: parameters} of n readable samples that differ between the groups in the font only. groups = {name: [families]}.
    Numbers are uniform; a sample that is unreadable in any group is placed again in all of them (compose places again per font, so equal seeds would not pair)."""
    numbers = rng.integers(0, len(LEGAL_NUMBERS), n); out, todo = {}, np.arange(n)
    for _ in range(tries):
        q = draw_params(rng, len(todo), atlas, numbers[todo], ["number"] * len(todo), spec); u = rng.random((2, len(todo))); got = {g: swap_set(q, pick_sets(atlas, f, *u), atlas) for g, f in groups.items()}
        ok = np.logical_and.reduce([p["readable"] for p in got.values()])
        for g, p in got.items():
            if g not in out:
                out[g] = {k: v.copy() for k, v in p.items()}
            else:
                for k, v in p.items():
                    out[g][k][todo[ok]] = v[ok]
        todo = todo[~ok]
        if not todo.size:
            return out
    raise RuntimeError(f"{len(todo)} of {n} samples found no place in which they are readable in every font group")


def _to_grey(rgb, grey):
    """Colours moved to another grey level; the tint stays, made weaker where it has no room."""
    old = rgb @ np.array([0.299, 0.587, 0.114]); t = rgb - old[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        room = np.where(t > 1e-6, (255 - grey[:, None]) / t, np.where(t < -1e-6, -grey[:, None] / t, np.inf)).min(1)
    return (grey[:, None] + t * np.minimum(1.0, room)[:, None]).astype(np.float32)


RUNGS = ("motion", "contrast", "noise_and_compression", "folds_and_outlines")     # each alone; "all_mild" is all four


def milder(q: dict, rung: str) -> dict:
    """The same samples with one thing made mild: motion blur at most 1 px, contrast at least 100, noise at most 1 with quality 85, or no folds and no outlines."""
    if rung not in (*RUNGS, "all_mild"):
        raise ValueError(rung)
    q = {k: v.copy() for k, v in q.items()}; do = lambda r: rung in (r, "all_mild")
    if do("motion"):
        q["motion"] = q["motion"] * np.minimum(1.0, 1.0 / np.maximum(np.hypot(*q["motion"].T), 1e-9))[:, None]
    if do("contrast"):                                    # the kit keeps its place in the range its contrast leaves it
        c, new = q["contrast"], np.maximum(q["contrast"], 100.0); u = np.where(q["light"], q["kit_grey"], q["kit_grey"] - c) / (255 - c); kit = np.where(q["light"], u * (255 - new), new + u * (255 - new)); ink = np.where(q["light"], kit + new, kit - new)
        q["kit"], q["ink"], q["kit_grey"], q["contrast"] = _to_grey(q["kit"], kit), _to_grey(q["ink"], ink), kit, new
    if do("noise_and_compression"):
        q["noise"], q["quality"] = np.minimum(q["noise"], 1.0), np.full_like(q["quality"], 85)
    if do("folds_and_outlines"):
        for k in ("fold_amp", "shade", "ol1", "ol2"):
            q[k] = np.zeros_like(q[k])
    return q


# ---------------------------------------------------------------- drawn track pieces (second attempt, gate E)
# A piece is one player's shirt seen several times, 10 frames apart. FIXED in a piece: number, font set, stroke, gap, outlines, colours,
# contrast, crop shape, base digit height, noise level, compression quality, cover side - and, because the design does not list them,
# everything else of the drawing model too (the number's place, pitch, roll, motion direction, sharpening, lettering, stripes): looks that
# share more share more mistakes, so this is the harder reading. CHANGING, correlated from look to look (a Gaussian AR(1) mapped to
# the training range, so that a single look is distributed as in training): yaw, motion and optical blur, cover depth, digit height. FRESH in
# every look: folds, noise field, compression grid. The correlations and the 30 percent are conventions, not measurements.

PIECES = {"digit_px": (9.0, 11.0), "height": 0.05, "rho": {"yaw": 0.8, "motion": 0.7, "blur": 0.7, "cover": 0.7, "height": 0.8}, "no_number": 0.30, "no_number_run": 3.0, "side_on_from_deg": 40.0, "frames_apart": 10,
          "looks": (((3,), 47), ((4,), 20), ((5,), 22), ((6, 7), 58), ((8, 9, 10), 45), ((12,), 128)),      # looks per piece and weight: 320 tracks of training game G32, capped at 12
          "half_hidden_cover": (0.45, 1.05)}                                                                # how much of the hidden digit's width the cover takes
PIECE_KINDS = ("numbered", "blank", "half_hidden")


def _walk(rng, m: int, n: int, rho: float) -> np.ndarray:
    """(m, n) values in 0..1, each uniform, neighbours in a row correlated: a stationary Gaussian AR(1) through its distribution function."""
    e = rng.standard_normal((m, n)); z = e.copy()
    for k in range(1, n):
        z[:, k] = rho * z[:, k - 1] + math.sqrt(1 - rho * rho) * e[:, k]
    return 0.5 * (1 + np.frompyfunc(math.erf, 1, 1)(z / math.sqrt(2)).astype(float))


def _runs(rng, m: int, n: int) -> np.ndarray:
    """(m, n) bool: looks without a number, a stationary on-off chain with the share and the mean run length of PIECES."""
    s, off = PIECES["no_number"], 1 / PIECES["no_number_run"]; on = s / (1 - s) * off; u = rng.random((m, n)); out = np.empty((m, n), bool); out[:, 0] = u[:, 0] < s
    for k in range(1, n):
        out[:, k] = np.where(out[:, k - 1], u[:, k] >= off, u[:, k] < on)
    return out


def _hide_one_digit(q: dict, atlas: dict, which, share) -> None:
    """Put the cover over this share of the width of the tens (which 0, from the left) or the units digit (1, from the right), its edge along the digit's height as the picture shows it."""
    n = np.arange(len(which)); gw = (atlas["width"][q["set"], q["digits"][n, which]] + 2 * q["shift"]) * q["scale"]; side = np.where(which == 0, 1.0, -1.0); u = q["off"][n, which] - side * gw / 2 + side * share * gw; ends = []
    for v in (-0.5, 0.5):
        p = np.einsum("nij,nj->ni", q["H"], np.stack([u, v * q["digit_h"], np.ones(len(u))], 1)); ends.append(np.stack([q["cx"], q["cy"]], 1) + p[:, :2] / p[:, 2:])
    d = ends[1] - ends[0]; q["cov_n"] = np.stack([d[:, 1], -d[:, 0]], 1) / np.hypot(*d.T)[:, None] * side[:, None]; q["cov_p"] = ends[0]
    q["cov_on"], q["cov_half"], q["cov_at"] = np.ones(len(u), bool), np.full(len(u), 1e6), np.zeros(len(u))


def draw_pieces(rng, m: int, atlas: dict, what: str = "numbered", family: str | None = None) -> dict:
    """m drawn track pieces: {"q": parameters of every look (render draws them), "piece" (looks,), "looks" (m,), "number" (m,) index or -1,
    "family" (m,), "side_on": False or None per look, "readable_looks" (m,), "valid" (m,)}. what: "numbered" (30 percent of the looks show cloth or lettering of the same kit),
    "blank" (no look has a number; one of BLANK_KINDS per piece), "half_hidden" (a two-digit number whose same digit is hidden in every look, the other not; pieces where the geometry does not give that are not valid)."""
    if what not in PIECE_KINDS:
        raise ValueError(what)
    P = PIECES; spec = {"digit_px": P["digit_px"]}; numbers = rng.integers(0, len(LEGAL_NUMBERS), m) if what != "half_hidden" else rng.integers(10, len(LEGAL_NUMBERS), m)     # from index 10 on: 10 to 99 and 00
    kinds = rng.choice(np.array(BLANK_KINDS, dtype=object), m) if what == "blank" else np.array(["number"] * m, dtype=object); fams = atlas["families"]
    b = draw_params(rng, m, atlas, numbers, kinds, spec); f = np.full(m, fams.index(family)) if family else np.arange(m) % len(fams); b["set"] = pick_sets(atlas, fams, (f + 0.5) / len(fams), rng.random(m)); _place(b, atlas)
    w = np.array([k for _, k in P["looks"]], float); n = np.array([P["looks"][i][0][int(u * len(P["looks"][i][0]))] for i, u in zip(rng.choice(len(w), m, p=w / w.sum()), rng.random(m))]); most = max(max(v) for v, _ in P["looks"])
    pi = np.repeat(np.arange(m), n); li = np.concatenate([np.arange(k) for k in n]); N = len(pi); q = {k: v[pi].copy() for k, v in b.items()}; fresh = draw_params(rng, N, atlas, numbers[pi], kinds[pi], spec)
    for k in ("fold_k", "fold_ph", "shade", "noise_at", "grid"):
        q[k] = fresh[k]
    walk = {k: _walk(rng, m, most, r)[pi, li] for k, r in P["rho"].items()}; between = lambda k: RANGES[k][0] + (RANGES[k][1] - RANGES[k][0]) * walk[k]
    dh = np.clip(q["digit_h"] * (1 + P["height"] * (2 * walk["height"] - 1)), *P["digit_px"]); q["ol1"], q["ol2"] = q["ol1"] * dh / q["digit_h"], q["ol2"] * dh / q["digit_h"]; q["fold_amp"] = fresh["fold_amp"] * (dh / fresh["digit_h"])[:, None]; q["digit_h"] = dh; _place(q, atlas)
    yaw = RANGES["yaw"] * (2 * walk["yaw"] - 1); q["ang"][:, 0] = np.deg2rad(yaw); _pose(q); q["blur"] = between("blur"); q["motion"] = q["motion"] / np.maximum(np.hypot(*q["motion"].T), 1e-9)[:, None] * between("motion")[:, None]; _cover_to(q, between("cover"))
    valid = np.ones(m, bool)
    if what == "numbered":
        off = _runs(rng, m, most)[pi, li]; letters = off & (rng.random(N) < NEG_SHARES[1] / (NEG_SHARES[0] + NEG_SHARES[1])); L = draw_params(rng, m, atlas, numbers, ["lettering"] * m, spec)       # one line of lettering per shirt
        wh = L["line_wh"] * (b["h"] / L["h"])[:, None]; wh[:, 0] = np.minimum(wh[:, 0], 1.1 * b["w"]); xy = L["line_xy"] * np.stack([b["w"] / L["w"], b["h"] / L["h"]], 1)
        q["has"][off] = False; q["number"][off] = -1; q["digits"][off] = 10; q["kind"][off] = "cloth"; q["kind"][letters] = "lettering"; q["line_on"][letters] = True
        for k, v in (("strip", L["strip"]), ("line_wh", wh), ("line_xy", xy)):
            q[k][letters] = v[pi][letters]
    elif what == "half_hidden":
        which = rng.integers(0, 2, m)[pi]; lo, hi = P["half_hidden_cover"]; share = lo + (hi - lo) * walk["cover"]; row = np.arange(N); _hide_one_digit(q, atlas, which, share)
        short = visible_share(q, atlas)[row, which] >= MIN_VISIBLE; _hide_one_digit(q, atlas, which, np.where(short, hi, share)); v = visible_share(q, atlas)      # still readable there: cover the whole digit
        valid = np.bincount(pi, (v[row, which] >= MIN_VISIBLE) | (v[row, 1 - which] < MIN_VISIBLE), m) == 0
    q["readable"] = is_readable(q, atlas); no_number = what == "blank"
    return {"q": q, "piece": pi, "looks": n, "number": np.full(m, -1) if no_number else numbers, "family": np.array(fams, dtype=object)[f], "side_on": np.where(abs(yaw) < P["side_on_from_deg"], False, None),
            "yaw": yaw, "readable_looks": np.bincount(pi, q["readable"], m).astype(int), "valid": valid}


def only_pieces(P: dict, keep) -> dict:
    """The pieces of draw_pieces with keep (m,) bool, numbered anew."""
    keep = np.asarray(keep, bool); on = keep[P["piece"]]; new = np.cumsum(keep) - 1
    return {"q": {k: v[on] for k, v in P["q"].items()}, "piece": new[P["piece"][on]], **{k: P[k][on] for k in ("side_on", "yaw")}, **{k: P[k][keep] for k in ("looks", "number", "family", "readable_looks", "valid")}}


# ---------------------------------------------------------------- pictures

_LUMA_Q = np.array([[16, 11, 10, 16, 24, 40, 51, 61], [12, 12, 14, 19, 26, 58, 60, 55], [14, 13, 16, 24, 40, 57, 69, 56], [14, 17, 22, 29, 51, 87, 80, 62],
                    [18, 22, 37, 56, 68, 109, 103, 77], [24, 35, 55, 64, 81, 104, 113, 92], [49, 64, 78, 87, 103, 121, 120, 101], [72, 92, 95, 98, 112, 100, 103, 99]], np.float32)
_CHROMA_Q = np.full((8, 8), 99, np.float32); _CHROMA_Q[:4, :4] = [[17, 18, 24, 47], [18, 21, 26, 66], [24, 26, 56, 99], [47, 66, 99, 99]]
_DCT = np.array([[math.sqrt((1 if u == 0 else 2) / 8) * math.cos((2 * x + 1) * u * math.pi / 16) for x in range(8)] for u in range(8)], np.float32)


def compress(x, quality):
    """JPEG-like loss without a file: (n, 3, H, W) RGB 0..255 floats, H and W multiples of 16; 4:2:0 chroma, 8 x 8 DCT, the
    standard tables scaled to `quality` (n,)."""
    import torch
    import torch.nn.functional as F
    d = x.device; T = lambda a: torch.as_tensor(a, device=d, dtype=x.dtype); D = T(_DCT); ql = T(np.asarray(quality)); s = torch.where(ql < 50, 5000 / ql, 200 - 2 * ql)

    def plane(p, table):
        n, H, W = p.shape; b = p.reshape(n, H // 8, 8, W // 8, 8).permute(0, 1, 3, 2, 4) - 128; t = ((T(table)[None] * s[:, None, None] + 50) / 100).floor().clamp(1, 255)[:, None, None]
        c = D @ b @ D.T; b = D.T @ ((c / t).round() * t) @ D + 128
        return b.permute(0, 1, 3, 2, 4).reshape(n, H, W)

    r, g, b = x[:, 0], x[:, 1], x[:, 2]; y = 0.299 * r + 0.587 * g + 0.114 * b; cb, cr = 128 + 0.564 * (b - y), 128 + 0.713 * (r - y)
    up = lambda c: F.interpolate(plane(F.avg_pool2d(c[:, None], 2)[:, 0], _CHROMA_Q)[:, None], scale_factor=2, mode="bilinear", align_corners=False)[:, 0] - 128
    y, cb, cr = plane(y, _LUMA_Q), up(cb), up(cr)
    return torch.stack([y + 1.403 * cr, y - 0.344 * cb - 0.714 * cr, y + 1.773 * cb], 1).clamp(0, 255)


def to_input(x, h, w, oy=None, ox=None):
    """Crops of h x w pixels (n,) at row oy, column ox of the canvases x (n, 3, H, W; whole grey levels 0..255) as the reader's input: jersey.drawn_input, for a batch."""
    import torch
    import torch.nn.functional as F
    d, n = x.device, len(x); oy = torch.zeros_like(h) if oy is None else oy; ox = torch.zeros_like(w) if ox is None else ox; S = int(torch.maximum(h, w).max()); side = torch.maximum(h, w)
    at = torch.arange(S, device=d)[None]; on = torch.minimum(at, side[:, None] - 1); iy, ix = on - (side - h)[:, None] // 2, on - (side - w)[:, None] // 2   # beyond the square: its last row again, as the resize does
    inside = ((iy >= 0) & (iy < h[:, None]))[:, :, None] & ((ix >= 0) & (ix < w[:, None]))[:, None]
    gy, gx = (iy.clamp(min=0).minimum(h[:, None] - 1) + oy[:, None])[:, :, None], (ix.clamp(min=0).minimum(w[:, None] - 1) + ox[:, None])[:, None]
    px = x[torch.arange(n, device=d)[:, None, None], :, gy, gx].permute(0, 3, 1, 2)
    rows, cols = torch.arange(x.shape[2], device=d)[None], torch.arange(x.shape[3], device=d)[None]
    line = lambda k, size, off, full: torch.where((k >= off[:, None]) & (k < (off + size)[:, None]), 0.0, float("nan"))[:, None] + full
    b = torch.arange(n, device=d); border = torch.cat([line(cols, w, ox, x[b, :, oy]), line(cols, w, ox, x[b, :, oy + h - 1]), line(rows, h, oy, x[b, :, :, ox]), line(rows, h, oy, x[b, :, :, ox + w - 1])], 2)
    fill = border.nanmedian(2).values.floor(); px = torch.where(inside[:, None], px, fill[:, :, None, None])
    c = (torch.arange(DRAWN_INPUT, device=d, dtype=x.dtype) + 0.5) / DRAWN_INPUT; g = 2 * c[None] * side[:, None] / S - 1; grid = torch.stack([g[:, None].expand(-1, DRAWN_INPUT, -1), g[:, :, None].expand(-1, -1, DRAWN_INPUT)], -1)
    return F.grid_sample(px, grid, mode="bicubic", padding_mode="border", align_corners=False).round().clamp(0, 255)


def _render_chunk(q: dict, A: dict, textures):
    import torch
    import torch.nn.functional as F
    d = A["field"].device; f32 = torch.float32; T = {k: torch.as_tensor(v, device=d, dtype=torch.bool if v.dtype == bool else torch.long if v.dtype.kind in "iu" else f32) for k, v in q.items() if v.dtype.kind in "biuf"}
    n = len(q["h"]); Hc, Wc = int(q["h"].max()) + 2 * PAD, int(q["w"].max()) + 2 * PAD; e = lambda v: v[:, None, None]; cl = lambda v: v[:, :, None, None]
    y1, x1 = torch.arange(Hc, device=d, dtype=f32) + 0.5 - PAD, torch.arange(Wc, device=d, dtype=f32) + 0.5 - PAD; Y, X = y1[None, :, None], x1[None, None]   # source px, at pixel centres
    wave = [torch.sin(e(T["fold_k"][:, i, 0]) * X + e(T["fold_k"][:, i, 1]) * Y + e(T["fold_ph"][:, i])) for i in (0, 1)]
    wave2 = [torch.sin(e(T["fold_k"][:, i, 1]) * X - e(T["fold_k"][:, i, 0]) * Y + e(T["fold_ph"][:, 2 + i])) for i in (0, 1)]
    bend = torch.stack([sum(e(T["fold_amp"][:, i]) * v[i] for i in (0, 1)) for v in (wave, wave2)], 1) / math.sqrt(2)
    bend = F.interpolate(bend, scale_factor=SS, mode="bilinear", align_corners=False)
    y8, x8 = (torch.arange(Hc * SS, device=d, dtype=f32) + 0.5) / SS - PAD, (torch.arange(Wc * SS, device=d, dtype=f32) + 0.5) / SS - PAD; Y8, X8 = y8[None, :, None], x8[None, None]
    ax, ay = X8 - e(T["cx"]) + bend[:, 0], Y8 - e(T["cy"]) + bend[:, 1]; M = T["Hinv"]; m = lambda i, j: e(M[:, i, j]); z = m(2, 0) * ax + m(2, 1) * ay + m(2, 2)
    u, v = (m(0, 0) * ax + m(0, 1) * ay + m(0, 2)) / z, (m(1, 0) * ax + m(1, 1) * ay + m(1, 2)) / z       # px on the cloth, from the number's middle
    ch, cw = A["field"].shape[-2:]; s = e(T["scale"]); dist = None
    for k in (0, 1):
        g = torch.stack([(u - e(T["off"][:, k])) / s * (2 * ATLAS_PX / cw), v / s * (2 * ATLAS_PX / ch)], -1)
        o = F.grid_sample(A["field"][T["set"], T["digits"][:, k]][:, None], g, mode="bilinear", padding_mode="border", align_corners=False)[:, 0]; dist = o if dist is None else torch.maximum(dist, o)
    dist = (dist + e(T["shift"])) * s; box = lambda c: F.avg_pool2d(c[:, None].float(), SS)[:, 0]
    dx, dy = X8 - e(T["cov_p"][:, 0]), Y8 - e(T["cov_p"][:, 1]); nx, ny = e(T["cov_n"][:, 0]), e(T["cov_n"][:, 1])
    cov = box(e(T["cov_on"]) & (dx * nx + dy * ny < 0) & ((-dx * ny + dy * nx - e(T["cov_at"])).abs() < e(T["cov_half"])))
    ink, o1, o2 = box(dist > 0), box(dist > -e(T["ol1"])), box(dist > -e(T["ol2"]))
    lg = torch.stack([(u - e(T["line_xy"][:, 0])) / e(T["line_wh"][:, 0]) * 2, (v - e(T["line_xy"][:, 1])) / e(T["line_wh"][:, 1]) * 2], -1)
    line = box(F.grid_sample(A["strips"][T["strip"]][:, None], lg, mode="bilinear", padding_mode="zeros", align_corners=False)[:, 0] > 0.5) * e(T["line_on"])
    stripe = box(torch.remainder(X8 * e(T["stripe_k"][:, 0]) + Y8 * e(T["stripe_k"][:, 1]) + e(T["stripe_ph"]), 1) < e(T["stripe_duty"])) * e(T["stripe_amp"])
    panel = ((X < e(T["panel"][:, 0])) | (X > e(T["w"] - T["panel"][:, 1]))).float().expand(n, Hc, Wc)
    del dist, u, v, ax, ay, z, bend, lg, dx, dy
    base = cl(T["kit"]).expand(n, 3, Hc, Wc).clone(); inkc = T["ink"]
    if textures is not None and len(textures):
        use = T["texture"] >= 0; pick = (T["texture"].clamp(min=0) * len(textures)).long().clamp(max=len(textures) - 1); tex = F.interpolate(textures[pick].float(), size=(Hc, Wc), mode="bilinear", align_corners=False)
        tex = torch.where(cl(T["flip"][:, None]), tex.flip(3), tex); lum = torch.tensor([0.299, 0.587, 0.114], device=d); g0 = (tex.mean((2, 3)) * lum).sum(1); want = T["contrast"]
        up = torch.where(T["light"], (g0 + want <= 255) | (255 - g0 >= g0), (g0 - want < 0) & (255 - g0 > g0)); grey = torch.where(up, (g0 + want).clamp(max=255), (g0 - want).clamp(min=0))
        have = (T["ink"] * lum).sum(1); shifted = (T["ink"] - have[:, None]) * (torch.minimum(grey, 255 - grey) / torch.minimum(have, 255 - have).clamp(min=1)).clamp(max=1)[:, None] + grey[:, None]
        base = torch.where(cl(use[:, None]), tex, base); inkc = torch.where(use[:, None], shifted.clamp(0, 255), inkc)
    over = lambda a, c, x: x + (cl(c) - x) * a[:, None]
    x = base + stripe[:, None]; x = over(panel, T["panel_c"], x); x = over(line, torch.where(T["line_same"][:, None], inkc, T["line_c"]), x)
    has = e(T["has"]).float(); x = over(o2 * has, T["ol2_c"], x); x = over(o1 * has, T["ol1_c"], x); x = over(ink * has, inkc, x)
    x = x * (1 + e(T["shade"][:, 0]) * wave[0] + e(T["shade"][:, 1]) * wave[1])[:, None]; x = over(cov, T["cover_c"], x).clamp(0, 255)
    # source size from here on: optics, sharpening, noise, compression
    r = torch.arange(-8, 9, device=d, dtype=f32); steps = torch.linspace(-0.5, 0.5, 11, device=d)
    kx, ky = r[None, None] - steps[None, :, None] * T["motion"][:, 0][:, None, None], r[None, None] - steps[None, :, None] * T["motion"][:, 1][:, None, None]
    kern = lambda s2: (lambda k: k / k.sum((1, 2), keepdim=True))(torch.einsum("nty,ntx->nyx", torch.exp(-ky ** 2 / (2 * s2[:, None, None])), torch.exp(-kx ** 2 / (2 * s2[:, None, None]))))
    s2 = T["blur"] ** 2; hal = e(T["halo"]); K = (1 + hal) * kern(s2) - hal * kern(s2 + 1.0)
    x = F.conv2d(F.pad(x, (8, 8, 8, 8), mode="replicate").reshape(1, 3 * n, Hc + 16, Wc + 16), K.repeat_interleave(3, 0)[:, None], groups=3 * n).reshape(n, 3, Hc, Wc)
    ry, rx = (T["noise_at"][:, :1] + torch.arange(Hc, device=d)) % 512, (T["noise_at"][:, 1:] + torch.arange(Wc, device=d)) % 512; nz = A["noise"][:, ry[:, :, None], rx[:, None]].permute(1, 0, 2, 3)
    x = (x + cl(T["noise"][:, None]) * (0.9 * nz[:, :1] + 0.44 * nz[:, 1:])).clamp(0, 255)
    up16 = lambda k: (k + 15 + 15) // 16 * 16; J, I = up16(Hc), up16(Wc); gy, gx = T["grid"][:, 0], T["grid"][:, 1]
    iy, ix = (torch.arange(J, device=d)[None] - gy[:, None]).clamp(0, Hc - 1), (torch.arange(I, device=d)[None] - gx[:, None]).clamp(0, Wc - 1)
    x = x[torch.arange(n, device=d)[:, None, None], :, iy[:, :, None], ix[:, None]].permute(0, 3, 1, 2); x = compress(x, q["quality"]).round()
    return to_input(x, T["h"], T["w"], gy + PAD, gx + PAD).to(torch.uint8), (ink * (1 - cov))


def atlas_to(atlas: dict, device="cpu") -> dict:
    """The arrays of an atlas that render needs, as tensors on a device."""
    import torch
    return {k: torch.as_tensor(atlas[k], device=device) for k in ("field", "strips", "noise")}


def render(q: dict, tensors: dict, textures=None, chunk: int = 64):
    """The pictures of the parameters q, (n, 3, 64, 64) uint8 RGB on the device of `tensors` (atlas_to). textures: (m, 3, H, W) uint8 tensor of real cloth or None."""
    import torch
    order = np.argsort(q["h"] // 7 * 100 + q["w"], kind="stable"); parts = [_render_chunk({k: v[order[i:i + chunk]] for k, v in q.items()}, tensors, textures)[0] for i in range(0, len(order), chunk)]
    out = torch.cat(parts); back = torch.empty_like(out); back[torch.as_tensor(order, device=out.device)] = out
    return back


def labels(q: dict) -> dict:
    """{"readable", "tens", "units"} arrays; tens and units are 0 where the sample is unreadable (and must not be used there)."""
    cls = np.array([number_classes(x) for x in LEGAL_NUMBERS]); c = np.where(q["readable"][:, None], cls[np.maximum(q["number"], 0)], 0)
    return {"readable": q["readable"].astype(np.float32), "tens": c[:, 0].astype(np.int64), "units": c[:, 1].astype(np.int64)}


def draw_batch(seed, n: int, atlas: dict, tensors: dict | None = None, spec: dict | None = None, textures=None, **kw) -> tuple:
    """(pictures, labels, parameters) of one batch; seed: an int or a list of ints. The same seed gives the same batch."""
    q = compose(np.random.default_rng(seed), n, atlas, spec, **kw)
    return render(q, tensors or atlas_to(atlas), textures), labels(q), q
