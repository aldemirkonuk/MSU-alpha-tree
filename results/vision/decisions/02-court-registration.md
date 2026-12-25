# Decision: Court registration and camera model

Decided 2026-12-25 by a three-agent panel for the vision stream; provisional until the acceptance test is met.

## Decision

Registration is a fixed-centre pan-tilt-zoom (PTZ) camera: one centre per game, solved jointly from clicked frames, then pan, tilt and zoom per frame fitted to point matches. Matches come first from clicked keyframes of the same game (feature matching and optical flow, players masked), later from a court-keypoint net trained on labels those keyframes propagate. Line pixels no longer refine or accept fits.

## Why

Measured here (G32, G35 clicks; re-run by the chair):
- Each clicked point held out in turn: PTZ 0.10 m median, 0.17 m p90 (35 points) and 0.09, 0.29 m (32 points). Free homography: 0.25-0.30 m median, 1.2 m p90.
- The two "wrong" hand fits (30 and 43 px) are a naming bug in `anchor_fit_points.py`: lane-side names of free-throw ends and baseline corners swap only together. Independently: 1.4 and 1.6 px.
- Line refinement moves fits off the clicks (about 10 px against 1); line cost does not track error.
- Free homographies place the camera 27 to 43 m away in one arena; the joint solve holds within 0.3 m, except once (35 to 31 m).

Limits: 13 frames, two arenas, all points inside the key.

Published elsewhere (specialists' summaries, not re-read): PnLCalib, TVCalib, BroadTrack (soccer); KaliCalib (basketball).

Assumed: the camera only rotates and zooms within a game; distortion is small at 720p.

## Rejected

- Free homography per frame: p90 1.2 m.
- Line refinement and the line-cost gate: measured worse; gate blind.
- PTZ fitted to line masks: ended at 10 px cost.
- Keypoint detector first: no NCAA labels. It comes third.
- Keyframe matching chained as free homographies (methods specialist): inherits each keyframe's error. Kept as the source of matches.
- A 6 px residual gate alone (builder): untested, blind to a wrong keyframe.
- Leave-one-point-out as acceptance (builder): tests clicked frames, not the pipeline.
- The architecture's bake-off on holdout games: breaks the rule.

## Acceptance test

Truth: 120 fresh main-camera frames (60 tight, 60 wide), at least 3 arenas, each 10 s or more from any keyframe, 8 or more clicked landmarks, at least 3 outside the key; 20 frames clicked twice for click noise. Truth clicks are never fitted. Error: metres between the back-projected click and its court point.

Runtime score, frozen before the reading: disagreement in metres between fits from two different keyframes. One source only means unaccepted.

Games: settings on G30, G32, G35. One logged reading on G31 and two of G33, G34, G36, G38. Holdout untouched.

Pass, tight and wide separately, on accepted frames:
- median at most 0.30 m, p90 at most 0.60 m (R-CG-03);
- no frame above 1.0 m, at most 3 of 60 above 0.6 m;
- accepted share at least 70% tight, 85% wide;
- rank correlation of score and error at least 0.6.

Any miss is a fail; a fix needs fresh test frames.

## First step

One day, Mac, CPU, clicked stills only.
1. `tools/vision/anchor_fit_points.py`: resolve the two name pairs independently; camera above the floor.
2. `src/msu_alpha/vision/ptz.py`: add `fit_points()` and `solve_centre()`, with a synthetic test.
3. New `tools/vision/ptz_from_clicks.py`: held-out error in metres.
4. Same stills: predict each frame's pan, tilt and zoom from the other keyframes by SIFT matches. Under half matched, or median above 0.5 m: stronger matcher first.
5. Correct `anchor_fit_g32_g35_v0.json` and the board.

Colab T4 later, for the keypoint net.

## Labels and data needed

- Click page: add corners, sideline, half-court and far-key points.
- Keyframes: 10-20 per game, 6+ points; the owner, minutes per game.
- Truth: 120 frames; Claude clicks blind, the owner confirms; 30-45 minutes.
- Keypoint-net labels: propagated and spot-checked; none clicked.

## Risks and open points

- Tight views may share too little texture with any keyframe.
- Accuracy outside the key is unmeasured.
- Camera depth is weakly fixed; add wide keyframes.
- Distortion, a second main camera or a moving centre breaks the model.
- Propagated labels inherit seed errors; patents unread.
- Ground-point jitter remains (decision 01).

## Outcome of the first step (2026-12-25)

Built: the naming fix in `anchor_fit_points.py`; `fit_points()`, `solve_centre()` and a SIFT keyframe matcher in `src/msu_alpha/vision/ptz.py`; `tools/vision/ptz_from_clicks.py`. Results: `results/vision/ptz_from_clicks_g32_g35.json`.

- Stills: 16 clicked (G32, G35). One, a floor-level replay camera, is dropped.
- Held-out points, frames with 6 or more points (4 frames, 24 points): fixed-centre camera 0.10 m median, 0.18 m p90. Free homography: 0.20 and 0.61 m.
- Frames with 4 or more points (13 frames): 0.10 / 0.17 m on G32 (35 points), 0.10 / 0.20 m on G35 (32 points).
- Keyframe test (item 4): 15 of 15 stills matched, 0.12 m median; 0 of 104 negative pairs matched. Rule met: plain SIFT suffices.
- Runtime score: rank correlation 0.85 pooled (12 stills), 0.31 on G32, 0.83 on G35 (6 each). The 0.6 bar is not shown.
- Acceptance test: not yet run. All stills are tight; all points lie inside the key.

Amended: the record's G35 p90 of 0.29 m is 0.20 m. One clicked G35 still is not the main camera; leave it out of every fit.
