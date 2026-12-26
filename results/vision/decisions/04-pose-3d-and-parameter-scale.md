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

## Outcome of the first step (2026-12-25; numbers as the result files stand after the rerun on whole-clip poses)

Built: `src/msu_alpha/vision/param_error.py`; in `params.py` the summary whitelist, ankle ground point with box fallback, tiers; `head_offset_ratio` removed. Results: `params_catalogue.md`, `params_catalogue_G30.json`, `params_catalogue_G31.json`, `param_error_G30.json`, `kinematics_in_params.json`.

- Catalogue: 70 signals, 483 parameters defined, 199 measured, 0 resolved. All tier computable. Run: G30, 200 tracks; the 129 of 60 frames or more get values and error cards. (First version: 131 tracks.)
- "Measured" is a simulated precision: 50 replays of standing jitter from 16 segments (2,506 frames). No truth is involved. 284 parameters are "unmeasurable".
- Ground point on 29,091 registered track-frames: ankles 84.4%, box with ankle offset 15.6%, box alone 0%. (First version, with poses on the first 600 frames only: 16%, 18%, 66%.)
- Ankle point and box bottom of one frame lie 0.76 m apart on G30 (median; 23,027 frames) and 0.60 m on G31 (11,068 frames). Which is right is unmeasured.
- Standing speed p95 on G30: predicted 1.03, observed 0.74 m/s, ratio 1.39 (interval 0.97 to 1.81; 16 segments). Same clip: a consistency check only. (First version: 0.96, 1.05, ratio 0.92.)
- Line 2, on G31 with every setting fixed on G30: predicted 0.592, observed 0.589 m/s, ratio 1.00 (interval 0.88 to 1.12; allowed 0.67 to 1.5). Met, on 5 standing segments (637 frames). It says the replay reproduces the standing noise of a second clip, not that any speed is right.
- Guards added in review: smoothing and differences stay inside one run of consecutive frames and stop at a new registration. G30 then has no speed above 10 m/s (0 of 16,193 frames, maximum 7.19 m/s; 16 frames before).
- Smoother: the moving average stays the default; RTS failed 2 of 5 checks fixed beforehand (record 01).
- Acceptance: line 1 met in form; line 2 met on 5 segments; lines 3 to 6 not run. Line 3 asks 30 standing segments; G30 has 16, G31 2.

Amended: the catalogue is 483 parameters (70 signals with 1, 7 or 8 summaries), not 639 (71 x 9). Under "Why", "Pose values: 22% of tracks" no longer holds (poses cover every track-frame), and the 2-segment ankle hint is replaced by the 16-segment reading of record 01, which does not decide between the ground points.

## Correction: speeds beside registration gaps (2026-12-25)

The moving average skipped missing positions, so beside a gap it was one-sided and bent the speed: up to 1.75 m/s on a simulated 5 m/s runner. It now reads a straight line through the samples it has; full windows are unchanged to the last bit. Pose rates have no value there instead, because the line did worse for them.

- Affected speed values: 710 of 16,193 on G30 (median change 0.05 m/s, largest 2.6) and 1,005 of 7,533 on G31 (0.07, largest 3.1).
- 248 of 483 parameters changed on at least one G30 track, 208 on G31. All dependent result files are regenerated. Default smoother and every verdict stay as they were.
- Checked by cutting real gap patterns into complete G30 paths: extra speed error 0.22 m/s before, 0.11 after. That is the error a gap adds, not the total error.
- Worse on G31: one acceleration now reads 10.2 m/s^2, above the stated 10 limit.

## Correction: closing speed (2026-12-25)

The two closing speeds used the distance to whoever was nearest, so every change of nearest player faked a jump. Each value now follows one player, the one nearest at that moment.

- Rule, written beforehand: error at most half the old one, and at most 20% of the old values lost.
- Simulation on new seeds: 3.3 to 0.7 m/s (any player) and 6.1 to 0.6 m/s (opponent); 11% and 12% lost. On G30, 9% and 8% lost, and readings over 10 m/s fall from 0.5% and 0.9% to 0.1% and 0.2%. Met.
- A first version gave no value beside a gap. It missed the 20% limit (25%), and the limit had been waived after the result was seen. That version and the waiver are withdrawn.
- Not checked against truth. An error of 0.6 to 0.7 m/s per value is still large against a closeout of a few m/s. The opponent version rests on unconfirmed team colours and cannot be read on G31.
