# Vision parameter catalogue

Generated from `src/msu_alpha/vision/params.py` by `tools/vision/params_run.py`; do not edit by hand. 70 per-frame signals, each with the summaries that say something new, give **483 parameters per tracked player**.

| Count | Parameters | Meaning |
|---|---|---|
| defined | 483 | In the catalogue, with name, unit, definition and tier. |
| measured | 199 | Has an error card with a number. Today that number is a simulated precision, not a check against truth. |
| resolved | 0 | Error variance at most 25% of the variance between possessions or labelled windows, and not a copy of a kept parameter (correlation under 0.95 in size). No such units exist yet, so nothing can be resolved. |

**Tier of every parameter: `computable`.** The tiers are `computable`, `checked`, `measured-dev`, `validated`, `gold-confirmed`; only the last two may feed analytics. No value has been checked against labelled truth. Body geometry only: no face, skin, hair or appearance signal, and no face keypoint is read.

Summaries: `mean` (mean over the window), `std` (standard deviation over the window), `min` (smallest value), `p10` (10th percentile), `median` (median), `p90` (90th percentile), `max` (largest value), `abs_mean` (mean of the absolute value). A parameter is named `signal__summary`, for example `speed_mps__p90`. A summary is dropped where it says nothing the kept ones do not: a 0/1 flag keeps only `mean` (the share of frames); `abs_mean` stays only where the sign is a direction (on a signal that is never negative it equals `mean`; `y_m`, `dist_sideline_m` and `dist_baseline_m` go negative behind the rim line or out of bounds and lose it too); the former `range_p10_p90` is gone because both percentiles are kept. 5 signals keep 1; 42 signals keep 7; 23 signals keep 8.

Run behind the shares and errors below: training clip G30, 120 s; tracker v2 (200 ids); ViTPose-base poses on every track-frame; team labels of the same tracks from torso colour (unsupervised, unvalidated); 129 tracks of 60 frames or more.

## Ground point

Court positions come from the point where the player meets the floor: the midpoint of the two ankles where the pose model is confident about both (at least 0.5), elsewhere the box bottom moved by that track's running box-minus-ankle offset, and the box bottom alone for a track without poses. In this run: ankles 87%, box with ankle offset 13%, box alone 0% of the 29091 registered track-frames. On the 23791 frames that have both, the ankle point and the box bottom land 0.76 m apart on the floor (median; 90th percentile 1.12 m), so a distance between a track with poses and one without can be off by up to about that much. Which of the two is nearer the true foot position is not measured yet (decision 01, tests 2 to 4).

## Image box

3 signals, 21 parameters. In this run a parameter of this group has a value on 100% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `box_height_px` | px | 7 | unmeasurable | Height of the player's box in the image. |
| `box_aspect` | ratio | 7 | unmeasurable | Box width over box height (low when upright, high when crouched or on the floor). |
| `box_foot_y_px` | px | 7 | unmeasurable | Image row of the bottom of the box (the feet). |

## Court movement (needs court registration)

16 signals, 85 parameters. In this run a parameter of this group has a value on 70% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `x_m` | m | 8, with `abs_mean` | 0.062 m | Ground-point position across the court (0 = rim line, positive to one sideline). |
| `y_m` | m | 7 | 0.053 m | Ground-point position along the court from the near rim. |
| `speed_mps` | m/s | 7 | 0.078 m/s | Speed of the ground point on the floor, from smoothed positions. |
| `accel_mps2` | m/s^2 | 8, with `abs_mean` | 0.083 m/s^2 | Rate of change of speed (positive = speeding up, negative = braking); coarse, about 1 s resolution. |
| `accel_abs_mps2` | m/s^2 | 7 | 0.13 m/s^2 | Size of the acceleration vector (speeding up, braking and turning together); coarse, about 1 s resolution. |
| `turn_rate_dps` | deg/s | 8, with `abs_mean` | 20 deg/s | How fast the direction of travel changes; only while moving faster than 1.5 m/s. |
| `dist_near_rim_m` | m | 7 | 0.05 m | Distance from the near rim. |
| `dist_far_rim_m` | m | 7 | 0.039 m | Distance from the far rim. |
| `dist_closest_rim_m` | m | 7 | 0.038 m | Distance from whichever rim is closer. |
| `dist_sideline_m` | m | 7 | 0.046 m | Distance from the nearer sideline. |
| `dist_baseline_m` | m | 7 | 0.053 m | Distance from the nearer end line. |
| `in_paint` | share | `mean` only | 0.0095 share | 1 while inside either lane (between the lane lines, end line to free-throw line). |
| `beyond_arc` | share | `mean` only | 0.0087 share | 1 while farther than the three-point distance from the closer rim. |
| `in_corner` | share | `mean` only | 0.015 share | 1 while within 4.5 m of an end line and within 2 m of a sideline. |
| `moving_fast` | share | `mean` only | 0.0076 share | 1 while faster than 5 m/s (sprint). |
| `standing` | share | `mean` only | 0.065 share | 1 while slower than 0.5 m/s. |

## Relation to other tracked players (needs court registration)

7 signals, 50 parameters. In this run a parameter of this group has a value on 74% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `nearest_player_m` | m | 7 | 0.046 m | Distance to the closest other tracked player. |
| `second_nearest_player_m` | m | 7 | 0.044 m | Distance to the second closest other tracked player. |
| `players_within_2m` | count | 7 | 0.034 count | Other tracked players within 2 m. |
| `players_within_4m` | count | 7 | 0.044 count | Other tracked players within 4 m. |
| `mean_dist_others_m` | m | 7 | 0.033 m | Mean distance to all other tracked players in the frame. |
| `dist_group_centre_m` | m | 7 | 0.035 m | Distance from the centre of all tracked players in the frame. |
| `closing_speed_nearest_mps` | m/s | 8, with `abs_mean` | 0.074 m/s | Rate at which the distance to the closest other player shrinks (positive = closing). |

## Team-aware relations (needs court registration and team labels; teams come from jersey colour, unvalidated)

9 signals, 64 parameters. In this run a parameter of this group has a value on 56% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `nearest_opponent_m` | m | 7 | 0.042 m | Distance to the closest tracked player of the other team. |
| `nearest_teammate_m` | m | 7 | 0.057 m | Distance to the closest tracked player of the same team. |
| `opponents_within_2m` | count | 7 | 0.025 count | Players of the other team within 2 m. |
| `opponents_within_4m` | count | 7 | 0.026 count | Players of the other team within 4 m. |
| `teammates_within_4m` | count | 7 | 0.03 count | Players of the same team within 4 m. |
| `closing_speed_nearest_opponent_mps` | m/s | 8, with `abs_mean` | 0.066 m/s | Rate at which the distance to the closest opponent shrinks (positive = closing). |
| `dist_own_team_centre_m` | m | 7 | 0.028 m | Distance from the centre of the tracked players of the same team. |
| `own_team_spread_m` | m | 7 | 0.016 m | Mean distance of the same team's tracked players from their centre (spacing). |
| `opp_team_spread_m` | m | 7 | 0.016 m | Mean distance of the other team's tracked players from their centre. |

## Body pose (needs keypoints)

25 signals, 183 parameters. In this run a parameter of this group has a value on 100% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `knee_l_deg` | deg | 7 | unmeasurable | Left knee angle (hip-knee-ankle); 180 = straight. |
| `knee_r_deg` | deg | 7 | unmeasurable | Right knee angle. |
| `hip_l_deg` | deg | 7 | unmeasurable | Left hip angle (shoulder-hip-knee); 180 = upright. |
| `hip_r_deg` | deg | 7 | unmeasurable | Right hip angle. |
| `elbow_l_deg` | deg | 7 | unmeasurable | Left elbow angle (shoulder-elbow-wrist). |
| `elbow_r_deg` | deg | 7 | unmeasurable | Right elbow angle. |
| `arm_raise_l_deg` | deg | 7 | unmeasurable | Left upper arm against the torso line (hip-shoulder-elbow); 0 = arm down, 180 = straight up. |
| `arm_raise_r_deg` | deg | 7 | unmeasurable | Right upper arm against the torso line. |
| `torso_lean_deg` | deg | 8, with `abs_mean` | unmeasurable | Hip-centre to shoulder-centre against vertical, in the image. |
| `shoulder_tilt_deg` | deg | 8, with `abs_mean` | unmeasurable | Shoulder line against horizontal, folded to -90..90. |
| `hip_tilt_deg` | deg | 8, with `abs_mean` | unmeasurable | Hip line against horizontal, folded to -90..90. |
| `wrist_l_above_shoulder` | ratio | 8, with `abs_mean` | unmeasurable | Left wrist height above the left shoulder, over torso length (positive = hand up). |
| `wrist_r_above_shoulder` | ratio | 8, with `abs_mean` | unmeasurable | Right wrist height above the right shoulder, over torso length. |
| `hands_up` | count | 7 | unmeasurable | Number of wrists above the shoulder line (0, 1 or 2). |
| `wrist_spread_ratio` | ratio | 7 | unmeasurable | Distance between the wrists over shoulder width. |
| `stance_width_ratio` | ratio | 7 | unmeasurable | Distance between the ankles over shoulder width. |
| `knee_spread_ratio` | ratio | 7 | unmeasurable | Distance between the knees over the distance between the ankles. |
| `crouch_ratio` | ratio | 7 | unmeasurable | Hip height above the ankles over shoulder height above the ankles (lower = deeper crouch). |
| `torso_length_px` | px | 7 | unmeasurable | Shoulder centre to hip centre. |
| `leg_length_px` | px | 7 | unmeasurable | Hip centre to ankle centre. |
| `torso_leg_ratio` | ratio | 7 | unmeasurable | Torso length over leg length, as seen. |
| `knee_asym_deg` | deg | 8, with `abs_mean` | unmeasurable | Left knee angle minus right knee angle. |
| `elbow_asym_deg` | deg | 8, with `abs_mean` | unmeasurable | Left elbow angle minus right elbow angle. |
| `arm_raise_asym_deg` | deg | 8, with `abs_mean` | unmeasurable | Left arm raise minus right arm raise. |
| `pose_conf` | 0-1 | 7 | unmeasurable | Mean confidence of the 12 body joints reported by the pose model. |

## Body pose rates (needs keypoints)

10 signals, 80 parameters. In this run a parameter of this group has a value on 99% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `knee_l_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the left knee angle. |
| `knee_r_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the right knee angle. |
| `hip_l_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the left hip angle. |
| `hip_r_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the right hip angle. |
| `elbow_l_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the left elbow angle. |
| `elbow_r_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the right elbow angle. |
| `arm_raise_l_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the left arm raise. |
| `arm_raise_r_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the right arm raise. |
| `torso_lean_rate_dps` | deg/s | 8, with `abs_mean` | unmeasurable | Rate of change of the torso lean. |
| `crouch_rate_ps` | 1/s | 8, with `abs_mean` | unmeasurable | Rate of change of the crouch ratio (negative = dropping). |

## Error cards: a simulated precision, not a validation

Every parameter has a card in `results/vision/param_error_G30.json`: error, n, coverage and tier, or "unmeasurable". 199 cards carry a number, 284 say unmeasurable (the image-box and pose parameters: no jitter replay exists for them).

How the number is made: 16 stretches (2506 frames) of people standing still on G30 show how much the ground point jitters (median 0.055 m about their own 1.5 s average). That jitter is replayed in time blocks, 50 times, on every track's smoothed path, and each parameter is recomputed. The error is the root mean square distance between the replayed and the clean value, pooled over all tracks: it is small for a running player and much larger for a standing one, whose whole reading is jitter.

Check on the same clip: the replay predicts that a standing person reads 1.036 m/s at the 95th percentile; the observed value is 0.739 m/s (ratio 1.402, each stretch predicted from the others). The test game for this check is G31; it has not been run.

What the cards do not show: bias. A wrong court registration, a swapped identity or a wrong team label moves the clean and the replayed value together. Standing people are the easy frames, and jitter slower than 1.5 s is not replayed, so the real error of a running player is larger. A card never raises a tier.

## Not in the catalogue yet

- Offense and defense roles per possession: need the possession's team from play-by-play joined to the team labels.
- Player-pair, team-possession and labelled-action-window parameters: the way the catalogue is meant to grow (decision 04), not more summaries.
- Ball-related parameters: need a reliable ball track.
- Identity-level parameters (per named player): need jersey-number identity (stream C).
- Three-dimensional pose and joint loads: no 3D parameter enters before the 3D trial of decision 04.
- Event parameters (closeouts, screens, cuts): need owner-confirmed events on training games.
- `head_offset_ratio` was removed: it read the nose, a face point.
