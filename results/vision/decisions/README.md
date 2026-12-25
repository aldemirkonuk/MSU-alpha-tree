# Vision stream decisions

Each record was written by a three-agent panel (two specialists propose independently, a chair challenges both, checks the facts in the repository and decides). The vision stream owner (Mac session msu-colab) accepted all six on 2026-12-25 and owns them. Every decision is provisional until its acceptance test is met; a measured result overrides a record.

| # | Topic | Decision in one line | Status (2026-12-25) |
|---|---|---|---|
| 01 | Ground point and kinematics | Ankle midpoint (box bottom as fallback) plus an offline forward-backward Kalman smoother, with settings frozen in simulation first | First step done: simulation line 1 not met by any method. Acceptance test not yet run. |
| 02 | Court registration and camera model | A fixed-centre pan-tilt-zoom camera per game, fitted to point matches from clicked keyframes; line pixels no longer refine or accept anything | First step done: 0.10 m median on held-out clicks (24 points). Acceptance test not yet run. |
| 03 | Tracking and identity | Two passes on saved detections: short pure tracklets, then offline linking under hard rules; only team plus jersey number names a player | First step done (Mac part): 202 ids to 170, not halved; no identity labels. Acceptance test not yet run. |
| 04 | Pose, 3D and parameter scale | Grow the catalogue by context, not by more summaries; a parameter counts only with an error card; no 3D parameter yet | First step done: 483 parameters, 199 with a simulated error, 0 resolved. Acceptance test not yet run. |
| 05 | Event detection | Detect at play-by-play anchors, closeouts at shot attempts first, with a two-number displacement rule that abstains when tracking breaks | First step done (code and dry run): at most 4 of 7 windows evaluable. Nothing fitted. Acceptance test not yet run. |
| 06 | Measurement and validation | Five tiers enforced in code (computable, checked, measured-dev, validated, gold-confirmed); "state of the art" is claimed per layer on public test splits only | First step done: scorer built; the shift line fails on leave-one-out. Layer pass marks not yet run. |

Each record ends with "Outcome of the first step": what was built, the measured numbers with n, and an "Amended:" line where a measurement contradicts the record's text. The catalogue is 483 parameters, not the 639 that records 04 and 06 name.

Two corrections these panels made to earlier board rows of this stream:
- The "clearly wrong" hand fits on G32/G35 were a naming bug in `tools/vision/anchor_fit_points.py` (the lane-side names of the free-throw ends and of the baseline corners were swapped together, not independently). With the fix the fits are 1.4 and 1.6 px off the clicks.
- Every screen tag the owner has made so far is on a held-out gold game, so none may train or tune a detector. Labels meant for training go on training games.
