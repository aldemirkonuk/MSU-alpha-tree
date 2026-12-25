# Vision stream decisions

Each record was written by a three-agent panel (two specialists propose independently, a chair challenges both, checks the facts in the repository and decides). The vision stream owner (Mac session msu-colab) accepted all six on 2026-12-25 and owns them. Every decision is provisional until its acceptance test is met; a measured result overrides a record.

| # | Topic | Decision in one line | Status (2026-12-26) |
|---|---|---|---|
| 01 | Ground point and kinematics | Ankle midpoint (box bottom as fallback) plus an offline forward-backward Kalman smoother, with settings frozen in simulation first | Simulation line 1 not met by any method. Line 3 (ankle coverage) met on G30 and G31. Which point is steadier: the data cannot tell. The moving average stays the default smoother. Lines 2 and 4 not run. |
| 02 | Court registration and camera model | A fixed-centre pan-tilt-zoom camera per game, fitted to point matches from clicked keyframes; line pixels no longer refine or accept anything | 0.10 m median on held-out clicks (24 points, 4 stills). Acceptance now uses all keyframe pairs; that score is not shown to rank the error on the stills (-0.20, n = 10, interval -0.89 to 0.66). Agent clicks are not court truth. Acceptance test not yet run. |
| 03 | Tracking and identity | Two passes on saved detections: short pure tracklets, then offline linking under hard rules; only team plus jersey number names a player | Offline linking does not clearly beat online revival (204 against 200 ids on G30, 254 against 277 on G31). First jersey run negative: no number accepted on any tracklet, so the naming rule has no input yet. No identity labels. Acceptance test not yet run. |
| 04 | Pose, 3D and parameter scale | Grow the catalogue by context, not by more summaries; a parameter counts only with an error card; no 3D parameter yet | 483 parameters, 199 with a simulated error, 0 resolved. Line 2 met on G31 (ratio 1.00, 5 standing segments). Lines 3 to 6 not run. |
| 05 | Event detection | Detect at play-by-play anchors, closeouts at shot attempts first, with a two-number displacement rule that abstains when tracking breaks | Code and dry run only: at most 4 of 7 windows evaluable. Nothing fitted. Team groups fail on G31, the scoring clip. Acceptance test not yet run. |
| 06 | Measurement and validation | Five tiers enforced in code (computable, checked, measured-dev, validated, gold-confirmed); "state of the art" is claimed per layer on public test splits only | Scorer built; the shift line is not met on real clicks (0.44 and 0.42 m for 0.5); the old pixel check is no longer run. Layer pass marks not yet run. |

Each record keeps its decision text as written. It ends with dated outcome sections: what was built, the measured numbers with n, and an "Amended:" line where a measurement or a later call of the stream owner contradicts the record's text. Where a result file was regenerated, the outcome carries the file's present numbers and names the earlier ones. The catalogue is 483 parameters, not the 639 that records 04 and 06 name.

Two corrections these panels made to earlier board rows of this stream:
- The "clearly wrong" hand fits on G32/G35 were a naming bug in `tools/vision/anchor_fit_points.py` (the lane-side names of the free-throw ends and of the baseline corners were swapped together, not independently). With the fix the fits are 1.4 and 1.6 px off the clicks.
- Every screen tag the owner has made so far is on a held-out gold game, so none may train or tune a detector. Labels meant for training go on training games.
