# Architecture decision record (build of December 2026)

Version 0.2, 4 Dec 2026 (0.1 of 3 Dec, revised after an independent review: section 10). Read
`docs/build/MISSION.md` first: this page turns its layers L0 to L8 into choices.

**Status of every choice: provisional.** A choice becomes final only when its bake-off has run on our own clips.
Until then the published numbers below are other people's footage, and each one says how far it is from ours.

How to read the tags:

- `[DT] [CC] [BALL] [POSE] [FP] [SYS]` name the six research notes of 3 Dec 2026 (detection and tracking, court and
  camera, ball, pose and body, fingerprint and actions, system and evaluation). They sit in the private work folder,
  `build_2026-12/research/`, with every source link. `[ID]` is `docs/research/identity_unique_lock.md`. `[G1]` is the
  gold-v1 labelling plan (`docs/data/gold_v1_plan.md`, `gold_v1_sets.md`). The main public sources are in section 9.
- **est.** = an estimate made in a note, not a published or measured number. **Not established** = no source has it;
  the measurement that would settle it is named.
- Requirement ids (R-DT-01 and so on) are the existing targets of the gold-v1 gates. This page does not invent targets.
- Time boxes are proposals of this page unless a note is cited.

## 1. The pipeline and the one contract

```
recording (private) ─┬─► L0 shots and live play ──► live main-camera shots (frame ranges, view class)
scorebug clock, PBP ─┘                                   │
                                                         ▼
                              L2 detect player, referee on every frame ──► boxes
                                   │                                   │
          boxes mask floor pixels  ▼                                   ▼
   L1 camera per frame (centre per game; pan, tilt, roll,     P  2-D pose on every box (21 points, no face points)
      focal length, one distortion term) + confidence                  │
                                   │                                   ▼
                                   │                    L3a pure tracklets inside one shot (kit feature read
                                   ▼                        inside pose polygons only: torso, shorts, shoes)
        foot point ─► court metres with covariance ◄───────────────────┘
                                   │
                                   ▼
   L3b joins and splits in court metres; masks only on uncertain windows ─► tracks + link proposals
                                   │
          ┌────────────────────────┼─────────────────────────┐
          ▼                        ▼                         ▼
   L4 identity: jersey reads   L5 ball: 2-D track,      L2b person masks on event windows and upright frames
   ─► lock, hold or veto       holder, 3-D flight arcs   ─► L6 body: measures, 3-D mesh on a cloud GPU
          └────────────────────────┼─────────────────────────┘
                                   ▼
   L7 events and key moments (movement grammar on tracks, ball, pose; play-by-play times)
                                   ▼
   L8 state and value (stream E) ─► product pages, measurement lab, movement fingerprint
   The scorecard (section 4) reads every table above. Nothing writes back into an earlier stage.
```

Two passes are needed because the layers lean on each other. Pass one runs L0, L2, L1, 2-D pose and tracklets per
shot (pose comes before tracklets, because the kit feature is read inside pose polygons). Pass two works in court
metres: joins, identity, ball, masks, body, events.

**The contract.** Every stage writes tables, one file per L0 shot. Every row obeys the same four rules.

| Field | Rule |
|---|---|
| value | A number with its unit (metres, seconds, degrees, probability) or a label. `unknown` is a legal value and is written, never dropped |
| error | One standard deviation or an interval, in the unit of the value, plus how it was obtained: measured on gold, propagated from inputs (covariance), or assumed (and the assumption named) |
| grade | `observed`, `inferred`, `carried` or `unknown` (the vocabulary of the live-state pack). An output never has a better grade than its worst input. Seen and inferred positions are never averaged into one number [SYS] |
| frames | The recording code and the frames the row came from, so any number can be traced back to pixels |

Each file also carries a run record (code version, config hash, weights hash) as `config/data_platform.yaml` defines
it. Table names and columns follow that pack; where a table is missing, the pack changes first, with a journal line.

## 2. Decisions per layer

Four rules hold for every bake-off below.

1. **Choosing never reads gold.** Training and tuning use the training games of the development pool. Every pass
   mark is judged on that pool's holdout games (section 4.1). The mark is the requirement's target; the same target
   is read on gold later, under the read budget of section 4.4.
2. **A listed candidate is built inside the time box.** A challenger that is not built is not listed, and the
   choice is then marked unchallenged.
3. **If no candidate passes:** the best one ships as provisional, its rows are graded `inferred`, and a requirement
   change is opened.
4. **Pre-labels never come from the candidate expected to win, or from a close relative of it.** Where every model
   is a candidate they come from the baseline, so any leftover bias works against the primary.

### L0 Capture, shots and live play

| Item | Decision |
|---|---|
| Primary | Cuts: TransNetV2 on 48×27 frames. View class per shot (main-wide, main-tight, baseline, close-up or bench, crowd or graphic, replay angle): a linear probe on SigLIP2 embeddings of 3 frames, cross-checked by whether L1 fits the court with this game's camera centre. Replay: per-network wipe template plus the frozen clock. Live play = (scorebug clock running OR free-throw state) AND main camera AND L1 confident, padded by 1 s [CC]. The clock comes from the existing scorebug reader (clock maps on 33 games, median availability 0.82 [G1]) |
| Fallback | Histogram-difference cuts; a per-game k-means "main camera" prototype in place of SigLIP2 [CC] |
| Switch if | The probe adds under 2 points of live-play F1 over the camera-centre check alone: use the prototype. Cut recall on our own wipes and dissolves is more than 3 points behind: try AutoShot or PERSIST [CC] |
| Licence | TransNetV2: code MIT, weights MIT, training data IACC.3 and ClipShots (research terms; the chain is not established, logged in LICENSES.md). SigLIP2: code and weights Apache-2.0, training data WebLI (not released). AutoShot: MIT |
| Expected accuracy | TransNetV2 cut F1 0.967 (BBC) and 0.726 (ClipShots): general video, not sport. Histogram difference on logo transitions 82.2 mAP: soccer broadcast. Live-play recall and precision on NCAA broadcast: **not established**; the L0 bake-off measures it |
| Compute per game | Laptop, about 10 to 20 minutes (est.) [SYS] |
| Bake-off | Candidates: primary, fallback. Clips: about 300 shots from the holdout games, labelled by view class (Claude labels, the owner spot-checks for 20 minutes), plus a sample of wipes and dissolves. Metric: main-camera precision and recall; live-play recall and precision against the clock and hand-checked segments; view-class accuracy; cut recall by transition type. Pass mark: main-camera precision at least 0.99 and recall at least 0.97 (R-VI-03; precision ranks first, because a wrong frame poisons tracking) and no missed replay segment. Time box: 1 week |

### L1 Court registration

| Item | Decision |
|---|---|
| Primary | A fixed-centre pan-tilt-zoom tracker, written by us from the published methods [CC]. Court detector: the RF-DETR Keypoint preview checkpoint (one size, 576 px input), fine-tuned for 50 to 60 NCAA points, including the rim centre at 3.048 m and the backboard corners, plus RF-DETR-Seg S line masks. The camera centre is solved once per game from 20 to 50 wide frames. Per frame only pan, tilt, roll, focal length and one distortion term are solved (distortion tied to focal length by a per-game curve), by Levenberg-Marquardt with a robust loss on points and line segments. Between detections the camera is tracked by optical flow on floor pixels, players masked out. Confidence is the overlap of projected lines with the line masks; below 0.5, and at every cut, the camera is re-initialised, for which two point matches are enough. Camera parameters are smoothed offline |
| Foot points | Midpoint of the two ankles, projected onto a plane 0.09 m above the floor. Feet hidden: pelvis plus the player's leg length. Airborne: take-off and landing points with a ballistic path between. Every position carries a covariance [CC] |
| Fallback | A homography per frame from the same keypoints (RANSAC, roboflow/sports), a Kalman filter on it and one distortion correction per game. It cannot place points above the floor (rim, ball) |
| Switch if | Ship the fallback if it is within 5 cm of the primary on median error with completeness at least as good on 3 games, or if the primary still diverges on more than 5 % of main-camera frames after 2 weeks. The primary is required if the fallback's 95th percentile is above 0.5 m on tight or baseline frames [CC] |
| Licence | RF-DETR Keypoint: one preview checkpoint (June 2026, class `RFDETRKeypointPreview`), code and weights Apache-2.0, pretrained on COCO person keypoints; its API and weights may change, so the package version and the checkpoint's SHA-256 are written into the run record at adoption. RF-DETR-Seg (N to L): code and weights Apache-2.0; pretraining COCO and Objects365. Our training labels: the Roboflow basketball-court-detection-2 set (CC BY 4.0, NBA floors), our own NCAA frames (private), synthetic renders. Segment-loss code from TVCalib (MIT; its weights are not used). roboflow/sports MIT. **Never copied:** BroadTrack (its licence makes derivatives the vendor's property), PnLCalib and NBJW (GPL-2.0), KaliCalib (CeCILL-2.1); they are read, or run privately as comparators. **Patents are a separate question:** writing our own code answers copyright only. Granted US patents on calibrating broadcast cameras exist, among them three of Stats LLC: 11,861,806 and its continuation 12,579,602 ("End-to-end camera calibration for broadcast video") and 12,299,900 (moving cameras; optical flow between key frames). Their claims have not been read against our method. That reading comes before any commercial use, and the line belongs in LICENSES.md |
| Expected accuracy | Court-line error at 720p: wide frames 0.08 to 0.15 m median and 0.3 to 0.5 m at the 95th percentile; tight or baseline frames 0.15 to 0.3 m and about 0.8 m (est., scaled from 2.4 px median at 1080p on soccer). Anchors: 0.42 m and 0.20 m median on two soccer sets; 0.144 m on volleyball broadcast; 1.27 m RMS on basketball from fixed arena cameras at 540p. Pixel scale at 720p: 0.7 to 2.2 cm per pixel along the court, 1.0 to 4.9 across it (own arithmetic, assumed camera position). Any measured error on NCAA broadcast: **not established** [CC] |
| Compute per game | Laptop 1 to 3 hours (est.), detecting on every second frame with flow in between; each detector training run 1 to 2 GPU-hours [CC] |
| Bake-off | Candidates: A primary, B fallback, C one GPL method as a private reference, D a hosted court model plus homography. Clips: about 250 frames from 5 holdout games and at least 3 arenas, stratified (wide, tight, baseline, fast pan, zoom, floor with a large logo), annotated as points along court lines so one label set scores any camera model; Claude clicks them by name without any court model's output on screen, the owner confirms 50 (about 1 hour). Metric: distance in metres from the back-projected line points to the true line, median and 95th percentile, along and across the court separately; completeness; jitter of a still point; re-initialisations per minute. Pass mark: floor mapping error at most 0.30 m median and 0.60 m at the 90th percentile (R-CG-03). Time box: 2 weeks [CC]. 1080p frames wait for the first 1080p development recording |

The restricted-area arc is 1.2192 m to its inner edge and 1.2700 m to its outer edge (`config/named_spots.yaml`).
Both figures in the notes are right; labels name the edge they sit on.

### L2 Detection

| Item | Decision |
|---|---|
| Primary | RF-DETR Medium, fine-tuned on our NCAA frames for two classes, player and referee, run on every frame; the Small size on the laptop [DT]. The ball is found by L5's own model and the rim is projected from L1, not detected [BALL]. People off the court are rejected by court bounds in L3 |
| Masks (L2b, added by the review) | RF-DETR-Seg (Apache-2.0) person instance masks, stored per box, only on L6 event windows and upright frames: they give the silhouette for the private height check and the first cut of the shoe. EdgeTAM masks exist only on L3's uncertain windows and do not serve this. Mask edge error on our frames: **not established**; it is measured against hand-traced edges on 50 upright frames, and the shoe outline has its own bake-off (`MEASUREMENT_LAB.md`, section 5). Kit colour does not use masks (L3, L4) |
| Fallback | D-FINE-M or RT-DETRv4-M (both Apache-2.0) [DT] |
| Switch if | Recall on referees or occluded players is under 97 % and an alternative is at least 1.5 AP better on our frames. Detecting every other frame is allowed on the laptop preview only, and only if it costs at most 1 AssA point [DT] |
| Licence | RF-DETR N to L: code and weights Apache-2.0 (the XL sizes are under a platform licence: avoided); pretraining COCO and Objects365; fine-tuning on private frames. Not used: Ultralytics YOLO (AGPL), DEIMv2 (non-commercial) |
| Expected accuracy | 54.7 AP on COCO at 4.4 ms on a T4: photos, not basketball. Detection accuracy 88 to 89 (DetA) for the best trackers on SportsMOT: 720p sports clips with another detector. Recall on NCAA frames, and on referees at all: **not established** [DT] |
| Compute per game | Cloud T4 or L4: about 200 frames per second, model only. Laptop: 25 to 40 ms per frame through CoreML (est., from another chip). Measured on this laptop in M0, another detector, unoptimised: 22.2 frames per second at 640 px, 6.1 at 1280 px [DT][SYS] |
| Bake-off | Candidates: RF-DETR S and M, D-FINE-M, RT-DETRv4-M, and the M0 detector as the baseline, all fine-tuned on the same frames. Clips: about 1,500 frames from 5 or more development games, pre-labelled by SAM 3 text prompts alone (a labeller, not a candidate; the note's RF-DETR pre-labels are dropped because they would favour RF-DETR). Fine-tuning uses the frames of the training games; the score is read on about 300 frames of the holdout games, which the owner confirms (1 to 2 hours). Metric: recall and precision per class; share of frames with ten players found. Pass mark: recall at least 0.99 and precision at least 0.98 for on-court players (R-DT-01). Time box: 1 week |

### L3 Tracking

| Item | Decision |
|---|---|
| Primary | An offline cascade inside each main-camera shot [DT]. (a) Our own association in the style of Deep-EIoU: expanded-box overlap, a kit appearance feature, camera-motion compensation. The kit feature is computed only inside pose polygons: torso (shoulders to hips), shorts (hips to mid-thigh) and the two shoe boxes, minus pixels under any arm segment or another person's box. Every other pixel has zero weight, so bare arms, legs, neck and head never enter; a box without pose gets no kit feature. A unit test (`tests/vision/`) changes the pixels outside the polygons and requires an unchanged feature. It cuts a tracklet at every ambiguity it can see. (b) Mask propagation with EdgeTAM, only on windows where the assignment is uncertain (boxes overlapping by more than 0.3, a drop in track confidence, two players under 1 m apart). (c) Splitting and joining of tracklets in the style of GTA, checked in court metres: at most 10 m/s, inside the court, same team, ten on court. Every track ends at a camera cut |
| Fallback | roboflow/trackers (McByte or BoT-SORT with appearance) plus gta-link: no association code of our own [DT] |
| Switch if | SAM 3 beats EdgeTAM by 2 AssA points on contact windows: it becomes stage (b), on the cloud only [DT]. The fallback replaces stage (a) if it is at least as good on AssA and on tracklet purity (proposal of this page): then no association code of our own is kept. **Unchallenged in this round:** a learned association. The note's rule (CAMELTrack retrained on our clips gains 2 AssA points or cuts identity switches per minute by 20 %) needs identity-labelled training clips that we do not have; it is re-opened when such a set exists outside gold |
| Licence | Stage (a): our own code (the original Deep-EIoU repository has no licence file, so nothing is copied). Appearance model OSNet: code MIT; the public weights come from research-only or non-commercial sets, so we train our own on crops in which everything outside the pose polygons is grey. EdgeTAM: code and weights Apache-2.0, trained on Meta's SA-1B and SA-V. gta-link MIT. roboflow/trackers Apache-2.0. CAMELTrack (not in this round): code Apache-2.0, released weights from non-commercial data (retrain), one part under the Hippocratic licence (replace). SAM 3: custom licence, gated weights, cloud only. Not used: BoxMOT (AGPL), CoTracker (CC BY-NC) |
| Expected accuracy | SportsMOT test (720p, 25 frames per second, NBA, NCAA and Olympic clips, players only, **no camera cuts**): HOTA 77.2 and AssA 67.6 for Deep-EIoU; 81.0 and 74.5 with GTA; 80.4 and 72.8 for CAMELTrack; 87.2 and 84.2 with SAM 3 masks on uncertain windows (one preprint, no code). About 44 to 46 identity switches per minute of video (est.). Our expectation inside one shot: HOTA 78 to 85 (est.). Across cuts, or on a full NCAA game: **not established** by anyone [DT] |
| Compute per game | L2 and L3 together: 1 to 1.5 GPU-hours on one L4-class GPU with masks on about 10 % of frames (est.). Laptop without the mask stage: 2.4 to 4 hours (est.) [DT] |
| Bake-off | Candidates: ByteTrack, BoT-SORT with appearance, McByte, our stage (a), each with and without GTA, with EdgeTAM, and with SAM 3 (a drop-in for stage (b) on a cloud GPU). Clips: 10 contact-heavy main-camera clips of 60 s from the holdout games (post play, screens, rebounds). Pre-tracks come from ByteTrack, the baseline (rule 4); the owner fixes identity swaps only (his time: not established, measured on the first clip). Metric: HOTA, AssA, IDF1, identity switches per minute, tracklet purity, breaks per minute; the same with the court-metre checks off; linking across cuts on 3 halves. Pass mark: HOTA at least 0.70 with the lower end of its interval at 0.65 or more, and no tracklet holding two people (R-DT-04). Time box: 2 weeks |

### L4 Identity (the rules are in section 3)

| Item | Decision |
|---|---|
| Primary | The identity pack's lock on top of L3 tracklets. Number reading: a legibility classifier, then PARSeq fine-tuned on our torso crops (the torso comes from 2-D pose), then the pack's own evidence rules. Team from kit colour inside the torso and shorts polygons of L3 stage (a), never from the whole mask or box, which hold skin. The per-game kit card uses the same polygons: this is the method behind the pack's "skin masked" [ID][SYS] |
| Fallback | A two-head digit classifier on small crops [ID]. A vision-language model is a comparator and a helper in the review queue only |
| Switch if | The other reader gives fewer wrong full reads on the same 300 legible holdout crops (so at an equal count of legible reads), by McNemar's test on the paired outcomes, p < 0.05. Otherwise the primary stays (rule set by the review; the notes give none) |
| Licence | PARSeq: code and weights Apache-2.0; trained on synthetic and real scene-text sets with mixed terms. Our classifiers: own code, own crops. Not used: Llama-licensed models |
| Expected accuracy | 91.4 % per legible image (hockey); 92.85 % per tracklet (soccer); legible in 5.9 % of images (hockey). Digits are about 10 px (back) and 7 px (front) at 720p (own arithmetic) [ID]. In the pack's simulation (version 0.2.0, `coord/BOARD.md`) the lock holds zero swaps with 22 to 30 % of boxes locked on a good recording and 7 to 11 % on a poor one. On college broadcast: **not established**; the legible-read rate on our video settles it |
| Compute per game | About 50,000 sampled crops, minutes on any GPU (est.) [SYS] |
| Bake-off | Candidates: PARSeq, digit classifier, one vision-language model as comparator. Clips: torso crops from the development games, 300 legible ones from the holdout games for the switch rule; Claude types each number from the crop without a reader's output on screen, the owner confirms (his time: not established). First, three rates the pack needs from real video: legible reads per player-minute, how often a misread repeats, substitution timing against the video. Pass mark: zero wrong among 300 randomly drawn locked labels of the holdout games, checked by the owner (about 25 minutes), which bounds the error rate at 1.0 % (600 labels: 0.5 %) [SYS]; coverage is reported, not gated. The same check, and read accuracy on the 755 gold jersey tracks [G1], are the later gold reading. Time box: 2 weeks |

### L5 Ball

| Item | Decision |
|---|---|
| Primary | 2-D: the WASB heat-map design on 3 frames, retrained from scratch on our own point labels at 960×540 or native 720p (its published 512×288 input would shrink our 8 to 12 px ball to 3 to 5 px). Hidden ball: the holder state places it at the holder's wrist, error 0.3 to 0.5 m, grade inferred. 3-D: a ballistic fit per flight (gravity known, drag fixed) through the full L1 camera, anchored at the rim centre, the shooter's hand at release, the receiver's hand, and the floor at a bounce. Holder: a hidden-Markov model over the ten players plus flight, loose and dead, scored by ball-to-wrist distance, the existing court-metre rule and a team prior. Made or missed: the label comes from play-by-play and the scorebug; video only times the through-net frame. Dribbles are counted only from visible bounces [BALL] |
| Two modes | `post_anchored`: play-by-play events constrain the holder inside their time windows. `post_blind`: they are withheld, and agreement with them is the scoreboard number. The two are never mixed [BALL] |
| Fallback | RF-DETR-M fine-tuned for ball, rim and player at 1280 px or more, with the existing smoother; TOTNet for occlusion; floor position only, height unknown; the existing holder rule without play-by-play |
| Switch if | RF-DETR is 3 or more recall points better at 4 px, or finds the ball again faster after occlusion. TOTNet recovers over half of fully hidden frames within 10 px. A flight falls back to floor-only when its fit misses by more than 3 px or an anchor disagrees by more than 0.3 m; all shots do if this happens on over 20 % [BALL] |
| Licence | WASB: code MIT; the released weights and their NBA training clips have no stated licence, so they pre-label only and we ship our own retrain. TOTNet: code MIT. RF-DETR: Apache-2.0. Physics fit and holder model: own code. SportVU 2015-16: synthetic validation only, licence unclear, never redistributed |
| Expected accuracy | F1 82.6 at 4 px for WASB on NBA broadcast at 1080p, downscaled: the only published basketball broadcast figure. Hidden-ball accuracy 0.17 to 0.67 with TOTNet: tennis. Single-image 3-D: about 1 m error on high-resolution fixed panoramas, unusable at our ball size. Sender and receiver from player tracks alone: about 80 %, soccer. Our own estimates: recall 75 to 85 % on visible wide frames; 3-D within 0.2 m on shots; holder agreement with play-by-play 95 % or more. **The recall estimate is below the R-BL-01 gate of 0.90**, so the expected result of this bake-off is rule 3: a provisional detector, ball rows graded `inferred` where the ball is placed by the holder state, and a requirement change (for example a gate per visibility class). The published 4 px tolerance is at 512×288, about 10 px at 720p, so our 4 px mark at 720p is 2.5 times stricter and the two are not comparable. Recall at 8 to 12 px, 3-D error and holder accuracy on broadcast basketball: **not established** [BALL] |
| Compute per game | Laptop 2 to 4 hours for the live frames (est.); training 3 to 6 GPU-hours per run; fits and holder model run in seconds on CPU [BALL] |
| Bake-off | Candidates: WASB with the NBA weights as they are; WASB retrained at three input sizes; RF-DETR S and M; TOTNet. Clips: 1,500 wide frames from 3 holdout games, each with a visibility class; on these Claude clicks the ball without any detector's output on screen and the owner confirms (his time: not established). Training labels: 3,000 to 5,000 frames from 6 or more training games; pre-labelled by the released WASB weights, the owner corrects (600 to 900 frames an hour, so 4 to 8 hours). Metric: recall and precision at 4 and 8 px per visibility class; frames to find the ball again; speed. 3-D: SportVU tracks projected through our cameras with our detector's noise, then rim-hit error on real shots. Pass mark: ball recall 0.90 and precision 0.95 on visible-ball frames (R-BL-01); holder right on 0.95 of controlled frames (R-BL-02); pass and catch times within 2 frames on 0.90 (R-BL-04). Time box: 3 weeks, set by labelling |

### L6 Body

| Item | Decision |
|---|---|
| Primary | 2-D: RTMPose with the 26-point Halpe head; the m size on every player and every live frame, the x size on event windows. The five face points are dropped inside the wrapper, so 21 points are stored. Hands on close-ups: RTMW-x with its face block dropped. 3-D: SAM 3D Body on event windows only, prompted with our keypoints and the L2b masks, placed in court coordinates by the L1 camera and floor contact. No SLAM is used [POSE] |
| Fallback | 2-D: ViTPose++. 3-D: GEM-X, one track per run, on a cloud GPU, no body-shape output [POSE] |
| Switch if | 2-D: RTMPose-x is over 3 points behind on our 200 labelled crops, or its foot points miss the shoe by over 3 % of box height. 3-D: SAM 3D Body repeats bone lengths or jump heights worse than GEM-X, or costs over 5 times as much per track second [POSE] |
| Licence | MMPose code and RTMPose weights: Apache-2.0; training data mixed (COCO, MPII, AI Challenger, CrowdPose, Halpe, PoseTrack and others, some research-only: logged). SAM 3D Body: code and weights under Meta's custom SAM licence, gated download; its body model MHR is Apache-2.0. GEM-X: code Apache-2.0, weights under NVIDIA's open model licence. **Excluded:** Sapiens (version 1 is non-commercial; the version 2 licence bans biometric processing and re-identification) and every model that needs the SMPL body model (non-commercial) |
| Expected accuracy | 95.74 PCK on photo benchmarks for 2-D. 54.8 mm and 61.7 mm joint error for SAM 3D Body on phone-video sets. 214 mm for off-the-shelf 3-D on athletic motion in a lab set, a warning. Our own budget (est.): a joint is known to about 2.8 px, 4.7 cm, on the typical 120 px player; a 2-D joint angle to about 13° per frame. Pose accuracy on NCAA broadcast: **not established** [POSE] |
| Compute per game | 2-D on all players: about 1.5 hours on the laptop or 15 to 20 minutes on an L4 (est.). 3-D on 20,000 to 30,000 crops on a cloud GPU: speed **not established**, measured in the bake-off [POSE][SYS] |
| Bake-off | 2-D candidates: RTMPose-m and x, ViTPose++. Clips: 200 player crops from 4 holdout games (150 wide and 50 close-ups, all at 720p; 50 wide at 1080p are added once a 1080p development recording exists, and until then nothing is claimed for 1080p). 50 of the 200 are labelled blind, with no pre-label on screen, and twice on different days: the spread between the two passes is the label noise per joint, and it is subtracted in quadrature from each model's measured error. This matters because the annotator spread published for ankles (0.089 of object scale, COCO) is as large as the 2 % against 4 % question. The other 150 are pre-labelled by SAM 3D Body run without keypoint prompts (not a 2-D candidate) and confirmed by the owner. Owner time: about 3 hours in all (est. of this page; the note's 1.5 hours had no blind part). Metric: correct keypoints at two tolerances, heel and toe error, error per joint as a share of box height. 3-D: 40 event windows of 2 s, both candidates; metric: spread of thigh and shin length inside one track, agreement of two jump-height methods. Pass marks: joint error at most 4 % of box height after the label noise is removed, else angles and wingspan move to close-ups only; the repeatability gate of `MEASUREMENT_LAB.md`. Time box: 1 week for 2-D, 2 weeks for 3-D. Can start now |

### L7 Events and key moments

| Item | Decision |
|---|---|
| Primary | No new detector for windows: the existing movement grammar runs on tracks and ball, anchored to play-by-play times. Key moments inside a window (dip, set, release, landing, push-off, stop, screen contact) come from rules on pose and ball signals. Sub-types: a small skeleton network (ST-GCN++) trained from scratch on our own pose. A vision-language model only answers yes or no in the review queue; it never labels and never judges technique [FP] |
| Fallback | A learned frame-exact spotter written by us after the E2E-Spot design, built only if the rules fail their pass mark; boosted trees for sub-types; time-warping only for drawing overlays [FP] |
| Switch if | Rules miss release or dip by more than 1 frame at the median, or are within 2 frames less than 90 % of the time: the learned spotter is then built in a second time box of 2 weeks and judged on the same holdout clips. The network is not 5 macro-F1 points above the trees: use the trees. The verifier's precision is under 0.9 at recall 0.8: drop it. Grammar recall under 90 % for an action that feeds the fingerprint: fix the grammar first [FP] |
| Licence | Grammar and rules: own. E2E-Spot design: BSD-3 code. ST-GCN++ (PYSKL): Apache-2.0, trained from scratch, no weights from research-only sets. Qwen3-VL: Apache-2.0 by its model card (to confirm), training data undisclosed. Reference only: T-DEED (GPL-3.0) |
| Expected accuracy | Frame-exact spotting: 96 % within 1 frame in tennis, 85 to 90 % in figure skating, both near-fixed cameras. Pose-only timing of a tennis hit: 80.6 ms mean error. Vision-language models on NBA 720p clips: best full-event F1 about 30 %. Release and dip within 1 to 2 frames on our video: **not established** [FP] |
| Compute per game | Seconds on CPU once pose exists; the network trains in minutes on the laptop [FP] |
| Bake-off | Candidate: the rules alone, so the choice is **unchallenged** and stands or falls on an absolute mark (rule 2). Clips: 150 jump shots and 100 free throws from 6 development games, the rules tuned on 3 training games and judged on 3 holdout games; Claude marks the frames by stepping through the video without the rules' output on screen, the owner confirms (about 1.5 hours). Metric: share within 1 and within 2 frames per key moment. Pass mark: 90 % within 2 frames and a median of at most 1 frame for release and dip. Time box: 2 weeks, after L5 and L6 exist |

### L8 State and value

Stream E builds this from play-by-play and the packs (`config/live_state/`, `config/data_platform.yaml`, the metric
registry). It is not a vision choice, and the six notes do not cover a possession-value or win-probability model:
**not established here**. The settling test is M5: calibration against outcomes and market prices on held-out games.
Vision rows reach L8 only through the contract of section 1, so a tracked quantity enters with its error and grade.

## 3. Identity: how the lock sits on real tracks

The identity pack decides; the tracker only supplies evidence. Its rule [ID]: **a lock is created only by team plus
jersey number, read twice independently on a pure tracklet. Every other cue may maintain a lock or veto it, never
create one.**

| Step | What happens on real video |
|---|---|
| 1 Tracklets | L3 stage (a) gives short, clean tracklets inside one shot, cut at every ambiguity (close pass, merge, jump, shared box, frame edge, camera cut). Purity is measured on gold, never assumed |
| 2 Links are not identities | L3 stages (b) and (c), and position continuity across a cut, give link proposals with a score and the cue behind them. For L4 a joined tracklet is a new chain that inherits a prior, not a label. L5 and L6 may use the joined track under an anonymous id |
| 3 Reads | Pose gives the torso region. A read counts only if the number lies inside that tracklet's own torso and inside no other person's box. No read is taken while boxes overlap |
| 4 Create | Two legible full reads of a roster number on one pure tracklet, apart in time and from a different view; or one read that agrees with a prior the chain already holds. A one-digit read counts only when no teammate's two-digit number contains it |
| 5 Maintain | Continuity on a pure tracklet; the per-game kit card (pixels inside the torso, shorts and shoe polygons only, so no head and no skin; learned only at verified reads); a closed set of at most three unseen teammates with a clear margin. Nothing is maintained across a substitution chance without an unbroken track |
| 6 Veto | A different number read; the other team's colour; shoulder-line height off; one name on two bodies; a name outside the on-court set; an unreachable position. One veto demotes to `hold` |
| 7 Output | A locked label, or `hold` with its candidate list, the posterior and the evidence. The probable tier exists offline only and never feeds a statistic |

What L1 to L3 owe the pack: floor positions with a pairwise spread near 0.30 m or better (the pack was accepted at
0.15 and 0.30 m in simulation), measured tracklet purity, and the three measured rates of the L4 bake-off. The pack's
cue parameters are then refitted for each recording quality.

Two limits follow. First, a play-by-play name (shooter, rebounder) is an attribution of one event, graded inferred.
It is not a lock and does not travel along the track; whether it may count as a prior is a pack change, not decided
here. Second, the recording standard: a game below 1080p at 59.94 frames per second feeds team-level numbers or
probable labels only. Almost all current recordings are 720p at 30, so M2 is run and reported on them, and says so.

## 4. The evaluation harness

Our own thin runner and scorecard; TrackLab is not a dependency because it pulls in AGPL code [SYS].

### 4.1 Two clip sets, split by game, never mixed

| Set | Games | Contents | Used for |
|---|---|---|---|
| Development pool | The 12 recordings that carry no gold item of any version (12 of 36 on 4 Dec 2026 [G1]), all 720p at 30. The labelling plan 0.1.1 took 7 more recordings out of the pool of 19 that this page first named, because they hold frozen gold v0 turnover items (its interim games G18 to G24). The seeded sampler (seed 20261202, the gold pack's) splits the 12 once, by game: 7 training games (G30 to G36: model training, threshold tuning) and 5 holdout games (G25 to G29: 3 arenas; home, away and neutral; the only neutral game is a holdout game). A code from G18 to G36 written down before this change names another recording (recode table: `config/gold_v1/core.yaml`, `versioning.holdout_log` HL-02), so any clip list made under the first split is checked again with the sampler's leak check. The lab reads all 12 and reports the holdout games apart wherever a threshold was tuned. No 1080p game is in the pool, because both 1080p recordings are gold: every 1080p figure is **not measurable** until a new recording joins | Training frames and labels from the training games. Bake-off clips from the holdout games: 10 clips of 60 s, 250 court frames, 300 detector frames, 300 shots, 1,500 ball frames, 200 pose crops, 250 marked actions | Training and tuning (training games); judging bake-off pass marks (holdout games) |
| Gold-v1 (frozen) | The 3 core games, the extra games, the 1080p source-tier game, and the hold game, which is read once per release candidate [G1] | 735 stills (person boxes on the first 367 in stage 1, the other 368 only on a trigger; floor points on 294, ball on 392), 25 track clips of 30 s, 755 jersey tracks, shot-type intervals and the replay census | The scoreboard, and nothing else |

The frozen list is private. The gold pack is the contract for what is labelled; this page adds two requests to it.

**Request 1: more court-metre clips, drawn now.** The court-metre tracking score needs true floor positions at 2
keyframes per second on at least 10 clips of 30 s across 5 games; 10 clips still leave about ±4 to 6 points of
uncertainty, 20 would narrow it [SYS]. Gold-v1 plans 5 such clips, with landmarks once a second, as a first reading.
The next five are the next five clips of the same seeded order (seed 20261202). Their manifest is written and hashed
before the first five are read, so no result can steer which clips are added.

**Request 2: a truth camera that is not ours.** A clicked foot point becomes metres through a map fitted for that
keyframe only from court landmarks clicked by name and confirmed by the owner: at least 6, on at least two lines
that are not collinear (the gold pack's six landmarks per frame; its rule already bars any point from the court
mapping or detector under test from the labeller's screen). The pipeline's L1 is never used to make truth. The map's
own error is measured by leaving one landmark out at a time; it is stored with every truth point, and a truth point
whose map error is above 0.10 m is dropped and counted per view class, since dropping favours easy frames. On the
294 gold stills the landmarks are planned; on the track clips they are confirmed at each keyframe (about 18 s a
frame, assumed in the pack).

### 4.2 Truth sources, each with its own error

| Truth | What it checks | Its own error |
|---|---|---|
| Play-by-play shot locations (3,675 located shots) | L1 to L5 together: the shooter's foot point at release | Entered by a scorer; error **not established**. The mean offset per arena (2-point or 3-point flag against our distance to the arc [SYS]) is reported but **not removed** from the number that decides M1: a wrong camera centre or scale in one arena would hide inside it. The M1 number is given raw and offset-corrected side by side; the exit test reads the raw one. An offset is called the scorer's only in an arena whose L1 is confirmed by gold floor points; elsewhere it is "unexplained (scorer or L1)" |
| Free-throw geometry (added by the review) | L1, L2 and L3 together, with no ball and no labels: at each play-by-play free throw shown by the main camera, one tracked foot point must lie in the free-throw semicircle and the lane players' foot points in the marked lane spaces (`ft_shooter`, `ft_lane_space_1` to `3` in `config/named_spots.yaml`) | The truth is a region, not a point: the score is the distance outside the legal region, matched for all players of the frame at once, per arena. A lane space is a 0.91 m square and the semicircle has a 1.83 m radius, so the check sees errors above about 0.45 m on lane players and coarser ones on the shooter, not the 0.30 m of the L1 gate. It is a bound and an early alarm, not a replacement for gold floor points. The number of free throws on the main camera is **not established** (the lab's step 0 counts it) |
| SportVU 2015-16 plus a broadcast recording of the same NBA game, held privately (restored by the review) | L1 to L3 in metres on every frame, aligned by the game clock: the only dense metre truth on basketball broadcast found [SYS] | NBA floor and 2016 broadcast style, not ours; SportVU's own errors (ball glitches are documented); licence unclear, so nothing derived is committed. One attempt; whether such a recording can be held is **not established** |
| Scorebug clock and score | L0 live play; event times; made baskets | Reading errors; the score lags a make by about 1.9 s, so windows are used, not instants [BALL] |
| Jersey reads | Tracklet purity (two reads disagree inside one track) and L4 | False reads, measured by the pack on gold |
| Lineups and counts | Ten players and two or three referees on court; names inside the on-court set | Substitution rows are late or wrong in a few per cent of windows [ID] |
| Hand-checked samples | Every layer's gate | The owner's agreement rates of the gold pack; intervals by exact binomial, Wilson, or bootstrap over games [SYS] |
| Physics | Speed and acceleration limits (a swap looks like a jump); gravity in a fitted shot arc (9.81 m/s² only if focal length and camera height are right); rim height | None; thresholds are set from the 99.9th percentile of SportVU speeds, not from a guess [SYS] |
| Two independent methods | Forward against backward tracking; flow-carried camera against a fresh fit; two detectors | Shared errors make agreement look better than it is; stated every time [SYS] |
| Listed height | L1 scale and L6 | Rounded and often generous |

### 4.3 The scoreboard number per layer

| Layer | Number, read on gold only and printed with its gold read count | Target |
|---|---|---|
| L0 | Main-camera precision and recall; live-play recall and precision | Main-camera precision 0.99 and recall 0.97, precision first (R-VI-03); no missed replay segment |
| L1 | Floor mapping error in metres, along and across the court | Median 0.30 m, 90th percentile 0.60 m (R-CG-03) |
| L2 | Recall and precision per class | 0.99 and 0.98 for players (R-DT-01); referees reported |
| L3 | Tracklet purity, breaks per minute, HOTA | HOTA 0.70; no tracklet with two people (R-DT-04) |
| L4 | Wrong locked labels, and coverage | Zero wrong; coverage reported |
| L5 | Holder right on the gold controlled frames (the gate); ball recall and precision on visible-ball frames. Holder agreement with play-by-play in blind mode, MISSION's number, is reported beside the gate and does not replace it | Holder 0.95 of controlled frames (R-BL-02); recall 0.90 and precision 0.95 (R-BL-01) |
| L6 | Repeatability of each measure across games | Gate of `MEASUREMENT_LAB.md` |
| L7 | Agreement with the owner's labels and play-by-play | Per event kind, from the gold pack |
| L8 | Calibration against outcomes and markets | M5 |
| All | Court-metre tracking score: HOTA in which a match needs the right team, number and role, and closeness is scored on a 1.0 m scale (1.5 m also reported, to line up with M1); built on MIT scoring code | Reported, not gated, until 10 clips exist [SYS] |

### 4.4 Rules

1. A number counts only on clips the stage was not tuned on. Bake-offs train on the training games and choose on the
   holdout games of the development pool; the scoreboard is read on gold. A stage tuned after looking at gold loses
   its acceptance.
2. Games are the sampling unit. Every interval comes from resampling whole games, or from an exact bound.
3. Disagreement between methods decides where the owner looks; the headline number comes from a uniform random draw.
4. Seen and inferred are reported apart. Published broadcast tracking in soccer ranges from 1.7 to 16 m position
   error once off-screen players are guessed [SYS]; we do not guess them.
5. The scorer is tested before it is trusted: injected shifts, swaps and wrong numbers must move each score as
   predicted; each weak check must catch its own error class at 90 % or more; and the weak checks must rank pipeline
   variants as the gold score does (rank correlation 0.7 or more), or they are not used as a proxy [SYS]. This
   ranking test runs on the holdout games, and on gold only as part of a budgeted read.
6. **Gold reads are counted.** Gold labels are opened by one scorer entry point and by nothing else. Each call
   appends the run hash, the layer and the date to a private read log, the same mechanism as the hold game's
   `run_records.holdout_touched` [G1], and every scoreboard number is printed with its read count. Each layer has 3
   gold reads per release (the budget is a proposal of this page). A failed read sends the stage back to the
   development pool and uses up one read; when the budget is spent, the layer is reported as failed for that
   release. The hold game stays at one read per release candidate.

## 5. Compute and storage

| Where | What runs there |
|---|---|
| Laptop (M3 Pro, 18 GB, one heavy job at a time) | Development; bake-offs on short clips; L0 on full games; tracklet joins, identity, physics fits, smoothing (CPU); the scorecard; the owner's review pages; L8 |
| Cloud GPU by the hour (Colab first; a rented L4 or A100 when a run is over 4 hours) | Full-game detection, court keypoints, pose; masks; 3-D body on event windows; all training; bake-offs of heavy models |

| Quantity | Value | Source |
|---|---|---|
| One recording | About 4.3 GB at 720p, about 243,000 frames; about 110,000 are live main-camera frames | est. [SYS]; the live share is **not established** and L0 measures it |
| Laptop only, whole pipeline | 8 to 12 hours per game | est. [SYS] |
| Cloud, L2 and L3 | 1 to 1.5 GPU-hours per game | est. [DT] |
| Cloud, whole pipeline without 3-D body | 1 to 1.5 hours on an L4, about 0.20 to 1.00 dollars per game | est. [SYS] |
| Planning figure until M0 timing exists | 2 to 4 GPU-hours and 1 to 3 dollars per game. The two estimates above overlap rather than add up, and ball and 3-D body speeds on a GPU are not established | Sum made on this page |
| A season of 35 games | 10 to 35 dollars of inference; 10 to 30 GPU-hours of training in total | est. [SYS] |

Stored per game, all under the private root and never in the repo: the recording (on Drive; at most two on the laptop
at once); detections and tracks 30 to 60 MB; camera per frame about 10 MB; 2-D pose 60 to 120 MB; appearance features
as per-tracklet means only, about 5 MB; in total 0.2 to 0.3 GB of derived tables [SYS]. Overlay videos are made on
demand and deleted. The repo holds code, packs, and aggregate results only: no frames, labels, weights or player rows.
Every job writes one file per L0 shot, so a stopped run resumes at the next unfinished shot.

## 6. Build order

| Slice | What is built | Exit test (from MISSION.md) |
|---|---|---|
| 1 First light (M0, in progress) | Runner, contract tables and run records; L0 cuts; L2 with an off-the-shelf detector; L3 stage (a); L1 by the homography fallback; overlay video; the timing table; the scorer tested on injected errors | One two-minute live segment: players detected and tracked, court registered, overlay and numbers produced, speed measured (MISSION's M0 test, unchanged). **Added by the review, the first accuracy number:** the free-throw geometry check of section 4.2 on the free-throw windows of one full training game, run on this fallback chain: share of foot points inside their legal region and the distance outside it, in metres. It needs the clock map and play-by-play, no ball and no labels |
| 2 Shot check (M1) | Development pool split and labelled; bake-offs L0, L1, L2, L3; 2-D pose; clock alignment to play-by-play; a first ball track and release detector | The tracked shooter is within 1.5 m of the play-by-play location on at least 80 % of located shots in two holdout games, on the raw number with no arena offset removed (section 4.2). The shooter is picked from the video (the holder at release) and never from the location being tested |
| 3 Identity on video (M2) | The three measured rates; torso crops, legibility and number reading; the pack's lock, hold and veto on real tracklets; the audit page | Zero wrong locked labels on a hand-checked sample of 300; coverage reported, per recording quality |

In parallel, because it needs only boxes: the 2-D pose bake-off and the first lab experiment (stream D).

Deliberately not built yet: a live path (everything above is post-game); 3-D body beyond the bake-off; the ball in
3-D beyond shots; the learned event spotter (unless the rules fail their mark), the sub-type network and the
verifier model; CAMELTrack or any learned association; guessed positions for players off screen; registration of
close-ups; anything in L8 that reads tracking; the fingerprint beyond its first experiment; any second camera or
sensor feed.

## 7. Risks

| # | Risk that could sink the goal | Earliest test that would show it |
|---|---|---|
| 1 | Court registration does not hold on NCAA floors at 720p (paint, logos, tight and baseline views, a wrong camera centre). Every metre downstream inherits it. Nothing is measured on such footage [CC] | Slice 1: the leave-one-line-out error and the flow-against-fit check on the M0 segment, and the free-throw geometry check on one game. Then the 250-frame bake-off |
| 2 | Jersey numbers are legible too rarely at 720p and 30 frames per second, so locks cover a few per cent of boxes and player-level outputs starve. The recording standard already bars such games from player numbers [ID][FP] | Count legible reads per player-minute on the M0 segment and two games, before any lock code is written |
| 3 | Tracks break through contact and at cuts: about 40 switches per minute in published work, and no benchmark has cuts [DT] | Forward against backward tracking on the M0 segment; then the 10 contact clips |
| 4 | The signal is below the noise: joints known to about 5 cm and angles to about 13°, a ball of 8 to 12 px. The fingerprint's own reference case scored 52 % against 50 % chance on game video [POSE][FP] | The 200-crop pose bake-off and the free-throw repeatability experiment, both possible now |
| 5 | Truth is thin and partly circular: play-by-play locations have unknown error, weak checks share the pipeline's faults, pre-labels can carry a model's errors into the truth, gold is small, and the owner has 2 hours a week against roughly 11 to 16 hours of first confirmations listed in section 2 (the review added about 1.5 hours of blind pose labels), before tracking fixes, ball and jersey confirmations and the truth-camera landmarks, whose times are not established | The scorer tests of rule 5 in slice 1; the label noise from the blind pose crops; the raw and offset-corrected shot numbers in slice 2; a labelling queue ordered by what unblocks a slice |

Watched, not ranked: licence drift in fast-moving repositories (re-checked at adoption); weights trained on
non-commercial data (always retrained); cloud queues and usage limits (every job resumable).

## 8. For the owner

1. Rule on the recording standard for the lab and the fingerprint (`MEASUREMENT_LAB.md`, decision 1).
2. Record two or three games at 1080p and 59.94 frames per second; check whether the source offers the native rate.
3. Labelling, in this order: 50 court frames (1 hour), 300 detector frames (1 to 2 hours), 200 pose crops (about 3
   hours: 50 of them blind and twice, on different days), then ball points.
4. Patents on broadcast camera calibration (L1 licence row): say when their claims are to be read, and let the lead
   add the line to LICENSES.md. Nothing changes for private research use.

## 9. Main public sources

Full lists with links are in the six notes. arXiv numbers are given as the notes cite them.

- L0, L1: TransNetV2 2008.04838; shot-detection comparison 2501.03575; SoccerNet-v2 2011.13367; BroadTrack
  2412.01721; lens distortion in field registration, CVPR Workshops 2026 (Theiner et al.); TVCalib 2207.11709;
  PnLCalib 2404.08401; KaliCalib 2209.07795; Volley3D 2610.38358; calibration protocol 2404.09807; RF-DETR Keypoint
  preview, rfdetr.roboflow.com/latest/learn/run/keypoints; patents.google.com/patent/US11861806, US12579602B2 and
  US12299900B2.
- L2, L3: RF-DETR 2511.09554 and rfdetr.roboflow.com; D-FINE 2410.13842; RT-DETRv4 2510.25257; SportsMOT 2304.05170;
  Deep-EIoU 2306.13074; GTA 2411.08216; CAMELTrack 2505.01257; McByte++ 2608.15688; selective mask propagation
  2606.13033; github.com/facebookresearch/EdgeTAM; github.com/roboflow/trackers.
- L4: PARSeq 2207.06966; the reference lists of `docs/research/identity_*.md`.
- L5: WASB 2311.05237; TOTNet 2508.09650; 3-D ball from one image 2309.03640; PathCRF 2602.12080.
- L6: RTMPose 2303.07399; SAM 3D Body 2511.15586; GEM-X model card (huggingface.co/nvidia/GEM-X); AthletePose3D
  2503.07499; world-space pose under camera motion 2610.19729.
- L7: E2E-Spot 2207.10213; frame-exact spotting 2503.00147; BasketballBench 2608.23435; vision-language models as
  judges 2604.08294; tennis stroke study 2606.15992.
- System: SoccerNet game-state task 2404.11335 and 2025 results 2508.19182; broadcast tracking validity 2508.19477;
  github.com/JonathonLuiten/TrackEval.

## 10. Review of 4 Dec 2026

An independent reviewer attacked version 0.1 of this page and of `MEASUREMENT_LAB.md` (LAB) and found 15 problems.
Each was checked against the notes, the requirements, the gold pack and, for models and patents, the primary source.
All 15 held in substance. Where the fix below differs from the reviewer's wording, the row says so.

| # | What changed | Where |
|---|---|---|
| P1 | Pass marks are judged on holdout games of the development pool, never on gold. Gold is read through one scorer entry point with a read log, a printed read count and 3 reads per layer per release; the hold game stays at one. The next five court-metre clips are fixed now by the pack's seed | 2 (rule 1), 4.1, 4.3, 4.4 (rules 1, 5, 6) |
| P2 | Truth camera per keyframe from owner-confirmed landmarks only, never from L1; leave-one-out error stored; truth points above 0.10 m dropped. The gold pack already had six clicked landmarks per frame; this page had not said so. SportVU plus a broadcast recording is back as a private dense check | 4.1 (request 2), 4.2 |
| P3 | Free-throw experiment: pool of 12 recordings (19 before the labelling plan 0.1.1 moved the gold v0 games out); pass needs ICC 0.75 with a lower bound of 0.5, Holm across nine features; under 15 players the ICC is "not tested" and only SEM, MDC95 and within-player spread are reported; "not working" needs an upper bound under 0.6. Intervals recomputed here: 0.08 to 0.96 at 6 players (the reviewer had −0.01), same conclusion | LAB 7.4, 8 |
| P4 | Release height: ±2 cm within one player; ±6 to 12 cm absolute until the 3-D arc is validated; out of between-player heat maps | LAB 3, 4, 7.4 |
| P5 | Height: per-game scale measured on rulers and removed before the 3 cm rule; relative ±2 to 3 cm, absolute about ±5 cm | LAB 3, 4 |
| P6 | Normaliser fixed: listed height, then neck-to-mid-hip torso length; silhouette top and head-top point never in a feature. Found on the way: the identity pack's `height_build` cue still reads "head top", against its own design note | LAB 4, 7 |
| P7 | Kit feature, team colour and kit card only inside torso, shorts and shoe polygons, with a zero-weight unit test; pose now runs before tracklets | 1, L3, L4, 3 |
| P8 | Four common bake-off rules, among them what happens when nothing passes. L7: rules alone, marked unchallenged. L3: CAMELTrack removed; SAM 3 kept, because it is a drop-in that fits the time box. L4: McNemar rule on 300 crops. L5: the estimate below the gate is stated | 2, L3, L4, L5, L7, 6 |
| P9 | Free-throw geometry check added to the slice 1 exit. It is a region check, so it sees errors above about 0.45 m: an early alarm, not "exact truth" | 4.2, 6, 7 |
| P10 | The arena offset is reported, not removed; M1 is read on the raw number | 4.2, 6 |
| P11 | Pose: 50 crops blind and twice, label noise subtracted, the rest pre-labelled by a model outside the bake-off (owner time up from 1.5 to about 3 hours). L2: SAM 3 pre-labels only. The same rule is applied to court, track, jersey, ball and key-moment labels | 2 (rule 4), L1 to L7 |
| P12 | R-VI-03 precision 0.99 restored; L5 gated on R-BL-02 with play-by-play agreement beside it | L0, 4.3 |
| P13 | L2b person masks (RF-DETR-Seg) on event windows and upright frames; mask-edge check and shoe-outline bake-off before any 0.3 cm claim. Mask edge accuracy is not established | 1, L2, LAB 5, 6 |
| P14 | Development pool is every recording without a gold item of any version: 12 since the labelling plan 0.1.1 (first written as 19), split once into 7 training and 5 holdout games; 1080p figures marked not measurable | 4.1, L6, LAB 4 |
| P15 | RF-DETR Keypoint named as the single preview checkpoint, pinned by version and hash at adoption; patent line added (three Stats LLC patents, claims not read); stride 2 and 6 readings; jump method (b) 7 cm per jump | L1, 8, 9, LAB 3, 4 |

Left for other owners, because this revision may edit only these two pages: the patent line in LICENSES.md (and its
"RF-DETR (N/S/M/L) ... court keypoints" row), the `height_build` cue and the "skin masked" method in the identity
pack, and the two requests to the gold pack.
