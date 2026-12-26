# Vision parameter catalogue

**Parameters defined in total: 559** = 483 per tracked player (the sections that follow) + 76 by possession and by player pair (the context families, from the marker line `<!-- context families: begin` near the end of this file). **All 559 are tier `computable`**: defined and computed, none checked against truth. To regenerate this file: `tools/vision/params_run.py --md results/vision/params_catalogue.md` writes everything above the marker line and drops the rest, then `tools/vision/params_by_possession.py --md results/vision/params_catalogue.md --agg-in results/vision/params_context_G30.json` puts this line and the context sections back.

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

## Court kinematics

Positions, speed and acceleration come from one ground point (the `ankle_fallback` point of `msu_alpha.vision.ground`) through one of two smoothers, `court_signals(smoother=...)`. **The default is `moving_average`.** Both stay inside one run of consecutive frames and never cross a new registration.

- `moving_average`: a 15-frame average and a difference over +-5 frames for position and speed, 31 and +-8 (twice) for acceleration. The first and last 12 samples of a run have no speed, 31 no acceleration.
- `rts`: the forward-backward Kalman smoother of `msu_alpha.vision.kinematics`, model `cv`, q = 0.1, pixel noise 2.84 px weighted by what a pixel is worth on the floor at the ground point. Settings from `results/vision/kinematics_sim.json`: the setting chosen in the most tuning conditions of the simulation (2 of 4); the simulation itself froze nothing and no method met its line. Not tuned on any game clip, but not picked blind either: `results/vision/ground_point_G30.json` had already read all seven simulation settings on the same standing segments. Every sample of a piece gets a value, the ends included.

Comparison on G30 (fitting clip), no truth involved. Standing people: 16 segments on 10 tracks (1254 frames), picked from the hips by the rule of `results/vision/ground_point_G30.json`, never from the speed under test. 95th percentile on the frames both smoothers have: speed in m/s rts 0.372 against moving average 0.395 (difference -0.023, 95% interval -0.051 to 0.006, whole segments redrawn); size of the acceleration vector in m/s^2 rts 1.09 against moving average 0.51 (difference 0.58, 95% interval 0.426 to 0.813, whole segments redrawn); rate of change of speed in m/s^2 rts 0.741 against moving average 0.396 (difference 0.345, 95% interval 0.18 to 0.539, whole segments redrawn).

Beyond the stated limits (10 m/s, 10 m/s^2), each smoother on its own frames: speed 0.04% of 24804 frames with rts against none of 16193 with the moving average; acceleration 0.23% against none. Coverage of the 26562 track-frames with a court position: speed on 93% with rts against 61%, acceleration on 93% against 36%.

Choice: `moving_average`. The rule (`param_error.CHOICE_RULE`) asks for all five checks: standing segments 16 (at least 6 asked): met; standing speed not higher with rts (0.372 against 0.395 m/s): met; standing acceleration not higher with rts (1.09 against 0.51 m/s^2): NOT met; share of frames beyond the limits not higher with rts (speed 0.04% against 0.00%, acceleration 0.23% against 0.00%): NOT met; speed frames not fewer with rts (24804 against 16193): met. Not all five are met, so the smoother already in use stays the default and rts is available on request (`smoother="rts"`). The acceleration reading does not hang on the one setting wired in: of the 7 settings the simulation's tuning conditions chose, 0 read a lower standing acceleration than the moving average (0.7 to 1.57 against 0.51 m/s^2, each on its own frames) and 6 a lower standing speed. Read as the rule reads it (frames both have), 0 of 7 would meet the acceleration check and 6 the speed check, so no setting of the simulation would have made rts the default. These checks are truth-free: they cannot say which smoother is nearer the real motion.

Against this stands the simulation (`results/vision/kinematics_sim.json`), the only reading with a truth, and a simulated one: there the moving average is the farthest from the accuracy line (worst line over its threshold 3.047 to 3.154 over 4 conditions, against 1.436 to 1.771 for this RTS model; 1.0 or less passes, nothing passes), because it misses decelerations. The standing checks above cannot see a missed deceleration, so the two readings do not contradict each other and neither settles the choice: position truth (clicked foot contacts) is needed for that.

Confirmation on G31 with everything frozen (nothing chosen there): 2 standing segments, too few to read the standing checks (known beforehand from the ground-point test of that clip). standing speed p95 not higher with rts: not readable; standing accel vector p95 not higher with rts: not readable; share beyond limits not higher with rts: confirms; speed frames not fewer with rts: confirms. "Confirms" means the same answer as on the fitting clip, whichever way that answer went.

What this comparison cannot show:

- Which smoother is nearer the true speed or acceleration: there is no position truth on any clip, so every number of the comparison is a noise, plausibility or coverage reading.
- Lag and flattening: a smoother that reads less on standing people may also flatten a real stop or cut. The standing checks reward heavier smoothing by construction; the moving average's acceleration spans about 2 s, which is what the simulation counted against it.
- Bias shared by both smoothers: a wrong registration, a ground point that is not the foot, a swapped identity.
- Whether a value on the samples only the RTS smoother covers (the ends of a piece, short pieces) is usable: its own uncertainty is larger there and no abstention rule is fitted.

## Guards against measurement artefacts

Three rules keep values out that the measurement itself fakes. Each was shown on training clip G30; none involves truth, and a value that passes them is still only `computable`.

1. **Runs of consecutive frames.** A track whose id was lost and revived has a hole in its frame numbers (119 of 129 tracks here). Every smoothing and every difference stays inside one run of consecutive frames; the 7 samples either side of a hole have no position (12 no speed, 31 no acceleration, with the moving average), like the ends of a track. Before this rule positions were averaged over array indexes, across holes. Speed above 10 m/s: 16 of 19863 frames (7 tracks) before, 3 of 16494 frames (2 tracks) with the rule. The direction of travel follows the same rule: a sample without velocity has no heading (it was given heading 0 before, which put 309 turn-rate frames above 360 deg/s; 15 of 3910 are left).
2. **New registrations.** A frame at which the court registration was found anew starts a new run (23 such frames here). Measured against the camera motion, the floor steps by 4.941 m at such a frame (median; smallest 0.802 m, largest 25.738 m; n = 22) against 0.014 m between all other registered frames (largest 0.291 m; n = 2748). With this rule too: 0 of 16193 frames (0 tracks) above 10 m/s. The rule removes the faked speed only: where the registration steps by metres, the positions on at least one side of the step are wrong by about that much, and which side is not known.
3. **Shared poses.** Where two boxes overlap, the pose model can return one skeleton for both; the ankles of one track are then the other player's. A pose shared by two tracks of a frame (median joint distance under 0.05 heights of the smaller box) is dropped for both: 1268 of 37789 track-frames here. Such a frame has no pose value, and its ground point is the box moved by the track's own ankle offset. The limit is not a clean gap in the distances: 1127 track-frames would be dropped at 0.03 and 1395 at 0.1. Closest other player nearer than 0.3 m: 174 of 19370 frames (37 tracks) with the shared poses kept, 86 of 19370 frames (25 tracks) with the rule.

A window that lacks samples (the track has no court position on some of its frames) is read by a straight line through the samples it has, at the window's centre: their plain mean belongs to another moment and dragged the position. This concerns 710 of 16193 speed values and 963 of 9475 acceleration values here; the speeds among them moved by 0.05 m/s (median; 95th percentile 0.683, largest 2.552). The two closing speeds follow one other player through the window, the one closest at that moment, and read the same line where that player lacks a position. The pose rates have no value there instead: on real poses the line was farther from the reading with every sample than the mean. Values left out: 2933 of 31132 closing speeds and 22807 of 263276 pose rates.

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
| `x_m` | m | 8, with `abs_mean` | 0.042 m | Ground-point position across the court (0 = rim line, positive to one sideline). |
| `y_m` | m | 7 | 0.034 m | Ground-point position along the court from the near rim. |
| `speed_mps` | m/s | 7 | 0.082 m/s | Speed of the ground point on the floor, from smoothed positions. |
| `accel_mps2` | m/s^2 | 8, with `abs_mean` | 0.065 m/s^2 | Rate of change of speed (positive = speeding up, negative = braking); coarse: see Court kinematics for its noise floor. |
| `accel_abs_mps2` | m/s^2 | 7 | 0.12 m/s^2 | Size of the acceleration vector (speeding up, braking and turning together); coarse: see Court kinematics for its noise floor. |
| `turn_rate_dps` | deg/s | 8, with `abs_mean` | 10 deg/s | How fast the direction of travel changes; only while moving faster than 1.5 m/s. |
| `dist_near_rim_m` | m | 7 | 0.034 m | Distance from the near rim. |
| `dist_far_rim_m` | m | 7 | 0.03 m | Distance from the far rim. |
| `dist_closest_rim_m` | m | 7 | 0.029 m | Distance from whichever rim is closer. |
| `dist_sideline_m` | m | 7 | 0.039 m | Distance from the nearer sideline. |
| `dist_baseline_m` | m | 7 | 0.034 m | Distance from the nearer end line. |
| `in_paint` | share | `mean` only | 0.012 share | 1 while inside either lane (between the lane lines, end line to free-throw line). |
| `beyond_arc` | share | `mean` only | 0.0097 share | 1 while farther than the three-point distance from the closer rim. |
| `in_corner` | share | `mean` only | 0.0082 share | 1 while within 4.5 m of an end line and within 2 m of a sideline. |
| `moving_fast` | share | `mean` only | 0.0063 share | 1 while faster than 5 m/s (sprint). |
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
| `closing_speed_nearest_mps` | m/s | 8, with `abs_mean` | 0.081 m/s | Rate at which the distance to the player who is closest at that moment shrinks (positive = closing). Every value follows that one player and never switches; beside a missing position it reads a straight line. |

## Team-aware relations (needs court registration and team labels; teams come from jersey colour, unvalidated)

9 signals, 64 parameters. In this run a parameter of this group has a value on 52% of tracks on average.

| Signal | Unit | Summaries | Simulated error of the mean | Definition |
|---|---|---|---|---|
| `nearest_opponent_m` | m | 7 | 0.04 m | Distance to the closest tracked player of the other team. |
| `nearest_teammate_m` | m | 7 | 0.036 m | Distance to the closest tracked player of the same team. |
| `opponents_within_2m` | count | 7 | 0.026 count | Players of the other team within 2 m. |
| `opponents_within_4m` | count | 7 | 0.028 count | Players of the other team within 4 m. |
| `teammates_within_4m` | count | 7 | 0.03 count | Players of the same team within 4 m. |
| `closing_speed_nearest_opponent_mps` | m/s | 8, with `abs_mean` | 0.089 m/s | Rate at which the distance to the opponent who is closest at that moment shrinks (positive = closing). Every value follows that one opponent and never switches; beside a missing position it reads a straight line. |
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

10 signals, 80 parameters. In this run a parameter of this group has a value on 98% of tracks on average.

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

Check on the same clip: the replay predicts that a standing person reads 1.028 m/s at the 95th percentile; the observed value is 0.74 m/s (ratio 1.39, each stretch predicted from the others). Test on a second clip (decision 04, test 2; every setting fixed before it was read): the jitter of G30 replayed on the 5 standing stretches (637 frames) of G31 predicts 0.592 m/s against 0.589 m/s observed: ratio 1.004 (95% interval [0.882, 1.116], whole stretches redrawn), inside the 0.67 to 1.5 the test asks for. With 5 stretches that interval is too narrow to lean on; with any one stretch left out the ratio stays between 0.968 and 1.051. No truth is involved: this says the replay reproduces the standing noise of a second clip, not that any speed is right.

What the cards do not show: bias. A wrong court registration, a swapped identity or a wrong team label moves the clean and the replayed value together. Standing people are the easy frames, and jitter slower than 1.5 s is not replayed, so the real error of a running player is larger. A card never raises a tier.

## Not in the catalogue yet

- Offense and defense roles per possession: need the possession's team from play-by-play joined to the team labels.
- Labelled-action-window parameters (decision 04): need owner-confirmed windows on a training game. The other two contexts of that decision exist, defined by msu_alpha.vision.context in sections of their own: team-possession and player-pair parameters.
- Ball-related parameters: need a reliable ball track.
- Identity-level parameters (per named player): need jersey-number identity (stream C).
- Three-dimensional pose and joint loads: no 3D parameter enters before the 3D trial of decision 04.
- Event parameters (closeouts, screens, cuts): need owner-confirmed events on training games.
- `head_offset_ratio` was removed: it read the nose, a face point.

<!-- context families: begin (written by tools/vision/params_by_possession.py) -->

# Context families: team possession and player pair

Written by `tools/vision/params_by_possession.py --md` from `src/msu_alpha/vision/context.py`; do not edit by hand. Everything above the first marker line is generated by `tools/vision/params_run.py --md`, which rewrites the whole file: run `params_by_possession.py --md` after it to put these sections back (it replaces the text between the two marker lines, or adds it at the end when the markers are gone). The definitions are also the `parameters` list of `results/vision/params_context_G30.json`.

Decision 04: the catalogue grows by context, and the unit behind "resolved" is a possession or a labelled window, not a track id. These are the first two context families, **76 parameters**: 32 `possession`, 12 `possession_team`, 12 `possession_role`, 20 `pair`. The bullet under "Not in the catalogue yet" above that lists player-pair and team-possession parameters is generated from `params.py` and is out of date for these two; labelled-action-window parameters are still missing.

| Count | Parameters | Meaning |
|---|---|---|
| defined | 76 | Name, unit, definition, needs and tier in `context.catalogue()`. |
| measured | 0 | No error card exists for a context parameter: the jitter replay of `param_error.py` has not been run through them. |
| resolved | 0 | Needs an error card and the spread between many possessions. |

**Tier of every parameter: `computable`.** Nothing is checked against truth. Positions and speeds are the per-track catalogue's (same ground point, same smoother, runs cut at holes and new registrations), so every limit stated above for them holds here too.

Words used below: *people* = tracked people with a court position inside the lines in that frame (referees and anyone else standing on the floor included; people beside the court are left out); a *valid frame* has at least 6 people; a summary needs 15 frames with a value. The broadcast camera shows part of the floor, so people outside the picture are missing from every value.

Run behind the coverage and ranges below: training clip G30, 120 s (recording seconds 580 to 700), 200 track ids, poses from the keypoint cache. 7 possessions of the play-by-play touch the clip; 6 have 5.0 s or more inside it and are used (4 whole, 2 cut by a clip edge). **With 6 possessions of one clip of one game nothing statistical can be said.** The ranges show that the parameters produce values of a believable size, no more; no difference between teams on offense or between possession results is reported, and none should be read into them.

**Caution.** All 6 possessions with a reading have the tracked people at the far end of the floor, although both teams have possessions among them and the two teams attack opposite ends. So this court registration either does not tell the two ends apart or finds only one of them. What the numbers of this run show (no video was looked at): in 2526 of the 2584 frames of the used windows with a tracked person inside the lines the centre of the people is beyond the division line, and the registered share of a possession runs from 39% to 98% (per_possession). Possessions with little registration next to well registered ones fit a registration that finds one end only, with the play at the other end left unregistered; that reading is not confirmed. Until it is settled, 'near' and 'far' in these values (the two lane shares, the position along the court, the attacked end, the crossing times) name an end of the registration's floor map, not a known end of the real floor, and a possession played at the other end may be missing or mapped onto this one.

**Caution.** 3 of the 6 used possessions take more than half of their valid frames from frames that also lie in another used possession's window (the windows are padded and overlap; per_possession gives the share for each). Their values are then largely a second reading of a neighbour's frames, not of their own play, so fewer than 6 separate stretches of play stand behind every 'n = 6' of this file. Counted once, 61.0 s of the 120.0 s in any used window are valid frames; summed over the windows it is 67.9 s of 137.5 s.

## Possession, no team labels (needs court registration)

32 parameters. Coverage in this run: 49% of the possession-seconds have a value (frames with at least 6 tracked people inside the lines, over all frames of the used possessions).

| Parameter | Unit | Possessions with a value | Smallest | Median | Largest | Definition |
|---|---|---|---|---|---|---|
| `valid_s` | s | 6 | 1.933 | 8.667 | 24.267 | Seconds of the window with at least 6 people inside the lines (the frames every other value of this family is read on). |
| `first_valid_frame_s` | s | 6 | 0 | 2.5 | 11.067 | Seconds from the start of the window to its first valid frame. |
| `people_in_bounds__mean` | count | 6 | 6.328 | 7.252 | 7.577 | People inside the lines per valid frame, mean. |
| `spread_m__mean` | m | 6 | 2.93 | 3.893 | 4.337 | Mean distance of the people from their centre, mean over valid frames. |
| `spread_m__min` | m | 6 | 2.189 | 2.617 | 3.309 | Smallest value of that spread over the valid frames. |
| `spread_m__max` | m | 6 | 3.741 | 5.32 | 5.868 | Largest value of that spread over the valid frames. |
| `spread_change_m` | m | 2 | -0.889 | -0.559 | -0.229 | Spread over the last third of the window minus the first third (positive = spreading out). |
| `spread_slope_mps` | m/s | 6 | -0.255 | 0.026 | 0.218 | Least-squares slope of the spread against time over the valid frames. |
| `spread_across_m__mean` | m | 6 | 2.418 | 3.315 | 3.967 | Standard deviation of the people's positions across the court (x), mean over valid frames. |
| `spread_along_m__mean` | m | 6 | 2.229 | 2.535 | 2.744 | Standard deviation of the people's positions along the court (y), mean over valid frames. |
| `hull_area_m2__mean` | m^2 | 6 | 27.112 | 43.302 | 50.52 | Area of the convex hull of the people, mean over valid frames. |
| `hull_area_change_m2` | m^2 | 2 | -19.026 | -10.83 | -2.634 | Hull area over the last third of the window minus the first third. |
| `nearest_neighbour_m__mean` | m | 6 | 2.277 | 2.52 | 2.937 | Distance from each person to the closest other person, mean over people and valid frames. |
| `top5_speed_mps__mean` | m/s | 6 | 1.425 | 1.758 | 2.503 | Mean speed of the five fastest people of a frame, mean over the valid frames with five speeds. |
| `top5_speed_mps__peak` | m/s | 6 | 2.699 | 3.801 | 4.214 | Largest value over those frames of the mean speed of the five fastest. |
| `fastest_speed_mps__p95` | m/s | 6 | 3.776 | 4.951 | 5.227 | Speed of the fastest person of a frame, 95th percentile over the valid frames with five speeds. |
| `distance_per_person_second_m` | m/s | 6 | 1.183 | 1.559 | 2.025 | Distance covered per person and second: the mean speed over all people and valid frames with five speeds. |
| `distance_all_per_second_m` | m/s | 6 | 7.687 | 9.247 | 13.581 | Distance covered by all people together per second: the sum of their speeds, mean over the valid frames with five speeds. Grows with the number of people tracked. |
| `standing_share` | share | 6 | 0.038 | 0.208 | 0.332 | Share of person-frames slower than 0.5 m/s, over the valid frames with five speeds. |
| `moving_fast_share` | share | 6 | 0 | 0.007 | 0.025 | Share of person-frames faster than 5 m/s, over the valid frames with five speeds. |
| `near_paint_occupied_share` | share | 6 | 0 | 0 | 0 | Share of valid frames with at least one person in the lane at the near end. |
| `far_paint_occupied_share` | share | 6 | 0.521 | 0.826 | 1 | Share of valid frames with at least one person in the lane at the far end. |
| `paint_people__mean` | count | 6 | 0.577 | 1.212 | 2.638 | People in either lane per valid frame, mean. |
| `centre_along_m__mean` | m | 6 | 20.408 | 21.264 | 22.784 | Position along the court (y) of the centre of the people, mean over valid frames. |
| `centre_travel_along_m` | m | 2 | 0.794 | 2.357 | 3.92 | That centre over the last third of the window minus the first third (positive = towards the far end). |
| `plays_at_far_end` | 0/1 | 6 | 1 | 1 | 1 | 1 when the centre of the people over the last third of the valid frames lies beyond the division line, else 0: the attacked end as guessed from positions. |
| `share_past_half__mean` | share | 6 | 0.965 | 0.998 | 1 | Share of the people in the half of the attacked end (the end of the floor nearer the centre of the tracked people over the last third of the valid frames; a guess from positions, not the play-by-play direction), mean over valid frames. |
| `deepest_to_end_m__mean` | m | 6 | 1.147 | 2.224 | 3.061 | Distance from the end line of the attacked end (the end of the floor nearer the centre of the tracked people over the last third of the valid frames; a guess from positions, not the play-by-play direction) of the person nearest that line, mean over valid frames. |
| `deepest_to_end_m__min` | m | 6 | 0.012 | 0.593 | 1.655 | Smallest value of that distance over the valid frames. |
| `first_cross_half_s` | s | 0 |  |  |  | Seconds from the first valid frame until the first person is in the attacked half. No value when someone is there at the first valid frame, or nobody ever is. |
| `fifth_cross_half_s` | s | 1 | 0.267 | 0.267 | 0.267 | Seconds from the first valid frame until five people are in the attacked half. No value when five are there at the first valid frame, or never. |
| `centre_cross_half_s` | s | 0 |  |  |  | Seconds from the first valid frame until the centre of the people is in the attacked half. No value when it is there at the first valid frame, or never. |

## Possession, two colour groups (FLAGGED: needs unvalidated team labels)

12 parameters. Flag: needs jersey-colour groups: unsupervised, unvalidated, and failing on clips like G31 (results/vision/team_assign_study.json). Coverage in this run: 27% of the possession-seconds have a value (frames with at least 3 people of each colour group inside the lines, over all frames of the used possessions).

| Parameter | Unit | Possessions with a value | Smallest | Median | Largest | Definition |
|---|---|---|---|---|---|---|
| `team_valid_s` | s | 6 | 0.667 | 4.75 | 13.167 | Seconds of the window with at least 3 people of each colour group inside the lines. |
| `team_centre_gap_m__mean` | m | 6 | 1.818 | 2.116 | 3.109 | Distance between the centres of the two colour groups, mean over valid frames. |
| `team_centre_gap_along_m__mean` | m | 6 | 0.559 | 1.064 | 2.351 | Distance along the court (y) between the two group centres, mean over valid frames. |
| `team_spread_larger_m__mean` | m | 6 | 3.747 | 4.083 | 5.083 | Spread (mean distance from the own centre) of whichever group is more spread in a frame, mean over valid frames. |
| `team_spread_smaller_m__mean` | m | 6 | 2.375 | 2.795 | 3.227 | Spread of whichever group is less spread in a frame, mean over valid frames. |
| `team_spread_ratio__mean` | ratio | 6 | 1.36 | 1.541 | 1.705 | Larger over smaller group spread, mean over valid frames. |
| `cross_team_nearest_m__mean` | m | 6 | 2.539 | 3.027 | 3.373 | Distance from each person of one group to the closest person of the other, mean over both groups and valid frames. |
| `cross_team_within_2m__mean` | count | 6 | 0.1 | 1.536 | 2.984 | People with someone of the other group within 2 m, per valid frame, mean. |
| `team_people_larger__mean` | count | 6 | 3.3 | 4.193 | 4.273 | People in the larger colour group of a frame, mean over valid frames. |
| `team_people_smaller__mean` | count | 6 | 3 | 3.101 | 3.511 | People in the smaller colour group of a frame, mean over valid frames. |
| `team_more_than_five_share` | share | 6 | 0 | 0 | 0.091 | Share of valid frames with more than five people in one colour group: a warning sign of the labels, not a basketball value. |
| `other_group_people__mean` | count | 6 | 0 | 0.358 | 1.29 | People inside the lines in neither colour group (referees and unassigned tracks), per valid frame, mean. |

## Possession, offense against defense (FLAGGED: needs unvalidated team labels and which group has the ball)

12 parameters. Flag: needs jersey-colour groups: unsupervised, unvalidated, and failing on clips like G31 (results/vision/team_assign_study.json); also needs which colour group is the team on offense, which nobody has confirmed on video. Not computed in this run: which colour group is which team has not been seen on video by anyone (the private kit note is a convention, home in white), so offense and defense cannot be told apart.

| Parameter | Unit | Definition |
|---|---|---|
| `offense_spread_m__mean` | m | Spread of the group on offense, mean over valid frames. |
| `defense_spread_m__mean` | m | Spread of the group on defense, mean over valid frames. |
| `offense_hull_area_m2__mean` | m^2 | Convex hull area of the group on offense, mean over valid frames. |
| `defense_hull_area_m2__mean` | m^2 | Convex hull area of the group on defense, mean over valid frames. |
| `defender_gap_m__mean` | m | Distance from each offense person to the closest defender, mean over offense people and valid frames. |
| `most_open_gap_m__mean` | m | Distance to the closest defender of the offense person who is farthest from one, mean over valid frames. |
| `defenders_in_attacked_paint__mean` | count | Defenders in the lane at the attacked end per valid frame, mean. |
| `offense_in_attacked_paint__mean` | count | Offense people in the lane at the attacked end per valid frame, mean. |
| `offense_deepest_to_end_m__mean` | m | Distance from the attacked end line of the offense person nearest it, mean over valid frames. |
| `offense_centre_to_rim_m__mean` | m | Distance from the centre of the offense to the rim at the attacked end, mean over valid frames. |
| `defense_centre_to_rim_m__mean` | m | Distance from the centre of the defense to the rim at the attacked end, mean over valid frames. |
| `offense_first_cross_half_s` | s | Seconds from the first valid frame until the first offense person is in the attacked half. No value when one is there at the first valid frame, or never. |

## Pair of tracks over a window (needs court registration)

20 parameters. Coverage in this run: 69% of the possession-seconds have a value (frames on which at least one pair with 1 s or more of common time has both positions, over all frames of the used possessions).

| Parameter | Unit | Possessions with a value | Smallest | Median | Largest | Definition |
|---|---|---|---|---|---|---|
| `pair_common_s` | s | 6 | 1.933 | 2.333 | 3.567 | Seconds of the window in which both tracks have a court position. |
| `pair_dist_m__mean` | m | 6 | 4.214 | 5.593 | 6.322 | Distance between the two, mean over the common frames. |
| `pair_dist_m__std` | m | 6 | 0.705 | 0.913 | 1.187 | Standard deviation of that distance. |
| `pair_dist_m__min` | m | 6 | 2.809 | 3.641 | 4.724 | Smallest distance. |
| `pair_dist_m__p10` | m | 6 | 2.933 | 4.043 | 4.961 | 10th percentile of the distance. |
| `pair_dist_m__median` | m | 6 | 4.338 | 5.609 | 6.654 | Median distance. |
| `pair_dist_m__max` | m | 6 | 5.213 | 7.564 | 8.054 | Largest distance. |
| `pair_dist_change_m` | m | 6 | -0.584 | -0.112 | 0.294 | Median distance over the last 15 common frames minus the first 15 (negative = ended closer). |
| `pair_closing_speed_mps__mean` | m/s | 6 | -0.187 | -0.018 | 0.15 | Rate at which the distance shrinks (positive = closing), mean; smoothed and differenced as params' closing speed, inside runs of consecutive common frames. |
| `pair_closing_speed_mps__max` | m/s | 6 | 1.185 | 1.459 | 2.432 | Largest closing speed. |
| `pair_opening_speed_mps__max` | m/s | 6 | 1.273 | 1.891 | 2.467 | Largest rate at which the distance grows. |
| `pair_time_within_2m_s` | s | 6 | 0 | 0 | 0 | Seconds of common time with the two within 2 m. |
| `pair_share_within_2m` | share | 6 | 0 | 0 | 0 | Share of the common frames with the two within 2 m. |
| `pair_longest_within_2m_s` | s | 6 | 0 | 0 | 0 | Longest unbroken stretch of consecutive frames within 2 m. |
| `pair_entries_within_2m` | count | 6 | 0 | 0 | 0 | Times the distance drops from 2 m or more to under 2 m between two consecutive frames. |
| `pair_bearing_change_deg` | deg | 6 | -17.551 | -1.528 | 4.11 | Net change of the direction from the first track to the second (counter-clockwise positive), summed over consecutive common frames at 0.5 m or more apart. |
| `pair_bearing_travel_deg` | deg | 6 | 20.156 | 25.163 | 34.01 | Total turning of that direction whatever its sign, read every 15 frames inside runs of such frames. |
| `pair_bearing_rate_dps__abs_mean` | deg/s | 6 | 12.746 | 15.164 | 16.896 | That travel over the time it was read on. |
| `pair_relative_speed_mps__mean` | m/s | 6 | 1.625 | 1.862 | 2.793 | Size of the difference of the two velocities, mean over the common frames with both velocities. |
| `pair_heading_alignment__mean` | -1..1 | 6 | -0.236 | 0.328 | 0.643 | Cosine of the angle between the two directions of travel while both move faster than 1.5 m/s, mean (1 = same way, -1 = opposite). |

For the pair family the value of a possession is the median over its pairs, so the three columns are the smallest, middle and largest of those medians. A pair is two track ids, and an id is a tracklet, not a player.

## Context families: not done

- No error card for any context parameter: the standing-jitter replay of param_error.py has not been run through them, so measured = 0 and resolved = 0.
- Resolved needs the spread between many possessions (decision 04, line 5); a clip gives about six. More tracked training clips are needed before that line can be read.
- Offense-against-defense parameters are defined and tested on drawn positions but not computed here: nobody has confirmed on video which colour group is which team.
- The attacked end is a guess from where the tracked people are at the end of the window, not the play-by-play direction; the crossing times are read from the first valid frame, not from the change of possession.
- A pair is two track ids. With about 200 ids in two minutes an id is a tracklet, so pair values are not values of two named players.
- Referees and anyone else inside the lines count as people in the label-free family; people outside the picture are missing.
- The possession windows are the file's (padded, from the game clock read off the broadcast); their start and end were not checked against the video here.
- Labelled-action-window parameters (the third context of decision 04) are not built: no owner-confirmed windows exist on a training game.
- One clip of one game: nothing here is confirmed on a second clip.
- Whether the court registration tells the two ends of the floor apart (see cautions): not looked into; it is an input of this tool, made elsewhere.

<!-- context families: end -->
