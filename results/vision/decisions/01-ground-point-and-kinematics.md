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
