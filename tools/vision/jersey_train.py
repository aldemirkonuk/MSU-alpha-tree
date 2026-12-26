#!/usr/bin/env python3
"""Train the small jersey-number reader on drawn numbers (decision record 03, amendment of 2026-12-26), and test it on drawn numbers.
  PYTHONPATH=src python tools/vision/jersey_train.py --selfcheck                          (CPU, under a minute: the loop overfits a tiny drawn set)
  PYTHONPATH=src python tools/vision/jersey_train.py sheet --out PRIVATE.png [--fonts DIR] (a contact sheet of drawn samples, to look at)
  PYTHONPATH=src python tools/vision/jersey_train.py fonts --out DIR [--fetch]            (check the pinned font files; --fetch downloads them first, Colab only)
  PYTHONPATH=src python tools/vision/jersey_train.py negatives --game G32 --pair CLIP.mp4 TRACKS.json [--pair ...] --out RUNTIME_DISK.npz
  PYTHONPATH=src python tools/vision/jersey_train.py train --fonts DIR --out WEIGHTS.npz --agg TRAIN.json [--negatives NPZ] [--samples 3000000] [--max-minutes 60]
  PYTHONPATH=src python tools/vision/jersey_train.py gate --fonts DIR --weights WEIGHTS.npz --agg GATE.json [--calib-n 20000] [--gate-n 20000]

train: the pictures of jersey_synth (drawn on the training device, never stored), AdamW, cosine schedule. The first TIMED_STEPS steps
are timed; the number of steps is then set so that the run ends inside --max-minutes, and the estimate is printed. Two temperatures
are fitted on a drawn calibration split (training fonts, other seeds).
gate: gate D of the amendment, on the two fonts that training never saw; the verdict is written INTO the weights file, and the reader
refuses weights without a passed gate. Nothing here opens a clip except `negatives`, and that only for training game G32.

FONTS: six families from https://github.com/google/fonts at one commit, all under the SIL Open Font License 1.1 (each OFL.txt was read on
2026-12-25; the licence text is the same in all six). The licence permits use, and says it does not reach documents made with the
fonts; that it does not bind trained weights either is a reading, not legal advice. Files are pinned by git blob id; any other
content stops the run. No font file is in this repository.

REAL CLOTH: `negatives` cuts, from G32 only, shorts patches (box rows 0.50 to 0.70, touched by no other box) and torso crops that another
box covers by more than 60 percent; none reaches into the head rows of another box. They are examples of "no readable number" with
weight 0.3, and the shorts patches also serve as cloth under drawn numbers. The file is private and belongs on the runtime disk only."""
from __future__ import annotations

import argparse, hashlib, json, os, sys, time, urllib.parse, urllib.request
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


# ---------------------------------------------------------------- fonts

def blob_id(data: bytes) -> str:
    """git's id of a file's content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def check_fonts(folder: str) -> dict:
    """{path: sha256} of the pinned font files under folder; RuntimeError when one is missing, changed, or has no OFL text beside it."""
    out = {}
    for f, (want, size) in FONT_FILES.items():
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


def fetch_fonts(folder: str) -> None:
    for f in FONT_FILES:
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


def atlases(folder: str, which: str) -> dict:
    """The glyph atlas of the training sets (fonts and block digits) or of the held-out fonts. folder "" = block digits only (tests, sheets).
    The held-out atlas has lettering of its own (other strings, set in the held-out fonts) and other noise: a gate that showed the net
    the very strips it was trained on would measure memory, not false reads."""
    seed = SEED if which == "train" else SEED + 1
    if not folder:
        return synth.build_atlas(synth.block_sets(), seed, n_strips=LETTER_STRIPS)
    check_fonts(folder); sets = TRAIN_SETS if which == "train" else HELD_OUT_SETS
    glyphs = [(f"{fam}_{i}", fam, synth.font_digits(os.path.join(folder, f), axes)) for i, (fam, f, axes) in enumerate(sets)]
    return synth.build_atlas(glyphs + (synth.block_sets() if which == "train" else []), seed, [os.path.join(folder, f) for _, f, _ in (TRAIN_SETS[:3] if which == "train" else HELD_OUT_SETS)], LETTER_STRIPS)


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
    h = hashlib.sha256(json.dumps({k: meta[k] for k in META_IN_SHA}, sort_keys=True).encode())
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
    net = jersey.drawn_net(tuple(meta["channels"]), meta["blocks"]); net.load_state_dict({k: torch.as_tensor(v) for k, v in arrays.items()})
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


def lr_at(step: int, steps: int, warmup: int = WARMUP) -> float:
    return LR * (min(1.0, (step + 1) / max(1, warmup)) if step < warmup else 0.5 * (1 + np.cos(np.pi * (step - warmup) / max(1, steps - warmup))))


def fit(next_batch, net, device: str, steps: int, max_seconds: float = 1e9, warmup: int = WARMUP, timed: int = TIMED_STEPS, seconds_kept_back: float = 0.0, log=None) -> dict:
    """The loop. next_batch(step) -> (pictures uint8, readable, tens, units, weight) on `device`. After `timed` steps the plan is cut
    to what fits into max_seconds less seconds_kept_back; the schedule then runs over the steps that will be done, and the clock still stops the loop."""
    import torch
    opt = torch.optim.AdamW(net.parameters(), lr=LR, weight_decay=DECAY); amp = device.startswith("cuda"); scaler = torch.amp.GradScaler(enabled=amp); net.train(); t0 = time.time(); planned, curve, per_step, i = steps, [], None, 0
    first = max(1, timed // 5)                         # the first steps start the kernels and are left out of the timing
    while i < planned:
        for g in opt.param_groups:
            g["lr"] = lr_at(i, planned, warmup)
        x, r, t, u, w = next_batch(i)
        with torch.autocast("cuda", enabled=amp):
            z = net(x.float().div(127.5).sub(1))
        loss = loss_of(z.float(), r, t, u, w); opt.zero_grad(set_to_none=True); scaler.scale(loss).backward(); scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(net.parameters(), 5.0); scaler.step(opt); scaler.update(); i += 1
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


def batches(atlas, device: str, n: int, seed: int = SEED, negatives: str = ""):
    """next_batch for fit: drawn samples, and with a negatives file REAL_SHARE of the batch from it (weight REAL_WEIGHT) in place of drawn unreadable ones, and its cloth under some drawn numbers."""
    import torch
    T = synth.atlas_to(atlas, device); real = cloth = None; k = 0
    if negatives:
        with np.load(negatives, allow_pickle=False) as z:
            real, cloth = torch.as_tensor(z["input"].transpose(0, 3, 1, 2).copy(), device=device), torch.as_tensor(z["cloth"], device=device)
        k = int(round(REAL_SHARE * n))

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


def gate_d(net, meta: dict, atlas, device: str, n: int) -> dict:
    """Gate D on the held-out glyphs, and what stands beside it."""
    temps = (meta["temperature_readable"], meta["temperature_digits"]); run = lambda s, **kw: judge(*drawn_logits(net, atlas, [SEED, 40 + s], n, device, **kw), temps)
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
    print("parameters of the full net:", n); print("jersey_train selfcheck ok")


def code_sha() -> str:
    """Hash of the code that decides a drawing, a read or a name: jersey.py, jersey_synth.py, this file and jersey_read.py."""
    here = os.path.dirname(os.path.abspath(__file__)); h = hashlib.sha256()
    for p in (jersey.__file__, synth.__file__, os.path.join(here, "jersey_train.py"), os.path.join(here, "jersey_read.py")):
        h.update(hashlib.sha256(open(p, "rb").read()).digest())
    return h.hexdigest()


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0]); sub = ap.add_subparsers(dest="do", required=True)
    s = sub.add_parser("sheet"); s.add_argument("--out", required=True, help="PRIVATE picture file"); s.add_argument("--fonts", default=""); s.add_argument("--gate-ranges", action="store_true")
    s = sub.add_parser("fonts"); s.add_argument("--out", required=True); s.add_argument("--fetch", action="store_true"); s.add_argument("--shapes", action="store_true")
    s = sub.add_parser("negatives"); s.add_argument("--game", required=True); s.add_argument("--pair", nargs=2, action="append", required=True); s.add_argument("--out", required=True); s.add_argument("--every", type=int, default=10)
    s = sub.add_parser("train"); s.add_argument("--fonts", required=True); s.add_argument("--negatives", default=""); s.add_argument("--out", required=True); s.add_argument("--agg", required=True)
    s.add_argument("--samples", type=int, default=3_000_000); s.add_argument("--batch", type=int, default=256); s.add_argument("--max-minutes", type=float, default=60); s.add_argument("--device", default="cuda"); s.add_argument("--calib-n", type=int, default=20000)
    s.add_argument("--channels", type=int, nargs=4, default=list(jersey.DRAWN_CHANNELS)); s.add_argument("--blocks", type=int, default=2)
    s = sub.add_parser("gate"); s.add_argument("--fonts", required=True); s.add_argument("--weights", required=True); s.add_argument("--agg", required=True); s.add_argument("--gate-n", type=int, default=20000); s.add_argument("--device", default="cuda")
    a = ap.parse_args(argv)
    if a.do == "negatives":
        jersey.require_training_game(a.game); jersey.refuse_other_games(*(p for pair in a.pair for p in pair), a.out)
        if a.game != REAL_GAME or jersey.game_codes(*(p for pair in a.pair for p in pair), a.out) - {REAL_GAME}:
            raise jersey.GameRefused(f"real patches come from {REAL_GAME} only")
    return a


def main(argv=None) -> None:
    a = parse_args(argv); say = lambda s: print(s, flush=True)
    if a.do == "sheet":
        say(json.dumps(sheet(a.out, atlases(a.fonts, "train"), spec=synth.GATE_D if a.gate_ranges else None)))
    elif a.do == "fonts":
        if a.fetch:
            fetch_fonts(a.out)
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
