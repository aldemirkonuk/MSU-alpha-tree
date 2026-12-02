"""Reference identity assigner for config/identity_pack.yaml (spec tooling, not the production tracker).

Pipeline (each step is a section of the YAML):
  detections (no ids, with cue observations)
    -> tracklets   motion-only linking with the pair-swap, merge, jump, contested-detection and edge-band tests
                   (purity is measured by metrics.chain_purity, not guaranteed by construction)
    -> chains      one chain per clean tracklet; a start in reach of ended tracklets gets their mixture prior
                   (a continuation is re-confirmed by its own cues, never inherited)
    -> evidence    tempered cue log-likelihoods per detection and roster player
    -> solve       per frame and team, the exact joint label posterior under one-person-one-label,
                   with the identity state machine (lock, hold, re-confirm, alarm, release),
                   live (evidence so far) and offline (whole chain, change-point splits).
                   The world is open (0.2.0): a NOT IN THE LINEUP label in every team problem, own-cue support and
                   the twin rule over the whole roster, LINEUP CONFLICT, KIT FIT, BOUNDARY, HELD, WINDOW ALARM (live)
                   and WINDOW CHECK (offline)
Every numeric parameter is read from the YAML at import (single source of truth).
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml
from scipy.optimize import linear_sum_assignment

ROOT = Path(__file__).resolve().parents[3]
SPEC_PATH = ROOT / "config" / "identity_pack.yaml"

HOLD = -1
OFFICIAL = 2  # class index of officials / other people


# --------------------------------------------------------------------------------------
# Spec
# --------------------------------------------------------------------------------------
def load_spec(path=SPEC_PATH):
    return yaml.safe_load(Path(path).read_text())


def param_blocks(spec):
    """Yield (owner, params dict) for every params block in the spec."""
    for c in spec["cues"]:
        yield f"cues.{c['id']}", c.get("params") or {}
    for sec in ("cue_common", "tracklets", "chains", "assignment", "swap_catch", "confidence_and_abstention", "harness"):
        yield sec, spec[sec].get("params") or {}


def flat_params(spec):
    out = {}
    for owner, block in param_blocks(spec):
        for k, v in block.items():
            if k in out:
                raise ValueError(f"duplicate param name {k} ({owner})")
            out[k] = v["value"]
    return out


SPEC = load_spec()
P = flat_params(SPEC)


def frames(seconds, dt):
    return int(round(seconds / dt))


# --------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------
@dataclass
class Dets:
    """Detections of one game, sorted by frame. Cue arrays hold NaN / -1 where not observed."""
    dt: float
    n_frames: int
    frame: np.ndarray            # (D,) int
    xy: np.ndarray               # (D, 2) metres
    src: np.ndarray              # (D,) true person (roster index; -1 - k for official k) - harness truth only
    nocue: np.ndarray            # (D,) bool: merged or occluded box, no cue observations
    cls_obs: np.ndarray          # (D,) int: 0 / 1 team, 2 official, -1 none
    jersey: np.ndarray           # (D,) int code (see jersey_code), -1 none
    emb: np.ndarray | None       # (D, E) appearance sample or NaN
    height: np.ndarray | None    # (D,) height sample or NaN
    gait: np.ndarray | None      # (D, G) gait sample or NaN
    cut: np.ndarray              # (F,) bool: first frame after a camera cut / gap
    fov: np.ndarray              # (F, 2) x-range of the field of view (metres)
    fstart: np.ndarray = field(default=None)  # (F + 1,) offsets into the detection arrays

    def __post_init__(self):
        if self.fstart is None:
            self.fstart = np.searchsorted(self.frame, np.arange(self.n_frames + 1))

    @property
    def n(self):
        return len(self.frame)


@dataclass
class Game:
    """What the assigner knows: the reference pack and the lineup feed."""
    team: np.ndarray             # (N,) 0 / 1
    jersey: list                 # (N,) jersey number strings
    height_ref: np.ndarray       # (N,) m
    template: np.ndarray | None  # (N, E)
    gait_ref: np.ndarray | None  # (N, G)
    cand: np.ndarray             # (F, N) bool: candidate labels per frame (lineup, widened in substitution windows)

    @property
    def n(self):
        return len(self.team)


# --------------------------------------------------------------------------------------
# Jersey numbers
# --------------------------------------------------------------------------------------
NUMBERS = ["00"] + [str(i) for i in range(100)]
NUM_INDEX = {s: i for i, s in enumerate(NUMBERS)}
PARTIAL0 = 1000  # code of a partial read of digit d = PARTIAL0 + d
CONFUSABLE_DIGITS = {"1": "74", "7": "1", "3": "8", "8": "360", "6": "85", "5": "6", "0": "8", "4": "1"}


def confusables(num: str):
    """Numbers one confusable-digit substitution away from num (OCR shape pairs)."""
    out = set()
    for i, ch in enumerate(num):
        for alt in CONFUSABLE_DIGITS.get(ch, ""):
            cand = num[:i] + alt + num[i + 1:]
            if cand in NUM_INDEX and cand != num:
                out.add(cand)
    return sorted(out)


def jersey_code_full(num: str) -> int:
    return NUM_INDEX[num]


def truncations(num: str):
    """One-digit numbers a two-digit number reads as when one of its digits is hidden (TRUNCATION, YAML jersey model)."""
    return sorted(set(num)) if len(num) == 2 else []


def read_group(code: int, roster_numbers):
    """Roster players a read cannot tell apart when it repeats (REPEATED READ, YAML jersey model): the wearer of the
    read number, the numbers one shape-confusable digit away from it, and for a one-digit read every two-digit number
    that contains the digit; for a partial digit every number that contains it."""
    if code >= PARTIAL0:
        dgt = str(code - PARTIAL0)
        return [p for p, n in enumerate(roster_numbers) if dgt in n]
    r = NUMBERS[code]
    return [p for p, n in enumerate(roster_numbers) if n == r or r in confusables(n) or r in truncations(n)]


def jersey_ll_table(roster_numbers, e_ocr, share, e_partial, e_trunc=0.0):
    """LL[code, p] for every full code (0..100) and partial code (1000..1009), roster players p.

    TRUNCATION: a two-digit number n read as a full one-digit number d (one digit hidden) has P(d | n) = e_trunc /
    |digits(n)| for each digit d of n, and P(n | n) = 1 - e_ocr - e_trunc."""
    n = len(roster_numbers)
    full = np.zeros((len(NUMBERS), n))
    part = np.zeros((10, n))
    for p, num in enumerate(roster_numbers):
        conf = confusables(num)
        trunc = truncations(num) if e_trunc > 0 else []
        n_other = len(NUMBERS) - 1 - len(conf) - len(trunc)
        for i, r in enumerate(NUMBERS):
            if r == num:
                full[i, p] = 1 - e_ocr - (e_trunc if trunc else 0.0)
            elif r in trunc:
                full[i, p] = e_trunc / len(trunc)
            elif r in conf:
                full[i, p] = e_ocr * share / len(conf)
            else:
                full[i, p] = e_ocr * (1 - share if conf else 1.0) / n_other
        digits = set(num)
        for d in range(10):
            part[d, p] = (1 - e_ocr) / len(digits) if str(d) in digits else e_partial
    return np.log(full), np.log(part)


# --------------------------------------------------------------------------------------
# Tracklets (YAML tracklets)
# --------------------------------------------------------------------------------------
@dataclass
class Tracklet:
    tid: int
    start: int
    dets: list
    end: int = -1
    reason: str = ""
    enc: list = field(default_factory=list)  # frames with another track within encounter_m
    amb: bool = False                         # an encounter segment (identity unknown inside; never labelled)
    group: int = -1                           # encounter group of an amb segment
    parents: list | None = None               # explicit parents (clean tracklet leaving an encounter group)


_STATS = {"pair_or_merge": 0, "newcomer": 0, "lead_guard": 0, "contested": 0, "jump": 0, "solo_nocue": 0, "edge_band": 0,
          "unresolved_wait": 0, "unmatched_dets": 0, "unmatched_tracks": 0}


class _Groups:
    """Union-find of encounter groups; each root holds the clean tracklets (identities) that entered it."""

    def __init__(self):
        self.parent, self.entering, self.left = [], [], []

    def new(self, tids):
        self.parent.append(len(self.parent))
        self.entering.append(set(tids))
        self.left.append(0)
        return len(self.parent) - 1

    def root(self, g):
        while self.parent[g] != g:
            self.parent[g] = self.parent[self.parent[g]]
            g = self.parent[g]
        return g

    def union(self, a, b):
        ra, rb = self.root(a), self.root(b)
        if ra != rb:
            self.parent[rb] = ra
            self.entering[ra] |= self.entering[rb]
            self.left[ra] += self.left[rb]
        return ra

    def members(self, g):
        return sorted(self.entering[self.root(g)])

    def leave(self, g):
        self.left[self.root(g)] += 1

    def resolved(self, g, n_live):
        """UNRESOLVED GROUP: as many tracks (live in the group or already out of it) as identities that entered."""
        r = self.root(g)
        return n_live + self.left[r] >= len(self.entering[r])


def _near_fov_edge(x, fov_row, edge):
    return (x - fov_row[0] < edge) or (fov_row[1] - x < edge)


def build_tracklets(d: Dets, sigma_p: float, mode: str = "pure", prm=None, cues=("team",)):
    """Motion-only tracklets.

    mode 'pure' (YAML tracklets): a track that fails the pair-swap test, meets a merged / no-cue box, loses its
    detection next to another track of any class (OPP GUARD) or is matched inside the edge band enters an
    encounter group: its clean tracklet ends and an amb segment continues the motion; when it has passed every
    test for clear_s (unresolved_clear_s while a member of its group is still hidden) it leaves the group as a
    new clean tracklet whose parents are all identities that entered the group (none after the edge band).
    No coasting.
    mode 'naive': a standard tracker - Hungarian through everything, coasting up to link_window_s.
    Returns (tracklets, det -> tracklet, groups).
    """
    prm = prm or P
    dt = d.dt
    sig0 = max(math.sqrt(2.0) * sigma_p, prm["sigma_floor_m"])
    pure = mode == "pure"
    CLb = class_evidence(d, set(cues), prm)  # opponent pairs are resolved by team colour, not cut
    log_pt = math.log(prm["p_team"] / (1 - prm["p_team"]))

    def cls_of(a):
        c = a["cls"]
        srt = np.sort(c)
        return int(np.argmax(c)) if srt[-1] - np.logaddexp(srt[0], srt[1]) >= log_pt else -1

    def opponents(a, b):
        ca, cb = cls_of(a), cls_of(b)
        return ca >= 0 and cb >= 0 and ca != cb
    coast_max = frames(prm["coast_max_s"], dt) if pure else frames(prm["link_window_s"], dt)
    clear_n = max(1, frames(prm["clear_s"], dt))
    unres_n = max(clear_n, frames(prm["unresolved_clear_s"], dt))
    edge_band = prm["edge_band_m"]
    det_trk = np.full(d.n, -1, dtype=np.int64)
    trks: list[Tracklet] = []
    G = _Groups()
    act = []  # dicts: tr, pos, vel, last, clear
    vanished = []  # recently ended tracks (pure): dicts tid, pos, vel, last, group
    W = frames(prm["link_window_s"], dt)

    def new_tracklet(j, f, amb=False, group=-1, parents=None):
        t = Tracklet(len(trks), f, [j] if j is not None else [], amb=amb, group=group, parents=parents)
        trks.append(t)
        if j is not None:
            det_trk[j] = t.tid
        return t

    def finish(t, last, reason, pos=None, a=None):
        if reason == "lost" and pos is not None and _near_fov_edge(pos[0], d.fov[last], prm["fov_edge_m"]):
            reason = "fov_exit"
            if t.amb and t.group >= 0:
                G.leave(t.group)  # he left the frame: his group is not waiting for him (UNRESOLVED GROUP)
        if pure and a is not None and not t.amb and reason in ("lost", "ambiguous", "fov_exit") and t.dets \
                and not _isolated_det(t.dets[-1]):
            # trailing guard: the last clear_s detections before a loss go to an amb segment (a swap made just
            # before the box was lost never reaches a labelled tracklet)
            tail = []
            while t.dets and d.frame[t.dets[-1]] > last - clear_n:
                tail.insert(0, t.dets.pop())
            if tail:
                g_ = a.get("group", -1)
                if g_ < 0:
                    g_ = G.new([t.tid] if t.dets else (t.parents or []))
                    a["group"] = g_
                seg = new_tracklet(None, int(d.frame[tail[0]]), amb=True, group=g_)
                seg.dets = tail
                det_trk[tail] = seg.tid
                seg.end, seg.reason = last, reason
                if reason == "fov_exit":
                    G.leave(g_)
                if t.dets:
                    t.end, t.reason = int(d.frame[t.dets[-1]]), reason
                else:
                    t.end, t.reason = last, "void"
                if reason != "fov_exit":
                    vanished.append({"tid": seg.tid, "pos": a["pos"].copy(), "vel": a["vel"].copy(), "last": last,
                                     "group": g_, "cls": cls_of(a)})
                return
        if pure and reason in ("lost", "ambiguous") and a is not None:
            vanished.append({"tid": t.tid, "pos": a["pos"].copy(), "vel": a["vel"].copy(), "last": last,
                             "group": t.group if t.amb else a.get("group", -1), "cls": cls_of(a)})
        t.end = last
        t.reason = reason

    def _isolated_det(j):
        f_ = d.frame[j]
        lo_, hi_ = d.fstart[f_], d.fstart[f_ + 1]
        oth = [k for k in range(lo_, hi_) if k != j]
        return not oth or np.min(np.hypot(*(d.xy[oth] - d.xy[j]).T)) > prm["isolation_m"]

    def a_tid(i):
        return act[i]["tr"].tid

    def enter_amb(a, f, j_now):
        """Switch track a into an amb segment from frame f (detection j_now joins the segment)."""
        t = a["tr"]
        if t.amb:
            return
        moved = []
        while t.dets and d.frame[t.dets[-1]] >= f - clear_n:  # decision delay: the last clear_s frames go with it
            moved.insert(0, t.dets.pop())
        if j_now is not None and j_now not in moved:
            moved.append(j_now)
        if t.dets:
            finish(t, int(d.frame[t.dets[-1]]), "ambiguous")
            g = G.new([t.tid])
        else:  # empty clean tracklet (started this frame): drop it, inherit its explicit parents
            t.reason, t.end = "void", f
            g = G.new(t.parents or [])
        seg = new_tracklet(None, int(d.frame[moved[0]]) if moved else f, amb=True, group=g)
        seg.dets = moved
        det_trk[moved] = seg.tid
        a["tr"], a["clear"] = seg, 0
        a["cls"] = CLb[moved].sum(0) if moved else np.zeros(3)
        return g

    for f in range(d.n_frames):
        lo, hi = d.fstart[f], d.fstart[f + 1]
        if d.cut[f] and act:
            for a in act:
                finish(a["tr"], a["last"], "cut")
            act = []
        if d.cut[f]:
            vanished.clear()
        vanished[:] = [v for v in vanished if f - v["last"] <= W]
        idx = np.arange(lo, hi)
        T, M = len(act), len(idx)
        matched = {}
        C = None
        if T and M:
            gap = np.array([f - a["last"] for a in act], dtype=float)
            pred = np.array([a["pos"] + a["vel"] * g * dt for a, g in zip(act, gap)])
            sig = sig0 * (1.0 + prm["sigma_gap_growth"] * (gap - 1.0))
            gate = prm["gate_base_m"] * gap + prm["gate_k"] * sig
            C = ((pred[:, None, :] - d.xy[idx][None, :, :]) ** 2).sum(-1)
            feas = C <= gate[:, None] ** 2
            r, c = linear_sum_assignment(np.where(feas, C, 1e9))
            for i, j in zip(r, c):
                if feas[i, j]:
                    matched[i] = j
        elif T:
            gap = np.array([f - a["last"] for a in act], dtype=float)
            pred = np.array([a["pos"] + a["vel"] * g * dt for a, g in zip(act, gap)])
            sig = sig0 * (1.0 + prm["sigma_gap_growth"] * (gap - 1.0))
        bad_pairs, solo_bad, contested, jumped, edged = [], set(), {}, set(), set()
        if pure and T:
            I = np.array(sorted(matched))
            if len(I) > 1:
                J = np.array([matched[i] for i in I])
                Cs = C[np.ix_(I, J)]
                dg = np.diag(Cs)
                s2 = 0.5 * (sig[I][:, None] ** 2 + sig[I][None, :] ** 2)
                llr = (Cs + Cs.T - dg[:, None] - dg[None, :]) / (2 * s2)
                np.fill_diagonal(llr, np.inf)
                for u, v in np.argwhere(np.triu(llr < prm["swap_llr_min"], 1)):
                    iu, iv = int(I[u]), int(I[v])
                    if not opponents(act[iu], act[iv]):
                        bad_pairs.append((iu, iv))
                    else:  # colour veto: a detection whose observed class contradicts its track's class
                        for x in (iu, iv):
                            co = d.cls_obs[idx[matched[x]]]
                            if co >= 0 and co != cls_of(act[x]):
                                bad_pairs.append((iu, iv))
                                break
            for i, jj in matched.items():  # jump test: an innovation no motion noise explains
                if C[i, jj] > (prm["jump_k"] * sig[i]) ** 2 and f - act[i]["last"] == 1:
                    solo_bad.add(i)
                    jumped.add(i)
                # EDGE BAND: next to the frame edge a box can pass to a person who steps in while its own steps out
                if edge_band > 0 and _near_fov_edge(d.xy[idx[jj], 0], d.fov[f], edge_band):
                    solo_bad.add(i)
                    edged.add(i)
                    act[i]["edge"] = True
            for i in range(T):
                nocue_hit = i in matched and d.nocue[idx[matched[i]]]
                if i in matched and not nocue_hit:
                    continue
                rad = prm["merge_base_m"] + prm["merge_k"] * sig[i]
                ref = d.xy[idx[matched[i]]] if i in matched else pred[i]
                dtr = np.hypot(*(pred - ref).T)
                # OPP GUARD: a track that lost its detection fails with every track in the radius, whatever the class
                # (its box may be riding the other person); the colour exemption is kept for no-cue hits only
                near = [int(k) for k in np.where(dtr < rad)[0]
                        if k != i and (i not in matched or not opponents(act[i], act[k]))]
                if near:
                    bad_pairs.extend((i, k) for k in near)
                elif nocue_hit:
                    solo_bad.add(i)
            # contested detection: a matched detection within reach of a person who vanished < contest_s ago
            CW = frames(prm["contest_s"], dt)
            for i, jj in matched.items():
                for v in vanished:
                    g_ = f - v["last"]
                    if g_ > CW or v["tid"] == a_tid(i) or act[i]["born"] > v["last"]:
                        continue  # OPP GUARD: a vanished person of another class contests the detection too
                    tg = g_ * dt
                    sv = sig0 + (prm["v_err_mps"] * tg + 0.5 * prm["a_max_mps2"] * tg**2) / 3.0
                    di2 = C[i, jj]
                    dv2 = float(np.sum((d.xy[idx[jj]] - (v["pos"] + v["vel"] * tg)) ** 2))
                    llr = (-di2 / (2 * sig[i] ** 2) - 2 * math.log(sig[i])) - (-dv2 / (2 * sv**2) - 2 * math.log(sv)) \
                        + prm["contest_prior_nats"]
                    if llr < prm["swap_llr_min"]:
                        contested.setdefault(i, []).append(v)
            solo_bad.update(contested)
        # apply: matched tracks extend (clean or amb); ambiguity moves tracks into amb segments
        newly_bad = {i for pr in bad_pairs for i in pr} | solo_bad
        if pure:
            _STATS["pair_or_merge"] += len({i for pr in bad_pairs for i in pr})
            _STATS["solo_nocue"] += len(solo_bad - set(contested) - edged)
            _STATS["edge_band"] += len(edged)
            _STATS["contested"] += len(contested)
            _STATS["jump"] += len(jumped)
            _STATS["unmatched_dets"] += M - len(matched)
            _STATS["unmatched_tracks"] += T - len(matched)
        for i, a in enumerate(act):
            if i in matched:
                j = idx[matched[i]]
                res = d.xy[j] - pred[i]
                a["pos"] = pred[i] + prm["pos_alpha"] * res
                a["vel"] = a["vel"] + prm["vel_beta"] * res / ((f - a["last"]) * dt)
                a["last"] = f
                a["tr"].dets.append(j)
                a["cls"] = a.get("cls", np.zeros(3)) + CLb[j]
                det_trk[j] = a["tr"].tid
        for i in sorted(newly_bad):
            a = act[i]
            j = idx[matched[i]] if i in matched else None
            if i in matched:
                enter_amb(a, f, j)
            else:
                t = a["tr"]
                if not t.amb:
                    finish(t, a["last"], "ambiguous", a=a)
                    if a.get("group", -1) < 0:
                        a["group"] = G.new([t.tid])
        for u, v in bad_pairs:
            gu = act[u]["tr"].group if act[u]["tr"].amb else act[u].get("group", -1)
            gv = act[v]["tr"].group if act[v]["tr"].amb else act[v].get("group", -1)
            if gu >= 0 and gv >= 0:
                G.union(gu, gv)
        if pure:
            for i in jumped:
                gi = act[i]["tr"].group
                for v in vanished:
                    g_ = f - v["last"]
                    reach = prm["reach_base_m"] + prm["v_max_mps"] * g_ * dt + 3 * sig0
                    if np.hypot(*(v["pos"] - d.xy[idx[matched[i]]])) <= reach:
                        gv = v["group"] if v["group"] >= 0 else G.new([v["tid"]])
                        v["group"] = gv
                        gi = G.union(gi, gv)
            for i, vs in contested.items():
                gi = act[i]["tr"].group if act[i]["tr"].amb else act[i].get("group", -1)
                for v in vs:
                    gv = v["group"] if v["group"] >= 0 else G.new([v["tid"]])
                    v["group"] = gv
                    if gi >= 0:
                        gi = G.union(gi, gv)
        new_act, used = [], set(matched.values())
        for i, a in enumerate(act):
            t = a["tr"]
            if i not in matched:
                if t.amb:  # an amb segment lost at the frame edge is an exit too (not a hidden person)
                    finish(t, a["last"], "lost", a["pos"], a=a)
                elif t.reason != "ambiguous":
                    finish(t, a["last"], "lost", a["pos"], a=a) if (f - a["last"]) > coast_max else None
                if t.reason == "" and (f - a["last"]) <= coast_max:
                    new_act.append(a)
                continue
            if t.amb and i not in newly_bad:
                a["clear"] += 1
                ready = a["clear"] >= clear_n
                if ready and a["clear"] < unres_n:  # UNRESOLVED GROUP: a member is still hidden -> wait longer
                    r_ = G.root(t.group)
                    n_live = sum(1 for b in act if b["tr"].amb and b["last"] >= f - 1 and G.root(b["tr"].group) == r_)
                    ready = G.resolved(r_, n_live)
                    _STATS["unresolved_wait"] += int(not ready)
                if ready:  # leaves the encounter group as a new clean tracklet
                    k = clear_n
                    tail = t.dets[-k:]
                    del t.dets[-k:]
                    G.leave(t.group)
                    finish(t, int(d.frame[t.dets[-1]]) if t.dets else f, "ambiguous")
                    # a track that was inside the edge band comes out with no parents (as FOV ENTRY)
                    nt = new_tracklet(None, int(d.frame[tail[0]]), parents=[] if a.pop("edge", False) else G.members(t.group))
                    nt.dets = list(tail)
                    det_trk[tail] = nt.tid
                    a["tr"] = nt
                    a["cls"] = CLb[tail].sum(0)
            elif t.amb:
                a["clear"] = 0
            new_act.append(a)
        act = new_act
        for jj in range(M):
            if jj in used:
                continue
            j = idx[jj]
            na = {"tr": None, "pos": d.xy[j].copy(), "vel": np.zeros(2), "last": f, "clear": 0, "cls": CLb[j].copy(), "born": f}
            nb = []
            if pure:  # newcomer test: a person appearing next to a tracked one makes both ambiguous
                rad = prm["merge_base_m"] + prm["merge_k"] * sig0
                nb = [a for a in act if a["last"] == f and np.hypot(*(a["pos"] - d.xy[j])) < rad]
            if pure and not nb and (d.nocue[j] or not _isolated_det(j)):  # a merged / no-cue box never starts a clean tracklet
                _STATS["lead_guard"] += 1
                g0 = G.new([])
                for v in vanished:  # who could this be: identities that vanished within reach
                    g_ = f - v["last"]
                    reach = prm["reach_base_m"] + prm["v_max_mps"] * g_ * dt + 3 * sig0
                    if np.hypot(*(v["pos"] - d.xy[j])) <= reach:
                        gv = v["group"] if v["group"] >= 0 else G.new([v["tid"]])
                        v["group"] = gv
                        g0 = G.union(g0, gv)
                na["tr"] = new_tracklet(j, f, amb=True, group=g0)
            elif nb:
                _STATS["newcomer"] += 1
                gs = [enter_amb(a, f, None) if not a["tr"].amb else a["tr"].group for a in nb]
                g0 = gs[0]
                for g_ in gs[1:]:
                    g0 = G.union(g0, g_)
                for v in vanished:  # identities that vanished within reach may be the newcomer
                    g_ = f - v["last"]
                    reach = prm["reach_base_m"] + prm["v_max_mps"] * g_ * dt + 3 * sig0
                    if np.hypot(*(v["pos"] - d.xy[j])) <= reach:
                        gv = v["group"] if v["group"] >= 0 else G.new([v["tid"]])
                        v["group"] = gv
                        g0 = G.union(g0, gv)
                seg = new_tracklet(j, f, amb=True, group=g0)
                na["tr"] = seg
            elif pure and edge_band > 0 and _near_fov_edge(d.xy[j, 0], d.fov[f], edge_band):
                na["tr"] = new_tracklet(j, f, amb=True, group=G.new([]))  # EDGE BAND: a start inside the band is never clean
                na["edge"] = True
            else:
                na["tr"] = new_tracklet(j, f)
            act.append(na)
        cur = [a for a in act if a["last"] == f]
        if len(cur) > 1:
            pos = np.array([a["pos"] for a in cur])
            dd = np.hypot(pos[:, None, 0] - pos[None, :, 0], pos[:, None, 1] - pos[None, :, 1])
            np.fill_diagonal(dd, np.inf)
            for u in np.where((dd < prm["encounter_m"]).any(1))[0]:
                cur[u]["tr"].enc.append(f)
    for a in act:
        if a["tr"].reason == "":
            finish(a["tr"], a["last"], "end")
    trks = [t for t in trks if t.dets]
    remap = {t.tid: k for k, t in enumerate(trks)}
    for t in trks:
        t.tid = remap[t.tid]
        if t.parents is not None:
            t.parents = sorted({remap[p] for p in t.parents if p in remap})
    for k, t in enumerate(trks):
        det_trk[t.dets] = k
    groups = {t.tid: sorted({remap[p] for p in G.members(t.group) if p in remap}) for t in trks if t.amb}
    return trks, det_trk, groups


# --------------------------------------------------------------------------------------
# Chains (YAML chains)
# --------------------------------------------------------------------------------------
@dataclass
class Chain:
    cid: int
    dets: np.ndarray            # detection indices in frame order
    parents: list               # chain ids whose identities form this chain's mixture prior ([] = uniform)
    enc: list                   # encounter frames (candidate split points)
    kind: str = "root"          # root | group | split | amb
    group: list = field(default_factory=list)  # amb segment: chains of the identities that entered its encounter group


def link_chains(trks, det_trk, d: Dets, sigma_p, mode="pure", prm=None, groups=None):
    """Chains: one chain per clean tracklet (pure); a start in reach of ended tracklets is a group child of them and is
    re-confirmed by its own cues (a continuation never inherits a lock); amb segments stay unlabelled. Only the
    naive mode joins tracklets."""
    prm = prm or P
    groups = groups or {}
    dt = d.dt
    W = frames(prm["link_window_s"], dt)
    sig_pair = max(math.sqrt(2.0) * sigma_p, prm["sigma_floor_m"])
    ncut = np.cumsum(d.cut.astype(int))
    order = sorted(range(len(trks)), key=lambda t: (trks[t].start, t))
    start_xy = {t.tid: d.xy[t.dets[0]] for t in trks}
    end_xy = {t.tid: d.xy[t.dets[-1]] for t in trks}
    ended = sorted(trks, key=lambda t: t.end)
    parents_of = {}
    ptr = 0
    recent = []

    def resolve(tids, s, seen=None):
        """Identities behind parent candidates: amb segments resolve to their group's members; only tracklets
        that ended before s can be parents."""
        seen = set() if seen is None else seen
        out = set()
        for x in tids:
            if x in seen:
                continue
            seen.add(x)
            if trks[x].amb:
                out |= resolve(groups.get(x, []), s, seen)
            elif trks[x].end < s:
                out.add(x)
        return out

    for t in order:
        tr = trks[t]
        if tr.amb:
            parents_of[t] = []
            continue
        if tr.parents is not None:
            # FOV ENTRY holds for a tracklet that leaves an encounter group at the frame edge too (no parents)
            edge_start = mode == "pure" and _near_fov_edge(start_xy[t][0], d.fov[tr.start], prm["fov_edge_m"])
            parents_of[t] = [] if edge_start else sorted(resolve(tr.parents, tr.start))
            continue
        s = tr.start
        while ptr < len(ended) and ended[ptr].end < s:
            recent.append(ended[ptr])
            ptr += 1
        recent = [u for u in recent if u.end >= s - W]
        cands = []
        entry = mode == "pure" and _near_fov_edge(start_xy[t][0], d.fov[s], prm["fov_edge_m"])
        if not entry:
            for u in recent:
                if u.reason == "cut" or ncut[s] != ncut[u.end]:
                    continue
                if mode == "pure" and u.reason == "fov_exit":
                    continue
                reach = prm["reach_base_m"] + prm["v_max_mps"] * (s - u.end) * dt + 3 * sig_pair
                if np.hypot(*(end_xy[u.tid] - start_xy[t])) <= reach:
                    cands.append(u.tid)
        parents_of[t] = sorted(resolve(cands, s))
    chain_of = {}
    chains: list[Chain] = []
    tdets = {}
    taken = set()
    amb_members = {}  # amb chain -> clean tracklets whose identities entered its encounter group (HOLD candidate list)
    for t in order:
        tr = trks[t]
        ps = parents_of[t]
        joined = None
        if tr.amb:
            cid = len(chains)
            chains.append(Chain(cid, None, [], list(tr.enc), "amb"))
            tdets[cid] = list(tr.dets)
            chain_of[t] = cid
            amb_members[cid] = resolve(groups.get(t, []), tr.end + 1)
            continue
        if mode != "pure":  # naive: nearest free parent, inherit (pure: a continuation is a group child, RECONFIRM)
            free = [u for u in ps if u not in taken and u in chain_of]
            if free:
                joined = min(free, key=lambda u: np.hypot(*(end_xy[u] - start_xy[t])))
                taken.add(joined)
        if joined is not None:
            cid = chain_of[joined]
            tdets[cid].extend(tr.dets)
            chains[cid].enc.extend(tr.enc)
            chains[cid].enc.append(int(tr.start))  # every join is a candidate split point
        else:
            cid = len(chains)
            pc = sorted({chain_of[u] for u in ps if u in chain_of})
            chains.append(Chain(cid, None, pc, list(tr.enc), "group" if pc else "root"))
            tdets[cid] = list(tr.dets)
        chain_of[t] = cid
    for c in chains:
        c.dets = np.array(sorted(tdets[c.cid], key=lambda j: d.frame[j]), dtype=np.int64)
    for cid, tids in amb_members.items():
        chains[cid].group = sorted({chain_of[u] for u in tids if u in chain_of})
    return chains


# --------------------------------------------------------------------------------------
# Evidence (YAML cues)
# --------------------------------------------------------------------------------------
def class_evidence(d: Dets, cues, prm=None):
    prm = prm or P
    CL = np.zeros((d.n, 3))
    if "team" not in cues:
        return CL
    e = prm["e_team"]
    lt, lf = math.log(1 - e), math.log(e / 2)
    m = d.cls_obs >= 0
    CL[m] = lf
    CL[np.where(m)[0], d.cls_obs[m]] = lt
    return CL * prm["tau_team"]


def confusable_pairs(g: Game, cues, prm=None):
    """(N, N) bool: teammates whose appearance + height evidence separates them slower than confusable_rate.

    Expected log-likelihood ratio per second between a and b: appearance tau x kappa x (1 - cos(t_a, t_b)) plus height
    tau x (dh / sigma_h)^2 / 2, per cue sample, divided by cue_stride_s. This is the per-game confusion list of the
    reference pack (same-team same-build pairs).
    """
    prm = prm or P
    N = g.n
    rate = np.zeros((N, N))
    if "appearance" in cues and g.template is not None:
        rate += prm["tau_app"] * prm["kappa_app"] * (1 - g.template @ g.template.T)
    if "height" in cues:
        dh = g.height_ref[:, None] - g.height_ref[None, :]
        rate += prm["tau_height"] * (1 - prm["outlier_h"]) * 0.5 * (dh / prm["sigma_h"]) ** 2
    rate /= prm["cue_stride_s"]
    same = (g.team[:, None] == g.team[None, :]) & ~np.eye(N, dtype=bool)
    return same & (rate < prm["confusable_rate"])


def own_evidence(d: Dets, g: Game, cues, prm=None):
    """Tempered LL (D, N) of appearance, height and gait (jersey added per chain, see jersey_evidence)."""
    prm = prm or P
    EV = np.zeros((d.n, g.n))
    if "appearance" in cues and d.emb is not None and g.template is not None:
        m = ~np.isnan(d.emb[:, 0])
        EV[m] += prm["tau_app"] * prm["kappa_app"] * (d.emb[m] @ g.template.T)
    if "height" in cues and d.height is not None:
        m = ~np.isnan(d.height)
        z = (d.height[m, None] - g.height_ref[None, :]) / prm["sigma_h"]
        dens = (1 - prm["outlier_h"]) * np.exp(-0.5 * z**2) / (prm["sigma_h"] * math.sqrt(2 * math.pi)) \
            + prm["outlier_h"] / (prm["h_hi"] - prm["h_lo"])
        EV[m] += prm["tau_height"] * np.log(dens)
    if "gait" in cues and d.gait is not None and g.gait_ref is not None:
        m = ~np.isnan(d.gait[:, 0])
        EV[m] += prm["tau_gait"] * prm["kappa_gait"] * (d.gait[m] @ g.gait_ref.T)
    return EV


def jersey_evidence(d: Dets, g: Game, chains, cues, prm=None, cap=True):
    """Jersey LL (D, N): each view (run of reads on one chain, gaps <= sighting_gap_s) counts once.

    cap=True limits each view's contrast to sighting_cap_nats (used for locking); the uncapped version is
    used by the offline change-point test, where more evidence can only add splits (HOLD), never labels.
    REPEATED READ: a read that an earlier view of the same chain already carried is not independent (a misread
    persists). It adds nothing between the players of its read group (read_group) and at most repeat_nats =
    ln(1 / p_repeat_misread) against every other player.
    """
    prm = prm or P
    J = np.zeros((d.n, g.n))
    if "jersey" not in cues:
        return J
    full, part = jersey_ll_table(g.jersey, prm["e_ocr"], prm["confusable_share"], prm["e_partial"], prm["e_trunc"])
    gapf = max(1, frames(prm["sighting_gap_s"], d.dt))
    rep_nats = -math.log(prm["p_repeat_misread"])
    groups = {}
    for c in chains:
        rd = c.dets[d.jersey[c.dets] >= 0]
        if len(rd) == 0:
            continue
        fr = d.frame[rd]
        brk = np.where(np.diff(fr) > gapf)[0] + 1
        seen = set()
        for run in np.split(rd, brk):
            w = prm["tau_jersey"] / len(run)
            codes = d.jersey[run]
            rows = np.array([full[c_] if c_ < PARTIAL0 else part[c_ - PARTIAL0] for c_ in codes])
            rows = rows - rows.max(1, keepdims=True)
            # one view may favour a label by at most sighting_cap_nats (one misread never locks an identity)
            if cap:
                rows = np.maximum(rows, -prm["sighting_cap_nats"])
            for i, c_ in enumerate(codes):
                c_ = int(c_)
                if c_ in seen:
                    if c_ not in groups:
                        groups[c_] = read_group(c_, g.jersey)
                    rows[i] = np.maximum(rows[i], -rep_nats)
                    if len(groups[c_]) > 1:
                        rows[i, groups[c_]] = rows[i, groups[c_]].max()
            seen.update(int(c_) for c_ in codes)
            J[run] = w * rows
    return J


# --------------------------------------------------------------------------------------
# Joint posterior (YAML assignment)
# --------------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def _maps(m, n):
    return np.array(list(itertools.permutations(range(m), n)), dtype=np.int64).reshape(-1, n)


def n_maps(m, n):
    return math.perm(m, n) if n <= m else 0


def joint_marginals(S, max_enum):
    """S (n, m) chain-label scores, n <= m. Exact marginals of injective maps; independent softmax if too many maps."""
    n, m = S.shape
    if n_maps(m, n) > max_enum:
        Z = S - S.max(1, keepdims=True)
        E = np.exp(Z)
        return E / E.sum(1, keepdims=True), False
    Pm = _maps(m, n)
    tot = S[np.arange(n)[None, :], Pm].sum(1)
    w = np.exp(tot - tot.max())
    w /= w.sum()
    marg = np.zeros((n, m))
    np.add.at(marg, (np.tile(np.arange(n), len(Pm)), Pm.ravel()), np.repeat(w, n))
    return marg, True


# --------------------------------------------------------------------------------------
# Solver with the identity state machine
# --------------------------------------------------------------------------------------
@dataclass
class Result:
    label: np.ndarray            # (D,) emitted label or HOLD
    post: np.ndarray             # (D,) posterior of the emitted label (or of the best label when HOLD)
    log: list                    # switch log rows (dicts)
    chains: list
    det_chain: np.ndarray
    stats: dict
    probable: np.ndarray = None  # (D,) offline-only flagged 'probable' label (OD-8) or HOLD; never part of `label`
    best: np.ndarray = None      # (D,) forced label of every box that entered a team problem (argmax), emitted or not
    best_post: np.ndarray = None  # (D,) its joint posterior (metric forced_label_reliability; never an output label)
    cand: np.ndarray = None      # (D, N) bool: candidate list of the box (OD-10); an emitted label is its own list
    cand_open: np.ndarray = None  # (D,) bool: the list is open (the person may be somebody outside it)
    cand_kind: np.ndarray = None  # (D,) index into CAND_KINDS
    state: np.ndarray = None     # (D,) index into STATES (live only; -1 = no chain)


STATES = list(SPEC["state_machine"]["states"])  # ENTER, CONFIRMING, LOCKED, HELD, RECONFIRM, ALARM, RELEASED
ST = {name: i for i, name in enumerate(STATES)}
CAND_KINDS = ["label", "team_problem", "group", "chain_carry", "class_unknown"]


def candidate_lists(d: Dets, g: Game, chains, det_chain, label, MARG, dmass, in_team, mode, prm=None):
    """HOLD candidate lists (YAML confidence_and_abstention, OD-10) -> (cand (D, N) bool, open (D,) bool, kind (D,)).

    team_problem: the labels whose joint marginal on this box is >= candidate_min_p; open when the NOT IN THE LINEUP
    label holds that much too. group (a box of an amb segment): the union of the lists of the chains that entered
    the encounter group (live: each at its latest team frame so far; offline: over its whole life); open when the
    group is empty, a member's list is open or missing, a candidate of a listed team or of the box's own colour is
    not visible anywhere in the frame (the adaptive-leak condition: he may be the one in the box), the box shows a
    team colour the group does not hold, or the box has no team colour (merged, no-cue, official). chain_carry (a box of a clean chain that
    did not enter a team problem: merged or no-cue box, colour HOLD, class window, kit fit): the chain's latest list,
    always open because the box itself was not checked. class_unknown: no list. An emitted label is its own list."""
    prm = prm or P
    pmin = prm["candidate_min_p"]
    D, N = d.n, g.n
    cand = np.zeros((D, N), dtype=bool)
    opened = np.zeros(D, dtype=bool)
    kind = np.full(D, CAND_KINDS.index("class_unknown"), dtype=np.int8)
    em = label >= 0
    cand[np.where(em)[0], label[em]] = True
    kind[em] = CAND_KINDS.index("label")
    tp = in_team & ~em
    cand[tp] = MARG[tp] >= pmin
    opened[tp] = dmass[tp] >= pmin
    kind[tp] = CAND_KINDS.index("team_problem")
    # per clean chain: its list along its own boxes (live: latest team frame so far; offline: all its team frames)
    rows, opens, tfr = {}, {}, {}
    for c in chains:
        if c.kind == "amb" or len(c.dets) == 0:
            continue
        it = in_team[c.dets]
        if not it.any():
            continue
        js = c.dets[it]
        if mode == "offline":
            r_ = (MARG[js] >= pmin).any(0)
            o_ = bool((dmass[js] >= pmin).any())
            rows[c.cid], opens[c.cid], tfr[c.cid] = r_[None, :], np.array([o_]), None
        else:
            rows[c.cid], opens[c.cid], tfr[c.cid] = MARG[js] >= pmin, dmass[js] >= pmin, d.frame[js]
        rest = c.dets[~it & ~em[c.dets]]
        if len(rest) == 0:
            continue
        if mode == "offline":
            cand[rest] = rows[c.cid][0]
            kind[rest] = CAND_KINDS.index("chain_carry")
        else:
            k_ = np.searchsorted(tfr[c.cid], d.frame[rest], side="right") - 1
            ok = k_ >= 0
            cand[rest[ok]] = rows[c.cid][k_[ok]]
            kind[rest[ok]] = CAND_KINDS.index("chain_carry")
        opened[rest] = True

    def member_list(cid, f, seen):
        """(list, open) of one group member at frame f; amb members resolve to their own groups."""
        if cid in seen:
            return np.zeros(N, dtype=bool), False
        seen.add(cid)
        c = chains[cid]
        if c.kind == "amb":
            out, op = np.zeros(N, dtype=bool), len(c.group) == 0
            for m_ in c.group:
                l_, o_ = member_list(m_, f, seen)
                out |= l_
                op |= o_
            return out, op
        if cid not in rows:
            return np.zeros(N, dtype=bool), True  # a member that never entered a team problem: who he is is unknown
        if mode == "offline":
            return rows[cid][0], bool(opens[cid][0])
        k_ = int(np.searchsorted(tfr[cid], f, side="right")) - 1
        return (rows[cid][k_], bool(opens[cid][k_])) if k_ >= 0 else (np.zeros(N, dtype=bool), True)

    n_cls = np.zeros((d.n_frames, 2), dtype=np.int64)  # boxes of each team colour per frame (who is visible)
    for t in (0, 1):
        np.add.at(n_cls[:, t], d.frame[d.cls_obs == t], 1)
    n_cand = np.stack([(g.cand & (g.team == t)[None, :]).sum(1) for t in (0, 1)], 1)
    unseen = n_cand > n_cls  # (F, 2): a lineup candidate of the team is not visible anywhere in the frame
    for c in chains:
        if c.kind != "amb" or len(c.dets) == 0:
            continue
        fr = d.frame[c.dets]
        if mode == "offline" or not c.group:
            l_, o_ = member_list(c.cid, int(fr[-1]), set())
            lists, ops = np.repeat(l_[None, :], len(fr), 0), np.full(len(fr), o_)
        else:
            l0, o0 = member_list(c.cid, int(fr[0]), set())
            l1, o1 = member_list(c.cid, int(fr[-1]), set())
            if o0 == o1 and np.array_equal(l0, l1):  # the members' lists did not change while the segment ran
                lists, ops = np.repeat(l0[None, :], len(fr), 0), np.full(len(fr), o0)
            else:
                lists, ops = np.zeros((len(fr), N), dtype=bool), np.zeros(len(fr), dtype=bool)
                for i, f in enumerate(fr):
                    lists[i], ops[i] = member_list(c.cid, int(f), set())
        co = d.cls_obs[c.dets]
        for t in (0, 1):
            listed = lists[:, g.team == t].any(1)
            ops = ops | ((listed | (co == t)) & unseen[fr, t])  # somebody of that team is not visible: he may be in the box
            ops = ops | ((co == t) & ~listed)                   # the box shows a team colour the group does not hold
        ops = ops | ~lists.any(1) | (co < 0) | (co == OFFICIAL)  # no list, no colour (merged / no-cue box), or not a team colour
        cand[c.dets], opened[c.dets], kind[c.dets] = lists, ops, CAND_KINDS.index("group")
    opened[kind == CAND_KINDS.index("class_unknown")] = True
    opened[em] = False
    return cand, opened, kind


def _cum_tables(chains, EV, CL, n_dets):
    """Per chain cumulative own evidence; returns det -> (chain, k) maps and stacked cumsums."""
    det_chain = np.full(n_dets, -1, dtype=np.int64)
    det_k = np.full(n_dets, -1, dtype=np.int64)
    ptr = np.zeros(len(chains) + 1, dtype=np.int64)
    for c in chains:
        ptr[c.cid + 1] = len(c.dets)
    ptr = np.cumsum(ptr)
    order = np.concatenate([c.dets for c in chains]) if chains else np.zeros(0, dtype=np.int64)
    CUM = np.zeros((len(order), EV.shape[1]))
    CUMC = np.zeros((len(order), 3))
    for c in chains:
        a, b = ptr[c.cid], ptr[c.cid + 1]
        CUM[a:b] = np.cumsum(EV[c.dets], 0)
        CUMC[a:b] = np.cumsum(CL[c.dets], 0)
        det_chain[c.dets] = c.cid
        det_k[c.dets] = np.arange(b - a)
    return det_chain, det_k, ptr, CUM, CUMC


def split_chains(chains, d: Dets, EV, CL, g: Game, prm=None):
    """Offline change-point splits at encounters (YAML swap_catch rule 3)."""
    prm = prm or P
    out, log = [], []
    nid = 0

    def best_split(dets, enc, team_lab):
        """Best change point at an encounter: label evidence within the team, or class evidence (opponent swap).

        Returns (gain, k_lo, k_hi): every encounter whose gain is within split_tie_nats of the best lies in
        [k_lo, k_hi]; the swap happened somewhere there, so that interval is left unlabelled.
        """
        cum = np.cumsum(EV[np.ix_(dets, team_lab)], 0)
        cumc = np.cumsum(CL[dets], 0)
        tot, totc = cum[-1], cumc[-1]
        fr = d.frame[dets]
        ks, gs = [], []
        for e in sorted(set(enc)):
            k = int(np.searchsorted(fr, e))
            if k < 1 or k > len(dets) - 1:
                continue
            gl = cum[k - 1].max() + (tot - cum[k - 1]).max() - tot.max()
            gc = cumc[k - 1].max() + (totc - cumc[k - 1]).max() - totc.max()
            ks.append(k)
            gs.append(max(gl, gc))
        if not ks:
            return 0.0, None, None
        gs = np.array(gs)
        best = float(gs.max())
        near = [k for k, g_ in zip(ks, gs) if g_ >= best - prm["split_tie_nats"]]
        return best, min(near), max(near)

    for c in chains:
        cls = int(np.argmax(CL[c.dets].sum(0)))
        if cls == OFFICIAL or not c.enc or c.kind == "amb":
            parts = [(c.dets, c.parents, c.kind)]
        else:
            team_lab = np.where(g.team == cls)[0]
            parts, todo, nsplit = [], [(c.dets, c.parents, c.kind)], 0
            while todo:
                dets, par, kind = todo.pop(0)
                encs = [e for e in c.enc if d.frame[dets[0]] < e <= d.frame[dets[-1]]]
                gain, k, k2 = best_split(dets, encs, team_lab) if (encs and nsplit < prm["max_splits"]) else (0.0, None, None)
                if k is not None and gain >= prm["split_llr_min"]:
                    nsplit += 1
                    log.append({"kind": "offline_split", "chain": c.cid, "frame": int(d.frame[dets[k]]),
                                "frame_last": int(d.frame[dets[k2]]), "gain_nats": round(float(gain), 2)})
                    todo.insert(0, (dets[k2:], [], "split"))
                    if k2 > k:
                        parts.append((dets[k:k2], [], "amb"))  # where in this interval the swap happened is unknown
                    todo.insert(0, (dets[:k], par, kind))
                else:
                    parts.append((dets, par, kind))
        for dets, par, kind in parts:
            out.append((c.cid, dets, par, kind))
    # renumber, mapping parent ids to the last part of each original chain
    last_part = {}
    newc = []
    for oc, dets, par, kind in out:
        newc.append(Chain(nid, dets, par, [e for e in chains[oc].enc if d.frame[dets[0]] < e <= d.frame[dets[-1]]], kind,
                          list(chains[oc].group) if kind == "amb" else []))
        last_part[oc] = nid
        nid += 1
    for c in newc:
        c.parents = sorted({last_part[p] for p in c.parents})
        c.group = sorted({last_part[p] for p in c.group})
    return newc, log


def _restricted_prior(mixv, cand, eps):
    """(1 - eps) x mixture restricted to the candidates (renormalised) + eps x uniform; uniform when no mixture."""
    m = len(cand)
    if mixv is None:
        return np.full(m, 1.0 / m)
    mv = mixv[cand]
    tot = mv.sum()
    return (1 - eps) * (mv / tot) + eps / m if tot > 1e-12 else np.full(m, 1.0 / m)


def directional_mixtures(chains, d: Dets, EV, CL, g: Game, prm=None):
    """Offline forward and backward identity messages through the chain graph (YAML chains, DP7).

    fwd_mix[c] = mean over parents of their forward posterior; bwd_mix[c] = mean over children of their backward
    posterior. Each directional posterior uses only that direction's prior and the chain's own evidence, so the
    final score log fwd + log bwd + own counts every cue once.
    """
    prm = prm or P
    eps = prm["message_leak"]  # fixed leak of the offline messages (the adaptive leak needs a frame; a message has none)
    nC = len(chains)
    team, cands, own_tot = [None] * nC, [None] * nC, [None] * nC
    for c in chains:
        if c.kind == "amb":
            continue
        k = int(np.argmax(CL[c.dets].sum(0)))
        if k == OFFICIAL:
            continue
        fr = d.frame[c.dets]
        cm = g.cand[fr].any(0) & (g.team == k)
        if not cm.any():
            continue
        team[c.cid], cands[c.cid], own_tot[c.cid] = k, np.where(cm)[0], EV[c.dets].sum(0)
    children = [[] for _ in range(nC)]
    for c in chains:
        for p_ in c.parents:
            children[p_].append(c.cid)

    def post(cid, mixv):
        cand = cands[cid]
        sc = np.log(_restricted_prior(mixv, cand, eps)) + own_tot[cid][cand]
        e = np.exp(sc - sc.max())
        out = np.zeros(g.n)
        out[cand] = e / e.sum()
        return out

    def mixture(ids, posts):
        vec = [posts[i] if posts[i] is not None else np.full(g.n, 1.0 / g.n) for i in ids]
        return np.mean(vec, 0) if vec else None

    order = sorted(range(nC), key=lambda i: d.frame[chains[i].dets[0]])
    fwd_mix, fwd_post = [None] * nC, [None] * nC
    for cid in order:
        fwd_mix[cid] = mixture(chains[cid].parents, fwd_post)
        if team[cid] is not None:
            fwd_post[cid] = post(cid, fwd_mix[cid])
    bwd_mix, bwd_post = [None] * nC, [None] * nC
    for cid in reversed(order):
        bwd_mix[cid] = mixture(children[cid], bwd_post)
        if team[cid] is not None:
            bwd_post[cid] = post(cid, bwd_mix[cid])
    return fwd_mix, bwd_mix


def _bracket(d: Dets, g: Game, chains, EV, has_cue, label, probable, mode, prm, stats):
    """BRACKET rule (YAML assignment): a label stays only on boxes that lie between two dense-cue samples of the same
    run of consecutive frames of the chain, each of which on its own does not contradict the label by more than
    bracket_nats (the box's own evidence for the label minus the best other candidate of the team). Live only the
    earlier side exists: the latest sample of the run, at or before the box, must not contradict. Everything else
    drops to HOLD (locked and probable tier). The posterior says which label a chain has; this says whether the
    box still belongs to the chain's person. has_cue marks the boxes with a dense-cue sample (appearance, height
    or gait, every cue_stride_s); a configuration without a dense cue cannot make the check and skips the rule."""
    if has_cue is None or not has_cue.any():
        return
    tol = prm["bracket_nats"]
    for c in chains:
        if c.kind == "amb":
            continue
        lab = label[c.dets]
        prb = probable[c.dets]
        both = np.where(lab >= 0, lab, prb)
        if not np.any(both >= 0):
            continue
        fr = d.frame[c.dets]
        hc = has_cue[c.dets]
        ev = EV[c.dets]
        brk = np.r_[0, np.where(np.diff(fr) > 1)[0] + 1, len(fr)]
        on = g.cand[fr].any(0)
        for L in np.unique(both[both >= 0]):
            tm = np.where((g.team == g.team[L]) & on)[0]
            tm = tm[tm != L]
            s = ev[:, L] - (ev[:, tm].max(1) if len(tm) else -np.inf)
            good = hc & (s >= -tol)
            keep = np.zeros(len(fr), dtype=bool)
            for a_, b_ in zip(brk[:-1], brk[1:]):
                idx = np.where(hc[a_:b_])[0] + a_
                if mode == "live":
                    for u, v in zip(idx, np.r_[idx[1:], b_]):
                        if good[u]:
                            keep[u:v] = True
                else:
                    for u, v in zip(idx[:-1], idx[1:]):
                        if good[u] and good[v]:
                            keep[u:v + 1] = True
            drop = c.dets[(both == L) & ~keep]
            stats["bracket_hold"] += int(np.sum(label[drop] >= 0))
            label[drop] = HOLD
            probable[drop] = HOLD


def solve(d: Dets, g: Game, chains, EV, CL, cfg, mode="live", prm=None, J=None, conf=None, dense=None):
    """Run the identity state machine frame by frame. mode 'live' (evidence so far) or 'offline' (whole chain)."""
    prm = prm or P
    abstain, alarms = cfg.get("abstain", True), cfg.get("alarms", True)
    det_chain, det_k, ptr, CUM, CUMC = _cum_tables(chains, EV, CL, d.n)
    nC = len(chains)
    has_cue = np.any(EV != 0, axis=1)  # the detection carries at least one identity cue sample
    order = np.concatenate([c.dets for c in chains]) if chains else np.zeros(0, dtype=np.int64)
    CUMN = np.zeros(len(order), dtype=np.int64)
    for c in chains:
        CUMN[ptr[c.cid]:ptr[c.cid + 1]] = np.cumsum(has_cue[c.dets])
    own_min = prm["own_margin_nats"]
    conf = np.zeros((g.n, g.n), dtype=bool) if conf is None else conf
    CUMJ = None
    if J is not None:  # jersey-only cumulative evidence (twin rule, BOUNDARY rule)
        CUMJ = np.zeros((len(order), g.n), dtype=np.float32)
        for c in chains:
            CUMJ[ptr[c.cid]:ptr[c.cid + 1]] = np.cumsum(J[c.dets], 0)
    team_idx = {t: np.where(g.team == t)[0] for t in (0, 1)}
    # BOUNDARY rule: distance of every box to the nearest boundary line of the court, cumulative per chain
    bd = np.minimum.reduce([d.xy[:, 0], prm["court_length_m"] - d.xy[:, 0], d.xy[:, 1], prm["court_width_m"] - d.xy[:, 1]])
    CUMB = np.zeros(len(order))
    for c in chains:
        CUMB[ptr[c.cid]:ptr[c.cid + 1]] = np.cumsum(bd[c.dets])
    app_on = "appearance" in cfg.get("cues", ["appearance"]) and d.emb is not None and g.template is not None

    def jersey_vec(cid, k):
        if CUMJ is None:
            return np.zeros(g.n)
        a = ptr[cid]
        if mode == "offline":
            return CUMJ[ptr[cid + 1] - 1]
        return CUMJ[a + k] - (CUMJ[a + k_off[cid] - 1] if k_off[cid] > 0 else 0)

    def twin_ok(cid, k, L, need=None):
        """A label with a confusable teammate on the roster needs own jersey evidence against that teammate (he may be
        on the floor although the lineup feed says he is not)."""
        need = prm["twin_jersey_nats"] if need is None else need
        tw = np.where(conf[L])[0]
        if len(tw) == 0:
            return True
        jv = jersey_vec(cid, k)
        return bool(np.all(jv[L] - jv[tw] >= need))

    def span(cid, k):
        """(first, last) position in the chain of the boxes whose evidence counts (live: since the last alarm split)."""
        return (0, ptr[cid + 1] - ptr[cid] - 1) if mode == "offline" else (int(k_off[cid]), int(k))

    def boundary_ok(cid, k, L):
        """BOUNDARY: a chain that stays within boundary_band_m of a boundary line is labelled only on own jersey evidence."""
        k0, k1 = span(cid, k)
        a = ptr[cid]
        mean_bd = (CUMB[a + k1] - (CUMB[a + k0 - 1] if k0 > 0 else 0.0)) / (k1 - k0 + 1)
        if mean_bd >= prm["boundary_band_m"]:
            return True
        jv = jersey_vec(cid, k)
        oth = team_idx[int(g.team[L])]
        oth = oth[oth != L]
        return bool(jv[L] - (jv[oth].max() if len(oth) else -np.inf) >= prm["boundary_jersey_nats"])

    def fit_ok(cid, k, L):
        """KIT FIT (absolute): the chain's appearance samples fit the label's template (mean cosine >= app_fit_min)."""
        if not app_on:
            return True
        k0, k1 = span(cid, k)
        e = d.emb[chains[cid].dets[k0:k1 + 1]]
        e = e[~np.isnan(e[:, 0])]
        return len(e) > 0 and float((e @ g.template[L]).mean()) >= prm["app_fit_min"]

    def roster_margin(o, L):
        """Own evidence of label L minus the best other roster player of its team (candidates and non-candidates)."""
        oth = team_idx[int(g.team[L])]
        oth = oth[oth != L]
        return o[L] - (o[oth].max() if len(oth) else -np.inf)

    label = np.full(d.n, HOLD, dtype=np.int64)
    probable = np.full(d.n, HOLD, dtype=np.int64)  # OD-8: offline viewer tier, never merged into `label`
    post = np.zeros(d.n)
    best = np.full(d.n, HOLD, dtype=np.int64)      # forced label per box (reliability metric only)
    best_post = np.zeros(d.n)
    log = []
    starts = {}
    for c in chains:
        starts.setdefault(int(d.frame[c.dets[0]]), []).append(c.cid)
    last_marg = [None] * nC          # live: (N,) joint marginal of the chain at its latest team frame
    mix = [None] * nC                # live: parent mixture (None = uniform)
    locked = np.full(nC, -1, dtype=np.int64)
    k_off = np.zeros(nC, dtype=np.int64)  # live alarm split: evidence restarts at this k
    eps, p_lock, p_unlock = prm["leak_eps"], prm["p_lock"], prm["p_unlock"]
    log_dummy = math.log(prm["dummy_eps"])
    log_pt = math.log(prm["p_team"] / (1 - prm["p_team"]))
    cw = max(1, frames(prm["class_window_s"], d.dt))
    stats = {"enum_fallback_frames": 0, "alarms": 0, "class_alarms": 0, "dup_guard": 0, "releases": 0, "colour_hold": 0,
             "latch_hold": 0, "bracket_hold": 0, "kit_fit_hold": 0, "class_window_hold": 0, "lineup_conflicts": 0,
             "window_alarms": 0, "held_block": 0, "window_hold": 0}
    aw = max(1, frames(prm["alarm_window_s"], d.dt))
    lc_n = max(1, frames(prm["lineup_conflict_s"], d.dt))
    lc_since = np.full(nC, -1, dtype=np.int64)     # live: frame at which the chain's lineup conflict started
    lc_done = np.zeros(nC, dtype=bool)
    held_n = frames(prm["link_window_s"], d.dt)
    held = {}                                      # live HELD: label -> (last frame it was emitted, chain)
    latch_n = int(prm["colour_latch_n"])
    agree = np.full(nC, latch_n, dtype=np.int64)   # COLOUR LATCH: agreeing boxes since the chain's last contradicting box
    first_bad = np.full(nC, -1, dtype=np.int64)    # k of the first box of the current run of contradicting boxes
    blocked = np.zeros(d.n, dtype=bool)            # label withheld on this box (latch); the lock state is not touched
    contra = np.zeros(d.n, dtype=bool)             # the box showed another class than its chain
    cues_used = set(cfg.get("cues", ["team", "jersey", "appearance", "height", "gait"]))
    enc_sets = [np.array(sorted(set(c.enc))) for c in chains]
    MARGF = np.zeros((d.n, g.n), dtype=np.float32)  # joint marginal of every box that entered a team problem
    DMASS = np.zeros(d.n, dtype=np.float32)         # its NOT IN THE LINEUP mass (candidate lists: open flag)
    in_team = np.zeros(d.n, dtype=bool)
    state = np.full(d.n, -1, dtype=np.int8)         # lock state per box (live; YAML state_machine.states)
    alarmed = np.zeros(nC, dtype=bool)              # live: the chain was split by an alarm (SM-8: CONFIRMING, uniform prior)
    if mode == "offline":
        fwd_mix, bwd_mix = directional_mixtures(chains, d, EV, CL, g, prm)
        mean_marg = np.zeros((nC, g.n))
        SNEF = np.full((d.n, g.n), -np.inf, dtype=np.float32)

    def own(cid, k):
        a = ptr[cid]
        if mode == "offline":
            return CUM[ptr[cid + 1] - 1], CUMC[ptr[cid + 1] - 1]
        o, oc = CUM[a + k], CUMC[a + k]
        if k_off[cid] > 0:
            o = o - CUM[a + k_off[cid] - 1]
            oc = oc - CUMC[a + k_off[cid] - 1]
        return o, oc

    def alarm(cid, j, f, kind, extra):
        locked_from = int(locked[cid])
        locked[cid] = -1
        enc = enc_sets[cid]
        enc = enc[enc <= f]
        k_split = det_k[j]
        if len(enc):
            fr = d.frame[chains[cid].dets]
            k_split = max(1, int(np.searchsorted(fr, enc[-1])))
        elif kind == "class_alarm" and first_bad[cid] >= 0:
            k_split = max(1, int(first_bad[cid]))  # no encounter: the swap sits at the first contradicting box
        if kind == "class_alarm" and first_bad[cid] >= 0:
            extra = dict(extra, first_bad_frame=int(d.frame[chains[cid].dets[first_bad[cid]]]))
        k_off[cid] = k_split
        mix[cid] = None
        alarmed[cid] = True
        state[j] = ST["ALARM"]
        agree[cid], first_bad[cid] = latch_n, -1
        log.append({"kind": kind, "frame": f, "chain": int(cid), "from": locked_from,
                    "split_frame": int(d.frame[chains[cid].dets[k_split]]), **extra})

    for f in range(d.n_frames):
        if mode == "live":
            for cid in starts.get(f, []):
                ps = chains[cid].parents
                if ps:
                    vecs = [last_marg[p_] if last_marg[p_] is not None else np.full(g.n, 1.0 / g.n) for p_ in ps]
                    mix[cid] = np.mean(vecs, 0)
        lo, hi = d.fstart[f], d.fstart[f + 1]
        if hi == lo:
            continue
        per_team = {0: [], 1: []}
        seen = {0: 0, 1: 0}  # detections of each team in this frame (for the adaptive leak)
        for j in range(lo, hi):
            cid = det_chain[j]
            if mode == "live" and cid >= 0:
                if chains[cid].kind == "amb":
                    state[j] = ST["HELD"]  # inside an encounter group: the identities that entered it are held
                elif locked[cid] >= 0:
                    state[j] = ST["HELD"] if d.nocue[j] else ST["LOCKED"]
                elif chains[cid].parents and not alarmed[cid]:
                    state[j] = ST["RECONFIRM"]
                else:
                    state[j] = ST["ENTER"] if det_k[j] == 0 and not chains[cid].parents else ST["CONFIRMING"]
            if cid < 0 or chains[cid].kind == "amb" or d.nocue[j]:  # merged / occluded boxes carry HOLD
                if 0 <= d.cls_obs[j] < 2:
                    seen[int(d.cls_obs[j])] += 1
                continue
            o, oc = own(cid, det_k[j])
            if mode == "live" and alarms and locked[cid] >= 0 and det_k[j] - k_off[cid] >= cw:
                a0 = ptr[cid]
                rc = CUMC[a0 + det_k[j]] - CUMC[a0 + det_k[j] - cw]  # recent class window
                kr = int(np.argmax(rc))
                srt = np.sort(rc)
                if kr != g.team[locked[cid]] and srt[-1] - np.logaddexp(srt[0], srt[1]) >= log_pt:
                    stats["class_alarms"] += 1
                    alarm(cid, j, f, "class_alarm", {"recent_class": kr})
                    o, oc = own(cid, det_k[j])
            srt = np.sort(oc)
            cls = int(np.argmax(oc))
            if cls != OFFICIAL and srt[-1] - np.logaddexp(srt[0], srt[1]) >= log_pt:
                if "team" in cues_used and d.cls_obs[j] >= 0 and d.cls_obs[j] != cls:
                    stats["colour_hold"] += 1  # this box shows another class than its chain: HOLD (swap or misread)
                    contra[j] = True
                    agree[cid] = 0
                    if first_bad[cid] < 0:
                        first_bad[cid] = det_k[j]
                    continue
                if "team" in cues_used and agree[cid] < latch_n:  # COLOUR LATCH: not yet latch_n agreeing boxes in a row
                    blocked[j] = True
                    stats["latch_hold"] += 1
                if d.cls_obs[j] >= 0:
                    agree[cid] += 1
                    if agree[cid] > latch_n:
                        first_bad[cid] = -1
                if "team" in cues_used and det_k[j] - k_off[cid] >= cw:  # CLASS WINDOW: the last class_window_s agree too
                    a0 = ptr[cid]
                    rc = CUMC[a0 + det_k[j]] - CUMC[a0 + det_k[j] - cw]
                    srt = np.sort(rc)
                    if int(np.argmax(rc)) != cls or srt[-1] - np.logaddexp(srt[0], srt[1]) < log_pt:
                        stats["class_window_hold"] += 1
                        continue
                # KIT FIT (relative): the chain's own cues may not fit a player of the other team better than its own team
                if o[team_idx[1 - cls]].max() - o[team_idx[cls]].max() > prm["kit_fit_nats"]:
                    stats["kit_fit_hold"] += 1
                    continue
                per_team[cls].append((j, cid, o))
        for team, items in per_team.items():
            if not items:
                continue
            cand = np.where(g.cand[f] & (g.team == team))[0]
            if len(cand) == 0:
                continue
            bench = np.where(~g.cand[f] & (g.team == team))[0]
            n, m = len(items), len(cand)
            S = np.zeros((n, m))
            dummy = np.zeros(n)
            unseen = max(0, m - n - seen[team])  # candidates not visible anywhere in this frame could be hiding
            eps_f = prm["leak_min"] + prm["leak_eps"] * unseen / m
            for r, (j, cid, o) in enumerate(items):
                if mode == "live":
                    lp = np.log(_restricted_prior(mix[cid], cand, eps_f))
                else:
                    lp = np.log(_restricted_prior(fwd_mix[cid], cand, eps_f)) + np.log(_restricted_prior(bwd_mix[cid], cand, eps_f))
                S[r] = lp + o[cand]
                ref = (np.logaddexp.reduce(o[bench]) - math.log(len(bench))) if len(bench) else o[cand].max()
                dummy[r] = log_dummy + ref + math.log(1.0 / m)
            D_ = max(1, n - m)  # NOT IN THE LINEUP: at least one dummy label in every team problem
            Sx = np.hstack([S, np.repeat(dummy[:, None], D_, 1)])
            marg, exact = joint_marginals(Sx, prm["max_enum"])
            if not exact:
                stats["enum_fallback_frames"] += 1
            dm = marg[:, m:].sum(1)  # mass on NOT IN THE LINEUP
            marg = marg[:, :m]
            map_lab = None
            if not abstain:
                Sm = Sx.copy()
                for r, (j, cid, o) in enumerate(items):
                    if mode == "live" and locked[cid] >= 0 and locked[cid] in cand:
                        Sm[r] = -1e9
                        Sm[r, int(np.where(cand == locked[cid])[0][0])] = 1e9
                rr, cc = linear_sum_assignment(-Sm)
                map_lab = {int(r_): int(cand[c_]) if c_ < m else HOLD for r_, c_ in zip(rr, cc)}
            for r, (j, cid, o) in enumerate(items):
                mrow = marg[r]
                full = np.zeros(g.n)
                full[cand] = mrow
                b = int(np.argmax(mrow))
                srt = np.sort(S[r])
                margin = S[r, b] - (srt[-2] if m > 1 else -np.inf)  # chain evidence margin (no elimination)
                MARGF[j], DMASS[j], in_team[j] = full, dm[r], True
                if mode == "offline":
                    mean_marg[cid] += full
                    SNEF[j, cand] = S[r]
                    continue
                last_marg[cid] = full
                best[j], best_post[j] = cand[b], mrow[b]
                L0 = locked[cid]
                kj = det_k[j]
                # LINEUP CONFLICT: a roster player outside the lineup fits the chain better than every candidate
                bbest = int(bench[int(np.argmax(o[bench]))]) if len(bench) else -1
                if bbest >= 0 and o[bbest] - o[cand].max() >= prm["lineup_conflict_nats"]:
                    if lc_since[cid] < 0:
                        lc_since[cid] = f
                    if not lc_done[cid] and f - lc_since[cid] >= lc_n:
                        lc_done[cid] = True
                        stats["lineup_conflicts"] += 1
                        log.append({"kind": "lineup_conflict", "frame": f, "chain": int(cid), "better": bbest,
                                    "nats": round(float(o[bbest] - o[cand].max()), 2)})
                else:
                    lc_since[cid] = -1
                if L0 >= 0:
                    if L0 not in cand:
                        locked[cid] = -1
                        state[j] = ST["RELEASED"]
                        stats["releases"] += 1
                        log.append({"kind": "release_substitution", "frame": f, "chain": int(cid), "from": int(L0)})
                    elif alarms and bbest >= 0 and o[bbest] - o[L0] >= prm["lineup_conflict_nats"]:
                        alarm(cid, j, f, "lineup_conflict", {"better": bbest})  # SM-11
                        stats["lineup_conflicts"] += 1
                        lc_done[cid] = True
                        post[j] = mrow[b]
                        continue
                    elif alarms and full[L0] < p_unlock:
                        stats["alarms"] += 1
                        alarm(cid, j, f, "alarm", {"posterior": round(float(full[L0]), 4)})
                        post[j] = mrow[b]
                        continue
                    else:
                        if alarms and kj - k_off[cid] >= aw:  # WINDOW ALARM: the last alarm_window_s of own cues
                            wv = CUM[ptr[cid] + kj] - CUM[ptr[cid] + kj - aw]
                            if -roster_margin(wv, L0) >= prm["alarm_window_nats"]:
                                stats["window_alarms"] += 1
                                alarm(cid, j, f, "window_alarm", {})
                                k_off[cid] = max(k_off[cid], kj - aw + 1)  # the row says where the evidence restarts
                                log[-1]["restart_frame"] = int(d.frame[chains[cid].dets[k_off[cid]]])
                                post[j] = mrow[b]
                                continue
                        post[j] = full[L0]
                        if not blocked[j] and boundary_ok(cid, kj, L0):
                            label[j] = L0
                            held[int(L0)] = (f, int(cid))
                        continue
                n_cue = CUMN[ptr[cid] + kj] - (CUMN[ptr[cid] + k_off[cid] - 1] if k_off[cid] > 0 else 0)
                Lb = int(cand[b])
                # OWN-CUE SUPPORT over the roster: own cues must favour the label over every teammate, lineup or not
                own_ok = n_cue >= 1 and roster_margin(o, Lb) >= own_min
                if mrow[b] >= p_lock and margin >= prm["min_evidence_nats"] and own_ok and twin_ok(cid, kj, Lb) \
                        and fit_ok(cid, kj, Lb):
                    h = held.get(Lb)
                    if h is not None and h[1] != cid and f - h[0] <= held_n and h[1] not in chains[cid].parents:
                        stats["held_block"] += 1  # HELD: the label is reserved for the children of its last holder
                        post[j] = mrow[b]
                        continue
                    locked[cid] = Lb
                    state[j] = ST["LOCKED"]
                    post[j] = mrow[b]
                    if not blocked[j] and boundary_ok(cid, kj, Lb):
                        label[j] = Lb
                        held[Lb] = (f, int(cid))
                elif not abstain:
                    label[j], post[j] = map_lab.get(r, HOLD), mrow[b]  # forced labels ignore the latch (config full_forced)
                else:
                    post[j] = mrow[b]
        if mode == "live":  # ID-INV-1 guard (reachable only through the non-exact fallback or forced MAP)
            lab = label[lo:hi]
            vals, cnt = np.unique(lab[lab >= 0], return_counts=True)
            for v in vals[cnt > 1]:
                stats["dup_guard"] += 1
                log.append({"kind": "invariant_break", "invariant": "ID-INV-1", "frame": f, "label": int(v)})
                label[lo:hi][lab == v] = HOLD

    if mode == "offline":
        for c in chains:
            if mean_marg[c.cid].sum() == 0:
                continue
            L = int(np.argmax(mean_marg[c.cid]))
            js = c.dets[in_team[c.dets]]
            if len(js) == 0:
                continue
            sL = SNEF[js, L].astype(float)
            oth = SNEF[js].astype(float)
            oth[:, L] = -np.inf
            margin = sL - oth.max(1)
            pL = MARGF[js, L].astype(float)
            post[js] = pL
            best[js], best_post[js] = L, pL
            otot = CUM[ptr[c.cid + 1] - 1]          # the chain's own evidence (whole chain)
            rmar = roster_margin(otot, L)           # OWN-CUE SUPPORT over the roster (candidates and non-candidates)
            gate = fit_ok(c.cid, 0, L) and boundary_ok(c.cid, 0, L)   # KIT FIT (absolute), BOUNDARY
            own_ok = np.full(len(js), bool(rmar >= own_min and CUMN[ptr[c.cid + 1] - 1] >= 1 and gate))
            if abstain:  # LINEUP CONFLICT: a roster player outside the lineup fits better than every candidate
                cset = np.isfinite(SNEF[js]).any(0)
                bench_c = team_idx[int(g.team[L])]
                bench_c = bench_c[~cset[bench_c]]
                if len(bench_c) and len(js) >= lc_n:
                    bb = int(bench_c[int(np.argmax(otot[bench_c]))])
                    gap_ = float(otot[bb] - otot[cset].max())
                    if gap_ >= prm["lineup_conflict_nats"]:
                        stats["lineup_conflicts"] += 1
                        log.append({"kind": "lineup_conflict", "frame": int(d.frame[js[0]]), "frame_last": int(d.frame[js[-1]]),
                                    "chain": int(c.cid), "better": bb, "nats": round(gap_, 2)})
            if abstain:
                kk = np.where(contra[c.dets])[0]  # offline the latch also covers the boxes before a contradicting box
                for s_ in range(1, latch_n + 1):
                    blocked[c.dets[kk[kk - s_ >= 0] - s_]] = True
                own_ok &= ~blocked[js]
                ok = np.isfinite(sL) & (pL >= p_lock) & (margin >= prm["min_evidence_nats"]) & own_ok \
                    & twin_ok(c.cid, 0, L)
                # OD-8 probable tier (offline only): where the locked tier abstains but the posterior and the chain's
                # own cues pass the lower bar; flagged, shown to viewers only, never written to `label`
                own_p = bool(rmar >= prm["probable_own_margin_nats"] and CUMN[ptr[c.cid + 1] - 1] >= 1 and gate) & ~blocked[js]
                pr = np.isfinite(sL) & ~ok & (pL >= prm["p_probable"]) & (margin >= prm["probable_min_evidence_nats"]) \
                    & own_p & twin_ok(c.cid, 0, L, prm["probable_twin_jersey_nats"])
                probable[js[pr]] = L
            else:
                ok = np.isfinite(sL)
            label[js[ok]] = L
        if abstain:
            _bracket(d, g, chains, EV, dense, label, probable, mode, prm, stats)
            # WINDOW CHECK (offline form of the WINDOW ALARM): no label on the boxes of any window of alarm_window_s in
            # which the chain's own cues favour another roster teammate over the label by >= alarm_window_nats
            for c in chains:
                n_c = len(c.dets)
                if c.kind == "amb" or n_c <= aw:
                    continue
                both = np.where(label[c.dets] >= 0, label[c.dets], probable[c.dets])
                labs = np.unique(both[both >= 0])
                if len(labs) == 0:
                    continue
                cum = CUM[ptr[c.cid]:ptr[c.cid + 1]]
                W = cum[aw:] - cum[:-aw]            # window k covers boxes k + 1 .. k + aw
                for L in labs:
                    oth = team_idx[int(g.team[L])]
                    oth = oth[oth != L]
                    bad = np.where(W[:, oth].max(1) - W[:, L] >= prm["alarm_window_nats"])[0] if len(oth) else []
                    if len(bad) == 0:
                        continue
                    hit = np.zeros(n_c + 1, dtype=np.int64)
                    np.add.at(hit, bad + 1, 1)
                    np.add.at(hit, np.minimum(bad + aw + 1, n_c), -1)
                    drop = c.dets[(np.cumsum(hit[:n_c]) > 0) & (both == L)]
                    stats["window_hold"] += int(np.sum(label[drop] >= 0))
                    label[drop] = HOLD
                    probable[drop] = HOLD
        stats["probable_dup_guard"] = 0
        for f in range(d.n_frames):
            lo, hi = d.fstart[f], d.fstart[f + 1]
            lab = label[lo:hi]
            vals, cnt = np.unique(lab[lab >= 0], return_counts=True)
            for v in vals[cnt > 1]:
                stats["dup_guard"] += 1
                log.append({"kind": "invariant_break", "invariant": "ID-INV-1", "frame": f, "label": int(v)})
                label[lo:hi][lab == v] = HOLD
            # OD-8: a probable label never repeats a locked label or another probable label in the frame
            pb = probable[lo:hi]
            if np.any(pb >= 0):
                both = np.concatenate([label[lo:hi][label[lo:hi] >= 0], pb[pb >= 0]])
                vals, cnt = np.unique(both, return_counts=True)
                for v in vals[cnt > 1]:
                    stats["probable_dup_guard"] += 1
                    pb[pb == v] = HOLD
        stats["probable_labels"] = int(np.sum(probable >= 0))
    elif abstain:
        _bracket(d, g, chains, EV, dense, label, probable, mode, prm, stats)
    cand_l, cand_open, cand_kind = candidate_lists(d, g, chains, det_chain, label, MARGF, DMASS, in_team, mode, prm)
    return Result(label, post, log, chains, det_chain, stats, probable, best, best_post, cand_l, cand_open, cand_kind,
                  state if mode == "live" else None)


# --------------------------------------------------------------------------------------
# Position noise (YAML tracklets, SIGMA ESTIMATE)
# --------------------------------------------------------------------------------------
def estimate_sigma_p(d: Dets, prm=None, max_frames=3000):
    """sigma_p of a game from the detections themselves: for every isolated box (no other box within isolation_m) the
    nearest box of the frame before and of the frame after within isolation_m / 2 give a second difference
    x[f + 1] - 2 x[f] + x[f - 1] per axis (constant velocity cancels); sigma = sigma_est_scale x 1.4826 x median |second
    difference| / sqrt(6), clamped to [sigma_floor_m / sqrt(2), sigma_est_max_m]. Frames are sampled evenly."""
    prm = prm or P
    iso, reach = prm["isolation_m"], prm["isolation_m"] / 2
    lo, hi = prm["sigma_floor_m"] / math.sqrt(2), prm["sigma_est_max_m"]
    fs = np.arange(1, d.n_frames - 1)
    fs = fs[~d.cut[fs] & ~d.cut[fs + 1]]
    if len(fs) > max_frames:
        fs = fs[np.linspace(0, len(fs) - 1, max_frames).astype(int)]
    out = []
    for f in fs:
        a, b, c = (d.xy[d.fstart[k]:d.fstart[k + 1]] for k in (f - 1, f, f + 1))
        if len(a) == 0 or len(b) == 0 or len(c) == 0:
            continue
        dbb = np.hypot(b[:, None, 0] - b[None, :, 0], b[:, None, 1] - b[None, :, 1])
        np.fill_diagonal(dbb, np.inf)
        for i in np.where(dbb.min(1) >= iso)[0] if len(b) > 1 else [0]:
            da = np.hypot(a[:, 0] - b[i, 0], a[:, 1] - b[i, 1])
            dc = np.hypot(c[:, 0] - b[i, 0], c[:, 1] - b[i, 1])
            ia, ic = int(np.argmin(da)), int(np.argmin(dc))
            if da[ia] < reach and dc[ic] < reach:
                out.append(c[ic] - 2 * b[i] + a[ia])
    if len(out) < 30:
        return float(hi)  # too few isolated boxes to tell: assume the worst allowed noise (fewest labels, no risk)
    med = float(np.median(np.abs(np.array(out))))
    return float(np.clip(prm["sigma_est_scale"] * 1.4826 * med / math.sqrt(6), lo, hi))


# --------------------------------------------------------------------------------------
# Review rows (YAML swap_catch rule 4)
# --------------------------------------------------------------------------------------
def _true_runs(mask):
    """(start, end) index pairs, end inclusive, of the runs of True in a 1-D bool array."""
    if not mask.any():
        return []
    e = np.diff(np.r_[0, mask.astype(np.int8), 0])
    return list(zip(np.where(e == 1)[0], np.where(e == -1)[0] - 1))


def review_rows(d: Dets, g: Game, live: Result, off: Result, abstain=True, prm=None):
    """Rows of the review queue that need both passes or a whole game (written to the offline log).

    live_vs_offline: per live chain, every maximal run of boxes with a live label where the offline pass says another
    player (locked or probable tier). Where the offline pass only holds (offline_label -1) a run is a row when the
    chain is in doubt (it raised a live alarm, or the offline pass names another player somewhere on it) or when the
    run is longer than review_hold_s; a short live label that offline merely does not confirm is not a row.
    review_hold (a): every clean offline chain that entered a team problem and has at least review_chain_s of boxes
    on HOLD. review_hold (b): every
    lineup label that is on no box for review_hold_s while an unlabelled clean chain of its team colour is in view
    (a cut ends the run). No truth is used: these are the rows a reviewer would get."""
    prm = prm or P
    rows = []
    hold_n = frames(prm["review_hold_s"], d.dt)
    offl = np.where(off.label >= 0, off.label, off.probable) if off.probable is not None else off.label
    alarmed = {int(x["chain"]) for x in live.log if "split_frame" in x}
    for c in live.chains:
        if c.kind == "amb" or len(c.dets) == 0:
            continue
        js = c.dets
        ll, ol = live.label[js], offl[js]
        if not (ll >= 0).any():
            continue
        fr = d.frame[js]
        diff = (ll >= 0) & (ol >= 0) & (ol != ll)
        doubt = c.cid in alarmed or bool(diff.any())  # the chain raised an alarm, or the offline pass names another player
        for a, b in _true_runs((ll >= 0) & (ol != ll)):
            cuts = np.where((ll[a + 1:b + 1] != ll[a:b]) | (ol[a + 1:b + 1] != ol[a:b]))[0] + a + 1
            for u, v in zip(np.r_[a, cuts], np.r_[cuts - 1, b]):
                if doubt or ol[u] >= 0 or fr[v] - fr[u] + 1 > hold_n:
                    rows.append({"kind": "live_vs_offline", "chain": int(c.cid), "frame": int(fr[u]), "frame_last": int(fr[v]),
                                 "live_label": int(ll[u]), "offline_label": int(ol[u])})
    if not abstain:
        return rows
    chain_n = frames(prm["review_chain_s"], d.dt)
    clean = np.zeros(d.n, dtype=bool)
    for c in off.chains:
        if c.kind == "amb" or len(c.dets) == 0:
            continue
        if off.best is None or not (off.best[c.dets] >= 0).any():
            continue  # never in a team problem (an official, a chain without a sure team colour): nothing to confirm
        clean[c.dets] = True
        n_hold = int(np.sum(off.label[c.dets] < 0))
        if n_hold >= chain_n:
            rows.append({"kind": "review_hold", "chain": int(c.cid), "frame": int(d.frame[c.dets[0]]),
                         "frame_last": int(d.frame[c.dets[-1]]), "hold_s": round(n_hold * d.dt, 2)})
    F = d.n_frames
    emitted = np.zeros((F, g.n), dtype=bool)
    em = off.label >= 0
    emitted[d.frame[em], off.label[em]] = True
    unl = np.zeros((F, 2), dtype=bool)  # an unlabelled box of a clean chain in this team's colour is in view
    for t in (0, 1):
        unl[d.frame[clean & ~em & (d.cls_obs == t)], t] = True
    seg = np.cumsum(d.cut.astype(np.int64))
    for L in range(g.n):
        need = g.cand[:F, L] & ~emitted[:, L] & unl[:, int(g.team[L])]
        for a, b in _true_runs(need):
            cuts = np.where(seg[a + 1:b + 1] != seg[a:b])[0] + a + 1
            for u, v in zip(np.r_[a, cuts], np.r_[cuts - 1, b]):
                if v - u + 1 >= hold_n:
                    rows.append({"kind": "review_hold", "label": int(L), "frame": int(u), "frame_last": int(v),
                                 "hold_s": round((v - u + 1) * d.dt, 2)})
    return rows


# --------------------------------------------------------------------------------------
# One call
# --------------------------------------------------------------------------------------
def run(d: Dets, g: Game, cfg: dict, sigma_p: float | None, prm=None):
    """Full pipeline -> {'live': Result, 'offline': Result, 'n_tracklets': .., ...}. sigma_p None: estimated from the
    detections (SIGMA ESTIMATE); the harness passes a value so that the error of the estimate can be studied apart."""
    prm = prm or P
    if sigma_p is None:
        sigma_p = estimate_sigma_p(d, prm)
    mode = cfg.get("tracklets", "pure")
    cues = set(cfg.get("cues", ["team", "jersey", "appearance", "height", "gait"]))
    trks, det_trk, groups = build_tracklets(d, sigma_p, mode, prm, cues)
    chains = link_chains(trks, det_trk, d, sigma_p, mode, prm, groups)
    CL = class_evidence(d, cues, prm)
    OWN = own_evidence(d, g, cues, prm)
    J = jersey_evidence(d, g, chains, cues, prm)
    EV = OWN + J
    conf = confusable_pairs(g, cues, prm)
    dense = np.any(OWN != 0, axis=1)  # boxes with an appearance / height / gait sample (BRACKET rule)
    live = solve(d, g, chains, EV, CL, cfg, "live", prm, J, conf, dense)
    split_log = []
    off_chains = chains
    if cfg.get("splits", True):
        EV_raw = OWN + jersey_evidence(d, g, chains, cues, prm, cap=False)
        del OWN
        off_chains, split_log = split_chains(chains, d, EV_raw, CL, g, prm)
        del EV_raw
    off = solve(d, g, off_chains, EV, CL, cfg, "offline", prm, J, conf, dense)
    off.log = split_log + off.log + review_rows(d, g, live, off, cfg.get("abstain", True), prm)
    reasons = {}
    for t in trks:
        reasons[t.reason] = reasons.get(t.reason, 0) + 1
    return {"live": live, "offline": off, "n_tracklets": len(trks), "n_chains": len(chains), "confusable_pairs": int(conf.sum() // 2),
            "n_chains_offline": len(off_chains), "end_reasons": reasons}
