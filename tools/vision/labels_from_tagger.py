#!/usr/bin/env python3
"""Owner exports of the private taggers -> private label files (decision records 05 and 06; msu_alpha.vision.labels).

  PYTHONPATH=src python tools/vision/labels_from_tagger.py EXPORT.json [EXPORT.json ...] [--dry-run] [--out-dir PRIVATE_DIR]
      [--fps 30] [--not-closeout-as already_there|open] [--accept-unchanged-shot] [--register games.json] [--possessions data.js]

EXPORT is a file the owner downloaded from the screen tagger (msu_screen_tags_v1), the closeout review page
(msu_closeout_review_v1) or the court truth page (msu_court_truth_v1). Exports are read only. When several files of one
schema are given:
  - screen tagger: each export is a full copy of its store (a tag deleted later must stay deleted), so only the latest (by
    its "exported" time) is converted and the older ones are counted as superseded. Rows found only in an older export are
    counted and reported, never converted.
  - closeout review and court truth: an export holds only the rows of the suggestion file or frame list that was loaded
    when it was made (one game's review does not contain another's), so the files are merged row by row and the later
    export wins where both hold the same row.

A game is converted only when the private register and the event code both call it a training game. Every other game is
refused with its role, its rows are counted, and nothing of it is written. --dry-run writes nothing at all.
What is printed is counts only (per game code, role and reason): no row, no recording name, no path of a private file.
Label files go to --out-dir, by default the private labels folder; a folder inside the repository or outside the private
folder is refused.
Closeout review (record 05). A row's label is the owner's answer: "closeout", "already_there", "open", or "not_closeout" for
a plain no; "unsure" is never a label. The AI suggestion stays in its own fields, and "owner_vs_suggestion" in the summary
counts how often the two agree: a description only (he answered with the suggestion in view), not an accuracy.
The shot answer is the row's own "shot" value: rows answered on the page since 25 Dec 2026 always carry it (the page
stores the shot state shown when he answers), so no switch is needed for them.
--accept-unchanged-shot is for OLD exports only, where an untouched shot button left no value: it takes the suggested shot
for the shot question (never for the label).
--not-closeout-as names the label a PLAIN no is written as in the file for events.load_labels, which knows only closeout /
already_there / open. Without it that file is written only for a game whose every attempt has a three-way label."""
import argparse, json, sys
from pathlib import Path
from msu_alpha.vision import labels


_ROWS = {labels.REVIEW: ("rows", "id"), labels.COURT: ("frames", "name")}


def _row_ids(d: dict) -> set:
    """Row identities of a screen-tagger export (tag ids and possession ids); used only to count."""
    tags, states = d.get("tags"), d.get("possessions")
    return ({("tag", t["id"]) for t in tags if isinstance(t, dict) and isinstance(t.get("id"), str)} if isinstance(tags, list) else set()) | \
           ({("possession", k) for k in states} if isinstance(states, dict) else set())


def _merge(old: dict, new: dict) -> dict:
    """A closeout-review or court-truth export holding the rows of both: the later export's row wins, its other fields are
    kept. Court truth: both must carry the same landmark table, or the metres of the older clicks would be read off the wrong one."""
    field, key = _ROWS[new["schema"]]
    a, b = old.get(field) or [], new.get(field) or []
    if not isinstance(a, list) or not isinstance(b, list):
        raise labels.LabelRefused(f"malformed {new['schema']} export: '{field}' must be a list; nothing is converted")
    if new["schema"] == labels.COURT and old.get("landmarks") != new.get("landmarks"):
        raise labels.LabelRefused("two court truth exports carry different landmark tables; convert them one at a time")
    newer = {r.get(key) for r in b if isinstance(r, dict) and isinstance(r.get(key), str)}
    return {**new, field: [r for r in a if isinstance(r, dict) and isinstance(r.get(key), str) and r[key] not in newer] + b}


def run(paths: list, reg: labels.Register, possessions=None, out_dir=labels.OUT_DIR, dry_run: bool = False, fps: float = labels.FPS,
        not_closeout_as: str | None = None, accept_unchanged_shot: bool = False) -> dict:
    """Convert the exports and (unless dry_run) write the label files; returns the printable summary (counts only)."""
    exports = []; unreadable = 0
    for p in paths:
        try:
            d = json.loads(Path(p).read_text())
        except (OSError, ValueError):
            unreadable += 1; continue
        if isinstance(d, dict) and d.get("schema") in (labels.SCREENS, labels.REVIEW, labels.COURT):
            exports.append(d)
        else:
            unreadable += 1
    latest: dict[str, dict] = {}; superseded = merged = only_old = 0
    for d in sorted(exports, key=lambda d: str(d.get("exported"))):      # oldest first, so the later export wins
        old = latest.get(d["schema"])
        if old is None:
            latest[d["schema"]] = d
        elif d["schema"] == labels.SCREENS:
            superseded += 1; only_old += len(_row_ids(old) - _row_ids(d)); latest[d["schema"]] = d
        else:
            merged += 1; latest[d["schema"]] = _merge(old, d)
    files: dict[str, dict] = {}; reports = []
    for schema in sorted(latest):
        c = labels.convert(latest[schema], reg, possessions, fps, not_closeout_as, accept_unchanged_shot)
        clash = set(files) & set(c.files)
        if clash:
            raise SystemExit(f"two exports give the same label file ({sorted(clash)}); nothing is written")
        files.update(c.files); reports.append(c.report)
    written = [] if dry_run else labels.write_private(files, out_dir)
    return {"note": "Tagger exports to label files. Counts only. A label is what the owner answered; refused games are counted, never converted.",
            "dry_run": dry_run, "n_files_given": len(paths), "n_files_not_an_export": unreadable, "n_exports_superseded_by_a_later_one": superseded,
            "n_rows_only_in_a_superseded_export_not_converted": only_old, "n_exports_merged_into_a_later_one": merged,
            "fps": fps, "exports": reports, "label_files": sorted(files), "n_label_files_written": len(written)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exports", nargs="+"); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--out-dir", default=str(labels.OUT_DIR))
    ap.add_argument("--fps", type=float, default=labels.FPS); ap.add_argument("--not-closeout-as", choices=("already_there", "open"))
    ap.add_argument("--accept-unchanged-shot", action="store_true"); ap.add_argument("--register", default=str(labels.REGISTER))
    ap.add_argument("--possessions", default=str(labels.POSSESSIONS))
    a = ap.parse_args(argv)
    reg = labels.load_register(a.register)
    try:
        s = run(a.exports, reg, lambda key: labels.load_possessions(a.possessions, key, reg), a.out_dir, a.dry_run, a.fps, a.not_closeout_as, a.accept_unchanged_shot)
    except labels.LabelRefused as e:
        print(f"refused: {e}", file=sys.stderr); return 2
    print(json.dumps(s, indent=1))
    if s["n_rows_only_in_a_superseded_export_not_converted"]:
        print(f"warning: {s['n_rows_only_in_a_superseded_export_not_converted']} rows are only in an older screen-tagger export (deleted since, or made in "
              "another browser); they are not converted", file=sys.stderr)
    for r in s["exports"]:
        for g, row in r["games"].items():
            if row["refused"]:
                print(f"refused ({r['schema']}): {row['why']} [{sum(row['rows_in_export'].values())} rows counted, none converted]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
