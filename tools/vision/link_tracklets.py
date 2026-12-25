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
On the cache (second step of the record): --tracks PASS1.json --no-split --teams teams_v2.json links the pure pass-1
tracklets with the team used only where its margin is confident (--team-margin; a teams_v2.json of team_assign.py);
--three-way OUT.json --online-tracks V2.json [--online-teams ..] [--online-detail trackdetail.json] --colour-dets CACHE.npz
compares, on equal terms and without truth, the online tracker with revival, pass 1 alone and pass 1 plus pass 2:
ids and how long they are, every join that is not a plain frame-to-frame association audited the same way (implied
court speed, kit colour before and after, 5 others of the team seen in the gap) next to a no-join control, more than
5 of a team at once, where the two methods made the same join, and the cut test. On a second clip, --confirm-of FIRST.json
[--confirm-names G30,G31] adds a "confirmation" block: the headlines of the first clip's file read on both by fixed rules.
--agg writes the truth-free baseline, aggregates only, and is refused for inputs of a game outside training; it includes the cut test (long tracklets are cut on purpose
and the linker has to find the other half). Nothing here is validated against identity labels; none exist yet.
"""
import argparse, collections, dataclasses, functools, importlib.util, json, os, re, sys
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


def team_assign():
    """The sibling tool team_assign.py as a module (colour matching against the cache, the team model, load_teams)."""
    if "team_assign" not in sys.modules:
        spec = importlib.util.spec_from_file_location("team_assign", os.path.join(os.path.dirname(os.path.abspath(__file__)), "team_assign.py"))
        mod = importlib.util.module_from_spec(spec); sys.modules["team_assign"] = mod; spec.loader.exec_module(mod)
    return sys.modules["team_assign"]


def read_teams(path, min_margin: float = 0.3) -> dict:
    """{track id: group} for the team rule. A teams_v2.json (team and margin per track) gives only the tracks at or
    above min_margin: the record lets a team veto only when it is confident. An old labels-only teams.json has no
    margin and is taken as it is, as before."""
    labels, margins = team_assign().load_teams(path)
    return labels if margins is None else {t: g for t, g in labels.items() if margins.get(t, 0.0) >= min_margin}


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


def cut_test(tl: list, C: dict, R: Rules, gap: int, share: float = 0.25, seeds: int = 5, min_side: int = 30, counts: bool = False, runs: bool = False) -> dict:
    """Truth-free check of the linker on cuts whose answer is known: a random share of the long tracklets is cut in
    the middle so that the second half starts `gap` frames after the first ends (gap - 1 frames removed), the linker runs, and each cut is counted as relinked to its own other half,
    linked to something else, or left open. Optimistic: real breaks happen at occlusions, these do not, and the
    tracklets themselves are assumed pure. With runs, a tracklet that misses frames somewhere is cut too, inside its
    longest stretch without a missing frame (pass-1 tracklets coast over missed detections, so few have none)."""
    out = collections.Counter(); need = 2 * min_side + gap - 1; span = {}
    for x in tl:  # (first index, length) of the stretch of consecutive frames the cut is made in
        b = np.r_[0, np.where(np.diff(x.frames) > 1)[0] + 1, len(x.frames)]; k = int(np.argmax(np.diff(b)))
        if (runs or len(b) == 2) and b[k + 1] - b[k] >= need + 1:
            span[x.tid] = (int(b[k]), int(b[k + 1] - b[k]))
    long = [x for x in tl if x.tid in span]
    for seed in range(seeds):
        rng = np.random.default_rng(seed); pick = {x.tid for x in long if rng.random() < share}; new, halves = [], []; nid = max((x.tid for x in tl), default=0) + 1
        for x in tl:
            if x.tid not in pick:
                new.append(x); continue
            m = span[x.tid][0] + int(rng.integers(min_side, span[x.tid][1] - min_side - gap + 2)); ab = []
            for sl in (slice(0, m), slice(m + gap - 1, None)):
                ab.append(dataclasses.replace(x, tid=nid, frames=x.frames[sl], boxes=x.boxes[sl], scores=x.scores[sl], court=None if x.court is None else x.court[sl])); nid += 1
            new += ab; halves.append((ab[0].tid, ab[1].tid))
        res = link(new, C, R); nxt = {a: b for a, b, *_ in res["links"]}; prv = {b: a for a, b, *_ in res["links"]}
        for a, b in halves:
            out["relinked_to_own_half" if nxt.get(a) == b else "linked_to_something_else" if a in nxt or b in prv else "left_open"] += 1
    n = sum(out.values())
    res = {"cuts": n, **{k: round(out[k] / n, 4) if n else None for k in ("relinked_to_own_half", "linked_to_something_else", "left_open")}}
    if counts:  # the cuts of the 5 draws overlap (the same long tracklets are drawn again), so the interval is too narrow
        w = out["linked_to_something_else"]; made = w + out["relinked_to_own_half"]
        res |= {"long_tracklets_that_can_be_cut": len(long), "draws": seeds, "wrong_relinks": w, "wrong_relinks_interval_95_cuts_as_independent": share_of(w, n)["interval_95"],
                "wrong_share_of_the_relinks_made": share_of(w, made)}
    return res


def share_of(k: int, n: int) -> dict:
    """{"k", "n", "share", "interval_95"}: a count with its share and 95 percent Wilson interval (None when n is 0)."""
    return {"k": int(k), "n": int(n), "share": round(k / n, 4) if n else None, "interval_95": team_assign().wilson(int(k), int(n))}


# ---- second step: three systems on equal terms, without truth ---------------------------------------------------------

JOIN_KINDS = ("resumed_after_missing_frames", "online_revival", "offline_link")


def lab_lookup(rows: dict, cache: dict, min_iou: float = 0.5) -> dict:
    """{(track id, frame): cached torso Lab row} for the track boxes that found their detection in the cache."""
    by_f = collections.defaultdict(list)
    for t, (fr, bx, _) in rows.items():
        for f, b in zip(fr.tolist(), bx):
            by_f[f].append((t, b))
    found, _ = team_assign().match_detections(by_f, cache, min_iou)
    return {(t, f): row for t, v in found.items() for f, row in v}


def chain_sequences(tl: list, chain: dict, lab: dict | None = None, revived: frozenset = frozenset()) -> dict:
    """{chain id: (frames, boxes, lab rows, kinds, teams)} with the boxes of a chain in time order. kinds[i] says how
    box i + 1 follows box i: "" for a plain step to the next frame inside one tracklet, "online_revival" when the
    tracker's revival log names (track id, frame of box i + 1), "resumed_after_missing_frames" for any other step
    inside a tracklet that skips frames, "offline_link" for a step from one tracklet to another. teams[i] is the
    confident team of the tracklet of box i (or None). lab rows are NaN where the box has no cached colour."""
    mem = collections.defaultdict(list)
    for x in tl:
        mem[chain[x.tid]].append(x)
    out = {}
    for c, M in mem.items():
        M.sort(key=lambda x: int(x.frames[0])); fr = np.concatenate([x.frames for x in M]); part = np.concatenate([np.full(len(x.frames), k) for k, x in enumerate(M)])
        src = np.concatenate([np.full(len(x.frames), x.src) for x in M]); kinds = np.full(len(fr) - 1, "", object)
        kinds[np.diff(fr) > 1] = "resumed_after_missing_frames"
        kinds[[i for i in range(len(fr) - 1) if (int(src[i + 1]), int(fr[i + 1])) in revived]] = "online_revival"
        kinds[np.diff(part) != 0] = "offline_link"
        rows = np.array([(lab or {}).get((int(t), int(f)), (np.nan,) * 4) for t, f in zip(src, fr)], float).reshape(-1, 4)
        out[c] = (fr, np.concatenate([x.boxes for x in M]), rows, kinds, [x.team for x in M for _ in range(len(x.frames))])
    return out


def window_team(rows: np.ndarray, model, min_rows: int = 5) -> tuple[str | None, float]:
    """(group, margin) of the median colour of a few boxes under a fitted team model; (None, 0) with too few usable rows."""
    rows = rows[np.isfinite(rows).all(1)]
    if model is None or len(rows) < min_rows:
        return None, 0.0
    g, m = team_assign().apply_teams(model, np.median(rows, 0)[None]); return g[0], float(m[0])


def audit_joins(seqs: dict, Hinv: dict | None, R: Rules, model=None, seen: dict | None = None, window: int = 10, min_margin: float = 0.3, control_gaps: tuple = (3, 10)) -> dict:
    """Every join of every chain audited the same way, by kind of join, without truth. Per kind:
      speed   among the joins with both ends registered: how many imply more than R.max_speed between the two foot
              points (no slack), and how many break the linker's speed rule (with R.slack_m); the no-slack count is also
              given for the joins over missing frames alone (joins on the next frame are counted apart);
      colour  the median torso colour of up to `window` boxes before and after the join (not reaching past the next
              join), labelled by the team model: among the joins where both sides are confident (margin at or above
              min_margin), how many change group;
      cap     among the joins over missing frames whose tracklet has a team: in how many are R.cap others of that team
              seen together in the gap (seen = {team: tracklets of that team per frame}).
    "no_join_control" runs the same speed and colour checks across the middle of every unbroken stretch of at least
    2 * window + gap plain steps, as if `gap` frames were a join there: what the checks flag where nothing was joined.
    A flagged join is not a proven wrong join and an unflagged one is not a proven right one."""
    Hinv = Hinv or {}; foot = lambda f, b: apply_h(Hinv[f], np.array([[(b[0] + b[2]) / 2, b[3]]]))[0]
    blank = lambda: collections.Counter(); out = {k: blank() for k in JOIN_KINDS}; gaps = {k: [] for k in JOIN_KINDS}; ctrl = {g: blank() for g in control_gaps}

    def check(c, fr, bx, rows, i, j, lo, hi):  # a join from box i to box j; colour windows stay inside [lo, hi)
        fa, fb = int(fr[i]), int(fr[j]); c["joins"] += 1
        if fa in Hinv and fb in Hinv:
            d = float(np.linalg.norm(foot(fb, bx[j]) - foot(fa, bx[i]))); dt = (fb - fa) / R.fps
            c["both_ends_registered"] += 1; c["over_max_speed"] += d / dt > R.max_speed; c["break_speed_rule"] += d > R.slack_m + R.max_speed * dt
            c["registered_frames_missing"] += fb - fa > 1; c["over_max_speed_frames_missing"] += fb - fa > 1 and d / dt > R.max_speed
        (ga, ma), (gb, mb) = window_team(rows[max(lo, i - window + 1):i + 1], model), window_team(rows[j:min(hi, j + window)], model)
        if ga is not None and gb is not None:
            c["colour_seen_on_both_sides"] += 1
            if ma >= min_margin and mb >= min_margin:
                c["colour_confident_on_both_sides"] += 1; c["colour_changes_group"] += ga != gb
    for fr, bx, rows, kinds, teams in seqs.values():
        at = [i for i in range(len(kinds)) if kinds[i]]; edge = [-1] + at + [len(fr) - 1]  # segment k is boxes edge[k]+1 .. edge[k+1]
        for k, i in enumerate(at):
            c = out[kinds[i]]; check(c, fr, bx, rows, i, i + 1, edge[k] + 1, edge[k + 2] + 1); gap = int(fr[i + 1] - fr[i]); gaps[kinds[i]].append(gap)
            team = teams[i] or teams[i + 1]
            if seen is not None and gap > 1 and team in CAPPED:
                c["cap_checkable"] += 1; c["cap_others_seen_in_gap"] += int(seen[team][int(fr[i]) + 1:int(fr[i + 1])].max()) >= R.cap
        for k in range(len(edge) - 1):
            lo, hi = edge[k] + 1, edge[k + 1] + 1
            for g in control_gaps:
                if hi - lo >= 2 * window + g:
                    m = lo + (hi - lo - g) // 2; check(ctrl[g], fr, bx, rows, m - 1, m - 1 + g, lo, hi)

    def summary(c, gp=None):
        r = {"joins": c["joins"]}
        if gp:
            r["gap_frames"] = {"median": float(np.median(gp)), "p90": round(float(np.percentile(gp, 90)), 1), "max": int(max(gp))}
            # a join on the very next frame (an online revival in the frame the track lost its box, an offline link without a gap) has 1/fps
            # of time, so ground-point noise alone can imply a high speed there: kinds are compared on the joins over missing frames
            r["joins_on_the_next_frame"] = int(sum(g == 1 for g in gp))
            r["over_max_speed_no_slack_among_both_ends_registered_and_frames_missing"] = share_of(c["over_max_speed_frames_missing"], c["registered_frames_missing"])
        r |= {"over_max_speed_no_slack_among_both_ends_registered": share_of(c["over_max_speed"], c["both_ends_registered"]),
              "break_speed_rule_with_slack_among_both_ends_registered": share_of(c["break_speed_rule"], c["both_ends_registered"]),
              "colour_seen_on_both_sides": c["colour_seen_on_both_sides"],
              "colour_changes_group_among_confident_on_both_sides": share_of(c["colour_changes_group"], c["colour_confident_on_both_sides"])}
        if gp is not None and seen is not None:
            r["five_others_of_the_team_seen_in_the_gap_among_checkable"] = share_of(c["cap_others_seen_in_gap"], c["cap_checkable"])
        return r
    tot = blank()
    for k in JOIN_KINDS:
        tot.update(out[k])
    return {"all_joins": summary(tot, sum(gaps.values(), []) or None), **{k: summary(out[k], gaps[k] or None) for k in JOIN_KINDS if out[k]["joins"]},
            "no_join_control": {f"as_if_{g}_frames_were_a_join": summary(ctrl[g]) for g in control_gaps}}


def fragmentation(tl: list, chain: dict, fps: float = 30.0) -> dict:
    """How the boxes are spread over ids, without truth: ids by length and the length of the id an average box is in."""
    n = collections.Counter()
    for x in tl:
        n[chain[x.tid]] += len(x.frames)
    L = np.array(sorted(n.values()), float); tot = max(L.sum(), 1.0)
    return {**id_counts(tl, chain), "boxes": int(L.sum()), "ids_of_1_s_or_more": int((L >= fps).sum()), "ids_of_5_s_or_more": int((L >= 5 * fps).sum()),
            "share_of_boxes_in_ids_of_5_s_or_more": round(float(L[L >= 5 * fps].sum() / tot), 4), "share_of_boxes_in_ids_of_10_s_or_more": round(float(L[L >= 10 * fps].sum() / tot), 4),
            "median_id_length_s": round(float(np.median(L)) / fps, 2) if len(L) else None,
            "length_of_the_id_of_an_average_box_s": round(float((L * L).sum() / tot) / fps, 2)}


def id_teams(seqs: dict, model, min_margin: float = 0.3, min_rows: int = 6) -> dict:
    """{chain id: group} from the median colour of ALL boxes of the id under a fitted team model, kept only at or above
    min_margin. The same labelling for every system: an id that joins two kits gets one label for all its boxes."""
    return {c: g for c, (g, m) in ((c, window_team(v[2], model, min_rows)) for c, v in seqs.items()) if g is not None and m >= min_margin}


def over_cap(tl: list, chain: dict | None = None, cap: int = 5, of_chain: dict | None = None) -> dict:
    """Share of the frames with a box in which more than `cap` ids of one team are seen at once. With chain, a tracklet
    without a confident team takes the team of its chain (a wrong link can then put a sixth player into a team); with
    of_chain = {chain id: group} as well, every tracklet takes that label of its chain and nothing else."""
    team = {x.tid: x.team for x in tl}
    if of_chain is not None:
        team = {x.tid: of_chain.get(chain[x.tid]) for x in tl}
    elif chain is not None:
        of = {}
        for x in tl:
            if x.team:
                of.setdefault(chain[x.tid], x.team)
        team = {x.tid: x.team or of.get(chain[x.tid]) for x in tl}
    T = max((int(x.frames[-1]) for x in tl), default=-1) + 1; n = {t: np.zeros(T, int) for t in CAPPED}; any_box = np.zeros(T, bool); boxes = lab = 0
    for x in tl:
        any_box[x.frames] = True; boxes += len(x.frames)
        if team[x.tid] in n:
            n[team[x.tid]][x.frames] += 1; lab += len(x.frames)
    k = int(any_box.sum()); e = int(((n["team_a"] > cap) | (n["team_b"] > cap))[any_box].sum()) if k else 0
    return {"frames_with_a_box": k, "share_of_boxes_with_a_team_of_five": round(lab / boxes, 4) if boxes else None,
            **{t: round(float((n[t][any_box] > cap).mean()), 4) if k else None for t in CAPPED}, "either_team": share_of(e, k),
            "most_of_one_team_in_a_frame": int(max(n["team_a"].max(), n["team_b"].max())) if T else None}


def same_join(tl_a: list, chain_a: dict, seqs_b: dict, kinds: tuple, min_iou: float = 0.5, look: int = 5) -> dict:
    """Do two systems agree on a join? For every join of the given kinds in system B (its chain sequences), the boxes
    just before and just after it are looked up in system A (same frame, IoU at least min_iou; the id most often met
    over up to `look` boxes on each side): the same A id on both sides means A made that join too."""
    at = collections.defaultdict(list)
    for x in tl_a:
        for f, b in zip(x.frames.tolist(), x.boxes):
            at[f].append((chain_a[x.tid], b))

    def who(fr, bx, idx):
        got = collections.Counter()
        for i in idx:
            L = at.get(int(fr[i]), [])
            if L:
                iou = iou_matrix(bx[i][None], np.array([b for _, b in L]))[0]; j = int(iou.argmax())
                if iou[j] >= min_iou:
                    got[L[j][0]] += 1
        return got.most_common(1)[0][0] if got else None
    out = collections.Counter()
    for fr, bx, _, kd, _ in seqs_b.values():
        at_j = [i for i in range(len(kd)) if kd[i]]; edge = [-1] + at_j + [len(fr) - 1]
        for k, i in enumerate(at_j):
            if kd[i] in kinds:
                a, b = who(fr, bx, range(max(edge[k] + 1, i - look + 1), i + 1)), who(fr, bx, range(i + 1, min(edge[k + 2] + 1, i + 1 + look)))
                out["joins"] += 1; out["not_found_in_the_other_system"] += a is None or b is None; out["same_id_in_the_other_system"] += a is not None and a == b
    n = out["joins"]; found = n - out["not_found_in_the_other_system"]
    return {"joins": n, "both_sides_found_in_the_other_system": found, "the_other_system_has_one_id_there": share_of(out["same_id_in_the_other_system"], found)}


def three_way(p1: dict, v2: dict, cams: list, teams_p1: dict, teams_v2: dict, Hinv: dict | None, R: Rules, clip: str, lab_p1: dict | None = None,
              lab_v2: dict | None = None, model=None, revived: frozenset = frozenset(), min_margin: float = 0.3, gaps: tuple = (15, 30, 60)) -> dict:
    """The second step of decision record 03 on the detection cache: tracker v2 with online revival, pass 1 alone
    (the same tracker, revival off) and pass 1 plus offline linking under the hard rules, each described and audited
    by the same code. No identity labels: nothing here is IDF1, AssA, purity or a true wrong-link share."""
    C, cuts = cam_chain(cams); own = lambda tl: {x.tid: x.tid for x in tl}
    tv, _ = split_tracklets(v2, C, cuts, R, False, teams_v2, Hinv); tp, _ = split_tracklets(p1, C, cuts, R, False, teams_p1, Hinv)
    ts, why = split_tracklets(p1, C, cuts, R, True, teams_p1, Hinv); res, res_s = link(tp, C, R), link(ts, C, R)
    seen_p, seen_v = cap_state(tp, R)[0], cap_state(tv, R)[0]
    sq = {"tracker_v2_with_online_revival": chain_sequences(tv, own(tv), lab_v2, revived), "pass_1_alone": chain_sequences(tp, own(tp), lab_p1),
          "pass_1_plus_offline_linking": chain_sequences(tp, res["chain"], lab_p1), "pass_1_cut_at_overlaps_plus_offline_linking": chain_sequences(ts, res_s["chain"], lab_p1)}
    sysm = {"tracker_v2_with_online_revival": (tv, own(tv), seen_v, len(v2)), "pass_1_alone": (tp, own(tp), seen_p, len(p1)),
            "pass_1_plus_offline_linking": (tp, res["chain"], seen_p, None), "pass_1_cut_at_overlaps_plus_offline_linking": (ts, res_s["chain"], cap_state(ts, R)[0], None)}
    out = {"note": "Second step of decision record 03 on the detection cache of one TRAINING clip. Truth-free: no identity labels exist, so IDF1, AssA, purity and the "
                   "true wrong-link share are NOT reportable and nothing here is validated. Fewer ids is not better by itself: a wrong join also removes an id. "
                   "Speed and colour flags are evidence against a join, not proof, and their no-join control shows what they flag where nothing was joined. "
                   "Offline links pass the speed rule (with slack) and the team rule by construction; their flags are judged by the no-slack speed and by the "
                   "colour windows. The colour windows are NOT independent of the team rule: both read the same cached torso colour under the same team model, "
                   "so the team rule has already removed most links whose colour changes (see links_a_rule_would_have_refused_when_it_is_switched_off) and the "
                   "colour flag favours the offline links by construction. The more-than-5 count mixes wrong team labels with wrong joins and grows with the "
                   "share of boxes that carry a label (it is lowest for pass 1 alone, which joins nothing and labels the fewest boxes), so a lower count for "
                   "one joining method is weak evidence at most. Teams are unsupervised and unvalidated; one team model, fitted on the pass-1 tracks, labels the "
                   "colour windows of every system, the ids of every system in the more-than-5 count and (unless a team file is given for them) the online tracks. The 15-frame gap limit was chosen in the first step with "
                   "the cut test on this same clip (older tracks); nothing else is tuned and nothing is fitted here. The cut test draws its cuts at random: "
                   "5 draws give few cuts and the count moves from draw to draw, so the 40-draw entry is the steadier one (the same long tracklets are cut "
                   "again in every draw, so its interval is still too narrow). Intervals are 95 percent Wilson intervals that "
                   "treat joins (or frames, or cuts) as independent, which they are not within one clip. Aggregates only.",
           "clip": clip, "frames": len(cams), "registered_frame_share": round(sum(f in (Hinv or {}) for f, _ in cams) / max(len(cams), 1), 3),
           "settings": {"fps": R.fps, "max_gap_frames": R.max_gap, "max_speed_m_s": R.max_speed, "slack_m": R.slack_m, "body_height_m_for_reach": R.body_m, "per_team_cap": R.cap,
                        "cap_premise_tolerance": R.cap_tol, "team_used_at_or_above_margin": min_margin, "colour_window_boxes": 10},
           "systems": {}}
    for name, (tl, ch, seen, raw) in sysm.items():
        boxes = sum(len(x.frames) for x in tl)
        out["systems"][name] = {"ids_as_numbered_by_the_tracker": raw, "ids_counted_per_shot": fragmentation(tl, ch, R.fps),
                                "share_of_boxes_on_a_tracklet_with_a_confident_team": round(sum(len(x.frames) for x in tl if x.team) / max(boxes, 1), 4),
                                "joins_audited": audit_joins(sq[name], Hinv, R, model, seen, min_margin=min_margin),
                                "more_than_5_of_a_team_at_once": {
                                    "every_id_labelled_by_its_own_median_colour": over_cap(tl, ch, R.cap, id_teams(sq[name], model, min_margin)) if model is not None else None,
                                    "teams_of_the_tracklets_as_the_linker_used_them": over_cap(tl, None, R.cap),
                                    "team_of_the_chain_given_to_its_tracklets_without_one": over_cap(tl, ch, R.cap)}}
    out["pass_1_cut_at_overlaps"] = {"cuts_by_reason": why, "tracklets": len(ts)}
    off = lambda r: {rule: len(link(tp, C, dataclasses.replace(R, use=R.use - {rule}))["links"]) for rule in ("team", "speed", "reach", "cap", "forced")}
    out["pass_2_on_pass_1"] = {**link_summary(tp, res), "cap_rule": {"used_for_shot_team_pairs": len(res["cap_rule_used_for"]), "of_shot_team_pairs": len(CAPPED) * len({x.shot for x in tp}),
                                                                   "share_of_frames_with_more_than_cap_seen": res["frames_over_cap"]},
                               "links_if_one_rule_is_switched_off": off(R), "refused_because_the_chains_carry_two_teams": res["funnel"].get("refused_team_through_chain", 0)}
    out["pass_2_on_pass_1_cut_at_overlaps"] = link_summary(ts, res_s)
    out["links_a_rule_would_have_refused_when_it_is_switched_off"] = {}
    for rule in ("speed", "team", "cap"):
        L = link(tp, C, dataclasses.replace(R, use=R.use - {rule}))["links"]
        out["links_a_rule_would_have_refused_when_it_is_switched_off"][rule] = share_of(sum(rule in l[6] for l in L), len(L))
    out["do_the_two_methods_make_the_same_joins"] = {
        "offline_links_of_pass_2_looked_up_in_tracker_v2": same_join(tv, own(tv), sq["pass_1_plus_offline_linking"], ("offline_link",)),
        "online_revivals_of_tracker_v2_looked_up_in_pass_1_plus_linking": same_join(tp, res["chain"], sq["tracker_v2_with_online_revival"], ("online_revival",)),
        "online_revivals_of_tracker_v2_looked_up_in_pass_1_alone": same_join(tp, own(tp), sq["tracker_v2_with_online_revival"], ("online_revival",))}
    cuts_of = lambda tl, **kw: {f"max_gap_{m}_frames": {f"cut_of_{g}_frames": cut_test(tl, C, dataclasses.replace(R, max_gap=m), g, counts=True, **kw) for g in sorted({max(m // 2, 1), m})}
                                for m in gaps}
    out["cut_test"] = {"meaning": "long tracklets are cut on purpose away from occlusions, pass 2 runs, and each cut is relinked to its own other half, to something else "
                                  "(a wrong relink) or left open; optimistic, because real breaks happen at occlusions",
                       "on_pass_1_tracklets_cut_inside_a_stretch_without_missing_frames": cuts_of(tp, runs=True),
                       "on_pass_1_tracklets_at_the_gap_limit_in_use_40_draws": cut_test(tp, C, R, R.max_gap, seeds=40, counts=True, runs=True),
                       "on_pass_1_tracklets_that_miss_no_frame_at_all": cuts_of(tp),
                       "on_pass_1_cut_at_overlaps_as_in_the_first_step": cuts_of(ts)}
    whatever = link(tp, C, dataclasses.replace(R, cap_tol=1.0))  # the cap rule used although its premise fails: what the premise check switches off
    out["pass_2_on_pass_1"]["if_the_cap_rule_is_used_whatever_its_premise"] = {
        "links": len(whatever["links"]), "links_forced_by_5_per_team": sum(l[2] == "forced" for l in whatever["links"]), "candidate_pairs_broken_by_cap": whatever["funnel"].get("broken_cap", 0)}
    out["pass_2_on_pass_1"]["links_if_slack_m"] = {str(v): len(link(tp, C, dataclasses.replace(R, slack_m=v))["links"]) for v in (0.0, 0.5, 1.0, 2.0)}
    out["if_max_gap_frames"] = {}
    for m in gaps:
        Rm = dataclasses.replace(R, max_gap=m); rm = link(tp, C, Rm)
        a = audit_joins(chain_sequences(tp, rm["chain"], lab_p1), Hinv, Rm, model, seen_p, min_margin=min_margin).get("offline_link", {"joins": 0})
        out["if_max_gap_frames"][str(m)] = {"links": len(rm["links"]), "ids_counted_per_shot": id_counts(tp, rm["chain"])["ids"], "offline_links_audited": a}
    return out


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


# ---- confirmation on a second clip: the headlines of the three-way file read by fixed rules ---------------------------

ON, OFF = "tracker_v2_with_online_revival", "pass_1_plus_offline_linking"
JOIN_FLAGS = ("over_max_speed_no_slack_among_both_ends_registered", "colour_changes_group_among_confident_on_both_sides", "five_others_of_the_team_seen_in_the_gap_among_checkable")
RECORD_WRONG_RELINKS = 0.03  # decision record 03: at most 3 percent wrong relinks in the cut test
CONFIRM_RULES = ("Reading rules of the confirmation, written before the confirmation clip's results were read (the two id counts of that clip were already "
                 "on the board from a private rerun); conventions, not fitted values. Offline linking CLEARLY BEATS online revival only when all three hold: "
                 "it leaves fewer ids counted per shot; on at least one of the three flags of the audited joins (implied speed over the limit without slack, "
                 "kit colour changes group, five others of the team seen in the gap) the 95% interval of the offline links lies wholly below that of the "
                 "online revivals; on none of them the online interval lies wholly below the offline one. The headline 'does not clearly beat' holds when "
                 "that is not the case. The cut-test headline holds when the wrong share of the relinks made at the gap limit in use (40 draws) is above "
                 "the record's 3 percent. No id count is thresholded: fewer ids is not better by itself. Nothing in the analysis depends on these rules.")
REVIEW_RULES = ("Added in review AFTER the confirmation clip had been read, so not blind; they add caveats and change no verdict. (1) The cut test's interval "
                "treats every cut of the 40 draws as independent, but the same long tracklets are cut again in every draw: the interval is also given with "
                "every long tracklet counted once (the same share on as many units as there are long tracklets), and only that one is used to say whether "
                "the share lies clearly above the record's limit. (2) Where more than five of a team are seen in more than the linker's own tolerance of "
                "frames, the team groups are not two teams of five there, and the flag 'five others of the team seen in the gap', the colour flag and the "
                "more-than-5 count say little about joins: this is listed under cautions.")


def id_headlines(res: dict) -> dict:
    """The two identity headlines of round three as yes/no readings of ONE three-way file, by the rules of CONFIRM_RULES,
    with the numbers they rest on and, per measure, which of the two joining methods has the lower value."""
    on, off = res["systems"][ON], res["systems"][OFF]; ja, jb = on["joins_audited"].get("online_revival", {}), off["joins_audited"].get("offline_link", {})
    ids = {"online_revival": on["ids_counted_per_shot"]["ids"], "offline_linking": off["ids_counted_per_shot"]["ids"], "pass_1_alone": res["systems"]["pass_1_alone"]["ids_counted_per_shot"]["ids"]}
    flags = {}
    for name in JOIN_FLAGS:
        a, b = ja.get(name) or {"n": 0}, jb.get(name) or {"n": 0}
        if not a["n"] or not b["n"]:
            flags[name] = {"online_revival": a if a["n"] else None, "offline_link": b if b["n"] else None, "reading": "not checkable"}
            continue
        flags[name] = {"online_revival": a, "offline_link": b, "reading": "offline clearly lower" if b["interval_95"][1] < a["interval_95"][0] else
                       "online clearly lower" if a["interval_95"][1] < b["interval_95"][0] else "intervals overlap"}
    readings = [f["reading"] for f in flags.values()]
    clearly = bool(ids["offline_linking"] < ids["online_revival"] and "offline clearly lower" in readings and "online clearly lower" not in readings)
    cap = lambda s: ((s["more_than_5_of_a_team_at_once"].get("every_id_labelled_by_its_own_median_colour") or {}).get("either_team") or {}).get("share")
    pair = lambda f: {"online_revival": f(on), "offline_linking": f(off)}
    measures = {"ids_counted_per_shot": pair(lambda s: s["ids_counted_per_shot"]["ids"]),
                "share_of_boxes_in_ids_of_5_s_or_more": pair(lambda s: s["ids_counted_per_shot"]["share_of_boxes_in_ids_of_5_s_or_more"]),
                "length_of_the_id_of_an_average_box_s": pair(lambda s: s["ids_counted_per_shot"]["length_of_the_id_of_an_average_box_s"]),
                "share_of_frames_with_more_than_5_of_a_team": pair(cap),
                **{f"joins_flagged|{n}": {"online_revival": f["online_revival"]["share"] if f["online_revival"] else None, "offline_linking": f["offline_link"]["share"] if f["offline_link"] else None}
                   for n, f in flags.items()}}
    for m in measures.values():
        x, y = m["online_revival"], m["offline_linking"]
        m["lower"] = None if x is None or y is None else "offline_linking" if y < x else "online_revival" if x < y else "equal"
    entry = res.get("cut_test", {}).get("on_pass_1_tracklets_at_the_gap_limit_in_use_40_draws") or {}; cut = entry.get("wrong_share_of_the_relinks_made") or {"n": 0}
    units = min(int(entry.get("long_tracklets_that_can_be_cut") or 0), cut["n"])  # every long tracklet once: the draws cut the same tracklets again and again
    once = team_assign().wilson(int(round(cut["share"] * units)), units) if cut["n"] and units else None
    return {"offline_linking_does_not_clearly_beat_online_revival": {
                "parts": {"does_not_clearly_beat": not clearly},
                "numbers": {"ids_counted_per_shot": ids, "joins": {"online_revival": ja.get("joins", 0), "offline_link": jb.get("joins", 0)}, "flags_of_the_audited_joins": flags, "measures": measures}},
            "wrong_relinks_at_the_gap_limit_above_the_record": {
                "parts": {"above_3_percent": bool(cut["share"] > RECORD_WRONG_RELINKS) if cut["n"] else None},
                "numbers": {"max_gap_frames": res["settings"]["max_gap_frames"], "wrong_share_of_the_relinks_made_cuts_taken_as_independent": cut if cut["n"] else None, "record_limit": RECORD_WRONG_RELINKS,
                            "long_tracklets_that_can_be_cut": entry.get("long_tracklets_that_can_be_cut"), "draws": entry.get("draws"),
                            "interval_95_with_every_long_tracklet_counted_once": once,
                            "clearly_above_the_limit": bool(once[0] > RECORD_WRONG_RELINKS) if once else None}}}


def cap_premise(res: dict) -> dict:
    """How often more than the cap of one team is seen, as the linker counted it on the pass-1 tracklets, against its own tolerance."""
    seen = ((res.get("pass_2_on_pass_1") or {}).get("cap_rule") or {}).get("share_of_frames_with_more_than_cap_seen") or {}
    tol = (res.get("settings") or {}).get("cap_premise_tolerance")
    return {"share_of_frames_with_more_than_cap_seen": seen, "tolerance": tol, "holds_for_both_teams": bool(seen and tol is not None and max(seen.values()) <= tol) if seen else None}


def clip_games(text) -> set:
    """Game codes (G30, ...) named in a clip description."""
    return set(re.findall(r"G\d\d", str(text)))


def verdict_of(ref_parts: dict, new_parts: dict) -> str:
    """One word for a headline. It can only confirm what held on the reference clip by the same rule."""
    if any(v is None for v in new_parts.values()):
        return "cannot be read on this clip"
    if not all(ref_parts.get(k) for k in new_parts):
        return "cannot be read: the rule does not give the headline on the reference clip"
    held = sum(bool(v) for v in new_parts.values())
    return "confirms" if held == len(new_parts) else "confirms in part" if held else "does not confirm"


def id_confirmation(ref: dict, new: dict, ref_name: str = "reference", new_name: str = "confirmation") -> dict:
    """Does the three-way file `new` confirm the headlines of the three-way file `ref`? The same rules read both and
    both readings are kept. where_the_clips_differ lists every measure on which the method with the lower value is not
    the same on the two clips. Truth-free, like the files: 'confirms' is the same reading twice, not a validated result."""
    if "confirmation" in ref:
        raise ValueError(f"the reference file is itself a confirmation (of {ref['confirmation'].get('reference_clip')}): the reference must be the fitting clip's own three-way file")
    ga, gb = clip_games(ref.get("clip")), clip_games(new.get("clip"))
    if ga and gb and ga & gb:
        raise ValueError(f"the reference file and this run are both of {sorted(ga & gb)}: a clip cannot confirm its own headlines")
    for name, games, what in ((ref_name, ga, "reference"), (new_name, gb, "confirmation")):
        if games and re.fullmatch(r"G\d\d", name) and name not in games:
            raise ValueError(f"the {what} clip is called {name} but its file says {sorted(games)}")
    a, b = id_headlines(ref), id_headlines(new)
    out = {"reference_clip": ref_name, "clip": new_name, "rules": CONFIRM_RULES, "rules_added_in_review": REVIEW_RULES,
           "headlines": {k: {"verdict": verdict_of(a[k]["parts"], b[k]["parts"]), new_name: b[k], ref_name: a[k]} for k in a}}
    ma, mb = (h["offline_linking_does_not_clearly_beat_online_revival"]["numbers"]["measures"] for h in (a, b))
    out["where_the_clips_differ"] = [{"measure": k, ref_name: ma[k], new_name: mb[k]} for k in ma if ma[k]["lower"] != mb[k]["lower"]]
    out["cautions"] = []
    for name, r, h in ((ref_name, ref, a), (new_name, new, b)):
        cp = cap_premise(r); c = h["wrong_relinks_at_the_gap_limit_above_the_record"]["numbers"]
        if cp["holds_for_both_teams"] is False:
            seen = ", ".join(f"{100 * v:.1f}% ({t})" for t, v in sorted(cp["share_of_frames_with_more_than_cap_seen"].items()))
            out["cautions"].append(f"{name}: more than {r['settings'].get('per_team_cap', 5)} of a team are seen in {seen} of the frames (the linker's tolerance "
                                   f"is {100 * cp['tolerance']:g}%), so the groups are not two teams of five there: the flag 'five others of the team seen in the gap', the colour flag and "
                                   "the more-than-5 count say little about joins on this clip")
        if c["clearly_above_the_limit"] is False and h["wrong_relinks_at_the_gap_limit_above_the_record"]["parts"]["above_3_percent"]:
            out["cautions"].append(f"{name}: the wrong share of the cut test is above the record's limit as a point value, but with every long tracklet counted once "
                                   f"({c['long_tracklets_that_can_be_cut']} tracklets, cut again in each of {c['draws']} draws) its 95% interval is {c['interval_95_with_every_long_tracklet_counted_once']}, "
                                   "which includes the limit: 'above 3 percent' is a tendency on this clip, not a finding")
    out["note"] = (f"Settings, rules and thresholds are those of the {ref_name} run; nothing was chosen on {new_name}. No identity labels on either clip. "
                   "For the flags a lower share is the better direction; for the share of boxes in long ids and the id length a higher value is, "
                   "and fewer ids is not better by itself. One clip each, one game each.")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracks", default=""); ap.add_argument("--dets", default=""); ap.add_argument("--out", required=True)
    ap.add_argument("--teams", default=""); ap.add_argument("--reg", default=""); ap.add_argument("--no-split", action="store_true")
    ap.add_argument("--cut-iou", type=float, default=0.3); ap.add_argument("--resume-iou", type=float, default=0.25); ap.add_argument("--max-gap", type=int, default=15); ap.add_argument("--max-speed", type=float, default=10.0)
    ap.add_argument("--slack", type=float, default=1.0); ap.add_argument("--ignore-floor", action="store_true", help="with --dets: track persons the floor filter dropped too")
    ap.add_argument("--team-margin", type=float, default=0.3); ap.add_argument("--agg", default=""); ap.add_argument("--clip", default="")
    ap.add_argument("--three-way", default="", help="write the truth-free comparison of the online tracker, pass 1 and pass 1 plus pass 2 here (aggregates)")
    ap.add_argument("--online-tracks", default="", help="with --three-way: tracks of the tracker with online revival on the same detections")
    ap.add_argument("--online-teams", default=""); ap.add_argument("--online-detail", default="", help="its m0_track detail file (revival_log)")
    ap.add_argument("--colour-dets", default="", help="with --three-way: the detection cache, for the kit colour before and after every join")
    ap.add_argument("--confirm-of", default="", help="with --three-way: the three-way file of the fitting clip; adds the confirms / does not confirm reading of its headlines")
    ap.add_argument("--confirm-names", default="G30,G31", help="with --confirm-of: short names of the fitting clip and of this clip")
    a = ap.parse_args()
    if a.confirm_of and not a.three_way:
        ap.error("--confirm-of needs --three-way")
    if bool(a.tracks) == bool(a.dets):
        ap.error("give exactly one of --tracks and --dets")
    if a.three_way and not (a.tracks and a.online_tracks):
        ap.error("--three-way needs --tracks (pass 1) and --online-tracks")
    if a.agg or a.three_way:
        refuse_other_games(a.tracks, a.dets, a.teams, a.reg, a.online_tracks, a.online_teams, a.online_detail, a.colour_dets, a.confirm_of)
    os.makedirs(a.out, exist_ok=True); teams = {}
    if a.tracks:
        rows, cams = read_tracks(a.tracks)
    else:
        rows, cams, lab = pass1(load_dets(a.dets), not a.ignore_floor); teams = team_groups(lab, min_margin=a.team_margin)
    if a.teams:
        teams = read_teams(a.teams, a.team_margin)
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
    if a.three_way:
        v2, _ = read_tracks(a.online_tracks); lab_p1 = lab_v2 = model = None; online_teams = {}
        if a.colour_dets:  # the team model is fitted on the pass-1 tracks and labels the colour windows of every system
            ta = team_assign(); cache = load_dets(a.colour_dets); lab_p1, lab_v2 = lab_lookup(rows, cache), lab_lookup(v2, cache); per = collections.defaultdict(list)
            for (t, _), row in lab_p1.items():
                per[t].append(row)
            _, X, w, _ = ta.track_features(per); model = ta.fit_teams(X.round(3), w)
            if not a.online_teams:  # the online tracks get their teams from the same model, at the same margin, not from a clustering of their own
                per = collections.defaultdict(list)
                for (t, _), row in lab_v2.items():
                    per[t].append(row)
                ids2, X2, _, _ = ta.track_features(per); g2, m2 = ta.apply_teams(model, X2.round(3))
                online_teams = {t: g for t, g, m in zip(ids2, g2, m2) if g in ta.GROUPS and m >= a.team_margin}
        revived = frozenset((int(t), int(f)) for f, t, _ in json.load(open(a.online_detail))["revival_log"]) if a.online_detail else frozenset()
        tw = three_way(rows, v2, cams, teams, read_teams(a.online_teams, a.team_margin) if a.online_teams else online_teams, Hinv, R, a.clip, lab_p1, lab_v2, model, revived, a.team_margin)
        if a.confirm_of:  # a second clip: the gap limit was not chosen on it, and the headlines of the first clip are read on it
            names = [n.strip() for n in a.confirm_names.split(",")]
            if len(names) != 2 or not all(names) or names[0] == names[1]:
                ap.error("--confirm-names takes two different names: FITTING,THIS")
            ref_name, new_name = names
            tw["note"] = tw["note"].replace("with the cut test on this same clip (older tracks)", f"with the cut test on training clip {ref_name} (older tracks), not on this clip")
            tw["confirmation"] = id_confirmation(json.load(open(a.confirm_of)), tw, ref_name, new_name)
        json.dump(tw, open(a.three_way, "w"), indent=1)


if __name__ == "__main__":
    main()
