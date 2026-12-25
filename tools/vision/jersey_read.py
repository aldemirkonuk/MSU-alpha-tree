#!/usr/bin/env python3
"""Jersey-number reader on cached tracks plus video frames (decision record 03; no detector, no face or person re-identification model).
  PYTHONPATH=src python tools/vision/jersey_read.py SEGMENT.mp4 TRACKS_ROWS.json --game G30 --parseq-dir PARSEQ_CLONE --out PRIVATE_DIR
        [--kp KP.npz] [--teams teams_v2.json --team-features team_features.json] [--roster ROSTER.json [--kit-light TEAM]]
        [--agg AGG.json] [--every 3] [--device cuda] [--tag NAME]
  PYTHONPATH=src python tools/vision/jersey_read.py --reads PRIVATE_DIR/reads_NAME.json --game G30 --out PRIVATE_DIR [--teams ... --roster ...] [--agg ...]
  python tools/vision/jersey_read.py --selfcheck

First form (Colab T4): every --every-th frame, every tracked box of that frame gets a torso crop (msu_alpha.vision.jersey:
shoulders to hips from the cached keypoints, else box fractions; never above 18 percent of the box height nor above the lowest
confident head keypoint, so the head is kept out wherever a pose says where it is), the crop is padded to 4:1
with its own border colour, scaled to the recogniser's input and read by PARSeq (Bautista and Atienza, ECCV 2022; code Apache-2.0,
https://github.com/baudm/parseq, loaded from a local clone at a pinned commit; a general scene-text recogniser, NOT trained on
jerseys). Each read is kept with its confidence and the three things the vote needs: is the body square-on, do the marks touch a
side edge of the crop, how much of the crop another box covers. Second form (any machine, CPU): the vote and the aggregates
again from a saved reads file, for example when a roster arrives later; no video and no model.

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


def settings(every: int, p: jersey.VoteParams = jersey.VoteParams()) -> dict:
    """Everything that decides a read or a vote, for the aggregate file and its hash. All of it is fixed in code before any clip is read."""
    names = ("HEAD_FRAC", "HEAD_KPS", "HEAD_PAD", "BOX_ROWS", "BOX_COLS", "KP_CONF", "POSE_PAD", "MIN_HALF_WIDTH", "SIDE_ON_RATIO", "MIN_CROP_H", "MIN_CROP_W",
             "INK_CONTRAST", "INK_SHARE", "INK_COL", "EDGE_FRAC")
    return json.loads(json.dumps({"crop": {k: getattr(jersey, k) for k in names}, "vote": jersey.asdict(p), "every": every,
                                  "team_margin": TEAM_MARGIN, "pose_iou": POSE_IOU, "aspect": ASPECT}))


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


def plan_crops(by_f: dict, poses: dict, frame_wh, every: int) -> tuple[dict, dict]:
    """The geometry of every crop that would be read, without any image: {frame: [(track id, crop dict, occluded share), ...]}
    for the frames with index % every == 0, and counts. Also what a run without video can report about crop sizes."""
    plan, c = {}, collections.Counter()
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
            out.append((tid, crop, occ))
        if out:
            plan[f] = out
    return plan, dict(c)


def prepare(crop_img: np.ndarray, size_hw) -> np.ndarray:
    """One crop (BGR uint8) as the recogniser input: padded to 4:1 with its border colour, scaled to size_hw, still BGR uint8."""
    import cv2
    return cv2.resize(jersey.letterbox(crop_img, size_hw[1] / size_hw[0]), (size_hw[1], size_hw[0]), interpolation=cv2.INTER_CUBIC)


def read_clip(frames, by_f: dict, poses: dict, recogniser, every: int = 3, batch: int = 256) -> tuple[dict, dict]:
    """Read every planned crop. frames: iterable of (frame index, BGR image); recogniser: an object with .size (H, W), .itos,
    .eos and __call__(list of BGR uint8 images of that size) -> probabilities (n, T, C).
    Returns ({track id: [jersey.Read, ...]}, counts)."""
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
            wh = (im.shape[1], im.shape[0]); plan, geo = plan_crops(by_f, poses, wh, every); counts.update(geo)
        if (im.shape[1], im.shape[0]) != wh:
            raise RuntimeError("the frame size changes inside the segment")
        counts["frames_read"] += 1
        for tid, crop, occ in plan.get(f, []):
            x0, y0, x1, y1 = crop["rect"]; px = im[y0:y1, x0:x1]; ink = jersey.ink_span(px)
            counts["crops_with_marks"] += ink["ink"]; counts["crops_marks_touch_an_edge"] += ink["ink"] and (ink["touch_left"] or ink["touch_right"])
            meta = {"frame": int(f), "crop_h": y1 - y0, "crop_w": x1 - x0, "side_on": crop["side_on"],
                    "edge": (ink["touch_left"] or ink["touch_right"]) if ink["ink"] else None, "occluded": round(occ, 4), "source": crop["source"]}
            pending.append((tid, meta, prepare(px, recogniser.size)))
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


def kit_swap_check(reads: dict, team_of: dict, roster: dict | None, p: jersey.VoteParams = jersey.VoteParams()) -> dict | None:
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
        nums = [jersey.parse_number(r.text) for r in L if jersey.is_confident(r, p)[0]]
        tracklets += bool(nums); n += len(nums)
        off += sum(m not in roster[team_of[t]] for m in nums); off_swapped += sum(m not in roster[other[team_of[t]]] for m in nums)
    share = lambda k: round(k / n, 4) if n else None
    return {"tracklets_with_a_team_and_a_confident_read": tracklets, "confident_reads": n, "numbers_on_both_rosters": len(roster[a] & roster[b]),
            "off_roster_as_given": {"k": off, "share": share(off), "interval_95_wilson_reads_as_independent": jersey.wilson(off, n)},
            "off_roster_if_swapped": {"k": off_swapped, "share": share(off_swapped), "interval_95_wilson_reads_as_independent": jersey.wilson(off_swapped, n)},
            "reading": "no confident read on a tracklet with a team" if not n else "fewer off the roster as given" if off < off_swapped
                       else "fewer off the roster if swapped: look at the clip" if off > off_swapped else "the same either way: says nothing"}


def decide(reads: dict, tracklets: dict, team_of: dict, roster: dict | None, p: jersey.VoteParams = jersey.VoteParams()) -> dict:
    """{track id: vote} for every tracklet (also those without any read). tracklets = {id: {"n_frames", "first", "last"}}."""
    return {t: jersey.vote(reads.get(t, []), roster[team_of[t]] if roster is not None and t in team_of else None, p) for t in tracklets}


def public(game: str, tag: str, every: int, tracklets: dict, votes: dict, team_of: dict, team_note: dict, counts: dict, reads: dict, roster, recogniser: dict, role: str) -> dict:
    """The aggregate file: no row per tracklet, no number tied to a tracklet."""
    n_frames = {t: v["n_frames"] for t, v in tracklets.items()}; spans = {t: (v["first"], v["last"]) for t, v in tracklets.items()}
    loose = decide(reads, tracklets, team_of, roster, jersey.VoteParams(off_roster_vetoes=False))
    conf = [r.conf for L in reads.values() for r in L]; heights = [r.crop_h for L in reads.values() for r in L]
    one = [(r, jersey.is_confident(r)) for L in reads.values() for r in L if (jersey.parse_number(r.text) or "xx").__len__() == 1 and r.conf >= jersey.VoteParams().conf_min]
    q = lambda v: [round(float(x), 3) for x in np.percentile(v, [10, 50, 90])] if len(v) else None
    return {"what": "Jersey-number reads on tracked boxes of one training segment, voted per tracklet (decision record 03). Counts, shares and intervals only.",
            "game": game, "split": "training", "role_of_this_clip": role, "tier": "computable", "tracks": tag, "settings": settings(every), "settings_sha256": sha_obj(settings(every)),
            "recogniser": recogniser, "teams_and_roster": team_note, "crops_and_frames": counts,
            "read_confidence_p10_p50_p90": q(conf), "crop_height_px_p10_p50_p90": q(heights),
            "one_digit_reads_at_or_above_the_confidence_line": {"n": len(one), "kept_confident": sum(ok for _, (ok, _) in one),
                                                                "demoted_by": dict(collections.Counter(w for _, (ok, w) in one if not ok))},
            "all_tracklets": jersey.aggregate(votes, n_frames, spans, team_of),
            "tracklets_of_30_frames_or_more": jersey.aggregate(votes, n_frames, spans, team_of, min_frames=30),
            "kit_swap_check": kit_swap_check(reads, team_of, roster),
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
                        "pose has only the first line"]}


def write_out(out_dir: str, agg_path: str, game: str, tag: str, every: int, tracklets: dict, reads: dict, counts: dict, team_of: dict, team_note: dict, roster, recogniser: dict, role: str) -> dict:
    votes = decide(reads, tracklets, team_of, roster)
    os.makedirs(out_dir, exist_ok=True)
    json.dump({"game": game, "tag": tag, "every": every, "settings": settings(every), "recogniser": recogniser, "counts": counts,
               "tracklets": {str(t): {**tracklets[t], "reads": [jersey.read_to_json(r) for r in reads.get(t, [])]} for t in tracklets}},
              open(os.path.join(out_dir, f"reads_{tag}.json"), "w"))
    json.dump({str(t): {**v, "team": team_of.get(t), **tracklets[t]} for t, v in votes.items()}, open(os.path.join(out_dir, f"votes_{tag}.json"), "w"))
    agg = public(game, tag, every, tracklets, votes, team_of, team_note, counts, reads, roster, recogniser, role)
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


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("segment", nargs="?", default=""); ap.add_argument("tracks", nargs="?", default="")
    ap.add_argument("--game", required=True, help="the development training game of the segment (G30-G36, G38)"); ap.add_argument("--out", required=True, help="PRIVATE folder for reads and votes")
    ap.add_argument("--reads", default="", help="a reads_NAME.json of an earlier run: vote and aggregate again, no video and no model")
    ap.add_argument("--kp", default=""); ap.add_argument("--teams", default=""); ap.add_argument("--team-features", default="")
    ap.add_argument("--roster", default="", help="{team: [numbers]} of this game, supplied by the stream owner"); ap.add_argument("--kit-light", default="")
    ap.add_argument("--parseq-dir", default="", help="local clone of https://github.com/baudm/parseq at the pinned commit")
    ap.add_argument("--agg", default=""); ap.add_argument("--every", type=int, default=3); ap.add_argument("--batch", type=int, default=256)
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
        if saved["settings"]["crop"] != settings(every)["crop"]:
            raise RuntimeError("the reads were made with other crop settings than this code has; read the clip again instead of voting on them")
    else:
        from msu_alpha.vision import video
        by_f = load_tracks(a.tracks); poses = load_poses(a.kp) if a.kp else {}
        rec = Parseq(a.parseq_dir, a.device)
        reads, counts = read_clip(video.frames(a.segment), by_f, poses, rec, a.every, a.batch)
        tracklets = tracklet_table(by_f); tag, every, recogniser = a.tag or os.path.splitext(os.path.basename(a.tracks))[0], a.every, rec.info
        if not counts.get("frames_read"):
            raise RuntimeError("no frame of the segment was read")
    agg = write_out(a.out, a.agg, a.game, tag, every, tracklets, reads, counts, team_of, team_note, roster, recogniser, a.role)
    print(json.dumps(agg, indent=1))


if __name__ == "__main__":
    selfcheck() if sys.argv[1:] == ["--selfcheck"] else main()
