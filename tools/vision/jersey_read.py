#!/usr/bin/env python3
"""Jersey-number reader on cached tracks plus video frames (decision record 03; no detector, no face or person re-identification model).
  PYTHONPATH=src python tools/vision/jersey_read.py SEGMENT.mp4 TRACKS_ROWS.json --game G30 --parseq-dir PARSEQ_CLONE --out PRIVATE_DIR
        [--kp KP.npz] [--teams teams_v2.json --team-features team_features.json] [--roster ROSTER.json [--kit-light TEAM]]
        [--agg AGG.json] [--every 3] [--device cuda] [--tag NAME] [--crops torso|bands]
  PYTHONPATH=src python tools/vision/jersey_read.py --reads PRIVATE_DIR/reads_NAME.json --game G30 --out PRIVATE_DIR [--teams ... --roster ...] [--agg ...]
  python tools/vision/jersey_read.py --selfcheck
  PYTHONPATH=src python tools/vision/jersey_read.py --synthetic      (drawn pictures and a stand-in recogniser; prints what each crop setting delivers)
  PYTHONPATH=src python tools/vision/jersey_read.py --reader drawn SEGMENT.mp4 TRACKS.json --game G30 --weights WEIGHTS.npz --out PRIVATE_DIR --roster ... --teams ... --team-features ... --agg AGG.json
  PYTHONPATH=src python tools/vision/jersey_read.py --reader drawn --looks PRIVATE_DIR/NAME_looks.npz --game G30 --weights WEIGHTS.npz --out PRIVATE_DIR ...      (names again from saved looks)

READER (--reader, opt-in): "parseq", the default, is everything described below. "drawn" is the small classifier trained on drawn numbers
(tools/vision/jersey_train.py; record 03, amendment of 2026-12-26). It has its own command line (--reader drawn --help), files and
settings hash and shares only the crops, tracks, poses and kit groups; the section "the drawn reader" near the end describes it.

First form (Colab T4): every --every-th frame, every tracked box of that frame gets a torso crop (msu_alpha.vision.jersey:
shoulders to hips from the cached keypoints, else box fractions; never above 18 percent of the box height nor above the lowest
confident head keypoint, so the head is kept out wherever a pose says where it is), the crop is padded to 4:1
with its own border colour, scaled to the recogniser's input and read by PARSeq (Bautista and Atienza, ECCV 2022; code Apache-2.0,
https://github.com/baudm/parseq, loaded from a local clone at a pinned commit; a general scene-text recogniser, NOT trained on
jerseys). Each read is kept with its confidence and the three things the vote needs: is the body square-on, do the marks touch a
side edge of the crop, how much of the crop another box covers. Second form (any machine, CPU): the vote and the aggregates
again from a saved reads file, for example when a roster arrives later; no video and no model.

CROPS (--crops, a named setting; it is in the settings hash and in every aggregate). "torso", the default and the first run's
setting: the whole-torso crop only, one read per box and frame. That crop is a median 34 px tall at 720p and is letterboxed to
the recogniser's 32 x 128 input, so a digit of about 10 px stays about 10 px, and at 1080p the larger crop is shrunk back to 32 px
(results/vision/jersey_run1.json: nothing read). "bands": besides that crop, number bands (jersey.band_crops: half the torso
crop's height at three offsets, never above its top, so the head stays out), each enlarged to the input, so a digit arrives
about twice as tall and, at 1080p, with the pixels the recording has. All crops of one frame are then ONE look for the vote
(jersey.frame_looks), and a ONE-digit read is confident only when its marks sit in the middle of the crop (jersey.CENTRE_MAX:
the digit that is left of a half-hidden two-digit number sits to one side). Under "torso" every result and the settings hash are
what they were before the setting existed.

Writes into PRIVATE_DIR (per tracklet, never in the repo): reads_NAME.json (every read) and votes_NAME.json (the decision per
tracklet). --agg gets counts, shares and intervals only: share of tracklets and of track-frames with an accepted number, the
disagreement rate inside a tracklet, numbers off the roster. No crop image is written anywhere.

ROSTER: one file per game, {team: [numbers]}, supplied by the stream owner; this tool invents none. Either name the two teams
"light" and "dark" after the kit each wears in THIS game, or use any two names and say which wears the lighter kit with
--kit-light. Without a roster, or without --teams and --team-features (the kit groups and their lightness from team_assign.py),
no number is accepted: tracklets whose reads agree twice are reported as agreed_unchecked. A roster that cannot be used is an
error before anything is read, not a silent run without the check: more or fewer than two teams, two teams that are not named
light and dark without --kit-light, or a --kit-light that names no team of the roster. Which team wears the lighter kit is an
input, not something this tool sees; kit_swap_check in the aggregate says how many confident reads are off the roster as given
and with the two teams swapped (a hint without truth: a lower share as given is what a right entry should show).

Development training games only (G30-G36, G38): --game and every path are checked before anything is opened. Nothing here is
compared with truth: an accepted number is "computable", not validated."""
from __future__ import annotations

import argparse, collections, hashlib, json, os, sys
import numpy as np
from msu_alpha.vision import jersey

TEAM_MARGIN = 0.3                # as team_assign.CONFIDENT_MARGIN: a team below this margin is not used for the roster check
POSE_IOU = 0.7                   # a track box takes the cached pose whose box overlaps it at least this much on the same frame
ASPECT = 4.0                     # width / height of the recogniser input (32 x 128)
DIGITS = "0123456789"


BAND_NAMES = ("BAND_HEIGHT", "BAND_TOPS", "BAND_MAX_ASPECT")


def check_crops(crops: str) -> str:
    if crops not in jersey.CROP_SETTINGS:
        raise ValueError(f"crops is {crops!r}; the settings are {', '.join(jersey.CROP_SETTINGS)}")
    return crops


def settings(every: int, p: jersey.VoteParams = jersey.VoteParams(), crops: str = "torso") -> dict:
    """Everything that decides a read or a vote, for the aggregate file and its hash. All of it is fixed in code before any clip is read.
    Under "torso" this is exactly what it was before the crop setting existed (same keys, same hash as the first run's
    reader); under "bands" it also holds "crops": "bands", the band geometry and the look rule, so the two never share a hash."""
    names = ("HEAD_FRAC", "HEAD_KPS", "HEAD_PAD", "BOX_ROWS", "BOX_COLS", "KP_CONF", "POSE_PAD", "MIN_HALF_WIDTH", "SIDE_ON_RATIO", "MIN_CROP_H", "MIN_CROP_W",
             "INK_CONTRAST", "INK_SHARE", "INK_COL", "EDGE_FRAC")
    out = {"crop": {k: getattr(jersey, k) for k in names}, "vote": jersey.asdict(p), "every": every, "team_margin": TEAM_MARGIN, "pose_iou": POSE_IOU, "aspect": ASPECT}
    if check_crops(crops) == "bands":
        out.update({"crops": "bands", "bands": {k: getattr(jersey, k) for k in BAND_NAMES}, "one_digit_centre_max": jersey.CENTRE_MAX,
                    "looks": "all crops of a frame are one look: its best confident read; confident reads of different numbers in one frame disagree"})
    return json.loads(json.dumps(out))


def sha_obj(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def load_tracks(path) -> dict:
    """{frame: [(track id, box xyxy), ...]} from a tracks_rows.json ({"tracks": [[frame, id, box, score], ...]})."""
    by_f = collections.defaultdict(list)
    for row in json.load(open(path))["tracks"]:
        by_f[int(row[0])].append((int(row[1]), [float(v) for v in row[2]]))
    return dict(by_f)


def load_poses(path) -> dict:
    """{frame: (boxes (n, 4), keypoints (n, 17, 2), confidences (n, 17))} from the npz keypoint cache of bakeoff_pose.py."""
    with np.load(path, allow_pickle=False) as z:
        fr, box, kp, conf = z["frame"], z["box"].astype(float), z["kp"].astype(float), z["conf"].astype(float)
    order = np.argsort(fr, kind="stable"); fr = fr[order]; cuts = np.flatnonzero(np.diff(fr)) + 1
    return {int(f[0]): (box[i], kp[i], conf[i]) for f, i in zip(np.split(fr, cuts), np.split(order, cuts))} if len(fr) else {}


def pose_of(box, poses_f) -> tuple:
    """(keypoints, confidences) of the cached pose whose box overlaps this track box most, when that is at least POSE_IOU; else (None, None)."""
    if poses_f is None or not len(poses_f[0]):
        return None, None
    b = poses_f[0]; x1 = np.maximum(b[:, 0], box[0]); y1 = np.maximum(b[:, 1], box[1]); x2 = np.minimum(b[:, 2], box[2]); y2 = np.minimum(b[:, 3], box[3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    iou = inter / ((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) + (box[2] - box[0]) * (box[3] - box[1]) - inter + 1e-9); j = int(iou.argmax())
    return (poses_f[1][j], poses_f[2][j]) if iou[j] >= POSE_IOU else (None, None)


def plan_crops(by_f: dict, poses: dict, frame_wh, every: int, crops: str = "torso") -> tuple[dict, dict]:
    """The geometry of every crop that would be read, without any image: {frame: [(track id, crop dict, occluded share), ...]}
    for the frames with index % every == 0, and counts. Also what a run without video can report about crop sizes.
    Under crops="bands" each crop dict also has "bands": [{"name", "rect", "occluded"}], the number bands of that torso
    crop with the cover of each band by another box; the torso entries and their counts are the same under both settings."""
    plan, c = {}, collections.Counter(); check_crops(crops)
    for f in sorted(by_f):
        if f % every:
            continue
        rows = by_f[f]; out = []
        for tid, box in rows:
            kp, conf = pose_of(box, poses.get(f)); crop = jersey.torso_crop(box, frame_wh, kp, conf); c["boxes_on_sampled_frames"] += 1
            if not crop["ok"]:
                c["not_read_" + crop["why"]] += 1; continue
            occ = jersey.occluded_share(crop["rect"], [b for t, b in rows if t != tid])
            c["crops"] += 1; c["crops_from_" + crop["source"]] += 1; c["crops_side_on_" + {True: "yes", False: "no", None: "unknown"}[crop["side_on"]]] += 1
            c["crops_covered_over_limit"] += occ > jersey.VoteParams().occluded_max
            if crops == "bands":
                others = [b for t, b in rows if t != tid]
                crop = {**crop, "bands": [{**b, "occluded": jersey.occluded_share(b["rect"], others)} for b in jersey.band_crops(crop["rect"])]}
                c["band_crops"] += len(crop["bands"])
            out.append((tid, crop, occ))
        if out:
            plan[f] = out
    return plan, dict(c)


def prepare(crop_img: np.ndarray, size_hw) -> np.ndarray:
    """One crop (BGR uint8) as the recogniser input: padded to 4:1 with its border colour, scaled to size_hw, still BGR uint8."""
    import cv2
    return cv2.resize(jersey.letterbox(crop_img, size_hw[1] / size_hw[0]), (size_hw[1], size_hw[0]), interpolation=cv2.INTER_CUBIC)


def read_clip(frames, by_f: dict, poses: dict, recogniser, every: int = 3, batch: int = 256, crops: str = "torso") -> tuple[dict, dict]:
    """Read every planned crop. frames: iterable of (frame index, BGR image); recogniser: an object with .size (H, W), .itos,
    .eos and __call__(list of BGR uint8 images of that size) -> probabilities (n, T, C).
    Returns ({track id: [jersey.Read, ...]}, counts). Under crops="bands" a box gives its torso read and then one read per
    number band (Read.crop names it) with the size of that band. A band read is never trusted more than the torso read
    of its box: its marks touch an edge when the band's or the torso crop's do, its cover is the larger of the two, and
    the pose flag is the box's. Under "bands" every read also carries off_centre (jersey.mark_offset of its crop; a band:
    the larger of its own and its torso crop's), which the gate uses for one-digit reads; under "torso" no read carries
    it, so the reads and their gate are the first run's."""
    reads, counts, pending, plan, wh = collections.defaultdict(list), collections.Counter(), [], None, None

    def flush():
        if not pending:
            return
        probs = np.asarray(recogniser([im for _, _, im in pending]))
        for (tid, meta, _), pr in zip(pending, probs):
            text, each = jersey.decode_probs(pr, recogniser.itos, recogniser.eos)
            reads[tid].append(jersey.Read(text=text, conf=round(float(min(each)), 4), **meta))
        pending.clear()

    for f, im in frames:
        if f % every or f not in by_f:
            continue
        if wh is None:
            wh = (im.shape[1], im.shape[0]); plan, geo = plan_crops(by_f, poses, wh, every, crops); counts.update(geo)
        if (im.shape[1], im.shape[0]) != wh:
            raise RuntimeError("the frame size changes inside the segment")
        counts["frames_read"] += 1
        for tid, crop, occ in plan.get(f, []):
            x0, y0, x1, y1 = crop["rect"]; px = im[y0:y1, x0:x1]; ink = jersey.ink_span(px)
            counts["crops_with_marks"] += ink["ink"]; counts["crops_marks_touch_an_edge"] += ink["ink"] and (ink["touch_left"] or ink["touch_right"])
            touch = bool(ink["touch_left"] or ink["touch_right"]) if ink["ink"] else None
            meta = {"frame": int(f), "crop_h": y1 - y0, "crop_w": x1 - x0, "side_on": crop["side_on"],
                    "edge": touch, "occluded": round(occ, 4), "source": crop["source"]}
            off = jersey.mark_offset(ink) if crops == "bands" else None
            if crops == "bands":
                meta["off_centre"] = off
            pending.append((tid, meta, prepare(px, recogniser.size)))
            for b in crop.get("bands", ()):
                bx0, by0, bx1, by1 = b["rect"]; bpx = im[by0:by1, bx0:bx1]; bink = jersey.ink_span(bpx)
                counts["band_crops_with_marks"] += bink["ink"]; counts["band_crops_marks_touch_an_edge"] += bink["ink"] and (bink["touch_left"] or bink["touch_right"])
                bmeta = {"frame": int(f), "crop_h": by1 - by0, "crop_w": bx1 - bx0, "side_on": crop["side_on"],
                         "edge": bool(bink["touch_left"] or bink["touch_right"] or touch) if bink["ink"] else None,   # the worse of the band and its torso crop
                         "occluded": round(max(b["occluded"], occ), 4), "source": crop["source"], "crop": b["name"],
                         "off_centre": max((v for v in (jersey.mark_offset(bink), off) if v is not None), default=None) if bink["ink"] else None}
                pending.append((tid, bmeta, prepare(bpx, recogniser.size)))
            if len(pending) >= batch:
                flush()
    flush()
    return dict(reads), dict(counts)


class Parseq:
    """PARSeq from a local clone of https://github.com/baudm/parseq (torch.hub, source="local"; the pretrained weights are
    fetched by that code from the project's own release files). The tests run this class on a stand-in hub entry that
    answers from mark colour (no recogniser, no weights); the real model has never been loaded outside Colab."""

    def __init__(self, repo_dir: str, device: str = "cuda"):
        import torch
        self.torch, self.device = torch, device
        self.model = torch.hub.load(repo_dir, "parseq", pretrained=True, source="local", trust_repo=True).eval().to(device)
        tok = self.model.tokenizer; self.itos = list(tok._itos); self.eos = int(tok.eos_id)
        hw = getattr(self.model.hparams, "img_size", (32, 128)); self.size = (int(hw[0]), int(hw[1]))
        with torch.no_grad():
            n_class = int(self.model(torch.zeros(1, 3, *self.size, device=device)).shape[-1])
        bad = [d for d in DIGITS if d not in self.itos or self.itos.index(d) >= n_class]
        if bad or self.eos >= n_class or self.size[1] / self.size[0] != ASPECT:
            raise RuntimeError(f"this PARSeq build is not what jersey_read.py expects (digits missing from its classes: {bad}; end class {self.eos} of {n_class}; "
                               f"input {self.size}). Nothing was read.")
        self.itos = self.itos[:n_class]
        ckpt = os.path.join(torch.hub.get_dir(), "checkpoints")
        self.info = {"name": "PARSeq (parseq, pretrained)", "source": "https://github.com/baudm/parseq", "input_hw": list(self.size), "classes": n_class,
                     "weights": {f: sha_file(os.path.join(ckpt, f)) for f in sorted(os.listdir(ckpt)) if "parseq" in f.lower()} if os.path.isdir(ckpt) else {}}

    def __call__(self, images: list) -> np.ndarray:
        torch = self.torch
        x = torch.from_numpy(np.stack(images)[..., ::-1].copy()).to(self.device).permute(0, 3, 1, 2).float().div(255).sub(0.5).div(0.5)
        with torch.no_grad():
            return self.model(x).softmax(-1).float().cpu().numpy()


def sha_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def resolve_teams(teams_path: str, features_path: str, roster: dict | None, kit_light: str) -> tuple[dict, dict]:
    """({track id: roster team}, a public note). A track gets a roster team only when its kit group is team_a or team_b
    with a margin of at least TEAM_MARGIN, the lighter of the two groups is known from the feature file, and the roster
    says which of its teams wears the lighter kit."""
    note = {"teams_file": bool(teams_path), "team_features_file": bool(features_path), "roster": roster is not None}
    if not (teams_path and features_path and roster):
        return {}, {**note, "roster_check": "off: it needs --teams, --team-features and --roster"}
    raw = json.load(open(teams_path)); feat = json.load(open(features_path))
    groups = {int(t): v["team"] for t, v in raw.items() if isinstance(v, dict) and v.get("team") in ("team_a", "team_b")}
    sure = {t: g for t, g in groups.items() if float(raw[str(t)].get("margin") or 0.0) >= TEAM_MARGIN}
    kit = jersey.kit_of_groups(feat["ids"], feat["features"], groups, feat.get("samples")); by_kit = jersey.roster_team_of_kits(roster, kit_light)
    note.update({"tracks_in_a_team_group": len(groups), "of_those_with_a_confident_margin": len(sure), "team_margin": TEAM_MARGIN,
                 "lighter_group_known": bool(kit), "roster_teams": len(roster), "roster_sizes": sorted(len(v) for v in roster.values()),
                 "roster_tells_the_lighter_kit": bool(by_kit)})
    if not kit or not by_kit:
        return {}, {**note, "roster_check": "off: the lighter kit group or the roster team that wears it is not known (name the roster teams light and dark, or give --kit-light)"}
    return {t: by_kit[kit[g]] for t, g in sure.items()}, {**note, "roster_check": "on"}


def require_usable_roster(roster: dict, kit_light: str) -> dict:
    """{"light": roster team, "dark": roster team} for a roster the check can use; ValueError with the reason otherwise.
    Usable: exactly two teams, and either they are named light and dark (kit_light empty or "light") or kit_light names
    one of them. The same rule as jersey.roster_team_of_kits, which answers {} without saying why."""
    teams = sorted(roster)
    if len(teams) != 2:
        raise ValueError(f"the roster file has {len(teams)} team(s); a game has two")
    by_kit = jersey.roster_team_of_kits(roster, kit_light)
    if not by_kit:
        if set(teams) == {"dark", "light"}:
            raise ValueError(f"the roster teams are named light and dark, but --kit-light is {kit_light!r}; leave it out")
        raise ValueError(f"--kit-light is {kit_light!r}, which is not one of the two roster teams; give the name of the team in the lighter kit" if kit_light
                         else "the roster teams are not named light and dark: say which of the two wears the lighter kit with --kit-light")
    return by_kit


def kit_swap_check(reads: dict, team_of: dict, roster: dict | None, p: jersey.VoteParams = jersey.VoteParams(), crops: str = "torso") -> dict | None:
    """How many confident reads on tracklets with a roster team are off that team's roster, as the teams were given and
    with the two roster teams swapped. Counts and shares only; None without a two-team roster. Nothing here is truth:
    numbers both teams wear say nothing, and a wrong read can land on either roster. A clearly lower share as given is
    what a right kit entry should show; the opposite is a reason to look at the clip before using any number."""
    if roster is None or len(roster) != 2:
        return None
    a, b = sorted(roster); other = {a: b, b: a}; n = off = off_swapped = tracklets = 0
    for t, L in reads.items():
        if team_of.get(t) not in other:
            continue
        nums = [jersey.parse_number(r.text) for r in (L if crops == "torso" else jersey.frame_looks(L, p)[0]) if jersey.is_confident(r, p)[0]]   # bands: looks, not crops
        tracklets += bool(nums); n += len(nums)
        off += sum(m not in roster[team_of[t]] for m in nums); off_swapped += sum(m not in roster[other[team_of[t]]] for m in nums)
    share = lambda k: round(k / n, 4) if n else None
    return {"tracklets_with_a_team_and_a_confident_read": tracklets, "confident_reads": n, "numbers_on_both_rosters": len(roster[a] & roster[b]),
            "off_roster_as_given": {"k": off, "share": share(off), "interval_95_wilson_reads_as_independent": jersey.wilson(off, n)},
            "off_roster_if_swapped": {"k": off_swapped, "share": share(off_swapped), "interval_95_wilson_reads_as_independent": jersey.wilson(off_swapped, n)},
            "reading": "no confident read on a tracklet with a team" if not n else "fewer off the roster as given" if off < off_swapped
                       else "fewer off the roster if swapped: look at the clip" if off > off_swapped else "the same either way: says nothing"}


def decide(reads: dict, tracklets: dict, team_of: dict, roster: dict | None, p: jersey.VoteParams = jersey.VoteParams(), crops: str = "torso") -> dict:
    """{track id: vote} for every tracklet (also those without any read). tracklets = {id: {"n_frames", "first", "last"}}.
    crops: the named crop setting the reads were made with ("bands": all crops of a frame are one look)."""
    return {t: jersey.vote_tracklet(reads.get(t, []), roster[team_of[t]] if roster is not None and t in team_of else None, p, crops) for t in tracklets}


def crops_detail(reads: dict, votes: dict, input_hw=(32, 128), plain: dict | None = None) -> dict:
    """What the "bands" setting adds to an aggregate: sizes and reads per kind of crop, how much each kind is enlarged into
    the recogniser's input, and how the crops of a frame became looks. Counts and percentiles only. plain: the votes
    under the plainer look rule (jersey.frame_looks with per_number=False), counted beside the setting's own."""
    q = lambda v: [round(float(x), 3) for x in np.percentile(v, [10, 50, 90])] if len(v) else None
    kinds = collections.defaultdict(list)
    for L in reads.values():
        for r in L:
            kinds[r.crop].append(r)
    by = {}
    for k in sorted(kinds):
        L = kinds[k]; gate = [jersey.is_confident(r) for r in L]
        by[k] = {"reads": len(L), "a_number": sum(jersey.parse_number(r.text) is not None for r in L), "confident": sum(ok for ok, _ in gate),
                 "unconfident_by_first_reason": dict(sorted(collections.Counter(w for ok, w in gate if not ok).items())),
                 "crop_height_px_p10_p50_p90": q([r.crop_h for r in L]), "read_confidence_p10_p50_p90": q([r.conf for r in L]),
                 "input_px_per_source_px_p10_p50_p90": q([jersey.input_scale(r.crop_h, r.crop_w, input_hw) for r in L])}
    st = collections.Counter(); frm = collections.Counter()
    for v in votes.values():
        s = v.get("looks") or {}
        st.update({k: s.get(k, 0) for k in ("frames", "crop_reads", "looks", "frames_with_a_confident_look", "frames_whose_crops_disagree")}); frm.update(s.get("looks_from") or {})
    return {"by_crop": by, "looks": {**{k: int(st[k]) for k in ("frames", "crop_reads", "looks", "frames_with_a_confident_look", "frames_whose_crops_disagree")},
                                     "looks_from": dict(sorted(frm.items()))},
            **({} if plain is None else {"if_a_frame_whose_crops_disagree_gave_only_its_best_read": {
                "status_counts": {k: sum(v["status"] == k for v in plain.values()) for k in jersey.STATUSES},
                "tracklets_whose_status_differs": sum(plain[t]["status"] != votes[t]["status"] for t in plain if t in votes),
                "note": "not the setting's rule: here a frame is exactly one look, its best confident read, and a confident read of another number by another "
                        "crop of the same frame is ignored; shown so that the cost of the stricter rule can be read off one run"}}),
            "top_level_numbers": "read_confidence_p10_p50_p90 and one_digit_reads_at_or_above_the_confidence_line count every crop read (torso and bands), "
                                 "so they are not comparable with a torso run; by_crop.torso is. crop_height_px_p10_p50_p90 is of the torso crops only",
            "note": "every count of reads under all_tracklets is a count of LOOKS (one per box and frame, one per number where the crops of a frame disagree); "
                    "by_crop counts the single crops; input_px_per_source_px over 1 means enlarged (no detail is added), under 1 shrunk (detail is lost)"}


def public(game: str, tag: str, every: int, tracklets: dict, votes: dict, team_of: dict, team_note: dict, counts: dict, reads: dict, roster, recogniser: dict, role: str,
           crops: str = "torso") -> dict:
    """The aggregate file: no row per tracklet, no number tied to a tracklet. "crops" names the crop setting; under "bands"
    crop_height_px is still of the whole-torso crops (comparable with a "torso" run) and crops_detail holds the rest."""
    n_frames = {t: v["n_frames"] for t, v in tracklets.items()}; spans = {t: (v["first"], v["last"]) for t, v in tracklets.items()}
    loose = decide(reads, tracklets, team_of, roster, jersey.VoteParams(off_roster_vetoes=False), crops)
    conf = [r.conf for L in reads.values() for r in L]; heights = [r.crop_h for L in reads.values() for r in L if r.crop == "torso"]
    one = [(r, jersey.is_confident(r)) for L in reads.values() for r in L if (jersey.parse_number(r.text) or "xx").__len__() == 1 and r.conf >= jersey.VoteParams().conf_min]
    q = lambda v: [round(float(x), 3) for x in np.percentile(v, [10, 50, 90])] if len(v) else None
    extra = {}
    if crops != "torso":
        plain = {t: jersey.vote_looks(reads.get(t, []), roster[team_of[t]] if roster is not None and t in team_of else None, per_number=False) for t in tracklets}
        extra = {"crops_detail": crops_detail(reads, votes, tuple(recogniser.get("input_hw") or (32, 128)), plain)}
    band_caveats = [] if crops == "torso" else [
        "crops is bands: a box is read four times (torso crop and three number bands) and the crops of a frame are one look; a frame whose crops read two different "
        "numbers confidently blocks its tracklet as a disagreement, which costs tracklets when a band that cuts a number misreads it with confidence",
        "a band enlarges the digits into the recogniser's input; enlarging adds no detail: at 720p a digit of about 10 source pixels is still 10 source pixels",
        "a number taller than 35 percent of the torso crop, or reaching below 80 percent of it, is whole in no band; a band that cuts a number at its top or bottom is still read",
        "that the bands deliver a larger digit, and that one frame is one look, is shown on drawn pictures with a stand-in recogniser (--synthetic); "
        "whether THIS recogniser reads the enlarged digits is what the run measures",
        "a one-digit read is confident only when the middle of its marks is within %s of the crop width of the crop's middle: the digit left of a half-hidden two-digit "
        "number sits to one side, also when what hides the other digit is no tracked box and as light or dark as the kit. Not caught: a crop that is itself off the "
        "middle of the body by about half a digit, or a number that is not in the middle of the kit. The line is a convention set on drawn pictures (true one-digit "
        "numbers there are at most 0.10 off with the crop 2 px off the middle, a remaining digit at least 0.115 off): the margin is thin, and what the test costs "
        "true one-digit numbers on real footage is not known (one_digit_reads_at_or_above_the_confidence_line.demoted_by counts off_centre)" % jersey.CENTRE_MAX]
    return {"what": "Jersey-number reads on tracked boxes of one training segment, voted per tracklet (decision record 03). Counts, shares and intervals only.",
            "game": game, "split": "training", "role_of_this_clip": role, "tier": "computable", "tracks": tag, "crops": crops,
            "settings": settings(every, crops=crops), "settings_sha256": sha_obj(settings(every, crops=crops)),
            "recogniser": recogniser, "teams_and_roster": team_note, "crops_and_frames": counts,
            "read_confidence_p10_p50_p90": q(conf), "crop_height_px_p10_p50_p90": q(heights),
            "one_digit_reads_at_or_above_the_confidence_line": {"n": len(one), "kept_confident": sum(ok for _, (ok, _) in one),
                                                                "demoted_by": dict(collections.Counter(w for _, (ok, w) in one if not ok))},
            "all_tracklets": jersey.aggregate(votes, n_frames, spans, team_of),
            "tracklets_of_30_frames_or_more": jersey.aggregate(votes, n_frames, spans, team_of, min_frames=30),
            "kit_swap_check": kit_swap_check(reads, team_of, roster, crops=crops), **extra,
            "if_off_roster_reads_did_not_veto": {"tracklets_with_an_accepted_number": sum(v["status"] == "accepted" for v in loose.values()),
                                                 "pairs_of_one_team_with_the_same_accepted_number_at_once": jersey.simultaneous_duplicates(loose, spans, team_of)},
            "caveats": ["no identity labels exist: nothing here says a number is right; an accepted number is computable, not validated",
                        "the recogniser is a general scene-text model, not trained on jerseys; its confidence is not a calibrated probability",
                        "every threshold is a convention fixed before the first read, not a fitted value",
                        "reads of neighbouring frames are not independent; intervals on shares of reads treat them as if they were and are too narrow",
                        "the team of a tracklet comes from an unsupervised kit-colour grouping that is itself not validated",
                        "which roster team wears the lighter kit is an input (the team names, or --kit-light), not something read from the video; "
                        "kit_swap_check is a hint about it, not a test",
                        "the mark test counts an arm, a stripe or the floor at the crop's side as touching the edge, which costs one-digit reads",
                        "the roster check only removes numbers nobody on the team wears: of the 101 possible numbers a wrong read lands on a roster of n numbers "
                        "by chance about n times in 101 (roster sizes are under teams_and_roster), and more often for one-digit numbers",
                        "a two-digit number can still be taken for one digit when the other digit is hidden by something that is no tracked box and reaches "
                        "no side of the crop (the player's own arm, the ball) on two views and no weaker read of the tracklet saw both digits",
                        "the crop is padded to the recogniser's 4:1 input, not stretched as that model's training crops were; which of the two reads "
                        "small digits better has not been compared",
                        "the head is kept out of a crop by the 18 percent line and, where a pose is matched, by the head keypoints; a box without a matched "
                        "pose has only the first line"] + band_caveats}


def write_out(out_dir: str, agg_path: str, game: str, tag: str, every: int, tracklets: dict, reads: dict, counts: dict, team_of: dict, team_note: dict, roster, recogniser: dict, role: str,
              crops: str = "torso") -> dict:
    votes = decide(reads, tracklets, team_of, roster, crops=check_crops(crops))
    os.makedirs(out_dir, exist_ok=True)
    json.dump({"game": game, "tag": tag, "every": every, "crops": crops, "settings": settings(every, crops=crops), "recogniser": recogniser, "counts": counts,
               "tracklets": {str(t): {**tracklets[t], "reads": [jersey.read_to_json(r) for r in reads.get(t, [])]} for t in tracklets}},
              open(os.path.join(out_dir, f"reads_{tag}.json"), "w"))
    json.dump({str(t): {**v, "team": team_of.get(t), **tracklets[t]} for t, v in votes.items()}, open(os.path.join(out_dir, f"votes_{tag}.json"), "w"))
    agg = public(game, tag, every, tracklets, votes, team_of, team_note, counts, reads, roster, recogniser, role, crops)
    if agg_path:
        json.dump(agg, open(agg_path, "w"), indent=1)
    return agg


def tracklet_table(by_f: dict) -> dict:
    t = {}
    for f, rows in by_f.items():
        for tid, _ in rows:
            r = t.setdefault(tid, {"n_frames": 0, "first": f, "last": f}); r["n_frames"] += 1; r["first"] = min(r["first"], f); r["last"] = max(r["last"], f)
    return t


class _Scripted:
    """A stand-in recogniser for the self-check and the tests: answers from a script, one text and confidence per crop in call order."""
    size, eos, itos = (32, 128), 0, ["[E]"] + list(DIGITS) + ["a"]

    def __init__(self, script: list):
        self.script, self.seen = list(script), []

    def __call__(self, images: list) -> np.ndarray:
        out = np.full((len(images), 4, len(self.itos)), 1e-6)
        for i, im in enumerate(images):
            assert im.shape == (32, 128, 3) and im.dtype == np.uint8
            self.seen.append(im); text, conf = self.script.pop(0)
            for k, ch in enumerate(text):
                out[i, k, self.itos.index(ch)] = conf
            out[i, len(text), 0] = conf
        return out


# ---------------------------------------------------------------- drawn pictures and a stand-in recogniser (no video, no model)

SYN_FLOOR, SYN_KIT, SYN_INK, SYN_OTHER, SYN_HEAD = 120, 45, 240, 100, 85   # grey levels of the drawn scene; the head is a plain block
SYN_SIZES = {"720p": ((1280, 720), 34, 10), "1080p": ((1920, 1080), 51, 15)}   # frame size, torso crop height (the first run's median at 720p; times 1.5), digit height


def draw_number(number: str, digit_h: int, ss: int = 8) -> np.ndarray:
    """The number as a mask (uint8, 0 or 255) at ss times the size: every digit digit_h * ss rows tall, digits 0.22 of
    that apart. Drawn large and scaled, so the digit height is exact whatever the font."""
    import cv2
    H = digit_h * ss; gap = max(1, int(round(0.22 * H))); glyphs = []
    for ch in number:
        big = np.zeros((200, 200), np.uint8); cv2.putText(big, ch, (40, 150), cv2.FONT_HERSHEY_SIMPLEX, 4.0, 255, 14, cv2.LINE_AA)
        ys, xs = np.nonzero(big > 127); g = big[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        glyphs.append((cv2.resize(g, (max(1, int(round(g.shape[1] * H / g.shape[0]))), H), interpolation=cv2.INTER_AREA) > 127).astype(np.uint8) * 255)
    out = np.zeros((H, sum(g.shape[1] for g in glyphs) + gap * (len(glyphs) - 1)), np.uint8); x = 0
    for g in glyphs:
        out[:, x:x + g.shape[1]] = g; x += g.shape[1] + gap
    return out


def draw_player(frame_wh, torso_h: int, digit_h: int, number: str, cx: int = 400, top: int = 300, number_top: float = 0.2, shift: int = 0, cover=None, cover_grey: int = SYN_OTHER,
                blur: float = 0.6, noise: float = 2.0, jpeg: int = 60, seed: int = 0, ss: int = 8) -> dict:
    """One drawn frame with one player-like figure: a head block, a kit-coloured torso torso_h pixels from the shoulder line
    to the hip line with `number` on it (digits digit_h pixels tall, their top number_top of the torso below the shoulder
    line, moved `shift` pixels sideways), legs. cover = (x0, x1): a block of grey level cover_grey over those frame columns of the
    torso rows (another body in front). The figure is drawn at ss times the size and averaged down, then blurred
    (Gaussian, sigma `blur`), given noise (sigma `noise` grey levels) and passed through JPEG at quality `jpeg` in memory.
    Returns {"frame" (BGR uint8), "box", "kp", "conf" (COCO-17), "shoulder_y", "hip_y", "digit_rows": (first, last + 1)}.
    Grey blocks only: no face, no skin, no hair."""
    import cv2
    W, H = frame_wh; t = torso_h; head = int(round(0.6 * t)); legs = int(round(1.5 * t)); half = int(round(0.55 * t))
    x1, y1, x2, y2 = cx - half, top - head, cx + half, top + t + legs
    big = np.full(((y2 - y1) * ss, (x2 - x1) * ss), SYN_FLOOR, np.uint8); u = lambda v: int(round(v * ss))
    big[:u(head - 0.1 * t), u(half - 0.2 * t):u(half + 0.2 * t)] = SYN_HEAD
    big[u(head - 0.1 * t):u(head + 1.1 * t), u(half - 0.5 * t):u(half + 0.5 * t)] = SYN_KIT
    big[u(head + 1.1 * t):, u(half - 0.35 * t):u(half + 0.35 * t)] = SYN_OTHER
    m = draw_number(number, digit_h, ss); ny = u(head + number_top * t); nx = u(half + shift) - m.shape[1] // 2
    a, b = max(nx, 0), min(nx + m.shape[1], big.shape[1])
    if b > a:
        region = big[ny:ny + m.shape[0], a:b]; region[m[:region.shape[0], a - nx:b - nx] > 0] = SYN_INK
    small = cv2.resize(big, (x2 - x1, y2 - y1), interpolation=cv2.INTER_AREA)
    frame = np.full((H, W), SYN_FLOOR, np.uint8); frame[y1:y2, x1:x2] = small
    if cover:
        frame[top - int(0.1 * t):top + int(1.1 * t), cover[0]:cover[1]] = cover_grey
    f = cv2.GaussianBlur(frame, (0, 0), blur).astype(float) if blur else frame.astype(float)
    f = np.clip(f + np.random.default_rng(seed).normal(0, noise, f.shape), 0, 255).astype(np.uint8)
    bgr = cv2.cvtColor(f, cv2.COLOR_GRAY2BGR)
    if jpeg:
        bgr = cv2.imdecode(cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, int(jpeg)])[1], cv2.IMREAD_COLOR)   # in memory; no file is written
    kp = np.zeros((17, 2)); conf = np.full(17, 0.9)
    kp[list(jersey.HEAD_KPS)] = [cx, top - 0.3 * t]
    kp[[jersey.L_SH, jersey.R_SH]] = [[cx + 0.4 * t, top], [cx - 0.4 * t, top]]; kp[[jersey.L_HIP, jersey.R_HIP]] = [[cx + 0.3 * t, top + t], [cx - 0.3 * t, top + t]]
    return {"frame": bgr, "box": [float(x1), float(y1), float(x2), float(y2)], "kp": kp, "conf": conf, "shoulder_y": top, "hip_y": top + t,
            "digit_rows": (top + int(round(number_top * t)), top + int(round(number_top * t)) + digit_h)}


def marks_in_input(im: np.ndarray) -> tuple[int, list]:
    """(height of the marks in rows, [(first, last + 1) column of each separate mark]) of one recogniser input (BGR uint8)
    of the drawn scene: pixels lighter than halfway between kit and marks are marks; a mark is a run of columns with at
    least two such pixels, two or more columns wide."""
    g = np.asarray(im, float).mean(2) > (SYN_KIT + SYN_INK) / 2 + 10
    rows = np.flatnonzero(g.sum(1) >= 2); cols = g.sum(0) >= 2; runs, start = [], None
    for x in range(len(cols) + 1):
        on = x < len(cols) and cols[x]
        if on and start is None:
            start = x
        elif not on and start is not None:
            runs += [(start, x)] if x - start >= 2 else []; start = None
    return (int(rows[-1] - rows[0] + 1) if len(rows) else 0), runs


class _SizeStandIn:
    """A STAND-IN, not a recogniser, for the drawn scenes only. It is TOLD the number on the jersey; from the input picture
    it takes only how tall the marks are and how many separate marks it sees. Assumed behaviour (a made-up curve, not
    PARSeq's): marks under READ_FROM input pixels tall are not read at all (empty text, confidence 0.3); from there the
    confidence rises in a line from 0.5 to 0.99 at SURE_FROM pixels. It reads the whole number when it sees at least as
    many marks as the number has digits; when it sees ONE mark of a two-digit number, it reads that one digit, as sure
    as the size makes it: the mistake the gate and the vote have to stop."""
    size, eos, itos = (32, 128), 0, ["[E]"] + list(DIGITS)
    READ_FROM, SURE_FROM = 12.0, 16.0

    def __init__(self, truth: str):
        self.truth, self.seen = truth, []

    def answer(self, im: np.ndarray) -> tuple[str, float]:
        h, runs = marks_in_input(im)
        if h < self.READ_FROM or not runs:
            return "", 0.3
        conf = round(min(0.99, 0.5 + 0.49 * (h - self.READ_FROM) / (self.SURE_FROM - self.READ_FROM)), 4)
        if len(runs) >= len(self.truth):
            return self.truth, conf
        return self.truth[0 if (runs[0][0] + runs[0][1]) / 2 < im.shape[1] / 2 else -1], conf

    def __call__(self, images: list) -> np.ndarray:
        out = np.full((len(images), 4, len(self.itos)), 1e-6)
        for i, im in enumerate(images):
            assert im.shape == (32, 128, 3) and im.dtype == np.uint8
            text, conf = self.answer(im); self.seen.append((text, conf, marks_in_input(im)[0]))
            for k, ch in enumerate(text):
                out[i, k, self.itos.index(ch)] = conf
            out[i, len(text), 0] = conf
        return out


def synthetic_case(frame_wh, torso_h: int, digit_h: int, number: str, crops: str, frames=(0, 12), roster=None, p: jersey.VoteParams = jersey.VoteParams(),
                   other_box=None, stand_in_reads_from=None, **draw) -> dict:
    """One drawn tracklet through the real plan, crops, mark test, gate and vote with the stand-in recogniser: the figure of
    draw_player on every frame of `frames` (new noise per frame), track 1; other_box = a second tracked box (track 2) on
    the same frames. Returns the vote of track 1, its reads, and per crop of the first frame the size, the marks' height
    in the input and what the stand-in answered."""
    scenes = {f: draw_player(frame_wh, torso_h, digit_h, number, seed=f, **draw) for f in frames}; first = scenes[frames[0]]
    by_f = {f: [(1, sc["box"])] + ([(2, [float(v) for v in other_box])] if other_box else []) for f, sc in scenes.items()}
    poses = {f: (np.array([sc["box"]]), sc["kp"][None], sc["conf"][None]) for f, sc in scenes.items()}
    rec = _SizeStandIn(number)
    if stand_in_reads_from:
        rec.READ_FROM, rec.SURE_FROM = stand_in_reads_from   # this stand-in only: another assumed reading line
    reads, counts = read_clip(((f, scenes[f]["frame"]) for f in frames), by_f, poses, rec, every=1, crops=crops)
    mine = reads.get(1, []); per_box = 1 + (len(jersey.BAND_TOPS) if crops == "bands" else 0)
    seen = [s for i, s in enumerate(rec.seen) if (i // per_box) % (2 if other_box else 1) == 0]   # the answers on track 1's crops, in read order
    v = jersey.vote_tracklet(mine, roster, p, crops); plan, _ = plan_crops(by_f, poses, frame_wh, 1, crops); crop = plan[frames[0]][0][1]
    rects = {"torso": crop["rect"], **{b["name"]: b["rect"] for b in crop.get("bands", ())}}
    per_crop = {}
    for r, (text, conf, h_in) in zip(mine, seen):
        if r.frame == frames[0]:
            x0, y0, x1, y1 = rects[r.crop]; d0, d1 = first["digit_rows"]; whole = y0 <= d0 and d1 <= y1
            per_crop[r.crop] = {"rect": [x0, y0, x1, y1], "crop_h": r.crop_h, "crop_w": r.crop_w, "input_px_per_source_px": round(jersey.input_scale(r.crop_h, r.crop_w), 3),
                                "number_rows_whole_in_crop": bool(whole), "digit_px_in_source": digit_h, "digit_px_expected_in_input": round(digit_h * jersey.input_scale(r.crop_h, r.crop_w), 1) if whole else None,
                                "mark_height_measured_in_input_px": h_in, "source_px_per_digit_that_reach_the_input": round(min(digit_h, digit_h * jersey.input_scale(r.crop_h, r.crop_w)), 1) if whole else None,
                                "stand_in_text": text, "stand_in_conf": conf, "confident": jersey.is_confident(r, p)[0], "why_not": jersey.is_confident(r, p)[1],
                                "rows_above_the_shoulder_line": max(0, first["shoulder_y"] - y0)}
    return {"vote": v, "reads": mine, "per_crop": per_crop, "counts": counts, "scene": first}


def synthetic_report() -> dict:
    """What "torso" and "bands" deliver on drawn pictures, with the stand-in recogniser. Numbers of the geometry and the
    vote only: nothing here says what a real recogniser reads on real footage."""
    out = {"what": "Drawn player-like torso patches (blur sigma 0.6, noise sigma 2, JPEG quality 60) through the reader's own crop plan, mark test, gate and vote. "
                   "The recogniser is a STAND-IN that is told the number and answers from the height of the marks in its input (not read under 12 input pixels, "
                   "sure from 16): an assumed curve, not a measurement of PARSeq. It shows what each crop setting delivers to the input and what the vote does with it; "
                   "it does not show that any number on real footage becomes readable.",
           "settings_sha256": {c: sha_obj(settings(3, crops=c)) for c in jersey.CROP_SETTINGS}, "bands": {k: getattr(jersey, k) for k in BAND_NAMES}, "sizes": {}}
    for name, (wh, torso_h, digit_h) in SYN_SIZES.items():
        row = {"frame": list(wh), "torso_crop_height_px": torso_h, "digit_height_px": digit_h}
        for crops in jersey.CROP_SETTINGS:
            c = synthetic_case(wh, torso_h, digit_h, "23", crops, roster=frozenset({"23", "2", "3"})); best = max((v for v in c["per_crop"].values() if v["number_rows_whole_in_crop"]),
                                                                                                             key=lambda v: v["mark_height_measured_in_input_px"])
            row[crops] = {"digit_height_in_input_px_measured": {k: v["mark_height_measured_in_input_px"] for k, v in c["per_crop"].items()},
                          "digit_height_in_input_px_expected": {k: v["digit_px_expected_in_input"] for k, v in c["per_crop"].items()},
                          "number_whole_in_crop": {k: v["number_rows_whole_in_crop"] for k, v in c["per_crop"].items()},
                          "tallest_whole_digit_in_input_px": best["mark_height_measured_in_input_px"],
                          "source_px_per_digit_that_reach_the_input": max(v["source_px_per_digit_that_reach_the_input"] for v in c["per_crop"].values() if v["number_rows_whole_in_crop"]),
                          "stand_in_reads": {k: [v["stand_in_text"], v["stand_in_conf"]] for k, v in c["per_crop"].items()},
                          "crop_reads": len(c["reads"]), "looks": (c["vote"].get("looks") or {}).get("looks", len(c["reads"])),
                          "vote_two_frames_12_apart": c["vote"]["status"], "number": c["vote"]["number"]}
        out["sizes"][name] = row
    wh, torso_h, digit_h = SYN_SIZES["720p"]; zero_gap = jersey.VoteParams(min_gap_frames=0)
    one = synthetic_case(wh, torso_h, digit_h, "23", "bands", frames=(0,), roster=frozenset({"23"}), p=zero_gap)
    two = synthetic_case(wh, torso_h, digit_h, "23", "bands", frames=(0, 1), roster=frozenset({"23"}), p=zero_gap)
    out["one_frame_is_one_look"] = {"with_the_frame_gap_set_to_0": True, "one_frame": {"crop_reads": len(one["reads"]), "confident_crop_reads": sum(jersey.is_confident(r)[0] for r in one["reads"]),
                                                                                    "looks": one["vote"]["looks"]["looks"], "status": one["vote"]["status"]},
                                    "two_frames": {"crop_reads": len(two["reads"]), "looks": two["vote"]["looks"]["looks"], "status": two["vote"]["status"], "number": two["vote"]["number"]}}
    both = frozenset({"23", "2", "3"}); hidden = {}
    sc = draw_player(wh, torso_h, digit_h, "23"); cx = 400
    for label, kw in (("right_digit_under_another_tracked_box", {"cover": (cx + 1, cx + 30), "other_box": [cx + 1, sc["box"][1], cx + 41, sc["box"][3]]}),
                      ("right_digit_under_something_untracked_of_another_lightness", {"cover": (cx + 1, cx + 30), "cover_grey": 130}),
                      ("right_digit_under_something_untracked_a_little_lighter_than_the_kit", {"cover": (cx + 1, cx + 30), "cover_grey": SYN_OTHER}),
                      ("number_cut_by_the_side_of_the_crop", {"shift": 15}),
                      ("right_digit_under_something_untracked_as_dark_as_the_kit", {"cover": (cx + 1, cx + 30), "cover_grey": SYN_KIT + 20}),
                      ("left_digit_under_something_untracked_as_dark_as_the_kit", {"cover": (cx - 30, cx), "cover_grey": SYN_KIT + 20}),
                      ("right_digit_under_something_untracked_of_the_kits_own_grey", {"cover": (cx + 1, cx + 30), "cover_grey": SYN_KIT})):
        c = synthetic_case(wh, torso_h, digit_h, "23", "bands", roster=both, **kw); ones = [r for r in c["reads"] if len(jersey.parse_number(r.text) or "") == 1]
        hidden[label] = {"one_digit_reads": len(ones), "of_those_at_or_above_the_confidence_line": sum(r.conf >= jersey.VoteParams().conf_min for r in ones),
                         "of_those_confident_after_the_gate": sum(jersey.is_confident(r)[0] for r in ones),
                         "gate_reasons": dict(collections.Counter(jersey.is_confident(r)[1] for r in ones)), "status": c["vote"]["status"], "number": c["vote"]["number"]}
    gap = synthetic_case(wh, torso_h, digit_h, "23", "torso", roster=both, cover=(cx + 1, cx + 30), cover_grey=SYN_KIT + 20, stand_in_reads_from=(6.0, 8.0))
    out["a_partly_hidden_two_digit_number"] = {"note": "crop setting bands; the roster holds 23 and both single digits, so only the gate and the vote can stop a one-digit name. "
                                                       "A cover that is no tracked box and as dark as the kit is invisible to the edge test; the centring test of the bands "
                                                       "setting stops it (off_centre), because the digit that is left sits to one side of the crop", **hidden,
                                               "under_torso_the_gap_stays": {"note": "the torso setting is the first run's rule and has no centring test. With a stand-in that reads small "
                                                                                     "digits (from 6 input pixels, sure from 8), the same cover as dark as the kit is accepted as one digit",
                                                                             "status": gap["vote"]["status"], "number": gap["vote"]["number"]}}
    single = synthetic_case(wh, torso_h, digit_h, "7", "bands", roster=frozenset({"7"}))
    out["a_real_one_digit_number_square_on"] = {"status": single["vote"]["status"], "number": single["vote"]["number"]}
    return out


def selfcheck() -> None:
    """Checks that need no video, no model and no network: the pipeline from frames to the aggregate on a made-up scene."""
    by_f = {f: [(1, [100.0, 100.0, 180.0, 300.0]), (2, [400.0, 100.0, 480.0, 300.0])] for f in range(0, 60)}
    frame = np.full((480, 640, 3), 90, np.uint8); frame[150:200, 125:155] = 240; frame[150:200, 425:455] = 240   # a light block on each torso, away from the crop edges
    kp = np.zeros((17, 2)); kp[[jersey.L_SH, jersey.R_SH, jersey.L_HIP, jersey.R_HIP]] = [[115, 140], [165, 140], [120, 215], [160, 215]]
    poses = {f: (np.array([[100.0, 100, 180, 300]]), kp[None], np.ones((1, 17))) for f in by_f}   # track 1 has a pose, track 2 none
    script = [("23", 0.97), ("7", 0.99)] * 20
    rec = _Scripted(script); reads, counts = read_clip(((f, frame) for f in range(60)), by_f, poses, rec, every=3)
    tracklets = tracklet_table(by_f); roster = {"light": frozenset({"23", "7"}), "dark": frozenset({"4"})}
    votes = decide(reads, tracklets, {1: "light", 2: "light"}, roster)
    assert counts["frames_read"] == 20 and counts["crops"] == 40 and counts["crops_from_pose"] == 20 and counts["crops_from_box"] == 20, counts
    assert votes[1]["status"] == "accepted" and votes[1]["number"] == "23", votes[1]
    assert votes[2]["status"] == "no_confident_read" and votes[2]["unconfident_reasons"] == {"not_square_on": 20}, votes[2]   # one digit, no pose: never confident
    agg = public("G30", "selfcheck", 3, tracklets, votes, {1: "light", 2: "light"}, {}, counts, reads, roster, {}, "fitting")
    assert agg["all_tracklets"]["tracklets_with_an_accepted_number"]["k"] == 1 and agg["all_tracklets"]["track_frames_on_a_tracklet_with_an_accepted_number"]["share"] == 0.5
    swap = agg["kit_swap_check"]; assert (swap["confident_reads"], swap["off_roster_as_given"]["k"], swap["off_roster_if_swapped"]["k"]) == (20, 0, 20), swap
    assert agg["crops"] == "torso" and "crops" not in agg["settings"] and "crops_detail" not in agg
    # the "bands" setting on the same scene: four reads per box and frame, one look per frame, another settings hash
    rec = _Scripted(([("23", 0.97)] * 4 + [("7", 0.99)] * 4) * 20); breads, bcounts = read_clip(((f, frame) for f in range(60)), by_f, poses, rec, every=3, crops="bands")
    bvotes = decide(breads, tracklets, {1: "light", 2: "light"}, roster, crops="bands")
    assert not rec.script and bcounts["crops"] == 40 and bcounts["band_crops"] == 120 and len(breads[1]) == 80, bcounts
    assert bvotes[1]["status"] == "accepted" and bvotes[1]["number"] == "23" and bvotes[1]["looks"]["looks"] == 20 and bvotes[1]["n_confident"] == 20, bvotes[1]
    assert bvotes[2]["status"] == "no_confident_read", bvotes[2]
    one_frame = jersey.vote_looks([r for r in breads[1] if r.frame == 0], roster["light"], jersey.VoteParams(min_gap_frames=0))
    assert one_frame["status"] == "single_read" and one_frame["looks"]["crop_reads"] == 4 and one_frame["looks"]["looks"] == 1, one_frame   # four crops of one frame: one look
    for _, crop, _ in plan_crops(by_f, poses, (640, 480), 3, "bands")[0][0]:
        assert len(crop["bands"]) == 3 and all(b["rect"][1] >= crop["rect"][1] and b["rect"][3] <= crop["rect"][3] for b in crop["bands"]), crop   # no band row above the torso crop's top
    bagg = public("G30", "selfcheck", 3, tracklets, bvotes, {1: "light", 2: "light"}, {}, bcounts, breads, roster, {}, "fitting", "bands")
    assert bagg["crops"] == "bands" and bagg["settings"]["crops"] == "bands" and bagg["settings_sha256"] != agg["settings_sha256"]
    assert bagg["kit_swap_check"]["confident_reads"] == 20 and bagg["crops_detail"]["looks"]["looks"] == 40 and bagg["crop_height_px_p10_p50_p90"] == agg["crop_height_px_p10_p50_p90"]
    assert require_usable_roster({"home": frozenset({"1"}), "away": frozenset({"2"})}, "away") == {"light": "away", "dark": "home"}
    for bad_roster, kit in (({"home": frozenset({"1"}), "away": frozenset({"2"})}, ""), ({"home": frozenset({"1"}), "away": frozenset({"2"})}, "guests"),
                            ({"light": frozenset({"1"}), "dark": frozenset({"2"})}, "dark"), ({"home": frozenset({"1"})}, "home")):
        try:
            require_usable_roster(bad_roster, kit); raise AssertionError("a roster the check cannot use was not refused")
        except ValueError:
            pass
    for bad in (["x.mp4", "t.json", "--game", "G25", "--out", "o", "--parseq-dir", "p"], ["seg_G27_1.mp4", "t.json", "--game", "G30", "--out", "o", "--parseq-dir", "p"]):
        try:
            parse_args(bad); raise AssertionError("a game outside training was not refused")
        except jersey.GameRefused:
            pass
    print("jersey_read selfcheck ok")


# ---------------------------------------------------------------- the drawn reader (opt-in; nothing above uses it)
# One look = one torso crop of one box on every third frame, read as a probability of being readable and one over the 101 numbers.
# Looks covered over 25 percent, and looks that reach into the head rows of another box, are not read. Beside every look the same
# crop moved to the shorts is read (the control). The looks of a tracklet are combined by log-likelihood (jersey.fuse_looks); the
# roster file is opened only after the names are fixed. The margin is chosen on G30; any other clip needs the G30 record with
# the same version hash (weights, code, settings, margin), and its video is read once.

FITTING_GAME, TRAINED_ON = "G30", "G32"
LOOK_KINDS = ("torso", "shorts")


def _trainer():
    import importlib.util
    spec = importlib.util.spec_from_file_location("jersey_train", os.path.join(os.path.dirname(os.path.abspath(__file__)), "jersey_train.py")); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


class DrawnReader:
    """The trained classifier from its weights file. Refuses attempt 1 in every case, and any weights whose record of gates D and E does not open the
    real clips (jersey_train.second_problem; record 03, amendment for the second attempt)."""

    def __init__(self, path: str, device: str = "cpu"):
        jt = _trainer(); self.net, self.meta = jt.load_weights(path, device); self.device, self._logits, self.code = device, jt.logits, jt.code_sha()
        why = jt.second_problem(self.meta)
        if why:
            raise RuntimeError(why + ": no real crop is read with them")

    def __call__(self, images: list) -> tuple:
        """BGR uint8 inputs (jersey.drawn_input) -> (readable (n,), tens (n, 11), units (n, 10)) probabilities."""
        import torch
        z = self._logits(self.net, torch.from_numpy(np.stack(images)[..., ::-1].copy()).permute(0, 3, 1, 2), self.device)
        return jersey.split_logits(z, self.meta["temperature_readable"], self.meta["temperature_digits"])


def drawn_settings(fp: jersey.FuseParams = jersey.FuseParams()) -> dict:
    """Everything outside the weights that decides a look or a name, the margin apart."""
    names = ("HEAD_FRAC", "HEAD_KPS", "HEAD_PAD", "BOX_ROWS", "BOX_COLS", "KP_CONF", "POSE_PAD", "MIN_HALF_WIDTH", "SIDE_ON_RATIO", "MIN_CROP_H", "MIN_CROP_W", "DRAWN_INPUT", "SHORTS_ROWS", "MARGIN_GRID")
    return json.loads(json.dumps({"reader": "drawn", "crop": {k: getattr(jersey, k) for k in names}, "fuse": jersey.asdict(fp), "pose_iou": POSE_IOU, "team_margin": TEAM_MARGIN,
                                  "looks": "crops covered over the limit, or reaching into another box's head rows, are not read; the shorts control follows the same two rules"}))


def version_sha(weights_sha: str, code: str, margin: float) -> str:
    return sha_obj({"weights": weights_sha, "code": code, "settings": drawn_settings(), "margin": float(margin)})


def plan_looks(by_f: dict, poses: dict, frame_wh, fp: jersey.FuseParams = jersey.FuseParams()) -> tuple[dict, dict]:
    """{frame: [(track id, kind, rect, side_on, occluded)]} of every crop the drawn reader reads, and counts. No image is needed."""
    base, c = plan_crops(by_f, poses, frame_wh, fp.every); plan = {}; c = collections.Counter({k: c.get(k, 0) for k in ("boxes_on_sampled_frames", "crops")})
    for f, rows in base.items():
        boxes = dict(by_f[f]); out = []
        for tid, crop, occ in rows:
            others = [b for t, b in by_f[f] if t != tid]
            if occ > fp.occluded_max:
                c["not_read_covered"] += 1; continue
            if jersey.shows_another_head(crop["rect"], others):
                c["not_read_another_head_in_crop"] += 1; continue
            c["looks_torso"] += 1; out.append((tid, "torso", crop["rect"], crop["side_on"], occ)); s = jersey.shorts_rect(crop["rect"], boxes[tid], frame_wh)
            if s is None or (o := jersey.occluded_share(s, others)) > fp.occluded_max or jersey.shows_another_head(s, others):
                c["shorts_not_read"] += 1; continue
            c["looks_shorts"] += 1; out.append((tid, "shorts", s, crop["side_on"], o))
        if out:
            plan[f] = out
    return plan, dict(c)


def read_looks(frames, by_f: dict, poses: dict, reader, fp: jersey.FuseParams = jersey.FuseParams(), batch: int = 512) -> tuple[dict, dict]:
    """Every planned look as flat arrays (one entry per look) and counts."""
    cols = collections.defaultdict(list); pend, plan, wh, n = [], None, None, 0; counts = {}

    def flush():
        if pend:
            r, t, u = reader(pend); cols["r"].append(r); cols["tens"].append(t); cols["units"].append(u); pend.clear()

    for f, im in frames:
        if f % fp.every or f not in by_f:
            continue
        if wh is None:
            wh = (im.shape[1], im.shape[0]); plan, counts = plan_looks(by_f, poses, wh, fp)
        if (im.shape[1], im.shape[0]) != wh:
            raise RuntimeError("the frame size changes inside the segment")
        n += 1
        for tid, kind, (x0, y0, x1, y1), side, occ in plan.get(f, []):
            px = im[y0:y1, x0:x1]; ink = jersey.ink_span(px); pend.append(jersey.drawn_input(px))
            for k, v in (("track", tid), ("frame", f), ("kind", LOOK_KINDS.index(kind)), ("side_on", -1 if side is None else int(side)), ("occluded", occ), ("crop_h", y1 - y0), ("crop_w", x1 - x0),
                         ("edge", -1 if not ink["ink"] else int(ink["touch_left"] or ink["touch_right"]))):
                cols[k].append(v)
        if len(pend) >= batch:
            flush()
    flush()
    if not n or not cols["r"]:
        raise RuntimeError("no look was read from the segment")
    out = {k: np.concatenate(v).astype(np.float32) if k in ("r", "tens", "units") else np.array(v, np.float32 if k == "occluded" else np.int32) for k, v in cols.items()}
    return out, {**counts, "frames_read": n}


def fuse_all(looks: dict, tracklets: dict, margin: float, fp: jersey.FuseParams = jersey.FuseParams()) -> tuple[dict, dict, dict]:
    """(torso results, shorts results, halves) per tracklet id. No roster comes near this function."""
    p = jersey.number_probs(looks["tens"], looks["units"]); side = [None if s < 0 else bool(s) for s in looks["side_on"]]; idx = {k: collections.defaultdict(list) for k in (0, 1)}
    for i, (t, k) in enumerate(zip(looks["track"].tolist(), looks["kind"].tolist())):
        idx[k][t].append(i)
    args = lambda i: (looks["frame"][i], looks["r"][i], p[i], [side[j] for j in i], margin, fp)
    one = lambda k: {t: jersey.fuse_looks(*args(idx[k][t])) for t in tracklets}
    return one(0), one(1), {t: jersey.fuse_halves(*args(idx[0][t])) for t in tracklets}


def places_of(by_f: dict) -> dict:
    out = collections.defaultdict(dict)
    for f, rows in by_f.items():
        for t, b in rows:
            out[t][f] = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, b[2] - b[0])
    return dict(out)


def old_vote(looks: dict, tracklets: dict, team_of: dict, roster: dict) -> dict:
    """The new classifier under the general reader's two-look vote (jersey.vote, "torso" rule): separates what training did from what fusion did. Status counts only."""
    p = jersey.number_probs(looks["tens"], looks["units"]); r = np.minimum(looks["r"], jersey.FuseParams.r_cap); reads = collections.defaultdict(list)
    for i in np.flatnonzero(looks["kind"] == 0):
        s, e = int(looks["side_on"][i]), int(looks["edge"][i])
        reads[int(looks["track"][i])].append(jersey.Read(int(looks["frame"][i]), jersey.LEGAL_NUMBERS[int(p[i].argmax())], float(r[i] * p[i].max()), int(looks["crop_h"][i]), int(looks["crop_w"][i]),
                                                         None if s < 0 else bool(s), None if e < 0 else bool(e), float(looks["occluded"][i])))
    v = decide(reads, tracklets, team_of, roster); n = {t: x["n_frames"] for t, x in tracklets.items()}
    a = jersey.aggregate(v, n, {t: (x["first"], x["last"]) for t, x in tracklets.items()}, team_of)
    return {k: a[k] for k in ("status_counts", "tracklets_with_an_accepted_number", "track_frames_on_a_tracklet_with_an_accepted_number", "distinct_team_and_number_pairs_accepted", "pairs_of_one_team_with_the_same_accepted_number_at_once")}


def drawn_judge(game: str, looks: dict, tracklets: dict, by_f: dict, roster_of, fit: dict | None, reader_info: dict) -> tuple[dict, dict]:
    """(public result, private names). Names first, for every margin that may be used; then roster_of() is called, which opens
    the roster and the kit groups: (roster, {id: roster team}, note, ids in a confident "other" group). fit: the fitting clip's record, for any other clip."""
    fused = {m: fuse_all(looks, tracklets, m) for m in ((fit["margin"],) if fit else jersey.MARGIN_GRID)}
    roster, team_of, note, other = roster_of(); n = {t: v["n_frames"] for t, v in tracklets.items()}; pl = places_of(by_f)
    counts = {m: jersey.drawn_counts(a, s, h, n, pl, roster, team_of) for m, (a, s, h) in fused.items()}
    if fit:
        m = fit["margin"]; res = {"role_of_this_clip": "confirmation", "margin": m, "counts": counts[m], **jersey.drawn_verdict(counts[m])}
    else:
        ok = {k: jersey.fitting_margin_ok(c) for k, c in counts.items()}; good = [k for k in jersey.MARGIN_GRID if all(ok[k].values())]; m = good[0] if good else None
        res = {"role_of_this_clip": "fitting", "by_margin": {str(k): {"counts": counts[k], "conditions": ok[k], "seven_rules_for_information": jersey.drawn_verdict(counts[k])["rules"]} for k in counts},
               "fit_record": {"game": game, "passed": bool(good), "margin": m, **reader_info, "version_sha256": version_sha(reader_info["weights_sha256"], reader_info["code_sha256"], m) if good else None},
               "verdict": "margin chosen" if good else "negative: no margin qualifies; the confirmation clip stays unread"}
    use = m if m is not None else jersey.MARGIN_GRID[-1]; F = fused[use][0]; named = {t for t in F if F[t]["name"]}; why = collections.Counter(v["why"] or "named" for v in F.values())
    q = lambda v: [round(float(x), 3) for x in np.percentile(v, [10, 50, 90])] if len(v) else None; torso = looks["kind"] == 0; lens = ((1, 30), (30, 100), (100, 300), (300, 10 ** 9))
    A, B = (frozenset(v) for v in roster.values())
    res["beside_the_result"] = {"at_margin": use, "tracklets_by_first_reason": dict(sorted(why.items())), "thinned_looks_per_tracklet_p10_p50_p90": q([v["looks"] for v in F.values()]),
        "named_on_confident_other_tracklets": {"named": len(named & other), "tracklets": len(other)}, "names_worn_by_both_teams": sum(F[t]["name"] in A & B for t in named), "one_digit_names": sum(len(F[t]["name"]) == 1 for t in named),
        "named_by_tracklet_length_in_frames": {f"{a}_to_{b - 1}" if b < 10 ** 9 else f"{a}_or_more": {"named": sum(a <= n[t] < b for t in named), "tracklets": sum(a <= v < b for v in n.values())} for a, b in lens},
        "readable_probability_p10_p50_p90": {k: q(looks["r"][looks["kind"] == i]) for i, k in enumerate(LOOK_KINDS)}, "crop_height_px_p10_p50_p90": q(looks["crop_h"][torso]),
        "the_same_classifier_under_the_old_two_look_vote": old_vote(looks, tracklets, team_of, roster), "names_after_removing_those_off_both_rosters": sum(F[t]["name"] in A | B for t in named)}
    res["teams_and_roster"] = note
    return res, {str(t): {**{k: v for k, v in F[t].items() if k != "kept"}, "team": team_of.get(t), **tracklets[t]} for t in F}


def drawn_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="jersey_read.py --reader drawn: names from the classifier trained on drawn numbers")
    ap.add_argument("--reader", choices=("drawn",), required=True); ap.add_argument("segment", nargs="?", default=""); ap.add_argument("tracks", nargs="?", default="")
    ap.add_argument("--game", required=True); ap.add_argument("--weights", required=True); ap.add_argument("--out", required=True, help="PRIVATE folder for looks and names"); ap.add_argument("--looks", default="", help="a NAME_looks.npz of an earlier run: names again, no video")
    ap.add_argument("--kp", default=""); ap.add_argument("--teams", required=True); ap.add_argument("--team-features", required=True); ap.add_argument("--roster", required=True); ap.add_argument("--kit-light", default="")
    ap.add_argument("--fit-record", default="", help="the G30 aggregate; required for every other game"); ap.add_argument("--agg", default=""); ap.add_argument("--device", default="cuda"); ap.add_argument("--tag", default="")
    ap.add_argument("--once", default="", help="a marker file; required to read the video of a confirmation clip, and the read is refused when it exists")
    a = ap.parse_args(argv); jersey.require_training_game(a.game)
    paths = [a.segment, a.tracks, a.looks, a.kp, a.teams, a.team_features, a.roster, a.agg, a.out, a.once]; jersey.refuse_other_games(*paths, a.weights, a.fit_record); named = jersey.game_codes(*paths)
    if named - {a.game}:
        ap.error(f"the paths name {sorted(named - {a.game})} but --game is {a.game}")
    if a.game == TRAINED_ON:
        raise jersey.GameRefused(f"{TRAINED_ON} gave the cloth patches of the training: it can neither fit nor confirm this reader")
    if not a.tracks and not a.looks or bool(a.looks) == bool(a.segment and a.tracks):
        ap.error("give either SEGMENT TRACKS or --looks FILE")
    if a.game != FITTING_GAME and not a.fit_record:
        ap.error(f"{a.game} is a confirmation clip: it needs --fit-record, the {FITTING_GAME} aggregate with a passed fit record")
    if a.game == FITTING_GAME and a.fit_record:
        ap.error(f"{FITTING_GAME} is the fitting clip; its margin is chosen, not given")
    if a.game != FITTING_GAME and a.segment and not a.once:
        ap.error("the video of a confirmation clip is read once: give --once, the marker file")
    return a


def drawn_main(argv=None) -> dict:
    a = drawn_args(argv); fit = None
    reader = DrawnReader(a.weights, a.device); info = {"weights_sha256": reader.meta["weights_sha256"], "code_sha256": reader.code, "settings_sha256": sha_obj(drawn_settings())}
    if a.fit_record:
        fit = json.load(open(a.fit_record)).get("fit_record") or {}
        if fit.get("game") != FITTING_GAME or not fit.get("passed") or fit.get("margin") not in jersey.MARGIN_GRID:
            raise RuntimeError(f"the {FITTING_GAME} record has no passed margin: {a.game} stays unread")
        if fit.get("version_sha256") != version_sha(info["weights_sha256"], info["code_sha256"], fit["margin"]):
            raise RuntimeError(f"the {FITTING_GAME} record was made with other weights, code or settings: {a.game} stays unread")
    if a.looks:
        with np.load(a.looks, allow_pickle=False) as z:
            m = json.loads(str(z["meta"])); looks = {k: z[k] for k in z.files if k != "meta"}
        if m["game"] != a.game:
            raise jersey.GameRefused(f"the looks file is of game {m['game']!r}, not {a.game}")
        if m["reader"] != info:
            raise RuntimeError("the looks were made with other weights, code or settings; they are not judged with these")
        if m.get("read_for_version") != (fit["version_sha256"] if fit else None):   # the margin of a confirmation clip was fixed when its video was read
            raise RuntimeError(f"the looks of {a.game} were read under another {FITTING_GAME} record (another margin); they are not judged with this one")
        counts, tag, tracks = m["counts"], a.tag or m["tag"], {int(f): [(int(t), b) for t, b in rows] for f, rows in m["tracks"].items()}
    else:
        from msu_alpha.vision import video
        tag = a.tag or os.path.splitext(os.path.basename(a.tracks))[0]; path = os.path.join(a.out, f"{tag}_looks.npz")
        for p in (a.once, path) if a.once else ():       # the looks alone are proof of a read too: a session may end between the two files
            if os.path.exists(p):
                raise RuntimeError(f"{a.game} was already read with this reader ({os.path.basename(p)} exists): there is no second run")
        tracks = load_tracks(a.tracks); looks, counts = read_looks(video.frames(a.segment), tracks, load_poses(a.kp) if a.kp else {}, reader)
        os.makedirs(a.out, exist_ok=True)
        np.savez_compressed(path + ".part.npz", meta=np.array(json.dumps({"game": a.game, "tag": tag, "reader": info, "read_for_version": fit["version_sha256"] if fit else None, "counts": counts, "tracks": tracks})), **looks); os.replace(path + ".part.npz", path)
        if a.once:                                       # before any name or count exists; from here on only the saved looks can be judged again
            with open(a.once, "x") as fh:
                json.dump({"game": a.game, **info, "version_sha256": fit["version_sha256"]}, fh)

    def roster_of():
        roster = jersey.load_roster(a.roster, a.game); require_usable_roster(roster, a.kit_light); team_of, note = resolve_teams(a.teams, a.team_features, roster, a.kit_light)
        raw = json.load(open(a.teams)); return roster, team_of, note, {int(t) for t, v in raw.items() if isinstance(v, dict) and v.get("team") == "other" and float(v.get("margin") or 0) >= TEAM_MARGIN}

    res, names = drawn_judge(a.game, looks, tracklet_table(tracks), tracks, roster_of, fit, info)
    agg = {"what": "Jersey numbers read by the classifier trained on drawn numbers, combined per tracklet (decision record 03, amendment of 2026-12-26). Counts, shares and bounds only.", "game": a.game, "split": "training",
           "tier": "computable", "tracks": tag, "reader": "drawn", "settings": drawn_settings(), **info, "gate_d": reader.meta["gate_d"], "second_attempt": reader.meta.get("second_attempt"), "crops_and_frames": counts, **res,
           "caveats": ["no identity labels exist: a pass means computable, not validated, and never a lock", "a misread that repeats and lands on a roster passes every rule here",
                       "tracklets of one player count as independent in the bounds", "which roster team wears the lighter kit is an input, not something read from the video",
                       "the drawn calibration is not known to hold on real crops; the working threshold is the margin", *(["G30 reads were seen while this reader was designed: these are fitting numbers"] if not fit else [])]}
    os.makedirs(a.out, exist_ok=True); json.dump(names, open(os.path.join(a.out, f"{tag}_names.json"), "w"))
    if a.agg:
        json.dump(agg, open(a.agg, "w"), indent=1)
    print(json.dumps(agg, indent=1)); return agg


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("segment", nargs="?", default=""); ap.add_argument("tracks", nargs="?", default="")
    ap.add_argument("--game", required=True, help="the development training game of the segment (G30-G36, G38)"); ap.add_argument("--out", required=True, help="PRIVATE folder for reads and votes")
    ap.add_argument("--reads", default="", help="a reads_NAME.json of an earlier run: vote and aggregate again, no video and no model")
    ap.add_argument("--kp", default=""); ap.add_argument("--teams", default=""); ap.add_argument("--team-features", default="")
    ap.add_argument("--roster", default="", help="{team: [numbers]} of this game, supplied by the stream owner"); ap.add_argument("--kit-light", default="")
    ap.add_argument("--parseq-dir", default="", help="local clone of https://github.com/baudm/parseq at the pinned commit")
    ap.add_argument("--agg", default=""); ap.add_argument("--every", type=int, default=3); ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--crops", default="", choices=("",) + jersey.CROP_SETTINGS, help="torso (default; the first run's setting): the whole-torso crop only. bands: also the number "
                    "bands, each enlarged to the recogniser's input; all crops of a frame are one look. With --reads: the setting of the saved reads is used and must not be contradicted")
    ap.add_argument("--reader", default="parseq", choices=("parseq",), help="parseq (default). The other reader, --reader drawn, has a command line of its own: --reader drawn --help")
    ap.add_argument("--device", default="cuda"); ap.add_argument("--tag", default=""); ap.add_argument("--role", default="", help="fitting | confirmation; default: fitting for G30, confirmation otherwise")
    a = ap.parse_args(argv)
    jersey.require_training_game(a.game)
    paths = [a.segment, a.tracks, a.reads, a.kp, a.teams, a.team_features, a.roster, a.agg, a.out]
    jersey.refuse_other_games(*paths)
    named = jersey.game_codes(*paths)
    if named - {a.game}:
        ap.error(f"the paths name {sorted(named - {a.game})} but --game is {a.game}")
    if bool(a.reads) == bool(a.segment):
        ap.error("give either SEGMENT TRACKS or --reads FILE")
    if a.segment and not (a.tracks and a.parseq_dir):
        ap.error("a video run needs the tracks file and --parseq-dir")
    if a.every < 1:
        ap.error("--every must be at least 1")
    if a.kit_light and not a.roster:
        ap.error("--kit-light says which roster team wears the lighter kit; it needs --roster")
    a.role = a.role or ("fitting" if a.game == "G30" else "confirmation")
    return a


def main() -> None:
    a = parse_args()
    roster = jersey.load_roster(a.roster, a.game) if a.roster else None
    if roster is not None:
        require_usable_roster(roster, a.kit_light)   # an unusable roster stops here, before the video and the model
    team_of, team_note = resolve_teams(a.teams, a.team_features, roster, a.kit_light)
    if a.reads:
        saved = json.load(open(a.reads))
        if saved.get("game") != a.game:
            raise jersey.GameRefused(f"the reads file is of game {saved.get('game')!r}, not {a.game}")
        tracklets = {int(t): {k: v[k] for k in ("n_frames", "first", "last")} for t, v in saved["tracklets"].items()}
        reads = {int(t): [jersey.read_from_json(r) for r in v["reads"]] for t, v in saved["tracklets"].items() if v["reads"]}
        tag, every, counts, recogniser = a.tag or saved["tag"], int(saved["every"]), saved["counts"], saved["recogniser"]
        crops = check_crops(saved.get("crops", "torso"))                # reads saved before the setting existed are torso reads
        if a.crops and a.crops != crops:
            raise RuntimeError(f"the reads were made with --crops {crops}, not {a.crops}; read the clip again to change the crops")
        now = settings(every, crops=crops)
        if saved["settings"]["crop"] != now["crop"] or saved["settings"].get("bands") != now.get("bands"):
            raise RuntimeError("the reads were made with other crop settings than this code has; read the clip again instead of voting on them")
    else:
        from msu_alpha.vision import video
        by_f = load_tracks(a.tracks); poses = load_poses(a.kp) if a.kp else {}
        rec = Parseq(a.parseq_dir, a.device)
        crops = a.crops or "torso"
        reads, counts = read_clip(video.frames(a.segment), by_f, poses, rec, a.every, a.batch, crops)
        tracklets = tracklet_table(by_f); tag, every, recogniser = a.tag or os.path.splitext(os.path.basename(a.tracks))[0], a.every, rec.info
        if not counts.get("frames_read"):
            raise RuntimeError("no frame of the segment was read")
    agg = write_out(a.out, a.agg, a.game, tag, every, tracklets, reads, counts, team_of, team_note, roster, recogniser, a.role, crops)
    print(json.dumps(agg, indent=1))


if __name__ == "__main__":
    if sys.argv[1:] == ["--selfcheck"]:
        selfcheck()
    elif sys.argv[1:] == ["--synthetic"]:
        print(json.dumps(synthetic_report(), indent=1))
    elif "drawn" in sys.argv[1:] and "--reader" in sys.argv[1:] or "--reader=drawn" in sys.argv[1:]:
        drawn_main()
    else:
        main()
