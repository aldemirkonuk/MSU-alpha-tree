#!/usr/bin/env python3
"""Bridges camera gaps of at most 5 frames between accepted cameras with a straight line, and tests that on hidden accepted
cameras (src/msu_alpha/vision/camera_track.py; decision record 02, amendment "bridging short camera gaps").

  R=PRIVATE_RUNS P=PRIVATE_DIR O=results/vision/camera_track_g32_g35.json; export PYTHONPATH=src
  python tools/vision/camera_track.py --choose   --rows-dir $R --private $P --out $O    G32: the limit, 5, then 3, then 2; freezes it
  python tools/vision/camera_track.py --confirm  --rows-dir $R --private $P --out $O    G35: once, with the frozen limit
  python tools/vision/camera_track.py --coverage --rows-dir $R --private $P --out $O    both games: gaps, runs, frames that can carry a speed
  python tools/vision/camera_track.py --write CLIP_DIR --clip G32_Minnesota_12 --rows-dir $R --private $P --out $O   H_bridged.npy, bridged_rows.json

--choose writes PRIVATE_DIR/camera_track_frozen.json (limit, settings, fingerprints of the code). --confirm refuses without it,
with other code than it names, and a second time: PRIVATE_DIR/camera_track_confirmed.json is written before any G35 file is
opened. --coverage of G35 needs the confirmation first. --coverage and --write refuse fill code or settings other than the frozen ones. --write needs an adopted result; readers take its files only through ptz_to_h.py --bridge, until it
handles camera_source (a reader that accepts every status but "none" would count a filled camera as registered).
"""
import argparse, hashlib, json, os, sys
from collections import Counter
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ptz_clip_check as pcc, ptz_sequence as seq, ptz_to_h as p2h
from msu_alpha.vision import camera_track as ct, court, params, ptz

CHOOSE_GAME, CONFIRM_GAME = "G32", "G35"
LIMITS = (5, 3, 2)
PASS_M, MIN_A, MIN_B = 0.10, 100, 40
SEED = 20261225
SPEED_HALF = params.MA_SPEED[0] // 2 + params.MA_SPEED[1]     # frames on either side that the catalogue's default speed reads
FROZEN, CONFIRMED = "camera_track_frozen.json", "camera_track_confirmed.json"
CODE = (ct.__file__, __file__, pcc.__file__, p2h.__file__, ptz.__file__)


def rules() -> ct.Rules:
    return ct.Rules(pcc.turn, pcc.is_jump, pcc.segments, pcc.reason, pcc.on_court, pcc.POINTS_UV, p2h.floor_steps, p2h.JUMP_M, court.court_block())


def load(rows_dir: str, game: str, stem: str = "*") -> list[tuple[ct.Clip, dict]]:
    """(clip, register rows of ptz_to_h.convert) of every record of ONE training game; the game is checked before a file is opened."""
    p2h.training(game); p2h.no_other_game(rows_dir, "--rows-dir"); out = []
    for path in sorted(Path(rows_dir).glob(f"{p2h.PREFIX}{game}_{stem}_rows.json")):
        rec = json.loads(path.read_text())
        if rec["game"] != game or path.name != f"{p2h.PREFIX}{game}_{rec['still']}_rows.json":
            raise SystemExit(f"{path.name}: the record inside is of another game or clip than its file name")
        pcc.check_record(rec); H = np.load(str(path).replace("_rows.json", "_H.npy"))
        reg = p2h.convert(rec, H)[1]                                                  # also stops when H is not the camera of the rows
        out.append((ct.Clip(rec, H, rules()), reg))
    if not out:
        raise SystemExit(f"no record of {game} in --rows-dir")
    return out


def summary(blocks: list[dict]) -> dict:
    """Error of the stretches a veto did not leave open; vetoed ones are a count, never a pass."""
    s = [b for b in blocks if not b["vetoed"]]; d = {"stretches": len(s), "vetoed": len(blocks) - len(s), "vetoed_by": dict(Counter(v for b in blocks for v in b["vetoed"]))}
    for k in ("error_m", "hold_m") if s else ():
        v = [b[k] for b in s]
        d[k] = {**{n: round(ct.quantile(v, q), 4) for n, q in (("median", .5), ("p90", .9), ("p95", .95), ("max", 1.0))}, "not_finite": int((~np.isfinite(v)).sum())}
    return d


def by(blocks: list[dict], key) -> dict:
    return {str(k): summary([b for b in blocks if key(b) == k]) for k in sorted({key(b) for b in blocks})}


def detail(blocks: list[dict]) -> dict:
    d = summary(blocks)
    if d["stretches"]:
        cut = np.quantile([b["move_m"] for b in blocks if not b["vetoed"]], [1 / 3, 2 / 3])
        d |= {"by_length": by(blocks, lambda b: b["len"]), "by_clip": by(blocks, lambda b: b["clip"]),
              "movement_tercile_limits_m_per_frame": [round(float(x), 4) for x in cut], "by_movement_tercile": by(blocks, lambda b: ("1_slow", "2_middle", "3_fast")[int((b["move_m"] > cut).sum())])}
    return d


def test_game(clips: list[ct.Clip], limit: int) -> dict:
    """Both arms of the held-out test at one limit."""
    name = {c.rec["still"]: c for c in clips}; pool = {True: [], False: []}; longest = {True: [], False: []}; real = []
    for still, c in name.items():
        real += [{"len": g["len"], "move_m": ct.movement(c, g["a"], g["b"])} for g in ct.bridge(c, limit)["gaps"] if g["filled"]]
        for g in range(1, limit + 1):
            cand = [{**x, "clip": still} for x in ct.candidates(c, g)]
            for hard in (True, False):
                mine = [x for x in cand if x["hard"] is hard]
                pool[hard] += [{**x, "move_m": ct.movement(c, x["a"], x["b"])} for x in mine]
                if g == limit:
                    longest[hard] += ct.greedy(mine)
    if not all(np.isfinite(g["move_m"]) for g in real):      # an infinite movement would match every stretch of its length
        raise SystemExit("a fillable gap has no finite floor movement between its borders: it cannot be matched")
    scored = lambda v: [{"clip": x["clip"], **ct.score(name[x["clip"]], x["a"], x["b"])} for x in v]
    draw, got = ct.matched_draw(real, pool[True], np.random.default_rng(SEED)); easy, _ = ct.matched_draw(real, pool[False], np.random.default_rng([SEED, 1]))
    a, b = scored(draw), scored(longest[True]); pa, pb = ([x["error_m"] for x in v if not x["vetoed"]] for v in (a, b))
    worst = max(ct.quantile(v, .95) if v else np.inf for v in (pa, pb))
    hold = max(ct.quantile([x["hold_m"] for x in v if not x["vetoed"]], .95) if p else np.inf for v, p in ((a, pa), (b, pb)))
    fits = [any(x["b"] - x["a"] - 1 == g["len"] and abs(x["move_m"] - g["move_m"]) <= max(ct.MOVE_SHARE * g["move_m"], ct.MOVE_M) for x in pool[True]) for g in real]
    speed = lambda v: {"n": len(v), **({"median": round(float(np.median(v)), 4), "max": round(float(max(v)), 4)} if v else {})}
    return {"limit_frames": limit, "larger_p95_m": round(worst, 4), "p95_within_limit": bool(worst <= PASS_M), "enough_stretches": len(pa) >= MIN_A and len(pb) >= MIN_B,
            "hold_nearest_camera_larger_p95_m": round(hold, 4), "hold_nearest_camera_also_passes": bool(hold <= PASS_M),
            "false_speed_bound_mps_at_larger_p95": round(2 * worst, 3),
            "arm_A_real_mix": {"real_gaps": len(real), "real_gaps_by_length": dict(sorted(Counter(g["len"] for g in real).items())), "without_a_match": got.count(0), "of_them_no_stretch_moves_alike": fits.count(False),
                               "movement_m_per_frame_of_gaps_with_a_match": speed([g["move_m"] for g, n in zip(real, got) if n]), "movement_m_per_frame_of_gaps_without_a_match": speed([g["move_m"] for g, n in zip(real, got) if not n]), "with_fewer_than_3": sum(n < 3 for n in got), "hard": detail(a)},
            "arm_B_longest": {"hard": detail(b)},
            "easy_stretches_not_deciding": {"arm_A": summary(scored(easy)), "arm_B": summary(scored(longest[False]))}}


def coverage(loaded: list[tuple[ct.Clip, dict]], limit: int) -> dict:
    """What the bridge changes, over the clips: gaps by veto, runs, and the frames that can carry the catalogue's speed."""
    n = Counter(); vet, alone = Counter(), Counter(); length = {"before": [], "after": []}; share = []; sec = {"before": 0.0, "after": 0.0}
    for clip, reg in loaded:
        out = ct.bridge(clip, limit); rows = out["rows"]; before = [r if r["camera_source"] == "measured" else {**r, "camera_source": None} for r in rows]
        breaks = {r[0] for r in reg["rows"] if r[1] == p2h.NEW}; after = breaks - {g["b"] for g in out["gaps"] if g["filled"]}
        src = Counter(r["camera_source"] for r in rows); n.update(frames=len(rows), measured=src["measured"], filled=src["filled"], accepted_after=sum(r["accepted"] for r in rows), accepted_before=sum(r["accepted"] for r in clip.rec["rows"]))
        for g in out["gaps"]:
            n.update(gaps=1, longer=g["vetoes"] is None, filled_gaps=g["filled"]); vet.update(g["vetoes"] or ())
            if g["vetoes"] and len(g["vetoes"]) == 1:
                alone.update(g["vetoes"])
        for key, r, br in (("before", before, breaks), ("after", rows, after)):
            run = ct.runs(r, br); length[key] += [e - s + 1 for s, e in run]; sec[key] += sum((e - s + 1) / clip.fps for s, e in run if (e - s + 1) / clip.fps >= 1 - 1e-9)
            if key == "after":
                share += [float(np.mean([x["camera_source"] == "measured" for x in r[s:e + 1]])) for s, e in run]
            w = ct.speed_windows(r, br, SPEED_HALF)
            n.update({key: len(w), key + "_flagged": sum(x["uses_filled"] for x in w), key + "_on_filled": sum(x["filled_itself"] for x in w)})
            if key == "after":
                n["windows_refused"] += sum(max(0, e - s + 1 - 2 * SPEED_HALF) for s, e in run) - len(w)
    pct = lambda k: round(k / n["frames"], 3)
    return {"clips": len(loaded), "frames": n["frames"], "measured": n["measured"], "measured_share": pct(n["measured"]), "filled": n["filled"], "filled_share": pct(n["filled"]),
            "accepted_count_unchanged": n["accepted_before"] == n["accepted_after"],
            "gaps": {"all": n["gaps"], "longer_than_the_limit": n["longer"], "within_the_limit": n["gaps"] - n["longer"], "filled": n["filled_gaps"],
                     "left_open_by_veto": {v: vet[v] for v in ct.VETOES}, "left_open_by_this_veto_alone": {v: alone[v] for v in ct.VETOES}},
            "runs": {k: {"count": len(v), "median_frames": float(np.median(v)) if v else None, "seconds_in_runs_of_1_s_or_more": round(sec[k], 1)} for k, v in length.items()},
            "smallest_measured_share_of_a_run_after": round(min(share), 2) if share else None,
            "frames_that_can_carry_a_speed": {"before": n["before"], "before_share": pct(n["before"]), "after": n["after"], "after_share": pct(n["after"]), "after_measured_window_only": n["after"] - n["after_flagged"],
                                              "after_flagged_uses_filled": n["after_flagged"], "of_them_on_a_filled_frame": n["after_on_filled"], "windows_refused_under_half_measured": n["windows_refused"]}}


def same_fill(a) -> None:
    """Stops when the fill code or a setting is no longer the one the confirmed test was run with: the adoption would not be about it."""
    path = Path(a.private) / FROZEN; fr = json.loads(path.read_text()) if path.exists() else {}; key = "msu_alpha/vision/camera_track.py"
    if fr.get("settings") != settings() or fr.get("code", {}).get(key) != fingerprints()[key]:
        raise SystemExit(f"the fill code or its settings are not those of {FROZEN} in --private: the confirmed test does not cover them")


def fingerprints() -> dict:
    return {Path(p).name if p != ct.__file__ else "msu_alpha/vision/camera_track.py": hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in CODE}


def settings() -> dict:
    return {"limits_tried_in_order": list(LIMITS), "pass_p95_m": PASS_M, "least_stretches": {"arm_A": MIN_A, "arm_B": MIN_B}, "seed": SEED, "draws_per_real_gap": 3, "veto_1_share_of_the_cut_limits": ct.JUMP_SCALE,
            "veto_4_floor_step_m": p2h.JUMP_M, "veto_5_source_within_m": ptz.ACCEPT_M, "hard_near_frames": ct.NEAR_FRAMES, "movement_match_share_or_m_per_frame": [ct.MOVE_SHARE, ct.MOVE_M],
            "speed_window_frames": 2 * SPEED_HALF + 1, "speed_window_least_measured_share": ct.MIN_MEASURED}


LIMITS_OF_TEST = [
    "hidden cameras are accepted, not true: a bias shared by both borders is invisible",
    "real gaps hold refused frames, refused for a reason; matching covers length, movement and trouble nearby only, so the errors are probably optimistic",
    "veto 5 cannot be tested on hidden accepted frames; vetoes 2 and 3 cannot hold there",
    "the fastest real gaps are the ones most often left without a matching stretch in arm A (movement_m_per_frame_of_gaps_without_a_match)",
    "a cutaway of up to the limit that returns to the same view could pass",
    "a line is smooth by construction: nothing here shows steadiness or speed quality on filled frames",
    "nothing about longer gaps or other arenas; stretches of one clip are not independent"]


def base() -> dict:
    return {"what": "short gaps between accepted cameras filled with a straight line in pan, tilt and ln focal length; opt-in; the test hides accepted cameras",
            "definitions": {"error": "per hidden stretch the largest floor distance (m) between the filled and the hidden camera, over its frames and nine picture points on the court",
                            "hard": f"the borders were matched to different keyframes, or a frame without an accepted camera lies within {ct.NEAR_FRAMES} frames of a border; only hard stretches decide",
                            "arm_A": "hard stretches drawn to match the real fillable gaps in length and floor movement per frame", "arm_B": "all hard stretches of the longest length that do not overlap, from each clip's start",
                            "vetoes": dict(zip(ct.VETOES, ("over half the cut limits", "a lost, chained, absurd or missing frame inside", "touches the clip's start or end", "floor step off its neighbours", "a filled frame with no refused source near it: this can only remove fills and is no support"))),
                            "can_carry_a_speed": f"all {2 * SPEED_HALF + 1} frames of the catalogue's default speed window lie in one run with a camera and at least half are measured; said of the camera, for a person tracked throughout"},
            "what_the_test_does_not_show": LIMITS_OF_TEST, "settings": settings()}


def save(path: str, out: dict) -> None:
    Path(path).write_text(json.dumps(seq.json_safe(out), indent=1, allow_nan=False) + "\n")


def choose(a) -> dict:
    if (Path(a.private) / CONFIRMED).exists():
        raise SystemExit(f"{CONFIRM_GAME} has been run: the limit is not chosen again")
    if Path(a.out).exists() and "confirmation" in json.loads(Path(a.out).read_text()):       # another --private must not wipe a confirmed result
        raise SystemExit(f"--out holds the result of a confirmation: {CONFIRM_GAME} has been run")
    clips = [c for c, _ in load(a.rows_dir, CHOOSE_GAME)]; tried = []; limit = None
    for g in LIMITS:
        tried.append(test_game(clips, g))
        if tried[-1]["p95_within_limit"]:
            limit = g; break
    out = {**base(), "choice": {"game": CHOOSE_GAME, "chosen_limit_frames": limit, "tried": tried}}
    if limit is None:
        out["adoption"] = {"adopted": False, "why": f"no limit passes on {CHOOSE_GAME}; {CONFIRM_GAME} is not run"}
        (Path(a.private) / FROZEN).unlink(missing_ok=True)
    else:
        os.makedirs(a.private, exist_ok=True)
        (Path(a.private) / FROZEN).write_text(json.dumps({"limit": limit, "settings": settings(), "code": fingerprints()}, indent=1))
    return out


def confirm(a) -> dict:
    frozen, done = Path(a.private) / FROZEN, Path(a.private) / CONFIRMED
    if not frozen.exists():
        raise SystemExit("--confirm needs the frozen settings of --choose")
    out = json.loads(Path(a.out).read_text()); fr = json.loads(frozen.read_text())
    if done.exists() or "confirmation" in out:
        raise SystemExit(f"{CONFIRM_GAME} has been run once already; there is no second run")
    if fr["code"] != fingerprints() or fr["settings"] != settings() or out["choice"]["chosen_limit_frames"] != fr["limit"]:
        raise SystemExit("the code or the settings are not the frozen ones")
    with open(done, "x") as f:                                                       # before any file of the game is opened
        json.dump({"limit": fr["limit"], "state": "started"}, f)
    t = test_game([c for c, _ in load(a.rows_dir, CONFIRM_GAME)], fr["limit"]); out["confirmation"] = {"game": CONFIRM_GAME, **t}
    good = t["p95_within_limit"] and t["enough_stretches"]
    why = "the larger 95th percentile is within the limit" if good else "the larger 95th percentile is above the limit" if not t["p95_within_limit"] else "too few stretches: inconclusive"
    out["adoption"] = {"adopted": good, "number_m": PASS_M, "larger_p95_m": t["larger_p95_m"], "number_met": t["p95_within_limit"], "enough_stretches": t["enough_stretches"], "why": why}
    done.write_text(json.dumps(seq.json_safe({"limit": fr["limit"], "state": "done", "adoption": out["adoption"]}), indent=1))
    return out


def cover(a) -> dict:
    out = json.loads(Path(a.out).read_text()); limit = out["choice"]["chosen_limit_frames"]
    if limit is None or "confirmation" not in out:
        raise SystemExit("--coverage comes after --confirm")
    same_fill(a); out["what_the_test_does_not_show"] = LIMITS_OF_TEST
    loaded = {g: load(a.rows_dir, g) for g in (CHOOSE_GAME, CONFIRM_GAME)}
    out["coverage"] = {"note": "counts, no error; measured and filled side by side; only measured frames count as accepted" + ("" if out["adoption"]["adopted"] else ". NOT ADOPTED: 'after' is what the bridge would give"),
                       "games": {g: coverage(v, limit) for g, v in loaded.items()}}
    other = {g: [(c, x) for c, _ in v for x in ct.greedy(ct.candidates(c, limit)) if x["hard"]] for g, v in loaded.items()}
    out["arm_B_other_reading"] = {     # added after the confirmation: a count only, no error is computed
        "note": "arm B takes hard stretches greedily among the hard ones. The decision text can also be read as greedy among all stretches, then the hard ones of those; this is that count, "
                f"before and after vetoes, against the least of {MIN_B} after vetoes. Counted after the confirmation; no error was computed for it on {CONFIRM_GAME}",
        "hard_stretches": {g: len(v) for g, v in other.items()},
        "not_vetoed": {g: sum(not ct._pair_vetoes(c, x["a"], x["b"]) for c, x in v) for g, v in other.items()}}
    return out


def write(a) -> dict:
    out = json.loads(Path(a.out).read_text())
    if not out.get("adoption", {}).get("adopted"):
        raise SystemExit("--write: the bridge is not adopted")
    game, _, still = a.clip.partition("_"); p2h.training(game); same_fill(a); limit = out["choice"]["chosen_limit_frames"]
    (clip, reg), = load(a.rows_dir, game, still); b = ct.bridge(clip, limit); os.makedirs(a.write, exist_ok=True)
    np.save(Path(a.write) / "H_bridged.npy", b["H"])
    kept = {r[0] for r in reg["rows"] if r[1] == p2h.NEW} - {g["b"] for g in b["gaps"] if g["filled"]}
    (Path(a.write) / "bridged_rows.json").write_text(json.dumps({"game": game, "still": still, "clip": clip.rec["clip"], "limit_frames": limit, "breaks": sorted(kept), "cuts": reg["cuts"], "rows": b["rows"]}, allow_nan=False))
    return {"clip": a.clip, **{str(k): v for k, v in Counter(r["camera_source"] for r in b["rows"]).items()}}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); m = ap.add_mutually_exclusive_group(required=True)
    for k in ("choose", "confirm", "coverage"):
        m.add_argument("--" + k, action="store_true")
    m.add_argument("--write", default="", metavar="CLIP_DIR"); ap.add_argument("--clip", default="")
    for k in ("rows-dir", "private", "out"):
        ap.add_argument("--" + k, required=True)
    a = ap.parse_args(argv); p2h.outside_repo(a.private, "--private")
    for v, flag in ((a.write, "--write"), (a.private, "--private"), (a.out, "--out"), (a.rows_dir, "--rows-dir")):
        p2h.no_other_game(v, flag)
    if a.write:
        p2h.outside_repo(a.write, "--write")
        print(json.dumps(write(a))); return
    out = choose(a) if a.choose else confirm(a) if a.confirm else cover(a)
    save(a.out, out); print(json.dumps(seq.json_safe({k: v for k, v in out.items() if k in ("choice", "confirmation", "adoption", "coverage")}), indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
