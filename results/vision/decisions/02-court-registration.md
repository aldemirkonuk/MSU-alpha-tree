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
- Runtime score as this tool defines it (mean distance between the predictions of the two best keyframes, taken at the still's own clicked points): rank correlation with the error 0.85 pooled (12 stills), 0.31 on G32, 0.83 on G35 (6 each). The 0.6 bar is not shown.
- Acceptance test: not yet run. All points lie inside the key. For the view class of the stills see the next section.

Amended: the record's G35 p90 of 0.29 m is 0.20 m. One clicked G35 still is not the main camera; leave it out of every fit.

## Later outcomes (2026-12-25, rounds two to five)

Built: the per-game solve in `ptz.py`; `tools/vision/ptz_sequence.py` (every frame of a clip from clicked keyframes, centre fixed); `tools/vision/colab/vision_ptz_colab.ipynb`. Results: `results/vision/validation.json`, `blind_click_test.json`. The stills dry run has no results file in the repository: its numbers are on the board (2026-12-25T23:30Z) and in a private aggregate.

- Scorer (`validation.json`), fitting from the clicks itself: held-out clicks 0.097 m median, 0.18 m p90, 0.205 m worst (24 points, 4 stills); in-sample 0.069 m (73 points, 15 stills). It agrees with the first step.
- Acceptance rule (stream owner, board row 2026-12-25T21:00Z): a frame is accepted only when EVERY pair of its keyframe sources agrees, not only the two best. Reason, shown on rendered clips: the score cannot see an error all keyframes share; a centre 3 m off leaves every frame accepted at about 0.5 m error. `ptz_sequence.py` is tested on rendered clips only.
- Stills dry run (each of the 15 main-camera stills registered from the other stills of its game): 0.105 m median error (15 stills; interval 0.085 to 0.141), 10 accepted, 5 with one source only. Rank correlation of the all-pairs score with the error: -0.20 (n = 10; interval -0.89 to 0.66). No ranking of the error by the score is shown on these stills; with 10 stills the interval still reaches past the 0.6 bar, so this is no proof that it cannot rank.
- The 0.85 and the -0.20 are two different scores. 0.85: mean disagreement of the two best keyframes at the still's clicked points, 12 stills. -0.20: the largest disagreement over all pairs of sources, taken over the visible floor, on the 10 stills with two or more sources. The sequence tool's own top-two score gives 0.14 on those 10 (interval -0.58 to 0.80; private aggregate, not re-run for this record). No definition shows the 0.6 bar; the intervals are too wide to rule it out.
- Agent clicks (`blind_click_test.json`): 4.0 px median, 11.1 px p90 from the owner's clicks (73 points), against a bar of 3 and 8 px. Only the free-throw line ends pass (2.8 / 6.1 px, 29 points). Agent clicks are not court truth and are not pre-filled (stream owner, board row 2026-12-25T16:30Z).
- View class of the stills. `validation.json` tags the four held-out stills "wide"; `ptz_from_clicks_g32_g35.json` calls all stills "tight views of a key". Recounted from the clicks with the scorer's rule (tight when the picture's middle row shows less than 14.33 m of floor): the 15 stills show 11.9 to 21.2 m (median 15.2); 3 are tight, 12 wide; the four held-out stills show 15.5 to 21.2 m, all wide. So `validation.json` is right by its rule. The other file's "tight" rests on focal length (2,200 to 3,500 px), which is not floor coverage. A reviewer's recount with a free homography through the same clicks, no camera model, gives the four held-out stills 15.9 to 21.6 m, all wide. What holds for every still: all clicked points lie inside the key as this record uses the word (lane corners, free-throw line ends, circle top and arc top of one end), and on the 11 stills with both ends of those 8.35 m clicked the clicks spread over 545 to 886 px of the 1,280 px width.
- Two cautions on that rule. 7 of the 15 stills lie within 1 m of its border, and one still is wide on the middle row (15.5 m) but under the border on the row of its clicks (13.4 m); another is tight with the fixed-centre camera (14.25 m) and wide with a free homography (14.65 m). And it does not set these stills apart from the wide clips: the older line fits of G30 and G31 (unvalidated) give 17.1 m median on both (2,774 and 1,309 frames).
- Not done: the acceptance test; whole-clip registration of the 16 clicked clips (Colab run pending); any click outside the key.

Amended: the runtime score of the acceptance test is read over all keyframe pairs. "Claude clicks blind, the owner confirms; 30-45 minutes" no longer holds: the owner clicks the truth himself, and the time is unmeasured. "All stills are tight" in the first version of this outcome is withdrawn; "all points inside the key" stands.
