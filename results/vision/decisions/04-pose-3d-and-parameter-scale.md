# Decision: Pose, 3D lift and the scale to thousands of parameters

Decided 2026-12-25 by a three-agent panel for the vision stream; provisional until the acceptance test is met.

## Decision
The catalogue grows by context (player pair, team possession, labelled action windows), not by more summaries. A parameter counts only with an error card; three counts are reported: defined, measured, resolved. ViTPose-base stays the 2D model, RTMPose Halpe-26 replaces it only if its foot points win the ground-point test below, and no 3D parameter enters the catalogue yet.

## Why
Measured here:
- 639 is 71 signals x 9 summaries. `abs_mean` repeats `mean` on non-negative signals. Pose values: 22% of tracks.
- A standing player reads up to 1.0 m/s; the jitter is in the ground point. Ankles gave 0.69 to 0.52 m/s on 2 segments: a hint.
- Position-adjusted 2D angles keep little per-track signal.
- ViTPose base 52, large 220 ms/frame (Mac GPU); RTMPose-m 64 ms (CPU). No accuracy is measured.
- About 200 ids per 2 minutes: no per-player family yet.
- `head_offset_ratio` uses the nose.

Published elsewhere:
- Off-the-shelf 3D on athletic motion: 214 mm, 65 mm after fine-tuning (AthletePose3D, arXiv 2503.07499).
- SAM 3D Body takes seconds per image (arXiv 2603.15603).
- Halpe's repository states no licence.

Assumed:
- Keypoint noise is 2% of box height until labels replace it.
- T4 speed near the Mac's.

## Rejected
- More signals x summaries: redundant, no error.
- RTMPose Halpe-26 as primary now (methods specialist): foot gain untested, data licence unclear.
- ViTPose-large everywhere: 4x cost, gain unmeasured.
- Assumed noise as the main error source (methods): measured ground-point residuals are replayed in time blocks (builder).
- Gating every action family on a detector at 0.8 (both): the detector fired 131 times for 2 events. Owner-confirmed clip times define the windows instead.
- Model choice on 200 holdout crops (ARCHITECTURE.md): choosing on holdout. Moved to training games.
- Dense 3D; learned embeddings as parameters.

## Acceptance test
Training games only: G30 fits, G31 tests.
1. Every reported value has error, n, coverage and tier, or "unmeasurable".
2. Predicted standing speed p95 within 0.67 to 1.5 times observed on G31.
3. Ground point, on 30 or more standing segments: p95 at most 0.6 m/s and at least 25% under box bottom. Foot points replace ankles only if a further 15% lower, with no larger offset from clicked feet.
4. Pair distance against clicked feet: median error at most 0.30 m. Team label right on 95% of clicked players.
5. "Resolved": error variance at most 25% of between-unit variance, and |r| under 0.95 with every kept parameter. The unit is a possession or labelled window, not a track id.
6. Joint error at most 4% of box height, label noise removed, before any angle counts as accurate.

Failed: a family that misses its test stays "defined".

## First step
One day, Mac CPU, saved tracks, no video.
- New `src/msu_alpha/vision/param_error.py`: replays G30 still-segment residuals (time blocks, 50 draws) through `court_signals`.
- `params.py`: per-signal summary whitelist, ankle ground point with box fallback, `head_offset_ratio` removed.
- `tools/vision/params_run.py` writes the tiers.

Then Colab T4: full-clip poses for G30 and G31, both models.

## Labels and data needed
- 60 frames with clicked feet and team: Claude clicks blind, the owner confirms 20 (about 30 minutes, estimated).
- 200 crops from training games, 50 blind and twice: owner about 3 hours.
- Owner-confirmed closeouts, screens and hustle clip times: in progress.

## Risks and open points
- The error card shows precision, not bias: wrong registration, identity or team stays invisible.
- Standing segments are easy frames; ankles are often hidden.
- Tight views register at 38%: court families lean to wide shots.
- Few parameters may pass.
- The 3D trial (40 labelled windows, bone-length spread) follows test 3.
- RTMPose data and SAM 3D Body licences: read before product use.

## Outcome of the first step (2026-12-25)

Built: `src/msu_alpha/vision/param_error.py`; in `params.py` the summary whitelist, ankle ground point with box fallback, tiers; `head_offset_ratio` removed. Results: `params_catalogue.md`, `params_catalogue_G30.json`, `param_error_G30.json`.

- Catalogue: 70 signals, 483 parameters defined, 199 measured, 0 resolved. All tier computable. Run: G30, 131 tracks.
- "Measured" is a simulated precision: 50 replays of standing jitter from 16 segments (2,463 frames). No truth is involved. 284 box and pose parameters are "unmeasurable".
- Ground point on 29,206 registered track-frames: ankles 16%, box with ankle offset 18%, box alone 66%. Poses cover the first 600 frames only.
- Ankle point and box bottom of one frame lie 0.78 m apart (median; 4,534 frames). Which is right is unmeasured.
- Standing speed p95: predicted 0.96, observed 1.05 m/s, ratio 0.92. Same clip: a consistency check only.
- Acceptance: line 1 met in form. Line 2 needs G31: not yet run. Lines 3 to 6: not yet run.

Amended: the catalogue is 483 parameters (70 signals with 1, 7 or 8 summaries), not 639 (71 x 9).
