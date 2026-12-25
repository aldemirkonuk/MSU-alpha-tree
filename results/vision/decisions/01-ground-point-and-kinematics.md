# Decision: Ground point and kinematics

Decided 2026-12-25 by a three-agent panel for the vision stream; provisional until the acceptance test is met.

## Decision

Ground point: the confidence-gated ankle midpoint from the COCO-17 poses we already run, with the box bottom, corrected by that track's running box-minus-ankle offset, as fallback. Filter: an offline forward-backward Kalman (RTS) smoother in court metres, split at track gaps and registration jumps, noise from the homography Jacobian. Constant velocity or constant acceleration is chosen in simulation; filter settings are frozen there, before any standing-player test.

## Why

Measured here (training G30):
- Smoothing the registration changes nothing: standing speed p95 1.03 to 1.03 m/s. The jitter is in the ground point.
- Ankle against box bottom: 0.69 to 0.52 m/s, on 2 segments only. A hint.
- Code check: acceleration spans 63 frames (2.1 s) and the moving average runs across track gaps.
- Chair's check: 6 cm of independent noise would give about 0.1 m/s after 0.5 s of smoothing. We read 1.0. So the noise is correlated, or the "standing" players shuffle; they were picked by smoothed speed, which is circular.

Published elsewhere (specialists' search summaries, not re-read): broadcast football trackers showed speed RMSE of 0.34 to 2.38 m/s against stadium tracking.

Assumed: RTS keeps stop and cut timing better than moving averages; NBA motion at 25 Hz stands in for NCAA motion; T4 pose is no slower than the Mac's 52 ms per frame.

## Rejected

- Heel and toe keypoints (Halpe-26) as the primary point now: unmeasured on 70-200 px players, weights carry mixed licences. First challenger in the click test.
- Box bottom with a filter only: correlated box jitter passes any filter.
- Longer moving averages or Savitzky-Golay: erase the events we want. Baselines only.
- Learned ground-projection keypoint: needs floor truth we lack.
- PTZ camera with an ankle-height plane: calibration failed.
- Per-frame 3D body: too slow for whole games (assumed).
- Colab pose run as the first step (builder): the simulation is cheaper and decides first whether stops and cuts are measurable.

## Acceptance test

Thresholds are the panel's targets. Tune on G30, freeze, confirm on G31. Tight views (G32, G35) are reported, not gated. No holdout game.

1. Simulation (private tracking paths, low-passed, plus noise blocks from our standing residuals, at 1x and 2x): speed RMSE at most 0.5 m/s; peak speed within 0.5 m/s; decelerations of 3 m/s^2 or more found with precision and recall of at least 0.7; onset within 0.2 s. Pass at 1x, beating the moving average; report 2x.
2. Standing, with the frozen filter: at least 30 segments per game taken from play-by-play free throws (players on the lane), same frames for box and ankle: speed p95 at most 0.5 m/s, acceleration p95 at most 1.0 m/s^2.
3. Ankle point present on at least 70% of registered player-frames.
4. Clicked foot contacts: ankle median pixel error no worse than box bottom.

Failed: any line missed on G31. Then stops, cuts and first step are labelled "not measurable"; speed is reported only if it passes lines 1 and 2.

## First step

One day, Mac, CPU only, no video: new `tools/vision/kinematics_sim.py` compares the current averages, Savitzky-Golay, CV-RTS and CA-RTS on line 1. Aggregates only. Day two: Colab full-clip pose run for G30 and G31, keypoints to private Drive.

## Labels and data needed

- 120 foot-contact clicks over G30, G31, G32, each twice blind by an agent; about 2 hours. AI suggestions until the owner confirms them.
- Free-throw times from play-by-play; no labelling.
- The owner's closeout labels, later.

## Risks and open points

- No filter removes a wrong homography; one gate-passing frame was 125 px off.
- Standing noise understates noise on blurred, running players.
- Ankles vanish in crowds, where closeouts and cuts happen.
- ID breaks (about 200 IDs for 13 people) cut segments and lose first steps.
- Keypoints on private Drive: assumed allowed.

## Outcome of the first step (2026-12-25)

Built: `tools/vision/kinematics_sim.py`, the smoother in `src/msu_alpha/vision/kinematics.py`, tests. Results: `results/vision/kinematics_sim.json`. Simulation only.

- Truth: 3 games from the private research tracking set, two folds, 2,600 evaluation windows each. Noise: 21 standing segments (3,223 frames) of G30, box-bottom point, read two ways.
- Line 1 at 1x noise, 4 conditions: not met by any method. Worst line over its threshold (1.0 passes): moving average 3.05 to 3.15; Savitzky-Golay, CV-RTS, CA-RTS 1.31 to 1.79.
- The miss is deceleration detection: precision 0.46 to 0.73, recall 0.50 to 0.73, never both at 0.7. Speed RMSE: 0.20 to 0.54 m/s.
- Without noise the candidates reach precision 0.99, recall 0.89 to 0.97 (n = 1,768 and 1,912). The limit is the noise.
- CV against CA: two conditions each way. Not decided.
- Lines 2 to 4: not run in this step. Day two (Colab poses) followed: next section.

Amended: treat stops, cuts and first step as "not measurable" with a box-bottom ground point. No motion model is chosen, no setting frozen. Only the ankle point can reopen this.

## Outcome of day two and the G31 confirmation (2026-12-25)

Built: the ground point in `src/msu_alpha/vision/ground.py`, `tools/vision/ground_point_test.py`, the smoother choice rule in `param_error.py` with the default in `params.py`. Results: `results/vision/ground_point_G30.json`, `ground_point_G31.json`, `kinematics_in_params.json`, on whole-clip poses from the second Colab run. There is no position truth: every number is a noise reading at tier computable.

G30 (fitting clip):
- Line 3: met. Both ankles are confident on 86.7% of registered track-frames (30,116).
- Standing noise, 16 segments of 10 tracks, chosen by hip motion and not by the tested point: typical jitter 4.1 cm (ankle) against 4.4 cm (box bottom). Jitter p95 0.10 against 0.31 m; the interval of the difference (-0.42 to 0.005 m) includes zero.
- After the RTS smoother a standing player reads 0.35 to 0.42 m/s with the ankle point against 0.50 to 0.82 with the box, over 7 settings; the difference excludes zero at none of them. The file's verdict on which point is steadier: "the data cannot tell".
- The two points lie 0.76 m apart on the floor (median, 24,537 frames); the ankle point is farther from the camera on 99% of them. Which is the foot is unmeasured.

G31 (confirmation; reading rules written before the clip was read):
- Confirmed: ankle coverage. 81.4% of 14,850 registered track-frames; line 3 met.
- Confirmed in part: the offset. The direction holds (ankle point farther on 96% of 11,700 frames). The size does not: 0.60 m (interval 0.55 to 0.65) against 0.76 m (0.73 to 0.79).
- Not confirmed: "typical jitter the same, large episodes only in the box bottom", and "lower smoothed standing speed with the ankle point". G31 gives 2 standing segments under the primary rule; 6 are needed, so neither can be read. Under a rule added later (13 segments, not blind) neither confirms.

Smoother in the catalogue (`kinematics_in_params.json`): the moving average stays the default. RTS met 3 of 5 checks fixed beforehand on G30; it failed standing acceleration (1.09 against 0.51 m/s^2) and the share of frames beyond the physical limits (speed 0.04%, acceleration 0.23%, against 0.00% for both). G31 cannot confirm the standing readings (2 segments).

Not run: line 2 proper (30 free-throw segments per game from play-by-play) and line 4 (clicked foot contacts). No line beyond line 3 is met; no setting is frozen for game clips.

Amended: the hint under "Why" (0.69 to 0.52 m/s on 2 segments) is replaced by the 16-segment reading, which does not decide between the two points. The record names the RTS smoother; the default in code is the moving average until RTS passes its checks (stream owner, board row 2026-12-25T23:30Z). The risk line "one gate-passing frame was 125 px off" is withdrawn by `results/vision/anchor_fit_g32_g35_v0.json` (correction of 2026-12-25): the gate was shown a fit made from mis-named points.
