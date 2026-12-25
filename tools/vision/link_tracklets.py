#!/usr/bin/env python3
"""Pass 2 of decision record 03: link tracklets offline inside each shot under hard rules. Needs no video.

  PYTHONPATH=src python tools/vision/link_tracklets.py --tracks RUN/tracks_rows.json --out PRIVATE_DIR [--teams teams.json] [--reg REG_DIR]
      [--no-split] [--cut-iou 0.3] [--resume-iou 0.25] [--max-gap 15] [--max-speed 10] [--slack 1.0] [--agg results/vision/x.json --clip "training clip G30, 120 s"]
  PYTHONPATH=src python tools/vision/link_tracklets.py --dets RUN/dets.npz --out PRIVATE_DIR [--ignore-floor] ...
Input is either existing tracks (m0_track.py's tracks_rows.json; teams from team_assign.py's teams.json) or the raw
detection cache (m0_track.py --save-dets): then pass 1 is run here, the frozen tracker with revival off, and teams come
from the cached torso Lab colour. Registration is a folder written by m0_register.py.

Pass 1 proxy (unless --no-split): every track is cut where its box starts or stops overlapping another box
(IoU >= --cut-iou) and where it resumes after missing frames on a box that the tracker's own IoU threshold would not
join to its last box carried by the camera motion (IoU < --resume-iou): online revival and long coasting joins.
Pass 2, per shot (a shot ends at a camera cut). A link A -> B must pass every hard rule:
  time   B starts after A ends, at most --max-gap frames later (kinematic links only; half a second by default,
         because the cut test below relinks wrongly more and more often as the gap grows);
  team   not two different teams, when both are confident (present in the teams file / clear of the colour margin);
  speed  at most --max-speed m/s in court metres between A's last and B's first foot point when both frames are
         registered, with --slack metres allowed for ground-point noise;
  reach  when an end is not registered the same bound is applied to the camera-compensated distance of the box
         centres, scaled by body height (box height taken as 1.9 m). The record has no rule there; this one is loose;
  cap    at most 5 players per team at once: no link across a gap in which 5 others of that team are seen together.
         The rule is only used for a team in a shot when its own premise holds there: more than 5 of the team are
         seen at once in at most 1 percent of the frames (the record: veto only when confident).
Links that pass are taken cheapest first (body-scaled metres between the box centres plus 2 m per second of gap);
each tracklet gets at most one successor and one predecessor. The 5-per-team rule also forces links over any gap:
when 4 other chains of a team are each seen together with A, with B and with each other, A and B are the fifth player.
Outputs (private): links.json and linked_rows.json (rows [frame, chain, box, score, tracklet], the input of id_score.py).
--agg writes the truth-free baseline, aggregates only, and is refused for inputs of a game outside training; it includes the cut test (long tracklets are cut on purpose
and the linker has to find the other half). Nothing here is validated against identity labels; none exist yet.
"""
import argparse, collections, dataclasses, functools, json, os, re
import numpy as np
from msu_alpha.vision.court import apply_h
from msu_alpha.vision.track import Tracker, iou_matrix, load_dets

REGISTERED = ("init", "flow", "search")  # ways of m0_register.py that are a registration; "coast" and "none" are not
CAPPED = ("team_a", "team_b")  # groups that are a team of five; "other" (referees and the rest) has no cap
TRAIN_GAMES = frozenset({"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"})


def refuse_other_games(*paths) -> None:
    """The baseline (--agg) carries the cut test, which settings are chosen with: it is only made on development
    training games. Any game code in a path (G25, g25) outside G30-G36 and G38 is refused (holdout and gold)."""
    named = {g.upper() for p in paths for g in re.findall(r"G\d\d|(?<![A-Za-z])g\d\d", str(p))}
    if named - TRAIN_GAMES:
        raise PermissionError(f"refused: {sorted(named - TRAIN_GAMES)} in the input paths is not a development training game")


@dataclasses.dataclass(frozen=True)
class Rules:
    fps: float = 30.0
    max_gap: int = 15  # frames; the largest of 10/15/20/30/60 that kept wrong relinks at or under 3 percent in cut_test on training clip G30
    max_speed: float = 10.0
    slack_m: float = 1.0
    body_m: float = 1.9
    cap: int = 5
    cap_tol: float = 0.01  # the cap rule is used for a team in a shot only if more than `cap` are seen in at most this share of frames
    resume_iou: float = 0.25  # the tracker's own association threshold (Tracker.iou_hi)
    cut_iou: float = 0.3  # a tracklet is cut where its box starts or stops overlapping another box by this much
    use: frozenset = frozenset({"team", "speed", "reach", "cap", "forced"})


@dataclasses.dataclass
class Tracklet:
    tid: int
    src: int  # id of the track it was cut from
    frames: np.ndarray
    boxes: np.ndarray
    scores: np.ndarray
    shot: int
    overlapped: bool = False
    team: str | None = None  # only when confident
    court: np.ndarray | None = None  # court metres of the foot point per frame, NaN where the frame is not registered

    @functools.cached_property
    def heights(self) -> tuple[float, float]:
        """Median box height over the first and over the last five boxes (one box can be cut short by an occlusion)."""
        h = self.boxes[:, 3] - self.boxes[:, 1]; return float(np.median(h[:5])), float(np.median(h[-5:]))


def read_tracks(path) -> tuple[dict, list]:
    """tracks_rows.json -> ({track id: (frames, boxes, scores)} sorted by frame, [(frame, 2x3 affine or None)])."""
    d = json.load(open(path)); by = collections.defaultdict(list)
    for f, tid, box, sc in d["tracks"]:
        by[int(tid)].append((int(f), box, sc))
    rows = {}
    for tid, v in by.items():
        v.sort(key=lambda r: r[0]); rows[tid] = (np.array([r[0] for r in v]), np.array([r[1] for r in v], float), np.array([r[2] for r in v], float))
    return rows, [(int(f), None if A is None else np.array(A, float).reshape(2, 3)) for f, A in d["cams"]]


def pass1(cache: dict, use_floor: bool = True) -> tuple[dict, list, dict]:
    """Pass 1 from a detection cache: the frozen tracker with online revival off, reset at every cut, on persons that
    pass the floor filter (use_floor=False ablates the filter). Returns rows and cams as read_tracks does, plus
    {track id: (n, 4) torso Lab rows} taken from the detection each tracked box sits on."""
    tr = Tracker(revive=False); by, lab = collections.defaultdict(list), collections.defaultdict(list); cams = []
    person = (cache["label"] == "person") & (cache["floor"] | (not use_floor))
    for f, a in zip(cache["cam_frame"].tolist(), cache["cam"]):
        A = None if np.isnan(a).any() else a.astype(float).reshape(2, 3)
        cams.append((f, A))
        if A is None:
            tr.tracks = []  # a cut: tracks are not carried across
        sel = np.where(person & (cache["frame"] == f))[0]; boxes = cache["box"][sel].astype(float)
        for tid, b, s in tr.update(boxes, cache["score"][sel].astype(float), f, A):
            by[tid].append((f, b, s)); lab[tid].append(cache["lab"][sel[int(np.argmax(iou_matrix(b[None], boxes)[0]))]])
    rows = {t: (np.array([r[0] for r in v]), np.array([r[1] for r in v]), np.array([r[2] for r in v])) for t, v in by.items()}
    return rows, cams, {t: np.array(v, float) for t, v in lab.items()}


def team_groups(lab: dict, min_samples: int = 30, min_margin: float = 0.3) -> dict:
    """Teams from cached torso colour, as team_assign.py does it but with a confidence: per track the median
    (L, a, b, spread of L), standardised, k-means with 3 groups; the two largest by boxes are team_a and team_b, the
    third is "other". A track gets a team only when it has min_samples boxes and its margin (distance to the second
    centre minus distance to the first, over the second) is at least min_margin. Unsupervised and unvalidated."""
    import cv2
    feat = {t: v[np.isfinite(v).all(1)] for t, v in lab.items()}
    ids = sorted(t for t, v in feat.items() if len(v) >= min_samples)
    if len(ids) < 3:
        return {}
    X = np.array([np.median(feat[t], 0) for t in ids], np.float32); Z = (X - X.mean(0)) / (X.std(0) + 1e-6)
    cv2.setRNGSeed(0)
    _, k, cen = cv2.kmeans(Z, 3, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 1e-4), 10, cv2.KMEANS_PP_CENTERS)
    k = k.ravel(); order = np.argsort([-sum(len(feat[t]) for t, l in zip(ids, k) if l == j) for j in range(3)])
    name = {int(order[0]): "team_a", int(order[1]): "team_b", int(order[2]): "other"}
    d = np.sort(np.linalg.norm(Z[:, None] - cen[None], axis=2), axis=1)
    return {t: name[int(l)] for t, l, m in zip(ids, k, (d[:, 1] - d[:, 0]) / (d[:, 1] + 1e-9)) if m >= min_margin}


def load_reg(reg_dir) -> dict:
    """{frame: image -> court homography} for the registered frames of a m0_register.py folder."""
    rows = json.load(open(os.path.join(reg_dir, "register_rows.json")))["rows"]; Hs = np.load(os.path.join(reg_dir, "H_per_frame.npy"))
    return {r[0]: np.linalg.inv(Hs[r[0] - rows[0][0]]) for r in rows if r[1] in REGISTERED}


def cam_chain(cams: list) -> tuple[dict, list]:
    """({frame: 3x3 transform from the first frame of its shot to this frame}, [first frame of each shot])."""
    C, cuts, M = {}, [], np.eye(3)
    for f, A in cams:
        if A is None:
            M = np.eye(3); cuts.append(f)
        else:
            M = np.vstack([A, [0, 0, 1.0]]) @ M
        C[f] = M
    return C, cuts


def split_tracklets(rows: dict, C: dict, cuts: list, R: Rules = Rules(), split: bool = True, teams: dict | None = None, Hinv: dict | None = None) -> tuple[list, dict]:
    """Tracks -> tracklets, listed and numbered in time order. Always cut at a shot
    boundary; with split also where the box starts or stops overlapping another box (IoU >= R.cut_iou) and where it resumes after
    missing frames on a box with IoU under R.resume_iou to its last box carried by the camera motion. Each tracklet
    inherits the team of its track and gets court metres on registered frames. Returns (tracklets, cuts by reason)."""
    cuts = np.asarray(sorted(cuts)); over = set()
    if split:
        at = collections.defaultdict(list)
        for tid, (fr, bx, _) in rows.items():
            for f, b in zip(fr.tolist(), bx):
                at[f].append((tid, b))
        for f, L in at.items():
            iou = iou_matrix(np.array([b for _, b in L]), np.array([b for _, b in L])); np.fill_diagonal(iou, 0)
            over.update((L[i][0], f) for i in np.where(iou.max(1) >= R.cut_iou)[0])

    def far(fa, ba, fb, bb):  # would the tracker's IoU threshold refuse to join bb to ba carried from frame fa to fb?
        return iou_matrix(Tracker._warp_box(ba, (C[fb] @ np.linalg.inv(C[fa]))[:2])[None], bb[None])[0, 0] < R.resume_iou
    parts, why = [], collections.Counter()
    for tid, (fr, bx, sc) in rows.items():
        shot = np.searchsorted(cuts, fr, side="right"); ov = np.array([(tid, f) in over for f in fr.tolist()])
        resume = np.array([split and shot[i] == shot[i + 1] and far(int(fr[i]), bx[i], int(fr[i + 1]), bx[i + 1]) for i in np.where(np.diff(fr) > 1)[0]], bool)
        jump = np.zeros(len(fr) - 1, bool); jump[np.where(np.diff(fr) > 1)[0]] = resume
        reason = np.where(shot[1:] != shot[:-1], "shot", np.where(jump, "resumes_far_from_last_box", np.where(ov[1:] != ov[:-1], "overlap", "")))
        why.update(r for r in reason.tolist() if r)
        for idx in np.split(np.arange(len(fr)), np.where(reason != "")[0] + 1):
            parts.append((fr[idx], bx[idx], sc[idx], int(shot[idx[0]]), bool(ov[idx[0]]), tid))
    parts.sort(key=lambda p: (p[0][0], p[5]))
    out = []
    for k, (fr, bx, sc, shot, ov, tid) in enumerate(parts, 1):
        court = None
        if Hinv is not None:
            court = np.full((len(fr), 2), np.nan); foot = np.stack([(bx[:, 0] + bx[:, 2]) / 2, bx[:, 3]], 1)
            for i, f in enumerate(fr.tolist()):
                if f in Hinv:
                    court[i] = apply_h(Hinv[f], foot[i:i + 1])[0]
        out.append(Tracklet(k, tid, fr, bx, sc, shot, ov, (teams or {}).get(tid), court))
    return out, dict(why)


def cap_state(tl: list, R: Rules) -> tuple[dict, set, dict]:
    """For the 5-per-team rule: ({team: tracklets of that team seen in each frame}, {(shot, team)} where the rule may
    be used, {team: share of the frames of all shots that hold a tracklet with more than R.cap seen}). The rule is used for a team in a shot only when
    more than R.cap of the team are seen at once in at most R.cap_tol of that shot's frames; otherwise the team
    labels contradict the rule's own premise there and it would refuse true links."""
    n = {t: np.zeros(max((int(x.frames[-1]) for x in tl), default=0) + 2, int) for t in CAPPED}; span = {}
    for x in tl:
        lo, hi = span.get(x.shot, (int(x.frames[0]), int(x.frames[-1]))); span[x.shot] = (min(lo, int(x.frames[0])), max(hi, int(x.frames[-1])))
        if x.team in n:
            n[x.team][x.frames] += 1
    ok = {(s, t) for s, (lo, hi) in span.items() for t in CAPPED if (n[t][lo:hi + 1] > R.cap).mean() <= R.cap_tol}
    frames = max(sum(hi - lo + 1 for lo, hi in span.values()), 1)
    return n, ok, {t: round(sum(int((n[t][lo:hi + 1] > R.cap).sum()) for lo, hi in span.values()) / frames, 4) for t in CAPPED}


def pair_rules(A: Tracklet, B: Tracklet, C: dict, cap: tuple, R: Rules) -> tuple[set, float, float | None]:
    """The hard rules for a link A -> B (B starts after A ends): (names of the rules broken, cost, implied speed).
    cap is (counts, usable) from cap_state. The cost is the camera-compensated distance of the box centres in
    body-scaled metres plus 2 m per second of gap (box centres move less than foot points when legs are hidden).
    The implied speed in m/s is given only when both ends are registered, and is the raw court distance over time."""
    fa, fb = int(A.frames[-1]), int(B.frames[0]); dt = (fb - fa) / R.fps; allowed = R.slack_m + R.max_speed * dt; bad, speed = set(), None
    ba, bb = A.boxes[-1], B.boxes[0]
    ca = C[fb] @ np.linalg.inv(C[fa]) @ np.array([(ba[0] + ba[2]) / 2, (ba[1] + ba[3]) / 2, 1.0])
    h = max(A.heights[1], B.heights[0], 1.0)
    d = float(np.linalg.norm(ca[:2] / ca[2] - [(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2])) * R.body_m / h
    if A.court is not None and B.court is not None and np.isfinite(A.court[-1]).all() and np.isfinite(B.court[0]).all():
        dc = float(np.linalg.norm(B.court[0] - A.court[-1])); speed = dc / dt
        if dc > allowed:
            bad.add("speed")
    elif d > allowed:
        bad.add("reach")
    if A.team and B.team and A.team != B.team:
        bad.add("team")
    team = A.team or B.team
    if (A.shot, team) in cap[1] and fb - fa > 1 and cap[0][team][fa + 1:fb].max() >= R.cap:
        bad.add("cap")
    return bad, d + 2.0 * dt, speed


class Chains:
    """Union of tracklets into chains, keeping each chain's team; when strict, a union of two different teams is refused."""

    def __init__(self, tl: list, strict: bool = True):
        self.root = {x.tid: x.tid for x in tl}; self.team = {x.tid: x.team for x in tl}; self.strict = strict

    def find(self, t: int) -> int:
        while self.root[t] != t:
            t = self.root[t]
        return t

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if self.strict and self.team[ra] and self.team[rb] and self.team[ra] != self.team[rb]:
            return False
        self.root[rb] = ra; self.team[ra] = self.team[ra] or self.team[rb]
        return True


def link(tl: list, C: dict, R: Rules = Rules()) -> dict:
    """Pass 2 over tracklets: {"chain": {tracklet id: chain id}, "links": [...], "funnel": {...}}. A link is
    (tracklet A, tracklet B, "kinematic" or "forced", gap in frames, cost, implied speed or None, rules it breaks
    among those switched off in R.use). The funnel counts, over the pairs that are close in time, what each rule breaks."""
    cap = cap_state(tl, R); fun = collections.Counter(); cand = {}
    shots = collections.defaultdict(list)
    for x in tl:
        shots[x.shot].append(x)
    for S in shots.values():
        S.sort(key=lambda x: x.frames[0]); start = np.array([x.frames[0] for x in S])
        for A in S:
            for B in S[np.searchsorted(start, A.frames[0], side="right"):np.searchsorted(start, A.frames[-1] + R.max_gap, side="right")]:
                gap = int(B.frames[0] - A.frames[-1])
                fun["pairs_close_in_time"] += 1
                if gap < 1:
                    fun["removed_by_time_overlap"] += 1; continue
                bad, cost, speed = pair_rules(A, B, C, cap, R)
                fun["pairs_after_time"] += 1; fun["both_ends_registered"] += speed is not None; fun["both_teams_confident"] += bool(A.team and B.team)
                for r in sorted(bad):  # sorted: the order of the keys in the output must not depend on the hash seed
                    fun[f"broken_{r}"] += 1
                fun["pass_every_rule"] += not bad
                if not bad & R.use:
                    cand[(A.tid, B.tid)] = (cost, gap, speed, sorted(bad))
    ch = Chains(tl, "team" in R.use); nxt, prv, links = {}, {}, []
    for (a, b), (cost, gap, speed, bad) in sorted(cand.items(), key=lambda kv: kv[1][0]):  # cheapest first
        if a in nxt or b in prv:
            continue
        if not ch.union(a, b):  # the chains carry two different teams, joined through tracklets without a team
            fun["refused_team_through_chain"] += 1; continue
        nxt[a] = b; prv[b] = a; links.append((a, b, "kinematic", gap, cost, speed, bad))
    if "forced" in R.use:
        links += forced_links(tl, ch, C, cap, R)
    return {"chain": {x.tid: ch.find(x.tid) for x in tl}, "links": links, "funnel": dict(fun), "cap_rule_used_for": sorted(cap[1]), "frames_over_cap": cap[2]}


def others_are_distinct(together: np.ndarray, i: int, j: int, n: int) -> bool:
    """True when exactly n chains are seen together with chain i and with chain j, and those n are also seen together
    with each other in pairs. Only then are they n different people: two chains that never share a frame can be one
    player tracked twice, and then i and j need not be the same remaining player."""
    k = np.where(together[i] & together[j])[0]
    return len(k) == n and int(together[np.ix_(k, k)].sum()) == n * (n - 1)


def forced_links(tl: list, ch: Chains, C: dict, cap: tuple, R: Rules) -> list:
    """The 5-per-team rule as a positive rule, over any gap inside a shot: when cap-1 other chains of a team are each
    seen in a frame together with chain X and in a frame together with a later chain Y, and with each other in pairs
    (so they are cap-1 different people), X and Y are the remaining player. Only made where the cap rule may be used
    (cap_state), when exactly one X qualifies for Y and the speed, reach and cap rules are not broken."""
    links = []
    for shot in sorted({x.shot for x in tl}):
        for team in CAPPED:
            while (shot, team) in cap[1]:
                mem = collections.defaultdict(list)
                for x in tl:
                    if x.shot == shot and ch.team[ch.find(x.tid)] == team:
                        mem[ch.find(x.tid)].append(x)
                for v in mem.values():
                    v.sort(key=lambda x: x.frames[0])
                keys = sorted(mem, key=lambda k: mem[k][0].frames[0])
                if len(keys) <= R.cap:
                    break
                f0 = min(int(x.frames[0]) for v in mem.values() for x in v); f1 = max(int(x.frames[-1]) for v in mem.values() for x in v)
                P = np.zeros((len(keys), f1 - f0 + 1), np.float32)
                for i, k in enumerate(keys):
                    for x in mem[k]:
                        P[i, x.frames - f0] = 1
                together = (P @ P.T) > 0; np.fill_diagonal(together, False)
                made = False
                for j, ky in enumerate(keys):
                    Y = mem[ky][0]
                    X = [i for i, kx in enumerate(keys) if mem[kx][-1].frames[-1] < Y.frames[0] and others_are_distinct(together, i, j, R.cap - 1)]
                    if len(X) != 1:
                        continue
                    A = mem[keys[X[0]]][-1]; bad, cost, speed = pair_rules(A, Y, C, cap, R)
                    if bad & {"speed", "reach", "cap"} & R.use or not ch.union(A.tid, Y.tid):
                        continue
                    links.append((A.tid, Y.tid, "forced", int(Y.frames[0] - A.frames[-1]), cost, speed, sorted(bad))); made = True
                    break
                if not made:
                    break
    return links


def cut_test(tl: list, C: dict, R: Rules, gap: int, share: float = 0.25, seeds: int = 5, min_side: int = 30) -> dict:
    """Truth-free check of the linker on cuts whose answer is known: a random share of the long tracklets is cut in
    the middle so that the second half starts `gap` frames after the first ends (gap - 1 frames removed), the linker runs, and each cut is counted as relinked to its own other half,
    linked to something else, or left open. Optimistic: real breaks happen at occlusions, these do not, and the
    tracklets themselves are assumed pure."""
    out = collections.Counter(); long = [x for x in tl if len(x.frames) >= 2 * min_side + gap and np.all(np.diff(x.frames) == 1)]
    for seed in range(seeds):
        rng = np.random.default_rng(seed); pick = {x.tid for x in long if rng.random() < share}; new, halves = [], []; nid = max((x.tid for x in tl), default=0) + 1
        for x in tl:
            if x.tid not in pick:
                new.append(x); continue
            m = int(rng.integers(min_side, len(x.frames) - min_side - gap + 2)); ab = []
            for sl in (slice(0, m), slice(m + gap - 1, None)):
                ab.append(dataclasses.replace(x, tid=nid, frames=x.frames[sl], boxes=x.boxes[sl], scores=x.scores[sl], court=None if x.court is None else x.court[sl])); nid += 1
            new += ab; halves.append((ab[0].tid, ab[1].tid))
        res = link(new, C, R); nxt = {a: b for a, b, *_ in res["links"]}; prv = {b: a for a, b, *_ in res["links"]}
        for a, b in halves:
            out["relinked_to_own_half" if nxt.get(a) == b else "linked_to_something_else" if a in nxt or b in prv else "left_open"] += 1
    n = sum(out.values())
    return {"cuts": n, **{k: round(out[k] / n, 4) if n else None for k in ("relinked_to_own_half", "linked_to_something_else", "left_open")}}


def id_counts(tl: list, chain: dict, min_shot_frames: int = 30) -> dict:
    """Ids against the people seen at once, per shot of at least min_shot_frames frames (shorter ones are the debris
    of a cut and are counted but not rated). People are not known without labels: the most boxes seen in one frame
    is a floor for the people in a shot, so ids over that number is a ceiling for ids per person, not the measure."""
    shots = collections.defaultdict(lambda: (set(), collections.Counter()))
    for x in tl:
        shots[x.shot][0].add(chain[x.tid]); shots[x.shot][1].update(x.frames.tolist())
    main = {s: v for s, v in shots.items() if len(v[1]) >= min_shot_frames}
    ids = [len(v[0]) for v in main.values()]; most = [max(v[1].values()) for v in main.values()]
    return {"ids": sum(len(v[0]) for v in shots.values()), "shots": len(shots), "shots_rated": len(main), "ids_in_rated_shots": ids,
            "most_boxes_in_one_frame": most, "ids_per_most_boxes_in_one_frame": [round(i / m, 2) for i, m in zip(ids, most)]}


def link_summary(tl: list, res: dict) -> dict:
    """Aggregates of one linking run: how many links of each kind and which rules could act on them."""
    by = {x.tid: x for x in tl}; L = res["links"]; n = len(L); gaps = [l[3] for l in L]; f = res["funnel"]; after = max(f.get("pairs_after_time", 0), 1)
    share = lambda k: round(k / n, 4) if n else None
    return {"tracklets": len(tl), "links": n, "chains": len(set(res["chain"].values())),
            "links_kinematic": sum(l[2] == "kinematic" for l in L), "links_forced_by_5_per_team": sum(l[2] == "forced" for l in L),
            "share_of_links_where_the_rule_could_act": {
                "speed_both_ends_registered": share(sum(l[5] is not None for l in L)), "reach_an_end_not_registered": share(sum(l[5] is None for l in L)),
                "team_both_confident": share(sum(bool(by[l[0]].team and by[l[1]].team) for l in L)),
                "cap_team_of_five_known_and_gap_over_1_frame": share(sum((by[l[0]].team or by[l[1]].team) in CAPPED and l[3] > 1 for l in L))},
            "link_gap_frames": {"median": float(np.median(gaps)), "p90": round(float(np.percentile(gaps, 90)), 1), "max": int(max(gaps))} if n else None,
            "candidate_pairs": {**f, "share_of_pairs_after_time_broken_by": {r: round(f.get(f"broken_{r}", 0) / after, 4) for r in ("team", "speed", "reach", "cap")},
                                "share_broken_by_speed_among_both_ends_registered": round(f.get("broken_speed", 0) / max(f.get("both_ends_registered", 0), 1), 4),
                                "share_broken_by_team_among_both_teams_confident": round(f.get("broken_team", 0) / max(f.get("both_teams_confident", 0), 1), 4)}}


def cut_consistency(tl: list, res: dict, C: dict, R: Rules) -> dict:
    """What pass 2 and its rules do at the cuts the split made inside one track, where the tracker had joined the two
    tracklets itself: the share linked straight back, and the share each hard rule refuses. No truth is involved: a
    continuation that is refused or routed elsewhere is either a tracker error caught or a linker error made."""
    cap = cap_state(tl, R)[:2]; nxt = {l[0]: l[1] for l in res["links"]}; last = {}; out = {}
    for x in tl:
        A = last.get(x.src); last[x.src] = x
        if A is None or A.shot != x.shot:
            continue
        bad, _, speed = pair_rules(A, x, C, cap, R)
        c = out.setdefault("on_consecutive_frames" if x.frames[0] - A.frames[-1] == 1 else "after_missing_frames", collections.Counter())
        c["cuts"] += 1; c["linked_straight_back"] += nxt.get(A.tid) == x.tid; c["same_chain_by_another_route"] += nxt.get(A.tid) != x.tid and res["chain"][A.tid] == res["chain"][x.tid]
        c["both_ends_registered"] += speed is not None
        for r in bad:
            c[f"refused_by_{r}"] += 1
    return {k: dict(c) for k, c in out.items()}


def inner_joins(rows: dict, Hinv: dict, R: Rules) -> dict:
    """Places where an input track resumes after missing frames (online revival or coasting): how many have both ends
    registered, and the share of those whose implied court speed breaks the speed rule. A wrong join the rule can see."""
    n = reg = raw = slack = 0
    foot = lambda H, b: apply_h(H, np.array([[(b[0] + b[2]) / 2, b[3]]]))[0]
    for fr, bx, _ in rows.values():
        for i in np.where(np.diff(fr) > 1)[0]:
            n += 1; fa, fb = int(fr[i]), int(fr[i + 1])
            if fa in Hinv and fb in Hinv:
                d = float(np.linalg.norm(foot(Hinv[fb], bx[i + 1]) - foot(Hinv[fa], bx[i]))); dt = (fb - fa) / R.fps
                reg += 1; raw += d / dt > R.max_speed; slack += d > R.slack_m + R.max_speed * dt
    return {"joins": n, "both_ends_registered": reg, "share_over_max_speed_no_slack": round(raw / reg, 4) if reg else None,
            "share_breaking_speed_rule_with_slack": round(slack / reg, 4) if reg else None}


def speed_visible(tl: list, C: dict, R: Rules) -> dict:
    """Link with the speed rule switched off and count the links it would have refused: the share of wrong links the
    speed rule can see (a floor for wrong links, since a wrong link can also be slow)."""
    L = link(tl, C, dataclasses.replace(R, use=R.use - {"speed"}))["links"]; reg = [l for l in L if l[5] is not None]
    return {"links_without_speed_rule": len(L), "both_ends_registered": len(reg),
            "share_breaking_speed_rule": round(sum("speed" in l[6] for l in reg) / len(reg), 4) if reg else None}


def baseline(rows: dict, cams: list, teams: dict, Hinv: dict | None, R: Rules, clip: str) -> dict:
    """The truth-free aggregates of one clip: ids before and after pass 2 (on the tracks as they are and on the split
    tracklets), what each rule does, what the speed rule can see, and sensitivity sweeps. Counts and shares only."""
    C, cuts = cam_chain(cams); n_frames = len(cams); reg_frames = sum(f in (Hinv or {}) for f, _ in cams)
    as_is, _ = split_tracklets(rows, C, cuts, R, False, teams, Hinv); tl, why = split_tracklets(rows, C, cuts, R, True, teams, Hinv)
    r0, r1 = link(as_is, C, R), link(tl, C, R)
    boxes = sum(len(x.frames) for x in tl); conf = sum(len(x.frames) for x in tl if x.team)
    chains = lambda t, **kw: len(set(link(t, C, dataclasses.replace(R, **kw))["chain"].values())); sweep = lambda **kw: chains(tl, **kw)
    return {"note": "Truth-free baseline of pass 2 (decision record 03). No identity labels exist for any clip, so IDF1, AssA, purity and the true "
                    "wrong-link share are NOT reportable; tools/vision/id_score.py computes them once labels exist. Fewer ids is not better by itself: "
                    "a wrong link also removes an id. Teams are unsupervised and unvalidated. The gap limit was chosen with the cut test on training clip G30; "
                    "no other setting is tuned. The cut test has few cuts per setting (see its counts) and cuts away from occlusions, so its shares are "
                    "rough and optimistic. Aggregates only.",
            "clip": clip, "frames": n_frames, "registered_frame_share": round(reg_frames / max(n_frames, 1), 3), "boxes": boxes,
            "share_of_boxes_with_a_confident_team": round(conf / max(boxes, 1), 3),
            "settings": {"fps": R.fps, "max_gap_frames": R.max_gap, "max_speed_m_s": R.max_speed, "slack_m": R.slack_m, "body_height_m_for_reach": R.body_m,
                         "per_team_cap": R.cap, "cap_premise_tolerance": R.cap_tol, "cut_iou": R.cut_iou, "resume_iou": R.resume_iou},
            "ids": {"tracks_as_they_are": id_counts(as_is, {x.tid: x.tid for x in as_is}), "tracks_as_they_are_after_pass_2": id_counts(as_is, r0["chain"]),
                    "split_tracklets": id_counts(tl, {x.tid: x.tid for x in tl}), "split_tracklets_after_pass_2": id_counts(tl, r1["chain"])},
            "split": {"cuts_by_reason": why, "tracklets": len(tl), "tracklets_under_1_s": sum(len(x.frames) < R.fps for x in tl),
                      "share_of_boxes_in_tracklets_under_1_s": round(sum(len(x.frames) for x in tl if len(x.frames) < R.fps) / max(boxes, 1), 4),
                      "share_of_boxes_in_overlap_tracklets": round(sum(len(x.frames) for x in tl if x.overlapped) / max(boxes, 1), 4)},
            "cap_rule": {"share_of_frames_with_more_than_cap_seen": r1["frames_over_cap"], "used_for_shot_team_pairs": len(r1["cap_rule_used_for"]),
                         "of_shot_team_pairs": len(CAPPED) * len({x.shot for x in tl}),
                         "meaning": "the 5-per-team rule is switched off for a team in a shot whose labels show more than 5 at once in over 1 percent of frames"},
            "pass_2_on_tracks_as_they_are": link_summary(as_is, r0), "pass_2_on_split_tracklets": link_summary(tl, r1),
            "pass_2_at_the_cuts_of_the_split": cut_consistency(tl, r1, C, R),
            "wrong_links_the_speed_rule_can_see": {"joins_inside_the_input_tracks": inner_joins(rows, Hinv or {}, R),
                                                   "pass_2_on_tracks_as_they_are_speed_rule_off": speed_visible(as_is, C, R),
                                                   "pass_2_on_split_tracklets_speed_rule_off": speed_visible(tl, C, R)},
            "cut_test_on_split_tracklets": {f"max_gap_{m}_frames": {f"cut_of_{g}_frames": cut_test(tl, C, dataclasses.replace(R, max_gap=m), g) for g in (m // 2, m)}
                                            for m in (10, 15, 20, 30, 60)},
            "chains_after_pass_2_if_max_gap_frames": {str(g): {"split_tracklets": sweep(max_gap=g), "tracks_as_they_are": chains(as_is, max_gap=g)} for g in (10, 15, 20, 30, 60, 120)},
            "chains_after_pass_2_on_split_tracklets_if": {
                "slack_m": {str(v): sweep(slack_m=v) for v in (0.0, 0.5, 1.0, 2.0)},
                "rule_off": {r: sweep(use=R.use - {r}) for r in ("team", "speed", "reach", "cap", "forced")},
                "cap_rule_used_whatever_its_premise": sweep(cap_tol=1.0)}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracks", default=""); ap.add_argument("--dets", default=""); ap.add_argument("--out", required=True)
    ap.add_argument("--teams", default=""); ap.add_argument("--reg", default=""); ap.add_argument("--no-split", action="store_true")
    ap.add_argument("--cut-iou", type=float, default=0.3); ap.add_argument("--resume-iou", type=float, default=0.25); ap.add_argument("--max-gap", type=int, default=15); ap.add_argument("--max-speed", type=float, default=10.0)
    ap.add_argument("--slack", type=float, default=1.0); ap.add_argument("--ignore-floor", action="store_true", help="with --dets: track persons the floor filter dropped too")
    ap.add_argument("--team-margin", type=float, default=0.3); ap.add_argument("--agg", default=""); ap.add_argument("--clip", default="")
    a = ap.parse_args()
    if bool(a.tracks) == bool(a.dets):
        ap.error("give exactly one of --tracks and --dets")
    if a.agg:
        refuse_other_games(a.tracks, a.dets, a.teams, a.reg)
    os.makedirs(a.out, exist_ok=True); teams = {}
    if a.tracks:
        rows, cams = read_tracks(a.tracks)
    else:
        rows, cams, lab = pass1(load_dets(a.dets), not a.ignore_floor); teams = team_groups(lab, min_margin=a.team_margin)
    if a.teams:
        teams = {int(k): v for k, v in json.load(open(a.teams)).items()}
    Hinv = load_reg(a.reg) if a.reg else None
    R = Rules(max_gap=a.max_gap, max_speed=a.max_speed, slack_m=a.slack, cut_iou=a.cut_iou, resume_iou=a.resume_iou)
    C, cuts = cam_chain(cams); tl, _ = split_tracklets(rows, C, cuts, R, not a.no_split, teams, Hinv); res = link(tl, C, R)
    json.dump({"links": [[int(l[0]), int(l[1]), l[2], int(l[3]), round(float(l[4]), 3), None if l[5] is None else round(float(l[5]), 2)] for l in res["links"]],
               "remap": {str(t): int(c) for t, c in res["chain"].items()}, "source_track": {str(x.tid): int(x.src) for x in tl}}, open(os.path.join(a.out, "links.json"), "w"))
    json.dump({"tracks": [[int(f), int(res["chain"][x.tid]), [round(float(v), 1) for v in b], round(float(s), 3), x.tid] for x in tl for f, b, s in zip(x.frames, x.boxes, x.scores)],
               "cuts": [int(f) for f in cuts]}, open(os.path.join(a.out, "linked_rows.json"), "w"))  # private: per-frame boxes
    print(json.dumps(link_summary(tl, res), indent=1))
    if a.agg:
        json.dump(baseline(rows, cams, teams, Hinv, R, a.clip), open(a.agg, "w"), indent=1)


if __name__ == "__main__":
    main()
