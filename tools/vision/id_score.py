#!/usr/bin/env python3
"""Identity scores of a tracker against labelled boxes (decision record 03): ids per player per shot, IDF1,
association accuracy, purity and wrong-link share. Needs no video.

  PYTHONPATH=src python tools/vision/id_score.py --truth PRIVATE/truth_G30.json --pred PRIVATE/linked_rows.json [--iou 0.5] [--across-shots] [--agg results/vision/x.json]
Truth file: {"game": "G30", "tracks": [[frame, person id, [x1, y1, x2, y2]], ...], "cuts": [first frame of each new shot]}.
Prediction file: {"tracks": [[frame, id, box, score, tracklet id]], ...}; score and tracklet id are optional, and "cuts"
or "cams" (as written by m0_track.py, null at a cut) give the shots when the truth file has none.
Truth is only read for development training games; a file of any other game is refused.

Definitions (all at one IoU threshold, 0.5 unless --iou):
- A box pair matches when IoU >= threshold. True positives (TP) come from a one-to-one assignment per frame that
  maximises total IoU.
- IDF1: the one-to-one mapping of predicted ids to people with the most matching boxes (IDTP), 2 IDTP / (truth + predicted boxes).
- AssA: association accuracy as in HOTA, at this ONE threshold and with a plain per-frame assignment (HOTA averages
  over 19 thresholds and biases the assignment towards the global alignment; neither is done here). For every TP of
  person g with id p: TPA / (boxes of g + boxes of p - TPA), TPA = TPs of the same pair; AssA is the mean over TPs.
  DetA = TP / (truth + predicted - TP) is given beside it.
- Purity: share of a chain's matched boxes that sit on its main person, summed over chains (and the plain mean over chains).
- Wrong-link share: a link is a place where a chain passes from one tracklet to the next (tracklet ids in the
  prediction), or, without tracklet ids, where it resumes after frames in which the chain has no box at all (a box
  that is there but matches nobody is no gap). A link is wrong when the person matched before and after differ. Swaps counts every change of person inside a chain, linked or not.
- Ids per player per shot: distinct predicted ids matched to one person within one shot, averaged over (person, shot).
By default identities are judged inside shots only (a person and an id are both cut at every shot boundary), because
pass 2 links inside shots and only team plus number may name a player across them. --across-shots judges them whole.
"""
import argparse, collections, json, re
import numpy as np
from scipy.optimize import linear_sum_assignment
from msu_alpha.vision.track import iou_matrix

TRAIN_GAMES = frozenset({"G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"})


def load_truth(path) -> dict:
    """Read a truth file, refusing anything that is not a development training game: the file must name its game in
    "game", and neither that nor any game code in the path may be outside G30-G36 and G38 (holdout and gold stay unread)."""
    named = {g.upper() for g in re.findall(r"G\d\d|(?<![A-Za-z])g\d\d", str(path))}
    if named - TRAIN_GAMES:
        raise PermissionError(f"refused: {sorted(named - TRAIN_GAMES)} in the path is not a development training game")
    d = json.load(open(path))
    if d.get("game") not in TRAIN_GAMES:
        raise PermissionError(f"refused: truth file names game {d.get('game')!r}, not a development training game")
    return d


def cuts_of(d: dict) -> list[int]:
    """First frame of each new shot from a tracks file: "cuts" if present, else frames whose camera motion is null."""
    return sorted(d["cuts"]) if "cuts" in d else sorted(f for f, A in d.get("cams", []) if A is None)


def by_frame(rows, cuts, local: bool) -> dict:
    """rows [frame, id, box, (score), (tracklet)] -> {frame: [(key, box, tracklet, shot, id)]}; key is (shot, id) when local."""
    out = collections.defaultdict(list); cuts = np.asarray(sorted(cuts)); seen = set()
    for r in rows:
        f = int(r[0]); shot = int(np.searchsorted(cuts, f, side="right"))
        if (f, r[1]) in seen:  # one identity in two places at once would be counted twice in every score
            raise ValueError(f"id {r[1]!r} has more than one box in frame {f}")
        seen.add((f, r[1])); out[f].append(((shot, r[1]) if local else r[1], r[2], r[4] if len(r) > 4 else None, shot, r[1]))
    return out


def score(truth_rows, pred_rows, cuts=(), iou_thr: float = 0.5, across_shots: bool = False) -> dict:
    """All scores of the module docstring from truth and prediction rows; returns a flat dict of numbers with their n."""
    T, P = by_frame(truth_rows, cuts, not across_shots), by_frame(pred_rows, cuts, not across_shots)
    has_parts = any(len(r) > 4 and r[4] is not None for r in pred_rows)
    n_g, n_p, ov, tpa = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    seq = collections.defaultdict(list)  # predicted key -> [(frame, person key, tracklet)] over its TPs
    rank = {}  # (predicted key, frame) -> how many boxes the chain had before that frame
    per_shot = collections.defaultdict(set)  # (shot, person id) -> predicted ids matched there
    for f in sorted(set(T) | set(P)):
        t, p = T.get(f, []), P.get(f, [])
        for k, *_ in t: n_g[k] += 1
        for k, *_ in p: rank[(k, f)] = n_p[k]; n_p[k] += 1
        for _, _, _, shot, gid in t: per_shot[(shot, gid)]  # a person seen in a shot counts even if never matched
        if not t or not p:
            continue
        iou = iou_matrix(np.array([x[1] for x in t], float), np.array([x[1] for x in p], float))
        for i, j in zip(*np.where(iou >= iou_thr)):
            ov[(t[i][0], p[j][0])] += 1
        for i, j in zip(*linear_sum_assignment(-iou)):
            if iou[i, j] >= iou_thr:
                tpa[(t[i][0], p[j][0])] += 1; seq[p[j][0]].append((f, t[i][0], p[j][2])); per_shot[(t[i][3], t[i][4])].add(p[j][4])
    n_truth, n_pred, tp = sum(n_g.values()), sum(n_p.values()), sum(tpa.values())
    gs, ps = sorted(n_g, key=repr), sorted(n_p, key=repr)
    M = np.array([[ov[(g, p)] for p in ps] for g in gs]).reshape(len(gs), len(ps))
    idtp = int(M[linear_sum_assignment(M, maximize=True)].sum()) if M.size else 0
    main = collections.defaultdict(collections.Counter)
    for (g, p), c in tpa.items():
        main[p][g] = c
    links = wrong = swaps = 0
    for p, s in seq.items():
        for (f0, g0, k0), (f1, g1, k1) in zip(s, s[1:]):
            link = k0 != k1 if has_parts else rank[(p, f1)] - rank[(p, f0)] < f1 - f0  # the chain itself misses a frame in between
            links += link; wrong += link and g0 != g1; swaps += g0 != g1
    seen = [len(v) for v in per_shot.values() if v]
    return {"iou_threshold": iou_thr, "judged": "whole clip" if across_shots else "inside shots",
            "truth_boxes": n_truth, "predicted_boxes": n_pred, "true_positives": tp,
            "people": len({k[1] for k in per_shot}), "person_shots": len(per_shot), "predicted_ids": len(n_p),
            "ids_per_player_per_shot": round(float(np.mean(seen)), 3) if seen else None, "person_shots_never_matched": len(per_shot) - len(seen),
            "idf1": round(2 * idtp / max(n_truth + n_pred, 1), 4), "idtp": idtp,
            "assa": round(sum(c * c / (n_g[g] + n_p[p] - c) for (g, p), c in tpa.items()) / max(tp, 1), 4),
            "deta": round(tp / max(n_truth + n_pred - tp, 1), 4),
            "purity": round(sum(max(c.values()) for c in main.values()) / max(tp, 1), 4),
            "purity_mean_over_chains": round(float(np.mean([max(c.values()) / sum(c.values()) for c in main.values()])), 4) if main else None,
            "links": int(links), "links_are": "tracklet changes" if has_parts else "resumptions after missing frames",
            "wrong_links": int(wrong), "wrong_link_share": round(wrong / links, 4) if links else None, "swaps": int(swaps)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--truth", required=True); ap.add_argument("--pred", required=True)
    ap.add_argument("--iou", type=float, default=0.5); ap.add_argument("--across-shots", action="store_true")
    ap.add_argument("--agg", default="", help="write the aggregate scores here (no per-player rows)")
    a = ap.parse_args()
    truth = load_truth(a.truth); pred = json.load(open(a.pred))
    res = {"game": truth["game"], **score(truth["tracks"], pred["tracks"], cuts_of(truth) or cuts_of(pred), a.iou, a.across_shots)}
    print(json.dumps(res, indent=1))
    if a.agg:
        json.dump(res, open(a.agg, "w"), indent=1)


if __name__ == "__main__":
    main()
