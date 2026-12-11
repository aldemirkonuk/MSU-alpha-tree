# Gold-v1 label sets: the full records

Date: 2026-12-11. Version 0.1.2. Status: plan for the build that started on 3 Dec 2026, when the owner lifted the build freeze (baseline 7 of 8; docs/build/MISSION.md). A plan, not labels. Every number is an engineering proposal; each one says whether it is measured (and where), computed (and how) or assumed (and why). Review loop 1 of 4 Dec 2026 is applied (journal 0.1.1). The owner's answer of 11 Dec 2026 on the two 59.94 fps recordings and two notes of the second independent check are applied (journal 0.1.2).

This page is generated from `config/gold_v1/sets_*.yaml`, `config/gold_v1/core.yaml` and `results/gold_test/sampler.json` by `tools/specgen/gold/gen_doc.py` (prose from `tools/specgen/gold/sets_template.md`). Do not edit it by hand.

It is the reference behind `docs/data/gold_v1_plan.md`: for each of the 33 label sets the whole record. What one label is, every part of its n with the `power.py` call that gives it, the tests that read it and what each computes, the numbers the requirements name and what those numbers can show, the strata and the sampling rule, what is left out, the pre-label rule, the time per work item with its evidence, the agreement rule, what exists already, how the draw came out on the real pool, and the notes of the record. How to label is in `docs/data/gold_v1_guide.md`.

Games appear by code only. Units are seconds, metres, frames and hours of Aldemir's active time.

## 1. Vision sets (gates G1 to G4, G8 and the identity pack)

Eleven records: the worked record GS-VIS-04 and ten written on 2 Dec 2026 (sets-vision step), revised on 4 Dec 2026 (review loop 1). GS-VIS-06 is dropped by the owner and kept as a record. Hours are the owner's active time with no pre-fill, because no box, point or class pre-label has been measured yet; each record says what a passed pilot would save. 10 sets, 165,678 labels, 41.59 h.

| Set | One label is | Gate | Order | Labels | Hours | Pre-label | Agreement |
|---|---|---|---|---|---|---|---|
| GS-VIS-01 Person boxes and non-player exclusion | box | G1 | 2 | 6,297 | 9.52 | allowed | box 0.95 |
| GS-VIS-02 Orientation slices and torso facing | player-frame | G1 | 8 | 2,835 | 4.36 | allowed | class 0.8 |
| GS-VIS-03 Team labels by jersey pairing | box | G2 | 9 | 3,542 | 1.18 | allowed | class 0.8 |
| GS-VIS-04 Identity player-frames | player-frame | G3 | 10 | 145,350 | 7.89 | allowed | identity 1 |
| GS-VIS-05 Jersey numbers and the readable share | track | G3 | 6 | 755 | 6.29 | allowed | reading 0.995 |
| GS-VIS-06 Appearance card items | item | P1 | 33 | 149 | 0.21 | allowed | class 0.75 |
| GS-VIS-07 Ball on sampled frames | frame | G4 | 11 | 392 | 1.31 | allowed | class 0.8 |
| GS-VIS-08 Ball event times, touches and rim contact | event | G4 | 12 | 588 | 5.11 | allowed | time 0.95 |
| GS-VIS-09 Floor points and court mapping error | point | G8 | 1 | 5,255 | 3.56 | allowed | point 0.1 |
| GS-VIS-10 Track clips for tracking scores | clip | G8 | 3 | 74 | 1.77 | allowed | box 0.95 |
| GS-VIS-11 Camera shot type, replays and stat graphics | interval | P1 | 17 | 4,270 | 5.73 | allowed | class 0.8 |

**Shared passes of this file.**

- **gold frames.** One seeded list of 735 main-camera stills of the three core games (245 per game), uniform over the seconds in which the game clock runs by the clock map, plus 5 % from the set-up of restarts (free throws, throw-ins). A drawn still that turns out to be a replay or a close-up is rejected with one key and the next one of the list takes its place, so no census of camera segments has to exist first. The sets take the list in its seeded order: floor points and the rim the first 294, person boxes the first 367 (stage 1; all 735 with stage 2), ball frames the first 392. A ground point clicked for GS-VIS-09 is not clicked again for GS-VIS-01. A box drawn for GS-VIS-01 is not drawn again for GS-VIS-02 or GS-VIS-03.
- **ball pass.** GS-VIS-07 and GS-VIS-08 are one sitting. Frames inside a labelled pass or shot flight get their ball state from the event times, with no extra key.
- **identity tracks.** GS-VIS-10 makes the hand-verified tracks of its own 25 clips (order 3): it is the only L3 truth and does not wait for the dense identity set. The clips lie inside the dense blocks of the core games, so that GS-VIS-04, if it is labelled (OQ-GL-1), takes those tracks as they are (overlap credit OC-2).

### GS-VIS-01 Person boxes and non-player exclusion

Gate or phase G1; unit box; order 2; minimum schedule: yes; labeller: owner. Serves: R-DT-01, R-DT-02, R-DT-17, R-VI-06, R-VI-07.

**One label.** Where the on-court players are on a still, and what must never be taken for one. On each gold frame of the set (stage 1: the first 367 of the list; stage 2: the other 368) the sampler names one team (home or away, in turn). The owner draws a box around each on-court player of that team, by four extreme clicks, and clicks the ground point of each on-court player of the other team, so that every player of the frame is known. Two small parts add the cases the gate rows name: people who are not players but stand on the floor during a dead ball (mascot, cheer, band, staff, trainer), and broadcast graphics that show a person. One label is one box, one ground point or one graphic rectangle.

**How many and why.** 6,297 labels in 735 clusters. Cluster unit: frame: the five boxed players of one still. Intra-cluster correlation 0.2 (five players of one frame share blur, camera distance and crowding; assumed: core statistics.params.icc_same_frame; measured on the first batch (OQ-GL-9)). Cluster size 5, design effect 1.8.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| designated team boxes | stage 1: boxes of the on-court players of the named team, five per gold frame, on the first 367 frames | 1,833 | 367 | gate | `plan(target=0.99, tolerance=0.01, icc=0.2, cluster_size=5)` | 1,018 effective boxes for the recall row with the bound at 98 %; times 1.8 for five players per frame. The owner chose this size on 3 Dec 2026 (OQ-V1) |
| designated team boxes stage 2 | stage 2: the same on frames 368-735, labelled only after its trigger (stage2 below) | 1,840 | 368 | - | `census(count_per_cluster=5, clusters=368)` | with stage 1 it gives the 3,672 boxes of power.plan(0.995, 0.005, icc 0.2, cluster_size 5): the "at most 0.5 % lost" row with the bound at 99 %, and the 3,054 boxes G2 asks |
| other team ground points | stage 1: ground points of the other team on the 73 boxed frames that are not floor-point frames (there GS-VIS-09 already holds all ten) | 365 | 73 | - | `census(count_per_cluster=5, clusters=73)` |  |
| other team ground points stage 2 | stage 2: ground points of the other team on frames 368-735 | 1,840 | 368 | - | `census(count_per_cluster=5, clusters=368)` |  |
| dead ball non players | every non-player on the playing surface in the dead-ball stretches of the core games that the recording shows | 270 | - | - | `census(count_per_cluster=90, clusters=3)` | assumed 15 stretches per game with 6 people each; the breaks of these replays are shortened, so the count found may be lower and is reported |
| graphic regions | one rectangle per graphic that shows a person (lower third, replay wipe, sponsor card) over main-camera play | 149 | 149 | - | `zero_failure_plan(target=0.98)` |  |

Per stratum: designated team boxes: stage 1: about 611 boxes per game on 122 frames; designated team boxes stage 2: about 613 per game on 123 frames; other team ground points: 5 per frame on frames 295-367; other team ground points stage 2: 5 per frame on frames 368-735; dead ball non players: about 90 per game; graphic regions: about 50 per game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| recall | R-DT-01 | `plan(target=0.99, tolerance=0.01, icc=0.2, cluster_size=5)` | 1,833 | 1,835 boxes on the 367 frames of stage 1 |
| precision | R-DT-01 | `plan(target=0.98, tolerance=0.02, icc=0.2, cluster_size=10)` | 1,420 | about 3,670 player detections on the 367 fully marked frames of stage 1 |
| non-players excluded | R-DT-02 | `plan(target=0.99, tolerance=0.01, icc=0.2, cluster_size=7)` | 2,240 | about 2,570 non-player detections on stage 1 (7 per frame: the smoke test saw a median of 17 people per frame); about 5,100 with stage 2 |
| on-court players kept at the policy tolerance | R-DT-02 | `plan(target=0.995, tolerance=0.005, icc=0.2, cluster_size=5)` | 3,672 | 3,673 boxes with both stages; stage 1 alone supports a tolerance of 0.008 |

Numbers the requirements name, examined:

- **on gold-v1 (no n in the rows)** (R-DT-01, R-DT-02): Three numbers were weighed. Ten boxes per frame: 5,712 boxes on 572 frames. Five per frame: 3,672 on 735, which is 4.0 h less drawing. A bound at 98.5 % instead of 99 % for the "0.5 % lost" row: 1,228 boxes, and the recall row (1,833) then sets the size. The owner took the last on 3 Dec 2026 (OQ-V1): stage 1 is 1,833 boxes on 367 frames; with them the "0.5 % lost" row reads at 98.7 %.
- **0 of them counted as players** (R-DT-17): A census of what three games show. Six people of one stretch are near copies (icc 0.5 assumed), so 270 boxes are 77 effective. Zero failures bound the share at 3.8 %.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| recall of on-court players | R-DT-01 | share of boxed on-court players that a detection finds and the filter keeps as player, pooled and per play phase Result reads: target 0.99, threshold 0.98: needs 1,833 boxes; stage 1 holds 1,835 on 367 frames. That leaves no room for excluded boxes: for every box excluded the next frame of the list is boxed until 1,833 confirmed boxes exist (at the 5 % limit that is 19 frames, 0.26 h). | `share_gate` | designated team boxes |
| precision of player detections | R-DT-01 | share of detections classed as player that are true players (matching rule above), on every boxed frame Result reads: target 0.98, threshold 0.96: needs 1,420 player detections on full frames; stage 1 holds about 3,670. | `share_gate` | designated team boxes |
| on-court players kept by the filter | R-DT-02 | share of found on-court players that the person filter keeps (the row allows 0.5 % lost) Result reads: target 0.995. Stage 1 (1,833 boxes, 1,018 effective) supports a tolerance of 0.008: a pass says "at most 1.3 % lost". The policy threshold of 0.99 needs the 3,672 boxes of both stages; that is the trigger of stage 2. | `share_gate` | designated team boxes |
| non-players excluded | R-DT-02 | share of non-player detections (referees, bench, coaches, crowd) that the filter does not class as player Result reads: target 0.99, threshold 0.98: needs 2,240 non-player detections at about 7 per frame; the 367 frames of stage 1 give about 2,570, both stages about 5,100. The count depends on the detector and is printed. | `share_gate` | other team ground points |
| non-players on the floor during dead balls | R-DT-17 | boxed non-players on the playing surface that the system counts as players: 0 of n Result reads: 0 of 270 in about 45 dead-ball stretches is 0 of 77 effective: at most 3.8 % are taken for players. The row's plain "0" cannot be shown on three games. | `zero_gate` | dead ball non players |
| false players from graphics | R-VI-07 | graphics with a person image in which a player detection has its centre: 0 of n Result reads: 0 of 149: at most 2 % of such graphics give a false player. | `zero_gate` | graphic regions |
| recall inside usable possessions | R-VI-06 | recall of boxed players on frames of possessions the system flags usable, against the recall on the others Result reads: the 0.6 coverage threshold is tuned on development games, never on these frames (split_rules.tuning). | `share_gate` | designated team boxes |

</details>

**Strata.** game: G01 0.334, G02 0.333, G03 0.333; time block: first half early 0.25, first half late 0.25, second half early 0.375, last five minutes 0.125; play phase: half court 0.69, transition window 0.11, shot and rebound window 0.15, restart set up 0.05.

**Sampling.** The gold-frame list (shared_passes.gold_frames): per game and time block, stills drawn uniformly over the seconds in which the clock runs, at least 5 s apart, plus the restart set-ups. The draw is proportional, so the pooled numbers need no weights; the play-phase shares above are what a uniform draw is expected to give (assumed from play-by-play counts: 4 s after a defensive rebound or steal, 3 s around a shot) and the real shares are printed. A phase with fewer than 50 frames is topped up from its play-by-play windows with the probability stored. The named team alternates down the list. Stage 1 is the first 367 stills of the list; because the list is in seeded order, a prefix of it is a random sample of the whole. Dead-ball part: every stretch of a core game in which a non-player stands on the playing surface, one still per stretch, every such person boxed. Graphic part: the first 149 graphics with a person image, in recording order, spread over the three games.

**Left out.** replay, slow-motion and non-main-camera stills: rejected at the draw with one key; timeouts and intermissions, except for the dead-ball part; the crowd and the bench outside the playing surface: no box; a detection there is a non-player by the matching rule; the hold game G04.

**Pre-label.** Allowed. By: session: proposes the stills, the candidate dead-ball stretches and the candidate graphics. Boxes may be proposed by a public person detector, by inference only, once it has passed the pilot (OQ-V2, accepted 3 Dec 2026; the build freeze that forbade running a detector was lifted the same day). Why: No box pre-label has been measured yet. A proposed box that misses a player invites the labeller to miss him too, and missed players are what this set measures. So the proposing detector is never the detector the pipeline uses or one that shares its weights, and it is never tuned on these frames. Condition: a blind pilot on at least 30 frames of stage 1: 0 missed players and at least 0.90 of the proposed boxes at intersection over union 0.7 against his (protocol.pre_label_policy). Until then he draws every box. The count key (players_in_view) is always made before any box is shown. Never shown: a box from the system under test, or from a detector that shares its weights or was chosen by a bake-off on these games; a box shown before he has keyed how many players he sees.

**Time.** 9.52 h of active time; mean 5.443 s per label (34,272 s of work items over 6,297 marks; a box costs 7 s, a ground point about 1.2 s; calc: the work items below).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| boxes of the designated team | 1,833 | 7 | stage 1, frames 1-367: four extreme clicks per box | drawn from scratch | published: Papadopoulos et al. 2017, extreme clicking (core budget.params.published_box_s). Crowd workers on photos; his own rate is timed on the first 30 frames |
| boxes of the designated team, stage 2 | 1,840 | 7 | frames 368-735: four extreme clicks per box | drawn from scratch | published: Papadopoulos et al. 2017 (core budget.params.published_box_s) |
| ground points of the other team | 73 | 6 | stage 1: five clicks on each of frames 295-367 | 2.4 s for the first point of a frame and 0.9 s for each further one | published: Bearman et al. 2016 (core budget.params.published_point_s) |
| ground points of the other team, stage 2 | 368 | 6 | five clicks on each of frames 368-735 | 2.4 s for the first point of a frame and 0.9 s for each further one | published: Bearman et al. 2016 (core budget.params.published_point_s) |
| count and phase keys | 367 | 3 | stage 1: players in view and frame kind, once per frame | two key presses after a look at the still | assumed: timed on the first 30 frames |
| count and phase keys, stage 2 | 368 | 3 | players in view and frame kind, once per frame | two key presses after a look at the still | assumed: timed on the first 30 frames |
| dead-ball boxes | 270 | 7 | boxes of non-players on the floor | as a player box | published: Papadopoulos et al. 2017 |
| graphic rectangles | 149 | 7 | one rectangle per graphic | as a box | published: Papadopoulos et al. 2017 |
| dead-ball and graphic stills opened | 194 | 3 | 45 dead-ball stills and 149 graphic stills | a look and a class key | assumed: timed on the first batch |
| rejected draws | 65 | 1.5 | stage 1: stills of the list that are not main-camera play, on frames 1-367 | one key | assumed: 15 % of draws made while the clock runs show another camera; counted on the first 100 draws |
| rejected draws, stage 2 | 65 | 1.5 | stills of the list that are not main-camera play, on frames 368-735 | one key | assumed: as stage 1 |

- hours stage1: 5 h (the work items of stage 1: what both schedules count)
- hours if pre label opens: 3.3 h (stage 1 if proposed boxes pass the pilot: 1.6 s to check a box and 7 s to redraw an assumed 30 % of them is 3.7 s per box, which saves 1.7 h on 1,833 boxes)

**Quality.** Agreement: box: share of re-shown boxes with intersection over union at or above 0.7 against the first box (at least 0.95); count: share of re-shown frames with the same number of on-court players (at least 0.95). Re-shown blind: 0.05 of the items (blind re-show of 5 % of the work items of both stages (gllib.reshow gives the count), above the 60 the policy asks; a re-shown frame is boxed again in full). Consistency checks: CC-01 five per team, CC-03 numbers on the roster, CC-12 live main camera only.

**Exists already.** none: no box exists. Reusable: the ground points of GS-VIS-09 on frames 1-294; the play-by-play times for the phase windows.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| gold frames prefix | derived | 367 | 367 | 0 | the first 367 stills of the gold-frame list |

**Unlocks.** G1 recall, precision and the person filter; the boxes that GS-VIS-02 and GS-VIS-03 read; R-VI-06 and R-VI-07.

<details><summary>Notes of the record</summary>

- With both stages this is the costliest set of the vision minimum: 7.1 of its 9.5 h are the 3,672 boxes. The owner took the cut of OQ-V1 on 3 Dec 2026: stage 1 is 1,833 boxes on 367 frames (5.0 h in all) and is what the schedules count.
- What stage 1 alone leaves short, in other sets: G2 reads the team of these boxes and asks 3,054 (GS-VIS-03); the pose set keys three boxes per boxed frame and asks 405 per slice (GS-VIS-02). Both records say what 367 frames support. OQ-V8 puts that to the owner.
- Five boxed players per frame instead of ten: the design effect falls from 2.8 to 1.8, so the same effective sample costs 2,040 fewer boxes and 163 more frames. The other team is still marked, by points, so precision stays defined.
- The G1 gate table also asks recall of 97 % in every orientation slice. That part is GS-VIS-02.
- All three core recordings are 720p at 30 fps. The numbers hold for that recording class (OQ-GL-1).
- R-DT-17 as written ("0 of them") cannot be shown, only bounded. The row should say which share it can live with.

</details>

### GS-VIS-02 Orientation slices and torso facing

Gate or phase G1; unit player-frame; order 8; minimum schedule: yes; labeller: owner. Serves: R-ID-02, R-DT-10.

**One label.** One on-court player on one still, with his box and three things about his body: the orientation slice (one of the seven of R-ID-02), where his chest points (an arrow on the floor plane), and his stance. The slice part is a balanced sample, 405 player-frames per slice, because every slice needs its own verdict. Common slices come from the boxes of GS-VIS-01. Rare slices (bent over, airborne, on the floor) are topped up from play-by-play windows where they happen.

**How many and why.** 2,835 labels in 1,421 clusters. Cluster unit: frame: at most two player-frames of one slice per still. Intra-cluster correlation 0.2 (two players of one frame share image quality and camera distance; assumed: core statistics.params.icc_same_frame; measured on the first batch (OQ-GL-9)). Cluster size 2, design effect 1.2.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| slice sample | balanced sample over the seven orientation slices | 2,835 | 1,421 | gate | `plan(target=0.97, tolerance=0.03, icc=0.2, cluster_size=2, strata=7)` | 337 effective per slice, times 1.2 for two players per still, times 7 slices |
| facing arrows | the facing arrow, stance and hands-up keys on a part of the slice sample | 560 | 280 | - | `half_width_plan(p=0.5, half_width=0.1, icc=0.2, cluster_size=2, strata=5)` | the share within 20 degrees known to 10 points in each of five slices |

Per stratum: slice sample: 405 player-frames per orientation slice, at most two per still; facing arrows: 112 per slice on the five slices with a standing or bent body.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| identity per slice | R-ID-02 | `plan(target=0.9, tolerance=0.05, icc=0.2, cluster_size=2)` | 353 | 405 per slice |

Numbers the requirements name, examined:

- **n >= 200 per orientation slice** (R-ID-02, exceptions column): 200 per slice support a tolerance of 4.6 points at 0.97 and 6.9 at 0.90: not the 3 and 5 the gates have. 405 do. On the floor will stay short: about 60 player-frames are expected on three games, which can show "at least 94 %" with zero misses and nothing finer.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| detection recall per orientation slice | R-ID-02 | share of player-frames of a slice that a detection finds (matching rule of GS-VIS-01), one verdict per slice Result reads: G1 gate table: 0.97 in every slice, threshold 0.94: 405 player-frames per slice. With stage 1 of the boxes alone (367 frames, 1,101 slice keys) the four common slices hold about 250 each, which supports a threshold of 0.93 instead of 0.94; the rare slices are filled by the top-up either way. | `share_gate` | slice sample |
| identity per orientation slice | R-ID-02 | share of player-frames of a slice whose best identity label is right, once tracks carry identity; the slice label is also what the coverage per slice of GS-VIS-04 reads Result reads: row: 0.90 in every slice, threshold 0.85: needs 353 per slice. Locked labels stay under the zero rule of GS-VIS-04 (OD-GL-3). | `share_gate` | slice sample |
| torso facing error | R-DT-10 | share of player-frames whose facing error is 20 degrees or less (the row asks a median of 20); stance, hands up and airborne as agreement shares Result reads: share at or above 0.50, threshold 0.40: needs 188 arrows; 560 give each of five slices its own figure to 10 points. | `percentile_gate` | facing arrows |

</details>

**Strata.** orientation slice: facing camera 0.143, back turned 0.143, side left 0.143, side right 0.143, bent over 0.143, airborne 0.143, on the floor 0.142; game: G01 0.334, G02 0.333, G03 0.333; source: gold frame 0.649, event window top up 0.351.

**Sampling.** Step 1: on every boxed gold frame the tool picks three of the five boxed players at random and he keys their slice (1,101 keys on the 367 frames of stage 1; 2,205 with stage 2 of GS-VIS-01). That is a probability sample of player-frames, so it also gives the share of each slice in live play, which weights every pooled number. Step 2: per slice, up to 405 of them are kept, at most two per still. Step 3: a slice that is short is topped up from stills inside play-by-play windows: 1 s around shots, rebounds and blocks for airborne; 2 s around fouls, held balls, steals and turnovers for on the floor; free throws and dead-ball set-ups for bent over. He steps to a frame that shows the slice, boxes up to two such players and the window's probability is stored. Expected from step 1 (assumed shares, printed after the first 150 frames): about 154 bent over, 55 airborne, 11 on the floor. A slice that cannot reach 405 is reported with the count found and marked short. Facing arrows: 112 per slice, drawn at random inside the five slices with a body axis.

**Left out.** replay, slow-motion and non-main-camera stills; players with less than half of the body in the frame; the facing arrow of airborne and on-the-floor players: no floor direction can be read; the hold game G04.

**Pre-label.** Allowed. By: session: proposes the top-up windows from the play-by-play. The slice is proposed only after the pilot. Why: A slice guess from a crop is cheap for the session and has never been measured against his. Condition: a blind pilot of at least 30 player-frames per slice guess at or above 0.90 (protocol.pre_label_policy); until then every slice is keyed without a guess. The facing arrow is never pre-filled. Never shown: a facing angle from the pose model under test.

**Time.** 4.36 h of active time; mean 5.54 s per label (15,707 s of work items over 2,835 player-frames; calc: the work items below).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| slice keys on gold frames | 1,101 | 2 | stage 1: three random boxes per boxed gold frame, frames 1-367 | one key on a crop | assumed: below a point click (2.4 s, published); timed on the first 150 frames |
| slice keys on gold frames, stage 2 | 1,104 | 2 | three random boxes per gold frame on frames 368-735, once stage 2 of GS-VIS-01 has boxed them | one key on a crop | assumed: as stage 1 |
| top-up stills found | 331 | 10 | stepping inside an event window to a still that shows the slice, two players per still | a short scrub of a 2-4 s window | assumed: his median gap between turnover saves is 13.6 s for a whole clip; timed in the first sitting |
| top-up boxes | 661 | 7 | 251 bent over, 350 airborne and the about 60 on the floor that three games are expected to show | drawn from scratch | published: Papadopoulos et al. 2017 |
| facing arrows with stance keys | 560 | 6 | one dragged arrow, one stance key, one hands-up key | a drag and two keys | assumed: two point clicks (2.4 s each, published) plus keys |

- hours stage1: 3.75 h (everything but the slice keys on frames 368-735)
- hours if pre label opens: 3.1 h (slice keys become confirms at an assumed 1 s and top-up boxes at 3.7 s)

**Quality.** Agreement: class: Cohen's kappa of the orientation slice between the first key and the blind re-show, with the confusion table (at least 0.8); class: Cohen's kappa of the facing sector (eight sectors of 45 degrees) between the two arrows; the median difference in degrees is printed beside it (at least 0.8). Re-shown blind: 0.05 of the items (blind re-show of 5 % of the work items (gllib.reshow gives the count), above the 60 the policy asks; every re-shown arrow is drawn again). Consistency checks: CC-01 five per team, CC-12 live main camera only.

**Exists already.** none. Reusable: the boxes of GS-VIS-01; the court mapping of GS-VIS-09 on frames 1-294 turns an image arrow into a floor direction.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| event window top up | after detections | 2,835 | - | 0 | rare slices (airborne, on the floor, bent over) are topped up from 1 to 2 s windows around play-by-play shots, rebounds, blocks, fouls and turnovers; which still holds which slice is his key, or a pose estimate of a model that is not the system under test. The windows themselves are the events of the core games in this manifest |

**Unlocks.** G1: recall in every orientation slice; the slice label that GS-VIS-04 reads for coverage per slice; R-DT-10 torso facing, which the cuts and defense grammars use.

<details><summary>Notes of the record</summary>

- A hand arrow cannot certify a 20-degree median unless his own two arrows agree to about 7 degrees (one third of the error allowed, statistics.params.label_error_share_of_allowed). If the median re-show difference is larger, R-DT-10 is reported as limited by the label, with no pass or fail.
- Overlap with GS-VIS-04: its slice part asks 266 player-frames per slice on six games and counts 1,862 slice confirms (1.55 h). The player-frames of this set that lie inside its dense blocks on G01-G03 are the same labels. About half of that work item is then already done here.
- The balanced sample is not a picture of live play: airborne is a few percent of player-frames. Pooled numbers use the step-1 shares as weights.
- R-ID-02 is read two ways in the requirements: recall per slice (G1 gate table) and identity per slice (the row). Both are tests of this set.

</details>

### GS-VIS-03 Team labels by jersey pairing

Gate or phase G2; unit box; order 9; minimum schedule: yes; labeller: owner. Serves: R-DT-03, R-ID-08, R-ID-15.

**One label.** The team of every box. For the players this is no new mark: a box of GS-VIS-01 was drawn for the team the sampler named, so it carries home or away. New here are the referees, boxed on the first 158 gold frames, and one label per recording of the pool: the kit colours of both teams, which is the jersey pairing nobody has written down.

**How many and why.** 3,542 labels in 611 clusters. Cluster unit: frame: the five boxed team-mates of one still. Intra-cluster correlation 0.5 (five team-mates of one frame wear one kit under one light: a kit confusion hits all of them; assumed: the value of icc_same_clip, above icc_same_frame because the cause is shared; measured on the first batch (OQ-GL-9)). Cluster size 5, design effect 3.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| player team labels | team of the boxed players; the boxes are those of GS-VIS-01 and cost nothing here | 3,054 | 611 | gate | `plan(target=0.99, tolerance=0.01, icc=0.5, cluster_size=5)` | 1,018 effective labels, times 3.0 for five team-mates per frame |
| referee boxes | boxes of the referees in view | 472 | 158 | gate | `plan(target=0.97, tolerance=0.03, icc=0.2, cluster_size=3)` |  |
| kit labels | kit colours of both teams, once per coded gold game other than the hold game | 16 | - | - | `census(count_per_cluster=16, clusters=1)` |  |

Per stratum: player team labels: 1,011 needed per core game for its pairing; about 611 exist after stage 1 of GS-VIS-01 and 1,224 after stage 2; referee boxes: up to three per frame on 158 frames; kit labels: one per coded gold game other than the hold game: 16.

<details><summary>Tests, derived sizes and examined numbers</summary>

Numbers the requirements name, examined:

- **every jersey pairing >= 97 % (no n in the row)** (R-DT-03): Three core games are three pairings. "Every pairing" is shown for those three and, on the identity tracks, for three more. A pairing no gold game holds is not covered and the report says which.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| team label, all pairings | R-DT-03 | share of boxed players and referees whose team label (home, away, referee) is right Result reads: target 0.99, threshold 0.98: needs 3,054 player boxes. Stage 1 of GS-VIS-01 holds 1,835 (611 effective), which supports a tolerance of 0.014: a pass then says "above 97.6 %". The 3,054 need stage 2. | `share_gate` | player team labels |
| team label per jersey pairing | R-DT-03 | the same share per core game, which is per pairing: three pairings Result reads: target 0.97, threshold 0.94: needs 1,011 boxes per pairing. Stage 1 holds about 611 per core game (204 effective), which supports a tolerance of 0.039: a pass then says "above 93 %" per pairing; each core game holds 1,224 with stage 2. Pairings 4 to 6 are read on the tracks of G05-G07 when GS-VIS-04 exists. | `share_gate` | player team labels |
| referees | R-DT-03 | share of boxed referees that are classed referee and given no team | `share_gate` | referee boxes |
| cross-team swaps | R-ID-08 | boxed players that carry an identity from the other team's roster: 0 of n, with the pairs of equal numbers on both rosters listed Result reads: 0 of the 1,835 boxes of stage 1 is 0 of 611 effective: at most 0.49 % of player boxes swapped across teams; with stage 2, 0 of 3,672 (1,224 effective) bounds it at 0.24 %. | `zero_gate` | player team labels |
| synthetic kit images | R-ID-15 | paired difference in team-label accuracy with and without the synthetic images, on the same boxes Result reads: 1,224 effective pairs can show a gain of 0.7 point if the two models differ on 1 % of boxes; the row's 0.5 point needs 2,471. | `paired_gain` | player team labels |

</details>

**Strata.** game: G01 0.334, G02 0.333, G03 0.333; team: home 0.5, away 0.5.

**Sampling.** The gold-frame list. The named team alternates, so each pairing is seen from both sides in equal counts. Referees are boxed on frames 1 to 158. The kit label is made for the 16 coded gold games other than the hold game before the core games are registered, because the draw asks three different pairings (game_pool.selection_rule). The kit colours of the 12 development games may be written down too, as pool metadata: they are not gold and no test of this pack reads them.

**Left out.** coaches, bench and crowd: no box. Which non-players leak through the filter is an error audit after each model run, not a label; replay, slow-motion and non-main-camera stills; the hold game G04.

**Pre-label.** Allowed. By: session: the team of a player box is set by the sampler's named team, not guessed. Referee boxes are proposed only after the box pilot of GS-VIS-01. Why: the team of a box is fixed by which team he was asked to box; nothing is inferred from colours. Condition: the box pilot of GS-VIS-01 (at least 30 frames, 0.90 at intersection over union 0.7); until then he draws the referee boxes. Never shown: a team guessed from colour by a model.

**Time.** 1.18 h of active time; mean 1.204 s per label (mean over the labels of the record: the work items below over 3,542 labels; calc: 4,264 s of work items over 3,542 labels (pack 0.1.1)).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| referee boxes | 472 | 7 | four extreme clicks per box | drawn from scratch | published: Papadopoulos et al. 2017 |
| kit colours per recording | 16 | 60 | one look at the opening minutes of each coded gold game other than the hold game | open the recording, find both teams, type six colours | assumed: core game_pool.pool.not_recorded says about 1 minute |

**Quality.** Agreement: class: Cohen's kappa of the class (home, away, referee) on re-shown boxes (at least 0.8); box: share of re-shown referee boxes at intersection over union 0.7 (at least 0.95). Re-shown blind: 0.127 of the items (60 re-shown referee boxes of 472 (5 % would be 24); the player boxes are re-shown in GS-VIS-01). Consistency checks: CC-01 five per team, CC-03 numbers on the roster, CC-04 one place per player.

**Exists already.** none; the registry has no kit column. Reusable: every player box of GS-VIS-01.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| items | derived | 3,054 | - | 0 | team labels ride on the boxes of GS-VIS-01; referee boxes on gold frames 1-158; kit labels: all recordings |
| kit labels | census | 16 | 16 | 0 | one item per recording of the coded gold games that can give it: 16 exist; no development game gives one |

**Unlocks.** G2 team assignment; the jersey pairing of every recording, which the game draw needs; R-ID-08 as a zero with its bound.

<details><summary>Notes of the record</summary>

- The kit label (16 minutes) comes before everything else in practice: without it the core games cannot be drawn by pairing.
- The player part of G2 rides on the boxes of GS-VIS-01. The owner chose stage 1 of that set (OQ-V1); with it this gate reads at 97.6 % overall and 93 % per pairing, not at 98 % and 94 %. OQ-V8 asks whether that is accepted or stage 2 is labelled.
- R-ID-08 is also seen in GS-VIS-04, where every track has a player. Here it is the cheap early reading.
- R-ID-15 asks a 0.5-point gain. These labels can show 0.7 at best. With the tracks of GS-VIS-04 the pairs are enough.

</details>

### GS-VIS-04 Identity player-frames

Gate or phase G3; unit player-frame; order 10; minimum schedule: yes; labeller: owner. Serves: R-ID-01, R-ID-06, R-ID-07, R-ID-13, R-ID-17, R-DT-05, R-DT-06, R-DT-24, R-MM-02, identity_pack:gold_sample, identity_pack:ACC-1, identity_pack:ACC-2, identity_pack:ACC-3, identity_pack:ACC-4, identity_pack:ACC-5, identity_pack:ACC-6, identity_pack:ACC-8, identity_pack:ACC-9, identity_pack:ACC-10, identity_pack:ACC-C1, identity_pack:ACC-P1, identity_pack:OQ-7.

**One label.** Who each on-court player is, on hand-verified tracks. Two parts with two jobs. The DENSE part is the identity pack's gold sample: stretches of live play in which every player has a hand-verified track, with truth on every frame near cuts, chain boundaries and encounters and at 2 Hz elsewhere. It is the exposure in which a swap can be seen, so it carries the zero. The SLICE part is the 2,000 player-frames of the gold-v1 definition, re-sized: a balanced sample over the seven body orientations, drawn from inside the dense part, which adds one label (the orientation) and carries the coverage figure per slice.

**How many and why.** 145,350 labels in 6 clusters. Cluster unit: frame (slice part: two player-frames per sampled frame); game for the event counts of the dense part. Intra-cluster correlation 0.2 (two players of one frame share image quality and camera distance; assumed: core statistics.params.icc_same_frame; measured on the first batch (OQ-GL-9)). Cluster size 2, design effect 1.2.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| dense truth | exposure for the zero-swap claim: main-camera live minutes with hand-verified tracks for all ten players | 145,350 | 6 | - | `zero_event_plan(max_rate=0.025, units_per_exposure=1,200, round_exposure_to=25, exposure_share=0.8075)` | max_rate 0.025 = one event per 40 live minutes (one game); 119.8 minutes must count; 0.8075 of the sampled minutes are expected to (main camera 0.85, kept 0.95), so 148.4 clock minutes are sampled, rounded up to 25 per game on six games: 150, of which 121.1 count; 1,200 grid player-frames per minute that counts |
| slice sample | balanced sample over the seven orientation slices for coverage per slice | 1,862 | 931 | - | `half_width_plan(p=0.3, half_width=0.06, icc=0.2, cluster_size=2, strata=7)` | coverage near 0.30 (the identity harness reaches 0.29-0.38 of in-view frames with near-perfect cues), known to 6 points per slice |

Per stratum: dense truth: about 24,200 grid player-frames per game that count (25 clock minutes, of which about 20.2 are main camera and kept, x 2 Hz x 10 players); the frames inside the windows are interpolated on the verified tracks and are not counted; slice sample: 266 player-frames per orientation slice, two per sampled frame.

**Exposure of the zero.** Only main-camera frames carry identity truth, and items may be excluded. The exposure of the zero is the main-camera live minutes that are left, measured on the verified tracks and printed beside the bound. The plan divides the exposure the bound needs by the share expected to count. Main-camera share: 0.85 (assumed: the estimate of GS-VIS-01 that 15 % of draws made while the clock runs show another camera; counted on the first 100 draws of the gold frames and on the shot-type instants (GS-VIS-11), then this plan is re-run). **Break-even.** The 150 sampled clock minutes hold 121.1 minutes that count at the assumed main-camera share of 0.85, and 119.83 are needed: a margin of 1.1 %. The margin is gone at a main-camera share of 0.841 (an exposure share of 0.7989). The assumed 0.85 is 0.009 above that. **If the counted share is lower.** The main-camera share is counted on the first 100 draws of the gold frames that are made while the clock runs (orders 1 and 2, long before this set at order 10), and again on the shot-type instants (GS-VIS-11) when they are keyed. A counted share below 0.841 is the trigger. At or above it the plan stands. The dense part is re-sized before its first block is labelled. Clock minutes per game = the fewest whole minutes m with 6 x m x counted share x 0.95 at or above 119.83 (power.zero_event_plan with exposure_share = counted share x 0.95; gllib.dense_minutes_per_game). The sampler takes the added minutes from the next block of the same seeded order of each game. The added hours are printed before any of them is labelled: 0.25 h of the owner's time for each added minute per game (72 encounter checks and 120 stretch-start picks on the six games, at the rates of the work items). The claim "fewer than 1.0 swap events per game" is not printed on less than 119.83 measured minutes that count. With less, the bound printed is the one the measured exposure gives (test zero wrong locked labels). The check also offered 26 minutes per game now, for margin (126 minutes that count at 0.8075). Not taken: it adds 0.25 h to the minimum schedule before the share is measured, and the share is measured at order 1.

| Counted main-camera share | Clock minutes per game | Minutes that count | Owner hours added | Bound per game if not re-sized |
|---|---|---|---|---|
| 0.85 | 25 | 121.1 | 0 | 0.989 |
| 0.841 | 25 | 119.8 | 0 | 1 |
| 0.84 | 26 | 124.5 | 0.25 | 1.001 |
| 0.8 | 27 | 123.1 | 0.51 | 1.051 |
| 0.75 | 29 | 124 | 1.01 | 1.121 |
| 0.7 | 31 | 123.7 | 1.52 | 1.201 |

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| crossings | R-ID-06 | `plan(target=0.95, tolerance=0.05)` | 188 | at least 33 per game x 6 games = 198, which leaves 188 after an excluded share of 5 % |

Numbers the requirements name, examined:

- **2,000 player-frames on 3 games, balanced across seven slices** (gold-v1 definition (live requirements, detection and tracking)): kept for the slice part, re-sized to 7 x 266 = 1,862 (2,000 would give 5.8 points per slice). It cannot carry the zero.
- **n >= 200 per orientation slice** (R-ID-02, exceptions column): 200 labels are 167 effective: coverage to 7 points. 266 give 6 points.
- **5 games x 20 min of live play** (identity_pack:gold_sample): 100 minutes that count bound the rate at 1.2 swap events per game; 120 at 1.0; 60 at 2.0. The minutes that count are main-camera minutes that are not excluded: 6 x 20 clock minutes give about 102 at a main-camera share of 0.85 (1.18 per game), 97 if 5 % are also excluded. Proposed: 6 games x 25 clock minutes, about 121 that count (0.99 per game).

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| zero wrong locked labels | R-ID-01, R-ID-17, identity_pack:gold_sample, identity_pack:ACC-1, identity_pack:ACC-5 | swap events of locked labels in the dense part (a locked label on a box of another player, any length), and per-player precision Result reads: 0 events in the measured main-camera live minutes of 150 clock minutes (about 121 are expected; 119.8 are needed): fewer than 1.0 event per 40-minute game at one-sided 95 %. The measured exposure and the per-game counts are printed beside the bound; with less than 119.8 minutes the bound printed is the one the exposure gives, above 1.0. | `zero_event_rate` | dense truth |
| live swap events | identity_pack:ACC-2 | swap events of live labels in the dense part, per game | `zero_event_rate` | dense truth |
| coverage of locked labels | identity_pack:ACC-4, identity_pack:ACC-9 | share of in-view player-frames that carry a locked label, pooled (weighted by inclusion probability) and per orientation slice, context, uniform variant and arena Result reads: no gate: the target is set after gold-v1 (OD-GL-3). Known to 6 points per slice. | `reported` | slice sample |
| re-confirmed after a crossing | R-ID-06, R-DT-24, identity_pack:ACC-6 | share of crossings after which both players carry their right locked label within 2 s; every crossing carries an id-swap check Result reads: target 0.95, threshold 0.90: 188 crossings needed; the sampler asks at least 33 per game, 198 in all, so that an excluded share of 5 % still leaves 188. | `share_gate` | dense truth |
| restored after a cut, a substitution or a frame entry | R-ID-07, R-DT-06, identity_pack:ACC-10 | time from the first frame after a camera cut, a substitution or a re-entry to the right locked label: median and the share never restored | `percentile_gate` | dense truth |
| players on the court | R-DT-05 | per frame of the 2 Hz grid: the count of players per team and the list of missing players against truth | `zero_gate` | dense truth |
| tracking and identity scores | identity_pack:ACC-3 | IDF1 over the dense stretches, per stretch | `mean_score` | dense truth |
| forced-label reliability, candidate lists and the probable tier | identity_pack:ACC-8, identity_pack:ACC-C1, identity_pack:ACC-P1 | observed error of the forced label per posterior bin; share of closed candidate lists that hold the true player; error rate of probable labels | `reported` | dense truth |
| ablations | R-ID-13, R-MM-02 | paired difference in the share of right locked labels with and without a cue (build and movement signature; commentary as a weak label), on the 2 Hz grid Result reads: a gain of 0.5 point needs 4,944 independent pairs (n_paired_difference(0.005, 0.02)); the slice part can show 0.8 point at best (mdd_paired(1862, 0.02)), so these rows read the dense grid. | `paired_gain` | dense truth |
| single-crop rank-1 among teammates | identity_pack:OQ-7 | share of skin-masked torso-and-legs crops whose nearest teammate template is the right player; measured before any tuning | `reported` | slice sample |

</details>

**Strata.** game: G01 0.167, G02 0.167, G03 0.167, G05 0.167, G06 0.166, G07 0.166; time block: first half early 0.2, first half late 0.2, second half early 0.4, last five minutes 0.2; orientation slice: facing camera 0.143, back turned 0.143, side left 0.143, side right 0.143, bent over 0.143, airborne 0.143, on the floor 0.142.

**Sampling.** Dense part: per game, five blocks of 5 live minutes (one in each of the first three time blocks named above, two in the 15 minutes of second_half_early, one in the last five minutes), whole possessions, chosen by the seeded draw among the blocks that together hold at least 33 crossings and 5 substitution windows. Inside a block it is a census of its main-camera frames; the minutes that count are measured when the tracks are verified, and a game that falls short of its share takes one more block of the same seeded order. Slice part: main-camera frames of the dense blocks, at least 5 s apart per player (statistics.params.min_gap_same_track_s), two players per frame, drawn per orientation slice with equal counts; the slice of a player-frame comes from the pose set (GS-VIS-02) and is confirmed by the owner. Rare slices (airborne, on the floor) are searched in the whole dense part; if a slice stays below 266 the count found is reported and the slice is marked short. Every slice player-frame stores its inclusion probability; the pooled coverage is weighted by it.

**Left out.** replay, slow-motion and non-main-camera frames (GS-VIS-11 gives the segments); players out of view: they are listed as missing, not labelled; referees, bench and staff: person class of GS-VIS-01; dead-ball time outside the five substitution windows of a game.

**Pre-label.** Allowed. By: session: boxes and tracks proposed from key frames it has stepped through; the roster pick of a stretch start prefilled from the stretch before and the play-by-play lineup. Why: dense tracks cost about 2 h of labour per 30 s when made from scratch (published); they are never the owner's work. He confirms tracks and checks encounters, not frames. Condition: a blind pilot of at least 30 stretch starts against his own picks at or above 0.90 (protocol.pre_label_policy); until it passes, stretch starts are shown without a guess. Never shown: an identity taken from a chain of the system under test; any face cue or headshot; a jersey number guess shown before GS-VIS-05 has measured the read rate.

**Time.** 7.89 h of active time; mean 0.1953 s per label (he confirms tracks and encounters, not frames: 28,386 s of work items over 145,350 grid player-frames; calc: the work items below; every rate in them is assumed until the pilot).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| stretch starts | 3,000 | 4 | the ten players at the start of each main-camera stretch: 6 games x 50 stretches x 10 | one roster pick per player, mostly a confirm | assumed: between a point click (2.4 s, published) and his fastest turnover class (9.7 s median). Timed in the pilot |
| encounter checks | 1,800 | 6 | one look per encounter that the two tracks did not trade places: 6 games x 25 min x 12 per live minute | a short strip before and after the encounter with the two tracks coloured | assumed: 12 encounters per live minute is a guess from the harness (36-50 % of player boxes lie inside encounter segments); the pilot counts them and times the check |
| orientation slices | 1,862 | 3 | confirm the slice of each sampled player-frame | one key press on a still with the proposed slice | assumed: a point click costs 2.4 s (published) |

Session work: Unmeasured and large. Published: about 2 h per 30 s of video for full tracks from scratch, which would be 600 h for 150 minutes. With corrected detector boxes it is less; nobody has measured how much. A pilot on the first 2 live minutes of one game times both his items and the session's work before the set is committed.

**Quality.** Agreement: identity: share of re-shown stretch starts and encounter checks with the same player (at least 1). Re-shown blind: 0.05 of the items (blind re-show by the owner: 5 % of all 6,662 work items, which is 333 (gllib.reshow; above the 60 the policy asks). The session labels every stretch start blind as the second rater). Consistency checks: CC-01 five per team, CC-03 numbers on the roster, CC-04 one place per player, CC-09 event order, CC-12 live main camera only.

**Exists already.** none: no identity label exists. Reusable: nothing. The play-by-play lineups are a check (CC-03), not labels.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| dense blocks | drawn | 30 | 30 | 0 | substitution windows inside the 5 blocks per game: min 24 (5 are asked). Crossings (33 per game) are counted once detections exist; a game below 33 takes the next block combination of the same seeded order. Only the main-camera minutes of a block count as exposure, and they are measured when the tracks are verified |
| crossings per block | after detections | None | - | 0 | the tracker's crossing detector counts box overlaps of two players per block; the count decides whether the seeded combination stands |
| orientation slices | after detections | None | - | 0 | the slice of a player-frame is his key on the gold frames (GS-VIS-02); the balanced draw of 266 per slice is made on pose estimates of the dense blocks |
| encounter and chain boundary windows | after detections | None | - | 0 | the frames within 1 s of cuts, chain boundaries and encounters come from the tracker's own chains; truth stays on the hand-verified tracks |

**Unlocks.** G3 (zero wrong locked labels, with its exposure); the coverage target of the identity metric (OD-GL-3); identity_pack acceptance ACC-1 to ACC-10 on film; every player-level number.

<details><summary>Notes of the record</summary>

- Recording standard: none of the six games meets ACC-R1 (720p at 30 fps). A zero on them is a zero for recordings the identity pack says it will not use for player-level numbers. OQ-GL-1 is answered (3 Dec 2026): this set is not started before the jersey and substitution sets have measured the read rate and the lag (to-do TD-01).
- It comes after the jersey set (GS-VIS-05) and the substitution set (GS-STA-08): they measure the legible-read rate, the repeat-misread rate and the substitution lag for a few hours, and decide whether this set is worth its cost on these recordings.
- Truth is never interpolated along a chain of the system, only along a track he has verified (identity_pack:gold_sample).
- A 2 Hz grid at 30 fps: the grid frame is every 15th frame. Inside the windows truth is on every frame.
- Flaw found in the pack's sample: 20 crossings per game give 120, fewer than the 188 that R-ID-06 needs. The sampler asks 33 (198 in all: 188 after an excluded share of 5 %).
- The 25 track clips of GS-VIS-10 lie inside the dense blocks of the core games and are labelled first (order 3). This set takes their tracks as they are: 250 stretch starts and 150 encounter checks of the items below are then already done (core budget overlap credit OC-2, 0.53 h).

</details>

### GS-VIS-05 Jersey numbers and the readable share

Gate or phase G3; unit track; order 6; minimum schedule: yes; labeller: owner. Serves: R-ID-04, R-ID-05, R-DT-18, identity_pack:OQ-3.

**One label.** One player followed by eye through one 6 s window of main-camera play. The label is his true number, the stretches of the window in which a person can read that number on the single frame (each marked full or partial, front or back), and his height in pixels. No system is needed to get the first answer: the share of frames with a readable number, the readable stretches per visible second and the share of 6 s windows with none come from the labels alone. They are the first of the three identity inputs that must be measured before any tuning, and they decide whether the dense identity set is worth its cost on the recordings we have.

**How many and why.** 755 labels in 755 clusters. Cluster unit: window: one player for 6 s. Windows are at least 10 s apart, so no two share a clip. Intra-cluster correlation 0.5 (would apply to two windows of one clip; the draw allows none; assumed: core statistics.params.icc_same_clip; with one window per cluster it does not enter the size). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| read rate windows | windows for the readable share at each of the two resolutions; labelled first | 386 | 386 | - | `half_width_plan(p=0.5, half_width=0.07, strata=2)` | a share near one half known to 7 points, twice |
| gate top up windows | further windows on the core games, so that the tracks with a voted number reach the 337 of R-ID-04 | 369 | - | - | `census(count_per_cluster=123, clusters=3)` | 562 core windows in all (337 / 0.6), less the 193 of the first part. Re-sized as 337 / s - 193 once the first part has measured s |

Per stratum: read rate windows: 193 on the core games (64 per game) and 193 on the 1080p replay; gate top up windows: 123 more per core game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| tracks with a voted number | R-ID-04 | `plan(target=0.97, tolerance=0.03)` | 337 | 0.6 x 562 = 337 at the assumed share |

Numbers the requirements name, examined:

- **tracks longer than 2 s (no n in the row)** (R-ID-04): The first part alone gives about 116 voted tracks on the core games: a tolerance of 5.6 points, too wide for the gate. The top-up brings it to 3.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| readable share and the other read-rate inputs | identity_pack:OQ-3 | from the labels alone: share of in-view frames with a readable number, readable stretches per visible second, share of 6 s windows with none; per resolution. With a number reader run on the same windows: error per read, truncated reads, and how often the next read repeats the same wrong number as a function of the gap Result reads: the share of windows with a readable number known to 7 points at each resolution. | `reported` | read rate windows |
| track-level number | R-ID-04 | share of system tracks longer than 2 s that overlap a window and carry a voted number, whose number is the true one; the share of tracks with no vote beside it; accuracy per crop by legibility class Result reads: target 0.97, threshold 0.94: needs 337 tracks with a vote. At an assumed 0.6 of windows with a readable number that is 562 windows on the core games. | `share_gate` | gate top up windows |
| readable-size curve | R-ID-05 | accuracy of single reads against player height in pixels, in five height bands, and the height at which it reaches 0.90 Result reads: about 90 readable windows per band: each band known to 6 points near 0.90. The 1080p replay stretches the curve to 1.5 times the height. | `reported` | read rate windows |
| accuracy per font | R-DT-18 | the track-level share per kit font: six team kits on the core games and two on the replay | `reported` | gate top up windows |

</details>

**Strata.** recording: core 720p30 0.744, source tier replay 1080p 0.256; team: home 0.5, away 0.5; time block: first half early 0.25, first half late 0.25, second half early 0.375, last five minutes 0.125.

**Sampling.** Anchor stills are drawn like gold frames (uniform over in-period seconds, main camera, at least 10 s apart). For each the sampler draws a team and a rank k; the player is the k-th on-court player of that team from the left of the still. That is a random player, chosen without a box and without knowing who he is. The owner follows him for 6 s; if the camera cuts away the window ends there and its length is stored. He may scrub outside the window to learn who the player is, but only the window is labelled. First part: 193 windows on the three core games and 193 on the tournament replay that is not the hold game (the only 1080p source). Second part: 369 more on the core games.

**Left out.** close-ups and replays: a number read there is not a read on a tracked chain; windows in which he cannot say who the player is even after scrubbing: counted per stratum, not labelled; the hold game G04.

**Pre-label.** Allowed. By: session: cuts the windows and offers the ten numbers on the court from the play-by-play lineup as a pick list. Why: a pick list is not a guess; it removes typing errors and lets CC-03 run at entry. Condition: no value is pre-filled. A number guess may be shown only after this set has measured the readable share and a blind pilot of at least 30 windows reaches 0.90 (protocol.pre_label_policy). Never shown: a number from the reader under test; any face cue.

**Time.** 6.29 h of active time; mean 30 s per label (find the player 5 s, watch 6 s at half speed with a held key 12 s, number 3 s, two height clicks 3.3 s, side and legibility keys 3 s, save; assumed: his turnover item took 27.5 s for one decision on a clip of similar length (core budget.params.owner_s_turnover_item). Timed on the first 30 windows).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| windows | 755 | 30 | one followed player per window | as seconds_per_label | assumed: timed on the first 30 windows |

- hours first step: 3.22 h (the 386 read-rate windows alone: they answer OQ-GL-1)

**Quality.** Agreement: reading: share of re-shown windows with the same number (at least 0.995); class: Cohen's kappa of "the window has a readable stretch" between the two passes; the difference in readable frames is printed (at least 0.8). Re-shown blind: 0.08 of the items (60 re-shown windows of 755 (5 % would be 38)). Consistency checks: CC-03 numbers on the roster, CC-12 live main camera only.

**Exists already.** none: no jersey label exists. Reusable: the play-by-play lineups, as pick list and check.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| read rate windows core | drawn | 287 | 287 | 0 |  |
| read rate windows source tier | drawn over the recording | 99 | 99 | 0 | the replay has no clock map yet: anchors are drawn over the whole recording, twice the count, and a still outside a period is rejected with one key |

**Unlocks.** the decision on the dense identity set (OQ-GL-1); the cue profile of the identity harness (identity_pack OQ-3); G3: track number.

<details><summary>Notes of the record</summary>

- Order 7 means the first part (3.2 h). The top-up (3.1 h) waits for the decision on GS-VIS-04: if that set is labelled, every one of its tracks carries the true number and R-ID-04 is read there on thousands of tracks. The top-up is then dropped.
- Readable by a person is an upper bound for a reader. If he can read the number on 20 % of frames, no reader reaches the 0.4 reads per visible second the good harness profile assumes.
- The 1080p replay is the source-tier game G17 (core game_pool.roles).
- Published for comparison only: about 6 % of hockey crops were legible. Ours is unmeasured.

</details>

### GS-VIS-06 Appearance card items

Gate or phase P1; unit item; order 33; minimum schedule: no; labeller: owner. Serves: R-ID-16.

**One label.** One clothing item of one player in one game, as the appearance card stores it: shoe colour, headband, tights. The row still asks for protective equipment. The identity pack dropped that on the owner's word (health-adjacent, not an identity cue), and this pack labels no health cue. So the set covers the three clothing fields only, and it is the first candidate to be cut.

**How many and why.** 149 labels in 50 clusters. Cluster unit: player-game: the three items of one card. Intra-cluster correlation 0.2 (the three items of one card are read from the same sightings; assumed: the value of icc_same_frame; measured when the set is labelled). Cluster size 3, design effect 1.4.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| card items | three clothing items for each sampled player-game | 149 | 50 | class | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=3)` |  |

Per stratum: card items: about 17 player-games per core game, three items each.

<details><summary>Tests, derived sizes and examined numbers</summary>

Numbers the requirements name, examined:

- **100 labelled player-games** (R-ID-16): 100 player-games are twice what the test needs at the class tolerance, and more than three games hold (about 57 players with minutes). 50 are enough.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| card items against the labels | R-ID-16 | share of card items whose stored value equals the label Result reads: target 0.85, threshold 0.75: 149 items on 50 player-games. | `share_gate` | card items |

</details>

**Strata.** game: G01 0.34, G02 0.33, G03 0.33; team: home 0.5, away 0.5.

**Sampling.** Player-games of the core games: every player with at least 2 minutes in the box score is a unit; 50 are drawn, balanced by team.

**Left out.** protective equipment of any kind (tape, braces, wraps, sleeves, masks, goggles): never labelled; arm sleeves, until the open question of the identity pack is answered; the hold game G04.

**Pre-label.** Allowed. By: session: picks a clear main-camera still of the player; no value is filled in. Why: finding a still is clerical; the value is his. Condition: no value is pre-filled; a value guess opens only after a blind pilot of at least 30 items at 0.90. Never shown: any health-adjacent item.

**Time.** 0.21 h of active time; mean 5.03 s per label (750 s over 149 items; calc: the work item below).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| player-games | 50 | 15 | three keys on one still per player-game | a look and three keys | assumed: timed when the set opens |

**Quality.** Agreement: class: Cohen's kappa per item between the first label and the blind re-show (at least 0.75). Re-shown blind: 0.4 of the items (60 re-shown items of 149: the policy floor). Consistency checks: CC-03 numbers on the roster.

**Exists already.** none. Reusable: the box score for the list of player-games.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| items | derived | 149 | - | 0 | dropped by the owner on 3 Dec 2026 (OQ-V4); the record is kept until the requirement row is removed |

**Unlocks.** R-ID-16, in the part that survived the owner's decision.

<details><summary>Notes of the record</summary>

- Recommended: cut this set. The identity pack records R-ID-16 as dropped (owner, 11 Nov 2026) and the row contradicts itself in the live text. If the keeper removes or rewrites the row, the set leaves the index and nothing is lost: its other two tests (field present, no reader outside identity) need no label.
- It is last in the vision order and outside the minimum schedule. No hour is spent on it before the row is settled.

</details>

### GS-VIS-07 Ball on sampled frames

Gate or phase G4; unit frame; order 11; minimum schedule: yes; labeller: owner. Serves: R-BL-01, R-BL-02, R-BL-03.

**One label.** The ball on one still: whether it can be seen, where its centre is, who holds it and what state it is in. The stills are the first 392 gold frames, so each one already has its players marked. He looks at a strip of 2 s around the still, because a state (passed, loose) cannot be read from one frame.

**How many and why.** 392 labels in 392 clusters. Cluster unit: frame: stills are at least 5 s apart. Intra-cluster correlation 0.5 (would apply to two stills of one clip; the list has one; assumed: core statistics.params.icc_same_clip; two stills of one possession are checked on the first batch (OQ-GL-9)). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| visible ball frames | stills on which the ball can be seen | 294 | 294 | gate | `plan(target=0.9, tolerance=0.05)` |  |
| frames without visible ball | the stills met on the way, on which the ball is hidden or out of frame; they carry state and holder too | 98 | - | - | `census(count_per_cluster=98, clusters=1)` | he goes down the list until 294 visible balls are reached; at an assumed visible share of 0.75 that is 392 stills. The share is printed after the first 100 |

Per stratum: visible ball frames: 98 per game; frames without visible ball: about 33 per game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| holder | R-BL-02 | `plan(target=0.95, tolerance=0.05)` | 188 | about 235 controlled stills (0.6 of 392, assumed) |
| state | R-BL-03 | `plan(target=0.93, tolerance=0.05)` | 235 | 392 stills |

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| ball recall | R-BL-01 | share of stills with a visible ball on which a detection is right Result reads: target 0.90, threshold 0.85: 294 stills with a visible ball. | `share_gate` | visible ball frames |
| ball precision | R-BL-01 | share of ball detections on all 392 stills that are right Result reads: target 0.95, threshold 0.90: needs 188 detections. | `share_gate` | visible ball frames |
| holder | R-BL-02 | share of controlled stills on which the system's holder is the player at the holder click Result reads: target 0.95, threshold 0.90: needs 188 controlled stills; about 235 are expected. Whether the holder also carries the right name is the identity gate, not this one. | `share_gate` | visible ball frames |
| ball state | R-BL-03 | share of stills with the right state, pooled; per state from the flights of GS-VIS-08 and the control intervals of GS-STA-04 Result reads: target 0.93, threshold 0.88: needs 235 stills; all 392 carry a state. | `share_gate` | visible ball frames |

</details>

**Strata.** game: G01 0.334, G02 0.333, G03 0.333; play phase: half court 0.69, transition window 0.11, shot and rebound window 0.15, restart set up 0.05.

**Sampling.** The first 392 gold frames, in list order: the same uniform draw as GS-VIS-01, so the pooled shares need no weights. The rare states (passed, shot, loose) are too few in a uniform sample for a figure of their own: 392 stills hold about 30 passes in flight and 12 shots (assumed shares of 8 % and 3 %). Their per-state figures are read on frames inside the labelled flights of GS-VIS-08 and the loose-ball intervals of GS-STA-04.

**Left out.** replay, slow-motion and non-main-camera stills; timeouts and intermissions; the hold game G04.

**Pre-label.** Allowed. By: session: none until the pilot; the still and its 2 s strip are prepared. Why: a state guess from a strip has not been measured against his. Condition: a blind pilot of at least 30 stills with the state right on 0.90 (protocol.pre_label_policy); the ball centre is never pre-filled. Never shown: a ball position from the detector under test.

**Time.** 1.31 h of active time; mean 12 s per label (strip 5 s, visibility key 1 s, ball click 2.4 s, state key 2 s, holder click 1.6 s; assumed: a point click costs 2.4 s (published, Bearman et al. 2016); the rest is timed on the first 30 stills).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| ball stills | 392 | 12 | visibility, centre, state and holder on one still | as seconds_per_label | assumed: timed on the first 30 stills |

**Quality.** Agreement: class: Cohen's kappa of the ball state between the first label and the blind re-show (at least 0.8); point: median distance between the two ball clicks, in metres at the ball (at most 0.1). Re-shown blind: 0.153 of the items (60 re-shown stills of 392 (5 % would be 20)). Consistency checks: CC-02 one ball, CC-07 legal transitions, CC-12 live main camera only.

**Exists already.** none. Reusable: the gold frames with their player marks; the flights of GS-VIS-08; the control intervals of GS-STA-04 as a cross-check of state.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| gold frames prefix | derived | 392 | 392 | 0 | the first 392 stills of the gold-frame list |

**Unlocks.** G4: ball recall, precision, holder and state.

<details><summary>Notes of the record</summary>

- Labelled in one sitting with GS-VIS-08. A still that falls inside a labelled flight must agree with it; a difference goes back to him (CC-09 of that set).
- A ball of 0.24 m is about 8 to 14 pixels wide on these 720p recordings. A click is the honest label; a box would pretend to more.
- The size check of R-BL-01 (reject heads and shoes) is a property of the detector. Precision on these stills is where it shows.

</details>

### GS-VIS-08 Ball event times, touches and rim contact

Gate or phase G4; unit event; order 12; minimum schedule: yes; labeller: owner. Serves: R-BL-04, R-BL-06, R-BL-08, R-EV-04, R-PL-07, R-PL-19.

**One label.** Two kinds of item, each marked by stepping frames. A touch item is one player's touch of the ball: the frame the pass to him leaves the passer, the frame he catches it, how many times he dribbles, with which hand, and the frame the ball leaves him again (pass, shot or turnover). A shot item is one field-goal try: the release frame and, for a miss, what the ball hit. One touch item gives a pass start, a catch, a touch time and a dribble count at once. On 86 of the shot items that are jump shots four more frames are marked, the key moments the movement fingerprint reads: the dip, the set point, the take-off and the landing. On 30 of those the twelve joints of the shooter are clicked at the release, so that the error of the pose model can be stated.

**How many and why.** 588 labels in 588 clusters. Cluster unit: possession: one touch item per sampled possession; shots are their own draw. Intra-cluster correlation 0.2 (would apply to two items of one possession; the draw takes one per type; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| touches | touch items, one per sampled possession | 294 | 294 | gate | `plan(target=0.9, tolerance=0.05)` |  |
| shots | field-goal tries drawn from the play-by-play shot rows | 294 | 294 | gate | `plan(target=0.9, tolerance=0.05)` |  |
| jump shot key moments | jump shots among the shot items with the dip, the set point, the take-off and the landing marked beside the release | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` | a 0.90 share at the class tolerance; the same 86 carry the jump recall and the flight time of R-PL-19 |
| release body points | the twelve joints of the shooter at the release frame, on 30 of the jump shots | 360 | 30 | - | `census(count_per_cluster=12, clusters=30)` | assumed: 30 shots, the smallest sample the pack takes for an agreement figure; grown if the first reading is used for more than a report |

Per stratum: touches: 98 per game: 250 that begin with a pass and 44 that begin with a rebound, a steal, a hand-off or a throw-in; shots: 98 per game; jump shot key moments: the first 86 jump shots of the shot items in seeded order; release body points: the first 30 of those, twelve joints each.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| release time | R-PL-07 | `plan(target=0.9, tolerance=0.1)` | 86 | 294 shot items |
| touch time | R-EV-04 | `plan(target=0.9, tolerance=0.1)` | 86 | 294 touches |
| rim contact | R-BL-08 | `plan(target=0.85, tolerance=0.1)` | 106 | about 162 misses (0.55 of 294, from the box scores) |

Numbers the requirements name, examined:

- **300 labelled events per type** (R-BL-04): About right: 300 support a tolerance of 4.7 points and the plan asks 294. Read as a bound at 0.85, not as "90 % observed", which a system exactly at 90 % meets in 55 % of runs.
- **200 labelled misses** (R-BL-08): Three games hold about 200 misses in all, so the row asks a census. 106 are enough at the class tolerance; the 162 that come with the shot sample support 7.7 points.
- **200 labelled jumps; 100 shots** (R-PL-19, R-PL-07): 86 marked jump shots carry the 90 % rows at the class tolerance; 200 would support 6.3 points. The 100 shots of R-PL-07 are met by the 294 release frames this set marks anyway.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| pass start and catch times | R-BL-04 | per event type, share of system times within 2 frames of the hand frame; the share within 0.1 s (the G4 gate table) beside it Result reads: target 0.90, threshold 0.85: 294 per type. Catches: 250 from touches that begin with a pass and 44 next catches. Pass starts: about 465. | `share_gate` | touches |
| shot release times | R-BL-04 | share of release times within 2 frames of the hand frame | `share_gate` | shots |
| dribble count | R-BL-06 | share of touches whose dribble count is within 1 of the label Result reads: target 0.90, threshold 0.85: 294 touches. | `share_gate` | touches |
| touch time | R-EV-04 | share of touches whose time from catch to release is within 0.2 s of the label; hand as an agreement share; touches per possession against the labelled count on the sampled possessions Result reads: target 0.90 at the class tolerance: needs 86; 294 exist. | `share_gate` | touches |
| rim contact | R-BL-08 | share of missed shots with the right contact class Result reads: target 0.85, threshold 0.75: needs 106 misses; about 162 of the 294 shots miss. | `share_gate` | shots |
| release time for the shot physics row | R-PL-07 | share of shots whose release time is within 0.05 s of the hand frame. At 30 frames per second that is 1.5 frames, so it is read as within 1 frame, and the label itself must agree with its re-show to 1 frame Result reads: target 0.90 at the class tolerance: needs 86; 294 exist (the row names 100). Release height, arc and entry angle in 3-D are the part of the row that film cannot label (core traceability.partly_served). | `share_gate` | shots |
| jumps of the shooter | R-PL-19 | recall: share of marked jumps (take-off to landing of a jump shot) that the system stores as a jump; flight time: share within 2 frames of the marked take-off-to-landing time; precision on the shooter's own track inside the clip, where every jump he makes is marked Result reads: target 0.90 at the class tolerance: needs 86 jumps (the row names 200). Jumps that are not shots are not marked, so precision is read on the shooter inside his clip only. Jump height is the part of the row that film cannot label. | `share_gate` | jump shot key moments |
| key moments of the jump shot | build layer L6 (no requirement row yet) | per moment (dip, set point, take-off, landing), share of system frames within 2 frames of the hand frame; the timings between moments (dip to release, take-off to release) as differences in frames Result reads: no requirement row names a target (follow-up FU-33). Sized for a 0.90 share at the class tolerance: 86 jump shots. This is what lets the movement fingerprint say how often its key-moment detector is right. | `share_gate` | jump shot key moments |
| pose points at the release | build layer L6 (no requirement row yet) | distance between each clicked joint and the pose model's joint at the release frame, in torso lengths of the shooter: median and 90th percentile per joint Result reads: 30 shots, up to twelve joints each. A first reading of the pose error that bounds every fingerprint feature stated in torso units; no gate. | `reported` | release body points |

</details>

**Strata.** game: G01 0.334, G02 0.333, G03 0.333; touch start: pass 0.85, rebound steal or throw in 0.15; shot result: make 0.45, miss 0.55.

**Sampling.** Touches: a possession is drawn from the play-by-play cut, then a rank k; the item is the k-th touch of the possession. 85 % of the items are touches that begin with a pass and 15 % are first touches (rebound, steal, throw-in), which is about their share in play and keeps the long dribbles of first touches in the sample. On 44 items, drawn at random among those that end in a pass, the catch of that pass is marked too, so that catches reach 294. Shots: drawn from the play-by-play shot rows of the core games, with makes and misses in their natural share. The play-by-play clock and the clock map place the clip; the frames are his. Key moments: the first 86 jump shots among the shot items, in a seeded order of their own; the first 30 of them get the body points.

**Left out.** free throws: no pass, no dribble, a fixed release spot; events seen only in a replay; tips and deflections that nobody controls: they are loose-ball events of GS-TAC-05; jumps that are not shots (rebounds, blocks): not marked; any point of the head or the face; the hold game G04.

**Pre-label.** Allowed. By: session: cuts the clip from the play-by-play row and the clock map (a machine reading); no frame is proposed. Why: the clip window is clerical. A proposed frame would pull his mark toward it, and K07 asks a hand label good to 1 frame. Condition: no frame is pre-filled. Frame proposals open only after a blind pilot of at least 30 events with 0.90 within 1 frame of his. Never shown: an event time from the tracker under test.

**Time.** 5.11 h of active time; mean 31.3 s per label (18,404 s of work items over 588 items; calc: the work items below).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| touch items | 294 | 37 | watch 6 s; three frame marks at 8 s; dribble count 4 s; hand, kind and player 3 s | three stepped marks dominate | assumed: his hard turnover items took 42.7 s (core budget.params.owner_s_turnover_hard_item); a stepped mark is assumed at 8 s and timed on the first 30 items |
| next catches | 44 | 8 | one more frame mark | one stepped mark | assumed: timed on the first 30 items |
| shot items | 294 | 13 | watch 4 s; release mark 8 s; contact key on misses | one stepped mark and one key | assumed: his median gap between turnover saves is 13.6 s |
| jump-shot key moments | 86 | 32 | on a jump shot that is already open: step to the dip, the set point, the take-off and the landing | four stepped marks | assumed: a stepped mark is put at 8 s above; timed on the first 10 |
| body points at the release | 30 | 20 | twelve joints clicked on the release frame, or keyed not visible | 2.4 s for the first click and 0.9 s for each further one is 12.3 s; a zoom and the hidden joints add the rest | published: Bearman et al. 2016 for the clicks (core budget.params.published_point_s); the rest assumed |

- hours split: gate parts 4.18, other parts 0.93 (G4 reads the touch and shot items; the key moments and the body points serve the movement fingerprint (L6) and R-PL-19)

**Quality.** Agreement: time: share of re-shown marks within 2 frames of the first mark; the share within 1 frame beside it (at least 0.95); count: share of re-shown touches with the same dribble count (at least 0.95); class: Cohen's kappa of the rim contact class (at least 0.8). Re-shown blind: 0.204 of the items (60 re-shown items per kind (120 of 588): time labels need their own re-show sample. A re-shown jump shot is marked again in all its moments). Consistency checks: CC-09 event order, CC-10 official counts, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. Reusable: the play-by-play shot rows as the shot frame; the possession cut; the clock maps.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| touch possessions | drawn | 294 | 294 | 0 | one touch per possession: the first touch for 15 % of the items, else the k-th touch (k = 2 to 4; a shorter possession gives its last touch) |
| shots | drawn | 294 | 294 | 0 |  |
| jump shot key moments | derived | 86 | 86 | 0 | the first 86 jump shots, in seeded order, among the 294 shot items of this set (197 of them are jump shots); the first 30 of these also get the body points at the release |

**Unlocks.** G4: event times and dribble count; the touch record of R-EV-04; per-state ball figures for passes and shots in flight (GS-VIS-07); the key moments of the jump shot (milestone M6) and the jump and release rows of the measurement lab.

<details><summary>Notes of the record</summary>

- The row says 2 frames (0.067 s at 30 fps); the G4 gate table says 0.1 s (3 frames). The gate reads the row; both shares are printed.
- The make frame of a made shot is GS-STA-03. This set marks the release only, so a made shot of both sets gives release and make from two independent marks.
- The release frame is one anchor for every pack: the first frame on which the ball is separated from the hands, as config/named_spots.yaml defines t_rel. Pack 0.1.0 said "the last frame a hand is on the ball", one frame earlier.
- Movement fingerprint (docs/build/MISSION.md): the features are read at the dip, the set point, the release and the landing. The definitions of dip and set point are this pack's and wait for his confirmation in the guide. Repeatability (M4) needs no label; it needs the same shooter in several games, which the six identity games give once identity is locked (results/gold_test/sampler.json counts the shooters with 10, 20 and 30 jump shots).
- A hand mark must itself be good to 1 frame (K07). If fewer than 95 % of re-shown marks fall within 2 frames, the event type is paused and its rule in the guide is tightened.
- Full ball timelines of whole possessions were weighed and dropped: about 160 s per possession, 13 h for 300. Sampling one touch per possession serves the same rows for 3 h.

</details>

### GS-VIS-09 Floor points and court mapping error

Gate or phase G8; unit point; order 1; minimum schedule: yes; labeller: owner. Serves: R-CG-03, R-CG-04, R-CG-08, R-DT-20, R-DT-23, R-PS-02, R-CC-09, R-VI-22, identity_pack:ACC-R2, named_spots:floor_error.

**One label.** Clicked points on a still. First, six painted court landmarks, each with its name: their true place on the court is known from the court file, so they give the mapping error of that frame with no further truth. Second, the ground point of every on-court player: mapped through the six landmarks it is the player's true floor position, to about 0.1 m. The frames are the first 294 gold frames. On the same stills the two edges of every rim in view are clicked: the build scores the rim as a detection class and nothing else in gold marks it in the image. Three small parts serve single rows: which feet are on the floor, the head coach's ground point, and a hand estimate of where each secondary camera stands.

**How many and why.** 5,255 labels in 294 clusters. Cluster unit: frame: all points of one still share one camera pose. Intra-cluster correlation 0.2 (ten ground points of one frame share the mapping error and differ by place and pose; assumed: core statistics.params.icc_same_frame; measured on the first batch (OQ-GL-9)). Cluster size 10, design effect 2.8.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| landmark points | six named landmarks on each of 294 frames | 1,764 | 294 | gate | `plan(target=0.9, tolerance=0.05, icc=1, cluster_size=6)` |  |
| foot points | ground point of every on-court player on the same 294 frames | 2,940 | 294 | - | `census(count_per_cluster=10, clusters=294)` | all ten, not a few: it costs 10.5 s a frame, needs no rule for choosing players, and gives the pairs per game that ACC-R2 reads |
| rim marks | the rim in the image: one mark (two edge clicks) per still, or the key that no rim is in view | 294 | 294 | - | `census(count_per_cluster=1, clusters=294)` | every still of the floor-point pass; 188 would do for a 0.95 share at the gate tolerance, and the stills are open anyway |
| grounded feet | left and right foot on the floor or not, for two random players on 57 frames | 226 | 57 | - | `half_width_plan(p=0.9, half_width=0.05, icc=0.2, cluster_size=4)` |  |
| coach points | ground point of a head coach in view | 156 | 156 | class | `plan(target=0.5, tolerance=0.1)` |  |
| coach box clips | clips of 5 s labelled in or out of the coaching box | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| secondary cameras | a hand estimate of the centre of each secondary camera of the three core venues | 15 | - | - | `census(count_per_cluster=5, clusters=3)` | assumed five cameras per venue; the count found is reported |

Per stratum: landmark points: 98 frames per game, six landmarks each; foot points: 980 per game; grounded feet: 19 frames per game, two players each; coach points: 52 per game; coach box clips: 29 per game; secondary cameras: about 5 per core venue.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| median limit at the policy tolerance | R-CG-03 | `plan(target=0.5, tolerance=0.05)` | 616 | 294 frames (OQ-V3) |
| coverage per zone | R-CG-08 | `half_width_plan(p=0.68, half_width=0.08, icc=0.2, cluster_size=2, strata=5)` | 770 | 2,940 ground points, unevenly spread over the zones |

Numbers the requirements name, examined:

- **>= 200 frames, >= 3 arenas** (R-CG-03 and the gold-v1 definition): 200 frames support 6.3 points on the 90th-percentile limit and 8.8 on the median. 294 meet the policy for the 90th percentile. Per arena (98 frames) the figure is reported with its interval, not gated.
- **50 frames and 100 clips** (R-CC-09): 50 points cannot tell a median of 0.50 m from one far above it: 156 are asked. 100 clips are a few more than the 86 the class tolerance needs.
- **>= 90 % of cameras** (R-VI-22): reported as x of 15; no verdict

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| mapping error | R-CG-03 | per frame, the median distance in metres between the system's court position of the six clicked landmarks and their true position; then the share of frames at or below 0.60 m (the 90th-percentile limit) and at or below 0.30 m (the median limit); per arena beside it Result reads: 90th percentile: share at or above 0.90, threshold 0.85, 294 frames. Median: share at or above 0.50; 294 frames support a tolerance of 7.2 points, not the 5 of the policy (616 frames). | `percentile_gate` | landmark points |
| foot-point error | R-CG-04, R-PS-02 | distance between the system's floor position of a player and his hand ground point: share at or below 0.60 m and at or below 0.30 m, pooled, per camera pose and per court zone; the airborne flag against the label Result reads: needs 824 ground points; 2,940 exist. Snapshot positions (R-PS-02) are these positions at other instants: the midcourt_pan frames are the hard case they share. | `percentile_gate` | foot points |
| stated uncertainty covers the truth | R-CG-08, R-DT-20, R-DT-23 | per court zone, the share of hand ground points inside the stated 68 % interval (the rows ask 60 to 76 %) and inside the 95 % region (90 to 98 %) Result reads: a share near 0.68 known to 8 points per zone needs 154 points per zone; the backcourt zone will be short and says so. | `reported` | foot points |
| pairwise position noise | identity_pack:ACC-R2 | per game, the error of the distance between two players of one frame (five disjoint nearest pairs per frame): its spread, and the share of pairs within 0.30 m, which is 0.68 when the spread is 0.30 m Result reads: 490 pairs per game are 272 effective: a tolerance of 7.1 points on the 0.68. | `percentile_gate` | foot points |
| grounded foot and floor error by named spot | named_spots:floor_error | accuracy of the grounded-foot classifier against the two foot keys; foot-point error per named-spot region, which sets the capture radii on film | `reported` | grounded feet |
| coach position | R-CC-09 | share of coach ground points within 0.50 m (the row asks the median) | `percentile_gate` | coach points |
| coach in or out of the box | R-CC-09 | share of clips whose in-or-out label agrees | `share_gate` | coach box clips |
| secondary camera centres | R-VI-22 | registered cameras whose centre lies within 2.0 m of the hand estimate: x of 15, with the exact interval Result reads: 15 cameras cannot carry a 90 % gate: even 15 of 15 bounds the share at 82 %. | `reported` | secondary cameras |
| rim found in the image | build layer L2 (no requirement row yet) | recall: share of marked rims that a detection of class rim covers (its box holds the marked centre and its width is within a factor of two of the marked width); precision: share of rim detections on the 294 stills that cover a marked rim Result reads: no requirement row names a target (follow-up FU-32). At 0.95 with the gate tolerance 188 rims are needed; the 294 stills hold about one each. Stills with no rim in view give the false-detection count. | `share_gate` | rim marks |

</details>

**Strata.** game: G01 0.334, G02 0.333, G03 0.333; camera pose: half court left 0.38, half court right 0.38, midcourt pan 0.16, tight zoom 0.08.

**Sampling.** The first 294 gold frames: 98 per core game, so three arenas, uniform over in-period time and at least 5 s apart, which makes every frame its own camera pose. The pose shares above are what the draw is expected to give (assumed); he keys the pose per frame and a pose with fewer than 30 frames is topped up from the 4 s after defensive rebounds and steals, with the probability stored. He clicks the six landmarks the tool asks for, in the order it asks: the six that are in view and farthest apart. A frame with fewer than six landmarks in view is kept with the ones it has (at least four) and marked. Grounded feet: 57 frames down the list, two players picked at random by the tool among the clicked ones. Coach points: gold frames in list order on which a head coach stands in view, until 156. Coach clips: 86 clips of 5 s drawn uniformly over live play in which a head coach is in view. Cameras: every secondary camera the three core venues show.

**Left out.** replay, slow-motion and non-main-camera stills; landmarks hidden by a player or a graphic: never guessed; frames whose six landmarks do not fit one plane to 0.10 m: quarantined and counted; the hold game G04.

**Pre-label.** Allowed. By: session: none; the tool asks for landmarks by name. Why: no landmark pre-label has been measured, and a landmark taken from the mapping under test would make the test circular. Condition: no point is pre-filled. Proposed landmarks open only after a blind pilot of at least 30 frames with a median distance to his clicks of 0.10 m or less. Never shown: a landmark or a ground point from the court mapping or the detector under test.

**Time.** 3.56 h of active time; mean 2.439 s per label (12,816 s of work items over 5,255 marks; calc: the work items below).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| landmark frames | 294 | 18 | six named clicks per frame | 3 s per named landmark: a click and a look at which one the tool asks for | assumed: above the published 2.4 s first and 0.9 s further click (Bearman et al. 2016) because each landmark has a name; timed on the first 20 frames |
| ground points | 294 | 10.5 | ten clicks per frame with the airborne key where needed | 2.4 s first click and 0.9 s for each further one | published: Bearman et al. 2016 (core budget.params.published_point_s) |
| grounded feet | 226 | 1.5 | one key per foot | a key on a zoomed crop | assumed: timed on the first batch |
| rim marks | 294 | 3.3 | the count of rims in view, then two clicks per rim: its left and its right edge | 2.4 s for the first click and 0.9 s for the second, on a still that is already open | published: Bearman et al. 2016 (core budget.params.published_point_s) |
| coach points | 156 | 3 | one click and a team key | one point click on a frame that is already open | assumed: a head coach is in view on at least 53 % of the frames; if not, the extra frames need landmarks at 18 s each |
| coach clips | 86 | 10 | one key after a 5 s clip | a clip and a key | measured: his median gap between turnover saves, 13.6 s for a harder decision (core protocol.review_windows) |
| secondary cameras | 15 | 120 | mark the camera on the venue plan from three stills | a worksheet per camera with stills and the seating chart side by side | assumed: no timing exists |

- hours gate parts: 2.69 h (landmarks, ground points, grounded feet and the rim: what G8 and the L1 and L2 numbers of the build need. The coach and camera parts serve two Should rows of later phases and can wait)

**Quality.** Agreement: point: median distance in metres on the court between the first click and the re-click of the same landmark or player (at most 0.1 m); class: Cohen's kappa of the foot keys and of the in-or-out label (at least 0.8). Re-shown blind: 0.204 of the items (60 re-clicked frames of 294 (5 % would be 15): a point agreement of 0.10 m needs its own sample). Consistency checks: CC-01 five per team, CC-08 named-spot membership, CC-12 live main camera only.

**Exists already.** none: no floor point exists. Reusable: config/court_ncaa_men.yaml gives every landmark its coordinates.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| gold frames prefix | derived | 294 | 294 | 0 | the first 294 stills of the gold-frame list |

**Unlocks.** G8: mapping error (L1 of the build); the rim as a detection class (L2); every row that reads a position in metres; the ground points that GS-VIS-01 reuses on frames 1-294; the film calibration of the named spots (capture radii, grounded foot).

<details><summary>Notes of the record</summary>

- The landmark test needs no hand mapping: the system maps the clicked pixel and the court file says where that landmark is. The hand mapping is used only to place the player ground points.
- If errors scatter evenly in all directions, a 90th percentile of 0.60 m goes with a median of about 0.33 m. The two limits of R-CG-03 are nearly one statement, and the 294 frames test the tighter side of it at the policy tolerance.
- A plane mapping from six clicks ignores lens distortion. That is why truth is taken at the landmarks themselves and why a frame with a residual above 0.10 m is set aside.
- R-PS-02 gets no frames of its own. Whether a snapshot is taken at the right instant is a timing question of GS-TAC-11.

</details>

### GS-VIS-10 Track clips for tracking scores

Gate or phase G8; unit clip; order 3; minimum schedule: yes; labeller: owner. Serves: R-DT-04, R-VA-04, R-DT-08, R-PL-23.

**One label.** A clip is 30 s of main-camera play in which every on-court player has a hand-verified track: a box on each frame and one id from entry to exit, checked through every encounter. Tracking scores are means over such clips, and they are the only L3 truth of the build (track purity, breaks per minute). The 25 clips carry their own tracks: this set does not wait for the dense identity set. They lie inside the dense blocks of the three core games, so that GS-VIS-04, if it is labelled, takes these tracks as they are. Three things are added: a check of box tightness, court landmarks once a second on five clips, for the score that also asks where a player stands, and 49 runs of one player between two painted lines with both crossing frames. A run over a known distance in a marked time is the only speed and distance truth one camera gives.

**How many and why.** 74 labels in 74 clusters. Cluster unit: clip: one score per clip. Intra-cluster correlation 0.5 (frames of one clip are not independent, which is why the clip is the unit and its score one value; assumed: core statistics.params.icc_same_clip; with one score per clip it does not enter the size). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| track clips | clips of 30 s with hand-verified tracks of all ten players | 25 | 25 | - | `mean_plan(sd=0.1, half_width=0.04)` | a mean known to 0.04 if single clips scatter by 0.10 (assumed until the first model run prints the spread) |
| game state clips | clips that also carry court landmarks once a second | 5 | 5 | - | `mean_plan(sd=0.1, half_width=0.09)` |  |
| box audit | key-frame boxes he checks and redraws where they are loose | 188 | 188 | gate | `plan(target=0.95, tolerance=0.05)` | the box agreement the pack asks of gate labels: 0.95 at intersection over union 0.7 |
| line crossings | runs of one player between two painted lines with both crossing frames | 49 | 49 | report | `mean_plan(sd=0.05, half_width=0.014)` | assumed spread of the relative distance error 5 %; the mean known to 1.4 %. R-PL-23 names 50, R-DT-08 names 20 |

Per stratum: track clips: 8, 8 and 9 clips per core game; game state clips: five of the 25, spread over the three games; box audit: 188 key-frame boxes drawn at random over the 25 clips; line crossings: 16 or 17 runs per core game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Numbers the requirements name, examined:

- **50 hand-measured court-line crossings; 20 hand-timed runs** (R-PL-23, R-DT-08): Kept (49 by the plan), and moved here from the timing set in 0.1.1: a run between two painted lines is the only distance and speed truth one camera gives, and the first milestone of the build asks "speed measured". 20 runs fix a speed bias to 0.22 m/s, 49 to 0.14 m/s, if single runs scatter by 0.5 m/s.
- **HOTA >= 0.70 on gold-v1 (no n in the row)** (R-DT-04): 25 clips are 12.5 minutes of play. Zero tracklets with two people in them bound the rate at 0.24 per minute; the real zero claim is the 121 main-camera minutes of GS-VIS-04.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| HOTA | R-DT-04 | HOTA per clip and its mean weighted by inclusion probability; track purity (share of a system track's frames that belong to its main person) and breaks per minute, the L3 numbers of the build; tracklets that hold two people (count, must be 0); fragments per player per 10 minutes Result reads: target 0.70, passes when the lower end of the clip interval is at or above 0.65; 25 clips give a half-width of 0.04 if clip scores scatter by 0.10. | `mean_score` | track clips |
| tracking scores per model version | R-VA-04 | HOTA, IDF1 and identity switches on the 25 clips; GS-HOTA on the five clips with landmarks Result reads: GS-HOTA on five clips is known to 0.09: a first reading, not a gate (G8 asks it reported). | `reported` | game state clips |
| speed on timed runs | R-DT-08 | per run, the system's mean speed over the run minus the painted distance over the marked time: the bias (mean) and the spread (standard deviation) over the runs, each with a bootstrap interval. The row asks a bias of at most 0.3 m/s and a spread of at most 0.5 m/s Result reads: the row names 20 runs: they fix the bias to 0.22 m/s if single runs scatter by 0.5 m/s, 49 fix it to 0.14 m/s. A mark good to 1 frame over a run of 4 s adds 0.02 s, under 1 %. Heading has no hand truth and stays out (core traceability.partly_served). | `reported` | line crossings |
| metres covered | R-PL-23 | relative error of the stored distance over the run against the painted distance, tested as the share within 5 % at or above one half; the mean with a bootstrap interval | `percentile_gate` | line crossings |

</details>

**Strata.** game: G01 0.32, G02 0.32, G03 0.36; clip kind: half court set 0.4, transition 0.3, crowded paint 0.3.

**Sampling.** Clips are drawn inside the seeded dense blocks on G01 to G03, at least 30 s apart, by clip kind: transition clips start at a defensive rebound or a steal of the play-by-play, crowded-paint clips hold a rebound after a shot in the paint, the rest are half-court sets. Hard kinds are over-drawn (0.3 each against about 0.15 in play); each clip stores its probability and the mean is weighted back. Runs: break-like possessions of the core games in seeded order (first action within 8 s of game clock); he picks one player whose run crosses two painted lines in frame, and a possession with no such run is rejected with one key.

**Left out.** clips cut short by a camera cut before 10 s; referees and bench: players only, as the published basketball tracking sets; runs on which a line is hidden or out of frame at the crossing; the hold game G04.

**Pre-label.** Allowed. By: session: boxes and tracks of the 25 clips, proposed from key frames it has stepped through; the roster pick of a track start prefilled from the play-by-play lineup. He verifies every track. No crossing frame of a run is proposed. Why: dense tracks from scratch cost about 2 h of labour per 30 s (published): never his work. He confirms tracks and checks encounters, not frames. Condition: a blind pilot of at least 30 track starts against his own picks at or above 0.90 (protocol.pre_label_policy); until it passes, track starts are shown without a guess. The box audit of this set: at least 0.95 of 188 audited boxes kept as they are; below that every key-frame box of the 25 clips is checked. Never shown: a track or a box from the tracker under test; an identity taken from a chain of the system under test; any face cue.

**Time.** 1.77 h of active time; mean 86.34 s per label (6,389 s of work items over 25 clips and 49 runs; calc: the work items below).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| track starts | 250 | 4 | the ten players at the start of each of the 25 clips: one roster pick per track | one roster pick per player, mostly a confirm | assumed: the rate of the stretch starts of GS-VIS-04; timed on the first clip |
| track encounter checks | 150 | 6 | one look per encounter that the two tracks did not trade places: 12.5 minutes x 12 per live minute | a short strip before and after the encounter with the two tracks coloured | assumed: the rate of the encounter checks of GS-VIS-04; 12 encounters per live minute is a guess from the harness, counted on the first clip |
| box audit | 188 | 3 | look at a key-frame box and redraw it if loose | a look, and a redraw at 7 s on an assumed one box in five | assumed: no measured value; timed on the first clip |
| landmark frames of the game-state clips | 150 | 18 | six named landmarks once a second on five clips of 30 s | as a landmark frame of GS-VIS-09 | assumed: GS-VIS-09 times it first |
| line crossings | 49 | 25 | a run found in a break, two stepped frames, one pick of the two lines | two stepped marks and the finding | assumed: timed on the first 10 |

- hours split: gate parts 1.43, other parts 0.34 (G8 reads the track clips with their audit and landmarks; the runs serve R-DT-08 and R-PL-23 and the speed number of M0)

Session work: Unmeasured. Published: about 2 h per 30 s of video for full tracks from scratch, which would be about 50 h for the 25 clips. With corrected detector boxes it is less; the first clip times both his items and the session's work.

**Quality.** Agreement: box: share of audited boxes with intersection over union at or above 0.7 between the stored box and his (at least 0.95); identity: share of re-shown track starts and encounter checks with the same players (at least 1); time: share of re-marked crossing frames within 2 frames (at least 0.95). Re-shown blind: 0.32 of the items (60 of the 188 audited boxes are shown again, and 60 items across the track checks and the runs (gllib.reshow gives the count for the budget)). Consistency checks: CC-01 five per team, CC-03 numbers on the roster, CC-04 one place per player, CC-09 event order, CC-12 live main camera only.

**Exists already.** none. Reusable: nothing yet. The dense identity set, if labelled, takes the tracks of these clips; the painted distances come from config/court_ncaa_men.yaml.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| track clips | drawn | 25 | 25 | 0 | clip starts inside the seeded dense blocks on the core games, at least 30 s apart. The clips carry their own hand-verified tracks; the dense identity set, if it is labelled, reuses them |
| line crossings | drawn | 49 | 49 | 0 | break-like possessions of the core games (first action within 8 s of game clock): one run of one player between two painted lines per possession, picked by him; a possession with no such run in frame is rejected with one key and the next of the seeded order takes its place |

**Unlocks.** G8: HOTA, and the L3 numbers of the build (track purity, breaks per minute); the tracking scores that every model version prints (R-VA-04); the speed check of M0 and the distance row R-PL-23.

<details><summary>Notes of the record</summary>

- Pack 0.1.0 cut the clips out of the tracks of GS-VIS-04 and gave this set no track work of its own. The owner then put the dense set off (OQ-GL-1), which left L3 with no truth for a reason that has nothing to do with tracking. Since 0.1.1 the clips carry their own tracks (0.53 h of his time) and the dense set reuses them.
- If GS-VIS-04 is labelled, the scores can also be computed on all of its core minutes; the 25 clips are the registered, weighted sample the gate reads.
- GS-HOTA needs a true floor position per frame. Landmarks on all 25 clips would cost 3.75 h; five clips cost 0.75 h and give a first figure. G8 asks the score reported, not passed.
- The clip spread of 0.10 is assumed. If the first run shows 0.15, 25 clips give 0.06 and the set grows to 55.

</details>

### GS-VIS-11 Camera shot type, replays and stat graphics

Gate or phase P1; unit interval; order 17; minimum schedule: no; labeller: owner. Serves: R-VI-03, R-VI-04, R-VI-19, R-VI-21, R-SR-10, live_state:shot_type_decision_time.

**One label.** Three kinds of label about what the broadcast shows. A frame label: the shot type of one sampled instant (nine classes), and for an instant that is not the main camera, the camera view. A replay segment: its first and last frame, found as a census on six games, because a missed replay is the costly error (a replayed basket must never score twice). A stat graphic: its text, typed out. No census of every camera cut is asked: the other vision sets reject a non-main still at the draw, with one key.

**How many and why.** 4,270 labels in 1,892 clusters. Cluster unit: camera interval: about 1.5 sampled instants fall into one unbroken main-camera interval. Intra-cluster correlation 0.5 (two instants of one unbroken camera interval share the classifier's error; assumed: core statistics.params.icc_same_clip. One instant every 12 s against main-camera intervals of about 15 s gives about 1.5 per interval; counted on the first game). Cluster size 1.5, design effect 1.25.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| main camera frames | sampled instants that show the main wide camera | 1,273 | 849 | gate | `plan(target=0.99, tolerance=0.01, icc=0.5, cluster_size=1.5)` | 1,018 effective instants, times 1.25 |
| other frames | the sampled instants of the other eight shot types, met on the way | 1,042 | - | - | `census(count_per_cluster=1,042, clusters=1)` | he labels instants down the list until 1,273 are main camera; at an assumed main-camera share of 0.55 that is 2,315 instants. The share is printed after the first 200 |
| replay segments | every replay and slow-motion segment of six games | 300 | 6 | - | `census(count_per_cluster=50, clusters=6)` | a census: an assumed 50 segments per game on six games (counted on the first game). The zero rule of R-SR-10 needs 299 with none missed (derived sizes below); six games, because three hold about 150 |
| stat graphics | characters of typed stat graphics | 1,655 | 42 | class | `plan(target=0.95, tolerance=0.05, icc=0.2, cluster_size=40)` |  |

Per stratum: main camera frames: about 212 per game on six games; other frames: about 174 per game; replay segments: about 50 per game on six games; stat graphics: 14 graphics per core game, about 40 characters each.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| main-camera recall | R-VI-03 | `plan(target=0.97, tolerance=0.03)` | 337 | 1,273 instants |
| decision time | live_state:shot_type_decision_time | `plan(target=0.95, tolerance=0.05)` | 188 | 300 segment starts |
| replay recall with none missed | R-SR-10 | `zero_failure_plan(target=0.99)` | 299 | about 300 segments on six games |
| replay segments found with none missed | R-VI-04 | `zero_failure_plan(target=0.98)` | 149 | about 300 segments on six games |
| camera view per view | R-VI-19 | `half_width_plan(p=0.9, half_width=0.1, strata=12)` | 444 | about 1,042 non-main instants |

Numbers the requirements name, examined:

- **>= 98 % of replay segments found; >= 99 % replay recall (no n)** (R-VI-04, R-SR-10): Three games hold about 150 replays: enough for the 98 % row only if none is missed. The 99 % row needs 299 with none missed, so the census goes to six games; the owner accepted that reading on 3 Dec (OQ-V5) and the records keep it. Its cost: both rows name a share below 1, and read as zero rules (0 of 299, 0 of 149) they pass a system that is exactly as good as the row asks in 5 % of runs. At the policy tolerance the 99 % row needs 1,018 segments (about 20 games) and the 98 % row 507 (about ten). The 300 segments of six games could also be read as shares with looser bounds: 99 % with the bound at 96.5 % (252 needed) and 98 % with the bound at 95 % (255 needed). Whether to change the reading is OQ-V7; nothing changes before his answer.
- **500 labelled non-main frames** (R-VI-19): More than the pooled test needs (86). About right if each of the 12 views is to have a figure (444). The frame sample brings about 1,042 without a separate draw.
- **200 labelled graphics** (R-VI-21): 200 graphics are about 8,000 characters, 909 effective: a tolerance of 2 points, far finer than a Should row needs. 42 graphics give 5 points for a fifth of the typing.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| main wide camera | R-VI-03 | precision and recall of the class main_wide on the sampled instants; the confusion table over the nine classes Result reads: precision 0.99, threshold 0.98: 1,273 main-camera instants. Recall 0.97 needs 337. | `share_gate` | main camera frames |
| replay segments found | R-VI-04 | labelled replay and slow-motion segments that the system does not flag: 0 of n on the census of six games Result reads: none missed. 0 of 149 shows 98 %; the census holds about 300, and 0 of 300 shows 99 %. The rule of the pack the owner said yes to on 3 Dec: OQ-V5 names R-SR-10, and this row rides on the same census and the same zero. The row names a share, so the review of 4 Dec would read it as one: with the bound at 95 % on the 300 segments (255 needed), or at the policy tolerance of 0.02 on 507 segments, about ten games. That is OQ-V7 and is applied only after his yes. | `zero_gate` | replay segments |
| no event created from replay frames | R-VI-04 | events the system creates inside a labelled replay segment: 0 of n segments Result reads: 0 of 300 segments bounds the share of replays that create an event at 1.0 %. | `zero_gate` | replay segments |
| replay recall in the state record | R-SR-10 | the same zero on all segments of the six games, read against the 99 % of the state record Result reads: none missed. 0 of 299 shows 99 %; one miss among 299 leaves a bound of 98.4 %. The owner accepted this reading on 3 Dec (OQ-V5: the six-game census, 299 replays with none missed). Its cost, found by the review of 4 Dec: a system exactly at 99 % misses none of 299 in 5 % of runs. The other readings are OQ-V7 (a share with the bound at 96.5 % on the same 300 segments, 252 needed; or the policy tolerance of 0.01 on 1,018 segments, about 20 games) and are applied only after his yes. | `zero_gate` | replay segments |
| replay decision time | live_state:shot_type_decision_time | time from the first frame of a labelled replay to the system's flag: share at or below 1.0 s (replay_guard_s), and the 95th percentile Result reads: share at or above 0.95, threshold 0.90: needs 188 segment starts; 299 exist. | `percentile_gate` | replay segments |
| camera view of non-main frames | R-VI-19 | share of non-main instants with the right camera view, pooled and per view Result reads: target 0.90, threshold 0.80: needs 86; each of 12 views to 10 points needs 37, 444 in all; about 1,042 exist, but rare views (skycam, rail) will be short. | `share_gate` | other frames |
| stat graphics | R-VI-21 | share of characters read right Result reads: target 0.95, threshold 0.90: 1,655 characters on 42 graphics. | `share_gate` | stat graphics |

</details>

**Strata.** game: G01 0.167, G02 0.167, G03 0.167, G05 0.167, G06 0.166, G07 0.166; frame class: main wide 0.55, other 0.45.

**Sampling.** Frames: instants drawn uniformly over the whole recording of six games (G01 to G03 and G05 to G07; a recording runs a median of 76.5 minutes), one about every 12 s with a random start, so that the sample is a picture of the recording as the classifier meets it. Six games, not three: the instants then lie far enough apart that few share a camera interval, and six broadcasts are seen. He keys the shot type from a strip of 2 s around the instant. Replay segments: on the same six games the session lists candidates from the 1 fps stills it already holds; he confirms each and steps to its first and last frame. On the three core games he also scans the dead-ball time once at four times speed and adds what the list missed. If the list missed none of the core replays, it is trusted on the extra games; if it missed any, he scans those too. Stat graphics: the first 14 of each core game in recording order.

**Left out.** commercial breaks cut out of the recording: nothing to label; the hold game G04; replay segments of the light games.

**Pre-label.** Allowed. By: session: a candidate list of replay segments. No shot type and no boundary frame is filled in. Why: a candidate list saves him the search; its misses are measured by his scan of the core games, so they cannot hide. Condition: the candidate list is shown; the class of a frame is shown only after a blind pilot of at least 30 instants at 0.90 (protocol.pre_label_policy). The list is trusted on the extra games only if his scan of the core games finds no replay it missed. Never shown: a shot type from the classifier under test.

**Time.** 5.73 h of active time; mean 4.835 s per label (20,644 s of work items over 4,270 labels, of which 1,655 are typed characters; calc: the work items below).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| shot type of sampled instants | 2,315 | 4 | one key on a 2 s strip | a strip and a key | assumed: a frame class is one key press on a still (core protocol.tools.by_unit.frame); telling a replay from a live close-up needs the strip. Timed on the first 100 |
| camera view of non-main instants | 1,042 | 2 | a second key | one more key on the same strip | assumed: timed on the first 100 |
| replay segments | 300 | 20 | confirm the candidate and step to its first and last frame | two stepped marks at 8 s and a look | assumed: published work on soccer broadcasts took about 14 s per camera change from scratch (research C.5); timed on the first game |
| scan of dead-ball time | 3 | 540 | one pass at four times speed over the dead-ball time of each core game | about 36 minutes outside live play per recording, at four times speed | measured: header reads of the 36 recordings, median length 76.5 minutes (private research file); the 40 minutes of live play are assumed and read from the clock map of the game drawn |
| stat graphics | 42 | 40 | type the text of one graphic | about 40 characters with numbers | assumed: timed on the first five |

- hours replay part: 2.12 h (replay segments and the scan: the part the live-state pack waits for)
- hours live play part: 3.15 h (the shot type and the camera view of the 2,315 sampled instants: the hand-checked sample of L0 (which frames are live main-camera play))

**Quality.** Agreement: class: Cohen's kappa of the shot type between the first key and the blind re-show, with the confusion table (at least 0.8); time: share of re-stepped replay starts within 2 frames (at least 0.95); reading: share of re-typed graphic lines that are identical (at least 0.98). Re-shown blind: 0.05 of the items (5 % of the work items (gllib.reshow gives the count): re-shown instants and at least 60 re-stepped replay starts). Consistency checks: CC-09 event order, CC-11 no duplicates.

**Exists already.** none: no shot-type label exists. Reusable: the 1 fps stills and the hidden-scorebug stretches of the live-state measurements, as hints for the candidate list.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| instants | drawn | 2,315 | 2,340 | 0 | systematic: one instant every 12 s of the recording from a seeded start; the main-camera share is his key |

**Unlocks.** R-VI-03: the main-camera filter every vision gate stands on; replay recall for the state record and the live-state replay guard; R-VI-19 and R-VI-21.

<details><summary>Notes of the record</summary>

- The first index gave this set order 2 because main-camera play was to be the sampling frame of the other sets. With rejection at the draw that link is gone, so the integration step moved the set to order 17 and out of the minimum schedule, and the owner accepted that on 3 Dec (OQ-GL-12). Only the replay part is urgent (2.1 h); the frame part (3.2 h) follows the gate sets.
- The build that started on 3 Dec reads the frame part as the hand-checked sample of L0 (which frames are live main-camera play), so the review of 4 Dec would label the set third and inside the minimum schedule. That departs from his answer and is put to him as OQ-GL-23. Until he answers the set stays at order 17 and outside the minimum schedule.
- Every rejected draw of the gold-frame list is a free main-or-not label. They are kept and printed beside this set's figures, as a second sample drawn from in-period time.
- The unit of the index is interval. A frame label is an interval of one frame; the graphics part counts characters. The label count of this set mixes the three.
- A census of every camera cut of three games (about 1,800 intervals) was weighed: 7 h at the published 14 s per change. The sample answers R-VI-03 for 2.6 h.

</details>

## 2. State sets (gates G5 to G7 and the live-state pack)

Eight records: the worked record GS-STA-01 and seven written on 2 Dec 2026 (sets-state step). Hours are the owner's active time. No frame, class or state is pre-filled: he is shown machine readings of the bug and the official play-by-play, nothing the session judged. 8 sets, 10,004 labels, 27.17 h.

| Set | One label is | Gate | Order | Labels | Hours | Pre-label | Agreement |
|---|---|---|---|---|---|---|---|
| GS-STA-01 Game clock and scorebug | instant | G5 | 13 | 3,534 | 7.44 | allowed | reading 0.995 |
| GS-STA-02 Timing instants, play-by-play alignment and scorebug lag | event | G5 | 15 | 1,058 | 2.28 | allowed | time 0.95 |
| GS-STA-03 Make frames | event | G5 | 14 | 273 | 0.95 | allowed | time 0.95 |
| GS-STA-04 Ball-control state, possessions and frontcourt status | interval | G6 | 16 | 1,063 | 3.13 | allowed | class 0.8 |
| GS-STA-05 Whistles, call latency and audio events | event | G7 | 18 | 2,521 | 3.57 | not allowed | time 0.95 |
| GS-STA-06 Officials, signals and calls | event | P2 | 22 | 688 | 3.64 | not allowed | class 0.75 |
| GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays | event | P1 | 21 | 608 | 4.13 | allowed | identity 1 |
| GS-STA-08 Substitution times and lineups from video | event | G3 | 7 | 259 | 2.03 | allowed | identity 1 |

**Shared passes of this file.**

- **timing games.** Four games carry the frame-exact timing labels: the three core games and the tournament replay that is not the hold game (core game_pool.selection_rule, hold step; OQ-GL-4). Its role is source_tier and its code is G17 (core game_pool.roles). If OQ-GL-4 is answered no, the timing sets fall back to the three core games; each record gives that figure.
- **make clips.** One clip per made field goal. He marks the make frame (GS-STA-03) and confirms the frame on which the score changes on the bug (GS-STA-02) in one sitting. The make mark is counted in GS-STA-03, the bug frame in GS-STA-02.
- **whistle marks.** A whistle onset is marked once. GS-STA-02 (order 13) marks the whistles of the fouls, dead-ball turnovers and timeouts it draws, about 125 on the core games. GS-STA-05 (order 15) takes them over and marks the rest inside its dead-ball windows. GS-STA-05 counts 155 new marks, not 280.
- **dead ball windows.** One look at the sound picture of a dead ball gives whistle onsets, horn onsets and the music flag (three schemas of GS-STA-05).
- **possession viewing.** One viewing of a possession gives its control-state changes, the inbound attributes, the tempo key and, for about 80 possessions, the crossing mark (GS-STA-04). The throw-ins it finds are the item list of GS-STA-07.
- **call items.** The 86 calls of GS-STA-05 (contact frame, signal frame, calling official) are the first 86 call items of GS-STA-06, which adds the mechanism and the signal code and never asks for the frames again.
- **clock starts.** The start frames of GS-STA-01 (the touch that starts the clock on 188 restarts) are the first-touch frames of GS-STA-07 and the true times of the clock-start lag of GS-STA-02.
- **gold frames.** The role stills of GS-STA-06 are frames 1-58 of the shared list of stills of the vision sets (sets_vision shared_passes.gold_frames), which already carry six court landmarks. The officials' feet are the only new clicks.

### GS-STA-01 Game clock and scorebug

Gate or phase G5; unit instant; order 13; minimum schedule: yes; labeller: owner. Serves: R-SR-01, R-SR-17, R-SY-08, live_state:ACC-LS-G1, named_spots:shot_clock_display.

**One label.** The clock the scorebug shows, to the frame. R-SR-01 asks the clock state on every frame, right within 0.1 s on 99.5 % of them. One game has about 132,000 frames in period, and above 1:00 the bug shows whole seconds, so truth cannot be a label per frame. Truth is a sample of INSTANTS: one video frame, the reading on it, and the two tick frames (the frames on which the digit changes) that bracket it. Between two ticks the clock is known to one frame. The same items carry the shot clock, the running flag and the period. Three smaller parts add the clock starts with their trigger, the shot-clock resets with their cause, and instants inside hidden stretches whose clock is pinned by the readings on both sides.

**Truth.** The clock as the bug displays it, aligned to its ticks. How far the bug lags the official clock is not in this set: it is R-SY-14 (GS-STA-02).

**How many and why.** 3,534 labels in 12 clusters. Cluster unit: clock run (the stretch between a start and a stop of the game clock, or between a stop and a start); one instant per run, and a further one in the longest runs where a game has fewer runs than instants. Intra-cluster correlation 0.5 (an offset error lasts for the whole run; it only matters when a run is sampled twice; assumed: core statistics.params.icc_same_clock_run). Cluster size 1, design effect 1. Weighting: design effect 2.348 (The gate number is the share over all visible seconds. An instant stands for the seconds of its run, so an instant of a long run weighs more than one of a short run, and the hard situations are oversampled on top. Pack 0.1.0 counted the second cost only (design effect 1.184) and stored, for every instant, the share of runs drawn: that weighted each situation by its number of runs, not its seconds. The draw is now two stages with the probability each stage gives, and the design effect is the one the stored weights have.)

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| visible instants | instants with the bug visible, one per clock run, for the 99.5 % row | 2,416 | 2,416 | gate | `plan(target=0.995, tolerance=0.0075, icc=0.5, cluster_size=1, weight_deff=2.348)` | 1,029 effective instants for a bound at 98.75 %, times a design effect of up to 2.348; the draw measured 2.254 |
| clock starts | clock starts on the core games with the trigger and the start frame | 188 | 188 | gate | `plan(target=0.95, tolerance=0.05)` |  |
| shot clock resets | shot-clock resets and no-resets on the core games with values and cause | 507 | 507 | gate | `plan(target=0.98, tolerance=0.02)` |  |
| hidden pinned instants | instants inside hidden stretches whose clock is pinned by the readings on both sides, in three age bands | 423 | 423 | - | `half_width_plan(p=0.9, half_width=0.05, strata=3)` | a share near 0.90 known to 5 points per age band |
| display convention | frame counts from start to first digit change | 35 | 35 | - | `mean_plan(sd=3, half_width=1)` | a mean known to 1 frame if single counts scatter by 3 frames (assumed until the first 20 are counted) |

Per stratum: visible instants: planned by the shares below: running_whole_seconds 846, stopped 483, start_stop_window 483, last_minute_tenths 362, after_bug_return 242. Drawn on the real pool: 951, 642, 480, 103 and 240 (twelve games hold 89 clock runs under one minute, so what that situation cannot hold went to running and stopped); about 201 per game; clock starts: 63 per core game; shot clock resets: 169 per core game; hidden pinned instants: 141 per age band (1-2 s, 3-5 s, 6-10 s).

<details><summary>Tests, derived sizes and examined numbers</summary>

Numbers the requirements name, examined:

- **every frame ("clock state every frame", "gold-v1 clock labels")** (R-SR-01 and live_state:ACC-LS-G1; neither names a size): A label per frame is 396,000 labels on three games: not possible, and not needed. 598 instants with zero misses would also show 99.5 %, but a system that is right on 99.9 % of frames passes that rule only in 55 % of runs. 2,040 effective instants let a system at 99.5 % pass in 80 % of runs with the bound at 99 %; 1,029 do the same with the bound at 98.75 %, and 682 with the bound at 98.5 % (OQ-GL-11). These are effective instants: on the real pool 2,416 instants are 1,072 effective ones.
- **"game clock exact >= 99 %" of the G5 gate table** (live requirements, detection and tracking, gate table): The gate table and the row differ (99 % against 99.5 % within 0.1 s). The set is sized for the row. Since 0.1.1 a pass shows 98.75 % as the lower bound, not the 99 % of the gate table: the draw is worth 1,072 effective instants, and 99 % would need 2,040.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| clock within 0.1 s where the bug is visible | R-SR-01, live_state:ACC-LS-G1 | share of visible instants whose system game clock is within 0.1 s of truth and whose period, shot clock and live / dead flag are right; weighted to all visible in-period frames; each situation beside it Result reads: target 0.995, tolerance 0.0075: a pass says "right on more than 98.75 % of visible frames". The 99 % of the G5 gate table cannot be shown as a lower bound on these twelve games: that needs 2,040 effective instants and the draw gives 1,072, because run lengths differ widely (median 8 s, a tenth above 72 s) and an error is assumed to last a whole run. | `share_gate` | visible instants |
| hidden frames by age and grade | live_state:ACC-LS-G1 | for instants inside hidden stretches whose clock is pinned: share within 1 s, by age since the last reading and by the grade the fuser gave | `reported` | hidden pinned instants |
| clock-start trigger | R-SR-17 | share of clock starts whose stored trigger (throw-in touch, jump-ball tap, free-throw touch, period start) equals the label | `share_gate` | clock starts |
| shot-clock resets | R-SY-08 | share of labelled resets and no-resets found with the right values before and after (target 0.98), and the share with the right cause (target 0.95) | `share_gate` | shot clock resets |
| shot-clock display convention | named_spots:shot_clock_display | frames from the start of the shot clock to its first digit change, per scorebug layout: mean and spread. It decides whether "display 19" is exactly 10.0 s | `reported` | display convention |

</details>

**Strata.** clock situation: running whole seconds 0.35, stopped 0.2, start stop window 0.2, last minute tenths 0.15, after bug return 0.1; game role: core 0.25, light 0.583, light low availability 0.167; hidden age: age 1 2 s 0.334, age 3 5 s 0.333, age 6 10 s 0.333.

**Sampling.** The frame of the draw is the 1 fps clock map of each game: its clock runs, its stops and starts, its hidden stretches. Visible instants: per game about 201, in two stages per situation with the shares above (start_stop_window = within 1 s of a start or a stop; after_bug_return = within 3 s after a hidden stretch; last_minute_tenths = the clock shows tenths). Stage 1 is a simple random sample of the clock runs (or stops, windows, bug returns) of the situation; stage 2 is one second of the run at random. Twelve games: the three core games, two of the four low-availability games and seven more light games over the networks not yet used, so that every scorebug layout of the pool is in. A game with fewer runs than its count takes every run once and gives the further instants to its longest runs, at least 10 s apart. Every instant stores the probability this gives it: the share of runs drawn times instants over seconds of its run. Clock starts and shot-clock resets: simple random samples of the starts and resets of the core games. Hidden instants: a random second inside hidden stretches of 1 to 10 s on all twelve games, kept only if the readings on both sides pin the clock (it ran throughout, or it stood throughout). Every item stores its inclusion probability.

**Left out.** frames outside a period (pregame, intermission, final); replay, slow-motion, commercial and studio frames (GS-VIS-11): a bug inside a replay is not the live clock; hidden stretches longer than 10 s and those in which the clock stopped part of the way: their truth cannot be pinned from the bug; the two tournament replays until OQ-GL-4 is answered.

**Pre-label.** Allowed. By: machine reading: the 1 fps clock map gives the shown value; the session finds the two tick frames by stepping the bug crop frame by frame. Why: the reading is right far more often than the policy asks, and a prefilled reading is checked by one look at a zoomed crop. Pilot: measured on 33 games: 1.7 % of parsed readings rejected, ticks consistent on 99.83 % of read seconds (results/live_state_test/measured_sensors.json). The tick-frame search is not measured: the first 100 instants are shown with and without it. Never shown: a value reckoned by the system under test as truth for a visible frame; a play-by-play clock as truth for a time (it is to the second and late).

**Time.** 7.44 h of active time; mean 7.58 s per label (mean over the four work items below; calc: 26,788 s over 3,534 labels; the single rates are assumed until the first 100 items are timed).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| visible instants | 2,416 | 8 | confirm the reading and the two tick frames on a zoomed strip | three short looks (the reading, the frame it appeared, the frame it changes) and one key | assumed: between a point click (2.4 s, published) and his median gap per turnover item (13.6 s, measured). Timed on the first 100 |
| clock starts | 188 | 10 | a 3 s clip: mark the touch frame, pick the trigger | one frame mark and one class | assumed: his fastest turnover class took 9.7 s (median, measured) |
| shot-clock resets | 507 | 6 | confirm the values before and after and the cause proposed from the play-by-play | a confirm on a prefilled item | assumed: timed on the first 50 |
| hidden instants | 423 | 6 | confirm that the readings on both sides pin the clock | two readings side by side | assumed: timed on the first 50 |

**Quality.** Agreement: reading: share of re-shown instants with the same reading (at least 0.995); time: share of re-shown tick frames and start frames within 2 frames (at least 0.95); class: Cohen's kappa of the start trigger and of the reset cause (at least 0.8). Re-shown blind: 0.05 of the items (blind re-show by the owner: 5 % of 3,534 is 177 items; every instant on which the machine reading and his label differ is re-shown as well). Consistency checks: CC-05 clock monotone, CC-06 ticks one second apart, CC-07 legal transitions, CC-09 event order, CC-10 official counts, CC-12 live main camera only.

**Exists already.** no hand label. The 1 fps clock maps of 33 games are machine readings. Reusable: the clock maps, as pre-labels and as the frame of the draw (runs, stops, hidden stretches).

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| visible instants | drawn | 2,416 | 2,416 | 0 | two stages per game and situation: a simple random sample of the clock runs, stops, start-or-stop windows and bug returns, then one second of each at random; where a game has fewer of them than its count, a simple random sample of those that span 20 s or more gives a second instant at least 10 s from the first (228 in all); what a situation still cannot hold is handed to the situations whose labels carry the largest weight: {'stopped': 158, 'running_whole_seconds': 99}. Every instant stores the probability this procedure gives it |
| clock starts | drawn | 188 | 188 | 0 |  |
| shot clock resets | drawn | 507 | 507 | 0 | candidates are the play-by-play rows after which the shot clock resets or must not reset |
| hidden pinned instants | drawn | 423 | 423 | 0 |  |

**Unlocks.** G5 clock (R-SR-01); live_state acceptance ACC-LS-G1 on film; the shot-clock display decision of the named spots (decision 4); clock truth for every time-based row: possessions, chances, transition clocks.

<details><summary>Notes of the record</summary>

- Label error: a 99.5 % gate needs labels wrong on fewer than 0.17 % of items. Re-shows cannot show that (1,796 with zero disagreements would be needed). Three sources must agree instead: the machine reading, his confirmation and the tick check CC-06; an item on which any two differ is re-shown.
- Why twelve games and not three: one instant per clock run, about 200 runs per game. The light games cost no extra preparation because their clock maps exist, and they bring every scorebug layout of the pool into the gate.
- The pass is read inside these twelve games. Across games it is reported only: at icc_game 0.06 twelve games cap the effective n at 200.
- Per situation the set can only report: 240 instants after a bug return bound the miss share at 1.2 % if none is missed.
- What limits this set is the number of clock runs, not the number of instants. If the first labelled batch shows that an error does not last a whole run (icc_same_clock_run well below 0.5), a draw of every k-th second, which gives long runs several instants and every second one weight, is the better design; that is decided with OQ-GL-9 and OQ-GL-11 (to-do TD-03).
- At 30 fps a tick is known to 0.033 s, well inside the 0.1 s of the row. The two 29.97 fps replays would need the frame rate per file (K07 says so for makes).
- The hours rest on 8 s per instant, which nobody has measured. If the first 100 take 4 s, the set costs 4.8 h; if they take 8 s, OQ-GL-11 offers 808 instants (3.9 h in all). What 808 instants are worth has not been drawn: by the design effect of the 2,416 (2.254) they would be about 360 effective instants, which bound the row near 98 %, not at the 98.5 % pack 0.1.0 stated.
- Finding outside this pack: config/state_machine.yaml writes the shot-clock status value off without quotes, so YAML reads it as false. The lint here reads it as off.

</details>

### GS-STA-02 Timing instants, play-by-play alignment and scorebug lag

Gate or phase G5; unit event; order 15; minimum schedule: yes; labeller: owner. Serves: R-SY-02, R-SY-14, R-VA-10, R-PS-11, R-VI-02.

**One label.** One label is one video frame of an event whose true time is seen or heard: a rebound is secured, a free throw leaves the hand, a whistle starts, the ball is lost. Four tests read these frames. R-SY-02: the video time the system gives each play-by-play event. R-SY-14: how far each scorebug field runs behind the true event; here the label is the frame on which the bug field changes, found by a pixel difference and confirmed by him, paired with the true frame. R-PS-11: the shot clock at the release of a shot, a reading with its two tick frames as in GS-STA-01. R-VI-02: every jump of the game clock across a cut of the recording. R-VA-10 asks that this timing gold exists and that every latency figure cites it. A frame that another set marks is taken from that set and never marked twice.

**Truth.** The frame on which the event is seen or heard, to 1 frame. The anchor of each event type is fixed in the guide: make = ball centre below the ring (GS-STA-03); miss = release (GS-VIS-08); free throw = release; rebound = first frame of control; foul, violation and timeout = whistle onset. The anchor of a live turnover is not settled: the guide proposes the frame the ball is lost and the grammar times the event at the first control frame of the gaining team (config/movement_grammar/ball_actions.yaml, live_ball_turnover t0), which on an intercepted pass is about 15 frames later. Until the owner has confirmed one (guide, chapter timing instants), both frames are marked on a live turnover and the detector is scored on the frame its own definition names.

**How many and why.** 1,058 labels in 4 clusters. Cluster unit: possession: the 558 play-by-play events fall into about 372 possessions, 1.5 events per possession touched. Every other part has one item per event. Intra-cluster correlation 0.2 (two events of one possession share the clock-map offset of that moment; assumed: core statistics.params.icc_same_possession). Cluster size 1.5, design effect 1.1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| pbp events | play-by-play rows of the core games with the anchor frame of their event | 558 | 372 | gate | `plan(target=0.98, tolerance=0.02, icc=0.2, cluster_size=1.5)` | 507 effective events, times 1.1 because a possession often gives two |
| score lag | the frame on which the score changes on the bug, for every made field goal of the four timing games | 208 | 4 | - | `census(count_per_cluster=52, clusters=4)` | one per make of GS-STA-03, so that every make frame has its bug frame |
| game clock stop lag | whistles of the play-by-play part with the frame on which the game clock stops moving (seen to the frame where tenths show, to the tick elsewhere) | 41 | 41 | - | `mean_plan(sd=0.324, half_width=0.1)` | a mean lag known to 0.1 s if single lags scatter as the ten measured makes did |
| shot clock reset lag | resets with the frame of the causing event (rim contact, change of control, whistle) and the frame the slot shows the new value | 41 | 41 | - | `mean_plan(sd=0.324, half_width=0.1)` |  |
| team foul lag | fouls of the play-by-play part with the frame on which the team-foul count changes | 43 | 43 | - | `mean_plan(sd=10, half_width=3)` | a mean lag known to 3 s: this counter trails by 7 s at the median and 25 s at the 90th percentile |
| timeout lag | timeouts with the whistle onset and the frame on which the timeouts-left count changes | 43 | 43 | - | `mean_plan(sd=10, half_width=3)` |  |
| shot clock at shot | the shot-clock reading and its two tick frames at the release frame of a shot | 65 | 65 | class | `plan(target=0.95, tolerance=0.1)` |  |
| clock discontinuities | candidate cuts (every hidden stretch and every hard cut whose clock readings do not add up) confirmed with the clock on both sides | 59 | 59 | - | `zero_failure_plan(target=0.95)` | 59 confirmed jumps with none missed bound the miss share at 5 % |

Per stratum: pbp events: 186 per core game: 97 made and 118 missed field goals, 71 free throws, 138 rebounds, 67 fouls, 41 turnovers, 26 timeouts over the three games. 361 need a new mark; 197 take a frame from GS-STA-03 or GS-VIS-08; score lag: 52 per timing game; other fields: 10 to 11 per field per timing game; shot clock at shot: 65 of the 294 shots of GS-VIS-08; clock discontinuities: up to 59 over the four timing games; all of them if fewer exist.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| 95th-percentile limit of the row | R-SY-02 | `plan(target=0.95, tolerance=0.05, icc=0.2, cluster_size=1.5)` | 207 | 558 events |
| median limit of the row on its own | R-SY-02 | `plan(target=0.5, tolerance=0.05, icc=0.2, cluster_size=1.5)` | 678 | 558 events: tolerance 0.056 instead of 0.05 |
| score lag gate | R-SY-14 | `plan(target=0.95, tolerance=0.05)` | 188 | 208 makes on four games; 156 on three |
| clock-start lag | R-SY-14 | `mean_plan(sd=0.324, half_width=0.1)` | 41 | 188 clock starts of GS-STA-01 with start frame and first digit change; no new label |

Numbers the requirements name, examined:

- **100 hand-labelled events on game 1** (R-SY-02): 100 events give the 95th-percentile limit a tolerance of 7.5 points and cannot show the 98 % of the gate table at all (149 with no miss). The gate table needs 507 effective events; that sample also shows the 95th-percentile limit (188) and reads the median limit with the bound at 0.444. One game is replaced by the three core games (OQ-S2).
- **100 hand-labelled instants on game 1** (R-VA-10): Kept as a floor and passed ten times over: this set and the sets it draws on hold about 1,000 frame-marked instants on four games. 100 instants of five kinds are 20 per kind, which fixes no latency.
- **at least 10 events per field per game** (R-SY-14): Ten events fix the lag of a fast field (score, clocks) to 0.2 s in one game. They fix nothing for a slow counter: ten team-foul lags give +-6 s. Pooled over the four timing games, 41 to 43 events per field give 0.1 s for fast fields and 3 s for counters; that is 10 to 11 per game, so the row's number is kept.
- **pilot shots (no number)** (R-PS-11): 65 shots at the class tolerance. They are drawn from the shots whose release GS-VIS-08 already marks.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| play-by-play events within 1 s (gate table) | R-SY-02 | share of sampled play-by-play events whose system video time lies within 1.0 s of the anchor frame; per event type and with the bug hidden beside it Result reads: target 0.98, threshold 0.96. A pass also shows both limits of the row: median under 1.0 s and 95th percentile under 3.0 s. | `share_gate` | pbp events |
| median and 95th percentile of the error (row) | R-SY-02 | median and 95th percentile of the absolute error; share within 1.0 s against 0.50 and share within 3.0 s against 0.95; the order of two events inside one clock second on the pairs the sample holds Result reads: the 95th-percentile limit needs 207 events; the median limit, tested on its own at the gate tolerance, would need 678. With 558 it is read with the bound at 0.444. | `percentile_gate` | pbp events |
| timing gold registered | R-VA-10 | count of frame-marked instants by kind (net frames, whistles, throw-in touches, clock starts, releases), each with frame index, labeller and source set; share of the latency figures of a run record that cite an item list of this set | `reported` | pbp events |
| score time after lag correction | R-SY-14 | share of makes whose corrected score-change time is within 0.5 s of the make frame; raw lag median and inter-quartile range per game Result reads: target 0.95, threshold 0.90: needs 188 makes, 208 exist. | `share_gate` | score lag |
| lag of the clock-stop and shot-clock-reset fields | R-SY-14 | bug-change frame minus true frame: median and inter-quartile range per field, pooled and per game. The clock-start lag is read on the 188 start frames of GS-STA-01 | `reported` | game clock stop lag |
| lag of the team-foul and timeout counters | R-SY-14 | count-change frame minus whistle onset: median, inter-quartile range and 95th percentile per field | `reported` | team foul lag |
| shot clock at the shot | R-PS-11 | share of sampled shots whose stored shot clock at the release is within 0.5 s of the reading at the release frame | `share_gate` | shot clock at shot |
| clock discontinuities found | R-VI-02 | confirmed game-clock jumps of 1 s or more that the cut map does not hold: 0 of n; removed spans that the system filled as "nothing happened": 0. Coverage of the 2,400 s is a count on the cut map and needs no label | `zero_gate` | clock discontinuities |

</details>

**Strata.** pbp event type: made field goal 0.174, missed field goal 0.211, free throw 0.127, rebound 0.247, foul 0.12, turnover 0.074, timeout 0.047; game: G01 0.334, G02 0.333, G03 0.333; bug at event: bug read within 2 s 0.8, bug hidden 0.2; bug field: score 0.553, game clock stop 0.109, shot clock reset 0.109, team fouls 0.1145, timeouts 0.1145.

**Sampling.** Play-by-play events: a simple random sample of the timed rows of each core game, 186 per game, in the natural shares of the event types (medians of 35 pool games; the sampler uses the counts of the game). Substitution rows are left to GS-STA-08, steals and blocks ride on their turnover and shot. About one event in five falls where the bug is hidden, as in play. Score lag: every made field goal of the four timing games. Other fields: a random 10 to 11 events per field and game; the clock-stop and team-foul events are drawn among the fouls already marked, so their whistle onset exists. Shot clock at the shot: 65 of the shots of GS-VIS-08 on which the slot is lit. Clock discontinuities: every candidate of the four games, or a random 59 if there are more.

**Left out.** substitution rows (GS-STA-08); events that are not on the live main camera: kept as items, counted per type, not marked; events seen only in a replay (his rule 5); bug fields a broadcast does not show (5 of 33 games show no team-foul text): the field is reported as absent for that game; the hold game G04.

**Pre-label.** Allowed. By: machine readings only: the clock map places the clip of a play-by-play row; a pixel difference on the digit box proposes the bug-change frame; the 1 fps reading proposes the shot-clock value. Why: a bug-change frame is a property of the picture, checked by one look at a zoomed strip. An event frame is a judgement, and a proposed frame would pull his mark. Condition: no event frame is ever pre-filled. The bug-change proposal opens after 30 blind items with 0.90 within 1 frame of his. Pilot: bug-change frames: 10 makes of one game, found by pixel difference to 1 frame (results/w3_intake/made_basket_lag.md). Ten are below the 30 the policy asks: the first 30 are shown without the proposal. Shot-clock readings: ticks consistent on 99.83 % of read seconds (results/live_state_test/measured_sensors.json). Never shown: a play-by-play clock or wall clock as the time of an event; an event time from the system under test.

**Time.** 2.28 h of active time; mean 7.75 s per label (mean over the work items below; calc: 8,203 s over 1,058 labels; the single rates are assumed until the first 30 items of each kind are timed).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| new event marks | 361 | 12 | watch 4 s, step to the frame, one key. 197 of the 558 events need no mark | one stepped mark | assumed: his median gap between turnover saves is 13.6 s (measured) and a turnover needs a class, not a frame |
| score-change frames | 208 | 5 | confirm the proposed frame on a zoomed strip, in the same sitting as the make mark | one look and one key on a clip that is already open | assumed: below the 6 s of a prefilled clock item of GS-STA-01 |
| clock-stop frames | 41 | 6 | confirm the frame the clock stops; the whistle is already marked | a confirm on a prefilled item | assumed: as the prefilled items of GS-STA-01 |
| shot-clock reset frames | 41 | 12 | confirm the slot frame; mark the causing event where no set holds it | a confirm and, on about half of the items, one stepped mark | assumed: 6 s + 0.5 x 12 s |
| team-foul count frames | 43 | 6 | confirm the frame the count changes | a confirm on a prefilled item | assumed: as the prefilled items of GS-STA-01 |
| timeout count frames | 43 | 10 | confirm the frame the count changes; mark the whistle on the 17 timeouts the event sample does not hold | a confirm and a mark on four items in ten | assumed: 6 s + 0.4 x 10 s |
| shot clock at the shot | 65 | 8 | confirm the reading and its two tick frames | the visible instant of GS-STA-01 | assumed: GS-STA-01 work item visible instants |
| clock discontinuities | 59 | 15 | look at both sides of the cut, key the kind, confirm the two readings | two looks and one class | assumed: his dead-ball turnover class took 12.4 s (median, measured) |

- hours split: gate parts 1.89, other parts 0.39 (other = shot clock at the shot (R-PS-11) and clock discontinuities (R-VI-02), which G5 does not read)

**Quality.** Agreement: time: share of re-shown event frames within 2 frames of the first mark; the share within 1 frame beside it (at least 0.95); reading: share of re-shown bug-change frames and shot-clock readings that are the same (a frame to +-1) (at least 0.995); class: Cohen's kappa of the discontinuity kind (at least 0.8). Re-shown blind: 0.113 of the items (two label types, each re-shown blind on 60 items: event frames and bug-change frames (120 of 1,058)). Consistency checks: CC-05 clock monotone, CC-06 ticks one second apart, CC-09 event order, CC-10 official counts, CC-12 live main camera only.

**Exists already.** no hand label. Ten score lags were measured by the session on one game (W3 intake); the machine alignment of play-by-play to video exists for 34 recordings. Reusable: the clock maps and the alignment, to place clips; the ten measured lags as the pilot of the pixel-difference proposal.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| pbp events | drawn | 558 | 558 | 0 | simple random sample; event-type shares are natural and reported. Bug at the event: {'bug_read_within_2_s': 547, 'bug_hidden': 11} |
| game clock stop lag | drawn | 41 | 41 | 0 |  |
| shot clock reset lag | drawn | 41 | 41 | 0 |  |
| team foul lag | drawn | 43 | 43 | 0 |  |
| timeout lag | drawn | 43 | 43 | 0 |  |
| shot clock at shot | drawn | 65 | 65 | 0 |  |
| clock discontinuities | drawn | 59 | 59 | 0 | candidates: the game clock advances more than 2 s beyond the video time between two readings (live play removed), or the wall clock of two play-by-play rows advances more than 20 s beyond the video time (dead time removed). He keys the kind; a candidate may turn out to be no discontinuity |

**Unlocks.** G5 sync (R-SY-02); lag-corrected state times (R-SY-14) and the window parameters of the live-state pack (make_confirm_window_s, the team-foul window); the timing gold every latency figure cites (R-VA-10, live-state ACC-LS-L1); the cut map of the intake report (R-VI-02).

<details><summary>Notes of the record</summary>

- Order 14 comes after make frames (13) and ball event times (12) on purpose: 197 of the 558 event frames already exist when this set starts.
- Three games or four: the play-by-play part and the shot-clock part sit on the core games. The lag and cut parts use the four timing games; on three games the score lag has 156 makes and reads its gate at a tolerance of 0.055.
- A clock stop is seen to the frame only while tenths show (last minute of a half). Elsewhere the stop is known to the tick, so the clock-stop lag is reported in two groups.
- The clock-start lag costs no label: GS-STA-01 marks the touch and the first digit change of 188 starts.
- The team-foul and timeout counters are checks on the play-by-play, which is the record for both. Their lag is labelled because R-SY-14 names them and each costs a 6 s confirm.
- R-VI-02 names "both pilot games". One of them is the hold game; the cut check runs on the four timing games. Full broadcasts may hold no cut at all: then the part is empty for that game and the report says so.
- If a 60-frame re-show finds more than 3 event frames beyond 2 frames, the anchor rule of that event type is tightened in the guide before more are marked.

</details>

### GS-STA-03 Make frames

Gate or phase G5; unit event; order 14; minimum schedule: yes; labeller: owner. Serves: R-MB-01, R-MB-04, live_state:ACC-LS-G2, live_state:cv_event_delay.

**One label.** One label is the make frame of one made basket: the first frame on which the centre of the ball is below the ring plane, found by stepping frames on a zoomed view of the rim, good to 1 frame. With it he keys what could be seen: the ball through the net, the net moving, both or neither, and whether the make was shown live on the main camera. That a basket was made, by whom and for how many points is the play-by-play; nobody labels it. Every made field goal of the four timing games is marked, and a sample of made free throws.

**Truth.** The frame, not the fact. The fact of a make and its points are the official record.

**How many and why.** 273 labels in 4 clusters. Cluster unit: the made basket; two makes of one possession do not occur for field goals. Intra-cluster correlation 0.2 (would apply to two free throws of one trip; the sample takes one per trip; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| field goal makes | every made field goal of the four timing games | 208 | 4 | - | `census(count_per_cluster=52, clusters=4)` | the row asks all makes; a census has no sampling error inside the games |
| free throw makes | made free throws, one per trip, drawn at random over the four timing games | 65 | 65 | class | `plan(target=0.95, tolerance=0.1)` |  |

Per stratum: field goal makes: about 52 per timing game: 115 jump shots, 64 layups, 24 dunks, 5 tips in all; free throw makes: 16 per timing game, one per trip.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| make frame gate | R-MB-04 | `plan(target=0.95, tolerance=0.05)` | 188 | 208 on four games; 156 on the three core games |

Numbers the requirements name, examined:

- **all makes of game 1 and game 2** (R-MB-04 and K07): Two games hold about 104 makes: a tolerance of 7 points. One of the two is the hold game. The census moves to the three core games and the other replay: 208 makes, tolerance 4.7 points. On the core games alone it is 156 and 5.5 points.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| make frame within 2 frames | R-MB-04 | share of made field goals whose system make frame is within 2 frames of the hand frame, at the frame rate of the file; per make kind and per game beside it Result reads: target 0.95, threshold 0.90: needs 188; the census of four games gives about 208. | `share_gate` | field goal makes |
| make frame within 1 frame (stretch) | R-MB-04 | share within 1 frame against the stretch value 0.80, with its interval. The 2-or-3 agreement of the row is read against the play-by-play and needs no label Result reads: 208 makes give a share near 0.80 to +-5.4 points. | `reported` | field goal makes |
| makes found, by cue | R-MB-01 | share of labelled makes the system holds as a confirmed or a vision-only make with a make frame, split by the cue he saw and by visibility. That every stored make carries its cues with frame and confidence is a count on system output | `reported` | field goal makes |
| provisional makes confirmed or flagged | live_state:ACC-LS-G2 | labelled makes whose provisional make was neither confirmed by the bug inside make_confirm_window_s of the make frame nor flagged: 0 of n. The final score and the match of every score change are read against the box score and the play-by-play Result reads: 0 of 208 bounds the share of unhandled makes at 1.4 %. | `zero_gate` | field goal makes |
| emit delay of a make | live_state:cv_event_delay | emit time minus make frame: median and 95th percentile (they replace the assumed 0.5 s and 1.0 s); the longest time from release to make on the makes whose release GS-VIS-08 marks | `reported` | field goal makes |
| free-throw make frames | R-MB-04 | share of sampled made free throws whose make frame is within 2 frames; reported apart so that the easy case does not lift the field-goal number | `share_gate` | free throw makes |

</details>

**Strata.** game: G01 0.25, G02 0.25, G03 0.25, G17 0.25; make kind: jump shot 0.553, layup 0.309, dunk 0.113, tip 0.025; points: two 0.684, three 0.316; visibility: live on main camera 0.9, other 0.1.

**Sampling.** Field goals: a census. The play-by-play scoring rows are the list; the clock map places a clip of 3 s before and 2 s after each. The strata are the natural shares (medians of the pool; the share shown live is assumed until GS-VIS-11 exists) and are reported, not steered. A make that is not shown live keeps its item with the visibility class and no frame. Free throws: one made free throw per trip, a random 65 of about 84 trips.

**Left out.** a make frame read off a replay (his rule 5): the item keeps visibility replay_only and no frame; baskets waved off after a review: the label follows the final ruling (his rule 6); the hold game G04.

**Pre-label.** Allowed. By: session: cuts the clip from the scoring row and the clock map; nothing else. Why: the clip window is clerical. The make frame is the truth of a 2-frame test and K07 asks a hand label good to 1 frame: a proposed frame would pull it. Condition: no frame is pre-filled. A frame proposal opens only after a blind pilot of 30 makes with 0.90 within 1 frame of his. Never shown: a make frame from the detector under test; the bug score change as the make time (it trails by 1.5 to 2.6 s).

**Time.** 0.95 h of active time; mean 12.57 s per label (mean over the two work items; calc: 3,432 s over 273 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| field-goal makes | 208 | 14 | watch 4 s, step to the frame on the zoomed rim, two keys (cue, visibility) | one stepped mark and two keys | assumed: the shot item of GS-VIS-08 is 13 s and his median gap between turnover saves is 13.6 s (measured). Timed on the first 30 |
| free-throw makes | 65 | 8 | step to the frame; the camera does not move | one stepped mark on a still shot | assumed: timed on the first 30 |

- hours split: gate parts 0.95, other parts 0 (every part is read by G5 or by the live-state acceptance)

**Quality.** Agreement: time: share of re-shown make frames within 2 frames of the first mark; the share within 1 frame beside it, which must reach 0.90 for the label to be "itself +-1 frame" (at least 0.95); class: Cohen's kappa of the cue seen and of the visibility class (at least 0.8). Re-shown blind: 0.22 of the items (60 makes are re-shown blind (60 of 273): the 2-frame agreement needs its own sample). Consistency checks: CC-09 event order, CC-10 official counts, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** no owner label. The session measured ten make frames on one game (W3 intake). Reusable: the play-by-play scoring rows as the list; the clock maps; the ten measured makes as a tool check, not as gold.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| field goal makes | census | 208 | 208 | 0 | the same clips carry the score-change frame of GS-STA-02 (score_lag) |
| free throw makes | drawn | 65 | 62 | 3 |  |

**Unlocks.** G5: make frame (R-MB-04, K07); live-state ACC-LS-G2 on film and the measured make-confirm delay; the true time of every score change for the lag of GS-STA-02; release-to-make times with GS-VIS-08.

<details><summary>Notes of the record</summary>

- One sitting with GS-STA-02: after the make mark he confirms the frame on which the score changes on the bug. That frame is counted there.
- A missed shot that the system calls a make is caught without a label: the play-by-play has no scoring row for it.
- Dunks and tips are 14 % of makes and the hard cases (the hand hides the ball). They are 29 of 208: reported with an interval of about +-13 points, never gated.
- K07 was written at 29.97 fps. The core files are exactly 30 fps; the tolerance is counted in frames of the file, and both rates are in the sample.
- Free throws are a sample because they are easy and many (28 made per game). They are reported apart.

</details>

### GS-STA-04 Ball-control state, possessions and frontcourt status

Gate or phase G6; unit interval; order 16; minimum schedule: yes; labeller: owner. Serves: R-MD-02, R-MD-03, R-MD-26, R-CG-06, R-SR-18, R-SR-19, R-SY-04, R-SY-11.

**One label.** R-MD-02 asks the ball-control state on every frame. Nobody labels 400,000 frames, and inside one possession the frames stand or fall together. Truth is a list of CHANGES: the frame on which the state changes and the new state (one of six: one team's ball, the other team's ball, contested, in flight, inbound pending, dead). Contested means no team control by rule 4-9 Art. 4: a jump ball, and a rebound that is tapped or batted until a player secures it. A ball that is loose after control (a fumble, a deflected or muffed pass) is still the ball of the team that had it; the change carries the key loose_after_control. Between two changes every frame is known. 113 possessions of the core games are labelled in full this way, about five changes each. Four smaller parts ride on the same clips or on a still: the attributes of an inbound (side, court half, team), the frame a team gains frontcourt status with the clause that gave it, the basket a team attacks in a half, and the closely-guarded count of a hold.

**Truth.** Team control by NCAA rule 4-9. A team is in control while a player holds or dribbles the ball, while it is passed between teammates (also when the pass is muffed), and during an interrupted dribble or any loose ball (Art. 2; rule 4-24 lists the fumble and the deflected pass as loose balls "even though there is still team control"). It continues until the ball is in flight on a try, an opponent secures control or the ball becomes dead (Art. 3). There is no team control during a jump ball, the tapping of a rebound, a try in flight, and the batting that follows any of these until a player secures control (Art. 4). "In flight" is a try in the air, not a pass. A change mark is good to 2 frames; the row allows 0.2 s (6 frames). Pack 0.1.0 said control "ends with a try, a loose ball or a dead ball": that was wrong for the loose ball.

**How many and why.** 1,063 labels in 3 clusters. Cluster unit: possession: about five labelled changes each. Intra-cluster correlation 0.2 (two changes of one possession share the tracking of that play; assumed: core statistics.params.icc_same_possession). Cluster size 5, design effect 1.8. Weighting: design effect 1.06 (Loose balls are where the control state is hard. Scramble possessions are 40 % of the sample and about 28 % of play, and the gate number is weighted back. That costs 6 % more labels.)

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| possession intervals | every change of control state inside 113 fully labelled possessions | 561 | 113 | gate | `plan(target=0.9, tolerance=0.05, icc=0.2, cluster_size=5, weight_deff=1.06)` | 294 effective changes, times 1.8 for five changes per possession, times 1.06 for the weighting |
| crossings | possessions that begin in the backcourt: control-start frame, frontcourt frame, clause | 198 | 198 | gate | `plan(target=0.95, tolerance=0.05)` | 188 are needed; 198 are drawn so that an excluded share of 5 % still leaves 188. A simple random sample per game: since 0.1.1 no possession is forced in, so every crossing has one weight |
| inbounds | inbound-pending intervals with side, court half and team | 188 | 188 | gate | `plan(target=0.95, tolerance=0.05)` |  |
| basket attacked | the basket the home team attacks, per game and half | 30 | 15 | - | `census(count_per_cluster=2, clusters=15)` | a census of the coded gold games with a clock map (the three core games and the twelve clock games; the hold game and the source-tier replay have no clock map yet). A bound of 5 % would need 59 halves |
| closely guarded holds | holds under a close defender in the frontcourt, with start and end frame | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |

Per stratum: possession intervals: 38 possessions per core game: 23 plain and 15 scramble; about 187 changes per game; crossings: 66 per core game; 98 of the 198 lie in fully labelled possessions (the draw on the real pool); inbounds: 63 per core game; about 79 lie in fully labelled possessions and 109 are added; basket attacked: both halves of the 15 coded gold games with a clock map: 30; closely guarded holds: 29 per core game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| frames of the labelled possessions | R-MD-02 | `plan(target=0.95, tolerance=0.05, icc=0.5, cluster_size=1,000, weight_deff=1.06)` | 99,740 | 113 possessions of about 1,000 frames: 100 possessions are needed |
| tempo class | R-SY-04 | `plan(target=0.9, tolerance=0.1, weight_deff=1.06)` | 92 | 113 possessions |

Numbers the requirements name, examined:

- **every possession of the 3 games** (gold-v1 definition (live requirements, detection and tracking)): A census of about 402 possessions holds 2,010 changes. It would put the bound at 0.876 for changes and 0.929 for frames, against 0.85 and 0.90 from the sample, and cost 6.3 h against 1.8 h. The gate does not need it (OQ-S1). The census is kept where it is cheap: makes, whistles, turnovers.
- **200 labelled backcourt-to-frontcourt crossings** (R-MD-26): About right. The plan asks 188 and draws 198 (an excluded share of 5 % leaves 188); the same items give the hand-timed backcourt count of R-SR-18, which names no number.
- **100 % correct on gold games** (R-CG-06): Three games have six halves. Six right answers bound the error share at 39 %. 59 halves with none wrong would bound it at 5 %; the coded gold games with a clock map give 30, which bound it at 9.5 %. The other halves of the pool lie on development games and interim games and get no label of gold-v1 (core game_pool.split_rules.single_items).
- **100 labelled touches** (R-SR-19): 86 holds meet the class tolerance. The row means holds under a close defender, which are a small part of all touches and must be found by eye.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| control state per frame | R-MD-02 | share of the frames of the labelled possessions on which the system state equals the labelled state, weighted back to all possessions; each of the six states beside it Result reads: target 0.95, threshold 0.90. Frames of one possession count as about two independent ones (icc 0.5): 100 possessions are needed, 113 are labelled. | `share_gate` | possession intervals |
| state changes within 0.2 s | R-MD-02 | share of labelled changes that the system holds with the same new state within 0.2 s; system changes with no labelled partner counted beside it Result reads: target 0.90, threshold 0.85: 561 changes in 113 possessions. | `share_gate` | possession intervals |
| possession table | R-SY-04 | share of labelled possessions with the right tempo class (target 0.90); start and end of the possession within 0.2 s of the labelled changes. Start type and points are read against the play-by-play Result reads: tempo at the class tolerance needs 92 possessions; 113 exist. | `share_gate` | possession intervals |
| typed transitions | R-SY-11 | share of labelled changes whose system transition has the type the label implies. Untyped and disallowed transitions and transitions inside a replay are counts on system output and need no label | `reported` | possession intervals |
| inbound attributes | R-MD-03 | share of labelled inbounds with side, court half and inbounding team all right; each attribute beside it | `share_gate` | inbounds |
| frontcourt status time and clause | R-MD-26 | share of labelled crossings whose status-change time is within 0.20 s; share with the right clause. The share of "uncertain" frames and the fit with play-by-play violations are counts on system output | `share_gate` | crossings |
| backcourt count | R-SR-18 | share of the same possessions whose system count at the crossing is within 0.2 s of the hand count. That every 10-second violation of the play-by-play has a count of 10.0 s or more needs no label | `share_gate` | crossings |
| basket attacked | R-CG-06 | halves on which the system has the wrong basket: 0 of n Result reads: 0 wrong of 30 halves bounds the error share at 9.5 %. Pack 0.1.0 asked 59 halves for a bound of 5 %; they came from recordings without a gold-v1 code, which are development games of the build or interim games of gold v0. The 5 % bound needs 30 gold games with a clock map and gold-v1 has 15. | `zero_gate` | basket attacked |
| closely-guarded count | R-SR-19 | share of labelled holds whose system count is within 0.3 s of the hand count | `share_gate` | closely guarded holds |

</details>

**Strata.** possession kind: plain 0.6, scramble 0.4; game: G01 0.334, G02 0.333, G03 0.333; offense: msu 0.5, opponent 0.5; possession length: under 8 s 0.2, from 8 s 0.8; inbound place: backcourt end line after score 0.5, sideline 0.3, frontcourt baseline 0.2.

**Sampling.** Full possessions: 38 per core game from the play-by-play cut, 23 plain and 15 scramble, half on each team's offense, short possessions (under 8 s, the stand-in for transition before any tempo label exists) in their natural share. The labelled span runs from the first frame of the possession to the first frame of the next, so the dead ball and the inbound after it are inside. Crossings: 198 possessions that begin with control in the backcourt, a simple random sample per game. Pack 0.1.0 put the fully labelled possessions first and still gave every crossing one probability; the fully labelled ones over-sample scrambles, so that sample was not the random sample the gate needs. The crossings that happen to lie in a fully labelled possession need one mark less. Inbounds: every inbound of the full possessions, then a random draw of throw-in restarts until 188, in the natural shares of the three places. Basket attacked: both halves of the 15 coded gold games with a clock map, from one main-camera still each; never the hold game, never a development game. Holds: every closely-guarded hold he sees in the full possessions, then further half-court possessions in seeded order until 86. Zone or man and press or no press are not known before labelling; they are keyed in GS-TAC-08 and the numbers are split by them afterwards.

**Left out.** frames inside a replay or off the main camera: the state is carried through and the frames are left out of the per-frame number (CC-12); possessions cut by a break in the recording; overtime and the intermission; the hold game G04.

**Pre-label.** Allowed. By: session: the play-by-play gives the order of the states of a possession (rebound, make, foul, turnover) and the clock map places them to a few seconds; the transition type is derived afterwards. Why: the order of official events is the record, not a judgement. He sets every frame himself. A state the play-by-play cannot see (contested, loose ball) is never proposed. Condition: no frame and no contested or in-flight state is pre-filled. Frame proposals open only after a blind pilot of 30 possessions with 0.90 of the session's changes within 0.2 s of his. Never shown: a control state from the tracker under test; the possession cut as the time of a change.

**Time.** 3.13 h of active time; mean 10.51 s per label (mean over the work items below; calc: 11,367 s over 1,082 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| full possessions | 113 | 56 | watch the possession once (about 20 s), set five change marks at 5 s each, key the tempo, key side, half and team of the inbound | a 34 s span at 1.6 times its length | published: action spotting on full games took 1.2 times the game length (research C.5); change marks need a pause each, so 1.6 is assumed. Timed on the first 20 possessions |
| crossings inside full possessions | 98 | 8 | one more mark and the clause key | the clip is open and the control start is marked | assumed: one stepped mark |
| other crossings | 100 | 14 | a clip from the possession start to 2 s after the centre line: two marks and the clause | two marks at 0.2 s grain and one key | assumed: his median gap between turnover saves is 13.6 s (measured) |
| added inbounds | 109 | 8 | a still of the throw-in: three keys | three keys on one still | assumed: timed on the first 30 |
| basket attacked | 30 | 5 | one still per half, one key | one key | assumed: a point click is 2.4 s (published); loading the still is the rest |
| closely-guarded holds | 86 | 20 | find the hold, two marks | two marks and the judgement of the 1.83 m by eye | assumed: timed on the first 20 |

- hours split: gate parts 2.68, other parts 0.48 (other = the closely-guarded holds (R-SR-19, a Should row of P2))

**Quality.** Agreement: class: Cohen's kappa of the state per frame on the re-shown possessions, with the confusion table of the six states (at least 0.8); time: share of re-shown change, crossing and hold marks within 3 frames (0.1 s, half of what the rows allow) (at least 0.95); count: share of re-shown possessions with the same number of changes (at least 0.95). Re-shown blind: 0.137 of the items (blind re-show of 12 full possessions (60 changes), 30 crossings, 30 inbounds and 30 holds: 150 of 1,092). Consistency checks: CC-02 one ball, CC-07 legal transitions, CC-09 event order, CC-10 official counts, CC-12 live main camera only.

**Exists already.** no hand label. 4,456 possession cuts on 33 games come from the play-by-play. Reusable: the cuts as the sampling frame and as clip windows; the play-by-play order as the proposed order of states.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| full possessions | drawn | 113 | 113 | 0 | scramble = offensive rebound, block, steal or jump ball in the rows |
| crossings | drawn | 198 | 198 | 0 | frame: possessions that start after a make, a defensive rebound, a steal or a period start (proxy for control in the backcourt). A simple random sample per game: no possession is forced in, so every crossing has one weight |
| inbounds | drawn | 188 | 188 | 0 | frame: the play-by-play rows after which the ball is thrown in (made field goals; fouls without shots, violations, timeouts and held balls). Sideline against frontcourt baseline is not in the feed: he keys it. Inbounds inside the fully labelled possessions are taken first when the item is opened |
| basket attacked | census | 30 | 30 | 0 | one item per half of the coded gold games that can give it: 30 exist; no development game gives one |

**Unlocks.** G6: control state and basket attacked; frontcourt status and the backcourt count (R-MD-26, R-SR-18); the throw-in list that GS-STA-07 builds on; possession and chance truth for every per-possession row of the tactics sets.

<details><summary>Notes of the record</summary>

- Per state the set can only report: contested and in-flight intervals are short, a few per cent of the frames.
- The row allows 0.2 s for a change, so a change mark need not be frame-exact. Marks are set to 2 frames anyway because the same frames feed the transition times of R-SY-11.
- Why crossings and inbounds get their own draw: 113 possessions hold only about 80 of each, and both rows are at 95 %.
- The halves come from the coded gold games with a clock map: the three core games and the twelve clock games. Pack 0.1.0 took them from 30 games, 18 of them recordings without a gold-v1 code; those are development games of the build or interim games of gold v0 and get no label of gold-v1 (core game_pool.split_rules.single_items). The bound loosens from 5 % to 9.5 %.
- A hold "within 1.83 m" is judged by eye here. The distance itself comes from tracking and floor mapping (GS-VIS-09), not from this label.
- If the first 20 possessions take 80 s instead of 56 s, the full possessions cost 2.5 h instead of 1.8 h; the count stays.

</details>

### GS-STA-05 Whistles, call latency and audio events

Gate or phase G7; unit event; order 18; minimum schedule: yes; labeller: owner. Serves: R-RF-01, R-RF-19, R-AU-01, R-AU-04, R-AU-05, R-AU-06.

**One label.** One label is the onset of one referee whistle, marked on a sound picture (spectrogram) of a dead-ball window with the sound playing, good to 0.03 s. A dead-ball window runs from 3 s before the game clock stops to the moment it starts again. Every window of the four timing games is looked at, so the list of whistles is complete inside them: that is what recall and precision need. The same look gives horn onsets with their kind and a flag for arena music. Three smaller parts: the contact frame and the signal frame of 86 calls (whistle latency), 125 single seconds keyed for crowd reaction, and 58 short commentary utterances typed out by hand.

**Truth.** A referee whistle makes the ball dead. So every whistle lies in a window in which the clock is stopped or about to stop, and a detection while the clock runs on is false without any label.

**How many and why.** 2,521 labels in 4 clusters. Cluster unit: the whistle (one item per event); for commentary the utterance of about 25 words. Intra-cluster correlation 0.2 (two words of one utterance share the speaker and the noise of that moment; two whistles of one dead ball are rare; assumed: core statistics.params.icc_same_possession, used for the words of an utterance until the first batch is scored). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| whistles | every referee whistle inside the dead-ball windows of the four timing games | 280 | 4 | - | `census(count_per_cluster=70, clusters=4)` | recall and precision need the complete list inside the windows; the count per game is assumed and replaced by the count found |
| horns | every horn inside the same windows, with its kind | 180 | 4 | - | `census(count_per_cluster=45, clusters=4)` |  |
| music flags | one flag per dead-ball window: arena music or announcer playing | 400 | 4 | - | `census(count_per_cluster=100, clusters=4)` |  |
| call latency | calls with a visible contact or violation: contact frame, signal frame, calling official | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| crowd seconds | single seconds keyed for crowd reaction after listening to 5 s around them | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| commentary words | words of hand-typed utterances, 29 utterances per source | 1,450 | 58 | class | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=25, strata=2)` | 125 effective words per source, times 5.8 because the words of one utterance stand or fall together |

Per stratum: whistles: about 70 per timing game; horns: about 45 per timing game; music flags: about 100 windows per timing game; call latency: 29 calls per core game; crowd seconds: 63 after a home score or block, 37 other live seconds, 25 dead-ball seconds; commentary words: 29 utterances of about 25 words per source (conference replay stream, tournament replay).

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| whistle recall | R-RF-01 | `plan(target=0.95, tolerance=0.05)` | 188 | about 280 whistles; about 210 on the three core games |
| whistle precision and onset | R-RF-01 | `plan(target=0.9, tolerance=0.05)` | 294 | about 280 whistles and 296 system whistles; G05 is added if the four games hold fewer than 294 |
| horns | R-AU-05 | `plan(target=0.9, tolerance=0.1)` | 86 | about 180 horns |
| music flag | R-AU-04 | `plan(target=0.9, tolerance=0.1)` | 86 | 400 windows; the flagged share is not known and is assumed above one in four |

Numbers the requirements name, examined:

- **hand labels of whistle onsets (no number)** (R-RF-01): The 90 % rows (precision, onset) set the size: 294. Four games hold about 280, which supports the gate tolerance; three games hold about 210 and support 6 points.
- **100 calls** (R-RF-19): About right: 86 calls at the class tolerance. Per crew and per game the set can only show a distribution (29 calls per game).
- **200 labelled horns** (R-AU-05): The census of the four games gives about 180 at no extra search: 4 s per horn while the window is open.
- **100 labelled dead-ball stretches** (R-AU-04): 100 stretches hold perhaps 30 with music: recall of the flag would rest on 30. All 400 windows are flagged for 2 s each.
- **200 labelled seconds** (R-AU-06): 125 seconds at the class tolerance. Half are drawn after home scores and blocks, because random seconds are almost all "no reaction" and would test nothing.
- **a 10-minute sample per source** (R-AU-01): Ten minutes are about 1,500 words: more than the class tolerance needs, and one stretch of one game. 29 utterances of 10 s per source, spread over the games, give the same answer for half the typing (OQ-S6).

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| whistle recall | R-RF-01 | share of labelled whistles with a system whistle within 0.5 s; per reason and per game beside it Result reads: target 0.95, threshold 0.90: needs 188 whistles, about 280 exist. | `share_gate` | whistles |
| whistle precision | R-RF-01 | share of system whistles on the four games that match a labelled whistle. A system whistle while the clock runs on, outside every window, counts as false Result reads: target 0.90, threshold 0.85: needs 294 system whistles; a system near its targets gives about 296. | `share_gate` | whistles |
| whistle onset | R-RF-01 | share of matched whistles whose onset is within 0.1 s of the label Result reads: target 0.90: 280 whistles support the gate tolerance of 0.05 exactly. | `share_gate` | whistles |
| whistle latency | R-RF-19 | share of labelled calls whose stored latency (contact to whistle, contact to signal) is within 0.1 s of the hand value; the latency distribution per game and per calling official Result reads: the row gives no share; 0.90 is read, as for the onset of R-RF-01. | `share_gate` | call latency |
| horns | R-AU-05 | share of labelled horns found with the onset within 0.10 s; share with the right kind Result reads: target 0.90 at the class tolerance needs 86; about 180 exist. | `share_gate` | horns |
| arena music flag | R-AU-04 | recall over the windows he flagged and precision over the windows the system flagged Result reads: target 0.90 at the class tolerance needs 86 flagged windows on each side. | `share_gate` | music flags |
| crowd reaction seconds | R-AU-06 | share of labelled seconds on which the stored reaction flag equals the label, per stratum | `share_gate` | crowd seconds |
| commentary word errors | R-AU-01 | word error rate against the hand transcript, per source; it passes as a share: word accuracy 0.80 or more | `share_gate` | commentary words |

</details>

**Strata.** game: G01 0.25, G02 0.25, G03 0.25, G17 0.25; call kind: personal foul no shots 0.4, shooting foul 0.35, offensive foul 0.1, violation 0.15; crowd second: after home score or block 0.5, other live 0.3, dead ball 0.2; commentary source: conference replay stream 0.5, tournament replay 0.5.

**Sampling.** Windows: every stretch of the clock map in which the game clock stands, from 3 s before the stop to the start, plus 6 s each side of every dead-ball row of the play-by-play that falls where the bug is hidden. All of them on the four timing games. Whistle marks made earlier in GS-STA-02 are shown as his own marks and stay. Calls: 29 per core game from the play-by-play fouls and violations, in the shares above, kept only if the contact is seen on the main camera; an unseen one is replaced by the next of the draw and counted. Crowd seconds: 63 seconds 1 to 3 s after a home field goal or block, 37 random live seconds, 25 random dead-ball seconds; the number is reported per stratum and is not weighted to all seconds. Commentary: 29 random 10 s utterances per source, from different games.

**Left out.** stretches removed from the recording (shortened breaks): nothing to hear; whistles heard only under a replay or a studio shot: marked, kept, and left out of the latency part; a whistle from the crowd: kept as sound kind crowd_whistle, it is a false target for the system; the hold game G04.

**Pre-label.** Not allowed. By: nobody. The session cuts the windows from the clock map and draws the sound picture; it proposes no onset. Why: recall is the row. A pre-filled list of whistles hides exactly the faint ones a detector misses. Pilot: none for whistles. The nearest measurement is the screens pilot: the session found 24 to 47 % of his tags in the first run and 82 % in the second, and a pre-filled list would have hidden the rest. Afterwards: when he has finished a window, the session lists loud narrow-band sounds it finds outside his marks as "look again"; their count is reported.

**Time.** 3.57 h of active time; mean 5.1 s per label (mean over the work items below; low because 1,450 of the labels are single words; calc: 12,856 s over 2,521 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| dead-ball windows | 400 | 10 | look at the sound picture of the window with the sound on | a whistle is a bright narrow line near 4 kHz; most windows show one at a glance | assumed: timed on the first 50 windows |
| new whistle marks | 155 | 4 | click the onset; key the reason when no play-by-play row explains it. About 125 of the 280 were marked in GS-STA-02 | one click and at times one key | assumed: a point click is 2.4 s (published, research C.5) |
| horn marks | 180 | 4 | click the onset, key the kind | one click and one key | assumed: as the whistle mark |
| music flag | 400 | 2 | one key per window | one key on a window that is open | assumed: one key press |
| call latency | 86 | 26 | watch 6 s, step to the contact frame, step to the signal frame, key the official | two stepped marks and one key | assumed: his first-pass turnover item took 27.5 s (measured) |
| crowd seconds | 125 | 8 | listen to 5 s, one key | the listening sets the time | assumed: 5 s of sound and a key |
| commentary utterances | 58 | 60 | type 10 s of speech | six times the length of the speech | assumed: hand transcription is usually put at four to six times real time; timed on the first 10 |

- hours split: gate parts 1.9, other parts 1.67 (gate = windows, whistle marks and call latency. Other = horns, music, crowd and commentary (four Should rows of P2); the horn marks and the music key cost 0.42 h and are cheapest while the windows are open)

**Quality.** Agreement: time: share of re-shown whistle and horn onsets within 0.03 s of the first mark (one frame; a third of the 0.1 s the row allows); call frames within 2 frames (at least 0.95); count: share of re-shown windows with the same number of whistles (at least 0.95); class: Cohen's kappa of sound kind, horn kind and music flag (at least 0.8). Re-shown blind: 0.071 of the items (blind re-show of 60 windows with their whistles, horns and flags and of 60 calls: 180 of 2,521 labels; the 1,450 words are not typed twice). Consistency checks: CC-09 event order, CC-10 official counts, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. Reusable: the clock maps (stopped stretches) and the play-by-play dead-ball rows as the window list; the whistle marks of GS-STA-02.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| dead ball windows | census | 400 | 139 | 261 | stretches of the clock map in which the game clock stands; whistles, horns and the music flag are marked inside |
| call latency | drawn | 86 | 86 | 0 | a seeded subsample of the calls of GS-STA-06, so every call of this set is a call item of that one |

**Unlocks.** G7: whistle recall, precision and onset (R-RF-01); whistle onsets as anchors of the clock map (the merged row R-MM-03); the 86 call items that GS-STA-06 extends; the out-of-bounds plays that GS-STA-07 draws from (whistles with reason out_of_bounds).

<details><summary>Notes of the record</summary>

- The gold-v1 text asks every possession labelled for whistles. This set does that by dead-ball windows: every whistle of four games, about 1.3 h, instead of listening to 5 h of sound (OQ-S4).
- Which foul a whistle belongs to, and on whom, is the play-by-play. The link itself (R-RF-02) needs no label.
- A whistle that starts play (the ball handed to the thrower, substitutes beckoned) is a referee whistle too. It is marked and keyed administrative, so that the system is not charged a false alarm for it.
- If a 60-window re-show finds a missed whistle in more than 3 windows, the window list is not complete enough for a 95 % recall row and every window is looked at twice.
- Before the first window: check that every timing game has a sound track, and that the sound of the conference replay stream is the broadcast mix and not a silent or music-only feed.

</details>

### GS-STA-06 Officials, signals and calls

Gate or phase P2; unit event; order 22; minimum schedule: no; labeller: owner. Serves: R-DT-12, R-RF-04, R-RF-05, R-RF-08, R-RF-11, R-RF-12, R-RF-14, R-RF-16, R-RF-17.

**One label.** The item is one call: a whistle with the official who made it, his signal and the foul or violation behind it. 125 calls of the core games are labelled; 86 of them come from GS-STA-05 with contact frame, signal frame and calling official already set. Here he adds the contact mechanism, the signal code, whether contact is seen at all, and whether the play lay in the caller's primary area. Around the calls sit five small parts: the role of each official on 58 stills (lead, trail, centre) with a click on his feet, 106 rotations and post-foul switches, 63 signals that are not calls (three-point attempt, timeout, held ball), 35 block or charge calls with the defender's feet against the restricted-area arc, and the start of 125 visible counts.

**Truth.** What is seen on the main camera. A mechanism or signal that cannot be seen is labelled unseen, never guessed. The foul itself and the player charged are the play-by-play.

**How many and why.** 688 labels in 7 clusters. Cluster unit: the call; for roles the still with its three officials. Intra-cluster correlation 0.2 (two labels of one still share the camera distance and the picture quality; assumed: core statistics.params.icc_same_frame). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| role frames | officials on stills of the shared list, each with role and a click on his feet | 172 | 58 | class | `plan(target=0.9, tolerance=0.1, icc=0.5, cluster_size=3)` |  |
| rotations | rotations in live play and switches after a foul report, with kind and start frame | 106 | 106 | class | `plan(target=0.85, tolerance=0.1)` |  |
| calls | calls with mechanism, calling official, contact-seen key and primary-area flag | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| signals | signals with their code; 62 of them are the signal of a call item | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| block charge calls | block or charge calls with the defender's feet clicked at the contact frame | 35 | 35 | - | `mean_plan(sd=0.15, half_width=0.05)` | a mean arc distance error known to 0.05 m if single errors scatter by 0.15 m |
| official counts | visible counts of an official with kind and start frame | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| official distance | calls on which the caller's feet and the contact point are clicked on a frame with landmarks | 43 | 43 | - | `mean_plan(sd=0.5, half_width=0.15)` |  |
| contact seen | call items whose contact-seen key is labelled twice (re-show) and by the session blind | 100 | 100 | - | `half_width_plan(p=0.85, half_width=0.07)` | raw agreement known to 7 points, which is kappa to +-0.14 |

Per stratum: role frames: about 20 stills per core game, three officials each; rotations: 53 rotations in live play and 53 switches after a foul report; calls: 42 per core game: 50 fouls without shots, 44 shooting fouls, 12 offensive fouls, 19 violations; signals: 62 are the signal of a call item; 63 more: 25 three-point signals, 19 violation signals, 19 timeout or held-ball signals; block charge calls: all that seven games hold, up to 35; official counts: 63 throw-in counts, 50 backcourt counts, 12 closely-guarded counts.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| calling official | R-RF-05 | `plan(target=0.85, tolerance=0.1)` | 106 | 125 calls |

Numbers the requirements name, examined:

- **200 labelled seconds; 100 labelled rotations** (R-DT-12 and the merged row R-RF-15): 200 official-seconds on 67 stills count as 100 independent ones: a tolerance of 8.4 points. 172 on 58 stills meet the class tolerance. 100 rotations support 10.2 points; 106 are taken.
- **300 labelled signals** (R-RF-04 and R-RF-12): 300 signals over 63 codes are under 5 per code and 50 per group: no code and no group can be scored either way. 125 give the pooled number at the class tolerance; groups are reported with their intervals.
- **300 fouls; 200 labelled calls** (R-RF-11 and R-RF-05): The three core games hold about 110 fouls and 30 whistled violations. 125 call items are nearly all of them; 300 fouls would be eight games. Per mechanism (37 values) nothing can be shown.
- **100 labelled calls with arc distance to 0.15 m** (R-RF-08): A block or charge call comes a few times a game and this feed does not code it. 100 would mean looking through the fouls of about 25 games. 35 are taken from seven games. The clicked truth itself is good to about 0.1 m, so a 0.15 m limit can be reported, not certified.
- **100 calls; 100 labelled counts** (R-RF-16 and R-RF-17): Distance: 43 calls fix a mean error to 0.15 m. Counts: 100 support 10.6 points; 125 are taken.
- **kappa at or above 0.6 between labellers (no number)** (R-RF-14): There is no second human labeller (OQ-GL-7). The figure is his self-agreement and his agreement with the session, on 100 call items, and the pack asks 0.75, not 0.6.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| official roles and positions | R-DT-12 | share of labelled officials with the right role; distance between the stored position and the clicked one where the still has landmarks (median with its interval, against 1.0 m) Result reads: target 0.90 at the class tolerance: 172 officials on 58 stills. All crews are three-person, so "by crew size" has one group. | `share_gate` | role frames |
| rotations and switches | R-DT-12 | share of labelled rotations and post-foul switches that the system has within 1.0 s (target 0.85) | `share_gate` | rotations |
| contact mechanism | R-RF-11 | share of labelled fouls whose stored mechanism equals the label; calls labelled unseen are counted apart. That every foul has a mechanism or unseen is a count on system output | `share_gate` | calls |
| calling official | R-RF-05 | share of calls with the caller in the picture on which the stored caller equals the label (target 0.85) Result reads: needs 106 calls with the caller in view; 125 calls are labelled, so at most 19 may have him out of the picture. | `share_gate` | calls |
| signals | R-RF-04, R-RF-12 | share of labelled signals with the right code, pooled; the six groups of R-RF-04 (foul, travel, three-point attempt, timeout, jump ball, block or charge) beside it with their intervals. That every signal of the rule book has a code is a check on the vocabulary file | `share_gate` | signals |
| suspected flops | R-RF-14 | agreement on "contact seen" between his first label and his blind re-show, and between him and the session's blind label: Cohen's kappa with its interval. Flop technicals of the play-by-play need no label Result reads: 100 shared items give kappa to +-0.14 at 85 % raw agreement. | `reported` | contact seen |
| block or charge | R-RF-08 | distance of the defender's feet to the arc, system against clicked points: median with its interval, against 0.15 m; share with the right inside / on / outside class. This feed codes no charge, so "call equals play-by-play" cannot be run | `reported` | block charge calls |
| caller distance and primary area | R-RF-16 | distance from the caller to the contact point, system against clicked points, against 0.5 m (median with its interval, on 43 calls); share of calls with the right primary-area flag (target 0.80, on the 125 calls) | `reported` | official distance |
| count starts | R-RF-17 | share of labelled counts whose stored start is within 0.3 s of the marked frame (target 0.80) | `share_gate` | official counts |

</details>

**Strata.** game: G01 0.334, G02 0.333, G03 0.333; call kind: personal foul no shots 0.4, shooting foul 0.35, offensive foul 0.1, violation 0.15; signal group: foul 0.5, violation 0.15, three point 0.2, timeout or held ball 0.15; rotation kind: live rotation 0.5, foul switch 0.5; count kind: throw in 0.5, backcourt 0.4, closely guarded 0.1.

**Sampling.** Calls: the 86 calls of GS-STA-05 and 39 more from the same seeded draw of fouls and violations on the core games. Signals: the signal of every second call item, plus 63 drawn from play-by-play three-point attempts, violations, timeouts and held balls where the official is in the picture. Role stills: the first 58 frames of the shared list of stills that carry landmarks. Rotations: the switch after 53 random fouls; 53 rotations in live play, found by watching the lead through half-court possessions of GS-STA-04 in seeded order. Block or charge: every foul of seven games is looked at (about 250); each one that is a block or charge call at the restricted area is kept. Counts: from the throw-ins and backcourt possessions of GS-STA-04 in which the counting official is in the picture.

**Left out.** calls and signals seen only in a replay (his rule 5); he may watch the replay to decide a mechanism, the frames are marked on live footage; officials outside the picture: the role or caller stays empty and the item is counted; stills without six landmarks, for any distance; the hold game G04.

**Pre-label.** Not allowed. By: nobody for classes, frames and roles. The play-by-play gives the list of fouls and the player charged. Why: every field here is a class or a frame judged by eye, the kind of label on which the session was measured well below the 0.90 the policy asks. Pilot: screens pilot of 11 Nov: exact type right on 17 of 41, coverage on 20 of 41, and confidence did not predict correctness. No pilot exists for signals, mechanisms or roles. Afterwards: the session labels every call item blind once the guide chapter exists; the pairs give the agreement figure of R-RF-14 and a "look again" list.

**Time.** 3.64 h of active time; mean 19.04 s per label (mean over the work items below; calc: 13,101 s over 688 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| role stills | 58 | 15 | click the feet of each official in view, key the role | three clicks and three keys | assumed: a point click is 2.4 s, each further one 0.9 s (published); the role needs a look at the play |
| rotations and switches | 106 | 30 | find the move, mark its start, key the kind | the search sets the time: a possession is watched for the lead | assumed: his first-pass turnover item took 27.5 s (measured) |
| call items from the whistle set | 86 | 10 | key the mechanism and the signal code; frames and caller exist | two class keys from long lists | assumed: timed on the first 30 |
| new call items | 39 | 24 | watch 8 s, key the caller, the mechanism and the signal code | three keys after one viewing | assumed: near his 27.5 s per turnover item (measured) |
| contact-seen key | 125 | 2 | one key per call item | one key on an open item | assumed: one key press |
| primary-area flag | 125 | 4 | one key per call item, by the chart of the guide | a look at where the caller stands | assumed: timed on the first 30 |
| other signals | 63 | 15 | find the official, mark the signal start, key the code | one mark and one key | assumed: his median gap between turnover saves is 13.6 s (measured) |
| looking through fouls for block or charge | 250 | 6 | one look per foul clip | a yes or no on a 4 s clip | assumed: timed on the first 50 |
| block or charge marks | 35 | 45 | step to the contact frame, click both feet and six landmarks, three keys | eight clicks and a stepped mark | assumed: 8 clicks at 0.9 to 2.4 s (published) and a 12 s stepped mark |
| caller distance clicks | 43 | 20 | click the caller's feet, the contact point and six landmarks | eight clicks | assumed: 8 clicks at 0.9 to 2.4 s (published) |
| count starts | 125 | 13 | find the official, mark the first swing of the arm, key the kind | one mark and one key | assumed: his median gap between turnover saves is 13.6 s (measured) |

- hours split: gate parts 0, other parts 3.64 (no gate reads this set; it is not in the minimum schedule)

**Quality.** Agreement: class: Cohen's kappa of mechanism, signal code, role and contact seen, each on the re-shown call items (at least 0.75); identity: share of re-shown calls with the same calling official (at least 1); time: share of re-shown rotation and count-start marks within 0.3 s (at least 0.9); point: median distance between two clicks of one official's feet, in metres on the floor (at most 0.1). Re-shown blind: 0.145 of the items (blind re-show of 100 call items (the kappa of R-RF-14 needs 100 shared items) on a set of 688 labels; they carry the mechanism, the signal and the caller as well). Consistency checks: CC-03 numbers on the roster, CC-09 event order, CC-10 official counts, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. Reusable: the 86 call items of GS-STA-05; the landmarks of the shared stills; the play-by-play foul rows.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| calls | drawn | 125 | 105 | 20 | call kind is the play-by-play proposal (this feed has no foul type); he keys the real kind |
| block charge scan | drawn | 250 | 244 | 6 | fouls of the seven games of the set, in seeded order; block or charge is found by eye |

**Unlocks.** officials' roles and rotations (R-DT-12, K24); signal and mechanism rows of P2; the primary-area and distance inputs of the referee rows.

<details><summary>Notes of the record</summary>

- Blocked until the officials' manual is read into the guide: roles, primary areas and rotation triggers are defined there (OQ-S5). The calls part (mechanism, signal, caller) does not wait for it.
- R-RF-16 asks a referee expert. Staff are excluded (OD-GL-4): the owner labels the primary-area flag by the chart, and the result is reported as his reading.
- K24 asks roles at 1 Hz and at 10 Hz around whistles. The stills test the 1 Hz roles; the calling official of the 125 call items tests the role at the whistle.
- Clicked distances are good to about 0.1 m on a still with six landmarks (GS-VIS-09). The 0.15 m of R-RF-08 is nearer to that than the one third the pack asks, so the row is reported, not passed.
- Flop labels stay private and are never published (D22).

</details>

### GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays

Gate or phase P1; unit event; order 21; minimum schedule: no; labeller: owner. Serves: R-DT-13, R-DT-14, R-DT-14b, R-DT-14c, R-DT-15, R-DT-19, R-ST-23, R-EV-15b, R-MM-06, R-BL-09.

**One label.** The item is one restart. For a free throw: who stands in which lane space and who leaves early, and for the routine the frame the shooter gets the ball, the release frame and his dribbles. For a throw-in: who gets the first pass, the frame the ball is at the thrower's disposal and the frame it leaves his hands, and for a frontcourt throw-in the formation and the spot. For a ball out of bounds: who touched it last, on which frame, why, and where it left the court. For a timeout: the set run and the defense shown on the next possession. For the opening tip: the two jumpers. Which restart follows which event, and after which timeout, is the play-by-play; side, court half and team of a throw-in are already in GS-STA-04.

**Truth.** What is seen on the main camera at the restart. Players are named by jersey number against the play-by-play lineup.

**How many and why.** 608 labels in 7 clusters. Cluster unit: the restart; one free throw per trip. Intra-cluster correlation 0.2 (would apply to two labels of one restart; the draw takes one item per restart; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| ft formations | free throws with the player in every lane space and who leaves early | 65 | 65 | class | `plan(target=0.95, tolerance=0.1)` |  |
| ft routines | free-throw attempts with receive frame, release frame and dribble count | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| throw in first pass | throw-ins of GS-STA-04 with the first-pass target | 65 | 65 | class | `plan(target=0.95, tolerance=0.1)` |  |
| throw in counts | throw-ins with the at-disposal frame and the release frame | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| frontcourt throw ins | frontcourt throw-ins with formation and designated spot | 106 | 106 | class | `plan(target=0.85, tolerance=0.1)` |  |
| after timeout possessions | the first possession after every timeout of seven games, with set family and defense shown | 98 | 7 | - | `census(count_per_cluster=14, clusters=7)` | the policy plan asks 106; seven games hold about 98 |
| opening tips | the two jumpers of the opening tip | 16 | 16 | - | `census(count_per_cluster=1, clusters=16)` | the coded gold games other than the hold game; all 16 have a play-by-play |
| oob plays | balls out of bounds with last toucher, touch frame and cause | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| exit points | out-of-bounds plays with the exit point and six landmarks clicked | 35 | 35 | - | `mean_plan(sd=0.3, half_width=0.1)` |  |

Per stratum: ft formations: one free throw of 65 of about 84 trips on the four timing games; ft routines: 86 attempts on the same trips; throw in first pass: 65 of the 188 inbounds of GS-STA-04; throw in counts: 86 throw-ins, first those whose first touch GS-STA-01 marks; frontcourt throw ins: 106: about 15 per game on seven games; after timeout possessions: every one of seven games, about 14 per game; opening tips: one per game on the 16 coded gold games other than the hold game; oob plays: 86 from the whistle list of GS-STA-05, G05 added if short; 35 of them with the exit point.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| throw-in spot | R-DT-19 | `plan(target=0.95, tolerance=0.1)` | 65 | about 70 of the 106 frontcourt throw-ins |
| after-timeout labels at the policy | R-EV-15b | `plan(target=0.85, tolerance=0.1)` | 106 | about 98 on seven games |
| jumpers at the policy | R-DT-15 | `plan(target=0.95, tolerance=0.1)` | 65 | 16 opening tips on the coded gold games |

Numbers the requirements name, examined:

- **200 labelled out-of-bounds plays; exit point on 50 plays** (R-BL-09): 200 plays are ten or more games of them. 86 meet the class tolerance and come from the whistle list at no search cost. 35 clicked exit points fix a mean error to 0.1 m; 50 would fix it to 0.08 m.
- **50 free throws** (R-MM-06 with the merged row R-PL-08): 50 attempts support a tolerance of 14 points. 86 are taken.
- **jumper ids correct in 95 % (no number)** (R-DT-15): A game has one jump ball; held balls go to the arrow. The whole pool gives 35. The number is reported with its exact interval.
- **set and scheme labels agree at 85 % (no number)** (R-EV-15b): Seven games hold about 98 timeouts. One more game would reach 106; the eighth gold game is the hold game, so the row is read at 0.107.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| free-throw lane occupants | R-DT-13 | share of labelled free throws on which every lane space has the right player; who leaves early beside it | `share_gate` | ft formations |
| free-throw routine | R-MM-06 | share of labelled attempts whose routine time (ball received to release) is within 0.2 s; dribble count within 0 beside it Result reads: the merged row R-PL-08 asks the same on 50 free throws. | `share_gate` | ft routines |
| throw-ins found, with attributes | R-DT-14 | share of labelled throw-ins that the system has; share with side, half and team (GS-STA-04), the after-timeout flag (play-by-play) and the first-pass target all right | `share_gate` | throw in first pass |
| five-second throw-in count | R-DT-14b | share of labelled throw-ins whose stored count (ball at disposal to release) is within 0.5 s | `share_gate` | throw in counts |
| special-situation times | R-ST-23 | share of the same throw-ins whose stored times (at disposal, first legal touch) are within 0.2 s; the last-60-s clock audit is read on GS-STA-01 | `share_gate` | throw in counts |
| throw-in formation | R-DT-14c | share of labelled frontcourt throw-ins with the right formation (target 0.85) | `share_gate` | frontcourt throw ins |
| throw-in spot | R-DT-19 | share of the same throw-ins after a foul or violation with the right designated spot (target 0.95) Result reads: needs 65 at the class tolerance; about 70 of the 106 follow a foul or violation. | `share_gate` | frontcourt throw ins |
| after-timeout set and defense | R-EV-15b | share of labelled after-timeout possessions with the right set family, and with the right "defense changed" flag (target 0.85). Points on the possession are the play-by-play Result reads: about 98 possessions support a tolerance of 0.107, just outside the 0.10 of the policy. | `share_gate` | after timeout possessions |
| jumpers | R-DT-15 | share of opening tips with both jumpers right (target 0.95). The match of jump balls and held balls to the play-by-play needs no label Result reads: 16 tips (the coded gold games other than the hold game) support a tolerance of 0.188: the row can fail on them, it cannot pass at the policy. Pack 0.1.0 took 35 tips, most of them from recordings without a gold-v1 code (development games of the build and interim games of gold v0). | `share_gate` | opening tips |
| out-of-bounds plays | R-BL-09 | share of labelled plays with the right last toucher (target 0.90); cause and touch time beside it; exit point against the clicked point on 35 plays (median with its interval, against 0.30 m). The awarded team is the play-by-play | `share_gate` | oob plays |

</details>

**Strata.** game: G01 0.334, G02 0.333, G03 0.333; free throw trip: two shots 0.6, one and one 0.2, and one 0.15, three shots or technical 0.05; throw in place: backcourt end line after score 0.5, sideline 0.3, frontcourt baseline 0.2; frontcourt throw in: baseline 0.4, sideline 0.6; timeout kind: team 0.383, media 0.617.

**Sampling.** Free throws: one attempt of 65 random trips for the lane spaces; 86 attempts of the same trips for the routine. Throw-ins: from the 188 inbounds of GS-STA-04; the 86 with count marks are taken first among those whose first touch GS-STA-01 marks, so that three times of one throw-in come from two sittings. Frontcourt throw-ins: from the possession cuts tagged baseline or sideline out of bounds, 15 per game on seven games. After-timeout possessions and opening tips: all of them. Out-of-bounds plays: the whistles of GS-STA-05 keyed out_of_bounds, in the order of the draw; the exit point on the first 35 whose frame shows six landmarks. The game shares hold for the parts drawn on the core games; the other shares are natural and assumed until the play-by-play of each game is counted.

**Left out.** restarts not shown on the main camera (a replay runs over many throw-ins): counted, not labelled; lane spaces hidden by the camera angle: the space is marked unseen; technical free throws with an empty lane, for the lane part; the hold game G04.

**Pre-label.** Allowed. By: official record only: the play-by-play gives the list of free throws, timeouts and tips, the after-timeout flag and the ten players on the court as the pick list for every jersey number. Why: a pick list of ten cuts the keying; the choice stays his. No formation, set, toucher or frame is proposed. Condition: nothing the session judges is pre-filled. A class proposal opens only after a blind pilot of 30 items of that class at 0.90. Never shown: a set or formation name from the session (type right on 17 of 41 in the screens pilot); lineups as truth for who stands where.

**Time.** 4.13 h of active time; mean 24.431 s per label (mean over the labels of the record: the work items below over 608 labels; calc: 14,854 s of work items over 608 labels (pack 0.1.1)).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| free-throw lane spaces | 65 | 40 | read up to seven numbers off the lane, key who leaves | seven picks from a list of ten | assumed: 5 s per number read; timed on the first 20 |
| free-throw routines | 86 | 20 | two stepped marks and a dribble count | two marks on a still shot | assumed: 8 s per stepped mark as in GS-VIS-08 |
| first-pass targets | 65 | 8 | one number on a clip that GS-STA-04 already cut | one pick | assumed: timed on the first 30 |
| throw-in counts | 86 | 18 | two stepped marks | two marks and a short look | assumed: 8 s per stepped mark |
| formations and spots | 106 | 12 | look at the set-up, two keys | two class keys on a still | assumed: his dead-ball turnover class took 12.4 s (median, measured) |
| after-timeout possessions | 98 | 45 | watch the possession, key the set family and the defense | a full viewing and two tactical classes | assumed: between his turnover item (27.5 s) and half of a screens possession (3.3 min), both measured |
| opening tips | 16 | 12 | two numbers | two picks on one still | assumed: 5 s per number read |
| out-of-bounds plays | 86 | 22 | watch 5 s, mark the last touch, key the toucher and the cause | one stepped mark and two keys | assumed: near his 27.5 s per turnover item (measured) |
| exit points | 35 | 20 | seven clicks | the exit point and six landmarks | assumed: 7 clicks at 0.9 to 2.4 s (published) |

- hours split: gate parts 0, other parts 4.18 (no gate reads this set; it is not in the minimum schedule. The after-timeout part alone is 1.23 h)

**Quality.** Agreement: identity: share of re-shown items with the same player in every field (lane spaces, first-pass target, last toucher, jumpers) (at least 1); time: share of re-shown routine, count and touch marks within 2 frames (at least 0.9); class: Cohen's kappa of formation, spot, cause and set family (at least 0.75); point: median distance between two clicks of one exit point, in metres on the floor (at most 0.1). Re-shown blind: 0.192 of the items (blind re-show of 60 time items (routines and counts) and 60 class and number items (lane spaces, formations, touchers): 120 of 624). Consistency checks: CC-03 numbers on the roster, CC-08 named-spot membership, CC-09 event order, CC-10 official counts, CC-12 live main camera only.

**Exists already.** none. The screens tool holds a start tag per possession cut (live, transition, baseline or sideline out of bounds), made from the play-by-play. Reusable: those tags as the list of frontcourt throw-ins; the inbounds of GS-STA-04; the clock starts of GS-STA-01; the whistles of GS-STA-05.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| ft formations | drawn | 65 | 65 | 0 |  |
| after timeout possessions | census | 98 | 82 | 16 | on the games with a possession cut; the source-tier replay adds its own once its cut exists |
| frontcourt throw ins | drawn | 106 | 106 | 0 | frame: possessions that start from a dead ball other than a made basket; backcourt ones are rejected by his key |
| opening tips | census | 16 | 16 | 0 | one item per recording of the coded gold games that can give it: 16 exist; no development game gives one |

**Unlocks.** free-throw and throw-in formations (R-DT-13, R-DT-14); the special-situation layer (R-ST-23); after-timeout rows once GS-TAC-10 has its set vocabulary; out-of-bounds attribution (R-BL-09).

<details><summary>Notes of the record</summary>

- The after-timeout part waits for the set chapter of GS-TAC-10 and the defense chapter of GS-TAC-08: the same vocabulary, the same guide. It is the costliest part (1.2 h) and the first to cut if the row stays "to calibrate".
- Half of the timeouts are media timeouts, and the conference replays shorten breaks. The possession after the break is in the recording; the huddle is not.
- Positions of the other eight players at the tip (R-DT-15) are read from tracking against the landmarks of the tip frame on the three core games: three stills, added to the shared list of stills.
- The exit point is clicked on a frame with six landmarks. The clicked truth is good to about 0.1 m, one third of the 0.30 m the row allows.
- A burned inbound or an end-of-game bucket by time left (R-ST-23) is a count on stored fields; the labels give the three times those fields rest on.

</details>

### GS-STA-08 Substitution times and lineups from video

Gate or phase G3; unit event; order 7; minimum schedule: yes; labeller: owner. Serves: R-SY-16, identity_pack:substitution_timing.

**One label.** One label is one substitution window: a dead ball in which the play-by-play logs at least one substitution. He marks the frame on which the first new player steps onto the court, reads the numbers of who came in and who went off, and keys whether the play-by-play rows are right. If the change is not shown (a replay or a cut break covers it), he reads the numbers of the new players at the first live picture after it. At the start of each half he confirms all ten players once. From then on the lineup of every possession is known by video, and the gap between the play-by-play time and the step-on frame is the lag the identity pack waits for.

**Truth.** Who is on the court, by jersey number on the picture. The play-by-play is the claim that is checked.

**How many and why.** 259 labels in 7 clusters. Cluster unit: the substitution window and the stint that follows it: a wrong lineup is wrong for every possession until the next change. Intra-cluster correlation 0.9 (two possessions of one stint share one lineup; assumed: by construction near 1; the test therefore counts stints, not possessions). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| sub windows | every substitution window of seven games | 245 | 7 | - | `census(count_per_cluster=35, clusters=7)` | the lag share needs 215 shown windows; seven games hold about 245, of which about 196 are shown |
| period start lineups | the ten players on the court at the start of each half | 14 | 7 | - | `census(count_per_cluster=2, clusters=7)` |  |

Per stratum: sub windows: about 35 per game on seven games; stage 1 is G01 and the replay, 70 windows; period start lineups: two per game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| lag share to 3 points | identity_pack:substitution_timing | `half_width_plan(p=0.95, half_width=0.03)` | 215 | about 196 shown windows of 245: +-3.1 points |
| lineup row at the policy | R-SY-16 | `plan(target=0.98, tolerance=0.02)` | 507 | 259 stints on seven games; 507 would be about 15 games |

Numbers the requirements name, examined:

- **98 % of possessions of the pilot games** (R-SY-16): Two games have about 270 possessions but only 74 stints. With no wrong stint at all they bound the error share at 4 %, not 2 %. The row needs 149 clean stints to be shown and 507 to be passed with the usual power. Seven games give 259: the row is read with the bound at 0.95 (OQ-S3).
- **at least 5 substitution windows per game on at least 5 games** (identity_pack:gold_sample): 25 windows say whether a lag lies inside the window to +-10 points: not enough to tune sub_window_s. Stage 1 (two games, about 56 shown windows) gives +-6 points; all seven give +-3.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| substitution lag | identity_pack:substitution_timing | step-on time minus the play-by-play time through the clock map: median, 90th, 95th and 99th percentile and the largest; share within 3 s and within 8 s (sub_window_s); split by kind of dead ball. For windows not shown: the time to the first number read Result reads: about 196 shown windows give a share near 0.95 to +-3 points. | `reported` | sub windows |
| play-by-play row errors | identity_pack:substitution_timing | share of windows whose rows are wrong, missing, extra or in the wrong dead ball, with its interval; beside the published 2.87 % | `reported` | sub windows |
| lineups against video | R-SY-16 | share of possessions whose system lineup equals the video lineup. Interval on stints: one data point per window and per period start. Every difference between play-by-play time and video time is listed Result reads: target 0.98. 259 stints support a tolerance of 0.03: the bound is read at 0.95, not at the 0.96 of the policy. | `share_gate` | sub windows |
| starting lineups | R-SY-16 | period starts on which the system has a wrong player on the court: the count of n Result reads: the row names 98 % of stints, not a zero, so the period starts are no zero rule of their own: the count is reported with its exact bound and the row is read on the stints. | `reported` | period start lineups |

</details>

**Strata.** game: G01 0.143, G02 0.143, G03 0.143, G05 0.143, G06 0.143, G07 0.143, G17 0.142; visibility: shown 0.8, not shown 0.2; dead ball: timeout 0.35, free throws 0.3, other dead ball 0.35; players changed: one 0.4, two 0.3, three or more 0.3.

**Sampling.** A census: every dead ball of the seven games in which the play-by-play logs a substitution, in game order, because each window starts from the lineup the one before left. The seven games are the six identity games and the 1080p replay. Stage 1 is G01 and the replay (70 windows, 0.6 h): it gives the first lag distribution at both resolutions, as OQ-GL-1 asks. The strata are natural shares, assumed until the play-by-play of each game is counted, and are reported, not steered. The clip of a window runs from the whistle that stops play to the first live second after it.

**Left out.** changes made during a break that the recording cut out: the window keeps visibility not_shown and gives no lag; a number that cannot be read at all in the stint: the player is marked unread and the stint leaves the lineup test; the hold game G04.

**Pre-label.** Allowed. By: official record only: the play-by-play rows of the window (who in, who off, the clock second) are shown as the claim to check. Why: the claim is what the test is about. He must read each new number on the picture before the item can be saved; a row cannot be accepted unseen. Condition: no frame is proposed and no row is accepted without a number read. The session proposes nothing of its own. Never shown: the play-by-play time as the time of the change; a lineup from the tracker under test.

**Time.** 2.03 h of active time; mean 28.22 s per label (mean over the work items below; calc: 7,308 s over 259 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| windows shown | 196 | 32 | watch the dead ball at double speed (15 s), mark the step-on (5 s), read the numbers in and off (10 s), one key | the dead ball must be watched to find the change | assumed: his first-pass turnover item took 27.5 s (measured); a window has 2.3 players to read |
| windows not shown | 49 | 14 | jump to the first live picture, read the new numbers | two or three number reads | assumed: 5 s per number read |
| period starts | 14 | 25 | read ten numbers | ten reads from a pick list | assumed: 2.5 s per pick with the lineup shown |

- hours split: gate parts 2.03, other parts 0 (stage 1 (G01 and the replay) is 0.58 h and answers the lag question on its own)

**Quality.** Agreement: identity: share of re-shown windows with the same players in and off (at least 1); time: share of re-shown step-on marks within 0.5 s (15 frames): the lag is read in seconds, so the 2-frame rule of the pack does not fit (at least 0.95). Re-shown blind: 0.232 of the items (60 windows are re-shown blind (60 of 259); the lag is a time and needs its own re-show sample). Consistency checks: CC-01 five per team, CC-03 numbers on the roster, CC-04 one place per player, CC-10 official counts, CC-12 live main camera only.

**Exists already.** none. Reusable: the play-by-play substitution rows and lineups as the claim; the clock maps to place each dead ball.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| sub windows | census | 245 | 260 | 0 | natural shares: {"dead_ball": {"free_throws": 0.3, "other_dead_ball": 0.412, "timeout": 0.288}, "players_changed": {"one": 0.519, "three_or_more": 0.238, "two": 0.242}} |

**Unlocks.** the third identity input: substitution time in the feed against video (sub_window_s); R-SY-16 lineups from video; the on-court pick list that the jersey and identity sets check against (CC-03); with GS-VIS-05, the decision of OQ-GL-1 on the dense identity set.

<details><summary>Notes of the record</summary>

- Order 6: it is cheap, it needs no vision gold, and its answer decides a parameter of the identity pack before the costly identity set starts.
- R-ID-03 and R-ID-09 check lineups against the play-by-play without labels. This set is the only place where the play-by-play itself is checked.
- The 98 % row cannot be passed at the policy tolerance on fewer than about 15 games. Seven games read it at 0.95; a failure is still visible (8 or more wrong stints of 259 fail it).
- On 720p recordings some numbers will not be readable at the step-on. Then the number is read later in the stint; the step-on frame stays.

</details>

## 3. Tactics sets (phases P2 to P5 and the movement grammar)

Fourteen records, written on 2 Dec 2026 and revised on 4 Dec 2026 (review loop 1): the turnover recall is read on what can show it, gold v0 is re-labelled blind, the screens fields follow the grammar, the shot-spot check moved before milestone M1 and the timed runs moved to the track clips (GS-VIS-10). 14 sets, 7,319 labels, 52.39 h.

| Set | One label is | Gate | Order | Labels | Hours | Pre-label | Agreement |
|---|---|---|---|---|---|---|---|
| GS-TAC-01 Turnovers (gold v0 into v1) | item | P2 | 5 | 268 | 1.40 | not allowed | class 0.75 |
| GS-TAC-02 Screens (atomic tags) | possession | P3 | 19 | 500 | 14.92 | not allowed | class 0.75 |
| GS-TAC-03 Cuts and movement primitives | event | P3 | 24 | 1,793 | 6.56 | not allowed | class 0.75 |
| GS-TAC-04 Ball actions (passes, drives, shots, dribble moves) | event | P2 | 23 | 882 | 3.87 | allowed | class 0.75 |
| GS-TAC-05 Footwork, contests, rebounds and hustle | event | P2 | 30 | 532 | 3.09 | allowed | class 0.75 |
| GS-TAC-06 Post touches, seals and post defense | event | P3 | 27 | 88 | 0.86 | not allowed | class 0.75 |
| GS-TAC-07 Matchups, help, switches and closeouts | interval | P4 | 26 | 873 | 3.83 | not allowed | class 0.75 |
| GS-TAC-08 Scheme state per possession (the possession census) | possession | P4 | 20 | 675 | 3.62 | allowed | class 0.75 |
| GS-TAC-09 Transition phases, numbers and roles | possession | P2 | 25 | 312 | 4.19 | allowed | class 0.75 |
| GS-TAC-10 Sets, alignments and systems | chance | P3 | 28 | 269 | 2.76 | not allowed | class 0.75 |
| GS-TAC-11 How a chance starts (advance, first pass, first action, matchups) | chance | P3 | 29 | 184 | 2.70 | allowed | class 0.75 |
| GS-TAC-12 Named-spot checks on film | event | baseline 1 | 4 | 293 | 1.24 | not allowed | class 0.75 |
| GS-TAC-13 Rated decisions and doubled timing marks | event | P5 | 31 | 385 | 2.38 | not allowed | time 0.9 |
| GS-TAC-14 Coach reactions, conduct gestures, bench counts | clip | P5 | 32 | 265 | 0.98 | allowed | class 0.75 |

### GS-TAC-01 Turnovers (gold v0 into v1)

Gate or phase P2; unit item; order 5; minimum schedule: no; labeller: owner. Serves: R-EV-30, movement_grammar:ball_actions.

**One label.** One item is one turnover candidate: a play-by-play turnover row, a caption hit, or an event the session found and he accepted. The label says what kind it is (live ball with a steal, live ball without a steal, dead ball, not a turnover), who is charged, who gets the steal, and apart from that who touched the ball first (deflector), who ended with it (recoverer) and who committed an offensive foul. It follows the official statistics rule and the final ruling. Gold v0 holds 202 such items on 11 games. For v1 the 40 items the session resolved alone are confirmed by him, the 25 exhibition items are redone in full, 137 stay as they are, and every turnover of the three core games is added (about 66). That turnovers and steals happened and to whom they are credited is the official record; no label repeats it.

**How many and why.** 268 labels in 14 clusters. Cluster unit: the item (one event; the same event twice is one item, his rule 7). Intra-cluster correlation 0.2 (would apply to two items of one possession; there is one; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| gold v0 | the frozen list of 24 Oct 2026 | 202 | 1 | class | `census(count_per_cluster=202, clusters=1)` | one fixed list; it is not a sample of turnovers |
| v0 reconfirm | items of gold v0 decided by the session alone and never shown to him again, outside the exhibition; he labels them blind | 40 | 1 | report | `census(count_per_cluster=40, clusters=1)` |  |
| v0 exhibition redo | every item of the exhibition game: no play-by-play, 16 of 25 session-resolved, 9 marked not a turnover | 25 | 1 | report | `census(count_per_cluster=25, clusters=1)` |  |
| core census | every turnover candidate of the three core games | 66 | 3 | report | `census(count_per_cluster=22, clusters=3)` | 730 flagged items on 34 games are 21.5 per game |

Per stratum: gold v0: 202 items on 11 games: 137 kept, 40 labelled again blind, 25 redone; core census: about 22 per core game, both teams.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| live-ball recall at the policy | movement_grammar:ball_actions | `plan(target=0.8, tolerance=0.1)` | 125 | 164 play-by-play turnover rows with a steal on the fifteen coded games with a play-by-play (no label; results/gold_test/sampler.json measured_counts); 132 leave 125 after an excluded share of 5 %. The census of the core games holds 32 of them: reported, not a gate |

Numbers the requirements name, examined:

- **at least 50 instances per class from at least 5 games** (R-ST-10; config/movement_grammar/ball_actions.yaml item ba_validation_plan): Gold v0 holds 97 live-ball and 87 dead-ball items from 11 games, but it is a list of flagged items and cannot serve recall. 50 shows a failure, not a pass. Recall is gated on the play-by-play steal rows of fifteen games (no label) and reported on the census.
- **gold or labelled sample (no number)** (R-EV-30): 202 flagged items would support a tolerance of 0.06 if they were a sample; they are not, so the attribution fields are reported. The 66 census items alone support 0.14, the 32 live-ball ones among them 0.19: enough to list differences, not to gate.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| official counts and the list of differences | R-EV-30 | per core game and team: turnovers and steals of the system against the play-by-play (no label), and every difference listed with his label and the rule that decided it. On the census the share of play-by-play turnover rows he keeps as turnovers, and the events he adds Result reads: the row gives no target. A census has no sampling error inside the three games; 66 items say little about other games. | `reported` | core census |
| attribution fields | R-EV-30 | share of gold items on which the system has the same kind, charged player and steal credit (proposed target 0.90); deflector and recoverer beside it; the 15 not-a-turnover items alone: the system must create no turnover on them Result reads: reported as "on flagged items", never as a gate: gold v0 is a list of items that were flagged because they were found, with no inclusion probability, so a share on it says nothing about turnovers nobody flagged. Pack 0.1.0 called this a share gate. | `reported` | gold v0 |
| live-ball turnover detector | movement_grammar:ball_actions | recall of live_ball_turnover plus turnover_abstention (target 0.80), matched within 2.0 s, in two readings. (a) On his census of the core games: every live-ball turnover he keyed. (b) On the play-by-play: every turnover row with a steal row at the same clock on the coded games with a play-by-play, which costs no label. Precision of detector hits against the census of the core games; the abstention reasons against his kinds Result reads: Pack 0.1.0 read recall on 97 live-ball items of gold v0 plus about 31 of the census. Gold v0 cannot serve recall (core versioning.gold_v0): 76 % of those items were flagged because they were found. Reading (a) is the census alone: 32 live-ball rows on three games support a tolerance of 0.19, so it is reported with its interval and is not a gate. Reading (b) is the gate: the play-by-play of the fifteen coded games with one holds 164 turnover rows with a steal (132 are needed: 125 at the class tolerance and room for an excluded share of 5 %). The official record is the truth for "a steal was credited" (core truth_sources.official_box_score); how often such a row is not a live-ball turnover on film is measured on the census and printed beside the number. Precision reads the census alone and is reported. | `share_gate` | core census |

</details>

**Strata.** list: gold v0 0.754, core census 0.246; kind in v0: live steal 0.475, dead ball 0.431, not a turnover 0.074, other 0.02; half in v0: first half 0.589, second half 0.401, overtime 0.01.

**Sampling.** No draw. Gold v0 is taken whole. The census takes every play-by-play turnover row of G01 to G03, every caption hit, and every missing-event candidate the session finds in its own blind pass of those games (shown to him without a kind). If a core game is one of the 11 games of gold v0, its v0 items count for both parts and are not shown twice. The kind shares are those of gold v0 and are reported, not steered.

**Left out.** replay and review-centre footage: a clip that shows only a replay is returned as misaligned (his rule 5); the hold game G04; the 535 items of the session's first pass on 23 more games: never gold, they order the queue only; items marked unsure stay in the list and are read by no test.

**Pre-label.** Not allowed. By: nobody yet. Every item is shown blind: the play-by-play gives the type and the two teams' lineups as pick lists, and no kind is proposed. The session rates every item blind beside him; when 30 items it rated 85 or more have been keyed by him and at least 27 of them agree, the kind may be proposed at 85 or more, never "not a turnover" (core protocol.pre_label_policy). Why: the pilot holds 22 items at confidence 85 or more, under the floor of 30 the policy sets, and the one-sided 95 % lower bound of 21 of 22 is 0.82, under the 0.90 it asks. Pack 0.1.0 opened the pre-label on that pilot. Condition: every flagged item is shown, with or without a proposal: the four misses were the items a proposal would have hidden. Pilot: blind, 36 items, 11 Nov 2026: kind right on 21 of 22 at confidence 85 or more, 6 of 9 at 70-84, 0 of 5 below 70; all 4 not-a-turnover cases missed; 1.2 minutes and about 15 thousand tokens per item. Never shown: not a turnover: the session missed all four, so it never proposes it and never drops an item; charged player, steal credit, deflector, recoverer, offensive foul: no pilot measured them; any kind at confidence below 85; the session's resolution of a gold v0 item before he has keyed it: 30 of the 40 session-resolved items outside the exhibition were resolved at confidence 75 to 82, the band in which the pilot was right on 6 of 9.

**Time.** 1.40 h of active time; mean 18.74 s per label (mean over the 268 items: 137 cost nothing more; calc: 5,023 s of the work items over 268 items).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| label session-resolved items blind | 40 | 42.7 | one item of gold v0 that the session resolved alone, shown like a new item: the clip and the pick lists, no resolution. After he has keyed it, a difference from the session's resolution is shown once as "look again" | his time per disputed item | measured: second pass of 24 Oct 2026, 45 items (core budget.params.owner_s_turnover_hard_item) |
| redo the exhibition items | 25 | 60 | one caption-only item, with questions to him (his rule 10) | no play-by-play row to lean on; above his hard-item time | assumed: items with a typed note took him 50 s (measured); timed on the first 10 |
| census of the core games | 66 | 27.5 | one new item | his first-pass time per item | measured: first pass of 24 Oct 2026, 195 items (core budget.params.owner_s_turnover_item) |

**Quality.** Agreement: class: Cohen's kappa of the kind on re-shown items, with raw agreement and the confusion table; owner against the session beside it (at least 0.75); identity: share of re-shown items with the same charged player and the same steal credit (at least 1). Re-shown blind: 0.224 of the items (blind re-show of 60 items after at least 7 days, drawn across the kinds; the session labels all 268 blind as the second rater). Consistency checks: CC-03 numbers on the roster, CC-09 event order, CC-10 official counts, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** 202 items on 11 games: 146 decided by him (101 first pass, 27 accepted proposals, 18 own second-pass labels), 56 by the session's resolution. Kinds: live steal 96, dead ball 87, not a turnover 15, other 4. Reusable: 137 items as they are, as test labels only. 40 after his confirmation. The 25 exhibition items are redone. By the pilot rates about 12 of the 56 session-resolved items are wrong.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| core census | census | 66 | 58 | 8 | play-by-play turnover rows; caption hits and the session's missing-event candidates are added when the census opens |

**Unlocks.** gold v0 becomes gold: the only set that exists is finished in about 55 minutes; R-EV-30: the turnover and steal attribution audit; the turnover rules of the ball-actions family get their first check on film.

<details><summary>Notes of the record</summary>

- What is kept, what is redone. Kept: 137 owner-decided items outside the exhibition. Labelled again, blind: 40 session-resolved items outside the exhibition (pack 0.1.0 showed him the session's resolution; 30 of the 40 were resolved below confidence 85). Redone: all 25 exhibition items (16 of them session-resolved). The core index speaks of 56 confirmations in 40 minutes; with the exhibition redo it is 65 items in about 55 minutes.
- Official data serve the count. "Turnovers and steals equal the play-by-play" needs no label (core truth_sources.official_box_score). Labels serve what the record cannot: events it lists that are not turnovers on film (15 of 202), events it misses, and who touched and recovered.
- Live ball without a steal is about 1 in 97 live turnovers. He does not label it from intuition (his rule 9): the tool shows the manual rule for it.
- Gold v0 is a list of flagged items. It gives no recall of turnovers nobody flagged. The census does, for three games (32 live-ball rows: reported). The gate reading of recall uses the play-by-play steal rows of the fifteen coded games with a play-by-play, which cost no label; the 2,700 and more games of play-by-play held since Dec 2026 give the base rates (live share, steals per game) but no recall, because recall needs the film.
- No frame is marked. The detector is matched within 2.0 s, and the clip second is enough for that.

</details>

### GS-TAC-02 Screens (atomic tags)

Gate or phase P3; unit possession; order 19; minimum schedule: no; labeller: owner. Serves: R-ST-02, R-ST-29, R-ST-30, R-ST-33, R-PS-15, R-CH-03, R-CH-04, R-CO-09, R-DF-07, R-DF-16, movement_grammar:screens, movement_grammar:bigs.

**One label.** Every screen of a sampled possession as one atomic tag, in the owner's own tool and schema: family, type, screener, user, time, the user's read, the screener's action, the exit, the coverage. A combination (Spain, Ram, screen the screener as a set, a stagger, an elevator, a double or double drag) is derived from its atomic tags and is never the type of a tag: each of its screens gets its own single-screen type and the field combination names what it belongs to. The sampling unit is the possession and every screen in it is tagged, so a detector hit with no tag is a false positive and a possession marked "none" counts. A second pass adds a few attribute fields on 200 ball screens.

**How many and why.** 500 labels in 5 clusters. Cluster unit: possession (every screen in it is tagged; two screens of one possession share the tracking and the defence). Intra-cluster correlation 0.2 (two screens of one possession; assumed: core statistics.params.icc_same_possession; measured on the first batch (OQ-GL-9)). Cluster size 2, design effect 1.2.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| ball screens | on-ball and hand-off screens: the K04 gate set | 300 | 5 | class | `census(count_per_cluster=60, clusters=5)` | the floor K04 names: 300 screens from 5 games |
| off ball screens | off-ball screens of the same possessions; they come with the ball screens at 2 to 3 (20 of his first 50 tags) | 200 | 5 | class | `census(count_per_cluster=40, clusters=5)` |  |
| detection recall | tagged ball screens the recall row of R-ST-02 needs | 128 | 64 | class | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=2)` |  |
| attribute pass | ball screens that get the attribute fields and the two frame marks | 200 | 5 | class | `census(count_per_cluster=40, clusters=5)` | the 200 the attribute rows name |

Per stratum: ball screens: 60 per game (on-ball and hand-off); off ball screens: 40 per game; possessions: about 238 possessions looked at, 48 per game, half of them opponent possessions.

<details><summary>Tests, derived sizes and examined numbers</summary>

Numbers the requirements name, examined:

- **300 screens from 5 games, fine coverage at least 75 %** (decision K04; R-DF-16): Kept: it is an owner decision and it is more than the 162 the test needs. What it shows: inside the five games, fine accuracy to 5 points (a pass at tolerance 0.07). Across games only 76 effective screens: 10 points. As a bare point rule it passes a classifier at exactly 75 % in 53 % of runs, so the gate reads the lower bound. With 13 fine classes it holds 23 screens per class on average: no fine class can be judged alone.
- **at least 50 instances per class from at least 5 games** (R-ST-10; config/movement_grammar screens and bigs): The tool has 35 types: 35 x 50 = 1,750 tags, and his first 50 tags hold 16 of the 35 types, 7 of them once. Rare types cannot reach 50 (R-ST-10 allows "all instances found"). And 50 shows a failure, not a pass. Proposed: the three families and every type with 125 tags or more are scored alone; the rest is reported with intervals and pooled as "other".
- **200 labelled ball screens** (R-ST-29, R-ST-30, R-ST-33, R-CH-04, R-CO-09): Kept: 200 is above the 150 a class row needs and supports a tolerance of 0.09.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| screen detection | R-ST-02, movement_grammar:screens | recall of tagged ball screens by the strict rule (target 0.85) and precision of strict detector hits against the tags (target 0.90), a hit matching a tag within 1.0 s with the same screener and user; off-ball screens reported per type Result reads: recall needs 128 tagged ball screens, precision 104 detector hits in tagged possessions: both inside the 300. | `share_gate` | ball screens |
| ball-screen coverage, coarse and fine (K04) | R-DF-16 | accuracy of the coarse class (four classes, target 0.85) and of the fine class (target 0.75) over tagged ball screens; each fine class beside it with its interval; drop depth within 0.5 m on 100 screens Result reads: read as lower bound >= 0.65 for the fine gate (OQ-GL-5); 162 would be enough for that, K04 names 300. | `share_gate` | ball screens |
| off-ball screen coverage | R-DF-07 | accuracy of the coverage of off-ball screens (target 0.80) | `share_gate` | off ball screens |
| screener action and the bigs labels | movement_grammar:bigs | per screener action (roll, short roll, pop, slip, ghost, re-screen): precision and recall of the bigs family against the action field; a class is scored alone from 125 tags, else reported | `share_gate` | ball screens |
| ball-screen attributes | R-ST-29, R-ST-30, R-ST-33, R-PS-15, R-CO-09 | share of ball screens with the right arrival code, spacing tags, direction, targeted defender and call gesture (targets 0.75 to 0.85) | `share_gate` | attribute pass |
| screen timing | R-CH-03, R-CH-04 | share of screens whose measured screen-to-move delay is within 80 ms of the two hand-marked frames (target 0.80) Result reads: 80 ms is 2.4 frames at 30 fps and each hand mark is +-1 frame: the label noise is as large as the tolerance. The row can be reported, not gated, until the marks are doubled (re-show) and their spread is known. | `share_gate` | attribute pass |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; possession start: live 0.7, trans 0.1, blob 0.1, slob 0.1; defense look: man 0.85, zone or press 0.15.

**Sampling.** Stratified random sample of possessions from the play-by-play cut of each game, by offense team and start type (the start type and the defensive look are proposed from the play-by-play and corrected by his tag). He tags every screen of a sampled possession, or marks it "none". Possessions are added per game, in the seeded order, until the game holds 60 ball screens and 40 off-ball screens; at 2.1 tags per possession that is about 48 possessions per game. The game that already carries his 50 tags is G05, and its tagged possessions are kept if the draw would have reached them; the rest of its draw is new. The attribute pass takes 40 ball screens per game at random from the tagged ones. Every possession stores its inclusion probability.

**Left out.** possessions without a main-camera view of the half court for most of their length (GS-VIS-11); replay footage: a screen seen only in a replay is not tagged (his rule 5); the hold game G04; screens while the ball is out of bounds are tagged but reported apart.

**Pre-label.** Not allowed. By: nobody for the tag fields. The session cuts the clips, orders the possessions and proposes the start type from the play-by-play. Why: the session's screen tags are not good enough to show, and a prefilled type would pull his label toward it. Pilot: measured twice against his 50 tags. 7 Nov: recall 0.24-0.47, family, type and coverage unreliable. 11 Nov, blind, 24 possessions: 82 % of his screens found, 67 % of the session's tags matched one of his, family 37 of 41, screener and user about 90 %, exact type 17 of 41, screener action 14 of 32, coverage 20 of 41; confidence did not predict type correctness. After he has tagged: the session's own blind tags become a "look again" list: a possession in which it saw a screen that he did not tag is shown to him once more, without the session's type. It finds 82 % of his screens, so it is a completeness check, never a label.

**Time.** 14.92 h of active time; mean 107.4 s per label (mean over the labels of the record: the work items below over 500 labels; calc: 53,700 s of work items over 500 labels (pack 0.1.1)).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| tagging pass | 450 | 106 | one atomic tag. 500 tags are asked and the 50 he made on G05 are kept, so 450 are new | his active time per tag | measured: tag timestamps of his first session, 50 tags, gaps over 600 s dropped; he also gave tool feedback in that session, so it is an upper value |
| attribute pass | 200 | 30 | six attribute fields and two frame marks on one ball screen he has already tagged | he knows the play; the fields are single keys, the marks need frame stepping | assumed: about his time per turnover item (27.5 s, measured). Timed on the first 20 |

**Quality.** Agreement: class: on re-shown possessions: share of screens found both times (same screener and user within 1.0 s); Cohen's kappa of family, type, action and coverage on the screens found both times; raw agreement and the confusion table beside each (at least 0.75); time: share of re-marked screen frames within 2 frames (attribute pass) (at least 0.9). Re-shown blind: 0.12 of the items (blind re-show by the owner of whole possessions: the policy asks at least 60 tags, which is 29 possessions (12 % of 238) and about 1.8 h. The session tags every possession blind as the second rater). Consistency checks: CC-03 numbers on the roster, CC-09 event order, CC-10 official counts, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** 50 tags on one game (MSU offense): 18 possessions tagged, 6 marked no screen; 20 off-ball, 18 on-ball, 12 hand-off. Two tags carry type values from before the atomic rule (a Ram and a screen-the-screener combination) and must be re-tagged as their atomic screens. Reusable: 48 tags as they are, as test labels only, if that game is G05; the coverage field of 23 of them holds a route (under, over) and needs the coverage added (OQ-GL-6).

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| possessions to tag | drawn | 240 | 240 | 0 | 48 possessions per game (the record: about 238 possessions looked at, 48 per game, half of them opponent possessions); he tags until 60 ball screens and 40 off-ball screens per game, 500 tags in all. blob and slob are one stratum here: he keys which |

**Unlocks.** R-ST-02: the screen detector on film (the movement grammar's largest open item: ball-screen recall); K04: the gate that lets fine coverages be shown; the bigs family (screener actions) and the coverage rows of the defense family; baseline 2 (movement grammar): thresholds chosen on 3 SportVU games get their first held-out check.

<details><summary>Notes of the record</summary>

- The coverage field of the tool mixes three things. drop, hedge, switch and blitz say what the screener's defender did; under and over say which way the on-ball defender went; ice says where the on-ball defender stood before the screen (the grammar: "[pre: ice | ...] -> ... -> [drop_coverage | show | blitz | switch]", and the coarse class "from the X-big slot"). K04's four coarse classes are of the first kind. Pack 0.1.0 put ice with the first kind and mapped it to contain_drop; an ice with the big up at the level is a show. Since 0.1.1 ice is a value of on_ball_pre and the coverage of that screen is keyed from the big. Of his 44 coverage values so far 23 are under or over: those screens have no coverage class yet (to-do TD-08).
- Eleven of the tool's 35 types have no item of that name in the screens grammar (slot, horns, pistol, empty, logo, gortat, zoom, chin, floppy, gut, runner): enums.maps.screen_type_to_grammar. The detector cannot be scored on a type it does not emit; those tags score family and coverage only.
- His tags so far are MSU offense. Coverage is a property of a defense, and MSU's own defense is on the opponent's possessions: half of the sample (OQ-GL-8).
- Not gold for tuning: the grammar plans to fit the screen thresholds "on gold". Those fits use development games (core game_pool.split_rules.tuning), not these five.
- Hours: 16.4 h is 8 weeks at 2 h a week, more than any vision gate set. 106 s per tag is a first-session figure; at 60 s the set costs 10 h. A first stage of 162 ball screens (about 270 tags, 8 h) already opens the coarse and the fine gate at tolerance 0.10; the step to 300 buys the tolerance of 0.07.
- This set does not wait for the vision gold: it needs clips and the play-by-play only, and he is already tagging.

</details>

### GS-TAC-03 Cuts and movement primitives

Gate or phase P3; unit event; order 24; minimum schedule: no; labeller: owner. Serves: R-ST-01, R-ST-18, R-ST-28, R-ST-36, R-PL-20, movement_grammar:cuts, movement_grammar:kinematics.

**One label.** One label is one off-ball movement of one attacker: the player, the kind (a cut or a relocation word of the cuts family), the frame he starts to go, the frame he arrives or stops, what set it off, and whether he changed direction hard. The sampling unit is a focal player in a possession: the tool marks one attacker and he tags every cut and relocation of that player from the start of the possession to its end. Because everything of the focal player is tagged, a detector hit on him with no tag is a false positive. Two cheap parts ride beside it: a two-second window of one player keyed with how he moves (forward run, slide, crossover run, backpedal), and later a blind audit of detector hits for the fifteen named cuts. Speed bands (jog, run, sprint) are not labelled: film gives no speed truth.

**How many and why.** 1,793 labels in 5 clusters. Cluster unit: the focal player in one possession (his moves share the defence and the tracking of that possession). Intra-cluster correlation 0.2 (two moves of one player in one possession; assumed: core statistics.params.icc_same_possession; measured on the first batch (OQ-GL-9)). Cluster size 3, design effect 1.4.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| focal events | every cut and relocation of the focal player in 167 possessions | 501 | 167 | class | `census(count_per_cluster=3, clusters=167)` | the 500 primitives R-ST-01 names |
| cod cuts | tagged cuts with the hard-change flag | 106 | 106 | class | `plan(target=0.85, tolerance=0.1)` |  |
| shared primitive marks | fake hand-off, dribble-at and weave in the same possessions | 42 | 167 | report | `census(count_per_cluster=0.25, clusters=167)` | assumed: one in four possessions holds one; counted on the first 40 |
| locomotion windows | 2 s windows of one marked player with one key | 500 | 500 | class | `plan(target=0.8, tolerance=0.1, strata=4)` |  |
| class hit audit | stage 2, after the detector has run on the five games: 50 of its hits per named cut, drawn at random | 750 | 15 | report | `census(count_per_cluster=50, clusters=15)` | the 50 per cut that R-ST-28 and the cuts family name |

Per stratum: focal events: 167 focal players, about 33 per game, about 3 tags each; shared primitive marks: every one seen in the same 167 possessions; locomotion windows: 125 per class as keyed, 100 windows per game; class hit audit: 50 hits per named cut, fewer where the detector has fewer.

<details><summary>Tests, derived sizes and examined numbers</summary>

Numbers the requirements name, examined:

- **500 labelled primitives** (R-ST-01): Kept. The test needs 149 at the class tolerance; 500 support a tolerance of 0.05 on the pooled number and let the four class groups reach 125 each.
- **at least 50 labelled instances per cut or primitive** (R-ST-18, R-ST-28, R-ST-36; config/movement_grammar/cuts.yaml): The cuts family has more than 40 kinds; 50 hand-found instances of each would be over 2,000 tags, and rare cuts do not occur 50 times in five games (R-ST-10 allows all instances found). 50 shows a failure, not a pass. Taken: 50 audited hits per named cut for precision, 125 windows per locomotion class, the pooled 500.
- **100 labelled cuts** (R-PL-20): 106 of the tagged cuts carry the flag; no further label.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| primitives overall | R-ST-01 | recall of his tags by the detector and precision of detector hits on focal players, each against 0.85, a hit matching a tag with the same player and kind within 0.5 s of the onset; F1 with a cluster bootstrap interval beside them; four class groups (rim cuts, perimeter relocations, screen exits, named set cuts) each alone when it holds 125 tags | `share_gate` | focal events |
| named cuts, one by one | R-ST-28, movement_grammar:cuts | per named cut: precision of the detector on 50 audited hits (target 0.80), and recall on the focal tags of that cut where there are any. A cut is scored alone only from 125; below that it is reported with its exact interval and marked unvalidated Result reads: the audit gives precision only. Recall per cut needs hand-found instances, and the focal sample holds a handful of each rare cut. | `share_gate` | class hit audit |
| shared offense primitives | R-ST-18 | per primitive, recall and precision. Pop, short roll, ghost, hand-off, elevator, stagger, double and double drag are read on the tags of GS-TAC-02 (type and action fields). Fake hand-off, dribble-at and weave are read on the marks of this set Result reads: about 42 marks for three primitives: none reaches the 50 the row names. | `reported` | shared primitive marks |
| locomotion classes | R-ST-36, movement_grammar:kinematics | per class (forward run, defensive slide, crossover run, backpedal): share of windows he keys with that class that the system gives the same class (target 0.80), and the other way round. The torso-facing error is read on GS-VIS-02 | `share_gate` | locomotion windows |
| changes of direction | R-PL-20 | share of tagged cuts on which the stored change-of-direction event agrees with his flag (target 0.85) | `share_gate` | cod cuts |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; possession start: live 0.7, trans 0.1, blob 0.1, slob 0.1; focal position: guard 0.4, forward 0.4, center 0.2; locomotion phase: offense half court 0.25, defense half court 0.25, offense transition 0.25, defense transition 0.25.

**Sampling.** Focal part: possessions from the play-by-play cut in the seeded order of the game, by offense team and start type; in each the tool draws one of the four attackers without the ball, by the position group of the public roster. The MSU possessions he has tagged for screens (GS-TAC-02) come first in the order, so that he knows the play. Window part: an instant of live main-camera play is drawn in each of the four phases, then one of the ten players; a window is skipped when the player is out of frame. Audit part: for each named cut, 50 detector hits drawn at random among all hits of that cut on the five games; the audit is blind to the detector's class. Every item stores its inclusion probability.

**Left out.** the player with the ball: his moves are drives and dribbles (GS-TAC-04); screen setting and screen use: they are screen tags (GS-TAC-02); speed bands and top speed: no film truth (core out_of_scope R-DT-08, R-PC-05); possessions without a main-camera view for most of their length; replay footage; the hold game G04.

**Pre-label.** Not allowed. By: nobody for the kind and the frames. The session cuts the clips, draws and marks the focal player and offers the pick list. Why: no blind pilot exists for cuts, and on the nearest label type the session was not usable: exact screen type right on 17 of 41. Pilot: none for cuts or locomotion. Nearest measured type: screen tags, blind, 11 Nov 2026 (family 37 of 41, exact type 17 of 41, confidence did not predict correctness). A pilot of 30 focal players opens with the set. After he has tagged: the session's blind tags of the same focal players become a "look again" list, shown without a kind. Never shown: the kind of a cut; an onset or end frame; the detector's class in the hit audit.

**Time.** 6.56 h of active time; mean 13.17 s per label (mean over the work items; calc: 23,610 s over 1,793 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| focal players | 167 | 70 | one possession watched for one player, about three tags | an 18 s clip watched twice and three tags with two frames each | assumed: between his turnover item (27.5 s) and his screens possession (3.3 min), both measured; timed on the first 20 |
| shared primitive marks | 42 | 10 | one mark with two players and a frame | seen while watching the focal player | assumed: his fastest turnover class took 9.7 s (median, measured) |
| locomotion windows | 500 | 5 | one key on a 2 s loop | a class key on a short loop | assumed: a frame class on a still is put at 4 s in GS-VIS-11; timed on the first 100 |
| hit audit | 750 | 12 | one clip with the player marked, one pick | a pick among sixteen on a 4 s clip | assumed: his dead-ball turnover class took 12.4 s (median, measured) |

**Quality.** Agreement: class: on re-shown focal players: share of moves found both times (same player within 0.5 s); Cohen's kappa of the kind on those; kappa of the locomotion class and of the audit pick (at least 0.75); time: share of re-marked onset frames within 2 frames; the test itself matches at 0.5 s (at least 0.9). Re-shown blind: 0.1 of the items (blind re-show of 20 focal players (about 60 tags), 60 windows and 60 audit items). Consistency checks: CC-03 numbers on the roster, CC-09 event order, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. The exit field of his off-ball screen tags (curl, fade, straight, reject) names the cut after a screen on 20 tags of one game. Reusable: the exit field of GS-TAC-02 as a cross-check of screen-exit cuts on shared possessions; nothing else exists.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| focal possessions | drawn | 167 | 167 | 0 |  |

**Unlocks.** R-ST-01: the first check of the cut and relocation detectors on film; the cuts and kinematics families of the movement grammar (baseline 2); the lift, drift, shake and fill instances that GS-TAC-12 times.

<details><summary>Notes of the record</summary>

- First stage: the 167 focal players, the shared marks and the 500 windows, 4.1 h. The hit audit (2.5 h) cannot start under the build freeze: it needs detector hits on the five games.
- F1 is not a share. The gate reads recall and precision each as a share against the F1 target; both passing implies the F1 target. F1 itself is printed with a bootstrap interval over focal players.
- A cut is tagged by what he did, not by the set it belongs to. A UCLA cut in a set that is not UCLA is still cut_ucla. Sets are GS-TAC-10.
- Not gold for tuning: the cuts family plans to fit thresholds on film. Those labels come from development games by the same chapter of the guide.

</details>

### GS-TAC-04 Ball actions (passes, drives, shots, dribble moves)

Gate or phase P2; unit event; order 23; minimum schedule: no; labeller: owner. Serves: R-EV-02, R-EV-05, R-EV-06, R-EV-07, R-EV-23, R-EV-24, R-EV-25, R-EV-26, R-EV-27, R-EV-28, R-PS-14, R-PC-17, R-ST-26, R-ST-31, R-ST-32, movement_grammar:ball_actions.

**One label.** Three passes over film. (1) The chain pass: on 60 sampled chances he tags every pass (passer, receiver, role, height, hands, delivery, no-look) and on 144 chances every drive (driver, start frame, direction, side, hand, result), the number of ball reversals and the frame of the first paint touch. Because every pass and drive of a sampled chance is tagged, a detector hit with no tag is a false positive. (2) The shot pass: 270 shots from the play-by-play list, 135 jump shots and 135 layups or dunks, each with shot family, footwork or finish subtype and shooting hand. (3) The dribble pass: 100 touches with three or more dribbles, every move in them typed. Fakes and lobs are marked where he sees them; they are too rare to size. That a shot was taken, made or missed, by whom and for how many points is the play-by-play.

**How many and why.** 882 labels in 5 clusters. Cluster unit: the chance for passes (three passes of one chance share the defence and the tracking); the shot, the drive and the touch elsewhere. Intra-cluster correlation 0.2 (two passes of one chance; assumed: core statistics.params.icc_same_possession; measured on the first batch (OQ-GL-9)). Cluster size 3, design effect 1.4.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| passes | every pass of 60 chances with all pass fields | 175 | 59 | class | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=3)` |  |
| drives | every drive of 144 chances | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` | assumed: 0.6 drives per chance, so 144 chances hold 86; counted on the first 40 and the scan is re-sized |
| drive direction | drives that the direction row needs | 65 | 65 | class | `plan(target=0.95, tolerance=0.1)` |  |
| chance counts | chances with the reversal count | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| paint touch marks | chances with the frame of the first paint touch | 60 | 60 | report | `half_width_plan(p=0.8, half_width=0.1)` |  |
| jumpers | jump shots with family, footwork and hand | 135 | 135 | class | `plan(target=0.75, tolerance=0.1)` |  |
| finishes | layups and dunks with family, subtype and hand | 135 | 135 | class | `plan(target=0.75, tolerance=0.1)` |  |
| shooting hand players | MSU players with 10 or more clear releases among the shot items | 10 | 1 | report | `census(count_per_cluster=10, clusters=1)` |  |
| dribble moves | every move of 100 touches with three or more dribbles | 149 | 100 | class | `plan(target=0.75, tolerance=0.1, icc=0.2, cluster_size=1.5)` |  |
| fakes | every fake he sees in the 144 chances, with the defender's reaction | 36 | 144 | report | `census(count_per_cluster=0.25, clusters=144)` | assumed: one fake in four chances; counted on the first 40 |
| lobs | every lob pass of the five games | 20 | 5 | report | `census(count_per_cluster=4, clusters=5)` | assumed: four per game |

Per stratum: passes: 60 chances, 12 per game, about 3 passes each; drives: 86 drives found in 144 chances (about 29 chances per game); chance counts: 86 of the 144 chances; paint touch marks: 60 of the chances that have a paint touch; jumpers: 27 jump shots per game; finishes: 27 layups or dunks per game; dribble moves: 100 touches, about 1.5 moves each; fakes: every fake seen in the 144 chances; lobs: every lob of the possessions flagged in GS-TAC-08.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| shot family at the policy | R-EV-07 | `plan(target=0.85, tolerance=0.1)` | 106 | 270 shot items |
| pass recall at the policy | R-EV-02 | `plan(target=0.95, tolerance=0.1, icc=0.2, cluster_size=3)` | 91 | 175 passes |
| fakes at the policy | R-EV-24, R-EV-25 | `plan(target=0.8, tolerance=0.1)` | 125 | about 36; 125 would need about 500 chances scanned (3.5 h) |
| lobs at the policy | R-ST-26 | `plan(target=0.8, tolerance=0.1)` | 125 | about 20 on five games |

Numbers the requirements name, examined:

- **300 labelled dribble moves, passes, finishes, jumpers; 30 or 20 per class** (R-EV-05, R-EV-23, R-EV-26, R-EV-27, R-EV-28): Five rows name 300 each: 1,500 labels for five pooled shares. 135 (175 for passes) meet the class tolerance; the step to 300 buys 0.065 instead of 0.10 and costs about 3 h more. A class with 20 or 30 instances is reported; it can show a tolerance of 0.23 at best.
- **100 labelled drives; 200 chances; 200 labelled fakes; 100 labelled lobs** (R-PS-14, R-ST-32, R-EV-24, R-EV-25, R-ST-26): 86 drives and 86 chances are taken for the two 0.90 rows. Fakes and lobs cannot be found in such numbers without scanning ten games or more; they are reported.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| passes found and typed | R-EV-02, movement_grammar:ball_actions | recall of tagged passes (target 0.95) and precision of detected passes in tagged chances, passer and receiver right; role right on found passes (target 0.85). Beside it, per class of the ball-actions family that the tags hold: pass, drive, post-up, catch-and-shoot against pull-up Result reads: recall needs 91 passes and the role 149; both are inside the 175. | `share_gate` | passes |
| pass delivery | R-EV-26 | share of tagged passes with hands, delivery and the no-look flag right (target 0.80), where the passer is at readable size. Release height is not labelled (no height truth on film) | `share_gate` | passes |
| drives found | R-EV-06 | recall of tagged drives (target 0.90); direction right on found drives (target 0.95, read on its part of 65). The help fields are computed from tracks and are not labelled here | `share_gate` | drives |
| drive hand | R-PS-14 | share of tagged drives with the right hand (target 0.90), drives keyed not_visible apart | `share_gate` | drives |
| ball reversals | R-ST-32 | share of chances whose reversal count equals his (target 0.90) | `share_gate` | chance counts |
| first paint touch | R-ST-31 | share of marked chances whose first paint touch is within 0.20 s of his frame, reported with its interval; the row names no share | `reported` | paint touch marks |
| shot family | R-EV-07 | share of the 270 shot items with the right family (target 0.85), weighted back to the natural share of jump shots and finishes. The contest fields are GS-TAC-05; release r and theta are positions, not labels Result reads: needs 106; 270 are labelled. | `share_gate` | jumpers |
| jump-shot footwork | R-EV-28 | share of jump shots with the right footwork class (target 0.75); step-back agreement with the shot type beside it, with its count | `share_gate` | jumpers |
| finish subtype | R-EV-27 | share of layups and dunks with the right subtype (target 0.75); each subtype beside it with its count | `share_gate` | finishes |
| shooting hand per player | R-PC-17 | MSU players with 10 or more clear releases in the shot items: stored hand equal to the hand he keyed on most of them. Passes only with 0 differences Result reads: 0 of 10 bounds the share of right players at 0.74 only: a roster is ten players. | `zero_gate` | shooting hand players |
| dribble moves | R-EV-05, R-EV-23 | share of typed moves with the right type (target 0.75) over the eleven types; each type beside it with its count | `share_gate` | dribble moves |
| fakes | R-EV-24, R-EV-25 | recall and precision of fakes in the scanned chances, the reaction class, and the reaction latency within 2 frames, each with its exact interval Result reads: about 36 fakes support a tolerance of 0.18: the rows can fail on them, they cannot pass. | `reported` | fakes |
| lobs | R-ST-26 | recall of lob passes he marked, with its exact interval Result reads: about 20 lobs on five games; the 100 the row names are about 25 games of them. | `reported` | lobs |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; chance start: live 0.7, trans 0.1, blob 0.1, slob 0.1; shot kind: jump shot 0.5, layup or dunk 0.5; shot result: made 0.45, missed 0.55.

**Sampling.** Chances: from the play-by-play cut in the seeded order of the game, by offense team and start type. The first 60 get the chain pass; the drive scan goes on to 144 or until 86 drives are tagged. A chance already labelled in full for control state (GS-STA-04) is taken first where its stratum is open, so that the in-flight intervals are there. Shots: from the play-by-play shot rows, half jump shots and half layups or dunks (in play about 0.6 and 0.4), makes and misses in their natural share; the pooled family share is weighted back. Dribble touches: among the touch items of GS-VIS-08 with three or more dribbles, then further touches of the scanned chances. Lobs: every possession with the lob flag of the possession census (GS-TAC-08). Every item stores its inclusion probability.

**Left out.** hand-offs: screen tags of GS-TAC-02; release height, ball speed, arc: no height truth on film (core out_of_scope R-CG-11, R-MM-04); pass speed, distance and lane openness: computed from tracks; replay footage; chances without a main-camera view; the hold game G04.

**Pre-label.** Allowed. By: official record only: the play-by-play gives the shot list with shooter, result and the provider's shot word, and the ten players on the court as the pick list for every jersey number. Why: the shot list costs nothing and a pick list of five cuts the keying. Nothing the session judges is shown. Condition: no pass, drive, type, subtype or frame is proposed. A class proposal opens only after a blind pilot of 30 items of that class at 0.90. Never shown: a pass role or a dribble-move type from the session (exact screen type was right on 17 of 41); the provider's shot word as the shot family: it is a sampling aid; a frame.

**Time.** 3.87 h of active time; mean 15.81 s per label (mean over the work items; calc: 13,943 s over 882 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| chain-pass chances watched | 60 | 20 | one chance watched once | an 18 s clip and the load | assumed: 4,456 possession cuts on 33 games; their mean length is not measured |
| pass tags | 175 | 12 | two picks from five and four keys | no frame is stepped | assumed: his dead-ball turnover class took 12.4 s (median, measured) |
| drive-scan chances watched | 84 | 20 | one further chance watched for drives | as the chain-pass chance | assumed: as above |
| drive tags | 86 | 15 | driver, a stepped start frame and four keys | one stepped mark at about 8 s and the keys | assumed: a stepped mark is put at 8 s in GS-VIS-08 |
| reversal counts | 86 | 3 | one number | counted while watching | assumed: one key press |
| paint touch frames | 60 | 8 | one stepped mark | as a stepped mark | assumed: GS-VIS-08 |
| shot items | 270 | 14 | family, footwork or subtype, hand | a 5 s clip and three keys | assumed: his median gap between turnover saves is 13.6 s (measured) |
| dribble moves | 149 | 15 | type and a stepped frame | slow motion is needed to tell the types | assumed: timed on the first 30 |
| fakes | 36 | 20 | kind, reaction and two frames | two stepped marks | assumed: 2 x 8 s and the keys |
| lobs | 20 | 10 | passer, receiver, result | the possession is already found | assumed: timed with the set |

**Quality.** Agreement: class: Cohen's kappa of pass role, shot family, footwork, finish subtype and dribble-move type on re-shown items, with the confusion tables; on re-shown chances the share of passes and drives found both times (at least 0.75); identity: share of re-shown passes and drives with the same players (at least 1); count: share of re-shown chances with the same reversal count (at least 0.9); time: share of re-marked drive, paint-touch and move frames within 2 frames (at least 0.9). Re-shown blind: 0.204 of the items (blind re-show of 20 chain-pass chances (about 60 passes), 60 shot items and 40 touches (about 60 moves)). Consistency checks: CC-03 numbers on the roster, CC-07 legal transitions, CC-09 event order, CC-10 official counts, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. Reusable: the play-by-play shot rows as the shot list; the touch items of GS-VIS-08 (pass start, catch, dribble count, hand); the fully labelled possessions of GS-STA-04.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| chain pass chances | drawn | 60 | 60 | 0 |  |
| drive scan chances | drawn | 144 | 144 | 0 |  |
| shot items | drawn | 270 | 270 | 0 | the same items carry the contest keys (GS-TAC-05), the rim defender and landing flag (GS-TAC-07) and the spot key (GS-TAC-12) |

**Unlocks.** R-EV-02, R-EV-06: passes and drives on film, the base of every chance row of P3; the ball-actions family of the movement grammar (baseline 2); the shot fields that the value layer reads (R-EV-07).

<details><summary>Notes of the record</summary>

- What a pass label is: passer, receiver and the attributes. Its two frames (release, catch) are GS-VIS-08; they are not marked again.
- What a drive label is: the driver, the frame of the first dribble of the drive, direction (baseline, middle, top, straight), side, hand, result. The 3 m gain of R-EV-06 is the tracker's; he tags what a coach would call a drive, and the rule is tested against that.
- Dribble-move types and fakes have no detector yet: the grammar says they cannot be seen from positions and need the ball height and hand keypoints. Their labels wait in the full schedule, not in the minimum.
- R-PC-17 asks 100 % of MSU players. Ten players cannot show more than "at least 74 %"; the row is a zero rule on a census of the roster.
- The lob part needs the possession census of GS-TAC-08, which the index orders after this set. The other parts do not wait.

</details>

### GS-TAC-05 Footwork, contests, rebounds and hustle

Gate or phase P2; unit event; order 30; minimum schedule: no; labeller: owner. Serves: R-EV-09, R-EV-19, R-EV-20, R-EV-29, R-DQ-17, R-DT-16, R-DT-21, R-DT-22.

**One label.** Five small parts, each riding on items another set has already opened. Contest: on 125 of the shot items of GS-TAC-04, whether the closest defender has a hand up and the contest class. Rebounds: 106 missed shots with who boxes out whom and whether the rebound is contested, 62 of them with the point where the ball is secured. Deflections: every deflection and loose-ball recovery seen in the 144 chances of the chain pass. Assists: 150 made baskets of home games with the pass that led to them, by a video rule fixed before the first one is keyed. Footwork: 125 touches that start a dribble from a hold, stepped frame by frame for stop type, pivot foot, first step and a lifted pivot. Steals, blocks and charges as credited are the official record.

**How many and why.** 532 labels in 5 clusters. Cluster unit: the shot, the miss, the made basket, the touch: one item each. Intra-cluster correlation 0.2 (would apply to two items of one possession; the draws take one; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| contest form | shot items with the hand-up flag and the contest class | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| rebound items | missed shots with box-out pairs and the contested flag | 106 | 106 | class | `plan(target=0.85, tolerance=0.1)` |  |
| rebound landings | missed shots with the secured frame and the clicked point | 62 | 62 | report | `mean_plan(sd=0.4, half_width=0.1)` | assumed spread of the error 0.4 m; a mean error known to 0.1 m |
| deflection marks | deflections and loose-ball recoveries in the chain-pass chances | 26 | 144 | report | `census(count_per_cluster=0.18, clusters=144)` | assumed: 24 deflections per game over 135 possessions |
| assist audit | made baskets of home games with the assist by the video rule | 150 | 3 | report | `census(count_per_cluster=50, clusters=3)` | the 150 per venue that R-DQ-17 names |
| footwork touches | touches that start a dribble from a hold | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |

Per stratum: contest form: 125 of the 270 shot items of GS-TAC-04; rebound items: 106 missed shots, about 21 per game; deflection marks: every one seen in the 144 chain-pass chances; assist audit: 50 made baskets with a visible prior pass per home game, three home games; footwork touches: 125 touches, 25 per game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| pivot foot at the policy | R-DT-21 | `plan(target=0.85, tolerance=0.1)` | 106 | 125 touches |
| deflection recall at the policy | R-EV-09 | `plan(target=0.8, tolerance=0.1)` | 125 | about 57; 125 would need about 700 possessions scanned (five whole games, 3.3 h) |

Numbers the requirements name, examined:

- **300 labelled shots; 200 labelled events, touches, starts** (R-EV-19, R-DT-16, R-DT-21, R-DT-22): 125 meet the class tolerance for each. One sample of 125 touches serves the three footwork rows, which name 200 each. The step to 200 buys 0.08 instead of 0.10 and costs 0.8 h of frame stepping.
- **100 labelled misses; 100 events per type** (R-EV-20, R-EV-29): 62 clicked points fix a mean error to 0.1 m. Six hustle types at 100 each are 600 events; box-outs and contested rebounds come with the 106 misses, deflections and loose balls are reported, charges and screen assists need no label.
- **150 made baskets with a visible prior pass per venue** (R-DQ-17): Kept for the home venue. The interval is over games: three home games give at most 60 effective baskets, so the gap is known to about 10 points. No other venue has three gold games; the row stays open for them.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| contest form | R-EV-19 | share of shots with the right hand-up flag (target 0.85) and the right contest class (target 0.80). The hand-to-ball distance in 3-D is not labelled | `share_gate` | contest form |
| rebound landing point and inside position | R-EV-20 | median distance between the stored landing point and his click, tested as the share within 0.50 m at or above one half; the two inside-position counts beside it | `percentile_gate` | rebound landings |
| box-outs and contested rebounds | R-EV-29 | share of missed shots on which the stored box-out pairs and the contested flag equal his (target 0.85). Screen assists are derived from the tags of GS-TAC-02 and the play-by-play makes; charges drawn are the official record | `share_gate` | rebound items |
| deflections and loose balls | R-EV-09, R-EV-29 | recall of his deflection and loose-ball marks (target 0.80), with its exact interval; deflections that end in a steal are read on the deflector field of GS-TAC-01. Steals and blocks against the play-by-play need no label Result reads: about 26 marks and the 31 live-ball census items of GS-TAC-01 support a tolerance of 0.15: the row can fail, it cannot pass. | `reported` | deflection marks |
| stat-crew gap for assists | R-DQ-17 | at the home venue: assists by the video rule minus assists credited, per 100 made baskets with a visible prior pass, with an interval from resampling whole games. Steals come from GS-TAC-01 and blocks from the missed-shot items | `reported` | assist audit |
| footwork events | R-DT-16, R-DT-21, R-DT-22 | on labelled touches: precision of detected footwork events (a hit with no gold event is a false positive, target 0.80); stop type right (0.80); pivot foot right (0.85, needs 106); first-step direction within 20 degrees at the median; the lifted-pivot flag equal to his (0.80). Screen contact is read on GS-TAC-02 and box-out contact on the rebound items | `share_gate` | footwork touches |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; shot kind: jump shot 0.5, layup or dunk 0.5; miss kind: jump shot 0.7, layup or dunk 0.3; touch place: perimeter 0.6, post or lane 0.4.

**Sampling.** Contest: 125 of the 270 shot items of GS-TAC-04 at random, in their two strata. Rebounds: missed field goals from the play-by-play, about 21 per game on five games; the landing point on the first 62 whose secured frame shows six landmarks. Deflections: no draw; every one seen in the chain-pass chances. Assists: every made field goal with a visible prior pass in three home games, in game order, until 50 per game. Footwork: touches of GS-VIS-08 that end a hold with a dribble, then touches of the chain-pass chances, by place of the catch.

**Left out.** hand-to-ball distance and release height: no 3-D truth on film; steals, blocks and charges as credited: the official record; venues other than the home arena for the stat-crew gap: fewer than three gold games each; touches where the feet are hidden: keyed not_visible and counted; replay footage; the hold game G04.

**Pre-label.** Allowed. By: official record only: the play-by-play lists the missed shots, the made baskets with the credited assist hidden, and the players on the court as the pick list. Why: the lists cost nothing. The credited assist is hidden so that his video label is blind to the stat crew. Condition: nothing the session judges is shown; a class proposal opens only after a blind pilot of 30 items at 0.90. Never shown: the credited assist, block or steal beside the item (the row measures the gap to it); a foot, a frame or a contest class from the session.

**Time.** 3.09 h of active time; mean 20.93 s per label (mean over the work items; calc: 11,135 s over 532 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| contest keys | 125 | 5 | two keys on a shot item already open | the clip is on screen | assumed: two key presses and one replay of the release |
| rebound items | 106 | 15 | box-out pairs and the contested flag | up to five pairs from two pick lists | assumed: his median gap between turnover saves is 13.6 s (measured) |
| landing points | 62 | 30 | a stepped frame, six landmarks and one point | the landmark frame of GS-VIS-09 is 18 s, a stepped mark 8 s | assumed: GS-VIS-09 times the landmark frame first |
| deflection marks | 26 | 10 | player and a frame | seen during the chain pass | assumed: one stepped mark |
| assist audit | 150 | 12 | one made basket, one flag and one pick | a 5 s clip | assumed: his dead-ball turnover class took 12.4 s (median, measured) |
| footwork touches | 125 | 40 | stop type, pivot foot, first step with an arrow, lifted pivot | frame stepping on the feet | assumed: near his hard turnover item, 42.7 s (measured); timed on the first 20 |

**Quality.** Agreement: class: Cohen's kappa of contest class, stop type, first-step kind and the three flags on re-shown items (at least 0.75); identity: share of re-shown items with the same box-out pairs, pivot foot and assist passer (at least 1); point: median distance between two clicks of one landing point, in metres on the floor (at most 0.1). Re-shown blind: 0.226 of the items (blind re-show of 60 class items (contest, box-out) and 60 footwork touches). Consistency checks: CC-03 numbers on the roster, CC-08 named-spot membership, CC-09 event order, CC-10 official counts, CC-12 live main camera only.

**Exists already.** none. Gold v0 holds a deflector on its live-ball items. Reusable: the deflector and recoverer fields of GS-TAC-01; the shot items of GS-TAC-04; the make clips of GS-STA-03; the touch items of GS-VIS-08.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| rebound items | drawn | 106 | 106 | 0 |  |

**Unlocks.** R-EV-19: the contest fields the shot-quality model reads; R-DT-21, R-DT-22: footwork from pose, the first check on film; R-DQ-17: the home stat-crew gap for assists.

<details><summary>Notes of the record</summary>

- Cut by official data: steals, blocks, charges drawn and screen assists need no hand label. Deflections that end in a steal are already in GS-TAC-01.
- Shrunk: the deflection row (R-EV-09) would need five whole games scanned. It is reported on what the chain pass finds until ball tracking (G4) exists and a detector can be audited.
- The video assist rule must be written before the first basket is keyed (R-DQ-17). It is a guide chapter, not a judgement per basket.
- Precision on labelled touches: R-DT-16 asks precision on 200 events. Precision needs every event of a touch labelled, so the label is the whole touch, not the single event.

</details>

### GS-TAC-06 Post touches, seals and post defense

Gate or phase P3; unit event; order 27; minimum schedule: no; labeller: owner. Serves: R-ST-40, R-DF-07b, R-DF-29, movement_grammar:bigs.

**One label.** One item is one post action: a post touch (a catch with the back or the side to the basket near the lane) or a seal that got no pass. For the offense: who, the catch frame, whether he sealed before it and from which frame, and the kind in the words of the bigs family. For the defense: who guards him, the position at the catch (front, three-quarter, behind), whether a second defender doubles, from where and on what trigger, and when the post is fronted whether a weak-side helper covers the lob and whether a lob is thrown. Every post action of the possessions that the possession census (GS-TAC-08) flags is labelled, on five games. Roll, pop, slip, short roll and ghost are screener actions and are tagged in GS-TAC-02.

**How many and why.** 88 labels in 5 clusters. Cluster unit: the post action (about one per flagged possession). Intra-cluster correlation 0.2 (two post actions of one possession; rare; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| post items | every post touch and seal of the flagged possessions | 88 | 5 | report | `census(count_per_cluster=17.6, clusters=5)` | assumed: 0.13 post actions per possession, 135 possessions per game; counted when the census is done |

Per stratum: post items: every post action of five games, about 18 per game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| post rows at the policy (0.80) | R-ST-40, R-DF-07b | `plan(target=0.8, tolerance=0.1)` | 125 | about 88 on five games; a sixth and seventh game (G07 and one more) would be needed |
| double-team and fronted flags at the policy (0.85) | R-DF-07b, R-DF-29 | `plan(target=0.85, tolerance=0.1)` | 106 | about 88 |

Numbers the requirements name, examined:

- **100 post possessions; 100 post touches** (R-ST-40, R-DF-07b, R-DF-29): 100 is close to what five games hold. The rows are read at a tolerance of 0.12 (0.11 for the flags). Doubles are perhaps one touch in ten: their origin and trigger are listed, never scored.
- **at least 50 instances per label** (config/movement_grammar/bigs.yaml item acceptance_targets): Only the post-up can reach 50 here. Roll, pop, slip, short roll and ghost are counted on the action field of GS-TAC-02.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| post touches and seals | R-ST-40, movement_grammar:bigs | share of his post actions that the system has as the same kind with the same player (target 0.80), touch and seal apart; detector hits in the flagged possessions with no label beside it. Per label of the bigs family (post-up, seal, duck-in, high-low): count and exact interval Result reads: about 88 items support a tolerance of 0.12, just outside the 0.10 of the policy. | `share_gate` | post items |
| post defense and doubles | R-DF-07b | share of post touches with the right position (target 0.80) and with the right double-team label (target 0.85); origin, trigger and the catch-to-double time beside them on the doubles | `share_gate` | post items |
| fronts and lob help | R-DF-29 | share of post actions whose fronted flag equals his (target 0.85); on fronted ones the lob-help flag. Lob results against the shot and turnover records need no label | `share_gate` | post items |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5.

**Sampling.** No draw inside the five games: every possession that carries the post flag of the possession census (GS-TAC-08) is opened and every post touch and seal in it is labelled. The flag is a "where to look" key he set himself while watching the possession; a possession without it is counted as holding none. The shares by team are natural and are reported.

**Left out.** screener actions (roll, pop, slip, short roll, ghost): GS-TAC-02; the rim run and the trailer of a break: GS-TAC-09; the crash to the offensive glass and the box-out: GS-TAC-05 and GS-TAC-09; replay footage; the hold game G04.

**Pre-label.** Not allowed. By: nobody. The session opens the flagged possessions and offers the pick lists. Why: no pilot exists, and a post catch against a wing catch with the defender on the rim side is one of the hard sets the ball-actions family names. Pilot: none for post actions. Nearest measured type: screen tags, blind, 11 Nov 2026 (screener action right on 14 of 32). A pilot of 30 post actions opens with the set. Never shown: the defense position; a double-team flag; a frame.

**Time.** 0.86 h of active time; mean 35 s per label (a 6 s clip seen twice, two frames, three picks and four keys; assumed: between his turnover item (27.5 s) and his hard item (42.7 s), both measured; timed on the first 20).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| post actions | 88 | 35 | one post touch or seal | as above | assumed: between his two measured turnover times; timed on the first 20 |

**Quality.** Agreement: class: Cohen's kappa of kind, defense position, double-team and fronted flag on re-shown items (at least 0.75); time: share of re-marked catch and seal frames within 2 frames (at least 0.9); identity: share of re-shown items with the same post player and defender (at least 1). Re-shown blind: 0.682 of the items (blind re-show of 60 of the 88 items: the floor of the policy is nearly the whole set). Consistency checks: CC-03 numbers on the roster, CC-08 named-spot membership, CC-09 event order, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. His 50 screen tags hold 32 screener actions on one game. Reusable: the action field of GS-TAC-02 for the screener labels of the bigs family; the post flag of the census of GS-TAC-08 as the list of possessions.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| items | derived | 88 | - | 0 | no draw: every possession with the post flag of the census (GS-TAC-08) |

**Unlocks.** R-ST-40: post touch and seal as two labels; R-DF-07b, R-DF-29: post defense, doubles and lob help; the post labels of the bigs family (baseline 2).

<details><summary>Notes of the record</summary>

- The set costs under one hour because the finding is done by the census of GS-TAC-08 (one flag per possession).
- A seal with no pass is the reason the unit is the action, not the touch: R-ST-40 keeps the two apart.
- Front, three-quarter and behind are judged at the catch frame. The grammar holds a class per frame; the test reads its class at that frame.

</details>

### GS-TAC-07 Matchups, help, switches and closeouts

Gate or phase P4; unit interval; order 26; minimum schedule: no; labeller: owner. Serves: R-DF-01, R-DF-02, R-DF-03, R-DF-08, R-DF-15, R-DF-22, R-DF-28, R-CH-05, R-MD-27, R-VL-17, movement_grammar:defense.

**One label.** Six parts. (1) Defender instants: the tool marks one defender at one instant of half-court play and shows 3 s around it. He keys whom the defender guards (or nobody, in a zone), what the defender is doing (on the ball, denying, in the gap, in help), how many passes his man is from the ball, and who protects the rim at that instant. Matchups are stored per second as intervals; an instant is one second of one such interval. (2) Pass reactions: on 125 passes of GS-VIS-08, who closes out and the frame he starts to move. (3) Switches: on 106 screens he tagged as switched, whether the switch was clean or late. (4) Tags: on 125 ball screens, whether a help defender tags the roller and who. (5) Shots: on 86 rim attempts the rim defender, on 106 jump shots whether the defender steps into the landing space, on 35 of them the landing point. (6) A focal defender in 59 possessions: every help action he makes, in the words of the defense family.

**How many and why.** 873 labels in 5 clusters. Cluster unit: the possession for defender instants (two instants of one possession, different defenders, at least 5 s apart); one item per cluster elsewhere. Intra-cluster correlation 0.2 (two defender instants of one possession; assumed: core statistics.params.icc_same_possession; measured on the first batch (OQ-GL-9)). Cluster size 2, design effect 1.2.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| defender instants | one defender at one instant: man, role, passes away, rim protector | 150 | 75 | class | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=2)` |  |
| pass reactions | passes with the closer and his onset frame | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| switch timing | switched screens with clean or late | 106 | 106 | class | `plan(target=0.85, tolerance=0.1)` |  |
| screen tags | ball screens with the tag flag and the tagger | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| rim attempts | layups and dunks with the rim defender | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| jump shot landings | jump shots with the encroachment flag | 106 | 106 | class | `plan(target=0.85, tolerance=0.1)` |  |
| landing points | jump shots with the clicked landing point | 35 | 35 | report | `mean_plan(sd=0.3, half_width=0.1)` |  |
| focal defender events | every help action of the focal defender in 59 possessions | 175 | 59 | class | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=3)` |  |

Per stratum: defender instants: 75 possessions, 15 per game, two instants each; pass reactions: 125 of the pass touches of GS-VIS-08; switch timing: 106 of the screens tagged switch in GS-TAC-02; screen tags: 125 of the 300 ball screens of GS-TAC-02; rim attempts: 86 of the 135 finishes of GS-TAC-04; jump shot landings: 106 of the 135 jump shots of GS-TAC-04, 35 with the point; focal defender events: 59 focal defenders, 12 per game, about 3 tags each.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| matchup top-1 at the policy | R-DF-01 | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=2)` | 128 | 150 instants |

Numbers the requirements name, examined:

- **300 defender-seconds across at least 5 games; 300 player-frames** (R-DF-01, R-DF-22, R-MD-27): 150 instants meet the class tolerance for the three rows at once, because one instant carries all the keys. 300 would support 0.06 and cost 0.8 h more. Across games five games give 76 effective instants whatever is labelled inside them.
- **200 passes (K16: 100 labels)** (R-DF-08; decision K16): 125 are taken. The 100 of K16 fall just short of the class tolerance; as a bare point rule they pass a system at exactly 80 % in 56 % of runs.
- **100 rim attempts; 100 jump shots; 100 ball screens; at least 50 per primitive** (R-VL-17, R-DF-28, R-MD-27, R-DF-15): 86 rim attempts, 106 jump shots and 125 ball screens are taken from items other sets have open. The defense family has over 60 kinds; 50 hand-found instances of each cannot be reached, so the pooled 175 are scored and the kinds are reported.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| matchup top-1 | R-DF-01, movement_grammar:defense | share of defender instants whose stored top-1 attacker is the one he keyed (target 0.85), instants keyed none apart; the calibration error of the stored probabilities is reported, not gated Result reads: needs 128 at the class tolerance; an expected calibration error of 0.05 cannot be shown on 150 instants (ten bins of 15). | `share_gate` | defender instants |
| help position, denial, passes away | R-DF-02, R-DF-22, R-MD-27 | share of instants with the right help flag (target 0.90), the right denial flag (0.80) and the right passes-away value (0.85); because denial is rare, kappa and the agreement on the instants he keyed deny are printed beside the raw share | `share_gate` | defender instants |
| rim protector | R-DF-03 | share of instants with the right rim protector (target 0.90) | `share_gate` | defender instants |
| reaction delay after a pass | R-DF-08, movement_grammar:defense | share of passes whose stored delay (release to onset) is within 0.10 s of the hand-timed one (target 0.80, decision K16); the same share at 80 ms, which the defense family names, is reported. Closeout distance and speed are computed from positions and are not labelled Result reads: 0.10 s is 3 frames at 30 fps and each of the two marks is good to 1 frame. The second blind mark of every onset is GS-TAC-13; until it exists the share is reported, not gated. | `share_gate` | pass reactions |
| clean and late switches | R-CH-05 | share of tagged switches with the right timing class (target 0.85). Hard against soft is not labelled | `share_gate` | switch timing |
| tag on the roller | R-MD-27 | share of ball screens with the right tag flag and tagger (target 0.80) | `share_gate` | screen tags |
| rim defender | R-VL-17 | share of rim attempts with the right rim defender (target 0.90) | `share_gate` | rim attempts |
| landing space | R-DF-28 | share of jump shots with the right encroachment flag (target 0.85); on 35 of them the distance of the stored landing point to his click, tested as the share within 0.30 m at or above one half | `share_gate` | jump shot landings |
| defense primitives | R-DF-15, movement_grammar:defense | recall of his tags and precision of detector hits on focal defenders, each against 0.80, matched by defender and kind within 0.5 s; the closeout alone when it holds 125 tags; every other kind with its count and exact interval | `share_gate` | focal defender events |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; defense team: msu 0.5, opponent 0.5; defense look: man 0.85, zone or press 0.15; ball place: perimeter 0.6, post or drive 0.4.

**Sampling.** Defender instants: a half-court possession is drawn in the seeded order, then two instants at least 5 s apart and a different defender at each. Possessions in a zone stay in the draw: the matchup key is "none" and the other keys still count. Pass reactions: 125 of the 250 pass touches of GS-VIS-08, where the release frame is marked. Switches: every screen with the switch value in GS-TAC-02 in tag order until 106. Tags: 125 of its ball screens at random. Rim attempts and jump shots: from the shot items of GS-TAC-04. Focal defenders: a possession, then one of the five defenders; half on each team's defense.

**Left out.** hard against soft switches and hedges by a staff name: no agreed definition (see cannot_label_yet); closeout distance and speed: positions, not labels (gate G8); transition defense: GS-TAC-09; post defense: GS-TAC-06; replay footage; the hold game G04.

**Pre-label.** Not allowed. By: nobody. The tool draws and marks the defender and offers the five attackers on the court as the pick list (play-by-play lineups). Why: no pilot exists for matchups or help, and the session was at 20 of 41 on ball-screen coverage, the nearest defensive label. Pilot: none for matchups, help or reactions. Nearest measured type: coverage of screens, blind, 11 Nov 2026, 20 of 41. A pilot of 30 defender instants opens with the set. Never shown: the guarded attacker; the nearest attacker shown as a hint: nearest is the naive rule the matchup model is tested against; an onset frame; clean or late.

**Time.** 3.83 h of active time; mean 15.79 s per label (mean over the work items; calc: 13,786 s over 873 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| defender instants | 150 | 20 | a 3 s clip, two picks and two keys | he must read the whole defence to say whom one defender guards | assumed: between his median turnover gap (13.6 s) and his turnover item (27.5 s), both measured; timed on the first 30 |
| pass reactions | 125 | 20 | the closer and one stepped frame | an onset is harder to see than a release | assumed: a stepped mark is put at 8 s in GS-VIS-08; an onset at twice that plus the pick |
| switch timing | 106 | 10 | one key on a screen he tagged | the clip is replayed once | assumed: his fastest turnover class took 9.7 s (median, measured) |
| screen tags | 125 | 8 | one flag and one pick | as above | assumed: timed on the first 30 |
| rim defender | 86 | 6 | one pick on a shot item already open | the clip is on screen | assumed: one pick from five |
| landing flag | 106 | 5 | one key on a shot item already open | the landing is replayed once | assumed: one key press and a replay |
| landing points | 35 | 30 | a stepped frame, six landmarks and one point | as the landing point of GS-TAC-05 | assumed: GS-VIS-09 times the landmark frame first |
| focal defenders | 59 | 70 | one possession watched for one defender, about three tags | as the focal player of GS-TAC-03 | assumed: timed on the first 20 |

**Quality.** Agreement: class: Cohen's kappa of defender role, passes away, switch timing, the flags and the event kind on re-shown items, with raw agreement (at least 0.75); identity: share of re-shown instants with the same guarded attacker and rim protector; of re-shown items with the same closer, tagger and rim defender (at least 1); point: median distance between two clicks of one landing point, in metres on the floor (at most 0.1). Re-shown blind: 0.206 of the items (blind re-show of 60 defender instants, 60 keyed items (switch, tag, rim defender, landing) and 20 focal defenders (about 60 tags). The onset frames get their second mark in GS-TAC-13). Consistency checks: CC-01 five per team, CC-03 numbers on the roster, CC-09 event order, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. 11 of the 44 coverage values in his first screen tags are switch. Reusable: the switch value and the ball screens of GS-TAC-02; the release frames of GS-VIS-08; the shot items of GS-TAC-04.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| defender instant possessions | drawn | 75 | 75 | 0 | two instants at least 5 s apart are drawn inside each possession when it is opened; the defense is the other team |

**Cannot be labelled yet.**

- Hard against soft switch. The defense family holds a geometric rule for it, and the owner decision of 25 Oct (OD-6) keeps the meaning open until MSU staff agree. Staff are excluded for now, so no gold label carries it. What is labelled: that a switch happened (GS-TAC-02) and whether it was clean or late.
- The 13 fine ball-screen coverages by MSU's own names. Gold carries the eight values of his tool; the fine classes are scored through the K04 gate of GS-TAC-02 only.
- Help rules that depend on the scouting report (whom to leave, whom to stay with). The label says what the defender did, never whether it was his assignment.
- Matchups by "coach labels" and agreement between two coaches (R-MD-27, the defense family). There is one labeller; his self-agreement and his agreement with the session stand in (OQ-GL-7).

**Unlocks.** R-DF-01: the matchup model against film, the base of every defensive credit; the defense family of the movement grammar (baseline 2): matchup, closeout, help ladder; R-DF-08 with K16: reaction onset.

<details><summary>Notes of the record</summary>

- A matchup label is a decision per defender and second: the attacker he is responsible for. It is labelled on sampled instants, not as full timelines, because R-DF-01 asks defender-seconds and one instant carries four rows.
- Agreement on a rare flag is cheap: a system that never says deny agrees on about 85 % of instants. Kappa and the positive agreement are printed beside the share for denial and for the landing flag.
- Not gold for tuning: the defense family plans to refit the matchup model on MSU half-court data. That fit uses development games.

</details>

### GS-TAC-08 Scheme state per possession (the possession census)

Gate or phase P4; unit possession; order 20; minimum schedule: no; labeller: owner. Serves: R-DF-05, R-DF-12, R-DF-18, R-DF-21, R-DF-23, movement_grammar:defense.

**One label.** Every possession of five games gets one quick look and a few keys: the defense it faces (man, zone with its shape, press with its depth and shape, a junk defense), and whether the scheme changes inside the possession. Between two labelled changes the scheme of every second is known, so this is the scheme state per second without anybody labelling seconds. A press possession also gets the frames the press starts and ends, contain or trap, and what it falls back into. Smaller parts ride on it: the pick-up point class on 106 possessions and its clicked point on 43, and four MSU defensive principles on 106 MSU defensive possessions. Three more keys are set in the same look and cost nothing: break-like, post action seen, lob seen. They are not labels of a test; they tell GS-TAC-09, GS-TAC-06 and GS-TAC-04 where to look.

**How many and why.** 675 labels in 5 clusters. Cluster unit: the possession; the game for the count of false changes. Intra-cluster correlation 0.2 (would apply to two labels of one possession; there is one row; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| possession census | one row per possession with the scheme keys | 675 | 5 | report | `census(count_per_cluster=135, clusters=5)` | 4,456 possession cuts on 33 games: 135 per game, median 134 |
| scheme changes | changes of scheme inside or between possessions | 20 | 5 | report | `census(count_per_cluster=4, clusters=5)` | assumed: four per game; no count exists |
| press possessions | press possessions with start, end, policy and fall-back | 40 | 5 | report | `census(count_per_cluster=8, clusters=5)` | assumed: eight per game; it depends on the opponents drawn |
| pickup class | possessions with the pick-up class | 106 | 106 | class | `plan(target=0.85, tolerance=0.1)` |  |
| pickup points | possessions with the clicked pick-up point | 43 | 43 | report | `mean_plan(sd=1, half_width=0.3)` | assumed spread of the error 1.0 m; a mean error known to 0.3 m |
| msu principle checks | MSU defensive possessions with the four principle keys | 106 | 106 | class | `plan(target=0.85, tolerance=0.1)` |  |

Per stratum: possession census: every possession of five games, about 135 per game; scheme changes: every change he sees, about 4 per game; press possessions: every press possession, about 8 per game; pickup class: 106 possessions that start in the backcourt, 21 per game; pickup points: 43 of them; msu principle checks: 106 MSU defensive possessions, 21 per game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| scheme changes at the policy | R-DF-05 | `plan(target=0.85, tolerance=0.1)` | 106 | about 20 on five games: 106 would be about 26 games |
| press name at the policy | R-DF-12, R-DF-18 | `plan(target=0.8, tolerance=0.1)` | 125 | about 40 |

Numbers the requirements name, examined:

- **200 possessions; 50 hand-marked points** (R-DF-23): 106 classes and 43 points are taken. The class is one more key in the census look; 200 would support 0.07.
- **changes found, press seconds, press name, MSU checks (no number)** (R-DF-05, R-DF-12, R-DF-18, R-DF-21): Changes and presses are rare events of whole games. Five games are labelled whole; what they hold is what can be shown. The rows are reported until more games are in gold.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| scheme state | movement_grammar:defense | share of possessions, and of seconds, whose stored scheme (man, zone, press) equals his; per shape with its count. A census: the interval says how other games might differ, and five games give at most 100 effective possessions | `reported` | possession census |
| scheme changes | R-DF-05 | share of his changes that the system has within 2 s (target 0.85), with its exact interval; stored changes with no label, counted per game against the limit of 1 Result reads: about 20 changes support a tolerance of 0.23. The false-change count is exact: five whole games are labelled. | `reported` | scheme changes |
| press seconds and press name | R-DF-12, R-DF-18 | share of labelled press seconds the system has as press (target 0.95, seconds of one possession counted as one cluster); share of press possessions with the right shape name, contain or trap and fall-back (target 0.80); each with its exact interval Result reads: about 40 press possessions support a tolerance of 0.18. | `reported` | press possessions |
| MSU principles | R-DF-21 | per principle: share of possessions with a chance on which the stored flag equals his (target 0.85). A principle with fewer than 106 chances is reported | `share_gate` | msu principle checks |
| pick-up point | R-DF-23 | share of possessions with the right pick-up class (target 0.85); on 43 of them the distance of the stored point to his click along the court, tested as the share within 1.0 m at or above one half | `share_gate` | pickup class |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; defense team: msu 0.5, opponent 0.5.

**Sampling.** No draw for the census: every possession of the five games in game order, at double speed. Pick-up class: 106 possessions that start in the backcourt, drawn at random among the census rows, half on each defense; the point on the first 43 whose pick-up frame shows six landmarks. MSU principles: 106 MSU defensive possessions drawn at random among the half-court ones. The natural shares of zone and press depend on the opponents of the five games and are reported.

**Left out.** dead-ball time between possessions; possessions without a main-camera view: keyed not visible and counted; the staff names of presses and zones: public shape names only (see cannot_label_yet); the hold game G04.

**Pre-label.** Allowed. By: official record only: the play-by-play gives the possession list, the teams and the start type. Why: the list costs nothing. The default of every key is empty, not "man": he presses a key for every possession. Condition: nothing the session judges is shown; a scheme proposal opens only after a blind pilot of 30 possessions at 0.90. Never shown: a scheme, a shape or a press name from the session; a default value that he could accept without looking.

**Time.** 3.62 h of active time; mean 19.31 s per label (mean over the work items; calc: 13,034 s over 675 possessions).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| census look | 675 | 12 | one possession at double speed and its keys | about 9 s of film and 3 s of keys | assumed: possession clips of about 18 s; timed on the first 50. His screens pass took 3.3 min per possession, but that pass tags every screen |
| scheme changes | 20 | 15 | one frame and two keys | a stepped mark and the keys | assumed: a stepped mark is put at 8 s in GS-VIS-08 |
| press possessions | 40 | 20 | two frames, shape, policy, fall-back | two stepped marks and three keys | assumed: 2 x 8 s and the keys |
| pick-up class | 106 | 4 | one key | set in the census look | assumed: one key press and a glance back |
| pick-up points | 43 | 30 | a stepped frame, six landmarks and one point | as the landing point of GS-TAC-05 | assumed: GS-VIS-09 times the landmark frame first |
| MSU principles | 106 | 20 | one possession watched again, four keys | a second look at normal speed | assumed: an 18 s clip and four keys |

**Quality.** Agreement: class: Cohen's kappa of scheme, shape, press policy, pick-up class and the four principle keys on re-shown rows, with raw agreement (at least 0.75); time: share of re-marked change and press frames within 2 frames; the test matches at 2 s (at least 0.9); point: median distance between two clicks of one pick-up point, in metres on the floor (at most 0.1). Re-shown blind: 0.178 of the items (blind re-show of 60 census rows, all zone and press rows among them first, and of 60 keyed rows (pick-up, principles)). Consistency checks: CC-03 numbers on the roster, CC-07 legal transitions, CC-08 named-spot membership, CC-09 event order, CC-12 live main camera only.

**Exists already.** none. The screens tool holds a start tag per possession cut, made from the play-by-play. Reusable: the 4,456 possession cuts as the rows of the census; nothing else exists.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| possession census | census | 675 | 671 | 4 |  |

**Cannot be labelled yet.**

- MSU's own names for its presses, zones and calls. They are staff vocabulary and staff are excluded for now; gold carries the public shape names of config/named_spots.yaml only.
- Hard against soft, for hedges and switches, as MSU means them (OD-6): see GS-TAC-07.
- The "documented principles" of R-DF-21 are labelled as he reads them from public coaching material, written into the guide before the part opens. Whether MSU staff read them the same way is not known.
- A matchup zone against a switching man defense: where he cannot tell, the row is keyed unsure and no test reads it.

**Unlocks.** the scheme state of every second of five games (R-DF-05, R-DF-12); the lists of post, lob, zone and press possessions that four other sets draw from; the defense-look stratum of every possession-level set.

<details><summary>Notes of the record</summary>

- This set should be labelled before the sets that draw from it. The index puts it at order 25, after ball actions (21) and transition (23); those two have a fallback (see their sampling), the post set (26) and the sets set (27) come after it anyway.
- 2.3 h for the census look is the largest single item of the tactics sets after the screens. It replaces three separate searches.
- A scheme label per possession is a key frame, like the control state of GS-STA-04: the state holds until the next labelled change.

</details>

### GS-TAC-09 Transition phases, numbers and roles

Gate or phase P2; unit possession; order 25; minimum schedule: no; labeller: owner. Serves: R-TR-01, R-TR-03, R-TR-04, R-TR-08, R-TR-09, R-TR-10, R-TR-12, R-TR-12b, R-TR-16, R-TR-20, R-TR-25, R-DF-20, R-DF-26, R-VL-15, movement_grammar:transition.

**One label.** One item is one live change of possession: a defensive rebound, a steal, a blocked shot recovered, or a quick inbound after a made basket. Every item gets the frame the new team secures the ball, the class (primary break, early offense, half court), the numbers at the secure moment and whether a numbers advantage was there and was used. An item that is a break gets the full record: where it ends and why, six phase frames, who fills which lane, the numbers at one more second, and for the defense who stops the ball, who is last back, who protects the rim, when it is set, and for two defenders the frame they are back and whether they started late. Two small parts: at 64 of the missed shots that start an item, whether two of the shooting team's players crash or retreat; and every break stopped by a foul, with the clear-path flag.

**How many and why.** 312 labels in 5 clusters. Cluster unit: the change of possession. Intra-cluster correlation 0.2 (two labels of one change of possession (two defenders, two attackers); assumed: core statistics.params.icc_same_possession; measured on the first batch (OQ-GL-9)). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| changes | live changes of possession with secure frame, class, numbers and opportunity | 172 | 172 | class | `plan(target=0.9, tolerance=0.1, strata=2)` |  |
| breaks | the items he keys primary or early, with end, phases, roles and defense | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| numbers seconds | seconds of a break with the two counts | 129 | 65 | class | `plan(target=0.9, tolerance=0.1, icc=0.5, cluster_size=2)` |  |
| getback defenders | defenders of a break with the get-back frame and the late flag | 150 | 75 | class | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=2)` |  |
| crash retreat | attackers at the release of a missed shot | 128 | 64 | class | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=2)` |  |
| foul stopped breaks | breaks that end in a foul before a shot | 12 | 5 | report | `census(count_per_cluster=2.4, clusters=5)` | assumed: two or three per game |

Per stratum: changes: 86 break-like and 86 other live changes of possession, about 34 per game; breaks: 86 items he keys primary or early, with the full record; numbers seconds: the secure second and one more on 65 breaks; getback defenders: two defenders on 75 breaks; crash retreat: two attackers at 64 missed shots; foul stopped breaks: every one of five games.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| transition start at the policy | R-TR-01 | `plan(target=0.95, tolerance=0.1)` | 65 | 172 items |
| get-back time at the policy | R-TR-12 | `plan(target=0.9, tolerance=0.1, icc=0.2, cluster_size=2)` | 104 | 150 sampled defenders |

Numbers the requirements name, examined:

- **200 possessions** (R-TR-08, R-TR-16, merged R-TR-05; R-VL-15 (200 cases)): If 200 means 200 breaks it is eight to ten games of them. Taken: 172 changes of possession, of which 86 are breaks with the full record. The class and opportunity rows read all 172 (tolerance 0.06); the phase, role and defense rows read the 86 breaks at the class tolerance.
- **100 cases (late get-back); at least 50 per item of the family** (R-DF-26; config/movement_grammar/transition.yaml item validation_plan): 150 sampled defenders are taken. Of the family's items the rim run, the wing lanes and the push will pass 50 on 86 breaks; leak-outs, trailers that pitch back and drag screens will not and are reported.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| transition start | R-TR-01 | share of items whose stored start is within 0.2 s of his secure frame (target 0.95) Result reads: needs 65; 0.2 s is 6 frames, three times the mark tolerance. | `share_gate` | changes |
| transition class | R-TR-09 | share of items with the right class (target 0.90), weighted back from the two strata; the confusion table of the three classes. The merged row R-TR-05 asks the same on 200 possessions | `share_gate` | changes |
| opportunity and choice | R-TR-16 | share of items whose opportunity flag equals his (target 0.90); pushed or pulled back beside it | `share_gate` | changes |
| start and end of a break | R-TR-08 | share of breaks with start and end both within 0.5 s (target 0.90) | `share_gate` | breaks |
| phase times | R-TR-20 | per phase: share of breaks that have it with the stored time within 0.3 s (target 0.90). The merged rows R-TR-02 and R-TR-13 are read on the crossing and the first shot | `share_gate` | breaks |
| roles | R-TR-04, movement_grammar:transition | share of breaks with every filled lane right (target 0.90; the merged row R-TR-15 at 0.85). Per item of the transition family: precision and recall with the count, the start within 0.3 s | `share_gate` | breaks |
| transition defense | R-TR-10, R-TR-12b, R-DF-20 | share of breaks with the right last-back defender, ball stopper, rim protector and cross-match flag (each 0.90; the merged row R-DF-10 the same); defense-set time within 0.5 s | `share_gate` | breaks |
| numbers each second | R-TR-03 | share of labelled seconds with both counts right (target 0.90): the secure second and one more per break | `share_gate` | numbers seconds |
| get-back time and late start | R-TR-12, R-DF-26 | share of sampled defenders whose stored get-back time is within 0.5 s (target 0.90, needs 104) and whose late flag equals his (target 0.80) | `share_gate` | getback defenders |
| breaks stopped by a foul | R-TR-25 | share with the right clear-path flag, with its exact interval. That each links to a play-by-play foul needs no label Result reads: about 12 on five games support a tolerance of 0.30. | `reported` | foul stopped breaks |
| crash or retreat | R-VL-15 | share of sampled attackers with the right decision at the release of a missed shot (target 0.85) | `share_gate` | crash retreat |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; break stratum: break like 0.5, other 0.5; start type: defensive rebound 0.6, steal or live turnover 0.3, made basket quick inbound 0.1; offense team: msu 0.5, opponent 0.5.

**Sampling.** The play-by-play lists every defensive rebound, steal and block. Each is put in one of two strata by a proxy that needs no label: break-like when the next shot, foul or turnover of the gaining team comes within 8 s of game clock, other when it does not. 86 are drawn from each, by start type and team. When the possession census of GS-TAC-08 exists its break-like key replaces the proxy. He keys the class himself; the stratum is never shown as a class. The full record is filled for every item he keys primary or early, in either stratum; the draw in the break-like stratum goes on until 86 items are such breaks (assumed: nine in ten break-like items are; counted on the first 20). Quick inbounds after a made basket come from the short possessions after a make. In the pooled class share every item is weighted by its stratum; in play about one change in three is break-like (assumed, counted from the play-by-play before the draw).

**Left out.** changes of possession after a dead ball that is not a made basket; breaks that leave the main camera for most of their length; replay footage; get-back and arrival speeds: positions, not labels; the hold game G04.

**Pre-label.** Allowed. By: official record only: the play-by-play gives the list of rebounds, steals and blocks, the start type, the players on the court and the foul that stops a break. Why: the list is the sampling frame; the pick lists cut the keying. Condition: no class, frame, role or count is proposed. A proposal opens only after a blind pilot of 30 items at 0.90. Never shown: the stratum (break-like or other) shown as a class; a role or a lane from the session; a secure frame from the play-by-play clock: it is late and to the second.

**Time.** 4.19 h of active time; mean 48.33 s per label (mean over the work items; calc: 15,078 s over 312 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| changes that are not breaks | 86 | 25 | secure frame, class, two counts, opportunity | one stepped mark and four keys | assumed: near his turnover item, 27.5 s (measured) |
| breaks | 86 | 140 | the full record: eight frames, five roles, five picks, two counts, two get-back defenders | eight stepped marks at 8 s, ten picks and the viewing | assumed: below his screens possession, 3.3 min (measured); timed on the first 10 |
| crash or retreat | 64 | 12 | one missed shot, two attackers, one key each | the miss is the start of an item he has open | assumed: his dead-ball turnover class took 12.4 s (median, measured) |
| foul-stopped breaks | 12 | 10 | one flag | one look at the foul frame | assumed: his fastest turnover class took 9.7 s (median, measured) |

**Quality.** Agreement: class: Cohen's kappa of the class, the opportunity flag, the late flag and the crash decision on re-shown items, with the confusion tables (at least 0.75); time: share of re-marked secure, end and phase frames within 2 frames (at least 0.9); identity: share of re-shown breaks with the same players in every role and defensive pick (at least 1); count: share of re-shown seconds with the same two counts (at least 0.9). Re-shown blind: 0.192 of the items (blind re-show of 60 items, 30 from each stratum, with every field). Consistency checks: CC-01 five per team, CC-03 numbers on the roster, CC-07 legal transitions, CC-09 event order, CC-10 official counts, CC-12 live main camera only.

**Exists already.** none. The screens tool marks possessions that start in transition from the play-by-play. Reusable: the play-by-play rebound, steal and block rows as the list; the steal items of GS-TAC-01 on the core games; the crossings of GS-STA-04.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| changes break like | drawn | 86 | 86 | 0 | strata shares of the record: {'break_like': 0.5, 'other': 0.5}; break-like = first action within 8 s of game clock |
| changes other | drawn | 86 | 78 | 8 |  |

**Unlocks.** R-TR-08, R-TR-09: the transition window and class on film; the transition family of the movement grammar (baseline 2); R-TR-16: opportunity against choice, the first transition number a coach would read.

<details><summary>Notes of the record</summary>

- The secure frame is a judgement: the first frame the gainer holds the ball under control. The guide chapter fixes it with examples (a rebound tipped twice, a steal bobbled).
- Numbers are counted by the rule of the item numbers_advantage: attackers level with or ahead of the ball, defenders between the ball and their rim. He counts on a still; players out of frame are counted from the last view and the item is flagged.
- Not gold for tuning: the transition family fits its thresholds (handler speed, set dwell) on film. Those labels come from development games by the same chapter.
- The hours can be halved by taking three phase frames instead of six; the phase row then reads three phases.

</details>

### GS-TAC-10 Sets, alignments and systems

Gate or phase P3; unit chance; order 28; minimum schedule: no; labeller: owner. Serves: R-ST-05, R-ST-07, R-ST-08, R-ST-13, R-ST-19, R-ST-24, R-ST-37, R-CH-06, movement_grammar:composition.

**One label.** One label is one MSU half-court chance with the name of what was run: the set family from the template list, or motion, continuity, isolation, scramble, or another named set written out; the alignment the five are in when the handler slows; and for a continuity or a rule-based offense the system and how many cycles it ran. A chance with a named set also gets its phase boundaries as frames. Chances against a zone or a press get their events tagged. He labels as a coach watching film would, with public coaching names. Combinations of screens (Spain, Ram, screen the screener) are not typed here when his atomic screen tags already give them: the tool derives them and shows a conflict if his family label disagrees.

**How many and why.** 269 labels in 5 clusters. Cluster unit: the chance. Intra-cluster correlation 0.2 (two phase boundaries of one chance; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| set chances | MSU half-court chances with family, alignment and system | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| phase boundaries | phase-start frames of chances with a named set | 104 | 52 | class | `plan(target=0.9, tolerance=0.1, icc=0.2, cluster_size=2)` |  |
| zone press chances | MSU chances against a zone or a press with their events | 40 | 5 | report | `census(count_per_cluster=8, clusters=5)` | assumed: eight per game; the census of GS-TAC-08 gives the list |

Per stratum: set chances: 25 MSU half-court chances per game; phase boundaries: about 2 per chance on the 52 chances with a named set; zone press chances: every MSU chance against a zone or a press, about 8 per game.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| learned classifier gain of 3 points | R-ST-13 | `paired_plan(delta=0.03, discordant=0.15)` | 1,029 | 125 chances; they can show 8.6 points |
| alignment at the policy | R-ST-19 | `plan(target=0.85, tolerance=0.1)` | 106 | 125 chances |

Numbers the requirements name, examined:

- **300 MSU chances; top-1 at least 80 %, top-3 at least 95 %** (R-ST-05, R-ST-13): 125 are taken first: they meet the class tolerance at about 2 h. 300 would support 0.06 and cost 2.9 h more. Neither can show the 3 points of R-ST-13: 300 chances show 5.6 points, 125 show 8.6. As a bare point rule 300 pass a matcher at exactly 80 % in 53 % of runs.
- **at least 50 instances per family from at least 5 games** (R-ST-10; config/movement_grammar/composition.yaml item evaluation): Sixteen templates at 50 each are 800 chances, about 12 games of MSU half-court offense, and most families do not occur 50 times. After the first 40 chances the three or four families MSU runs most are known; only those can reach 50, on about 300 chances. The rest is pooled as other.
- **100 chances; 100 phases** (R-ST-37, R-ST-08): The system label is on all 125 chances. The 100 phase timings are read on marks of GS-TAC-02 and GS-TAC-13.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| set family, top-1 and top-3 | R-ST-05, movement_grammar:composition | share of chances whose first stored family is his (target 0.80) and whose first three hold his (target 0.95, needs 65); the calibration error of the confidence is reported; each family beside it with its count Result reads: sixteen templates on 125 chances are 8 per family on average: no family is judged alone. | `share_gate` | set chances |
| alignment | R-ST-19 | share of chances whose accepted alignment match is the one he keyed (target 0.85, needs 106) | `share_gate` | set chances |
| system and cycles | R-ST-37 | share of chances with the right system code or none (target 0.80); cycles are recomputed, not labelled twice | `share_gate` | set chances |
| learned classifier against templates | R-ST-13 | paired difference of top-1 agreement between the two on the same chances, with the count of chances on which they differ Result reads: 125 chances can show a gain of 8.6 points, not 3; a gain of 3 points needs 1,029 paired chances. | `paired_gain` | set chances |
| first set after a timeout | R-CH-06 | share of after-timeout possessions with the right set family (target 0.85). Read on the 98 after-timeout items of GS-STA-07, which carry the same pick list; MSU chances among them are in this set's order first | `share_gate` | set chances |
| phase boundaries | R-ST-07 | share of phase boundaries within 0.5 s of his frame (target 0.90) | `share_gate` | phase boundaries |
| phase timing | R-ST-08 | share of phases whose screen-to-cut delay and catch-to-action time are within 80 ms of hand timing. Read on frames other sets mark: the screen moment and the user's first move of GS-TAC-02, the doubled catch and first-action marks of GS-TAC-13 Result reads: 80 ms is 2.4 frames at 30 fps and one mark is good to 1 frame: reported until the doubled marks show the spread. | `reported` | phase boundaries |
| zone and press offense | R-ST-24 | share of his zone and press events that the system has, by kind, with its exact interval Result reads: about 40 chances support a tolerance of 0.18. | `reported` | zone press chances |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; chance start: live 0.7, after timeout 0.1, blob 0.1, slob 0.1; defense look: man 0.85, zone or press 0.15.

**Sampling.** MSU half-court chances from the play-by-play cut in the seeded order of each game, by start type. The MSU possessions he tagged for screens (GS-TAC-02, about 24 per game) come first: their screens are tagged, so the derived combinations are there to check his family label. Phase boundaries are marked on every chance that gets a template family, until 104. Zone and press chances: every MSU chance the census of GS-TAC-08 keys as facing a zone or a press. Opponent chances are not labelled: R-ST-05 asks MSU chances.

**Left out.** opponent sets; transition chances: GS-TAC-09; MSU's own play calls (see cannot_label_yet); replay footage; the hold game G04.

**Pre-label.** Not allowed. By: nobody. The session opens the chance, shows his own screen tags of it and the combinations they derive. Why: the session was right on 17 of 41 exact screen types; a set name is a harder label of the same kind. Pilot: none for set families. Nearest measured type: screen tags, blind, 11 Nov 2026 (exact type 17 of 41; confidence did not predict correctness). A pilot of 30 chances opens with the set. Never shown: a set family, an alignment or a system from the session; the template the matcher scored highest.

**Time.** 2.76 h of active time; mean 36.92 s per label (mean over the work items; calc: 9,932 s over 269 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| set chances | 125 | 60 | one chance watched twice, three picks | an 18 s clip twice and a pick among about twenty names | assumed: between his turnover item (27.5 s) and his screens possession (3.3 min), both measured; timed on the first 20 |
| phase boundaries | 104 | 8 | one stepped frame | as a stepped mark | assumed: GS-VIS-08 |
| zone and press chances | 40 | 40 | one chance with its events | about two events with a frame and two players each | assumed: timed on the first 10 |

**Quality.** Agreement: class: Cohen's kappa of set family, alignment and system on re-shown chances, with the confusion table; his family label against the combinations derived from his own screen tags (at least 0.75); time: share of re-marked phase frames within 2 frames; the test matches at 0.5 s (at least 0.9). Re-shown blind: 0.223 of the items (blind re-show of 60 chances with family, alignment and system). Consistency checks: CC-03 numbers on the roster, CC-09 event order, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. The screens tool has a free-text set call per possession; two of his 50 tags carried a combination name (a Ram and a screen the screener) from before the atomic rule. Reusable: his atomic screen tags as the check of every family that is a combination of screens; the 98 after-timeout items of GS-STA-07.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| set chances | drawn | 125 | 125 | 0 |  |

**Cannot be labelled yet.**

- MSU's call names. R-ST-05 asks agreement with coach labels; the only labeller is the owner and the names are public coaching names (R-ST-22 namespaces them). A set MSU calls by its own word is labelled by its public family or as other with a description.
- The broadcast phrase of a set (R-MD-31) is an audit of text, not a film label.
- Whether a departure from a set was a called counter or a broken play. He keys what happened; intent needs staff.

**Unlocks.** R-ST-05: the set matcher against film; the composition family of the movement grammar (baseline 2); the list of MSU's most-run families, which decides where a per-family test is possible.

<details><summary>Notes of the record</summary>

- R-ST-10 in practice: the templates of the families MSU runs most are tested per family; the others are tested pooled. Which ones they are is known after the first 40 chances.
- Not gold for tuning: the composition family plans to set its match thresholds on film. Those chances come from development games.
- One labeller cannot give the "coach labels" of R-ST-05 or a second opinion. Self-agreement on 60 re-shown chances is the only reliability figure (OQ-GL-7).

</details>

### GS-TAC-11 How a chance starts (advance, first pass, first action, matchups)

Gate or phase P3; unit chance; order 29; minimum schedule: no; labeller: owner. Serves: R-PS-03, R-PS-04, R-PS-05, R-PS-06, R-PS-07, R-PS-09, R-PS-12, R-PS-13, R-PS-18, R-PS-19, R-MX-02, R-MX-04.

**One label.** One label is the start record of one chance, filled while he watches it once or twice: who brings the ball up and how, where and when it crosses half court, the first pass (passer, receiver, type), the first dribble after the first frontcourt catch (who, direction, hand, which way the defender forces him), the first action (type, side, frame), the sides the ball visits in order, how many passes and touches, and for a chance that ends in a shot how often the shooter's defender changed and why. On 43 chances he also taps the path of the ball through the court regions, and on 31 the five matchups at the start. Mismatches are marked where he sees one, and on the switches of GS-TAC-07 that leave one.

**How many and why.** 184 labels in 5 clusters. Cluster unit: the chance. Intra-cluster correlation 0.2 (two labels of one chance (two spot visits, two matchup pairs); assumed: core statistics.params.icc_same_possession; measured on the first batch (OQ-GL-9)). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| chance starts | chances with the start record | 115 | 5 | class | `census(count_per_cluster=23, clusters=5)` | sized so that 86 of them end in a shot |
| shot chances | chances that end in a shot, with the count of defender changes | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| first pass | chances the passer-and-receiver row needs | 65 | 65 | class | `plan(target=0.95, tolerance=0.1)` |  |
| spot path visits | spot visits of the ball on 43 chances | 170 | 43 | class | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=4)` |  |
| initial matchups | defender and attacker pairs at the start of 31 chances | 155 | 31 | class | `plan(target=0.9, tolerance=0.1, icc=0.2, cluster_size=5)` |  |
| mismatches | mismatches with cause, correction, start and end | 69 | 5 | report | `census(count_per_cluster=13.8, clusters=5)` | assumed: one chance in seven holds one (16 of 115), and half of the 106 switches of GS-TAC-07 leave one (53) |

Per stratum: chance starts: 23 chances per game; shot chances: the 86 of them that end in a shot (assumed 75 %); first pass: 65 of them; spot path visits: about 4 visits on 43 chances; initial matchups: five pairs on 31 chances; mismatches: about 16 seen in the 115 chances and 53 on the switches of GS-TAC-07.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| mismatch cause at the policy | R-MX-02 | `plan(target=0.85, tolerance=0.1)` | 106 | about 69 |

Numbers the requirements name, examined:

- **on gold-v1 chances (no number, twelve rows)** (R-PS-03 to R-PS-19, R-MX-02, R-MX-04): No row names a number. One record on 115 chances serves ten of the twelve rows at the class tolerance; the two mismatch rows are reported on about 69.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| advance and crossing | R-PS-03 | share of chances with the crossing time within 0.3 s (target 0.90); who brought it up and the crossing side beside it | `share_gate` | chance starts |
| first pass | R-PS-04 | share of chances with passer and receiver both right (target 0.95, read on its part of 65) and with the right type (target 0.85) | `share_gate` | chance starts |
| first dribble | R-PS-05, R-PS-19 | share of chances with the right direction of the first dribble (target 0.90); hand and forcing direction (target 0.90) on the chances where he could see them, with the count of not visible | `share_gate` | chance starts |
| first action | R-PS-06 | share of chances with the right type of first action (target 0.85) | `share_gate` | chance starts |
| side flow and counts | R-PS-07, R-PS-13 | share of chances whose side sequence equals his (target 0.90) and whose pass and touch counts are within 1 of his (target 0.90) | `share_gate` | chance starts |
| spot path | R-PS-12 | share of his spot visits that the stored path has in the same place of the sequence (target 0.85) | `share_gate` | spot path visits |
| matchups at the start | R-PS-09 | share of defender and attacker pairs at the start that are right (target 0.90); the scheme at the start is read on GS-TAC-08 | `share_gate` | initial matchups |
| defender changes on the shooter | R-PS-18 | share of shot chances whose count of defender changes is within 1 of his (target 0.90) | `share_gate` | shot chances |
| mismatches | R-MX-02, R-MX-04 | share of marked mismatches with the right cause (target 0.85) and with a duration within 0.5 s (target 0.80), each with its exact interval Result reads: about 69 mismatches support a tolerance of 0.13. | `reported` | mismatches |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; chance start: live 0.7, trans 0.1, blob 0.1, slob 0.1.

**Sampling.** Chances from the play-by-play cut in the seeded order of each game, by offense team and start type. The first 60 are the chain-pass chances of GS-TAC-04: their passes are tagged, so the first pass, the counts and the side flow are read from there and checked, not keyed again. The spot path is tapped on the first 43 chances and the matchups at the start on the first 31 half-court chances against a man defense. Mismatches: every one seen in the 115 chances, and every switch of GS-TAC-07 that leaves a mismatch by the roster rule.

**Left out.** chances that end before the ball crosses half court: only the advance fields are filled; second chances after an offensive rebound for the advance fields; whether a mismatch was hunted on purpose when it cannot be seen: keyed switch or none; replay footage; the hold game G04.

**Pre-label.** Allowed. By: official record and his own earlier labels only: the play-by-play lineups as pick lists, the public roster for the mismatch rule, his pass tags of GS-TAC-04 for the first pass and the counts. Why: his own tags are gold already; showing them saves keying and a difference is a consistency flag. Condition: nothing the session judges is shown; a class proposal opens only after a blind pilot of 30 chances at 0.90. Never shown: a first-action type or a pass type from the session; the matchups at the start: nearest-defender guesses would pull his label; a mismatch flag from the session.

**Time.** 2.70 h of active time; mean 52.85 s per label (mean over the work items; calc: 9,725 s over 184 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| chances shared with the chain pass | 60 | 55 | the start record without the pass fields | the passes are there | assumed: 20 s less than a new chance |
| other chances | 55 | 75 | the whole start record | an 18 s clip twice, six picks, ten keys and two frames | assumed: between his turnover item (27.5 s) and his screens possession (3.3 min), both measured; timed on the first 20 |
| spot paths | 43 | 15 | about four taps | one tap per visit | assumed: a point click is 2.4 s (published), each tap with a holder |
| matchups at the start | 31 | 20 | five pairs | as the defender instant of GS-TAC-07 | assumed: timed with GS-TAC-07 |
| mismatches | 69 | 15 | cause, correction and two frames | the play is on screen | assumed: one stepped mark and two keys |

**Quality.** Agreement: class: Cohen's kappa of first-pass type, first-action type, dribble direction, mismatch cause and correction on re-shown chances (at least 0.75); identity: share of re-shown chances with the same players in every field (at least 1); count: share of re-shown chances with the same pass, touch and change counts (at least 0.9); time: share of re-marked crossing, first-action and mismatch frames within 2 frames (at least 0.9). Re-shown blind: 0.326 of the items (blind re-show of 60 chances with the whole start record). Consistency checks: CC-03 numbers on the roster, CC-07 legal transitions, CC-08 named-spot membership, CC-09 event order, CC-11 no duplicates, CC-12 live main camera only.

**Exists already.** none. The screens tool holds a start tag per possession cut (live, transition, baseline or sideline out of bounds). Reusable: those start tags as the stratum; the pass tags of GS-TAC-04; the crossings of GS-STA-04; the census rows of GS-TAC-08.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| chance starts | drawn | 115 | 115 | 0 |  |

**Unlocks.** the twelve possession-start rows of P3, which name no sample of their own; R-MX-02: why a mismatch arose, the input of the mismatch value rows.

<details><summary>Notes of the record</summary>

- A mismatch is defined by public roster data (listed position and height), not by a coach's view of who is a weak defender. That view needs staff and is not labelled.
- Hand and forcing direction (R-PS-19) are judged by eye at broadcast distance; where he cannot see them he keys not_visible and the row reports that share.
- Twelve rows on one record: the cost per row is about 13 minutes of his time.

</details>

### GS-TAC-12 Named-spot checks on film

Gate or phase baseline 1; unit event; order 4; minimum schedule: yes; labeller: owner. Serves: R-PC-23, named_spots:sign_conventions, named_spots:timing_windows.

**One label.** Three checks of the named-spot dictionary against film. (1) On 86 shots: the court region of the shooter's last floor contact before the release and the side, as he sees it. The play-by-play coordinate of the same shot must land in the same region. (2) Twelve of those shots are corner threes, three for each team in each half: their side on film against the sign of the provider's x. (3) On the 86 drives of GS-TAC-04: every lift, drift, shake and fill by another attacker and the low man's rotation, each with the frame it starts, so that the timing windows of the dictionary can be compared with what players do. Capture radii and band edges are fitted to tracked positions, not to labels, and are not in this set.

**How many and why.** 293 labels in 5 clusters. Cluster unit: the shot; the drive for the responses. Intra-cluster correlation 0.2 (two responses to one drive; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| shot spots | shots with the region and side he sees | 86 | 86 | class | `plan(target=0.9, tolerance=0.1)` |  |
| corner three sides | corner threes among them, for the sign of x | 12 | 4 | report | `census(count_per_cluster=3, clusters=4)` | the "about 10" of the named-spots page, made 12 so that each team and half has three |
| drive responses | lifts, drifts, shakes, fills and low-man rotations on the 86 drives | 207 | 86 | report | `census(count_per_cluster=2.4, clusters=86)` | assumed: 2.4 per drive; about 35 per word, which fixes a mean time to 0.1 s at a spread of 0.3 s |

Per stratum: shot spots: 86 of the 270 shot items of GS-TAC-04; corner three sides: three per team and half; drive responses: about 2.4 responses on each of the 86 drives.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| instances per timing word | named_spots:timing_windows | `mean_plan(sd=0.3, half_width=0.1)` | 35 | about 207 over six words |

Numbers the requirements name, examined:

- **100 sampled shots; the two pilot games** (R-PC-23): 86 shots are taken, on five games instead of the two pilot replays: one of the two replays is the hold game (OQ-GL-4).
- **about 10 known corner threes per provider** (docs/data/named_spots.md section 12): Enough: the question is one sign, not a rate. CBBD was checked on 4 makes; it is done again on 12. ESPN is done on the same 12 shots. NBA and Synergy coordinates are not in the repo and cannot be checked.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| play-by-play spot against the video spot | R-PC-23 | share of shots whose play-by-play coordinate falls in the region he keyed (target 0.90), shots near a boundary apart. That the rims land on the rim centres is a data check without labels | `share_gate` | shot spots |
| left and right of a provider | named_spots:sign_conventions | corner threes whose side by the provider's coordinate, after our sign rule, equals the side on film. Passes only with 0 differences, per provider Result reads: a wrong sign flips every shot, so 12 of 12 settles it; as a share, 0 of 12 only bounds the error below 0.22. | `zero_gate` | corner three sides |
| timing of lift, drift, shake, fill and the low man | named_spots:timing_windows | per word: median and 90th percentile of the time from the drive start to the response start, with a bootstrap interval over drives, beside the window the dictionary holds; share of responses inside that window Result reads: a window is set on development games, never on these; gold says whether the set window holds. | `reported` | drive responses |

</details>

**Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; half: first half 0.5, second half 0.5; team: msu 0.5, opponent 0.5; shot range: three pointer 0.65, other 0.35.

**Sampling.** Shot spots (step 1, order 5, before milestone M1): 86 play-by-play shot rows of the five tactics games, opened straight from the play-by-play (the row gives the clock; the clock map places the clip), at random by half and team. The draw never reads the coordinate, because the coordinate is the thing under test: it over-draws three-point tries (56 of the 86) so that about twelve corner threes are among them, and he keys which ones are corner threes on film. If fewer than twelve turn up, further three-point tries of the same seeded order are opened until there are twelve. Every row stores its probability. Pack 0.1.0 drew the 86 from the shot items of GS-TAC-04, which put this check at order 30, long after the milestone that reads the play-by-play location as truth. Drive responses (step 2): every one of the 86 drives of GS-TAC-04.

**Left out.** capture radii, wing band edges, the dunker box: fitted to the density of tracked positions, not labelled; zone and press anchors: fitted to tracked positions; the grounded-foot classifier and the floor-position error: GS-VIS-09; the shot-clock display convention: GS-STA-01; NBA and Synergy coordinates: not held; the hold game G04.

**Pre-label.** Not allowed. By: nobody. The session opens the shot item and hides the play-by-play coordinate; it opens each drive with the pick list of the four other attackers. Why: the play-by-play coordinate is the thing under test, and no pilot exists for the relocation words. Pilot: none. The CBBD sign was checked once on 4 makes of the exhibition; nothing else of this set was ever labelled. A pilot of 30 drives opens with the set. Never shown: the play-by-play coordinate or its region beside the shot; a relocation word from the session.

**Time.** 1.24 h of active time; mean 15.263 s per label (mean over the labels of the record: the work items below over 293 labels; calc: 4,472 s of work items over 293 labels (pack 0.1.1)).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| shot spots | 86 | 12 | one shot opened from its play-by-play row: watch it once, two keys (region, side) | the release is replayed once | assumed: two key presses |
| drives watched for responses | 86 | 40 | one drive, about 2.4 responses with two frames each | four or five stepped marks | assumed: a stepped mark is put at 8 s in GS-VIS-08 |

- hours first step: 0.29 h (step 1, the shot spots alone (86 x 12 s): what order 4 means. The drive responses (0.96 h) wait for the drives of GS-TAC-04, order 23)

**Quality.** Agreement: class: Cohen's kappa of the region and of the response word on re-shown items (at least 0.75); time: share of re-marked response frames within 2 frames (at least 0.9). Re-shown blind: 0.41 of the items (blind re-show of 60 shot spots and 25 drives (about 60 responses)). Consistency checks: CC-03 numbers on the roster, CC-08 named-spot membership, CC-09 event order, CC-12 live main camera only.

**Exists already.** the CBBD sign check on 4 exhibition makes. Reusable: the drive items of GS-TAC-04 for the second step.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| shot spots | drawn | 86 | 86 | 0 | play-by-play shot rows that carry a coordinate, opened directly (not through the shot items of GS-TAC-04). Three-point tries are over-drawn so that twelve corner threes are among them; the coordinate itself is never shown and is not read by the draw |
| items | derived | 207 | - | 0 | drive responses ride on the 86 drives of GS-TAC-04; the shot spots are drawn above |

**Cannot be labelled yet.**

- Whether MSU staff use the spot words (slot, nail, dunker, short corner, lift, shake) the way the dictionary defines them. Staff are excluded for now. The words follow public coaching use; the check with staff stays open and no gold label depends on it.
- The transition thresholds of section 12 of the named-spots page (handler speed, set dwell). They are fitted on development breaks labelled by the chapter of GS-TAC-09, not on gold.

**Unlocks.** milestone M1 of the build: the play-by-play shot location may be read as truth (side and court end of each provider checked on film); R-PC-23: the spot shooting map may be built from play-by-play coordinates; baseline 1 (named spots): the two section-12 items that film labels can settle.

<details><summary>Notes of the record</summary>

- Of the eight items in section 12 of the named-spots page, labels settle two here (sign, timing), two in other sets (floor error, shot-clock display) and none of the other four: those are fits to tracked positions.
- A label by eye is coarse near a region edge. Shots he marks near a boundary are reported apart and do not count against the 0.90.

</details>

### GS-TAC-13 Rated decisions and doubled timing marks

Gate or phase P5; unit event; order 31; minimum schedule: no; labeller: owner. Serves: R-VL-05, R-CO-01, R-CO-02, R-CO-03.

**One label.** Four parts. (1) Rated decisions: on 135 touches he says whether the player had a clearly better option than the one he took, and which. The test reads only the sign. (2) Catch to action: the catch frame and the frame of the first action on 125 touches, marked a second time, blind, at least a week after the first marks of GS-VIS-08. (3) Reaction onsets: the same second mark for the 125 onset frames of GS-TAC-07, with a key for a defender who moved before the pass left the hand. The timing rows ask 80 to 100 ms, which is two to three frames; one mark is good to one frame, so the rows cannot be read until each time has two marks. (4) Fifty runs of a player between two court lines, with the two crossing frames: a known distance to check metres covered.

**How many and why.** 385 labels in 3 clusters. Cluster unit: the touch, the pass, the run: one item each. Intra-cluster correlation 0.2 (would apply to two items of one possession; the draws take one; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| rated decisions | touches with his rating of the option taken | 135 | 135 | class | `plan(target=0.75, tolerance=0.1)` |  |
| catch to action | touches with the second marks of catch and first action | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| reaction onsets | pass reactions with the second mark of the onset | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| pre moved onsets | reactions he keys as started before the release | 25 | 125 | report | `census(count_per_cluster=0.2, clusters=125)` | assumed: one reaction in five |

Per stratum: rated decisions: 135 of the 294 touch items of GS-VIS-08; catch to action: 125 of them; reaction onsets: the 125 pass reactions of GS-TAC-07; pre moved onsets: about one in five of them.

<details><summary>Tests, derived sizes and examined numbers</summary>

Tests that read a part sized by another test:

| Test | Rows | Basis | Needs | Available |
|---|---|---|---|---|
| anticipation at the policy | R-CO-03 | `plan(target=0.8, tolerance=0.1)` | 125 | about 25; 125 would need about 625 reactions timed |

Numbers the requirements name, examined:

- **100 decisions rated by the owner** (R-VL-05): 135 are taken: 100 support a tolerance of 0.12.
- **200 catches; 100 reactions on game 1; 100 cases** (R-CO-01, R-CO-02, R-CO-03): 125 each, marked twice. The limit of these rows is the label, not the count: 80 ms is 2.4 frames at 30 fps. "Game 1" is one of the two replays; the labels sit on the three core games, where GS-VIS-08 holds the first marks. The source-tier replay gets them only if GS-VIS-08 is extended to it (OQ-GL-4).

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| decision sign | R-VL-05 | share of rated touches on which the sign of the stored decision quality equals his rating (target 0.75): negative when he names a better option, not negative when he names none | `share_gate` | rated decisions |
| catch to first action | R-CO-01 | share of touches whose stored latency is within 80 ms of the hand timing (target 0.80), the hand timing being the mean of two marks of each frame; the spread of the two marks beside it Result reads: gated only if the two marks agree within 1 frame on 90 % of items; else reported with the label spread. | `share_gate` | catch to action |
| defensive reaction onset | R-CO-02 | share of reactions whose stored onset is within 0.10 s of the mean of the two marks (target 0.80) | `share_gate` | reaction onsets |
| anticipation | R-CO-03 | share of reactions he keyed as moved-before-release that the system stores with a negative latency (target 0.80), with its exact interval Result reads: about 25 such cases support a tolerance of 0.24. | `reported` | pre moved onsets |

</details>

**Strata.** game: G01 0.334, G02 0.333, G03 0.333; pressure: defender within 2 m 0.5, defender beyond 2 m 0.5; touch end: pass 0.6, shot 0.25, drive or other 0.15.

**Sampling.** Rated decisions: 135 of the touch items of GS-VIS-08 on which all four teammates are in frame, by how the touch ends and by whether a defender is close (keyed by him on the item, since no positions exist yet). Catch to action: 125 of the same touch items. Reaction onsets: the 125 pass reactions of GS-TAC-07, which are drawn from the same touch items. Line crossings: 49 full-court or half-court runs of one player in the breaks of GS-TAC-09 on the core games, where both lines are in frame. R-CO-02 names "game 1", a tournament replay; the labels sit on the core games because the first marks are there (OQ-GL-4).

**Left out.** touches with a teammate out of frame (decision rows); top speed, sprint counts and jump height: no film truth (core out_of_scope); the value in points of a decision: only its sign is rated; replay footage; the hold game G04.

**Pre-label.** Not allowed. By: nobody. The first marks are hidden when he makes the second; the tool draws the items. Why: a second mark that sees the first is not a second mark, and a rating that sees the model's value is not a rating. Pilot: none for ratings or onsets. A pilot of 30 rated touches opens with the set; the session rates every touch blind as the second rater. Never shown: the first mark of any frame; the stored decision value or its sign; the stored latency.

**Time.** 2.38 h of active time; mean 22.52 s per label (mean over the work items; calc: 9,775 s over 434 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| rated decisions | 135 | 30 | one touch, one rating, one pick | he must look at all five attackers | assumed: near his turnover item, 27.5 s (measured) |
| catch and first-action marks | 125 | 16 | two stepped frames | two stepped marks | assumed: a stepped mark is put at 8 s in GS-VIS-08 |
| onset marks | 125 | 20 | one stepped frame and one key | as the first onset mark | assumed: GS-TAC-07 |

**Quality.** Agreement: time: share of first and second marks of one frame within 2 frames, per frame type (catch, first action, onset, crossing) (at least 0.9); class: Cohen's kappa of the better-option rating on 60 re-shown touches; owner against the session beside it (at least 0.75). Re-shown blind: 0.714 of the items (the 250 second marks are themselves the re-show of the two timing types; 60 rated decisions are shown again blind). Consistency checks: CC-03 numbers on the roster, CC-09 event order, CC-12 live main camera only.

**Exists already.** none. Reusable: the first marks of GS-VIS-08 (catch, release) and of GS-TAC-07 (onset); the painted distances of config/named_spots.yaml.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| items | derived | 135 | - | 0 | items are touches of GS-VIS-08 and pass reactions of GS-TAC-07 |

**Unlocks.** R-CO-01, R-CO-02: latency rows that can be gated at all; R-VL-05: the first check of the decision-quality sign.

<details><summary>Notes of the record</summary>

- Why second marks are a set of their own: a label error must stay below one third of the error a row allows (core statistics.params.label_error_share_of_allowed). For 80 ms that is 27 ms, less than one frame. The mean of two marks that agree is the best a hand label can do at 30 fps; where they differ by more than 2 frames he decides again.
- If the recordings were 59.94 fps (the identity pack's standard) one frame would be 17 ms and single marks would do.
- A rating is an opinion of one person. The row asks for exactly that ("rated by Aldemir"); the 60 re-shown touches say how stable it is.

</details>

### GS-TAC-14 Coach reactions, conduct gestures, bench counts

Gate or phase P5; unit clip; order 32; minimum schedule: no; labeller: owner. Serves: R-CC-04, R-CC-10, R-CC-11.

**One label.** Three kinds of clip. A coach clip is a few seconds in which the broadcast shows a head coach; he keys what the coach does (seated, standing, gesturing, talking to an official). A conduct clip is a dead-ball window after a whistle or a basket; he keys the gesture of a player if there is one (complaint to an official, standing over an opponent, pointing, calling to the crowd, celebration), who makes it and at whom. A bench still is one wide view of a bench; he counts the people by role. The coach is known by where he stands and the player by his number; no face is used, stored or matched.

**How many and why.** 265 labels in 6 clusters. Cluster unit: the clip. Intra-cluster correlation 0.2 (would apply to two clips of one dead ball; the draw takes one; assumed: core statistics.params.icc_same_possession). Cluster size 1, design effect 1.

| Part | What | Labels | Clusters | Tier | Basis (power.py) | Reads |
|---|---|---|---|---|---|---|
| coach clips | clips that show a head coach | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| conduct clips | dead-ball windows keyed for a player gesture | 125 | 125 | class | `plan(target=0.8, tolerance=0.1)` |  |
| player technicals | technical fouls on players, each linked or keyed not visible | 3 | 6 | report | `census(count_per_cluster=0.5, clusters=6)` | assumed: one in two games |
| bench counts | one count per bench and game | 12 | 6 | report | `census(count_per_cluster=2, clusters=6)` |  |

Per stratum: coach clips: about 21 per game on six games, both coaches; conduct clips: about 21 dead-ball windows per game; player technicals: every one in the play-by-play of six games; bench counts: two benches of six games.

<details><summary>Tests, derived sizes and examined numbers</summary>

Numbers the requirements name, examined:

- **100 clips** (R-CC-04, R-CC-11): 125 each: 100 fall just short of the class tolerance and a clip costs about 10 s.
- **a hand count on 20 games** (R-CC-10): Gold holds six games outside the hold game that are labelled for more than the clock; 20 would pull the nine clock-only games into a second use. Twelve bench counts are taken and the row is reported. It is a Should row and no model reads it.

Tests:

| Test | Rows | What it computes | Rule | Part |
|---|---|---|---|---|
| sideline reactions | R-CC-04 | share of coach clips with the right reaction class (target 0.80) | `share_gate` | coach clips |
| conduct gestures | R-CC-11 | share of conduct clips with the right gesture or none (target 0.80); because most clips hold none, kappa and the agreement on clips with a gesture are printed beside it | `share_gate` | conduct clips |
| technical fouls linked | R-CC-11 | every play-by-play technical foul on a player has a gesture row or the key not visible; the count missing is printed Result reads: the row names a share (80 %), not a zero, so this is no zero rule (core statistics.decision_rules.zero_gate): it is a completeness count of the labels, reported. | `reported` | player technicals |
| bench counts | R-CC-10 | share of team-games whose video count per role is within 1 of his count, with its exact interval Result reads: 12 team-games support a tolerance of 0.30. | `reported` | bench counts |

</details>

**Strata.** game: G01 0.167, G02 0.167, G03 0.167, G05 0.167, G06 0.166, G07 0.166; coach team: msu 0.5, opponent 0.5; window after: foul or violation 0.5, made basket 0.3, timeout or period end 0.2.

**Sampling.** Coach clips: the instants GS-VIS-11 keys as bench view or close-up of a coach are the list; 125 are drawn by game and team. Conduct clips: 125 of the dead-ball windows of GS-STA-05 and of the make clips of GS-STA-03, by what came before the dead ball. Technical fouls: all in the play-by-play. Bench stills: the first wide view of each bench at a timeout.

**Left out.** any face crop, face keypoint or face match: never made, never stored; what a coach says and what a timeout is for: staff vocabulary (core out_of_scope R-CC-07); gestures of bench players and staff toward officials beyond the head coach clip; spectators; the hold game G04.

**Pre-label.** Allowed. By: official record and his own earlier labels only: the play-by-play technical fouls, the camera-view keys of GS-VIS-11 and the dead-ball windows of GS-STA-05 as the lists. Why: the lists cost nothing; nothing the session judges is shown. Condition: a class proposal opens only after a blind pilot of 30 clips at 0.90. Never shown: a reaction or gesture class from the session; any identification of a person by the face.

**Time.** 0.98 h of active time; mean 13.32 s per label (mean over the work items; calc: 3,530 s over 265 labels).

| Work item | Items | Seconds each | What he does | Why this time | Evidence |
|---|---|---|---|---|---|
| coach clips | 125 | 10 | one key on a 4 s clip | as his fastest turnover class | assumed: his live-steal turnover items took 9.7 s (median, measured) |
| conduct clips | 125 | 12 | one key, sometimes a pick and a frame | most windows hold no gesture | assumed: his dead-ball turnover class took 12.4 s (median, measured) |
| technical fouls | 3 | 20 | one link | the window is searched | assumed: timed with the set |
| bench counts | 12 | 60 | one still found and counted by role | finding a wide view takes most of it | assumed: as the kit colours of GS-VIS-03, 60 s per recording |

**Quality.** Agreement: class: Cohen's kappa of the coach reaction and of the gesture on re-shown clips, with raw agreement (at least 0.75); count: share of re-counted benches with every role count within 1 (at least 0.9). Re-shown blind: 0.453 of the items (blind re-show of 60 coach clips and 60 conduct clips). Consistency checks: CC-03 numbers on the roster, CC-10 official counts, CC-12 live main camera only.

**Exists already.** none. Reusable: the camera-view keys of GS-VIS-11; the dead-ball windows of GS-STA-05.

**The draw on the real pool.**

| Part | Status | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| items | derived | 125 | - | 0 | coach clips come from the instants GS-VIS-11 keys as bench or coach view; conduct clips from the dead-ball windows of GS-STA-05 |

**Unlocks.** R-CC-04, R-CC-11: the coach and conduct rows of P5; nothing a gate or a baseline waits for: this set is last.

<details><summary>Notes of the record</summary>

- No face data: the standing rule of the project holds here more than anywhere. A head coach is the person in the coaching box of that bench; a player is his jersey number.
- Conduct labels describe a gesture, never a judgement of the person. Private labels of this kind stay private like every label row.
- One hour in all. If hours are short this is the first set to drop.

</details>
