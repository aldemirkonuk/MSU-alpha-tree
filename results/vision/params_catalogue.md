# Vision parameter catalogue

Generated from `src/msu_alpha/vision/params.py`. 71 per-frame signals, each summarised 9 ways over a window, give **639 parameters per tracked player**.

**Status: defined and computable, not validated.** No value has been checked against labelled truth yet. Measured so far on training clip G30: a standing player still reads up to about 1.0 m/s, and acceleration has a noise floor of about 1.2 m/s² (`params_noise_floor_G30.json`). Body geometry only: no face, skin, hair or appearance signal.

Summaries per signal: `mean` (mean over the window), `std` (standard deviation over the window), `min` (smallest value), `p10` (10th percentile), `median` (median), `p90` (90th percentile), `max` (largest value), `range_p10_p90` (90th minus 10th percentile), `abs_mean` (mean of the absolute value). A parameter is named `signal__summary`, for example `speed_mps__p90`.

## Image box

3 signals, 27 parameters. On G30 a value exists for 100% of tracks.

| Signal | Unit | Definition |
|---|---|---|
| `box_height_px` | px | Height of the player's box in the image. |
| `box_aspect` | ratio | Box width over box height (low when upright, high when crouched or on the floor). |
| `box_foot_y_px` | px | Image row of the bottom of the box (the feet). |

## Court movement (needs court registration)

16 signals, 144 parameters. On G30 a value exists for 80% of tracks.

| Signal | Unit | Definition |
|---|---|---|
| `x_m` | m | Foot position across the court (0 = rim line, positive to one sideline). |
| `y_m` | m | Foot position along the court from the near rim. |
| `speed_mps` | m/s | Speed of the foot point on the floor, from smoothed positions. |
| `accel_mps2` | m/s^2 | Rate of change of speed (positive = speeding up, negative = braking); coarse, about 1 s resolution. |
| `accel_abs_mps2` | m/s^2 | Size of the acceleration vector (speeding up, braking and turning together); coarse, about 1 s resolution. |
| `turn_rate_dps` | deg/s | How fast the direction of travel changes; only while moving faster than 1.5 m/s. |
| `dist_near_rim_m` | m | Distance from the near rim. |
| `dist_far_rim_m` | m | Distance from the far rim. |
| `dist_closest_rim_m` | m | Distance from whichever rim is closer. |
| `dist_sideline_m` | m | Distance from the nearer sideline. |
| `dist_baseline_m` | m | Distance from the nearer end line. |
| `in_paint` | share | 1 while inside either lane (between the lane lines, end line to free-throw line). |
| `beyond_arc` | share | 1 while farther than the three-point distance from the closer rim. |
| `in_corner` | share | 1 while within 4.5 m of an end line and within 2 m of a sideline. |
| `moving_fast` | share | 1 while faster than 5 m/s (sprint). |
| `standing` | share | 1 while slower than 0.5 m/s. |

## Relation to other tracked players (needs court registration)

7 signals, 63 parameters. On G30 a value exists for 83% of tracks.

| Signal | Unit | Definition |
|---|---|---|
| `nearest_player_m` | m | Distance to the closest other tracked player. |
| `second_nearest_player_m` | m | Distance to the second closest other tracked player. |
| `players_within_2m` | count | Other tracked players within 2 m. |
| `players_within_4m` | count | Other tracked players within 4 m. |
| `mean_dist_others_m` | m | Mean distance to all other tracked players in the frame. |
| `dist_group_centre_m` | m | Distance from the centre of all tracked players in the frame. |
| `closing_speed_nearest_mps` | m/s | Rate at which the distance to the closest other player shrinks (positive = closing). |

## Team-aware relations (needs court registration and team labels)

9 signals, 81 parameters. Teams come from jersey colour (`tools/vision/team_assign.py`), unvalidated. On G30 a value exists for 63% of tracks.

| Signal | Unit | Definition |
|---|---|---|
| `nearest_opponent_m` | m | Distance to the closest tracked player of the other team. |
| `nearest_teammate_m` | m | Distance to the closest tracked player of the same team. |
| `opponents_within_2m` | count | Players of the other team within 2 m. |
| `opponents_within_4m` | count | Players of the other team within 4 m. |
| `teammates_within_4m` | count | Players of the same team within 4 m. |
| `closing_speed_nearest_opponent_mps` | m/s | Rate at which the distance to the closest opponent shrinks (positive = closing). |
| `dist_own_team_centre_m` | m | Distance from the centre of the tracked players of the same team. |
| `own_team_spread_m` | m | Mean distance of the same team's tracked players from their centre (spacing). |
| `opp_team_spread_m` | m | Mean distance of the other team's tracked players from their centre. |

## Body pose (needs keypoints)

26 signals, 234 parameters. On G30 a value exists for 22% of tracks (poses were only computed for the first 600 of 3,601 frames).

| Signal | Unit | Definition |
|---|---|---|
| `knee_l_deg` | deg | Left knee angle (hip-knee-ankle); 180 = straight. |
| `knee_r_deg` | deg | Right knee angle. |
| `hip_l_deg` | deg | Left hip angle (shoulder-hip-knee); 180 = upright. |
| `hip_r_deg` | deg | Right hip angle. |
| `elbow_l_deg` | deg | Left elbow angle (shoulder-elbow-wrist). |
| `elbow_r_deg` | deg | Right elbow angle. |
| `arm_raise_l_deg` | deg | Left upper arm against the torso line (hip-shoulder-elbow); 0 = arm down, 180 = straight up. |
| `arm_raise_r_deg` | deg | Right upper arm against the torso line. |
| `torso_lean_deg` | deg | Hip-centre to shoulder-centre against vertical, in the image. |
| `shoulder_tilt_deg` | deg | Shoulder line against horizontal, folded to -90..90. |
| `hip_tilt_deg` | deg | Hip line against horizontal, folded to -90..90. |
| `head_offset_ratio` | ratio | Nose ahead of the shoulder centre, over shoulder width. |
| `wrist_l_above_shoulder` | ratio | Left wrist height above the left shoulder, over torso length (positive = hand up). |
| `wrist_r_above_shoulder` | ratio | Right wrist height above the right shoulder, over torso length. |
| `hands_up` | count | Number of wrists above the shoulder line (0, 1 or 2). |
| `wrist_spread_ratio` | ratio | Distance between the wrists over shoulder width. |
| `stance_width_ratio` | ratio | Distance between the ankles over shoulder width. |
| `knee_spread_ratio` | ratio | Distance between the knees over the distance between the ankles. |
| `crouch_ratio` | ratio | Hip height above the ankles over shoulder height above the ankles (lower = deeper crouch). |
| `torso_length_px` | px | Shoulder centre to hip centre. |
| `leg_length_px` | px | Hip centre to ankle centre. |
| `torso_leg_ratio` | ratio | Torso length over leg length, as seen. |
| `knee_asym_deg` | deg | Left knee angle minus right knee angle. |
| `elbow_asym_deg` | deg | Left elbow angle minus right elbow angle. |
| `arm_raise_asym_deg` | deg | Left arm raise minus right arm raise. |
| `pose_conf` | 0-1 | Mean keypoint confidence reported by the pose model. |

## Body pose rates (needs keypoints)

10 signals, 90 parameters. On G30 a value exists for 21% of tracks (poses were only computed for the first 600 of 3,601 frames).

| Signal | Unit | Definition |
|---|---|---|
| `knee_l_rate_dps` | deg/s | Rate of change of the left knee angle. |
| `knee_r_rate_dps` | deg/s | Rate of change of the right knee angle. |
| `hip_l_rate_dps` | deg/s | Rate of change of the left hip angle. |
| `hip_r_rate_dps` | deg/s | Rate of change of the right hip angle. |
| `elbow_l_rate_dps` | deg/s | Rate of change of the left elbow angle. |
| `elbow_r_rate_dps` | deg/s | Rate of change of the right elbow angle. |
| `arm_raise_l_rate_dps` | deg/s | Rate of change of the left arm raise. |
| `arm_raise_r_rate_dps` | deg/s | Rate of change of the right arm raise. |
| `torso_lean_rate_dps` | deg/s | Rate of change of the torso lean. |
| `crouch_rate_ps` | 1/s | Rate of change of the crouch ratio (negative = dropping). |

## Not in the catalogue yet

- Offense and defense roles per possession: need the possession's team from play-by-play joined to the team labels.
- Ball-related parameters: need a reliable ball track.
- Identity-level parameters (per named player): need jersey-number identity (stream C).
- Three-dimensional pose and joint loads: need a 3D lift and camera model.
- Event parameters (closeouts, screens, cuts): need labelled events; closeout and screen labels are being collected.
