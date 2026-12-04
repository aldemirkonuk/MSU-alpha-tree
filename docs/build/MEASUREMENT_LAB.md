# Measurement lab and movement fingerprint: build plan

Version 0.2, 4 Dec 2026, revised after a review (section 10 of `docs/build/ARCHITECTURE.md`, the companion page with
the L6 and L7 choices). Sources: the research notes `[POSE]` (pose and body) and `[FP]` (fingerprint and actions) of
3 Dec 2026, in the private work folder; `[CC]`, `[BALL]`, `[SYS]` for camera, ball and system. **est.** = a note's own.

**Nothing below is measured on our footage yet.** Every error figure is a budget computed from pixel sizes and an
assumed keypoint error. The first bake-off replaces the assumption with a measurement.

## 1. The five gates (from MISSION.md)

A measure enters through: (1) a definition in metres, seconds or degrees; (2) a resolution budget; (3) repeatability
for the same player across games; (4) the privacy check; (5) a test written down before the data is looked at.
Privacy, for every row below: body geometry, kit, shoes and motion only. The five face points of the pose model are
dropped at inference. Kit and shoe pixels are read only inside pose polygons (torso, shorts, shoe boxes), so no
head and no skin enters a feature or a stored crop.

## 2. What one pixel is worth [POSE]

| View | Player height in pixels | Pixels per cm | cm per pixel | Shoe (31 cm) in pixels |
|---|---|---|---|---|
| 720p wide, far side | 70 | 0.35 | 2.9 | 11 |
| 720p wide, typical | 120 | 0.60 | 1.7 | 19 |
| 720p wide, near side | 200 | 1.00 | 1.0 | 31 |
| 1080p wide, typical | 180 | 0.90 | 1.1 | 28 |
| 720p close-up, full body | 550 | 2.75 | 0.36 | 85 |
| 1080p close-up, full body | 850 | 4.25 | 0.24 | 132 |

Close-ups usually have no court registration. Centimetres there need a ruler at the same depth: the ball (about
24 cm), a court line (5.08 cm wide), the lane (3.66 m), the rim (3.048 m), or the player's own height from wide
shots. A ruler adds 1 to 4 % of scale error.

## 3. The arithmetic, shown once [POSE]

| Quantity | Arithmetic |
|---|---|
| Readings needed | N = (error of one reading / target)². Frames within about 0.5 s count as one reading, so one stance, one jump or one shot is one reading: its frames are not averaged as if they were independent |
| Edge measures (silhouette, shoe outline) | An edge is found to 1.5 px (1.0 px on close-ups); an assumption until the mask and outline checks of section 6 have run. Two edges give √2 × 1.5 px. At 0.60 px per cm that is 3.5 cm |
| Keypoint measures | Assumed error per joint √((2 % of player height)² + (1.5 px)²); 3.5 % for hips and shoulders, which sit under the kit. Typical 720p player: 2.8 px = 4.7 cm per joint, 4.5 px = 7.4 cm per hip. Pose models resize every crop, so this error is a share of body size: **a close-up does not improve a keypoint measure, only an edge measure** |
| Jump height from flight time | h = g·T²/8. At 30 frames per second an event is known to about 19 ms (√(9.6² + 16.7²): sampling plus half a frame of detection). Two events: 27 ms on T. For h = 0.5 m, T = 0.64 s and the error is g·T/4 × 0.027 = 4.3 cm. With sub-frame fitting (a quarter frame) 2.8 cm. At 59.94: half |
| Release height | Timing: the ball rises at about 5.5 m/s, so 9.6 ms of sampling error is 5.3 cm; with half a frame of detection error 10.6 cm. Over 30 shots this part averages to 10.6 / √30 = 1.9 cm. Depth: an error in where the shooter stands gives (13 − 2.8) / 25 of itself in height for a camera 13 m up and 25 m away: 6 cm at 0.15 m, 12 cm at the L1 gate's 0.30 m median. Where it repeats (a fade, an arena) this part is a bias and does not average |
| Height across games | L1's vertical scale is off by 1 to 2 % per game, 2 to 4 cm at 2.0 m. A per-game mean of 8 readings therefore spreads by √((2 to 4)² + (3.8 / √8)²) = 2.4 to 4.2 cm from the camera alone, which already breaks a 3 cm rule. So each game's scale error is first measured on rulers in the same frames (rim at 3.048 m and the backboard's 1.07 m height for the vertical; the lane's 3.66 m width for the floor), heights are corrected by it, and the variance the rulers leave is subtracted from the spread across games |

## 4. Candidate measures

Pixels per cm: W7 = 720p wide (0.60), W10 = 1080p wide (0.90), C10 = 1080p close-up (4.25). Every W10 and C10 figure
and verdict is a budget and **not measurable**: both 1080p recordings are gold, so the development pool has none
until a new one is recorded. "Stature" means listed height (section 7).

| Measure | Definition | Read from | Error of one reading | Readings needed | Errors that do not average out | Verdict |
|---|---|---|---|---|---|---|
| Standing height | Floor contact to the top of the body silhouette, upright frames | Free-throw stance, dead balls; wide shot with L1 depth | 3.8 cm (W7), 2.8 (W10), 1.5 (C10) | 3 for 2.5 cm; the note plans about 25 over 3 or more games | Shoes +2.5 to 3.5 cm; the silhouette top includes whatever sits above the skull, which we may not model (unknown 0 to 5 cm per player); slouch; L1 scale 1 to 2 % per game (2 to 4 cm, removed only by the ruler correction of section 3); listed height is a biased truth | **Now, relative only:** ±2 to 3 cm for one player across games, after the per-game scale correction. **Absolute: within about ±5 cm** until the bias against draft-combine heights is known |
| Shoulder-line height | Floor contact to the mid-shoulder line (the field of `docs/research/identity_unique_lock.md`; no head involved) | Same frames | About 7.8 cm (W7): shoulder 7.4 cm plus floor edge 2.5 cm (arithmetic on this page) | 10 for 2.5 cm | Joint centre hidden under the kit; slouch; L1 scale | **Now**; the stored body-geometry field |
| Wingspan | Sum of arm segment lengths, shoulder breadth and a modelled hand | Arms near the image plane | 14.8 cm (W7), 14.1 (W10), 13.5 (C10) | 35 for 2.5 cm, but see right | Foreshortening always shortens; joint centres are not fingertips; hand length is modelled (±1 cm each); the body model pulls toward the average | **Not feasible** as an absolute. Coarse class of wingspan to height (±5 cm) after calibration |
| Standing reach | Fingertip height, arms up, feet flat | Almost never shown in a game | none | none | none | **Not feasible** (no frames). Derived from height and an arm model at ±6 to 8 cm |
| Stride length | Distance between successive planted-foot positions on the floor, heel and toe points | Wide shot, 4 to 8 stance frames | 6.7 cm along the court (W7), 6.1 (W10); 12 cm across the court (1.8 times worse). One stance is one reading | 2 along and 6 across for 5 cm | The ankle point is 8 to 10 cm above the floor, so heel and toe are used | **Now**; the two axes are reported apart |
| Stride frequency | Stance start to stance start | Wide shot | ±17 ms per event at 30 frames per second | 3 or more for 10 ms | Blur shifts contact detection | **Now** |
| Push-off and contact time | How long the pushing foot is on the floor (slide, cut, landing) | Wide shot | 150 to 250 ms is 5 to 7 frames, ±1 at each end | none at 30 | Same | **59.94 only**, coarse [FP] |
| Jump height | (a) flight time; (b) pelvis peak minus standing pelvis at the same spot | Shots, rebounds, contests | (a) 4.3 cm, or 2.8 with sub-frame fit; half at 59.94. (b) about 7 cm: the hip error of one reading, since the airborne frames of one jump are not independent (the note's 4 cm averaged them) | (a) 3 for 2.5 cm; (b) 8 | Flight time reads high when the landing posture differs from take-off (size **not established**; a gym session with a 240 Hz phone settles it); effort varies | **Now** by (a): ±3 to 4 cm per jump, ±1 to 2 cm per player. (b) is a cross-check only |
| Landing time | Frame of first foot contact after a jump | Same | ±17 ms | 3 or more | Same as contact time | Event **now**; time to come to rest is not defined in the notes: **not established** |
| Release height | Ball centre when it leaves the hand, from a parabola fitted backward to the ball track | Jump shots, free throws | 5.3 to 10.6 cm from timing; plus 6 cm per 0.15 m of depth error (12 cm at 0.30 m) | 4 to 5 for 5 cm, timing part only | Fade or lean in the air repeats for a player and L1 depth error repeats in an arena, so the depth term is a bias of 6 to 12 cm that no number of shots removes; a 3-D ball arc to the rim would remove it | **Now, within one player:** ±2 cm after about 30 shots, comparing like with like (same arena and shot type; free throws are the clean case). **Absolute: ±6 to 12 cm** until the 3-D arc fit to the rim is validated on SportVU tracks projected through our cameras [BALL]. Kept out of between-player heat maps until then |
| Release angle of the ball | Angle of the fitted 3-D arc at release | Flight to the rim (L5) | **Not established**; players repeat it to 1.2 to 1.3° in a 60 Hz side-camera study [FP] | none yet | Depth along the camera ray | **59.94 only**; tested first on SportVU tracks through our cameras [BALL] |
| Joint angles (knee at the dip, trunk lean) | Angle between two segments | Side-on views; 3-D on event windows | About 13° per frame (W7), 12° even on close-ups; lab single-camera 3-D 6 to 7° | 7 to 19 frames, not independent | Out-of-plane error; the 3-D model shrinks extremes; loose shorts hide hip and knee; blur | Coarse **now**: ±8° per shot, ±3° per player over 20 shots. Fine angles: close-up at 59.94, **not established** |
| Foot length (shoe size) | Length of the shoe outline, foot flat, side-on | Section 5 | Keypoints 6.7 cm (W7): useless. Outline 3.5 cm (W7), 2.4 (W10), 0.3 (C10), all assuming a 1.0 to 1.5 px edge that no model has shown yet | 70 (W7), 33 (W10), 1 (C10) for 0.42 cm | Outline bias of ±1 px per end is ±3 cm on wide shots; blur stretches the shoe by about 1.2 cm; shoe is 1 to 2.5 cm longer than the foot, by model; scale error on close-ups | Wide: **not feasible** at any number. **1080p close-up only**, and only after the outline bake-off: section 5 |
| Hand position at the catch | Wrist point relative to the body, in body units | Wide shot | 4.7 cm (W7) | 1 for 10 cm | The ball hides the hand | **Now** |
| Dip depth (added [FP]) | Standing pelvis height minus pelvis height at the dip, over stature | Shots | 3 to 5 % of stature | Several | View angle | **Now** |
| Base width (added [FP]) | Distance between the feet on the floor, over stature | Shots, stops, screens | 5 to 8 cm | Few | Across-court axis is worse | **Now** |
| Dip-to-release time (added [FP]) | Seconds between two key moments | Shots | 35 to 50 ms | Few | Key-moment detection bias | **Now** |

Privacy gate on height: the silhouette top includes hair. It serves only the private check against listed height,
is never stored per player and never enters a feature or a normaliser. The body-geometry field is shoulder-line
height, as the identity design note has it; the pack's `height_build` cue still reads "head top" and changes first.

Kill rules [POSE]: if measured joint error on wide shots (label noise removed) is above 4 % of player height, joint
angles and wingspan move to close-ups only. If a player's height spreads by more than 3 cm across games **after the
ruler correction of section 3**, height fails gate 3. A game without rulers in frame is left out of that gate.

## 5. The owner's example: can shoe size be measured, and does it matter?

**Measured on wide shots: no, at any number of readings.** One US size is 0.85 cm, so neighbours separate only below
about 0.42 cm. The outline is found to 3.5 cm per reading at 720p, which 70 readings would average down. But it is
also biased by about a pixel at each end, ±3 cm in total, the same way every time, and averaging keeps a bias.

**Measured on 1080p close-ups: roughly, if the outline holds.** With a planted foot, a side-on view and a court line
or the ball in frame for scale, the budget is 0.3 cm per reading. It assumes an outline good to one pixel at each
end; no model is shown to deliver that, so the shoe-outline bake-off of section 6 runs before the figure is claimed.
What remains is scale error (0.3 to 1.2 cm) and the gap between shoe and foot (1 to 2.5 cm, by shoe model). Budgeted
result: **shoe length to about ±1 size; foot length to about ±1.5 to 2 sizes** [POSE].

**Does it matter beyond height: video cannot say.** Foot length follows height. Regressions between the two leave
about 5 cm of height unexplained, which the note converts to about one shoe size of foot length at a given height
(est.; **not established** for elite players). So the thing to detect varies by about ±1 size between players of
equal height, and the best video reading is ±1 to 2 sizes. The error is as large as the signal.

What would be needed to answer it:
1. Shoe sizes from outside the video (a team's equipment list). This depends on staff access, which is excluded for
   now. With true sizes the test is simple: outcome against shoe size with height in the model, written down first.
2. Even then, many players. Sizes differ by about one size at equal height, so one roster shows only a large effect.
3. What video can do instead is measure what a shoe could plausibly change, such as stride length, jump height and
   (at 59.94) contact time, and test those.

## 6. What would raise precision

| Lever | Effect | Status |
|---|---|---|
| Native 59.94 frames per second | Halves every timing error (jump, release, contact) | Our files are 30; whether the source offers the native rate is **not established** [POSE] |
| 1080p | Edge measures improve by a third on wide shots; keypoint measures barely | Two recordings today; the owner is to record two or three more |
| Close-ups with a ruler in frame | Opens shoe length and fine angles | Needs a rule for which close-ups qualify |
| Masks and the shoe outline (added by the review) | Height and shoe length rest on an edge good to 1.0 to 1.5 px. Person masks (L2b, RF-DETR-Seg) are checked against hand-traced edges on 50 upright frames. Shoe-outline bake-off on 50 close-ups of the development pool (720p now, 1080p when it exists). Candidates: the L2b mask, EdgeTAM prompted with the shoe box, a sub-pixel edge fit along the heel-to-toe axis. Truth: heel and toe end points clicked blind and twice. Metric: edge error in pixels, label noise removed. Pass mark: 1.0 px; a worse edge scales every figure of section 5 | Not run; about 20 minutes of the owner's time (est.) |
| Outside truth | Draft-combine measurements (height without shoes, wingspan, reach) for former players seen in our games; the rim, ball and line widths | Terms of collection to be checked first [POSE] |
| One gym session | Two measured people filmed from about 10 m up at 720p and 30, with a 240 Hz phone beside: absolute validity of every row above | About 2 hours of the owner's time; his choice |

## 7. The movement fingerprint

One instance of one action by one player is cut by the movement grammar. Features are read **at key moments**, not by
time-warping, because warping removes timing, which is itself a feature [FP].

Units, **fixed here**: floor distances in metres through L1, divided by stature; heights in metres through L1's
vertical scale (ruler-corrected, section 3), divided by stature; times in seconds between key moments. Stature is
the player's **listed height**, which is public. Where a frame has no L1 scale, the second unit is used: torso
length from the neck point to the mid-hip point of the pose. The silhouette top, the head-top point and the note's
"upright image stature" [FP] are never a unit and never part of a feature: they carry hair. Listed height is rounded
and often generous by 1 to 2 inches [SYS], which shifts all of a player's ratios alike, by 1 to 2.5 %.

### 7.1 Features per action (the catalogue has 19, 12, 9, 9 and 9 [FP])

| Action and key moments | Works from the main camera at 720p and 30 | Needs 1080p, 59.94 or 30 or more instances | Needs a close-up or second view |
|---|---|---|---|
| Jump shot: gather, dip, set, release, apex, landing | Base width; foot stagger; feet-to-rim angle; dip depth; ball low point; set height; release height; jump height; gather-to-release and dip-to-release time; side drift; forward or back drift | Release relative to apex; trunk lean; knee bend at the dip; ball release angle and speed | Elbow angle and flare; shoulder squareness; wrist and hand |
| Free throw: ball received, dip, set, release | Base width, stagger, alignment; dip depth; set height; release height; dip-to-release time; routine length; consistency of release (20 or more) | Heel rise; trunk lean | Elbow (possible on the close-ups broadcasts use, as image ratios) |
| Defensive slide: push-offs and touchdowns | Stance width; hip height; step length; feet-crossing rate; lateral speed | Step frequency; hand width and height; torso lean | Ground contact time |
| Closeout: start, peak speed, last step, stop, shooter's release | Distance and peak speed; arrival against the catch; gap at release; braking distance; stance at the stop; approach angle; contest jump | Contest hand; chop steps | Hip direction |
| Screen: arrival, contact, release | Base width; time set before contact; screen angle; hip height at contact; contact distance; release timing and direction; separation created | Arm position; lean into contact | none |

The robust class from our camera is foot geometry on the floor, heights over stature, and timings. Joint angles are
coarse. Joint speeds need 120 Hz or more and are out [FP].

### 7.2 Reference groups

Teammates; players of the same position and role; every player we hold on our recordings (opponents included); the
player's own earlier games. A reference needs at least 20 players with enough instances each; with 30 players its
spread is itself known only to about 13 % [FP]. Groups are formed by position and role, never by body type. Replays
are never part of a reference: they over-represent makes.

### 7.3 The three outputs

1. **Heat map.** Players by features for one action. A cell is the player's shrunken mean minus the reference
   centre, divided by the between-player spread, with the number of instances behind it.
2. **Explanation.** For one player, the three gated features furthest from the reference, each as "x body units,
   plus or minus its error, from the reference, n instances", beside a stick figure over the reference average. The
   text is generated from the table only. No model judges technique from video: such models are near chance [FP].
3. **Link to outcomes.** Whether a feature relates to make or miss, as a pre-registered test with games as the unit.

### 7.4 Honesty rules

1. A cell is **unknown**, not a colour, when it has too few instances, when the error of its score is above 0.5, or
   when its feature failed the gate. Instances needed: n ≥ 4 × (within-player spread)² / (between-player spread)².
   Knee bend at the dip needs 30 or more; release height 4 to 8 (est.) [FP].
2. **Repeatability gate.** Each player's games are split into odd and even. A feature is named in an explanation
   only if the agreement of player means between the halves, ICC(2,1), is 0.75 or more with the lower end of its
   95 % interval at 0.5 or more. Otherwise it is greyed, with its interval. It is unknown if the upper end is below
   0.6 or the ICC is "not tested" (fewer than 15 players, section 8). The design note said 0.6; it changes first.
3. **Games are the sampling unit**, for the gate and for outcomes. Camera side enters as a covariate, because a
   camera difference between games can look like a player difference.
4. The gate is read on the development pool and confirmed by one budgeted gold read (harness rules 1 and 6).
5. **Identity.** Shots and free throws take the shooter from play-by-play. Closeouts and screens need a locked
   label; an instance whose actor is on hold is credited to nobody.
6. Outputs describe mechanics. Stature only normalises. Nothing is ever read as a statement about the person's
   health, and no feature uses face, skin or hair. Release height stays out of between-player heat maps until its
   absolute error is validated (section 4).

The owner's tennis example is optimistic for game video: the closest published study on single-camera tennis footage
told good from poor posture 52 % of the time against 50 % by chance [FP]. Expect only large, repeated differences.

### 7.5 Decision 1 for the owner: the recording standard

The identity pack allows player-level numbers only from recordings at 1080p and 59.94 frames per second. Almost all
of ours are 720p at 30, and the fingerprint is a player-level output. Option A: fingerprint only from compliant
games; clean, but it waits for new recordings. Option B: allow 720p at 30 for shots and free throws, whose identity
comes from play-by-play, and only for features that pass the gate at that quality and show no bias against 1080p at
59.94 [FP]. Recommended: run the lab and the first experiment on what we have as private measurement, show nothing
on a player page, and decide between A and B when the experiment's result exists. Not decided here.

## 8. The first experiment: free-throw repeatability

| Item | Plan |
|---|---|
| Action | The free throw. Play-by-play names the shooter, the spot is fixed, no defender is in the way [FP] |
| Step 0, no video | Count from play-by-play how many free throws each player has in each development recording. Count on two games how many free throws the main wide camera shows. If most are close-ups without court lines, the pilot becomes the jump shot [FP] |
| Games | All 12 recordings of the development pool (those with no gold item of any version), split into odd and even by date. The pool was 19 when this was first written; on 4 Dec 2026, before any data was opened, the labelling plan 0.1.1 moved the 7 recordings that hold gold v0 items out of it. The 5 or 6 games of version 0.1 could not reach the sample below |
| Instances | Key moments: 100 free throws from 6 games, frames pre-marked by Claude, confirmed by the owner (about 35 minutes). Features: every free throw the main camera shows in the 12 recordings. Per player at least 20 usable, 10 in each half; at 2 to 5 a game with half usable (est.), a regular shooter gets there in 8 to 20 games |
| Features | The nine main-camera free-throw features of 7.1 |
| Players | The note asks for 25 or more. Only Michigan State's players recur, and opponents appear once or twice, so about 5 to 7 players are expected to reach 10 usable free throws per half even on all 19 recordings (the reviewer's estimate), and fewer on the 12 now in the pool; step 0 counts it. That is too few for an ICC: at a true 0.75 its 95 % interval is 0.08 to 0.96 with 6 players, 0.30 to 0.93 with 10, 0.42 to 0.91 with 15 and 0.51 to 0.88 with 25 (two halves, F method, own arithmetic) |
| Written down before the data is opened | (1) The pool is the 12 recordings of the development pool (19 before 4 Dec 2026; changed before any data was opened). (2) A feature passes only if its ICC is 0.75 or more **and** the lower end of the 95 % interval is 0.5 or more, the nine features tested together with Holm's correction. At 15 players that asks for an estimate of about 0.79, and 0.87 for the first, strictest Holm step. (3) With fewer than 15 qualifying players the ICC is marked "not tested", and only what needs no spread between players is reported per feature: the within-player standard deviation, the measurement error (SEM) and the smallest detectable change (MDC95 = 2.77 × SEM). (4) "Not working" is declared only if the upper end of the interval is below 0.6 (at 15 players: an estimate under about 0.15). (5) Everything between is "undecided", and is reported as that |
| Counts as working | All of: (1) rules place release and dip within 2 frames 90 % of the time, median within 1; (2) at least three features pass the rule above; (3) the sign of the foot stagger follows the shooting hand; (4) those features reach an error of 0.5 or less on the score with the instances a season gives. With the ICC "not tested", (2) cannot be met and the result is "undecided": the SEM and MDC95 table is the product, and more recordings are the next step |
| Counts as not working | Every feature has the upper end of its interval below 0.6. Then the main camera at 720p and 30 is declared unable to carry a fingerprint, and the same test is run on 1080p at 59.94 before any jump-shot work |
| Output | Private results; one public table without names: feature, ICC with interval or "not tested", measurement error, smallest detectable change, players, instances |

## 9. Order of work

| Step | Work | Owner time | Exit |
|---|---|---|---|
| 1 | 2-D pose bake-off on 200 crops, 50 of them labelled blind and twice; needs only boxes, so it starts now | about 3 hours | Measured joint error, label noise removed, replaces the assumed 2 %; section 4 is recomputed |
| 2 | Step 0 of the experiment | none | Counts per player; pilot action fixed |
| 3 | Height, stride and jump height on the development pool, same players in 3 or more games; per-game scale from the rulers first; mask edges checked on 50 upright frames | none | Spread of per-game means with the camera's share removed; M4 asks three measures through the gate |
| 4 | The free-throw experiment | 35 minutes | Section 8 |
| 5 | Outside truth; the shoe-outline bake-off on 720p close-ups; if the owner wishes, the gym session | 20 minutes to 2 hours | Bias of height against outside measurements; measured outline error |
| 6 | New 1080p recordings at 59.94: same players at both qualities; the outline bake-off again, then close-up shoe length; contact time | recording | Bias and spread per feature at each quality; the 1080p budgets of section 4 become measurable |
| 7 | First pre-registered test, on measures that passed the gate, written into `config/hypotheses.yaml` before its data is looked at | review | M4 |
| 8 | Jump-shot fingerprint | about 1 hour | M6 |
