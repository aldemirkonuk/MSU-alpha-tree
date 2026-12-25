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

Court positions come from the point where the player meets the floor: the midpoint of the two ankles where the pose model is confident about both (at least 0.5), elsewhere the box bottom moved by that track's running box-minus-ankle offset, and the box bottom alone for a track without poses. In this run: ankles 84%, box with ankle offset 16%, box alone 0% of the 29091 registered track-frames. On the 23027 frames that have both, the ankle point and the box bottom land 0.76 m apart on the floor (median; 90th percentile 1.12 m), so a distance between a track with poses and one without can be off by up to about that much. Which of the two is nearer the true foot position is not measured yet (decision 01, tests 2 to 4).

## Guards against measurement artefacts

Three rules keep values out that the measurement itself fakes. Each was shown on training clip G30; none involves truth, and a value that passes them is still only `computable`.

1. **Runs of consecutive frames.** A track whose id was lost and revived has a hole in its frame numbers (119 of 129 tracks here). Every smoothing and every difference stays inside one run of consecutive frames; the 7 samples either side of a hole have no court value (15 for the acceleration), like the ends of a track. Before this rule positions were averaged over array indexes, across holes. Speed above 10 m/s: 16 of 19863 frames (7 tracks) before, 3 of 16494 frames (2 tracks) with the rule. The direction of travel follows the same rule: a sample without velocity has no heading (it was given heading 0 before, which put 309 turn-rate frames above 360 deg/s; 15 of 3907 are left).
2. **New registrations.** A frame at which the court registration was found anew starts a new run (23 such frames here). Measured against the camera motion, the floor steps by 4.941 m at such a frame (median; smallest 0.802 m, largest 25.738 m; n = 22) against 0.014 m between all other registered frames (largest 0.291 m; n = 2748). With this rule too: 0 of 16193 frames (0 tracks) above 10 m/s. The rule removes the faked speed only: where the registration steps by metres, the positions on at least one side of the step are wrong by about that much, and which side is not known.
3. **Shared poses.** Where two boxes overlap, the pose model can return one skeleton for both; the ankles of one track are then the other player's. A pose shared by two tracks of a frame (median joint distance under 0.05 heights of the smaller box) is dropped for both: 1268 of 37789 track-frames here. Such a frame has no pose value, and its ground point is the box moved by the track's own ankle offset. The limit is not a clean gap in the distances: 1127 track-frames would be dropped at 0.03 and 1395 at 0.1. Closest other player nearer than 0.3 m: 174 of 19370 frames (37 tracks) with the shared poses kept, 86 of 19370 frames (25 tracks) with the rule.

Not guarded: the 86 frames left with another player nearer than 0.3 m. In 82 of them the two boxes overlap by 0.3 or more (one player in front of another, the feet of the one behind hidden); whether the two are then that close on the floor is not measured. The suspicion that these are one person boxed twice does not hold: of the 141 pairs of tracks whose boxes ever overlap by 0.5 or more (512 pair-frames), 8 pairs (12 pair-frames) overlap for half of the shorter track or more; the others are two tracks passing, and no pair stays at that overlap for more than 8 frames in a row. This is a count of boxes, not a check of identities against labels.

The same rules on G31, unchanged (confirmation only; nothing was chosen there). Speed above 10 m/s: 0 of 9400 frames (0 tracks) before, 0 of 8081 frames (0 tracks) with rule 1, 0 of 7533 frames (0 tracks) with rules 1 and 2. Closest other player nearer than 0.3 m: 63 of 9430 frames (19 tracks) with the shared poses kept, 42 of 9430 frames (13 tracks) with rule 3. Boxes overlapping by 0.5 or more: 133 pairs, 6 of them possible duplicates. The floor steps by 0.127 m at a new registration there (median; smallest 0.007 m, largest 13.985 m; n = 27) and by up to 17.077 m between other registered frames (95th percentile 0.063 m; n = 1278). So the clean split seen on G30 is NOT confirmed: on that clip a new registration often does not step, and the registration also steps at frames rule 2 does not mark. Rule 2 is kept as frozen; a rule that follows the measured step itself has to be fitted on a third training clip.

## Image box

3 signals, 21 parameters. In this run a parameter of this group has a value on 100% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `box_height_px` | px | 7 | unmeasurable | Height of the player's box in the image. |
| `box_aspect` | ratio | 7 | unmeasurable | Box width over box height (low when upright, high when crouched or on the floor). |
| `box_foot_y_px` | px | 7 | unmeasurable | Image row of the bottom of the box (the feet). |

## Court movement (needs court registration)

16 signals, 85 parameters. In this run a parameter of this group has a value on 64% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `x_m` | m | 8, with `abs_mean` | 0.043 m | Ground-point position across the court (0 = rim line, positive to one sideline). |
| `y_m` | m | 7 | 0.033 m | Ground-point position along the court from the near rim. |
| `speed_mps` | m/s | 7 | 0.083 m/s | Speed of the ground point on the floor, from smoothed positions. |
| `accel_mps2` | m/s^2 | 8, with `abs_mean` | 0.064 m/s^2 | Rate of change of speed (positive = speeding up, negative = braking); coarse, about 1 s resolution. |
| `accel_abs_mps2` | m/s^2 | 7 | 0.12 m/s^2 | Size of the acceleration vector (speeding up, braking and turning together); coarse, about 1 s resolution. |
| `turn_rate_dps` | deg/s | 8, with `abs_mean` | 10 deg/s | How fast the direction of travel changes; only while moving faster than 1.5 m/s. |
| `dist_near_rim_m` | m | 7 | 0.033 m | Distance from the near rim. |
| `dist_far_rim_m` | m | 7 | 0.031 m | Distance from the far rim. |
| `dist_closest_rim_m` | m | 7 | 0.029 m | Distance from whichever rim is closer. |
| `dist_sideline_m` | m | 7 | 0.04 m | Distance from the nearer sideline. |
| `dist_baseline_m` | m | 7 | 0.033 m | Distance from the nearer end line. |
| `in_paint` | share | `mean` only | 0.012 share | 1 while inside either lane (between the lane lines, end line to free-throw line). |
| `beyond_arc` | share | `mean` only | 0.0099 share | 1 while farther than the three-point distance from the closer rim. |
| `in_corner` | share | `mean` only | 0.0091 share | 1 while within 4.5 m of an end line and within 2 m of a sideline. |
| `moving_fast` | share | `mean` only | 0.0053 share | 1 while faster than 5 m/s (sprint). |
| `standing` | share | `mean` only | 0.077 share | 1 while slower than 0.5 m/s. |

## Relation to other tracked players (needs court registration)

7 signals, 50 parameters. In this run a parameter of this group has a value on 70% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `nearest_player_m` | m | 7 | 0.044 m | Distance to the closest other tracked player. |
| `second_nearest_player_m` | m | 7 | 0.041 m | Distance to the second closest other tracked player. |
| `players_within_2m` | count | 7 | 0.036 count | Other tracked players within 2 m. |
| `players_within_4m` | count | 7 | 0.043 count | Other tracked players within 4 m. |
| `mean_dist_others_m` | m | 7 | 0.033 m | Mean distance to all other tracked players in the frame. |
| `dist_group_centre_m` | m | 7 | 0.036 m | Distance from the centre of all tracked players in the frame. |
| `closing_speed_nearest_mps` | m/s | 8, with `abs_mean` | 0.085 m/s | Rate at which the distance to the closest other player shrinks (positive = closing). |

## Team-aware relations (needs court registration and team labels; teams come from jersey colour, unvalidated)

9 signals, 64 parameters. In this run a parameter of this group has a value on 52% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `nearest_opponent_m` | m | 7 | 0.04 m | Distance to the closest tracked player of the other team. |
| `nearest_teammate_m` | m | 7 | 0.036 m | Distance to the closest tracked player of the same team. |
| `opponents_within_2m` | count | 7 | 0.026 count | Players of the other team within 2 m. |
| `opponents_within_4m` | count | 7 | 0.029 count | Players of the other team within 4 m. |
| `teammates_within_4m` | count | 7 | 0.03 count | Players of the same team within 4 m. |
| `closing_speed_nearest_opponent_mps` | m/s | 8, with `abs_mean` | 0.093 m/s | Rate at which the distance to the closest opponent shrinks (positive = closing). |
| `dist_own_team_centre_m` | m | 7 | 0.027 m | Distance from the centre of the tracked players of the same team. |
| `own_team_spread_m` | m | 7 | 0.015 m | Mean distance of the same team's tracked players from their centre (spacing). |
| `opp_team_spread_m` | m | 7 | 0.018 m | Mean distance of the other team's tracked players from their centre. |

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

Check on the same clip: the replay predicts that a standing person reads 1.024 m/s at the 95th percentile; the observed value is 0.74 m/s (ratio 1.384, each stretch predicted from the others). Test on a second clip (decision 04, test 2; every setting fixed before it was read): the jitter of G30 replayed on the 5 standing stretches (637 frames) of G31 predicts 0.591 m/s against 0.589 m/s observed: ratio 1.003 (95% interval [0.881, 1.108], whole stretches redrawn), inside the 0.67 to 1.5 the test asks for. With 5 stretches that interval is too narrow to lean on; with any one stretch left out the ratio stays between 0.965 and 1.048. No truth is involved: this says the replay reproduces the standing noise of a second clip, not that any speed is right.

What the cards do not show: bias. A wrong court registration, a swapped identity or a wrong team label moves the clean and the replayed value together. Standing people are the easy frames, and jitter slower than 1.5 s is not replayed, so the real error of a running player is larger. A card never raises a tier.

## Not in the catalogue yet

- Offense and defense roles per possession: need the possession's team from play-by-play joined to the team labels.
- Player-pair, team-possession and labelled-action-window parameters: the way the catalogue is meant to grow (decision 04), not more summaries.
- Ball-related parameters: need a reliable ball track.
- Identity-level parameters (per named player): need jersey-number identity (stream C).
- Three-dimensional pose and joint loads: no 3D parameter enters before the 3D trial of decision 04.
- Event parameters (closeouts, screens, cuts): need owner-confirmed events on training games.
- `head_offset_ratio` was removed: it read the nose, a face point.
