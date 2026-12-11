#!/usr/bin/env python3
"""Offline tracklet linking inside one main-camera shot: join tracks that were cut by a lost detection or an occlusion.

  PYTHONPATH=src python tools/vision/link_tracklets.py SEGMENT.mp4 TRACKS_ROWS.json --out OUT_DIR [--max-gap 60] [--tau 0.9] [--pairs-sheet N]
A link needs: no camera cut in between, the last box of A carried by the camera motion to land near the first box of B
(radius grows with the gap at running speed), similar size and a similar kit colour (HSV histogram of the torso).
Output (private): links.json (id remap, link costs), numbers on stdout.
"""
import argparse, collections, json, os
import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment


def affine3(a):
    return np.array([[a[0], a[1], a[2]], [a[3], a[4], a[5]], [0, 0, 1.0]])


def torso_hist(im, b):
    w, h = b[2] - b[0], b[3] - b[1]
    x1, x2 = int(b[0] + 0.25 * w), int(b[0] + 0.75 * w); y1, y2 = int(b[1] + 0.15 * h), int(b[1] + 0.55 * h)
    x1, y1 = max(0, x1), max(0, y1)
    c = im[y1:y2, x1:x2]
    if c.size < 50:
        return None
    hsv = cv2.cvtColor(cv2.resize(c, (24, 32)), cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [12, 4], [0, 180, 0, 256]).ravel()
    return hist / (hist.sum() + 1e-9)


def bhatt(p, q):
    return float(np.sqrt(max(0.0, 1.0 - np.sum(np.sqrt(p * q)))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segment"); ap.add_argument("tracks"); ap.add_argument("--out", required=True)
    ap.add_argument("--max-gap", type=int, default=60); ap.add_argument("--tau", type=float, default=0.9)
    ap.add_argument("--hist-max", type=float, default=0.45); ap.add_argument("--pairs-sheet", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    d = json.load(open(a.tracks))
    cams = {f: (None if A is None else affine3(A)) for f, A in d["cams"]}
    tr = collections.defaultdict(list)
    for f, tid, box, sc in d["tracks"]:
        tr[tid].append((f, box))
    for t in tr.values():
        t.sort(key=lambda x: x[0])
    ids = sorted(tr)
    # appearance per tracklet from up to 10 sampled frames
    want = collections.defaultdict(list)
    for tid in ids:
        fr = tr[tid]
        for k in np.unique(np.linspace(0, len(fr) - 1, min(10, len(fr))).astype(int)):
            want[fr[k][0]].append((tid, fr[k][1]))
    cap = cv2.VideoCapture(a.segment); hist = collections.defaultdict(list)
    first, last = min(want), max(want); cap.set(cv2.CAP_PROP_POS_FRAMES, first)
    for f in range(first, last + 1):
        ok, im = cap.read()
        if not ok:
            break
        for tid, b in want.get(f, []):
            h_ = torso_hist(im, b)
            if h_ is not None:
                hist[tid].append(h_)
    H = {tid: np.mean(v, axis=0) for tid, v in hist.items() if v}

    def carry(f0, f1):
        M = np.eye(3)
        for f in range(f0 + 1, f1 + 1):
            A = cams.get(f)
            if A is None:
                return None
            M = A @ M
        return M

    cand = []
    for ia in ids:
        A = tr[ia]; fa, ba = A[-1]
        for ib in ids:
            B = tr[ib]; fb, bb = B[0]
            g = fb - fa
            if ia == ib or g < 1 or g > a.max_gap or ia not in H or ib not in H:
                continue
            M = carry(fa, fb)
            if M is None:
                continue
            ca = M @ np.array([(ba[0] + ba[2]) / 2, (ba[1] + ba[3]) / 2, 1.0]); ca = ca[:2] / ca[2]
            hA = ba[3] - ba[1]; hB = bb[3] - bb[1]
            cb = np.array([(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2])
            rad = 0.4 + 2.6 * g / 30.0
            dist = np.linalg.norm(cb - ca) / max(hA, 1.0)
            hd = bhatt(H[ia], H[ib])
            if dist > rad or hd > a.hist_max:
                continue
            cost = dist / rad + 2.0 * hd + 0.5 * abs(np.log(max(hB, 1) / max(hA, 1)))
            cand.append((cost, ia, ib, g, dist, hd))
    # one successor and one predecessor each: Hungarian on the candidate graph
    A_ids = sorted({c[1] for c in cand}); B_ids = sorted({c[2] for c in cand})
    links = []
    if cand:
        ai = {t: k for k, t in enumerate(A_ids)}; bi = {t: k for k, t in enumerate(B_ids)}
        C = np.full((len(A_ids), len(B_ids)), 1e3)
        info = {}
        for cost, x, y, g, dist, hd in cand:
            C[ai[x], bi[y]] = min(C[ai[x], bi[y]], cost); info[(x, y)] = (g, dist, hd)
        r, c = linear_sum_assignment(C)
        for x, y in zip(r, c):
            if C[x, y] < a.tau:
                links.append((A_ids[x], B_ids[y], float(C[x, y]), *info[(A_ids[x], B_ids[y])]))
    parent = {t: t for t in ids}
    for x, y, *_ in sorted(links, key=lambda l: l[2]):
        # follow x to its chain head; reject links that would put overlapping tracklets in one chain
        parent[y] = parent[x] if parent[x] == x else parent[x]
    # resolve chains
    def head(t):
        while parent[t] != t:
            t = parent[t]
        return t
    chains = collections.defaultdict(list)
    for t in ids:
        chains[head(t)].append(t)
    n_frames = max(f for f, _ in cams.items()) + 1 if cams else 0
    minutes = n_frames / 30 / 60
    res = {"tracklets_before": len(ids), "links": len(links), "tracklets_after": len(chains),
           "per_minute_before": round(len(ids) / minutes, 1), "per_minute_after": round(len(chains) / minutes, 1),
           "link_gap_frames_median": float(np.median([l[3] for l in links])) if links else 0}
    json.dump({"links": links, "remap": {str(t): head(t) for t in ids}, "result": res}, open(os.path.join(a.out, "links.json"), "w"))
    print(json.dumps(res, indent=1))
    if a.pairs_sheet and links:
        rng = np.random.default_rng(0); pick = rng.choice(len(links), min(a.pairs_sheet, len(links)), replace=False)
        tiles = []
        for k in pick:
            x, y, cost, g, dist, hd = links[k]
            row = []
            for tid, which in ((x, -1), (y, 0)):
                f, b = tr[tid][which]
                cap.set(cv2.CAP_PROP_POS_FRAMES, f); ok, im = cap.read()
                cx, cy = int((b[0] + b[2]) / 2), int((b[1] + b[3]) / 2); hh = int(max(b[3] - b[1], 40) * 0.7)
                crop = im[max(0, cy - hh):cy + hh, max(0, cx - hh):cx + hh]
                crop = cv2.resize(crop, (110, 140)) if crop.size else np.zeros((140, 110, 3), np.uint8)
                cv2.putText(crop, f"{tid} f{f}", (2, 12), 0, 0.4, (0, 255, 255), 1); row.append(crop)
            tile = np.hstack(row); cv2.putText(tile, f"g{g} c{cost:.2f}", (2, 135), 0, 0.4, (0, 255, 0), 1); tiles.append(tile)
        cols = 4
        while len(tiles) % cols:
            tiles.append(np.zeros_like(tiles[0]))
        cv2.imwrite(os.path.join(a.out, "pairs.jpg"), np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]))


if __name__ == "__main__":
    main()
