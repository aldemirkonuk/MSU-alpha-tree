#!/usr/bin/env python3
"""Train the small jersey-number reader on drawn numbers (decision record 03, amendment of 2026-12-26), and test it on drawn numbers.
  PYTHONPATH=src python tools/vision/jersey_train.py --selfcheck                          (CPU, under a minute: the loop overfits a tiny drawn set)
  PYTHONPATH=src python tools/vision/jersey_train.py sheet --out PRIVATE.png [--fonts DIR] (a contact sheet of drawn samples, to look at)
  PYTHONPATH=src python tools/vision/jersey_train.py fonts --out DIR [--fetch]            (check the pinned font files; --fetch downloads them first, Colab only)
  PYTHONPATH=src python tools/vision/jersey_train.py negatives --game G32 --pair CLIP.mp4 TRACKS.json [--pair ...] --out RUNTIME_DISK.npz
  PYTHONPATH=src python tools/vision/jersey_train.py train --fonts DIR --out WEIGHTS.npz --agg TRAIN.json [--negatives NPZ] [--samples 3000000] [--max-minutes 60]
  PYTHONPATH=src python tools/vision/jersey_train.py gate --fonts DIR --weights WEIGHTS.npz --agg GATE.json [--calib-n 20000] [--gate-n 20000]

SECOND ATTEMPT (record 03, amendment "second attempt at the drawn-number reader"; notebook vision_jersey_train_colab.ipynb runs the first six on a free T4):
  jersey_train.py fonts --second --out DIR --fetch       fetches and checks all fonts, prints the digits of the new ones and the id of the font list (CPU)
  jersey_train.py dry    --fonts DIR --first ATTEMPT1.npz --negatives NPZ --agg DRY.json      every step below at toy size; fails within minutes, judges nothing
  jersey_train.py ladder --fonts DIR --first ATTEMPT1.npz --agg LADDER.json                   attempt 1 on training and spent fonts, then with one thing made mild
  jersey_train.py arms   --fonts DIR --first ATTEMPT1.npz --negatives NPZ --agg ARMS.json     four short training arms on shared pictures; their weights are thrown away
  jersey_train.py first  --fonts DIR --first ATTEMPT1.npz --font-list ID --agg FIRST.json     attempt 1 on gates D and E in unseen fonts, once
  jersey_train.py rules  --ladder .. --arms .. --first-gates .. --agg PILOT.json              the fixed reading and the fixed action
  jersey_train.py train2 --pilot PILOT.json --state PRIVATE_DIR ...                           the one full run, resumable; refuses unless the pilot said "full_run"
  jersey_train.py gate2  --pilot PILOT.json --first .. --weights .. --font-list ID --agg ..   gate D, then gate E, once; the verdicts are written into the weights file

train: the pictures of jersey_synth (drawn on the training device, never stored), AdamW, cosine schedule. The first TIMED_STEPS steps
are timed; the number of steps is then set so that the run ends inside --max-minutes, and the estimate is printed. Two temperatures
are fitted on a drawn calibration split (training fonts, other seeds).
gate: gate D of the first amendment, on the two fonts that training never saw; it stays computable with its own fonts and seed. The reader
now asks for the record of gate2, which gate2 writes INTO the weights file, and refuses attempt 1 in every case. Nothing here opens a clip except `negatives`, and that only for training game G32.

FONTS: six families from https://github.com/google/fonts at one commit, all under the SIL Open Font License 1.1 (each OFL.txt was read on
2026-12-25; the licence text is the same in all six). The licence permits use, and says it does not reach documents made with the
fonts; that it does not bind trained weights either is a reading, not legal advice. Files are pinned by git blob id; any other
content stops the run. No font file is in this repository.

REAL CLOTH: `negatives` cuts, from G32 only, shorts patches (box rows 0.50 to 0.70, touched by no other box) and torso crops that another
box covers by more than 60 percent; none reaches into the head rows of another box. They are examples of "no readable number" with
weight 0.3, and the shorts patches also serve as cloth under drawn numbers. The file is private and belongs on the runtime disk only."""
from __future__ import annotations

import argparse, hashlib, inspect, io, json, math, os, sys, time, urllib.parse, urllib.request
import numpy as np
from msu_alpha.vision import jersey, jersey_synth as synth

SEED = 20261226
FONT_REPO, FONT_COMMIT = "google/fonts", "ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
FONT_FILES = {   # path under ofl/: (git blob id, bytes); read from the repository's listing at FONT_COMMIT
    "graduate/Graduate-Regular.ttf": ("8e91dc9a24dcf2914b978fb8fa93c15cc083cc15", 59296), "graduate/OFL.txt": ("ae57c28a9d45cf94b0a12bdd11b29a592a39940c", 4513),
    "squadaone/SquadaOne-Regular.ttf": ("91d48ee818f7a23d3eb722ffd466f8d93bc6984c", 19072), "squadaone/OFL.txt": ("7d355851881f9b62f2a5f56a8b8ebfb6c618f574", 4420),
    "anton/Anton-Regular.ttf": ("4d65707db9d8663ccfa99cd28cd3a4e0025be178", 170812), "anton/OFL.txt": ("93feddee37145696e123ea65a6772cab09663f9e", 4484),
    "saira/Saira[wdth,wght].ttf": ("b7e017b39f1b3b82daeeccbd21c6c1f1cc3965b5", 483700), "saira/OFL.txt": ("38d9b88131f7d2f8ef7fdb0d48e4c9e8aa3fd35d", 4386),
    "quantico/Quantico-Regular.ttf": ("324c2efd92dd1f6f012fad52fb5c9020ebf3a51a", 20940), "quantico/Quantico-Bold.ttf": ("360da004b90c32f49cdf25c7c6a970387f52691d", 20896),
    "quantico/OFL.txt": ("79305901bf0515272291251b764a08171635a53f", 4422),
    "teko/Teko[wght].ttf": ("1a9168e40358ab6ce3886270f8b0f091d13a6974", 292108), "teko/OFL.txt": ("11fd1f04d16d1f3d65bb3e7de7dab7daeb7fab42", 4385)}
TRAIN_SETS = (("graduate", "graduate/Graduate-Regular.ttf", None), ("squada", "squadaone/SquadaOne-Regular.ttf", None), ("anton", "anton/Anton-Regular.ttf", None),
              ("saira", "saira/Saira[wdth,wght].ttf", {"Weight": 600, "Width": 100}), ("saira", "saira/Saira[wdth,wght].ttf", {"Weight": 700, "Width": 75}))
HELD_OUT_SETS = (("quantico", "quantico/Quantico-Regular.ttf", None), ("quantico", "quantico/Quantico-Bold.ttf", None),
                 ("teko", "teko/Teko[wght].ttf", {"Weight": 500}), ("teko", "teko/Teko[wght].ttf", {"Weight": 700}))
REAL_SHARE, REAL_WEIGHT = 0.10, 0.3      # real G32 patches: this share of a batch (inside the 45 percent unreadable), each with this weight
REAL_GAME, REAL_COVER = "G32", 0.60
TIMED_STEPS, WARMUP = 200, 200
LR, DECAY = 2e-3, 0.05
GATE_ACCURACY, GATE_FALSE, FALSE_RP = 0.80, 0.01, jersey.FuseParams.contra_rp   # gate D, fixed before anything was trained
GATE_MIN_N = 20000               # the reader takes no gate judged on fewer drawn samples of each part than this: a handful passes by luck
LETTER_STRIPS = 256              # lettering strips of an atlas

# -------- the second attempt; every number here was fixed before anything was scored with it
SEED_2 = 20261327
FIRST_WEIGHTS_SHA = "6c0df338e89a649da36604dd5ae9780fecaf0a80e3cf11bbe3427f69362466b6"   # attempt 1: barred from real crops whatever a file says
FIRST_GATE_D = 0.6865            # its exact share on Quantico and Teko (results/vision/jersey_run3_gate.json), printed beside every new gate D
UNSEEN_FILES = {   # three fonts for gates D and E, then three reserves in the order in which they step in
    "alumnisanscollegiateone/AlumniSansCollegiateOne-Regular.ttf": ("6f897b5cdca1130c605eb7995ef75b9bcf5528cc", 163484), "alumnisanscollegiateone/OFL.txt": ("b0835e05b21dd3b1d460402564c4de168f1cdcab", 4418),
    "chakrapetch/ChakraPetch-Bold.ttf": ("76369fffa44ba7a70dd85b0f8563e1726b96182c", 78384), "chakrapetch/OFL.txt": ("9cee5a5b7f6f704414504ac9df37ae3b11b45264", 4396),
    "changaone/ChangaOne-Regular.ttf": ("31af66874c8531f3e4a19af96cab9ea4e1f58ff3", 22736), "changaone/OFL.txt": ("dfcd940d987bab56cba5d60b46be44e59ca17797", 4396),
    "bigshouldersdisplay/BigShouldersDisplay[wght].ttf": ("abb8c8d40a9824c48e206dd293a2aa2e1dd692f7", 219532), "bigshouldersdisplay/OFL.txt": ("b5a4e0dff07361d6a5da5d7bb403796d3e08a8be", 4396),
    "russoone/RussoOne-Regular.ttf": ("ba837270804167268bcd395a8a063ac26a77b72c", 39124), "russoone/OFL.txt": ("7a9a50091e7b1a84aa9253c4920a3d339cc00478", 4390),
    "staatliches/Staatliches-Regular.ttf": ("9795b3a5734975b4d88fb24b2e3661f52ab1e498", 63316), "staatliches/OFL.txt": ("38df293632032a5a5e06a357c16fcd3c6211d3c3", 4386)}
EXTRA_FILES = {    # six more training families, used only when the pilot shows the cause "fonts"
    "bebasneue/BebasNeue-Regular.ttf": ("c328c6e08b20a20a1de47d823e007ee73812a438", 61400), "bebasneue/OFL.txt": ("da9571488f44176ef90d7f10c0f402c8be74db67", 4337),
    "oswald/Oswald[wght].ttf": ("d1a3b9cb1325bf20b3a06ef9849d21c411212a3b", 172088), "oswald/OFL.txt": ("4d4e319b6114be0174e6de5d8090408f78dc65b8", 4483),
    "barlowcondensed/BarlowCondensed-Bold.ttf": ("9e480f467d703009e3abfce290b2ec2b7d24e188", 109912), "barlowcondensed/OFL.txt": ("2f22ba6ca4dbc12145ae40b14c3368f387cba0e2", 4377),
    "archivoblack/ArchivoBlack-Regular.ttf": ("82d07de3b84ed4428f6a302b70f4b555148dfeb0", 90988), "archivoblack/OFL.txt": ("8894736938f94c6c7a81f27501f26151c412fcbc", 4492),
    "alfaslabone/AlfaSlabOne-Regular.ttf": ("0158f184619023509f750ad3def1c39be2bd7872", 97376), "alfaslabone/OFL.txt": ("211557706419756d1f526285f044e27a39f9466f", 4523),
    "rokkitt/Rokkitt[wght].ttf": ("689edc470718a4d1dec4598435d772157e6bd18a", 133344), "rokkitt/OFL.txt": ("ba0ed69158780de4ecd4994b095ba115d6c2a941", 4483)}
UNSEEN_CANDIDATES = (("alumni", "alumnisanscollegiateone/AlumniSansCollegiateOne-Regular.ttf", None), ("chakra", "chakrapetch/ChakraPetch-Bold.ttf", None), ("changa", "changaone/ChangaOne-Regular.ttf", None),
                     ("bigshoulders", "bigshouldersdisplay/BigShouldersDisplay[wght].ttf", {"Weight": 700}), ("russo", "russoone/RussoOne-Regular.ttf", None), ("staatliches", "staatliches/Staatliches-Regular.ttf", None))
UNSEEN = ("alumni", "chakra", "changa")   # THE FONT LIST of gates D and E. A name may be replaced by the next reserve only for a failed check or a digit nobody can recognise, and only before any weights are scored on it
EXTRA_SETS = (("bebas", "bebasneue/BebasNeue-Regular.ttf", None), ("oswald", "oswald/Oswald[wght].ttf", {"Weight": 600}), ("barlow", "barlowcondensed/BarlowCondensed-Bold.ttf", None),
              ("archivo", "archivoblack/ArchivoBlack-Regular.ttf", None), ("alfa", "alfaslabone/AlfaSlabOne-Regular.ttf", None), ("rokkitt", "rokkitt/Rokkitt[wght].ttf", {"Weight": 700}))
DIGIT_HEIGHT_SPREAD = 0.08       # new fonts only: (tallest - lowest digit) / tallest as the font draws them; old-style digits would be stretched to one height unnoticed
SPENT = ("quantico", "teko")     # seen once by gate D: they diagnose in the pilot and stand beside the new gate, and never enter the full run's training
PILOT_N, PILOT_STEPS, PILOT_LEAST_STEPS = 20000, 3000, 2000
ARMS = {"L": ("attempt 1", "pool", 1e-3, "shared"), "F": ("attempt 1", "pool", 1e-3, "192 shared and 64 in the spent fonts"), "S0": ("scratch", "pool", 2e-3, "shared"), "N": ("scratch", "map", 2e-3, "shared")}   # start, head, peak learning rate, batch
CAUSES = {"length": ("L", "attempt_1", "training", 3), "net": ("N", "S0", "training", 3), "fonts": ("F", "L", "spent", 5)}   # shown when the first beats the second by at least this many points on these fonts
BEST_ARM_FLOOR = 0.75            # with attempt 1 past gate E 1 to 3, gate D's 80 percent is required; under this in TRAINING fonts it is out of reach
GATE_E = {"per_family": 1667, "blank": 5000, "half_hidden": 2000, "least_readable_looks": 3, "margin_coverage": 5.0, "margin_errors": 3.0, "named_right": 0.80, "named_right_each_family": 0.70, "error_bound": 0.01, "points_over_attempt_1": 5}
FULL_SAMPLES = {True: 6_000_000, False: 3_000_000}     # by "length" shown or not
STATE_EVERY, STATE_KEEP = 500, 2


# ---------------------------------------------------------------- fonts

def blob_id(data: bytes) -> str:
    """git's id of a file's content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def check_fonts(folder: str, files: dict | None = None) -> dict:
    """{path: sha256} of the pinned font files (default: those of the first attempt) under folder; RuntimeError when one is missing, changed, or has no OFL text beside it."""
    out = {}
    for f, (want, size) in (FONT_FILES if files is None else files).items():
        p = os.path.join(folder, f)
        data = open(p, "rb").read() if os.path.isfile(p) else b""
        if len(data) != size or blob_id(data) != want:
            raise RuntimeError(f"font file {f} is missing or is not the pinned content; nothing is drawn")
        if f.endswith("OFL.txt") and (b"SIL OPEN FONT LICENSE Version 1.1" not in data or b"to use, study, copy" not in data):
            raise RuntimeError(f"{f} is not the SIL Open Font License 1.1")
        out[f] = hashlib.sha256(data).hexdigest()
    return out


FETCH_WAITS_S = (5, 15, 45, 120, 240)   # waits between tries; the first Colab run died on one 503 of the file server


def fetch(url: str, waits=FETCH_WAITS_S) -> bytes:
    """The bytes at url. A busy server (429, 5xx) or a broken connection is tried again after each wait; any other answer (404) stops at once.
    What comes back is not trusted here: check_fonts compares every file with its pinned id."""
    for wait in (*waits, None):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except OSError as e:   # HTTPError, URLError, time-outs and reset connections are all OSErrors
            code = getattr(e, "code", None)
            if wait is None or (code is not None and code != 429 and code < 500):
                raise
            print(f"font server: {e}; next try in {wait} s", flush=True); time.sleep(wait)


def fetch_fonts(folder: str, files: dict | None = None) -> None:
    for f in FONT_FILES if files is None else files:
        url = f"https://raw.githubusercontent.com/{FONT_REPO}/{FONT_COMMIT}/ofl/" + urllib.parse.quote(f); p = os.path.join(folder, f); os.makedirs(os.path.dirname(p), exist_ok=True)
        data = fetch(url)
        with open(p, "wb") as fh:
            fh.write(data)


def digit_shapes(folder: str) -> list[str]:
    """Which digit of which font is not one piece with its usual holes: as the font draws it and as the atlas keeps it, with a small text
    picture of every odd one. Changes nothing; for reading a stop of the font step."""
    out = []
    for name, f, axes in (*TRAIN_SETS, *HELD_OUT_SETS):
        for d, m in enumerate(synth.font_digits(os.path.join(folder, f), axes)):
            field = synth._field(m)[0]; raw, kept, want = synth._shape(m), synth._shape(field > 0), synth.HOLES[d]
            odd = [k for k, v in (("font", raw), ("atlas", kept)) if v[0] != 1 or (want is not None and v[1] != want)] + (["four differs"] if want is None and raw != kept else [])
            if odd:
                on = field > 0; on = on[on.any(1)][:, on.any(0)]
                out.append(f"{name} {axes or ''} digit {d}: (pieces, holes) font {raw}, atlas {kept}, usual (1, {want}); odd: {odd}")
                out += ["    " + "".join("#" if v else "." for v in row) for row in on[::2]]
    return out or ["every digit of every font is one piece with its usual holes"]


def unseen_sets() -> tuple:
    return tuple(next(c for c in UNSEEN_CANDIDATES if c[0] == n) for n in UNSEEN)


def font_list_id() -> str:
    """Id of the font list of gates D and E as it stands in this file. Whoever has looked at the printed digits passes it on; another list has another id."""
    return hashlib.sha256(json.dumps([list(UNSEEN), {f: v[0] for f, v in UNSEEN_FILES.items()}, DIGIT_HEIGHT_SPREAD], sort_keys=True).encode()).hexdigest()[:12]


def digit_height_spread(masks) -> float:
    """(tallest - lowest) / tallest digit of a font as it draws them."""
    h = [int(np.ptp(np.nonzero(m)[0])) + 1 for m in masks]; return (max(h) - min(h)) / max(h)


def new_font(folder: str, name: str, f: str, axes) -> tuple:
    """(name, family, ten masks) of a font of the second attempt; refuses digits of unequal height (build_atlas then refuses broken shapes)."""
    m = synth.font_digits(os.path.join(folder, f), axes); d = digit_height_spread(m)
    if d > DIGIT_HEIGHT_SPREAD:
        raise ValueError(f"font {name}: its digits differ in height by {d:.0%}, at most {DIGIT_HEIGHT_SPREAD:.0%} is allowed")
    return name, name, m


def digit_picture(masks) -> list:
    """The ten digits as text, five in a row, as the atlas keeps them."""
    out = []
    for k in (0, 5):
        cells = [synth._field(m)[0][::3, ::2] > 0 for m in masks[k:k + 5]]; out += ["    " + "|".join("".join("#" if v else "." for v in c[r]) for c in cells) for r in range(len(cells[0])) if any(c[r].any() for c in cells)] + [""]
    return out


def second_fonts_report(folder: str) -> dict:
    """{"lines": text to print, "failed": {font: why}, "list": UNSEEN, "usable_list": the first three candidates that pass, "font_list_id"}. The eye decides about digits nobody can recognise; this only prints them."""
    lines, failed = [], {}
    for name, f, axes in (*UNSEEN_CANDIDATES, *EXTRA_SETS):
        masks = synth.font_digits(os.path.join(folder, f), axes); why = ""
        try:
            new_font(folder, name, f, axes); synth.build_atlas([(name, name, masks)], 0, n_strips=1)
        except ValueError as e:
            why = failed[name] = str(e)
        lines += [f"{name} ({'gates D and E' if name in UNSEEN else 'extra training family' if (name, f, axes) in EXTRA_SETS else 'reserve'}): " + (f"FAILED, {why}" if why else f"checks passed, digit heights within {digit_height_spread(masks):.1%}"), *digit_picture(masks)]
    good = [n for n, _, _ in UNSEEN_CANDIDATES if n not in failed]; out = {"failed": failed, "list": list(UNSEEN), "usable_list": good[:3], "font_list_id": font_list_id()}
    lines.append(f"FONT LIST {', '.join(UNSEEN)}: " + (f"every check passed. If every digit above can be recognised, its id is {out['font_list_id']}" if not set(UNSEEN) & set(failed) else f"NOT USABLE. By the fixed order it becomes {', '.join(good[:3])}: change UNSEEN in jersey_train.py, commit, and run this step again"))
    return {"lines": lines, **out}


ATLASES = {"train": SEED, "held_out": SEED + 1, "joint": SEED_2 + 1, "spent": SEED_2 + 2, "unseen": SEED_2 + 3, "train_plus": SEED_2 + 4}     # which glyphs: seed of their lettering and noise


def atlases(folder: str, which: str) -> dict:
    """The glyph atlas of the training sets (fonts and block digits) or of the held-out fonts; for the second attempt also "joint" (both, for
    paired samples), "spent" (the held-out fonts with other lettering), "unseen" (gates D and E) and "train_plus" (with the extra families).
    folder "" = block digits only (tests, sheets), under stand-in family names where the second attempt needs several.
    Every atlas has lettering of its own (other strings) and other noise: a gate that showed the net
    the very strips it was trained on would measure memory, not false reads."""
    seed = ATLASES[which]
    if not folder:
        blocks = synth.block_sets(); names = {"joint": ("block",) * 4 + SPENT, "spent": SPENT * 3, "unseen": UNSEEN * 2}.get(which)
        return synth.build_atlas([(n, f, m) for (n, _, m), f in zip(blocks, names)] if names else blocks, seed, n_strips=LETTER_STRIPS)
    check_fonts(folder); sets = {"train": TRAIN_SETS, "joint": TRAIN_SETS + HELD_OUT_SETS, "train_plus": TRAIN_SETS, "unseen": ()}.get(which, HELD_OUT_SETS); new = {"unseen": unseen_sets(), "train_plus": EXTRA_SETS}.get(which, ())
    if new:
        check_fonts(folder, UNSEEN_FILES if which == "unseen" else EXTRA_FILES)
    glyphs = [(f"{fam}_{i}", fam, synth.font_digits(os.path.join(folder, f), axes)) for i, (fam, f, axes) in enumerate(sets)] + [new_font(folder, *c) for c in new]
    letters = {"train": TRAIN_SETS[:3], "joint": TRAIN_SETS[:3] + HELD_OUT_SETS, "train_plus": TRAIN_SETS[:3] + EXTRA_SETS, "unseen": new}.get(which, HELD_OUT_SETS)
    return synth.build_atlas(glyphs + (synth.block_sets() if which in ("train", "joint", "train_plus") else []), seed, [os.path.join(folder, f) for _, f, _ in letters], LETTER_STRIPS)


# ---------------------------------------------------------------- real cloth (G32 only)

def negative_rects(rows, frame_wh) -> list:
    """[(kind, rect)] for the boxes of one frame, rows = [(track id, box)]: "shorts" patches no other box touches, and "covered"
    torso crops of which another box covers more than REAL_COVER. None reaches into another box's head rows."""
    out = []
    for tid, box in rows:
        c = jersey.torso_crop(box, frame_wh)
        if not c["ok"]:
            continue
        others = [b for t, b in rows if t != tid]; s = jersey.shorts_rect(c["rect"], box, frame_wh)
        if s and jersey.occluded_share(s, others) == 0:
            out.append(("shorts", s))
        if jersey.occluded_share(c["rect"], others) > REAL_COVER and not jersey.shows_another_head(c["rect"], others):
            out.append(("covered", c["rect"]))
    return out


def cut_negatives(pairs, out: str, every: int = 10, limit: int = 8000) -> dict:
    """Write the patches of the (clip, tracks) pairs to `out` (npz, private, runtime disk): "input" (n, 64, 64, 3) RGB uint8 as the
    reader gets them, "covered" (n,), "cloth" (m, 3, 58, 78) RGB uint8 of the shorts patches. Returns counts."""
    import cv2
    from msu_alpha.vision import video
    X, kind, cloth = [], [], []; frames = 0
    for clip, tracks in pairs:
        by_f = {}
        for row in json.load(open(tracks))["tracks"]:
            by_f.setdefault(int(row[0]), []).append((int(row[1]), [float(v) for v in row[2]]))
        for f, im in video.frames(clip, step=every):
            frames += 1
            for k, (x0, y0, x1, y1) in negative_rects(by_f.get(f, []), (im.shape[1], im.shape[0])):
                px = im[y0:y1, x0:x1]; X.append(jersey.drawn_input(px)[..., ::-1]); kind.append(k == "covered")
                if k == "shorts":
                    cloth.append(cv2.resize(px, (78, 58), interpolation=cv2.INTER_LINEAR)[..., ::-1].transpose(2, 0, 1))
    if not X or not cloth:
        raise RuntimeError("no patch was cut from the clips")
    rng = np.random.default_rng([SEED, 5]); i = np.sort(rng.permutation(len(X))[:limit]); j = np.sort(rng.permutation(len(cloth))[:limit // 2])
    np.savez(out, input=np.stack([X[k] for k in i]), covered=np.array(kind)[i], cloth=np.stack([cloth[k] for k in j]))
    return {"game": REAL_GAME, "clips": len(pairs), "frames_read": frames, "every": every, "patches_cut": len(X), "patches_kept": len(i), "of_those_covered_torso": int(np.array(kind)[i].sum()), "cloth_textures": len(j)}


# ---------------------------------------------------------------- the network file

META_IN_SHA = ("channels", "blocks", "temperature_readable", "temperature_digits")


def sha_arrays(arrays: dict, meta: dict) -> str:
    """Hash of everything that decides a read: the arrays, the shape of the net and the two temperatures (not the gate's verdict)."""
    h = hashlib.sha256(json.dumps({k: meta[k] for k in META_IN_SHA + (("head",) if "head" in meta else ())}, sort_keys=True).encode())   # "head" only where a file names one: attempt 1 keeps its hash
    for k in sorted(arrays):
        a = np.ascontiguousarray(arrays[k]); h.update(f"{k}|{a.dtype}|{a.shape}|".encode()); h.update(a.tobytes())
    return h.hexdigest()


def save_weights(path: str, net, meta: dict) -> dict:
    """The state of the net as plain arrays (no pickle) with its meta data; meta gets their hash."""
    arrays = {k: v.detach().cpu().numpy() for k, v in net.state_dict().items()}; meta = {**meta, "weights_sha256": sha_arrays(arrays, meta)}
    np.savez(path + ".part.npz", meta=np.array(json.dumps(meta, sort_keys=True)), **arrays); os.replace(path + ".part.npz", path)
    return meta


def load_weights(path: str, device: str = "cpu") -> tuple:
    """(net in eval mode, meta). The arrays must have the hash the meta data names."""
    import torch
    with np.load(path, allow_pickle=False) as z:
        meta = json.loads(str(z["meta"])); arrays = {k: z[k] for k in z.files if k != "meta"}
    if sha_arrays(arrays, meta) != meta["weights_sha256"]:
        raise RuntimeError("the weights file does not have the content its meta data names")
    net = jersey.drawn_net(tuple(meta["channels"]), meta["blocks"], meta.get("head", "pool")); net.load_state_dict({k: torch.as_tensor(v) for k, v in arrays.items()})
    return net.eval().to(device), meta


def logits(net, x, device: str, batch: int = 512) -> np.ndarray:
    """Logits (n, 22) of pictures x, (n, 3, 64, 64) uint8 RGB tensor."""
    import torch
    with torch.no_grad():
        return np.concatenate([net(x[i:i + batch].to(device).float().div(127.5).sub(1)).float().cpu().numpy() for i in range(0, len(x), batch)])


def drawn_logits(net, atlas, seed: list, n: int, device: str, spec=None, textures=None, batch: int = 512, **kw) -> tuple:
    """(logits, labels, parameters) of n freshly drawn samples."""
    T = synth.atlas_to(atlas, device); Z, L, Q = [], [], []
    for i in range(0, n, batch):
        x, lab, q = synth.draw_batch([*seed, i], min(batch, n - i), atlas, T, spec, textures, **kw); Z.append(logits(net, x, device)); L.append(lab); Q.append({k: q[k] for k in ("digit_h", "number", "kind", "motion", "contrast")})
    cat = lambda D: {k: np.concatenate([d[k] for d in D]) for k in D[0]}
    return np.concatenate(Z), cat(L), cat(Q)


# ---------------------------------------------------------------- training

def loss_of(z, readable, tens, units, weight):
    """Weighted mean of the cross-entropies: readable on every sample, the digits on the readable ones only."""
    import torch.nn.functional as F
    r = F.binary_cross_entropy_with_logits(z[:, 0], readable, reduction="none"); d = F.cross_entropy(z[:, 1:12], tens, reduction="none") + F.cross_entropy(z[:, 12:], units, reduction="none")
    return ((r + d * readable) * weight).sum() / weight.sum()


def lr_at(step: int, steps: int, warmup: int = WARMUP, peak: float = LR) -> float:
    return peak * (min(1.0, (step + 1) / max(1, warmup)) if step < warmup else 0.5 * (1 + np.cos(np.pi * (step - warmup) / max(1, steps - warmup))))


def one_step(net, opt, scaler, batch, amp: bool, lr: float):
    """One update; returns the loss (a tensor on the device)."""
    import torch
    for g in opt.param_groups:
        g["lr"] = float(lr)          # a plain number: a checkpoint with a NumPy scalar in it cannot be loaded safely
    x, r, t, u, w = batch
    with torch.autocast("cuda", enabled=amp):
        z = net(x.float().div(127.5).sub(1))
    loss = loss_of(z.float(), r, t, u, w); opt.zero_grad(set_to_none=True); scaler.scale(loss).backward(); scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(net.parameters(), 5.0); scaler.step(opt); scaler.update()
    return loss


def optimiser(net, amp: bool) -> tuple:
    import torch
    return torch.optim.AdamW(net.parameters(), lr=LR, weight_decay=DECAY), torch.amp.GradScaler(enabled=amp)


def fit(next_batch, net, device: str, steps: int, max_seconds: float = 1e9, warmup: int = WARMUP, timed: int = TIMED_STEPS, seconds_kept_back: float = 0.0, log=None) -> dict:
    """The loop. next_batch(step) -> (pictures uint8, readable, tens, units, weight) on `device`. After `timed` steps the plan is cut
    to what fits into max_seconds less seconds_kept_back; the schedule then runs over the steps that will be done, and the clock still stops the loop."""
    amp = device.startswith("cuda"); opt, scaler = optimiser(net, amp); net.train(); t0 = time.time(); planned, curve, per_step, i = steps, [], None, 0
    first = max(1, timed // 5)                         # the first steps start the kernels and are left out of the timing
    while i < planned:
        loss = one_step(net, opt, scaler, next_batch(i), amp, lr_at(i, planned, warmup)); i += 1
        if i == first:
            float(loss.detach()); t1 = time.time()
        if i == timed and timed > first:
            float(loss.detach()); per_step = (time.time() - t1) / (timed - first); room = i + int((max_seconds - seconds_kept_back - (time.time() - t0)) / per_step); planned = max(i, min(steps, room))
            if log:
                log(f"{per_step * 1000:.0f} ms a step; {planned} of {steps} steps planned, about {planned * per_step / 60:.0f} minutes")
        if i % max(1, steps // 20) == 0 or i == planned:
            curve.append([i, round(float(loss.detach()), 4)])
            if not np.isfinite(curve[-1][1]):
                raise RuntimeError("the loss is not a number")
            if log:
                log(f"step {i} of {planned}, loss {curve[-1][1]}, {time.time() - t0:.0f} s")
        if i % 20 == 0 and time.time() - t0 > max_seconds:
            break
    return {"steps_asked": steps, "steps_planned": planned, "steps_done": i, "ms_per_step": None if per_step is None else round(1000 * per_step, 1), "seconds": round(time.time() - t0, 1), "loss_curve": curve[-30:]}


def batches(atlas, device: str, n: int, seed: int = SEED, negatives: str = "", real_share: float = REAL_SHARE):
    """next_batch for fit: drawn samples, and with a negatives file real_share of the batch from it (at its end) (weight REAL_WEIGHT) in place of drawn unreadable ones, and its cloth under some drawn numbers."""
    import torch
    T = synth.atlas_to(atlas, device); real = cloth = None; k = 0
    if negatives:
        with np.load(negatives, allow_pickle=False) as z:
            real, cloth = torch.as_tensor(z["input"].transpose(0, 3, 1, 2).copy(), device=device), torch.as_tensor(z["cloth"], device=device)
        k = int(round(real_share * n))

    def next_batch(step: int):
        x, lab, _ = synth.draw_batch([seed, 1, step], n - k, atlas, T, None, cloth, readable_share=synth.READABLE_SHARE * n / (n - k)); w = np.ones(n, np.float32)
        lab = {a: np.concatenate([b, np.zeros(k, b.dtype)]) for a, b in lab.items()}
        if k:
            rng = np.random.default_rng([seed, 2, step]); pick = real[torch.as_tensor(rng.integers(0, len(real), k), device=device)]; flip = torch.as_tensor(rng.random(k) < 0.5, device=device)
            x = torch.cat([x, torch.where(flip[:, None, None, None], pick.flip(3), pick)]); w[n - k:] = REAL_WEIGHT
        return (x, *(torch.as_tensor(v, device=device) for v in (lab["readable"], lab["tens"], lab["units"], w)))
    return next_batch


# ---------------------------------------------------------------- calibration and gate D

def fit_temperatures(z: np.ndarray, lab: dict) -> tuple:
    """(readable, digits) temperatures with the least mean log loss, on a fixed grid of 0.25 to 4."""
    grid = np.exp(np.linspace(np.log(0.25), np.log(4), 121)); y = lab["readable"].astype(bool); ls = lambda a: a - a.max(1, keepdims=True) - np.log(np.exp(a - a.max(1, keepdims=True)).sum(1, keepdims=True)); i = np.arange(y.sum())
    nll_r = [np.logaddexp(0, np.where(y, -z[:, 0], z[:, 0]) / t).mean() for t in grid]; zz = z[y].astype(float)
    nll_d = [-(ls(zz[:, 1:12] / t)[i, lab["tens"][y]] + ls(zz[:, 12:] / t)[i, lab["units"][y]]).mean() for t in grid]
    return round(float(grid[int(np.argmin(nll_r))]), 4), round(float(grid[int(np.argmin(nll_d))]), 4)


def calibration_error(conf, right, bins: int = 15) -> float | None:
    """Expected calibration error over equal-width bins."""
    conf, right = np.asarray(conf, float), np.asarray(right, float)
    if not len(conf):
        return None
    b = np.minimum((conf * bins).astype(int), bins - 1); return round(float(sum(abs(conf[b == k].mean() - right[b == k].mean()) * (b == k).mean() for k in range(bins) if (b == k).any())), 4)


def judge(z, lab, q, temps) -> dict:
    """Per sample: r (capped as in the fusion), the top number's probability, is it right."""
    r, t, u = jersey.split_logits(z, *temps); p = jersey.number_probs(t, u); return {"r": np.minimum(r, jersey.FuseParams.r_cap), "raw_r": r, "top": p.max(1), "right": p.argmax(1) == q["number"], "readable": lab["readable"].astype(bool), **q}


def gate_verdict(right: int, readable: int, false: int, blanks: int) -> dict:
    acc, fr = right / max(readable, 1), false / max(blanks, 1)
    return {"exact_number_accuracy": {"k": right, "n": readable, "share": round(acc, 4), "interval_95_wilson": jersey.wilson(right, readable), "needs_at_least": GATE_ACCURACY},
            "false_reads_on_blanks": {"k": false, "n": blanks, "share": round(fr, 4), "interval_95_wilson": jersey.wilson(false, blanks), "needs_at_most": GATE_FALSE},
            "passed": bool(readable and blanks and acc >= GATE_ACCURACY and fr <= GATE_FALSE)}


def gate_d(net, meta: dict, atlas, device: str, n: int, seed: int = SEED) -> dict:
    """Gate D on the glyphs of `atlas`, and what stands beside it. The default seed is that of the first attempt's gate."""
    temps = (meta["temperature_readable"], meta["temperature_digits"]); run = lambda s, **kw: judge(*drawn_logits(net, atlas, [seed, 40 + s], n, device, **kw), temps)
    a = run(0, spec=synth.GATE_D, readable_share=1.0); b = run(1, readable_share=0.0, neg_kinds=synth.BLANK_KINDS, neg_shares=[1] * len(synth.BLANK_KINDS)); c = run(2)
    out = gate_verdict(int(a["right"].sum()), len(a["right"]), int((b["r"] * b["top"] >= FALSE_RP).sum()), len(b["r"])); share = lambda m, v: {"n": int(m.sum()), "share": round(float(v[m].mean()), 4) if m.any() else None}
    y = c["readable"]; mot = np.hypot(*a["motion"].T); bins = ((5, 7), (7, 9), (9, 11), (11, 14), (14, 21))
    return {**out, "beside_the_gate": {
        "gate_samples_also_called_readable": share(np.ones(len(a["r"]), bool), a["r"] * a["top"] >= 0.5), "gate_accuracy_motion_blur_under_2_px": share(mot < 2, a["right"]), "gate_accuracy_contrast_over_60": share(a["contrast"] > 60, a["right"]),
        "accuracy_by_digit_height_px_full_ranges": {f"{lo}_to_{hi}": share(y & (c["digit_h"] >= lo) & (c["digit_h"] < hi), c["right"]) for lo, hi in bins},
        "accuracy_one_digit_full_ranges": share(y & np.isin(c["number"], range(10)), c["right"]), "accuracy_two_digits_full_ranges": share(y & ~np.isin(c["number"], range(10)), c["right"]),
        "false_reads_by_kind": {k: share((c["kind"] == k), c["r"] * c["top"] >= FALSE_RP) for k in synth.NEG_KINDS},
        "calibration_error_readable": calibration_error(c["raw_r"], y), "calibration_error_number": calibration_error(c["top"][y], c["right"][y])},
        "ranges": {"gate": synth.GATE_D, "all_others": "as in training (motion blur, contrast and folds included: the amendment does not narrow them)"}, "fonts": sorted(atlas["families"])}


# ---------------------------------------------------------------- second attempt, pilot: attempt 1 on paired samples, four short arms, fixed rules

def load_first(path: str, device: str = "cpu") -> tuple:
    """Attempt 1 from its weights file, and nothing else under its name."""
    net, meta = load_weights(path, device)
    if meta["weights_sha256"] != FIRST_WEIGHTS_SHA:
        raise RuntimeError("this is not the weights file of attempt 1; the pilot compares with attempt 1 only")
    return net, meta


def temps_of(meta: dict) -> tuple:
    return meta["temperature_readable"], meta["temperature_digits"]


def score_paired(readers: dict, atlas, device: str, n: int, rungs=(), batch: int = 512) -> dict:
    """{reader: {rung: {"training" | "spent": (right (n,), confidently wrong (n,))}}}. readers = {name: (net, temperatures)}. The same n samples
    (gate D's ranges) for every reader, rung and font group: readable in both groups, drawn once, then only edited."""
    T = synth.atlas_to(atlas, device); groups = {"training": [f for f in atlas["families"] if f not in SPENT], "spent": list(SPENT)}; out = {k: {r: {g: ([], []) for g in groups} for r in ("gate_ranges", *rungs)} for k in readers}
    for i in range(0, n, batch):
        for g, q in synth.paired_params(np.random.default_rng([SEED_2, 50, i]), min(batch, n - i), atlas, groups, synth.GATE_D).items():
            for r in ("gate_ranges", *rungs):
                e = q if r == "gate_ranges" else synth.milder(q, r); x = synth.render(e, T); lab = synth.labels(e)
                for k, (net, temps) in readers.items():
                    j = judge(logits(net, x, device), lab, {"number": e["number"]}, temps); out[k][r][g][0].append(j["right"]); out[k][r][g][1].append(~j["right"] & (j["r"] * j["top"] >= FALSE_RP))
    return {k: {r: {g: tuple(np.concatenate(v) for v in p) for g, p in d.items()} for r, d in e.items()} for k, e in out.items()}


def share_of(k: int, n: int) -> dict:
    return {"k": int(k), "n": int(n), "share": round(k / max(n, 1), 4), "interval_95_wilson": jersey.wilson(int(k), int(n))}


def exact_and_wrong(pair) -> dict:
    """pair = (right, confidently wrong), one entry per sample."""
    return {"exact_number": share_of(pair[0].sum(), len(pair[0])), "confident_wrong_number": share_of(pair[1].sum(), len(pair[1]))}


def paired_difference(a, b) -> dict:
    """a minus b in points on the same samples, with a 95 percent interval from the paired differences."""
    d = np.asarray(a, float) - np.asarray(b, float); se = float(d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 1 else 0.0
    return {"k_first": int(np.sum(a)), "k_second": int(np.sum(b)), "n": len(d), "points": round(100 * float(d.mean()), 2), "interval_95_points": [round(100 * float(d.mean() + z * se), 2) for z in (-1.96, 1.96)]}


def ladder(net, meta: dict, atlas, device: str, n: int) -> dict:
    """Attempt 1 at gate D's ranges and with one thing made mild at a time. It explains and triggers nothing."""
    s = score_paired({"attempt_1": (net, temps_of(meta))}, atlas, device, n, (*synth.RUNGS, "all_mild"))["attempt_1"]; out = {r: {g: exact_and_wrong(p) for g, p in d.items()} for r, d in s.items()}
    share = lambda r: out[r]["training"]["exact_number"]["share"]
    return {"n": n, "rungs": out, "picture_quality_contributes": bool(share("all_mild") >= 0.90 and share("gate_ranges") < 0.80), "rule": "all mild at least 90 percent with gate ranges under 80 percent, training fonts"}


def run_arms(arms: dict, shared, extra, device: str, batch: int, steps: int, least: int, max_seconds: float, warmup: int = WARMUP, timed: int = TIMED_STEPS, log=None) -> dict:
    """The arms side by side: one shared batch is drawn a step and every net is updated on it; the arm with extra fonts takes three quarters of
    it and a quarter from extra(step). arms = {name: (net, peak learning rate, takes extra)}. The steps are cut to the clock after `timed` steps; when fewer than
    `least` fit, or fewer were done, the result is not judged."""
    import torch
    amp = device.startswith("cuda"); opts = {k: optimiser(net.train(), amp) for k, (net, _, _) in arms.items()}; three = batch * 3 // 4; k_all, k3 = int(round(REAL_SHARE * batch)), int(round(REAL_SHARE * three)); t0 = time.time(); planned, i, per_step, curve = steps, 0, None, []; first = max(1, timed // 5)
    while i < planned:
        b = shared(i); e = extra(i)
        if (b[4] < 1).any():                                # shared batches hold their real patches at the end: three quarters of them go to the front part
            d = batch - k_all; order = torch.as_tensor([*range(three - k3), *range(d, d + k3), *range(three - k3, d), *range(d + k3, batch)], device=b[0].device); b = tuple(v[order] for v in b)
        mixed = tuple(torch.cat([v[:three], w]) for v, w in zip(b, e)); loss = {k: one_step(net, *opts[k], mixed if x else b, amp, lr_at(i, planned, warmup, peak)) for k, (net, peak, x) in arms.items()}; i += 1
        if i == first:
            float(sum(v.detach() for v in loss.values())); t1 = time.time()
        if i == timed and timed > first:
            float(sum(v.detach() for v in loss.values())); per_step = (time.time() - t1) / (timed - first); planned = max(i, min(steps, i + int((max_seconds - (time.time() - t0)) / per_step)))
            if log:
                log(f"{per_step * 1000:.0f} ms a step for the {len(arms)} arms; {planned} of {steps} steps planned, about {planned * per_step / 60:.0f} minutes")
            if planned < least:
                break
        if i % max(1, steps // 10) == 0 or i == planned:
            curve.append([i, *(round(float(v.detach()), 4) for v in loss.values())])
            if not np.isfinite(curve[-1]).all():
                raise RuntimeError("the loss is not a number")
            if log:
                log(f"step {i} of {planned}, loss " + ", ".join(f"{k} {v}" for k, v in zip(arms, curve[-1][1:])) + f", {time.time() - t0:.0f} s")
        if i % 20 == 0 and time.time() - t0 > max_seconds:
            break
    return {"steps_asked": steps, "steps_planned": planned, "steps_done": i, "judged": min(i, planned) >= least, "ms_per_step": None if per_step is None else round(1000 * per_step, 1), "seconds": round(time.time() - t0, 1), "loss_curve_columns": ["step", *arms], "loss_curve": curve}


def pilot_arms(first: str, folder: str, negatives: str, device: str, batch: int = 256, steps: int = PILOT_STEPS, least: int = PILOT_LEAST_STEPS, max_seconds: float = 3600, n: int = PILOT_N, warmup: int = WARMUP, timed: int = TIMED_STEPS, log=None) -> dict:
    """Train the four arms, score them and attempt 1 on the shared samples, forget the weights."""
    import torch
    t0 = time.time(); one, meta = load_first(first, device); arms = {}
    for i, (k, (start, head, peak, mix)) in enumerate(ARMS.items()):
        torch.manual_seed(SEED_2 + i); net = load_first(first, device)[0] if start == "attempt 1" else jersey.drawn_net(jersey.MAP_CHANNELS if head == "map" else jersey.DRAWN_CHANNELS, 2, head).to(device); arms[k] = (net, peak, mix != "shared")
    run = run_arms(arms, batches(atlases(folder, "train"), device, batch, SEED_2, negatives), batches(atlases(folder, "spent"), device, batch - batch * 3 // 4, SEED_2 + 1, negatives, 0.0), device, batch, steps, least, max_seconds - (time.time() - t0), warmup, timed, log)
    out = {"arms": {k: dict(zip(("start", "head", "peak_learning_rate", "batch"), v)) for k, v in ARMS.items()}, "parameters": {k: sum(p.numel() for p in v[0].parameters()) for k, v in arms.items()}, "batch": batch, "real_patches": bool(negatives), "log": run, "judged": run["judged"], "n": n}
    if run["judged"]:
        s = score_paired({"attempt_1": (one, temps_of(meta)), **{k: (v[0].eval(), (1.0, 1.0)) for k, v in arms.items()}}, atlases(folder, "joint"), device, n); right = {k: {g: p[0] for g, p in d["gate_ranges"].items()} for k, d in s.items()}
        out["scores"] = {k: {g: exact_and_wrong(p) for g, p in d["gate_ranges"].items()} for k, d in s.items()}; out["differences"] = {c: paired_difference(right[a][g], right[b][g]) for c, (a, b, g, _) in CAUSES.items()}
        out["note"] = "confident_wrong_number of the arms is at temperature 1 and that of attempt 1 at its fitted temperatures: not comparable; exact_number does not depend on a temperature"
    return out


def full_run_plan(causes) -> dict:
    """What the one full run is, from the causes shown: only those things change."""
    net = "net" in causes
    return {"head": "map" if net else "pool", "channels": list(jersey.MAP_CHANNELS if net else jersey.DRAWN_CHANNELS), "start": "scratch" if net else "attempt 1", "peak_learning_rate": 2e-3 if net else 1e-3, "glyphs": "train_plus" if "fonts" in causes else "train", "samples": FULL_SAMPLES["length" in causes]}


def pilot_rules(arms: dict, first: dict) -> dict:
    """The fixed reading and the fixed action. arms: result of pilot_arms; first: {"meets_gate_e_1_to_3": bool}."""
    if not arms["judged"]:
        return {"action": "not judged", "causes_shown": [], "why": f"the clock allowed fewer than {PILOT_LEAST_STEPS} steps", "plan": None}
    d = arms["differences"]; shown = [c for c, (_, _, _, need) in CAUSES.items() if 100 * (d[c]["k_first"] - d[c]["k_second"]) >= need * d[c]["n"]]; best = max(arms["scores"][k]["training"]["exact_number"]["k"] / arms["scores"][k]["training"]["exact_number"]["n"] for k in ARMS)
    if not shown:
        return {"action": "stop", "causes_shown": [], "why": "no cause is shown: the line stops at 720p", "plan": None}
    if first["meets_gate_e_1_to_3"] and best < BEST_ARM_FLOOR:
        return {"action": "stop", "causes_shown": shown, "why": f"attempt 1 meets gate E 1 to 3, so gate D's 80 percent is required, and the best arm reads {best:.1%} in training fonts, under {BEST_ARM_FLOOR:.0%}: out of reach", "plan": None}
    return {"action": "full_run", "causes_shown": shown, "why": "one full run changes only what was shown", "plan": full_run_plan(shown)}


# ---------------------------------------------------------------- second attempt, gate E: drawn track pieces through the frozen fusion

def error_bound(k: int, n: int) -> float:
    """jersey.clopper_pearson(k, n, "upper"), summed in logarithms: the plain sum overflows from about 200 errors in 5,000."""
    if n == 0 or k >= n:
        return 1.0
    i = np.arange(k + 1); c = math.lgamma(n + 1) - np.array([math.lgamma(a + 1) + math.lgamma(n - a + 1) for a in i]); lo, hi = 0.0, 1.0
    for _ in range(60):
        q = (lo + hi) / 2; lo, hi = (q, hi) if np.exp(c + i * math.log(q) + (n - i) * math.log1p(-q)).sum() > 0.05 else (lo, q)
    return (lo + hi) / 2


def net_reader(net, temps, atlas, device: str):
    """read(parameters of looks) -> (readable, tens, units) probabilities: the looks are drawn and the net reads the pictures."""
    T = synth.atlas_to(atlas, device); return lambda q: jersey.split_logits(logits(net, synth.render(q, T), device), *temps)


def names_of(P: dict, read, margins=jersey.MARGIN_GRID) -> dict:
    """{margin: [name or None per piece]} of drawn pieces, by the fusion that names real tracklets."""
    r, t, u = read(P["q"]); p = jersey.number_probs(t, u); at = np.concatenate([[0], np.cumsum(P["looks"])]); out = {m: [] for m in margins}
    for a, b in zip(at[:-1], at[1:]):
        for m in margins:
            out[m].append(jersey.fuse_looks(synth.PIECES["frames_apart"] * np.arange(b - a), r[a:b], p[a:b], list(P["side_on"][a:b]), m)["name"])
    return out


LOOK_BINS = ((3, 3), (4, 5), (6, 7), (8, 10), (11, 12))


def gate_e(read, atlas, sizes: dict | None = None, seed: int = SEED_2, chunk: int = 256) -> dict:
    """Gate E, conditions 1 to 3. read: see net_reader. Numbered pieces are drawn per family until per_family of them have enough readable looks; the others are reported, not judged."""
    S = {**GATE_E, **(sizes or {})}; grid = jersey.MARGIN_GRID; truth = lambda P: [None if k < 0 else jersey.LEGAL_NUMBERS[k] for k in P["number"]]; rows, rest, drawn = [], [], 0      # rows: (family, readable looks, truth, {margin: name})
    for f, fam in enumerate(atlas["families"]):
        got, b = 0, 0
        while got < S["per_family"]:
            if b >= 100 + 10 * S["per_family"] // chunk:
                raise RuntimeError("too few drawn pieces have enough readable looks")
            P = synth.draw_pieces(np.random.default_rng([seed, 60, f, b]), chunk, atlas, "numbered", fam); b += 1; ok = P["readable_looks"] >= S["least_readable_looks"]; last = np.flatnonzero(ok)[S["per_family"] - got - 1] if ok.sum() >= S["per_family"] - got else chunk - 1
            P = synth.only_pieces(P, np.arange(chunk) <= last); names = names_of(P, read); drawn += len(P["looks"])
            for i, (n, k) in enumerate(zip(truth(P), P["readable_looks"])):
                (rows if k >= S["least_readable_looks"] else rest).append((fam, int(k), n, {m: names[m][i] for m in grid})); got += int(k >= S["least_readable_looks"])
    count = lambda R, m: {"right": sum(x[3][m] == x[2] for x in R), "wrong": sum(x[3][m] not in (None, x[2]) for x in R), "pieces": len(R)}; bad = {}
    for w, (what, n) in enumerate((("blank", S["blank"]), ("half_hidden", S["half_hidden"]))):
        got, wrong, b = 0, {m: 0 for m in grid}, 0
        while got < n:
            if b >= 100 + 10 * n // chunk:
                raise RuntimeError(f"too few drawn {what} pieces are what they should be")
            P = synth.draw_pieces(np.random.default_rng([seed, 61 + w, b]), chunk, atlas, what); b += 1; P = synth.only_pieces(P, P["valid"]); P = synth.only_pieces(P, np.arange(len(P["looks"])) < n - got); names = names_of(P, read); got += len(P["looks"])
            for m in grid:
                wrong[m] += sum(a not in (None, t) for a, t in zip(names[m], truth(P)))
        bad[what] = {"pieces": got, "wrong_names": wrong}
    return {"numbered": {"by_margin": {m: count(rows, m) for m in grid}, "by_family": {fam: {m: count([x for x in rows if x[0] == fam], m) for m in grid} for fam in atlas["families"]},
                         "by_readable_looks": {f"{a}_to_{b}": {m: count([x for x in rows if a <= x[1] <= b], m) for m in (S["margin_errors"], S["margin_coverage"])} for a, b in LOOK_BINS},
                         "not_judged_too_few_readable_looks": {m: count(rest, m) for m in (S["margin_errors"], S["margin_coverage"])}, "pieces_drawn": drawn}, **bad}


def gate_e_verdict(e: dict, sizes: dict | None = None) -> dict:
    """Conditions 1 to 3 from the counts of gate_e. Coverage is judged at the harder margin, errors at the looser one."""
    S = {**GATE_E, **(sizes or {})}; hard, loose = S["margin_coverage"], S["margin_errors"]; N = e["numbered"]; a, b = N["by_margin"][hard], N["by_margin"][loose]; fam = {f: v[hard]["right"] / max(v[hard]["pieces"], 1) for f, v in N["by_family"].items()}
    wrong = error_bound(b["wrong"], b["right"] + b["wrong"]); bound = {k: error_bound(e[k]["wrong_names"][loose], e[k]["pieces"]) for k in ("blank", "half_hidden")}
    rest = (N.get("not_judged_too_few_readable_looks") or {}).get(loose) or {"right": 0, "wrong": 0}; k_all, n_all = b["wrong"] + rest["wrong"], b["right"] + b["wrong"] + rest["right"] + rest["wrong"]      # beside the gate: real pieces do not say how many of their looks are readable
    c = {"1_named_correctly": bool(a["pieces"] and a["right"] >= S["named_right"] * a["pieces"] and min(fam.values()) >= S["named_right_each_family"]), "2_wrong_among_names": wrong <= S["error_bound"], "3_blank_and_half_hidden": all(v <= S["error_bound"] for v in bound.values())}
    enough = all(v[hard]["pieces"] >= GATE_E["per_family"] for v in N["by_family"].values()) and len(N["by_family"]) == len(UNSEEN) and all(e[k]["pieces"] >= GATE_E[k] for k in bound)
    return {"conditions": c, "meets_1_to_3": all(c.values()) and enough, "enough_pieces": enough, "named_right_share": round(a["right"] / max(a["pieces"], 1), 4), "named_right_share_by_family": {k: round(v, 4) for k, v in fam.items()},
            "wrong_among_names": {"k": b["wrong"], "n": b["right"] + b["wrong"], "upper_bound_95": round(wrong, 5)}, "beside_the_gate_wrong_among_all_names_also_of_pieces_not_judged": {"k": k_all, "n": n_all, "upper_bound_95": round(error_bound(k_all, n_all), 5)}, **{k + "_named_wrongly": {"k": e[k]["wrong_names"][loose], "n": e[k]["pieces"], "upper_bound_95": round(bound[k], 5)} for k in bound}}


def gate_e_id() -> str:
    """Hash of everything that decides gates D and E: attempt 1 and attempt 2 must have taken the same ones. It covers the numbers, the whole drawing module and the source
    of every function that draws, reads, names or judges; an edit to any of them after attempt 1 was judged makes gate2 refuse. The library versions are not in it."""
    numbers = [GATE_E, synth.PIECES, synth.RANGES, synth.GATE_D, jersey.MARGIN_GRID, jersey.asdict(jersey.FuseParams()), font_list_id(), [list(c) for c in unseen_sets()], SEED_2, ATLASES["unseen"], LETTER_STRIPS, GATE_ACCURACY, GATE_FALSE, FALSE_RP, GATE_MIN_N]
    code = [inspect.getsource(f) for f in (jersey.number_probs, jersey.split_logits, jersey.thin_looks, jersey.look_scores, jersey.fuse_looks, atlases, new_font, logits, drawn_logits, judge, gate_verdict, gate_d, error_bound, net_reader, names_of, gate_e, gate_e_verdict, both_gates, second_record)]
    with open(synth.__file__, "rb") as fh:
        return hashlib.sha256(json.dumps([numbers, code, hashlib.sha256(fh.read()).hexdigest()], sort_keys=True).encode()).hexdigest()


def both_gates(net, meta: dict, atlas, device: str, n: int, sizes: dict | None = None, log=None) -> dict:
    """Gate D in the unseen fonts, printed first, then gate E 1 to 3."""
    d = gate_d(net, meta, atlas, device, n, SEED_2)
    if log:
        log(f"GATE D in unseen fonts: {'PASSED' if d['passed'] else 'FAILED'}, exact {d['exact_number_accuracy']['share']:.1%} (needs {GATE_ACCURACY:.0%}; attempt 1 had {FIRST_GATE_D:.1%} in its own two unseen fonts), false reads {d['false_reads_on_blanks']['share']:.2%}")
    e = gate_e(net_reader(net, temps_of(meta), atlas, device), atlas, sizes); v = gate_e_verdict(e, sizes)
    if log:
        log(f"GATE E 1 to 3: {'met' if v['meets_1_to_3'] else 'not met'} {json.dumps(v['conditions'])}")
    return {"gate_d_unseen_fonts": d, "gate_e_1_to_3": v, "gate_e_counts": e, "gate_e_id": gate_e_id(), "font_list": list(UNSEEN), "font_list_id": font_list_id()}


def second_record(own: dict, first_k: int, first_n: int, first_meets: bool) -> dict:
    """The record gate2 writes into the weights file. own: both_gates of attempt 2; first_k of first_n: attempt 1 on the same gate D pictures."""
    d, e = own["gate_d_unseen_fonts"], own["gate_e_1_to_3"]; a = d["exact_number_accuracy"]; four = a["n"] == first_n and 100 * (a["k"] - first_k) >= GATE_E["points_over_attempt_1"] * a["n"]
    return {"gate_d": {"passed": d["passed"], "accuracy": a["share"], "false_reads": d["false_reads_on_blanks"]["share"], "n": min(a["n"], d["false_reads_on_blanks"]["n"])},
            "gate_e": {"passed": bool(e["meets_1_to_3"] and four), "conditions": {**e["conditions"], "4_points_over_attempt_1": bool(four)}, "points_over_attempt_1": round(100 * (a["k"] - first_k) / max(a["n"], 1), 2),
                       "numbered": own["gate_e_counts"]["numbered"]["by_margin"][GATE_E["margin_coverage"]]["pieces"], "blank": e["blank_named_wrongly"]["n"], "half_hidden": e["half_hidden_named_wrongly"]["n"]},
            "attempt_1_meets_gate_e_1_to_3": bool(first_meets), "gate_e_id": own["gate_e_id"]}


def second_problem(meta: dict) -> str:
    """Why weights may not read a real crop; empty text when they may. Attempt 1 never may. Gate E's four conditions are always needed; where attempt 1 met 1 to 3 as well, gate E proves nothing alone and gate D is needed too."""
    if meta.get("weights_sha256") == FIRST_WEIGHTS_SHA:
        return "these are the weights of attempt 1, which failed gate D: they are barred from real crops"
    r = meta.get("second_attempt") or {}; d, e = r.get("gate_d") or {}, r.get("gate_e") or {}; c = e.get("conditions") or {}
    if not r:
        return "these weights have no record of gates D and E (tools/vision/jersey_train.py gate2)"
    if r.get("gate_e_id") != gate_e_id():
        return "the gates of these weights were judged with other settings than the ones in this code"
    if d.get("n", 0) < GATE_MIN_N or e.get("numbered", 0) < 3 * GATE_E["per_family"] or any(e.get(k, 0) < GATE_E[k] for k in ("blank", "half_hidden")):
        return "the gates of these weights were judged on too few drawn samples"
    if e.get("passed") is not True or len(c) != 4 or not all(v is True for v in c.values()):
        return "these weights did not pass gate E"
    if r.get("attempt_1_meets_gate_e_1_to_3") is not False and d.get("passed") is not True:
        return "attempt 1 met gate E 1 to 3 (or it is not recorded that it did not), so gate D must be passed too, and it was not"
    return ""


# ---------------------------------------------------------------- second attempt, the one full run: resumable

def save_state(folder: str, step: int, payload: dict) -> str:
    """One checkpoint: the hash of its content, then the content; written beside, flushed, renamed. The last STATE_KEEP stay."""
    import torch
    buf = io.BytesIO(); torch.save(payload, buf); data = buf.getvalue(); os.makedirs(folder, exist_ok=True); path = os.path.join(folder, f"jersey4_state_{step:08d}.pkl")
    with open(path + ".part", "wb") as fh:
        fh.write(hashlib.sha256(data).hexdigest().encode() + data); fh.flush(); os.fsync(fh.fileno())
    os.replace(path + ".part", path)
    for f in state_files(folder)[STATE_KEEP:]:
        os.remove(os.path.join(folder, f))
    return path


def state_files(folder: str) -> list:
    """Checkpoints, newest first."""
    return sorted((f for f in (os.listdir(folder) if os.path.isdir(folder) else ()) if f.startswith("jersey4_state_") and f.endswith(".pkl")), reverse=True)


def load_state(folder: str, identity: dict, log=None) -> dict | None:
    """The newest whole checkpoint; a damaged one is passed over for the older one. None when there is none at all. Another code, font set or setting is an error, never a fresh start."""
    import torch
    files = state_files(folder)
    for f in files:
        with open(os.path.join(folder, f), "rb") as fh:
            raw = fh.read()
        if hashlib.sha256(raw[64:]).hexdigest().encode() != raw[:64]:
            if log:
                log(f"checkpoint {f} is damaged; the one before it is tried")
            continue
        got = torch.load(io.BytesIO(raw[64:]), map_location="cpu", weights_only=True); differ = sorted(k for k in set(identity) | set(got["identity"]) if identity.get(k) != got["identity"].get(k))
        if differ:
            raise RuntimeError(f"the checkpoint {f} was made with another {' and '.join(differ)}: this run is not resumed")
        return got
    if files:
        raise RuntimeError("every checkpoint is damaged; nothing is trained")
    return None


def fit_resumable(next_batch, net, device: str, steps: int, max_seconds: float, folder: str, identity: dict, peak: float = LR, patches: str = "", every: int = STATE_EVERY, warmup: int = WARMUP, timed: int = TIMED_STEPS, halt_at: int | None = None, log=None) -> dict:
    """fit with checkpoints in `folder`. next_batch must depend on the step alone. The number of steps is fixed once, after the first `timed` steps, stored, and never
    worked out again. patches: hash of the real patches; they are cut anew after a restart, and another hash is recorded, not refused. halt_at: stop there (tests, dry run)."""
    amp = device.startswith("cuda"); opt, scaler = optimiser(net, amp); st = load_state(folder, identity, log); i, planned, curve, before, seen, starts = 0, None if 0 < timed < steps else steps, [], 0.0, [], []
    if st:
        net.load_state_dict(st["net"]); opt.load_state_dict(st["optimiser"]); scaler.load_state_dict(st["scaler"]); i, planned, curve, before, seen, starts = st["step"], st["planned"], st["curve"], st["seconds"], st["patches"], st["resumed_at"] + [st["step"]]
        if log:
            log(f"resumed at step {i} of {planned}")
    seen = seen if patches in seen else seen + [patches]; net.train(); t0 = time.time(); first = max(1, timed // 5); t1 = t0
    while (planned is None or i < planned) and (halt_at is None or i < halt_at):
        loss = one_step(net, opt, scaler, next_batch(i), amp, lr_at(i, planned or steps, warmup, peak)); i += 1
        if planned is None and i == first:
            float(loss.detach()); t1 = time.time()
        if planned is None and i == timed:
            float(loss.detach()); per = (time.time() - t1) / max(1, timed - first); planned = max(i, min(steps, i + int((max_seconds - (time.time() - t0)) / per)))
            if log:
                log(f"{per * 1000:.0f} ms a step; {planned} of {steps} steps planned, about {planned * per / 60:.0f} minutes")
        if i % max(1, steps // 20) == 0 or i == planned:
            curve = curve + [[i, round(float(loss.detach()), 4)]]
            if not np.isfinite(curve[-1][1]):
                raise RuntimeError("the loss is not a number")
            if log:
                log(f"step {i} of {planned}, loss {curve[-1][1]}, {before + time.time() - t0:.0f} s")
        if planned is not None and (i % every == 0 or i in (planned, halt_at)):
            save_state(folder, i, {"identity": identity, "net": net.state_dict(), "optimiser": opt.state_dict(), "scaler": scaler.state_dict(), "step": i, "planned": planned, "curve": curve, "seconds": before + time.time() - t0, "patches": seen, "resumed_at": starts})
    return {"steps_asked": steps, "steps_planned": planned, "steps_done": i, "seconds": round(before + time.time() - t0, 1), "loss_curve": curve[-30:], "resumed_at": starts, "real_patch_sets_used": len(seen)}


def patches_sha(path: str) -> str:
    """Hash of the arrays of a patches file (the file itself carries times)."""
    if not path:
        return ""
    h = hashlib.sha256()
    with np.load(path, allow_pickle=False) as z:
        for k in sorted(z.files):
            h.update(f"{k}|{z[k].dtype}|{z[k].shape}|".encode()); h.update(np.ascontiguousarray(z[k]).tobytes())
    return h.hexdigest()


def record_sha(rec: dict) -> str:
    return hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()


def full_run(a, say) -> dict:
    """The one full run: exactly the plan the pilot record holds."""
    import torch
    rec = json.load(open(a.pilot)); plan = rec.get("plan")
    if rec.get("action") != "full_run" or rec.get("dry") or plan != full_run_plan(rec.get("causes_shown") or []):
        raise RuntimeError("the pilot record does not allow a full run")
    if os.path.exists(a.out) and load_weights(a.out)[1].get("second_attempt"):
        raise RuntimeError("the weights file named by --out was judged already: it is not written over, and there is one full run only")
    fonts = {f: v for files in (FONT_FILES, *((EXTRA_FILES,) if plan["glyphs"] == "train_plus" else ())) for f, v in (check_fonts(a.fonts, files) if a.fonts else {}).items()}; settings = {"plan": plan, "batch": a.batch, "seed": SEED_2, "ranges": synth.RANGES, "neg_kinds": dict(zip(synth.NEG_KINDS, synth.NEG_SHARES)), "readable_share": synth.READABLE_SHARE,
        "real_share": REAL_SHARE if a.negatives else 0.0, "real_weight": REAL_WEIGHT, "real_game": REAL_GAME if a.negatives else None, "weight_decay": DECAY, "font_commit": FONT_COMMIT if a.fonts else None, "pilot_sha256": record_sha(rec)}
    torch.manual_seed(SEED_2); atlas = atlases(a.fonts, plan["glyphs"]); shape = {"channels": plan["channels"], "blocks": 2, **({"head": "map"} if plan["head"] == "map" else {})}
    if plan["start"] == "scratch":
        net = jersey.drawn_net(tuple(plan["channels"]), 2, plan["head"]).to(a.device)
    else:
        net, m1 = load_first(a.first, a.device); shape = {k: m1[k] for k in ("channels", "blocks")}
    settings = json.loads(json.dumps({**settings, "families": atlas["families"]})); identity = {"code": code_sha(), "fonts": hashlib.sha256(json.dumps(fonts, sort_keys=True).encode()).hexdigest(), "settings": json.dumps(settings, sort_keys=True)}
    log = fit_resumable(batches(atlas, a.device, a.batch, SEED_2 + 5, a.negatives), net, a.device, max(1, plan["samples"] // a.batch), a.max_minutes * 60, a.state, identity, plan["peak_learning_rate"], patches_sha(a.negatives), halt_at=a.halt_at, log=say)
    if log["steps_done"] < (log["steps_planned"] or 10 ** 12):
        return {"finished": False, "log": log}
    z, lab, _ = drawn_logits(net.eval(), atlas, [SEED_2, 30], a.calib_n, a.device); tr, td = fit_temperatures(z, lab)
    meta = save_weights(a.out, net, {"what": "jersey reader trained on drawn numbers, second attempt", "attempt": 2, **shape, "temperature_readable": tr, "temperature_digits": td, "training": settings, "samples_done": log["steps_done"] * a.batch, "gate_d": None, "second_attempt": None})
    return {"finished": True, "parameters": sum(p.numel() for p in net.parameters()), "settings": settings, "log": log, "samples_done": meta["samples_done"], "temperature_readable": tr, "temperature_digits": td, "weights_sha256": meta["weights_sha256"]}


def judge_second(a, say) -> dict:
    """Gate D, then gate E, for the weights of the full run; once."""
    rec = json.load(open(a.pilot)); net, meta = load_weights(a.weights, a.device); fam = set((meta.get("training") or {}).get("families") or ())
    if rec.get("action") != "full_run" or rec.get("dry") or rec.get("gate_e_id") != gate_e_id():
        raise RuntimeError("the pilot record does not belong to these gates: attempt 1 must have taken the same ones first")
    if meta.get("attempt") != 2 or meta["weights_sha256"] == FIRST_WEIGHTS_SHA or not fam or fam & {*SPENT, *UNSEEN}:
        raise RuntimeError("these are not the weights of the second attempt, or their training saw a font of the gates")
    if meta["training"].get("pilot_sha256") != record_sha(rec):
        raise RuntimeError("these weights were trained from another pilot record")
    if meta.get("second_attempt"):
        raise RuntimeError("these weights were judged already: gates D and E are scored once")
    one, m1 = load_first(a.first, a.device); atlas = atlases(a.fonts, "unseen"); own = both_gates(net, meta, atlas, a.device, a.gate_n, log=say); j = judge(*drawn_logits(one, atlas, [SEED_2, 40], a.gate_n, a.device, spec=synth.GATE_D, readable_share=1.0), temps_of(m1))
    old = gate_d(net, meta, atlases(a.fonts, "held_out"), a.device, a.gate_n); r = second_record(own, int(j["right"].sum()), len(j["right"]), rec["attempt_1_meets_gate_e_1_to_3"]); new = {**meta, "gate_d": r["gate_d"], "second_attempt": r}; why = second_problem(new); save_weights(a.weights, net, new)
    return {**own, "attempt_1_on_the_same_gate_d_pictures": share_of(j["right"].sum(), len(j["right"])), "beside_gate_d_in_the_fonts_of_attempt_1": {"exact_number_accuracy": old["exact_number_accuracy"], "attempt_1_had": FIRST_GATE_D}, "record": r, "opens_g30": not why, "why_not": why, "weights_sha256": meta["weights_sha256"]}


# ---------------------------------------------------------------- second attempt, dry run: every step at toy size

def dry_run(first: str, folder: str, negatives: str, device: str, batch: int = 256, small: bool = False, log=None) -> dict:
    """Every step of the pilot, and the resumable loop of the full run, at toy size with the real fonts and patches. It judges nothing and reports no score:
    the unseen fonts are read by an untrained net only, because attempt 1 may see them once."""
    import tempfile, torch
    t0 = time.time(); did = {}; say = lambda k, **v: (did.update({k: {"seconds": round(time.time() - t0, 1), **v}}), log(f"dry run: {k} ok, {time.time() - t0:.0f} s") if log else None); A = {}
    for k in ("train", "held_out", "joint", "spent", "unseen"):
        A[k] = atlases(folder, k)
    say("glyphs", families={k: v["families"] for k, v in A.items()})
    try:
        atlases(folder, "train_plus"); say("glyphs of the extra training families", usable=True)
    except (ValueError, RuntimeError) as e:                       # they are needed only when the pilot shows the cause "fonts"
        say("glyphs of the extra training families", usable=False, why=str(e)[:200])
    one, meta = load_first(first, device); ladder(one, meta, A["joint"], device, 32 if small else 512); say("ladder")
    r = pilot_arms(first, folder, negatives, device, batch, 6, 1, 1e9, 32 if small else 512, 2, 4); pilot_rules(r, {"meets_gate_e_1_to_3": False}); say("arms", parameters=r["parameters"])
    raw = jersey.drawn_net((8, 8, 8, 8), 1, "map").to(device).eval(); sizes = {"per_family": 4 if small else 64, "blank": 8 if small else 128, "half_hidden": 8 if small else 128}; m = {"temperature_readable": 1.0, "temperature_digits": 1.0}
    got = both_gates(raw, m, A["unseen"], device, 32 if small else 512, sizes)
    assert not got["gate_e_1_to_3"]["meets_1_to_3"]; second_record(got, 0, 1, True); say("gates D and E with an untrained net")
    with tempfile.TemporaryDirectory() as d:
        n = 16 if small else batch; make = lambda: jersey.drawn_net((8, 8, 8, 8) if small else jersey.MAP_CHANNELS, 1 if small else 2, "map").to(device); nb = batches(A["train"], device, n, SEED_2 + 9, negatives); args = dict(peak=2e-3, every=2, warmup=2, timed=0, log=None)
        fit_resumable(nb, make(), device, 4, 1e9, d, {"x": 1}, halt_at=2, **args); r = fit_resumable(nb, make(), device, 4, 1e9, d, {"x": 1}, **args); assert r["resumed_at"] == [2] and r["steps_done"] == 4
    say("a full run stopped and resumed", peak_gpu_memory_gb=round(torch.cuda.max_memory_allocated() / 2 ** 30, 2) if device.startswith("cuda") else None)
    return {"steps": did, "font_list_id": font_list_id()}


# ---------------------------------------------------------------- small checks and pictures

def overfit(channels=(8, 16, 24, 32), n: int = 48, steps: int = 90, seed: int = 3) -> dict:
    """The training loop on n fixed drawn samples (block digits, the drawing model's easier part), on the CPU: it must learn them by heart."""
    import torch
    torch.manual_seed(seed); atlas = synth.build_atlas(synth.block_sets(), seed); spec = {"digit_px": (12.0, 16.0), "crop_h": (40, 50), "contrast": (100.0, 200.0), "blur": (0.4, 0.7), "motion": (0.0, 1.0), "yaw": 20.0}
    x, lab, q = synth.draw_batch([seed, 0], n, atlas, None, spec); b = (x, *(torch.as_tensor(lab[k]) for k in ("readable", "tens", "units")), torch.ones(n)); net = jersey.drawn_net(channels, 1)
    log = fit(lambda i: b, net, "cpu", steps, warmup=5, timed=0); j = judge(logits(net.eval(), x, "cpu"), lab, q, (1.0, 1.0)); y = j["readable"]
    return {"loss_first_reported": log["loss_curve"][0][1], "loss_last": log["loss_curve"][-1][1], "readable_right": float(((j["raw_r"] > 0.5) == y).mean()), "number_right": float(j["right"][y].mean()), "seconds": log["seconds"], "samples": n, "steps": log["steps_done"]}


def sheet(path: str, atlas, cols: int = 16, rows: int = 8, spec=None, seed: int = 1) -> dict:
    """A contact sheet of drawn samples with their labels (white: readable, orange: not). For a private folder."""
    import cv2
    x, _, q = synth.draw_batch([seed], cols * rows, atlas, None, spec); tiles = []
    for i in range(len(x)):
        a = cv2.copyMakeBorder(cv2.resize(x[i].permute(1, 2, 0).numpy()[..., ::-1].copy(), (96, 96), interpolation=cv2.INTER_NEAREST), 2, 16, 2, 2, cv2.BORDER_CONSTANT)
        cv2.putText(a, ("-" if q["number"][i] < 0 else f"{jersey.LEGAL_NUMBERS[q['number'][i]]} {q['digit_h'][i]:.0f}px") + f" h{q['h'][i]}", (3, 110), 0, 0.38, (255, 255, 255) if q["readable"][i] else (80, 160, 255), 1, cv2.LINE_AA); tiles.append(a)
    ok = cv2.imwrite(path, np.concatenate([np.concatenate(tiles[i:i + cols], 1) for i in range(0, len(tiles), cols)]))
    pct = lambda v: [round(float(k), 1) for k in np.percentile(v, [10, 50, 90])]
    return {"written": bool(ok), "crop_height_px_p10_p50_p90": pct(q["h"]), "digit_height_px_p10_p50_p90_readable": pct(q["digit_h"][q["readable"]]), "readable_share": round(float(q["readable"].mean()), 3)}


def selfcheck() -> None:
    r = overfit(); print(json.dumps(r))
    assert r["readable_right"] == 1.0 and r["number_right"] == 1.0 and r["loss_last"] < 0.1, r
    n = sum(p.numel() for p in jersey.drawn_net().parameters()); assert n < 3_000_000, n
    n2 = sum(p.numel() for p in jersey.drawn_net(jersey.MAP_CHANNELS, 2, "map").parameters()); assert n2 < 4_000_000, n2
    print("parameters of the first net:", n, "and of the second attempt's:", n2); print("jersey_train selfcheck ok")


def code_sha() -> str:
    """Hash of the code that decides a drawing, a read or a name: jersey.py, jersey_synth.py, this file and jersey_read.py."""
    here = os.path.dirname(os.path.abspath(__file__)); h = hashlib.sha256()
    for p in (jersey.__file__, synth.__file__, os.path.join(here, "jersey_train.py"), os.path.join(here, "jersey_read.py")):
        h.update(hashlib.sha256(open(p, "rb").read()).digest())
    return h.hexdigest()


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0]); sub = ap.add_subparsers(dest="do", required=True)
    s = sub.add_parser("sheet"); s.add_argument("--out", required=True, help="PRIVATE picture file"); s.add_argument("--fonts", default=""); s.add_argument("--gate-ranges", action="store_true")
    s = sub.add_parser("fonts"); s.add_argument("--out", required=True); s.add_argument("--fetch", action="store_true"); s.add_argument("--shapes", action="store_true"); s.add_argument("--second", action="store_true", help="all fonts of the second attempt too, with pictures of the new digits")
    s = sub.add_parser("negatives"); s.add_argument("--game", required=True); s.add_argument("--pair", nargs=2, action="append", required=True); s.add_argument("--out", required=True); s.add_argument("--every", type=int, default=10)
    s = sub.add_parser("train"); s.add_argument("--fonts", required=True); s.add_argument("--negatives", default=""); s.add_argument("--out", required=True); s.add_argument("--agg", required=True)
    s.add_argument("--samples", type=int, default=3_000_000); s.add_argument("--batch", type=int, default=256); s.add_argument("--max-minutes", type=float, default=60); s.add_argument("--device", default="cuda"); s.add_argument("--calib-n", type=int, default=20000)
    s.add_argument("--channels", type=int, nargs=4, default=list(jersey.DRAWN_CHANNELS)); s.add_argument("--blocks", type=int, default=2)
    s = sub.add_parser("gate"); s.add_argument("--fonts", required=True); s.add_argument("--weights", required=True); s.add_argument("--agg", required=True); s.add_argument("--gate-n", type=int, default=20000); s.add_argument("--device", default="cuda")
    def more(name, *paths, n=PILOT_N):
        s = sub.add_parser(name); s.add_argument("--fonts", required=True); s.add_argument("--agg", required=True); s.add_argument("--device", default="cuda"); n and s.add_argument("--n", type=int, default=n); [s.add_argument("--" + p, required=True) for p in paths]
        return s
    s = more("dry", "first"); s.add_argument("--negatives", default=""); s.add_argument("--batch", type=int, default=256); s.add_argument("--small", action="store_true")
    more("ladder", "first"); s = more("arms", "first", "negatives"); s.add_argument("--max-minutes", type=float, default=60); more("first", "first", "font-list")
    s = sub.add_parser("rules"); [s.add_argument("--" + p, required=True) for p in ("ladder", "arms", "first-gates", "agg")]
    s = more("train2", "pilot", "state", "out", n=0); s.add_argument("--first", default=""); s.add_argument("--negatives", default=""); s.add_argument("--batch", type=int, default=256); s.add_argument("--max-minutes", type=float, default=240, help="for the whole run, over all sessions")
    s.add_argument("--calib-n", type=int, default=20000); s.add_argument("--halt-at", type=int, default=None, help="stop at this step (a test of the resume)")
    s = more("gate2", "pilot", "first", "weights", "font-list", n=0); s.add_argument("--gate-n", type=int, default=GATE_MIN_N)
    a = ap.parse_args(argv)
    if getattr(a, "font_list", None) is not None and a.font_list != font_list_id():
        raise RuntimeError(f"the font list confirmed is {a.font_list!r}, the one in this code is {font_list_id()}: look at the printed digits (fonts --second) first")
    if a.do == "negatives":
        jersey.require_training_game(a.game); jersey.refuse_other_games(*(p for pair in a.pair for p in pair), a.out)
        if a.game != REAL_GAME or jersey.game_codes(*(p for pair in a.pair for p in pair), a.out) - {REAL_GAME}:
            raise jersey.GameRefused(f"real patches come from {REAL_GAME} only")
    return a


def second_main(a, say) -> None:
    """The commands of the second attempt; each writes one aggregate."""
    base = {"code_sha256": code_sha(), "nothing_real_was_read": True}; real_fonts = lambda: a.fonts or (_ for _ in ()).throw(RuntimeError("this step is judged in real fonts; give --fonts"))
    if a.do in ("arms", "train2") and not a.negatives:
        raise RuntimeError("this step needs the real patches without numbers; give --negatives")
    if {"first": getattr(a, "n", 0), "gate2": getattr(a, "gate_n", 0)}.get(a.do, GATE_MIN_N) < GATE_MIN_N:      # before anything is scored: a look at too few samples would use up the one look
        raise RuntimeError(f"gates D and E are scored once, on at least {GATE_MIN_N} samples")
    if a.do == "dry":
        out = {"what": "Dry run of the second attempt's pilot at toy size. No score is reported.", "dry": True, **dry_run(a.first, a.fonts, a.negatives, a.device, a.batch, a.small, say)}
    elif a.do == "ladder":
        real_fonts(); net, meta = load_first(a.first, a.device); out = {"what": "Attempt 1 on paired drawn samples: training fonts against its two spent fonts, then with one thing made mild. It explains; it triggers nothing.", **ladder(net, meta, atlases(a.fonts, "joint"), a.device, a.n)}
    elif a.do == "arms":
        real_fonts(); out = {"what": "Four short training arms on shared pictures. Their weights are not kept.", **pilot_arms(a.first, a.fonts, a.negatives, a.device, max_seconds=a.max_minutes * 60, n=a.n, log=say)}
    elif a.do == "first":
        real_fonts(); net, meta = load_first(a.first, a.device); out = {"what": "Attempt 1 on gates D and E in three unseen fonts. Aggregates only; attempt 1 stays barred from real crops.", **both_gates(net, meta, atlases(a.fonts, "unseen"), a.device, a.n, log=say)}
    elif a.do == "rules":
        lad, arm, one = (json.load(open(p)) for p in (a.ladder, a.arms, a.first_gates))
        if len({x["code_sha256"] for x in (lad, arm, one)} | {base["code_sha256"]}) != 1 or any(x.get("dry") for x in (lad, arm, one)) or one["gate_e_id"] != gate_e_id():
            raise RuntimeError("the three steps of the pilot were not made by this code")
        if min(lad["n"], arm["n"], one["gate_d_unseen_fonts"]["exact_number_accuracy"]["n"]) < PILOT_N or not one["gate_e_1_to_3"]["enough_pieces"]:
            raise RuntimeError("a step of the pilot was scored on too few samples")
        meets = one["gate_e_1_to_3"]["meets_1_to_3"]; r = pilot_rules(arm, {"meets_gate_e_1_to_3": meets}); out = {"what": "The pilot's fixed reading and fixed action (record 03, second amendment).", **r, "picture_quality_contributes": lad["picture_quality_contributes"], "attempt_1_meets_gate_e_1_to_3": meets,
            "differences": arm.get("differences"), "bars_in_points": {c: v[3] for c, v in CAUSES.items()}, "gate_e_id": gate_e_id(), "font_list": list(UNSEEN)}
    elif a.do == "train2":
        real_fonts(); out = {"what": "The one full run of the second attempt; no clip was read by it.", **full_run(a, say)}
    else:
        real_fonts(); out = {"what": "Gates D and E of the second attempt, scored once. Nothing real.", **judge_second(a, say)}
    json.dump({**out, **base}, open(a.agg, "w"), indent=1); say(json.dumps(out))


def main(argv=None) -> None:
    a = parse_args(argv); say = lambda s: print(s, flush=True)
    if a.do in ("dry", "ladder", "arms", "first", "rules", "train2", "gate2"):
        second_main(a, say); return
    if a.do == "sheet":
        say(json.dumps(sheet(a.out, atlases(a.fonts, "train"), spec=synth.GATE_D if a.gate_ranges else None)))
    elif a.do == "fonts":
        groups = (FONT_FILES, UNSEEN_FILES, EXTRA_FILES) if a.second else (FONT_FILES,)
        if a.fetch:
            [fetch_fonts(a.out, g) for g in groups]
        if a.second:
            [check_fonts(a.out, g) for g in groups]; r = second_fonts_report(a.out); say("\n".join(r.pop("lines"))); say(json.dumps(r)); return
        if a.shapes:
            check_fonts(a.out); say("\n".join(digit_shapes(a.out))); return
        got = check_fonts(a.out); [atlases(a.out, w) for w in ("train", "held_out")]; say(json.dumps({"font_files_as_pinned": len(got), "commit": FONT_COMMIT, "sha256": got}))
    elif a.do == "negatives":
        say(json.dumps(cut_negatives(a.pair, a.out, a.every)))
    elif a.do == "train":
        import torch
        torch.manual_seed(SEED); t0 = time.time(); atlas = atlases(a.fonts, "train"); net = jersey.drawn_net(tuple(a.channels), a.blocks).to(a.device); n_par = sum(p.numel() for p in net.parameters())
        log = fit(batches(atlas, a.device, a.batch, SEED, a.negatives), net, a.device, max(1, a.samples // a.batch), a.max_minutes * 60 - (time.time() - t0), seconds_kept_back=60, log=say)
        z, lab, _ = drawn_logits(net.eval(), atlas, [SEED, 30], a.calib_n, a.device); tr, td = fit_temperatures(z, lab)
        settings = {"seed": SEED, "ranges": synth.RANGES, "neg_kinds": dict(zip(synth.NEG_KINDS, synth.NEG_SHARES)), "readable_share": synth.READABLE_SHARE, "real_share": REAL_SHARE if a.negatives else 0.0, "real_weight": REAL_WEIGHT, "real_game": REAL_GAME if a.negatives else None,
                    "batch": a.batch, "samples_asked": a.samples, "lr": LR, "weight_decay": DECAY, "font_commit": FONT_COMMIT if a.fonts else None, "families": atlas["families"]}
        meta = save_weights(a.out, net, {"what": "jersey reader trained on drawn numbers", "channels": a.channels, "blocks": a.blocks, "temperature_readable": tr, "temperature_digits": td, "training": settings, "samples_done": log["steps_done"] * a.batch, "gate_d": None})
        agg = {"what": "Training of the small jersey reader on drawn numbers; no clip was read by it.", "parameters": n_par, "settings": settings, "log": log, "samples_done": meta["samples_done"], "temperature_readable": tr, "temperature_digits": td, "weights_sha256": meta["weights_sha256"]}
        json.dump(agg, open(a.agg, "w"), indent=1); say(json.dumps(agg))
    elif a.do == "gate":
        if not a.fonts:
            raise RuntimeError("gate D is judged on the two held-out fonts; give --fonts")
        net, meta = load_weights(a.weights, a.device); g = gate_d(net, meta, atlases(a.fonts, "held_out"), a.device, a.gate_n)
        meta = save_weights(a.weights, net, {**meta, "gate_d": {"passed": g["passed"], "accuracy": g["exact_number_accuracy"]["share"], "false_reads": g["false_reads_on_blanks"]["share"], "n": a.gate_n}})
        json.dump({"what": "Gate D: drawn numbers in two fonts that training never saw. Nothing real.", **g, "weights_sha256": meta["weights_sha256"]}, open(a.agg, "w"), indent=1); say(json.dumps(g))


if __name__ == "__main__":
    selfcheck() if sys.argv[1:] == ["--selfcheck"] else main()
