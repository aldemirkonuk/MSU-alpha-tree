#!/usr/bin/env python3
"""Closeouts at shot anchors (decision record 05): score calls against owner labels, or report the evaluable share of a tracked clip.
  PYTHONPATH=src python tools/vision/closeout_eval.py score --calls CALLS.json --labels LABELS.json [--not-closeout negative|refuse] [--out results/vision/x.json]
  PYTHONPATH=src python tools/vision/closeout_eval.py evaluable --game G30 --tracks RUN/tracks_rows.json --teams teams.json \
      --H REG/H_per_frame.npy --H-rows REG/register_rows.json --anchors ANCHORS.json [--windows 2,3,4] [--out results/vision/x.json]
score: the record's acceptance lines with intervals (evaluable share, closeout precision and recall, F1 against "always closeout",
closeout rate among abstained). LABELS must be an owner-confirmed file of a training game (events.read_label_file refuses anything
else): the bridge's closeout_attempts_<game>.json, or its closeout_review_<game>.json, of which the field-goal attempts are read.
CALLS is {"game": "G31", "calls": {attempt id: closeout | already_there | open | abstain}} of the same game.
A plain "no" of the owner is the label not_closeout. --not-closeout negative (default) reads it: a negative for the binary lines,
left out of the three-way table and counted under "not_closeout" in the report. --not-closeout refuse is the behaviour of
25 Dec 2026: a label file that holds one is refused whole. The report names the setting and the label counts of the file,
and says how many plain "no" answers the bridge wrote as a stand-in (already_there or open), since the three-way table holds those.
"label_coverage" repeats the counts of the file's coverage block: which rows the owner answered is a selection, and the report says so.
evaluable: no labels and no fitted number are read. ANCHORS is {"game": code, "anchors": [{"attempt": id, "possession": id, "frame": n, "shooter": track id}]};
"shooter" is the one click per window. Without it every track of either team seen at the anchor is tried as the shooter, which bounds
the share from above (some candidate can be called) and gives the share of candidates that can. Output is aggregates only."""
import argparse, collections, json
import numpy as np
from msu_alpha.vision import events, params


def evaluable(anchors: list[dict], pos: dict, teams: dict, reg_ok: set, n_frames: int, window_s: float, fps: float = events.FPS) -> dict:
    """Evaluable share over anchors for one window length; counts and abstention reasons only."""
    clicked = [a for a in anchors if a.get("shooter") is not None]; rest = [a for a in anchors if a.get("shooter") is None]
    out = {"window_s": window_s, "window_frames": round(window_s * fps) + round(events.ANCHOR_SLACK_S * fps) + 1}
    if clicked:
        why = collections.Counter(events.status_at_anchor(a["frame"], a["shooter"], pos, teams, reg_ok, window_s, n_frames, fps) or "evaluable" for a in clicked)
        out["with_shooter_click"] = {"n_anchors": len(clicked), "n_evaluable": why["evaluable"], "evaluable_share": round(why["evaluable"] / len(clicked), 3),
                                     "interval_95": [round(v, 3) for v in events.wilson(why["evaluable"], len(clicked))], "status_counts": dict(why)}
    if rest:
        why = collections.Counter(); n_cand = []; any_ok = 0; shares = []; n_reg = 0
        for a in rest:
            reg = events.window_registered(a["frame"], reg_ok, window_s, n_frames, fps); n_reg += reg
            cand = events.shooter_candidates(a["frame"], pos, teams, fps)
            st = [events.status_at_anchor(a["frame"], t, pos, teams, reg_ok, window_s, n_frames, fps) or "evaluable" for t in cand]
            why.update(st or ["no_candidate" if reg else "no_candidate_window_not_registered"]); n_cand.append(len(cand)); ok = sum(s == "evaluable" for s in st)
            any_ok += ok > 0; shares.append(ok / len(cand) if cand else 0.0)
        out["without_shooter_click"] = {"n_anchors": len(rest), "n_anchors_window_registered": n_reg, "candidates_per_anchor_mean": round(float(np.mean(n_cand)), 1),
                                        "n_anchors_with_an_evaluable_candidate": any_ok, "upper_bound_evaluable_share": round(any_ok / len(rest), 3),
                                        "upper_bound_interval_95": [round(v, 3) for v in events.wilson(any_ok, len(rest))],
                                        "mean_share_of_candidates_evaluable": round(float(np.mean(shares)), 3), "candidate_status_counts": dict(why)}
    return out


def label_report(f: events.LabelFile, s: dict) -> dict:
    """The label side of a score report: which file, which setting, counts per label, and where the plain "no" answers went. Counts only."""
    c = f.counts; n_plain, n_stand = s["n_labelled_not_closeout"], c["n_plain_no_written_as_stand_in"]
    note = ("No plain 'no' among the scored attempts: every one is in the three-way table." if not n_plain and not n_stand else
            " ".join(([f"{n_plain} attempts are labelled not_closeout (a plain 'no'): negatives in precision, recall, F1 and both closeout rates, "
                       "not in calls_by_label; their calls are under by_call."] if n_plain else []) +
                     ([f"{n_stand} plain 'no' answers were written by the bridge as '{c['plain_no_stand_in']}': the binary lines are unaffected, "
                       "but calls_by_label and already_there_vs_open count them as that label, which the owner did not say."] if n_stand else [])))
    return {"label_file": {"kind": f.kind, "not_closeout_setting": f.not_closeout, **c},
            "not_closeout": {"n_labelled": n_plain, "by_call": s["not_closeout_labels_by_call"], "n_in_three_way_table": s["n_attempts_in_three_way_table"],
                             "n_attempts_scored": s["n_attempts_scored"], "note": note}}


COVERAGE_CAUTION = ("Only attempts the owner answered are in the label file. Record 05 scores against a label for every attempt of the game: "
                    "if the answered set was selected by the AI suggestion (mostly suggested closeouts), precision and recall here are not the record's.")


def coverage_report(label_json: dict) -> dict:
    """The counts of the label file's own "coverage" block (which rows the owner answered, by what the AI had suggested), so a score
    on a selected set cannot pass for the record's. Counts only: whole numbers and {name: whole number}; anything else is dropped.
    in_label_file is false when the file has no such block (a hand-written file): then nothing is known about the selection."""
    c = label_json.get("coverage") if isinstance(label_json, dict) else None
    num = lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0
    out = {}
    for k in ("n_answers_by_suggestion_kind", "n_attempts_by_suggestion_kind", "n_unsure_left_out"):
        v = c.get(k) if isinstance(c, dict) else None
        if num(v) or (isinstance(v, dict) and v and all(isinstance(a, str) and num(b) for a, b in v.items())):
            out[k] = v
    return {"in_label_file": bool(out), **out, "caution": COVERAGE_CAUTION}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score"); s.add_argument("--calls", required=True); s.add_argument("--labels", required=True); s.add_argument("--out", default="")
    s.add_argument("--boot", type=int, default=2000); s.add_argument("--seed", type=int, default=0)
    s.add_argument("--not-closeout", choices=events.NOT_CLOSEOUT_SETTINGS, default="negative", help="how a plain 'no' label is taken; refuse = as on 25 Dec 2026")
    e = sub.add_parser("evaluable"); e.add_argument("--game", required=True)
    for k in ("tracks", "teams", "H", "H-rows", "anchors"):
        e.add_argument("--" + k, required=True)
    e.add_argument("--windows", default="2,3,4"); e.add_argument("--out", default=""); e.add_argument("--clip", default="")
    a = ap.parse_args()
    if a.cmd == "score":
        f = events.read_label_file(a.labels, a.not_closeout); game = f.game; c = json.load(open(a.calls))
        if c.get("game") != game:
            raise SystemExit(f"calls are of game {c.get('game')!r}, labels of {game}: not scored")
        sc = events.score(c["calls"], f.labels, a.boot, a.seed)
        agg = {"note": "Closeout calls against owner-confirmed labels (decision record 05). Aggregates only.", "game": game, "rule": c.get("rule"),
               **label_report(f, sc), "label_coverage": coverage_report(json.load(open(a.labels))), **sc}
    else:
        game = events.require_training(a.game); A = json.load(open(a.anchors))
        if A.get("game") != game:
            raise SystemExit(f"anchors are of game {A.get('game')!r}, not {game}")
        T = json.load(open(a.tracks)); Hs = np.load(a.H); n_frames = len(Hs)
        reg_ok = {r[0] for r in params.measured_rows(json.load(open(a.H_rows))) if r[1] not in ("none", "coast") and np.isfinite(Hs[r[0]]).all()}  # coasted and failed frames carry no homography
        teams = {int(k): v for k, v in json.load(open(a.teams)).items()}; pos = events.positions(T["tracks"], Hs, reg_ok)
        agg = {"note": "Evaluable share of closeout windows at shot anchors (decision record 05, first step): can the window be called at all "
                       "(shooter and a defender tracked and registered through it). No label and no fitted number is read; nothing is fitted or scored. "
                       "AI suggestions are not labels: none is read here, only the anchor times, which come from AI-read stills and may be 0.5 s off. "
                       "Team labels are unvalidated. Aggregates only.",
               "game": game, "clip": a.clip, "frames": n_frames, "registered_share_of_clip": round(len(reg_ok) / n_frames, 3), "n_anchors": len(A["anchors"]),
               "n_possessions": len({x.get("possession", x["attempt"]) for x in A["anchors"]}),
               "fixed_constants": {"contest_m": events.CONTEST_M, "anchor_slack_s": events.ANCHOR_SLACK_S, "max_hole_s": events.MAX_HOLE_S, "min_coverage": events.MIN_COVERAGE},
               "record_line": "first step: below 0.50 evaluable means two clicks and fixing team assignment first; acceptance needs 0.60",
               "by_window": [evaluable(A["anchors"], pos, teams, reg_ok, n_frames, float(w)) for w in a.windows.split(",")]}
    print(json.dumps(agg, indent=1))
    if a.out:
        json.dump(agg, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
