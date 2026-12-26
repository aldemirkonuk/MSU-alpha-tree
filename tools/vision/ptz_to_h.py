#!/usr/bin/env python3
"""From the clicked-keyframe camera to the tools that need a court registration: turn one private record of
tools/vision/ptz_sequence.py --loo-clip (ptzloo_<game>_<still>_rows.json and ..._H.npy) into the --H and --H-rows inputs of
m0_track.py, params_run.py and params_by_possession.py, and split tracks at the cuts found on the way.
  PYTHONPATH=src python tools/vision/ptz_to_h.py --rows PRIVATE/ptzloo_G32_X_rows.json --H PRIVATE/ptzloo_G32_X_H.npy --out PRIVATE_DIR
      [--game G32] [--summary aggregate.json]                    writes PRIVATE_DIR/H_per_frame.npy and PRIVATE_DIR/register_rows.json
      [--bridge]                                                 also writes PRIVATE_DIR/H_bridged.npy and PRIVATE_DIR/bridged_rows.json
  PYTHONPATH=src python tools/vision/ptz_to_h.py --split-tracks RUN/tracks_rows.json --H-rows PRIVATE_DIR/register_rows.json
      --tracks-out PRIVATE/tracks_split.json [--tracks-accepted PRIVATE/tracks_accepted.json] [--summary aggregate.json]
  PYTHONPATH=src python tools/vision/ptz_to_h.py --selfcheck      known answers, no file is read
Training games only: the game in the file name is checked before the file is opened, the game in the record after.

Axes. Both kinds of H map COURT METRES TO PICTURE PIXELS on the floor frame of msu_alpha.vision.court: x across the floor (0 =
the line through the two rims), y along it from under the NEAR RIM (near end line -1.60, far end line 27.05, not 0 and 28.65).
So nothing is turned, mirrored or inverted here; m0_track.py and params_run.py invert H themselves. "near" is the end that lies
to the RIGHT in the picture of a main camera standing at x > 0 (the convention of ptz.resolve_names).

Frames. Only accepted frames keep their homography; every other frame gets NaN and the status "none", which no reader uses.
An accepted frame is "flow" when it goes on from the accepted frame before it, "search" when it starts a new piece; readers
of "search" (params.Registered) never smooth or difference across it. A new piece starts
  - at the first accepted frame and after every gap (one frame or more without an accepted camera), and
  - at a jump, looked for across gaps of up to MAX_GAP frames: nine picture points are read as floor points in both frames, and their step is compared with the step per frame
    just before and just after (the camera pans, so the step itself is no error). Off by more than JUMP_M from both = a jump.
    JUMP_M is set by its consequence: a step of d metres fakes at most 2 d m/s in the catalogue's speed (15-frame average, then a
    difference over 10 frames), so 0.25 m keeps the fake under 0.5 m/s, the catalogue's line for standing.
A jump above CUT_M is taken for a cut between two shots of the main camera: --split-tracks gives every track that lives on
both sides of it a new id from the cut on. Where no neighbouring pair exists the step itself is held against CUT_M. On the 13 training clips known when this was written two jumps lie at 4.7 and 5.9 m (both
seen to be cuts) and the next largest at 1.0 m; CUT_M = 2 m was put into that empty range AFTER reading it. A cut that falls
into a longer stretch without an accepted camera is not seen here: m0_track.py's own cut test has to end the tracks there.
--tracks-accepted writes the split tracks a second time with their boxes on accepted frames only. params_run.py should be given
THAT file: it keeps close-ups and other cameras out of the box and pose parameters. (Until 2026-12-25 the moving average of
params.py also bent speeds beside a gap by up to 35% when a track went on through frames without a position; it now fits a line.)

--bridge (opt-in, decision record 02, bridging): the same two files as without it, to the last bit, and beside them the clip with
its short camera gaps filled, exactly as tools/vision/camera_track.py --write makes it. The limit and the settings are those of
the adopted result (BRIDGE_RESULT); it refuses when that is not adopted, or when the fill code or a setting is no longer the
confirmed one. A filled camera is not a measurement. It stands in the bridged files only: register_rows.json never holds one.
Read them with --bridged-H, --bridged-rows and --bridged-tracks of params_run.py and params_by_possession.py."""
import argparse, hashlib, json, os, re, sys
from pathlib import Path
import numpy as np
from msu_alpha.vision import court, param_error, ptz

PREFIX = "ptzloo_"
JUMP_M, CUT_M, MAX_GAP = 0.25, 2.0, 5
BRIDGE_RESULT = Path(__file__).resolve().parents[2] / "results" / "vision" / "camera_track_g32_g35.json"
BRIDGE_CODE = "038c1ee9a560de289e28a0c3498b3acaaf39dd0148a9f404ce0eec55b56a77d9"   # sha256 of src/msu_alpha/vision/camera_track.py as frozen before the confirmation
NEW, ON, OFF = "search", "flow", "none"          # the status words the readers know: a new piece, going on, not registered
GRID = tuple((x, y) for x in (0.1, 0.5, 0.9) for y in (0.45, 0.65, 0.85))   # shares of the picture; all on the floor side of the horizon in a main-camera view


def training(game: str) -> str:
    try:
        param_error.require_training(game)
    except ValueError as e:
        raise SystemExit(str(e))
    return game


def outside_repo(path: str, flag: str) -> None:
    p = Path(path).resolve(); repo = Path(__file__).resolve().parents[2]
    if any(q.exists() and q.samefile(repo) for q in (p, *p.parents)):  # the folder itself, not its spelling: a Mac's disk ignores upper and lower case
        raise SystemExit(f"{flag} is inside the repository: per-frame rows, homographies and tracks are private, write them outside it")


def no_other_game(path: str, flag: str) -> None:
    """Refuses a path that names a game that is not a training game, in a folder or in the file name, before it is opened."""
    for g in re.findall(r"(?<![A-Za-z0-9])G\d+(?![A-Za-z0-9])", str(path)):
        try:
            training(g)
        except SystemExit as e:
            raise SystemExit(f"{flag}: {e}")


def floor_steps(Hs: np.ndarray, frames: list[int], picture) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For accepted frames in order: gap[i] = frames from frames[i] to frames[i + 1]; off[i] = how far (m, worst grid
    point) the floor's step between them is from the step expected from the pair before or after, whichever fits better,
    inf where no neighbouring pair within MAX_GAP exists to say what the camera was doing; and step[i] = the step itself."""
    px = np.array(GRID) * (picture[1], picture[0])
    X = np.array([court.apply_h(np.linalg.inv(Hs[f]), px) for f in frames]).reshape(len(frames), len(px), 2)
    gap = np.diff(frames); D = np.diff(X, axis=0); near = gap <= MAX_GAP + 1; off = np.full(len(gap), np.inf)
    for i in range(len(gap)):
        for j in (i - 1, i + 1):
            if 0 <= j < len(gap) and near[j]:
                off[i] = min(off[i], float(np.hypot(*(D[i] - D[j] * (gap[i] / gap[j])).T).max()))
    return gap, off, np.hypot(D[..., 0], D[..., 1]).max(1)


def convert(rec: dict, H: np.ndarray, jump_m: float = JUMP_M, cut_m: float = CUT_M) -> tuple[np.ndarray, dict, dict]:
    """(homographies with NaN off the accepted frames, the private rows record, the aggregate) of one ptzloo record."""
    training(rec["game"]); rows = rec["rows"]; H = np.asarray(H, float); n = len(rows)
    if rec.get("frame_step") != 1 or [r["frame"] for r in rows] != list(range(n)) or H.shape != (n, 3, 3):
        raise SystemExit("the record does not hold every frame of the clip in order (frame_step 1) with one homography each; frame numbers would not be the tracker's")
    ok = [r["frame"] for r in rows if r["accepted"] is True]; pp = (rec["picture"][1] / 2.0, rec["picture"][0] / 2.0)
    for f in ok:  # the two files belong together: H must be the camera of the row
        want = ptz.homography(np.asarray(rec["C"], float), rows[f]["pan"], rows[f]["tilt"], rows[f]["f"], pp=pp)
        if not np.allclose(H[f], want, rtol=1e-6, atol=1e-9):
            raise SystemExit(f"frame {f}: the homography file does not hold the camera of the rows file; the two are of different runs")
    status = [OFF] * n; cuts, jumps, after_gap = [], [], []
    if ok:
        status[ok[0]] = NEW; gap, off, step = floor_steps(H, ok, rec["picture"])
        for g, d, whole, f in zip(gap, off, step, ok[1:]):
            long_gap = g > MAX_GAP + 1; jump = not long_gap and d > jump_m
            status[f] = NEW if g > 1 or jump else ON
            if g > 1:
                after_gap.append(f)
            if jump:
                jumps.append(f)
                if (d if np.isfinite(d) else whole) > cut_m:  # no neighbour to compare with: the whole step counts
                    cuts.append(f)
    Hs = np.full((n, 3, 3), np.nan); Hs[ok] = H[ok]
    num = lambda v: v if v is not None and np.isfinite(v) else None
    out = {"rows": [[f, status[f], num(rows[f]["score_max_m"]), rows[f]["n_sources"]] for f in range(n)], "cuts": cuts,
           "game": rec["game"], "still": rec["still"], "clip": rec["clip"], "row_fields": ["frame", "status", "largest disagreement of two keyframes, m", "keyframes matched"]}
    pieces = sum(s == NEW for s in status); px = np.array([[pp[0], 0.65 * rec["picture"][0]]])
    ends = np.array([court.apply_h(np.linalg.inv(H[f]), px)[0, 1] for f in ok]); div = court.court_block()["division_line_centre_y_m"]
    share = lambda a, b: round(a / b, 3) if b else None
    agg = {"what": "court registration of one training clip handed to the tracker and the parameters: accepted frames only", "game": rec["game"], "still": rec["still"],
           "frames": n, "accepted": len(ok), "accepted_share": share(len(ok), n), "with_a_camera_but_not_accepted": sum(r["pan"] is not None for r in rows) - len(ok),
           "pieces": pieces, "new_piece_after_a_gap": len(after_gap), "new_piece_at_a_jump": len(jumps), "of_them_cuts": len(cuts),
           "accepted_frames_looking_at_the_near_half": int((ends < div).sum()), "accepted_frames_looking_at_the_far_half": int((ends >= div).sum()),
           "settings": {"jump_m": jump_m, "cut_m": cut_m, "max_gap_frames": MAX_GAP}, "named_settings_of_the_registration": rec.get("named_settings", {}),
           "tier": "computable", "note": "no truth is read here; a jump says two frames disagree, not which is right"}
    return Hs, out, agg


def bridge(rec: dict, H: np.ndarray, reg: dict, result=None) -> tuple[np.ndarray, dict, dict]:
    """(homographies with the short gaps filled, the private bridged_rows record, counts) of one ptzloo record; reg = the rows
    record of convert() for it. The files of tools/vision/camera_track.py --write, with its refusals: the frozen settings are
    read from the public result, which holds them, because the private freeze file is on one machine only."""
    import camera_track as tool  # at call time: that tool imports this one
    out = json.loads(Path(result or BRIDGE_RESULT).read_text()); limit = out.get("choice", {}).get("chosen_limit_frames")
    if not out.get("adoption", {}).get("adopted") or limit is None:
        raise SystemExit("--bridge: the bridge is not adopted")
    if out.get("settings") != tool.settings() or hashlib.sha256(Path(tool.ct.__file__).read_bytes()).hexdigest() != BRIDGE_CODE:
        raise SystemExit("--bridge: the fill code or its settings are not the frozen ones: the confirmed test does not cover them")
    if "frames_per_second" not in rec:
        raise SystemExit("--bridge: the record does not say its frames per second")
    training(rec["game"]); tool.pcc.check_record(rec); b = tool.ct.bridge(tool.ct.Clip(rec, H, tool.rules()), limit)
    kept = {r[0] for r in reg["rows"] if r[1] == NEW} - {g["b"] for g in b["gaps"] if g["filled"]}
    n = lambda s: sum(r["camera_source"] == s for r in b["rows"])
    return b["H"], {"game": rec["game"], "still": rec["still"], "clip": rec["clip"], "limit_frames": limit, "breaks": sorted(kept), "cuts": reg["cuts"], "rows": b["rows"]}, \
        {"limit_frames": limit, "measured": n("measured"), "filled": n("filled"), "without_a_camera": n(None), "gaps": len(b["gaps"]), "gaps_filled": sum(g["filled"] for g in b["gaps"]), "pieces": len(kept),
         "note": "filled = a straight line between two accepted cameras, not a measurement; not counted as accepted anywhere"}


def split_tracks(data: dict, cuts: list[int]) -> tuple[dict, dict]:
    """tracks_rows.json with a new id, from each cut on, for every track that has boxes on both sides of it. New ids go on
    after the largest one, in order of cut and old id; every other field and every box stays as it was."""
    cuts = sorted(int(c) for c in cuts); side = lambda f: sum(f >= c for c in cuts)
    keys = {(int(r[1]), side(r[0])) for r in data["tracks"]}; first = {}
    for t, s in sorted(keys):
        first.setdefault(t, s)
    new = {}; nxt = max(first, default=0) + 1
    for s, t in sorted((s, t) for t, s in keys):
        if s == first[t]:
            new[t, s] = t
        else:
            new[t, s] = nxt; nxt += 1
    out = dict(data); out["tracks"] = [[r[0], new[int(r[1]), side(r[0])], *r[2:]] for r in data["tracks"]]
    return out, {"cuts": len(cuts), "track_ids_before": len(first), "track_ids_after": len(new), "tracks_that_crossed_a_cut": sum(1 for t in first if sum(k[0] == t for k in keys) > 1)}


def on_accepted(data: dict, rows: list) -> dict:
    """The tracks file with only the boxes of accepted frames (rows of register_rows.json); ids and boxes unchanged."""
    ok = {r[0] for r in rows if r[1] != OFF}
    return {**data, "tracks": [r for r in data["tracks"] if r[0] in ok]}


def example(cams, game: str = "G32", accepted=None, C=(24.3, 12.87, -8.5)) -> tuple[dict, np.ndarray]:
    """A ptzloo record of known cameras [(pan, tilt, f) per frame], for the known-answer checks here and in the tests."""
    accepted = [True] * len(cams) if accepted is None else accepted
    rows = [{"frame": i, "status": "keyframes", "pan": p, "tilt": t, "f": f, "n_sources": 3, "keyframes": [], "score_m": 0.1, "score_max_m": 0.1, "accepted": bool(a)}
            for i, ((p, t, f), a) in enumerate(zip(cams, accepted))]
    return ({"game": game, "still": "Drawn_1", "clip": "000_drawn.mp4", "C": list(C), "keyframes": {}, "picture": [720, 1280], "frame_step": 1, "rows": rows},
            np.array([ptz.homography(np.array(C), *c) for c in cams]).reshape(len(cams), 3, 3))


def aimed(C, x: float, y: float, f: float) -> tuple[float, float, float]:
    """Camera (pan, tilt, f) at C with the floor point (x, y) in the middle of the picture."""
    d = np.array([x, y, 0.0]) - C
    return float(np.arctan2(d[1], d[0])), float(np.arcsin(d[2] / np.linalg.norm(d))), float(f)


def selfcheck() -> dict:
    """A drawn camera with known answers: a pan at 6 m/s is no jump, a 0.6 m step is a new piece and no cut, a change of
    view is a cut, every gap starts a new piece, and a holdout game is refused."""
    C = np.array([24.3, 12.87, -8.5]); y = 3.0 + 0.2 * np.arange(60); y[20:] += 0.6; y[40:] += 9.0
    acc = np.ones(60, bool); acc[8:11] = False; acc[48:55] = False
    rec, H = example([aimed(C, 0.0, v, 2200.0) for v in y], accepted=acc); Hs, rows, agg = convert(rec, H)
    assert [r[0] for r in rows["rows"] if r[1] == NEW] == [0, 11, 20, 40, 55] and rows["cuts"] == [40]
    assert np.isfinite(Hs).all((1, 2)).tolist() == acc.tolist() and agg["accepted"] == 50 and agg["new_piece_at_a_jump"] == 2 and agg["new_piece_after_a_gap"] == 2
    data = {"tracks": [[f, t, [0, 0, 1, 1], 0.9] for f in range(38, 43) for t in (3, 7)] + [[41, 9, [0, 0, 1, 1], 0.9]], "balls": []}
    new, n = split_tracks(data, rows["cuts"])
    assert {r[1] for r in new["tracks"] if r[0] < 40} == {3, 7} and {r[1] for r in new["tracks"] if r[0] >= 40} == {9, 10, 11} and n["tracks_that_crossed_a_cut"] == 2
    try:
        convert({**rec, "game": "G26"}, H)
    except SystemExit:
        return {"ptz_to_h_selfcheck": "passed", "what": "drawn cameras, no footage"}
    raise AssertionError("a game that is not a training game was accepted")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for k in ("rows", "H", "out", "game", "summary", "split-tracks", "H-rows", "tracks-out", "tracks-accepted"):
        ap.add_argument("--" + k, default="")
    ap.add_argument("--bridge", action="store_true", help="also write H_bridged.npy and bridged_rows.json: camera gaps of a few frames filled with a line")
    ap.add_argument("--selfcheck", action="store_true"); a = ap.parse_args(argv)
    if a.selfcheck:
        print(json.dumps(selfcheck())); return
    if a.bridge and a.split_tracks:
        raise SystemExit("--bridge goes with --rows, --H and --out")
    if a.split_tracks:
        if not (a.H_rows and a.tracks_out):
            raise SystemExit("--split-tracks needs --H-rows (register_rows.json of this tool) and --tracks-out")
        for v, flag in ((a.split_tracks, "--split-tracks"), (a.H_rows, "--H-rows")):   # before either file is opened
            no_other_game(v, flag)
        for v, flag in ((a.tracks_out, "--tracks-out"), (a.tracks_accepted, "--tracks-accepted")):
            if v:
                outside_repo(v, flag)
        reg = json.load(open(a.H_rows))
        if "cuts" not in reg:
            raise SystemExit("--H-rows: this file has no list of cuts; it was not written by ptz_to_h.py")
        training(reg["game"]); data = json.load(open(a.split_tracks)); n = len(reg["rows"])
        if any(not 0 <= r[0] < n for r in data["tracks"]) or (data.get("cams") and len(data["cams"]) != n):  # cams: one entry per frame the tracker read
            raise SystemExit(f"--split-tracks: the tracks are not of the {n} frames of --H-rows; they belong to another clip or to a run that did not read the whole clip")
        new, agg = split_tracks(data, reg["cuts"]); json.dump(new, open(a.tracks_out, "w"))
        if a.tracks_accepted:
            ok = on_accepted(new, reg["rows"]); json.dump(ok, open(a.tracks_accepted, "w"))
            agg |= {"track_frames": len(new["tracks"]), "track_frames_on_accepted_frames": len(ok["tracks"]), "track_ids_on_accepted_frames": len({r[1] for r in ok["tracks"]})}
    else:
        if not (a.rows and a.H and a.out):
            raise SystemExit("needs --rows, --H and --out (or --split-tracks, or --selfcheck)")
        names = [re.fullmatch(PREFIX + r"((G\d+)_[A-Za-z0-9_-]+)" + end, os.path.basename(p)) for p, end in ((a.rows, r"_rows\.json"), (a.H, r"_H\.npy"))]
        if None in names or names[0][1] != names[1][1]:
            raise SystemExit(f"--rows and --H must be {PREFIX}<game>_<still>_rows.json and {PREFIX}<game>_<still>_H.npy of one clip")
        game = training(names[0][2])                                                 # before either file is opened
        if a.game and a.game != game:
            raise SystemExit(f"--game {a.game}, but the files are of {game}")
        outside_repo(a.out, "--out"); rec = json.load(open(a.rows))
        if rec["game"] != game or f"{game}_{rec['still']}" != names[0][1]:
            raise SystemExit("the record inside the rows file is of another game or clip than its file name")
        H = np.load(a.H); Hs, rows, agg = convert(rec, H); filled = bridge(rec, H, rows) if a.bridge else None; os.makedirs(a.out, exist_ok=True)
        np.save(os.path.join(a.out, "H_per_frame.npy"), Hs); json.dump(rows, open(os.path.join(a.out, "register_rows.json"), "w"), allow_nan=False)
        if filled:
            np.save(os.path.join(a.out, "H_bridged.npy"), filled[0]); agg["bridge"] = filled[2]
            Path(a.out, "bridged_rows.json").write_text(json.dumps(filled[1], allow_nan=False))
    if a.summary:
        json.dump(agg, open(a.summary, "w"), indent=1)
    print(json.dumps(agg, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
